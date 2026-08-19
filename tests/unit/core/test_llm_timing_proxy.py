"""LLMTimingProxy 단위 테스트.

실제 OpenAI를 부르지 않고, 로컬에 세운 가짜 업스트림으로 검증한다.
확인 대상:
    - 요청/응답이 변형 없이 통과하는가 (패스스루)
    - 호출 구간이 기록되는가
    - 실패한 호출도 구간에 포함되는가
"""

import json
import threading
import time

import httpx
import pytest
import uvicorn
from starlette.applications import Starlette
from starlette.responses import JSONResponse
from starlette.routing import Route

from core.adapters.llm_timing_proxy import LLMTimingProxy, _extract_model, _find_free_port

# ---------- 가짜 업스트림 ----------


class FakeUpstream:
    """호출을 기록하고 고정 응답을 돌려주는 최소 서버."""

    def __init__(self, delay: float = 0.0, status: int = 200) -> None:
        self.delay = delay
        self.status = status
        self.received: list[dict] = []
        self._server: uvicorn.Server | None = None
        self._thread: threading.Thread | None = None
        self.base_url = ""

    async def _handle(self, request):
        body = await request.body()
        self.received.append(
            {
                "path": request.url.path,
                "method": request.method,
                "auth": request.headers.get("authorization"),
                "body": body.decode() if body else "",
            }
        )
        if self.delay:
            time.sleep(self.delay)
        return JSONResponse({"ok": True, "echo": "hello"}, status_code=self.status)

    def start(self) -> str:
        port = _find_free_port()
        app = Starlette(routes=[Route("/{path:path}", self._handle, methods=["GET", "POST"])])
        config = uvicorn.Config(app, host="127.0.0.1", port=port, log_level="error", access_log=False)
        self._server = uvicorn.Server(config)
        self._thread = threading.Thread(target=self._server.run, daemon=True)
        self._thread.start()
        deadline = time.monotonic() + 10
        while not self._server.started and time.monotonic() < deadline:
            time.sleep(0.02)
        assert self._server.started, "가짜 업스트림 기동 실패"
        self.base_url = f"http://127.0.0.1:{port}"
        return self.base_url

    def stop(self) -> None:
        if self._server:
            self._server.should_exit = True
        if self._thread:
            self._thread.join(timeout=10)


@pytest.fixture
def upstream():
    up = FakeUpstream()
    up.start()
    yield up
    up.stop()


@pytest.fixture
def proxy(upstream):
    p = LLMTimingProxy(upstream_base_url=upstream.base_url)
    p.start()
    yield p
    p.stop()


# ---------- 패스스루 ----------


class TestPassthrough:
    def test_body_and_path_reach_upstream(self, proxy, upstream) -> None:
        """본문과 경로가 변형 없이 전달된다."""
        payload = {"model": "gpt-5-nano", "messages": [{"role": "user", "content": "hi"}]}
        httpx.post(f"{proxy.start()}/v1/chat/completions", json=payload, timeout=30)

        assert len(upstream.received) == 1
        assert upstream.received[0]["path"] == "/v1/chat/completions"
        assert json.loads(upstream.received[0]["body"]) == payload

    def test_auth_header_passes_through(self, proxy, upstream) -> None:
        """인증 헤더가 그대로 통과한다 — 통과하지 않으면 업스트림이 401을 낸다."""
        httpx.post(
            f"{proxy.start()}/v1/chat/completions",
            json={"model": "m"},
            headers={"Authorization": "Bearer sk-test-123"},
            timeout=30,
        )

        assert upstream.received[0]["auth"] == "Bearer sk-test-123"

    def test_response_body_returned_unchanged(self, proxy) -> None:
        res = httpx.post(f"{proxy.start()}/v1/chat/completions", json={"model": "m"}, timeout=30)

        assert res.status_code == 200
        assert res.json() == {"ok": True, "echo": "hello"}


# ---------- 계측 ----------


class TestTiming:
    def test_call_is_recorded(self, proxy) -> None:
        httpx.post(f"{proxy.start()}/v1/chat/completions", json={"model": "m"}, timeout=30)

        assert proxy.tracker.count() == 1
        assert proxy.llm_api_ms > 0

    def test_multiple_calls_accumulate(self, proxy) -> None:
        for _ in range(3):
            httpx.post(f"{proxy.start()}/v1/embeddings", json={"model": "e"}, timeout=30)

        assert proxy.tracker.count() == 3

    def test_measured_duration_reflects_upstream_delay(self, upstream) -> None:
        """업스트림이 느리면 그만큼 구간이 길게 잡힌다."""
        upstream.delay = 0.3
        p = LLMTimingProxy(upstream_base_url=upstream.base_url)
        try:
            httpx.post(f"{p.start()}/v1/chat/completions", json={"model": "m"}, timeout=30)
            assert p.llm_api_ms >= 250  # 0.3초 지연이 반영된다
        finally:
            p.stop()

    def test_reset_clears_measurements(self, proxy) -> None:
        httpx.post(f"{proxy.start()}/v1/chat/completions", json={"model": "m"}, timeout=30)
        proxy.reset()

        assert proxy.tracker.count() == 0
        assert proxy.llm_api_ms == 0


class TestFailureHandling:
    def test_upstream_down_still_records_interval(self) -> None:
        """업스트림이 죽어 있어도 대기 시간은 프레임워크 시간에서 빠져야 한다."""
        dead_port = _find_free_port()  # 아무도 듣지 않는 포트
        p = LLMTimingProxy(upstream_base_url=f"http://127.0.0.1:{dead_port}")
        try:
            res = httpx.post(f"{p.start()}/v1/chat/completions", json={"model": "m"}, timeout=30)
            assert res.status_code == 502
            assert p.tracker.count() == 1
        finally:
            p.stop()


# ---------- 수명 주기 ----------


class TestLifecycle:
    def test_context_manager(self, upstream) -> None:
        with LLMTimingProxy(upstream_base_url=upstream.base_url) as p:
            res = httpx.post(f"{p.start()}/v1/chat/completions", json={"model": "m"}, timeout=30)
            assert res.status_code == 200

    def test_start_is_idempotent(self, upstream) -> None:
        """start를 여러 번 불러도 같은 base_url을 돌려준다."""
        p = LLMTimingProxy(upstream_base_url=upstream.base_url)
        try:
            assert p.start() == p.start()
        finally:
            p.stop()


# ---------- 헬퍼 ----------


class TestExtractModel:
    def test_extracts_model_field(self) -> None:
        assert _extract_model(b'{"model": "gpt-5-nano"}') == "gpt-5-nano"

    @pytest.mark.parametrize(
        "body",
        [b"", b"not json", b"[1,2,3]", b'{"no_model": 1}', b'{"model": 123}'],
    )
    def test_returns_none_on_unparseable(self, body) -> None:
        assert _extract_model(body) is None


class TestWallIntervals:
    """provider가 남긴 시각(time.time())과 같은 축으로 구간을 돌려줘야 귀속이 가능하다."""

    def test_converts_monotonic_intervals_to_wall_clock(self) -> None:
        from core.adapters.llm_timing_proxy import LLMTimingProxy

        proxy = LLMTimingProxy()
        offset = proxy._wall_base - proxy._mono_base
        proxy.tracker.record(proxy._mono_base + 1.0, proxy._mono_base + 1.5)

        intervals = proxy.wall_intervals

        assert len(intervals) == 1
        start, end = intervals[0]
        assert start == pytest.approx(proxy._mono_base + 1.0 + offset)
        assert end == pytest.approx(proxy._mono_base + 1.5 + offset)

    def test_empty_when_nothing_recorded(self) -> None:
        from core.adapters.llm_timing_proxy import LLMTimingProxy

        assert LLMTimingProxy().wall_intervals == []


class TestDefaultUpstream:
    def test_default_upstream_includes_the_v1_prefix(self) -> None:
        """promptfoo는 {OPENAI_BASE_URL}/chat/completions로 보낸다.

        /v1이 없으면 프록시를 거친 요청이 https://api.openai.com/chat/completions로
        나가 404가 된다. 실측으로 확인된 결함이다.
        """
        from core.adapters.llm_timing_proxy import DEFAULT_UPSTREAM

        assert DEFAULT_UPSTREAM.endswith("/v1")
