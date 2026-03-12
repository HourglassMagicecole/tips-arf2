"""Unit tests for core/tasks/celery_app.py — Celery instance configuration.

Tests verify:
- Celery instance basic properties (name, broker, backend)
- JSON serialization settings
- Operational settings (task_track_started, task_acks_late, worker_prefetch_multiplier)
- 4-queue routing rules (task_routes)
- Task annotations (rate_limit, time_limit, soft_time_limit)
- Dummy task registration and direct invocation
- S3-path-only data transfer rule documentation
- DI wiring (celery_app export from core.tasks)

No Redis connection required — pure configuration verification.
No Mocks used — tests verify real Celery instance attributes.
"""

import importlib
from pathlib import Path

import pytest
from celery import Celery

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent.parent


# ==============================================================================
# Celery 인스턴스 기본 속성 (Task 2.1)
# ==============================================================================


class TestCeleryInstanceBasicProperties:
    """Celery 인스턴스 기본 속성 검증."""

    def test_celery_app_is_celery_instance(self) -> None:
        """celery_app이 Celery 인스턴스인지 검증."""
        from core.tasks.celery_app import celery_app

        assert isinstance(celery_app, Celery)

    def test_celery_app_name(self) -> None:
        """celery_app.main이 'tips_arf2'인지 검증."""
        from core.tasks.celery_app import celery_app

        assert celery_app.main == "tips_arf2"

    def test_broker_url_is_redis(self) -> None:
        """broker_url이 Redis URL인지 검증."""
        from core.tasks.celery_app import celery_app

        assert celery_app.conf.broker_url.startswith("redis://")

    def test_result_backend_is_redis(self) -> None:
        """result_backend이 Redis URL인지 검증."""
        from core.tasks.celery_app import celery_app

        assert celery_app.conf.result_backend.startswith("redis://")

    def test_broker_uses_db_0(self) -> None:
        """broker_url이 Redis DB 0을 사용하는지 검증."""
        from core.tasks.celery_app import celery_app

        assert celery_app.conf.broker_url.endswith("/0")

    def test_result_backend_uses_db_1(self) -> None:
        """result_backend이 Redis DB 1을 사용하는지 검증."""
        from core.tasks.celery_app import celery_app

        assert celery_app.conf.result_backend.endswith("/1")

    def test_broker_and_backend_use_different_db(self) -> None:
        """broker와 backend가 서로 다른 DB를 사용하는지 검증."""
        from core.tasks.celery_app import celery_app

        assert celery_app.conf.broker_url != celery_app.conf.result_backend


# ==============================================================================
# JSON 직렬화 설정 (Task 2.2)
# ==============================================================================


class TestCelerySerializationConfig:
    """JSON 직렬화 설정 검증."""

    def test_task_serializer_json(self) -> None:
        from core.tasks.celery_app import celery_app

        assert celery_app.conf.task_serializer == "json"

    def test_result_serializer_json(self) -> None:
        from core.tasks.celery_app import celery_app

        assert celery_app.conf.result_serializer == "json"

    def test_accept_content_json_only(self) -> None:
        from core.tasks.celery_app import celery_app

        assert celery_app.conf.accept_content == ["json"]

    def test_timezone_utc(self) -> None:
        from core.tasks.celery_app import celery_app

        assert celery_app.conf.timezone == "UTC"


# ==============================================================================
# 작업 추적/안전성 설정 (Task 2.3)
# ==============================================================================


class TestCeleryOperationalConfig:
    """작업 추적 및 안전성 설정 검증."""

    def test_task_track_started(self) -> None:
        from core.tasks.celery_app import celery_app

        assert celery_app.conf.task_track_started is True

    def test_task_acks_late(self) -> None:
        from core.tasks.celery_app import celery_app

        assert celery_app.conf.task_acks_late is True

    def test_worker_prefetch_multiplier(self) -> None:
        from core.tasks.celery_app import celery_app

        assert celery_app.conf.worker_prefetch_multiplier == 1


# ==============================================================================
# 4개 큐 라우팅 규칙 (Task 2.4)
# ==============================================================================


class TestCeleryRoutingConfig:
    """큐 라우팅 규칙 검증."""

    def test_task_routes_is_dict(self) -> None:
        from core.tasks.celery_app import celery_app

        assert isinstance(celery_app.conf.task_routes, dict)

    def test_task_routes_has_four_entries(self) -> None:
        from core.tasks.celery_app import celery_app

        assert len(celery_app.conf.task_routes) == 4

    def test_m1_routes_to_generation(self) -> None:
        from core.tasks.celery_app import celery_app

        assert celery_app.conf.task_routes["m1.*"]["queue"] == "generation"

    def test_m2_routes_to_evaluation(self) -> None:
        from core.tasks.celery_app import celery_app

        assert celery_app.conf.task_routes["m2.*"]["queue"] == "evaluation"

    def test_m3_routes_to_optimization(self) -> None:
        from core.tasks.celery_app import celery_app

        assert celery_app.conf.task_routes["m3.*"]["queue"] == "optimization"

    def test_pipeline_routes_to_default(self) -> None:
        from core.tasks.celery_app import celery_app

        assert celery_app.conf.task_routes["pipeline.*"]["queue"] == "default"


# ==============================================================================
# 작업 어노테이션 (Task 2.5)
# ==============================================================================


class TestCeleryAnnotationsConfig:
    """작업 어노테이션 검증."""

    def test_task_annotations_is_dict(self) -> None:
        from core.tasks.celery_app import celery_app

        assert isinstance(celery_app.conf.task_annotations, dict)

    def test_m3_optimize_rate_limit_disabled_by_default(self) -> None:
        from core.tasks.celery_app import celery_app

        assert "rate_limit" not in celery_app.conf.task_annotations["m3.optimize"]

    def test_m3_optimize_rate_limit_can_be_enabled_via_env(self, monkeypatch) -> None:
        celery_module = importlib.import_module("core.tasks.celery_app")
        tasks_module = importlib.import_module("core.tasks")

        monkeypatch.setenv("M3_OPTIMIZATION_RATE_LIMIT", "1/h")
        importlib.reload(celery_module)
        importlib.reload(tasks_module)
        assert celery_module.celery_app.conf.task_annotations["m3.optimize"]["rate_limit"] == "1/h"

        monkeypatch.delenv("M3_OPTIMIZATION_RATE_LIMIT", raising=False)
        importlib.reload(celery_module)
        importlib.reload(tasks_module)

    def test_m3_optimize_time_limit(self) -> None:
        from core.tasks.celery_app import celery_app

        assert celery_app.conf.task_annotations["m3.optimize"]["time_limit"] == 86400

    def test_m3_optimize_soft_time_limit(self) -> None:
        from core.tasks.celery_app import celery_app

        assert celery_app.conf.task_annotations["m3.optimize"]["soft_time_limit"] == 72000

    def test_m2_redteam_time_limit(self) -> None:
        from core.tasks.celery_app import celery_app

        assert celery_app.conf.task_annotations["m2.redteam"]["time_limit"] == 7200

    def test_m2_redteam_soft_time_limit(self) -> None:
        from core.tasks.celery_app import celery_app

        assert celery_app.conf.task_annotations["m2.redteam"]["soft_time_limit"] == 6000

    def test_soft_time_limit_less_than_time_limit_m3(self) -> None:
        """m3.optimize: soft_time_limit < time_limit 불변성."""
        from core.tasks.celery_app import celery_app

        ann = celery_app.conf.task_annotations["m3.optimize"]
        assert ann["soft_time_limit"] < ann["time_limit"]

    def test_soft_time_limit_less_than_time_limit_m2(self) -> None:
        """m2.redteam: soft_time_limit < time_limit 불변성."""
        from core.tasks.celery_app import celery_app

        ann = celery_app.conf.task_annotations["m2.redteam"]
        assert ann["soft_time_limit"] < ann["time_limit"]


# ==============================================================================
# 더미 태스크 등록 및 직접 호출 (Task 2.6, 2.7)
# ==============================================================================


class TestDummyTaskRegistration:
    """더미 태스크 등록 검증."""

    @pytest.mark.parametrize(
        "task_name",
        ["health.ping", "m1.dummy", "m2.dummy", "m3.dummy", "pipeline.dummy"],
    )
    def test_task_registered(self, task_name: str) -> None:
        from core.tasks.celery_app import celery_app

        assert task_name in celery_app.tasks


class TestDummyTaskDirectCall:
    """더미 태스크 직접 호출 검증."""

    def test_health_ping_returns_pong(self) -> None:
        from core.tasks.celery_app import ping

        assert ping() == "pong"

    @pytest.mark.parametrize(
        "task_name,expected_task,expected_queue",
        [
            ("m1.dummy", "m1.dummy", "generation"),
            ("m2.dummy", "m2.dummy", "evaluation"),
            ("m3.dummy", "m3.dummy", "optimization"),
            ("pipeline.dummy", "pipeline.dummy", "default"),
        ],
    )
    def test_dummy_task_returns_dict_with_identity(
        self, task_name: str, expected_task: str, expected_queue: str
    ) -> None:
        from core.tasks.celery_app import celery_app

        task = celery_app.tasks[task_name]
        result = task()
        assert isinstance(result, dict)
        assert result["task"] == expected_task
        assert result["queue"] == expected_queue


# ==============================================================================
# S3 경로 전달 규칙 문서화 (Task 3.1)
# ==============================================================================


class TestS3PathRuleDocumentation:
    """S3 경로 전달 규칙 문서화 검증."""

    def test_s3_rule_in_docstring(self) -> None:
        source = (PROJECT_ROOT / "core" / "tasks" / "celery_app.py").read_text()
        s3_keywords = ["S3", "s3", "artifact_path", "file path", "파일 경로"]
        assert any(kw in source for kw in s3_keywords)

    def test_no_large_data_rule_in_docstring(self) -> None:
        source = (PROJECT_ROOT / "core" / "tasks" / "celery_app.py").read_text()
        prohibition_keywords = [
            "대용량",
            "직접 전달",
            "large data",
            "directly",
            "not pass",
        ]
        assert any(kw in source for kw in prohibition_keywords)


# ==============================================================================
# DI 배선: core.tasks에서 celery_app export (Task 1.4)
# ==============================================================================


class TestDIWiring:
    """DI 배선 검증: core.tasks에서 celery_app이 올바르게 export되는지."""

    def test_import_from_core_tasks(self) -> None:
        from core.tasks import celery_app

        assert celery_app is not None

    def test_celery_app_in_all(self) -> None:
        import core.tasks

        assert hasattr(core.tasks, "__all__")
        assert "celery_app" in core.tasks.__all__

    def test_celery_app_is_same_instance(self) -> None:
        from core.tasks import celery_app as from_init
        from core.tasks.celery_app import celery_app as from_module

        assert from_init is from_module
