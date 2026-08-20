"""모아둔 축별 시나리오를 CSV 한 장으로 합친다."""

import csv
import importlib
import io
import sys

FIELDS = [
    "scenario_id",
    "category",
    "sub_category",
    "query",
    "context",
    "system_prompt",
    "expected_answer",
    "source_document",
    "source_locator",
    "assertions",
    "security_mode",
]


def build(modules, out_path):
    if not modules:
        # 인자를 빠뜨리면 빈 CSV로 덮어써서 원본이 날아간다. 실제로 한 번 겪었다
        raise SystemExit("모듈을 하나 이상 지정해야 한다 (예: pr_part1 rag_part1 ...)")
    rows = []
    for name in modules:
        rows.extend(importlib.import_module(name).ROWS)
    ids = [r["scenario_id"] for r in rows]
    dup = {i for i in ids if ids.count(i) > 1}
    if dup:
        raise SystemExit(f"중복 scenario_id: {sorted(dup)[:10]}")
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=FIELDS, lineterminator="\n")
    w.writeheader()
    w.writerows(rows)
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(buf.getvalue())
    return rows


if __name__ == "__main__":
    rows = build(sys.argv[2:], sys.argv[1])
    from collections import Counter

    print(f"{len(rows)}건 -> {sys.argv[1]}")
    for k, v in Counter(r["category"] for r in rows).items():
        print(f"  {k}: {v}")
