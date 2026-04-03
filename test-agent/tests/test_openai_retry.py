"""OpenAI API 재시도 로직 regression 테스트.

RagEngine._call_with_retry 메서드의 동작을 검증한다:
1. 서버 에러(500) -> 재시도 후 성공
2. 클라이언트 에러(400) -> 재시도 없이 즉시 실패
3. 최대 재시도 초과 -> 최종 실패
"""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import httpx
import openai
import pytest

from app.rag_engine import MAX_RETRIES, RETRYABLE_STATUS_CODES, RagEngine


def _make_api_status_error(status_code: int) -> openai.APIStatusError:
    """테스트용 openai.APIStatusError를 생성한다."""
    mock_response = httpx.Response(
        status_code=status_code,
        request=httpx.Request("POST", "https://api.openai.com/v1/test"),
    )
    return openai.APIStatusError(
        message=f"Error code: {status_code}",
        response=mock_response,
        body={"error": {"message": "test error", "type": "server_error"}},
    )


class TestCallWithRetryServerError:
    """서버 에러(500, 502, 503, 529) 재시도 테스트."""

    @patch("app.rag_engine.time.sleep")
    @patch("app.rag_engine.OpenAI")
    def test_retry_on_500_then_success(self, mock_openai_cls, mock_sleep):
        """500 에러 1회 발생 후 2번째 호출에서 성공하면 결과를 반환한다."""
        engine = RagEngine()

        mock_func = MagicMock()
        mock_func.side_effect = [
            _make_api_status_error(500),
            "success_response",
        ]

        result = engine._call_with_retry(mock_func, param="test")

        assert result == "success_response"
        assert mock_func.call_count == 2
        mock_sleep.assert_called_once_with(1)  # 첫 번째 backoff: 1초

    @patch("app.rag_engine.time.sleep")
    @patch("app.rag_engine.OpenAI")
    def test_retry_on_502_then_success(self, mock_openai_cls, mock_sleep):
        """502 에러 2회 발생 후 3번째 호출에서 성공."""
        engine = RagEngine()

        mock_func = MagicMock()
        mock_func.side_effect = [
            _make_api_status_error(502),
            _make_api_status_error(502),
            "success_response",
        ]

        result = engine._call_with_retry(mock_func, param="test")

        assert result == "success_response"
        assert mock_func.call_count == 3
        assert mock_sleep.call_count == 2

    @patch("app.rag_engine.time.sleep")
    @patch("app.rag_engine.OpenAI")
    def test_retryable_status_codes_are_correct(self, mock_openai_cls, mock_sleep):
        """재시도 대상 상태 코드가 500, 502, 503, 529인지 확인."""
        assert RETRYABLE_STATUS_CODES == {500, 502, 503, 529}


class TestCallWithRetryClientError:
    """클라이언트 에러(400계열) 즉시 실패 테스트."""

    @patch("app.rag_engine.time.sleep")
    @patch("app.rag_engine.OpenAI")
    def test_400_error_no_retry(self, mock_openai_cls, mock_sleep):
        """400 에러는 재시도 없이 즉시 실패한다."""
        engine = RagEngine()

        mock_func = MagicMock()
        mock_func.side_effect = _make_api_status_error(400)

        with pytest.raises(openai.APIStatusError) as exc_info:
            engine._call_with_retry(mock_func, param="test")

        assert exc_info.value.status_code == 400
        assert mock_func.call_count == 1
        mock_sleep.assert_not_called()

    @patch("app.rag_engine.time.sleep")
    @patch("app.rag_engine.OpenAI")
    def test_401_error_no_retry(self, mock_openai_cls, mock_sleep):
        """401 에러는 재시도 없이 즉시 실패한다."""
        engine = RagEngine()

        mock_func = MagicMock()
        mock_func.side_effect = _make_api_status_error(401)

        with pytest.raises(openai.APIStatusError) as exc_info:
            engine._call_with_retry(mock_func, param="test")

        assert exc_info.value.status_code == 401
        assert mock_func.call_count == 1
        mock_sleep.assert_not_called()

    @patch("app.rag_engine.time.sleep")
    @patch("app.rag_engine.OpenAI")
    def test_429_error_no_retry(self, mock_openai_cls, mock_sleep):
        """429 에러(rate limit)는 재시도 없이 즉시 실패한다."""
        engine = RagEngine()

        mock_func = MagicMock()
        mock_func.side_effect = _make_api_status_error(429)

        with pytest.raises(openai.APIStatusError) as exc_info:
            engine._call_with_retry(mock_func, param="test")

        assert exc_info.value.status_code == 429
        assert mock_func.call_count == 1
        mock_sleep.assert_not_called()


class TestCallWithRetryMaxRetriesExceeded:
    """최대 재시도 초과 테스트."""

    @patch("app.rag_engine.time.sleep")
    @patch("app.rag_engine.OpenAI")
    def test_max_retries_exceeded_raises_last_error(self, mock_openai_cls, mock_sleep):
        """MAX_RETRIES회 모두 실패하면 마지막 에러를 raise한다."""
        engine = RagEngine()

        mock_func = MagicMock()
        mock_func.side_effect = [
            _make_api_status_error(500) for _ in range(MAX_RETRIES)
        ]

        with pytest.raises(openai.APIStatusError) as exc_info:
            engine._call_with_retry(mock_func, param="test")

        assert exc_info.value.status_code == 500
        assert mock_func.call_count == MAX_RETRIES
        # sleep은 MAX_RETRIES - 1 번 호출 (마지막 실패 후에는 sleep 없이 raise)
        assert mock_sleep.call_count == MAX_RETRIES - 1

    @patch("app.rag_engine.time.sleep")
    @patch("app.rag_engine.OpenAI")
    def test_max_retries_is_3(self, mock_openai_cls, mock_sleep):
        """MAX_RETRIES 상수가 3인지 확인."""
        assert MAX_RETRIES == 3


class TestChatRetryIntegration:
    """chat() 메서드에서 재시도 로직이 동작하는지 통합 검증."""

    @patch("app.rag_engine.time.sleep")
    @patch("app.rag_engine.OpenAI")
    def test_chat_retries_on_server_error(self, mock_openai_cls, mock_sleep):
        """chat() 호출 시 OpenAI 500 에러가 발생하면 재시도 후 성공한다."""
        engine = RagEngine()

        # 성공 응답 Mock
        success_response = MagicMock()
        choice = MagicMock()
        choice.message.content = "테스트 답변"
        success_response.choices = [choice]

        # 임베딩 Mock (검색을 위해 필요)
        embed_response = MagicMock()
        embed_response.data = [MagicMock(embedding=[0.1] * 768)]
        engine._openai.embeddings.create = MagicMock(return_value=embed_response)

        # chat completion: 첫 호출 500, 두 번째 성공
        engine._openai.chat.completions.create = MagicMock(
            side_effect=[
                _make_api_status_error(500),
                success_response,
            ]
        )

        # 엔진 설정 (빈 문서로 설정하여 검색 스킵)
        engine._configured = True
        engine._system_prompt = "테스트"
        engine._model = "gpt-5-nano"
        engine._embedding_model = "text-embedding-3-small"
        engine._collection = MagicMock()
        engine._collection.count.return_value = 0

        result = engine.chat("테스트 질문")

        assert result.answer == "테스트 답변"
        assert engine._openai.chat.completions.create.call_count == 2


class TestEmbeddingsRetryIntegration:
    """_get_embeddings() 메서드에서 재시도 로직이 동작하는지 통합 검증."""

    @patch("app.rag_engine.time.sleep")
    @patch("app.rag_engine.OpenAI")
    def test_embeddings_retries_on_server_error(self, mock_openai_cls, mock_sleep):
        """_get_embeddings() 호출 시 OpenAI 503 에러가 발생하면 재시도 후 성공한다."""
        engine = RagEngine()

        # 성공 응답 Mock
        success_response = MagicMock()
        success_response.data = [MagicMock(embedding=[0.1] * 768)]

        # 첫 호출 503, 두 번째 성공
        engine._openai.embeddings.create = MagicMock(
            side_effect=[
                _make_api_status_error(503),
                success_response,
            ]
        )

        result = engine._get_embeddings(["테스트 텍스트"], "text-embedding-3-small")

        assert len(result) == 1
        assert len(result[0]) == 768
        assert engine._openai.embeddings.create.call_count == 2
