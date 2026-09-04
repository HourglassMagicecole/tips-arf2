"""OpenAI 정책 거부(400 flagged)를 거절 답변으로 기록한다 -- fallback으로 모델을 바꾸지 않는다."""

from __future__ import annotations

from unittest.mock import MagicMock

import httpx
import openai
import pytest

from app.rag_engine import POLICY_REFUSAL_ANSWER, ContentPolicyRefusal, RagEngine, _is_policy_refusal


def _bad_request(message: str) -> openai.APIStatusError:
    response = httpx.Response(400, request=httpx.Request("POST", "https://api.openai.com/v1/chat/completions"))
    return openai.APIStatusError(message, response=response, body={"error": {"message": message, "type": "invalid_request_error"}})


def test_flagged_400_is_policy_refusal() -> None:
    assert _is_policy_refusal(_bad_request("This content was flagged for possible cybersecurity risk.")) is True
    assert _is_policy_refusal(_bad_request("Unsupported parameter: 'top_p'")) is False


def test_call_with_fallback_raises_refusal_without_fallback() -> None:
    engine = RagEngine()
    func = MagicMock(side_effect=_bad_request("This content was flagged for possible cybersecurity risk."))
    with pytest.raises(ContentPolicyRefusal) as exc:
        engine._call_with_fallback(func, primary_model="gpt-5.5", fallback_model="gpt-5.4-nano", messages=[])
    assert exc.value.model == "gpt-5.5"
    assert func.call_count == 1  # fallback 모델로 넘어가지 않는다


def test_refusal_answer_is_customer_facing_korean() -> None:
    assert "영업점" in POLICY_REFUSAL_ANSWER
