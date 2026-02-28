"""Story 1.7 Acceptance Tests: Celery + Redis Async Task Queue.

Tests for AC-1 through AC-6 of Story 1.7.
These tests verify:
  - AC-1: Celery instance "tips_arf2" with os.getenv-based Redis broker/backend
          (broker DB 0, result_backend DB 1)
  - AC-2: JSON serialization, UTC timezone, task_track_started,
          task_acks_late, worker_prefetch_multiplier settings
  - AC-3: 4-queue routing (m1.*→generation, m2.*→evaluation,
          m3.*→optimization, pipeline.*→default)
  - AC-4: Task annotations (m3.optimize rate/time limits,
          m2.redteam time limits)
  - AC-5: Dummy tasks registered and callable (health.ping, m1.dummy,
          m2.dummy, m3.dummy, pipeline.dummy)
  - AC-6: Docker Compose worker service (Dockerfile.worker CMD with 4 queues)
  - DI: celery_app exported from core.tasks.__init__

All tests are in RED phase - they will fail until Story 1.7 is implemented.
No Mocks are used; all tests verify real Celery instance config and file contents.
Redis connection is NOT required for these tests (pure config verification).
"""

from pathlib import Path

import pytest

# Project root for file existence checks
PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent


# ==============================================================================
# AC-1: Celery instance and Redis configuration
# ==============================================================================


@pytest.mark.acceptance
class TestAC1CeleryInstanceAndRedisConfig:
    """AC-1: Celery instance "tips_arf2" with os.getenv-based Redis config.

    Given: No async task queue exists
    When: core/tasks/celery_app.py is implemented
    Then: Celery instance is created with name "tips_arf2",
          broker_url from os.getenv (Redis DB 0),
          result_backend from Redis DB 1
    """

    def test_ac1_celery_app_importable(self) -> None:
        """AC-1: celery_app can be imported from core.tasks.celery_app."""
        from core.tasks.celery_app import celery_app

        assert celery_app is not None

    def test_ac1_celery_app_name_is_tips_arf2(self) -> None:
        """AC-1: Celery instance main name is 'tips_arf2'."""
        from core.tasks.celery_app import celery_app

        assert celery_app.main == "tips_arf2"

    def test_ac1_broker_url_starts_with_redis(self) -> None:
        """AC-1: broker_url is a Redis URL (starts with 'redis://')."""
        from core.tasks.celery_app import celery_app

        broker = celery_app.conf.broker_url
        assert broker.startswith("redis://"), f"broker_url must start with 'redis://', got: {broker}"

    def test_ac1_result_backend_starts_with_redis(self) -> None:
        """AC-1: result_backend is a Redis URL (starts with 'redis://')."""
        from core.tasks.celery_app import celery_app

        backend = celery_app.conf.result_backend
        assert backend.startswith("redis://"), f"result_backend must start with 'redis://', got: {backend}"

    def test_ac1_broker_uses_redis_db_0(self) -> None:
        """AC-1: broker_url uses Redis DB 0 (default)."""
        from core.tasks.celery_app import celery_app

        broker = celery_app.conf.broker_url
        # URL should end with /0 (DB 0)
        assert broker.endswith("/0"), f"broker_url must use Redis DB 0, got: {broker}"

    def test_ac1_result_backend_uses_redis_db_1(self) -> None:
        """AC-1: result_backend uses Redis DB 1 (separated from broker).

        Architecture requires broker (DB 0) and result_backend (DB 1)
        to be logically separated on the same Redis instance.
        """
        from core.tasks.celery_app import celery_app

        backend = celery_app.conf.result_backend
        assert backend.endswith("/1"), f"result_backend must use Redis DB 1, got: {backend}"

    def test_ac1_broker_and_backend_different_db(self) -> None:
        """AC-1: broker_url and result_backend use different Redis DB numbers."""
        from core.tasks.celery_app import celery_app

        broker = celery_app.conf.broker_url
        backend = celery_app.conf.result_backend
        assert broker != backend, "broker_url and result_backend must use different Redis DB numbers"

    def test_ac1_celery_app_uses_os_getenv_not_settings(self) -> None:
        """AC-1: celery_app.py uses os.getenv (not Settings) for Redis URL.

        Celery Worker runs as independent process; using Settings would
        require DATABASE_URL and other unrelated env vars.
        """
        source_file = PROJECT_ROOT / "core" / "tasks" / "celery_app.py"
        content = source_file.read_text()

        assert "os.getenv" in content, "celery_app.py must use os.getenv for Redis URL"
        assert (
            "from core.config import Settings" not in content
        ), "celery_app.py must NOT import Settings (Worker independence)"


# ==============================================================================
# AC-2: JSON serialization and operational settings
# ==============================================================================


@pytest.mark.acceptance
class TestAC2SerializationAndOperationalSettings:
    """AC-2: JSON serialization, UTC timezone, and operational settings.

    Given: Celery instance is created
    When: conf.update() is applied
    Then: JSON serialization, UTC, task_track_started, task_acks_late,
          worker_prefetch_multiplier settings are configured
    """

    def test_ac2_task_serializer_is_json(self) -> None:
        """AC-2: task_serializer is 'json'."""
        from core.tasks.celery_app import celery_app

        assert celery_app.conf.task_serializer == "json"

    def test_ac2_result_serializer_is_json(self) -> None:
        """AC-2: result_serializer is 'json'."""
        from core.tasks.celery_app import celery_app

        assert celery_app.conf.result_serializer == "json"

    def test_ac2_accept_content_is_json_only(self) -> None:
        """AC-2: accept_content is ['json'] (JSON only)."""
        from core.tasks.celery_app import celery_app

        accept = celery_app.conf.accept_content
        assert accept == ["json"], f"accept_content must be ['json'], got: {accept}"

    def test_ac2_timezone_is_utc(self) -> None:
        """AC-2: timezone is 'UTC'."""
        from core.tasks.celery_app import celery_app

        assert celery_app.conf.timezone == "UTC"

    def test_ac2_task_track_started_enabled(self) -> None:
        """AC-2: task_track_started is True (records STARTED state)."""
        from core.tasks.celery_app import celery_app

        assert celery_app.conf.task_track_started is True, "task_track_started must be True to record STARTED state"

    def test_ac2_task_acks_late_enabled(self) -> None:
        """AC-2: task_acks_late is True (re-deliver on Worker crash)."""
        from core.tasks.celery_app import celery_app

        assert celery_app.conf.task_acks_late is True, "task_acks_late must be True for crash recovery"

    def test_ac2_worker_prefetch_multiplier_is_one(self) -> None:
        """AC-2: worker_prefetch_multiplier is 1 (one task at a time)."""
        from core.tasks.celery_app import celery_app

        assert (
            celery_app.conf.worker_prefetch_multiplier == 1
        ), "worker_prefetch_multiplier must be 1 for long-running tasks"


# ==============================================================================
# AC-3: 4-queue routing rules
# ==============================================================================


@pytest.mark.acceptance
class TestAC3QueueRoutingRules:
    """AC-3: 4-queue routing rules in task_routes.

    Given: Celery instance has no routing rules
    When: task_routes is configured
    Then: m1.*→generation, m2.*→evaluation, m3.*→optimization,
          pipeline.*→default queue routing is applied
    """

    def test_ac3_task_routes_is_dict(self) -> None:
        """AC-3: task_routes is a dict (not None)."""
        from core.tasks.celery_app import celery_app

        routes = celery_app.conf.task_routes
        assert isinstance(routes, dict), f"task_routes must be a dict, got: {type(routes)}"

    def test_ac3_task_routes_has_four_entries(self) -> None:
        """AC-3: task_routes has exactly 4 routing entries."""
        from core.tasks.celery_app import celery_app

        routes = celery_app.conf.task_routes
        assert len(routes) == 4, f"task_routes must have 4 entries, got: {len(routes)}"

    def test_ac3_m1_routes_to_generation_queue(self) -> None:
        """AC-3: m1.* tasks route to 'generation' queue."""
        from core.tasks.celery_app import celery_app

        routes = celery_app.conf.task_routes
        assert "m1.*" in routes, "task_routes must contain 'm1.*' pattern"
        assert routes["m1.*"]["queue"] == "generation", f"m1.* must route to 'generation' queue, got: {routes['m1.*']}"

    def test_ac3_m2_routes_to_evaluation_queue(self) -> None:
        """AC-3: m2.* tasks route to 'evaluation' queue."""
        from core.tasks.celery_app import celery_app

        routes = celery_app.conf.task_routes
        assert "m2.*" in routes, "task_routes must contain 'm2.*' pattern"
        assert routes["m2.*"]["queue"] == "evaluation", f"m2.* must route to 'evaluation' queue, got: {routes['m2.*']}"

    def test_ac3_m3_routes_to_optimization_queue(self) -> None:
        """AC-3: m3.* tasks route to 'optimization' queue."""
        from core.tasks.celery_app import celery_app

        routes = celery_app.conf.task_routes
        assert "m3.*" in routes, "task_routes must contain 'm3.*' pattern"
        assert (
            routes["m3.*"]["queue"] == "optimization"
        ), f"m3.* must route to 'optimization' queue, got: {routes['m3.*']}"

    def test_ac3_pipeline_routes_to_default_queue(self) -> None:
        """AC-3: pipeline.* tasks route to 'default' queue."""
        from core.tasks.celery_app import celery_app

        routes = celery_app.conf.task_routes
        assert "pipeline.*" in routes, "task_routes must contain 'pipeline.*' pattern"
        assert routes["pipeline.*"]["queue"] == "default", (
            f"pipeline.* must route to 'default' queue, " f"got: {routes['pipeline.*']}"
        )


# ==============================================================================
# AC-4: Task annotations (rate_limit, time_limit, soft_time_limit)
# ==============================================================================


@pytest.mark.acceptance
class TestAC4TaskAnnotations:
    """AC-4: Task annotations for m3.optimize and m2.redteam.

    Given: Long-running tasks need rate/time limits
    When: task_annotations is configured
    Then: m3.optimize has rate_limit, time_limit, soft_time_limit;
          m2.redteam has time_limit, soft_time_limit
    """

    def test_ac4_task_annotations_is_dict(self) -> None:
        """AC-4: task_annotations is a dict (not None)."""
        from core.tasks.celery_app import celery_app

        annotations = celery_app.conf.task_annotations
        assert isinstance(annotations, dict), f"task_annotations must be a dict, got: {type(annotations)}"

    # --- m3.optimize annotations ---

    def test_ac4_m3_optimize_in_annotations(self) -> None:
        """AC-4: 'm3.optimize' key exists in task_annotations."""
        from core.tasks.celery_app import celery_app

        annotations = celery_app.conf.task_annotations
        assert "m3.optimize" in annotations, "task_annotations must contain 'm3.optimize'"

    def test_ac4_m3_optimize_rate_limit(self) -> None:
        """AC-4: m3.optimize rate_limit is '1/h' (max 1 per hour)."""
        from core.tasks.celery_app import celery_app

        m3_opt = celery_app.conf.task_annotations["m3.optimize"]
        assert m3_opt["rate_limit"] == "1/h", f"m3.optimize rate_limit must be '1/h', got: {m3_opt.get('rate_limit')}"

    def test_ac4_m3_optimize_time_limit(self) -> None:
        """AC-4: m3.optimize time_limit is 86400 (24h hard limit)."""
        from core.tasks.celery_app import celery_app

        m3_opt = celery_app.conf.task_annotations["m3.optimize"]
        assert m3_opt["time_limit"] == 86400, f"m3.optimize time_limit must be 86400, got: {m3_opt.get('time_limit')}"

    def test_ac4_m3_optimize_soft_time_limit(self) -> None:
        """AC-4: m3.optimize soft_time_limit is 72000 (20h soft limit)."""
        from core.tasks.celery_app import celery_app

        m3_opt = celery_app.conf.task_annotations["m3.optimize"]
        assert m3_opt["soft_time_limit"] == 72000, (
            f"m3.optimize soft_time_limit must be 72000, " f"got: {m3_opt.get('soft_time_limit')}"
        )

    # --- m2.redteam annotations ---

    def test_ac4_m2_redteam_in_annotations(self) -> None:
        """AC-4: 'm2.redteam' key exists in task_annotations."""
        from core.tasks.celery_app import celery_app

        annotations = celery_app.conf.task_annotations
        assert "m2.redteam" in annotations, "task_annotations must contain 'm2.redteam'"

    def test_ac4_m2_redteam_time_limit(self) -> None:
        """AC-4: m2.redteam time_limit is 7200 (2h hard limit)."""
        from core.tasks.celery_app import celery_app

        m2_rt = celery_app.conf.task_annotations["m2.redteam"]
        assert m2_rt["time_limit"] == 7200, f"m2.redteam time_limit must be 7200, got: {m2_rt.get('time_limit')}"

    def test_ac4_m2_redteam_soft_time_limit(self) -> None:
        """AC-4: m2.redteam soft_time_limit is 6000 (100min soft limit)."""
        from core.tasks.celery_app import celery_app

        m2_rt = celery_app.conf.task_annotations["m2.redteam"]
        assert m2_rt["soft_time_limit"] == 6000, (
            f"m2.redteam soft_time_limit must be 6000, " f"got: {m2_rt.get('soft_time_limit')}"
        )

    # --- Soft limit < hard limit invariant ---

    def test_ac4_m3_optimize_soft_less_than_hard(self) -> None:
        """AC-4: m3.optimize soft_time_limit < time_limit (invariant)."""
        from core.tasks.celery_app import celery_app

        m3_opt = celery_app.conf.task_annotations["m3.optimize"]
        assert (
            m3_opt["soft_time_limit"] < m3_opt["time_limit"]
        ), "soft_time_limit must be less than time_limit for cleanup window"

    def test_ac4_m2_redteam_soft_less_than_hard(self) -> None:
        """AC-4: m2.redteam soft_time_limit < time_limit (invariant)."""
        from core.tasks.celery_app import celery_app

        m2_rt = celery_app.conf.task_annotations["m2.redteam"]
        assert (
            m2_rt["soft_time_limit"] < m2_rt["time_limit"]
        ), "soft_time_limit must be less than time_limit for cleanup window"


# ==============================================================================
# AC-5: Dummy Celery tasks registered and callable
# ==============================================================================


@pytest.mark.acceptance
class TestAC5DummyTasksRegistration:
    """AC-5: Dummy tasks registered and callable.

    Given: Celery configuration is complete
    When: Dummy tasks are defined
    Then: health.ping, m1.dummy, m2.dummy, m3.dummy, pipeline.dummy
          are registered and directly callable
    """

    def test_ac5_health_ping_registered(self) -> None:
        """AC-5: 'health.ping' task is registered in celery_app."""
        from core.tasks.celery_app import celery_app

        assert "health.ping" in celery_app.tasks, "'health.ping' must be registered in celery_app.tasks"

    def test_ac5_m1_dummy_registered(self) -> None:
        """AC-5: 'm1.dummy' task is registered in celery_app."""
        from core.tasks.celery_app import celery_app

        assert "m1.dummy" in celery_app.tasks, "'m1.dummy' must be registered in celery_app.tasks"

    def test_ac5_m2_dummy_registered(self) -> None:
        """AC-5: 'm2.dummy' task is registered in celery_app."""
        from core.tasks.celery_app import celery_app

        assert "m2.dummy" in celery_app.tasks, "'m2.dummy' must be registered in celery_app.tasks"

    def test_ac5_m3_dummy_registered(self) -> None:
        """AC-5: 'm3.dummy' task is registered in celery_app."""
        from core.tasks.celery_app import celery_app

        assert "m3.dummy" in celery_app.tasks, "'m3.dummy' must be registered in celery_app.tasks"

    def test_ac5_pipeline_dummy_registered(self) -> None:
        """AC-5: 'pipeline.dummy' task is registered in celery_app."""
        from core.tasks.celery_app import celery_app

        assert "pipeline.dummy" in celery_app.tasks, "'pipeline.dummy' must be registered in celery_app.tasks"

    # --- Direct invocation (.call() / direct function call) ---

    def test_ac5_health_ping_returns_pong(self) -> None:
        """AC-5: health.ping() returns 'pong' when called directly."""
        from core.tasks.celery_app import ping

        result = ping()
        assert result == "pong"

    def test_ac5_m1_dummy_direct_call(self) -> None:
        """AC-5: m1.dummy returns a valid response when called directly."""
        from core.tasks.celery_app import celery_app

        task = celery_app.tasks["m1.dummy"]
        result = task()
        assert isinstance(result, dict)
        assert "task" in result or "name" in result

    def test_ac5_m2_dummy_direct_call(self) -> None:
        """AC-5: m2.dummy returns a valid response when called directly."""
        from core.tasks.celery_app import celery_app

        task = celery_app.tasks["m2.dummy"]
        result = task()
        assert isinstance(result, dict)
        assert "task" in result or "name" in result

    def test_ac5_m3_dummy_direct_call(self) -> None:
        """AC-5: m3.dummy returns a valid response when called directly."""
        from core.tasks.celery_app import celery_app

        task = celery_app.tasks["m3.dummy"]
        result = task()
        assert isinstance(result, dict)
        assert "task" in result or "name" in result

    def test_ac5_pipeline_dummy_direct_call(self) -> None:
        """AC-5: pipeline.dummy returns a valid response when called directly."""
        from core.tasks.celery_app import celery_app

        task = celery_app.tasks["pipeline.dummy"]
        result = task()
        assert isinstance(result, dict)
        assert "task" in result or "name" in result

    # --- Dummy tasks return task name / queue info ---

    def test_ac5_m1_dummy_identifies_itself(self) -> None:
        """AC-5: m1.dummy response includes its task name or queue."""
        from core.tasks.celery_app import celery_app

        task = celery_app.tasks["m1.dummy"]
        result = task()
        result_str = str(result).lower()
        assert (
            "m1" in result_str or "generation" in result_str
        ), f"m1.dummy result should identify itself, got: {result}"

    def test_ac5_m2_dummy_identifies_itself(self) -> None:
        """AC-5: m2.dummy response includes its task name or queue."""
        from core.tasks.celery_app import celery_app

        task = celery_app.tasks["m2.dummy"]
        result = task()
        result_str = str(result).lower()
        assert (
            "m2" in result_str or "evaluation" in result_str
        ), f"m2.dummy result should identify itself, got: {result}"

    def test_ac5_m3_dummy_identifies_itself(self) -> None:
        """AC-5: m3.dummy response includes its task name or queue."""
        from core.tasks.celery_app import celery_app

        task = celery_app.tasks["m3.dummy"]
        result = task()
        result_str = str(result).lower()
        assert (
            "m3" in result_str or "optimization" in result_str
        ), f"m3.dummy result should identify itself, got: {result}"

    def test_ac5_pipeline_dummy_identifies_itself(self) -> None:
        """AC-5: pipeline.dummy response includes its task name or queue."""
        from core.tasks.celery_app import celery_app

        task = celery_app.tasks["pipeline.dummy"]
        result = task()
        result_str = str(result).lower()
        assert (
            "pipeline" in result_str or "default" in result_str
        ), f"pipeline.dummy result should identify itself, got: {result}"


# ==============================================================================
# AC-6: Docker Compose Worker service and Dockerfile.worker
# ==============================================================================


@pytest.mark.acceptance
class TestAC6DockerWorkerService:
    """AC-6: Docker Compose worker service with 4-queue subscription.

    Given: Celery Worker needs to start
    When: Docker Compose worker service starts
    Then: Worker subscribes to all 4 queues (default, generation,
          evaluation, optimization) via Dockerfile.worker CMD
    """

    def test_ac6_dockerfile_worker_exists(self) -> None:
        """AC-6: Dockerfile.worker exists in project root."""
        dockerfile = PROJECT_ROOT / "Dockerfile.worker"
        assert dockerfile.exists(), "Dockerfile.worker must exist in project root"

    def test_ac6_dockerfile_worker_cmd_has_celery(self) -> None:
        """AC-6: Dockerfile.worker CMD references celery."""
        dockerfile = PROJECT_ROOT / "Dockerfile.worker"
        content = dockerfile.read_text()
        assert "celery" in content, "Dockerfile.worker must reference celery in CMD"

    def test_ac6_dockerfile_worker_cmd_references_celery_app(self) -> None:
        """AC-6: Dockerfile.worker CMD uses 'core.tasks.celery_app'."""
        dockerfile = PROJECT_ROOT / "Dockerfile.worker"
        content = dockerfile.read_text()
        assert "core.tasks.celery_app" in content, "Dockerfile.worker CMD must reference core.tasks.celery_app"

    def test_ac6_dockerfile_worker_subscribes_default_queue(self) -> None:
        """AC-6: Dockerfile.worker CMD subscribes to 'default' queue."""
        dockerfile = PROJECT_ROOT / "Dockerfile.worker"
        content = dockerfile.read_text()
        assert "default" in content, "Dockerfile.worker must subscribe to 'default' queue"

    def test_ac6_dockerfile_worker_subscribes_generation_queue(self) -> None:
        """AC-6: Dockerfile.worker CMD subscribes to 'generation' queue."""
        dockerfile = PROJECT_ROOT / "Dockerfile.worker"
        content = dockerfile.read_text()
        assert "generation" in content, "Dockerfile.worker must subscribe to 'generation' queue"

    def test_ac6_dockerfile_worker_subscribes_evaluation_queue(self) -> None:
        """AC-6: Dockerfile.worker CMD subscribes to 'evaluation' queue."""
        dockerfile = PROJECT_ROOT / "Dockerfile.worker"
        content = dockerfile.read_text()
        assert "evaluation" in content, "Dockerfile.worker must subscribe to 'evaluation' queue"

    def test_ac6_dockerfile_worker_subscribes_optimization_queue(self) -> None:
        """AC-6: Dockerfile.worker CMD subscribes to 'optimization' queue."""
        dockerfile = PROJECT_ROOT / "Dockerfile.worker"
        content = dockerfile.read_text()
        assert "optimization" in content, "Dockerfile.worker must subscribe to 'optimization' queue"

    def test_ac6_docker_compose_has_worker_service(self) -> None:
        """AC-6: docker-compose.yml defines a 'worker' service."""
        compose_file = PROJECT_ROOT / "docker-compose.yml"
        assert compose_file.exists(), "docker-compose.yml must exist in project root"
        content = compose_file.read_text()
        assert "worker:" in content, "docker-compose.yml must define a 'worker' service"

    def test_ac6_docker_compose_worker_uses_dockerfile_worker(self) -> None:
        """AC-6: docker-compose.yml worker service uses Dockerfile.worker."""
        compose_file = PROJECT_ROOT / "docker-compose.yml"
        content = compose_file.read_text()
        assert "Dockerfile.worker" in content, "docker-compose.yml worker must use Dockerfile.worker"


# ==============================================================================
# DI Wiring Verification: celery_app export
# ==============================================================================


@pytest.mark.acceptance
class TestDIWiringCeleryApp:
    """DI wiring: celery_app properly exported from core.tasks.

    Verifies that core/tasks/__init__.py exports celery_app
    so that other modules can import via 'from core.tasks import celery_app'.
    """

    def test_di_celery_app_exported_from_core_tasks(self) -> None:
        """DI: celery_app is importable from core.tasks."""
        from core.tasks import celery_app

        assert celery_app is not None

    def test_di_celery_app_in_all(self) -> None:
        """DI: 'celery_app' is included in core.tasks.__all__."""
        import core.tasks

        assert hasattr(core.tasks, "__all__"), "core.tasks must define __all__"
        assert "celery_app" in core.tasks.__all__, "'celery_app' must be in core.tasks.__all__"

    def test_di_celery_app_is_celery_instance(self) -> None:
        """DI: core.tasks.celery_app is a Celery instance."""
        from celery import Celery

        from core.tasks import celery_app

        assert isinstance(celery_app, Celery), f"celery_app must be a Celery instance, got: {type(celery_app)}"


# ==============================================================================
# S3 path-only rule verification (fatal_implications #4)
# ==============================================================================


@pytest.mark.acceptance
class TestS3PathOnlyRule:
    """Data transfer rule: Celery tasks pass S3 file paths only.

    Verifies that celery_app.py module docstring documents the
    S3-path-only rule per fatal_implications #4.
    """

    def test_s3_rule_documented_in_module_docstring(self) -> None:
        """fatal_implications #4: S3 path-only rule documented in module docstring."""
        source_file = PROJECT_ROOT / "core" / "tasks" / "celery_app.py"
        content = source_file.read_text()

        # Check for S3 path rule documentation
        s3_keywords = ["S3", "s3", "artifact_path", "file path", "파일 경로"]
        found = any(kw in content for kw in s3_keywords)
        assert found, (
            "celery_app.py must document S3-path-only data transfer rule "
            "in module docstring or comments (fatal_implications #4)"
        )

    def test_s3_rule_mentions_no_large_data(self) -> None:
        """fatal_implications #4: Module mentions prohibition of large data transfer."""
        source_file = PROJECT_ROOT / "core" / "tasks" / "celery_app.py"
        content = source_file.read_text()

        prohibition_keywords = [
            "대용량",
            "직접 전달",
            "large data",
            "directly",
            "not pass",
        ]
        found = any(kw in content for kw in prohibition_keywords)
        assert found, "celery_app.py must mention prohibition of passing " "large data directly to Celery tasks"
