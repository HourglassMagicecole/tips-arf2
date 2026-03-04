"""M1 벤치마크 API 엔드포인트 단위 테스트.

POST /api/v1/m1/benchmark 엔드포인트를 검증한다.

Mock 사용: RAGASAdapter, LLMCostTracker (외부 서비스만 Mock).
내부 모듈 (M1Validator, BenchmarkResult, APIResponse) — 실제 객체 사용 (가능한 범위).
"""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.dependencies import get_cost_tracker, get_ragas_adapter
from app.main import create_app
from core.adapters.ragas_adapter import RAGASAdapter
from core.middleware.cost_tracker import LLMCostTracker
from modules.m1.schemas import BenchmarkResult


def _make_test_case(validation_status: str = "PENDING") -> dict:
    """테스트용 TestCase dict를 생성한다."""
    return {
        "id": str(uuid4()),
        "test_type": "testing",
        "input": {"query": "테스트 질문입니다"},
        "expected_output": {"response": "테스트 응답입니다"},
        "validation_status": validation_status,
    }


def _make_benchmark_result(
    tp: int = 2, fp: int = 0, fn: int = 0, tn: int = 1
) -> BenchmarkResult:
    """테스트용 BenchmarkResult를 생성한다."""
    total = tp + fp + fn + tn
    precision = tp / (tp + fp) if (tp + fp) > 0 else 0.0
    recall = tp / (tp + fn) if (tp + fn) > 0 else 0.0
    f1 = (
        2 * precision * recall / (precision + recall)
        if (precision + recall) > 0
        else 0.0
    )
    return BenchmarkResult(
        precision=precision,
        recall=recall,
        f1=f1,
        meets_nfr=f1 >= 0.9,
        total=total,
        true_positive=tp,
        false_positive=fp,
        true_negative=tn,
        false_negative=fn,
    )


@pytest.fixture
def app_with_mocks():
    """테스트용 FastAPI app + mock 의존성을 생성한다."""
    mock_ragas = MagicMock(spec=RAGASAdapter)
    mock_cost_tracker = MagicMock(spec=LLMCostTracker)

    app = create_app()
    app.dependency_overrides[get_ragas_adapter] = lambda: mock_ragas
    app.dependency_overrides[get_cost_tracker] = lambda: mock_cost_tracker

    yield app, mock_ragas, mock_cost_tracker

    app.dependency_overrides.clear()


class TestBenchmarkEndpoint:
    """POST /api/v1/m1/benchmark 엔드포인트 검증."""

    def test_benchmark_200_success(self, app_with_mocks):
        """정상 요청 시 200과 BenchmarkResult 형식 응답을 반환한다."""
        app, mock_ragas, mock_cost_tracker = app_with_mocks
        test_cases = [_make_test_case(), _make_test_case(), _make_test_case()]
        gold_labels = ["PASSED", "PASSED", "FAILED"]

        expected_result = _make_benchmark_result(tp=2, fp=0, fn=0, tn=1)

        with patch(
            "app.api.v1.m1.M1Validator"
        ) as mock_validator_cls:
            mock_validator = AsyncMock()
            mock_validator.benchmark_accuracy.return_value = expected_result
            mock_validator_cls.return_value = mock_validator

            client = TestClient(app)
            response = client.post(
                "/api/v1/m1/benchmark",
                json={"test_cases": test_cases, "gold_labels": gold_labels},
            )

        assert response.status_code == 200
        data = response.json()
        assert data["data"]["f1"] is not None
        assert data["data"]["precision"] is not None
        assert data["data"]["recall"] is not None
        assert data["data"]["total"] == 3

    def test_benchmark_apiresponse_format(self, app_with_mocks):
        """응답이 APIResponse 형식(status, data, metadata)을 따르는지 확인한다."""
        app, mock_ragas, mock_cost_tracker = app_with_mocks
        test_cases = [_make_test_case(), _make_test_case()]
        gold_labels = ["PASSED", "FAILED"]

        expected_result = _make_benchmark_result(tp=1, fp=0, fn=0, tn=1)

        with patch(
            "app.api.v1.m1.M1Validator"
        ) as mock_validator_cls:
            mock_validator = AsyncMock()
            mock_validator.benchmark_accuracy.return_value = expected_result
            mock_validator_cls.return_value = mock_validator

            client = TestClient(app)
            response = client.post(
                "/api/v1/m1/benchmark",
                json={"test_cases": test_cases, "gold_labels": gold_labels},
            )

        data = response.json()
        assert data["status"] == "success"
        assert "data" in data
        assert "metadata" in data
        assert "requested_at" in data["metadata"]

        # BenchmarkResult 필드 존재 확인
        result = data["data"]
        for field in ("f1", "precision", "recall", "meets_nfr",
                      "total", "true_positive", "false_positive",
                      "true_negative", "false_negative"):
            assert field in result, f"Missing field: {field}"

    def test_benchmark_422_empty_cases(self, app_with_mocks):
        """test_cases가 빈 배열이면 422 Validation Error를 반환한다."""
        app, _, _ = app_with_mocks

        client = TestClient(app)
        response = client.post(
            "/api/v1/m1/benchmark",
            json={"test_cases": [], "gold_labels": []},
        )

        assert response.status_code == 422

    def test_benchmark_422_length_mismatch(self, app_with_mocks):
        """test_cases와 gold_labels 길이가 다르면 422를 반환한다."""
        app, _, _ = app_with_mocks
        test_cases = [_make_test_case(), _make_test_case(), _make_test_case()]
        gold_labels = ["PASSED", "FAILED"]  # 3개 vs 2개

        client = TestClient(app)
        response = client.post(
            "/api/v1/m1/benchmark",
            json={"test_cases": test_cases, "gold_labels": gold_labels},
        )

        assert response.status_code == 422

    def test_benchmark_ragas_error_propagation(self, app_with_mocks):
        """RAGAS 실패 시 에러 응답을 반환한다."""
        app, mock_ragas, mock_cost_tracker = app_with_mocks
        test_cases = [_make_test_case()]
        gold_labels = ["PASSED"]

        from core.exceptions import DataGenerationError

        with patch(
            "app.api.v1.m1.M1Validator"
        ) as mock_validator_cls:
            mock_validator = AsyncMock()
            mock_validator.benchmark_accuracy.side_effect = DataGenerationError(
                message="RAGAS 평가 실패",
                error_code="RAGAS_ERROR",
                details={"reason": "API timeout"},
            )
            mock_validator_cls.return_value = mock_validator

            client = TestClient(app)
            response = client.post(
                "/api/v1/m1/benchmark",
                json={"test_cases": test_cases, "gold_labels": gold_labels},
            )

        # DataGenerationError는 전역 핸들러가 400 또는 500으로 변환
        assert response.status_code != 200
        data = response.json()
        assert data["status"] == "error"
