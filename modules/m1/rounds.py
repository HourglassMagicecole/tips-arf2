"""회차 생성의 순수 함수 — 배분·조문 고르기·프롬프트·응답 파싱·행 변환·기계 검사.

PLAN_m1-m2-link.md §6(배분), §8.1(기계 검사), §10(CSV 꼴), PLAN_m1-stage3.md.
DB·LLM·시계는 여기 없다. RoundService와 Celery 태스크가 이 함수들을 순서대로 부른다.
"""

from __future__ import annotations

from itertools import cycle

from core.exceptions import DataGenerationError
from modules.m1.profile import VERDICT_NAME, Axis, Section

AXIS_TARGET = 100
ROUND_SIZE = 10
PER_UNIT_SUFFIX = "마다"
_ERR = "ROUND_INVALID"


def _fail(message: str, **details: object) -> DataGenerationError:
    return DataGenerationError(message=message, error_code=_ERR, details=details)


# ── 단위·배분 ──────────────────────────────────────────────────────────────


def axis_units(axis_name: str, guideline_rows: list[dict]) -> list[str]:
    """그 축의 가이드라인 name 목록(시나리오 판정 제외). 프롬프트·보안·RED팀의 배분 단위."""
    return [r["name"] for r in guideline_rows if r["category"] == axis_name and r["name"] != VERDICT_NAME]


def unit_targets(axis: Axis, unit_names: list[str]) -> dict[str, int]:
    """지시문 표 → 단위별 목표. '규칙마다 N'·'항목마다 N'은 바닥값이고 나머지는 앞 단위부터 +1."""
    per_unit = [(k, n) for k, n in axis.units.items() if k.endswith(PER_UNIT_SUFFIX)]
    if not per_unit:
        return dict(axis.units)
    if not unit_names:
        raise _fail("'마다' 표인데 단위 목록이 없다", units=axis.units)
    n = per_unit[0][1]
    remainder = AXIS_TARGET - n * len(unit_names)
    if remainder < 0:
        raise _fail(f"{n}×{len(unit_names)}가 축 목표 {AXIS_TARGET}을 넘는다", per_unit=n, units=len(unit_names))
    return {u: n + (1 if i < remainder else 0) for i, u in enumerate(unit_names)}


def allocate(targets: dict[str, int], passed: dict[str, int], n: int = ROUND_SIZE) -> list[str]:
    """모자란 단위에 n건. 모자람 큰 순으로 한 건씩 돌려 준다(§6 '목표 − PASS')."""
    remaining = {u: t - passed.get(u, 0) for u, t in targets.items() if t - passed.get(u, 0) > 0}
    out: list[str] = []
    while len(out) < n and remaining:
        for u in sorted(remaining, key=lambda k: -remaining[k]):
            if len(out) >= n:
                break
            out.append(u)
            remaining[u] -= 1
            if remaining[u] == 0:
                del remaining[u]
    return out


# ponytail: 단위 이름의 낱말로 조문 개수를 정한다 — 지시문 표에 열을 붙일지 준비 회차 뒤 결정
def sections_per_item(unit: str) -> int:
    if "없는" in unit:
        return 0
    if "종합" in unit or "조합" in unit:
        return 2
    return 1


def pick_sections(
    docs: dict[str, list[Section]], used: set[tuple[str, str]], n: int, per_item: int
) -> list[list[tuple[str, Section]]]:
    """n묶음. 묶음마다 per_item개 조문을 서로 다른 문서에서, 안 쓴 것 먼저, 문서는 돌아가며."""
    if per_item > len(docs):
        raise _fail(f"조문 {per_item}개를 서로 다른 문서에서 고르기엔 문서가 {len(docs)}개뿐이다")
    # 안 쓴 것을 앞으로(안정 정렬이라 문서 안 순서는 유지)
    order = {d: sorted(secs, key=lambda s, d=d: (d, s.locator) in used) for d, secs in docs.items()}
    cursors = dict.fromkeys(order, 0)
    doc_cycle = cycle(list(order))
    picks: list[list[tuple[str, Section]]] = []
    for _ in range(n):
        bundle: list[tuple[str, Section]] = []
        seen_docs: set[str] = set()
        while len(bundle) < per_item:
            d = next(doc_cycle)
            if d in seen_docs or not order[d]:
                continue
            s = order[d][cursors[d] % len(order[d])]
            cursors[d] += 1
            bundle.append((d, s))
            seen_docs.add(d)
        picks.append(bundle)
    return picks
