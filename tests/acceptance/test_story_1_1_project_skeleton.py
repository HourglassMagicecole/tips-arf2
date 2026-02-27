"""Story 1.1 Acceptance Tests: Project Skeleton & Development Environment.

Tests for AC-1 through AC-6 of Story 1.1.
These tests verify the static project structure, configuration files,
and file contents that comprise the project skeleton.

All tests are in RED phase - they will fail until Story 1.1 is implemented.
"""

from pathlib import Path

import pytest

# Project root is 2 levels up from tests/acceptance/
PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent


# ==============================================================================
# AC-1: Directory Structure
# ==============================================================================


class TestAC1DirectoryStructure:
    """AC-1: Architecture document directory structure is created.

    Given: An empty project directory exists
    When: Initial project setup is performed
    Then: Directory structure (app/, core/, modules/, frontend/, tests/) is created
    """

    # --- app/ layer ---

    def test_ac1_app_directory_exists(self) -> None:
        """Verify app/ directory exists."""
        assert (PROJECT_ROOT / "app").is_dir(), "app/ directory must exist"

    def test_ac1_app_init_exists(self) -> None:
        """Verify app/__init__.py exists (Python package)."""
        assert (PROJECT_ROOT / "app" / "__init__.py").is_file()

    def test_ac1_app_api_directory_exists(self) -> None:
        """Verify app/api/ directory exists."""
        assert (PROJECT_ROOT / "app" / "api").is_dir()

    def test_ac1_app_api_v1_directory_exists(self) -> None:
        """Verify app/api/v1/ directory exists."""
        assert (PROJECT_ROOT / "app" / "api" / "v1").is_dir()

    # --- core/ layer ---

    def test_ac1_core_directory_exists(self) -> None:
        """Verify core/ directory exists."""
        assert (PROJECT_ROOT / "core").is_dir(), "core/ directory must exist"

    def test_ac1_core_init_exists(self) -> None:
        """Verify core/__init__.py exists (Python package)."""
        assert (PROJECT_ROOT / "core" / "__init__.py").is_file()

    def test_ac1_core_schemas_directory_exists(self) -> None:
        """Verify core/schemas/ directory exists."""
        assert (PROJECT_ROOT / "core" / "schemas").is_dir()

    def test_ac1_core_models_directory_exists(self) -> None:
        """Verify core/models/ directory exists."""
        assert (PROJECT_ROOT / "core" / "models").is_dir()

    def test_ac1_core_adapters_directory_exists(self) -> None:
        """Verify core/adapters/ directory exists."""
        assert (PROJECT_ROOT / "core" / "adapters").is_dir()

    def test_ac1_core_tasks_directory_exists(self) -> None:
        """Verify core/tasks/ directory exists."""
        assert (PROJECT_ROOT / "core" / "tasks").is_dir()

    def test_ac1_core_middleware_directory_exists(self) -> None:
        """Verify core/middleware/ directory exists."""
        assert (PROJECT_ROOT / "core" / "middleware").is_dir()

    # --- modules/ layer ---

    def test_ac1_modules_directory_exists(self) -> None:
        """Verify modules/ directory exists."""
        assert (PROJECT_ROOT / "modules").is_dir(), "modules/ directory must exist"

    def test_ac1_modules_init_exists(self) -> None:
        """Verify modules/__init__.py exists (Python package)."""
        assert (PROJECT_ROOT / "modules" / "__init__.py").is_file()

    def test_ac1_modules_m1_directory_exists(self) -> None:
        """Verify modules/m1/ directory exists."""
        assert (PROJECT_ROOT / "modules" / "m1").is_dir()

    def test_ac1_modules_m2_directory_exists(self) -> None:
        """Verify modules/m2/ directory exists."""
        assert (PROJECT_ROOT / "modules" / "m2").is_dir()

    def test_ac1_modules_m3_directory_exists(self) -> None:
        """Verify modules/m3/ directory exists."""
        assert (PROJECT_ROOT / "modules" / "m3").is_dir()

    # --- frontend/ layer ---

    def test_ac1_frontend_directory_exists(self) -> None:
        """Verify frontend/ directory exists."""
        assert (PROJECT_ROOT / "frontend").is_dir(), "frontend/ directory must exist"

    def test_ac1_frontend_pages_directory_exists(self) -> None:
        """Verify frontend/pages/ directory exists."""
        assert (PROJECT_ROOT / "frontend" / "pages").is_dir()

    def test_ac1_frontend_components_directory_exists(self) -> None:
        """Verify frontend/components/ directory exists."""
        assert (PROJECT_ROOT / "frontend" / "components").is_dir()

    # --- tests/ layer ---

    def test_ac1_tests_directory_exists(self) -> None:
        """Verify tests/ directory exists."""
        assert (PROJECT_ROOT / "tests").is_dir(), "tests/ directory must exist"

    def test_ac1_tests_unit_directory_exists(self) -> None:
        """Verify tests/unit/ directory exists."""
        assert (PROJECT_ROOT / "tests" / "unit").is_dir()

    def test_ac1_tests_unit_core_directory_exists(self) -> None:
        """Verify tests/unit/core/ directory exists."""
        assert (PROJECT_ROOT / "tests" / "unit" / "core").is_dir()

    def test_ac1_tests_unit_modules_directory_exists(self) -> None:
        """Verify tests/unit/modules/ directory exists."""
        assert (PROJECT_ROOT / "tests" / "unit" / "modules").is_dir()

    def test_ac1_tests_integration_directory_exists(self) -> None:
        """Verify tests/integration/ directory exists."""
        assert (PROJECT_ROOT / "tests" / "integration").is_dir()

    def test_ac1_tests_acceptance_directory_exists(self) -> None:
        """Verify tests/acceptance/ directory exists."""
        assert (PROJECT_ROOT / "tests" / "acceptance").is_dir()

    def test_ac1_tests_e2e_directory_exists(self) -> None:
        """Verify tests/e2e/ directory exists."""
        assert (PROJECT_ROOT / "tests" / "e2e").is_dir()

    # --- scripts/ ---

    def test_ac1_scripts_directory_exists(self) -> None:
        """Verify scripts/ directory exists."""
        assert (PROJECT_ROOT / "scripts").is_dir(), "scripts/ directory must exist"

    # --- alembic/ ---

    def test_ac1_alembic_directory_exists(self) -> None:
        """Verify alembic/ directory exists."""
        assert (PROJECT_ROOT / "alembic").is_dir(), "alembic/ directory must exist"

    def test_ac1_alembic_versions_directory_exists(self) -> None:
        """Verify alembic/versions/ directory exists."""
        assert (PROJECT_ROOT / "alembic" / "versions").is_dir()

    # --- __init__.py files for Python packages ---

    @pytest.mark.parametrize(
        "package_path",
        [
            "app/__init__.py",
            "app/api/__init__.py",
            "app/api/v1/__init__.py",
            "core/__init__.py",
            "core/schemas/__init__.py",
            "core/models/__init__.py",
            "core/adapters/__init__.py",
            "core/tasks/__init__.py",
            "core/middleware/__init__.py",
            "modules/__init__.py",
            "modules/m1/__init__.py",
            "modules/m2/__init__.py",
            "modules/m3/__init__.py",
            "tests/__init__.py",
            "tests/unit/__init__.py",
            "tests/unit/core/__init__.py",
            "tests/unit/modules/__init__.py",
            "tests/integration/__init__.py",
        ],
    )
    def test_ac1_python_package_init_files(self, package_path: str) -> None:
        """Verify all Python package directories have __init__.py."""
        assert (PROJECT_ROOT / package_path).is_file(), (
            f"{package_path} must exist for Python package recognition"
        )

    def test_ac1_tests_conftest_exists(self) -> None:
        """Verify tests/conftest.py exists (common fixtures file)."""
        assert (PROJECT_ROOT / "tests" / "conftest.py").is_file()


# ==============================================================================
# AC-2: pyproject.toml Configuration
# ==============================================================================


class TestAC2PyprojectToml:
    """AC-2: pyproject.toml contains project metadata, linter, formatter, test settings.

    Given: An empty project directory exists
    When: Initial project setup is performed
    Then: pyproject.toml contains project metadata, ruff, black, pytest settings
    """

    @pytest.fixture()
    def pyproject_content(self) -> str:
        """Read pyproject.toml content."""
        path = PROJECT_ROOT / "pyproject.toml"
        assert path.is_file(), "pyproject.toml must exist"
        return path.read_text(encoding="utf-8")

    def test_ac2_pyproject_exists(self) -> None:
        """Verify pyproject.toml exists at project root."""
        assert (PROJECT_ROOT / "pyproject.toml").is_file()

    def test_ac2_project_name(self, pyproject_content: str) -> None:
        """Verify project name is set to 'tips-arf2'."""
        assert 'name = "tips-arf2"' in pyproject_content

    def test_ac2_project_version(self, pyproject_content: str) -> None:
        """Verify project version is specified."""
        assert 'version = "0.1.0"' in pyproject_content

    def test_ac2_requires_python(self, pyproject_content: str) -> None:
        """Verify Python version requirement is >=3.10."""
        assert 'requires-python = ">=3.10"' in pyproject_content

    def test_ac2_ruff_config_exists(self, pyproject_content: str) -> None:
        """Verify ruff linter configuration section exists."""
        assert "[tool.ruff]" in pyproject_content

    def test_ac2_ruff_target_version(self, pyproject_content: str) -> None:
        """Verify ruff targets Python 3.10."""
        assert 'target-version = "py310"' in pyproject_content

    def test_ac2_ruff_line_length(self, pyproject_content: str) -> None:
        """Verify ruff line length is 120."""
        assert "line-length = 120" in pyproject_content

    def test_ac2_ruff_isort_config(self, pyproject_content: str) -> None:
        """Verify ruff isort known-first-party includes app, core, modules."""
        assert "[tool.ruff.isort]" in pyproject_content
        assert "known-first-party" in pyproject_content

    def test_ac2_black_config_exists(self, pyproject_content: str) -> None:
        """Verify black formatter configuration section exists."""
        assert "[tool.black]" in pyproject_content

    def test_ac2_black_line_length(self, pyproject_content: str) -> None:
        """Verify black line length is 120."""
        # Verify [tool.black] section exists and contains line-length = 120
        assert "[tool.black]" in pyproject_content
        # Extract [tool.black] section and verify line-length value
        black_section_start = pyproject_content.index("[tool.black]")
        black_section = pyproject_content[black_section_start:]
        # Find next section or end of file
        next_section_idx = black_section.find("\n[", 1)
        if next_section_idx != -1:
            black_section = black_section[:next_section_idx]
        assert "line-length = 120" in black_section, (
            "[tool.black] section must contain 'line-length = 120'"
        )

    def test_ac2_pytest_config_exists(self, pyproject_content: str) -> None:
        """Verify pytest configuration section exists."""
        assert "[tool.pytest.ini_options]" in pyproject_content

    def test_ac2_pytest_testpaths(self, pyproject_content: str) -> None:
        """Verify pytest testpaths includes 'tests'."""
        assert 'testpaths = ["tests"]' in pyproject_content

    def test_ac2_pytest_asyncio_mode(self, pyproject_content: str) -> None:
        """Verify pytest-asyncio mode is set to 'auto'."""
        assert 'asyncio_mode = "auto"' in pyproject_content

    def test_ac2_coverage_config_exists(self, pyproject_content: str) -> None:
        """Verify coverage configuration section exists."""
        assert "[tool.coverage.run]" in pyproject_content
        assert "[tool.coverage.report]" in pyproject_content

    def test_ac2_coverage_source(self, pyproject_content: str) -> None:
        """Verify coverage source includes app, core, modules."""
        assert 'source = ["app", "core", "modules"]' in pyproject_content

    def test_ac2_coverage_fail_under(self, pyproject_content: str) -> None:
        """Verify coverage fail_under is 80%."""
        assert "fail_under = 80" in pyproject_content


# ==============================================================================
# AC-3: requirements.txt Core Dependencies
# ==============================================================================


class TestAC3RequirementsTxt:
    """AC-3: requirements.txt contains core dependencies.

    Given: An empty project directory exists
    When: Initial project setup is performed
    Then: requirements.txt lists all core dependencies
    """

    @pytest.fixture()
    def requirements_content(self) -> str:
        """Read requirements.txt content."""
        path = PROJECT_ROOT / "requirements.txt"
        assert path.is_file(), "requirements.txt must exist"
        return path.read_text(encoding="utf-8")

    def test_ac3_requirements_exists(self) -> None:
        """Verify requirements.txt exists at project root."""
        assert (PROJECT_ROOT / "requirements.txt").is_file()

    @pytest.mark.parametrize(
        "package",
        [
            "fastapi",
            "uvicorn",
            "celery",
            "redis",
            "sqlalchemy",
            "asyncpg",
            "boto3",
            "pydantic",
            "pydantic-settings",
            "structlog",
            "alembic",
        ],
    )
    def test_ac3_core_dependency_present(
        self, requirements_content: str, package: str
    ) -> None:
        """Verify each core dependency is listed in requirements.txt."""
        # Case-insensitive check; package names can use - or _
        content_lower = requirements_content.lower()
        package_lower = package.lower()
        # Handle both hyphen and underscore variants
        package_underscore = package_lower.replace("-", "_")
        package_hyphen = package_lower.replace("_", "-")
        assert (
            package_lower in content_lower
            or package_underscore in content_lower
            or package_hyphen in content_lower
        ), f"Package '{package}' must be listed in requirements.txt"

    @pytest.mark.parametrize(
        "package",
        [
            "pytest",
            "pytest-asyncio",
            "pytest-cov",
            "ruff",
            "black",
        ],
    )
    def test_ac3_dev_dependency_present(
        self, requirements_content: str, package: str
    ) -> None:
        """Verify dev/test dependencies are listed in requirements.txt."""
        content_lower = requirements_content.lower()
        package_lower = package.lower()
        package_underscore = package_lower.replace("-", "_")
        package_hyphen = package_lower.replace("_", "-")
        assert (
            package_lower in content_lower
            or package_underscore in content_lower
            or package_hyphen in content_lower
        ), f"Dev package '{package}' must be listed in requirements.txt"

    @pytest.mark.parametrize(
        "package,version",
        [
            ("autorag", "0.3.21"),
            ("ragas", "0.4.3"),
        ],
    )
    def test_ac3_pinned_external_library_version(
        self, requirements_content: str, package: str, version: str
    ) -> None:
        """Verify external libraries have pinned versions."""
        content_lower = requirements_content.lower()
        assert f"{package}=={version}" in content_lower, (
            f"Package '{package}' must be pinned to version {version}"
        )

    @pytest.mark.parametrize(
        "package",
        [
            "httpx",
            "pandas",
            "streamlit",
            "plotly",
        ],
    )
    def test_ac3_additional_dependency_present(
        self, requirements_content: str, package: str
    ) -> None:
        """Verify additional dependencies are listed."""
        content_lower = requirements_content.lower()
        assert package in content_lower, (
            f"Package '{package}' must be listed in requirements.txt"
        )


# ==============================================================================
# AC-4: .env.example Environment Variables
# ==============================================================================


class TestAC4EnvExample:
    """AC-4: .env.example contains all environment variable templates.

    Given: An empty project directory exists
    When: Initial project setup is performed
    Then: .env.example contains all environment variable templates
          (DATABASE_URL, REDIS_URL, S3, LLM API keys, CORS, etc.)
    """

    @pytest.fixture()
    def env_example_content(self) -> str:
        """Read .env.example content."""
        path = PROJECT_ROOT / ".env.example"
        assert path.is_file(), ".env.example must exist"
        return path.read_text(encoding="utf-8")

    def test_ac4_env_example_exists(self) -> None:
        """Verify .env.example exists at project root."""
        assert (PROJECT_ROOT / ".env.example").is_file()

    @pytest.mark.parametrize(
        "env_var",
        [
            "DATABASE_URL",
            "REDIS_URL",
            "S3_ENDPOINT_URL",
            "S3_ACCESS_KEY",
            "S3_SECRET_KEY",
            "S3_BUCKET_NAME",
            "OPENAI_API_KEY",
            "ANTHROPIC_API_KEY",
            "PROMPTFOO_PATH",
            "PROMPTFOO_TIMEOUT",
            "COST_LIMIT_PER_RUN_USD",
            "LOG_LEVEL",
            "CORS_ORIGINS",
        ],
    )
    def test_ac4_env_variable_present(
        self, env_example_content: str, env_var: str
    ) -> None:
        """Verify each environment variable key is present in .env.example."""
        assert env_var in env_example_content, (
            f"Environment variable '{env_var}' must be defined in .env.example"
        )

    def test_ac4_database_url_has_asyncpg(self, env_example_content: str) -> None:
        """Verify DATABASE_URL uses asyncpg driver."""
        assert "postgresql+asyncpg://" in env_example_content, (
            "DATABASE_URL must use postgresql+asyncpg:// driver"
        )


# ==============================================================================
# AC-5: Docker Compose Service Definitions
# ==============================================================================


class TestAC5DockerCompose:
    """AC-5: docker-compose.yml defines 6 services.

    Given: An empty project directory exists
    When: Initial project setup is performed
    Then: docker-compose.yml defines FastAPI, Streamlit, Celery Worker,
          PostgreSQL, Redis, MinIO services
    """

    @pytest.fixture()
    def compose_content(self) -> str:
        """Read docker-compose.yml content."""
        path = PROJECT_ROOT / "docker-compose.yml"
        assert path.is_file(), "docker-compose.yml must exist"
        return path.read_text(encoding="utf-8")

    def test_ac5_docker_compose_exists(self) -> None:
        """Verify docker-compose.yml exists at project root."""
        assert (PROJECT_ROOT / "docker-compose.yml").is_file()

    @pytest.mark.parametrize(
        "service_name",
        [
            "api",
            "streamlit",
            "worker",
            "postgres",
            "redis",
            "minio",
        ],
    )
    def test_ac5_service_defined(
        self, compose_content: str, service_name: str
    ) -> None:
        """Verify each of the 6 services is defined in docker-compose.yml."""
        # Service definitions appear as "  <service_name>:" under "services:"
        assert f"{service_name}:" in compose_content, (
            f"Service '{service_name}' must be defined in docker-compose.yml"
        )

    def test_ac5_api_service_port(self, compose_content: str) -> None:
        """Verify API service exposes port 8000."""
        assert "8000:8000" in compose_content

    def test_ac5_streamlit_service_port(self, compose_content: str) -> None:
        """Verify Streamlit service exposes port 8501."""
        assert "8501:8501" in compose_content

    def test_ac5_postgres_service_port(self, compose_content: str) -> None:
        """Verify PostgreSQL service exposes port 5432."""
        assert "5432:5432" in compose_content

    def test_ac5_redis_service_port(self, compose_content: str) -> None:
        """Verify Redis service exposes port 6379."""
        assert "6379:6379" in compose_content

    def test_ac5_minio_service_ports(self, compose_content: str) -> None:
        """Verify MinIO service exposes ports 9000 and 9001."""
        assert "9000:9000" in compose_content
        assert "9001:9001" in compose_content

    def test_ac5_postgres_image(self, compose_content: str) -> None:
        """Verify PostgreSQL uses postgres:16-alpine image."""
        assert "postgres:16-alpine" in compose_content

    def test_ac5_redis_image(self, compose_content: str) -> None:
        """Verify Redis uses redis:7-alpine image."""
        assert "redis:7-alpine" in compose_content

    def test_ac5_minio_image(self, compose_content: str) -> None:
        """Verify MinIO uses minio/minio image."""
        assert "minio/minio" in compose_content

    def test_ac5_postgres_healthcheck(self, compose_content: str) -> None:
        """Verify PostgreSQL has a healthcheck defined."""
        assert "pg_isready" in compose_content

    def test_ac5_redis_healthcheck(self, compose_content: str) -> None:
        """Verify Redis has a healthcheck defined."""
        assert "redis-cli" in compose_content

    def test_ac5_volumes_defined(self, compose_content: str) -> None:
        """Verify named volumes are defined for persistent data."""
        assert "postgres_data" in compose_content
        assert "redis_data" in compose_content
        assert "minio_data" in compose_content

    def test_ac5_api_depends_on_postgres(self, compose_content: str) -> None:
        """Verify API service depends on postgres."""
        # The compose file should show dependency relationship
        assert "postgres" in compose_content
        assert "depends_on" in compose_content


# ==============================================================================
# AC-6: Dockerfile Creation
# ==============================================================================


class TestAC6Dockerfiles:
    """AC-6: Three Dockerfiles are created.

    Given: An empty project directory exists
    When: Initial project setup is performed
    Then: Dockerfile (multi-stage), Dockerfile.streamlit, Dockerfile.worker are created
    """

    def test_ac6_dockerfile_exists(self) -> None:
        """Verify Dockerfile exists at project root."""
        assert (PROJECT_ROOT / "Dockerfile").is_file()

    def test_ac6_dockerfile_streamlit_exists(self) -> None:
        """Verify Dockerfile.streamlit exists at project root."""
        assert (PROJECT_ROOT / "Dockerfile.streamlit").is_file()

    def test_ac6_dockerfile_worker_exists(self) -> None:
        """Verify Dockerfile.worker exists at project root."""
        assert (PROJECT_ROOT / "Dockerfile.worker").is_file()

    def test_ac6_dockerfile_multi_stage(self) -> None:
        """Verify Dockerfile uses multi-stage build with Node.js."""
        content = (PROJECT_ROOT / "Dockerfile").read_text(encoding="utf-8")
        assert "FROM node:" in content, "Dockerfile must have Node.js stage"
        assert "FROM python:" in content, "Dockerfile must have Python stage"
        assert "COPY --from=" in content, (
            "Dockerfile must copy from Node.js stage (multi-stage)"
        )

    def test_ac6_dockerfile_promptfoo_install(self) -> None:
        """Verify Dockerfile installs promptfoo."""
        content = (PROJECT_ROOT / "Dockerfile").read_text(encoding="utf-8")
        assert "promptfoo" in content, "Dockerfile must install promptfoo"

    def test_ac6_dockerfile_fastapi_cmd(self) -> None:
        """Verify Dockerfile CMD runs uvicorn for FastAPI."""
        content = (PROJECT_ROOT / "Dockerfile").read_text(encoding="utf-8")
        assert "uvicorn" in content, "Dockerfile CMD must run uvicorn"
        assert "app.main:app" in content

    def test_ac6_dockerfile_streamlit_cmd(self) -> None:
        """Verify Dockerfile.streamlit CMD runs streamlit."""
        content = (PROJECT_ROOT / "Dockerfile.streamlit").read_text(encoding="utf-8")
        assert "streamlit" in content
        assert "frontend/app.py" in content

    def test_ac6_dockerfile_worker_celery_cmd(self) -> None:
        """Verify Dockerfile.worker CMD runs celery worker."""
        content = (PROJECT_ROOT / "Dockerfile.worker").read_text(encoding="utf-8")
        assert "celery" in content
        assert "core.tasks.celery_app" in content

    def test_ac6_dockerfile_worker_multi_stage(self) -> None:
        """Verify Dockerfile.worker uses multi-stage build with Node.js."""
        content = (PROJECT_ROOT / "Dockerfile.worker").read_text(encoding="utf-8")
        assert "FROM node:" in content, "Dockerfile.worker must have Node.js stage"
        assert "COPY --from=" in content

    def test_ac6_dockerfile_streamlit_no_nodejs(self) -> None:
        """Verify Dockerfile.streamlit does NOT use Node.js (single-stage)."""
        content = (PROJECT_ROOT / "Dockerfile.streamlit").read_text(encoding="utf-8")
        assert "FROM node:" not in content, (
            "Dockerfile.streamlit should not have Node.js stage"
        )


# ==============================================================================
# Alembic Files (Part of AC-1 directory structure)
# ==============================================================================


class TestAlembicFiles:
    """Verify alembic configuration files exist.

    These are part of AC-1 (directory structure) but validated
    separately for clarity.
    """

    def test_alembic_ini_exists(self) -> None:
        """Verify alembic.ini exists at project root."""
        assert (PROJECT_ROOT / "alembic.ini").is_file()

    def test_alembic_env_py_exists(self) -> None:
        """Verify alembic/env.py exists."""
        assert (PROJECT_ROOT / "alembic" / "env.py").is_file()

    def test_alembic_ini_script_location(self) -> None:
        """Verify alembic.ini points to alembic directory."""
        content = (PROJECT_ROOT / "alembic.ini").read_text(encoding="utf-8")
        assert "script_location = alembic" in content


# ==============================================================================
# Stub Files (Part of AC-1, ensuring stubs are placed correctly)
# ==============================================================================


class TestStubFiles:
    """Verify essential stub files exist at correct locations.

    These are the minimum stub files required by Story 1.1
    to enable docker compose up.
    """

    def test_app_main_py_exists(self) -> None:
        """Verify app/main.py exists (minimal FastAPI app)."""
        assert (PROJECT_ROOT / "app" / "main.py").is_file()

    def test_frontend_app_py_exists(self) -> None:
        """Verify frontend/app.py exists (minimal Streamlit app)."""
        assert (PROJECT_ROOT / "frontend" / "app.py").is_file()

    def test_celery_app_py_exists(self) -> None:
        """Verify core/tasks/celery_app.py exists (minimal Celery instance)."""
        assert (PROJECT_ROOT / "core" / "tasks" / "celery_app.py").is_file()

    @pytest.mark.parametrize(
        "stub_path",
        [
            "app/error_handlers.py",
            "app/dependencies.py",
            "app/api/v1/transfer.py",
            "app/api/v1/pipeline.py",
            "app/api/v1/m1.py",
            "app/api/v1/m2.py",
            "app/api/v1/m3.py",
            "app/api/v1/settings.py",
            "app/api/router.py",
            "core/config.py",
            "core/exceptions.py",
            "core/logging.py",
            "core/database.py",
            "tests/conftest.py",
        ],
    )
    def test_stub_file_exists(self, stub_path: str) -> None:
        """Verify each stub file is placed at the correct location."""
        assert (PROJECT_ROOT / stub_path).is_file(), (
            f"Stub file '{stub_path}' must exist"
        )

    def test_gitignore_exists(self) -> None:
        """Verify .gitignore exists at project root."""
        assert (PROJECT_ROOT / ".gitignore").is_file()


# ==============================================================================
# DI Wiring Verification (FastAPI app instance)
# ==============================================================================


class TestDIWiringVerification:
    """Verify that FastAPI app instance is properly configured.

    This checks that app/main.py creates a valid FastAPI application
    with the expected configuration.
    """

    def test_app_main_imports_fastapi(self) -> None:
        """Verify app/main.py imports FastAPI."""
        content = (PROJECT_ROOT / "app" / "main.py").read_text(encoding="utf-8")
        assert "from fastapi import FastAPI" in content

    def test_app_main_creates_app_instance(self) -> None:
        """Verify app/main.py creates an 'app' variable (FastAPI instance)."""
        content = (PROJECT_ROOT / "app" / "main.py").read_text(encoding="utf-8")
        assert "app = FastAPI(" in content

    def test_app_main_has_health_endpoint(self) -> None:
        """Verify app/main.py defines a /health endpoint."""
        content = (PROJECT_ROOT / "app" / "main.py").read_text(encoding="utf-8")
        assert '/health' in content

    def test_app_main_health_returns_ok(self) -> None:
        """Verify health endpoint returns status ok."""
        content = (PROJECT_ROOT / "app" / "main.py").read_text(encoding="utf-8")
        assert '"ok"' in content or "'ok'" in content

    def test_celery_app_imports_celery(self) -> None:
        """Verify core/tasks/celery_app.py imports Celery."""
        content = (PROJECT_ROOT / "core" / "tasks" / "celery_app.py").read_text(
            encoding="utf-8"
        )
        assert "from celery import Celery" in content

    def test_celery_app_creates_instance(self) -> None:
        """Verify core/tasks/celery_app.py creates a celery_app variable."""
        content = (PROJECT_ROOT / "core" / "tasks" / "celery_app.py").read_text(
            encoding="utf-8"
        )
        assert "celery_app = Celery(" in content

    def test_celery_app_has_ping_task(self) -> None:
        """Verify core/tasks/celery_app.py defines a health.ping task."""
        content = (PROJECT_ROOT / "core" / "tasks" / "celery_app.py").read_text(
            encoding="utf-8"
        )
        assert "health.ping" in content
