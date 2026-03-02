"""Task 9 단위 테스트 — PipelineApiClient.retry_pipeline() 메서드.

Mock: httpx.Client (외부 HTTP 통신)
Internal: PipelineApiClient 로직 (실제 객체)
"""

from __future__ import annotations

from unittest.mock import MagicMock, patch
from uuid import uuid4

import httpx
import pytest

from frontend.api_client import ApiClientError, PipelineApiClient


class TestRetryPipelineSuccess:
    """retry_pipeline() 정상 응답 검증."""

    def test_retry_pipeline_calls_post_with_correct_url(self):
        """POST /api/v1/pipeline/{id}/retry가 호출된다."""
        run_id = str(uuid4())
        expected_response = {
            "status": "success",
            "data": {
                "new_pipeline_run_id": str(uuid4()),
                "retry_from_stage": "m2",
                "status": "pending",
                "original_run_id": run_id,
            },
        }

        mock_response = MagicMock(spec=httpx.Response)
        mock_response.status_code = 200
        mock_response.json.return_value = expected_response
        mock_response.raise_for_status = MagicMock()

        with patch.object(PipelineApiClient, "__init__", lambda self: None):
            client = PipelineApiClient()
            client.client = MagicMock()
            client.client.post.return_value = mock_response

            result = client.retry_pipeline(run_id)

        client.client.post.assert_called_once_with(
            f"/api/v1/pipeline/{run_id}/retry",
            json=None,
        )
        assert result == expected_response

    def test_retry_pipeline_with_config_override(self):
        """config_override가 JSON body로 전달된다."""
        run_id = str(uuid4())
        config_override = {"m2_config": {"agent_endpoint": "http://new"}}

        mock_response = MagicMock(spec=httpx.Response)
        mock_response.status_code = 200
        mock_response.json.return_value = {"status": "success", "data": {}}
        mock_response.raise_for_status = MagicMock()

        with patch.object(PipelineApiClient, "__init__", lambda self: None):
            client = PipelineApiClient()
            client.client = MagicMock()
            client.client.post.return_value = mock_response

            client.retry_pipeline(run_id, config_override=config_override)

        client.client.post.assert_called_once_with(
            f"/api/v1/pipeline/{run_id}/retry",
            json={"config_override": config_override},
        )

    def test_retry_pipeline_returns_parsed_response(self):
        """응답 JSON이 올바르게 파싱되어 반환된다."""
        run_id = str(uuid4())
        new_run_id = str(uuid4())
        expected = {
            "status": "success",
            "data": {
                "new_pipeline_run_id": new_run_id,
                "retry_from_stage": "m3",
                "status": "pending",
                "original_run_id": run_id,
            },
        }

        mock_response = MagicMock(spec=httpx.Response)
        mock_response.status_code = 200
        mock_response.json.return_value = expected
        mock_response.raise_for_status = MagicMock()

        with patch.object(PipelineApiClient, "__init__", lambda self: None):
            client = PipelineApiClient()
            client.client = MagicMock()
            client.client.post.return_value = mock_response

            result = client.retry_pipeline(run_id)

        assert result["data"]["new_pipeline_run_id"] == new_run_id
        assert result["data"]["retry_from_stage"] == "m3"


class TestRetryPipelineErrors:
    """retry_pipeline() 에러 처리 검증."""

    def test_retry_pipeline_raises_on_http_error(self):
        """HTTP 에러 응답 시 ApiClientError가 발생한다."""
        run_id = str(uuid4())

        error_response = MagicMock(spec=httpx.Response)
        error_response.status_code = 400
        error_response.json.return_value = {
            "status": "error",
            "error": {"message": "Pipeline not retryable", "code": "PIPELINE_NOT_RETRYABLE"},
        }

        mock_response = MagicMock(spec=httpx.Response)
        mock_response.raise_for_status.side_effect = httpx.HTTPStatusError(
            "Bad Request",
            request=MagicMock(),
            response=error_response,
        )

        with patch.object(PipelineApiClient, "__init__", lambda self: None):
            client = PipelineApiClient()
            client.client = MagicMock()
            client.client.post.return_value = mock_response

            with pytest.raises(ApiClientError) as exc_info:
                client.retry_pipeline(run_id)

            assert "Pipeline not retryable" in exc_info.value.message

    def test_retry_pipeline_raises_on_connection_error(self):
        """서버 연결 실패 시 ApiClientError가 발생한다."""
        run_id = str(uuid4())

        with patch.object(PipelineApiClient, "__init__", lambda self: None):
            client = PipelineApiClient()
            client.client = MagicMock()
            client.client.post.side_effect = httpx.RequestError(
                "Connection failed",
                request=MagicMock(),
            )

            with pytest.raises(ApiClientError) as exc_info:
                client.retry_pipeline(run_id)

            assert exc_info.value.status_code == 0
