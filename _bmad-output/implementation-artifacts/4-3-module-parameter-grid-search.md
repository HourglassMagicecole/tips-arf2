# Story 4.3: 모듈/파라미터 조합 자동 생성 및 Grid Search 실행

Status: done

## Story

As a ML 엔지니어,
I want 설정한 모듈/파라미터 조합이 자동으로 생성되고 최적화가 실행되기를,
So that 수동 탐색 없이 최적 구성을 찾을 수 있다.

## Acceptance Criteria (BDD)

### AC-1: 모듈/파라미터 조합 자동 생성 및 Grid Search 실행

**Given** 파이프라인 구성과 평가 지표가 설정되었을 때
**When** 최적화를 시작하면
**Then** 설정된 모듈과 파라미터 범위에서 조합이 자동 생성된다
**And** Grid Search 방식으로 모든 지정된 조합을 탐색한다
**And** AutoRAG의 Greedy 전략(노드별 최적 선택 후 다음 노드 진행)이 적용된다
**And** 각 Trial이 순차적으로 실행되며 메트릭 점수가 기록된다

### AC-2: optimization_runs DB 테이블 생성

**Given** optimization_runs DB 테이블이 필요할 때
**When** Alembic 마이그레이션을 생성하면
**Then** optimization_runs 테이블(id, experiment_id FK, evaluation_run_id FK, status, total_trials, best_trial_id, improvement_rate, best_config JSONB, weak_points JSONB, artifact_path, started_at, completed_at)이 생성된다

### AC-3: 비동기 최적화 작업 실행

**Given** 최적화 작업이 실행될 때
**When** M3 최적화 작업이 비동기로 실행되면
**Then** 최적화 작업이 백그라운드 비동기로 실행된다
**And** 시스템 처리 시간이 LLM API 호출 시간과 분리되어 측정된다 (NFR-P05 검증 가능)
**And** ConnectionError/TimeoutError 시 지수 백오프로 최대 3회 재시도한다

**커버하는 요구사항:** FR-M3-005, FR-M3-006, 보류사항 #1(비동기 처리로 기술 중립 표현), 보류사항 #3

---

## Tasks / Subtasks

### Task 1: OptimizationRunRecord ORM 모델 + Alembic 마이그레이션 (AC: #2)

optimization_runs 테이블을 정의한다. 다른 Task의 전제 조건이므로 먼저 구현한다.

- [ ] Task 1.1: 테스트 먼저 작성 (RED) — `tests/unit/core/test_optimization_run_model.py`
  - **ORM 모델 존재 검증:**
    - `OptimizationRunRecord` 클래스가 `core/models/optimization_run.py`에 존재하는지 검증
    - `__tablename__`이 `"optimization_runs"`인지 검증
  - **필수 컬럼 존재 검증:**
    - `id` (UUID PK, TimestampMixin 상속)
    - `experiment_id` (UUID FK → experiments.id, nullable=False)
    - `evaluation_run_id` (UUID FK → evaluation_runs.id, nullable=False)
    - `status` (String(20), nullable=False, default="pending")
    - `total_trials` (Integer, nullable=False, default=0)
    - `best_trial_id` (Integer, nullable=True)
    - `improvement_rate` (Float, nullable=True)
    - `best_config` (JSONB, nullable=True)
    - `weak_points` (JSONB, nullable=True)
    - `artifact_path` (String(1024), nullable=True)
    - `started_at` (DateTime(timezone=True), nullable=True)
    - `completed_at` (DateTime(timezone=True), nullable=True)
    - `created_at`, `updated_at` (TimestampMixin 상속)
  - **FK 관계 검증:**
    - experiment 관계 (Experiment 모델)
    - evaluation_run 관계 (EvaluationRunRecord 모델)
  - **status enum 값 검증:**
    - 허용 값: "pending", "running", "completed", "failed"
    - 기본값: "pending"
  - **repr 검증:**
    - `__repr__` 메서드가 id, status, total_trials를 포함하는지 검증

- [ ] Task 1.2: 구현 — `core/models/optimization_run.py`
  ```python
  """OptimizationRunRecord ORM 모델.

  optimization_runs 테이블을 정의한다. 최적화 실행 메타데이터와 결과를 저장한다.

  데이터 보존 정책: optimization_runs 테이블 데이터는 무기한 보존한다.
  자동 삭제 로직이나 TTL을 구현하지 않는다 (ADR-008).
  """

  from datetime import datetime
  from uuid import UUID

  from sqlalchemy import DateTime, Float, ForeignKey, Integer, String, Uuid
  from sqlalchemy.dialects.postgresql import JSONB
  from sqlalchemy.orm import Mapped, mapped_column, relationship

  from core.models.base import Base, TimestampMixin


  class OptimizationRunRecord(TimestampMixin, Base):
      """최적화 실행 기록 ORM 모델.

      Data retention policy: indefinite preservation, no automatic deletion (ADR-008).
      """

      __tablename__ = "optimization_runs"

      experiment_id: Mapped[UUID] = mapped_column(
          Uuid, ForeignKey("experiments.id"), nullable=False,
      )
      evaluation_run_id: Mapped[UUID] = mapped_column(
          Uuid, ForeignKey("evaluation_runs.id"), nullable=False,
      )
      status: Mapped[str] = mapped_column(
          String(20), nullable=False, default="pending",
      )
      total_trials: Mapped[int] = mapped_column(
          Integer, nullable=False, default=0,
      )
      best_trial_id: Mapped[int | None] = mapped_column(
          Integer, nullable=True,
      )
      improvement_rate: Mapped[float | None] = mapped_column(
          Float, nullable=True,
      )
      best_config: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
      weak_points: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
      artifact_path: Mapped[str | None] = mapped_column(
          String(1024), nullable=True,
      )
      started_at: Mapped[datetime | None] = mapped_column(
          DateTime(timezone=True), nullable=True,
      )
      completed_at: Mapped[datetime | None] = mapped_column(
          DateTime(timezone=True), nullable=True,
      )

      experiment = relationship("Experiment", backref="optimization_runs")
      evaluation_run = relationship("EvaluationRunRecord", backref="optimization_runs")

      def __repr__(self) -> str:
          return (
              f"<OptimizationRunRecord(id={self.id!r}, status={self.status!r}, "
              f"total_trials={self.total_trials!r})>"
          )
  ```

- [ ] Task 1.3: Alembic 마이그레이션 생성
  ```bash
  alembic revision --autogenerate -m "add optimization_runs table"
  ```
  - `core/models/__init__.py`에 `OptimizationRunRecord` export 추가
  - 마이그레이션 파일이 올바른 컬럼/FK를 포함하는지 확인

### Task 2: M3Service — 순수 최적화 실행 메서드 (AC: #1)

M3Service에 `run_optimization()` 메서드를 추가한다. 이 메서드는 동기(`def`)이며 **순수 최적화 로직만** 수행한다. DB 기록(생성/갱신)은 이 메서드의 책임이 아니며, Celery 헬퍼(`_execute_optimization`)에서 관리한다.

- [ ] Task 2.1: 테스트 먼저 작성 (RED) — `tests/unit/modules/test_m3_service.py` (기존 파일에 추가)
  - **run_optimization 정상 플로우:**
    - `PipelineConfigRequest` + `evaluation_run_id` + `experiment_id` 입력
    - `PipelineConfigBuilder`를 통해 `OptimizationYAMLConfig` 생성 검증
    - `AutoRAGAdapter.create_optimization_yaml()` 호출 검증 (S3 YAML 업로드)
    - `AutoRAGAdapter.run_optimization()` 호출 검증 (CLI 실행 → OptimizationResult 반환)
    - 반환값이 `OptimizationResult` 타입인지 검증
    - `extract_best_config()` 호출 검증
  - **DB 접근 없음 검증:**
    - `run_optimization()`은 session_factory를 받지 않으며 DB 접근을 하지 않는다
    - DB 기록은 Celery 헬퍼의 독립 함수에서만 수행됨을 테스트로 확인
  - **시간 측정 검증:**
    - LLM API 시간과 시스템 처리 시간이 분리 기록되는지 검증
    - `PerformanceTimer` 또는 `time.perf_counter` 활용
  - **에러 처리:**
    - `AutoRAGAdapter.run_optimization()` 실패 시 `OptimizationError` 전파 검증
    - PipelineConfigBuilder 빌드 실패 시 `OptimizationError` 전파 검증
  - **빈 결과 / 0 trials:**
    - 최적화 결과 trials가 비어 있을 때 적절한 에러 처리 검증

- [ ] Task 2.2: 구현 — `modules/m3/service.py` (기존 파일에 메서드 추가)
  ```python
  def run_optimization(
      self,
      config_request: PipelineConfigRequest,
      evaluation_run_id: str,
      experiment_id: str,
  ) -> OptimizationResult:
      """순수 최적화를 실행한다. DB 기록은 수행하지 않는다.

      1. PipelineConfigBuilder로 OptimizationYAMLConfig 빌드
      2. AutoRAGAdapter.create_optimization_yaml()로 YAML S3 업로드
      3. AutoRAGAdapter.run_optimization()으로 CLI 실행
      4. extract_best_config()로 최적 설정 추출 + S3 업로드

      DB 기록(OptimizationRunRecord 생성/갱신)은 Celery 헬퍼
      (_execute_optimization)에서 관리한다.

      Args:
          config_request: 파이프라인 구성 요청
          evaluation_run_id: 기반 평가 실행 ID
          experiment_id: 실험 ID

      Returns:
          OptimizationResult

      Raises:
          OptimizationError: 최적화 실행 실패 시
      """
      import time
      ...
  ```

  **핵심 플로우:**
  1. `PipelineConfigBuilder`로 `OptimizationYAMLConfig` 빌드 (Story 4.2 코드 재사용)
  2. 시스템 처리 시간 측정 시작 (`time.perf_counter()`)
  3. `self._autorag_adapter.create_optimization_yaml(config)` — YAML 생성 + S3 업로드
  4. `self._autorag_adapter.run_optimization(config)` — CLI 실행 → OptimizationResult
  5. 시스템 처리 시간 측정 종료
  6. `self._autorag_adapter.extract_best_config(trial_path, output_path)` — 최적 설정 추출
  7. OptimizationResult 반환 (DB 기록 없음)

  **설계 결정: DB 기록은 Celery 헬퍼에서만 수행**
  - `run_optimization()`은 순수 최적화 로직만 수행하고 OptimizationResult를 반환한다
  - DB 기록(OptimizationRunRecord 생성/갱신)은 Celery 헬퍼(`_execute_optimization`)에서 관리한다
  - M3Service에 session_factory를 주입하지 않는다

### Task 3: Celery 헬퍼 — DB CRUD 독립 함수 (AC: #1, #2)

OptimizationRunRecord 생성/갱신을 위한 **독립 async 함수**를 `core/tasks/m3_tasks.py`에 정의한다. M3Service에는 DB CRUD 메서드를 추가하지 않는다 (이슈 #1 결정: DB 기록 책임은 Celery 헬퍼에서 관리).

- [ ] Task 3.1: 테스트 먼저 작성 (RED) — `tests/unit/core/test_m3_tasks.py` (기존 파일에 추가)
  - **_create_optimization_run:**
    - session_factory + experiment_id + evaluation_run_id 입력 시 OptimizationRunRecord 생성 검증
    - status="pending" 기본값 검증
    - 반환값이 UUID(optimization_run_id) str인지 검증
  - **_update_optimization_run:**
    - session_factory + optimization_run_id + 갱신 필드(status, total_trials, best_config 등) 입력 시 DB 갱신 검증
    - status="completed"로 갱신 시 completed_at 자동 설정 검증
    - status="running"으로 갱신 시 started_at 자동 설정 검증

- [ ] Task 3.2: 구현 — `core/tasks/m3_tasks.py` (Celery 헬퍼 내부 독립 함수)
  ```python
  async def _create_optimization_run(
      session_factory: async_sessionmaker[AsyncSession],
      experiment_id: str,
      evaluation_run_id: str,
  ) -> str:
      """OptimizationRunRecord를 생성한다. 반환: optimization_run_id (str).

      Celery 헬퍼에서만 호출한다. M3Service에서는 호출하지 않는다.
      """
      async with session_factory() as session:
          ...

  async def _update_optimization_run(
      session_factory: async_sessionmaker[AsyncSession],
      optimization_run_id: str,
      *,
      status: str | None = None,
      total_trials: int | None = None,
      best_trial_id: int | None = None,
      improvement_rate: float | None = None,
      best_config: dict | None = None,
      weak_points: list | None = None,
      artifact_path: str | None = None,
  ) -> None:
      """OptimizationRunRecord를 갱신한다.

      Celery 헬퍼에서만 호출한다. M3Service에서는 호출하지 않는다.
      """
      async with session_factory() as session:
          ...
  ```

  **설계 결정 — DB 기록 책임 통일:**
  - DB CRUD 함수는 `core/tasks/m3_tasks.py` 모듈 레벨 독립 함수로 정의한다
  - `_execute_optimization` 헬퍼가 이 함수들의 유일한 호출자이다
  - Celery Worker에서 `asyncio.run()`으로 비동기 DB 함수를 호출한다 (M2 패턴 참조)
  - session_factory는 `_init_m3_worker_deps()`에서 반환받아 함수 인자로 전달한다
  - session_factory 타입: `async_sessionmaker[AsyncSession]`

### Task 4: M3 Celery 작업 — `run_optimization` (AC: #3)

Celery 비동기 작업을 `core/tasks/m3_tasks.py`에 신규 생성한다.

- [ ] Task 4.1: 테스트 먼저 작성 (RED) — `tests/unit/core/test_m3_tasks.py`
  - **Celery 작업 등록 검증:**
    - `run_optimization` 작업이 `celery_app.tasks`에 "m3.optimize" 이름으로 등록되는지 검증
    - `celery_app.conf.task_routes` 에서 `"m3.*"` → `{"queue": "optimization"}` 라우팅 검증
  - **작업 실행 검증 (Mocked):**
    - `run_optimization(config_json, evaluation_run_id, experiment_id)` 호출 시
    - M3Service.run_optimization() 위임 확인
    - 반환값: dict(optimization_run_id, status, artifact_path, total_trials, best_trial_id) 형식
  - **autoretry 설정 검증:**
    - `autoretry_for=(ConnectionError, TimeoutError)` 설정 검증
    - `max_retries=3` 검증
    - `retry_backoff=True` (지수 백오프) 검증
  - **bind=True 검증:**
    - `self.update_state()` 호출로 진행률 업데이트 검증
    - PROGRESS 상태: initializing → running → optimizing → saving → completed
  - **에러 처리 검증:**
    - OptimizationError → 로깅 후 re-raise 검증
    - ConnectionError/TimeoutError → autoretry로 재시도 검증
    - 예상치 못한 Exception → OptimizationError 래핑 검증
  - **on_failure 보상 검증:**
    - 작업 최종 실패 시 OptimizationRunRecord status="failed" 갱신 검증
    - optimization_run_id는 task 인자가 아닌 `self.backend.get_task_meta()` → meta에서 읽어오는지 검증
    - meta에 optimization_run_id가 없을 때 로깅만 수행하고 예외 발생하지 않는지 검증
  - **시간 측정 검증:**
    - 시스템 처리 시간이 결과에 포함되는지 검증

- [ ] Task 4.2: 구현 — `core/tasks/m3_tasks.py` (신규)
  ```python
  """M3 비동기 Celery 작업 — 최적화 실행.

  비동기 최적화(run_optimization) Celery 작업을 정의한다.
  비즈니스 로직은 포함하지 않고, M3Service.run_optimization()을 호출하는 것만 수행한다.
  DB 기록(OptimizationRunRecord 생성/갱신)은 이 모듈의 독립 함수에서 관리한다.

  데이터 전달 규칙 (fatal_implications #4):
      - 작업 인자로 config JSON, evaluation_run_id, experiment_id 등 설정값만 전달한다.
      - 대용량 데이터는 Worker가 S3에서 직접 로딩한다.
  """

  import asyncio
  import structlog

  from core.exceptions import OptimizationError
  from core.tasks.celery_app import celery_app

  logger = structlog.get_logger(__name__)


  def _init_m3_worker_deps():
      """M3 Worker 프로세스에서 DI 의존성을 표준화하여 생성한다.

      Returns:
          dict: {
              "session_factory": async_sessionmaker,
              "service": M3Service (DB 접근 없음),
              "storage_adapter": StorageAdapter,
              "cost_tracker": LLMCostTracker,
          }
      """
      import os

      from core.adapters.autorag_adapter import AutoRAGAdapter
      from core.adapters.storage_adapter import StorageAdapter
      from core.database import get_session_factory, init_db
      from core.middleware.cost_tracker import LLMCostTracker
      from modules.m3.analyzer import M3Analyzer
      from modules.m3.service import M3Service

      init_db(os.getenv("DATABASE_URL", "postgresql://localhost:5432/tips_arf2"))
      session_factory = get_session_factory()
      storage_adapter = StorageAdapter(
          endpoint_url=os.getenv("S3_ENDPOINT_URL", "http://minio:9000"),
          access_key=os.getenv("S3_ACCESS_KEY", "minioadmin"),
          secret_key=os.getenv("S3_SECRET_KEY", "minioadmin"),
          default_bucket=os.getenv("S3_BUCKET_NAME", "tips-arf2"),
      )
      autorag_adapter = AutoRAGAdapter(
          storage_adapter=storage_adapter,
          default_bucket=os.getenv("S3_BUCKET_NAME", "tips-arf2"),
      )
      analyzer = M3Analyzer()
      cost_tracker = LLMCostTracker(session_factory=session_factory)
      service = M3Service(
          autorag_adapter=autorag_adapter,
          storage_adapter=storage_adapter,
          analyzer=analyzer,
      )
      return {
          "session_factory": session_factory,
          "service": service,
          "storage_adapter": storage_adapter,
          "cost_tracker": cost_tracker,
      }


  class _M3TaskBase(celery_app.Task):
      """M3 Celery 작업 공통 베이스 — 재시도 소진 시 status='failed' 보상."""

      def on_failure(self, exc, task_id, args, kwargs, einfo):
          """작업 최종 실패 시 OptimizationRunRecord status='failed' 갱신.

          optimization_run_id는 task 인자에 포함되지 않으므로,
          _execute_optimization에서 self.update_state(meta=...)로 저장한 값을
          backend에서 읽어온다.
          """
          try:
              meta = self.backend.get_task_meta(self.request.id)
              optimization_run_id = (meta.get("result") or {}).get("optimization_run_id")
              if not optimization_run_id:
                  # meta에 없으면 보상 불가 — 로깅만 수행
                  logger.warning(
                      "on_failure_no_optimization_run_id",
                      task_id=task_id,
                  )
                  return
              deps = _init_m3_worker_deps()
              asyncio.run(
                  _update_optimization_run(
                      deps["session_factory"], optimization_run_id, status="failed"
                  )
              )
          except Exception:
              logger.warning(
                  "on_failure_status_update_failed",
                  task_id=task_id,
              )


  @celery_app.task(
      bind=True,
      name="m3.optimize",
      base=_M3TaskBase,
      autoretry_for=(ConnectionError, TimeoutError),
      retry_backoff=True,
      retry_backoff_max=600,
      retry_jitter=True,
      max_retries=3,
  )
  def run_optimization(
      self,
      config_json: dict,
      evaluation_run_id: str,
      experiment_id: str,
  ) -> dict:
      """M3 최적화 실행 Celery 작업.

      Args:
          self: Celery task 인스턴스 (bind=True).
          config_json: PipelineConfigRequest 직렬화 dict.
          evaluation_run_id: 기반 평가 실행 UUID (str).
          experiment_id: 실험 UUID (str).

      Returns:
          dict: 최적화 결과 요약.

      Raises:
          OptimizationError: 최적화 실패 시.
      """
      self.update_state(
          state="PROGRESS",
          meta={"step": "initializing", "completed": 0, "total": 5},
      )
      try:
          result = _execute_optimization(
              self, config_json, evaluation_run_id, experiment_id
          )
          return result
      except (ConnectionError, TimeoutError):
          logger.warning(
              "optimization_retryable_error",
              evaluation_run_id=evaluation_run_id,
          )
          raise
      except OptimizationError:
          logger.error(
              "optimization_task_failed",
              evaluation_run_id=evaluation_run_id,
          )
          raise
      except Exception as e:
          logger.error(
              "optimization_task_unexpected_error",
              evaluation_run_id=evaluation_run_id,
              error=str(e),
          )
          raise OptimizationError(
              message=f"최적화 작업 실패: {e}",
              error_code="ASYNC_TASK_FAILED",
              details={"original_error": str(e)},
          ) from e

  # PromiseProxy 재바인딩 (테스트에서 celery_app.tasks[name] 접근용)
  run_optimization = celery_app.tasks[run_optimization.name]
  ```

  **핵심 구현 — `_execute_optimization` 헬퍼:**
  ```python
  def _execute_optimization(task_self, config_json, evaluation_run_id, experiment_id):
      """동기 최적화 실행 로직 (asyncio.run()으로 비동기 DB 접근).

      DB 기록의 유일한 호출자이다. M3Service.run_optimization()은 순수 최적화
      로직만 반환하고, 이 헬퍼가 DB 생성/갱신/보상을 관리한다.
      """
      import time
      from modules.m3.schemas import PipelineConfigRequest

      # 1. Worker DI 초기화
      deps = _init_m3_worker_deps()
      service = deps["service"]
      session_factory = deps["session_factory"]
      storage_adapter = deps["storage_adapter"]
      task_self.update_state(
          state="PROGRESS",
          meta={"step": "deps_ready", "completed": 1, "total": 5},
      )

      # 2. PipelineConfigRequest 역직렬화
      config_request = PipelineConfigRequest(**config_json)

      # 3. DB: OptimizationRunRecord 생성 (status="running")
      #    독립 함수 _create_optimization_run, _update_optimization_run 사용
      optimization_run_id = asyncio.run(
          _create_optimization_run(session_factory, experiment_id, evaluation_run_id)
      )
      asyncio.run(
          _update_optimization_run(session_factory, optimization_run_id, status="running")
      )
      # optimization_run_id를 task meta에 저장 (on_failure 보상에서 참조)
      task_self.update_state(
          state="PROGRESS",
          meta={
              "step": "running",
              "completed": 2,
              "total": 5,
              "optimization_run_id": optimization_run_id,
          },
      )

      try:
          # 4. 최적화 실행 (동기) — 시간 측정
          sys_start = time.perf_counter()
          result = service.run_optimization(
              config_request=config_request,
              evaluation_run_id=evaluation_run_id,
              experiment_id=experiment_id,
          )
          sys_elapsed = time.perf_counter() - sys_start
          task_self.update_state(
              state="PROGRESS",
              meta={
                  "step": "optimizing",
                  "completed": 3,
                  "total": 5,
                  "optimization_run_id": optimization_run_id,
              },
          )

          # 5. 결과 S3 저장 — storage_adapter 직접 사용 (이슈 #4)
          import json
          artifact_path = f"optimizations/{optimization_run_id}/result.json"
          result_json = json.dumps(
              result.model_dump(mode="json"), ensure_ascii=False
          ).encode("utf-8")
          storage_adapter.upload(
              storage_adapter._default_bucket, artifact_path, result_json
          )
          task_self.update_state(
              state="PROGRESS",
              meta={
                  "step": "saving",
                  "completed": 4,
                  "total": 5,
                  "optimization_run_id": optimization_run_id,
              },
          )

          # 6. DB 갱신: completed — 독립 함수 사용
          asyncio.run(
              _update_optimization_run(
                  session_factory,
                  optimization_run_id,
                  status="completed",
                  total_trials=result.total_trials,
                  best_trial_id=result.best_trial_id,
                  improvement_rate=result.improvement_rate,
                  best_config=result.best_config,
                  weak_points=[wp.model_dump() for wp in result.weak_points],
                  artifact_path=artifact_path,
              )
          )

          return {
              "optimization_run_id": optimization_run_id,
              "status": "completed",
              "artifact_path": artifact_path,
              "total_trials": result.total_trials,
              "best_trial_id": result.best_trial_id,
              "improvement_rate": result.improvement_rate,
              "system_elapsed_seconds": round(sys_elapsed, 2),
          }

      except OptimizationError:
          # 도메인 에러: 상태 갱신 후 re-raise
          try:
              asyncio.run(
                  _update_optimization_run(
                      session_factory, optimization_run_id, status="failed"
                  )
              )
          except Exception:
              logger.warning("failed_to_update_run_status", optimization_run_id=optimization_run_id)
          raise
      except (ConnectionError, TimeoutError):
          # 재시도 가능 에러: 상태 갱신 없이 re-raise
          logger.warning("optimization_retryable_error_inner", optimization_run_id=optimization_run_id)
          raise
      except Exception as e:
          try:
              asyncio.run(
                  _update_optimization_run(
                      session_factory, optimization_run_id, status="failed"
                  )
              )
          except Exception:
              logger.warning("failed_to_update_run_status", optimization_run_id=optimization_run_id)
          raise OptimizationError(
              message=f"최적화 작업 실패: {e}",
              error_code="ASYNC_TASK_FAILED",
              details={"original_error": str(e)},
          ) from e
  ```

### Task 5: M3 API 엔드포인트 — 최적화 시작 (AC: #1, #3)

기존 M3 라우터(`app/api/v1/m3.py`)에 최적화 시작 엔드포인트를 추가한다.

- [ ] Task 5.1: 테스트 먼저 작성 (RED) — `tests/unit/app/test_m3_routes.py` (기존 파일에 추가)
  - **POST /api/v1/m3/optimization/start:**
    - 유효한 `OptimizationStartRequest` → 202 Accepted + task_id 반환 검증
    - Celery `run_optimization.delay()` 호출 검증 (config_json, evaluation_run_id, experiment_id)
    - `APIResponse` 형식 검증
    - 필수 필드 누락 → 422 ValidationError 검증
  - **GET /api/v1/m3/optimization/{optimization_run_id}:**
    - 존재하는 optimization_run_id → 200 OK + OptimizationRunRecord 데이터 반환
    - 존재하지 않는 id → 404 Not Found
  - **GET /api/v1/m3/optimization/{optimization_run_id}/status:**
    - Celery AsyncResult로 작업 상태 조회 → 200 OK + state, meta 반환

- [ ] Task 5.2: 구현 — `app/api/v1/m3.py` (기존 파일에 추가)
  ```python
  from modules.m3.schemas import (
      OptimizationStartRequest,
      OptimizationStartResponse,
  )

  @router.post("/optimization/start", status_code=202)
  def start_optimization(
      request: OptimizationStartRequest,
  ) -> APIResponse[OptimizationStartResponse]:
      """M3 최적화를 비동기로 시작한다.

      Celery 작업을 큐에 제출하고 task_id를 반환한다.
      """
      from core.tasks.m3_tasks import run_optimization

      task = run_optimization.delay(
          config_json=request.config.model_dump(mode="json"),
          evaluation_run_id=request.evaluation_run_id,
          experiment_id=request.experiment_id,
      )
      return APIResponse(
          status="success",
          data=OptimizationStartResponse(
              task_id=task.id,
              optimization_status="queued",
          ),
          metadata={"requested_at": datetime.now(UTC).isoformat()},
      )

  @router.get("/optimization/{optimization_run_id}")
  async def get_optimization_run(
      optimization_run_id: str,
      session: AsyncSession = Depends(get_db_session),
  ) -> APIResponse[dict]:
      """최적화 실행 기록을 조회한다."""
      ...

  @router.get("/optimization/{optimization_run_id}/status")
  def get_optimization_status(
      optimization_run_id: str,
  ) -> APIResponse[dict]:
      """Celery 작업 상태를 조회한다."""
      ...
  ```

  **요청/응답 스키마:**
  - `OptimizationStartRequest`, `OptimizationStartResponse`는 반드시 `modules/m3/schemas.py`에 정의한다 (이슈 #8: 스키마 위치 통일)
  - `app/api/v1/m3.py` 내부에 스키마 클래스를 정의하지 않는다 — import만 수행

### Task 6: M3Service DI 검증 — session_factory 불포함 확인 (AC: #1)

이슈 #1 결정에 따라 M3Service에 session_factory를 주입하지 않는다. DB 접근은 Celery 헬퍼의 독립 함수에서만 수행한다. 이 Task에서는 기존 M3Service 생성자가 session_factory 없이 정상 동작하는지 확인한다.

- [ ] Task 6.1: 테스트 확인 — `tests/unit/modules/test_m3_service.py` (기존 파일 확인)
  - **M3Service 생성자 검증:**
    - `session_factory` 파라미터가 없이 생성 가능한지 확인 (기존 호환성)
    - M3Service에 `_session_factory` 속성이 존재하지 않는지 확인
  - **DI 배선 검증:**
    - `get_m3_service()` 반환 인스턴스에 `session_factory` 주입이 없는지 확인
    - `app/dependencies.py`에서 `get_m3_service()`가 session_factory 없이 생성하는지 확인

- [ ] Task 6.2: 확인 — 기존 코드 변경 불필요
  - `modules/m3/service.py` — `__init__`에 `session_factory` 파라미터를 추가하지 않는다
    ```python
    def __init__(
        self,
        autorag_adapter: AutoRAGAdapter,
        storage_adapter: StorageAdapter,
        analyzer: M3Analyzer,
    ) -> None:
        self._autorag_adapter = autorag_adapter
        self._storage_adapter = storage_adapter
        self._analyzer = analyzer
        self._logger = structlog.get_logger(__name__)
    ```
  - `app/dependencies.py` — `get_m3_service()`에 session_factory 주입 없음 (기존 유지)
    ```python
    @lru_cache
    def get_m3_service() -> M3Service:
        autorag_adapter = get_autorag_adapter()
        storage_adapter = get_storage_adapter()
        analyzer = get_m3_analyzer()
        return M3Service(
            autorag_adapter=autorag_adapter,
            storage_adapter=storage_adapter,
            analyzer=analyzer,
        )
    ```

### Task 7: Pydantic 요청/응답 스키마 추가 (AC: #1, #3)

최적화 시작 관련 스키마를 `modules/m3/schemas.py`에 추가한다.

- [ ] Task 7.1: 테스트 먼저 작성 (RED) — `tests/unit/modules/test_m3_schemas.py` (기존 파일에 추가)
  - **OptimizationStartRequest:**
    - `config` (PipelineConfigRequest), `evaluation_run_id` (str), `experiment_id` (str) 필수 검증
    - 필수 필드 누락 시 ValidationError 검증
  - **OptimizationStartResponse:**
    - `task_id` (str), `optimization_status` (str) 필드 검증
  - **OptimizationRunResponse:**
    - DB 조회 결과를 직렬화하기 위한 응답 스키마
    - `id`, `status`, `total_trials`, `best_trial_id`, `improvement_rate`, `best_config`, `weak_points`, `artifact_path`, `started_at`, `completed_at` 필드 검증

- [ ] Task 7.2: 구현 — `modules/m3/schemas.py` (기존 파일에 추가)
  ```python
  class OptimizationStartRequest(BaseModel):
      """최적화 시작 요청."""
      config: PipelineConfigRequest
      evaluation_run_id: str
      experiment_id: str

  class OptimizationStartResponse(BaseModel):
      """최적화 시작 응답."""
      task_id: str
      optimization_status: str = "queued"

  class OptimizationRunResponse(BaseModel):
      """최적화 실행 기록 응답."""
      model_config = ConfigDict(from_attributes=True)

      id: str
      experiment_id: str
      evaluation_run_id: str
      status: str
      total_trials: int
      best_trial_id: int | None = None
      improvement_rate: float | None = None
      best_config: dict | None = None
      weak_points: list[dict] | None = None
      artifact_path: str | None = None
      started_at: datetime | None = None
      completed_at: datetime | None = None
      created_at: datetime
  ```

---

## Dev Notes

### 설계 결정: DB 기록 책임 통일 (리뷰 이슈 #1 반영)

**DB 기록은 Celery 헬퍼에서만 수행한다. M3Service.run_optimization()은 순수 최적화 로직만 반환한다.**

- `run_optimization()`은 PipelineConfigBuilder → AutoRAGAdapter → OptimizationResult 반환만 수행
- DB CRUD(`_create_optimization_run`, `_update_optimization_run`)는 `core/tasks/m3_tasks.py`의 모듈 레벨 독립 async 함수로 정의
- `_execute_optimization` 헬퍼가 DB 생성/갱신의 유일한 호출자
- M3Service `__init__`에 session_factory를 주입하지 않음
- on_failure 보상 로직에서 optimization_run_id는 task meta에서 읽어옴 (task 인자에 포함되지 않으므로)
- storage_adapter는 `_init_m3_worker_deps()` 반환값에서 직접 사용 (service의 private 속성 접근 금지)

### Story 4.1/4.2 코드 재사용 포인트 (핵심 — 반드시 읽을 것)

**이 Story의 핵심은 이미 구현된 컴포넌트들을 Celery 비동기 작업으로 조립하는 것이다.**

**Story 4.1에서 이미 구현된 메서드 (`core/adapters/autorag_adapter.py`):**
- `create_optimization_yaml(config)` — OptimizationYAMLConfig → YAML 직렬화 → S3 업로드, S3 경로 반환
- `run_optimization(config, timeout)` — YAML 임시 파일 생성 → `autorag evaluate` CLI 실행 → `parse_optimization_result()` → OptimizationResult
- `parse_optimization_result(result_dir)` — trial 디렉토리 파싱 → TrialResult 리스트 → 최적 trial + WeakPoint 추출 → OptimizationResult
- `extract_best_config(trial_path, output_path)` — `autorag extract_best_config` CLI 실행 → 추출된 YAML S3 업로드
- `_handle_optimization_error(operation, error)` — OptimizationError 변환

**Story 4.2에서 이미 구현된 컴포넌트:**
- `PipelineNodeRegistry` — 8개 노드별 모듈 레지스트리
- `MetricRegistry` — 3개 카테고리 지표 레지스트리
- `PipelineConfigBuilder` — 빌더 패턴으로 OptimizationYAMLConfig 생성
- `M3Service.create_pipeline_config(config_request)` — PipelineConfigBuilder → AutoRAGAdapter.create_optimization_yaml() 호출
- `PipelineConfigRequest` — 노드/모듈/지표 선택 스키마

**전체 최적화 플로우:**
```
PipelineConfigRequest (사용자 입력)
    ↓ PipelineConfigBuilder.build()
OptimizationYAMLConfig
    ↓ AutoRAGAdapter.create_optimization_yaml()
S3 경로 (config YAML)
    ↓ AutoRAGAdapter.run_optimization() → subprocess "autorag evaluate"
OptimizationResult (파싱된 결과)
    ↓ AutoRAGAdapter.extract_best_config()
S3 경로 (best config YAML)
    ↓ DB 기록 (OptimizationRunRecord)
최종 응답
```

### Celery 작업 패턴 (M2 참조 — 중요)

Story 3.7에서 구현된 `core/tasks/m2_tasks.py` 패턴을 따른다:

1. **`_init_worker_deps()` 헬퍼**: Worker 프로세스에서 DI 의존성을 표준화하여 생성 (AI-T1)
2. **`_M2TaskBase(celery_app.Task)`**: on_failure 보상 로직 (실패 시 status="failed" 갱신)
3. **`@celery_app.task(bind=True, ...)`**: autoretry_for, retry_backoff, max_retries
4. **동기 함수 내부에서 `asyncio.run()`**: 비동기 DB 메서드 호출
5. **`self.update_state(state="PROGRESS", meta=...)`**: 진행률 업데이트
6. **에러 분류**: ConnectionError/TimeoutError(재시도) vs OptimizationError(실패) vs Exception(래핑)

**M3 작업 특이 사항 (M2와의 차이):**
- M2에서는 `suite_id`와 `evaluation_run_id`를 인자로 받았지만, M3에서는 `config_json`(PipelineConfigRequest 직렬화)과 `evaluation_run_id`, `experiment_id`를 받는다
- M2에서는 M2Evaluator/M2RedTeamRunner를 Worker에서 생성했지만, M3에서는 M3Service가 모든 로직을 관리한다
- **DB 기록 책임:** M2에서는 M2Service가 DB 접근 (session 주입), M3에서는 Celery 헬퍼 독립 함수(`_create_optimization_run`, `_update_optimization_run`)가 DB 접근
- **on_failure 패턴:** M2에서는 args 인덱스로 evaluation_run_id를 꺼내지만, M3에서는 optimization_run_id가 task 인자에 없으므로 `self.backend.get_task_meta()` → meta에서 읽어옴
- **_init_m3_worker_deps 반환값:** tuple이 아닌 dict 형태 (`{"session_factory", "service", "storage_adapter", "cost_tracker"}`)
- **M3Service에 session_factory 미주입:** M3Service는 순수 최적화 로직만 수행하고 DB 접근 불필요
- 큐 이름: `"optimization"` (celery_app.py의 task_routes에 이미 `"m3.*": {"queue": "optimization"}` 설정됨)
- task name: `"m3.optimize"` (celery_app.py의 task_annotations에 이미 rate_limit/time_limit 설정됨)

### optimization_runs ORM 모델 필드 매핑

AC-2에서 정의한 컬럼 ↔ 코드 매핑:

| AC 컬럼 | ORM 필드 | 타입 | 설명 |
|---------|---------|------|------|
| id | TimestampMixin.id | UUID PK | 자동 생성 |
| experiment_id | experiment_id | UUID FK → experiments.id | 실험 연결 |
| evaluation_run_id | evaluation_run_id | UUID FK → evaluation_runs.id | 평가 실행 연결 |
| status | status | String(20) | pending/running/completed/failed |
| total_trials | total_trials | Integer | Grid Search 시도 횟수 |
| best_trial_id | best_trial_id | Integer | 최적 Trial 번호 |
| improvement_rate | improvement_rate | Float | 성능 개선율 (%) |
| best_config | best_config | JSONB | 최적 파이프라인 설정 |
| weak_points | weak_points | JSONB | WeakPoint 리스트 직렬화 |
| artifact_path | artifact_path | String(1024) | S3 결과 경로 |
| started_at | started_at | DateTime(tz) | 실행 시작 시각 |
| completed_at | completed_at | DateTime(tz) | 실행 완료 시각 |

### LLM 비용 추적 통합

- `LLMCostTracker`는 M3Service에 직접 주입하지 않는다 (AutoRAG CLI가 LLM을 내부적으로 호출하므로 개별 API 호출 추적이 어려움)
- 대신 Celery 작업에서 전체 시스템 처리 시간을 측정하고 결과에 포함한다
- AutoRAG CLI가 내부적으로 사용하는 LLM 비용은 AutoRAG 자체의 비용 추적 기능에 위임한다
- 향후 Story 4.7(P1)에서 AutoRAG 비용 로그 파싱 → LLMCostTracker 통합 가능

### 시간 측정 패턴 (NFR-P05 검증)

```python
import time

# 시스템 처리 시간 측정
sys_start = time.perf_counter()
# ... AutoRAGAdapter.run_optimization() 호출 ...
sys_elapsed = time.perf_counter() - sys_start

# LLM API 시간은 AutoRAG CLI 내부에서 처리됨 (직접 측정 불가)
# 대신 총 CLI 실행 시간 - 시스템 오버헤드 = LLM 추정 시간
# 정확한 분리는 AutoRAG 로그 파싱으로 가능 (P1)
```

### 아키텍처 규칙 준수 사항

- [x] **어댑터 패턴 (ADR-005)**: AutoRAG CLI 호출은 `core/adapters/autorag_adapter.py`에서만. modules/m3/에서 subprocess 직접 호출 금지
- [x] **내부 스키마 (ADR-002)**: OptimizationResult, WeakPoint는 `core/schemas/optimization_result.py` 사용. YAML/CSV 형식은 어댑터 내부에서만 처리
- [x] **예외 계층 (fatal #5)**: 모든 예외를 `OptimizationError(ARFBaseError)`로 변환
- [x] **Celery 큐 (ADR-004)**: 'optimization' 큐 사용 (task_routes 기설정)
- [x] **S3 경로 전달 (fatal #4)**: Celery 작업 인자에 config JSON만 전달, 대용량 데이터 직접 전달 금지
- [x] **DI (ADR-005)**: M3Service가 AutoRAGAdapter를 DI로 주입받아 사용
- [x] **의존성 방향 (ADR-001)**: app → modules → core 단방향만 허용. modules/m3에서 modules/m1, modules/m2 import 금지
- [x] **LLM 비용 추적 (ADR-008)**: 시스템 처리 시간 분리 측정 필수
- [x] **APIResponse 패턴**: 모든 API 엔드포인트에 `APIResponse[T]` 사용

### Testing Standards

- TDD: Red → Green → Refactor
- Mock 대상: AutoRAGAdapter (subprocess CLI), StorageAdapter (S3), DB 세션 (async)
- Mock autospec=True 필수 (AI-P2 회고 액션 아이템)
- 커버리지: 80% 이상 유지 (현재 90% 이상)
- Celery 작업 테스트: `@celery_app.task` 데코레이터의 설정 검증 + 비즈니스 로직 Mock 검증
- subprocess Mock 패턴: Story 3.4 PromptfooAdapter + Story 4.1 AutoRAGAdapter 참조
- DB 테스트: SQLAlchemy ORM 모델 컬럼/FK 검증 (실제 DB 없이 모델 정의 검증)
- Celery task 테스트에서 `celery_app.tasks[name]` 접근으로 등록 검증

### Project Structure Notes

**신규 파일:**
- `core/models/optimization_run.py` — OptimizationRunRecord ORM 모델
- `core/tasks/m3_tasks.py` — M3 Celery 작업 (run_optimization)
- `tests/unit/core/test_optimization_run_model.py` — ORM 모델 테스트
- `tests/unit/core/test_m3_tasks.py` — Celery 작업 테스트
- `alembic/versions/xxxx_add_optimization_runs_table.py` — 마이그레이션 (자동 생성)

**수정 파일:**
- `modules/m3/service.py` — run_optimization() 추가 (순수 최적화 로직만, DB 접근 없음, session_factory 주입 없음)
- `modules/m3/schemas.py` — OptimizationStartRequest, OptimizationStartResponse, OptimizationRunResponse 추가
- `app/api/v1/m3.py` — POST /optimization/start, GET /optimization/{id}, GET /optimization/{id}/status 추가 (스키마 import만, 클래스 정의 금지)
- `core/models/__init__.py` — OptimizationRunRecord export 추가
- `tests/unit/modules/test_m3_service.py` — run_optimization 테스트 추가 (DB CRUD 없음)
- `tests/unit/modules/test_m3_schemas.py` — 새 스키마 테스트 추가
- `tests/unit/app/test_m3_routes.py` — 새 엔드포인트 테스트 추가
- `tests/unit/core/test_m3_tasks.py` — DB CRUD 독립 함수 테스트 추가

### 의존성 방향 검증

```
app/api/v1/m3.py → modules/m3/service.py → core/adapters/autorag_adapter.py
                                          → core/schemas/optimization_result.py
                 → core/tasks/m3_tasks.py → modules/m3/service.py → core/
```
모두 app → modules → core 단방향. 위반 없음.

### 구현 순서 권장

1. **Task 1** — ORM 모델 + 마이그레이션 (전제 조건)
2. **Task 7** — 스키마 (Task 2, 5에서 사용)
3. **Task 6** — DI 검증 (session_factory 불포함 확인, 기존 코드 변경 불필요)
4. **Task 2** — M3Service.run_optimization() (순수 최적화 로직, DB 접근 없음)
5. **Task 3** — DB CRUD 독립 함수 (core/tasks/m3_tasks.py에 정의)
6. **Task 4** — Celery 작업 (DB CRUD 함수를 호출하는 _execute_optimization 포함)
7. **Task 5** — API 엔드포인트

### References

- [Source: core/adapters/autorag_adapter.py] — create_optimization_yaml(), run_optimization(), parse_optimization_result(), extract_best_config(), _handle_optimization_error()
- [Source: modules/m3/service.py] — M3Service (analyze_targets, get_pipeline_registry, create_pipeline_config)
- [Source: modules/m3/pipeline_config.py] — PipelineConfigBuilder
- [Source: modules/m3/schemas.py] — PipelineConfigRequest, PipelineRegistryResponse, NodeSelection, ModuleSelection
- [Source: core/schemas/optimization_result.py] — OptimizationResult, TrialResult, WeakPoint, SuggestedTestCase
- [Source: core/models/evaluation_run.py] — EvaluationRunRecord ORM 패턴 참조
- [Source: core/models/base.py] — Base, TimestampMixin
- [Source: core/tasks/m2_tasks.py] — Celery 비동기 작업 패턴 참조 (_init_worker_deps, _M2TaskBase, autoretry, on_failure)
- [Source: core/tasks/celery_app.py] — task_routes, task_annotations (m3.optimize 설정)
- [Source: app/dependencies.py] — get_m3_service(), get_session_factory()
- [Source: core/exceptions.py] — OptimizationError(ARFBaseError)
- [Source: core/schemas/response.py] — APIResponse
- [Source: app/api/v1/m3.py] — 기존 M3 라우터 (pipeline/registry, pipeline/config)
- [Source: _bmad-output/planning-artifacts/architecture.md#ADR-004] — Celery Canvas 오케스트레이션
- [Source: _bmad-output/planning-artifacts/architecture.md#ADR-005] — 어댑터 격리 전략
- [Source: _bmad-output/planning-artifacts/epics.md#Story-4.3] — AC 원문
- [Source: _bmad-output/project-context.md] — 구현 규칙, 코드 패턴

---

## Dev Agent Record

### Agent Model Used

(To be filled by Dev agent)

### Debug Log References

(To be filled by Dev agent)

### Completion Notes List

(To be filled by Dev agent)

### File List

(To be filled by Dev agent)
