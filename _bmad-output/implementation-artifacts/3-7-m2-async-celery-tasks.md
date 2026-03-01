# Story 3.7: M2 테스트 실행 비동기 처리

Status: done

## Story

As a QA 엔지니어,
I want 기능 평가와 보안 테스트가 백그라운드에서 비동기로 실행되기를,
So that 테스트 실행 중에도 다른 작업을 수행할 수 있다.

## Acceptance Criteria (BDD)

### AC-1: RAGAS 기반 메트릭 평가 Celery 작업

**Given** M2 평가 실행 요청이 있을 때
**When** `core/tasks/m2_tasks.py`의 `run_evaluation` 작업이 호출되면
**Then** RAGAS 기반 메트릭 평가가 `evaluation` 큐에서 비동기로 실행된다
**And** 작업 인자로 S3 파일 경로(suite_id, evaluation_run_id), 메트릭 이름 목록, agent 엔드포인트만 전달된다 (대용량 데이터 직접 전달 금지)
**And** Worker 내부에서 M2Evaluator를 생성하여 run_evaluation()을 호출한다
**And** 평가 완료 시 결과가 S3에 저장되고, EvaluationRunRecord가 갱신된다
**And** 작업 실패 시 EvaluationError(ARFBaseError 하위)가 발생한다

### AC-2: Promptfoo 기반 RED팀 테스트 Celery 작업

**Given** RED팀 테스트 실행 요청이 있을 때
**When** `core/tasks/m2_tasks.py`의 `run_redteam` 작업이 호출되면
**Then** Promptfoo 기반 RED팀 테스트가 `evaluation` 큐에서 비동기로 실행된다
**And** 작업 인자로 대상 URL, 카테고리 목록, 테스트 수 등 설정값만 전달된다
**And** Worker 내부에서 M2RedTeamRunner를 생성하여 run_redteam()을 호출한다
**And** 테스트 완료 시 결과가 S3에 저장되고, EvaluationRunRecord가 갱신된다
**And** 작업 실패 시 RedTeamError(ARFBaseError 하위)가 발생한다

### AC-3: 작업 상태 조회 API

**Given** 비동기 작업이 제출되었을 때
**When** GET /api/v1/m2/tasks/{task_id}/status를 호출하면
**Then** Celery AsyncResult를 통해 작업 상태(PENDING/STARTED/PROGRESS/SUCCESS/FAILURE)를 반환한다
**And** PROGRESS 상태일 때 진행률 메타데이터(completed/total)가 포함된다
**And** SUCCESS 상태일 때 결과 요약(evaluation_run_id, artifact_path)이 포함된다
**And** FAILURE 상태일 때 에러 정보(error_code, message)가 포함된다
**And** APIResponse 표준 형식으로 응답된다

### AC-4: 비동기 실행 엔드포인트

**Given** 기존 동기 평가/RED팀 엔드포인트가 있을 때
**When** POST /api/v1/m2/evaluate/async 및 POST /api/v1/m2/redteam/async를 호출하면
**Then** Celery 작업이 제출되고, task_id가 즉시 반환된다
**And** 기존 동기 엔드포인트(POST /evaluate, POST /redteam)는 그대로 유지된다
**And** 비동기 엔드포인트는 EvaluationRunRecord를 "pending" 상태로 생성한 뒤 작업을 제출한다
**And** 응답에 task_id와 evaluation_run_id가 포함된다

### AC-5: 지수 백오프 재시도

**Given** Celery 작업 실행 중 ConnectionError 또는 TimeoutError가 발생할 때
**When** 재시도 정책이 적용되면
**Then** 지수 백오프(retry_backoff=True)로 최대 3회 재시도한다
**And** 재시도 간격은 지수적으로 증가한다 (retry_backoff_max=600)
**And** 3회 재시도 후에도 실패하면 EvaluationRunRecord 상태를 "failed"로 갱신하고 에러를 기록한다

**커버하는 요구사항:** AR-003(Celery 비동기 작업)

---

## Tasks / Subtasks

### Task 1: M2 Celery 작업 정의 — run_evaluation (AC: #1, #5)

RAGAS 기반 메트릭 평가를 비동기로 실행하는 Celery 작업을 정의한다.

- [ ] Task 1.1: 테스트 먼저 작성 (RED) -- `tests/unit/core/test_m2_tasks.py`
  - **run_evaluation 작업 등록 검증:**
    - celery_app에 "m2.evaluate" 이름으로 작업이 등록되어 있는지 확인
    - task_routes에 의해 evaluation 큐로 라우팅되는지 확인
  - **정상 실행 흐름:**
    - suite_id(str), evaluation_run_id(str), metric_names(list[str]) 인자 전달
    - Worker 내부에서 M2Evaluator.run_evaluation() 호출 검증
    - M2Service.update_evaluation_run()으로 상태 갱신(running -> completed) 검증
    - 결과 S3 저장 호출 검증
    - 반환값이 dict 형태로 직렬화되는지 검증
  - **EvaluationError 발생 시:**
    - run_evaluation 실패 -> EvaluationError 전파 검증
    - EvaluationRunRecord status "failed" 갱신 검증
  - **ConnectionError/TimeoutError 재시도:**
    - autoretry_for에 ConnectionError, TimeoutError 포함 검증
    - max_retries=3, retry_backoff=True 검증
    - 재시도 3회 소진 후 최종 실패 시 EvaluationRunRecord status="failed" 갱신 검증
  - Mock 범위: StorageAdapter, DB Session, RAGASAdapter, LLMCostTracker -> Mock 허용 (외부 서비스). M2Evaluator, M2Service -> Mock 금지 (내부 모듈, `_init_worker_deps`에서 주입한 어댑터 Mock으로 간접 테스트). autospec=True 강제 (AI-P2)

- [ ] Task 1.2: `core/tasks/m2_tasks.py` 구현 (GREEN) -- run_evaluation 작업
  - `@celery_app.task` 데코레이터:
    ```python
    @celery_app.task(
        bind=True,
        name="m2.evaluate",
        autoretry_for=(ConnectionError, TimeoutError),
        retry_backoff=True,
        retry_backoff_max=600,
        retry_jitter=True,
        max_retries=3,
    )
    def run_evaluation(
        self,
        suite_id: str,
        evaluation_run_id: str,
        metric_names: list[str],
        agent_endpoint: str,
    ) -> dict:
    ```
  - Worker 내부 흐름:
    1. `self.update_state(state="PROGRESS", meta={"step": "initializing", "completed": 0, "total": 4})` 진행률 업데이트
    2. Worker 프로세스에서 DI 직접 생성 (M1 패턴 참조): DB 세션, StorageAdapter, RAGASAdapter, PromptfooAdapter, LLMCostTracker (`_init_worker_deps()` 5-tuple)
    3. M2Service 생성 -> `update_evaluation_run(run_id, status="running")` 호출 + `self.update_state(state="PROGRESS", meta={"step": "running", "completed": 1, "total": 4})`
    4. M2Evaluator 생성 -> `run_evaluation(suite_id, metric_names)` 호출 + `self.update_state(state="PROGRESS", meta={"step": "evaluating", "completed": 2, "total": 4})`
    5. 결과를 S3에 JSON 저장 (`evaluations/{evaluation_run_id}/results.json`) + `self.update_state(state="PROGRESS", meta={"step": "saving", "completed": 3, "total": 4})`
    6. M2Service -> `update_evaluation_run(run_id, status="completed", aggregate_metrics=..., artifact_path=...)` 호출
    7. result dict 반환
  - 에러 핸들링:
    - EvaluationError -> `update_evaluation_run(run_id, status="failed")` 후 re-raise
    - 기타 Exception -> EvaluationError 래핑 후 동일 처리
  - **AI-T1 (Worker 초기화 표준화):** `_init_worker_deps()` 헬퍼 함수로 DI 생성 로직을 표준화한다
    ```python
    def _init_worker_deps():
        """Worker 프로세스에서 DI 의존성을 생성한다 (표준화된 초기화).

        5-tuple 반환: (session_factory, storage_adapter, ragas_adapter, promptfoo_adapter, cost_tracker)
        run_evaluation에서는 ragas_adapter만, run_redteam에서는 promptfoo_adapter만 사용하지만,
        공통 헬퍼이므로 모두 생성하여 반환한다. 불필요한 것은 호출자가 무시한다.
        """
        import os
        from core.adapters.promptfoo_adapter import PromptfooAdapter
        from core.adapters.ragas_adapter import RAGASAdapter
        from core.adapters.storage_adapter import StorageAdapter
        from core.database import get_session_factory, init_db
        from core.middleware.cost_tracker import LLMCostTracker

        init_db(os.getenv("DATABASE_URL", "postgresql://localhost:5432/tips_arf2"))
        session_factory = get_session_factory()
        storage_adapter = StorageAdapter(
            endpoint_url=os.getenv("S3_ENDPOINT_URL", "http://minio:9000"),
            access_key=os.getenv("S3_ACCESS_KEY", "minioadmin"),
            secret_key=os.getenv("S3_SECRET_KEY", "minioadmin"),
            default_bucket=os.getenv("S3_BUCKET_NAME", "tips-arf2"),
        )
        ragas_adapter = RAGASAdapter(storage_adapter=storage_adapter)
        promptfoo_adapter = PromptfooAdapter()
        cost_tracker = LLMCostTracker(session_factory=session_factory)
        return session_factory, storage_adapter, ragas_adapter, promptfoo_adapter, cost_tracker
    ```

---

### Task 2: M2 Celery 작업 정의 — run_redteam (AC: #2, #5)

Promptfoo 기반 RED팀 테스트를 비동기로 실행하는 Celery 작업을 정의한다.

- [ ] Task 2.1: 테스트 먼저 작성 (RED) -- `tests/unit/core/test_m2_tasks.py`에 추가
  - **run_redteam 작업 등록 검증:**
    - celery_app에 "m2.redteam" 이름으로 작업이 등록되어 있는지 확인
    - evaluation 큐 라우팅 검증
  - **정상 실행 흐름:**
    - target_url(str), evaluation_run_id(str), categories(list[str]), num_tests(int) 인자 전달
    - Worker 내부에서 M2RedTeamRunner.run_redteam() 호출 검증
    - M2Service.update_evaluation_run()으로 상태 갱신(running -> completed) 검증
    - 결과 S3 저장 호출 검증
  - **RedTeamError 발생 시:**
    - run_redteam 실패 -> RedTeamError 전파 검증
    - EvaluationRunRecord status "failed" 갱신 검증
  - **재시도 정책:**
    - autoretry_for에 ConnectionError, TimeoutError 포함
    - max_retries=3 검증
    - 재시도 3회 소진 후 최종 실패 시 EvaluationRunRecord status="failed" 갱신 검증
  - Mock 범위: StorageAdapter, PromptfooAdapter, DB Session, LLMCostTracker -> Mock 허용 (외부 서비스). M2RedTeamRunner, M2Service -> Mock 금지 (내부 모듈, `_init_worker_deps`에서 주입한 어댑터 Mock으로 간접 테스트). autospec=True 강제 (AI-P2)

- [ ] Task 2.2: `core/tasks/m2_tasks.py`에 run_redteam 작업 추가 (GREEN)
  - `@celery_app.task` 데코레이터:
    ```python
    @celery_app.task(
        bind=True,
        name="m2.redteam",
        autoretry_for=(ConnectionError, TimeoutError),
        retry_backoff=True,
        retry_backoff_max=600,
        retry_jitter=True,
        max_retries=3,
    )
    def run_redteam(
        self,
        target_url: str,
        evaluation_run_id: str,
        categories: list[str],
        num_tests: int = 5,
        api_key: str | None = None,
        target_label: str = "test-agent",
        timeout: int = 3600,
    ) -> dict:
    ```
  - Worker 내부 흐름:
    1. `self.update_state(state="PROGRESS", meta={"step": "initializing", "completed": 0, "total": 4})` 진행률 업데이트
    2. DI 생성 (`_init_worker_deps()` 5-tuple) + `self.update_state(state="PROGRESS", meta={"step": "deps_ready", "completed": 1, "total": 4})`
    3. M2Service -> `update_evaluation_run(run_id, status="running")`
    4. RedTeamRequest 생성 -> M2RedTeamRunner.run_redteam() 호출 + `self.update_state(state="PROGRESS", meta={"step": "testing", "completed": 2, "total": 4})`
    5. 결과를 S3에 JSON 저장 (`evaluations/{evaluation_run_id}/redteam_results.json`) + `self.update_state(state="PROGRESS", meta={"step": "saving", "completed": 3, "total": 4})`
    6. M2Service -> `update_evaluation_run(run_id, status="completed", security_findings_count=..., artifact_path=...)`
    7. result dict 반환
  - 에러 핸들링: RedTeamError, PromptfooTimeoutError, PromptfooExecutionError -> "failed" 갱신 후 re-raise
  - **celery_app.py 기존 어노테이션과의 관계:** `m2.redteam` 작업은 이미 `task_annotations`에 `time_limit=7200, soft_time_limit=6000`이 설정되어 있음 (Story 1.7에서 구성)

---

### Task 3: 작업 상태 조회 API 엔드포인트 (AC: #3)

Celery AsyncResult를 통해 작업 상태를 조회하는 엔드포인트를 구현한다.

- [ ] Task 3.1: 테스트 먼저 작성 (RED) -- `tests/unit/app/test_m2_api.py`에 추가
  - **GET /api/v1/m2/tasks/{task_id}/status:**
    - PENDING 상태 -> `{"state": "PENDING", "progress": null}` 반환
    - STARTED 상태 -> `{"state": "STARTED", "progress": {"step": "initializing", "completed": 0, "total": 4}}` 반환
    - PROGRESS 상태 -> `{"state": "PROGRESS", "progress": {"step": "evaluating", "completed": 5, "total": 10}}` 반환
    - SUCCESS 상태 -> `{"state": "SUCCESS", "result": {...}}` 반환
    - FAILURE 상태 -> `{"state": "FAILURE", "error": {"code": "EVALUATION_FAILED", "message": "..."}}` 반환
    - 잘못된 task_id -> PENDING 반환 (Celery 기본 동작: 알 수 없는 task도 PENDING)
    - APIResponse 형식 검증
  - **응답 스키마 테스트:**
    - TaskStatusResponse 모델 유효성 검증

- [ ] Task 3.2: 스키마 정의 -- `modules/m2/schemas.py`에 추가
  - `TaskStatusResponse` Pydantic 모델:
    ```python
    class TaskStatusResponse(BaseModel):
        task_id: str
        state: str  # PENDING, STARTED, PROGRESS, SUCCESS, FAILURE, RETRY
        progress: dict | None = None
        result: dict | None = None
        error: dict | None = None
    ```
  - `AsyncTaskSubmitResponse` Pydantic 모델:
    ```python
    class AsyncTaskSubmitResponse(BaseModel):
        task_id: str
        evaluation_run_id: UUID
        status: str = "submitted"
    ```

- [ ] Task 3.3: `app/api/v1/m2.py`에 엔드포인트 구현 (GREEN)
  ```python
  @router.get("/tasks/{task_id}/status")
  async def get_task_status(task_id: str) -> APIResponse[TaskStatusResponse]:
      from core.tasks.celery_app import celery_app

      result = celery_app.AsyncResult(task_id)
      progress = None
      task_result = None
      error = None

      if result.state == "PROGRESS":
          progress = result.info
      elif result.state == "SUCCESS":
          task_result = result.result
      elif result.state == "FAILURE":
          exc = result.result
          if isinstance(exc, ARFBaseError):
              error = {"code": exc.error_code, "message": exc.message}
          else:
              error = {"code": "UNKNOWN_ERROR", "message": str(exc)}

      return APIResponse(
          status="success",
          data=TaskStatusResponse(
              task_id=task_id,
              state=result.state,
              progress=progress,
              result=task_result,
              error=error,
          ),
          metadata={"requested_at": datetime.now(timezone.utc).isoformat()},
      )
  ```

---

### Task 4: 비동기 실행 엔드포인트 (AC: #4)

기존 동기 엔드포인트와 병행하는 비동기 버전을 추가한다.

- [ ] Task 4.1: 테스트 먼저 작성 (RED) -- `tests/unit/app/test_m2_api.py`에 추가
  - **POST /api/v1/m2/evaluate/async:**
    - 정상 요청 -> task_id, evaluation_run_id 반환 (HTTP 202 Accepted)
    - EvaluationRunRecord가 "pending" 상태로 생성되었는지 검증
    - Celery send_task 호출 검증 (task name: "m2.evaluate", queue: "evaluation")
    - 응답이 AsyncTaskSubmitResponse 형식인지 검증
  - **POST /api/v1/m2/redteam/async:**
    - 정상 요청 -> task_id, evaluation_run_id 반환 (HTTP 202 Accepted)
    - EvaluationRunRecord가 "pending" 상태로 생성되었는지 검증
    - Celery send_task 호출 검증 (task name: "m2.redteam", queue: "evaluation")
  - Mock 범위: celery_app.send_task -> Mock 허용 (외부 Redis 의존). DB Session (AsyncSession), StorageAdapter -> Mock 허용 (외부 서비스). M2Service -> Mock 금지 (내부 모듈, DB/Storage Mock으로 간접 테스트). autospec=True 강제 (AI-P2)

- [ ] Task 4.2: `app/api/v1/m2.py`에 비동기 엔드포인트 구현 (GREEN)
  ```python
  @router.post("/evaluate/async", status_code=202)
  async def run_evaluation_async(
      request: MetricSelectionRequest,
      session: AsyncSession = Depends(get_db_session),
      storage_adapter: StorageAdapter = Depends(get_storage_adapter),
  ) -> APIResponse[AsyncTaskSubmitResponse]:
      """비동기 평가 실행. Celery 작업을 제출하고 task_id를 반환한다."""
      # 1. EvaluationRunRecord 생성 (pending)
      service = M2Service(session=session, storage_adapter=storage_adapter)
      record = await service.create_evaluation_run(
          experiment_id=request.experiment_id,  # 추가 필드 필요 -- 아래 Dev Notes 참조
          suite_id=request.suite_id,
          agent_endpoint="async",
      )

      # 2. Celery 작업 제출
      from core.tasks.m2_tasks import run_evaluation
      task = run_evaluation.apply_async(
          args=[
              str(request.suite_id),
              str(record.id),
              request.metric_names,
              "async",  # agent_endpoint
          ],
          queue="evaluation",
      )

      return APIResponse(
          status="success",
          data=AsyncTaskSubmitResponse(
              task_id=task.id,
              evaluation_run_id=record.id,
          ),
          metadata={"requested_at": datetime.now(timezone.utc).isoformat()},
      )
  ```

  ```python
  @router.post("/redteam/async", status_code=202)
  async def run_redteam_async(
      request: RedTeamRequest,
      session: AsyncSession = Depends(get_db_session),
      storage_adapter: StorageAdapter = Depends(get_storage_adapter),
  ) -> APIResponse[AsyncTaskSubmitResponse]:
      """비동기 RED팀 테스트 실행. Celery 작업을 제출하고 task_id를 반환한다."""
      # 1. EvaluationRunRecord 생성 (pending)
      service = M2Service(session=session, storage_adapter=storage_adapter)
      record = await service.create_evaluation_run(
          experiment_id=request.experiment_id,
          suite_id=request.suite_id,
          agent_endpoint=str(request.target_url),
      )

      # 2. Celery 작업 제출
      from core.tasks.m2_tasks import run_redteam
      task = run_redteam.apply_async(
          args=[
              str(request.target_url),
              str(record.id),
              request.categories,
              request.num_tests,
          ],
          kwargs={
              "api_key": request.api_key,
              "target_label": request.target_label,
              "timeout": request.timeout,
          },
          queue="evaluation",
      )

      return APIResponse(
          status="success",
          data=AsyncTaskSubmitResponse(
              task_id=task.id,
              evaluation_run_id=record.id,
          ),
          metadata={"requested_at": datetime.now(timezone.utc).isoformat()},
      )
  ```

---

### Task 5: 비동기 요청 스키마 확장 (AC: #4)

비동기 엔드포인트에서 EvaluationRunRecord 생성에 필요한 experiment_id를 받기 위해 요청 스키마를 확장한다.

- [ ] Task 5.1: 테스트 먼저 작성 (RED) -- `tests/unit/modules/test_m2_schemas.py`에 추가
  - AsyncEvaluationRequest: experiment_id(UUID) + suite_id(UUID) + metric_names(list[str]) 유효성 검증
  - AsyncRedTeamRequest: experiment_id(UUID) + suite_id(UUID) + RedTeamRequest 기존 필드 유효성 검증

- [ ] Task 5.2: `modules/m2/schemas.py`에 비동기 요청 스키마 추가 (GREEN)
  ```python
  class AsyncEvaluationRequest(BaseModel):
      """비동기 평가 실행 요청.

      MetricSelectionRequest에 experiment_id를 추가한 버전.
      """
      experiment_id: UUID
      suite_id: UUID
      metric_names: list[str] = Field(..., min_length=1)
      agent_endpoint: str = Field(default="async", description="평가 대상 Agent URL")

  class AsyncRedTeamRequest(BaseModel):
      """비동기 RED팀 테스트 요청.

      RedTeamRequest에 experiment_id와 suite_id를 추가한 버전.
      suite_id는 create_evaluation_run의 필수 인자이므로 필수값이다.
      RED팀 테스트도 특정 TestSuite에 대해 실행할 수 있으며,
      DB 컬럼(nullable=False) 계약을 유지한다.
      """
      experiment_id: UUID
      suite_id: UUID
      target_url: HttpUrl
      api_key: str | None = Field(default=None)
      target_label: str = Field(default="test-agent", max_length=100)
      categories: list[str] = Field(..., min_length=1)
      num_tests: int = Field(default=5, ge=1, le=100)
      timeout: int = Field(default=3600, ge=60, le=86400)
  ```

  Task 4.2의 비동기 엔드포인트에서 이 스키마를 사용하도록 업데이트한다.

---

### Task 6: DI 배선 및 import 업데이트 (AC: #1, #2, #3, #4)

- [ ] Task 6.1: `app/api/v1/m2.py`에서 신규 import 추가
  - TaskStatusResponse, AsyncTaskSubmitResponse, AsyncEvaluationRequest, AsyncRedTeamRequest import
  - core.tasks.celery_app (AsyncResult용), core.exceptions (ARFBaseError용) import

- [ ] Task 6.2: DI 배선 검증 테스트 -- `tests/unit/app/test_m2_api.py`에 추가
  - GET /api/v1/m2/tasks/{task_id}/status 경로 등록 확인
  - POST /api/v1/m2/evaluate/async 경로 등록 확인
  - POST /api/v1/m2/redteam/async 경로 등록 확인

---

### Task 7: 전체 품질 검사 (AC: #1~#5)

- [ ] Task 7.1: 린트 + 포매팅 검사
  ```bash
  black .
  ruff check .
  ```

- [ ] Task 7.2: 전체 테스트 + 커버리지 실행
  ```bash
  pytest --cov=app --cov=core --cov=modules --cov-report=term-missing
  ```
  - 기존 Story 3.1~3.6 테스트 리그레션 없음 확인
  - 커버리지 80% 이상 유지 확인

---

## Dev Notes

### M1 Celery 패턴 참조 (필수)

`core/tasks/m1_tasks.py`의 `run_batch_generation` 작업이 확립한 패턴을 따른다:

| 패턴 | M1 (run_batch_generation) | M2 (run_evaluation) | M2 (run_redteam) |
|------|--------------------------|---------------------|-------------------|
| 작업 이름 | `m1.batch_generate` | `m2.evaluate` | `m2.redteam` |
| 큐 | generation | evaluation | evaluation |
| 인자 | experiment_id, suite_name, items | suite_id, evaluation_run_id, metric_names, agent_endpoint | target_url, evaluation_run_id, categories, num_tests, ... |
| Service 생성 | M1Service (Worker 내부 DI) | M2Evaluator + M2Service (Worker 내부 DI) | M2RedTeamRunner + M2Service (Worker 내부 DI) |
| async/sync | asyncio.run() 래핑 | asyncio.run() 래핑 | asyncio.run() 래핑 |
| 진행률 | update_state(PROGRESS) | update_state(PROGRESS) | update_state(PROGRESS) |
| 재시도 | autoretry_for, max_retries=3 | autoretry_for, max_retries=3 | autoretry_for, max_retries=3 |
| 에러 | DataGenerationError | EvaluationError | RedTeamError |

핵심 공통 패턴:
1. Celery Worker는 동기 환경이므로 `asyncio.run()`으로 async 코드를 실행한다
2. Worker 내부에서 DI 의존성을 직접 생성한다 (FastAPI DI와 별도)
3. DB 미초기화 대비 `init_db()` 멱등 호출
4. 대용량 데이터는 S3 파일 경로로만 전달

### AI-T1: Worker 초기화 표준화

M1과 M2에서 공통으로 사용하는 Worker DI 초기화 로직을 `_init_worker_deps()` 헬퍼 함수로 추출한다:

```python
# core/tasks/m2_tasks.py 상단

def _init_worker_deps():
    """Worker 프로세스에서 DI 의존성을 표준화하여 생성한다.

    M2 Celery 작업에서 공통으로 필요한 의존성을 일괄 생성한다.
    DB 초기화는 멱등(idempotent)하므로 여러 번 호출해도 안전하다.
    """
    import os
    from core.adapters.promptfoo_adapter import PromptfooAdapter
    from core.adapters.ragas_adapter import RAGASAdapter
    from core.adapters.storage_adapter import StorageAdapter
    from core.database import get_session_factory, init_db
    from core.middleware.cost_tracker import LLMCostTracker

    init_db(os.getenv("DATABASE_URL", "postgresql://localhost:5432/tips_arf2"))
    session_factory = get_session_factory()
    storage_adapter = StorageAdapter(
        endpoint_url=os.getenv("S3_ENDPOINT_URL", "http://minio:9000"),
        access_key=os.getenv("S3_ACCESS_KEY", "minioadmin"),
        secret_key=os.getenv("S3_SECRET_KEY", "minioadmin"),
        default_bucket=os.getenv("S3_BUCKET_NAME", "tips-arf2"),
    )
    ragas_adapter = RAGASAdapter(storage_adapter=storage_adapter)
    promptfoo_adapter = PromptfooAdapter()
    cost_tracker = LLMCostTracker(session_factory=session_factory)
    return session_factory, storage_adapter, ragas_adapter, promptfoo_adapter, cost_tracker
```

이 패턴으로:
- 각 작업 함수에서 중복된 DI 생성 코드를 제거
- 향후 M3 작업에서도 동일한 패턴으로 확장 가능
- Worker 초기화 실패 시 진단이 한 곳에서 가능

**참고**: M1의 `_async_batch_generate`에서는 인라인으로 DI를 생성했지만, M2에서는 두 개 작업(evaluate + redteam)이 있으므로 공통 헬퍼가 더 적절하다.

### AI-C3: 보상 로직 표준화

Celery 작업 실패 시 EvaluationRunRecord를 "failed"로 갱신하는 보상 로직을 표준화한다:

```python
# run_evaluation, run_redteam 공통 에러 핸들링 패턴
try:
    result = asyncio.run(_async_run_evaluation(...))
    return result
except (EvaluationError, RedTeamError) as e:
    # 도메인 에러: 상태 갱신 후 re-raise
    asyncio.run(_update_run_status_failed(evaluation_run_id, str(e)))
    raise
except Exception as e:
    # 예상치 못한 에러: 래핑 후 상태 갱신
    asyncio.run(_update_run_status_failed(evaluation_run_id, str(e)))
    raise EvaluationError(
        message=f"작업 실패: {e}",
        error_code="ASYNC_TASK_FAILED",
        details={"original_error": str(e)},
    ) from e
```

### 아키텍처 준수 사항

#### ADR-001: 모듈러 모놀리스 -- 의존성 방향

이 Story의 의존성:
```
core/tasks/m2_tasks.py         <- modules/m2/evaluator.py (M2Evaluator)
                                <- modules/m2/redteam.py (M2RedTeamRunner)
                                <- modules/m2/service.py (M2Service)
                                <- core/adapters/ragas_adapter.py (RAGASAdapter)
                                <- core/adapters/promptfoo_adapter.py (PromptfooAdapter)
                                <- core/adapters/storage_adapter.py (StorageAdapter)
                                <- core/middleware/cost_tracker.py (LLMCostTracker)
                                <- core/database.py (init_db, get_session_factory)
                                <- core/exceptions.py (EvaluationError, RedTeamError)
                                <- core/tasks/celery_app.py (celery_app)

app/api/v1/m2.py               <- modules/m2/schemas.py (비동기 스키마)
                                <- core/tasks/m2_tasks.py (작업 함수)
                                <- core/tasks/celery_app.py (AsyncResult)
                                <- modules/m2/service.py (M2Service)
```

의존성 방향:
- `core/tasks/` -> `modules/` (Worker 내부에서 Service 생성): core에서 modules 참조이므로 역방향처럼 보이지만, **Celery Worker는 독립 프로세스에서 실행되므로 런타임 DI로 처리**. M1의 기존 패턴과 동일.
- `app/` -> `modules/`, `app/` -> `core/` (정방향): 정상

#### ADR-004: Celery Canvas 오케스트레이션

이 Story에서는 개별 작업(evaluate, redteam)만 정의한다. Canvas chain/chord를 사용한 파이프라인 오케스트레이션은 Epic 5 (Story 5.1)에서 구현한다.

#### ADR-006: Celery 큐 라우팅

- M2 작업은 `evaluation` 큐로 라우팅 (celery_app.py의 task_routes: `"m2.*" -> "evaluation"`)
- `m2.redteam`은 이미 `task_annotations`에 time_limit/soft_time_limit 설정됨 (Story 1.7)
- 추가 어노테이션 불필요 (기존 설정 유지)

### Celery 데이터 전달 규칙 (fatal_implications #4)

| 인자 | 타입 | 용도 | 대용량 여부 |
|------|------|------|------------|
| suite_id | str (UUID) | TestSuite 조회 키 | 아님 (~36 bytes) |
| evaluation_run_id | str (UUID) | DB 레코드 키 | 아님 (~36 bytes) |
| metric_names | list[str] | 평가할 메트릭 목록 | 아님 (~100 bytes) |
| agent_endpoint | str | Agent URL | 아님 (~200 bytes) |
| target_url | str | RED팀 대상 URL | 아님 (~200 bytes) |
| categories | list[str] | RED팀 카테고리 | 아님 (~100 bytes) |
| num_tests | int | 테스트 수 | 아님 (4 bytes) |

**모든 인자가 설정값/키 수준이며 대용량 데이터가 아님.** TestSuite 데이터는 Worker가 DB+S3에서 직접 로딩한다.

### 에러 핸들링 패턴 (AC-5: 재시도 + 상태 갱신)

```
[작업 시작]
    |
    v
[M2Service.update_evaluation_run(status="running")]
    |
    v
[평가/RED팀 실행]
    |--- ConnectionError/TimeoutError --> [Celery 자동 재시도 (최대 3회)]
    |                                          |--- 3회 초과 --> [status="failed" 갱신]
    |--- EvaluationError/RedTeamError --> [status="failed" 갱신] --> [re-raise]
    |--- Exception                    --> [EvaluationError 래핑] --> [status="failed" 갱신] --> [re-raise]
    |
    v
[결과 S3 저장]
    |
    v
[M2Service.update_evaluation_run(status="completed", ...)]
    |
    v
[result dict 반환]
```

**재시도 중 상태 관리**: ConnectionError/TimeoutError로 재시도되는 동안 status는 "running" 상태를 유지한다. 3회 모두 실패한 후 Celery가 최종 실패를 보고할 때 `on_failure` 또는 에러 핸들링 블록에서 "failed"로 갱신한다.

### 기존 동기 엔드포인트와의 관계

| 엔드포인트 | 유형 | 용도 |
|-----------|------|------|
| `POST /api/v1/m2/evaluate` | 동기 | 소규모 평가, 즉시 결과 필요 시 |
| `POST /api/v1/m2/evaluate/async` | **비동기 (신규)** | 대규모 평가, 백그라운드 실행 |
| `POST /api/v1/m2/redteam` | 동기 | 소규모 RED팀 테스트 |
| `POST /api/v1/m2/redteam/async` | **비동기 (신규)** | 대규모 RED팀 테스트, 장시간 실행 |
| `GET /api/v1/m2/tasks/{task_id}/status` | 조회 | **비동기 작업 상태 폴링** |

기존 동기 엔드포인트는 그대로 유지하여 하위 호환성을 보장한다.

### 테스트 전략

#### TDD 순서 (red -> green -> refactor)

**Phase 1: Celery 작업 (Task 1, 2)**
1. RED: m2_tasks.py의 run_evaluation/run_redteam 작업 테스트 -> 실패 (파일 미존재)
2. GREEN: core/tasks/m2_tasks.py 구현 -> 통과
3. REFACTOR: _init_worker_deps() 추출, 공통 에러 핸들링 정리

**Phase 2: 상태 조회 (Task 3)**
1. RED: GET /tasks/{task_id}/status 테스트 -> 실패 (엔드포인트 미존재)
2. GREEN: m2.py에 상태 조회 엔드포인트 추가 -> 통과
3. REFACTOR: TaskStatusResponse 정리

**Phase 3: 비동기 엔드포인트 (Task 4, 5)**
1. RED: POST /evaluate/async, POST /redteam/async 테스트 -> 실패
2. GREEN: 비동기 엔드포인트 구현 -> 통과
3. REFACTOR: 스키마 정리

**Phase 4: DI + 통합 (Task 6)**
1. RED: DI 배선 검증 -> 실패 (필요 시)
2. GREEN: import/라우팅 수정 -> 통과

#### Mock 사용 범위

| 대상 | Mock 허용 여부 | 이유 |
|------|-------------|------|
| `RAGASAdapter` | **허용** | 외부 서비스 (RAGAS) |
| `PromptfooAdapter` | **허용** | 외부 서비스 (Promptfoo CLI) |
| `StorageAdapter` | **허용** | 외부 서비스 (S3/MinIO) |
| `DB Session` (AsyncSession) | **허용** | 외부 DB 의존 |
| `LLMCostTracker` | **허용** | DB 의존 외부 서비스 |
| `celery_app.AsyncResult` | **허용** | 외부 Redis 의존 |
| `celery_app.send_task` | **허용** | 외부 Redis 의존 |
| `M2Evaluator` | **금지** | 내부 모듈 (어댑터 Mock으로 간접 테스트) |
| `M2RedTeamRunner` | **금지** | 내부 모듈 (어댑터 Mock으로 간접 테스트) |
| `M2Service` | **금지** | 내부 모듈 (DB/Storage Mock으로 간접 테스트) |
| `EvaluationError`, `RedTeamError` | **금지** | 내부 예외 클래스 |
| `TaskStatusResponse`, `AsyncTaskSubmitResponse` | **금지** | 내부 스키마 |

**주의**: Celery 작업 자체의 단위 테스트에서는 Worker 내부 DI 초기화를 패치해야 한다. `_init_worker_deps` 함수를 Mock으로 대체하여 어댑터 Mock을 주입하는 방식을 사용한다.

```python
# Celery 작업 테스트 패턴
@patch("core.tasks.m2_tasks._init_worker_deps")
def test_run_evaluation(mock_init_deps):
    mock_session_factory = AsyncMock()
    mock_storage = Mock(spec=StorageAdapter)
    mock_ragas = Mock(spec=RAGASAdapter)
    mock_promptfoo = Mock(spec=PromptfooAdapter)
    mock_cost = Mock(spec=LLMCostTracker)
    mock_init_deps.return_value = (
        mock_session_factory, mock_storage, mock_ragas, mock_promptfoo, mock_cost
    )
    # ... 작업 호출 및 검증
```

#### Mock autospec=True 강제 (AI-P2)

모든 Mock에 `autospec=True` 또는 `spec=TargetClass`를 사용한다:
```python
mock_storage = Mock(spec=StorageAdapter)
mock_ragas = Mock(spec=RAGASAdapter)
mock_promptfoo = Mock(spec=PromptfooAdapter)
mock_session = AsyncMock(spec=AsyncSession)
mock_cost_tracker = Mock(spec=LLMCostTracker)
```

### EvaluationRunRecord와 M2Service 활용 (AC-1, AC-2)

Celery 작업에서 EvaluationRunRecord 상태를 갱신하기 위해 M2Service를 사용한다. Worker 내부에서 생성한 DB 세션으로 M2Service를 인스턴스화한다.

| 단계 | M2Service 메서드 | 상태 변경 |
|------|-----------------|----------|
| 작업 시작 | update_evaluation_run(status="running") | pending -> running |
| 평가 완료 | update_evaluation_run(status="completed", aggregate_metrics=..., artifact_path=...) | running -> completed |
| 평가 실패 | update_evaluation_run(status="failed") | running -> failed |
| RED팀 완료 | update_evaluation_run(status="completed", security_findings_count=..., artifact_path=...) | running -> completed |
| RED팀 실패 | update_evaluation_run(status="failed") | running -> failed |

M2Service.update_evaluation_run()은 이미 Story 3.5에서 구현되어 있으므로 그대로 재사용한다.

### 설계 결정 사항

1. **Worker 내부 DI 직접 생성**: FastAPI DI(app/dependencies.py)와 별도로 Worker 프로세스에서 의존성을 직접 생성한다. M1의 기존 패턴과 동일하며, Celery Worker는 FastAPI와 별도 프로세스에서 실행되므로 FastAPI DI에 의존할 수 없다.

2. **asyncio.run() 래핑**: Celery Worker는 동기 환경이므로 async 코드를 asyncio.run()으로 래핑한다. M1과 동일한 패턴.

3. **기존 동기 엔드포인트 유지**: `/evaluate`와 `/redteam` 동기 엔드포인트를 제거하지 않고, `/evaluate/async`와 `/redteam/async`를 별도로 추가한다. 소규모 평가에서는 동기 엔드포인트가 더 편리하다.

4. **EvaluationRunRecord 재사용**: 비동기 작업의 상태 추적을 위해 기존 EvaluationRunRecord를 활용한다. 별도의 TaskRecord 테이블을 만들지 않고 Celery task_id를 연결하지도 않는다. 이유: evaluation_runs 테이블이 이미 status, started_at, completed_at, artifact_path 필드를 가지고 있어 작업 상태 관리에 충분하다.

5. **M2 두 작업의 결과 S3 경로 분리**:
   - 평가 결과: `evaluations/{evaluation_run_id}/results.json` (기존 transfer_to_m3 패턴과 동일)
   - RED팀 결과: `evaluations/{evaluation_run_id}/redteam_results.json` (별도 파일)

6. **비동기 요청에 experiment_id 추가**: 기존 동기 `MetricSelectionRequest`에는 experiment_id가 없으나, 비동기 엔드포인트에서 EvaluationRunRecord 생성 시 필요하다. `AsyncEvaluationRequest`에 experiment_id를 추가하여 해결한다.

### Project Structure Notes

```
core/
└── tasks/
    ├── celery_app.py            <- 기존 (수정 없음)
    ├── m1_tasks.py              <- 기존 (수정 없음)
    └── m2_tasks.py              <- 신규: run_evaluation, run_redteam 작업

modules/
└── m2/
    ├── schemas.py               <- 수정: TaskStatusResponse, AsyncTaskSubmitResponse, AsyncEvaluationRequest, AsyncRedTeamRequest 추가
    ├── service.py               <- 기존 (수정 없음, update_evaluation_run 재사용)
    ├── evaluator.py             <- 기존 (수정 없음, run_evaluation 재사용)
    └── redteam.py               <- 기존 (수정 없음, run_redteam 재사용)

app/
└── api/
    └── v1/
        └── m2.py                <- 수정: evaluate/async, redteam/async, tasks/{task_id}/status 추가

tests/
└── unit/
    ├── core/
    │   └── test_m2_tasks.py     <- 신규: run_evaluation, run_redteam 작업 테스트
    └── app/
        └── test_m2_api.py       <- 수정: 비동기 엔드포인트 + 상태 조회 테스트 추가
```

### fatal_implications 준수 체크리스트

| # | 규칙 | 이 Story에서의 적용 | 위반 위험 |
|---|------|-------------------|----------|
| 1 | `modules/`에서 외부 라이브러리 직접 import 금지 | modules/m2/ 코드 변경 없음. core/tasks/에서 어댑터를 직접 생성하되 이는 Worker DI (M1 기존 패턴) | **자동 준수** |
| 2 | 모듈 간 직접 import 금지 | core/tasks/m2_tasks.py에서 modules/m2/ import (Worker DI). modules/ 간 cross-import 없음 | **준수** |
| 3 | 내부 스키마 없이 외부 데이터 형식 전달 금지 | 모든 데이터가 Pydantic 스키마 경유 | **준수** |
| 4 | Celery 작업에 대용량 데이터 직접 전달 금지 | **핵심**: 인자는 UUID, 메트릭 이름, URL 등 설정값만. TestSuite/결과 데이터는 Worker가 DB+S3에서 로딩 | **준수 필수** |
| 5 | ARFBaseError 계층 사용하지 않는 예외 처리 금지 | EvaluationError, RedTeamError 사용 | **준수** |
| 6 | LLMCostTracker 없이 LLM API 호출 금지 | M2Evaluator가 이미 LLMCostTracker를 사용 (기존 구현) | **자동 준수** |
| 7 | Mock으로 내부 모듈 테스트 금지 | 외부 어댑터/DB/Redis만 Mock. M2Evaluator/Service는 실제 객체 | **주의 필요** |
| 8 | MinIO Python SDK 사용 금지 | StorageAdapter(boto3) 사용 | **자동 준수** |
| 9 | Streamlit에서 DB/S3 직접 접근 금지 | Streamlit은 HTTP API 통해 비동기 작업 제출 | **자동 준수** |
| 10 | 테스트 없이 코드 커밋 금지 | TDD 필수 | **필수 준수** |

### 이 Story의 범위와 후속 Story 관계

| 이 Story에서 하는 것 | 하지 않는 것 (후속 Story) |
|---------------------|-------------------------|
| core/tasks/m2_tasks.py (run_evaluation, run_redteam) | Celery Canvas chain (M1->M2->M3 파이프라인) -- Story 5.1 |
| 비동기 엔드포인트 (evaluate/async, redteam/async) | WebSocket/SSE 실시간 진행률 -- Post-MVP |
| Celery AsyncResult 기반 상태 조회 | DB 기반 작업 이력 관리 -- Post-MVP |
| Worker 내부 DI 표준화 (_init_worker_deps) | Worker 자동 스케일링 -- 인프라 |
| EvaluationRunRecord 상태 갱신 (running/completed/failed) | 실행 취소 기능 -- Post-MVP |
| 지수 백오프 재시도 (max_retries=3) | 커스텀 재시도 정책 -- Post-MVP |

### Epic 2 회고 액션 아이템 반영

| ID | 항목 | Story 3.7 적용 |
|----|------|---------------|
| AI-T1 | Celery Worker 초기화 표준화 | **핵심 적용**: `_init_worker_deps()` 헬퍼 함수로 DI 생성 로직 표준화. M1의 인라인 초기화 패턴을 개선 |
| AI-P2 | Mock autospec=True 강제 | 모든 Mock에 spec 파라미터 사용 |
| AI-C2 | TEA 스코어 90+ | Step 2.5 TEA 리뷰 시 확인 |
| AI-C3 | 보상 로직 표준화 (S3+DB cleanup) | 작업 실패 시 EvaluationRunRecord status="failed" 갱신 보장 |
| AI-P3 | 코드 리뷰 AC 범위 섹션 유지 | Step 3 코드 리뷰 시 AC 범위 테이블 포함 |

### References

| 문서 | 경로 | 참조 섹션 |
|------|------|----------|
| architecture.md | `_bmad-output/planning-artifacts/architecture.md` | ADR-004 (Celery Canvas), ADR-006 (큐 라우팅), task_annotations |
| project-context.md | `_bmad-output/project-context.md` | Section 2.4 (Celery 데이터 전달 규칙) |
| epics.md | `_bmad-output/planning-artifacts/epics.md` | Story 3.7 AC (line 769) |
| m1_tasks.py | `core/tasks/m1_tasks.py` | M1 Celery 패턴 (run_batch_generation, Worker DI) |
| celery_app.py | `core/tasks/celery_app.py` | 큐 설정, task_routes, task_annotations |
| m2/service.py | `modules/m2/service.py` | update_evaluation_run (상태 갱신) |
| m2/evaluator.py | `modules/m2/evaluator.py` | run_evaluation (RAGAS 평가) |
| m2/redteam.py | `modules/m2/redteam.py` | run_redteam (Promptfoo RED팀) |
| m2.py | `app/api/v1/m2.py` | 기존 동기 엔드포인트 |
| CLAUDE.md | `CLAUDE.md` (프로젝트 루트) | critical_rules, fatal_implications |
| Story 1.7 | `_bmad-output/implementation-artifacts/1-7-celery-redis-async-task-queue.md` | Celery 앱 설정, 4개 큐, task_annotations |
| Story 3.6 | `_bmad-output/implementation-artifacts/3-6-m3-result-transfer-api.md` | 패턴 참조 |

---

## Change Log

| 버전 | 변경 | 사유 |
|------|------|------|
| v1   | 초안 | SM 생성 |
| v2   | 외부 리뷰 CR 6건 수정: (1) AsyncRedTeamRequest suite_id 필수로 변경 — DB nullable=False 계약 유지, (3) Task 1.1/2.1 Mock 범위에서 M2Evaluator/M2Service/M2RedTeamRunner 제거 — 내부 모듈 Mock 금지 원칙 준수, (5) AC-1에 agent_endpoint 명시, (8) Task 1.2 _init_worker_deps 4-tuple→5-tuple 통일 — PromptfooAdapter 포함, (9) Task 1.1/2.1에 재시도 3회 소진 후 failed 상태 갱신 테스트 추가, (10) Task 1.2/2.2/3.1에 completed/total PROGRESS 메타 추가 | 외부 리뷰 CR |
