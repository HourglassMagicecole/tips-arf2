"""M3 최적화 핵심 비즈니스 로직.

사용 규칙:
    - 외부 라이브러리 직접 import 금지 — AutoRAGAdapter 경유
    - 모든 예외는 OptimizationError로 변환
    - modules/m2/ import 절대 금지 — EvaluationResult는 core/schemas/에서 import
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from itertools import product
from pathlib import Path
from uuid import UUID, uuid4

import structlog
import yaml

from core.adapters.autorag_adapter import AutoRAGAdapter, ModuleConfig, OptimizationYAMLConfig
from core.adapters.storage_adapter import StorageAdapter
from core.exceptions import OptimizationError
from core.schemas.evaluation_result import EvaluationResult
from core.schemas.optimization_result import OptimizationResult, SuggestedTestCase, TrialResult, WeakPoint
from modules.m3.analyzer import M3Analyzer
from modules.m3.pipeline_config import PipelineConfigBuilder
from modules.m3.pipeline_registry import MetricRegistry, ModuleInfo, PipelineNodeRegistry
from modules.m3.schemas import (
    ModuleSelection,
    NodeSelection,
    OptConfigExportRequest,
    OptConfigExportResponse,
    OptConfigImportRequest,
    OptConfigImportResponse,
    OptConfigListItem,
    OptConfigSaveResponse,
    OptimizationConfigYAML,
    PipelineConfigRequest,
    PipelineRegistryResponse,
    TransferFeedbackRequest,
    TransferFeedbackResponse,
)


class M3Service:
    """M3 최적화 핵심 비즈니스 로직.

    사용 규칙:
        - 외부 라이브러리 직접 import 금지 — AutoRAGAdapter 경유
        - 모든 예외는 OptimizationError로 변환
    """

    _M3_TO_M2_BASELINE_METRIC_MAP: dict[str, str] = {
        "retrieval_precision": "context_precision",
        "retrieval_recall": "context_recall",
        "retrieval_f1": "context_f1",
        "retrieval_ndcg": "ndcg",
        "context_precision": "context_precision",
        "context_recall": "context_recall",
        "context_f1": "context_f1",
        "ndcg": "ndcg",
        "answer_relevancy": "answer_relevancy",
        "faithfulness": "faithfulness",
    }

    @dataclass(frozen=True)
    class _PipelineContractViolation:
        """실행 전 차단할 파이프라인 계약 위반 정보."""

        error_code: str
        message: str
        details: dict[str, object] = field(default_factory=dict)

    def __init__(
        self,
        autorag_adapter: AutoRAGAdapter,
        storage_adapter: StorageAdapter,
        analyzer: M3Analyzer,
    ) -> None:
        self._autorag_adapter = autorag_adapter
        self._storage_adapter = storage_adapter
        self._analyzer = analyzer
        self._logger = structlog.get_logger(__name__)

    def analyze_targets(
        self,
        results: list[EvaluationResult],
        threshold: float | None = None,
    ) -> tuple[list[WeakPoint], list[SuggestedTestCase]]:
        """평가 결과에서 최적화 대상을 분석한다.

        M3Analyzer.identify_optimization_targets에 위임한다.

        Args:
            results: EvaluationResult 리스트
            threshold: 약점 판정 임계값 (None이면 analyzer 기본값 사용)

        Returns:
            (WeakPoint 리스트, SuggestedTestCase 리스트) 튜플

        Raises:
            OptimizationError: 분석 실패 시
        """
        try:
            return self._analyzer.identify_optimization_targets(results, threshold=threshold)
        except OptimizationError:
            raise
        except Exception as e:
            raise OptimizationError(
                message=f"최적화 대상 분석 실패: {e}",
                error_code="M3_ANALYZE_TARGETS_FAILED",
                details={"original_error": str(e)},
            ) from e

    def build_transfer_feedback_request(
        self,
        *,
        optimization_run_id: UUID | str,
        result: OptimizationResult,
        experiment_id: UUID | None = None,
        template_id: UUID | None = None,
        seed_data_path: str | None = None,
    ) -> TransferFeedbackRequest:
        """완료된 OptimizationResult에서 M1 전달용 payload를 재구성한다."""
        try:
            return TransferFeedbackRequest(
                optimization_run_id=optimization_run_id,
                weak_points=list(result.weak_points),
                suggested_testcases=list(result.suggested_testcases),
                experiment_id=experiment_id,
                template_id=template_id,
                seed_data_path=seed_data_path,
            )
        except Exception as e:
            raise OptimizationError(
                message=f"피드백 요청 구성 실패: {e}",
                error_code="TRANSFER_FEEDBACK_REQUEST_BUILD_FAILED",
                details={
                    "optimization_run_id": str(optimization_run_id),
                    "original_error": str(e),
                },
            ) from e

    def get_pipeline_registry(self) -> PipelineRegistryResponse:
        """8개 노드별 모듈 목록과 3개 카테고리 지표 목록을 반환한다.

        Returns:
            PipelineRegistryResponse (노드별 ModuleInfo + 카테고리별 지표)
        """
        nodes: dict[str, list[ModuleInfo]] = {}
        for node_type in PipelineNodeRegistry.get_all_node_types():
            module_infos = []
            for module_type in PipelineNodeRegistry.get_available_modules(node_type):
                module_info = PipelineNodeRegistry.get_module_info(node_type, module_type)
                missing_env_vars = self._get_missing_module_env_vars(
                    node_type=node_type,
                    module_type=module_type,
                    parameters={},
                )
                module_infos.append(
                    module_info.model_copy(
                        update={
                            "required_env_vars": self._get_required_env_vars(node_type, module_type),
                            "missing_env_vars": missing_env_vars,
                            "is_available": not missing_env_vars,
                        }
                    )
                )
            nodes[node_type] = module_infos

        metrics: dict[str, list[str]] = {}
        for category in MetricRegistry.get_all_categories():
            metrics[category] = MetricRegistry.get_metrics_by_category(category)

        return PipelineRegistryResponse(
            nodes=nodes,
            metrics=metrics,
            baseline_metrics=MetricRegistry.get_baseline_comparable_metrics(),
        )

    @staticmethod
    def _get_required_env_vars(node_type: str, module_type: str) -> list[str]:
        """모듈 실행에 필요한 환경변수 이름 목록을 반환한다."""
        env_groups = PipelineNodeRegistry.get_module_env_requirements(node_type, module_type)
        return [env_name for group in env_groups for env_name in group]

    @staticmethod
    def _get_missing_module_env_vars(
        node_type: str,
        module_type: str,
        parameters: dict[str, object],
    ) -> list[str]:
        """현재 환경에서 부족한 모듈 환경변수 목록을 반환한다."""
        raw_api_key = parameters.get("api_key")
        if isinstance(raw_api_key, str) and raw_api_key.strip():
            return []

        env_groups = PipelineNodeRegistry.get_module_env_requirements(node_type, module_type)
        missing: list[str] = []
        for group in env_groups:
            if any(os.getenv(env_name, "").strip() for env_name in group):
                continue
            missing.append(group[0])
        return missing

    def _is_module_selection_available(
        self,
        node_type: str,
        module_selection: ModuleSelection,
    ) -> bool:
        """선택한 모듈이 현재 환경에서 실행 가능한지 판정한다."""
        return not self._get_missing_module_env_vars(
            node_type=node_type,
            module_type=module_selection.module_type,
            parameters=module_selection.parameters,
        )

    @staticmethod
    def _get_active_node_types(config_request: PipelineConfigRequest) -> set[str]:
        """요청에 포함된 활성 노드 타입 집합을 반환한다."""
        return set(M3Service._normalize_selected_modules(config_request))

    @staticmethod
    def _normalize_selected_modules(config_request: PipelineConfigRequest) -> dict[str, set[str]]:
        """요청에 포함된 노드별 모듈 타입을 정규화해 반환한다."""
        normalized: dict[str, set[str]] = {}
        for node_selection in config_request.nodes:
            selected_modules = {
                PipelineNodeRegistry.normalize_module_type(node_selection.node_type, module.module_type.strip())
                for module in node_selection.modules
                if module.module_type.strip()
            }
            if selected_modules:
                normalized[node_selection.node_type] = selected_modules
        return normalized

    @classmethod
    def _collect_pipeline_contract_violations(
        cls,
        config_request: PipelineConfigRequest,
    ) -> list[_PipelineContractViolation]:
        """현재 요청이 위반한 실행 계약 목록을 수집한다."""
        violations: list[M3Service._PipelineContractViolation] = []
        for node_selection in config_request.nodes:
            valid_module_types = [
                module.module_type.strip() for module in node_selection.modules if module.module_type.strip()
            ]
            if not valid_module_types:
                violations.append(
                    cls._PipelineContractViolation(
                        error_code="EMPTY_NODE_SELECTION",
                        message=f"{node_selection.node_type} 노드에 최소 1개 모듈을 선택하세요.",
                        details={
                            "node_type": node_selection.node_type,
                            "selected_module_count": len(node_selection.modules),
                        },
                    )
                )

        node_modules = cls._normalize_selected_modules(config_request)
        active_node_types = set(node_modules)

        if "generator" in active_node_types and "prompt_maker" not in active_node_types:
            violations.append(
                cls._PipelineContractViolation(
                    error_code="MISSING_UPSTREAM_NODE",
                    message="generator를 사용하려면 prompt_maker 노드를 함께 선택하세요.",
                    details={
                        "node_type": "generator",
                        "required_node_types": ["prompt_maker"],
                        "selected_node_types": sorted(active_node_types),
                    },
                )
            )

        retrieval_modules = node_modules.get("retrieval", set())
        hybrid_modules = retrieval_modules & {"hybrid_rrf", "hybrid_cc"}
        if hybrid_modules:
            missing_retrieval_modules = sorted({"bm25", "vectordb"} - retrieval_modules)
            if missing_retrieval_modules:
                hybrid_list = sorted(hybrid_modules)
                violations.append(
                    cls._PipelineContractViolation(
                        error_code="INVALID_PIPELINE_COMBINATION",
                        message=(
                            f"{', '.join(hybrid_list)}를 사용하려면 "
                            "retrieval 노드에서 bm25와 vectordb를 함께 선택해야 합니다."
                        ),
                        details={
                            "node_type": "retrieval",
                            "module_types": hybrid_list,
                            "required_module_types": ["bm25", "vectordb"],
                            "missing_module_types": missing_retrieval_modules,
                            "selected_module_types": sorted(retrieval_modules),
                        },
                    )
                )

        post_retrieve_node_types = sorted(
            active_node_types & {"passage_augmenter", "passage_reranker", "passage_filter", "passage_compressor"}
        )
        if post_retrieve_node_types and not hybrid_modules:
            violations.append(
                cls._PipelineContractViolation(
                    error_code="UNSUPPORTED_AUTORAG_COMBINATION",
                    message=(
                        f"{', '.join(post_retrieve_node_types)} 노드를 사용하려면 "
                        "retrieval 노드에 hybrid_rrf 또는 hybrid_cc를 포함해야 합니다."
                    ),
                    details={
                        "node_types": post_retrieve_node_types,
                        "required_retrieval_modules": ["hybrid_rrf", "hybrid_cc"],
                        "selected_retrieval_modules": sorted(retrieval_modules),
                    },
                )
            )

        return violations

    @staticmethod
    def _get_internal_generation_metric_names(selected_metrics: list[str]) -> set[str]:
        """AutoRAG 생성 노드에 직접 전달되는 내부 메트릭 집합을 반환한다."""
        return set(selected_metrics) & (
            set(MetricRegistry.get_metrics_by_category("generation"))
            | set(MetricRegistry.get_metrics_by_category("token"))
        )

    def validate_optimization_request(
        self,
        config_request: PipelineConfigRequest,
        objective_metrics: list[str] | None = None,
    ) -> None:
        """최적화 실행 전에 런타임 요구사항을 검증한다."""
        contract_violations = self._collect_pipeline_contract_violations(config_request)
        if contract_violations:
            primary_violation = contract_violations[0]
            raise OptimizationError(
                message=primary_violation.message,
                error_code=primary_violation.error_code,
                details={
                    **primary_violation.details,
                    "violations": [
                        {
                            "error_code": violation.error_code,
                            "message": violation.message,
                            "details": violation.details,
                        }
                        for violation in contract_violations
                    ],
                },
            )

        active_node_types = self._get_active_node_types(config_request)
        internal_generation_metrics = self._get_internal_generation_metric_names(config_request.metrics)

        if active_node_types & {"prompt_maker", "generator"} and not internal_generation_metrics:
            raise OptimizationError(
                message=(
                    "prompt_maker/generator 노드를 포함하면 "
                    "AutoRAG 내부 탐색용 generation 또는 token 메트릭을 최소 1개 선택해야 합니다."
                ),
                error_code="GENERATION_METRIC_REQUIRED",
                details={
                    "active_nodes": sorted(active_node_types),
                    "selected_metrics": list(config_request.metrics),
                },
            )

        selected_objective_metrics = list(dict.fromkeys(objective_metrics or []))
        if selected_objective_metrics and "generator" not in active_node_types:
            raise OptimizationError(
                message="M2 기준 재평가를 사용하려면 generator 노드가 필요합니다.",
                error_code="GENERATOR_REQUIRED_FOR_M2_OBJECTIVE",
                details={"objective_metrics": selected_objective_metrics},
            )

    def _build_yaml_config(
        self,
        config_request: PipelineConfigRequest,
    ) -> OptimizationYAMLConfig:
        """PipelineConfigRequest로부터 OptimizationYAMLConfig를 빌드한다.

        run_optimization()과 create_pipeline_config()에서 공유하는 빌더 로직을 통합한다.

        Args:
            config_request: 파이프라인 구성 요청

        Returns:
            OptimizationYAMLConfig

        Raises:
            OptimizationError: 빌더 설정 또는 빌드 실패 시
        """
        builder = PipelineConfigBuilder()
        for node_selection in config_request.nodes:
            builder.add_node(node_selection.node_type)
            for module_sel in node_selection.modules:
                # 사용자 파라미터가 없으면 레지스트리 기본값 사용
                params = dict(module_sel.parameters)
                if not params:
                    from modules.m3.pipeline_registry import PipelineNodeRegistry

                    info = PipelineNodeRegistry.get_module_info(node_selection.node_type, module_sel.module_type)
                    params = dict(info.default_parameters)
                builder.add_module(
                    node_selection.node_type,
                    ModuleConfig(
                        module_type=module_sel.module_type,
                        parameters=params,
                    ),
                )
        builder.set_metrics(config_request.metrics)
        builder.set_project_config(
            project_dir=config_request.project_dir,
            qa_data_path=config_request.qa_data_path,
            corpus_data_path=config_request.corpus_data_path,
        )
        if config_request.speed_threshold is not None or config_request.top_k is not None:
            builder.set_strategy_options(
                speed_threshold=config_request.speed_threshold,
                top_k=config_request.top_k,
            )
        return builder.build()

    def _build_execution_request(
        self,
        config_request: PipelineConfigRequest,
    ) -> PipelineConfigRequest:
        """실행 가능한 모듈만 남긴 단일 AutoRAG 탐색 요청을 만든다."""
        executable_nodes: list[NodeSelection] = []
        for node_selection in config_request.nodes:
            available_modules = [
                module_selection.model_copy(deep=True)
                for module_selection in node_selection.modules
                if self._is_module_selection_available(node_selection.node_type, module_selection)
            ]
            if not available_modules:
                continue
            executable_nodes.append(
                node_selection.model_copy(
                    update={"modules": available_modules},
                    deep=True,
                )
            )

        if executable_nodes:
            return config_request.model_copy(update={"nodes": executable_nodes}, deep=True)

        unavailable_modules = self._collect_unavailable_modules(config_request)
        raise OptimizationError(
            message=(
                "실행 가능한 파이프라인 조합이 없습니다. "
                "외부 API 키가 없는 모듈이 선택되었거나 현재 환경에서 실행할 수 없는 모듈만 남아 있습니다."
            ),
            error_code="NO_PIPELINE_COMBINATIONS",
            details={
                "project_dir": config_request.project_dir,
                "unavailable_modules": unavailable_modules,
            },
        )

    def _resolve_module_selection(
        self,
        node_type: str,
        module_selection: ModuleSelection,
    ) -> ModuleSelection:
        """모듈 선택을 정규화하고 기본 파라미터를 채운다."""
        normalized_module_type = PipelineNodeRegistry.normalize_module_type(node_type, module_selection.module_type)
        parameters = dict(module_selection.parameters)
        if not parameters:
            parameters = dict(
                PipelineNodeRegistry.get_module_info(node_type, normalized_module_type).default_parameters
            )
        return ModuleSelection(module_type=normalized_module_type, parameters=parameters)

    def _expand_node_candidates(
        self,
        node_selection: NodeSelection,
    ) -> list[list[ModuleSelection]]:
        """노드별 후보를 실행 가능한 조합 단위로 확장한다."""
        resolved_modules = [
            self._resolve_module_selection(node_selection.node_type, module_selection)
            for module_selection in node_selection.modules
            if self._is_module_selection_available(node_selection.node_type, module_selection)
        ]
        if not resolved_modules:
            return []

        if node_selection.node_type != "retrieval":
            return [[module_selection] for module_selection in resolved_modules]

        module_lookup = {module.module_type: module for module in resolved_modules}
        candidate_groups: list[list[ModuleSelection]] = []
        seen_signatures: set[str] = set()

        for selected_module in resolved_modules:
            expanded_module_types = PipelineNodeRegistry.expand_node_modules(
                node_selection.node_type,
                [selected_module.module_type],
            )
            candidate_modules: list[ModuleSelection] = []
            for module_type in expanded_module_types:
                existing_module = module_lookup.get(module_type)
                if existing_module is not None:
                    candidate_modules.append(existing_module)
                    continue

                candidate_modules.append(
                    self._resolve_module_selection(
                        node_selection.node_type,
                        ModuleSelection(module_type=module_type, parameters={}),
                    )
                )

            signature = json.dumps(
                [
                    {
                        "module_type": module.module_type,
                        "parameters": module.parameters,
                    }
                    for module in candidate_modules
                ],
                sort_keys=True,
                ensure_ascii=False,
            )
            if signature in seen_signatures:
                continue

            seen_signatures.add(signature)
            candidate_groups.append(candidate_modules)

        return candidate_groups

    def _build_combination_requests(
        self,
        config_request: PipelineConfigRequest,
    ) -> list[PipelineConfigRequest]:
        """선택한 후보를 전체 파이프라인 조합으로 펼친다."""
        node_candidates: list[tuple[str, list[list[ModuleSelection]]]] = []
        for node_selection in config_request.nodes:
            candidates = self._expand_node_candidates(node_selection)
            if not candidates:
                continue
            node_candidates.append((node_selection.node_type, candidates))

        if not node_candidates:
            return []

        combination_requests: list[PipelineConfigRequest] = []
        base_project_dir = Path(config_request.project_dir)

        for combination_index, combination in enumerate(
            product(*(candidates for _, candidates in node_candidates)),
        ):
            combo_nodes = [
                NodeSelection(
                    node_type=node_type,
                    modules=[module.model_copy(deep=True) for module in modules],
                )
                for (node_type, _), modules in zip(node_candidates, combination, strict=False)
            ]
            if not self._is_supported_pipeline_combination(combo_nodes):
                continue
            combination_requests.append(
                config_request.model_copy(
                    update={
                        "nodes": combo_nodes,
                        "project_dir": str(base_project_dir / f"trial_{combination_index}"),
                    }
                )
            )

        return combination_requests

    def _collect_unavailable_modules(self, config_request: PipelineConfigRequest) -> dict[str, list[str]]:
        """현재 환경에서 실행할 수 없는 선택 모듈 목록을 수집한다."""
        unavailable: dict[str, list[str]] = {}
        for node_selection in config_request.nodes:
            for module_selection in node_selection.modules:
                missing_env_vars = self._get_missing_module_env_vars(
                    node_type=node_selection.node_type,
                    module_type=module_selection.module_type,
                    parameters=module_selection.parameters,
                )
                if not missing_env_vars:
                    continue
                unavailable.setdefault(node_selection.node_type, []).append(
                    f"{module_selection.module_type} ({', '.join(missing_env_vars)})"
                )
        return unavailable

    @staticmethod
    def _is_supported_pipeline_combination(nodes: list[NodeSelection]) -> bool:
        """현재 AutoRAG 버전에서 안전하게 실행 가능한 조합인지 판정한다."""
        node_map = {node.node_type: node for node in nodes}
        retrieval_node = node_map.get("retrieval")
        if retrieval_node is None:
            return False

        retrieval_modules = {module.module_type for module in retrieval_node.modules}
        has_post_retrieve_drop_bug_nodes = any(
            node_type in node_map for node_type in ("passage_augmenter", "passage_reranker", "passage_filter")
        )
        return not (
            has_post_retrieve_drop_bug_nodes and not retrieval_modules.intersection({"hybrid_rrf", "hybrid_cc"})
        )

    @classmethod
    def _resolve_objective_metric_names(cls, selected_metrics: list[str] | None) -> list[str]:
        """최적 Trial 선택과 headline 계산에 사용할 기준 메트릭 목록을 결정한다."""
        if not selected_metrics:
            return []

        comparable_metrics = MetricRegistry.get_baseline_comparable_metrics(selected_metrics)
        if comparable_metrics:
            return comparable_metrics
        return list(selected_metrics)

    @classmethod
    def _average_metric_score(
        cls,
        metrics: dict[str, float],
        metric_names: list[str] | None = None,
    ) -> float:
        """지정한 메트릭 집합의 평균 점수를 계산한다."""
        if not metrics:
            return 0.0

        if metric_names:
            filtered_scores = [score for name, score in metrics.items() if name in set(metric_names)]
        else:
            filtered_scores = list(metrics.values())

        if not filtered_scores:
            return 0.0
        return sum(filtered_scores) / len(filtered_scores)

    @staticmethod
    def _has_metric_coverage(
        metrics: dict[str, float],
        metric_names: list[str] | None = None,
    ) -> bool:
        """지정한 메트릭 집합 중 실제로 포함된 항목이 있는지 확인한다."""
        if not metrics:
            return False
        if not metric_names:
            return True
        metric_name_set = set(metric_names)
        return any(name in metric_name_set for name in metrics)

    @classmethod
    def _select_best_trial(
        cls,
        trials: list[TrialResult],
        *,
        objective_metric_names: list[str] | None = None,
        fallback_best_trial_id: int | None = None,
    ) -> TrialResult:
        """서비스 기준으로 최적 Trial을 다시 선택한다."""
        if not trials:
            raise OptimizationError(
                message="실행된 Trial 결과가 없습니다",
                error_code="NO_OPTIMIZATION_TRIALS",
                details={},
            )

        comparable_trials = [
            trial for trial in trials if cls._has_metric_coverage(trial.metrics, objective_metric_names)
        ]
        if comparable_trials:
            return max(
                comparable_trials,
                key=lambda trial: cls._average_metric_score(trial.metrics, objective_metric_names),
            )

        if fallback_best_trial_id is not None:
            fallback_trial = next((trial for trial in trials if trial.trial_id == fallback_best_trial_id), None)
            if fallback_trial is not None:
                return fallback_trial

        return max(trials, key=lambda trial: cls._average_metric_score(trial.metrics))

    @staticmethod
    def _coerce_metric_value(value: object) -> float | None:
        """메트릭 값을 float로 안전하게 변환한다."""
        if value is None:
            return None
        try:
            return float(value)
        except (TypeError, ValueError):
            return None

    @classmethod
    def _resolve_baseline_metric_value(
        cls,
        metric_name: str,
        baseline_metrics: dict[str, object],
    ) -> float | None:
        """M3 메트릭에 대응하는 M2 baseline 값을 반환한다."""
        baseline_key = cls._M3_TO_M2_BASELINE_METRIC_MAP.get(metric_name, metric_name)
        baseline_value = cls._coerce_metric_value(baseline_metrics.get(baseline_key))
        if baseline_value is not None:
            return baseline_value

        if metric_name == "retrieval_f1":
            precision = cls._coerce_metric_value(baseline_metrics.get("context_precision"))
            recall = cls._coerce_metric_value(baseline_metrics.get("context_recall"))
            if precision is None or recall is None:
                return None
            if precision + recall <= 0:
                return 0.0
            return (2 * precision * recall) / (precision + recall)

        return None

    @classmethod
    def calculate_improvement_summary(
        cls,
        *,
        best_trial_metrics: dict[str, float],
        selected_metrics: list[str] | None = None,
        baseline_metrics: dict[str, object] | None = None,
        all_trials: list[TrialResult] | None = None,
        fallback_improvement_rate: float | None = None,
    ) -> dict[str, object]:
        """개선율 요약을 계산한다.

        우선순위:
        1. M2 aggregate_metrics와 매핑 가능한 경우 baseline 기준 개선율
        2. baseline이 없을 때만 같은 실행 내부 Trial 상대 비교
        3. 그래도 계산 불가하면 기존 전달값 또는 None
        """
        metric_names = selected_metrics or sorted(best_trial_metrics.keys())
        objective_metric_names = cls._resolve_objective_metric_names(metric_names)

        if baseline_metrics is not None:
            comparable_metrics: list[str] = []
            baseline_values: list[float] = []
            optimized_values: list[float] = []

            for metric_name in objective_metric_names:
                optimized_value = cls._coerce_metric_value(best_trial_metrics.get(metric_name))
                baseline_value = cls._resolve_baseline_metric_value(metric_name, baseline_metrics)
                if optimized_value is None or baseline_value is None:
                    continue

                comparable_metrics.append(metric_name)
                baseline_values.append(baseline_value)
                optimized_values.append(optimized_value)

            if comparable_metrics:
                baseline_score = sum(baseline_values) / len(baseline_values)
                optimized_score = sum(optimized_values) / len(optimized_values)
                improvement_rate = ((optimized_score - baseline_score) / max(abs(baseline_score), 1e-9)) * 100
                return {
                    "improvement_rate": improvement_rate,
                    "improvement_basis": "m2_baseline",
                    "baseline_score": baseline_score,
                    "optimized_score": optimized_score,
                    "improvement_metric_names": comparable_metrics,
                }

            return {
                "improvement_rate": None,
                "improvement_basis": "unavailable",
                "baseline_score": None,
                "optimized_score": None,
                "improvement_metric_names": [],
            }

        if all_trials and len(all_trials) > 1:
            worst_score = min(cls._average_metric_score(trial.metrics, objective_metric_names) for trial in all_trials)
            optimized_score = cls._average_metric_score(best_trial_metrics, objective_metric_names)
            improvement_rate = ((optimized_score - worst_score) / max(abs(worst_score), 1e-9)) * 100
            return {
                "improvement_rate": improvement_rate,
                "improvement_basis": "trial_relative",
                "baseline_score": worst_score,
                "optimized_score": optimized_score,
                "improvement_metric_names": objective_metric_names,
            }

        return {
            "improvement_rate": fallback_improvement_rate,
            "improvement_basis": "trial_relative" if fallback_improvement_rate is not None else "unavailable",
            "baseline_score": None,
            "optimized_score": (
                cls._average_metric_score(best_trial_metrics, objective_metric_names) if best_trial_metrics else None
            ),
            "improvement_metric_names": objective_metric_names if fallback_improvement_rate is not None else [],
        }

    def run_optimization(
        self,
        config_request: PipelineConfigRequest,
        evaluation_run_id: str,
        experiment_id: str,
    ) -> OptimizationResult:
        """순수 최적화를 실행한다. DB 기록은 수행하지 않는다.

        1. PipelineConfigBuilder로 OptimizationYAMLConfig 빌드
        2. AutoRAGAdapter.create_optimization_yaml()로 YAML S3 업로드
        3. AutoRAGAdapter.run_optimization()으로 CLI 실행
        4. extract_best_config()로 최적 설정 추출 + S3 업로드

        DB 기록(OptimizationRunRecord 생성/갱신)은 Celery 헬퍼
        (_execute_optimization)에서 관리한다.

        Args:
            config_request: 파이프라인 구성 요청
            evaluation_run_id: 기반 평가 실행 ID
            experiment_id: 실험 ID

        Returns:
            OptimizationResult

        Raises:
            OptimizationError: 최적화 실행 실패 시
        """
        try:
            self.validate_optimization_request(config_request)
            execution_request = self._build_execution_request(config_request)
            config = self._build_yaml_config(execution_request)
            self._autorag_adapter.create_optimization_yaml(config)
            result = self._autorag_adapter.run_optimization(config)

            self._logger.info(
                "run_autorag_optimization_start",
                node_count=len(execution_request.nodes),
                project_dir=config_request.project_dir,
            )
            objective_metric_names = self._resolve_objective_metric_names(config_request.metrics)
            trials = [
                trial.model_copy(
                    update={
                        "project_dir": config.project_dir,
                        "local_trial_id": trial.trial_id,
                    }
                )
                for trial in result.trials
            ]
            result = result.model_copy(update={"trials": trials})
            displayed_trial_count = len(trials)
            if result.total_trials != displayed_trial_count:
                self._logger.info(
                    "run_optimization_trial_count_aligned_to_displayed_trials",
                    adapter_total_trials=result.total_trials,
                    displayed_trial_count=displayed_trial_count,
                    project_dir=config_request.project_dir,
                )

            best_trial = self._select_best_trial(
                trials,
                objective_metric_names=objective_metric_names,
                fallback_best_trial_id=result.best_trial_id,
            )
            result = result.model_copy(
                update={
                    "total_trials": displayed_trial_count,
                    "best_trial_id": best_trial.trial_id,
                    "best_config": best_trial.config,
                }
            )

            improvement_summary = self.calculate_improvement_summary(
                best_trial_metrics=best_trial.metrics,
                selected_metrics=config_request.metrics,
                all_trials=trials,
                fallback_improvement_rate=result.improvement_rate,
            )

            result = result.model_copy(
                update={
                    "best_config": best_trial.config,
                    "improvement_rate": improvement_summary["improvement_rate"],
                    "improvement_basis": str(improvement_summary["improvement_basis"]),
                    "baseline_score": improvement_summary["baseline_score"],
                    "optimized_score": improvement_summary["optimized_score"],
                    "improvement_metric_names": list(improvement_summary["improvement_metric_names"]),
                }
            )

            if result.best_trial_id is not None:
                extract_trial_id = (
                    best_trial.local_trial_id if best_trial.local_trial_id is not None else result.best_trial_id
                )
                trial_path = f"{config.project_dir}/{extract_trial_id}"
                output_path = f"{config_request.project_dir}/best_config.yaml"
                self._autorag_adapter.extract_best_config(trial_path, output_path)

            self._logger.info(
                "run_optimization_success",
                total_trials=result.total_trials,
                best_trial_id=result.best_trial_id,
                improvement_rate=result.improvement_rate,
            )
            return result

        except OptimizationError:
            raise
        except Exception as e:
            raise OptimizationError(
                message=f"최적화 실행 실패: {e}",
                error_code="M3_RUN_OPTIMIZATION_FAILED",
                details={"original_error": str(e)},
            ) from e

    def create_pipeline_config(
        self,
        config_request: PipelineConfigRequest,
    ) -> str:
        """파이프라인 구성을 생성하고 YAML을 S3에 업로드한다.

        PipelineConfigBuilder로 OptimizationYAMLConfig를 빌드한 후,
        AutoRAGAdapter.create_optimization_yaml()을 호출하여 S3에 업로드한다.

        Args:
            config_request: 파이프라인 구성 요청

        Returns:
            업로드된 S3 경로

        Raises:
            OptimizationError: 구성 생성 또는 업로드 실패 시
        """
        try:
            config = self._build_yaml_config(config_request)

            # AutoRAGAdapter를 통해 YAML 생성 + S3 업로드
            s3_path = self._autorag_adapter.create_optimization_yaml(config)

            self._logger.info(
                "create_pipeline_config_success",
                s3_path=s3_path,
                node_count=len(config_request.nodes),
                metric_count=len(config_request.metrics),
            )
            return s3_path

        except OptimizationError:
            raise
        except Exception as e:
            raise OptimizationError(
                message=f"파이프라인 구성 생성 실패: {e}",
                error_code="PIPELINE_CONFIG_CREATE_FAILED",
                details={"original_error": str(e)},
            ) from e

    # ==============================================================================
    # YAML 설정 관리 메서드 (Story 4.7 — FR-M3-004)
    # ==============================================================================

    def export_config(
        self,
        request: OptConfigExportRequest,
    ) -> OptConfigExportResponse:
        """현재 파이프라인 설정을 YAML 문자열로 내보낸다.

        I/O 없이 메모리 내 변환만 수행하므로 동기 메서드이다.

        Args:
            request: 내보내기 요청 (nodes, metrics, project_dir 등)

        Returns:
            OptConfigExportResponse (yaml_content, name)

        Raises:
            OptimizationError: YAML 직렬화 실패 시 (CONFIG_EXPORT_FAILED)
        """
        try:
            config = OptimizationConfigYAML(
                nodes=request.nodes,
                metrics=request.metrics,
                project_dir=request.project_dir,
                qa_data_path=request.qa_data_path,
                corpus_data_path=request.corpus_data_path,
                speed_threshold=request.speed_threshold,
                top_k=request.top_k,
                name=request.name,
            )
            yaml_content = yaml.dump(
                config.model_dump(mode="json"),
                default_flow_style=False,
                allow_unicode=True,
            )
            self._logger.info(
                "export_config_success",
                name=request.name,
            )
            return OptConfigExportResponse(
                yaml_content=yaml_content,
                name=request.name,
            )
        except OptimizationError:
            raise
        except Exception as e:
            raise OptimizationError(
                message=f"설정 내보내기 실패: {e}",
                error_code="CONFIG_EXPORT_FAILED",
                details={"original_error": str(e)},
            ) from e

    async def import_config(
        self,
        request: OptConfigImportRequest,
    ) -> OptConfigImportResponse:
        """YAML 문자열을 파싱하고 유효성을 검증하여 설정을 불러온다.

        Args:
            request: 불러오기 요청 (yaml_content)

        Returns:
            OptConfigImportResponse (config, validation_warnings)

        Raises:
            OptimizationError: YAML 파싱 실패, 스키마 검증 실패, 잘못된 메트릭 이름
        """
        # 1. YAML 파싱
        try:
            parsed = yaml.safe_load(request.yaml_content)
        except yaml.YAMLError as e:
            raise OptimizationError(
                message=f"YAML 파싱 실패: {e}",
                error_code="YAML_PARSE_FAILED",
                details={"original_error": str(e)},
            ) from e

        if not isinstance(parsed, dict):
            raise OptimizationError(
                message="YAML 내용이 딕셔너리가 아닙니다",
                error_code="YAML_PARSE_FAILED",
                details={"parsed_type": type(parsed).__name__},
            )

        # 2. Pydantic 스키마 검증
        try:
            config = OptimizationConfigYAML.model_validate(parsed)
        except Exception as e:
            raise OptimizationError(
                message=f"스키마 유효성 검증 실패: {e}",
                error_code="YAML_VALIDATION_FAILED",
                details={"original_error": str(e)},
            ) from e

        # 3. 메트릭 존재 여부 검증
        all_valid_metrics = set(MetricRegistry.get_all_metrics())
        invalid_metrics = [m for m in config.metrics if m not in all_valid_metrics]
        if invalid_metrics:
            raise OptimizationError(
                message=f"유효하지 않은 메트릭 이름: {invalid_metrics}",
                error_code="INVALID_METRIC_NAMES",
                details={"invalid_metrics": invalid_metrics},
            )

        # 4. 노드/모듈 유효성 검증 (경고 수준)
        validation_warnings: list[str] = []
        valid_node_types = set(PipelineNodeRegistry.get_all_node_types())
        selected_node_modules: dict[str, list[str]] = {}
        for node in config.nodes:
            if node.node_type not in valid_node_types:
                validation_warnings.append(f"알 수 없는 노드 타입: {node.node_type}")
            else:
                valid_modules = set(PipelineNodeRegistry.get_available_modules(node.node_type))
                selected_node_modules[node.node_type] = []
                for module in node.modules:
                    try:
                        normalized_module = PipelineNodeRegistry.normalize_module_type(
                            node.node_type,
                            module.module_type,
                        )
                    except OptimizationError:
                        validation_warnings.append(f"알 수 없는 노드 타입: {node.node_type}")
                        continue

                    selected_node_modules[node.node_type].append(normalized_module)
                    if normalized_module not in valid_modules:
                        validation_warnings.append(
                            f"알 수 없는 모듈 타입: {module.module_type} (노드: {node.node_type})"
                        )
                    elif normalized_module != module.module_type:
                        validation_warnings.append(
                            f"모듈 타입 {module.module_type}는 {normalized_module}로 정규화되어 사용됩니다 "
                            f"(노드: {node.node_type})"
                        )

                expanded_modules = PipelineNodeRegistry.expand_node_modules(
                    node.node_type,
                    selected_node_modules[node.node_type],
                )
                auto_added_modules = [
                    module_type
                    for module_type in expanded_modules
                    if module_type not in selected_node_modules[node.node_type]
                ]
                if auto_added_modules:
                    validation_warnings.append(
                        f"{node.node_type} 노드는 실행 시 {auto_added_modules} 모듈이 자동 포함됩니다"
                    )

        try:
            PipelineNodeRegistry.validate_pipeline_compatibility(selected_node_modules)
        except OptimizationError as e:
            validation_warnings.append(e.message)

        self._logger.info(
            "import_config_success",
            name=config.name,
            warning_count=len(validation_warnings),
        )

        return OptConfigImportResponse(
            config=config,
            validation_warnings=validation_warnings,
        )

    async def save_config(
        self,
        config: OptimizationConfigYAML,
    ) -> OptConfigSaveResponse:
        """설정을 S3에 YAML 파일로 저장한다.

        Args:
            config: 저장할 설정

        Returns:
            OptConfigSaveResponse (config_id, s3_path, name)

        Raises:
            OptimizationError: S3 저장 실패 시 (CONFIG_SAVE_FAILED)
        """
        try:
            config_id = uuid4()
            s3_path = f"configs/m3/{config_id}.yaml"
            bucket = self._storage_adapter.default_bucket

            yaml_content = yaml.dump(
                config.model_dump(mode="json"),
                default_flow_style=False,
                allow_unicode=True,
            )

            self._storage_adapter.upload(bucket, s3_path, yaml_content)

            self._logger.info(
                "save_config_success",
                config_id=str(config_id),
                s3_path=s3_path,
                name=config.name,
            )

            return OptConfigSaveResponse(
                config_id=config_id,
                s3_path=s3_path,
                name=config.name,
            )
        except OptimizationError:
            raise
        except Exception as e:
            raise OptimizationError(
                message=f"설정 저장 실패: {e}",
                error_code="CONFIG_SAVE_FAILED",
                details={"original_error": str(e)},
            ) from e

    async def list_configs(self) -> list[OptConfigListItem]:
        """S3에 저장된 M3 설정 파일 목록을 반환한다.

        각 파일을 다운로드하여 YAML 헤더의 name 필드를 파싱한다.
        파싱 실패 시 config_id를 name으로 사용한다.

        Returns:
            OptConfigListItem 리스트
        """
        bucket = self._storage_adapter.default_bucket
        keys = self._storage_adapter.list_objects(bucket, prefix="configs/m3/")

        items: list[OptConfigListItem] = []
        for key in keys:
            # config_id 추출: "configs/m3/{config_id}.yaml" -> config_id
            filename = key.rsplit("/", 1)[-1]
            config_id = filename.replace(".yaml", "")

            # YAML 다운로드하여 name 추출
            name = config_id
            try:
                raw = self._storage_adapter.download(bucket, key)
                parsed = yaml.safe_load(raw.decode("utf-8"))
                if isinstance(parsed, dict) and "name" in parsed:
                    name = parsed["name"]
            except Exception as e:
                self._logger.warning("config_parse_failed", config_id=config_id, error=str(e))

            items.append(
                OptConfigListItem(
                    config_id=config_id,
                    name=name,
                    last_modified=None,
                )
            )

        return items

    async def load_config(self, config_id: str) -> OptimizationConfigYAML:
        """S3에서 설정 파일을 다운로드하여 파싱한다.

        Args:
            config_id: 설정 파일 ID

        Returns:
            OptimizationConfigYAML

        Raises:
            OptimizationError: 파일 미존재 (CONFIG_NOT_FOUND) 또는 파싱 실패
        """
        s3_path = f"configs/m3/{config_id}.yaml"
        bucket = self._storage_adapter.default_bucket

        try:
            raw = self._storage_adapter.download(bucket, s3_path)
        except Exception as e:
            raise OptimizationError(
                message=f"설정 파일을 찾을 수 없습니다: {config_id}",
                error_code="CONFIG_NOT_FOUND",
                details={"config_id": config_id, "s3_path": s3_path},
            ) from e

        try:
            parsed = yaml.safe_load(raw.decode("utf-8"))
            return OptimizationConfigYAML.model_validate(parsed)
        except Exception as e:
            raise OptimizationError(
                message=f"설정 파일 파싱 실패: {e}",
                error_code="YAML_PARSE_FAILED",
                details={"config_id": config_id, "original_error": str(e)},
            ) from e

    async def transfer_feedback(
        self,
        request: TransferFeedbackRequest,
    ) -> TransferFeedbackResponse:
        """피드백 데이터를 S3에 저장하고 자동 생성 task를 트리거한다.

        M3→M1 피드백 전달 (IOptimizeToSynth).
        약점(WeakPoint)과 제안 테스트케이스(SuggestedTestCase)를
        S3에 JSON으로 저장한다.

        experiment_id, template_id, seed_data_path가 모두 제공되면
        Celery task(run_feedback_generation)를 트리거하여 M1에서
        자동으로 추가 테스트케이스를 생성한다.
        task 트리거 실패 시에도 피드백 저장은 정상 완료 (에러 격리).

        Args:
            request: TransferFeedbackRequest (optimization_run_id, weak_points,
                suggested_testcases, experiment_id, template_id, seed_data_path)

        Returns:
            TransferFeedbackResponse (feedback_id, artifact_path, total_weak_points,
                total_suggestions, generation_task_id)

        Raises:
            OptimizationError: S3 저장 실패 시 (error_code: M3_TRANSFER_FEEDBACK_FAILED)
        """
        try:
            feedback_id = uuid4()
            s3_key = f"feedback/{request.optimization_run_id}.json"
            bucket = self._storage_adapter.default_bucket

            # Pydantic model_dump을 사용하여 직렬화 가능한 dict 생성
            feedback_data = {
                "optimization_run_id": str(request.optimization_run_id),
                "weak_points": [wp.model_dump(mode="json") for wp in request.weak_points],
                "suggested_testcases": [stc.model_dump(mode="json") for stc in request.suggested_testcases],
            }

            # JSON 문자열로 변환하여 S3에 업로드
            json_str = json.dumps(feedback_data, ensure_ascii=False)
            self._storage_adapter.upload(bucket, s3_key, json_str)

            self._logger.info(
                "transfer_feedback_success",
                feedback_id=str(feedback_id),
                optimization_run_id=str(request.optimization_run_id),
                total_weak_points=len(request.weak_points),
                total_suggestions=len(request.suggested_testcases),
            )

            # Celery task 트리거 (experiment_id + template_id + seed_data_path 필수)
            generation_task_id: str | None = None
            if (
                request.experiment_id is not None
                and request.template_id is not None
                and request.seed_data_path is not None
            ):
                try:
                    from core.tasks.m1_tasks import run_feedback_generation

                    task_result = run_feedback_generation.delay(
                        feedback_artifact_path=s3_key,
                        experiment_id=str(request.experiment_id),
                        template_id=str(request.template_id),
                        seed_data_path=request.seed_data_path,
                    )
                    generation_task_id = task_result.id
                    self._logger.info(
                        "feedback_generation_task_triggered",
                        task_id=generation_task_id,
                        optimization_run_id=str(request.optimization_run_id),
                    )
                except Exception as e:
                    # task 트리거 실패 시에도 피드백 저장은 성공 (에러 격리)
                    self._logger.warning(
                        "feedback_generation_task_trigger_failed",
                        error=str(e),
                        optimization_run_id=str(request.optimization_run_id),
                    )

            return TransferFeedbackResponse(
                feedback_id=feedback_id,
                artifact_path=s3_key,
                total_weak_points=len(request.weak_points),
                total_suggestions=len(request.suggested_testcases),
                generation_task_id=generation_task_id,
            )

        except OptimizationError:
            raise
        except Exception as e:
            raise OptimizationError(
                message=f"피드백 전달 실패: {e}",
                error_code="M3_TRANSFER_FEEDBACK_FAILED",
                details={"original_error": str(e)},
            ) from e
