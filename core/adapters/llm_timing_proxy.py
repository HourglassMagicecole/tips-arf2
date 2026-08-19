"""LLM API 호출 계측 프록시.

promptfoo는 별도 프로세스(CLI subprocess)로 실행되므로 내부에 계측 코드를 넣을 수
없다. 게다가 promptfoo의 결과 JSON은 per-test `latency`(provider 호출 지연)만 담고
**채점 LLM의 소요 시간은 기록하지 않는다.** 그대로 두면 채점 대기(건당 수 초)가
통째로 프레임워크 시간으로 계상되어 300ms 지표가 성립하지 않는다.

그래서 API 앞에 패스스루 프록시를 두고 `OPENAI_BASE_URL`을 이쪽으로 돌린다.

    promptfoo ──▶ llm-timing-proxy ──▶ OpenAI API
                        └─ 구간 기록 + kolas_llm_call 로그

프록시는 계측만 한다. 본문과 헤더를 변형하지 않고 그대로 전달하며, 인증 헤더도
통과시킨다. 스트리밍(SSE) 응답은 **완전히 소비된 시점**을 종료로 기록한다.

증적 요구사항(KOLAS "서버로그 기준 소요시간 측정")에 따라 호출마다
`kolas_llm_call` 이벤트를 남긴다. 심사관은 이 이벤트들의 구간 합집합이
시나리오 로그의 `llm_api_ms`와 일치하는지 검산할 수 있다.
"""

from __future__ import annotations

import json
import socket
import threading
from datetime import datetime, timezone
from time import monotonic

import httpx
import structlog
import uvicorn
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import Response
from starlette.routing import Route

from core.adapters.llm_timing import IntervalUnion

logger = structlog.get_logger(__name__)

# promptfoo는 {OPENAI_BASE_URL}/chat/completions로 보낸다. /v1이 빠지면
# 프록시를 거친 요청이 https://api.openai.com/chat/completions로 나가 404가 된다
DEFAULT_UPSTREAM = "https://api.openai.com/v1"

# 프록시가 다시 계산하거나 전달하면 안 되는 헤더.
# content-length: 본문 길이가 달라질 수 있어 httpx/starlette가 다시 계산한다.
# host: 업스트림 호스트로 교체되어야 한다.
# transfer-encoding, connection: hop-by-hop 헤더.
_SKIP_REQUEST_HEADERS = {"host", "content-length", "connection", "transfer-encoding"}
_SKIP_RESPONSE_HEADERS = {"content-length", "content-encoding", "connection", "transfer-encoding"}


def _find_free_port() -> int:
    """비어 있는 로컬 포트를 하나 고른다."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def _iso(ts: float, wall_base: float, mono_base: float) -> str:
    """monotonic 시각을 ISO8601 벽시계 문자열로 환산한다 (로그 표기용).

    구간 계산은 monotonic으로 하고, 로그에는 사람이 읽을 수 있는 시각을 남긴다.
    """
    return datetime.fromtimestamp(wall_base + (ts - mono_base), tz=timezone.utc).isoformat()


class LLMTimingProxy:
    """OpenAI 호환 API 앞에 두는 계측용 리버스 프록시.

    사용:
        proxy = LLMTimingProxy()
        base_url = proxy.start()          # http://127.0.0.1:PORT
        # subprocess에 OPENAI_BASE_URL=base_url 로 전달한다. /v1을 붙이지 말 것 --
        # DEFAULT_UPSTREAM이 이미 /v1로 끝나고 이 서버는 받은 경로를 그대로 이어붙이므로
        # 붙이면 api.openai.com/v1/v1/chat/completions가 되어 전부 404가 된다.
        ...
        proxy.stop()
        llm_api_ms = proxy.tracker.union_seconds() * 1000
    """

    def __init__(
        self,
        upstream_base_url: str = DEFAULT_UPSTREAM,
        tracker: IntervalUnion | None = None,
        *,
        timeout: float = 600.0,
    ) -> None:
        self.upstream_base_url = upstream_base_url.rstrip("/")
        self.tracker = tracker if tracker is not None else IntervalUnion()
        self._timeout = timeout

        # 호출 로그에 붙일 구분 라벨. 측정 단계에 따라 호출자가 바꾼다.
        #   응답 수집 단계 → "provider" / 채점 단계 → "grader"
        # 프록시는 두 호출을 구별할 수 없다(둘 다 같은 API로 나간다).
        self.call_kind: str | None = None
        # 시나리오 단위 로그 상관관계용. 호출자가 시나리오마다 갱신한다.
        self.scenario_id: str | None = None
        self.measurement_id: str | None = None

        self._server: uvicorn.Server | None = None
        self._thread: threading.Thread | None = None
        self._base_url: str | None = None
        # monotonic ↔ 벽시계 대응점 (로그 표기용)
        self._mono_base = monotonic()
        self._wall_base = datetime.now(tz=timezone.utc).timestamp()

    # ---------- 수명 주기 ----------

    def start(self, port: int | None = None) -> str:
        """프록시를 백그라운드 스레드에서 기동하고 base_url을 반환한다."""
        if self._base_url is not None:
            return self._base_url

        chosen = port if port is not None else _find_free_port()
        config = uvicorn.Config(
            self._build_app(),
            host="127.0.0.1",
            port=chosen,
            log_level="warning",  # 프록시 자체 접근 로그는 증적에 불필요
            access_log=False,
        )
        self._server = uvicorn.Server(config)
        self._thread = threading.Thread(target=self._server.run, daemon=True, name="llm-timing-proxy")
        self._thread.start()

        # 기동 대기 — started 플래그가 설 때까지
        deadline = monotonic() + 10.0
        while not self._server.started and monotonic() < deadline:
            threading.Event().wait(0.02)
        if not self._server.started:
            raise RuntimeError("계측 프록시 기동 실패 (10초 초과)")

        self._base_url = f"http://127.0.0.1:{chosen}"
        logger.info("llm_timing_proxy_started", base_url=self._base_url, upstream=self.upstream_base_url)
        return self._base_url

    def stop(self) -> None:
        """프록시를 종료한다."""
        if self._server is not None:
            self._server.should_exit = True
        if self._thread is not None:
            self._thread.join(timeout=10.0)
        self._server = None
        self._thread = None
        self._base_url = None
        logger.info("llm_timing_proxy_stopped")

    def __enter__(self) -> LLMTimingProxy:
        self.start()
        return self

    def __exit__(self, *exc_info) -> None:
        self.stop()

    # ---------- 집계 ----------

    @property
    def llm_api_ms(self) -> float:
        """호출 구간 합집합 (ms). framework_ms 계산에서 빼는 값."""
        return self.tracker.union_seconds() * 1000

    @property
    def wall_intervals(self) -> list[tuple[float, float]]:
        """기록된 구간을 벽시계 epoch 초로 환산해 돌려준다.

        구간 계산 자체는 monotonic으로 하지만, 시나리오별 귀속은 replay provider가
        남긴 time.time() 값과 같은 축이어야 가능하다.
        """
        offset = self._wall_base - self._mono_base
        return [(start + offset, end + offset) for start, end in self.tracker.intervals()]

    def reset(self) -> None:
        """기록을 비운다. 측정 1건을 시작할 때 호출한다."""
        self.tracker.reset()

    # ---------- 프록시 본체 ----------

    def _build_app(self) -> Starlette:
        return Starlette(
            routes=[
                Route("/{path:path}", self._handle, methods=["GET", "POST", "PUT", "PATCH", "DELETE"]),
            ]
        )

    async def _handle(self, request: Request) -> Response:
        """요청을 업스트림으로 그대로 넘기고 구간을 기록한다."""
        body = await request.body()
        url = f"{self.upstream_base_url}/{request.path_params['path']}"
        if request.url.query:
            url = f"{url}?{request.url.query}"

        headers = {k: v for k, v in request.headers.items() if k.lower() not in _SKIP_REQUEST_HEADERS}

        start = monotonic()
        try:
            async with httpx.AsyncClient(timeout=self._timeout) as client:
                upstream = await client.request(request.method, url, content=body, headers=headers)
                content = upstream.content  # 스트리밍이어도 여기서 완전히 소비된다
            end = monotonic()
            self._record(start, end, request, body, upstream.status_code)

            out_headers = {k: v for k, v in upstream.headers.items() if k.lower() not in _SKIP_RESPONSE_HEADERS}
            return Response(
                content=content,
                status_code=upstream.status_code,
                headers=out_headers,
                media_type=upstream.headers.get("content-type"),
            )
        except Exception as e:
            # 실패한 호출도 시간을 썼으므로 구간에 포함한다.
            end = monotonic()
            self._record(start, end, request, body, status_code=None, error=str(e))
            return Response(
                content=json.dumps({"error": {"message": f"llm-timing-proxy 업스트림 실패: {e}"}}),
                status_code=502,
                media_type="application/json",
            )

    def _record(
        self,
        start: float,
        end: float,
        request: Request,
        body: bytes,
        status_code: int | None,
        error: str | None = None,
    ) -> None:
        """구간을 기록하고 증적 로그를 남긴다."""
        self.tracker.record(start, end)
        logger.info(
            "kolas_llm_call",
            measurement_id=self.measurement_id,
            scenario_id=self.scenario_id,
            kind=self.call_kind,
            path=f"/{request.path_params['path']}",
            model=_extract_model(body),
            status_code=status_code,
            error=error,
            started_at=_iso(start, self._wall_base, self._mono_base),
            ended_at=_iso(end, self._wall_base, self._mono_base),
            duration_ms=round((end - start) * 1000, 3),
        )


def _extract_model(body: bytes) -> str | None:
    """요청 본문에서 model 필드를 뽑는다. 실패하면 None."""
    if not body:
        return None
    try:
        parsed = json.loads(body)
    except (ValueError, UnicodeDecodeError):
        return None
    if isinstance(parsed, dict):
        model = parsed.get("model")
        if isinstance(model, str):
            return model
    return None
