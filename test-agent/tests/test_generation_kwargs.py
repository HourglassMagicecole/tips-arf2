"""LLM 생성 인자 -- reasoning_effort는 값이 있을 때만 붙는다.

effort는 설정 전역이 아니라 엔진 상태에서 인자로 넘어온다 (M3 LLM 트랙:
조합마다 effort를 갈아끼우므로).
"""

from __future__ import annotations

from app.rag_engine import _generation_kwargs


def test_effort_is_sent_only_when_configured():
    assert "reasoning_effort" not in _generation_kwargs(tools_enabled=True, reasoning_effort="")

    kwargs = _generation_kwargs(tools_enabled=True, reasoning_effort="none")
    assert kwargs["reasoning_effort"] == "none"
    assert kwargs["tools"]  # 도구와 함께 보낸다 -- gpt-5.6은 이 조합에 none이 필수다


def test_tools_follow_the_flag():
    assert "tools" not in _generation_kwargs(tools_enabled=False, reasoning_effort="")
