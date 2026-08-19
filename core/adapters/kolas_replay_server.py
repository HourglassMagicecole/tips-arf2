"""KOLAS 채점용 응답 주입 서버.

promptfoo는 항상 provider를 거쳐 출력을 얻는다. "이미 있는 출력을 채점"하는 입력
경로가 없어서, 수집 단계에서 저장한 응답을 그대로 돌려주는 provider가 필요하다.

파이썬 파일 provider(file://...) 대신 로컬 HTTP 서버를 쓰는 이유가 둘이다.

    1. 프로세스 기동 오버헤드가 사라진다. 파일 provider는 호출당 약 200ms가 붙고
       500건이면 100초다.
    2. 케이스별 시작·종료를 우리가 직접 잰다. promptfoo 결과에는 케이스별
       타임스탬프가 없어서(latencyMs만 있다) 그대로면 시나리오별 LLM 시간을
       추정해야 하는데, 이 서버가 있으면 추정이 필요 없다.

        창_i        = [start_i, start_{i+1})
        provider_i  = end_i - start_i
        framework_i = 창_i - provider_i - llm_i

판단은 하지 않는다. 채점은 promptfoo assertion이 한다.
"""

from __future__ import annotations

import threading
import time

import structlog
import uvicorn
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.routing import Route

from core.adapters.llm_timing_proxy import _find_free_port

logger = structlog.get_logger(__name__)

REPLAY_PATH = "/replay"


class KolasReplayServer:
    """저장된 응답을 돌려주고 케이스별 구간을 기록하는 로컬 서버.

    Args:
        responses: scenario_id -> 수집된 응답 본문.
    """

    def __init__(self, responses: dict[str, str]) -> None:
        self._responses = dict(responses)
        self._windows: dict[str, tuple[float, float]] = {}
        self._lock = threading.Lock()
        self._server: uvicorn.Server | None = None
        self._thread: threading.Thread | None = None
        self._base_url: str | None = None

    # ---------- 수명 주기 ----------

    def start(self, port: int | None = None) -> str:
        """서버를 백그라운드 스레드에서 기동하고 base_url을 반환한다."""
        if self._base_url is not None:
            return self._base_url

        port = port or _find_free_port()
        app = Starlette(routes=[Route(REPLAY_PATH, self._handle, methods=["POST"])])
        config = uvicorn.Config(app, host="127.0.0.1", port=port, log_level="error", access_log=False)
        self._server = uvicorn.Server(config)
        self._thread = threading.Thread(target=self._server.run, daemon=True)
        self._thread.start()

        deadline = time.monotonic() + 10.0
        while not self._server.started and time.monotonic() < deadline:
            time.sleep(0.01)
        if not self._server.started:
            raise RuntimeError("KolasReplayServer 기동에 실패했습니다")

        self._base_url = f"http://127.0.0.1:{port}"
        logger.info("kolas_replay_server_started", base_url=self._base_url, cases=len(self._responses))
        return self._base_url

    def stop(self) -> None:
        """서버를 내린다. 여러 번 불러도 안전하다."""
        if self._server is not None:
            self._server.should_exit = True
        if self._thread is not None:
            self._thread.join(timeout=10.0)
        self._server = None
        self._thread = None
        self._base_url = None

    def __enter__(self) -> KolasReplayServer:
        self.start()
        return self

    def __exit__(self, *exc_info) -> None:
        self.stop()

    @property
    def base_url(self) -> str:
        if self._base_url is None:
            raise RuntimeError("서버가 기동되지 않았습니다. start()를 먼저 호출하세요")
        return self._base_url

    @property
    def replay_url(self) -> str:
        """promptfoo http provider에 넣을 URL."""
        return f"{self.base_url}{REPLAY_PATH}"

    # ---------- 기록 ----------

    @property
    def case_windows(self) -> dict[str, tuple[float, float]]:
        """scenario_id -> (시작, 종료) 벽시계 epoch 초."""
        with self._lock:
            return dict(self._windows)

    def reset(self) -> None:
        """기록을 비운다. 측정 1건을 시작할 때 호출한다."""
        with self._lock:
            self._windows.clear()

    def load(self, responses: dict[str, str]) -> None:
        """돌려줄 응답을 교체하고 기록을 비운다.

        서버 수명 주기는 호출자가 쥐고, 측정 1건마다 이 메서드로 내용만 갈아 끼운다.
        """
        with self._lock:
            self._responses = dict(responses)
            self._windows.clear()

    # ---------- 본체 ----------

    async def _handle(self, request: Request) -> JSONResponse:
        started = time.time()
        try:
            payload = await request.json()
        except Exception:
            payload = {}

        scenario_id = payload.get("scenario_id")
        output = self._responses.get(scenario_id) if scenario_id is not None else None
        if output is None:
            # 빈 문자열을 돌려주면 그 케이스가 통과로 채점될 수 있다
            return JSONResponse(
                {"error": f"저장된 응답이 없습니다: {scenario_id}"},
                status_code=404,
            )

        ended = time.time()
        with self._lock:
            self._windows[scenario_id] = (started, ended)
        return JSONResponse({"output": output, "scenario_id": scenario_id})
