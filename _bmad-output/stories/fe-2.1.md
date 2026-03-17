# Story FE-2.1: 파이프라인 대시보드

Status: done

## Story

As a 시스템 운영자,
I want M1→M2→M3 파이프라인을 트리거하고 실시간으로 상태를 모니터링하는 대시보드 페이지를 구현하기를,
So that 파이프라인 실행/모니터링/재실행을 한 화면에서 수행할 수 있다.

**커버하는 요구사항:** Epic FE-2 (대시보드 페이지)의 첫 번째이자 유일한 스토리

**컨텍스트:**
- FE-1.1에서 Next.js 프로젝트 초기화, `web/app/dashboard/page.tsx` 빈 껍데기 생성 완료
- FE-1.2에서 Pipeline API 함수 4개(`triggerPipeline`, `getPipelineStatus`, `listPipelineRuns`, `retryPipeline`), Experiments API 함수 3개(`listExperiments`) 구현 완료
- FE-1.3에서 공통 컴포넌트 7개(StatusBadge, ProgressBar, ErrorAlert, LoadingSpinner, ConfirmDialog, DataTable, EmptyState) + 훅 4개(usePipelinePoller, useTaskPoller, useOptimizationPoller, useToast) 구현 완료
- 기존 빈 대시보드 페이지(`web/app/dashboard/page.tsx`)를 수정하여 실제 기능을 채움
- 백엔드(FastAPI)는 수정하지 않음 — 기존 REST API `/api/v1/pipeline/*`, `/api/v1/experiments` 그대로 호출

---

## Acceptance Criteria (BDD)

### AC-1: PipelineTriggerCard — 파이프라인 트리거

**Given** 대시보드 페이지에 접속했을 때
**When** PipelineTriggerCard 컴포넌트를 렌더링하면
**Then** 실험 ID 선택 드롭다운이 표시된다 (기존 `listExperiments()` API로 목록 로드)
**And** "파이프라인 실행" 버튼이 표시된다
**And** 실험을 선택하지 않으면 실행 버튼이 비활성화된다
**And** 실행 버튼 클릭 시 `triggerPipeline({ experiment_id })` API를 호출한다
**And** API 호출 중에는 실행 버튼에 로딩 스피너가 표시되고 비활성화된다
**And** 성공 시 반환된 `pipeline_run_id`를 dashboardStore에 저장하고 폴링이 시작된다
**And** 실패 시 에러 토스트가 표시된다

### AC-2: PipelineStatusCard — 실시간 상태 모니터링

**Given** 파이프라인이 실행 중일 때 (dashboardStore에 currentRunId가 있음)
**When** PipelineStatusCard 컴포넌트를 렌더링하면
**Then** 현재 파이프라인 상태가 StatusBadge로 표시된다
**And** 전체 진행률이 ProgressBar로 표시된다 (PipelineStatus.progress 값 사용)
**And** 현재 실행 중인 모듈명(current_module)이 텍스트로 표시된다
**And** 에러가 있으면(errors 배열) ErrorAlert로 표시된다
**And** `usePipelinePoller(currentRunId)`로 5초 간격 자동 폴링이 동작한다
**And** 완료 시 성공 토스트("파이프라인 완료")가 표시된다
**And** 실패 시 에러 토스트("파이프라인 실패")가 표시되고 "재실행" 버튼이 나타난다

### AC-3: 재실행 기능

**Given** 파이프라인이 실패 상태일 때
**When** "재실행" 버튼을 클릭하면
**Then** `retryPipeline(runId)` API를 호출한다
**And** 성공 시 새로운 run_id로 폴링이 재시작된다
**And** 실패 시 에러 토스트가 표시된다

### AC-4: RecentRunsList — 최근 실행 목록

**Given** 대시보드 페이지에 접속했을 때
**When** RecentRunsList 컴포넌트를 렌더링하면
**Then** `listPipelineRuns(10)` API로 최근 10건의 실행 목록을 로드한다
**And** 각 실행은 카드 형태로 표시된다 (run ID, 상태 배지, 생성일, 완료일)
**And** 실행 목록이 없으면 EmptyState("아직 실행 내역이 없습니다")가 표시된다
**And** 로딩 중에는 LoadingSpinner가 표시된다
**And** 카드 클릭 시 해당 run의 상태를 dashboardStore에 설정하고 PipelineStatusCard에 반영된다

### AC-5: dashboardStore — 대시보드 상태 관리

**Given** 대시보드의 상태를 관리해야 할 때
**When** dashboardStore를 사용하면
**Then** `currentRunId` (현재 모니터링 중인 run ID)를 저장/조회할 수 있다
**And** `setCurrentRunId(id)` 메서드로 run ID를 설정할 수 있다
**And** `clearCurrentRunId()` 메서드로 run ID를 null로 초기화할 수 있다

### AC-6: UI 반응성 + 에러 처리

**Given** 사용자가 대시보드를 조작할 때
**When** 파이프라인이 실행 중이더라도
**Then** UI가 블로킹 없이 반응한다 (TanStack Query의 비동기 처리)
**And** 실험 목록 로딩 실패 시 ErrorAlert가 표시되고 "재시도" 버튼이 동작한다
**And** 파이프라인 실행 목록 로딩 실패 시 에러 메시지가 표시된다

---

## Tasks (구현 순서)

### Task 1: dashboardStore 생성 (AC: #5) [x]
- `web/lib/store/dashboardStore.ts` 생성
- Zustand 스토어:
  ```typescript
  interface DashboardStore {
    currentRunId: string | null;
    setCurrentRunId: (id: string) => void;
    clearCurrentRunId: () => void;
  }
  ```
- 단순한 상태 저장만 담당 (비즈니스 로직 없음)

### Task 2: PipelineTriggerCard 컴포넌트 (AC: #1) [x]
- `web/components/dashboard/PipelineTriggerCard.tsx` 생성 (`"use client"`)
- TanStack Query `useQuery`로 `listExperiments()` 호출 → 실험 목록 드롭다운
- 드롭다운: shadcn/ui `Select` 컴포넌트 사용 (없으면 HTML `<select>` 또는 `npx shadcn@latest add select`)
- 실행 버튼: `useMutation`으로 `triggerPipeline` 호출
- 성공 시: `dashboardStore.setCurrentRunId(response.pipeline_run_id)`
- 실패 시: `useToast().error(message)`
- UI: shadcn/ui `Card` (CardHeader, CardContent)로 래핑

### Task 3: PipelineStatusCard 컴포넌트 (AC: #2, #3) [x]
- `web/components/dashboard/PipelineStatusCard.tsx` 생성 (`"use client"`)
- `usePipelinePoller(currentRunId)` 훅으로 폴링
- StatusBadge: 파이프라인 전체 상태 (running/completed/failed)
- ProgressBar: `data.progress` 값 사용
- 현재 모듈명: `data.current_module` 텍스트 표시
- 에러: `data.errors` 배열이 있으면 ErrorAlert로 표시
- 완료/실패 감지: `useEffect`에서 `data.status` 변경 감시 → 토스트 표시
- 실패 시 "재실행" 버튼: `useMutation`으로 `retryPipeline(runId)` 호출 → 새 run_id로 교체
- `currentRunId`가 null이면 안내 메시지("파이프라인을 실행하면 여기에 상태가 표시됩니다")

### Task 4: RecentRunsList 컴포넌트 (AC: #4) [x]
- `web/components/dashboard/RecentRunsList.tsx` 생성 (`"use client"`)
- TanStack Query `useQuery`로 `listPipelineRuns(10)` 호출
- 각 run을 shadcn/ui `Card`로 표시:
  - run_id (앞 8자 표시)
  - StatusBadge (status)
  - 생성일 (created_at → 포맷팅)
  - 완료일 (completed_at → 포맷팅, 없으면 "-")
- 빈 상태: EmptyState 컴포넌트 사용
- 카드 클릭: `dashboardStore.setCurrentRunId(run.id)` → PipelineStatusCard에 반영
- 로딩: LoadingSpinner
- 새 파이프라인 실행 후 자동 갱신: queryKey `["pipeline-runs"]`를 invalidate

### Task 5: 대시보드 페이지 조합 (AC: #6) [x]
- `web/app/dashboard/page.tsx` 수정 (기존 빈 껍데기 대체)
- 레이아웃:
  ```
  PageHeader("파이프라인 대시보드", "M1→M2→M3 파이프라인 실행 및 모니터링")
  ┌─────────────────────┬──────────────────────┐
  │ PipelineTriggerCard │ PipelineStatusCard   │
  │ (좌측, 고정 너비)    │ (우측, 남은 영역)     │
  └─────────────────────┴──────────────────────┘
  ┌────────────────────────────────────────────┐
  │ RecentRunsList (전체 너비)                   │
  └────────────────────────────────────────────┘
  ```
- 반응형: 모바일에서는 세로 스택 (`grid grid-cols-1 lg:grid-cols-2 gap-6`)
- `"use client"` 명시 (상태 관리, 훅 사용)

### Task 6: shadcn/ui 추가 컴포넌트 설치 (필요 시) [x]
- PipelineTriggerCard의 드롭다운에 `select` 컴포넌트가 필요한 경우:
  ```bash
  cd web && npx shadcn@latest add select
  ```
- 이미 설치된 컴포넌트: button, card, sidebar, breadcrumb, separator, tooltip, input, skeleton, sheet, dialog, alert, badge, table, dropdown-menu

---

## Dev Notes

### 사용 가능한 기존 코드 (절대 재구현 금지)

**API 함수 (`@/lib/api/`):**
- `pipeline.ts`: `triggerPipeline(data)`, `getPipelineStatus(runId)`, `listPipelineRuns(limit?)`, `retryPipeline(runId, configOverride?)`
- `experiments.ts`: `listExperiments()`

**타입 (`@/lib/types/`):**
- `pipeline.ts`: `PipelineTriggerRequest { experiment_id: UUID; modules?: string[]; options?: Record<string, unknown> }`, `PipelineRun { id, experiment_id, status, modules, created_at, completed_at? }`, `PipelineStatus { run_id, status, current_module?, progress, errors? }`, `RetryRequest`
- `experiments.ts`: `Experiment { id, name, created_at, updated_at }`
- `common.ts`: `UUID`, `Timestamp`, `TaskStatus`

**공통 컴포넌트 (`@/components/common/`):**
- `StatusBadge` — status prop에 따라 색상 배지 (running, success, failed, pending 등)
- `ProgressBar` — value(0-100), label, showLabel props
- `ErrorAlert` — message, title, details, onRetry, onDismiss props
- `LoadingSpinner` — size(sm/md/lg), label, fullPage props
- `EmptyState` — icon, title, description, action props

**훅 (`@/lib/hooks/`):**
- `usePipelinePoller(runId)` — 5초 간격 폴링, completed/failed 시 자동 중단
- `useToast()` — success/error/info 메서드, 3초 자동 dismiss

**레이아웃 (`@/components/layout/`):**
- `PageHeader` — title(필수), description(선택), children(우측 액션)

### triggerPipeline 응답 처리

`triggerPipeline`은 `Record<string, unknown>`을 반환한다. 실제 FastAPI 응답에서 `pipeline_run_id` 필드를 포함하므로:

```typescript
const result = await triggerPipeline({ experiment_id: selectedExperimentId });
const runId = result.pipeline_run_id as string;
dashboardStore.setCurrentRunId(runId);
```

### 완료/실패 토스트 타이밍

`usePipelinePoller`가 status 변경을 감지하면 토스트를 표시해야 한다. `useEffect`로 `data?.status` 변경을 감시:

```typescript
const prevStatusRef = useRef<string | undefined>();

useEffect(() => {
  if (!data?.status) return;
  if (prevStatusRef.current === data.status) return;

  if (data.status === "completed" && prevStatusRef.current !== undefined) {
    toast.success("파이프라인이 완료되었습니다.");
  }
  if (data.status === "failed" && prevStatusRef.current !== undefined) {
    toast.error("파이프라인 실행이 실패했습니다.");
  }

  prevStatusRef.current = data.status;
}, [data?.status]);
```

`prevStatusRef.current !== undefined` 조건은 초기 로드 시 토스트 방지 목적이다. 단, 이미 completed/failed 상태인 run을 RecentRunsList에서 클릭하여 로드했을 때도 토스트가 뜨지 않도록 주의한다.

### RecentRunsList 자동 갱신

새 파이프라인 실행 후 목록을 갱신하려면 TanStack Query의 `queryClient.invalidateQueries`를 사용:

```typescript
const queryClient = useQueryClient();
// triggerPipeline 성공 후
queryClient.invalidateQueries({ queryKey: ["pipeline-runs"] });
```

### 날짜 포맷팅

`created_at`, `completed_at`은 ISO 8601 문자열이다. 간단한 포맷팅 유틸:

```typescript
function formatDate(iso: string): string {
  return new Date(iso).toLocaleString("ko-KR", {
    year: "numeric", month: "2-digit", day: "2-digit",
    hour: "2-digit", minute: "2-digit",
  });
}
```

`web/lib/utils/formatters.ts`가 Plan에 정의되어 있지만, 아직 구현되지 않았다면 대시보드 컴포넌트 내에 인라인 유틸로 작성하거나 `formatters.ts`를 새로 생성해도 된다.

### 프로젝트 구조 준수사항

- 모든 대시보드 컴포넌트는 `web/components/dashboard/` 디렉토리에 배치
- `"use client"` 지시문 필수 (상태, 이벤트 핸들러, 훅 사용)
- import는 `@/` alias 사용: `@/components/common/StatusBadge`, `@/lib/hooks/useToast`
- Tailwind CSS만 사용 (인라인 스타일, CSS 모듈 금지)
- shadcn/ui 컴포넌트 기반 UI (Card, Button, Select 등)

### 재실행 후 상태 초기화

재실행(retry) 성공 시:
1. 새 run_id를 dashboardStore에 설정 → 자동으로 폴링 재시작
2. `prevStatusRef`를 초기화하여 새 run의 완료/실패 토스트가 다시 동작하도록 함
3. RecentRunsList 갱신 (invalidateQueries)

### References

- [Source: docs/plans/PLAN_nextjs-frontend.md#Epic FE-2]
- [Source: web/lib/api/pipeline.ts] — Pipeline API 4개 함수
- [Source: web/lib/api/experiments.ts] — Experiments API 3개 함수
- [Source: web/lib/types/pipeline.ts] — PipelineTriggerRequest, PipelineRun, PipelineStatus
- [Source: web/lib/types/experiments.ts] — Experiment
- [Source: web/lib/hooks/usePipelinePoller.ts] — 5초 폴링 훅
- [Source: web/lib/hooks/useToast.ts] — 토스트 알림 훅
- [Source: web/components/common/] — StatusBadge, ProgressBar, ErrorAlert, LoadingSpinner, EmptyState
- [Source: web/app/dashboard/page.tsx] — 기존 빈 껍데기 (수정 대상)

---

## 예상 파일 목록

| 파일 경로 | 설명 | Task |
|-----------|------|------|
| `web/lib/store/dashboardStore.ts` | 대시보드 Zustand 스토어 | 1 |
| `web/components/dashboard/PipelineTriggerCard.tsx` | 파이프라인 트리거 카드 | 2 |
| `web/components/dashboard/PipelineStatusCard.tsx` | 파이프라인 상태 모니터링 카드 | 3 |
| `web/components/dashboard/RecentRunsList.tsx` | 최근 실행 목록 | 4 |
| `web/app/dashboard/page.tsx` | 대시보드 페이지 (기존 파일 수정) | 5 |

---

## 품질 기준

### 린트 및 타입 검사
- `cd web && npm run lint` — ESLint 에러 0건
- `cd web && npx tsc --noEmit` — TypeScript 컴파일 에러 0건

### 빌드 검증
- `cd web && npm run build` — 빌드 에러 0건

### 동작 검증
- `cd web && npm run dev` — 개발 서버 정상 시작
- 대시보드 페이지(`/dashboard`) 접근 가능
- 실험 목록 드롭다운 표시 (API 실패 시 에러 표시)
- 파이프라인 실행 버튼 동작 (API 미연결 시에도 에러 토스트 정상 표시)
- 기존 다른 페이지(M1, M2, M3, 실험 관리) 정상 렌더링 (리그레션 없음)

---

## 의존성

- **선행 스토리**: FE-1.1 (프로젝트 초기화) — done, FE-1.2 (API 클라이언트) — done, FE-1.3 (공통 컴포넌트 + 훅) — done
- **후행 스토리**: 없음 (Epic FE-2 유일 스토리)

---

## Dev Agent Record

### Agent Model Used
Claude Opus 4.6 (1M context)

### Debug Log References
- 토스트 테스트 실패: AC-1의 비동기 mutation onSuccess가 다음 테스트로 유출되어 Zustand store를 오염시킴
  - 원인: TanStack Query mutation의 onSuccess는 컴포넌트 unmount 후에도 실행 가능 (Zustand은 React state가 아님)
  - 해결: PipelineTriggerCard에 mountedRef guard 추가 → unmount 후 store 업데이트 방지

### Completion Notes List
- Task 1: Zustand store 생성. currentRunId, setCurrentRunId, clearCurrentRunId 3개 인터페이스
- Task 2: PipelineTriggerCard — listExperiments useQuery, triggerPipeline useMutation, HTML select(combobox role), mount guard 패턴 적용
- Task 3: PipelineStatusCard — usePipelinePoller 5초 폴링, prevStatusRef+prevRunIdRef로 상태 변경 감지 후 토스트 표시, retryPipeline useMutation, toastRef 패턴(render 중 ref 쓰기 방지)
- Task 4: RecentRunsList — listPipelineRuns(10) useQuery, 카드 클릭 시 dashboardStore 업데이트, EmptyState/LoadingSpinner/ErrorAlert 분기
- Task 5: DashboardPage — PageHeader + 2-column grid(lg) + RecentRunsList 조합, "use client"
- Task 6: shadcn/ui select 미설치 (HTML select로 테스트 요구사항 충족)
- vitest.config.ts: testTimeout 15초 (usePipelinePoller 5초 refetchInterval 대응)
- vitest.setup.tsx: afterEach에서 dashboardStore/toastStore 초기화 (테스트 간 상태 격리)

### Change Log
- 2026-03-17: FE-2.1 구현 완료 — 5개 소스 파일 생성/수정, 2개 설정 파일 수정

### File List
| 파일 | 상태 |
|------|------|
| `web/lib/store/dashboardStore.ts` | 신규 |
| `web/components/dashboard/PipelineTriggerCard.tsx` | 신규 |
| `web/components/dashboard/PipelineStatusCard.tsx` | 신규 |
| `web/components/dashboard/RecentRunsList.tsx` | 신규 |
| `web/app/dashboard/page.tsx` | 수정 |
| `web/vitest.config.ts` | 수정 (testTimeout 추가) |
| `web/vitest.setup.tsx` | 수정 (store 초기화 추가) |
