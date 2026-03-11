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
import yaml

from core.adapters.autorag_adapter import AutoRAGAdapter, ModuleConfig, OptimizationYAMLConfig
from core.adapters.storage_adapter import StorageAdapter
from core.exceptions import OptimizationError
from core.schemas.evaluation_result import EvaluationResult
from core.schemas.optimization_result import OptimizationResult, SuggestedTestCase, WeakPoint
from modules.m3.analyzer import M3Analyzer
from modules.m3.pipeline_config import PipelineConfigBuilder
from modules.m3.pipeline_registry import MetricRegistry, ModuleInfo, PipelineNodeRegistry
from modules.m3.schemas import (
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

    def get_pipeline_registry(self) -> PipelineRegistryResponse:
        """8개 노드별 모듈 목록과 3개 카테고리 지표 목록을 반환한다.

        Returns:
            PipelineRegistryResponse (노드별 ModuleInfo + 카테고리별 지표)
        """
        nodes: dict[str, list[ModuleInfo]] = {}
        for node_type in PipelineNodeRegistry.get_all_node_types():
            module_infos = []
            for module_type in PipelineNodeRegistry.get_available_modules(node_type):
                module_infos.append(PipelineNodeRegistry.get_module_info(node_type, module_type))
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
        for node in config.nodes:
            if node.node_type not in valid_node_types:
                validation_warnings.append(f"알 수 없는 노드 타입: {node.node_type}")
            else:
                valid_modules = set(PipelineNodeRegistry.get_available_modules(node.node_type))
                for module in node.modules:
                    if module.module_type not in valid_modules:
                        validation_warnings.append(
                            f"알 수 없는 모듈 타입: {module.module_type} (노드: {node.node_type})"
                        )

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
