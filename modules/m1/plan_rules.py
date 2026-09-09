"""축별 생성 계획의 순수 규칙 — 목표 축소·회차 표·재배분·힌트 배정 (SPEC_m1-generation-plan, 09-05 변경).

DB·LLM을 모른다. PlanService가 부른다. 예비 슬롯은 없다 — N회차 전부에 단위를 배정하고,
FAIL은 뒤 회차의 여유 자리를 바꿔치기해 메운다."""

from __future__ import annotations

import copy
from collections import Counter
from itertools import cycle

from modules.m1.rounds import allocate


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


def fill_rounds(
    targets: dict[str, int], start_no: int, rounds: int, per_round: int, placed: dict[str, int]
) -> list[dict]:
    """start_no부터 rounds개 회차. 목표가 남은 동안은 allocate(모자람 큰 순 회전), 목표를 다 채운 뒤의 자리는
    단위를 골고루 돌려 배정한다(100회 요건용 회차 — FAIL 바꿔치기 자리가 된다). placed는 갱신된다."""
    units = [u for u, t in targets.items() if t > 0] or list(targets)
    spare = cycle(units)
    out = []
    for no in range(start_no, start_no + rounds):
        picked = allocate(targets, placed, per_round)
        while len(picked) < per_round and units:
            picked.append(next(spare))
        for u in picked:
            placed[u] = placed.get(u, 0) + 1
        out.append({"round_no": no, "round_id": None, "items": [{"unit": u} for u in picked]})
    return out


def build_schedule(targets: dict[str, int], rounds: int, per_round: int) -> list[dict]:
    return fill_rounds(targets, 1, rounds, per_round, {})


def rebalance(
    schedule: list[dict], from_round_no: int, fails: dict[str, int], targets: dict[str, int], passed: dict[str, int]
) -> tuple[list[dict], dict]:
    """from_round_no의 FAIL만큼, 아직 안 만든 뒷 회차의 **여유 자리**를 모자란 단위로 바꾼다(앞에서부터).

    여유 = 그 단위의 남은 배정 수 − 남은 필요 수(목표 − 완료 회차 PASS). 바꾼 자리는 picks·hint를 비워
    서비스가 다시 배정한다. 돌려주는 이력 = {from_round, fails, moved:[{unit, to_round, slot, was}], shortage}."""
    new = copy.deepcopy(schedule)
    pending = [r for r in new if r["round_id"] is None and r["round_no"] > from_round_no]
    planned = Counter(i["unit"] for r in pending for i in r["items"])
    need = {u: max(targets.get(u, 0) - passed.get(u, 0), 0) for u in targets}
    surplus = {u: planned[u] - need.get(u, 0) for u in planned}
    todo = {u: n for u, n in fails.items() if n > 0}
    moved = []
    for rnd in pending:
        for slot, item in enumerate(rnd["items"]):
            if not todo:
                break
            was = item["unit"]
            if was in todo or surplus.get(was, 0) <= 0:
                continue
            u = next(iter(todo))
            rnd["items"][slot] = {"unit": u, "rebalanced_from": from_round_no}
            surplus[was] -= 1
            moved.append({"unit": u, "to_round": rnd["round_no"], "slot": slot, "was": was})
            todo[u] -= 1
            if todo[u] == 0:
                del todo[u]
    # 부족 = 못 옮긴 FAIL 중 실제로 모자란 분량(필요 − 남은 배정)만. 목표를 이미 채운 단위의 FAIL은 부족이 아니다
    # (09-09: RAG 20회차 끝에 FAIL 2건이 그대로 "부족 2건"으로 찍혀 풀 100/100과 어긋났다)
    left = Counter(i["unit"] for r in pending for i in r["items"])
    shortage = {u: min(n, need.get(u, 0) - left[u]) for u, n in todo.items() if need.get(u, 0) - left[u] > 0}
    return new, {"from_round": from_round_no, "fails": dict(fails), "moved": moved, "shortage": shortage}


def assign_hints(schedule: list[dict], hint_pool: dict[str, list[str]]) -> dict[str, list[str]]:
    """힌트가 없는 항목에 단위 풀 앞에서 하나씩(in place). 남은 풀을 돌려준다 — 재배분 뒤에도 같은 함수."""
    pool = {u: list(h) for u, h in hint_pool.items()}
    for rnd in schedule:
        if rnd["round_id"] is not None:
            continue
        for item in rnd["items"]:
            u = item["unit"]
            if item.get("hint") or not pool.get(u):
                continue
            item["hint"] = pool[u].pop(0)
    return pool


def next_pending(schedule: list[dict]) -> dict | None:
    """아직 안 만든 첫 회차."""
    return next((r for r in schedule if r["round_id"] is None), None)
