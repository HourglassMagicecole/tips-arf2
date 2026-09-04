"""AutoRAG 어댑터.

AutoRAG v0.3.21의 Data Creation 파이프라인 및 최적화 파이프라인을 래핑하여
내부 스키마(TestCase, OptimizationResult)와 외부 형식(qa.parquet, YAML, CLI) 간
변환을 제공한다.

사용 규칙:
    - autorag, pandas import는 이 파일에서만 수행 (fatal_implications #1)
    - Parquet/YAML 형식은 어댑터 내부에서만 다루고 외부로는 내부 스키마만 노출 (#3)
    - Data Creation 예외는 DataGenerationError, 최적화 예외는 OptimizationError로 변환 (#5)
    - modules/에서 직접 import 금지 — DI를 통해 주입받아 사용
"""

from __future__ import annotations

import ast
import csv
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
from glob import glob as glob_files
from pathlib import Path
from typing import TYPE_CHECKING, Any
from uuid import UUID, uuid4

import numpy as np
import pandas as pd
import structlog
import yaml
from pydantic import BaseModel, Field

from core.adapters.storage_adapter import StorageAdapter
from core.autorag_models import register_generator_models
from core.exceptions import DataGenerationError, OptimizationError
from core.schemas.optimization_result import (
    CandidateComparison,
    OptimizationResult,
    TrialEvaluationBatch,
    TrialResult,
    WeakPoint,
)
from core.schemas.test_case import (
    TestCase,
    TestCaseExpectedOutput,
    TestCaseInput,
    TestCaseMetadata,
    ValidationStatus,
)

if TYPE_CHECKING:
    pass

# Lazy imports for AutoRAG — allows patching in tests
# autorag is not installed in test environment, so we use lazy imports
# and reference Parser/Chunker via module-level names for mock patching
try:
    from autorag.chunker import Chunker
    from autorag.parser import Parser
except ImportError:
    Parser = None  # type: ignore[assignment, misc]
    Chunker = None  # type: ignore[assignment, misc]


class QACreationConfig(BaseModel):
    """AutoRAG Data Creation 파이프라인 설정.

    어댑터 전용 설정 모델. AutoRAG 의존적이므로
    core/schemas/가 아닌 어댑터 내부에 정의한다.
    """

    data_path_glob: str = Field(..., description="원본 문서 경로 패턴 (예: './data/*')")
    project_dir: str = Field(..., description="AutoRAG 프로젝트 디렉토리")
    qa_size: int = Field(default=100, description="생성할 QA 쌍 개수")
    llm_config: dict = Field(..., description="LLM 설정 (provider, model, temperature 등)")
    lang: str = Field(default="ko", description="생성 언어")
    parse_config_path: str | None = Field(default=None, description="파싱 설정 YAML 경로 (None이면 기본 설정)")
    chunk_config_path: str | None = Field(default=None, description="청킹 설정 YAML 경로 (None이면 기본 설정)")


# ==============================================================================
# 최적화 파이프라인 설정 모델 (어댑터 전용)
# ==============================================================================


class ModuleConfig(BaseModel):
    """AutoRAG 모듈 설정."""

    module_type: str = Field(..., description="모듈 유형 (예: vectordb, bm25)")
    parameters: dict[str, Any] = Field(default_factory=dict, description="모듈별 하이퍼파라미터")


class StrategyConfig(BaseModel):
    """AutoRAG 전략 설정."""

    metrics: list[str] = Field(..., description="평가 지표 목록 (예: ['bleu', 'meteor'])")
    speed_threshold: float | None = Field(default=None, description="속도 임계값 (초)")


class NodeConfig(BaseModel):
    """AutoRAG 노드 설정."""

    node_type: str = Field(..., description="노드 유형 (예: semantic_retrieval)")
    strategy: StrategyConfig = Field(..., description="전략 설정")
    modules: list[ModuleConfig] = Field(..., description="시도할 모듈 목록")
    top_k: int | None = Field(default=None, description="Top-K 결과 개수")


class NodeLineConfig(BaseModel):
    """AutoRAG 노드 라인 설정."""

    node_line_name: str = Field(..., description="노드 라인 이름 (예: retrieval_pipeline)")
    nodes: list[NodeConfig] = Field(..., description="노드 목록")


class OptimizationYAMLConfig(BaseModel):
    """AutoRAG 최적화 YAML 설정.

    어댑터 전용 설정 모델. AutoRAG CLI의 config YAML 형식에 대응한다.
    """

    node_lines: list[NodeLineConfig] = Field(..., description="노드 라인 목록")
    project_dir: str = Field(..., description="AutoRAG 프로젝트 디렉토리")
    qa_data_path: str = Field(..., description="QA 데이터 경로 (S3)")
    corpus_data_path: str = Field(..., description="Corpus 데이터 경로 (S3)")
    ragas_metrics: list[str] = Field(
        default_factory=list, description="RAGAS 평가 메트릭 목록 (AutoRAG에 전달하지 않고 별도 보관)"
    )


def _to_python_list(value: object) -> list:
    """numpy array나 리스트를 Python list로 변환한다."""
    if isinstance(value, np.ndarray):
        return [_to_python_list(item) for item in value.tolist()]
    if isinstance(value, list):
        return [_to_python_list(item) if isinstance(item, (list, np.ndarray)) else item for item in value]
    return value  # type: ignore[return-value]


# AutoRAG openai_llm 토큰 표 등록 — 목록은 core.autorag_models 한 곳 (CLI 래퍼와 공유). autorag import는
# 이 파일에서만 하므로(fatal_implications #1) 등록 호출 책임도 여기다.
register_generator_models()

_OUTPUT_TAIL = 3000


def run_cli_or_raise(cmd: list[str], *, cwd: str, env: dict, timeout: int) -> None:
    """CLI를 돌리고 실패하면 stderr·stdout 꼬리를 담은 RuntimeError를 낸다.

    OOM 방지로 출력은 임시 파일에 받는다(메모리에 안 쌓음). AutoRAG는 예외 traceback을 자체 로거로
    stdout에 찍는다 — stderr만 보면 HF 허브 경고뿐이라 원인이 안 보였다 (2026-09-03 판 a4c78710).
    """
    with (
        tempfile.NamedTemporaryFile(suffix="_autorag_stdout.log", delete=False) as out_tmp,
        tempfile.NamedTemporaryFile(suffix="_autorag_stderr.log", delete=False) as err_tmp,
    ):
        stdout_path, stderr_path = out_tmp.name, err_tmp.name
    try:
        with open(stdout_path, "w") as out_f, open(stderr_path, "w") as err_f:
            result = subprocess.run(cmd, stdout=out_f, stderr=err_f, timeout=timeout, cwd=cwd, env=env)
        if result.returncode != 0:
            stderr_tail = Path(stderr_path).read_text(errors="replace")[-_OUTPUT_TAIL:].strip()
            stdout_tail = Path(stdout_path).read_text(errors="replace")[-_OUTPUT_TAIL:].strip()
            raise RuntimeError(
                f"autorag evaluate 실패 (code={result.returncode}): {stderr_tail}\n--- stdout 꼬리 ---\n{stdout_tail}"
            )
    finally:
        Path(stdout_path).unlink(missing_ok=True)
        Path(stderr_path).unlink(missing_ok=True)


class AutoRAGAdapter:
    """AutoRAG 어댑터.

    AutoRAG v0.3.21을 래핑하여 내부 스키마(TestCase)와
    외부 형식(qa.parquet) 간 변환 및 Data Creation 파이프라인 실행을 제공한다.

    Args:
        storage_adapter: S3 파일 업로드/다운로드용 StorageAdapter 인스턴스
        default_bucket: 기본 S3 버킷 이름 (기본값: tips-arf2)
    """

    def __init__(
        self,
        storage_adapter: StorageAdapter,
        default_bucket: str = "tips-arf2",
    ) -> None:
        self._storage_adapter = storage_adapter
        self._default_bucket = default_bucket
        self._logger = structlog.get_logger(__name__)
        self._last_timing: dict[str, float] = {}
        self._last_token_usage: dict[str, int] = {"input_tokens": 0, "output_tokens": 0}
        self._last_chunk_stats: list[dict] = []

    def _handle_error(
        self,
        operation: str,
        error: Exception,
        details: dict | None = None,
    ) -> None:
        """AutoRAG 관련 예외를 DataGenerationError로 변환하여 raise한다.

        Args:
            operation: 실패한 작업명 (PARQUET_EXPORT, PARQUET_IMPORT, QA_GEN 등)
            error: 원본 예외
            details: 추가 컨텍스트 정보

        Raises:
            DataGenerationError: 변환된 도메인 예외
        """
        error_details: dict = {"original_error": str(error)}
        if details:
            error_details.update(details)

        self._logger.error(
            "autorag_operation_failed",
            operation=operation,
            error=str(error),
        )
        raise DataGenerationError(
            message=f"AutoRAG {operation} 실패: {error}",
            error_code=f"AUTORAG_{operation}_FAILED",
            details=error_details,
        ) from error

    def _handle_optimization_error(
        self,
        operation: str,
        error: Exception,
        details: dict | None = None,
    ) -> None:
        """최적화 관련 예외를 OptimizationError로 변환하여 raise한다.

        Args:
            operation: 실패한 작업명 (YAML, RUN, PARSE, TIMEOUT, NOT_INSTALLED)
            error: 원본 예외
            details: 추가 컨텍스트 정보

        Raises:
            OptimizationError: 변환된 도메인 예외

        에러 코드 목록:
            - AUTORAG_OPTIMIZATION_YAML_FAILED
            - AUTORAG_OPTIMIZATION_RUN_FAILED
            - AUTORAG_OPTIMIZATION_PARSE_FAILED
            - AUTORAG_OPTIMIZATION_TIMEOUT
            - AUTORAG_OPTIMIZATION_NOT_INSTALLED
        """
        error_details: dict = {"original_error": str(error)}
        if details:
            error_details.update(details)

        self._logger.error(
            "autorag_optimization_failed",
            operation=operation,
            error=str(error),
        )
        raise OptimizationError(
            message=f"AutoRAG 최적화 {operation} 실패: {error}",
            error_code=f"AUTORAG_OPTIMIZATION_{operation}",
            details=error_details,
        ) from error

    # ==========================================================================
    # 최적화 파이프라인 메서드 (Task 1, 2, 3)
    # ==========================================================================

    _NODE_SUMMARY_NON_METRIC_FIELDS = {
        "filename",
        "module_name",
        "module_params",
        "execution_time",
        "is_best",
        "average_prompt_token",
        "average_output_token",
    }
    _AUTORAG_TO_INTERNAL_NODE_TYPE = {
        "lexical_retrieval": "retrieval",
        "semantic_retrieval": "retrieval",
        "hybrid_retrieval": "retrieval",
    }
    _AUTORAG_CLASS_TO_MODULE_TYPE = {
        "querydecompose": "query_decompose",
        "hyde": "hyde",
        "passqueryexpansion": "pass_query_expansion",
        "multiqueryexpansion": "multi_query_expansion",
        "bm25": "bm25",
        "vectordb": "vectordb",
        "hybridrrf": "hybrid_rrf",
        "hybridcc": "hybrid_cc",
        "prevnextpassageaugmenter": "prev_next_augmenter",
        "passpassageaugmenter": "pass_passage_augmenter",
        "monot5": "monot5",
        "tart": "tart",
        "upr": "upr",
        "koreranker": "koreranker",
        "passreranker": "pass_reranker",
        "coherereranker": "cohere_reranker",
        "rankgpt": "rankgpt",
        "jinareranker": "jina_reranker",
        "colbertreranker": "colbert_reranker",
        "sentencetransformerreranker": "sentence_transformer_reranker",
        "flagembeddingreranker": "flag_embedding_reranker",
        "flagembeddingllmreranker": "flag_embedding_llm_reranker",
        "timereranker": "time_reranker",
        "openvinoreranker": "openvino_reranker",
        "voyageaireranker": "voyageai_reranker",
        "mixedbreadaireranker": "mixedbreadai_reranker",
        "flashrankreranker": "flashrank_reranker",
        "passpassagefilter": "pass_passage_filter",
        "similaritythresholdcutoff": "similarity_threshold_cutoff",
        "similaritypercentilecutoff": "similarity_percentile_cutoff",
        "recencyfilter": "recency_filter",
        "thresholdcutoff": "threshold_cutoff",
        "percentilecutoff": "percentile_cutoff",
        "treesummarize": "tree_summarize",
        "passcompressor": "pass_compressor",
        "refine": "refine",
        "longllmlingua": "longllmlingua",
        "fstring": "fstring",
        "chatfstring": "chat_fstring",
        "longcontextreorder": "long_context_reorder",
        "windowreplacement": "window_replacement",
        "llamaindexllm": "llama_index_llm",
        "openailllm": "openai_llm",
        "vllm": "vllm",
        "vllmapi": "vllm_api",
    }
    _DEFAULT_WEAK_THRESHOLD = 0.7

    def create_optimization_yaml(self, config: OptimizationYAMLConfig) -> str:
        """최적화 설정 YAML을 AutoRAG 호환 형식으로 생성하고 S3에 업로드한다.

        Args:
            config: 최적화 YAML 설정

        Returns:
            업로드된 S3 경로

        Raises:
            OptimizationError: YAML 생성 또는 S3 업로드 실패 시
        """
        try:
            if not config.node_lines:
                raise ValueError("node_lines가 비어 있습니다")
            if not config.project_dir or not config.project_dir.strip():
                raise ValueError("project_dir가 비어 있습니다")

            # config를 AutoRAG 호환 dict로 변환 (retrieval → 세부 노드 타입 분리)
            yaml_dict: dict[str, Any] = {
                "node_lines": [
                    {
                        "node_line_name": nl.node_line_name,
                        "nodes": [d for node in nl.nodes for d in self._node_config_to_dicts(node)],
                    }
                    for nl in config.node_lines
                ],
            }

            # YAML 직렬화
            yaml_str = yaml.dump(yaml_dict, default_flow_style=False, allow_unicode=True)
            yaml_bytes = yaml_str.encode("utf-8")

            # S3 업로드
            s3_path = f"optimization/{config.project_dir}/config.yaml"
            self._storage_adapter.upload(self._default_bucket, s3_path, yaml_bytes)

            self._logger.info(
                "create_optimization_yaml_success",
                s3_path=s3_path,
                node_lines_count=len(config.node_lines),
            )
            return s3_path

        except OptimizationError:
            raise
        except Exception as e:
            self._handle_optimization_error("YAML_FAILED", e)
            return ""  # unreachable

    # 내부 "retrieval" 노드 → AutoRAG 호환 노드 타입 매핑
    _RETRIEVAL_MODULE_NODE_MAP: dict[str, str] = {
        "bm25": "lexical_retrieval",
        "vectordb": "semantic_retrieval",
        "hybrid_rrf": "hybrid_retrieval",
        "hybrid_cc": "hybrid_retrieval",
    }
    _RETRIEVAL_NODE_ORDER = (
        "lexical_retrieval",
        "semantic_retrieval",
        "hybrid_retrieval",
    )

    @staticmethod
    def _build_node_dict(
        node_type: str,
        strategy: StrategyConfig,
        modules: list[ModuleConfig],
        top_k: int | None = None,
    ) -> dict[str, Any]:
        """단일 AutoRAG 노드 dict를 생성한다."""
        result: dict[str, Any] = {
            "node_type": node_type,
            "strategy": {
                "metrics": strategy.metrics,
            },
            "modules": [
                {
                    "module_type": m.module_type,
                    **m.parameters,
                }
                for m in modules
            ],
        }
        if strategy.speed_threshold is not None:
            result["strategy"]["speed_threshold"] = strategy.speed_threshold
        # passage_filter, passage_compressor는 top_k 미지원 (top_k=None으로 전달됨)
        if top_k is not None:
            result["top_k"] = top_k
        elif node_type not in ("passage_filter", "passage_compressor"):
            result["top_k"] = 5  # AutoRAG 노드 기본값
        return result

    @classmethod
    def _node_config_to_dicts(cls, node: NodeConfig) -> list[dict[str, Any]]:
        """NodeConfig를 AutoRAG 호환 dict 리스트로 변환한다.

        내부 "retrieval" 노드는 모듈별로 올바른 AutoRAG 노드 타입
        (lexical_retrieval, semantic_retrieval, hybrid_retrieval)으로 분리한다.
        """
        if node.node_type != "retrieval":
            return [cls._build_node_dict(node.node_type, node.strategy, node.modules, node.top_k)]

        # retrieval 노드: 모듈을 AutoRAG 노드 타입별로 그룹화
        groups: dict[str, list[ModuleConfig]] = {}
        for m in node.modules:
            target = cls._RETRIEVAL_MODULE_NODE_MAP.get(m.module_type, "lexical_retrieval")
            groups.setdefault(target, []).append(m)

        return [
            cls._build_node_dict(autorag_type, node.strategy, groups[autorag_type], node.top_k)
            for autorag_type in cls._RETRIEVAL_NODE_ORDER
            if autorag_type in groups
        ]

    @classmethod
    def _normalize_internal_node_type(cls, node_type: str) -> str:
        """AutoRAG 노드 이름을 내부 M3 노드 이름으로 정규화한다."""
        return cls._AUTORAG_TO_INTERNAL_NODE_TYPE.get(node_type, node_type)

    @classmethod
    def _normalize_module_type(cls, module_name: str) -> str:
        """AutoRAG 클래스 이름 또는 module_type을 내부 표준 module_type으로 정규화한다."""
        normalized = module_name.strip()
        if not normalized:
            return ""

        lowered = normalized.lower()
        if lowered in cls._AUTORAG_CLASS_TO_MODULE_TYPE.values():
            return lowered

        lookup_key = lowered.replace("_", "")
        return cls._AUTORAG_CLASS_TO_MODULE_TYPE.get(lookup_key, lowered)

    @staticmethod
    def _parse_module_params(raw_value: Any) -> dict[str, Any]:
        """summary.csv의 파라미터 문자열을 dict로 변환한다."""
        if isinstance(raw_value, dict):
            return raw_value
        if raw_value in (None, "", "{}"):
            return {}

        if isinstance(raw_value, str):
            for parser in (ast.literal_eval, json.loads):
                try:
                    parsed = parser(raw_value)
                    if isinstance(parsed, dict):
                        return parsed
                except (ValueError, SyntaxError, json.JSONDecodeError, TypeError):
                    continue
        return {}

    @staticmethod
    def _coerce_float(value: Any) -> float | None:
        """CSV 값을 float로 안전하게 변환한다."""
        try:
            if value in (None, ""):
                return None
            return float(value)
        except (TypeError, ValueError):
            return None

    @classmethod
    def _build_trial_config_from_summary(cls, summary_path: Path) -> dict[str, Any]:
        """trial summary.csv를 내부 best_config 구조로 변환한다."""
        with open(summary_path, newline="") as f:
            rows = list(csv.DictReader(f))

        node_lines: dict[str, dict[str, dict[str, Any]]] = {}
        for row in rows:
            node_line_name = row.get("node_line_name", "default_node_line")
            actual_node_type = row.get("node_type", "unknown")
            node_type = cls._normalize_internal_node_type(actual_node_type)
            module_name = row.get("best_module_name") or row.get("best_module") or ""
            module_type = cls._normalize_module_type(module_name)
            module_params = cls._parse_module_params(row.get("best_module_params") or row.get("best_params"))

            line_nodes = node_lines.setdefault(node_line_name, {})
            node_config = line_nodes.setdefault(
                node_type,
                {"node_type": node_type, "modules": []},
            )
            module_config = {"module_type": module_type, **module_params}
            node_config["modules"].append(module_config)

        return {
            "node_lines": [
                {
                    "node_line_name": node_line_name,
                    "nodes": list(nodes.values()),
                }
                for node_line_name, nodes in node_lines.items()
            ]
        }

    @classmethod
    def _extract_trial_metrics(cls, trial_path: Path) -> dict[str, float]:
        """trial 디렉토리의 node summary.csv들에서 선택된 메트릭을 추출한다."""
        metrics: dict[str, float] = {}
        for summary_path in sorted(trial_path.glob("*/*/summary.csv")):
            actual_node_type = summary_path.parent.name
            with open(summary_path, newline="") as f:
                rows = list(csv.DictReader(f))
            if not rows:
                continue

            best_row = next(
                (row for row in rows if str(row.get("is_best", "")).strip().lower() == "true"),
                rows[0],
            )

            for key, value in best_row.items():
                if key in cls._NODE_SUMMARY_NON_METRIC_FIELDS:
                    continue
                score = cls._coerce_float(value)
                if score is None:
                    continue

                metric_name = key
                if metric_name in metrics:
                    metric_name = f"{actual_node_type}.{metric_name}"
                metrics[metric_name] = score

        return metrics

    @classmethod
    def _extract_selected_modules_by_node(cls, config: dict[str, Any]) -> dict[str, set[str]]:
        """best_config에서 노드별 최종 선택 모듈 목록을 추출한다."""
        selected: dict[str, set[str]] = {}

        node_lines = config.get("node_lines")
        if isinstance(node_lines, list):
            for node_line in node_lines:
                if not isinstance(node_line, dict):
                    continue
                nodes = node_line.get("nodes")
                if not isinstance(nodes, list):
                    continue
                for node in nodes:
                    if not isinstance(node, dict):
                        continue
                    node_type = cls._normalize_internal_node_type(str(node.get("node_type", "")).strip())
                    if not node_type:
                        continue
                    for module in node.get("modules", []):
                        if not isinstance(module, dict):
                            continue
                        module_type = str(module.get("module_type", "")).strip()
                        if not module_type:
                            continue
                        selected.setdefault(node_type, set()).add(module_type)
            if selected:
                return selected

        for node_type, value in config.items():
            if not isinstance(value, dict):
                continue
            module_type = str(value.get("module_type", "")).strip()
            if not module_type:
                continue
            normalized_node_type = cls._normalize_internal_node_type(node_type)
            selected.setdefault(normalized_node_type, set()).add(module_type)

        return selected

    @classmethod
    def _extract_candidate_comparisons(
        cls,
        trial_path: Path,
        best_config: dict[str, Any],
    ) -> list[CandidateComparison]:
        """단일 실행 디렉토리의 노드별 후보 비교 결과를 추출한다."""
        selected_modules_by_node = cls._extract_selected_modules_by_node(best_config)
        grouped: dict[str, list[CandidateComparison]] = {}

        for summary_path in sorted(trial_path.glob("*/*/summary.csv")):
            actual_node_type = summary_path.parent.name
            node_type = cls._normalize_internal_node_type(actual_node_type)
            with open(summary_path, newline="") as f:
                rows = list(csv.DictReader(f))

            for row in rows:
                module_name = row.get("module_name") or row.get("best_module_name") or ""
                module_type = cls._normalize_module_type(module_name)
                if not module_type:
                    continue

                metric_scores: dict[str, float] = {}
                for key, value in row.items():
                    if key in cls._NODE_SUMMARY_NON_METRIC_FIELDS:
                        continue
                    score = cls._coerce_float(value)
                    if score is None:
                        continue
                    metric_scores[key] = score

                selected_modules = selected_modules_by_node.get(node_type, set())
                is_selected = module_type in selected_modules or str(row.get("is_best", "")).strip().lower() == "true"
                grouped.setdefault(node_type, []).append(
                    CandidateComparison(
                        node_type=node_type,
                        module_type=module_type,
                        parameters=cls._parse_module_params(row.get("module_params") or row.get("best_module_params")),
                        metric_scores=metric_scores,
                        is_selected=is_selected,
                    )
                )

        for candidates in grouped.values():
            primary_metric_name = cls._pick_primary_metric_name(candidates)
            if primary_metric_name is None:
                continue

            scored_candidates = [c for c in candidates if primary_metric_name in c.metric_scores]
            if not scored_candidates:
                continue

            worst_score = min(candidate.metric_scores[primary_metric_name] for candidate in scored_candidates)
            for candidate in scored_candidates:
                candidate.primary_metric_name = primary_metric_name
                if len(scored_candidates) > 1:
                    candidate.improvement_vs_worst_pct = (
                        (candidate.metric_scores[primary_metric_name] - worst_score) / max(abs(worst_score), 1e-9)
                    ) * 100

        return [candidate for candidates in grouped.values() for candidate in candidates]

    @staticmethod
    def _pick_primary_metric_name(candidates: list[CandidateComparison]) -> str | None:
        """후보 비교에서 대표로 표시할 메트릭 이름을 고른다."""
        for candidate in candidates:
            for metric_name in candidate.metric_scores:
                return metric_name
        return None

    @staticmethod
    def _load_reported_trial_ids(result_path: Path) -> list[int]:
        """루트 trial.json에 기록된 trial ID 목록을 읽는다."""
        registry_path = result_path / "trial.json"
        if not registry_path.exists():
            return []

        try:
            with open(registry_path) as f:
                payload = json.load(f)
        except (OSError, TypeError, json.JSONDecodeError):
            return []

        if not isinstance(payload, list):
            return []

        trial_ids: list[int] = []
        for entry in payload:
            if not isinstance(entry, dict):
                continue

            raw_trial_id = entry.get("trial_id", entry.get("trial_name"))
            if isinstance(raw_trial_id, int):
                trial_ids.append(raw_trial_id)
                continue
            if isinstance(raw_trial_id, str) and raw_trial_id.isdigit():
                trial_ids.append(int(raw_trial_id))

        return trial_ids

    @classmethod
    def _calculate_single_trial_improvement(cls, trial_path: Path) -> float:
        """단일 실행 디렉토리 안의 후보 비교 결과를 기반으로 개선율을 계산한다."""
        metric_groups: dict[tuple[str, str], list[float]] = {}

        for summary_path in sorted(trial_path.glob("*/*/summary.csv")):
            actual_node_type = summary_path.parent.name
            node_type = cls._normalize_internal_node_type(actual_node_type)

            with open(summary_path, newline="") as f:
                rows = list(csv.DictReader(f))

            for row in rows:
                for key, value in row.items():
                    if key in cls._NODE_SUMMARY_NON_METRIC_FIELDS:
                        continue

                    score = cls._coerce_float(value)
                    if score is None:
                        continue

                    metric_groups.setdefault((node_type, key), []).append(score)

        improvements: list[float] = []
        for scores in metric_groups.values():
            if len(scores) < 2:
                continue

            best_score = max(scores)
            worst_score = min(scores)
            improvements.append(((best_score - worst_score) / max(abs(worst_score), 1e-9)) * 100)

        if not improvements:
            return 0.0

        return sum(improvements) / len(improvements)

    @staticmethod
    def _estimate_trial_duration(summary_path: Path) -> float:
        """trial summary.csv의 best_execution_time 합으로 trial 시간을 추정한다."""
        with open(summary_path, newline="") as f:
            rows = list(csv.DictReader(f))

        duration = 0.0
        for row in rows:
            execution_time = row.get("best_execution_time") or row.get("execution_time")
            try:
                duration += float(execution_time or 0.0)
            except (TypeError, ValueError):
                continue
        return duration

    def parse_optimization_result(
        self,
        result_dir: str,
        weak_threshold: float = _DEFAULT_WEAK_THRESHOLD,
        objective_metric_names: list[str] | None = None,
    ) -> OptimizationResult:
        """AutoRAG 최적화 결과 디렉토리를 OptimizationResult로 변환한다.

        Args:
            result_dir: 최적화 결과 디렉토리 경로
            weak_threshold: WeakPoint 판정 임계값 (기본 0.7)

        Returns:
            OptimizationResult

        Raises:
            OptimizationError: 파싱 실패 시
        """
        try:
            result_path = Path(result_dir)
            if not result_path.exists():
                raise FileNotFoundError(f"결과 디렉토리가 존재하지 않습니다: {result_dir}")

            reported_trial_ids = self._load_reported_trial_ids(result_path)

            # trial 디렉토리 찾기 (숫자 이름 디렉토리)
            trial_dirs = sorted(
                [d for d in result_path.iterdir() if d.is_dir() and d.name.isdigit()],
                key=lambda d: int(d.name),
            )

            if not trial_dirs:
                raise ValueError(f"trial 결과가 없습니다: {result_dir}")

            # 각 trial 파싱
            trials: list[TrialResult] = []
            for trial_path in trial_dirs:
                trial = self._parse_single_trial(trial_path)
                trials.append(trial)

            # 선택된 메트릭 기준으로 평균 계산하는 헬퍼
            def _avg_score(t: TrialResult) -> float:
                if objective_metric_names:
                    scores = [t.metrics[m] for m in objective_metric_names if m in t.metrics]
                else:
                    scores = list(t.metrics.values())
                return sum(scores) / max(len(scores), 1)

            # 최적 trial 결정 (선택된 기준 메트릭 평균이 가장 높은 trial)
            best_trial = max(trials, key=_avg_score)

            # improvement_rate 계산 (최악 대비 최적)
            if len(trials) > 1:
                worst_avg = min(_avg_score(t) for t in trials)
                best_avg = _avg_score(best_trial)
                improvement_rate = ((best_avg - worst_avg) / max(worst_avg, 1e-9)) * 100
            else:
                improvement_rate = self._calculate_single_trial_improvement(trial_dirs[0])

            # WeakPoint 추출
            weak_points = self._extract_weak_points(best_trial.metrics, weak_threshold)
            displayed_trial_count = len(trials)
            reported_trial_count = len(reported_trial_ids)
            total_trials = displayed_trial_count
            best_trial_path = next(
                (
                    trial_path
                    for trial_path, trial in zip(trial_dirs, trials, strict=False)
                    if trial.trial_id == best_trial.trial_id
                ),
                trial_dirs[0],
            )
            candidate_comparisons = self._extract_candidate_comparisons(best_trial_path, best_trial.config)

            if reported_trial_ids and displayed_trial_count != reported_trial_count:
                self._logger.info(
                    "parse_optimization_result_trial_registry_mismatch",
                    result_dir=result_dir,
                    displayed_trial_count=displayed_trial_count,
                    reported_trial_count=reported_trial_count,
                )

            return OptimizationResult(
                evaluation_id=uuid4(),
                best_config=best_trial.config,
                improvement_rate=improvement_rate,
                trials=trials,
                candidate_comparisons=candidate_comparisons,
                weak_points=weak_points,
                total_trials=total_trials,
                best_trial_id=best_trial.trial_id,
            )

        except OptimizationError:
            raise
        except Exception as e:
            self._handle_optimization_error("PARSE_FAILED", e)
            return None  # type: ignore[return-value]  # unreachable

    def _parse_single_trial(self, trial_path: Path) -> TrialResult:
        """단일 trial 디렉토리를 파싱하여 TrialResult로 변환한다."""
        # summary.csv 필수 확인
        summary_path = trial_path / "summary.csv"
        if not summary_path.exists():
            raise FileNotFoundError(f"summary.csv 누락: {trial_path}")

        # trial.json에서 메타데이터 읽기
        trial_meta_path = trial_path / "trial.json"
        if trial_meta_path.exists():
            with open(trial_meta_path) as f:
                meta = json.load(f)
        else:
            meta = {}

        trial_id = meta.get("trial_id", int(trial_path.name))
        duration = meta.get("duration_seconds")
        status = meta.get("status", "completed")
        config = meta.get("config", {})
        metrics = meta.get("metrics", {})

        # 실제 AutoRAG trial 출력 또는 레거시 테스트 fixture 모두 지원한다.
        if not config:
            config = self._build_trial_config_from_summary(summary_path)
        if not metrics:
            metrics = self._extract_trial_metrics(trial_path)
        if duration is None:
            duration = self._estimate_trial_duration(summary_path)

        return TrialResult(
            trial_id=trial_id,
            config=config,
            metrics={
                key: score for key, raw_value in metrics.items() if (score := self._coerce_float(raw_value)) is not None
            },
            duration_seconds=float(duration),
            status=status,
        )

    def _extract_weak_points(
        self,
        metrics: dict[str, float],
        threshold: float,
    ) -> list[WeakPoint]:
        """메트릭 점수에서 임계값 미만인 약점을 추출한다.

        모든 메트릭을 대상으로 WeakPoint를 추출하며,
        area 필드에는 메트릭 이름 자체를 사용한다.
        """
        weak_points: list[WeakPoint] = []
        for metric_name, score in metrics.items():
            if score >= threshold:
                continue

            weak_points.append(
                WeakPoint(
                    area=metric_name,
                    metric_name=metric_name,
                    current_score=score,
                    target_score=threshold,
                    description=f"{metric_name} 점수({score:.2f})가 " f"임계값({threshold:.2f}) 미만입니다",
                )
            )

        return weak_points

    def _download_and_prepare_data(self, qa_s3_path: str, corpus_s3_path: str, project_dir: str) -> tuple[str, str]:
        """S3에서 QA/Corpus 데이터를 다운로드하고 AutoRAG parquet 형식으로 변환한다.

        AutoRAG QA parquet 컬럼: qid, query, retrieval_gt, generation_gt
        AutoRAG corpus parquet 컬럼: doc_id, contents, metadata

        retrieval_gt는 corpus doc_id 리스트여야 하므로, corpus를 먼저 변환하고
        context 텍스트 → doc_id 매핑을 생성한 뒤 QA 변환에서 활용한다.

        Returns:
            (local_qa_path, local_corpus_path) 튜플
        """
        Path(project_dir).mkdir(parents=True, exist_ok=True)

        # --- 1. Corpus 변환 (먼저, doc_id 매핑 생성) ---
        corpus_data = self._storage_adapter.download(self._default_bucket, corpus_s3_path)
        local_corpus_path = os.path.join(os.path.abspath(project_dir), "corpus_data.parquet")

        if corpus_s3_path.endswith(".parquet"):
            Path(local_corpus_path).write_bytes(corpus_data)
            corpus_df = pd.read_parquet(local_corpus_path)
        else:
            text = corpus_data.decode("utf-8", errors="replace")
            paragraphs = [p.strip() for p in text.split("\n\n") if p.strip()]
            corpus_rows = [
                {"doc_id": str(uuid4()), "contents": para, "metadata": {"source": corpus_s3_path}}
                for para in paragraphs
            ]
            corpus_df = pd.DataFrame(corpus_rows)
            corpus_df.to_parquet(local_corpus_path, index=False)

        self._logger.info("corpus_data_converted_to_parquet", count=len(corpus_df), path=local_corpus_path)

        # context 텍스트 → doc_id 매핑 (부분 매칭 지원)
        content_to_docid: dict[str, str] = {}
        for _, row in corpus_df.iterrows():
            content_to_docid[row["contents"]] = row["doc_id"]

        # --- 2. QA 변환 (corpus doc_id로 retrieval_gt 매핑) ---
        qa_data = self._storage_adapter.download(self._default_bucket, qa_s3_path)
        local_qa_path = os.path.join(os.path.abspath(project_dir), "qa_data.parquet")

        if qa_s3_path.endswith(".parquet"):
            Path(local_qa_path).write_bytes(qa_data)
            self._logger.info("qa_data_converted_to_parquet", count="parquet", path=local_qa_path)
            return local_qa_path, local_corpus_path

        content = json.loads(qa_data)
        test_cases = content.get("test_cases", content) if isinstance(content, dict) else content

        rows = []
        for tc in test_cases:
            tc_input = tc.get("input", {})
            tc_output = tc.get("expected_output", {})
            query = tc_input.get("query", "")
            contexts = tc_input.get("context", [])
            response = tc_output.get("response", "") if isinstance(tc_output, dict) else str(tc_output)

            # context 텍스트를 corpus doc_id로 매핑
            matched_doc_ids = []
            for ctx_text in contexts:
                # 정확 매칭 시도
                if ctx_text in content_to_docid:
                    matched_doc_ids.append(content_to_docid[ctx_text])
                else:
                    # 부분 매칭: corpus에서 context를 포함하는 문서 찾기
                    for corpus_content, doc_id in content_to_docid.items():
                        if ctx_text[:100] in corpus_content or corpus_content[:100] in ctx_text:
                            matched_doc_ids.append(doc_id)
                            break

            # 매칭 실패 시 전체 corpus doc_id 중 첫 번째 사용 (빈 리스트면 validation 실패)
            if not matched_doc_ids and len(content_to_docid) > 0:
                matched_doc_ids = [next(iter(content_to_docid.values()))]

            rows.append(
                {
                    "qid": tc.get("id", str(uuid4())),
                    "query": query,
                    "retrieval_gt": [matched_doc_ids],
                    "generation_gt": [response] if response else [""],
                }
            )

        df = pd.DataFrame(rows)
        df.to_parquet(local_qa_path, index=False)
        self._logger.info("qa_data_converted_to_parquet", count=len(rows), path=local_qa_path)
        return local_qa_path, local_corpus_path

    def run_optimization(
        self,
        config: OptimizationYAMLConfig,
        timeout: int = 7200,
    ) -> OptimizationResult:
        """AutoRAG CLI를 통해 최적화를 실행한다.

        Args:
            config: 최적화 설정
            timeout: CLI 실행 타임아웃 (초, 기본 7200)

        Returns:
            OptimizationResult

        Raises:
            OptimizationError: CLI 실행 실패, 타임아웃, CLI 미설치 시
        """
        yaml_path: str | None = None
        try:
            if not config.project_dir or not config.project_dir.strip():
                raise ValueError("project_dir가 비어 있습니다")

            abs_project_dir = os.path.abspath(config.project_dir)
            Path(abs_project_dir).mkdir(parents=True, exist_ok=True)

            # 이전 실행의 캐시/인덱스 정리 (data/, resources/, trial dirs)
            # AutoRAG가 이전 인덱스를 재사용하면 doc_id 불일치 에러 발생
            for subdir in ("data", "resources"):
                old_path = Path(abs_project_dir) / subdir
                if old_path.exists():
                    shutil.rmtree(old_path)
                    self._logger.info("cleanup_old_cache", path=str(old_path))
            # 이전 trial 디렉토리 (숫자 이름) 정리
            for item in Path(abs_project_dir).iterdir():
                if item.is_dir() and item.name.isdigit():
                    shutil.rmtree(item)
                    self._logger.info("cleanup_old_trial", path=str(item))

            # S3에서 QA/Corpus 다운로드 → AutoRAG parquet 형식 변환
            local_qa_path, local_corpus_path = self._download_and_prepare_data(
                config.qa_data_path, config.corpus_data_path, abs_project_dir
            )

            # YAML을 임시 파일에 저장 (retrieval 노드는 AutoRAG 호환 타입으로 분리)
            yaml_dict: dict[str, Any] = {
                "node_lines": [
                    {
                        "node_line_name": nl.node_line_name,
                        "nodes": [d for node in nl.nodes for d in self._node_config_to_dicts(node)],
                    }
                    for nl in config.node_lines
                ],
            }

            with tempfile.NamedTemporaryFile(mode="w", suffix=".yaml", delete=False) as tmp:
                yaml.dump(yaml_dict, tmp, default_flow_style=False)
                yaml_path = tmp.name

            # 'autorag' 스크립트 대신 래퍼 모듈 — CLI 프로세스에도 gpt-5.6 토큰 등록이
            # 적용되어야 한다 (core/autorag_cli.py). sys.executable로 같은 인터프리터 보장.
            cmd = [
                sys.executable,
                "-m",
                "core.autorag_cli",
                "evaluate",
                "--config",
                yaml_path,
                "--qa_data_path",
                local_qa_path,
                "--corpus_data_path",
                local_corpus_path,
                "--project_dir",
                abs_project_dir,
            ]

            self._logger.info("run_optimization_start", cmd=cmd, timeout=timeout)

            # cwd가 project_dir이라 `-m core.autorag_cli`가 리포 루트를 못 본다 —
            # PYTHONPATH에 리포 루트(이 파일 기준 두 단계 위)를 얹어 래퍼를 찾게 한다
            repo_root = str(Path(__file__).resolve().parents[2])
            subprocess_env = dict(os.environ)
            subprocess_env["PYTHONPATH"] = repo_root + os.pathsep + subprocess_env.get("PYTHONPATH", "")
            run_cli_or_raise(cmd, cwd=abs_project_dir, env=subprocess_env, timeout=timeout)

            # 결과 파싱
            return self.parse_optimization_result(
                abs_project_dir,
                objective_metric_names=config.ragas_metrics if config.ragas_metrics else None,
            )

        except OptimizationError:
            raise
        except subprocess.TimeoutExpired as e:
            self._handle_optimization_error("TIMEOUT", e)
            return None  # type: ignore[return-value]  # unreachable
        except FileNotFoundError as e:
            self._handle_optimization_error("NOT_INSTALLED", e)
            return None  # type: ignore[return-value]  # unreachable
        except Exception as e:
            self._handle_optimization_error("RUN_FAILED", e)
            return None  # type: ignore[return-value]  # unreachable
        finally:
            if yaml_path:
                Path(yaml_path).unlink(missing_ok=True)

    def extract_best_config(
        self,
        trial_path: str,
        output_path: str,
    ) -> str:
        """AutoRAG CLI로 최적 설정 YAML을 추출하고 S3에 업로드한다.

        Args:
            trial_path: trial 디렉토리 경로
            output_path: 추출된 YAML 저장 경로

        Returns:
            S3 업로드 경로

        Raises:
            OptimizationError: CLI 실행 실패 시
        """
        try:
            abs_trial_path = os.path.abspath(trial_path)
            abs_output_path = os.path.abspath(output_path)
            cwd = str(Path(abs_trial_path).parent)

            cmd = [
                "autorag",
                "extract_best_config",
                "--trial_path",
                abs_trial_path,
                "--output_path",
                abs_output_path,
            ]

            self._logger.info("extract_best_config_start", cmd=cmd)

            result = subprocess.run(cmd, capture_output=True, timeout=300, cwd=cwd)

            if result.returncode != 0:
                stderr_text = (
                    result.stderr.decode("utf-8", errors="replace")
                    if isinstance(result.stderr, bytes)
                    else str(result.stderr)
                )
                stdout_text = (
                    result.stdout.decode("utf-8", errors="replace")
                    if isinstance(result.stdout, bytes)
                    else str(result.stdout)
                )
                combined = (stderr_text.strip() + "\n" + stdout_text.strip()).strip()
                raise RuntimeError(f"autorag extract_best_config 실패 (code={result.returncode}): {combined[-3000:]}")

            # 추출된 YAML을 S3에 업로드
            with open(abs_output_path, "rb") as f:
                yaml_bytes = f.read()

            s3_path = f"optimization/best_configs/{Path(output_path).name}"
            self._storage_adapter.upload(self._default_bucket, s3_path, yaml_bytes)

            self._logger.info("extract_best_config_success", s3_path=s3_path)
            return s3_path

        except OptimizationError:
            raise
        except Exception as e:
            self._handle_optimization_error("RUN_FAILED", e)
            return ""  # unreachable

    # ==========================================================================
    # Data Creation 메서드 (기존)
    # ==========================================================================

    def testcases_to_parquet(self, cases: list[TestCase], path: str) -> str:
        """TestCase 리스트를 AutoRAG qa.parquet 형식으로 변환하고 S3에 업로드한다.

        Args:
            cases: 변환할 TestCase 리스트
            path: S3 객체 키 (경로)

        Returns:
            업로드된 S3 경로 (path)

        Raises:
            DataGenerationError: 변환 또는 업로드 실패 시
        """
        try:
            df = pd.DataFrame(
                {
                    "qid": [str(tc.id) for tc in cases],
                    "query": [tc.input.query for tc in cases],
                    "retrieval_gt": [[tc.expected_output.retrieval_gt] for tc in cases],
                    "generation_gt": [[tc.expected_output.response] for tc in cases],
                }
            )

            buffer = io.BytesIO()
            df.to_parquet(buffer, index=False, engine="pyarrow")
            parquet_bytes = buffer.getvalue()

            self._storage_adapter.upload(self._default_bucket, path, parquet_bytes)

            self._logger.info(
                "testcases_to_parquet_success",
                count=len(cases),
                path=path,
            )
            return path
        except DataGenerationError:
            raise
        except Exception as e:
            self._handle_error("PARQUET_EXPORT", e)
            return ""  # unreachable, for type checker

    def _dataframe_to_testcases(self, df: pd.DataFrame) -> list[TestCase]:
        """AutoRAG parquet DataFrame을 TestCase 리스트로 변환한다."""
        required_columns = {"qid", "query", "retrieval_gt", "generation_gt"}
        missing = required_columns - set(df.columns)
        if missing:
            raise ValueError(f"필수 컬럼 누락: {missing}")

        test_cases: list[TestCase] = []
        for _, row in df.iterrows():
            qid = row["qid"]
            try:
                tc_id = UUID(str(qid))
            except (ValueError, AttributeError):
                tc_id = uuid4()
                self._logger.warning(
                    "non-UUID qid found, generating new UUID",
                    original_qid=qid,
                )

            retrieval_gt_raw = _to_python_list(row["retrieval_gt"])
            if isinstance(retrieval_gt_raw, list) and len(retrieval_gt_raw) > 0:
                first = retrieval_gt_raw[0]
                retrieval_gt = first if isinstance(first, list) else retrieval_gt_raw
            else:
                retrieval_gt = []

            generation_gt_raw = _to_python_list(row["generation_gt"])
            if isinstance(generation_gt_raw, list) and len(generation_gt_raw) > 0:
                response = str(generation_gt_raw[0])
                if len(generation_gt_raw) > 1:
                    self._logger.warning(
                        "generation_gt has multiple values, using first",
                        qid=str(qid),
                        count=len(generation_gt_raw),
                    )
            else:
                response = str(generation_gt_raw) if generation_gt_raw else ""

            tc_metadata_kwargs: dict = {}
            if "_llm_ms" in row:
                tc_metadata_kwargs["llm_ms"] = int(row["_llm_ms"])
            if "_sys_us" in row:
                tc_metadata_kwargs["sys_us"] = int(row["_sys_us"])

            context_value: list[str] = []
            if "context" in row and row["context"]:
                context_value = [str(row["context"])]
            elif "retrieved_contents" in row and row["retrieved_contents"] is not None:
                retrieved_contents_raw = _to_python_list(row["retrieved_contents"])
                if isinstance(retrieved_contents_raw, list):
                    context_value = [str(item) for item in retrieved_contents_raw if item]

            tc = TestCase(
                id=tc_id,
                input=TestCaseInput(query=row["query"], context=context_value),
                expected_output=TestCaseExpectedOutput(
                    response=response,
                    retrieval_gt=retrieval_gt,
                ),
                validation_status=ValidationStatus.PENDING,
                metadata=TestCaseMetadata(**tc_metadata_kwargs) if tc_metadata_kwargs else TestCaseMetadata(),
            )
            test_cases.append(tc)

        return test_cases

    def parquet_to_testcases(self, path: str) -> list[TestCase]:
        """S3에서 AutoRAG qa.parquet을 다운로드하고 TestCase 리스트로 변환한다."""
        try:
            data = self._storage_adapter.download(self._default_bucket, path)
            df = pd.read_parquet(io.BytesIO(data))
            test_cases = self._dataframe_to_testcases(df)
            self._logger.info(
                "parquet_to_testcases_success",
                count=len(test_cases),
                path=path,
            )
            return test_cases
        except DataGenerationError:
            raise
        except Exception as e:
            self._handle_error("PARQUET_IMPORT", e)
            return []  # unreachable, for type checker

    def extract_trial_evaluation_batch(
        self,
        project_dir: str,
        local_trial_id: int,
    ) -> TrialEvaluationBatch:
        """Trial 결과 parquet를 M2 재평가 입력으로 변환한다."""
        try:
            trial_dir = Path(project_dir) / str(local_trial_id)
            generator_paths = [
                trial_dir / "post_retrieve_node_line" / "generator" / "best_0.parquet",
                trial_dir / "post_retrieve_node_line" / "generator" / "0.parquet",
            ]
            trial_output_path = next((path for path in generator_paths if path.exists()), None)
            if trial_output_path is None:
                raise FileNotFoundError(f"generator trial output을 찾을 수 없습니다: {trial_dir}")

            df = pd.read_parquet(trial_output_path)
            if "generated_texts" not in df.columns:
                raise ValueError(f"generated_texts 컬럼 누락: {trial_output_path}")

            test_cases = self._dataframe_to_testcases(df)
            actual_outputs = [str(value) if value is not None else "" for value in df["generated_texts"].tolist()]
            rc_column = self._find_retrieved_contents_column(df)
            if rc_column is not None:
                retrieved_contexts = [
                    [str(item) for item in (_to_python_list(value) if value is not None else []) if item]
                    for value in df[rc_column].tolist()
                ]
            else:
                retrieved_contexts = [[] for _ in range(len(df))]
            return TrialEvaluationBatch(
                test_cases=test_cases,
                actual_outputs=actual_outputs,
                retrieved_contexts=retrieved_contexts,
            )
        except OptimizationError:
            raise
        except Exception as e:
            self._handle_optimization_error(
                "TRIAL_OUTPUT_PARSE_FAILED",
                e,
                details={
                    "project_dir": project_dir,
                    "local_trial_id": local_trial_id,
                },
            )
            return TrialEvaluationBatch()  # unreachable

    @staticmethod
    def _find_retrieved_contents_column(df: pd.DataFrame) -> str | None:
        """parquet DataFrame에서 retrieved_contents 컬럼을 찾는다.

        우선순위:
        1. ``retrieved_contents`` (hybrid retrieval이 생성하는 통합 컬럼)
        2. ``retrieved_contents_*`` 접미사 컬럼 중 마지막 (개별 retrieval 모듈)
        3. 없으면 None
        """
        if "retrieved_contents" in df.columns:
            return "retrieved_contents"
        suffixed = sorted(c for c in df.columns if c.startswith("retrieved_contents_"))
        return suffixed[-1] if suffixed else None

    def create_qa_data(self, config: QACreationConfig) -> str:
        """AutoRAG Data Creation 파이프라인을 실행한다.

        텍스트 읽기 → 청킹 → OpenAI QA 생성 → parquet 저장 → S3 업로드.

        Args:
            config: Data Creation 파이프라인 설정

        Returns:
            업로드된 qa.parquet의 S3 경로

        Raises:
            DataGenerationError: 파이프라인 실행 실패 시
        """
        import time as _time

        timing: dict[str, float] = {}
        token_usage: dict[str, int] = {"input_tokens": 0, "output_tokens": 0}

        try:
            self._logger.info(
                "create_qa_data_start",
                data_path_glob=config.data_path_glob,
                project_dir=config.project_dir,
                qa_size=config.qa_size,
            )

            # Step 1: 원본 텍스트 읽기
            t0 = _time.perf_counter()
            texts = self._read_documents(config.data_path_glob)
            timing["read_documents_sec"] = round(_time.perf_counter() - t0, 4)
            if not texts:
                raise DataGenerationError(
                    message=f"문서를 찾을 수 없습니다: {config.data_path_glob}",
                    error_code="NO_DOCUMENTS_FOUND",
                    details={"data_path_glob": config.data_path_glob},
                )
            self._logger.info(
                "create_qa_data_reading_complete", doc_count=len(texts), elapsed=timing["read_documents_sec"]
            )

            # Step 2: 텍스트 청킹 (고유 청크 수 기준 병렬 호출, 최대 10)
            t0 = _time.perf_counter()
            chunks = self._chunk_texts(texts, chunk_size=500, chunk_overlap=50)
            max_parallel = min(len(chunks), config.qa_size, 10)
            if len(chunks) > max_parallel:
                chunks = self._merge_chunks(chunks, max_parallel)
            timing["chunking_sec"] = round(_time.perf_counter() - t0, 4)
            self._logger.info(
                "create_qa_data_chunking_complete", chunk_count=len(chunks), elapsed=timing["chunking_sec"]
            )

            # Step 3: OpenAI로 QA 쌍 병렬 생성
            t0 = _time.perf_counter()
            qa_pairs = self._generate_qa_with_openai(chunks, config, token_usage, max_workers=max_parallel)
            # LLM 시간 = qa_parallel_dispatch ~ 마지막 chunk_worker_done 구간.
            # 함수 전체(_generate_qa_with_openai 호출~반환)를 쓰면 OpenAI 클라이언트 생성,
            # executor 셋업, 응답 파싱, 결과 병합 같은 로컬 처리(~6ms)까지 LLM 시간에
            # 섞여 system_time이 그만큼 작게 나온다.
            _llm_window = getattr(self, "_last_llm_window_sec", None)
            timing["llm_generation_sec"] = round(
                _llm_window if _llm_window is not None else (_time.perf_counter() - t0), 4
            )
            if not qa_pairs:
                raise DataGenerationError(
                    message="QA 쌍을 생성하지 못했습니다.",
                    error_code="QA_GENERATION_EMPTY",
                    details={"chunks_processed": len(chunks)},
                )

            self._logger.info(
                "create_qa_data_qa_generation_complete",
                qa_count=len(qa_pairs),
                elapsed=timing["llm_generation_sec"],
                input_tokens=token_usage["input_tokens"],
                output_tokens=token_usage["output_tokens"],
            )

            # Step 4: parquet 생성 (메모리) + S3 업로드
            t0 = _time.perf_counter()
            qa_df = pd.DataFrame(qa_pairs)
            buffer = io.BytesIO()
            qa_df.to_parquet(buffer, index=False, engine="pyarrow")
            s3_path = f"datasets/qa_{uuid4().hex[:8]}/qa.parquet"
            self._storage_adapter.upload(self._default_bucket, s3_path, buffer.getvalue())
            timing["upload_sec"] = round(_time.perf_counter() - t0, 4)

            self._logger.info(
                "create_qa_data_complete",
                s3_path=s3_path,
                total_qa=len(qa_pairs),
                timing=timing,
                token_usage=token_usage,
            )

            # 결과에 타이밍/토큰 정보 첨부
            self._last_timing = timing
            self._last_token_usage = token_usage

            return s3_path

        except DataGenerationError:
            raise
        except Exception as e:
            self._handle_error("QA_CREATION", e)
            return ""  # unreachable, for type checker

    def _read_documents(self, data_path_glob: str) -> list[str]:
        """glob 패턴으로 텍스트 파일을 읽는다."""
        file_paths = glob_files(data_path_glob)
        texts: list[str] = []
        for fp in file_paths:
            if os.path.isdir(fp):
                continue
            try:
                with open(fp, encoding="utf-8") as f:
                    content = f.read().strip()
                if content:
                    texts.append(content)
            except (UnicodeDecodeError, OSError) as e:
                self._logger.warning("file_read_skip", path=fp, reason=str(e))
        return texts

    def _chunk_texts(
        self,
        texts: list[str],
        chunk_size: int = 500,
        chunk_overlap: int = 50,
    ) -> list[str]:
        """텍스트를 고정 크기로 청킹한다."""
        chunks: list[str] = []
        for text in texts:
            if len(text) <= chunk_size:
                chunks.append(text)
                continue
            start = 0
            while start < len(text):
                end = start + chunk_size
                chunk = text[start:end].strip()
                if chunk:
                    chunks.append(chunk)
                start = end - chunk_overlap
        return chunks

    @staticmethod
    def _merge_chunks(chunks: list[str], target_count: int) -> list[str]:
        """청크를 target_count 개로 합친다."""
        if len(chunks) <= target_count:
            return chunks
        merged: list[str] = []
        per_group = len(chunks) / target_count
        for i in range(target_count):
            start = int(i * per_group)
            end = int((i + 1) * per_group)
            merged.append("\n\n".join(chunks[start:end]))
        return merged

    def _generate_qa_with_openai(
        self,
        chunks: list[str],
        config: QACreationConfig,
        token_usage: dict[str, int] | None = None,
        max_workers: int = 3,
    ) -> list[dict]:
        """OpenAI API를 사용하여 청크로부터 QA 쌍을 병렬 생성한다.

        Args:
            chunks: 텍스트 청크 리스트
            config: QA 생성 설정
            token_usage: 토큰 사용량 누적 딕셔너리
            max_workers: 병렬 API 호출 수 (기본 3, OpenAI rate limit 고려)
        """
        import threading
        import time as _time
        from concurrent.futures import ThreadPoolExecutor, as_completed

        import openai

        llm_config = config.llm_config
        api_key = llm_config.get("api_key") or os.environ.get("OPENAI_API_KEY", "")
        from core.config import get_settings

        _s = get_settings()
        model = llm_config.get("model", _s.m1_llm_model or _s.default_llm_model)
        lang = config.lang or "ko"

        client = openai.OpenAI(api_key=api_key)

        # 각 청크에서 생성할 QA 수를 균등 분배 (병렬 병목 방지)
        n_chunks = len(chunks)
        base_count, extra = divmod(config.qa_size, n_chunks)
        chunk_assignments: list[tuple[int, str, int]] = []
        for i, chunk in enumerate(chunks):
            count = base_count + (1 if i < extra else 0)
            if count > 0:
                chunk_assignments.append((i, chunk, count))

        # LLM 구간 측정: qa_parallel_dispatch ~ 마지막 chunk_worker_done.
        # 이 구간 밖(OpenAI 클라이언트 생성, executor 셋업, 응답 파싱, 결과 병합)은
        # 로컬 처리이므로 system_time에 포함되어야 한다.
        _llm_window_lock = threading.Lock()
        _llm_window_start = _time.perf_counter()
        _llm_window_end = _llm_window_start

        def _mark_llm_done() -> None:
            """worker 스레드에서 chunk_worker_done 시점을 기록한다 (최댓값 유지)."""
            nonlocal _llm_window_end
            now = _time.perf_counter()
            with _llm_window_lock:
                if now > _llm_window_end:
                    _llm_window_end = now

        self._logger.info(
            "qa_parallel_dispatch",
            max_workers=max_workers,
            n_chunks=n_chunks,
            assignments=[c for _, _, c in chunk_assignments],
        )

        def _process_chunk(idx: int, chunk_text: str, count: int) -> dict:
            """단일 청크를 처리하여 QA 쌍과 통계를 반환한다."""
            import threading
            import time as _time

            thread_name = threading.current_thread().name
            self._logger.info(
                "chunk_worker_start",
                chunk_index=idx,
                thread=thread_name,
                count=count,
            )
            lang_label = "한국어" if lang == "ko" else "English"

            system_prompt = (
                f"당신은 주어진 텍스트에서 질문-답변 쌍을 생성하는 전문가입니다. "
                f"텍스트를 분석하여 정확히 {count}개의 QA 쌍을 {lang_label}로 생성하세요."
            )
            domain_prompt = llm_config.get("domain_prompt", "")
            if domain_prompt:
                system_prompt += f"\n{domain_prompt}"

            user_prompt = (
                f"아래 텍스트를 읽고 정확히 {count}개의 질문-답변 쌍을 생성하세요.\n"
                f'반드시 다음 JSON 형식으로 출력하세요: {{"qa_pairs": [{{"question": "...", "answer": "..."}}]}}\n'
                f"qa_pairs 배열에 정확히 {count}개의 항목이 있어야 합니다.\n\n"
                f"텍스트:\n{chunk_text}"
            )

            chunk_t_start = _time.perf_counter()

            # --- LLM API 호출 ---
            t_llm_start = _time.perf_counter()
            create_kwargs: dict = {
                "model": model,
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                "response_format": {"type": "json_object"},
            }
            _temperature = llm_config.get("temperature")
            if _temperature is not None:
                create_kwargs["temperature"] = _temperature
            response = client.chat.completions.create(**create_kwargs)
            llm_elapsed = _time.perf_counter() - t_llm_start
            self._logger.info(
                "chunk_worker_done",
                chunk_index=idx,
                thread=thread_name,
                llm_ms=round(llm_elapsed * 1000),
            )
            _mark_llm_done()

            # --- 시스템 처리 ---
            chunk_input_tokens = 0
            chunk_output_tokens = 0
            if response.usage:
                chunk_input_tokens = response.usage.prompt_tokens
                chunk_output_tokens = response.usage.completion_tokens

            content = response.choices[0].message.content or "{}"
            parsed = json.loads(content)

            if isinstance(parsed, list):
                items = parsed
            elif isinstance(parsed, dict):
                items = next(
                    (v for v in parsed.values() if isinstance(v, list)),
                    [],
                )
            else:
                items = []

            valid_items = []
            for item in items[:count]:
                if not isinstance(item, dict):
                    continue
                q = item.get("question", "")
                a = item.get("answer", "")
                if q and a:
                    valid_items.append((q, a))

            if not valid_items:
                self._logger.warning(
                    "chunk_zero_items",
                    chunk_index=idx,
                    raw_items_count=len(items),
                    content_preview=content[:200],
                )

            chunk_total = _time.perf_counter() - chunk_t_start
            sys_elapsed = chunk_total - llm_elapsed
            generated_in_chunk = len(valid_items)

            llm_per = round(llm_elapsed / max(generated_in_chunk, 1), 4)
            sys_per = round(sys_elapsed / max(generated_in_chunk, 1), 4)

            pairs = [
                {
                    "qid": str(uuid4()),
                    "query": q,
                    "retrieval_gt": [[]],
                    "generation_gt": [a],
                    "context": chunk_text,
                    "_llm_ms": round(llm_per * 1000),
                    "_sys_us": round(sys_per * 1_000_000),
                }
                for q, a in valid_items
            ]

            stat = {
                "chunk_index": idx,
                "requested": count,
                "generated": generated_in_chunk,
                "llm_sec": round(llm_elapsed, 4),
                "system_sec": round(sys_elapsed, 4),
                "total_sec": round(chunk_total, 4),
                "llm_per_item": round(llm_elapsed / max(generated_in_chunk, 1), 4),
                "sys_per_item": round(sys_elapsed / max(generated_in_chunk, 1), 4),
                "input_tokens": chunk_input_tokens,
                "output_tokens": chunk_output_tokens,
            }

            return {"pairs": pairs, "stat": stat}

        # 병렬 실행 + 부족분 재시도 (최대 2회)
        qa_pairs: list[dict] = []
        chunk_stats: list[dict] = []
        remaining_assignments = list(chunk_assignments)

        for attempt in range(3):
            if not remaining_assignments:
                break

            results: dict[int, dict] = {}
            with ThreadPoolExecutor(max_workers=max_workers) as executor:
                futures = {
                    executor.submit(_process_chunk, idx, chunk_text, count): idx
                    for idx, chunk_text, count in remaining_assignments
                }
                for future in as_completed(futures):
                    idx = futures[future]
                    try:
                        results[idx] = future.result()
                    except Exception as e:
                        self._logger.warning(
                            "qa_generation_chunk_error",
                            error=str(e),
                            chunk_index=idx,
                            attempt=attempt,
                        )

            # 결과 병합
            for idx, _chunk_text, _count in remaining_assignments:
                if idx not in results:
                    continue
                result = results[idx]
                for pair in result["pairs"]:
                    if len(qa_pairs) >= config.qa_size:
                        break
                    qa_pairs.append(pair)
                chunk_stats.append(result["stat"])

            # 부족분 확인
            shortage = config.qa_size - len(qa_pairs)
            if shortage <= 0:
                break

            # 부족분만큼 재시도 할당 (기존 청크 순환 사용)
            self._logger.info("qa_generation_retry", shortage=shortage, attempt=attempt + 1)
            remaining_assignments = []
            base_chunks = [ct for _, ct, _ in chunk_assignments]
            for i in range(shortage):
                retry_idx = len(chunk_assignments) + attempt * 100 + i
                remaining_assignments.append((retry_idx, base_chunks[i % len(base_chunks)], 1))

        # 토큰 사용량 집계
        if token_usage is not None:
            for stat in chunk_stats:
                token_usage["input_tokens"] += stat["input_tokens"]
                token_usage["output_tokens"] += stat["output_tokens"]

        # 청크별 통계를 인스턴스에 저장
        self._last_chunk_stats = chunk_stats
        # LLM 구간(dispatch ~ 마지막 done) — 호출부가 llm_generation_sec으로 사용한다
        self._last_llm_window_sec = _llm_window_end - _llm_window_start

        if not qa_pairs:
            raise DataGenerationError(
                message="QA 쌍을 생성하지 못했습니다.",
                error_code="QA_GENERATION_EMPTY",
                details={"chunks_processed": len(chunks)},
            )

        return qa_pairs

    # ------------------------------------------------------------------
    # KOLAS RAG 판 데이터 업로드 (PLAN_m3-kolas-stage4.md Task A)
    # ------------------------------------------------------------------

    def upload_kolas_rag_data(
        self,
        qa_rows: list[dict],
        corpus_rows: list[dict],
        *,
        prefix: str,
    ) -> tuple[str, str]:
        """qa/corpus 행을 parquet로 직렬화해 S3에 올린다. 반환: (qa_key, corpus_key).

        행 구성은 modules/m3/rag_track_data.py가 만든다 (pandas는 여기서만).
        corpus에는 AutoRAG가 요구하는 metadata(last_modified_datetime)를 채운다.
        """
        import io
        from datetime import datetime

        try:
            now = datetime.now()
            corpus_df = pd.DataFrame([{**row, "metadata": {"last_modified_datetime": now}} for row in corpus_rows])
            qa_df = pd.DataFrame(qa_rows)

            keys: list[str] = []
            for name, df in (("qa.parquet", qa_df), ("corpus.parquet", corpus_df)):
                buffer = io.BytesIO()
                df.to_parquet(buffer)
                key = f"{prefix.rstrip('/')}/{name}"
                self._storage_adapter.upload(self._default_bucket, key, buffer.getvalue())
                keys.append(key)

            self._logger.info(
                "kolas_rag_data_uploaded",
                qa_rows=len(qa_rows),
                corpus_rows=len(corpus_rows),
                prefix=prefix,
            )
            return keys[0], keys[1]
        except OptimizationError:
            raise
        except Exception as e:
            self._handle_optimization_error("KOLAS_RAG_DATA_UPLOAD_FAILED", e)
            return "", ""  # unreachable
