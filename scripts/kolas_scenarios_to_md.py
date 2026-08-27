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
import sys
from collections import defaultdict
from pathlib import Path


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
        "| 평가 축 | 건수 |",
        "|---|---:|",
    ]
    out += [f"| {name} | {len(items)} |" for name, items in by_category.items()]
    out.append("")

    for name, items in by_category.items():
        out += ["---", "", f"## {name} ({len(items)}건)", ""]
        for row in items:
            out += [f"### {row['scenario_id']} — {row.get('sub_category') or '-'}", ""]
            out += [f"**질의**  \n{row['query']}", ""]

            # 질의 바로 다음에 채점 기준을 둔다. 검토할 때 "이 질문을 무엇으로 재는가"가
            # 먼저 보여야 하고, 출처는 그 판단을 뒷받침하는 정보다.
            out.append("**채점 기준**")
            out.append("")
            for a in json.loads(row["assertions"] or "[]"):
                value = a.get("value")
                out.append(f"- `{a['type']}`" + (f" — {value}" if value else ""))
            out.append("")

            for label, key in (
                ("출처 문서", "source_document"),
                ("문서 내 위치", "source_locator"),
                ("근거 문맥", "context"),
                ("기대 답변", "expected_answer"),
            ):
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
