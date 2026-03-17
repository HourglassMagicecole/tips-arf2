# Story FE-1.2: API 클라이언트 + 타입 정의

Status: done

## Story

As a 프론트엔드 개발자,
I want TypeScript API 클라이언트와 타입 정의를 구현하여 FastAPI 백엔드의 55개 엔드포인트를 호출하기를,
So that 이후 페이지 개발에서 타입 안전한 API 통신 기반이 확보된다.

**커버하는 요구사항:** Epic FE-1 (프로젝트 기반 + 공통 컴포넌트)의 두 번째 스토리

**컨텍스트:**
- 기존 Python `frontend/api_client.py`의 구조를 TypeScript로 이식
- FastAPI 백엔드는 기존 그대로 — 모든 응답이 `APIResponse<T>` 래퍼 형식
- `web/` 디렉토리에 `lib/api/`와 `lib/types/` 하위 생성
- FE-1.1에서 프로젝트 기반, TanStack Query, Zustand 설치 완료 상태

---

## Acceptance Criteria (BDD)

### AC-1: apiFetch<T>() 래퍼 함수

**Given** FastAPI 백엔드가 `APIResponse<T>` 형식으로 응답할 때
**When** `apiFetch<T>()`로 요청하면
**Then** 응답 JSON을 파싱하여 `status === "success"`이면 `data: T`를 반환한다
**And** `status === "error"`이면 `ApiError`를 throw한다
**And** HTTP 에러(4xx/5xx)일 때도 응답 body에서 에러 정보를 추출하여 `ApiError`로 변환한다
**And** 네트워크 오류(fetch 실패)일 때 `ApiError(code: "NETWORK_ERROR")`를 throw한다

### AC-2: ApiError 클래스

**Given** API 호출이 실패할 때
**When** `ApiError`가 생성되면
**Then** `code` (string), `message` (string), `statusCode` (number) 속성이 포함된다
**And** `details` (object, 선택) 속성이 포함된다
**And** `Error`를 상속하여 `instanceof Error`가 true이다

### AC-3: Experiments API 함수 (3개 엔드포인트)

**Given** 실험 관리 API가 필요할 때
**When** experiments API 함수를 호출하면
**Then** 다음 3개 함수가 동작한다:
- `listExperiments()` — GET /api/v1/experiments
- `createExperiment(name)` — POST /api/v1/experiments
- `deleteExperiment(id)` — DELETE /api/v1/experiments/{id}

### AC-4: M1 API 함수 (11개 엔드포인트)

**Given** M1 데이터 생성 API가 필요할 때
**When** M1 API 함수를 호출하면
**Then** 다음 11개 함수가 동작한다:
- `listTemplates(agentType?)` — GET /api/v1/m1/templates
- `getTemplate(id)` — GET /api/v1/m1/templates/{id}
- `createTemplate(data)` — POST /api/v1/m1/templates
- `updateTemplate(id, data)` — PUT /api/v1/m1/templates/{id}
- `deleteTemplate(id)` — DELETE /api/v1/m1/templates/{id}
- `generateTestCases(data)` — POST /api/v1/m1/generate
- `uploadSeedData(file)` — POST /api/v1/m1/seed-data (multipart)
- `validateTestCases(data)` — POST /api/v1/m1/validate
- `runBenchmark(data)` — POST /api/v1/m1/benchmark
- `startBatchGeneration(data)` — POST /api/v1/m1/batch
- `getBatchProgress(taskId)` — GET /api/v1/m1/batch/{taskId}/progress

### AC-5: M2 API 함수 (23개 엔드포인트)

**Given** M2 테스트 평가 API가 필요할 때
**When** M2 API 함수를 호출하면
**Then** 다음 23개 함수가 동작한다:
- `listSuites()` — GET /api/v1/m2/suites
- `getSuite(id)` — GET /api/v1/m2/suites/{id}
- `getSuiteCases(id)` — GET /api/v1/m2/suites/{id}/cases
- `getSuiteSummary(id)` — GET /api/v1/m2/suites/{id}/summary
- `uploadSuite(data)` — POST /api/v1/m2/suites/upload
- `deleteSuite(id)` — DELETE /api/v1/m2/suites/{id}
- `testAgentConnection(config)` — POST /api/v1/m2/agent/test-connection
- `getAvailableMetrics(category?)` — GET /api/v1/m2/metrics
- `runEvaluation(data)` — POST /api/v1/m2/evaluate
- `runEvaluationAsync(data)` — POST /api/v1/m2/evaluate/async
- `evaluateSingleCase(data)` — POST /api/v1/m2/evaluate/case
- `runRedteam(data)` — POST /api/v1/m2/redteam
- `runRedteamAsync(data)` — POST /api/v1/m2/redteam/async
- `createEvaluationRun(data)` — POST /api/v1/m2/evaluation-runs
- `listEvaluationRuns(experimentId?)` — GET /api/v1/m2/evaluation-runs
- `getEvaluationRun(runId)` — GET /api/v1/m2/evaluation-runs/{runId}
- `getTaskStatus(taskId)` — GET /api/v1/m2/tasks/{taskId}/status
- `prioritizeFindings(data)` — POST /api/v1/m2/redteam/prioritize
- `exportConfig(data)` — POST /api/v1/m2/configs/export
- `importConfig(data)` — POST /api/v1/m2/configs/import
- `saveConfig(data)` — POST /api/v1/m2/configs/save
- `listConfigs()` — GET /api/v1/m2/configs
- `loadConfig(configId)` — GET /api/v1/m2/configs/{configId}

### AC-6: M3 API 함수 (14개 엔드포인트)

**Given** M3 최적화 API가 필요할 때
**When** M3 API 함수를 호출하면
**Then** 다음 14개 함수가 동작한다:
- `getPipelineRegistry()` — GET /api/v1/m3/pipeline/registry
- `createPipelineConfig(data)` — POST /api/v1/m3/pipeline/config
- `startOptimization(data)` — POST /api/v1/m3/optimization/start
- `getOptimizationRun(id)` — GET /api/v1/m3/optimization/{id}
- `getOptimizationStatus(taskId)` — GET /api/v1/m3/optimization/task/{taskId}/status
- `getOptimizationReport(id)` — GET /api/v1/m3/optimization/{id}/report
- `downloadOptimizationYaml(id)` — GET /api/v1/m3/optimization/{id}/report/download (바이너리)
- `exportConfig(data)` — POST /api/v1/m3/config/export
- `importConfig(data)` — POST /api/v1/m3/config/import
- `saveConfig(data)` — POST /api/v1/m3/config/save
- `listConfigs()` — GET /api/v1/m3/config
- `loadConfig(configId)` — GET /api/v1/m3/config/{configId}
- `listExperimentSuites(experimentId)` — GET /api/v1/m3/experiments/{id}/test-suites
- `getDataHints(experimentId)` — GET /api/v1/m3/experiments/{id}/data-hints

### AC-7: Pipeline API 함수 (4개 엔드포인트)

**Given** 파이프라인 제어 API가 필요할 때
**When** Pipeline API 함수를 호출하면
**Then** 다음 4개 함수가 동작한다:
- `triggerPipeline(data)` — POST /api/v1/pipeline/trigger
- `getPipelineStatus(runId)` — GET /api/v1/pipeline/status/{runId}
- `listPipelineRuns(limit?)` — GET /api/v1/pipeline/runs
- `retryPipeline(runId, configOverride?)` — POST /api/v1/pipeline/{runId}/retry

### AC-8: Transfer API 함수 (3개 엔드포인트)

**Given** 모듈 간 데이터 전달 API가 필요할 때
**When** Transfer API 함수를 호출하면
**Then** 다음 3개 함수가 동작한다:
- `transferTestcases(data)` — POST /api/v1/transfer/testcases
- `transferResults(data)` — POST /api/v1/transfer/results
- `transferFeedback(data)` — POST /api/v1/transfer/feedback

### AC-9: Multipart 파일 업로드 처리

**Given** 파일을 업로드할 때 (예: `uploadSeedData`)
**When** `FormData`를 body로 전달하면
**Then** `Content-Type` 헤더를 명시적으로 설정하지 않는다 (브라우저 자동 설정)
**And** `apiFetch` 내부에서 body가 `FormData`인지 감지하여 `Content-Type` 헤더를 제거한다

### AC-10: YAML 바이너리 다운로드

**Given** 최적화 결과 YAML을 다운로드할 때
**When** `downloadOptimizationYaml(id)`를 호출하면
**Then** `response.blob()`으로 바이너리 데이터를 받아 `Blob`을 반환한다
**And** `apiFetch`를 사용하지 않고 별도 로직으로 처리한다 (JSON 파싱 불가)

### AC-11: 타입 정의 — FastAPI 스키마 대응

**Given** FastAPI 백엔드의 Pydantic 스키마가 존재할 때
**When** TypeScript 타입을 정의하면
**Then** `lib/types/` 디렉토리에 모듈별 타입 파일이 존재한다
**And** `APIResponse<T>`, `ErrorDetail` 타입이 `api.ts`에 정의된다
**And** 공통 타입(UUID, Timestamp 등)이 `common.ts`에 정의된다
**And** 각 모듈별 요청/응답 타입이 대응 파일에 정의된다

### AC-12: 환경변수 기반 API Base URL

**Given** API 서버 주소를 환경변수로 관리할 때
**When** `apiFetch`가 요청을 보내면
**Then** `process.env.NEXT_PUBLIC_API_BASE_URL`을 기본 URL로 사용한다
**And** 환경변수가 없으면 `http://localhost:8000`을 기본값으로 사용한다

---

## Tasks (구현 순서)

### Task 1: 타입 정의 — 공통 + API 응답 (AC: #2, #11)
- `web/lib/types/api.ts` 생성:
  - `APIResponse<T>` interface: `{ status: string; data: T | null; error: ErrorDetail | null; metadata: Record<string, unknown> | null }`
  - `ErrorDetail` interface: `{ code: string; message: string; details: Record<string, unknown> }`
- `web/lib/types/common.ts` 생성:
  - `UUID` = `string` 타입 alias
  - `Timestamp` = `string` 타입 alias (ISO 8601)
  - `PaginationMeta`, `TaskStatus` 등 공통 타입

### Task 2: 타입 정의 — 모듈별 (AC: #11)
- `web/lib/types/experiments.ts` — `Experiment`, `CreateExperimentRequest`
- `web/lib/types/m1.ts` — `Template`, `CreateTemplateRequest`, `UpdateTemplateRequest`, `GenerateRequest`, `BatchRequest`, `BatchProgress`, `BenchmarkRequest`, `BenchmarkResult`, `ValidateRequest`
- `web/lib/types/m2.ts` — `TestSuite`, `TestCase`, `SuiteSummary`, `MetricInfo`, `EvaluationRequest`, `EvaluationRun`, `RedteamRequest`, `RedteamResult`, `TaskStatusResponse`, `ConfigExportRequest`, `ConfigImportRequest`, `SavedConfig`
- `web/lib/types/m3.ts` — `PipelineRegistry`, `PipelineConfigRequest`, `OptimizationStartRequest`, `OptimizationRun`, `OptimizationReport`, `TrialResult`, `ConfigExportRequest`, `ConfigImportRequest`, `SavedConfig`, `DataHints`, `ExperimentSuite`
- `web/lib/types/pipeline.ts` — `PipelineTriggerRequest`, `PipelineRun`, `PipelineStatus`, `RetryRequest`
- `web/lib/types/transfer.ts` — `TransferTestCasesRequest/Response`, `TransferResultsRequest/Response`, `TransferFeedbackRequest/Response`
- `web/lib/types/index.ts` — 모든 타입 re-export

### Task 3: API 클라이언트 래퍼 (AC: #1, #2, #9, #12)
- `web/lib/api/client.ts` 생성:
  ```typescript
  const API_BASE_URL = process.env.NEXT_PUBLIC_API_BASE_URL || "http://localhost:8000";

  export class ApiError extends Error {
    code: string;
    statusCode: number;
    details: Record<string, unknown>;
    constructor(code: string, message: string, statusCode: number, details?: Record<string, unknown>) { ... }
  }

  export async function apiFetch<T>(
    path: string,
    options?: RequestInit
  ): Promise<T> {
    // 1. FormData body일 때 Content-Type 제거
    // 2. fetch(API_BASE_URL + path, options)
    // 3. !response.ok → body에서 에러 추출 → throw ApiError
    // 4. response.json() → APIResponse<T> 파싱
    // 5. status === "error" → throw ApiError
    // 6. return data as T
  }
  ```

### Task 4: Experiments API 함수 (AC: #3)
- `web/lib/api/experiments.ts` 생성
- 3개 함수: `listExperiments`, `createExperiment`, `deleteExperiment`

### Task 5: M1 API 함수 (AC: #4, #9)
- `web/lib/api/m1.ts` 생성
- 11개 함수
- `uploadSeedData`: `FormData`로 파일 전달, Content-Type 자동 처리

### Task 6: M2 API 함수 (AC: #5)
- `web/lib/api/m2.ts` 생성
- 24개 함수 (suites, metrics, evaluate, redteam, configs)

### Task 7: M3 API 함수 (AC: #6, #10)
- `web/lib/api/m3.ts` 생성
- 14개 함수
- `downloadOptimizationYaml`: `apiFetch` 미사용, 직접 `fetch` + `response.blob()` 처리

### Task 8: Pipeline API 함수 (AC: #7)
- `web/lib/api/pipeline.ts` 생성
- 4개 함수: `triggerPipeline`, `getPipelineStatus`, `listPipelineRuns`, `retryPipeline`

### Task 9: Transfer API 함수 (AC: #8)
- `web/lib/api/transfer.ts` 생성
- 3개 함수: `transferTestcases`, `transferResults`, `transferFeedback`

### Task 10: Index 파일 + export 정리
- `web/lib/api/index.ts` — 모든 API 모듈 re-export
- `web/lib/types/index.ts` — 모든 타입 re-export

---

## Dev Notes

### 아키텍처 준수사항

- **`web/lib/api/client.ts`는 유일한 HTTP 통신 계층**: 모든 API 함수가 `apiFetch<T>()`를 통해 호출. 직접 `fetch` 사용은 `downloadOptimizationYaml`만 예외
- **타입 정의는 `lib/types/`에 집중**: 컴포넌트에서 직접 타입 정의 금지
- **에러 처리 일관성**: 모든 API 함수는 실패 시 `ApiError`를 throw. 호출측에서 `try/catch`로 처리

### 기존 Python API 클라이언트와의 대응

| Python (frontend/api_client.py) | TypeScript (web/lib/api/) |
|----------------------------------|--------------------------|
| `_BaseApiClient._handle_response()` | `apiFetch<T>()` 내부 응답 처리 |
| `_BaseApiClient._request()` | `apiFetch<T>()` |
| `ApiClientError(message, status_code)` | `ApiError(code, message, statusCode, details)` |
| `M1ApiClient` 클래스 | `lib/api/m1.ts` 함수 모음 |
| `M2ApiClient` 클래스 | `lib/api/m2.ts` 함수 모음 |
| `M3ApiClient` 클래스 | `lib/api/m3.ts` 함수 모음 |
| `PipelineApiClient` 클래스 | `lib/api/pipeline.ts` 함수 모음 |
| `M3ApiClient.download_optimization_yaml()` → `response.content` | `downloadOptimizationYaml()` → `response.blob()` |

### 핵심 구현 패턴

**apiFetch 내부 로직 (Python `_handle_response` + `_request` 통합):**
```typescript
// 1. headers 처리: body가 FormData이면 Content-Type 제거 (브라우저 자동 설정)
const headers: HeadersInit = { "Content-Type": "application/json", ...options?.headers };
if (options?.body instanceof FormData) {
  delete (headers as Record<string, string>)["Content-Type"];
}

// 2. fetch 호출 (네트워크 오류 → ApiError 변환)
let response: Response;
try {
  response = await fetch(`${API_BASE_URL}${path}`, { ...options, headers });
} catch (err) {
  throw new ApiError("NETWORK_ERROR", `네트워크 오류: ${err instanceof Error ? err.message : String(err)}`, 0);
}

// 3. HTTP 에러 처리 (Python의 raise_for_status 대응)
if (!response.ok) {
  // body에서 APIResponse 에러 정보 추출 시도
  // 실패 시 기본 에러 메시지 사용
}

// 4. APIResponse<T> 파싱 + status 검사
const body: APIResponse<T> = await response.json();
if (body.status === "error") {
  throw new ApiError(body.error?.code ?? "UNKNOWN", body.error?.message ?? "...", response.status, body.error?.details);
}
return body.data as T;
```

**YAML 다운로드 (JSON 아닌 바이너리):**
```typescript
export async function downloadOptimizationYaml(id: string): Promise<Blob> {
  const response = await fetch(`${API_BASE_URL}/api/v1/m3/optimization/${id}/report/download`);
  if (!response.ok) {
    // 에러 처리
  }
  return response.blob();
}
```

### 주의사항

1. **Content-Type 자동 처리**: `FormData` 전송 시 반드시 `Content-Type` 헤더를 제거해야 한다. 브라우저가 multipart boundary를 자동 설정한다. 명시적으로 설정하면 boundary 누락으로 서버 파싱 실패
2. **YAML 다운로드는 apiFetch 사용 불가**: `apiFetch`는 `response.json()`을 호출하므로 바이너리 응답에 사용할 수 없다. 별도 함수에서 직접 `fetch` + `response.blob()` 사용
3. **타입은 런타임 검증 아님**: TypeScript 타입은 컴파일 타임 안전성만 제공. 런타임 유효성 검증이 필요하면 Zod 스키마를 사용 (이 스토리 범위 밖)
4. **async/await 패턴**: 모든 API 함수는 `async`이며 `Promise<T>`를 반환한다. TanStack Query에서 `queryFn`으로 직접 사용 가능
5. **에러 타입 구분**: `ApiError.code`로 비즈니스 에러("VALIDATION_ERROR" 등)를, `ApiError.statusCode`로 HTTP 상태를 구분. 네트워크 오류는 `statusCode: 0`, `code: "NETWORK_ERROR"`

### 전체 엔드포인트 수 검증

| 모듈 | 엔드포인트 수 | 검증 |
|------|-------------|------|
| Experiments | 3 | GET list, POST create, DELETE |
| M1 | 11 | templates CRUD(5) + generate + seed-data + validate + benchmark + batch(2) |
| M2 | 23 | suites(6) + agent(1) + metrics(1) + evaluate(3) + redteam(3) + eval-runs(3) + tasks(1) + prioritize(1) + configs(5) |
| M3 | 14 | registry(1) + pipeline-config(1) + optimization(5) + configs(5) + experiments(2) |
| Pipeline | 4 | trigger + status + runs + retry |
| Transfer | 3 | testcases + results + feedback |
| **합계** | **58** | Plan 문서의 55개 + 후속 추가분 3개 |

> Note: Plan 작성 시점(55개) 이후 M2에 suites/{id}, suites/{id}/cases, suites/{id}/summary, suites/upload 등이 추가되어 실제 59개. 모두 구현한다.

### Project Structure Notes

- `web/lib/api/` — API 클라이언트 함수 (모듈별 분리)
- `web/lib/types/` — TypeScript 타입 정의 (모듈별 분리)
- `@/lib/api/client` — import alias로 접근
- `@/lib/types/m1` — import alias로 접근
- FE-1.1에서 설정된 `@/*` alias가 `web/` 루트 기준이므로 경로 충돌 없음

### References

- [Source: docs/plans/PLAN_nextjs-frontend.md#Story FE-1.2]
- [Source: frontend/api_client.py] — Python API 클라이언트 원본
- [Source: core/schemas/response.py] — APIResponse<T>, ErrorDetail Pydantic 스키마
- [Source: app/api/v1/m1.py] — M1 라우터 (11개 엔드포인트)
- [Source: app/api/v1/m2.py] — M2 라우터 (24개 엔드포인트)
- [Source: app/api/v1/m3.py] — M3 라우터 (14개 엔드포인트)
- [Source: app/api/v1/experiments.py] — Experiments 라우터 (3개 엔드포인트)
- [Source: app/api/v1/pipeline.py] — Pipeline 라우터 (4개 엔드포인트)
- [Source: app/api/v1/transfer.py] — Transfer 라우터 (3개 엔드포인트)

---

## 예상 파일 목록

| 파일 경로 | 설명 | Task |
|-----------|------|------|
| `web/lib/types/api.ts` | APIResponse<T>, ErrorDetail 타입 | 1 |
| `web/lib/types/common.ts` | 공통 타입 (UUID, Timestamp 등) | 1 |
| `web/lib/types/experiments.ts` | 실험 관련 타입 | 2 |
| `web/lib/types/m1.ts` | M1 관련 타입 | 2 |
| `web/lib/types/m2.ts` | M2 관련 타입 | 2 |
| `web/lib/types/m3.ts` | M3 관련 타입 | 2 |
| `web/lib/types/pipeline.ts` | 파이프라인 관련 타입 | 2 |
| `web/lib/types/transfer.ts` | Transfer 관련 타입 | 2 |
| `web/lib/types/index.ts` | 타입 re-export | 10 |
| `web/lib/api/client.ts` | apiFetch<T>() 래퍼 + ApiError 클래스 | 3 |
| `web/lib/api/experiments.ts` | 실험 API 함수 (3개) | 4 |
| `web/lib/api/m1.ts` | M1 API 함수 (11개) | 5 |
| `web/lib/api/m2.ts` | M2 API 함수 (23개) | 6 |
| `web/lib/api/m3.ts` | M3 API 함수 (14개) | 7 |
| `web/lib/api/pipeline.ts` | 파이프라인 API 함수 (4개) | 8 |
| `web/lib/api/transfer.ts` | 전달 API 함수 (3개) | 9 |
| `web/lib/api/index.ts` | API 모듈 re-export | 10 |

---

## 품질 기준

### 린트 및 타입 검사
- `cd web && npm run lint` — ESLint 에러 0건
- `cd web && npx tsc --noEmit` — TypeScript 컴파일 에러 0건

### 빌드 검증
- `cd web && npm run build` — 빌드 에러 0건

### 동작 검증
- apiFetch가 성공 응답에서 data를 올바르게 추출하는지 확인
- apiFetch가 에러 응답에서 ApiError를 throw하는지 확인
- FormData 전송 시 Content-Type이 자동 처리되는지 확인
- downloadOptimizationYaml이 Blob을 반환하는지 확인

---

## 의존성

- **선행 스토리**: FE-1.1 (프로젝트 초기화 + 레이아웃) — done
- **후행 스토리**: FE-1.3 (공통 UI 컴포넌트 + 훅)

---

## Dev Agent Record

### Agent Model Used

### Debug Log References

### Completion Notes List

### File List
