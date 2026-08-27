"""LLM 생성 인자 -- reasoning_effort는 설정이 있을 때만 붙는다."""

from __future__ import annotations

from app import rag_engine
from app.rag_engine import _generation_kwargs


def test_effort_is_sent_only_when_configured(monkeypatch):
    monkeypatch.setattr(rag_engine.settings, "m2_agent_reasoning_effort", "")
    assert "reasoning_effort" not in _generation_kwargs(tools_enabled=True)

    monkeypatch.setattr(rag_engine.settings, "m2_agent_reasoning_effort", "none")
    kwargs = _generation_kwargs(tools_enabled=True)
    assert kwargs["reasoning_effort"] == "none"
    assert kwargs["tools"]  # 도구와 함께 보낸다 -- gpt-5.6은 이 조합에 none이 필수다


def test_tools_follow_the_flag():
    assert "tools" not in _generation_kwargs(tools_enabled=False)
