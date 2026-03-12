"""M3-R3 인수 테스트 -- 메트릭 계약과 baseline 비교 기준 정렬.

이번 Story의 RED 테스트는 화면에 보이는 report 응답 기준으로,
headline 개선율과 trial 비교표가 같은 메트릭 계약을 쓰는지 검증한다.
"""

from __future__ import annotations

from datetime import UTC, datetime
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

import pytest

from app.dependencies import get_db_session, get_storage_adapter
from modules.m3.service import M3Service


def _build_completed_record(*, run_id: str, evaluation_run_id: str | None) -> MagicMock:
    """completed OptimizationRunRecord 대역 객체를 생성한다."""
    record = MagicMock()
    record.id = run_id
    record.experiment_id = uuid4()
    record.evaluation_run_id = evaluation_run_id
    record.status = "completed"
    record.total_trials = 2
    record.best_trial_id = 0
    record.improvement_rate = 12.5
    record.best_config = {"retrieval": {"module_type": "bm25"}}
    record.weak_points = []
    record.artifact_path = "optimizations/run/result.json"
    record.started_at = datetime.now(UTC)
    record.completed_at = datetime.now(UTC)
    return record


@pytest.mark.acceptance
class TestM3R3MetricContract:
    """M3-R3: report 응답의 메트릭 계약 일관성 검증."""

    def test_report_does_not_guess_baseline_metric_from_trial_keys_when_contract_is_missing(self, client) -> None:
        """Given final metric contract가 저장되지 않았을 때.

        When report 엔드포인트가 evaluation_run baseline과 trial 메트릭을 읽으면
        Then trial 메트릭 키를 보고 headline 기준을 추측하지 않고 unavailable로 남겨야 한다.
        """
        run_id = str(uuid4())
        evaluation_run_id = str(uuid4())
        mock_record = _build_completed_record(run_id=run_id, evaluation_run_id=evaluation_run_id)

        mock_evaluation_record = MagicMock()
        mock_evaluation_record.aggregate_metrics = {"context_f1": 0.71}

        mock_session = AsyncMock()
        mock_session.get = AsyncMock(side_effect=[mock_record, mock_evaluation_record])

        async def override_session():
            yield mock_session

        mock_storage = MagicMock()
        mock_storage.default_bucket = "tips-arf2"
        mock_storage.download.return_value = (
            b'{"candidate_comparisons":[],"trials":['
            b'{"trial_id":0,"config":{"node_lines":[{"node_line_name":"retrieve_node_line","nodes":['
            b'{"node_type":"retrieval","modules":[{"module_type":"bm25","top_k":10}]}]}]},'
            b'"metrics":{"retrieval_f1":0.84,"bleu":0.31},"duration_seconds":11.2,"status":"completed"}]}'
        )

        mock_m3_service = MagicMock()
        mock_m3_service.calculate_improvement_summary.side_effect = M3Service.calculate_improvement_summary

        client.app.dependency_overrides[get_db_session] = override_session
        client.app.dependency_overrides[get_storage_adapter] = lambda: mock_storage

        try:
            with patch("app.api.v1.m3.get_m3_service", return_value=mock_m3_service):
                response = client.get(f"/api/v1/m3/optimization/{run_id}/report")

            assert response.status_code == 200
            data = response.json()["data"]
            assert data["improvement_basis"] == "unavailable"
            assert data["improvement_rate"] is None
            assert data["improvement_metric_names"] == []
            assert "개선율을 계산하지 못했습니다" in data["improvement_reference"]
        finally:
            client.app.dependency_overrides.pop(get_db_session, None)
            client.app.dependency_overrides.pop(get_storage_adapter, None)

    def test_report_keeps_trial_average_empty_when_headline_basis_is_unavailable(self, client) -> None:
        """Given headline 개선 기준이 unavailable일 때.

        When report 응답이 Trial 비교표를 만들면
        Then trial average_score는 전체 메트릭을 섞어 계산하지 않고 비워둬야 한다.
        """
        run_id = str(uuid4())
        mock_record = _build_completed_record(run_id=run_id, evaluation_run_id=None)

        mock_session = AsyncMock()
        mock_session.get = AsyncMock(return_value=mock_record)

        async def override_session():
            yield mock_session

        mock_storage = MagicMock()
        mock_storage.default_bucket = "tips-arf2"
        mock_storage.download.return_value = (
            b'{"candidate_comparisons":[],"improvement_basis":"unavailable","improvement_metric_names":[],'
            b'"trials":['
            b'{"trial_id":0,"config":{"node_lines":[{"node_line_name":"retrieve_node_line","nodes":['
            b'{"node_type":"retrieval","modules":[{"module_type":"bm25","top_k":10}]}]}]},'
            b'"metrics":{"retrieval_f1":0.42,"bleu":18.5},"duration_seconds":9.8,"status":"completed"}]}'
        )

        client.app.dependency_overrides[get_db_session] = override_session
        client.app.dependency_overrides[get_storage_adapter] = lambda: mock_storage

        try:
            with patch("app.api.v1.m3.get_m3_service", return_value=MagicMock()):
                response = client.get(f"/api/v1/m3/optimization/{run_id}/report")

            assert response.status_code == 200
            data = response.json()["data"]
            assert data["improvement_basis"] == "unavailable"
            assert data["trial_comparisons"][0]["average_score"] is None
            assert "개선율을 계산하지 못했습니다" in data["improvement_reference"]
        finally:
            client.app.dependency_overrides.pop(get_db_session, None)
            client.app.dependency_overrides.pop(get_storage_adapter, None)
