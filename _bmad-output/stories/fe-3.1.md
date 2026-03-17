# Story FE-3.1: 실험 + 템플릿 관리

Status: done

## Story

As a 데이터 엔지니어,
I want M1 데이터 생성 페이지에서 실험을 생성/선택하고 Agent 유형(템플릿)을 CRUD 관리하기를,
So that 합성 데이터 생성 작업에 필요한 실험 컨텍스트와 템플릿을 효율적으로 구성할 수 있다.

**커버하는 요구사항:** Epic FE-3 (데이터 생성 M1 페이지)의 첫 번째 스토리

**컨텍스트:**
- FE-1.1에서 Next.js 프로젝트 초기화, `web/app/data-generation/page.tsx` 빈 껍데기 생성 완료
- FE-1.2에서 Experiments API 3개(`listExperiments`, `createExperiment`, `deleteExperiment`) + M1 API 11개(템플릿 CRUD 5개 포함) 구현 완료
- FE-1.3에서 공통 컴포넌트 7개(StatusBadge, ProgressBar, ErrorAlert, LoadingSpinner, ConfirmDialog, DataTable, EmptyState) + 훅 4개(usePipelinePoller, useTaskPoller, useOptimizationPoller, useToast) 구현 완료
- FE-2.1에서 대시보드 구현 완료 — Zustand 스토어 패턴, TanStack Query useMutation 패턴, mountedRef guard 패턴 확립
- 기존 빈 data-generation 페이지(`web/app/data-generation/page.tsx`)를 수정하여 실제 기능을 채움
- 백엔드(FastAPI)는 수정하지 않음 — 기존 REST API 그대로 호출

---

## Acceptance Criteria (BDD)

### AC-1: ExperimentSelector — 실험 생성

**Given** M1 데이터 생성 페이지에 접속했을 때
**When** ExperimentSelector 컴포넌트를 렌더링하면
**Then** 실험 이름 입력 필드와 "생성" 버튼이 표시된다
**And** 이름을 입력하지 않으면 생성 버튼이 비활성화된다
**And** 이름 입력 후 생성 버튼 클릭 시 `createExperiment(name)` API를 호출한다
**And** API 호출 중에는 생성 버튼에 로딩 스피너가 표시되고 비활성화된다
**And** 성공 시 실험 목록이 자동 갱신되고 새 실험이 자동 선택된다
**And** 성공 시 성공 토스트("실험이 생성되었습니다")가 표시된다
**And** 실패 시 에러 토스트가 표시된다

### AC-2: ExperimentSelector — 실험 선택

**Given** M1 데이터 생성 페이지에 접속했을 때
**When** ExperimentSelector 컴포넌트를 렌더링하면
**Then** `listExperiments()` API로 실험 목록을 로드하여 드롭다운에 표시한다
**And** 각 옵션은 "실험명 (ID 앞 8자)" 형태로 표시된다
**And** 드롭다운에서 실험을 선택하면 `m1Store.setSelectedExperimentId(id)`로 Zustand 스토어에 저장된다
**And** 로딩 중에는 드롭다운이 비활성화되고 LoadingSpinner가 표시된다
**And** 실험이 없으면 EmptyState("아직 실험이 없습니다. 새 실험을 생성하세요")가 표시된다
**And** 로딩 실패 시 ErrorAlert가 표시되고 "재시도" 버튼이 동작한다

### AC-3: TemplateManager — 템플릿 목록

**Given** 실험이 선택된 상태일 때
**When** TemplateManager 컴포넌트를 렌더링하면
**Then** `listTemplates()` API로 템플릿 목록을 DataTable로 표시한다
**And** 테이블 컬럼: 이름, Agent 유형, 기본 여부, 설명, 생성일
**And** 로딩 중에는 DataTable의 loading 상태(Skeleton 행)가 표시된다
**And** 템플릿이 없으면 EmptyState("템플릿이 없습니다. 새 템플릿을 추가하세요")가 표시된다

### AC-4: TemplateManager — 템플릿 생성

**Given** 템플릿 목록 상단에 "템플릿 추가" 버튼이 있을 때
**When** "템플릿 추가" 버튼을 클릭하면
**Then** 템플릿 생성 폼이 Dialog로 표시된다
**And** 폼 필드: 이름(필수), Agent 유형(선택), 설명(선택)
**And** 이름이 비어있으면 저장 버튼이 비활성화된다
**And** 저장 클릭 시 `createTemplate(data)` API를 호출한다
**And** 성공 시 Dialog가 닫히고 템플릿 목록이 갱신되고 성공 토스트가 표시된다
**And** 실패 시 에러 토스트가 표시된다

### AC-5: TemplateManager — 템플릿 수정

**Given** 템플릿 목록에서 특정 행의 "수정" 버튼을 클릭했을 때
**When** 수정 Dialog가 표시되면
**Then** 기존 템플릿 데이터(이름, Agent 유형, 설명)가 폼에 채워진다
**And** 수정 후 저장 클릭 시 `updateTemplate(id, data)` API를 호출한다
**And** 성공 시 Dialog가 닫히고 템플릿 목록이 갱신되고 성공 토스트가 표시된다
**And** 실패 시 에러 토스트가 표시된다

### AC-6: TemplateManager — 템플릿 삭제

**Given** 템플릿 목록에서 특정 행의 "삭제" 버튼을 클릭했을 때
**When** ConfirmDialog가 표시되면
**Then** "이 템플릿을 삭제하시겠습니까?" 확인 메시지가 표시된다
**And** 확인 클릭 시 `deleteTemplate(id)` API를 호출한다
**And** 성공 시 템플릿 목록이 갱신되고 성공 토스트("템플릿이 삭제되었습니다")가 표시된다
**And** 실패 시 에러 토스트가 표시된다
**And** 삭제 중에는 ConfirmDialog의 확인 버튼에 로딩 상태가 표시된다

### AC-7: m1Store — M1 상태 관리

**Given** M1 페이지의 상태를 관리해야 할 때
**When** m1Store를 사용하면
**Then** `selectedExperimentId` (현재 선택된 실험 ID)를 저장/조회할 수 있다
**And** `setSelectedExperimentId(id)` 메서드로 실험 ID를 설정할 수 있다
**And** `clearSelectedExperimentId()` 메서드로 실험 ID를 null로 초기화할 수 있다
**And** 선택된 실험 ID는 페이지 내 다른 컴포넌트(TemplateManager, 이후 FE-3.2의 GenerationForm 등)에서 공유된다

### AC-8: 페이지 레이아웃

**Given** M1 데이터 생성 페이지에 접속했을 때
**When** 페이지를 렌더링하면
**Then** PageHeader("데이터 생성 (M1)", "합성 테스트 데이터를 생성하고 관리합니다.")가 최상단에 표시된다
**And** ExperimentSelector가 상단에 배치된다
**And** 실험이 선택되면 TemplateManager가 아래에 표시된다
**And** 실험이 선택되지 않으면 TemplateManager 영역에 안내 메시지가 표시된다

---

## Tasks (구현 순서)

### Task 1: m1Store 생성 (AC: #7)
- [x] `web/lib/store/m1Store.ts` 생성
- Zustand 스토어:
  ```typescript
  interface M1Store {
    selectedExperimentId: string | null;
    setSelectedExperimentId: (id: string) => void;
    clearSelectedExperimentId: () => void;
  }
  ```
- FE-2.1의 dashboardStore 패턴을 따름 (`"use client"` + `create`)

### Task 2: ExperimentSelector 컴포넌트 (AC: #1, #2)
- [x] `web/components/m1/ExperimentSelector.tsx` 생성 (`"use client"`)
- **실험 목록 로드**: TanStack Query `useQuery`로 `listExperiments()` 호출, queryKey: `["experiments"]`
- **드롭다운**: HTML `<select>` 또는 shadcn/ui `Select` — FE-2.1에서 HTML select 사용 패턴 확립됨
- **실험 생성**: `useMutation`으로 `createExperiment` 호출
  - 성공 시: `queryClient.invalidateQueries({ queryKey: ["experiments"] })` + 새 실험 자동 선택
  - 실패 시: `toast.error()`
- **선택 시**: `m1Store.setSelectedExperimentId(id)`
- **mountedRef guard 적용 필수**: `useMutation`의 `onSuccess`/`onError` 콜백에서 Zustand 스토어 업데이트 및 토스트 호출 전 `mountedRef.current` 체크 — FE-2.1 PipelineTriggerCard 패턴 참조
- UI: shadcn/ui `Card` (CardHeader, CardContent)로 래핑, `Input` + `Button` 조합

### Task 3: TemplateManager 컴포넌트 (AC: #3, #4, #5, #6)
- [x] `web/components/m1/TemplateManager.tsx` 생성 (`"use client"`)
- **목록**: `useQuery`로 `listTemplates()` 호출, queryKey: `["templates"]`
  - 템플릿은 **전역 리소스** (실험과 무관) — `listTemplates(agentType?)` API는 실험 ID 파라미터 없음
  - DataTable 사용: columns = [이름, Agent 유형, 기본 여부, 설명, 생성일, 액션(수정/삭제)]
- **mountedRef guard 적용 필수**: 모든 `useMutation`의 `onSuccess`/`onError` 콜백에서 `mountedRef.current` 체크 — FE-2.1 PipelineTriggerCard 패턴 참조
- **생성/수정 Dialog**: 하나의 Dialog 컴포넌트로 생성/수정 모드 분기
  - `isOpen`, `editingTemplate` 상태로 제어
  - 폼 필드: 이름(Input, 필수), Agent 유형(Input), 설명(Input 또는 Textarea)
  - 저장: `useMutation`으로 `createTemplate` 또는 `updateTemplate` 호출
  - 성공 시: Dialog 닫기 + `invalidateQueries(["templates"])` + 토스트
- **삭제**: ConfirmDialog 사용 (공통 컴포넌트)
  - `deletingTemplateId` 상태로 제어
  - `useMutation`으로 `deleteTemplate` 호출
  - ConfirmDialog의 `loading` prop에 mutation.isPending 전달

### Task 4: 페이지 조합 (AC: #8)
- [x] `web/app/data-generation/page.tsx` 수정 (기존 빈 껍데기 대체)
- `"use client"` 명시
- 레이아웃:
  ```
  PageHeader("데이터 생성 (M1)", "합성 테스트 데이터를 생성하고 관리합니다.")
  ┌────────────────────────────────────────────┐
  │ ExperimentSelector (전체 너비)               │
  └────────────────────────────────────────────┘
  ┌────────────────────────────────────────────┐
  │ TemplateManager (전체 너비)                  │
  │ (실험 미선택 시: 안내 메시지 표시)              │
  └────────────────────────────────────────────┘
  ```
- `m1Store`에서 `selectedExperimentId`를 읽어 TemplateManager 표시 여부 결정

---

## Dev Notes

### CR 반영 사항 (코드 리뷰 Critical/Enhancement 반영)

1. **"기본 여부" 컬럼**: PLAN에 "이름, Agent 유형, 기본 여부"로 명시됨. 현재 `Template` 타입에 `is_default` 필드가 없으므로, DataTable에서는 임시로 `"-"` 또는 빈 값을 표시한다. 백엔드에서 해당 필드가 추가되면 연동. 타입 확장이 필요하면 `web/lib/types/m1.ts`의 `Template` 인터페이스에 `is_default?: boolean` 을 추가할 것.
2. **실험 삭제 기능**: 이 Story(FE-3.1)의 범위가 아님. 실험 삭제는 **FE-6.1 (실험/TestSuite 관리 페이지)** 에서 구현한다. `deleteExperiment(id)` API는 이미 존재하나 이 Story에서는 사용하지 않는다.
3. **템플릿-실험 관계**: 템플릿은 **전역 리소스**이다. `listTemplates(agentType?)` API는 실험 ID 파라미터를 받지 않으므로, 실험 선택과 무관하게 전체 템플릿을 표시한다. queryKey는 `["templates"]` (agentType 필터 사용 시 `["templates", { agentType }]`).
4. **실험 전환 시 TemplateManager 동작**: 템플릿이 전역이므로 실험 전환 시 TemplateManager는 다시 로드하지 않는다. 다만 AC-8에 따라 실험이 선택되지 않으면 TemplateManager 영역이 숨겨지므로, 실험 선택 해제 → 재선택 시 캐시된 데이터가 표시된다 (TanStack Query staleTime 기본 동작).
5. **`formatters.ts` 미존재**: `web/lib/utils/formatters.ts`는 아직 생성되지 않았다. 이 Story에서 `formatters.ts`를 새로 생성하여 `formatDate()` 유틸 함수를 작성한다. 이후 Story에서도 재사용.
6. **테스트 관련**: 이 Story는 프론트엔드(Next.js) 컴포넌트이므로 백엔드 pytest 대상이 아니다. 품질 검증은 `cd web && npm run lint`, `cd web && npx tsc --noEmit`, `cd web && npm run build`로 수행한다.

### 사용 가능한 기존 코드 (절대 재구현 금지)

**API 함수 (`@/lib/api/`):**
- `experiments.ts`: `listExperiments()`, `createExperiment(name)`, `deleteExperiment(id)`
- `m1.ts`: `listTemplates(agentType?)`, `getTemplate(id)`, `createTemplate(data)`, `updateTemplate(id, data)`, `deleteTemplate(id)`

**타입 (`@/lib/types/`):**
- `experiments.ts`: `Experiment { id: UUID, name: string, created_at: Timestamp, updated_at: Timestamp }`, `ExperimentListResponse`, `CreateExperimentRequest`
- `m1.ts`: `Template { id: UUID, name: string, agent_type: string, description?: string, content: Record<string, unknown>, created_at: Timestamp, updated_at: Timestamp }`, `CreateTemplateRequest { name, agent_type?, description?, content? }`, `UpdateTemplateRequest { name?, agent_type?, description?, content? }`

**공통 컴포넌트 (`@/components/common/`):**
- `DataTable` — columns 정의, data, loading, emptyMessage, onRowClick props
- `ConfirmDialog` — open, title, description, variant("danger"), loading, onConfirm, onCancel props
- `ErrorAlert` — message, title, onRetry, onDismiss props
- `LoadingSpinner` — size, label props
- `EmptyState` — icon, title, description, action props

**훅 (`@/lib/hooks/`):**
- `useToast()` — success/error/info 메서드

**레이아웃 (`@/components/layout/`):**
- `PageHeader` — title(필수), description(선택), children(우측 액션)

### FE-2.1에서 확립된 패턴 (반드시 따를 것)

1. **Zustand 스토어 패턴**: `"use client"` 선언 + `create<Interface>((set) => ({...}))` — `web/lib/store/dashboardStore.ts` 참조
2. **TanStack Query useMutation 패턴**: `useMutation` + `onSuccess`에서 `queryClient.invalidateQueries` + 토스트
3. **mountedRef guard**: useMutation의 onSuccess가 unmount 후 실행될 수 있으므로, Zustand store 업데이트 전 mountedRef 체크 — PipelineTriggerCard 패턴 참조
4. **HTML select 사용**: shadcn/ui Select 대신 HTML `<select>` 사용 가능 (FE-2.1에서 검증됨)
5. **에러 처리**: API 실패 시 `onError`에서 `toast.error()` 호출
6. **queryClient 접근**: `const queryClient = useQueryClient()` 훅 사용

### 실험 생성 후 자동 선택 구현

```typescript
const createMutation = useMutation({
  mutationFn: (name: string) => createExperiment(name),
  onSuccess: (newExperiment) => {
    queryClient.invalidateQueries({ queryKey: ["experiments"] });
    m1Store.setSelectedExperimentId(newExperiment.id);
    toast.success("실험이 생성되었습니다.");
    setNewExperimentName(""); // 입력 필드 초기화
  },
  onError: () => {
    toast.error("실험 생성에 실패했습니다.");
  },
});
```

### 템플릿 Dialog 생성/수정 모드 분기

하나의 Dialog로 생성/수정을 처리하되, `editingTemplate` 상태로 분기:

```typescript
const [dialogOpen, setDialogOpen] = useState(false);
const [editingTemplate, setEditingTemplate] = useState<Template | null>(null);

// 생성 모드
const openCreateDialog = () => {
  setEditingTemplate(null);
  setDialogOpen(true);
};

// 수정 모드
const openEditDialog = (template: Template) => {
  setEditingTemplate(template);
  setDialogOpen(true);
};

// Dialog 제목
const dialogTitle = editingTemplate ? "템플릿 수정" : "새 템플릿";
```

### DataTable columns 정의 예시

```typescript
const columns: Column<Template>[] = [
  { key: "name", header: "이름", sortable: true },
  { key: "agent_type", header: "Agent 유형", sortable: true },
  {
    key: "is_default",
    header: "기본 여부",
    render: (value) => (value ? "✓" : "-"),
  },
  { key: "description", header: "설명" },
  {
    key: "created_at",
    header: "생성일",
    sortable: true,
    render: (value) => formatDate(value as string),
  },
  {
    key: "actions",
    header: "",
    render: (_, row) => (
      <div className="flex gap-2">
        <Button variant="outline" size="sm" onClick={() => openEditDialog(row)}>수정</Button>
        <Button variant="outline" size="sm" onClick={() => setDeletingTemplateId(row.id)}>삭제</Button>
      </div>
    ),
  },
];
```

### 날짜 포맷팅

`web/lib/utils/formatters.ts` 파일이 아직 존재하지 않는다. 이 Story에서 `formatters.ts`를 새로 생성하여 `formatDate()` 함수를 작성한다.

```typescript
function formatDate(iso: string): string {
  return new Date(iso).toLocaleString("ko-KR", {
    year: "numeric", month: "2-digit", day: "2-digit",
    hour: "2-digit", minute: "2-digit",
  });
}
```

### 프로젝트 구조 준수사항

- 모든 M1 컴포넌트는 `web/components/m1/` 디렉토리에 배치
- `"use client"` 지시문 필수 (상태, 이벤트 핸들러, 훅 사용)
- import는 `@/` alias 사용: `@/components/common/DataTable`, `@/lib/hooks/useToast`
- Tailwind CSS만 사용 (인라인 스타일, CSS 모듈 금지)
- shadcn/ui 컴포넌트 기반 UI (Card, Button, Input, Dialog 등)

### FE-3.2와의 연계

이 스토리에서 생성하는 `m1Store.selectedExperimentId`는 FE-3.2 (데이터 생성 + 결과 테이블)에서 다음 용도로 사용된다:
- GenerationForm: `experiment_id`를 생성 API에 전달
- SeedDataUploader: 파일 업로드 시 실험 컨텍스트
- BenchmarkPanel: 벤치마크 실행 시 실험 ID 참조

따라서 m1Store는 FE-3.2에서 확장될 예정이므로, 스토어 구조를 확장 가능하게 설계해야 한다.

### 설치 필요한 shadcn/ui 컴포넌트 확인

현재 설치된 목록: button, card, sidebar, breadcrumb, separator, tooltip, input, skeleton, sheet, dialog, alert, badge, table, dropdown-menu

- Dialog: **이미 설치됨** (FE-1.3에서 ConfirmDialog용으로 설치)
- Input: **이미 설치됨**
- Button: **이미 설치됨**
- Card: **이미 설치됨**
- 추가 설치 불필요

### References

- [Source: docs/plans/PLAN_nextjs-frontend.md#Epic FE-3] — Story FE-3.1 범위, AC, 파일 목록
- [Source: web/lib/api/experiments.ts] — Experiments API 3개 함수
- [Source: web/lib/api/m1.ts] — M1 API 11개 함수 (템플릿 CRUD 5개)
- [Source: web/lib/types/experiments.ts] — Experiment, ExperimentListResponse
- [Source: web/lib/types/m1.ts] — Template, CreateTemplateRequest, UpdateTemplateRequest
- [Source: web/lib/hooks/useToast.ts] — 토스트 알림 훅
- [Source: web/components/common/] — DataTable, ConfirmDialog, ErrorAlert, LoadingSpinner, EmptyState
- [Source: web/lib/store/dashboardStore.ts] — Zustand 스토어 패턴 참조
- [Source: web/app/data-generation/page.tsx] — 기존 빈 껍데기 (수정 대상)
- [Source: _bmad-output/stories/fe-2.1.md] — FE-2.1 구현 패턴 (mountedRef, useMutation, queryClient)

---

## 예상 파일 목록

| 파일 경로 | 설명 | Task |
|-----------|------|------|
| `web/lib/store/m1Store.ts` | M1 Zustand 스토어 | 1 |
| `web/components/m1/ExperimentSelector.tsx` | 실험 생성/선택 컴포넌트 | 2 |
| `web/components/m1/TemplateManager.tsx` | 템플릿 CRUD 관리 컴포넌트 | 3 |
| `web/lib/utils/formatters.ts` | 날짜 포맷 유틸 (신규 생성) | 3 |
| `web/app/data-generation/page.tsx` | M1 데이터 생성 페이지 (기존 파일 수정) | 4 |

---

## 품질 기준

### 린트 및 타입 검사
- `cd web && npm run lint` — ESLint 에러 0건
- `cd web && npx tsc --noEmit` — TypeScript 컴파일 에러 0건

### 빌드 검증
- `cd web && npm run build` — 빌드 에러 0건

### 동작 검증
- `cd web && npm run dev` — 개발 서버 정상 시작
- M1 데이터 생성 페이지(`/data-generation`) 접근 가능
- 실험 목록 드롭다운 표시 (API 실패 시 에러 표시)
- 실험 생성 버튼 동작 (API 미연결 시에도 에러 토스트 정상 표시)
- 템플릿 목록 테이블 표시
- 템플릿 생성/수정 Dialog 동작
- 템플릿 삭제 ConfirmDialog 동작
- 기존 다른 페이지(대시보드, M2, M3, 실험 관리) 정상 렌더링 (리그레션 없음)

---

## 의존성

- **선행 스토리**: FE-1.1 (프로젝트 초기화) — done, FE-1.2 (API 클라이언트) — done, FE-1.3 (공통 컴포넌트 + 훅) — done
- **후행 스토리**: FE-3.2 (데이터 생성 + 결과 테이블) — m1Store.selectedExperimentId 사용

---

## Dev Agent Record

### Agent Model Used
Claude Opus 4.6 (1M context)

### Debug Log References
- LoadingSpinner에 role="status" 누락 → 공통 컴포넌트 수정
- Zustand 싱글턴 테스트 오염 → vitest.setup.tsx에 m1Store afterEach 초기화 추가
- DataTable<T extends Record<string, unknown>> 타입 호환 → columns render에서 캐스팅

### Completion Notes List
- Task 1: m1Store Zustand 스토어 생성 + Template 타입에 is_default 필드 추가
- Task 2: ExperimentSelector — 실험 목록 로드(useQuery), 생성(useMutation + mountedRef), 드롭다운 선택
- Task 3: TemplateManager — 목록(DataTable), 생성/수정(Dialog), 삭제(ConfirmDialog) + formatters.ts 신규
- Task 4: data-generation/page.tsx 수정 — PageHeader + ExperimentSelector + 조건부 TemplateManager

### File List
- web/lib/store/m1Store.ts (신규)
- web/lib/types/m1.ts (수정 — is_default 추가)
- web/components/m1/ExperimentSelector.tsx (신규)
- web/components/m1/TemplateManager.tsx (신규)
- web/lib/utils/formatters.ts (신규)
- web/app/data-generation/page.tsx (수정)
- web/components/common/LoadingSpinner.tsx (수정 — role="status")
- web/vitest.setup.tsx (수정 — m1Store afterEach 초기화)

## Lifecycle Log
<!-- 리더가 상태 전환마다 추가 -->

### STORY_COMPLETE — 2026-03-17
- 품질 게이트: lint 0 errors, tsc 0 errors, build success, tests 49/49
- 테스트 파일 타입 에러 4건 수정 (fetchMock.calls 타입 캐스팅)
- Story Status: done

### STORY_USER_VERIFY — 2026-03-17
- Result: Approved (사용자 승인 — 브라우저 검증은 FE-3.2 구현 후 일괄 수행 예정)
- 테스트 기반 검증: 49/49 인수 + 40/40 리그레션 + lint/tsc/build 통과

### STORY_CODE_REVIEW — 2026-03-17
- Result: Approved (v1)
- Patch 2건 (Medium: saveMutation closure, Low: formatDate 방어) — 블로킹 아님
- Defer 2건 (Low: 선택 해제 경로, 저장 중 Dialog 닫기)
- AC 8/8 충족, 패턴 일관성 높음, mountedRef 6/6 완비
- Reviewer: bmad-code-review

### STORY_EXT_VERIFY — 2026-03-17
- Result: skipped — no external adapters (프론트엔드 컴포넌트, 외부 어댑터 없음)

### STORY_TEST_REVIEW — 2026-03-17
- TEA Score: 88
- Report: .team/reports/tea/fe-3.1_review.md
- 판정: Approved (조건부, 블로킹 없음)
- 경고: W1-W2 Medium (OR 분기/비결정적 assertion), W3-W7 Low/Info

### STORY_IMPL — 2026-03-17
- Tests: 49/49 passed (인수 47 + 보조 2), FE-2.1 리그레션: 40/40 passed
- lint: 0 errors, tsc: 0 errors, build: success
- 파일: 8개 (신규 5, 수정 3)
- Report: .team/reports/dev/fe-3.1.md
- 주요 결정: LoadingSpinner role="status" 추가, DataTable 타입 캐스팅

### STORY_ATDD — 2026-03-17
- Acceptance tests: 47건 (AC 8개 + 보조 3건)
- 파일: web/__tests__/acceptance/fe-3.1.test.tsx
- 체크리스트: _bmad-output/test-artifacts/atdd-checklist-fe-3.1.md
- 패턴: FE-2.1 테스트 패턴 (importModule, mockFetchByUrl, createQueryWrapper)

### STORY_REVIEW (2차) — 2026-03-17
- Result: Approved
- Minor 4건 (Dev 참고): is_default 타입 확장 선행, mountedRef 코드예시 반영, 실험 선택 해제 UI, vitest 범위 명시
- Reviewer: bmad-review-adversarial-general

### STORY_REVISE — 2026-03-17
- CR 반영 완료: Critical 5건 + Enhancement 4건 수정
- Critical: (1) AC-3 "기본 여부" 컬럼 추가 + Dev Notes 변경근거, (2) 실험 삭제 FE-6.1 범위 명시, (3) Task 2/3에 mountedRef guard 지시 추가, (4) AC-2 Given 통일, (5) 템플릿-실험 관계 전역으로 명확화
- Enhancement: (6) AC-5 실패 Then절 추가, (7) 실험 전환 시 TemplateManager 동작 정의, (8) 테스트 관련 지침 추가, (9) formatters.ts 미존재 확인→확정 지침 제공

### STORY_REVIEW — 2026-03-17
- Result: CR (Critical 5건, Enhancement 6건)
- Critical: PLAN AC 불일치(기본여부 컬럼), 실험삭제 범위 미명시, mountedRef guard 누락, AC-2 Given 부정확, 템플릿-실험 관계 모호
- Reviewer: bmad-review-adversarial-general

### STORY_CREATE — 2026-03-17
- Story 파일 생성 완료 - AC 8개, Task 4개, BDD 형식
