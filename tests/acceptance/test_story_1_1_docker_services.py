"""Story 1.1 Acceptance Tests: Docker Services Verification (AC-7).

Tests for AC-7 of Story 1.1: Service startup verification.
These tests require Docker to be running and are marked with @pytest.mark.docker.

All tests are in RED phase - they will fail until Story 1.1 is implemented.
"""

import subprocess
import time
from pathlib import Path

import pytest

# Project root is 2 levels up from tests/acceptance/
PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent


# ==============================================================================
# AC-7: Docker Service Startup Verification
# ==============================================================================


@pytest.mark.docker
class TestAC7DockerComposeConfig:
    """AC-7 (Part 1): docker-compose.yml is syntactically valid.

    Given: docker-compose.yml exists with 6 services defined
    When: docker compose config is executed
    Then: The configuration is valid and parseable
    """

    def test_ac7_docker_compose_config_valid(self) -> None:
        """Verify docker-compose.yml passes 'docker compose config' validation.

        Given: docker-compose.yml exists
        When: docker compose config is run
        Then: Command exits with code 0 (valid configuration)
        """
        result = subprocess.run(
            ["docker", "compose", "config", "--quiet"],
            cwd=str(PROJECT_ROOT),
            capture_output=True,
            text=True,
            timeout=30,
        )
        assert result.returncode == 0, (
            f"docker compose config failed:\n{result.stderr}"
        )

    def test_ac7_docker_compose_config_has_six_services(self) -> None:
        """Verify docker compose config outputs all 6 services.

        Given: docker-compose.yml exists
        When: docker compose config is run
        Then: Output contains api, streamlit, worker, postgres, redis, minio services
        """
        result = subprocess.run(
            ["docker", "compose", "config", "--services"],
            cwd=str(PROJECT_ROOT),
            capture_output=True,
            text=True,
            timeout=30,
        )
        assert result.returncode == 0, (
            f"docker compose config --services failed:\n{result.stderr}"
        )
        services = result.stdout.strip().split("\n")
        expected_services = {"api", "streamlit", "worker", "postgres", "redis", "minio"}
        actual_services = set(services)
        assert expected_services == actual_services, (
            f"Expected services {expected_services}, got {actual_services}"
        )


@pytest.mark.docker
class TestAC7ServiceStartup:
    """AC-7 (Part 2): All services start successfully with docker compose up.

    Given: docker-compose.yml and all Dockerfiles exist
    When: docker compose up is executed
    Then: All services start and become healthy

    NOTE: These tests require Docker daemon and may take significant time.
    They build images and start containers.
    """

    @pytest.fixture(scope="class")
    def docker_compose_up(self):
        """Start all services via docker compose up.

        This fixture:
        1. Ensures .env file exists (copies from .env.example if needed)
        2. Builds and starts all services
        3. Waits for services to be ready
        4. Yields for tests to run
        5. Tears down all services
        """
        env_file = PROJECT_ROOT / ".env"
        env_example = PROJECT_ROOT / ".env.example"

        # Copy .env.example to .env if .env doesn't exist
        if not env_file.is_file():
            assert env_example.is_file(), ".env.example must exist"
            env_file.write_text(env_example.read_text(encoding="utf-8"), encoding="utf-8")

        try:
            # Build and start services
            build_result = subprocess.run(
                ["docker", "compose", "build"],
                cwd=str(PROJECT_ROOT),
                capture_output=True,
                text=True,
                timeout=300,  # 5 min build timeout
            )
            assert build_result.returncode == 0, (
                f"docker compose build failed:\n{build_result.stderr}"
            )

            up_result = subprocess.run(
                ["docker", "compose", "up", "-d"],
                cwd=str(PROJECT_ROOT),
                capture_output=True,
                text=True,
                timeout=120,
            )
            assert up_result.returncode == 0, (
                f"docker compose up failed:\n{up_result.stderr}"
            )

            # Wait for services to stabilize
            time.sleep(15)

            yield

        finally:
            # Teardown: stop and remove containers
            subprocess.run(
                ["docker", "compose", "down", "-v", "--remove-orphans"],
                cwd=str(PROJECT_ROOT),
                capture_output=True,
                text=True,
                timeout=60,
            )

    def test_ac7_all_containers_running(self, docker_compose_up) -> None:
        """Verify all 6 containers are in 'running' state.

        Given: docker compose up has been executed
        When: docker compose ps is checked
        Then: All 6 services show 'running' status
        """
        result = subprocess.run(
            ["docker", "compose", "ps", "--format", "{{.Service}} {{.State}}"],
            cwd=str(PROJECT_ROOT),
            capture_output=True,
            text=True,
            timeout=30,
        )
        assert result.returncode == 0

        lines = result.stdout.strip().split("\n")
        service_states = {}
        for line in lines:
            parts = line.strip().split()
            if len(parts) >= 2:
                service_states[parts[0]] = parts[1]

        expected_services = ["api", "streamlit", "worker", "postgres", "redis", "minio"]
        for service in expected_services:
            assert service in service_states, (
                f"Service '{service}' not found in running containers"
            )
            assert service_states[service].lower() == "running", (
                f"Service '{service}' is not running: {service_states[service]}"
            )

    def test_ac7_fastapi_health_endpoint(self, docker_compose_up) -> None:
        """Verify FastAPI /health endpoint responds with {"status": "ok"}.

        Given: API service is running on port 8000
        When: GET /health is called
        Then: Response is {"status": "ok"}
        """
        result = subprocess.run(
            ["curl", "-sf", "http://localhost:8000/health"],
            capture_output=True,
            text=True,
            timeout=10,
        )
        assert result.returncode == 0, "FastAPI health endpoint did not respond"
        assert '"status"' in result.stdout
        assert '"ok"' in result.stdout

    def test_ac7_streamlit_responds(self, docker_compose_up) -> None:
        """Verify Streamlit service responds on port 8501.

        Given: Streamlit service is running on port 8501
        When: HTTP request is sent
        Then: Response status code is 200
        """
        result = subprocess.run(
            [
                "curl",
                "-sf",
                "-o",
                "/dev/null",
                "-w",
                "%{http_code}",
                "http://localhost:8501",
            ],
            capture_output=True,
            text=True,
            timeout=10,
        )
        assert result.stdout.strip() == "200", (
            f"Streamlit responded with {result.stdout.strip()}, expected 200"
        )

    def test_ac7_postgres_accepting_connections(self, docker_compose_up) -> None:
        """Verify PostgreSQL is accepting connections.

        Given: PostgreSQL service is running
        When: pg_isready is executed
        Then: PostgreSQL reports 'accepting connections'
        """
        result = subprocess.run(
            [
                "docker",
                "compose",
                "exec",
                "-T",
                "postgres",
                "pg_isready",
                "-U",
                "tips_arf2",
            ],
            cwd=str(PROJECT_ROOT),
            capture_output=True,
            text=True,
            timeout=10,
        )
        assert result.returncode == 0, (
            f"PostgreSQL not ready: {result.stderr}"
        )

    def test_ac7_redis_responds_to_ping(self, docker_compose_up) -> None:
        """Verify Redis responds to PING command.

        Given: Redis service is running
        When: redis-cli ping is executed
        Then: Redis responds with PONG
        """
        result = subprocess.run(
            [
                "docker",
                "compose",
                "exec",
                "-T",
                "redis",
                "redis-cli",
                "ping",
            ],
            cwd=str(PROJECT_ROOT),
            capture_output=True,
            text=True,
            timeout=10,
        )
        assert result.returncode == 0
        assert "PONG" in result.stdout

    def test_ac7_minio_health_live(self, docker_compose_up) -> None:
        """Verify MinIO health endpoint responds.

        Given: MinIO service is running on port 9000
        When: Health endpoint is checked
        Then: Response indicates healthy
        """
        result = subprocess.run(
            [
                "curl",
                "-sf",
                "-o",
                "/dev/null",
                "-w",
                "%{http_code}",
                "http://localhost:9000/minio/health/live",
            ],
            capture_output=True,
            text=True,
            timeout=10,
        )
        assert result.stdout.strip() == "200", (
            f"MinIO health responded with {result.stdout.strip()}, expected 200"
        )

    def test_ac7_celery_worker_ready(self, docker_compose_up) -> None:
        """Verify Celery worker is ready to process tasks.

        Given: Worker service is running
        When: Worker logs are checked
        Then: Logs contain 'ready' message indicating worker started
        """
        result = subprocess.run(
            ["docker", "compose", "logs", "worker"],
            cwd=str(PROJECT_ROOT),
            capture_output=True,
            text=True,
            timeout=10,
        )
        assert result.returncode == 0
        output = result.stdout.lower() + result.stderr.lower()
        assert "ready" in output, (
            "Celery worker logs do not contain 'ready' message"
        )

    def test_ac7_celery_dummy_task_executes(self, docker_compose_up) -> None:
        """Verify Celery worker can execute the health.ping dummy task.

        Given: Worker service is running and connected to Redis
        When: health.ping task is sent and result is awaited
        Then: Task returns 'pong'
        """
        result = subprocess.run(
            [
                "docker",
                "compose",
                "exec",
                "-T",
                "api",
                "python",
                "-c",
                (
                    "from core.tasks.celery_app import ping; "
                    "r = ping.delay(); "
                    "print(r.get(timeout=30))"
                ),
            ],
            cwd=str(PROJECT_ROOT),
            capture_output=True,
            text=True,
            timeout=60,
        )
        assert result.returncode == 0, (
            f"Celery task execution failed:\n{result.stderr}"
        )
        assert "pong" in result.stdout, (
            f"Expected 'pong' in output, got: {result.stdout}"
        )
