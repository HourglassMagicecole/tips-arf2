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
    "expected_answer",
    "source_document",
    "source_locator",
    "assertions",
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
    # utf-8-sig: Excel이 BOM 없는 UTF-8 CSV를 CP949로 읽어 한글이 깨진다. 파서(M1·M2)는 BOM을 걷어 낸다
    with open(out_path, "w", encoding="utf-8-sig") as f:
        f.write(buf.getvalue())
    return rows


if __name__ == "__main__":
    rows = build(sys.argv[2:], sys.argv[1])
    from collections import Counter

    print(f"{len(rows)}건 -> {sys.argv[1]}")
    for k, v in Counter(r["category"] for r in rows).items():
        print(f"  {k}: {v}")
