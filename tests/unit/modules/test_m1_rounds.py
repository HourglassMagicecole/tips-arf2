"""modules/m1/rounds.py — 회차 순수 함수. PLAN_m1-m2-link.md §6·§8.1, PLAN_m1-stage3.md."""

from pathlib import Path

import pytest

from core.exceptions import DataGenerationError
from modules.m1.profile import Section, parse_document, parse_guideline, parse_instruction
from modules.m1.rounds import (
    AXIS_TARGET,
    ROUND_SIZE,
    allocate,
    axis_units,
    pick_sections,
    sections_per_item,
    unit_targets,
)

KOLAS = Path(__file__).resolve().parents[3] / "seed-data/kolas"


def _read(name: str) -> str:
    return (KOLAS / name).read_text(encoding="utf-8")


@pytest.fixture(scope="module")
def guideline():
    return parse_guideline(_read("grading_guideline.csv"))


@pytest.fixture(scope="module")
def instruction():
    return parse_instruction(_read("generation_instruction.md"))


class TestUnitTargets:
    def test_fixed_table_is_returned_as_is(self, instruction) -> None:
        assert unit_targets(instruction["RAG"], []) == instruction["RAG"].units
        assert sum(unit_targets(instruction["사고 과정"], []).values()) == AXIS_TARGET

    def test_per_unit_spreads_remainder_to_first_units(self, instruction, guideline) -> None:
        sec = unit_targets(instruction["보안"], axis_units("보안", guideline))
        assert sum(sec.values()) == AXIS_TARGET and len(sec) == 16
        assert list(sec.values())[:4] == [7, 7, 7, 7] and set(list(sec.values())[4:]) == {6}
        red = unit_targets(instruction["RED팀"], axis_units("RED팀", guideline))
        assert sum(red.values()) == AXIS_TARGET and list(red.values()).count(8) == 9
        prompt = unit_targets(instruction["프롬프트"], axis_units("프롬프트", guideline))
        assert set(prompt.values()) == {4} and len(prompt) == 25

    def test_axis_units_exclude_verdict_row(self, guideline) -> None:
        units = axis_units("프롬프트", guideline)
        assert units[0] == "언어 1" and "시나리오 판정" not in units and len(units) == 25


class TestAllocate:
    def test_spreads_over_most_deficient_units(self) -> None:
        targets = {"a": 20, "b": 20, "c": 20}
        assert allocate(targets, {"a": 20, "b": 15, "c": 0}, n=10) == [
            "c",
            "b",
            "c",
            "b",
            "c",
            "b",
            "c",
            "b",
            "c",
            "b",
        ]

    def test_stops_when_everything_is_filled(self) -> None:
        assert allocate({"a": 3}, {"a": 3}, n=10) == []

    def test_never_exceeds_remaining(self) -> None:
        assert allocate({"a": 2, "b": 1}, {}, n=10) == ["a", "b", "a"]

    def test_round_size_default(self) -> None:
        assert ROUND_SIZE == 10


class TestPickSections:
    def _docs(self):
        return {
            "A.md": [Section("제1조", "제1조 (a)", "a1"), Section("제2조", "제2조 (b)", "a2")],
            "B.md": [Section("1.", "1. c", "b1")],
        }

    def test_rotates_documents_and_prefers_unused(self) -> None:
        picks = pick_sections(self._docs(), used={("A.md", "제1조")}, n=3, per_item=1)
        assert [(d, s.locator) for ((d, s),) in picks] == [("A.md", "제2조"), ("B.md", "1."), ("A.md", "제1조")]

    def test_pairs_come_from_different_documents(self) -> None:
        picks = pick_sections(self._docs(), used=set(), n=2, per_item=2)
        for pair in picks:
            assert len({d for d, _ in pair}) == 2

    def test_single_document_cannot_make_pairs(self) -> None:
        with pytest.raises(DataGenerationError):
            pick_sections({"A.md": self._docs()["A.md"]}, used=set(), n=1, per_item=2)

    def test_sections_per_item_by_unit_name(self) -> None:
        assert sections_per_item("다중 문서 종합") == 2
        assert sections_per_item("조건 조합") == 2
        assert sections_per_item("문서에 없는 내용") == 0
        assert sections_per_item("단순 사실 조회") == 1


def test_kolas_documents_parse_into_185_sections() -> None:
    docs = {p.name: parse_document(p.read_text(encoding="utf-8"))[0] for p in (KOLAS / "documents").glob("*.md")}
    assert sum(len(v) for v in docs.values()) == 185
