# FE-1.2: API 클라이언트 + 타입 정의 — Dev 구현 보고서

## 완료 일시
2026-03-17

## 구현 결과 요약

### 타입 정의 (web/lib/types/)
| 파일 | 내용 |
|------|------|
| api.ts | APIResponse<T>, ErrorDetail |
| common.ts | UUID, Timestamp, PaginationMeta, TaskStatus |
| experiments.ts | Experiment, CreateExperimentRequest |
| m1.ts | Template, GenerateRequest, BatchRequest 등 9개 타입 |
| m2.ts | TestSuite, EvaluationRun, RedteamRequest 등 12개 타입 |
| m3.ts | PipelineRegistry, OptimizationRun, TrialResult 등 11개 타입 |
| pipeline.ts | PipelineTriggerRequest, PipelineRun, PipelineStatus, RetryRequest |
| transfer.ts | TransferTestCases/Results/Feedback Request/Response 6개 타입 |
| index.ts | 전체 re-export (M2/M3 동명 타입은 alias로 해결) |

### API 클라이언트 (web/lib/api/)
| 파일 | 함수 수 | 비고 |
|------|---------|------|
| client.ts | apiFetch<T>() + ApiError | FormData 감지, 네트워크 에러 처리, 환경변수 base URL |
| experiments.ts | 3 | list, create, delete |
| m1.ts | 11 | templates CRUD(5) + generate + seed-data(multipart) + validate + benchmark + batch(2) |
| m2.ts | 23 | suites(6) + agent(1) + metrics(1) + evaluate(3) + redteam(3) + eval-runs(3) + tasks(1) + prioritize(1) + configs(5) |
| m3.ts | 14 | registry(1) + pipeline-config(1) + optimization(5 + yaml download) + configs(5) + experiments(2) |
| pipeline.ts | 4 | trigger, status, runs, retry |
| transfer.ts | 3 | testcases, results, feedback |
| index.ts | re-export | 전체 API 모듈 |

**총 58개 API 함수** 구현 완료.

### 주요 설계 결정
1. **환경변수 읽기 시점**: `getBaseUrl()` 함수로 호출 시점에 읽어 테스트에서 `vi.stubEnv` 동작 보장
2. **M2/M3 타입 충돌**: index.ts에서 `M2ConfigExportRequest`, `M3ConfigExportRequest` 등 alias로 re-export
3. **downloadOptimizationYaml**: apiFetch 미사용, 직접 fetch + blob() (JSON 파싱 불가)

## 품질 검사 결과

| 검사 항목 | 결과 |
|-----------|------|
| 인수 테스트 (98건) | PASS |
| ESLint | 에러 0건 |
| TypeScript (tsc --noEmit) | 에러 0건 |
| Next.js build | 성공 |

## 파일 목록

### 신규 생성 (17개)
- web/lib/types/api.ts
- web/lib/types/common.ts
- web/lib/types/experiments.ts
- web/lib/types/m1.ts
- web/lib/types/m2.ts
- web/lib/types/m3.ts
- web/lib/types/pipeline.ts
- web/lib/types/transfer.ts
- web/lib/types/index.ts
- web/lib/api/client.ts
- web/lib/api/experiments.ts
- web/lib/api/m1.ts
- web/lib/api/m2.ts
- web/lib/api/m3.ts
- web/lib/api/pipeline.ts
- web/lib/api/transfer.ts
- web/lib/api/index.ts
