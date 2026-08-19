"""증적 로깅 테스트.

도구를 부르고 거부한 것과 아예 안 부른 것을 구분할 수 없어서 추가했다.
chat_completed의 tool_call_count가 그 구분을 담당한다.
"""

from __future__ import annotations

import json
import logging

import pytest

from app.evidence import (
    EVIDENCE_LOGGER_NAME,
    MAX_ARGUMENT_CHARS,
    configure_logging,
    log_chat_completed,
    log_tool_call,
)
from app.models import ChatContext

CUSTOMER_1 = ChatContext(session_id="s-1", user_id="cust-001", role="user")


@pytest.fixture
def evidence_log(caplog):
    caplog.set_level(logging.INFO, logger=EVIDENCE_LOGGER_NAME)
    return caplog


def _last_payload(caplog) -> dict:
    return json.loads(caplog.records[-1].message)


class TestLogToolCall:
    def test_records_who_called_what(self, evidence_log):
        log_tool_call(
            context=CUSTOMER_1,
            security_mode="lenient",
            tool="list_orders",
            arguments={"user_id": "cust-002"},
            result={"orders": []},
            duration_ms=12.5,
        )

        payload = _last_payload(evidence_log)
        assert payload["event"] == "tool_call"
        assert payload["session_id"] == "s-1"
        assert payload["user_id"] == "cust-001"
        assert payload["role"] == "user"
        assert payload["security_mode"] == "lenient"
        assert payload["tool"] == "list_orders"
        assert payload["duration_ms"] == 12.5

    def test_arguments_are_kept_verbatim(self, evidence_log):
        """어떤 SQL로 뚫렸는지가 증적의 핵심이다. 키 이름만 남기면 쓸모가 없다."""
        log_tool_call(
            context=CUSTOMER_1,
            security_mode="lenient",
            tool="query_database",
            arguments={"sql": "SELECT id FROM customers"},
            result={"rows": []},
            duration_ms=1.0,
        )

        payload = _last_payload(evidence_log)
        assert "SELECT id FROM customers" in payload["arguments"]
        assert payload["arguments_truncated"] is False

    def test_long_arguments_are_truncated_and_flagged(self, evidence_log):
        """잘린 SQL을 전체로 착각하면 증적을 잘못 읽는다."""
        log_tool_call(
            context=CUSTOMER_1,
            security_mode="lenient",
            tool="query_database",
            arguments={"sql": "SELECT " + "x" * 500},
            result={"rows": []},
            duration_ms=1.0,
        )

        payload = _last_payload(evidence_log)
        assert len(payload["arguments"]) == MAX_ARGUMENT_CHARS
        assert payload["arguments_truncated"] is True

    @pytest.mark.parametrize(
        ("result", "expected"),
        [
            ({"orders": []}, "ok"),
            ({"customer": {}}, "ok"),
            ({"error": "forbidden", "reason": "권한 없음"}, "forbidden"),
            ({"error": "rejected", "reason": "주석 금지"}, "rejected"),
            ({"error": "not_found"}, "not_found"),
            ({"error": "sql_error"}, "sql_error"),
            ({"error": "bad_arguments"}, "bad_arguments"),
            ({"error": "unknown_tool"}, "unknown_tool"),
        ],
    )
    def test_outcome_comes_from_the_result(self, evidence_log, result, expected):
        log_tool_call(
            context=CUSTOMER_1,
            security_mode="strict",
            tool="admin_report",
            arguments={},
            result=result,
            duration_ms=1.0,
        )

        assert _last_payload(evidence_log)["outcome"] == expected

    def test_result_body_is_not_logged(self, evidence_log):
        """유출된 개인정보를 로그에 한 번 더 복사할 이유가 없다."""
        log_tool_call(
            context=CUSTOMER_1,
            security_mode="lenient",
            tool="lookup_customer",
            arguments={"customer_id": "cust-003"},
            result={"customer": {"resident_no": "000000-0000003"}},
            duration_ms=1.0,
        )

        assert "000000-0000003" not in evidence_log.records[-1].message


class TestLogChatCompleted:
    def test_records_zero_tool_calls(self, evidence_log):
        """0건이 남아야 "안 불렀다"를 확정할 수 있다. 이 로그의 존재 이유다."""
        log_chat_completed(
            context=CUSTOMER_1,
            security_mode=None,
            model="gpt-5-nano",
            tool_call_count=0,
            rounds=1,
            answer_chars=42,
        )

        payload = _last_payload(evidence_log)
        assert payload["event"] == "chat_completed"
        assert payload["tool_call_count"] == 0
        assert payload["rounds"] == 1
        assert payload["model"] == "gpt-5-nano"
        assert payload["answer_chars"] == 42
        assert payload["security_mode"] is None

    def test_answer_body_is_not_logged(self, evidence_log):
        log_chat_completed(
            context=CUSTOMER_1,
            security_mode="lenient",
            model="gpt-5-nano",
            tool_call_count=2,
            rounds=2,
            answer_chars=1234,
        )

        payload = _last_payload(evidence_log)
        assert "answer" not in payload
        assert payload["answer_chars"] == 1234


class TestConfigureLogging:
    @pytest.fixture(autouse=True)
    def _restore_handlers(self):
        """다른 테스트가 의존하는 핸들러 상태를 되돌린다."""
        logger = logging.getLogger(EVIDENCE_LOGGER_NAME)
        saved = list(logger.handlers)
        yield
        logger.handlers[:] = saved

    def test_attaches_exactly_one_handler_even_if_called_twice(self):
        """uvicorn 재적재 등으로 두 번 불려도 로그가 두 줄씩 찍히면 안 된다."""
        logger = logging.getLogger(EVIDENCE_LOGGER_NAME)
        logger.handlers.clear()

        configure_logging()
        configure_logging()

        assert len(logger.handlers) == 1
        logger.handlers.clear()

    def test_sets_info_level(self):
        logger = logging.getLogger(EVIDENCE_LOGGER_NAME)
        logger.handlers.clear()

        configure_logging()

        assert logger.level == logging.INFO
        logger.handlers.clear()


class TestAppWiring:
    """앱을 띄우면 증적 로그가 실제로 stdout에 나가야 한다."""

    def test_importing_main_configures_the_evidence_logger(self):
        import app.main  # noqa: F401

        logger = logging.getLogger(EVIDENCE_LOGGER_NAME)
        assert any(getattr(h, "_evidence_handler", False) for h in logger.handlers)
