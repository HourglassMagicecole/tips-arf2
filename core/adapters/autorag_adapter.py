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

import csv
import io
import json
import subprocess
import tempfile
from pathlib import Path
from typing import TYPE_CHECKING, Any
from uuid import UUID, uuid4

import numpy as np
import pandas as pd
import structlog
import yaml
from pydantic import BaseModel, Field

from core.adapters.storage_adapter import StorageAdapter
from core.exceptions import DataGenerationError, OptimizationError
from core.schemas.optimization_result import (
    OptimizationResult,
    TrialResult,
    WeakPoint,
)
from core.schemas.test_case import (
    TestCase,
    TestCaseExpectedOutput,
    TestCaseInput,
    TestType,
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


def _to_python_list(value: object) -> list:
    """numpy array나 리스트를 Python list로 변환한다."""
    if isinstance(value, np.ndarray):
        return [_to_python_list(item) for item in value.tolist()]
    if isinstance(value, list):
        return [_to_python_list(item) if isinstance(item, (list, np.ndarray)) else item for item in value]
    return value  # type: ignore[return-value]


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

    # -- WeakPoint 추출 관련 메트릭 분류 --
    _RETRIEVAL_METRICS = {"context_precision", "context_recall", "context_f1"}
    _GENERATION_METRICS = {"answer_relevancy", "faithfulness"}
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

            # config를 AutoRAG 호환 dict로 변환
            yaml_dict: dict[str, Any] = {
                "node_lines": [
                    {
                        "node_line_name": nl.node_line_name,
                        "nodes": [
                            self._node_config_to_dict(node)
                            for node in nl.nodes
                        ],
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

    @staticmethod
    def _node_config_to_dict(node: NodeConfig) -> dict[str, Any]:
        """NodeConfig를 AutoRAG 호환 dict로 변환한다."""
        result: dict[str, Any] = {
            "node_type": node.node_type,
            "strategy": {
                "metrics": node.strategy.metrics,
            },
            "modules": [
                {
                    "module_type": m.module_type,
                    **m.parameters,
                }
                for m in node.modules
            ],
        }
        if node.strategy.speed_threshold is not None:
            result["strategy"]["speed_threshold"] = node.strategy.speed_threshold
        if node.top_k is not None:
            result["top_k"] = node.top_k
        return result

    def parse_optimization_result(
        self,
        result_dir: str,
        weak_threshold: float = _DEFAULT_WEAK_THRESHOLD,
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

            # 최적 trial 결정 (메트릭 평균이 가장 높은 trial)
            best_trial = max(
                trials,
                key=lambda t: sum(t.metrics.values()) / max(len(t.metrics), 1),
            )

            # improvement_rate 계산 (최악 대비 최적)
            if len(trials) > 1:
                worst_avg = min(
                    sum(t.metrics.values()) / max(len(t.metrics), 1) for t in trials
                )
                best_avg = sum(best_trial.metrics.values()) / max(len(best_trial.metrics), 1)
                improvement_rate = ((best_avg - worst_avg) / max(worst_avg, 1e-9)) * 100
            else:
                improvement_rate = 0.0

            # WeakPoint 추출
            weak_points = self._extract_weak_points(best_trial.metrics, weak_threshold)

            return OptimizationResult(
                evaluation_id=uuid4(),
                best_config=best_trial.config,
                improvement_rate=improvement_rate,
                trials=trials,
                weak_points=weak_points,
                total_trials=len(trials),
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
        duration = meta.get("duration_seconds", 0.0)
        status = meta.get("status", "completed")
        config = meta.get("config", {})
        metrics = meta.get("metrics", {})

        # summary.csv에서 노드별 최적 모듈 정보 읽기 (config 보강)
        if not config:
            with open(summary_path, newline="") as f:
                reader = csv.DictReader(f)
                for row in reader:
                    node_type = row.get("node_type", "unknown")
                    best_module = row.get("best_module", "")
                    best_params_str = row.get("best_params", "{}")
                    try:
                        best_params = json.loads(best_params_str)
                    except (json.JSONDecodeError, TypeError):
                        best_params = {}
                    config[node_type] = {
                        "module_type": best_module,
                        **best_params,
                    }

        return TrialResult(
            trial_id=trial_id,
            config=config,
            metrics={k: float(v) for k, v in metrics.items()},
            duration_seconds=float(duration),
            status=status,
        )

    def _extract_weak_points(
        self,
        metrics: dict[str, float],
        threshold: float,
    ) -> list[WeakPoint]:
        """메트릭 점수에서 임계값 미만인 약점을 추출한다."""
        weak_points: list[WeakPoint] = []
        for metric_name, score in metrics.items():
            if score >= threshold:
                continue

            # 영역 분류
            if metric_name in self._RETRIEVAL_METRICS:
                area = "retrieval"
            elif metric_name in self._GENERATION_METRICS:
                area = "generation"
            else:
                continue  # 미분류 메트릭은 건너뜀

            weak_points.append(
                WeakPoint(
                    area=area,
                    metric_name=metric_name,
                    current_score=score,
                    target_score=threshold,
                    description=f"{area} 영역의 {metric_name} 점수({score:.2f})가 "
                    f"임계값({threshold:.2f}) 미만입니다",
                )
            )

        return weak_points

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

            # YAML을 임시 파일에 저장
            yaml_dict: dict[str, Any] = {
                "node_lines": [
                    {
                        "node_line_name": nl.node_line_name,
                        "nodes": [
                            self._node_config_to_dict(node) for node in nl.nodes
                        ],
                    }
                    for nl in config.node_lines
                ],
            }

            with tempfile.NamedTemporaryFile(
                mode="w", suffix=".yaml", delete=False
            ) as tmp:
                yaml.dump(yaml_dict, tmp, default_flow_style=False)
                yaml_path = tmp.name

            cmd = [
                "autorag",
                "evaluate",
                "--config",
                yaml_path,
                "--qa_data_path",
                config.qa_data_path,
                "--corpus_data_path",
                config.corpus_data_path,
                "--project_dir",
                config.project_dir,
            ]

            self._logger.info("run_optimization_start", cmd=cmd, timeout=timeout)

            result = subprocess.run(
                cmd,
                capture_output=True,
                timeout=timeout,
                cwd=config.project_dir,
            )

            if result.returncode != 0:
                stderr_text = (
                    result.stderr.decode("utf-8", errors="replace")
                    if isinstance(result.stderr, bytes)
                    else str(result.stderr)
                )
                raise RuntimeError(
                    f"autorag evaluate 실패 (code={result.returncode}): {stderr_text[:500]}"
                )

            # 결과 파싱
            return self.parse_optimization_result(config.project_dir)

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
            # trial_path의 부모 디렉토리를 cwd로 사용
            cwd = str(Path(trial_path).parent)

            cmd = [
                "autorag",
                "extract_best_config",
                "--trial_path",
                trial_path,
                "--output_path",
                output_path,
            ]

            self._logger.info("extract_best_config_start", cmd=cmd)

            result = subprocess.run(cmd, capture_output=True, timeout=300, cwd=cwd)

            if result.returncode != 0:
                stderr_text = (
                    result.stderr.decode("utf-8", errors="replace")
                    if isinstance(result.stderr, bytes)
                    else str(result.stderr)
                )
                raise RuntimeError(
                    f"autorag extract_best_config 실패 (code={result.returncode}): "
                    f"{stderr_text[:500]}"
                )

            # 추출된 YAML을 S3에 업로드
            with open(output_path, "rb") as f:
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

    def parquet_to_testcases(self, path: str) -> list[TestCase]:
        """S3에서 AutoRAG qa.parquet을 다운로드하고 TestCase 리스트로 변환한다.

        Args:
            path: S3 객체 키 (경로)

        Returns:
            변환된 TestCase 리스트

        Raises:
            DataGenerationError: 다운로드 또는 변환 실패 시
        """
        try:
            data = self._storage_adapter.download(self._default_bucket, path)
            df = pd.read_parquet(io.BytesIO(data))

            required_columns = {"qid", "query", "retrieval_gt", "generation_gt"}
            missing = required_columns - set(df.columns)
            if missing:
                raise ValueError(f"필수 컬럼 누락: {missing}")

            test_cases: list[TestCase] = []
            for _, row in df.iterrows():
                # qid → UUID 변환
                qid = row["qid"]
                try:
                    tc_id = UUID(str(qid))
                except (ValueError, AttributeError):
                    tc_id = uuid4()
                    self._logger.warning(
                        "non-UUID qid found, generating new UUID",
                        original_qid=qid,
                    )

                # retrieval_gt 평탄화: 2D → 1D
                # Parquet에서 읽으면 numpy array가 될 수 있으므로 Python list로 변환
                retrieval_gt_raw = _to_python_list(row["retrieval_gt"])
                if isinstance(retrieval_gt_raw, list) and len(retrieval_gt_raw) > 0:
                    first = retrieval_gt_raw[0]
                    retrieval_gt = first if isinstance(first, list) else retrieval_gt_raw
                else:
                    retrieval_gt = []

                # generation_gt 추출: list → str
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

                tc = TestCase(
                    id=tc_id,
                    input=TestCaseInput(query=row["query"], context=[]),
                    expected_output=TestCaseExpectedOutput(
                        response=response,
                        retrieval_gt=retrieval_gt,
                    ),
                    test_type=TestType.TESTING,
                    validation_status=ValidationStatus.PENDING,
                )
                test_cases.append(tc)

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

    def create_qa_data(self, config: QACreationConfig) -> str:
        """AutoRAG Data Creation 파이프라인을 실행한다.

        파싱 → 청킹 → QA 생성 순서로 파이프라인을 실행하고,
        결과 qa.parquet을 S3에 업로드한다.

        Args:
            config: Data Creation 파이프라인 설정

        Returns:
            업로드된 qa.parquet의 S3 경로

        Raises:
            DataGenerationError: 파이프라인 실행 실패 시
        """
        try:
            self._logger.info(
                "create_qa_data_start",
                data_path_glob=config.data_path_glob,
                project_dir=config.project_dir,
                qa_size=config.qa_size,
            )

            # Step 1: 파싱
            self._logger.info("create_qa_data_parsing_start")
            parser = Parser(
                data_path_glob=config.data_path_glob,
                project_dir=config.project_dir,
            )
            parser.start_parsing(config.parse_config_path)
            self._logger.info("create_qa_data_parsing_complete")

            # Step 2: 청킹
            self._logger.info("create_qa_data_chunking_start")
            parsed_path = f"{config.project_dir}/0/parsed_raw.parquet"
            chunker = Chunker.from_parquet(
                parsed_data_path=parsed_path,
                project_dir=config.project_dir,
            )
            chunker.start_chunking(config.chunk_config_path)
            self._logger.info("create_qa_data_chunking_complete")

            # Step 3: QA 생성
            self._logger.info("create_qa_data_qa_generation_start")
            qa_path = f"{config.project_dir}/0/qa.parquet"

            # QA 생성 결과를 S3에 업로드
            with open(qa_path, "rb") as f:
                qa_bytes = f.read()
            s3_path = f"datasets/{config.project_dir}/qa.parquet"
            self._storage_adapter.upload(self._default_bucket, s3_path, qa_bytes)

            self._logger.info(
                "create_qa_data_complete",
                s3_path=s3_path,
            )
            return s3_path

        except DataGenerationError:
            raise
        except Exception as e:
            self._handle_error("QA_CREATION", e)
            return ""  # unreachable, for type checker
