"""LLM/임베딩 API 호출 구간 계측.

KOLAS 성능지표(기술목표 2-1)는 "1건당 평균 테스트 완료 시간 300ms 미만,
LLM 호출시간 제외"를 요구한다. 이를 산출하려면 프레임워크가 쓴 시간에서
외부 API 호출에 쓴 시간을 빼야 한다.

    framework_ms = 전체 − llm_api_ms − provider_ms

여기서 `llm_api_ms`를 **단순 합산으로 구하면 안 된다.** 평가기는 호출을 병렬로
던지므로 개별 소요 시간의 합이 wall-clock을 훌쩍 넘어서고, 그대로 빼면 음수가 나온다.

    호출A  ├────────┤
    호출B      ├────────┤
    호출C            ├──────┤
    합집합 ├──────────────────┤   ← 빼야 하는 값

따라서 "API 호출이 하나라도 진행 중이던 구간의 합집합"을 계산한다.
측정은 `--max-concurrency 1` 직렬 실행으로 수행하므로 합집합과 합산이 사실상
일치하지만, 계산식은 합집합으로 고정해 동시 실행 환경에서도 값이 깨지지 않게 한다.

M1에서 같은 문제를 다뤘다(core/tasks/m1_tasks.py의 LLM 구간 차감 참조).
그쪽은 adapter가 단일 구간(dispatch ~ 마지막 done)을 이미 갖고 있어 합집합이
필요 없었으나, 여기는 호출 단위로 기록하므로 병합이 필요하다.
"""

from __future__ import annotations

import threading
from contextlib import contextmanager
from time import monotonic


class IntervalUnion:
    """API 호출 구간을 기록하고 합집합 길이를 계산한다.

    스레드 안전하다. 임베딩 호출이 별도 스레드풀에서 실행되고
    (core/adapters/ragas_adapter.py의 `_get_embed_executor` 참조),
    프록시도 요청마다 다른 스레드에서 기록할 수 있기 때문이다.

    시각 단위는 강제하지 않는다. 호출자가 `time.monotonic()` 같은 단조 시계를
    일관되게 쓰면 된다. 벽시계(`time.time`)는 시스템 시각 조정에 영향을 받으므로
    권장하지 않는다.
    """

    def __init__(self) -> None:
        self._intervals: list[tuple[float, float]] = []
        self._lock = threading.Lock()

    def record(self, start: float, end: float) -> None:
        """호출 구간 하나를 기록한다.

        Args:
            start: 호출 시작 시각.
            end: 호출 종료 시각.

        `end < start`인 경우 길이 0으로 보정한다. 단조 시계에서는 발생할 수
        없으나, 계측 실패가 측정 전체를 중단시키지 않도록 방어한다.
        """
        if end < start:
            end = start
        with self._lock:
            self._intervals.append((start, end))

    @contextmanager
    def measure(self):
        """호출 구간을 with 블록으로 기록한다.

        예외가 나도 구간은 기록된다 — 실패한 호출도 시간을 쓴 것이므로
        프레임워크 시간에서 빼야 한다.
        """
        start = monotonic()
        try:
            yield
        finally:
            self.record(start, monotonic())

    def union_seconds(self) -> float:
        """겹침을 병합한 총 구간 길이. **뺄셈에 쓰는 값이다.**

        맞닿은 구간(앞의 end == 뒤의 start)도 하나로 병합한다.
        그 사이에 프레임워크가 일한 시간이 없기 때문이다.
        """
        merged = self._merged()
        return sum(end - start for start, end in merged)

    def sum_seconds(self) -> float:
        """개별 구간 길이의 단순 합산. **뺄셈에 쓰지 않는다.**

        `union_seconds()`와의 차이가 곧 동시 실행 정도를 나타내므로,
        측정이 실제로 직렬로 수행됐는지 확인하는 참고값으로 쓴다.
        """
        with self._lock:
            return sum(end - start for start, end in self._intervals)

    def count(self) -> int:
        """기록된 호출 수."""
        with self._lock:
            return len(self._intervals)

    def intervals(self) -> list[tuple[float, float]]:
        """기록된 구간 목록 사본. 증적 로그 출력용."""
        with self._lock:
            return list(self._intervals)

    def merged_intervals(self) -> list[tuple[float, float]]:
        """겹침을 병합한 구간 목록. 합집합 계산 근거를 확인할 때 쓴다."""
        return self._merged()

    def reset(self) -> None:
        """기록을 비운다. 측정 1건을 시작할 때 호출한다."""
        with self._lock:
            self._intervals.clear()

    def _merged(self) -> list[tuple[float, float]]:
        """구간을 시작 시각 순으로 정렬한 뒤 겹치거나 맞닿은 것을 병합한다."""
        with self._lock:
            snapshot = sorted(self._intervals)

        merged: list[tuple[float, float]] = []
        for start, end in snapshot:
            if merged and start <= merged[-1][1]:
                prev_start, prev_end = merged[-1]
                merged[-1] = (prev_start, max(prev_end, end))
            else:
                merged.append((start, end))
        return merged
