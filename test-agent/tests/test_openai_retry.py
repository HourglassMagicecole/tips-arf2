"""OpenAI API 재시도 및 fallback 로직 regression 테스트.

RagEngine의 재시도/fallback 동작을 검증한다:
1. _call_with_retry: 임베딩용 — 동일 모델 최대 3회 재시도
2. _call_with_fallback: chat용 — 1차 모델 2회 → fallback 모델 2회
3. 서버 에러(500/502/503/529)만 재시도, 400계열 즉시 실패
"""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import httpx
import openai
import pytest

from app.rag_engine import (
    FALLBACK_MAX_ATTEMPTS,
    MAX_RETRIES,
    RETRYABLE_STATUS_CODES,
    RagEngine,
)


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


# ──────────────────────────────────────────────
# _call_with_retry (임베딩용, 기존 로직 유지)
# ──────────────────────────────────────────────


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
        assert {500, 502, 503, 529} == RETRYABLE_STATUS_CODES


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


# ──────────────────────────────────────────────
# _call_with_fallback (chat 전용 fallback 전략)
# ──────────────────────────────────────────────


class TestCallWithFallback:
    """_call_with_fallback() 메서드 단위 테스트."""

    @patch("app.rag_engine.time.sleep")
    @patch("app.rag_engine.OpenAI")
    def test_primary_model_success_no_fallback(self, mock_openai_cls, mock_sleep):
        """1차 모델이 성공하면 fallback을 사용하지 않는다."""
        engine = RagEngine()

        mock_func = MagicMock(return_value="primary_response")

        result, used_model = engine._call_with_fallback(
            mock_func,
            primary_model="gpt-5-nano",
            fallback_model="gpt-5.4-nano",
            messages=[],
        )

        assert result == "primary_response"
        assert used_model == "gpt-5-nano"
        assert mock_func.call_count == 1
        mock_func.assert_called_once_with(model="gpt-5-nano", messages=[])
        mock_sleep.assert_not_called()

    @patch("app.rag_engine.time.sleep")
    @patch("app.rag_engine.OpenAI")
    def test_primary_fails_once_then_succeeds(self, mock_openai_cls, mock_sleep):
        """1차 모델이 1회 실패 후 재시도에서 성공하면 fallback 불필요."""
        engine = RagEngine()

        mock_func = MagicMock(
            side_effect=[
                _make_api_status_error(500),
                "retry_success",
            ]
        )

        result, used_model = engine._call_with_fallback(
            mock_func,
            primary_model="gpt-5-nano",
            fallback_model="gpt-5.4-nano",
            messages=[],
        )

        assert result == "retry_success"
        assert used_model == "gpt-5-nano"
        assert mock_func.call_count == 2
        mock_sleep.assert_called_once()

    @patch("app.rag_engine.time.sleep")
    @patch("app.rag_engine.OpenAI")
    def test_primary_fails_all_fallback_succeeds(self, mock_openai_cls, mock_sleep):
        """1차 모델 2회 실패 → fallback 모델 첫 시도에서 성공."""
        engine = RagEngine()

        mock_func = MagicMock(
            side_effect=[
                _make_api_status_error(500),  # primary attempt 1
                _make_api_status_error(500),  # primary attempt 2
                "fallback_response",  # fallback attempt 1
            ]
        )

        result, used_model = engine._call_with_fallback(
            mock_func,
            primary_model="gpt-5-nano",
            fallback_model="gpt-5.4-nano",
            messages=[],
        )

        assert result == "fallback_response"
        assert used_model == "gpt-5.4-nano"
        # primary 2회 + fallback 1회 = 3회
        assert mock_func.call_count == 3

    @patch("app.rag_engine.time.sleep")
    @patch("app.rag_engine.OpenAI")
    def test_all_models_fail_raises_last_error(self, mock_openai_cls, mock_sleep):
        """1차 모델 2회 + fallback 모델 2회 모두 실패하면 마지막 에러를 raise."""
        engine = RagEngine()

        mock_func = MagicMock(
            side_effect=[
                _make_api_status_error(500),  # primary attempt 1
                _make_api_status_error(500),  # primary attempt 2
                _make_api_status_error(502),  # fallback attempt 1
                _make_api_status_error(503),  # fallback attempt 2
            ]
        )

        with pytest.raises(openai.APIStatusError) as exc_info:
            engine._call_with_fallback(
                mock_func,
                primary_model="gpt-5-nano",
                fallback_model="gpt-5.4-nano",
                messages=[],
            )

        # 마지막 에러(503)가 raise되어야 한다
        assert exc_info.value.status_code == 503
        assert mock_func.call_count == 4  # 2 + 2

    @patch("app.rag_engine.time.sleep")
    @patch("app.rag_engine.OpenAI")
    def test_client_error_no_retry_no_fallback(self, mock_openai_cls, mock_sleep):
        """400계열 에러는 재시도/fallback 없이 즉시 실패한다."""
        engine = RagEngine()

        mock_func = MagicMock(side_effect=_make_api_status_error(400))

        with pytest.raises(openai.APIStatusError) as exc_info:
            engine._call_with_fallback(
                mock_func,
                primary_model="gpt-5-nano",
                fallback_model="gpt-5.4-nano",
                messages=[],
            )

        assert exc_info.value.status_code == 400
        assert mock_func.call_count == 1
        mock_sleep.assert_not_called()

    @patch("app.rag_engine.time.sleep")
    @patch("app.rag_engine.OpenAI")
    def test_fallback_max_attempts_is_2(self, mock_openai_cls, mock_sleep):
        """FALLBACK_MAX_ATTEMPTS 상수가 2인지 확인."""
        assert FALLBACK_MAX_ATTEMPTS == 2


# ──────────────────────────────────────────────
# chat() 통합 검증 (fallback 전략)
# ──────────────────────────────────────────────


class TestChatFallbackIntegration:
    """chat() 메서드에서 fallback 로직이 동작하는지 통합 검증."""

    def _setup_engine(self):
        """테스트용 엔진을 설정한다."""
        engine = RagEngine()
        engine._configured = True
        engine._system_prompt = "테스트"
        engine._model = "gpt-5-nano"
        engine._embedding_model = "text-embedding-3-small"
        engine._collection = MagicMock()
        engine._collection.count.return_value = 0
        return engine

    @patch("app.rag_engine.time.sleep")
    @patch("app.rag_engine.OpenAI")
    def test_chat_primary_success(self, mock_openai_cls, mock_sleep):
        """chat() — 1차 모델 성공 시 해당 모델명이 ChatResponse.model에 반환된다."""
        engine = self._setup_engine()

        success_response = MagicMock()
        choice = MagicMock()
        choice.message.content = "1차 모델 답변"
        success_response.choices = [choice]

        engine._openai.chat.completions.create = MagicMock(
            return_value=success_response
        )

        result = engine.chat("테스트 질문")

        assert result.answer == "1차 모델 답변"
        assert result.model == "gpt-5-nano"
        assert engine._openai.chat.completions.create.call_count == 1

    @patch("app.rag_engine.time.sleep")
    @patch("app.rag_engine.OpenAI")
    def test_chat_fallback_success_returns_fallback_model(self, mock_openai_cls, mock_sleep):
        """chat() — 1차 모델 실패 후 fallback 성공 시 fallback 모델명이 반환된다."""
        engine = self._setup_engine()

        success_response = MagicMock()
        choice = MagicMock()
        choice.message.content = "fallback 답변"
        success_response.choices = [choice]

        engine._openai.chat.completions.create = MagicMock(
            side_effect=[
                _make_api_status_error(500),  # primary attempt 1
                _make_api_status_error(500),  # primary attempt 2
                success_response,  # fallback attempt 1
            ]
        )

        result = engine.chat("테스트 질문")

        assert result.answer == "fallback 답변"
        assert result.model == "gpt-5.4-nano"
        assert engine._openai.chat.completions.create.call_count == 3

    @patch("app.rag_engine.time.sleep")
    @patch("app.rag_engine.OpenAI")
    def test_chat_all_fail_raises_error(self, mock_openai_cls, mock_sleep):
        """chat() — 1차 모델 + fallback 모두 실패 시 에러가 발생한다."""
        engine = self._setup_engine()

        engine._openai.chat.completions.create = MagicMock(
            side_effect=[
                _make_api_status_error(500),  # primary attempt 1
                _make_api_status_error(500),  # primary attempt 2
                _make_api_status_error(500),  # fallback attempt 1
                _make_api_status_error(500),  # fallback attempt 2
            ]
        )

        with pytest.raises(openai.APIStatusError):
            engine.chat("테스트 질문")

        assert engine._openai.chat.completions.create.call_count == 4

    @patch("app.rag_engine.time.sleep")
    @patch("app.rag_engine.OpenAI")
    def test_chat_retries_on_server_error(self, mock_openai_cls, mock_sleep):
        """chat() — 1차 모델 1회 실패 후 재시도 성공."""
        engine = self._setup_engine()

        success_response = MagicMock()
        choice = MagicMock()
        choice.message.content = "테스트 답변"
        success_response.choices = [choice]

        engine._openai.chat.completions.create = MagicMock(
            side_effect=[
                _make_api_status_error(500),
                success_response,
            ]
        )

        result = engine.chat("테스트 질문")

        assert result.answer == "테스트 답변"
        assert result.model == "gpt-5-nano"
        assert engine._openai.chat.completions.create.call_count == 2


# ──────────────────────────────────────────────
# _get_embeddings (기존 재시도 로직 유지 확인)
# ──────────────────────────────────────────────


class TestEmbeddingsRetryIntegration:
    """_get_embeddings() 메서드에서 기존 재시도 로직(fallback 없음)이 유지되는지 검증."""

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

    @patch("app.rag_engine.time.sleep")
    @patch("app.rag_engine.OpenAI")
    def test_embeddings_max_retries_3(self, mock_openai_cls, mock_sleep):
        """_get_embeddings()는 최대 3회 재시도한다 (fallback 없음)."""
        engine = RagEngine()

        engine._openai.embeddings.create = MagicMock(
            side_effect=[
                _make_api_status_error(500) for _ in range(MAX_RETRIES)
            ]
        )

        with pytest.raises(openai.APIStatusError) as exc_info:
            engine._get_embeddings(["테스트"], "text-embedding-3-small")

        assert exc_info.value.status_code == 500
        assert engine._openai.embeddings.create.call_count == MAX_RETRIES

    @patch("app.rag_engine.time.sleep")
    @patch("app.rag_engine.OpenAI")
    def test_embeddings_uses_call_with_retry_not_fallback(self, mock_openai_cls, mock_sleep):
        """_get_embeddings()는 _call_with_retry를 사용하며 fallback 전략을 사용하지 않는다."""
        engine = RagEngine()

        success_response = MagicMock()
        success_response.data = [MagicMock(embedding=[0.1] * 768)]
        engine._openai.embeddings.create = MagicMock(return_value=success_response)

        # _call_with_fallback가 호출되지 않는지 확인
        with patch.object(engine, "_call_with_fallback") as mock_fallback:
            engine._get_embeddings(["테스트"], "text-embedding-3-small")
            mock_fallback.assert_not_called()
