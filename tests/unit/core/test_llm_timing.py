"""IntervalUnion 단위 테스트.

KOLAS 처리 속도 지표는 `전체 − llm_api_ms − provider_ms`로 산출하므로,
`llm_api_ms`가 wall-clock을 넘어서면 뺄셈이 음수가 된다.
합집합 계산이 그 방어선이라 경계 조건을 촘촘히 고정한다.
"""

import threading

import pytest

from core.adapters.llm_timing import IntervalUnion


class TestUnionCalculation:
    """합집합 계산 — 뺄셈에 쓰이는 값."""

    def test_empty_is_zero(self) -> None:
        assert IntervalUnion().union_seconds() == 0.0

    def test_single_interval(self) -> None:
        t = IntervalUnion()
        t.record(10.0, 12.5)

        assert t.union_seconds() == pytest.approx(2.5)

    def test_disjoint_intervals_are_added(self) -> None:
        """겹치지 않으면 각각 더한다."""
        t = IntervalUnion()
        t.record(0.0, 1.0)
        t.record(5.0, 7.0)

        assert t.union_seconds() == pytest.approx(3.0)

    def test_overlapping_intervals_are_merged(self) -> None:
        """겹치면 병합한다 — 이것이 단순 합산과 갈리는 지점."""
        t = IntervalUnion()
        t.record(0.0, 3.0)
        t.record(2.0, 5.0)

        assert t.union_seconds() == pytest.approx(5.0)
        assert t.sum_seconds() == pytest.approx(6.0)

    def test_nested_interval_does_not_extend(self) -> None:
        """한 구간이 다른 구간에 완전히 포함되면 길이가 늘지 않는다."""
        t = IntervalUnion()
        t.record(0.0, 10.0)
        t.record(3.0, 4.0)

        assert t.union_seconds() == pytest.approx(10.0)

    def test_touching_intervals_are_merged(self) -> None:
        """맞닿은 구간도 병합한다 — 사이에 프레임워크가 일한 시간이 없다."""
        t = IntervalUnion()
        t.record(0.0, 2.0)
        t.record(2.0, 4.0)

        assert t.union_seconds() == pytest.approx(4.0)
        assert len(t.merged_intervals()) == 1

    def test_unordered_input_is_handled(self) -> None:
        """기록 순서가 시작 시각 순이 아니어도 결과가 같다."""
        t = IntervalUnion()
        t.record(5.0, 7.0)
        t.record(0.0, 1.0)
        t.record(6.0, 9.0)

        assert t.union_seconds() == pytest.approx(5.0)

    def test_union_never_exceeds_wall_clock(self) -> None:
        """동시 호출 10건이 겹쳐도 합집합은 벽시계를 넘지 않는다.

        이 성질이 깨지면 framework_ms가 음수가 된다.
        """
        t = IntervalUnion()
        for i in range(10):
            t.record(0.0 + i * 0.01, 1.0)

        wall_clock = 1.0
        assert t.union_seconds() <= wall_clock
        assert t.sum_seconds() > wall_clock  # 단순 합산은 넘어선다


class TestDefensiveBehavior:
    """계측 실패가 측정을 중단시키지 않아야 한다."""

    def test_reversed_interval_clamped_to_zero(self) -> None:
        """end < start는 길이 0으로 보정한다."""
        t = IntervalUnion()
        t.record(5.0, 3.0)

        assert t.union_seconds() == 0.0

    def test_zero_length_interval(self) -> None:
        t = IntervalUnion()
        t.record(1.0, 1.0)

        assert t.union_seconds() == 0.0
        assert t.count() == 1


class TestBookkeeping:
    """호출 수·구간 목록·초기화."""

    def test_count_and_intervals(self) -> None:
        t = IntervalUnion()
        t.record(0.0, 1.0)
        t.record(2.0, 3.0)

        assert t.count() == 2
        assert t.intervals() == [(0.0, 1.0), (2.0, 3.0)]

    def test_intervals_returns_copy(self) -> None:
        """반환된 목록을 변경해도 내부 상태가 바뀌지 않는다."""
        t = IntervalUnion()
        t.record(0.0, 1.0)

        t.intervals().append((99.0, 100.0))

        assert t.count() == 1

    def test_reset_clears(self) -> None:
        t = IntervalUnion()
        t.record(0.0, 1.0)
        t.reset()

        assert t.count() == 0
        assert t.union_seconds() == 0.0


class TestMeasureContextManager:
    """with 블록 기록."""

    def test_records_one_interval(self) -> None:
        t = IntervalUnion()
        with t.measure():
            pass

        assert t.count() == 1

    def test_records_even_on_exception(self) -> None:
        """실패한 호출도 시간을 썼으므로 기록한다."""
        t = IntervalUnion()
        with pytest.raises(RuntimeError), t.measure():
            raise RuntimeError("API 500")

        assert t.count() == 1


class TestThreadSafety:
    """임베딩 호출이 별도 스레드풀에서 실행되므로 동시 기록이 발생한다."""

    def test_concurrent_records_are_all_kept(self) -> None:
        t = IntervalUnion()
        threads = [threading.Thread(target=lambda i=i: t.record(float(i), float(i) + 0.5)) for i in range(50)]
        for th in threads:
            th.start()
        for th in threads:
            th.join()

        assert t.count() == 50
        assert t.union_seconds() == pytest.approx(25.0)
