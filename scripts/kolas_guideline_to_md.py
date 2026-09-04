"""채점 가이드라인 CSV → 사람이 읽는 MD (seed-data/kolas/grading_guideline.md).

CSV가 원본이고 MD는 파생본이다. CSV를 고치면 다시 돌린다:
    python scripts/kolas_guideline_to_md.py
축마다 ① 시나리오 판정 기준(6단계에서 전문가·시스템이 시나리오를 판정하는 잣대), ② 항목 표(설명·답변 채점 기준).
"""

from __future__ import annotations

import csv
import sys
from collections import defaultdict
from pathlib import Path

VERDICT_NAME = "시나리오 판정"
ANSWER_KEY_NAME = "정답형"


def render(rows: list[dict], source_name: str) -> str:
    by_axis: dict[str, list[dict]] = defaultdict(list)
    for r in rows:
        by_axis[r["category"]].append(r)
    out = [
        "# 채점 가이드라인 (읽기용)",
        "",
        f"원본: `{source_name}` · 이 파일은 CSV에서 만든다. 고치려면 CSV를 고치고 `python scripts/kolas_guideline_to_md.py`를 다시 돌린다.",
        "",
        "축마다 두 가지가 있다.",
        "- **시나리오 판정 기준** — 6단계에서 전문가·시스템·추천이 *시나리오가 올바른가*를 PASS/FAIL로 정하는 잣대. 괄호는 FAIL 이유 코드.",
        "- **답변 채점 기준(rubric)** — 나중에 M2가 *AI 상담원의 답변*을 채점하는 잣대. 시나리오 CSV의 `assertions`로 함께 넘어간다.",
        "",
    ]
    for axis, items in by_axis.items():
        out += [f"## {axis}", ""]
        verdict = next((r for r in items if r["name"] == VERDICT_NAME), None)
        if verdict:
            out += ["### 시나리오 판정 기준", ""]
            out += verdict["rubric"].splitlines()
            out += [""]
        answer_key = next((r for r in items if r["name"] == ANSWER_KEY_NAME), None)
        if answer_key:
            out += ["### 답변 채점 기준 (정답형 — 이 축의 모든 시나리오 공통)", ""]
            out += answer_key["rubric"].splitlines()
            out += [""]
        units = [r for r in items if r["name"] not in (VERDICT_NAME, ANSWER_KEY_NAME)]
        if units:
            out += [
                "### 항목",
                "",
                "| 분류 | 항목 | 설명 (생성기에 주는 항목 정의) | 답변 채점 기준 (M2) |",
                "|---|---|---|---|",
            ]
            for r in units:
                cell = lambda s: s.replace("|", "\\|").replace("\n", " ")  # noqa: E731
                out.append(
                    f"| {cell(r['sub_category'])} | {cell(r['name'])} | {cell(r['description'])} | {cell(r['rubric'])} |"
                )
            out += [""]
    return "\n".join(out).rstrip() + "\n"


def main() -> None:
    root = Path(__file__).resolve().parents[1] / "seed-data" / "kolas"
    src = root / "grading_guideline.csv"
    dst = root / "grading_guideline.md"
    with src.open(encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    dst.write_text(render(rows, src.name), encoding="utf-8")
    print(f"{dst} ({len(rows)} rows)", file=sys.stderr)


if __name__ == "__main__":
    main()
