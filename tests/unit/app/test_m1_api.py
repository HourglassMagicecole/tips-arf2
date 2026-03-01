"""M1 API 엔드포인트 단위 테스트.

GET /api/v1/m1/templates, GET /api/v1/m1/templates/{template_id},
POST /api/v1/m1/generate, POST /api/v1/m1/seed-data,
POST /api/v1/m1/batch, GET /api/v1/m1/batch/{task_id}/progress를 검증한다.

Mock 사용: get_db_session, get_autorag_adapter, get_cost_tracker, get_storage_adapter,
           Celery run_batch_generation.delay, AsyncResult (외부 서비스).
내부 모듈 (TemplateService, M1Service, Template, APIResponse) — 실제 객체 사용.
"""

from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.dependencies import (
    get_autorag_adapter,
    get_cost_tracker,
    get_db_session,
    get_ragas_adapter,
    get_settings,
    get_storage_adapter,
)
from app.main import create_app
from core.adapters.autorag_adapter import AutoRAGAdapter
from core.adapters.ragas_adapter import RAGASAdapter
from core.adapters.storage_adapter import StorageAdapter
from core.config import Settings
from core.exceptions import DataGenerationError
from core.middleware.cost_tracker import LLMCostTracker
from core.models.template import Template
from core.schemas.evaluation_result import MetricScores
from core.schemas.test_case import (
    TestCase,
    TestCaseExpectedOutput,
    TestCaseInput,
    TestType,
)


@pytest.fixture
def test_settings():
    """테스트용 Settings."""
    return Settings(
        database_url="postgresql+asyncpg://test:test@localhost:5432/test_db",
        redis_url="redis://localhost:6379/1",
        s3_endpoint_url="http://localhost:9000",
        s3_access_key="testkey",
        s3_secret_key="testsecret",
        s3_bucket_name="test-bucket",
    )


@pytest.fixture
def sample_templates():
    """테스트용 Template ORM 인스턴스 리스트."""
    now = datetime.now(timezone.utc)
    templates = [
        Template(
            id=uuid4(),
            name="역량진단 - 기능 검증",
            agent_type="역량진단",
            category="testing",
            prompt_template="역량진단 기능 검증 프롬프트",
            parameters={"default_qa_count": 50, "language": "ko"},
            is_default=True,
        ),
        Template(
            id=uuid4(),
            name="상담 - 학습 데이터",
            agent_type="상담",
            category="training",
            prompt_template="상담 학습 데이터 프롬프트",
            parameters={"default_qa_count": 30, "language": "ko"},
            is_default=True,
        ),
    ]
    for t in templates:
        t.created_at = now
        t.updated_at = now
    return templates


def _make_client_for_list(test_settings, templates_to_return):
    """list 엔드포인트용 TestClient를 생성한다."""
    app = create_app(settings=test_settings)

    mock_session = AsyncMock()
    mock_result = MagicMock()
    mock_result.scalars.return_value.all.return_value = templates_to_return
    mock_session.execute.return_value = mock_result

    async def override_get_db_session():
        yield mock_session

    app.dependency_overrides[get_db_session] = override_get_db_session
    app.dependency_overrides[get_settings] = lambda: test_settings

    return TestClient(app)


def _make_client_for_get(test_settings, template_or_none):
    """단일 조회 엔드포인트용 TestClient를 생성한다."""
    app = create_app(settings=test_settings)

    mock_session = AsyncMock()
    mock_session.get.return_value = template_or_none

    async def override_get_db_session():
        yield mock_session

    app.dependency_overrides[get_db_session] = override_get_db_session
    app.dependency_overrides[get_settings] = lambda: test_settings

    return TestClient(app)


class TestListTemplatesAPI:
    """GET /api/v1/m1/templates 엔드포인트 검증."""

    def test_list_templates_200(self, test_settings, sample_templates) -> None:
        """정상 조회: 200 OK."""
        client = _make_client_for_list(test_settings, sample_templates)
        response = client.get("/api/v1/m1/templates")
        assert response.status_code == 200

    def test_list_templates_apiresponse_format(self, test_settings, sample_templates) -> None:
        """APIResponse 형식 반환."""
        client = _make_client_for_list(test_settings, sample_templates)
        response = client.get("/api/v1/m1/templates")
        data = response.json()

        assert data["status"] == "success"
        assert "data" in data
        assert "templates" in data["data"]
        assert "total" in data["data"]

    def test_list_templates_total_count(self, test_settings, sample_templates) -> None:
        """total이 실제 목록 수와 일치한다."""
        client = _make_client_for_list(test_settings, sample_templates)
        response = client.get("/api/v1/m1/templates")
        data = response.json()

        assert data["data"]["total"] == len(sample_templates)

    def test_list_templates_filter_agent_type(self, test_settings, sample_templates) -> None:
        """agent_type 쿼리 파라미터로 필터링."""
        filtered = [t for t in sample_templates if t.agent_type == "역량진단"]
        client = _make_client_for_list(test_settings, filtered)
        response = client.get("/api/v1/m1/templates?agent_type=역량진단")
        data = response.json()

        assert response.status_code == 200
        for tmpl in data["data"]["templates"]:
            assert tmpl["agent_type"] == "역량진단"

    def test_list_templates_empty(self, test_settings) -> None:
        """빈 결과: 빈 리스트 + total=0."""
        client = _make_client_for_list(test_settings, [])
        response = client.get("/api/v1/m1/templates")
        data = response.json()

        assert data["status"] == "success"
        assert data["data"]["templates"] == []
        assert data["data"]["total"] == 0

    def test_list_templates_has_metadata(self, test_settings, sample_templates) -> None:
        """응답에 metadata가 포함된다."""
        client = _make_client_for_list(test_settings, sample_templates)
        response = client.get("/api/v1/m1/templates")
        data = response.json()

        assert "metadata" in data

    def test_list_templates_has_required_fields(self, test_settings, sample_templates) -> None:
        """템플릿 응답에 필수 필드가 포함된다."""
        client = _make_client_for_list(test_settings, sample_templates)
        response = client.get("/api/v1/m1/templates")
        data = response.json()

        if data["data"]["templates"]:
            tmpl = data["data"]["templates"][0]
            for field in [
                "id",
                "name",
                "agent_type",
                "category",
                "prompt_template",
                "parameters",
                "is_default",
            ]:
                assert field in tmpl, f"Missing field: {field}"


class TestGetTemplateAPI:
    """GET /api/v1/m1/templates/{template_id} 엔드포인트 검증."""

    def test_get_template_200(self, test_settings, sample_templates) -> None:
        """존재하는 template_id: 200 OK."""
        template = sample_templates[0]
        client = _make_client_for_get(test_settings, template)
        response = client.get(f"/api/v1/m1/templates/{template.id}")
        assert response.status_code == 200

    def test_get_template_apiresponse_format(self, test_settings, sample_templates) -> None:
        """APIResponse 형식 반환."""
        template = sample_templates[0]
        client = _make_client_for_get(test_settings, template)
        response = client.get(f"/api/v1/m1/templates/{template.id}")
        data = response.json()

        assert data["status"] == "success"
        assert "data" in data

    def test_get_template_not_found(self, test_settings) -> None:
        """존재하지 않는 ID: 에러 응답 (400)."""
        client = _make_client_for_get(test_settings, None)
        response = client.get(f"/api/v1/m1/templates/{uuid4()}")
        assert response.status_code in (400, 404)

    def test_get_template_error_has_code(self, test_settings) -> None:
        """에러 응답에 error.code가 포함된다."""
        client = _make_client_for_get(test_settings, None)
        response = client.get(f"/api/v1/m1/templates/{uuid4()}")
        data = response.json()

        assert data["status"] == "error"
        assert "error" in data
        assert data["error"]["code"] == "TEMPLATE_NOT_FOUND"


# ==============================================================================
# POST /api/v1/m1/generate
# ==============================================================================


def _make_client_for_generate(test_settings, template_or_none, autorag_return=None):
    """generate 엔드포인트용 TestClient를 생성한다."""
    app = create_app(settings=test_settings)

    mock_session = AsyncMock()
    mock_session.get.return_value = template_or_none

    mock_autorag = MagicMock(spec=AutoRAGAdapter)
    mock_autorag.create_qa_data.return_value = "datasets/test/qa.parquet"
    mock_autorag.parquet_to_testcases.return_value = autorag_return or [
        TestCase(
            input=TestCaseInput(query="테스트 질문", context=["문서"]),
            expected_output=TestCaseExpectedOutput(response="기대 응답", retrieval_gt=["doc_1"]),
            test_type=TestType.TESTING,
        ),
    ]

    mock_tracker = AsyncMock(spec=LLMCostTracker)
    mock_tracker.track_call.return_value = MagicMock(estimated_cost_usd=0.05)

    mock_storage = MagicMock(spec=StorageAdapter)
    mock_storage.download.return_value = b"seed data content"  # S3→bytes 반환 계약 준수
    mock_storage.default_bucket = "tips-arf2"

    async def override_get_db_session():
        yield mock_session

    app.dependency_overrides[get_db_session] = override_get_db_session
    app.dependency_overrides[get_settings] = lambda: test_settings
    app.dependency_overrides[get_autorag_adapter] = lambda: mock_autorag
    app.dependency_overrides[get_cost_tracker] = lambda: mock_tracker
    app.dependency_overrides[get_storage_adapter] = lambda: mock_storage

    return TestClient(app)


class TestGenerateAPI:
    """POST /api/v1/m1/generate 엔드포인트 검증."""

    def test_generate_200(self, test_settings, sample_templates) -> None:
        """정상 요청: 200 OK."""
        template = sample_templates[0]
        client = _make_client_for_generate(test_settings, template)
        response = client.post(
            "/api/v1/m1/generate",
            json={
                "template_id": str(template.id),
                "test_type": "testing",
                "num_questions": 10,
                "seed_data_path": "datasets/test/seed.txt",
            },
        )
        assert response.status_code == 200

    def test_generate_apiresponse_format(self, test_settings, sample_templates) -> None:
        """APIResponse 형식으로 GenerationResponse를 반환한다."""
        template = sample_templates[0]
        client = _make_client_for_generate(test_settings, template)
        response = client.post(
            "/api/v1/m1/generate",
            json={
                "template_id": str(template.id),
                "test_type": "testing",
                "num_questions": 10,
                "seed_data_path": "datasets/test/seed.txt",
            },
        )
        data = response.json()
        assert data["status"] == "success"
        assert "data" in data
        assert "test_cases" in data["data"]
        assert "total_generated" in data["data"]

    def test_generate_validation_error(self, test_settings, sample_templates) -> None:
        """num_questions 범위 초과 시 422 Validation Error."""
        template = sample_templates[0]
        client = _make_client_for_generate(test_settings, template)
        response = client.post(
            "/api/v1/m1/generate",
            json={
                "template_id": str(template.id),
                "test_type": "testing",
                "num_questions": 9999,
                "seed_data_path": "datasets/test/seed.txt",
            },
        )
        assert response.status_code == 422

    def test_generate_template_not_found(self, test_settings) -> None:
        """존재하지 않는 template_id 시 에러 응답."""
        client = _make_client_for_generate(test_settings, None)
        response = client.post(
            "/api/v1/m1/generate",
            json={
                "template_id": str(uuid4()),
                "test_type": "testing",
                "num_questions": 10,
                "seed_data_path": "datasets/test/seed.txt",
            },
        )
        assert response.status_code == 400
        data = response.json()
        assert data["status"] == "error"
        assert data["error"]["code"] == "TEMPLATE_NOT_FOUND"


# ==============================================================================
# POST /api/v1/m1/seed-data
# ==============================================================================


def _make_client_for_seed_data(test_settings, upload_return="datasets/upload/test.txt"):
    """seed-data 엔드포인트용 TestClient를 생성한다."""
    app = create_app(settings=test_settings)

    mock_storage = MagicMock(spec=StorageAdapter)
    mock_storage.upload.return_value = upload_return

    app.dependency_overrides[get_settings] = lambda: test_settings
    app.dependency_overrides[get_storage_adapter] = lambda: mock_storage

    return TestClient(app)


class TestSeedDataAPI:
    """POST /api/v1/m1/seed-data 시드 데이터 업로드 검증."""

    def test_upload_normal(self, test_settings) -> None:
        """정상 파일 업로드 시 S3 경로가 응답에 포함된다."""
        client = _make_client_for_seed_data(test_settings)
        response = client.post(
            "/api/v1/m1/seed-data",
            files={"file": ("test.txt", b"test content", "text/plain")},
        )
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "success"
        assert "s3_path" in data["data"]

    def test_upload_unsupported_extension(self, test_settings) -> None:
        """지원하지 않는 확장자 시 에러 응답."""
        client = _make_client_for_seed_data(test_settings)
        response = client.post(
            "/api/v1/m1/seed-data",
            files={"file": ("test.exe", b"binary content", "application/octet-stream")},
        )
        assert response.status_code == 400
        data = response.json()
        assert data["status"] == "error"

    def test_upload_pdf_supported(self, test_settings) -> None:
        """PDF 확장자는 지원된다."""
        client = _make_client_for_seed_data(test_settings)
        response = client.post(
            "/api/v1/m1/seed-data",
            files={"file": ("document.pdf", b"pdf content", "application/pdf")},
        )
        assert response.status_code == 200


# ==============================================================================
# POST /api/v1/m1/validate
# ==============================================================================

_HIGH_SCORES = MetricScores(
    faithfulness=0.85,
    answer_relevancy=0.92,
    context_precision=None,
    context_recall=None,
    context_f1=None,
    ndcg=None,
)


def _make_client_for_validate(test_settings, ragas_return=None, ragas_error=None):
    """validate 엔드포인트용 TestClient를 생성한다."""
    app = create_app(settings=test_settings)

    mock_ragas = MagicMock(spec=RAGASAdapter)
    if ragas_error:
        mock_ragas.run_evaluation.side_effect = ragas_error
    else:
        mock_ragas.run_evaluation.return_value = ragas_return or [_HIGH_SCORES]

    mock_tracker = AsyncMock(spec=LLMCostTracker)
    mock_tracker.track_call.return_value = MagicMock(estimated_cost_usd=0.03)

    app.dependency_overrides[get_settings] = lambda: test_settings
    app.dependency_overrides[get_ragas_adapter] = lambda: mock_ragas
    app.dependency_overrides[get_cost_tracker] = lambda: mock_tracker

    return TestClient(app)


class TestValidateAPI:
    """POST /api/v1/m1/validate 엔드포인트 검증."""

    def test_validate_200(self, test_settings) -> None:
        """정상 요청: 200 OK + APIResponse 형식."""
        client = _make_client_for_validate(test_settings)
        response = client.post(
            "/api/v1/m1/validate",
            json={
                "test_cases": [
                    {
                        "input": {"query": "q", "context": ["c"]},
                        "expected_output": {"response": "r", "retrieval_gt": []},
                        "test_type": "testing",
                    }
                ]
            },
        )
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "success"
        assert "validated_cases" in data["data"]

    def test_validate_empty_422(self, test_settings) -> None:
        """빈 test_cases: 422 Validation Error."""
        client = _make_client_for_validate(test_settings)
        response = client.post(
            "/api/v1/m1/validate",
            json={"test_cases": []},
        )
        assert response.status_code == 422

    def test_validate_ragas_failure(self, test_settings) -> None:
        """RAGAS 실패 시 에러 응답."""
        client = _make_client_for_validate(
            test_settings,
            ragas_error=DataGenerationError(message="실패", error_code="RAGAS_EVALUATION_FAILED"),
        )
        response = client.post(
            "/api/v1/m1/validate",
            json={
                "test_cases": [
                    {
                        "input": {"query": "q", "context": ["c"]},
                        "expected_output": {"response": "r", "retrieval_gt": []},
                        "test_type": "testing",
                    }
                ]
            },
        )
        assert response.status_code == 400
        data = response.json()
        assert data["status"] == "error"


# ==============================================================================
# POST /api/v1/m1/batch
# ==============================================================================


def _make_client_for_batch(test_settings, experiment_or_none):
    """batch 엔드포인트용 TestClient를 생성한다.

    Celery run_batch_generation.delay를 mock한다 (외부 인프라).
    """
    app = create_app(settings=test_settings)

    mock_session = AsyncMock()
    mock_session.get.return_value = experiment_or_none

    async def override_get_db_session():
        yield mock_session

    app.dependency_overrides[get_db_session] = override_get_db_session
    app.dependency_overrides[get_settings] = lambda: test_settings

    return TestClient(app)


def _batch_request_json(experiment_id, num_items=1):
    """배치 요청 JSON을 생성한다."""
    items = [
        {
            "template_id": str(uuid4()),
            "test_type": "testing",
            "num_questions": 10,
            "seed_data_path": f"datasets/test/seed_{i}.txt",
        }
        for i in range(num_items)
    ]
    return {
        "experiment_id": str(experiment_id),
        "suite_name": "테스트 스위트",
        "items": items,
    }


class TestBatchAPI:
    """POST /api/v1/m1/batch 엔드포인트 검증."""

    @patch("app.api.v1.m1.run_batch_generation")
    def test_batch_200(self, mock_task, test_settings) -> None:
        """정상 요청: 200 OK + Celery task_id 반환."""
        from core.models.experiment import Experiment

        experiment = Experiment(id=uuid4(), name="test-exp", description="테스트")
        mock_task.delay.return_value = MagicMock(id="celery-task-id-123")
        client = _make_client_for_batch(test_settings, experiment)

        response = client.post(
            "/api/v1/m1/batch",
            json=_batch_request_json(experiment.id),
        )
        assert response.status_code == 200

    @patch("app.api.v1.m1.run_batch_generation")
    def test_batch_apiresponse_format(self, mock_task, test_settings) -> None:
        """APIResponse 형식으로 BatchGenerationResponse를 반환한다."""
        from core.models.experiment import Experiment

        experiment = Experiment(id=uuid4(), name="test-exp", description="테스트")
        mock_task.delay.return_value = MagicMock(id="celery-task-id-456")
        client = _make_client_for_batch(test_settings, experiment)

        response = client.post(
            "/api/v1/m1/batch",
            json=_batch_request_json(experiment.id, num_items=2),
        )
        data = response.json()

        assert data["status"] == "success"
        assert "data" in data
        assert data["data"]["task_id"] == "celery-task-id-456"
        assert data["data"]["suite_name"] == "테스트 스위트"
        assert data["data"]["total_items"] == 2
        assert data["data"]["status"] == "queued"

    @patch("app.api.v1.m1.run_batch_generation")
    def test_batch_has_metadata(self, mock_task, test_settings) -> None:
        """응답에 metadata가 포함된다."""
        from core.models.experiment import Experiment

        experiment = Experiment(id=uuid4(), name="test-exp", description="테스트")
        mock_task.delay.return_value = MagicMock(id="task-id")
        client = _make_client_for_batch(test_settings, experiment)

        response = client.post(
            "/api/v1/m1/batch",
            json=_batch_request_json(experiment.id),
        )
        data = response.json()
        assert "metadata" in data
        assert "requested_at" in data["metadata"]

    def test_batch_empty_items_422(self, test_settings) -> None:
        """빈 items 리스트: 422 Validation Error."""
        client = _make_client_for_batch(test_settings, None)
        response = client.post(
            "/api/v1/m1/batch",
            json={
                "experiment_id": str(uuid4()),
                "suite_name": "empty-suite",
                "items": [],
            },
        )
        assert response.status_code == 422

    def test_batch_over_max_items_422(self, test_settings) -> None:
        """21개 items: 422 Validation Error (최대 20개)."""
        client = _make_client_for_batch(test_settings, None)
        response = client.post(
            "/api/v1/m1/batch",
            json=_batch_request_json(uuid4(), num_items=21),
        )
        assert response.status_code == 422

    def test_batch_experiment_not_found(self, test_settings) -> None:
        """존재하지 않는 experiment_id: 에러 응답 (400)."""
        client = _make_client_for_batch(test_settings, None)
        response = client.post(
            "/api/v1/m1/batch",
            json=_batch_request_json(uuid4()),
        )
        assert response.status_code == 400
        data = response.json()
        assert data["status"] == "error"
        assert data["error"]["code"] == "EXPERIMENT_NOT_FOUND"

    @patch("app.api.v1.m1.run_batch_generation")
    def test_batch_celery_delay_called(self, mock_task, test_settings) -> None:
        """Celery delay()가 올바른 인수로 호출된다."""
        from core.models.experiment import Experiment

        experiment = Experiment(id=uuid4(), name="test-exp", description="테스트")
        mock_task.delay.return_value = MagicMock(id="task-id")
        client = _make_client_for_batch(test_settings, experiment)

        request_json = _batch_request_json(experiment.id, num_items=3)
        client.post("/api/v1/m1/batch", json=request_json)

        mock_task.delay.assert_called_once()
        call_kwargs = mock_task.delay.call_args.kwargs
        assert call_kwargs["experiment_id"] == str(experiment.id)
        assert call_kwargs["suite_name"] == "테스트 스위트"
        assert len(call_kwargs["items"]) == 3


# ==============================================================================
# GET /api/v1/m1/batch/{task_id}/progress
# ==============================================================================


class TestBatchProgressAPI:
    """GET /api/v1/m1/batch/{task_id}/progress 엔드포인트 검증."""

    @patch("app.api.v1.m1.AsyncResult")
    def test_progress_pending(self, mock_async_result_cls, test_settings) -> None:
        """PENDING 상태: status=PENDING, progress=0."""
        mock_result = MagicMock()
        mock_result.state = "PENDING"
        mock_async_result_cls.return_value = mock_result

        app = create_app(settings=test_settings)
        app.dependency_overrides[get_settings] = lambda: test_settings
        client = TestClient(app)

        response = client.get("/api/v1/m1/batch/task-123/progress")
        assert response.status_code == 200
        data = response.json()

        assert data["status"] == "success"
        assert data["data"]["task_id"] == "task-123"
        assert data["data"]["status"] == "PENDING"
        assert data["data"]["progress_percent"] == 0.0

    @patch("app.api.v1.m1.AsyncResult")
    def test_progress_in_progress(self, mock_async_result_cls, test_settings) -> None:
        """PROGRESS 상태: 진행률 계산."""
        mock_result = MagicMock()
        mock_result.state = "PROGRESS"
        mock_result.info = {"completed": 3, "total": 5}
        mock_async_result_cls.return_value = mock_result

        app = create_app(settings=test_settings)
        app.dependency_overrides[get_settings] = lambda: test_settings
        client = TestClient(app)

        response = client.get("/api/v1/m1/batch/task-456/progress")
        data = response.json()

        assert data["data"]["status"] == "PROGRESS"
        assert data["data"]["completed_items"] == 3
        assert data["data"]["total_items"] == 5
        assert data["data"]["progress_percent"] == 60.0

    @patch("app.api.v1.m1.AsyncResult")
    def test_progress_success(self, mock_async_result_cls, test_settings) -> None:
        """SUCCESS 상태: 100% + BatchResultResponse 포함."""
        suite_id = uuid4()
        mock_result = MagicMock()
        mock_result.state = "SUCCESS"
        mock_result.result = {
            "suite_id": str(suite_id),
            "artifact_path": "test-suites/abc.json",
            "total_cases": 30,
            "generation_time_seconds": 10.5,
            "llm_time_seconds": 8.2,
            "estimated_cost_usd": 0.15,
        }
        mock_async_result_cls.return_value = mock_result

        app = create_app(settings=test_settings)
        app.dependency_overrides[get_settings] = lambda: test_settings
        client = TestClient(app)

        response = client.get("/api/v1/m1/batch/task-789/progress")
        data = response.json()

        assert data["data"]["status"] == "SUCCESS"
        assert data["data"]["progress_percent"] == 100.0
        assert data["data"]["result"] is not None
        assert data["data"]["result"]["suite_id"] == str(suite_id)
        assert data["data"]["result"]["total_cases"] == 30

    @patch("app.api.v1.m1.AsyncResult")
    def test_progress_success_uses_total_items_over_total_cases(
        self, mock_async_result_cls, test_settings
    ) -> None:
        """SUCCESS 상태: total_items가 있으면 total_cases 대신 우선 사용한다."""
        suite_id = uuid4()
        mock_result = MagicMock()
        mock_result.state = "SUCCESS"
        mock_result.result = {
            "suite_id": str(suite_id),
            "artifact_path": "test-suites/abc.json",
            "total_cases": 30,
            "total_items": 5,  # 원본 item 수
            "generation_time_seconds": 10.5,
            "llm_time_seconds": 8.2,
            "estimated_cost_usd": 0.15,
        }
        mock_async_result_cls.return_value = mock_result

        app = create_app(settings=test_settings)
        app.dependency_overrides[get_settings] = lambda: test_settings
        client = TestClient(app)

        response = client.get("/api/v1/m1/batch/task-items/progress")
        data = response.json()

        assert data["data"]["status"] == "SUCCESS"
        assert data["data"]["completed_items"] == 5
        assert data["data"]["total_items"] == 5
        assert data["data"]["progress_percent"] == 100.0

    @patch("app.api.v1.m1.AsyncResult")
    def test_progress_success_fallback_to_total_cases(
        self, mock_async_result_cls, test_settings
    ) -> None:
        """SUCCESS 상태: total_items가 없으면 total_cases로 fallback한다."""
        suite_id = uuid4()
        mock_result = MagicMock()
        mock_result.state = "SUCCESS"
        mock_result.result = {
            "suite_id": str(suite_id),
            "artifact_path": "test-suites/abc.json",
            "total_cases": 30,
            "generation_time_seconds": 10.5,
            "llm_time_seconds": 8.2,
            "estimated_cost_usd": 0.15,
        }
        mock_async_result_cls.return_value = mock_result

        app = create_app(settings=test_settings)
        app.dependency_overrides[get_settings] = lambda: test_settings
        client = TestClient(app)

        response = client.get("/api/v1/m1/batch/task-fallback/progress")
        data = response.json()

        assert data["data"]["completed_items"] == 30
        assert data["data"]["total_items"] == 30

    @patch("app.api.v1.m1.AsyncResult")
    def test_progress_failure(self, mock_async_result_cls, test_settings) -> None:
        """FAILURE 상태: error 메시지 포함."""
        mock_result = MagicMock()
        mock_result.state = "FAILURE"
        mock_result.info = Exception("작업 실패")
        mock_async_result_cls.return_value = mock_result

        app = create_app(settings=test_settings)
        app.dependency_overrides[get_settings] = lambda: test_settings
        client = TestClient(app)

        response = client.get("/api/v1/m1/batch/task-fail/progress")
        data = response.json()

        assert data["data"]["status"] == "FAILURE"
        assert data["data"]["progress_percent"] == 0.0
        assert data["data"]["error"] is not None
        assert "작업 실패" in data["data"]["error"]

    @patch("app.api.v1.m1.AsyncResult")
    def test_progress_apiresponse_format(self, mock_async_result_cls, test_settings) -> None:
        """APIResponse 형식 확인."""
        mock_result = MagicMock()
        mock_result.state = "PENDING"
        mock_async_result_cls.return_value = mock_result

        app = create_app(settings=test_settings)
        app.dependency_overrides[get_settings] = lambda: test_settings
        client = TestClient(app)

        response = client.get("/api/v1/m1/batch/task-any/progress")
        data = response.json()

        assert data["status"] == "success"
        assert "data" in data
        assert "metadata" in data

    @patch("app.api.v1.m1.AsyncResult")
    def test_progress_unknown_state(self, mock_async_result_cls, test_settings) -> None:
        """알 수 없는 상태: 기본 응답."""
        mock_result = MagicMock()
        mock_result.state = "REVOKED"
        mock_async_result_cls.return_value = mock_result

        app = create_app(settings=test_settings)
        app.dependency_overrides[get_settings] = lambda: test_settings
        client = TestClient(app)

        response = client.get("/api/v1/m1/batch/task-revoked/progress")
        data = response.json()

        assert data["data"]["status"] == "REVOKED"
        assert data["data"]["task_id"] == "task-revoked"
