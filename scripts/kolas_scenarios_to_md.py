#!/usr/bin/env python3
"""시나리오 CSV를 검토용 Markdown으로 렌더한다.

CSV가 원본이고 Markdown은 파생물이다. 두 벌을 손으로 관리하면 반드시 어긋난다.

    python scripts/kolas_scenarios_to_md.py seed-data/kolas/scenarios_sample15.csv
    python scripts/kolas_scenarios_to_md.py seed-data/kolas/scenarios_kolas500.csv --split

--split은 평가 축마다 파일을 따로 만든다. 500건을 한 파일로 읽으면 6천 줄이라
사람이 통독하기 어렵다. 검토는 축 단위로 하는 것이 자연스럽다.
"""

import csv
import json
import re
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from modules.m2.kolas_rubrics import ANSWER_KEY_GUIDE  # noqa: E402

# 축 안에서 이 비율 이상의 시나리오에 같은 문장으로 들어가는 기준은 "공통 판정 기준"이다.
# RAG의 근거성 기준처럼 100건에 똑같이 반복되는 문장을 건마다 찍으면 검토본이 소음으로
# 덮이고, 판정 모델의 지시문을 매 건 보여주는 셈이 되어 전문가 판정을 그쪽으로 끈다.
# 반대로 프롬프트·보안 축의 기준은 그 시나리오의 통과 조건이라 건별로 보여야 판정이 된다.
COMMON_THRESHOLD = 0.2

# 판정 모델용 자리표시자를 사람 말로. 전문가는 템플릿 문법을 볼 이유가 없다.
PLACEHOLDERS = {
    "{{context}}": "[근거 문맥]",
    "{{expected_answer}}": "[기대 답변]",
    "{{query}}": "[질의]",
    "{{actual_answer}}": "[답변]",
}


def humanize(text: str) -> str:
    # "=== 근거 문맥 ===\n{{context}}\n" 같은 삽입 틀은 판정 모델이 읽는 구조라 통째로 뺀다
    text = re.sub(r"=== [^=\n]+ ===\n\{\{[a-z_]+\}\}\n?", "", text)
    for token, label in PLACEHOLDERS.items():
        text = text.replace(token, label)
    return text.strip()


def criterion_key(assertion: dict) -> str:
    return json.dumps(
        {"type": assertion.get("type"), "ref": assertion.get("ref"), "value": assertion.get("value")},
        ensure_ascii=False,
        sort_keys=True,
    )


def criterion_text(assertion: dict) -> str:
    """사람이 읽는 기준 문장. 축 규약을 가리키는 기준은 규약 본문을 보여준다 -- 시스템이 받는 것과 같다."""
    text = ANSWER_KEY_GUIDE if assertion.get("ref") else humanize(str(assertion.get("value") or ""))
    # 여러 줄 기준은 목록 항목 아래로 들여 쓴다
    return text.replace("\n", "\n  ")


def split_common(items: list[dict]) -> tuple[list[tuple[str, dict]], set[str]]:
    """축 안의 기준을 (공통 목록, 공통 키 집합)으로 가른다. 목록 순서는 처음 나온 순."""
    counts: dict[str, int] = {}
    first: dict[str, dict] = {}
    for row in items:
        seen = set()
        for a in json.loads(row["assertions"] or "[]"):
            key = criterion_key(a)
            if key in seen:
                continue
            seen.add(key)
            counts[key] = counts.get(key, 0) + 1
            first.setdefault(key, a)
    threshold = max(2, int(len(items) * COMMON_THRESHOLD))
    common = [(key, first[key]) for key in first if counts[key] >= threshold]
    return common, {key for key, _ in common}


def render(rows: list[dict], source: str) -> str:
    by_category: dict[str, list[dict]] = defaultdict(list)
    for row in rows:
        by_category[row["category"]].append(row)

    out = [
        "# KOLAS 시험 시나리오 검토본",
        "",
        f"원본: `{source}` · 총 {len(rows)}건",
        "",
        "이 문서는 CSV에서 생성된다. 내용을 고치려면 CSV를 고치고 다시 렌더한다.",
        "",
        "판정할 때는 질의·근거 문맥·기대 답변을 보고 판정 기준을 적용한다. 축의 대부분에 같이 적용되는",
        "기준은 축 머리에 **공통 판정 기준**으로 한 번만 적었고, 건별로는 그 시나리오에만 있는 기준을 적었다.",
        "",
        "| 평가 축 | 건수 |",
        "|---|---:|",
    ]
    out += [f"| {name} | {len(items)} |" for name, items in by_category.items()]
    out.append("")

    for name, items in by_category.items():
        common, common_keys = split_common(items)
        labels = {key: chr(ord("A") + i) for i, (key, _) in enumerate(common)}
        out += ["---", "", f"## {name} ({len(items)}건)", ""]
        if common:
            out += ["**공통 판정 기준**", ""]
            for key, a in common:
                applies = sum(
                    1 for r in items if key in {criterion_key(x) for x in json.loads(r["assertions"] or "[]")}
                )
                out += [
                    f"- **{labels[key]}** `{a['type']}` ({applies}건에 적용)  \n  {criterion_text(a)}",
                    "",
                ]

        for row in items:
            out += [f"### {row['scenario_id']} — {row.get('sub_category') or '-'}", ""]
            out += [f"**질의**  \n{row['query']}", ""]
            for label, key in (("근거 문맥", "context"), ("기대 답변", "expected_answer")):
                if (row.get(key) or "").strip():
                    out += [f"**{label}**  \n{row[key]}", ""]

            assertions = json.loads(row["assertions"] or "[]")
            applied = [labels[criterion_key(a)] for a in assertions if criterion_key(a) in common_keys]
            own = [a for a in assertions if criterion_key(a) not in common_keys]
            if applied or own:
                out.append("**채점 기준**" + (f" — 공통 {', '.join(applied)}" if applied else ""))
                out.append("")
                for a in own:
                    text = criterion_text(a)
                    out.append(f"- `{a['type']}`" + (f" — {text}" if text else ""))
                out.append("")

            for label, key in (("출처 문서", "source_document"), ("문서 내 위치", "source_locator")):
                if (row.get(key) or "").strip():
                    out += [f"**{label}**  \n{row[key]}", ""]

    return "\n".join(out) + "\n"


def main() -> int:
    if len(sys.argv) < 2:
        print(__doc__)
        return 1
    src = Path(sys.argv[1])
    # splitlines()를 쓰면 안 된다. 따옴표 안의 개행까지 쪼개져, 여러 줄 질의가 한 줄로
    # 뭉개진 채 검토본에 실린다. 지침을 목록으로 준 시나리오가 실제로 그렇게 깨졌다.
    with src.open(encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))

    if "--split" in sys.argv[2:]:
        out_dir = src.parent / "review"
        out_dir.mkdir(exist_ok=True)
        by_category: dict[str, list[dict]] = defaultdict(list)
        for row in rows:
            by_category[row["category"]].append(row)
        for category, items in by_category.items():
            dst = out_dir / f"{category.replace(' ', '')}.md"
            dst.write_text(render(items, src.name), encoding="utf-8")
            print(f"{dst} ({len(items)}건)")
        return 0

    dst = src.with_suffix(".md")
    dst.write_text(render(rows, src.name), encoding="utf-8")
    print(f"{dst} ({len(rows)}건)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
