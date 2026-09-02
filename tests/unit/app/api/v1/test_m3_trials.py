"""GET /api/v1/m3/optimization/{id}/trials — 조합별 결과 목록 (LLM·RAG 공용).

Mock: DB session (autospec 관점) / Internal: FastAPI app·APIResponse (실제 객체)
"""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.dependencies import get_db_session, get_settings
from core.config import Settings


def _trial_row(combo_index: int, **over):
    row = MagicMock()
    row.combo_index = combo_index
    row.combo_config = {
        "model": "gpt-5.6-luna",
        "reasoning_effort": "none",
        "variant_name": "v2",
        "system_prompt": "긴 프롬프트 원문",
        **over.pop("combo_config", {}),
    }
    row.status = over.pop("status", "completed")
    row.pass_count = over.pop("pass_count", 96)
    row.fail_count = over.pop("fail_count", 4)
    row.duration_seconds = over.pop("duration_seconds", 47.3)
    row.error_message = over.pop("error_message", None)
    return row


@pytest.fixture
def trials_client(test_settings: Settings):
    from app.main import create_app

    app = create_app(settings=test_settings)
    session = MagicMock()
    app.dependency_overrides[get_settings] = lambda: test_settings
    app.dependency_overrides[get_db_session] = lambda: session
    return TestClient(app), session


class TestListOptimizationTrials:
    def test_returns_rows_without_system_prompt(self, trials_client):
        client, session = trials_client
        rows = [_trial_row(0), _trial_row(1, status="failed", pass_count=None, error_message="X" * 500)]
        result = MagicMock()
        result.scalars.return_value.all.return_value = rows
        session.execute = AsyncMock(return_value=result)
        session.get = AsyncMock(return_value=MagicMock(config_json={}))  # 근거 측정 없음 → 기준 대비 변화 None

        res = client.get(f"/api/v1/m3/optimization/{uuid4()}/trials")
        assert res.status_code == 200
        data = res.json()["data"]
        assert [t["combo_index"] for t in data] == [0, 1]
        # 프롬프트 원문은 무거워 제외한다
        assert "system_prompt" not in data[0]["combo_config"]
        assert data[0]["combo_config"]["variant_name"] == "v2"
        # 실패 조합: error_message는 300자로 자른다
        assert data[1]["status"] == "failed"
        assert len(data[1]["error_message"]) == 300
        assert data[0]["improved"] is None and data[0]["baseline_fail_count"] is None

    def test_baseline_delta_when_source_measurement_present(self, trials_client):
        client, session = trials_client
        row = _trial_row(0)
        row.verdicts = [
            {"scenario_id": "S-1", "passed": True},  # 전문가 fail → 통과: 개선
            {"scenario_id": "S-2", "passed": False},  # 전문가 pass → 실패: 퇴행
            {"scenario_id": "S-3", "passed": True},  # 전문가 pass → 통과: 변화 없음
        ]
        expert_rows = MagicMock()
        expert_rows.all.return_value = [("fail", "S-1"), ("pass", "S-2"), ("pass", "S-3"), ("fail", "S-9")]
        trials = MagicMock()
        trials.scalars.return_value.all.return_value = [row]
        session.execute = AsyncMock(side_effect=[expert_rows, trials])
        session.get = AsyncMock(return_value=MagicMock(config_json={"source_measurement_id": str(uuid4())}))

        data = client.get(f"/api/v1/m3/optimization/{uuid4()}/trials").json()["data"]
        assert (data[0]["improved"], data[0]["regressed"], data[0]["net"]) == (1, 1, 0)
        assert data[0]["baseline_fail_count"] == 2

    def test_invalid_uuid_400(self, trials_client):
        client, _ = trials_client
        assert client.get("/api/v1/m3/optimization/not-a-uuid/trials").status_code == 400
