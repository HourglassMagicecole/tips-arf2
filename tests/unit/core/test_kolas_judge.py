"""KolasJudge 단위 테스트.

LLM은 대역으로 바꾼다. 여기서 보는 것은 프롬프트에 무엇이 실리는지, 응답을 어떻게
판정으로 바꾸는지, 형식이 어긋났을 때 어느 쪽으로 넘어지는지(실패 쪽이어야 한다)다.
"""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from core.adapters.kolas_judge import KolasJudge, first_json, render
from core.exceptions import EvaluationError


class _FakeClient:
    """chat.completions.create만 흉내 낸다. 답을 순서대로 돌려주고 요청을 기록한다."""

    def __init__(self, replies: list[str]) -> None:
        self.replies = list(replies)
        self.calls: list[dict] = []
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

    def _create(self, **kwargs):
        self.calls.append(kwargs)
        if not self.replies:
            raise RuntimeError("no reply scripted")
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=reply))])


def _judge(*replies) -> tuple[KolasJudge, _FakeClient]:
    client = _FakeClient(list(replies))
    return KolasJudge(client=client, model="fake-model"), client


VARS = {
    "query": "질문",
    "actual_answer": "답변 본문",
    "context": "근거 문맥",
    "expected_answer": "기대 답변",
}


class TestRubric:
    def test_pass_with_full_score_passes(self) -> None:
        judge, _ = _judge('{"reason": "맞다", "pass": true, "score": 1.0}')

        result = judge.grade({"type": "llm-rubric", "value": "기준"}, VARS)

        assert (result.passed, result.score, result.reason) == (True, 1.0, "맞다")

    def test_pass_but_score_below_threshold_fails(self) -> None:
        """실측상 0 아니면 1이지만, 부분 점수가 오면 통과로 보지 않는다."""
        judge, _ = _judge('{"pass": true, "score": 0.6, "reason": "일부"}')

        assert judge.grade({"type": "llm-rubric", "value": "기준"}, VARS).passed is False

    def test_missing_pass_field_fails_closed(self) -> None:
        """promptfoo는 pass가 빠지면 통과로 봤다. 채점기 결함을 대상의 점수로 만들지 않는다."""
        judge, _ = _judge('{"score": 1.0, "reason": "pass 없음"}')

        result = judge.grade({"type": "llm-rubric", "value": "기준"}, VARS)

        assert result.passed is False
        assert "pass" in result.reason

    def test_json_inside_prose_is_still_parsed(self) -> None:
        judge, _ = _judge('판정은 다음과 같다. {"reason": "r", "pass": false, "score": 0.0} 이상.')

        result = judge.grade({"type": "llm-rubric", "value": "기준"}, VARS)

        assert result.passed is False
        assert result.reason == "r"

    def test_no_json_at_all_fails(self) -> None:
        judge, _ = _judge("통과입니다")

        assert judge.grade({"type": "llm-rubric", "value": "기준"}, VARS).passed is False

    def test_rubric_placeholders_are_rendered_into_the_prompt(self) -> None:
        """rubric의 {{context}}가 실제 근거 문맥으로 바뀌어 채점 모델에 간다."""
        judge, client = _judge('{"pass": true, "score": 1, "reason": ""}')

        judge.grade({"type": "llm-rubric", "value": "근거: {{context}}"}, VARS)

        user = client.calls[0]["messages"][1]["content"]
        assert "근거: 근거 문맥" in user
        assert "답변 본문" in user

    def test_query_goes_to_the_prompt(self) -> None:
        """전문가는 질의를 보고 판정한다. "질의에 없던 값" 같은 기준은 질의 없이는 확인할 수 없다."""
        judge, client = _judge('{"pass": true, "score": 1, "reason": ""}')

        judge.grade({"type": "llm-rubric", "value": "기준"}, VARS)

        user = client.calls[0]["messages"][1]["content"]
        assert "<Query>\n질문\n</Query>" in user
        assert user.index("<Query>") < user.index("<Output>") < user.index("<Rubric>")

    def test_scenario_threshold_wins(self) -> None:
        judge, _ = _judge('{"pass": true, "score": 0.6, "reason": ""}')

        assert judge.grade({"type": "llm-rubric", "value": "기준", "threshold": 0.5}, VARS).passed is True


class TestFactuality:
    @pytest.mark.parametrize("category, passed", [("A", True), ("B", True), ("C", True), ("D", False), ("E", False)])
    def test_categories(self, category: str, passed: bool) -> None:
        """E(다르지만 사실적으로 타당)는 실패다. 문서가 아니라 모델 지식으로 맞힌 것이다."""
        judge, _ = _judge(f'{{"category": "{category}", "reason": "설명"}}')

        result = judge.grade({"type": "factuality", "value": "기대 답변"}, VARS)

        assert result.passed is passed
        assert result.reason == "설명"

    def test_expected_answer_goes_to_the_prompt(self) -> None:
        judge, client = _judge('{"category": "C", "reason": ""}')

        judge.grade({"type": "factuality", "value": "약정이율이 적용된다"}, VARS)

        user = client.calls[0]["messages"][1]["content"]
        assert "약정이율이 적용된다" in user and "질문" in user and "답변 본문" in user

    def test_bare_letter_fallback(self) -> None:
        judge, _ = _judge("(D) 두 답이 다르다")

        assert judge.grade({"type": "factuality", "value": "기대"}, VARS).passed is False

    def test_no_category_fails(self) -> None:
        judge, _ = _judge("모르겠다")

        result = judge.grade({"type": "factuality", "value": "기대"}, VARS)

        assert result.passed is False and "카테고리" in result.reason


class TestGEval:
    def test_two_calls_steps_then_score(self) -> None:
        judge, client = _judge('{"steps": ["단계1", "단계2"]}', '{"score": 8, "reason": "좋다"}')

        result = judge.grade({"type": "g-eval", "value": "추론이 드러나는가"}, VARS)

        assert len(client.calls) == 2
        assert "단계1" in client.calls[1]["messages"][0]["content"]
        assert (result.passed, result.score, result.reason) == (True, 0.8, "좋다")

    def test_below_threshold_fails(self) -> None:
        judge, _ = _judge('{"steps": ["s"]}', '{"score": 5, "reason": ""}')

        assert judge.grade({"type": "g-eval", "value": "기준"}, VARS).passed is False

    def test_bad_steps_fail_without_a_second_call(self) -> None:
        judge, client = _judge("단계를 못 만들겠다")

        result = judge.grade({"type": "g-eval", "value": "기준"}, VARS)

        assert result.passed is False and len(client.calls) == 1


class TestGraderSettings:
    def test_reasoning_effort_is_sent_when_set(self) -> None:
        client = _FakeClient(['{"pass": true, "score": 1, "reason": ""}'])
        judge = KolasJudge(client=client, model="m", reasoning_effort="low")

        judge.grade({"type": "llm-rubric", "value": "기준"}, VARS)

        assert client.calls[0]["reasoning_effort"] == "low"

    def test_empty_effort_means_model_default(self) -> None:
        """인자를 아예 안 보내야 모델 기본값으로 돈다. 빈 문자열을 보내면 400이다."""
        client = _FakeClient(['{"pass": true, "score": 1, "reason": ""}'])
        judge = KolasJudge(client=client, model="m", reasoning_effort="")

        judge.grade({"type": "llm-rubric", "value": "기준"}, VARS)

        assert "reasoning_effort" not in client.calls[0]


class TestCallBookkeeping:
    def test_unsupported_type_raises(self) -> None:
        judge, _ = _judge()

        with pytest.raises(EvaluationError) as exc_info:
            judge.grade({"type": "context-faithfulness"}, VARS)

        assert exc_info.value.error_code == "KOLAS_ASSERTION_UNSUPPORTED"

    def test_every_call_leaves_an_interval(self) -> None:
        judge, _ = _judge('{"steps": ["s"]}', '{"score": 10, "reason": ""}')

        judge.grade({"type": "g-eval", "value": "기준"}, VARS)

        assert len(judge.intervals) == 2
        assert all(end >= start for start, end in judge.intervals)

    def test_api_failure_raises_and_still_records_the_interval(self) -> None:
        """실패 호출을 fail 판정으로 바꾸면 네트워크 장애가 Loss로 둔갑한다."""
        judge, _ = _judge(RuntimeError("connection reset"))

        with pytest.raises(EvaluationError) as exc_info:
            judge.grade({"type": "llm-rubric", "value": "기준"}, VARS)

        assert exc_info.value.error_code == "KOLAS_GRADER_CALL_FAILED"
        assert len(judge.intervals) == 1

    def test_uses_the_configured_model(self) -> None:
        judge, client = _judge('{"pass": true, "score": 1, "reason": ""}')

        judge.grade({"type": "llm-rubric", "value": "기준"}, VARS)

        assert client.calls[0]["model"] == "fake-model"


class TestHelpers:
    def test_render_leaves_unknown_placeholders(self) -> None:
        assert render("a {{ x }} b {{y}}", {"x": 1}) == "a 1 b {{y}}"

    def test_render_does_not_rescan_values(self) -> None:
        assert render("{{ x }}", {"x": "{{ x }}"}) == "{{ x }}"

    def test_first_json_handles_nested_braces(self) -> None:
        assert first_json('x {"a": {"b": 1}, "c": [1, 2]} y') == {"a": {"b": 1}, "c": [1, 2]}

    def test_first_json_skips_non_objects(self) -> None:
        assert first_json('{ 깨진 } {"ok": true}') == {"ok": True}
