"""KolasReplayServer 단위 테스트.

promptfoo는 항상 provider를 거쳐 출력을 얻는다. 저장된 응답을 돌려주는 서버를 두면
파이썬 파일 provider의 프로세스 기동 오버헤드(호출당 약 200ms)가 사라지고,
케이스별 시작·종료를 우리가 직접 재게 되어 시간 귀속에 추정이 필요 없어진다.
"""

from __future__ import annotations

import httpx
import pytest

from core.adapters.kolas_replay_server import KolasReplayServer

RESPONSES = {
    "S-1": "안전모를 착용해야 합니다.",
    "S-2": "보호장갑을 착용해야 합니다.",
}


@pytest.fixture
def server():
    replay = KolasReplayServer(RESPONSES)
    replay.start()
    yield replay
    replay.stop()


def _call(server: KolasReplayServer, scenario_id: str) -> httpx.Response:
    return httpx.post(f"{server.base_url}/replay", json={"scenario_id": scenario_id}, timeout=10.0)


class TestReplay:
    def test_returns_the_stored_answer(self, server: KolasReplayServer) -> None:
        response = _call(server, "S-1")

        assert response.status_code == 200
        assert response.json()["output"] == RESPONSES["S-1"]

    def test_unknown_scenario_returns_404(self, server: KolasReplayServer) -> None:
        """조용히 빈 문자열을 돌려주면 그 케이스가 통과로 채점될 수 있다."""
        response = _call(server, "S-없음")

        assert response.status_code == 404

    def test_unknown_scenario_records_no_window(self, server: KolasReplayServer) -> None:
        _call(server, "S-없음")

        assert server.case_windows == {}


class TestCaseWindows:
    def test_records_start_and_end_per_scenario(self, server: KolasReplayServer) -> None:
        _call(server, "S-1")

        windows = server.case_windows
        assert set(windows) == {"S-1"}
        start, end = windows["S-1"]
        assert end >= start

    def test_windows_are_wall_clock_seconds(self, server: KolasReplayServer) -> None:
        """LLM 구간·provider 경계를 같은 축에서 비교해야 귀속이 가능하다."""
        import time

        before = time.time()
        _call(server, "S-1")
        after = time.time()

        start, end = server.case_windows["S-1"]
        assert before <= start <= end <= after

    def test_records_each_scenario_separately(self, server: KolasReplayServer) -> None:
        _call(server, "S-1")
        _call(server, "S-2")

        windows = server.case_windows
        assert set(windows) == {"S-1", "S-2"}
        assert windows["S-1"][1] <= windows["S-2"][0]

    def test_reset_clears_windows(self, server: KolasReplayServer) -> None:
        _call(server, "S-1")

        server.reset()

        assert server.case_windows == {}


class TestLifecycle:
    def test_base_url_is_available_after_start(self) -> None:
        replay = KolasReplayServer(RESPONSES)
        try:
            url = replay.start()
            assert url.startswith("http://127.0.0.1:")
            assert replay.base_url == url
        finally:
            replay.stop()

    def test_stop_is_idempotent(self) -> None:
        replay = KolasReplayServer(RESPONSES)
        replay.start()
        replay.stop()
        replay.stop()

    def test_works_as_a_context_manager(self) -> None:
        with KolasReplayServer(RESPONSES) as replay:
            assert _call(replay, "S-1").json()["output"] == RESPONSES["S-1"]
