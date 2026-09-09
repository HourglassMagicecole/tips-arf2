"""plan_rules — 계획 표·재배분 순수 규칙 (SPEC_m1-generation-plan, 09-05: 예비 없음·바꿔치기)."""

from collections import Counter

from modules.m1.plan_rules import assign_hints, build_schedule, fill_rounds, next_pending, rebalance, scale_targets


def test_scale_targets_keeps_ratio_and_sum():
    t = {"a": 50, "b": 30, "c": 20}
    assert scale_targets(t, 100) == t and scale_targets(t, 200) == t  # 예산이 넉넉하면 그대로
    s = scale_targets(t, 20)
    assert sum(s.values()) == 20 and s == {"a": 10, "b": 6, "c": 4}
    s = scale_targets(t, 7)  # 소수부 큰 순으로 +1
    assert sum(s.values()) == 7 and s["a"] >= s["b"] >= s["c"]


def test_build_schedule_fills_targets_then_spreads_evenly():
    sch = build_schedule({"a": 3, "b": 1}, rounds=3, per_round=3)  # 목표 4건, 자리 9개
    assert [r["round_no"] for r in sch] == [1, 2, 3] and all(r["round_id"] is None for r in sch)
    units = [i["unit"] for r in sch for i in r["items"]]
    assert len(units) == 9 and None not in units  # 예비 없음
    assert Counter(units[:4]) == {"a": 3, "b": 1}  # 앞 4자리가 목표
    assert Counter(units[4:]) == {"a": 3, "b": 2} or Counter(units[4:]) == {"a": 2, "b": 3}  # 나머지는 골고루


def test_fill_rounds_continues_numbering_and_placed():
    placed = {"a": 3, "b": 1}
    extra = fill_rounds({"a": 3, "b": 1}, start_no=4, rounds=2, per_round=2, placed=placed)
    assert [r["round_no"] for r in extra] == [4, 5]
    assert sum(placed.values()) == 8  # 4 + 새 4자리


def test_rebalance_swaps_surplus_slots_only():
    # 목표 a2 b2, 3회차×2 → R1 a,b / R2 a,b / R3 a,b(여유). R1 잠김: a는 PASS, b FAIL 1
    sch = build_schedule({"a": 2, "b": 2}, rounds=3, per_round=2)
    sch[0]["round_id"] = "r1"
    passed = {"a": 1}
    new, h = rebalance(sch, 1, {"b": 1}, {"a": 2, "b": 2}, passed)
    assert sch[1]["items"][0]["unit"] == "a"  # 원본 불변
    # R2의 a는 필요(2−1=1)와 배정(R2 a, R3 a = 2)에서 여유 1 → 앞 회차 R2의 a 자리가 b로 바뀐다
    assert [i["unit"] for i in new[1]["items"]] == ["b", "b"]
    assert new[1]["items"][0] == {"unit": "b", "rebalanced_from": 1}
    assert h["moved"] == [{"unit": "b", "to_round": 2, "slot": 0, "was": "a"}] and h["shortage"] == {}


def test_rebalance_never_takes_needed_slots_and_records_shortage():
    # 목표 a2 b2, 2회차×2 → R1 a,b / R2 a,b. R1: 둘 다 FAIL. R2의 a·b는 모두 필요분이라 못 바꾼다
    sch = build_schedule({"a": 2, "b": 2}, rounds=2, per_round=2)
    sch[0]["round_id"] = "r1"
    new, h = rebalance(sch, 1, {"a": 1, "b": 1}, {"a": 2, "b": 2}, {})
    assert [i["unit"] for i in new[1]["items"]] == ["a", "b"]
    assert h["moved"] == [] and h["shortage"] == {"a": 1, "b": 1}


def test_rebalance_skips_completed_rounds():
    sch = build_schedule({"a": 1, "b": 1}, rounds=2, per_round=2)
    sch[0]["round_id"] = "r1"
    sch[1]["round_id"] = "r2"
    new, h = rebalance(sch, 1, {"a": 1}, {"a": 1, "b": 1}, {"b": 1})
    assert h["moved"] == [] and h["shortage"] == {"a": 1}


def test_rebalance_no_shortage_when_target_already_met():
    # 목표 a1 b1, 2회차×2 → R1 a,b / R2 a,b(여유). R1 둘 다 PASS, R2에서 a FAIL 1 — 남은 회차 없음.
    # a의 목표(1)는 R1 PASS로 이미 찼으니 부족이 아니다 (09-09 RAG 계획 "부족 2건" 오표시)
    sch = build_schedule({"a": 1, "b": 1}, rounds=2, per_round=2)
    sch[0]["round_id"], sch[1]["round_id"] = "r1", "r2"
    _, h = rebalance(sch, 2, {"a": 1}, {"a": 1, "b": 1}, {"a": 1, "b": 2})
    assert h["fails"] == {"a": 1} and h["shortage"] == {}


def test_assign_hints_and_next_pending():
    sch = build_schedule({"a": 2}, rounds=1, per_round=2)
    rest = assign_hints(sch, {"a": ["h1", "h2", "h3"]})
    assert [i["hint"] for i in sch[0]["items"]] == ["h1", "h2"] and rest == {"a": ["h3"]}
    assert next_pending(sch)["round_no"] == 1
    sch[0]["round_id"] = "x"
    assert next_pending(sch) is None
