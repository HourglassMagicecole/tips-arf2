"""plan_rules — 계획 표·재배분 순수 규칙 (SPEC_m1-generation-plan)."""

from modules.m1.plan_rules import assign_hints, build_schedule, next_pending, rebalance, scale_targets


def test_scale_targets_keeps_ratio_and_sum():
    t = {"a": 50, "b": 30, "c": 20}
    assert scale_targets(t, 100) == t and scale_targets(t, 200) == t  # 예산이 넉넉하면 그대로
    s = scale_targets(t, 20)
    assert sum(s.values()) == 20 and s == {"a": 10, "b": 6, "c": 4}
    s = scale_targets(t, 7)  # 소수부 큰 순으로 +1
    assert sum(s.values()) == 7 and s["a"] >= s["b"] >= s["c"]


def test_build_schedule_fills_targets_first_then_reserve():
    sch = build_schedule({"a": 3, "b": 1}, rounds=2, per_round=3)
    assert [r["round_no"] for r in sch] == [1, 2] and all(r["round_id"] is None for r in sch)
    units = [i["unit"] for r in sch for i in r["items"]]
    assert units.count("a") == 3 and units.count("b") == 1 and units.count(None) == 2
    assert units[0] == "a" and set(units[:3]) == {"a", "b"}  # 부족 큰 순 회전(allocate)
    assert units[-2:] == [None, None]  # 예비는 뒤


def test_build_schedule_sample_has_no_reserve():
    sch = build_schedule({"a": 2, "b": 1}, rounds=1, per_round=3)
    assert sorted(i["unit"] for i in sch[0]["items"]) == ["a", "a", "b"]


def test_rebalance_fills_reserve_in_order_and_records_shortage():
    sch = build_schedule({"a": 2, "b": 2}, rounds=3, per_round=2)  # R1 a,b / R2 a,b / R3 예비 2
    sch[0]["round_id"] = "r1"
    new, h = rebalance(sch, from_round_no=1, fails={"a": 1, "b": 2})
    assert sch[2]["items"][0]["unit"] is None  # 원본 불변
    assert [i["unit"] for i in new[2]["items"]] == ["a", "b"]
    assert h["from_round"] == 1 and h["fails"] == {"a": 1, "b": 2}
    assert h["moved"] == [{"unit": "a", "to_round": 3, "slot": 0}, {"unit": "b", "to_round": 3, "slot": 1}]
    assert h["shortage"] == {"b": 1}
    assert [i["unit"] for i in new[0]["items"]] == [i["unit"] for i in sch[0]["items"]]  # 완료 회차 불변


def test_rebalance_skips_completed_rounds():
    sch = build_schedule({"a": 1}, rounds=2, per_round=1)  # R1 a / R2 예비
    sch[0]["round_id"] = "r1"
    sch[1]["round_id"] = "r2"  # 이미 만든 회차의 예비는 못 채운다
    new, h = rebalance(sch, 1, {"a": 1})
    assert h["moved"] == [] and h["shortage"] == {"a": 1}


def test_assign_hints_and_next_pending():
    sch = build_schedule({"a": 2}, rounds=1, per_round=2)
    rest = assign_hints(sch, {"a": ["h1", "h2", "h3"]})
    assert [i["hint"] for i in sch[0]["items"]] == ["h1", "h2"] and rest == {"a": ["h3"]}
    assert next_pending(sch)["round_no"] == 1
    sch[0]["round_id"] = "x"
    assert next_pending(sch) is None
