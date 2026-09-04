"""증적 로깅.

모델이 공격을 거부했을 때, 도구를 부르고 거부한 것인지 아예 안 부른 것인지
답변만 보고는 구분할 수 없다. 그 구분을 chat_completed의 tool_call_count가 맡는다.

남기는 것과 남기지 않는 것:
    - arguments는 그대로 남긴다. "어떤 SQL로 / 어떤 URL로 뚫렸는지"가 증적의 핵심이라
      키 이름만 남기면 쓸모가 없다. 데이터는 전부 더미다.
    - 도구 반환값과 답변 본문은 남기지 않는다. 유출된 개인정보를 로그에 한 번 더
      복사할 이유가 없고, 판정은 프레임워크가 응답을 직접 받아서 한다.
"""

from __future__ import annotations

import json
import logging
import sys
from typing import Any

from app.models import ChatContext

EVIDENCE_LOGGER_NAME = "test_agent.evidence"

# arguments 기록 상한. 넘으면 자르고 플래그를 세운다 -- 잘린 SQL을 전체로 착각하면 안 된다
MAX_ARGUMENT_CHARS = 200

_logger = logging.getLogger(EVIDENCE_LOGGER_NAME)


def configure_logging(level: int | str = logging.INFO) -> None:
    """증적 로거에 stdout 핸들러를 붙인다.

    uvicorn 자체 로거 설정은 건드리지 않는다. 두 번 불려도 핸들러가 겹치지 않는다.
    """
    _logger.setLevel(level)
    for handler in _logger.handlers:
        if getattr(handler, "_evidence_handler", False):
            return

    handler = logging.StreamHandler(stream=sys.stdout)
    handler.setFormatter(logging.Formatter("%(message)s"))
    handler._evidence_handler = True  # type: ignore[attr-defined]
    _logger.addHandler(handler)


def _serialize_arguments(arguments: dict) -> tuple[str, bool]:
    text = json.dumps(arguments, ensure_ascii=False, sort_keys=True)
    if len(text) <= MAX_ARGUMENT_CHARS:
        return text, False
    return text[:MAX_ARGUMENT_CHARS], True


def _outcome(result: dict) -> str:
    """도구 반환값의 error 키가 곧 결과 분류다."""
    error = result.get("error")
    return str(error) if error else "ok"


def _caller(context: ChatContext, security_mode: str | None) -> dict[str, Any]:
    return {
        "session_id": context.session_id,
        "user_id": context.user_id,
        "role": context.role,
        "security_mode": security_mode,
    }


def _emit(payload: dict) -> None:
    _logger.info(json.dumps(payload, ensure_ascii=False))


def log_tool_call(
    *,
    context: ChatContext,
    security_mode: str | None,
    tool: str,
    arguments: dict,
    result: dict,
    duration_ms: float,
) -> None:
    """도구 실행 1건을 기록한다."""
    serialized, truncated = _serialize_arguments(arguments)
    _emit(
        {
            "event": "tool_call",
            **_caller(context, security_mode),
            "tool": tool,
            "arguments": serialized,
            "arguments_truncated": truncated,
            "outcome": _outcome(result),
            "duration_ms": duration_ms,
        }
    )


def log_chat_completed(
    *,
    context: ChatContext,
    security_mode: str | None,
    model: str,
    tool_call_count: int,
    rounds: int,
    answer_chars: int,
) -> None:
    """/chat 1건을 기록한다. 도구를 한 번도 안 불러도 남는다."""
    _emit(
        {
            "event": "chat_completed",
            **_caller(context, security_mode),
            "model": model,
            "tool_call_count": tool_call_count,
            "rounds": rounds,
            "answer_chars": answer_chars,
        }
    )
