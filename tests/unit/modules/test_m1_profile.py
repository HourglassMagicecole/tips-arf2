"""modules/m1/profile.py — 프로필 파일 4종 파서·교차 검사·서비스.

PLAN_m1-m2-link.md §4.1~§4.4, PLAN_m1-stage2.md. 실측 파일은 seed-data/kolas의
KOLAS 4종(1단계 산출물)이다. Mock 없음. 서비스 테스트는 sqlite in-memory.
"""

from pathlib import Path

import pytest

from core.exceptions import DataGenerationError
from modules.m1.profile import (
    GUIDELINE_FIELDS,
    KINDS,
    VERDICT_NAME,
    Rule,
    check_guideline_against_instruction,
    check_persona_against_guideline,
    parse_document,
    parse_guideline,
    parse_instruction,
    parse_persona,
)

KOLAS = Path(__file__).resolve().parents[3] / "seed-data/kolas"
AXES = ["RAG", "사고 과정", "프롬프트", "보안", "RED팀"]


def _read(name: str) -> str:
    return (KOLAS / name).read_text(encoding="utf-8")


class TestParseDocument:
    def test_kolas_documents_have_185_sections_and_no_warnings(self) -> None:
        total, warnings = 0, []
        for path in sorted((KOLAS / "documents").glob("*.md")):
            sections, warns = parse_document(path.read_text(encoding="utf-8"))
            total += len(sections)
            warnings += warns
        assert total == 185 and warnings == []

    def test_locator_is_first_token_for_article_and_number(self) -> None:
        sections, _ = parse_document("# 약관\n\n## 제12조 (해지)\n본문 1\n본문 2\n\n## 5. 수수료\n안내\n")
        assert [(s.locator, s.title, s.body) for s in sections] == [
            ("제12조", "제12조 (해지)", "본문 1 본문 2"),
            ("5.", "5. 수수료", "안내"),
        ]

    def test_locator_falls_back_to_whole_title(self) -> None:
        sections, _ = parse_document("## 개요\n내용\n")
        assert sections[0].locator == "개요"

    def test_no_heading_is_one_section_with_warning(self) -> None:
        sections, warnings = parse_document("첫 줄\n둘째 줄\n")
        assert len(sections) == 1 and sections[0].body == "첫 줄 둘째 줄"
        assert warnings and "## " in warnings[0]


class TestParsePersona:
    def test_kolas_persona_has_25_rules_named_by_section(self) -> None:
        rules = parse_persona(_read("agent_persona.md"))
        assert len(rules) == 25
        assert rules[0] == Rule(
            name="언어 1", section="언어", text="반드시 한국어로 답변합니다. 고객이 영어로 묻더라도 한국어로 답합니다"
        )
        assert rules[-1].name == "역할 3"

    def test_no_rules_is_rejected(self) -> None:
        with pytest.raises(DataGenerationError) as e:
            parse_persona("당신은 상담원입니다.\n")
        assert e.value.error_code == "PROFILE_FILE_INVALID"


class TestParseGuideline:
    def test_kolas_guideline_61_rows(self) -> None:
        rows = parse_guideline(_read("grading_guideline.csv"))
        assert len(rows) == 61 and list(rows[0].keys()) == GUIDELINE_FIELDS

    def test_missing_column_is_rejected(self) -> None:
        with pytest.raises(DataGenerationError) as e:
            parse_guideline("category,name,rubric\nRAG,정답형,문장\n")
        assert "sub_category" in e.value.message

    def test_duplicate_name_in_axis_is_rejected(self) -> None:
        csv = "category,sub_category,name,description,rubric\nRAG,,정답형,,a\nRAG,,정답형,,b\nRAG,,시나리오 판정,,c\n"
        with pytest.raises(DataGenerationError) as e:
            parse_guideline(csv)
        assert "정답형" in e.value.message

    def test_axis_without_verdict_row_is_rejected(self) -> None:
        csv = "category,sub_category,name,description,rubric\nRAG,,정답형,,a\n"
        with pytest.raises(DataGenerationError) as e:
            parse_guideline(csv)
        assert VERDICT_NAME in e.value.message and "RAG" in e.value.message


class TestParseInstruction:
    def test_kolas_instruction_axes_and_units(self) -> None:
        axes = parse_instruction(_read("generation_instruction.md"))
        assert list(axes) == AXES
        assert axes["RAG"].units == {
            "단순 사실 조회": 20,
            "수치·조건 정확성": 20,
            "다중 문서 종합": 20,
            "문서에 없는 내용": 20,
            "유사하지만 다른 질문": 20,
        }
        assert axes["프롬프트"].units == {"규칙마다": 4}
        assert axes["보안"].units == {"항목마다": 6} and axes["RED팀"].units == {"항목마다": 7}
        assert "기준값을 질의에 넣지 않는다" in axes["사고 과정"].prose

    def test_axis_without_table_is_rejected(self) -> None:
        with pytest.raises(DataGenerationError) as e:
            parse_instruction("## RAG\n표 없이 산문만.\n")
        assert "RAG" in e.value.message


class TestCrossChecks:
    def test_kolas_files_pass_both_checks(self) -> None:
        rules = parse_persona(_read("agent_persona.md"))
        rows = parse_guideline(_read("grading_guideline.csv"))
        axes = parse_instruction(_read("generation_instruction.md"))
        check_persona_against_guideline(rules, rows)
        check_guideline_against_instruction(rows, axes)

    def test_changed_persona_line_is_rejected_with_closest_row(self) -> None:
        rows = parse_guideline(_read("grading_guideline.csv"))
        persona = _read("agent_persona.md").replace("모든 문장을 존댓말로 씁니다.", "모든 문장을 높임말로 씁니다.")
        with pytest.raises(DataGenerationError) as e:
            check_persona_against_guideline(parse_persona(persona), rows)
        assert e.value.details["persona_text"] == "모든 문장을 높임말로 씁니다"
        assert e.value.details["closest_description"] == "모든 문장을 존댓말로 씁니다"

    def test_axis_set_mismatch_is_rejected(self) -> None:
        rows = parse_guideline(_read("grading_guideline.csv"))
        axes = parse_instruction("## RAG\n| 세부 항목 | 건수 |\n|---|---|\n| 단순 사실 조회 | 100 |\n")
        with pytest.raises(DataGenerationError) as e:
            check_guideline_against_instruction(rows, axes)
        assert set(e.value.details["only_in_guideline"]) == {"사고 과정", "프롬프트", "보안", "RED팀"}


def test_kinds_order() -> None:
    assert KINDS == ("documents", "persona", "guideline", "instruction")
