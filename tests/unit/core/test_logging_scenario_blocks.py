"""콘솔의 시나리오 블록 구분 -- str()에만 빈 줄이 붙고 JSON은 그대로다."""

from __future__ import annotations

import json

from core.logging import _separate_scenario_blocks


def test_block_end_event_gets_a_trailing_newline_only_in_str() -> None:
    event = _separate_scenario_blocks(None, "info", {"event": "kolas_scenario_measured", "scenario_id": "S-1"})

    assert str(event).endswith("\n")
    assert json.dumps(event) == json.dumps({"event": "kolas_scenario_measured", "scenario_id": "S-1"})


def test_other_events_are_untouched() -> None:
    event = _separate_scenario_blocks(None, "info", {"event": "kolas_scenario_start"})

    assert type(event) is dict
    assert not str(event).endswith("\n")
