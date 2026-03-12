"""M3-R4 인수 테스트 -- 결과 리포트와 피드백 루프 복구.

이번 Story의 RED 테스트는 최종 artifact, report 응답, M3→M1 transfer payload가
같은 결과 계약을 쓰는지 검증한다.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime
from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

import pytest

from app.dependencies import get_db_session, get_storage_adapter
from core.schemas.optimization_result import OptimizationResult, SuggestedTestCase, WeakPoint
from modules.m3.service import M3Service


def _build_completed_record(
    *,
    run_id: str,
    weak_points: list[dict] | None,
) -> MagicMock:
    """completed OptimizationRunRecord 대역 객체를 생성한다."""
    record = MagicMock()
    record.id = run_id
    record.experiment_id = uuid4()
    record.evaluation_run_id = None
    record.status = "completed"
    record.total_trials = 1
    record.best_trial_id = 0
    record.improvement_rate = None
    record.best_config = {"retrieval": {"module_type": "bm25"}}
    record.weak_points = weak_points
    record.artifact_path = "optimizations/run/result.json"
    record.started_at = datetime.now(UTC)
    record.completed_at = datetime.now(UTC)
    return record


def _artifact_payload(
    *,
    weak_points: list[dict],
    suggested_testcases: list[dict],
) -> bytes:
    """최적화 결과 artifact JSON bytes를 생성한다."""
    return json.dumps(
        {
            "trials": [
                {
                    "trial_id": 0,
                    "config": {"retrieval": {"module_type": "bm25"}},
                    "metrics": {"retrieval_f1": 0.81},
                    "duration_seconds": 8.5,
                    "status": "completed",
                }
            ],
            "weak_points": weak_points,
            "suggested_testcases": suggested_testcases,
            "candidate_comparisons": [],
            "improvement_basis": "unavailable",
            "improvement_metric_names": [],
        },
        ensure_ascii=False,
    ).encode("utf-8")


@pytest.mark.acceptance
class TestM3R4FeedbackReportContract:
    """M3-R4: 최종 결과 리포트/피드백 계약 복구 검증."""

    def test_report_prefers_artifact_feedback_fields_over_db_snapshot(self, client) -> None:
        """Given DB 요약이 비어 있고 artifact에 feedback 필드가 있을 때.

        When report 엔드포인트를 조회하면
        Then weak_points/suggested_testcases는 artifact 기준으로 노출되어야 한다.
        """
        run_id = str(uuid4())
        record = _build_completed_record(run_id=run_id, weak_points=[])

        mock_session = AsyncMock()
        mock_session.get = AsyncMock(return_value=record)

        async def override_session():
            yield mock_session

        weak_points = [
            {
                "area": "generation",
                "metric_name": "faithfulness",
                "current_score": 0.42,
                "target_score": 0.7,
                "description": "faithfulness가 목표 미만입니다",
            }
        ]
        suggested_testcases = [
            {
                "test_type": "generation_optimization",
                "focus_area": "generation",
                "description": "faithfulness 개선 중심 테스트",
                "priority": "high",
            }
        ]

        mock_storage = MagicMock()
        mock_storage.default_bucket = "tips-arf2"
        mock_storage.download.return_value = _artifact_payload(
            weak_points=weak_points,
            suggested_testcases=suggested_testcases,
        )

        client.app.dependency_overrides[get_db_session] = override_session
        client.app.dependency_overrides[get_storage_adapter] = lambda: mock_storage

        try:
            response = client.get(f"/api/v1/m3/optimization/{run_id}/report")

            assert response.status_code == 200
            data = response.json()["data"]
            assert data["weak_points"] == weak_points
            assert data["suggested_testcases"] == suggested_testcases
        finally:
            client.app.dependency_overrides.pop(get_db_session, None)
            client.app.dependency_overrides.pop(get_storage_adapter, None)

    def test_report_does_not_leak_stale_db_weak_points_when_artifact_is_empty(self, client) -> None:
        """Given DB에 오래된 weak_points가 남아 있고 artifact는 비어 있을 때.

        When report 엔드포인트를 조회하면
        Then 최종 결과 기준인 artifact의 빈 feedback 상태를 따라야 한다.
        """
        run_id = str(uuid4())
        stale_db_weak_points = [
            {
                "area": "retrieval",
                "metric_name": "context_precision",
                "current_score": 0.31,
                "target_score": 0.7,
                "description": "오래된 DB 요약값",
            }
        ]
        record = _build_completed_record(run_id=run_id, weak_points=stale_db_weak_points)

        mock_session = AsyncMock()
        mock_session.get = AsyncMock(return_value=record)

        async def override_session():
            yield mock_session

        mock_storage = MagicMock()
        mock_storage.default_bucket = "tips-arf2"
        mock_storage.download.return_value = _artifact_payload(
            weak_points=[],
            suggested_testcases=[],
        )

        client.app.dependency_overrides[get_db_session] = override_session
        client.app.dependency_overrides[get_storage_adapter] = lambda: mock_storage

        try:
            response = client.get(f"/api/v1/m3/optimization/{run_id}/report")

            assert response.status_code == 200
            data = response.json()["data"]
            assert data["weak_points"] == []
            assert data["suggested_testcases"] == []
        finally:
            client.app.dependency_overrides.pop(get_db_session, None)
            client.app.dependency_overrides.pop(get_storage_adapter, None)

    def test_service_can_rebuild_transfer_feedback_request_from_optimization_result(self) -> None:
        """Given 완료된 OptimizationResult가 있을 때.

        When M3Service가 transfer payload를 만들면
        Then TransferFeedbackRequest를 손실 없이 재구성할 수 있어야 한다.
        """
        service = M3Service(
            autorag_adapter=MagicMock(),
            storage_adapter=MagicMock(),
            analyzer=MagicMock(),
        )

        weak_points = [
            WeakPoint(
                area="generation",
                metric_name="answer_relevancy",
                current_score=0.48,
                target_score=0.7,
                description="answer_relevancy가 목표 미만입니다",
            )
        ]
        suggested_testcases = [
            SuggestedTestCase(
                test_type="generation_optimization",
                focus_area="generation",
                description="answer_relevancy 개선 중심 테스트",
                priority="medium",
            )
        ]
        result = OptimizationResult(
            evaluation_id=uuid4(),
            best_config={"generator": {"module_type": "openaillm"}},
            total_trials=1,
            best_trial_id=0,
            weak_points=weak_points,
            suggested_testcases=suggested_testcases,
        )
        optimization_run_id = uuid4()

        assert hasattr(service, "build_transfer_feedback_request")
        request = service.build_transfer_feedback_request(
            optimization_run_id=optimization_run_id,
            result=result,
        )

        assert str(request.optimization_run_id) == str(optimization_run_id)
        assert request.weak_points == weak_points
        assert request.suggested_testcases == suggested_testcases
