"""축별 생성 계획의 순수 규칙 — 목표 축소·회차 표·재배분·힌트 배정 (SPEC_m1-generation-plan).

DB·LLM을 모른다. PlanService가 부른다."""

from __future__ import annotations

import copy

from modules.m1.rounds import allocate

RESERVE = None  # 예비 슬롯: {"unit": None}


def scale_targets(targets: dict[str, int], budget: int) -> dict[str, int]:
    """예산이 목표 합보다 작으면 비율대로 줄인다(샘플 계획). 바닥값 배분 뒤 소수부 큰 순으로 +1."""
    total = sum(targets.values())
    if budget >= total or total == 0:
        return dict(targets)
    raw = {u: t * budget / total for u, t in targets.items()}
    out = {u: int(v) for u, v in raw.items()}
    for u in sorted(raw, key=lambda u: raw[u] - out[u], reverse=True)[: budget - sum(out.values())]:
        out[u] += 1
    return out


def build_schedule(targets: dict[str, int], rounds: int, per_round: int) -> list[dict]:
    """목표를 앞 회차부터 채운다(회차마다 allocate: 부족 큰 순 회전). 남는 자리는 예비."""
    placed: dict[str, int] = {}
    schedule = []
    for no in range(1, rounds + 1):
        picked = allocate(targets, placed, per_round)
        for u in picked:
            placed[u] = placed.get(u, 0) + 1
        items = [{"unit": u} for u in picked] + [{"unit": RESERVE} for _ in range(per_round - len(picked))]
        schedule.append({"round_no": no, "round_id": None, "items": items})
    return schedule


def rebalance(schedule: list[dict], from_round_no: int, fails: dict[str, int]) -> tuple[list[dict], dict]:
    """from_round_no의 FAIL 수만큼, 아직 안 만든 뒷 회차의 예비 슬롯을 앞에서부터 그 단위로 채운다.

    돌려주는 이력 = {from_round, fails, moved:[{unit,to_round,slot}], shortage:{unit:n}}. 원본은 안 바꾼다."""
    new = copy.deepcopy(schedule)
    need = {u: n for u, n in fails.items() if n > 0}
    moved = []
    for rnd in new:
        if rnd["round_id"] is not None or rnd["round_no"] <= from_round_no:
            continue
        for slot, item in enumerate(rnd["items"]):
            if item["unit"] is not RESERVE or not need:
                continue
            u = next(iter(need))
            item["unit"] = u
            item["rebalanced_from"] = from_round_no
            moved.append({"unit": u, "to_round": rnd["round_no"], "slot": slot})
            need[u] -= 1
            if need[u] == 0:
                del need[u]
    return new, {"from_round": from_round_no, "fails": dict(fails), "moved": moved, "shortage": need}


def assign_hints(schedule: list[dict], hint_pool: dict[str, list[str]]) -> dict[str, list[str]]:
    """힌트가 없는 항목에 단위 풀 앞에서 하나씩(in place). 남은 풀을 돌려준다 — 재배분 뒤에도 같은 함수."""
    pool = {u: list(h) for u, h in hint_pool.items()}
    for rnd in schedule:
        if rnd["round_id"] is not None:
            continue
        for item in rnd["items"]:
            u = item["unit"]
            if u is RESERVE or item.get("hint") or not pool.get(u):
                continue
            item["hint"] = pool[u].pop(0)
    return pool


def next_pending(schedule: list[dict]) -> dict | None:
    """아직 안 만든 첫 회차."""
    return next((r for r in schedule if r["round_id"] is None), None)
