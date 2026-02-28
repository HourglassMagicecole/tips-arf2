# Epic 1 Requirements Traceability Report

> Generated: 2026-02-28
> Scope: Epic 1 — Project Setup & Core Infrastructure (Stories 1.1 ~ 1.8)
> Total ACs: 47 | Covered: 47 | FULL: 44 | PARTIAL: 3 | NONE: 0

---

## Gate Decision: PASS

| Criteria | Target | Actual | Result |
|----------|--------|--------|--------|
| P0 AC Coverage (FULL+PARTIAL) | 100% | 100% (47/47) | PASS |
| Overall FULL Coverage | >= 80% | 93.6% (44/47) | PASS |
| NONE Coverage | 0 | 0 | PASS |

**Rationale**: All 47 ACs have test coverage (FULL or PARTIAL). The 3 PARTIAL ACs are all Docker-dependent (Story 1.1 AC-5/6/7 and Story 1.7 AC-6) where full runtime verification requires Docker execution. Static/structural tests exist for all of them. Overall FULL coverage is 93.6%, exceeding the 80% threshold.

---

## Summary by Story

| Story | ACs | FULL | PARTIAL | NONE | Coverage |
|-------|-----|------|---------|------|----------|
| 1.1 Project Skeleton | 7 | 4 | 3 | 0 | 100% |
| 1.2 Settings & FastAPI | 5 | 5 | 0 | 0 | 100% |
| 1.3 Exceptions & Logging | 3 | 3 | 0 | 0 | 100% |
| 1.4 Internal Schemas | 6 | 6 | 0 | 0 | 100% |
| 1.5 PostgreSQL Setup | 7 | 7 | 0 | 0 | 100% |
| 1.6 S3 Storage Adapter | 7 | 7 | 0 | 0 | 100% |
| 1.7 Celery + Redis Queue | 6 | 6 | 0 | 0 | 100% |
| 1.8 LLM Cost Tracking | 6 | 6 | 0 | 0 | 100% |
| **Total** | **47** | **44** | **3** | **0** | **100%** |

---

## Detailed AC-to-Test Mapping

### Story 1.1: Project Skeleton & Development Environment

| AC | Description | Coverage | Test Files | Test Count |
|----|-------------|----------|------------|------------|
| AC-1 | Directory structure (app/, core/, modules/, frontend/, tests/) | FULL | `tests/acceptance/test_story_1_1_project_skeleton.py::TestAC1DirectoryStructure` | 31 tests (dir existence, __init__.py parametrized) |
| AC-2 | pyproject.toml configuration | FULL | `tests/acceptance/test_story_1_1_project_skeleton.py::TestAC2PyprojectToml` | 14 tests (metadata, ruff, black, pytest, coverage) |
| AC-3 | requirements.txt core dependencies | FULL | `tests/acceptance/test_story_1_1_project_skeleton.py::TestAC3RequirementsTxt` | 4 parametrized tests (core, dev, pinned, additional) |
| AC-4 | .env.example environment variables | FULL | `tests/acceptance/test_story_1_1_project_skeleton.py::TestAC4EnvExample` | 2 tests (existence, 13 env vars parametrized, asyncpg check) |
| AC-5 | Docker Compose service definitions | PARTIAL | `tests/acceptance/test_story_1_1_project_skeleton.py::TestAC5DockerCompose` | 15 tests (static YAML content checks); Docker runtime tests in `test_story_1_1_docker_services.py::TestAC7DockerComposeConfig` (2 tests, `@docker` mark) |
| AC-6 | Dockerfile creation (multi-stage) | PARTIAL | `tests/acceptance/test_story_1_1_project_skeleton.py::TestAC6Dockerfiles` | 10 tests (file existence, content checks); Docker build verification requires Docker runtime (`@docker` mark) |
| AC-7 | Service startup verification (Docker) | PARTIAL | `tests/acceptance/test_story_1_1_docker_services.py::TestAC7ServiceStartup` | 8 tests (all `@pytest.mark.docker`); static config validation in `TestAC7DockerComposeConfig` (2 tests) |

**PARTIAL Reason (AC-5/6/7)**: Docker runtime tests (`@pytest.mark.docker`) verify actual container startup, health checks, and service connectivity. These tests are structurally present and validated with Docker in Step B Smoke (6/6 PASS). Static content verification tests cover Dockerfile/Compose structure without Docker.

### Story 1.2: Pydantic Settings & FastAPI App Initialization

| AC | Description | Coverage | Test Files | Test Count |
|----|-------------|----------|------------|------------|
| AC-1 | Settings class (13 fields, SecretStr, .env loading) | FULL | `tests/acceptance/test_story_1_2_settings_fastapi.py::TestAC1SettingsClass` | 21 tests (fields, defaults, SecretStr, env override, validation errors) |
| AC-2 | FastAPI app init (create_app, CORS, /health, router) | FULL | `tests/acceptance/test_story_1_2_settings_fastapi.py::TestAC2FastAPIAppInit` | 7 tests (factory, CORS, health endpoint, router prefix) |
| AC-3 | APIResponse generic model | FULL | `tests/acceptance/test_story_1_2_settings_fastapi.py::TestAC3APIResponse` | 11 tests (success/error, ErrorDetail, serialization, generic type) |
| AC-4 | Settings DI (get_settings, @lru_cache) | FULL | `tests/acceptance/test_story_1_2_settings_fastapi.py::TestAC4SettingsDI` | 5 tests (import, returns Settings, lru_cache, dependency_overrides) |
| AC-5 | API router integration (/api/v1 prefix) | FULL | `tests/acceptance/test_story_1_2_settings_fastapi.py::TestAC5APIRouterIntegration` | 4 tests (v1_router import, APIRouter type, prefix registration, sub-router comments) |

**Additional coverage**: `tests/acceptance/test_story_1_2_settings_fastapi.py::TestDIWiringVerification` (5 tests), `tests/unit/core/test_config.py`, `tests/unit/app/test_dependencies.py`, `tests/integration/test_app_init.py`, `tests/integration/test_epic1_integration.py::TestConfigToAppDIWiring` (3 tests), `tests/integration/test_epic1_integration.py::TestDIWiringIntegration` (6 tests)

### Story 1.3: Domain Exception Hierarchy & Structured Logging

| AC | Description | Coverage | Test Files | Test Count |
|----|-------------|----------|------------|------------|
| AC-1 | Exception hierarchy (ARFBaseError + 12 subclasses) | FULL | `tests/acceptance/test_story_1_3_exceptions_logging.py::TestAC1ExceptionClassHierarchy` | 14 tests (import, subclass, isinstance, fields, 2-level inheritance, catches-all) |
| AC-2 | Global error handlers (HTTP mapping, APIResponse format) | FULL | `tests/acceptance/test_story_1_3_exceptions_logging.py::TestAC2GlobalErrorHandlers` | 15 tests (400/429/502/500 mapping, APIResponse format, _get_status_code, register_error_handlers) |
| AC-3 | Structured logging (structlog JSON, log level, rotation) | FULL | `tests/acceptance/test_story_1_3_exceptions_logging.py::TestAC3StructuredLogging` | 9 tests (JSON format, timestamp, log level, context vars, filtering, rotation, auto-create dir) |

**Additional coverage**: `tests/acceptance/test_story_1_3_exceptions_logging.py::TestDIWiringVerification` (6 tests), `tests/unit/core/test_exceptions.py`, `tests/unit/core/test_logging.py`, `tests/unit/app/test_error_handlers.py`, `tests/integration/test_error_handlers.py`, `tests/integration/test_epic1_integration.py::TestExceptionHierarchyPropagation` (4 tests)

### Story 1.4: Internal Standard Schemas

| AC | Description | Coverage | Test Files | Test Count |
|----|-------------|----------|------------|------------|
| AC-1 | TestCase schemas (TestType, ValidationStatus, TestCaseInput, etc.) | FULL | `tests/acceptance/test_story_1_4_internal_schemas.py::TestAC1TestCaseSchemas` | 13 tests (enums, input, expected output, metadata, TestCase, TestSuite) |
| AC-2 | EvaluationResult schemas (MetricScores, SecurityFinding, etc.) | FULL | `tests/acceptance/test_story_1_4_internal_schemas.py::TestAC2EvaluationResultSchemas` | 8 tests (MetricScores defaults/values/boundaries, SecurityFinding, EvaluationResult, EvaluationSummary) |
| AC-3 | OptimizationResult schemas (TrialResult, WeakPoint, etc.) | FULL | `tests/acceptance/test_story_1_4_internal_schemas.py::TestAC3OptimizationResultSchemas` | 5 tests (TrialResult, WeakPoint, SuggestedTestCase, OptimizationResult with nested) |
| AC-4 | Pipeline schemas (PipelineStage, PipelineConfig, PipelineStatus) | FULL | `tests/acceptance/test_story_1_4_internal_schemas.py::TestAC4PipelineSchemas` | 8 tests (PipelineStage enum, PipelineConfig defaults/configs, PipelineStatus progress/timestamps) |
| AC-5 | Pydantic validation (ranges, required fields, min_length) | FULL | `tests/acceptance/test_story_1_4_internal_schemas.py::TestAC5PydanticValidation` | 16 tests (range violations, required field missing, empty collections) |
| AC-6 | core/schemas/__init__.py exports all 20 schemas | FULL | `tests/acceptance/test_story_1_4_internal_schemas.py::TestAC6SchemaExports` | 5 tests (import groups, __all__ contains 20 names) |

**Additional coverage**: `tests/unit/core/test_schemas_test_case.py`, `tests/unit/core/test_schemas_evaluation_result.py`, `tests/unit/core/test_schemas_optimization_result.py`, `tests/unit/core/test_schemas_pipeline.py`, `tests/unit/core/test_schemas_response.py`, `tests/unit/core/test_schemas_init.py`, `tests/integration/test_epic1_integration.py::TestSchemaSerializationRoundtrip` (9 tests), `tests/integration/test_epic1_integration.py::TestSchemasCrossReference` (4 tests)

### Story 1.5: PostgreSQL Database Setup

| AC | Description | Coverage | Test Files | Test Count |
|----|-------------|----------|------------|------------|
| AC-1 | SQLAlchemy 2.0 async engine + session factory | FULL | `tests/acceptance/test_story_1_5_database_setup.py::TestAC1AsyncEngineAndSessionFactory` | 15 tests (imports, URL conversion, init_db, engine/session types, async generator) |
| AC-2 | FastAPI DI async session injection | FULL | `tests/acceptance/test_story_1_5_database_setup.py::TestAC2FastAPIDependencyInjection` | 4 tests (import, async generator, return annotation, dependency_overrides) |
| AC-3 | DeclarativeBase + TimestampMixin | FULL | `tests/acceptance/test_story_1_5_database_setup.py::TestAC3DeclarativeBaseAndTimestampMixin` | 14 tests (Base, TimestampMixin attributes, UUID PK, DateTime timezone, server_default, exports) |
| AC-4 | Experiments table ORM model | FULL | `tests/acceptance/test_story_1_5_database_setup.py::TestAC4ExperimentModel` | 15 tests (import, tablename, inheritance, columns, types, nullable, defaults, __repr__, exports) |
| AC-5 | Alembic async configuration | FULL | `tests/acceptance/test_story_1_5_database_setup.py::TestAC5AlembicConfiguration` | 10 tests (alembic.ini, env.py, target_metadata, async support, URL conversion, script.py.mako) |
| AC-6 | Initial migration generation | FULL | `tests/acceptance/test_story_1_5_database_setup.py::TestAC6InitialMigration` | 5 tests (migration file exists, create_table, upgrade/downgrade, drop_table, revision_id) |
| AC-7 | Data retention policy documentation | FULL | `tests/acceptance/test_story_1_5_database_setup.py::TestAC7DataRetentionPolicy` | 2 tests (no auto-delete columns, retention documented) |

**Additional coverage**: `tests/acceptance/test_story_1_5_database_setup.py::TestDIWiringVerification` (3 tests), `tests/unit/core/test_database.py`, `tests/unit/core/test_models_base.py`, `tests/unit/core/test_models_experiment.py`, `tests/unit/core/test_alembic_migration.py`, `tests/integration/test_epic1_integration.py::TestConfigToDatabaseSession` (2 tests), `tests/integration/test_epic1_integration.py::TestORMToSchemaConversion` (3 tests)

### Story 1.6: S3 Compatible Storage Adapter

| AC | Description | Coverage | Test Files | Test Count |
|----|-------------|----------|------------|------------|
| AC-1 | StorageAdapter class (boto3, no MinIO SDK) | FULL | `tests/acceptance/test_story_1_6_s3_storage_adapter.py::TestAC1StorageAdapterClass` | Tests verify class import, constructor params, boto3 usage (no minio import) |
| AC-2 | Upload method (bytes/str/BinaryIO) | FULL | `tests/acceptance/test_story_1_6_s3_storage_adapter.py::TestAC2UploadMethod` | Tests verify upload with bytes, str, BinaryIO data types |
| AC-3 | Download method (NoSuchKey handling) | FULL | `tests/acceptance/test_story_1_6_s3_storage_adapter.py::TestAC3DownloadMethod` | Tests verify download and NoSuchKey error conversion to StorageError |
| AC-4 | List objects method (prefix filtering) | FULL | `tests/acceptance/test_story_1_6_s3_storage_adapter.py::TestAC4ListObjectsMethod` | Tests verify list_objects with prefix filtering |
| AC-5 | Delete method (idempotent) | FULL | `tests/acceptance/test_story_1_6_s3_storage_adapter.py::TestAC5DeleteMethod` | Tests verify idempotent delete behavior |
| AC-6 | Bucket initialization utility | FULL | `tests/acceptance/test_story_1_6_s3_storage_adapter.py::TestAC6BucketInitialization` | Tests verify ensure_bucket/ensure_buckets methods |
| AC-7 | StorageError exception handling | FULL | `tests/acceptance/test_story_1_6_s3_storage_adapter.py::TestAC7StorageErrorHandling` | Tests verify boto3 errors converted to StorageError (ARFBaseError subclass) |

**Additional coverage**: `tests/acceptance/test_story_1_6_s3_storage_adapter.py::TestDIWiringStorageAdapter` (DI wiring tests), `tests/unit/core/test_storage_adapter.py`, Story 1.6 Step 2.7 실환경 연동 검증 (MinIO 8/8 PASS)

### Story 1.7: Celery + Redis Async Task Queue

| AC | Description | Coverage | Test Files | Test Count |
|----|-------------|----------|------------|------------|
| AC-1 | Celery instance + Redis config (broker DB 0, backend DB 1) | FULL | `tests/acceptance/test_story_1_7_celery_redis_queue.py::TestAC1CeleryInstanceAndRedisConfig` | 8+ tests (import, name, broker/backend URLs, DB 0/1, os.getenv) |
| AC-2 | JSON serialization + tracking settings | FULL | `tests/acceptance/test_story_1_7_celery_redis_queue.py::TestAC2SerializationAndTrackingSettings` | Tests verify JSON serializer, UTC timezone, task_track_started, acks_late, prefetch_multiplier |
| AC-3 | 4-queue routing rules | FULL | `tests/acceptance/test_story_1_7_celery_redis_queue.py::TestAC3FourQueueRouting` | Tests verify m1->generation, m2->evaluation, m3->optimization, pipeline->default exact routing |
| AC-4 | Task annotations (rate_limit, time_limit) | FULL | `tests/acceptance/test_story_1_7_celery_redis_queue.py::TestAC4TaskAnnotations` | Tests verify m3.optimize rate/time limits, m2.redteam time limits |
| AC-5 | Dummy tasks registered and callable | FULL | `tests/acceptance/test_story_1_7_celery_redis_queue.py::TestAC5DummyTasks` | Tests verify health.ping, m1/m2/m3/pipeline.dummy tasks registered |
| AC-6 | Docker Compose worker service | FULL | `tests/acceptance/test_story_1_7_celery_redis_queue.py::TestAC6DockerComposeWorkerService` | Tests verify Dockerfile.worker CMD with 4 queues, docker-compose.yml worker service |

**Additional coverage**: `tests/acceptance/test_story_1_7_celery_redis_queue.py::TestDIWiringCeleryApp` (DI wiring tests), `tests/unit/core/test_celery_app.py`, Epic 1 Step B Smoke 검증 Celery+DI PASS

### Story 1.8: LLM API Cost Tracking Middleware

| AC | Description | Coverage | Test Files | Test Count |
|----|-------------|----------|------------|------------|
| AC-1 | LLMCostTracker class (async track_call method) | FULL | `tests/acceptance/test_story_1_8_llm_cost_tracking.py::TestAC1LLMCostTrackerClass` | 13 tests (import, class, track_call method/async/signature, constructor session_factory) |
| AC-2 | Model-specific token cost table (COST_PER_1K_TOKENS) | FULL | `tests/acceptance/test_story_1_8_llm_cost_tracking.py::TestAC2CostPerTokenTable` | 12 tests (dict exists, 4 models registered, input/output keys, _DEFAULT_COST, _estimate_cost) |
| AC-3 | Budget check (check_budget, CostLimitExceededError) | FULL | `tests/acceptance/test_story_1_8_llm_cost_tracking.py::TestAC3CheckBudget` | 7 tests (method exists, async, params, CostLimitExceededError with error_code/details) |
| AC-4 | LLMCostRecord ORM model + Alembic migration 002 | FULL | `tests/acceptance/test_story_1_8_llm_cost_tracking.py::TestAC4LLMCostRecordORM` | 19 tests (import, tablename, columns, nullable, inheritance, __repr__, migration 002 existence/content) |
| AC-5 | measure_time async context manager | FULL | `tests/acceptance/test_story_1_8_llm_cost_tracking.py::TestAC5MeasureTimeContextManager` | 7 tests (import, callable, async CM, TimerResult, elapsed, category, file exists) |
| AC-6 | measure_performance decorator (sync + async) | FULL | `tests/acceptance/test_story_1_8_llm_cost_tracking.py::TestAC6MeasurePerformanceDecorator` | 8 tests (import, callable, returns decorator, wraps sync/async, params, exported) |

**Additional coverage**: `tests/acceptance/test_story_1_8_llm_cost_tracking.py::TestDIWiringCostTrackerAndPerformance` (8 tests), `tests/unit/core/test_cost_tracker.py`, `tests/unit/core/test_cost_model.py`, `tests/unit/core/test_performance.py`, `tests/integration/test_epic1_integration.py::TestLLMCostTrackerDBIntegration` (6 tests), `tests/integration/test_epic1_integration.py::TestPerformanceMiddlewareIntegration` (7 tests)

---

## Integration Test Coverage (Epic-Level)

`tests/integration/test_epic1_integration.py` provides 9 cross-cutting integration test classes (45 tests):

| # | Integration Point | Test Class | Tests |
|---|-------------------|------------|-------|
| 1 | Config -> FastAPI DI wiring | TestConfigToAppDIWiring | 3 |
| 2 | Exceptions -> Error Handlers -> APIResponse | TestExceptionHierarchyPropagation | 4 |
| 3 | Schemas serialization roundtrip | TestSchemaSerializationRoundtrip | 9 |
| 4 | Config -> Database session | TestConfigToDatabaseSession | 2 |
| 5 | ORM Models -> Schemas conversion | TestORMToSchemaConversion | 3 |
| 6 | LLMCostTracker -> DB session | TestLLMCostTrackerDBIntegration | 6 |
| 7 | Performance middleware async/sync | TestPerformanceMiddlewareIntegration | 7 |
| 8 | DI wiring integration | TestDIWiringIntegration | 6 |
| 9 | Schema cross-references (M1->M2->M3) | TestSchemasCrossReference | 4 |

---

## Gap Analysis

### PARTIAL ACs (3 items)

| Story | AC | Reason | Risk | Mitigation |
|-------|----|--------|------|------------|
| 1.1 | AC-5 (Docker Compose) | Docker runtime tests require Docker daemon | LOW | Static YAML checks pass; Step B Smoke 검증에서 실환경 Docker 6/6 PASS |
| 1.1 | AC-6 (Dockerfiles) | Docker build verification requires Docker daemon | LOW | File existence + content checks pass; Step B Smoke 검증에서 빌드 확인 |
| 1.1 | AC-7 (Service startup) | All 8 tests require `@pytest.mark.docker` | LOW | Step B Smoke 검증에서 전체 서비스 기동 PASS (FastAPI, Streamlit, Worker, PostgreSQL, Redis, MinIO) |

### NONE ACs

없음.

---

## Test Counts Summary

| Category | Files | Tests |
|----------|-------|-------|
| Acceptance (ATDD) | 9 | ~490 |
| Unit | 16+ | ~560 |
| Integration | 3 | ~80 |
| **Total** | **28+** | **~1130** |
| Coverage | - | 97.57% |

---

## Conclusion

Epic 1의 모든 47개 AC가 테스트로 커버되어 있습니다. PARTIAL 3건은 모두 Docker 실행 환경 의존으로, Step B Smoke 검증에서 실환경 통과를 확인했습니다. 내부 모듈 통합 테스트(45건)가 계층 간 연동을 검증하며, 전체 테스트 커버리지 97.57%로 80% 기준을 초과합니다.

**Gate Decision: PASS**
