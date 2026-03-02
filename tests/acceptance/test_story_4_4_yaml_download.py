"""Story 4.4 인수 테스트 -- AC-4: YAML 파일 다운로드 엔드포인트.

RED 상태: 구현 전 실패해야 함.
GET /optimization/{id}/report/download 엔드포인트가 아직 없으므로 실패한다.

Tests verify:
  - 완료 + best_config 존재 → 200 OK + YAML bytes (AC-4)
  - Content-Type: application/x-yaml (AC-4)
  - Content-Disposition: attachment; filename="best_config_{id}.yaml" (AC-4)
  - 존재하지 않는 ID → 404 Not Found (AC-4)
  - status != "completed" → 400 Bad Request (AC-4)
  - best_config가 None → 400 Bad Request (AC-4)

Mock: DB 세션(AsyncSession) -- create_autospec (외부 서비스, AI-P2)
Internal: API 라우터, M3ReportService -- 실제 객체
"""

from __future__ import annotations

import pytest

# ==============================================================================
# AC-4: YAML 다운로드 정상 플로우
# ==============================================================================


@pytest.mark.acceptance
class TestYamlDownloadNormalFlow:
    """AC-4: YAML 다운로드 정상 플로우 검증."""

    def test_download_returns_200(self, client) -> None:
        """완료 + best_config 존재 시 200을 반환한다."""
        from unittest.mock import AsyncMock, MagicMock, create_autospec
        from uuid import uuid4

        from sqlalchemy.ext.asyncio import AsyncSession

        from app.dependencies import get_db_session

        run_id = uuid4()
        mock_session = create_autospec(AsyncSession, instance=True)
        mock_record = MagicMock()
        mock_record.id = run_id
        mock_record.status = "completed"
        mock_record.best_config = {
            "node_lines": [
                {
                    "node_type": "retrieval",
                    "modules": [{"module_type": "bm25", "top_k": 10}],
                }
            ]
        }

        mock_session.get = AsyncMock(return_value=mock_record)

        async def override_session():
            yield mock_session

        client.app.dependency_overrides[get_db_session] = override_session

        resp = client.get(f"/api/v1/m3/optimization/{run_id}/report/download")
        assert resp.status_code == 200

        client.app.dependency_overrides.pop(get_db_session, None)

    def test_content_type_is_yaml(self, client) -> None:
        """AC-4: Content-Type이 application/x-yaml이다."""
        from unittest.mock import AsyncMock, MagicMock, create_autospec
        from uuid import uuid4

        from sqlalchemy.ext.asyncio import AsyncSession

        from app.dependencies import get_db_session

        run_id = uuid4()
        mock_session = create_autospec(AsyncSession, instance=True)
        mock_record = MagicMock()
        mock_record.id = run_id
        mock_record.status = "completed"
        mock_record.best_config = {"node_lines": []}

        mock_session.get = AsyncMock(return_value=mock_record)

        async def override_session():
            yield mock_session

        client.app.dependency_overrides[get_db_session] = override_session

        resp = client.get(f"/api/v1/m3/optimization/{run_id}/report/download")
        assert "application/x-yaml" in resp.headers.get("content-type", "")

        client.app.dependency_overrides.pop(get_db_session, None)

    def test_content_disposition_header(self, client) -> None:
        """AC-4: Content-Disposition 헤더에 올바른 파일명이 포함된다."""
        from unittest.mock import AsyncMock, MagicMock, create_autospec
        from uuid import uuid4

        from sqlalchemy.ext.asyncio import AsyncSession

        from app.dependencies import get_db_session

        run_id = uuid4()
        mock_session = create_autospec(AsyncSession, instance=True)
        mock_record = MagicMock()
        mock_record.id = run_id
        mock_record.status = "completed"
        mock_record.best_config = {
            "node_lines": [
                {
                    "node_type": "retrieval",
                    "modules": [{"module_type": "bm25"}],
                }
            ]
        }

        mock_session.get = AsyncMock(return_value=mock_record)

        async def override_session():
            yield mock_session

        client.app.dependency_overrides[get_db_session] = override_session

        resp = client.get(f"/api/v1/m3/optimization/{run_id}/report/download")
        content_disposition = resp.headers.get("content-disposition", "")
        assert "attachment" in content_disposition
        expected_filename = f"best_config_{run_id}.yaml"
        assert expected_filename in content_disposition

        client.app.dependency_overrides.pop(get_db_session, None)

    def test_response_body_is_valid_yaml(self, client) -> None:
        """AC-4: 응답 본문이 유효한 YAML이다."""
        from unittest.mock import AsyncMock, MagicMock, create_autospec
        from uuid import uuid4

        import yaml
        from sqlalchemy.ext.asyncio import AsyncSession

        from app.dependencies import get_db_session

        run_id = uuid4()
        mock_session = create_autospec(AsyncSession, instance=True)
        mock_record = MagicMock()
        mock_record.id = run_id
        mock_record.status = "completed"
        mock_record.best_config = {
            "node_lines": [
                {
                    "node_type": "retrieval",
                    "modules": [{"module_type": "bm25", "top_k": 10}],
                }
            ]
        }

        mock_session.get = AsyncMock(return_value=mock_record)

        async def override_session():
            yield mock_session

        client.app.dependency_overrides[get_db_session] = override_session

        resp = client.get(f"/api/v1/m3/optimization/{run_id}/report/download")
        parsed = yaml.safe_load(resp.content)
        assert isinstance(parsed, dict)

        client.app.dependency_overrides.pop(get_db_session, None)


# ==============================================================================
# AC-4: YAML 다운로드 에러 케이스
# ==============================================================================


@pytest.mark.acceptance
class TestYamlDownloadErrorCases:
    """AC-4: YAML 다운로드 에러 케이스 검증."""

    def test_not_found_returns_404(self, client) -> None:
        """존재하지 않는 ID로 YAML 다운로드 시 404를 반환한다."""
        from unittest.mock import AsyncMock, create_autospec
        from uuid import uuid4

        from sqlalchemy.ext.asyncio import AsyncSession

        from app.dependencies import get_db_session

        mock_session = create_autospec(AsyncSession, instance=True)
        mock_session.get = AsyncMock(return_value=None)

        async def override_session():
            yield mock_session

        client.app.dependency_overrides[get_db_session] = override_session

        resp = client.get(f"/api/v1/m3/optimization/{uuid4()}/report/download")
        assert resp.status_code == 404

        client.app.dependency_overrides.pop(get_db_session, None)

    def test_not_completed_returns_error(self, client) -> None:
        """미완료 상태 레코드의 YAML 다운로드 시 에러를 반환한다."""
        from unittest.mock import AsyncMock, MagicMock, create_autospec
        from uuid import uuid4

        from sqlalchemy.ext.asyncio import AsyncSession

        from app.dependencies import get_db_session

        run_id = uuid4()
        mock_session = create_autospec(AsyncSession, instance=True)
        mock_record = MagicMock()
        mock_record.id = run_id
        mock_record.status = "running"
        mock_record.best_config = None

        mock_session.get = AsyncMock(return_value=mock_record)

        async def override_session():
            yield mock_session

        client.app.dependency_overrides[get_db_session] = override_session

        resp = client.get(f"/api/v1/m3/optimization/{run_id}/report/download")
        assert resp.status_code in (400, 409)

        client.app.dependency_overrides.pop(get_db_session, None)

    def test_null_best_config_returns_error(self, client) -> None:
        """best_config가 None인 완료 레코드의 YAML 다운로드 시 에러를 반환한다."""
        from unittest.mock import AsyncMock, MagicMock, create_autospec
        from uuid import uuid4

        from sqlalchemy.ext.asyncio import AsyncSession

        from app.dependencies import get_db_session

        run_id = uuid4()
        mock_session = create_autospec(AsyncSession, instance=True)
        mock_record = MagicMock()
        mock_record.id = run_id
        mock_record.status = "completed"
        mock_record.best_config = None

        mock_session.get = AsyncMock(return_value=mock_record)

        async def override_session():
            yield mock_session

        client.app.dependency_overrides[get_db_session] = override_session

        resp = client.get(f"/api/v1/m3/optimization/{run_id}/report/download")
        assert resp.status_code == 400

        client.app.dependency_overrides.pop(get_db_session, None)

    def test_invalid_uuid_returns_400(self, client) -> None:
        """유효하지 않은 UUID로 YAML 다운로드 시 400을 반환한다."""
        resp = client.get("/api/v1/m3/optimization/not-a-valid-uuid/report/download")
        assert resp.status_code == 400
