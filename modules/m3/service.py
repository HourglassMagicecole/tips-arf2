"""M3 최적화 핵심 비즈니스 로직.

사용 규칙:
    - 외부 라이브러리 직접 import 금지 — AutoRAGAdapter 경유
    - 모든 예외는 OptimizationError로 변환
    - modules/m2/ import 절대 금지 — EvaluationResult는 core/schemas/에서 import
"""

from __future__ import annotations

import json
from uuid import uuid4

import structlog

from core.adapters.autorag_adapter import AutoRAGAdapter, ModuleConfig, OptimizationYAMLConfig
from core.adapters.storage_adapter import StorageAdapter
from core.exceptions import OptimizationError
from core.schemas.evaluation_result import EvaluationResult
from core.schemas.optimization_result import OptimizationResult, SuggestedTestCase, WeakPoint
from modules.m3.analyzer import M3Analyzer
from modules.m3.pipeline_config import PipelineConfigBuilder
from modules.m3.pipeline_registry import MetricRegistry, ModuleInfo, PipelineNodeRegistry
from modules.m3.schemas import (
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
            return self._analyzer.identify_optimization_targets(
                results, threshold=threshold
            )
        except OptimizationError:
            raise
        except Exception as e:
            raise OptimizationError(
                message=f"최적화 대상 분석 실패: {e}",
                error_code="M3_ANALYZE_TARGETS_FAILED",
                details={"original_error": str(e)},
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
                module_infos.append(
                    PipelineNodeRegistry.get_module_info(node_type, module_type)
                )
            nodes[node_type] = module_infos

        metrics: dict[str, list[str]] = {}
        for category in MetricRegistry.get_all_categories():
            metrics[category] = MetricRegistry.get_metrics_by_category(category)

        return PipelineRegistryResponse(nodes=nodes, metrics=metrics)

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
                builder.add_module(
                    node_selection.node_type,
                    ModuleConfig(
                        module_type=module_sel.module_type,
                        parameters=module_sel.parameters,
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
            # 1. PipelineConfigBuilder로 OptimizationYAMLConfig 빌드
            config = self._build_yaml_config(config_request)

            # 2. YAML 생성 + S3 업로드
            self._autorag_adapter.create_optimization_yaml(config)

            # 3. CLI 실행 → OptimizationResult
            result = self._autorag_adapter.run_optimization(config)

            # 4. extract_best_config
            if result.trials and result.best_trial_id is not None:
                trial_path = f"{config_request.project_dir}/{result.best_trial_id}"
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

    def transfer_feedback(
        self,
        request: TransferFeedbackRequest,
    ) -> TransferFeedbackResponse:
        """피드백 데이터를 S3에 저장하고 결과를 반환한다.

        M3→M1 피드백 전달 (IOptimizeToSynth).
        약점(WeakPoint)과 제안 테스트케이스(SuggestedTestCase)를
        S3에 JSON으로 저장한다.

        Args:
            request: TransferFeedbackRequest (optimization_run_id, weak_points, suggested_testcases)

        Returns:
            TransferFeedbackResponse (feedback_id, artifact_path, total_weak_points, total_suggestions)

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

            return TransferFeedbackResponse(
                feedback_id=feedback_id,
                artifact_path=s3_key,
                total_weak_points=len(request.weak_points),
                total_suggestions=len(request.suggested_testcases),
            )

        except OptimizationError:
            raise
        except Exception as e:
            raise OptimizationError(
                message=f"피드백 전달 실패: {e}",
                error_code="M3_TRANSFER_FEEDBACK_FAILED",
                details={"original_error": str(e)},
            ) from e
