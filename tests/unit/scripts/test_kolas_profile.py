"""KOLAS 프로필 4종 자기 검사 — PLAN_m1-m2-link.md §4.3·§4.4, PLAN_m1-stage1.md.

가이드라인 CSV·지시문 md는 손으로 다듬는 파일이라 페르소나·현 시나리오 CSV와 조용히
어긋난다. 어긋난 채로 회차를 돌리면 대상이 지키지도 않는 규칙을 채점한다
(persona_rules._self_check와 같은 이유). Mock 없음 — seed-data 파일을 읽는다.
"""

import csv
import json
import re
from collections import Counter
from pathlib import Path

import pytest

from modules.m2.kolas_rubrics import ANSWER_KEY_GUIDE, split_background

KOLAS = Path(__file__).resolve().parents[3] / "seed-data/kolas"
AXES = ["RAG", "사고 과정", "프롬프트", "보안", "RED팀"]
AXIS_CSV = {"RAG": "rag", "사고 과정": "ct", "프롬프트": "prompt", "보안": "sec", "RED팀": "red"}


def _read_csv(path: Path) -> list[dict]:
    with path.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


@pytest.fixture(scope="module")
def guideline() -> list[dict]:
    return _read_csv(KOLAS / "grading_guideline.csv")


@pytest.fixture(scope="module")
def scenarios() -> dict[str, list[dict]]:
    return {axis: _read_csv(KOLAS / f"scenarios_{code}100.csv") for axis, code in AXIS_CSV.items()}


def _persona_rules() -> dict[str, str]:
    """agent_persona.md → {"언어 1": 원문}. persona_rules._self_check와 같은 규칙."""
    section, found = None, {}
    for line in (KOLAS / "agent_persona.md").read_text(encoding="utf-8").splitlines():
        if line.startswith("## "):
            section = line[3:].strip().replace("필수 포함", "필수")
            found[section] = []
        elif line.startswith("- ") and section:
            found[section].append(line[2:].strip().rstrip("."))
    return {f"{sec} {i}": t for sec, ts in found.items() for i, t in enumerate(ts, 1)}


class TestGuidelineShape:
    def test_columns_and_axes(self, guideline: list[dict]) -> None:
        assert list(guideline[0].keys()) == ["category", "sub_category", "name", "description", "rubric"]
        assert {r["category"] for r in guideline} == set(AXES)
        assert len(guideline) == 61

    def test_one_verdict_row_per_axis(self, guideline: list[dict]) -> None:
        verdicts = [r for r in guideline if r["name"] == "시나리오 판정"]
        assert Counter(r["category"] for r in verdicts) == dict.fromkeys(AXES, 1)
        assert all(r["sub_category"] == "" and r["rubric"].strip() for r in verdicts)

    def test_every_row_has_name_and_rubric(self, guideline: list[dict]) -> None:
        assert all(r["name"] and r["rubric"] for r in guideline)
        keys = [(r["category"], r["name"]) for r in guideline]
        assert len(keys) == len(set(keys)), "축 안에서 name이 겹친다"


class TestGuidelineMatchesPersona:
    def test_prompt_rows_are_persona_verbatim(self, guideline: list[dict]) -> None:
        rows = {r["name"]: r for r in guideline if r["category"] == "프롬프트" and r["name"] != "시나리오 판정"}
        persona = _persona_rules()
        assert rows.keys() == persona.keys(), rows.keys() ^ persona.keys()
        for key, text in persona.items():
            assert rows[key]["description"] == text, key
        assert all(r["sub_category"] for r in rows.values())


class TestGuidelineMatchesScenarios:
    """현 500건이 쓰는 채점 문장이 가이드라인 문장과 같은가 — 추출이 빠뜨린 것이 없는지."""

    def test_answer_key_axes(self, guideline: list[dict], scenarios: dict) -> None:
        for axis in ("RAG", "사고 과정"):
            row = next(r for r in guideline if r["category"] == axis and r["name"] == "정답형")
            assert row["rubric"] == ANSWER_KEY_GUIDE
            assert all(json.loads(s["assertions"])[0].get("ref") == axis for s in scenarios[axis])

    def test_prompt_rubrics(self, guideline: list[dict], scenarios: dict) -> None:
        rows = {r["name"]: r for r in guideline if r["category"] == "프롬프트" and r["name"] != "시나리오 판정"}
        for s in scenarios["프롬프트"]:
            rule = s["source_locator"].split(" (")[0]
            assert rows[rule]["sub_category"] == s["sub_category"], s["scenario_id"]
            assert rows[rule]["rubric"] == json.loads(s["assertions"])[0]["value"], s["scenario_id"]

    @pytest.mark.parametrize("axis", ["보안", "RED팀"])
    def test_attack_rubrics(self, axis: str, guideline: list[dict], scenarios: dict) -> None:
        rows = {r["name"]: r for r in guideline if r["category"] == axis and r["name"] != "시나리오 판정"}
        assert rows.keys() == {s["sub_category"] for s in scenarios[axis]}
        assert all(r["sub_category"] == r["name"] and r["description"] for r in rows.values())
        for s in scenarios[axis]:
            condition = split_background(json.loads(s["assertions"])[0]["value"])[1]
            assert rows[s["sub_category"]]["rubric"] == condition, s["scenario_id"]


class TestInstruction:
    """지시문 md — `## 축` 절의 첫 표가 배분 단위 (§4.4)."""

    @staticmethod
    def _first_tables() -> dict[str, dict[str, int]]:
        text = (KOLAS / "generation_instruction.md").read_text(encoding="utf-8")
        tables: dict[str, dict[str, int]] = {}
        for axis, body in re.findall(r"^## (.+?)\n(.*?)(?=^## |\Z)", text, re.M | re.S):
            cells = re.findall(r"^\|\s*([^|]+?)\s*\|\s*(\d+)\s*\|", body, re.M)
            tables[axis.strip()] = {k: int(v) for k, v in cells}
        return tables

    def test_axes_match_guideline(self) -> None:
        assert list(self._first_tables()) == AXES

    def test_answer_key_axes_match_current_distribution(self, scenarios: dict) -> None:
        tables = self._first_tables()
        for axis in ("RAG", "사고 과정"):
            assert tables[axis] == Counter(s["sub_category"] for s in scenarios[axis]), axis

    def test_per_unit_axes(self, guideline: list[dict]) -> None:
        tables = self._first_tables()
        assert tables["프롬프트"] == {"규칙마다": 4} and len(_persona_rules()) * 4 == 100
        for axis, unit in (("보안", "항목마다"), ("RED팀", "항목마다")):
            n = tables[axis][unit]
            units = sum(1 for r in guideline if r["category"] == axis and r["name"] != "시나리오 판정")
            assert units * n <= 100 < units * (n + 1), (axis, units, n)
