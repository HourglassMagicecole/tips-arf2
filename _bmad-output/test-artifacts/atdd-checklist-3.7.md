# ATDD Checklist — Story 3.7: M2 테스트 실행 비동기 처리

## 파일 매핑

| AC | 테스트 파일 | 테스트 수 |
|----|-----------|----------|
| AC-1 (run_evaluation) | `tests/acceptance/test_story_3_7_celery_tasks.py` | 15 |
| AC-2 (run_redteam) | `tests/acceptance/test_story_3_7_celery_tasks.py` | 14 |
| AC-3 (상태 조회 API) | `tests/acceptance/test_story_3_7_async_api.py` | 7 |
| AC-4 (비동기 엔드포인트) | `tests/acceptance/test_story_3_7_async_api.py` | 8 |
| AC-5 (재시도) | `tests/acceptance/test_story_3_7_celery_tasks.py` | (AC-1, AC-2에 포함) |
| DI 배선 | `tests/acceptance/test_story_3_7_di_wiring.py` | 27 |

**총 테스트: 71건**

---

## AC-1: RAGAS 기반 메트릭 평가 Celery 작업

### 등록/설정 검증 (TestAC1RunEvaluationRegistration)
- [x] `m2.evaluate` 작업이 celery_app에 등록
- [x] 작업명이 `m2.evaluate`
- [x] `m2.*` 패턴이 evaluation 큐 라우팅
- [x] max_retries == 3
- [x] bind=True 설정
- [x] autoretry_for에 ConnectionError 포함 (AC-5)
- [x] autoretry_for에 TimeoutError 포함 (AC-5)
- [x] retry_backoff=True (AC-5)
- [x] retry_backoff_max=600 (AC-5)

### 실행 흐름 검증 (TestAC1RunEvaluationExecution)
- [x] asyncio.run() 호출 검증
- [x] PROGRESS 상태 update_state 호출
- [x] 정상 완료 시 dict 반환
- [x] EvaluationError 전파
- [x] 예상치 못한 예외 EvaluationError 래핑
- [x] EvaluationError가 ARFBaseError 하위 클래스

---

## AC-2: Promptfoo 기반 RED팀 테스트 Celery 작업

### 등록/설정 검증 (TestAC2RunRedteamRegistration)
- [x] `m2.redteam` 작업이 celery_app에 등록
- [x] 작업명이 `m2.redteam`
- [x] evaluation 큐 라우팅
- [x] max_retries == 3
- [x] bind=True 설정
- [x] time_limit=7200 어노테이션
- [x] autoretry_for에 ConnectionError 포함 (AC-5)
- [x] autoretry_for에 TimeoutError 포함 (AC-5)
- [x] retry_backoff=True (AC-5)
- [x] retry_backoff_max=600 (AC-5)

### 실행 흐름 검증 (TestAC2RunRedteamExecution)
- [x] asyncio.run() 호출 검증
- [x] PROGRESS 상태 update_state 호출
- [x] RedTeamError 전파
- [x] 예상치 못한 예외 ARFBaseError 래핑
- [x] RedTeamError가 ARFBaseError 하위 클래스

---

## AC-3: 작업 상태 조회 API

### 상태별 응답 검증 (TestAC3TaskStatusAPI)
- [x] PENDING 상태 반환
- [x] PROGRESS 상태 + completed/total 메타데이터
- [x] SUCCESS 상태 + 결과 데이터
- [x] FAILURE 상태 + 에러 정보 (error_code, message)
- [x] STARTED 상태 반환
- [x] APIResponse 표준 형식 (status, data, metadata)

---

## AC-4: 비동기 실행 엔드포인트

### POST /evaluate/async (TestAC4AsyncEvaluateEndpoint)
- [x] HTTP 202 + task_id, evaluation_run_id 반환
- [x] EvaluationRunRecord "pending" 상태 생성
- [x] Celery apply_async 호출

### POST /redteam/async (TestAC4AsyncRedteamEndpoint)
- [x] HTTP 202 + task_id, evaluation_run_id 반환
- [x] EvaluationRunRecord 생성
- [x] Celery apply_async + evaluation 큐

### 기존 동기 엔드포인트 유지 (TestAC4ExistingSyncEndpointsPreserved)
- [x] POST /evaluate 동기 엔드포인트 유지
- [x] POST /redteam 동기 엔드포인트 유지

---

## AC-5: 지수 백오프 재시도

(AC-1, AC-2 등록 검증에 통합)
- [x] run_evaluation: retry_jitter=True
- [x] run_redteam: retry_jitter=True
- [x] _init_worker_deps 헬퍼 함수 존재 (AI-T1)
- [x] _init_worker_deps가 파라미터 없이 호출 가능 (AI-T1)

---

## DI 배선 검증

### Celery 작업 (TestDICeleryTasksWiring)
- [x] core/tasks/m2_tasks.py 파일 존재
- [x] run_evaluation import 가능
- [x] run_redteam import 가능
- [x] run_evaluation은 sync
- [x] run_redteam은 sync
- [x] _init_worker_deps import 가능

### API 라우트 (TestDIAPIRoutesWiring)
- [x] GET /tasks/{task_id}/status 등록
- [x] POST /evaluate/async 등록
- [x] POST /redteam/async 등록
- [x] /tasks/{task_id}/status는 GET
- [x] /evaluate/async는 POST
- [x] /redteam/async는 POST
- [x] m2_router가 v1_router에 include

### Import 제한 (TestDIImportRestrictions)
- [x] m2_tasks에서 modules/m3 import 금지
- [x] m2 API에서 modules/m3 import 금지
- [x] m2_tasks에서 modules/m1 import 금지

### 스키마 (TestDISchemasWiring)
- [x] TaskStatusResponse import 가능 + 필드 검증
- [x] AsyncTaskSubmitResponse import 가능 + 필드 검증
- [x] AsyncEvaluationRequest import 가능 + experiment_id, suite_id, metric_names 필드
- [x] AsyncRedTeamRequest import 가능 + experiment_id, suite_id, categories, target_url 필드

---

## Mock 규칙 준수 요약

| 대상 | Mock 사용 | AI-P2 (spec) |
|------|----------|-------------|
| StorageAdapter | O (외부) | spec=StorageAdapter |
| RAGASAdapter | O (외부) | spec=RAGASAdapter |
| PromptfooAdapter | O (외부) | spec=PromptfooAdapter |
| LLMCostTracker | O (외부) | spec=LLMCostTracker |
| DB Session | O (외부) | spec=AsyncSession |
| celery_app.AsyncResult | O (외부) | MagicMock |
| _init_worker_deps | O (Worker DI) | MagicMock |
| asyncio | O (Worker 환경) | MagicMock |
| M2Service | X (내부) | - |
| M2Evaluator | X (내부) | - |
| M2RedTeamRunner | X (내부) | - |
| 스키마/예외 클래스 | X (내부) | - |

---

## Dev 구현 체크리스트

Dev에게 전달할 "이 테스트들을 통과시켜야 함" 목록:

1. **core/tasks/m2_tasks.py 생성**
   - `_init_worker_deps()` 헬퍼 함수 (5-tuple 반환, 파라미터 없음)
   - `run_evaluation` Celery 작업 (bind=True, name="m2.evaluate", autoretry, max_retries=3)
   - `run_redteam` Celery 작업 (bind=True, name="m2.redteam", autoretry, max_retries=3)
   - 두 작업 모두 sync + asyncio.run() 패턴
   - PROGRESS update_state 호출
   - EvaluationError/RedTeamError 전파 + 예상치 못한 예외 래핑

2. **modules/m2/schemas.py 확장**
   - `TaskStatusResponse` (task_id, state, progress, result, error)
   - `AsyncTaskSubmitResponse` (task_id, evaluation_run_id)
   - `AsyncEvaluationRequest` (experiment_id, suite_id, metric_names, agent_endpoint)
   - `AsyncRedTeamRequest` (experiment_id, suite_id, target_url, categories, ...)

3. **app/api/v1/m2.py 확장**
   - `GET /tasks/{task_id}/status` 엔드포인트
   - `POST /evaluate/async` 엔드포인트 (HTTP 202)
   - `POST /redteam/async` 엔드포인트 (HTTP 202)
   - 기존 동기 엔드포인트 유지
