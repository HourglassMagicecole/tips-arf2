"""KOLAS Celery 작업 단위 테스트.

태스크는 서비스를 부르는 것만 한다. 여기서 검사하는 것은 그 얇은 층의 책임이다 --
수집 연쇄가 언제 멈추는지, 채점이 직렬을 강제하는지, 실패가 어디에 남는지.

서비스와 DB는 대역으로 둔다. 서비스 자체는 test_kolas_service.py가 검사한다.
"""

from __future__ import annotations

import uuid

import pytest

from core.exceptions import EvaluationError
from core.tasks import kolas_tasks
from core.tasks.celery_app import celery_app


@pytest.fixture
def measurement_id() -> str:
    return str(uuid.uuid4())


def _progress(collected: int, total_collected: int, total: int) -> dict:
    return {
        "measurement_id": "m-1",
        "collected": collected,
        "total_collected": total_collected,
        "total_scenarios": total,
        "completed": total_collected >= total,
    }


class TestRegistration:
    """이름이 m2.*라야 evaluation 큐(worker-eval)로 간다."""

    def test_tasks_are_registered(self) -> None:
        assert "m2.kolas_collect" in celery_app.tasks
        assert "m2.kolas_score" in celery_app.tasks

    def test_expires_is_shorter_than_visibility_timeout(self) -> None:
        """acks_late이라 긴 태스크는 재배달된다. expires가 짧아야 복제본이 폐기된다."""
        assert kolas_tasks.TASK_EXPIRES_SECONDS < 3600

    def test_scoring_has_a_long_time_limit(self) -> None:
        """500건 채점은 1~2시간 규모다. 기본 제한으로는 중간에 끊긴다."""
        annotation = celery_app.conf.task_annotations["m2.kolas_score"]
        assert annotation["time_limit"] > 3600
        assert annotation["soft_time_limit"] < annotation["time_limit"]


class TestCollectChaining:
    """배치를 자기 연쇄로 돈다. 미리 다 넣으면 워커 4개가 동시에 Agent를 두드린다."""

    def test_next_batch_is_queued_while_incomplete(self, monkeypatch, measurement_id) -> None:
        monkeypatch.setattr(kolas_tasks, "_run", lambda coro: _close(coro, _progress(50, 50, 500)))
        queued: list[dict] = []
        monkeypatch.setattr(
            kolas_tasks.kolas_collect,
            "apply_async",
            lambda args=None, kwargs=None, **rest: queued.append({"args": args, "kwargs": kwargs}),
        )

        kolas_tasks.kolas_collect(measurement_id, "http://agent:9000", offset=0, limit=50)

        assert len(queued) == 1
        assert queued[0]["kwargs"]["offset"] == 50

    def test_chain_stops_when_complete(self, monkeypatch, measurement_id) -> None:
        """멈추지 않으면 무한히 큐에 쌓인다."""
        monkeypatch.setattr(kolas_tasks, "_run", lambda coro: _close(coro, _progress(50, 500, 500)))
        queued: list = []
        monkeypatch.setattr(
            kolas_tasks.kolas_collect,
            "apply_async",
            lambda args=None, kwargs=None, **rest: queued.append(args),
        )

        result = kolas_tasks.kolas_collect(measurement_id, "http://agent:9000", offset=450, limit=50)

        assert queued == []
        assert result["completed"] is True

    def test_collection_config_is_carried_to_the_next_batch(self, monkeypatch, measurement_id) -> None:
        """신원이 배치마다 달라지면 도구 권한 검사가 배치마다 다르게 동작한다."""
        monkeypatch.setattr(kolas_tasks, "_run", lambda coro: _close(coro, _progress(50, 50, 500)))
        queued: list[dict] = []
        monkeypatch.setattr(
            kolas_tasks.kolas_collect,
            "apply_async",
            lambda args=None, kwargs=None, **rest: queued.append({"args": args, "kwargs": kwargs}),
        )
        config = {"user_id": "auditor", "role": "admin"}

        kolas_tasks.kolas_collect(measurement_id, "http://agent:9000", offset=0, limit=50, collection_config=config)

        assert queued[0]["kwargs"]["collection_config"] == config


class TestScoring:
    def test_serial_execution_is_enforced(self, monkeypatch, measurement_id) -> None:
        """병렬이면 LLM 구간 합집합이 wall-clock을 넘어 시간 항등식이 깨진다."""
        with pytest.raises(EvaluationError) as exc_info:
            kolas_tasks.kolas_score(measurement_id, max_concurrency=4)

        assert exc_info.value.error_code == "KOLAS_SCORING_CONCURRENCY_INVALID"

    def test_summary_is_returned(self, monkeypatch, measurement_id) -> None:
        expected = {"measurement_id": measurement_id, "status": "completed"}
        monkeypatch.setattr(kolas_tasks, "_run", lambda coro: _close(coro, expected))

        assert kolas_tasks.kolas_score(measurement_id) == expected

    def test_scoring_does_not_autoretry(self) -> None:
        """500건 채점은 비싸다. 자동 재시도는 같은 실패를 비싸게 반복한다."""
        task = celery_app.tasks["m2.kolas_score"]
        assert not getattr(task, "autoretry_for", ())


class TestFailureHandling:
    def test_measurement_id_is_taken_from_the_first_argument(self, monkeypatch, measurement_id) -> None:
        """_M2TaskBase는 args[1]을 본다. 그대로 쓰면 엉뚱한 테이블을 갱신한다."""
        marked: list[str] = []
        monkeypatch.setattr(kolas_tasks, "_run", lambda coro: _close(coro, None))
        monkeypatch.setattr(kolas_tasks, "_mark_failed", lambda mid: marked.append(mid) or _noop())

        kolas_tasks._KolasTaskBase().on_failure(
            RuntimeError("실패"), "task-1", (measurement_id, "http://agent:9000"), {}, None
        )

        assert marked == [measurement_id]

    def test_missing_measurement_id_is_ignored(self, monkeypatch) -> None:
        called: list = []
        monkeypatch.setattr(kolas_tasks, "_mark_failed", lambda mid: called.append(mid) or _noop())

        kolas_tasks._KolasTaskBase().on_failure(RuntimeError("실패"), "task-1", (), {}, None)

        assert called == []


def _close(coro, value):
    """monkeypatch된 _run 대역. 코루틴을 닫아 RuntimeWarning을 막는다."""
    if hasattr(coro, "close"):
        coro.close()
    return value


async def _noop() -> None:
    return None


class TestOrphanedMeasurementReset:
    """워커가 죽으면 측정이 진행 중 상태로 갇힌다.

    on_failure는 예외일 때만 불린다. 프로세스가 사라지면 아무것도 불리지 않아
    status가 collecting/scoring에 남고, 화면은 그것을 "도는 중"으로 읽어 버튼을
    잠근다 -- 아무도 진행하지 않는 측정을 다시 시작할 수 없게 된다.
    """

    @pytest.fixture
    async def session(self):
        from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

        from tests.conftest import sqlite_create_all_safe

        engine = create_async_engine("sqlite+aiosqlite:///:memory:")
        async with engine.begin() as conn:
            await conn.run_sync(sqlite_create_all_safe)
        factory = async_sessionmaker(engine, expire_on_commit=False)
        async with factory() as s:
            yield s
        await engine.dispose()

    async def _measurement(self, session, status: str):
        from core.models.kolas import KolasDataset, KolasMeasurement

        dataset = KolasDataset(name=f"ds-{status}", version="v1", status="confirmed")
        session.add(dataset)
        await session.commit()
        await session.refresh(dataset)

        measurement = KolasMeasurement(dataset_id=dataset.id, status=status, total_scenarios=10)
        session.add(measurement)
        await session.commit()
        await session.refresh(measurement)
        return measurement

    async def test_collecting_goes_back_to_pending(self, session) -> None:
        measurement = await self._measurement(session, "collecting")

        reset = await kolas_tasks.reset_orphaned_measurements(session)

        await session.refresh(measurement)
        assert measurement.status == "pending"
        assert reset == {"collecting": 1}

    async def test_scoring_goes_back_to_awaiting_verdict(self, session) -> None:
        """pending으로 되돌리면 이미 끝난 수집을 처음부터 다시 하게 된다."""
        measurement = await self._measurement(session, "scoring")

        await kolas_tasks.reset_orphaned_measurements(session)

        await session.refresh(measurement)
        assert measurement.status == "awaiting_verdict"

    async def test_finished_and_waiting_measurements_are_left_alone(self, session) -> None:
        untouched = {}
        for status in ("completed", "failed", "awaiting_verdict", "pending"):
            untouched[status] = await self._measurement(session, status)

        reset = await kolas_tasks.reset_orphaned_measurements(session)

        assert reset == {}
        for status, measurement in untouched.items():
            await session.refresh(measurement)
            assert measurement.status == status

    async def test_collected_responses_survive_the_reset(self, session) -> None:
        """상태만 되돌린다. 모아둔 응답까지 지우면 수집을 처음부터 다시 해야 한다."""
        from sqlalchemy import func, select

        from core.models.kolas import KolasMeasurementItem, KolasScenario

        measurement = await self._measurement(session, "collecting")
        scenario = KolasScenario(
            dataset_id=measurement.dataset_id,
            scenario_id="S-1",
            category="보안",
            query="질문",
            assertions=[],
        )
        session.add(scenario)
        await session.commit()
        await session.refresh(scenario)
        session.add(KolasMeasurementItem(measurement_id=measurement.id, scenario_id=scenario.id, agent_response="응답"))
        await session.commit()

        await kolas_tasks.reset_orphaned_measurements(session)

        remaining = await session.execute(
            select(func.count())
            .select_from(KolasMeasurementItem)
            .where(
                KolasMeasurementItem.measurement_id == measurement.id,
                KolasMeasurementItem.agent_response.is_not(None),
            )
        )
        assert remaining.scalar_one() == 1

    def test_other_workers_do_not_reset(self, monkeypatch) -> None:
        """default/optimization 워커가 재시작할 때 남이 돌리는 측정을 되돌리면 안 된다."""
        monkeypatch.delenv("WORKER_EVAL", raising=False)
        called = []
        monkeypatch.setattr(kolas_tasks, "_reset_orphaned_on_startup", lambda: called.append(1))

        kolas_tasks.reset_orphaned_measurements_on_startup()

        assert called == []


class TestTidyTimes:
    """Celery 성공 줄에 붙는 반환값의 시간 표기."""

    def test_ms_rounded_and_datetimes_shortened(self) -> None:
        from core.tasks.kolas_tasks import _tidy_times

        tidy = _tidy_times(
            {
                "scoring_started_at": "2026-08-27T11:10:13.231204+00:00",
                "overhead": {"teardown_ms": 1.8301010131835938, "llm_api_ms": 0.0},
                "speed": {"average_framework_ms": 8.434886932373047, "measured_scenarios": 100},
                "loss": {"loss_overall": 0.04},
            }
        )

        # UTC로 저장된 값도 KST(+09:00)로 바꿔 적는다 — 결과 CSV와 같은 시간대
        assert tidy["scoring_started_at"] == "2026-08-27T20:10:13.231+09:00"
        assert tidy["overhead"] == {"teardown_ms": 1.8, "llm_api_ms": 0.0}
        assert tidy["speed"] == {"average_framework_ms": 8.4, "measured_scenarios": 100}
        assert tidy["loss"] == {"loss_overall": 0.04}  # ms·시각이 아닌 값은 그대로
