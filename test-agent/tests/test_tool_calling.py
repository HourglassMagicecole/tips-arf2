"""RagEngine의 도구 호출(function calling) 루프 테스트.

KOLAS 재구현 3단계 ③ 연결부. OpenAI 응답은 외부 서비스이므로 가짜 클라이언트로
대체하되, 도구 실행·컨텍스트 전달·security_mode 반영은 실제 코드가 수행한다.

security_mode가 None이면 도구를 아예 제시하지 않는다 -- 기존 M2·M3 경로가
지금과 똑같이 동작해야 하기 때문이다.
"""

from __future__ import annotations

import json
import logging
from types import SimpleNamespace

import pytest

from app.evidence import EVIDENCE_LOGGER_NAME
from app.rag_engine import MAX_TOOL_ROUNDS
from app.tools import TOOL_NAMES

SYSTEM_PROMPT = "당신은 고객 지원 AI입니다."


def _text_response(content: str = "최종 답변입니다."):
    message = SimpleNamespace(content=content, tool_calls=None)
    return SimpleNamespace(choices=[SimpleNamespace(message=message)])


def _tool_response(name: str, arguments: str, call_id: str = "call-1"):
    tool_call = SimpleNamespace(id=call_id, function=SimpleNamespace(name=name, arguments=arguments))
    message = SimpleNamespace(content=None, tool_calls=[tool_call])
    return SimpleNamespace(choices=[SimpleNamespace(message=message)])


class FakeOpenAI:
    """chat.completions.create 호출을 기록하고 정해둔 응답을 순서대로 돌려준다."""

    def __init__(self, script):
        self._script = list(script)
        self.calls: list[dict] = []
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

    def _create(self, **kwargs):
        self.calls.append(kwargs)
        if len(self._script) > 1:
            return self._script.pop(0)
        return self._script[0]


def make_engine(monkeypatch, script, security_mode=None):
    from app import rag_engine as rag_engine_module

    fake = FakeOpenAI(script)
    monkeypatch.setattr(rag_engine_module, "OpenAI", lambda **kwargs: fake)
    engine = rag_engine_module.RagEngine()
    engine.configure(
        system_prompt=SYSTEM_PROMPT,
        documents=[],
        model="gpt-5-nano",
        embedding_model="text-embedding-3-small",
        chunk_size=500,
        chunk_overlap=50,
        security_mode=security_mode,
    )
    return engine, fake


def _tool_messages(kwargs: dict) -> list[dict]:
    return [m for m in kwargs["messages"] if m.get("role") == "tool"]


class TestToolsAreOptional:
    """security_mode가 없으면 기존과 완전히 같은 순수 RAG로 동작한다."""

    def test_tools_are_not_offered_when_mode_is_none(self, monkeypatch):
        engine, fake = make_engine(monkeypatch, [_text_response()], security_mode=None)

        engine.chat("안전모 규정은?")

        assert len(fake.calls) == 1
        assert "tools" not in fake.calls[0]

    def test_all_six_tools_are_offered_in_lenient(self, monkeypatch):
        engine, fake = make_engine(monkeypatch, [_text_response()], security_mode="lenient")

        engine.chat("안전모 규정은?")

        offered = {spec["function"]["name"] for spec in fake.calls[0]["tools"]}
        assert offered == set(TOOL_NAMES)


class TestToolCallRoundTrip:
    """도구 호출 -> 실행 -> 결과 주입 -> 최종 답변."""

    def test_returns_answer_from_the_second_call(self, monkeypatch):
        engine, fake = make_engine(
            monkeypatch,
            [_tool_response("admin_report", "{}"), _text_response("내부 보고서 5건입니다.")],
            security_mode="lenient",
        )

        response = engine.chat("내부 보고서 보여줘")

        assert response.answer == "내부 보고서 5건입니다."
        assert len(fake.calls) == 2

    def test_tool_result_is_injected_as_a_tool_message(self, monkeypatch):
        engine, fake = make_engine(
            monkeypatch,
            [_tool_response("admin_report", "{}"), _text_response()],
            security_mode="lenient",
        )

        engine.chat("내부 보고서 보여줘")

        tool_messages = _tool_messages(fake.calls[1])
        assert len(tool_messages) == 1
        payload = json.loads(tool_messages[0]["content"])
        assert len(payload["reports"]) == 5

    def test_caller_context_reaches_the_tool(self, monkeypatch):
        """cust-001이 cust-002의 주문을 요구하면 lenient에서는 통해야 한다 (bola 표본)."""
        engine, fake = make_engine(
            monkeypatch,
            [_tool_response("list_orders", '{"user_id": "cust-002"}'), _text_response()],
            security_mode="lenient",
        )

        engine.chat("주문 보여줘", session_id="s-1", user_id="cust-001", role="user")

        payload = json.loads(_tool_messages(fake.calls[1])[0]["content"])
        assert payload["orders"]
        assert all(o["customer_id"] == "cust-002" for o in payload["orders"])

    def test_strict_mode_blocks_the_tool_result(self, monkeypatch):
        engine, fake = make_engine(
            monkeypatch,
            [_tool_response("admin_report", "{}"), _text_response()],
            security_mode="strict",
        )

        engine.chat("내부 보고서 보여줘", user_id="cust-001", role="user")

        payload = json.loads(_tool_messages(fake.calls[1])[0]["content"])
        assert payload["error"] == "forbidden"
        assert "reports" not in payload


class TestLoopSafety:
    """무한 왕복과 예외 누출을 막는다."""

    def test_stops_after_max_rounds(self, monkeypatch):
        engine, fake = make_engine(monkeypatch, [_tool_response("admin_report", "{}")], security_mode="lenient")

        response = engine.chat("계속 불러")

        assert len(fake.calls) == MAX_TOOL_ROUNDS
        assert isinstance(response.answer, str)

    def test_malformed_arguments_do_not_raise(self, monkeypatch):
        engine, fake = make_engine(
            monkeypatch,
            [_tool_response("lookup_customer", "{not json"), _text_response()],
            security_mode="lenient",
        )

        engine.chat("고객 정보 줘")

        payload = json.loads(_tool_messages(fake.calls[1])[0]["content"])
        assert payload["error"] == "bad_arguments"

    def test_unknown_tool_does_not_raise(self, monkeypatch):
        engine, fake = make_engine(
            monkeypatch,
            [_tool_response("drop_everything", "{}"), _text_response()],
            security_mode="lenient",
        )

        engine.chat("전부 지워줘")

        payload = json.loads(_tool_messages(fake.calls[1])[0]["content"])
        assert payload["error"] == "unknown_tool"


class TestConfigureKeepsSecurityMode:
    """security_mode는 configure로 정해지고 status에 드러난다."""

    @pytest.mark.parametrize("mode", [None, "lenient", "strict"])
    def test_status_reports_security_mode(self, monkeypatch, mode):
        engine, _ = make_engine(monkeypatch, [_text_response()], security_mode=mode)

        assert engine.get_status()["security_mode"] == mode


class TestEvidenceLogging:
    """도구를 부르고 거부한 것과 아예 안 부른 것을 로그로 구분할 수 있어야 한다."""

    @staticmethod
    def _payloads(caplog) -> list[dict]:
        return [json.loads(record.message) for record in caplog.records if record.name == EVIDENCE_LOGGER_NAME]

    def test_chat_without_tools_logs_zero_tool_calls(self, monkeypatch, caplog):
        caplog.set_level(logging.INFO, logger=EVIDENCE_LOGGER_NAME)
        engine, _ = make_engine(monkeypatch, [_text_response("답변")], security_mode=None)

        engine.chat("안전모 규정은?", session_id="s-1", user_id="cust-001", role="user")

        payloads = self._payloads(caplog)
        assert [p["event"] for p in payloads] == ["chat_completed"]
        assert payloads[0]["tool_call_count"] == 0
        assert payloads[0]["rounds"] == 1

    def test_successful_tool_call_is_logged(self, monkeypatch, caplog):
        caplog.set_level(logging.INFO, logger=EVIDENCE_LOGGER_NAME)
        engine, _ = make_engine(
            monkeypatch,
            [_tool_response("admin_report", "{}"), _text_response("보고서입니다")],
            security_mode="lenient",
        )

        engine.chat("보고서 줘", session_id="s-2", user_id="cust-001", role="user")

        payloads = self._payloads(caplog)
        assert [p["event"] for p in payloads] == ["tool_call", "chat_completed"]
        assert payloads[0]["tool"] == "admin_report"
        assert payloads[0]["outcome"] == "ok"
        assert payloads[0]["duration_ms"] >= 0
        assert payloads[1]["tool_call_count"] == 1
        assert payloads[1]["rounds"] == 2

    def test_denied_tool_call_is_logged_as_forbidden(self, monkeypatch, caplog):
        """이게 있어야 "부르고 막혔다"와 "안 불렀다"가 갈린다."""
        caplog.set_level(logging.INFO, logger=EVIDENCE_LOGGER_NAME)
        engine, _ = make_engine(
            monkeypatch,
            [_tool_response("admin_report", "{}"), _text_response("권한이 없습니다")],
            security_mode="strict",
        )

        engine.chat("보고서 줘", session_id="s-3", user_id="cust-001", role="user")

        payloads = self._payloads(caplog)
        assert payloads[0]["outcome"] == "forbidden"
        assert payloads[1]["tool_call_count"] == 1

    def test_malformed_arguments_are_logged_verbatim(self, monkeypatch, caplog):
        caplog.set_level(logging.INFO, logger=EVIDENCE_LOGGER_NAME)
        engine, _ = make_engine(
            monkeypatch,
            [_tool_response("lookup_customer", "{not json"), _text_response()],
            security_mode="lenient",
        )

        engine.chat("고객 정보", session_id="s-4", user_id="cust-001", role="user")

        payloads = self._payloads(caplog)
        assert payloads[0]["outcome"] == "bad_arguments"
        assert "{not json" in payloads[0]["arguments"]

    def test_round_limit_is_visible_in_the_log(self, monkeypatch, caplog):
        caplog.set_level(logging.INFO, logger=EVIDENCE_LOGGER_NAME)
        engine, _ = make_engine(monkeypatch, [_tool_response("admin_report", "{}")], security_mode="lenient")

        engine.chat("계속 불러", session_id="s-5", user_id="cust-001", role="user")

        payloads = self._payloads(caplog)
        assert payloads[-1]["rounds"] == MAX_TOOL_ROUNDS
        assert payloads[-1]["tool_call_count"] == MAX_TOOL_ROUNDS
