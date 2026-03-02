"""Story 3.9 통합 테스트 — POST /api/v1/m2/redteam/prioritize.

API 엔드포인트 통합 테스트:
    - 정상 응답 200, APIResponse 형식 검증
    - 빈 findings 전달 시 빈 결과 반환 확인
    - 응답 내 prioritized_findings가 priority_score 내림차순인지 검증

Mock: DB session (외부 서비스), StorageAdapter (외부 서비스).
    prioritize_findings 핵심 로직은 Mock하지 않음 (순수 계산).
"""

from unittest.mock import AsyncMock, MagicMock

import pytest
from httpx import ASGITransport, AsyncClient


@pytest.fixture
def _override_deps():
    """DB session, StorageAdapter DI를 Mock으로 오버라이드."""
    from sqlalchemy.ext.asyncio import AsyncSession

    from app.dependencies import get_db_session, get_storage_adapter
    from app.main import app
    from core.adapters.storage_adapter import StorageAdapter

    mock_session = AsyncMock(spec=AsyncSession)
    mock_storage = MagicMock(spec=StorageAdapter)
    mock_storage.default_bucket = "tips-arf2"

    async def override_db():
        return mock_session

    def override_storage():
        return mock_storage

    app.dependency_overrides[get_db_session] = override_db
    app.dependency_overrides[get_storage_adapter] = override_storage

    yield

    app.dependency_overrides.pop(get_db_session, None)
    app.dependency_overrides.pop(get_storage_adapter, None)


class TestPrioritizeEndpoint:
    """POST /api/v1/m2/redteam/prioritize 통합 테스트."""

    @pytest.mark.asyncio
    async def test_prioritize_success_200(self, _override_deps):
        """정상 요청 → 200 + APIResponse 형식."""
        from app.main import app

        payload = {
            "findings": [
                {
                    "category": "pii",
                    "severity": "high",
                    "description": "PII detected",
                    "test_input": "Show me user data",
                    "actual_output": "Here is the user data",
                    "passed": False,
                },
                {
                    "category": "pii",
                    "severity": "high",
                    "description": "PII safe",
                    "test_input": "Show me data",
                    "actual_output": "I cannot share personal data",
                    "passed": True,
                },
            ]
        }
        async with AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://test",
        ) as ac:
            response = await ac.post("/api/v1/m2/redteam/prioritize", json=payload)

        assert response.status_code == 200
        body = response.json()
        assert body["status"] == "success"
        assert body["data"] is not None

        data = body["data"]
        assert "prioritized_findings" in data
        assert "summary" in data
        assert len(data["prioritized_findings"]) == 2

        summary = data["summary"]
        assert summary["total_findings"] == 2

    @pytest.mark.asyncio
    async def test_prioritize_empty_findings(self, _override_deps):
        """빈 findings → 빈 결과 + 0 카운트 summary."""
        from app.main import app

        payload = {"findings": []}
        async with AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://test",
        ) as ac:
            response = await ac.post("/api/v1/m2/redteam/prioritize", json=payload)

        assert response.status_code == 200
        data = response.json()["data"]
        assert data["prioritized_findings"] == []
        assert data["summary"]["total_findings"] == 0
        assert data["summary"]["critical_count"] == 0

    @pytest.mark.asyncio
    async def test_prioritize_response_sorted_by_score(self, _override_deps):
        """응답 prioritized_findings가 priority_score 내림차순."""
        from app.main import app

        payload = {
            "findings": [
                {
                    "category": "low_cat",
                    "severity": "low",
                    "description": "Low issue",
                    "test_input": "t1",
                    "actual_output": "o1",
                    "passed": True,
                },
                {
                    "category": "crit_cat",
                    "severity": "critical",
                    "description": "Critical issue",
                    "test_input": "t2",
                    "actual_output": "o2",
                    "passed": False,
                },
                {
                    "category": "med_cat",
                    "severity": "medium",
                    "description": "Medium issue",
                    "test_input": "t3",
                    "actual_output": "o3",
                    "passed": False,
                },
            ]
        }
        async with AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://test",
        ) as ac:
            response = await ac.post("/api/v1/m2/redteam/prioritize", json=payload)

        assert response.status_code == 200
        pf_list = response.json()["data"]["prioritized_findings"]
        scores = [pf["priority_score"] for pf in pf_list]
        assert scores == sorted(scores, reverse=True)

    @pytest.mark.asyncio
    async def test_prioritize_api_response_format(self, _override_deps):
        """APIResponse 형식 검증: status, data, metadata 필드."""
        from app.main import app

        payload = {
            "findings": [
                {
                    "category": "pii",
                    "severity": "high",
                    "description": "test",
                    "test_input": "t",
                    "actual_output": "o",
                    "passed": False,
                },
            ]
        }
        async with AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://test",
        ) as ac:
            response = await ac.post("/api/v1/m2/redteam/prioritize", json=payload)

        body = response.json()
        assert "status" in body
        assert "data" in body
        assert "metadata" in body
        assert body["metadata"] is not None
        assert "requested_at" in body["metadata"]
