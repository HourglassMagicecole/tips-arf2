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
