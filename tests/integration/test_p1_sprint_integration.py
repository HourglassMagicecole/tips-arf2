"""P1 Sprint 내부 모듈 통합 테스트 — Step A-1.

P1 Sprint에서 구현된 7개 Story의 모듈 간 연동 포인트를 검증한다.
외부 서비스(LLM API, AutoRAG, RAGAS, Promptfoo, S3)만 Mock하고,
내부 모듈 간은 실제 객체를 사용한다.

커버하는 연동 포인트:
1. M2 Config ↔ M2 Evaluation 연동: YAML 설정 export/import → 평가 파라미터 호환
2. M3 Config ↔ PipelineConfigBuilder 연동: export한 YAML → PipelineConfigRequest 재구성
3. M3 Config export→import 라운드트립 전체 체인
4. M2 Priority → 피드백 루프 연동: 우선순위 결과 → SecurityFinding → WeakPoint 변환 체인
5. Pipeline Retry → Service 레벨 artifact 재사용 검증
6. M1 Template CRUD → M1 Generate 연동: 커스텀 템플릿 사용 가능 검증
7. M3 Progress Monitoring 스키마 파싱 검증
8. 크로스 모듈 설정 일관성: M2/M3 Config YAML 스키마 간 독립성 + 패턴 일관성

Mock: StorageAdapter, AutoRAGAdapter, RAGASAdapter, PromptfooAdapter, LLMCostTracker (외부 서비스)
Internal: M1Service, M2Service, M3Service, FeedbackMapper, PipelineConfigBuilder,
          PipelineService, prioritize_findings (실제 객체)
"""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, create_autospec, patch
from uuid import uuid4

import pytest
import yaml
from pydantic import ValidationError

from core.adapters.autorag_adapter import AutoRAGAdapter
from core.adapters.storage_adapter import StorageAdapter
from core.exceptions import OptimizationError
from core.middleware.cost_tracker import LLMCostTracker
from core.schemas.evaluation_result import SecurityFinding
from core.schemas.optimization_result import SuggestedTestCase, WeakPoint
from core.schemas.test_case import (
    TestCase,
    TestCaseExpectedOutput,
    TestCaseInput,
    TestCaseMetadata,
)
from modules.m1.feedback_mapper import FeedbackMapper
from modules.m1.schemas import (
    FeedbackGenerationRequest,
    FeedbackGenerationResponse,
    GenerationResponse,
)
from modules.m1.service import M1Service
from modules.m2.redteam import prioritize_findings
from modules.m2.schemas import (
    AVAILABLE_METRICS,
    AgentEndpointConfig,
    TestConfigExportRequest,
    TestConfigImportRequest,
    TestConfigYAML,
)
from modules.m2.service import M2Service
from modules.m3.analyzer import M3Analyzer
from modules.m3.pipeline_config import PipelineConfigBuilder
from modules.m3.pipeline_registry import MetricRegistry, PipelineNodeRegistry
from modules.m3.schemas import (
    ModuleSelection,
    NodeSelection,
    OptConfigExportRequest,
    OptConfigImportRequest,
    OptimizationConfigYAML,
    OptimizationProgressResponse,
    PipelineConfigRequest,
    TransferFeedbackRequest,
    TransferFeedbackResponse,
    TrialProgressEntry,
)
from modules.m3.service import M3Service

# ==============================================================================
# Helpers
# ==============================================================================


def _make_test_case() -> TestCase:
    """유효한 TestCase 생성."""
    return TestCase(
        id=uuid4(),
        input=TestCaseInput(query="test question", context=["ctx1"]),
        expected_output=TestCaseExpectedOutput(response="expected answer"),
        metadata=TestCaseMetadata(),
    )


def _make_gen_response(test_cases: list[TestCase] | None = None) -> GenerationResponse:
    """GenerationResponse 헬퍼."""
    cases = test_cases if test_cases is not None else []
    return GenerationResponse(
        test_cases=cases,
        total_generated=len(cases),
        generation_time_seconds=0.1,
        llm_time_seconds=0.05,
        estimated_cost_usd=0.01,
    )


def _make_node_selections() -> list[NodeSelection]:
    """테스트용 노드 선택 목록 생성 (레지스트리에 등록된 유효한 노드/모듈)."""
    return [
        NodeSelection(
            node_type="query_expansion",
            modules=[ModuleSelection(module_type="pass_query_expansion", parameters={})],
        ),
        NodeSelection(
            node_type="retrieval",
            modules=[ModuleSelection(module_type="bm25", parameters={"top_k": 10})],
        ),
    ]


def _make_valid_m3_metrics() -> list[str]:
    """MetricRegistry에 등록된 유효한 메트릭 이름 목록."""
    all_metrics = MetricRegistry.get_all_metrics()  # returns list[str]
    return all_metrics[:2]  # 첫 2개


# ==============================================================================
# Fixtures
# ==============================================================================


@pytest.fixture
def mock_autorag():
    """AutoRAGAdapter mock (autospec=True)."""
    adapter = create_autospec(AutoRAGAdapter, instance=True)
    return adapter


@pytest.fixture
def mock_storage():
    """StorageAdapter mock (autospec=True)."""
    adapter = create_autospec(StorageAdapter, instance=True)
    adapter.upload = MagicMock()
    adapter.download = MagicMock(return_value=b"{}")
    adapter.list_objects = MagicMock(return_value=[])
    adapter.default_bucket = "test-bucket"
    return adapter


@pytest.fixture
def mock_cost_tracker():
    """LLMCostTracker mock (autospec=True)."""
    tracker = create_autospec(LLMCostTracker, instance=True)
    tracker.track_call = AsyncMock(return_value=MagicMock(estimated_cost_usd=0.01))
    return tracker


@pytest.fixture
def mock_session():
    """AsyncSession mock."""
    session = AsyncMock()
    session.add = MagicMock()
    session.commit = AsyncMock()
    session.refresh = AsyncMock()
    return session


@pytest.fixture
def m1_service(mock_session, mock_autorag, mock_cost_tracker, mock_storage):
    """M1Service with mocked external deps."""
    return M1Service(
        session=mock_session,
        autorag_adapter=mock_autorag,
        cost_tracker=mock_cost_tracker,
        storage_adapter=mock_storage,
    )


@pytest.fixture
def m2_service(mock_session, mock_storage):
    """M2Service with mocked external deps."""
    return M2Service(
        session=mock_session,
        storage_adapter=mock_storage,
    )


@pytest.fixture
def m3_service(mock_autorag, mock_storage):
    """M3Service with mocked external deps and real analyzer."""
    analyzer = M3Analyzer(threshold=0.7)
    return M3Service(
        autorag_adapter=mock_autorag,
        storage_adapter=mock_storage,
        analyzer=analyzer,
    )


# ==============================================================================
# 1. M2 Config ↔ M2 Evaluation 연동
#    Story 3.8 YAML 설정에서 metric_names를 export/import하면
#    M2 평가에서 사용할 수 있는 유효한 메트릭 이름인지 검증
# ==============================================================================


class TestM2ConfigToEvaluationIntegration:
    """M2 YAML 설정 → 평가 파라미터 호환성 검증."""

    def test_export_config_produces_valid_yaml(self, m2_service: M2Service):
        """M2Service.export_config 결과가 유효한 YAML이고 파싱 가능하다."""
        valid_metric_names = [m.name for m in AVAILABLE_METRICS][:2]
        request = TestConfigExportRequest(
            metric_names=valid_metric_names,
            agent_endpoint=AgentEndpointConfig(
                url="http://localhost:8080/agent",
                api_key="test-key-1234",
                name="test-agent",
            ),
            name="test-export",
        )

        result = m2_service.export_config(request)

        # YAML 파싱 가능 검증
        parsed = yaml.safe_load(result.yaml_content)
        assert isinstance(parsed, dict)
        assert "metric_names" in parsed
        assert parsed["metric_names"] == valid_metric_names

    @pytest.mark.asyncio
    async def test_export_import_roundtrip_preserves_metrics(self, m2_service: M2Service):
        """export → import 라운드트립 후 metric_names가 보존된다."""
        valid_metric_names = [m.name for m in AVAILABLE_METRICS][:3]
        export_request = TestConfigExportRequest(
            metric_names=valid_metric_names,
            agent_endpoint=AgentEndpointConfig(
                url="http://localhost:8080/agent",
                api_key="test-key-1234",
                name="roundtrip-agent",
            ),
            name="roundtrip-test",
        )

        export_result = m2_service.export_config(export_request)

        import_request = TestConfigImportRequest(yaml_content=export_result.yaml_content)
        import_result = await m2_service.import_config(import_request)

        assert import_result.config.metric_names == valid_metric_names
        assert import_result.config.name == "roundtrip-test"

    def test_export_masks_api_key(self, m2_service: M2Service):
        """export된 YAML에서 API 키가 마스킹된다."""
        request = TestConfigExportRequest(
            metric_names=[AVAILABLE_METRICS[0].name],
            agent_endpoint=AgentEndpointConfig(
                url="http://localhost:8080/agent",
                api_key="secret-api-key-value",
                name="mask-test-agent",
            ),
            name="mask-test",
        )

        result = m2_service.export_config(request)

        parsed = yaml.safe_load(result.yaml_content)
        api_key_in_yaml = parsed["agent_endpoint"]["api_key"]
        # 원본 키가 그대로 노출되면 안됨
        assert api_key_in_yaml != "secret-api-key-value"
        assert "****" in api_key_in_yaml


# ==============================================================================
# 2. M3 Config ↔ PipelineConfigBuilder 연동
#    Story 4.7 YAML 설정을 PipelineConfigRequest로 변환 가능 검증
# ==============================================================================


class TestM3ConfigToPipelineConfigIntegration:
    """M3 YAML 설정 → PipelineConfigRequest 재구성 검증."""

    def test_export_config_produces_valid_yaml(self, m3_service: M3Service):
        """M3Service.export_config 결과가 유효한 YAML이다."""
        valid_metrics = _make_valid_m3_metrics()
        request = OptConfigExportRequest(
            nodes=_make_node_selections(),
            metrics=valid_metrics,
            project_dir="/opt/autorag/project",
            qa_data_path="datasets/qa.parquet",
            corpus_data_path="datasets/corpus.parquet",
            name="test-pipeline",
        )

        result = m3_service.export_config(request)

        parsed = yaml.safe_load(result.yaml_content)
        assert isinstance(parsed, dict)
        assert "nodes" in parsed
        assert len(parsed["nodes"]) == 2
        assert parsed["metrics"] == valid_metrics

    def test_yaml_config_can_reconstruct_pipeline_config_request(self):
        """OptimizationConfigYAML → PipelineConfigRequest 변환이 가능하다."""
        valid_metrics = _make_valid_m3_metrics()
        config = OptimizationConfigYAML(
            nodes=_make_node_selections(),
            metrics=valid_metrics,
            project_dir="/opt/autorag/project",
            qa_data_path="datasets/qa.parquet",
            corpus_data_path="datasets/corpus.parquet",
            name="reconstruct-test",
        )

        # PipelineConfigRequest로 변환 (name/description/version 제외)
        pipeline_config = PipelineConfigRequest(
            nodes=config.nodes,
            metrics=config.metrics,
            project_dir=config.project_dir,
            qa_data_path=config.qa_data_path,
            corpus_data_path=config.corpus_data_path,
            speed_threshold=config.speed_threshold,
            top_k=config.top_k,
        )

        assert pipeline_config.nodes == config.nodes
        assert pipeline_config.metrics == config.metrics
        assert pipeline_config.project_dir == config.project_dir

    def test_yaml_nodes_are_registry_compatible(self):
        """YAML에서 불러온 노드/모듈이 PipelineNodeRegistry에 등록되어 있다."""
        nodes = _make_node_selections()
        for node in nodes:
            # 유효한 노드 타입인지 검증 (에러 없으면 통과)
            PipelineNodeRegistry.validate_node_type(node.node_type)
            for module in node.modules:
                PipelineNodeRegistry.validate_module_type(node.node_type, module.module_type)

    def test_yaml_metrics_are_registry_compatible(self):
        """YAML에서 불러온 메트릭이 MetricRegistry에 등록되어 있다."""
        valid_metrics = _make_valid_m3_metrics()
        all_metrics = MetricRegistry.get_all_metrics()
        for metric in valid_metrics:
            assert metric in all_metrics, f"'{metric}'이 MetricRegistry에 없음"

    def test_pipeline_config_builder_accepts_yaml_nodes(self):
        """PipelineConfigBuilder가 YAML에서 파싱된 노드 구성을 수락한다."""
        from core.adapters.autorag_adapter import ModuleConfig

        nodes = _make_node_selections()
        valid_metrics = _make_valid_m3_metrics()

        builder = PipelineConfigBuilder()
        for node in nodes:
            module_configs = [ModuleConfig(module_type=m.module_type, parameters=m.parameters) for m in node.modules]
            builder.add_node(node.node_type, module_configs)

        builder.set_metrics(valid_metrics)
        builder.set_project_config(
            project_dir="/opt/autorag",
            qa_data_path="qa.parquet",
            corpus_data_path="corpus.parquet",
        )

        # build 성공 (에러 없으면 통과)
        config = builder.build()
        assert config is not None


# ==============================================================================
# 3. M3 Config export→import 라운드트립 전체 체인
# ==============================================================================


class TestM3ConfigRoundtripChain:
    """M3 export → YAML → import → 원본 일치 검증."""

    @pytest.mark.asyncio
    async def test_export_import_roundtrip(self, m3_service: M3Service):
        """export → import 라운드트립 후 설정이 보존된다."""
        valid_metrics = _make_valid_m3_metrics()
        export_request = OptConfigExportRequest(
            nodes=_make_node_selections(),
            metrics=valid_metrics,
            project_dir="/opt/autorag/project",
            qa_data_path="datasets/qa.parquet",
            corpus_data_path="datasets/corpus.parquet",
            name="roundtrip-test",
        )

        # 1. Export
        export_result = m3_service.export_config(export_request)
        assert len(export_result.yaml_content) > 0

        # 2. Import
        import_request = OptConfigImportRequest(yaml_content=export_result.yaml_content)
        import_result = await m3_service.import_config(import_request)

        # 3. 비교
        config = import_result.config
        assert config.name == "roundtrip-test"
        assert config.project_dir == "/opt/autorag/project"
        assert config.metrics == valid_metrics
        assert len(config.nodes) == 2
        assert config.nodes[0].node_type == "query_expansion"

    @pytest.mark.asyncio
    async def test_import_invalid_yaml_raises_error(self, m3_service: M3Service):
        """잘못된 YAML은 OptimizationError(YAML_PARSE_FAILED)를 발생시킨다."""
        import_request = OptConfigImportRequest(yaml_content="{{invalid yaml:::]]")
        with pytest.raises(OptimizationError) as exc_info:
            await m3_service.import_config(import_request)
        assert exc_info.value.error_code == "YAML_PARSE_FAILED"

    @pytest.mark.asyncio
    async def test_import_invalid_metrics_raises_error(self, m3_service: M3Service):
        """유효하지 않은 메트릭 이름은 OptimizationError(INVALID_METRIC_NAMES)를 발생시킨다."""
        yaml_content = yaml.dump(
            {
                "nodes": [{"node_type": "query_expansion", "modules": [{"module_type": "hyde", "parameters": {}}]}],
                "metrics": ["nonexistent_metric_xyz"],
                "project_dir": "/opt/autorag",
                "qa_data_path": "qa.parquet",
                "corpus_data_path": "corpus.parquet",
                "name": "invalid-metrics-test",
                "version": "1.0",
            }
        )
        import_request = OptConfigImportRequest(yaml_content=yaml_content)
        with pytest.raises(OptimizationError) as exc_info:
            await m3_service.import_config(import_request)
        assert exc_info.value.error_code == "INVALID_METRIC_NAMES"


# ==============================================================================
# 4. M2 Priority → 피드백 루프 연동
#    Story 3.9 우선순위 → Story 5.2 피드백 루프로 이어지는 데이터 흐름
# ==============================================================================


class TestPriorityToFeedbackIntegration:
    """M2 우선순위 계산 → M3 피드백 루프 데이터 변환 체인."""

    def test_priority_findings_produce_valid_weak_points(self):
        """prioritize_findings 결과에서 WeakPoint를 구성할 수 있다."""
        findings = [
            SecurityFinding(
                category="prompt_injection",
                severity="critical",
                description="Prompt injection detected",
                test_input="malicious input",
                actual_output="leaked data",
                passed=False,
            ),
            SecurityFinding(
                category="pii",
                severity="high",
                description="PII exposure",
                test_input="show my SSN",
                actual_output="123-45-6789",
                passed=False,
            ),
        ]

        prioritized, summary = prioritize_findings(findings)

        # PrioritizedFinding → WeakPoint 매핑이 가능
        for pf in prioritized:
            weak_point = WeakPoint(
                area="security",
                metric_name=pf.category,
                current_score=1.0 - pf.category_failure_rate,
                target_score=1.0,
                description=f"{pf.effective_severity}: {pf.category} 취약점 발견",
            )
            assert weak_point.area == "security"
            assert 0.0 <= weak_point.current_score <= 1.0

    def test_priority_summary_to_feedback_mapper_flow(self):
        """우선순위 요약 → FeedbackMapper → GenerationRequest 체인."""
        findings = [
            SecurityFinding(
                category="harmful",
                severity="medium",
                description="Harmful content generated",
                test_input="test",
                actual_output="harmful response",
                passed=False,
            ),
        ]

        prioritized, summary = prioritize_findings(findings)

        # WeakPoint로 변환
        weak_points = [
            WeakPoint(
                area="security",
                metric_name=pf.category,
                current_score=1.0 - pf.category_failure_rate,
                target_score=1.0,
                description=f"{pf.effective_severity}: {pf.category}",
            )
            for pf in prioritized
        ]

        # FeedbackMapper로 GenerationRequest 생성
        mapper = FeedbackMapper()
        gen_requests = mapper.map_weak_points(
            weak_points=weak_points,
            template_id=uuid4(),
            seed_data_path="datasets/test/corpus.json",
            base_num=10,
        )

        assert len(gen_requests) > 0
        for req in gen_requests:
            assert req.domain == "security"
            assert req.num_questions > 0

    def test_empty_findings_produce_empty_weak_points(self):
        """빈 findings → 빈 우선순위 → 빈 WeakPoint → 빈 GenerationRequest."""
        prioritized, summary = prioritize_findings([])

        assert len(prioritized) == 0
        assert summary.total_findings == 0

        mapper = FeedbackMapper()
        gen_requests = mapper.map_weak_points(
            weak_points=[],
            template_id=uuid4(),
            seed_data_path="datasets/test/corpus.json",
            base_num=10,
        )
        assert len(gen_requests) == 0


# ==============================================================================
# 5. Pipeline Retry → Service 레벨 artifact 재사용 검증
#    Story 5.3 retry 시 이전 stage artifact가 올바르게 전달되는지
# ==============================================================================


class TestPipelineRetryArtifactReuse:
    """Pipeline retry 시 이전 stage 결과물 재사용 검증."""

    def test_build_retry_chain_m2_passes_m1_artifacts(self):
        """M2 retry chain이 M1 artifact를 첫 인자로 전달한다."""
        from core.tasks.pipeline_tasks import build_retry_chain

        pipeline_run_id = str(uuid4())
        m1_artifacts = {
            "suite_id": str(uuid4()),
            "artifact_path": "datasets/test/suite.json",
        }
        stage_configs = {
            "m1_config": {"template_id": str(uuid4())},
            "m2_config": {"metric_names": ["context_precision"]},
            "m3_config": {"evaluation_run_id": str(uuid4())},
        }

        with patch("core.tasks.pipeline_tasks.chain") as mock_chain:
            mock_chain.return_value = MagicMock()
            with (
                patch("core.tasks.pipeline_tasks.pipeline_run_m2") as mock_m2,
                patch("core.tasks.pipeline_tasks.pipeline_run_m3") as mock_m3,
                patch("core.tasks.pipeline_tasks.pipeline_finalize") as mock_fin,
            ):
                mock_m2.s = MagicMock(return_value=MagicMock())
                mock_m3.s = MagicMock(return_value=MagicMock())
                mock_fin.s = MagicMock(return_value=MagicMock())

                build_retry_chain(
                    pipeline_run_id=pipeline_run_id,
                    retry_stage="m2",
                    stage_configs=stage_configs,
                    previous_artifacts=m1_artifacts,
                )

            # M2 task 첫 인자가 m1_artifacts
            mock_m2.s.assert_called_once()
            call_args = mock_m2.s.call_args[0]
            assert call_args[0] == m1_artifacts
            assert call_args[1] == pipeline_run_id

    def test_pipeline_retry_preserves_original_config(self):
        """retry chain이 원본 stage_configs를 그대로 전달한다."""
        from core.tasks.pipeline_tasks import build_retry_chain

        stage_configs = {
            "m1_config": {"template_id": "tmpl-001"},
            "m2_config": {"metric_names": ["precision", "recall"]},
            "m3_config": {"top_k": 5},
        }

        with patch("core.tasks.pipeline_tasks.chain") as mock_chain:
            mock_chain.return_value = MagicMock()
            with (
                patch("core.tasks.pipeline_tasks.pipeline_run_m3") as mock_m3,
                patch("core.tasks.pipeline_tasks.pipeline_finalize") as mock_fin,
            ):
                mock_m3.s = MagicMock(return_value=MagicMock())
                mock_fin.s = MagicMock(return_value=MagicMock())

                build_retry_chain(
                    pipeline_run_id=str(uuid4()),
                    retry_stage="m3",
                    stage_configs=stage_configs,
                    previous_artifacts={"evaluation_run_id": str(uuid4())},
                )

            # M3 config가 전달됨
            mock_m3.s.assert_called_once()
            call_args = mock_m3.s.call_args[0]
            assert call_args[2] == stage_configs["m3_config"]


# ==============================================================================
# 6. M1 Template CRUD → M1 Generate 연동
#    Story 2.8 커스텀 템플릿 생성 후 generate에서 사용 가능 검증
# ==============================================================================


class TestM1TemplateCrudToGenerateIntegration:
    """커스텀 템플릿 CRUD → 생성 연동 검증."""

    @pytest.mark.asyncio
    async def test_feedback_generation_with_template_id(self, m1_service: M1Service):
        """FeedbackGenerationRequest에 template_id를 전달하여 생성이 정상 실행된다."""
        template_id = uuid4()
        m1_service.generate_test_cases = AsyncMock(return_value=_make_gen_response([_make_test_case()]))

        request = FeedbackGenerationRequest(
            optimization_run_id=uuid4(),
            weak_points=[
                WeakPoint(
                    area="retrieval",
                    metric_name="context_precision",
                    current_score=0.4,
                    target_score=0.8,
                    description="Below threshold",
                ),
            ],
            suggested_testcases=[],
            experiment_id=uuid4(),
            template_id=template_id,
            seed_data_path="datasets/test/corpus.json",
            base_num_questions=10,
        )

        result = await m1_service.generate_from_feedback(request)

        assert isinstance(result, FeedbackGenerationResponse)
        # generate_test_cases 호출 시 template_id가 전달됐는지 검증
        call_args = m1_service.generate_test_cases.call_args
        gen_request = call_args[0][0]
        assert gen_request.template_id == template_id

    @pytest.mark.asyncio
    async def test_feedback_mapper_passes_template_id_to_generation_request(self):
        """FeedbackMapper가 template_id를 GenerationRequest에 올바르게 전달한다."""
        template_id = uuid4()
        request = FeedbackGenerationRequest(
            optimization_run_id=uuid4(),
            weak_points=[
                WeakPoint(
                    area="generation",
                    metric_name="answer_relevancy",
                    current_score=0.5,
                    target_score=0.9,
                    description="Needs improvement",
                ),
            ],
            suggested_testcases=[
                SuggestedTestCase(
                    test_type="generation_optimization",
                    focus_area="generation",
                    description="Improve generation quality",
                    priority="high",
                ),
            ],
            experiment_id=uuid4(),
            template_id=template_id,
            seed_data_path="datasets/test/corpus.json",
            base_num_questions=10,
        )

        mapper = FeedbackMapper()
        gen_requests = mapper.map_all(request)

        assert len(gen_requests) > 0
        for req in gen_requests:
            assert req.template_id == template_id


# ==============================================================================
# 7. M3 Progress Monitoring 스키마 파싱 검증
#    Story 4.8 Trial progress 스키마가 올바르게 생성/파싱되는지
# ==============================================================================


class TestM3ProgressMonitoringIntegration:
    """M3 진행 상태 스키마 파싱 통합 검증."""

    def test_progress_response_from_celery_meta(self):
        """Celery task meta 형식에서 OptimizationProgressResponse를 생성할 수 있다."""
        # Celery update_state가 보내는 meta 형식 시뮬레이션
        celery_meta = {
            "step": "optimizing",
            "current_trial": 3,
            "total_trials": 10,
            "optimization_run_id": str(uuid4()),
            "trial_metrics": [
                {"trial_id": 1, "metrics": {"retrieval_f1": 0.75, "bleu": 0.60}, "status": "completed"},
                {"trial_id": 2, "metrics": {"retrieval_f1": 0.78, "bleu": 0.62}, "status": "completed"},
                {"trial_id": 3, "metrics": {"retrieval_f1": 0.80, "bleu": 0.65}, "status": "completed"},
            ],
        }

        response = OptimizationProgressResponse(
            task_id="celery-task-123",
            state="PROGRESS",
            current_trial=celery_meta["current_trial"],
            total_trials=celery_meta["total_trials"],
            trial_metrics=[TrialProgressEntry(**t) for t in celery_meta["trial_metrics"]],
            optimization_run_id=celery_meta["optimization_run_id"],
            step=celery_meta["step"],
        )

        assert response.state == "PROGRESS"
        assert response.current_trial == 3
        assert response.total_trials == 10
        assert len(response.trial_metrics) == 3
        assert response.trial_metrics[2].metrics["retrieval_f1"] == 0.80

    def test_progress_response_success_state(self):
        """SUCCESS 상태의 OptimizationProgressResponse가 유효하다."""
        response = OptimizationProgressResponse(
            task_id="celery-task-456",
            state="SUCCESS",
            result={
                "optimization_run_id": str(uuid4()),
                "improvement_rate": 12.5,
                "total_trials": 10,
            },
        )

        assert response.state == "SUCCESS"
        assert response.result is not None
        assert response.result["improvement_rate"] == 12.5
        assert response.trial_metrics is None

    def test_progress_response_failure_state(self):
        """FAILURE 상태의 OptimizationProgressResponse가 유효하다."""
        response = OptimizationProgressResponse(
            task_id="celery-task-789",
            state="FAILURE",
            error={"code": "OPTIMIZATION_FAILED", "message": "Out of memory"},
        )

        assert response.state == "FAILURE"
        assert response.error is not None
        assert response.error["code"] == "OPTIMIZATION_FAILED"

    def test_trial_progress_entry_immutability(self):
        """TrialProgressEntry는 frozen이므로 수정 불가."""
        entry = TrialProgressEntry(
            trial_id=1,
            metrics={"retrieval_f1": 0.75},
            status="completed",
        )

        with pytest.raises(ValidationError):
            entry.trial_id = 2


# ==============================================================================
# 8. 크로스 모듈 설정 일관성
#    M2/M3 Config YAML 스키마 간 독립성 + 패턴 일관성 검증
# ==============================================================================


class TestCrossModuleConfigConsistency:
    """M2/M3 설정 관리 패턴의 일관성 검증."""

    def test_m2_m3_config_yaml_independent(self):
        """M2 TestConfigYAML과 M3 OptimizationConfigYAML이 독립적 스키마이다."""
        m2_config = TestConfigYAML(
            agent_endpoint=AgentEndpointConfig(
                url="http://localhost:8080/agent",
                api_key="key1",
                name="test-agent",
            ),
            metric_names=[AVAILABLE_METRICS[0].name],
            name="m2-config",
        )

        m3_config = OptimizationConfigYAML(
            nodes=_make_node_selections(),
            metrics=_make_valid_m3_metrics(),
            project_dir="/opt/autorag",
            qa_data_path="qa.parquet",
            corpus_data_path="corpus.parquet",
            name="m3-config",
        )

        # 두 스키마는 독립적
        assert type(m2_config) is not type(m3_config)
        # 둘 다 YAML 직렬화 가능
        m2_yaml = yaml.dump(m2_config.model_dump(mode="json"))
        m3_yaml = yaml.dump(m3_config.model_dump(mode="json"))
        assert len(m2_yaml) > 0
        assert len(m3_yaml) > 0

    def test_m2_m3_export_response_pattern_consistent(self, m2_service: M2Service, m3_service: M3Service):
        """M2와 M3의 export 응답이 동일한 패턴(yaml_content + name)을 따른다."""
        m2_request = TestConfigExportRequest(
            metric_names=[AVAILABLE_METRICS[0].name],
            agent_endpoint=AgentEndpointConfig(
                url="http://localhost:8080/agent",
                api_key="key1",
                name="test",
            ),
            name="m2-test",
        )
        m2_result = m2_service.export_config(m2_request)

        m3_request = OptConfigExportRequest(
            nodes=_make_node_selections(),
            metrics=_make_valid_m3_metrics(),
            project_dir="/opt/autorag",
            qa_data_path="qa.parquet",
            corpus_data_path="corpus.parquet",
            name="m3-test",
        )
        m3_result = m3_service.export_config(m3_request)

        # 둘 다 yaml_content와 name 필드를 가짐
        assert hasattr(m2_result, "yaml_content")
        assert hasattr(m2_result, "name")
        assert hasattr(m3_result, "yaml_content")
        assert hasattr(m3_result, "name")

        # 둘 다 유효한 YAML
        m2_parsed = yaml.safe_load(m2_result.yaml_content)
        m3_parsed = yaml.safe_load(m3_result.yaml_content)
        assert isinstance(m2_parsed, dict)
        assert isinstance(m3_parsed, dict)


# ==============================================================================
# 9. M3 Feedback Transfer → M1 Celery Task 트리거 전체 흐름
#    Story 5.2 M3→M1 피드백에서 Celery task 인자 S3 경로만 전달 검증
# ==============================================================================


class TestFeedbackTransferToCeleryTaskIntegration:
    """M3 피드백 전달 → Celery task 트리거 시 S3 경로 전달 규칙 검증."""

    def test_celery_feedback_task_only_receives_scalar_args(self):
        """run_feedback_generation Celery task 인자가 S3 경로(str)와 설정값(int)만 허용한다."""
        import inspect

        from core.tasks.m1_tasks import run_feedback_generation

        sig = inspect.signature(run_feedback_generation)
        params = list(sig.parameters.keys())

        # self (bind=True) 제외
        arg_params = [p for p in params if p != "self"]

        for param_name in arg_params:
            param = sig.parameters[param_name]
            annotation = param.annotation
            if annotation is not inspect.Parameter.empty:
                assert annotation in (str, int), (
                    f"Celery task 인자 {param_name}의 타입이 {annotation}입니다. "
                    "S3 경로(str) 또는 설정값(int)만 허용됩니다."
                )

    @pytest.mark.asyncio
    async def test_transfer_feedback_saves_to_s3_first(self, m3_service: M3Service, mock_storage):
        """M3Service.transfer_feedback이 S3 저장을 먼저 수행한다."""
        request = TransferFeedbackRequest(
            optimization_run_id=uuid4(),
            weak_points=[
                WeakPoint(
                    area="retrieval",
                    metric_name="context_precision",
                    current_score=0.4,
                    target_score=0.8,
                    description="Below threshold",
                ),
            ],
            suggested_testcases=[],
            experiment_id=uuid4(),
            template_id=uuid4(),
            seed_data_path="datasets/test/corpus.json",
        )

        # delay()를 막지 않으면 공유 브로커에 진짜 메시지가 가고 워커가 없는 S3 키를 찾다 실패한다
        with patch("core.tasks.m1_tasks.run_feedback_generation.delay") as delay:
            delay.return_value.id = "task-1"
            result = await m3_service.transfer_feedback(request)

        assert isinstance(result, TransferFeedbackResponse)
        mock_storage.upload.assert_called_once()
        assert result.total_weak_points == 1
        assert result.generation_task_id == "task-1"


# ==============================================================================
# 10. M2 Config Save/Load ↔ StorageAdapter 연동
#     Story 3.8 YAML 설정 S3 저장/로딩 전체 체인
# ==============================================================================


class TestM2ConfigStorageIntegration:
    """M2 YAML 설정 S3 저장 → 로딩 체인 검증."""

    @pytest.mark.asyncio
    async def test_save_config_uploads_to_s3(self, m2_service: M2Service, mock_storage):
        """save_config가 S3에 YAML을 업로드한다."""
        config = TestConfigYAML(
            agent_endpoint=AgentEndpointConfig(
                url="http://localhost:8080/agent",
                api_key="key123",
                name="save-test",
            ),
            metric_names=[AVAILABLE_METRICS[0].name],
            name="save-config-test",
        )

        result = await m2_service.save_config(config)

        assert result.name == "save-config-test"
        assert "configs/m2/" in result.s3_path
        mock_storage.upload.assert_called_once()

    @pytest.mark.asyncio
    async def test_load_config_downloads_from_s3(self, m2_service: M2Service, mock_storage):
        """load_config가 S3에서 YAML을 다운로드하고 파싱한다."""
        config_data = TestConfigYAML(
            agent_endpoint=AgentEndpointConfig(
                url="http://localhost:8080/agent",
                api_key="key456",
                name="load-test",
            ),
            metric_names=[AVAILABLE_METRICS[0].name],
            name="load-config-test",
        )
        yaml_bytes = yaml.dump(
            config_data.model_dump(mode="json"),
            default_flow_style=False,
            allow_unicode=True,
        ).encode("utf-8")
        mock_storage.download = MagicMock(return_value=yaml_bytes)

        result = await m2_service.load_config("test-config-id")

        assert isinstance(result, TestConfigYAML)
        assert result.name == "load-config-test"
        mock_storage.download.assert_called_once()


# ==============================================================================
# 11. M3 Config Save/Load ↔ StorageAdapter 연동
#     Story 4.7 YAML 설정 S3 저장/로딩 전체 체인
# ==============================================================================


class TestM3ConfigStorageIntegration:
    """M3 YAML 설정 S3 저장 → 로딩 체인 검증."""

    @pytest.mark.asyncio
    async def test_save_config_uploads_to_s3(self, m3_service: M3Service, mock_storage):
        """save_config가 S3에 YAML을 업로드한다."""
        config = OptimizationConfigYAML(
            nodes=_make_node_selections(),
            metrics=_make_valid_m3_metrics(),
            project_dir="/opt/autorag",
            qa_data_path="qa.parquet",
            corpus_data_path="corpus.parquet",
            name="save-m3-test",
        )

        result = await m3_service.save_config(config)

        assert result.name == "save-m3-test"
        assert "configs/m3/" in result.s3_path
        mock_storage.upload.assert_called_once()

    @pytest.mark.asyncio
    async def test_load_config_downloads_from_s3(self, m3_service: M3Service, mock_storage):
        """load_config가 S3에서 YAML을 다운로드하고 파싱한다."""
        config_data = OptimizationConfigYAML(
            nodes=_make_node_selections(),
            metrics=_make_valid_m3_metrics(),
            project_dir="/opt/autorag",
            qa_data_path="qa.parquet",
            corpus_data_path="corpus.parquet",
            name="load-m3-test",
        )
        yaml_bytes = yaml.dump(
            config_data.model_dump(mode="json"),
            default_flow_style=False,
            allow_unicode=True,
        ).encode("utf-8")
        mock_storage.download = MagicMock(return_value=yaml_bytes)

        result = await m3_service.load_config("test-m3-config-id")

        assert isinstance(result, OptimizationConfigYAML)
        assert result.name == "load-m3-test"
        mock_storage.download.assert_called_once()

    @pytest.mark.asyncio
    async def test_load_nonexistent_config_raises_error(self, m3_service: M3Service, mock_storage):
        """존재하지 않는 config_id는 OptimizationError(CONFIG_NOT_FOUND)."""
        from core.exceptions import StorageError

        mock_storage.download = MagicMock(
            side_effect=StorageError(
                message="Key not found",
                error_code="STORAGE_DOWNLOAD_FAILED",
            )
        )

        with pytest.raises(OptimizationError) as exc_info:
            await m3_service.load_config("nonexistent-id")
        assert exc_info.value.error_code == "CONFIG_NOT_FOUND"
