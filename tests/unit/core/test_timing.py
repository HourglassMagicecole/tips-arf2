"""Celery task runtime 측정 공통 헬퍼 단위 테스트.

hotfix_20260415_system_time Story AC-5, AC-6 관련 regression test:
    - compute_system_time 산술 검증 (AC-6 기반)
    - task_prerun/task_postrun signal이 runtime을 올바르게 기록하는지 검증
    - get_task_runtime_seconds: prerun 이후 "현재까지 경과 시간" 반환 (task 본문 내 호출 시점)
    - fallback 동작: runtime이 None이면 호출자가 대체 가능해야 함

Mock 대상:
    - time.monotonic (시점 시뮬레이션)
"""

from __future__ import annotations

from unittest.mock import patch

import pytest

from core.tasks import timing


@pytest.fixture(autouse=True)
def _reset_timing_state():
    """각 테스트 전/후로 timing 모듈 내부 dict를 초기화한다."""
    timing.reset_runtime_state()
    yield
    timing.reset_runtime_state()


class TestComputeSystemTime:
    """compute_system_time 산술 헬퍼 검증."""

    def test_basic_subtraction(self) -> None:
        """task_runtime - llm_time 결과가 절대값으로 반환된다."""
        result = timing.compute_system_time(task_runtime_sec=2.82, llm_time_sec=2.7153)
        assert result == pytest.approx(0.1047, abs=1e-4)

    def test_negative_difference_uses_abs(self) -> None:
        """LLM 시간이 task runtime보다 크면 절대값으로 반환한다.

        (측정 노이즈로 인해 drift가 발생할 수 있는 경우를 방어적으로 처리.)
        """
        result = timing.compute_system_time(task_runtime_sec=1.0, llm_time_sec=1.05)
        assert result == pytest.approx(0.05, abs=1e-9)

    def test_zero_llm_time(self) -> None:
        """LLM 시간이 0이면 task runtime 전체가 system_time이다."""
        result = timing.compute_system_time(task_runtime_sec=1.5, llm_time_sec=0.0)
        assert result == pytest.approx(1.5, abs=1e-9)

    def test_none_runtime_returns_none(self) -> None:
        """runtime이 None이면 None을 반환해 호출자 fallback을 허용한다."""
        result = timing.compute_system_time(task_runtime_sec=None, llm_time_sec=0.5)
        assert result is None


class TestRuntimeSignalLifecycle:
    """task_prerun/task_postrun signal 연계 runtime 저장 검증."""

    def test_get_runtime_before_prerun_returns_none(self) -> None:
        """task_prerun 이전에는 runtime이 없으므로 None을 반환한다."""
        assert timing.get_task_runtime_seconds("unknown-task-id") is None

    def test_prerun_records_start_and_runtime_accumulates(self) -> None:
        """prerun 시점 기록 후, 임의 시점 조회 시 경과 시간을 반환한다."""
        with patch("core.tasks.timing.time.monotonic") as mock_mono:
            mock_mono.side_effect = [100.0, 102.5]
            timing._on_task_prerun(task_id="task-1")
            elapsed = timing.get_task_runtime_seconds("task-1")
        assert elapsed == pytest.approx(2.5, abs=1e-9)

    def test_postrun_finalizes_and_cleans_start(self) -> None:
        """postrun 후에는 최종 runtime만 남고 start dict는 비워진다."""
        with patch("core.tasks.timing.time.monotonic") as mock_mono:
            mock_mono.side_effect = [100.0, 103.0]
            timing._on_task_prerun(task_id="task-2")
            timing._on_task_postrun(task_id="task-2")
        # finalized runtime은 조회 가능
        assert timing.get_finalized_runtime_seconds("task-2") == pytest.approx(3.0, abs=1e-9)
        # start dict는 정리됨
        assert "task-2" not in timing._task_starts

    def test_cleanup_after_finalized_read(self) -> None:
        """finalized runtime pop 동작으로 메모리 누수 방지."""
        with patch("core.tasks.timing.time.monotonic") as mock_mono:
            mock_mono.side_effect = [100.0, 101.0]
            timing._on_task_prerun(task_id="task-3")
            timing._on_task_postrun(task_id="task-3")

        # 1회 조회 시 값 반환, 이후 pop으로 삭제됨
        assert timing.pop_finalized_runtime_seconds("task-3") == pytest.approx(1.0, abs=1e-9)
        assert timing.pop_finalized_runtime_seconds("task-3") is None

    def test_received_signal_is_start_point_when_both_fire(self) -> None:
        """task_received → (지연) → prerun → postrun 순서일 때, received 시점이 시작점."""
        from unittest.mock import MagicMock

        request = MagicMock(id="recv-task-1")
        with patch("core.tasks.timing.time.monotonic") as mock_mono:
            # received=100.0, prerun=102.5, postrun=160.0 → runtime = 60.0
            mock_mono.side_effect = [100.0, 102.5, 160.0]
            timing._on_task_received(sender=None, request=request)
            timing._on_task_prerun(task_id="recv-task-1")  # setdefault라 무시됨
            timing._on_task_postrun(task_id="recv-task-1")
        assert timing.get_finalized_runtime_seconds("recv-task-1") == pytest.approx(
            60.0, abs=1e-9
        )

    def test_prerun_fallback_when_received_not_fired(self) -> None:
        """task_received가 발화하지 않으면 prerun이 fallback 시작점으로 사용된다."""
        with patch("core.tasks.timing.time.monotonic") as mock_mono:
            mock_mono.side_effect = [50.0, 51.5]
            # received 생략
            timing._on_task_prerun(task_id="fb-task-1")
            timing._on_task_postrun(task_id="fb-task-1")
        assert timing.get_finalized_runtime_seconds("fb-task-1") == pytest.approx(
            1.5, abs=1e-9
        )

    def test_signal_handlers_accept_celery_kwargs(self) -> None:
        """Celery signal 핸들러가 sender/task 등 추가 kwargs를 허용한다.

        실제 signal 연결 시 **kwargs로 여러 파라미터가 전달되므로 TypeError가 나면 안 됨.
        """
        with patch("core.tasks.timing.time.monotonic") as mock_mono:
            mock_mono.side_effect = [50.0, 50.5]
            timing._on_task_prerun(sender=None, task_id="task-4", task=None, args=(), kwargs={})
            timing._on_task_postrun(
                sender=None, task_id="task-4", task=None, retval=None, state="SUCCESS"
            )
        assert timing.pop_finalized_runtime_seconds("task-4") == pytest.approx(0.5, abs=1e-9)


class TestRegisterRuntimeSignals:
    """register_runtime_signals가 Celery signal에 핸들러를 연결한다."""

    def test_register_connects_prerun_and_postrun(self) -> None:
        """register 호출 후 prerun/postrun signal이 실제 발화하면 runtime이 기록된다."""
        from celery.signals import task_postrun, task_prerun

        timing.register_runtime_signals()

        with patch("core.tasks.timing.time.monotonic") as mock_mono:
            mock_mono.side_effect = [10.0, 11.5]
            task_prerun.send(sender=None, task_id="signal-test-1", task=None, args=(), kwargs={})
            task_postrun.send(
                sender=None,
                task_id="signal-test-1",
                task=None,
                retval=None,
                state="SUCCESS",
            )

        assert timing.pop_finalized_runtime_seconds("signal-test-1") == pytest.approx(
            1.5, abs=1e-9
        )

    def test_register_idempotent(self) -> None:
        """register_runtime_signals를 2회 호출해도 핸들러가 중복 연결되지 않는다."""
        timing.register_runtime_signals()
        timing.register_runtime_signals()

        from celery.signals import task_prerun

        with patch("core.tasks.timing.time.monotonic") as mock_mono:
            mock_mono.side_effect = [0.0, 1.0]
            task_prerun.send(sender=None, task_id="idem-1", task=None, args=(), kwargs={})
            runtime = timing.get_task_runtime_seconds("idem-1")
        # 중복 연결되었다면 handler가 여러 번 실행되어 start가 덮어쓰여 runtime이 0에 가까움
        # 단일 연결 시 1.0초가 정확히 기록됨
        assert runtime == pytest.approx(1.0, abs=1e-9)


# ==============================================================================
# Task 레이어 regression tests (Story AC-1, AC-2, AC-3)
# ==============================================================================


class TestM1TaskUsesTimingHelper:
    """M1 run_generation이 timing 헬퍼로 system_time을 계산한다 (AC-1)."""

    def test_m1_task_uses_helper_in_source(self) -> None:
        """m1_tasks._async_run_generate가 timing 헬퍼를 import하고 적용한다.

        동시에 기존 본문 내부 `_time.monotonic()` 쌍이 제거되었는지 확인.
        """
        import inspect

        from core.tasks import m1_tasks

        src = inspect.getsource(m1_tasks._async_run_generate)
        assert "get_task_runtime_seconds" in src
        assert "compute_system_time" in src
        # 기존 구현의 _task_start/_task_end monotonic 쌍 제거 확인
        assert "_task_end = _time.monotonic()" not in src

    def test_m1_system_time_matches_story_example(self) -> None:
        """Story 예시: runtime=2.82, llm=2.7153 → system_time≈0.1047."""
        timing._on_task_prerun(task_id="m1-task-abc")
        timing._task_starts["m1-task-abc"] = 100.0

        with patch("core.tasks.timing.time.monotonic", return_value=102.82):
            runtime_s = timing.get_task_runtime_seconds("m1-task-abc")

        system_time = timing.compute_system_time(runtime_s, 2.7153)
        assert system_time == pytest.approx(0.1047, abs=1e-4)

    def test_m1_fallback_when_signal_did_not_fire(self) -> None:
        """prerun이 호출되지 않으면 runtime=None → compute_system_time도 None.

        호출자(m1_tasks)는 이 경우 service 계산값(generation_time_seconds)을 그대로 둔다.
        """
        runtime_s = timing.get_task_runtime_seconds("m1-no-prerun")
        assert runtime_s is None
        assert timing.compute_system_time(runtime_s, 2.0) is None


class TestM2TaskUsesTimingHelper:
    """M2 run_evaluation이 timing 헬퍼로 system_time_ms를 계산한다 (AC-2)."""

    def test_system_time_ms_equals_runtime_x1000_minus_llm_ms(self) -> None:
        """runtime=2.82s, llm_time_ms=2715.3 → system_time_ms≈104.7."""
        # _async_run_evaluation는 DB/S3 의존이 많으므로 timing 로직만 격리 검증.
        timing._on_task_prerun(task_id="m2-task-xyz")
        timing._task_starts["m2-task-xyz"] = 100.0

        with patch("core.tasks.timing.time.monotonic", return_value=102.82):
            runtime_s = timing.get_task_runtime_seconds("m2-task-xyz")

        llm_time_ms = 2715.3
        system_time_s = timing.compute_system_time(runtime_s, llm_time_ms / 1000.0)
        system_time_ms = system_time_s * 1000

        assert system_time_ms == pytest.approx(104.7, abs=0.5)

    def test_m2_task_uses_helper_in_source(self) -> None:
        """m2_tasks._async_run_evaluation이 timing 헬퍼를 import한다."""
        import inspect

        from core.tasks import m2_tasks

        src = inspect.getsource(m2_tasks._async_run_evaluation)
        assert "get_task_runtime_seconds" in src
        assert "compute_system_time" in src
        # 기존 _time.monotonic() 쌍이 제거되었는지
        assert "_task_end = _time.monotonic()" not in src


class TestM3TaskUsesTimingHelper:
    """M3 run_combination이 timing 헬퍼로 duration_seconds를 계산한다 (AC-3)."""

    def test_m3_task_uses_helper_in_source(self) -> None:
        """m3_tasks.run_combination이 timing 헬퍼를 import하고 적용한다."""
        import inspect

        from core.tasks import m3_tasks

        src = inspect.getsource(m3_tasks.run_combination)
        assert "get_task_runtime_seconds" in src
        assert "compute_system_time" in src

    def test_m3_system_time_equals_runtime_minus_autorag(self) -> None:
        """runtime=120s, autorag=100s → system_time=20s."""
        timing._on_task_prerun(task_id="m3-task-1")
        timing._task_starts["m3-task-1"] = 50.0

        with patch("core.tasks.timing.time.monotonic", return_value=170.0):
            runtime_s = timing.get_task_runtime_seconds("m3-task-1")

        autorag_elapsed = 100.0
        system_time = timing.compute_system_time(runtime_s, autorag_elapsed)

        assert system_time == pytest.approx(20.0, abs=1e-6)

    def test_m3_trial_duration_equals_celery_runtime(self) -> None:
        """hotfix_20260415_m3_duration: trial.duration_seconds = Celery runtime 전체.

        소스 레벨 inspection으로 trial.duration_seconds 대입이 _task_runtime_s
        기준으로 이뤄지는지 확인한다 (system overhead가 아닌 전체 runtime).
        """
        import inspect

        from core.tasks import m3_tasks

        src = inspect.getsource(m3_tasks.run_combination)
        # 교체 후 코드: round(_task_runtime_s, 1) 로 duration_seconds 갱신
        assert 'update={"duration_seconds": round(_task_runtime_s' in src
        # 교체 전(system overhead) 코드가 남아있지 않아야 함
        assert 'update={"duration_seconds": round(_system_time_s' not in src
