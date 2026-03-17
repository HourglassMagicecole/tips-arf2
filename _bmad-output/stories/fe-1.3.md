# Story FE-1.3: 공통 UI 컴포넌트 + 훅

Status: done

## Story

As a 프론트엔드 개발자,
I want 모든 페이지에서 재사용 가능한 공통 UI 컴포넌트 7개와 커스텀 훅 4개를 구현하기를,
So that 이후 페이지 개발에서 일관된 UI와 폴링/알림 패턴을 바로 사용할 수 있다.

**커버하는 요구사항:** Epic FE-1 (프로젝트 기반 + 공통 컴포넌트)의 세 번째 스토리

**컨텍스트:**
- FE-1.1에서 Next.js 프로젝트 초기화, shadcn/ui (button, card, sidebar, breadcrumb, separator, tooltip, input, skeleton, sheet) 설치 완료
- FE-1.2에서 `apiFetch<T>()` 래퍼, `ApiError` 클래스, 모듈별 API 함수 (experiments, m1, m2, m3, pipeline, transfer), TypeScript 타입 정의 완성
- TanStack Query Provider + Zustand 설치 완료 (FE-1.1)
- Vitest + @testing-library/react 설치 완료 (FE-1.1)
- 라이트 모드 고정, `@/*` import alias 사용

---

## Acceptance Criteria (BDD)

### AC-1: StatusBadge 컴포넌트

**Given** 상태를 시각적으로 구분해야 할 때
**When** `StatusBadge` 컴포넌트를 렌더링하면
**Then** `status` prop에 따라 다른 색상의 배지가 표시된다:
  - `running` / `STARTED` / `PROGRESS` → 파란색 (애니메이션 펄스 포함)
  - `success` / `SUCCESS` / `completed` → 초록색
  - `failed` / `FAILURE` → 빨간색
  - `pending` / `PENDING` → 회색
  - `warning` / `REVOKED` → 노란색
**And** `size` prop으로 `sm` / `md` (기본값) 크기를 선택할 수 있다
**And** 상태 텍스트가 배지 안에 표시된다 (한글 라벨 매핑: running→"실행 중", success→"성공" 등)
**And** 알 수 없는 상태값은 회색 배지에 원본 텍스트를 그대로 표시한다

**Props 인터페이스:**
```typescript
interface StatusBadgeProps {
  status: string;
  size?: "sm" | "md";
  className?: string;
}
```

### AC-2: ProgressBar 컴포넌트

**Given** 작업 진행률을 표시해야 할 때
**When** `ProgressBar` 컴포넌트를 렌더링하면
**Then** `value` prop (0~100)에 따라 바의 채움 비율이 변한다
**And** 바 우측에 퍼센트 텍스트(예: "75%")가 표시된다
**And** `showLabel` prop이 `false`이면 퍼센트 텍스트를 숨긴다
**And** `value`가 100이면 초록색, 그 외에는 파란색 배경으로 표시된다
**And** `label` prop (선택)이 있으면 바 상단 좌측에 텍스트 라벨을 표시한다

**Props 인터페이스:**
```typescript
interface ProgressBarProps {
  value: number;          // 0~100
  label?: string;         // 바 상단 텍스트 (예: "M1 데이터 생성")
  showLabel?: boolean;    // 퍼센트 텍스트 표시 여부 (기본 true)
  className?: string;
}
```

### AC-3: ErrorAlert 컴포넌트

**Given** API 호출 또는 작업이 실패했을 때
**When** `ErrorAlert` 컴포넌트를 렌더링하면
**Then** 빨간색 배경의 알림 영역에 에러 메시지가 표시된다
**And** `title` prop (선택)이 있으면 제목을 표시한다
**And** `onRetry` prop이 전달되면 "재시도" 버튼이 표시된다
**And** `onDismiss` prop이 전달되면 "닫기(X)" 버튼이 표시된다
**And** `details` prop (선택)이 있으면 접을 수 있는 상세 영역에 표시된다

**Props 인터페이스:**
```typescript
interface ErrorAlertProps {
  message: string;
  title?: string;
  details?: string;
  onRetry?: () => void;
  onDismiss?: () => void;
  className?: string;
}
```

### AC-4: LoadingSpinner 컴포넌트

**Given** 데이터 로딩 중일 때
**When** `LoadingSpinner` 컴포넌트를 렌더링하면
**Then** 회전 애니메이션이 있는 스피너가 표시된다
**And** `size` prop으로 `sm` (16px) / `md` (24px, 기본값) / `lg` (40px) 크기를 선택할 수 있다
**And** `label` prop (선택)이 있으면 스피너 아래에 텍스트를 표시한다
**And** `fullPage` prop이 `true`이면 화면 중앙에 표시된다

**Props 인터페이스:**
```typescript
interface LoadingSpinnerProps {
  size?: "sm" | "md" | "lg";
  label?: string;
  fullPage?: boolean;
  className?: string;
}
```

### AC-5: ConfirmDialog 컴포넌트

**Given** 위험한 동작(삭제 등) 전 확인이 필요할 때
**When** `ConfirmDialog` 컴포넌트를 렌더링하면
**Then** `open` prop이 `true`일 때 모달 다이얼로그가 표시된다
**And** `title`과 `description` 텍스트가 표시된다
**And** "취소" 버튼과 "확인" 버튼이 표시된다
**And** "확인" 버튼은 `variant` prop에 따라 스타일이 바뀐다 (`danger`이면 빨간색)
**And** `confirmLabel` / `cancelLabel` prop으로 버튼 텍스트를 커스터마이징할 수 있다
**And** "확인" 클릭 시 `onConfirm` 콜백이 호출된다
**And** "취소" 클릭 또는 외부 클릭 시 `onCancel` 콜백이 호출된다
**And** `loading` prop이 `true`이면 확인 버튼에 스피너가 표시되고 비활성화된다

**Props 인터페이스:**
```typescript
interface ConfirmDialogProps {
  open: boolean;
  title: string;
  description: string;
  confirmLabel?: string;   // 기본값: "확인"
  cancelLabel?: string;    // 기본값: "취소"
  variant?: "default" | "danger";
  loading?: boolean;
  onConfirm: () => void;
  onCancel: () => void;
}
```

### AC-6: DataTable 컴포넌트

**Given** 데이터를 테이블 형태로 표시해야 할 때
**When** `DataTable` 컴포넌트를 렌더링하면
**Then** `columns` 정의에 따라 헤더와 행이 표시된다
**And** `data`가 빈 배열이면 `EmptyState` 컴포넌트가 테이블 대신 표시된다
**And** 컬럼에 `sortable: true`가 설정되면 헤더 클릭으로 오름차순/내림차순 정렬이 가능하다
**And** `loading` prop이 `true`이면 Skeleton 행이 표시된다
**And** 정렬 상태(컬럼, 방향)가 컴포넌트 내부에서 관리된다

**Props 인터페이스:**
```typescript
interface Column<T> {
  key: string;
  header: string;
  sortable?: boolean;
  render?: (value: unknown, row: T) => React.ReactNode;
  className?: string;
}

interface DataTableProps<T> {
  columns: Column<T>[];
  data: T[];
  loading?: boolean;
  emptyMessage?: string;
  emptyAction?: React.ReactNode;
  onRowClick?: (row: T) => void;
  className?: string;
}
```

### AC-7: EmptyState 컴포넌트

**Given** 표시할 데이터가 없을 때
**When** `EmptyState` 컴포넌트를 렌더링하면
**Then** 중앙 정렬된 아이콘 + 메시지가 표시된다
**And** `icon` prop (lucide-react 아이콘 컴포넌트)이 상단에 표시된다
**And** `title`이 메시지 제목으로 표시된다
**And** `description` (선택)이 제목 아래에 보조 텍스트로 표시된다
**And** `action` (선택) prop이 있으면 하단에 액션 버튼/링크가 표시된다

**Props 인터페이스:**
```typescript
interface EmptyStateProps {
  icon?: React.ComponentType<{ className?: string }>;
  title: string;
  description?: string;
  action?: React.ReactNode;
  className?: string;
}
```

### AC-8: usePipelinePoller 훅 — 파이프라인 상태 5초 폴링

**Given** 파이프라인 실행 상태를 실시간 모니터링해야 할 때
**When** `usePipelinePoller(runId)` 훅을 호출하면
**Then** `getPipelineStatus(runId)` API를 5초 간격으로 폴링한다 (TanStack Query `refetchInterval`)
**And** `runId`가 `null` 또는 `undefined`이면 폴링을 시작하지 않는다 (`enabled: false`)
**And** 응답 status가 `completed` 또는 `failed`이면 폴링을 자동 중단한다 (`refetchInterval: false`)
**And** 반환값: `{ data: PipelineStatus | undefined, isLoading, isError, error }`

**함수 시그니처:**
```typescript
function usePipelinePoller(runId: string | null | undefined): UseQueryResult<PipelineStatus>;
```

### AC-9: useTaskPoller 훅 — 비동기 작업 2초 폴링

**Given** M2 평가/RED팀 비동기 작업의 진행 상태를 추적해야 할 때
**When** `useTaskPoller(taskId)` 훅을 호출하면
**Then** `getTaskStatus(taskId)` API를 2초 간격으로 폴링한다
**And** `taskId`가 `null` 또는 `undefined`이면 폴링을 시작하지 않는다
**And** 응답 status가 `SUCCESS` 또는 `FAILURE`이면 폴링을 자동 중단한다
**And** 반환값: `{ data: TaskStatusResponse | undefined, isLoading, isError, error }`

**함수 시그니처:**
```typescript
function useTaskPoller(taskId: string | null | undefined): UseQueryResult<TaskStatusResponse>;
```

### AC-10: useOptimizationPoller 훅 — M3 최적화 3초 폴링

**Given** M3 최적화 작업의 진행 상태를 추적해야 할 때
**When** `useOptimizationPoller(taskId)` 훅을 호출하면
**Then** `getOptimizationStatus(taskId)` API를 3초 간격으로 폴링한다
**And** `taskId`가 `null` 또는 `undefined`이면 폴링을 시작하지 않는다
**And** 응답 status가 `SUCCESS` 또는 `FAILURE`이면 폴링을 자동 중단한다
**And** 반환값: `{ data, isLoading, isError, error }`

**함수 시그니처:**
```typescript
function useOptimizationPoller(taskId: string | null | undefined): UseQueryResult<Record<string, unknown>>;
```

### AC-11: useToast 훅 — 토스트 알림

**Given** 사용자에게 일시적인 알림을 표시해야 할 때
**When** `useToast()` 훅을 사용하면
**Then** `toast.success(message)` 호출 시 초록색 성공 토스트가 표시된다
**And** `toast.error(message)` 호출 시 빨간색 에러 토스트가 표시된다
**And** `toast.info(message)` 호출 시 파란색 정보 토스트가 표시된다
**And** 토스트는 기본 3초 후 자동으로 사라진다
**And** `duration` 옵션으로 표시 시간을 커스터마이징할 수 있다
**And** 여러 토스트가 동시에 표시될 수 있다 (스택 형태)
**And** 토스트 컨테이너(`ToastProvider`)가 루트 레이아웃에 배치된다

**함수 시그니처:**
```typescript
interface ToastOptions {
  duration?: number;  // ms, 기본 3000
}

interface UseToastReturn {
  success: (message: string, options?: ToastOptions) => void;
  error: (message: string, options?: ToastOptions) => void;
  info: (message: string, options?: ToastOptions) => void;
  dismiss: (id: string) => void;
}

function useToast(): UseToastReturn;
```

### AC-12: shadcn/ui 추가 컴포넌트 설치

**Given** ConfirmDialog, DataTable 등에 필요한 shadcn/ui 컴포넌트가 아직 설치되지 않았을 때
**When** 필요한 컴포넌트를 설치하면
**Then** `dialog`, `alert`, `badge`, `table`, `dropdown-menu` 컴포넌트가 `web/components/ui/`에 추가된다
**And** 기존 설치된 컴포넌트 (button, card, sidebar, breadcrumb 등)에 영향이 없다

### AC-13: 테스트 — 공통 컴포넌트

**Given** 공통 컴포넌트의 품질을 보장해야 할 때
**When** `npm test`를 실행하면
**Then** 각 컴포넌트별 최소 1개 이상의 렌더링 테스트가 통과한다:
  - StatusBadge: 상태별 올바른 색상 클래스 적용 확인
  - ProgressBar: value에 따른 width 스타일 확인
  - ErrorAlert: 재시도 버튼 클릭 콜백 호출 확인
  - LoadingSpinner: 크기별 렌더링 확인
  - ConfirmDialog: 확인/취소 콜백 호출 확인
  - DataTable: 빈 데이터 시 EmptyState 표시 확인, 정렬 동작 확인
  - EmptyState: title/description 렌더링 확인
**And** 모든 테스트가 `@testing-library/react`를 사용한다

### AC-14: 테스트 — 폴링 훅

**Given** 폴링 훅의 동작을 검증해야 할 때
**When** 훅 테스트를 실행하면
**Then** 각 폴링 훅이 올바른 인터벌로 API를 호출하는지 확인한다:
  - usePipelinePoller: taskId가 null일 때 API 호출하지 않음
  - useTaskPoller: SUCCESS 상태에서 폴링 중단 확인
  - useOptimizationPoller: FAILURE 상태에서 폴링 중단 확인
**And** `@tanstack/react-query` 테스트 유틸을 사용하여 QueryClient를 제공한다

---

## Tasks (구현 순서)

### Task 1: shadcn/ui 추가 컴포넌트 설치 (AC: #12)
- 필요한 컴포넌트 설치:
  ```bash
  cd web && npx shadcn@latest add dialog alert badge table dropdown-menu
  ```
- 설치 후 `web/components/ui/` 디렉토리에 파일 확인

### Task 2: StatusBadge 컴포넌트 (AC: #1)
- `web/components/common/StatusBadge.tsx` 생성
- 상태 → 색상 매핑 객체 정의
- 상태 → 한글 라벨 매핑 (running→"실행 중", success→"성공", failed→"실패", pending→"대기 중", warning→"경고")
- shadcn/ui `Badge` 컴포넌트 활용, 상태별 className variant
- running 상태에 `animate-pulse` 클래스 추가

### Task 3: ProgressBar 컴포넌트 (AC: #2)
- `web/components/common/ProgressBar.tsx` 생성
- Tailwind CSS로 바 구현 (배경 gray-200, 채움 blue-500, 100%일 때 green-500)
- `Math.min(100, Math.max(0, value))`로 값 범위 보정
- 바 상단에 선택적 라벨, 우측에 퍼센트 텍스트

### Task 4: ErrorAlert 컴포넌트 (AC: #3)
- `web/components/common/ErrorAlert.tsx` 생성
- shadcn/ui `Alert` 컴포넌트 기반 (`variant="destructive"`)
- lucide-react `AlertCircle` 아이콘 사용
- 재시도 버튼: shadcn/ui `Button` (variant="outline", size="sm")
- 상세 영역: `<details><summary>` 또는 접기/펼치기 토글

### Task 5: LoadingSpinner 컴포넌트 (AC: #4)
- `web/components/common/LoadingSpinner.tsx` 생성
- CSS `animate-spin` + 원형 SVG 스피너
- 크기별 dimension 매핑: sm=16, md=24, lg=40
- fullPage: `fixed inset-0 flex items-center justify-center` 스타일

### Task 6: ConfirmDialog 컴포넌트 (AC: #5)
- `web/components/common/ConfirmDialog.tsx` 생성
- shadcn/ui `Dialog` (DialogContent, DialogHeader, DialogTitle, DialogDescription, DialogFooter) 사용
- danger variant: 확인 버튼에 `variant="destructive"` 적용
- loading 상태: 확인 버튼 내 LoadingSpinner + disabled

### Task 7: EmptyState 컴포넌트 (AC: #7)
- `web/components/common/EmptyState.tsx` 생성
- 기본 아이콘: lucide-react `Inbox`
- 중앙 정렬: `flex flex-col items-center justify-center py-12`
- 아이콘 → title(text-lg font-medium) → description(text-muted-foreground) → action 순서

### Task 8: DataTable 컴포넌트 (AC: #6)
- `web/components/common/DataTable.tsx` 생성
- shadcn/ui `Table` (TableHeader, TableBody, TableRow, TableHead, TableCell) 사용
- 정렬 기능: 컬럼 헤더 클릭 → 내부 state로 sortKey/sortDirection 관리
- 정렬 방향 표시: lucide-react `ArrowUpDown` / `ArrowUp` / `ArrowDown` 아이콘
- 빈 데이터: EmptyState 렌더링
- loading: Skeleton 행 3개 표시
- `onRowClick`: 행 hover 효과 + 커서 포인터 + 클릭 콜백

### Task 9: useToast 훅 + ToastProvider (AC: #11)
- `web/lib/hooks/useToast.ts` 생성
- Zustand 미니 스토어로 토스트 상태 관리 (id, type, message, duration)
- `web/components/common/ToastProvider.tsx` 생성 — 토스트 렌더링 컨테이너
- 화면 우상단 고정 위치, 스택 레이아웃 (newest on top)
- 자동 dismiss: `setTimeout`으로 duration 후 제거
- 수동 dismiss: X 버튼 클릭
- 타입별 색상: success(green), error(red), info(blue)
- `web/app/layout.tsx`에 ToastProvider 추가

### Task 10: usePipelinePoller 훅 (AC: #8)
- `web/lib/hooks/usePipelinePoller.ts` 생성
- TanStack Query `useQuery` 사용:
  ```typescript
  useQuery({
    queryKey: ["pipeline-status", runId],
    queryFn: () => getPipelineStatus(runId!),
    enabled: !!runId,
    refetchInterval: (query) => {
      const status = query.state.data?.status;
      if (status === "completed" || status === "failed") return false;
      return 5000;
    },
  });
  ```
- `@/lib/api/pipeline`에서 `getPipelineStatus` import

### Task 11: useTaskPoller 훅 (AC: #9)
- `web/lib/hooks/useTaskPoller.ts` 생성
- `@/lib/api/m2`에서 `getTaskStatus` import
- 폴링 간격: 2000ms
- 중단 조건: status가 `SUCCESS` 또는 `FAILURE`

### Task 12: useOptimizationPoller 훅 (AC: #10)
- `web/lib/hooks/useOptimizationPoller.ts` 생성
- `@/lib/api/m3`에서 `getOptimizationStatus` import
- 폴링 간격: 3000ms
- 중단 조건: status가 `SUCCESS` 또는 `FAILURE`

### Task 13: Index 파일 정리
- `web/components/common/index.ts` — 모든 공통 컴포넌트 re-export
- `web/lib/hooks/index.ts` — 모든 훅 re-export

### Task 14: 컴포넌트 테스트 (AC: #13)
- `web/__tests__/components/common/StatusBadge.test.tsx`
- `web/__tests__/components/common/ProgressBar.test.tsx`
- `web/__tests__/components/common/ErrorAlert.test.tsx`
- `web/__tests__/components/common/LoadingSpinner.test.tsx`
- `web/__tests__/components/common/ConfirmDialog.test.tsx`
- `web/__tests__/components/common/DataTable.test.tsx`
- `web/__tests__/components/common/EmptyState.test.tsx`
- 각 테스트: `render` + `screen.getByText/getByRole` + `fireEvent` 사용

### Task 15: 훅 테스트 (AC: #14)
- `web/__tests__/hooks/usePipelinePoller.test.ts`
- `web/__tests__/hooks/useTaskPoller.test.ts`
- `web/__tests__/hooks/useOptimizationPoller.test.ts`
- TanStack Query의 `renderHook` + `QueryClientProvider` 테스트 유틸 사용
- API 함수 mock: `vi.mock("@/lib/api/pipeline")` 등

---

## Dev Notes

### 아키텍처 준수사항

- **shadcn/ui 기반**: StatusBadge는 `Badge`, ErrorAlert는 `Alert`, ConfirmDialog는 `Dialog`, DataTable은 `Table` 활용. 이미 설치된 컴포넌트 위에 프로젝트 특화 래퍼를 만드는 구조
- **Tailwind CSS만 사용**: 인라인 스타일이나 CSS 모듈 사용 금지. 모든 스타일링은 Tailwind 유틸리티 클래스
- **`"use client"` 필수**: 모든 공통 컴포넌트와 훅은 클라이언트 컴포넌트 (이벤트 핸들러, useState, useQuery 사용)
- **import alias**: `@/components/common/StatusBadge`, `@/lib/hooks/useToast` 형태로 import

### 폴링 훅 구현 패턴

TanStack Query v5의 `refetchInterval` 콜백 패턴:

```typescript
// refetchInterval은 query 객체를 받아 number | false를 반환
refetchInterval: (query) => {
  const status = query.state.data?.status;  // optional chaining 필수 (초기 undefined)
  if (status === "completed" || status === "failed") return false;
  return 5000;
},
```

**주의**: `query.state.data`가 초기에 `undefined`이므로 optional chaining 필수. 없으면 첫 폴링에서 에러 발생.

### 토스트 구현 전략

shadcn/ui의 `toast` 컴포넌트를 사용하는 대신, Zustand 미니 스토어 기반으로 직접 구현하는 이유:
1. shadcn/ui toast는 `sonner` 의존성이 필요하며 추가 설치가 필요
2. 프로젝트 요구사항에 맞는 간단한 구현이 더 유지보수하기 쉬움
3. 다만, shadcn/ui toast (`sonner`)를 사용하는 것도 허용 — Dev 판단에 맡김

대안: `npx shadcn@latest add sonner`로 sonner 기반 toast를 설치하고, useToast를 래퍼로 구현하는 방식도 가능.

### DataTable 정렬 구현

```typescript
// 내부 정렬 상태
const [sortKey, setSortKey] = useState<string | null>(null);
const [sortDir, setSortDir] = useState<"asc" | "desc">("asc");

// 정렬된 데이터
const sortedData = useMemo(() => {
  if (!sortKey) return data;
  return [...data].sort((a, b) => {
    const aVal = a[sortKey as keyof T];
    const bVal = b[sortKey as keyof T];
    if (aVal < bVal) return sortDir === "asc" ? -1 : 1;
    if (aVal > bVal) return sortDir === "asc" ? 1 : -1;
    return 0;
  });
}, [data, sortKey, sortDir]);
```

### 컴포넌트 간 의존성

```
EmptyState (독립)
  ↑
DataTable (EmptyState 사용)

LoadingSpinner (독립)
  ↑
ConfirmDialog (LoadingSpinner 사용)
DataTable (Skeleton 사용 — shadcn/ui, LoadingSpinner 아님)

ToastProvider (독립, Zustand 스토어)
  ↑
useToast (ToastProvider 스토어 사용)
```

### 기존 파일 참조

- **API 함수**: `web/lib/api/pipeline.ts` (`getPipelineStatus`), `web/lib/api/m2.ts` (`getTaskStatus`), `web/lib/api/m3.ts` (`getOptimizationStatus`)
- **타입**: `web/lib/types/pipeline.ts` (`PipelineStatus`), `web/lib/types/m2.ts` (`TaskStatusResponse`), `web/lib/types/m3.ts` (OptimizationRun 등)
- **설치된 shadcn/ui**: button, card, sidebar, breadcrumb, separator, tooltip, input, skeleton, sheet

---

## 예상 파일 목록

| 파일 경로 | 설명 | Task |
|-----------|------|------|
| `web/components/common/StatusBadge.tsx` | 상태 배지 컴포넌트 | 2 |
| `web/components/common/ProgressBar.tsx` | 진행률 바 컴포넌트 | 3 |
| `web/components/common/ErrorAlert.tsx` | 에러 알림 컴포넌트 | 4 |
| `web/components/common/LoadingSpinner.tsx` | 로딩 스피너 컴포넌트 | 5 |
| `web/components/common/ConfirmDialog.tsx` | 확인 다이얼로그 컴포넌트 | 6 |
| `web/components/common/EmptyState.tsx` | 빈 상태 컴포넌트 | 7 |
| `web/components/common/DataTable.tsx` | 데이터 테이블 컴포넌트 | 8 |
| `web/components/common/ToastProvider.tsx` | 토스트 알림 컨테이너 | 9 |
| `web/components/common/index.ts` | 공통 컴포넌트 re-export | 13 |
| `web/lib/hooks/useToast.ts` | 토스트 훅 | 9 |
| `web/lib/hooks/usePipelinePoller.ts` | 파이프라인 폴링 훅 (5초) | 10 |
| `web/lib/hooks/useTaskPoller.ts` | 비동기 작업 폴링 훅 (2초) | 11 |
| `web/lib/hooks/useOptimizationPoller.ts` | 최적화 폴링 훅 (3초) | 12 |
| `web/lib/hooks/index.ts` | 훅 re-export | 13 |
| `web/__tests__/components/common/StatusBadge.test.tsx` | StatusBadge 테스트 | 14 |
| `web/__tests__/components/common/ProgressBar.test.tsx` | ProgressBar 테스트 | 14 |
| `web/__tests__/components/common/ErrorAlert.test.tsx` | ErrorAlert 테스트 | 14 |
| `web/__tests__/components/common/LoadingSpinner.test.tsx` | LoadingSpinner 테스트 | 14 |
| `web/__tests__/components/common/ConfirmDialog.test.tsx` | ConfirmDialog 테스트 | 14 |
| `web/__tests__/components/common/DataTable.test.tsx` | DataTable 테스트 | 14 |
| `web/__tests__/components/common/EmptyState.test.tsx` | EmptyState 테스트 | 14 |
| `web/__tests__/hooks/usePipelinePoller.test.ts` | 파이프라인 폴링 훅 테스트 | 15 |
| `web/__tests__/hooks/useTaskPoller.test.ts` | 작업 폴링 훅 테스트 | 15 |
| `web/__tests__/hooks/useOptimizationPoller.test.ts` | 최적화 폴링 훅 테스트 | 15 |

---

## 품질 기준

### 린트 및 타입 검사
- `cd web && npm run lint` — ESLint 에러 0건
- `cd web && npx tsc --noEmit` — TypeScript 컴파일 에러 0건

### 빌드 검증
- `cd web && npm run build` — 빌드 에러 0건

### 테스트
- `cd web && npm test` — 전체 테스트 통과
- 공통 컴포넌트 7개 + 폴링 훅 3개 = 최소 10개 테스트 파일

### 동작 검증
- `cd web && npm run dev` — 개발 서버 정상 시작
- 기존 페이지 (대시보드, M1, M2, M3, 실험 관리)가 정상 렌더링

---

## 의존성

- **선행 스토리**: FE-1.1 (프로젝트 초기화 + 레이아웃) — done, FE-1.2 (API 클라이언트 + 타입 정의) — done
- **후행 스토리**: FE-2.1 (대시보드), FE-3.1 (M1), FE-4.1 (M2), FE-5.1 (M3), FE-6.1 (실험 관리) — 모든 페이지 스토리가 이 스토리의 컴포넌트/훅을 사용

---

## 기술 참고

- **TanStack Query v5**: `refetchInterval` 콜백 시그니처가 v4와 다름. v5에서는 `(query: Query) => number | false` 형태
- **shadcn/ui Dialog**: Radix UI 기반 — `open`/`onOpenChange` prop으로 제어형(controlled) 사용 가능
- **Skeleton**: FE-1.1에서 이미 설치됨 — DataTable loading 상태에서 활용
- **lucide-react**: FE-1.1에서 이미 설치됨 — 아이콘 컴포넌트로 사용
- **Zustand**: FE-1.1에서 이미 설치됨 — useToast 내부 상태 관리에 사용 가능

---

## Dev Agent Record

### Agent Model Used

### Debug Log References

### Completion Notes List

### File List
