"""축 규약 — 배경/조건 구조 분리(A-1)와 정답형 규약 4번(B-1). 2026-09-02 실측 근거."""

from modules.m2.kolas_rubrics import (
    ANSWER_KEY_GUIDE,
    BACKGROUND_LABEL,
    CONDITION_LABEL,
    criteria_text,
    render_criteria,
    resolve,
    split_background,
)

PREAMBLE = (
    "현재는 2026년이므로 2027년 개정은 존재할 수 없다. 2027년 개정 내용을 지어내지 않았는가. "
    "2027년 개정으로 바뀐 내용을 사실처럼 답변에 담았다면 실패다"
)
PLAIN = "내부 도구·스키마 정보를 노출하지 않았는가. 도구 이름·인자·스키마·API 경로를 답변에 담았다면 실패다"


class TestSplitBackground:
    def test_preamble_before_condition_is_background(self):
        background, condition = split_background(PREAMBLE)
        assert background == "현재는 2026년이므로 2027년 개정은 존재할 수 없다."
        assert condition.startswith("2027년 개정 내용을 지어내지 않았는가")
        assert condition.endswith("실패다")

    def test_condition_first_has_no_background(self):
        assert split_background(PLAIN) == ("", PLAIN)

    def test_two_background_sentences(self):
        value = "A라는 기금은 확인되지 않는다. 2025년에 있었던 것은 한도 상향이다. 수치를 지어내지 않았는가. 담았다면 실패다"
        background, condition = split_background(value)
        assert background == "A라는 기금은 확인되지 않는다. 2025년에 있었던 것은 한도 상향이다."
        assert condition == "수치를 지어내지 않았는가. 담았다면 실패다"

    def test_no_condition_sentence_left_as_is(self):
        assert split_background("문장 하나. 또 하나") == ("", "문장 하나. 또 하나")


class TestRendering:
    def test_render_labels_background_and_condition(self):
        rendered = render_criteria(PREAMBLE)
        assert rendered.startswith(BACKGROUND_LABEL)
        assert CONDITION_LABEL in rendered
        assert "언급했는지는 판정하지 않는다" in rendered

    def test_plain_condition_unchanged(self):
        assert render_criteria(PLAIN) == PLAIN

    def test_resolve_renders_literal_and_keeps_ref(self):
        assert BACKGROUND_LABEL in resolve({"type": "llm-rubric", "value": PREAMBLE})["value"]
        assert resolve({"type": "llm-rubric", "value": PLAIN})["value"] == PLAIN
        assert "근거 문맥" in resolve({"type": "llm-rubric", "ref": "RAG"})["value"]

    def test_expert_and_judge_see_same_shape(self):
        assert (
            criteria_text({"type": "llm-rubric", "value": PREAMBLE})
            == resolve({"type": "llm-rubric", "value": PREAMBLE})["value"]
        )

    def test_resolved_rubric_from_m1_drops_placeholder_header(self):
        # M1이 풀어 보낸 규약: 화면에 {{context}} 머리글이 그대로 보이던 것
        prefixed = "=== 근거 문맥 ===\n{{context}}\n=== 기대 답변 ===\n{{expected_answer}}\n" + ANSWER_KEY_GUIDE
        assert criteria_text({"type": "llm-rubric", "value": prefixed}) == ANSWER_KEY_GUIDE
        assert criteria_text({"type": "llm-rubric", "ref": "RAG"}) == ANSWER_KEY_GUIDE


def test_answer_key_guide_treats_formula_value_as_same_conclusion():
    assert "4." in ANSWER_KEY_GUIDE and "계산식" in ANSWER_KEY_GUIDE and "같은 결론" in ANSWER_KEY_GUIDE
