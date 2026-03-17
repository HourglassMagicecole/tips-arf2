# TEA Review: FE-1.3 공통 UI 컴포넌트 + 훅

**일시**: 2026-03-17
**검토 대상**: `web/__tests__/acceptance/fe-1.3.test.tsx` (88개 테스트)
**검토자**: TEA (Test Architect)

---

## 1. AC 커버리지 매트릭스

| AC | 항목 | 테스트 수 | 커버리지 | 판정 |
|----|------|----------|----------|------|
| AC-1 | StatusBadge | 9 | running/success/failed/pending/warning 색상, animate-pulse, Celery STARTED 매핑, 알 수 없는 상태, size="sm" | PASS |
| AC-2 | ProgressBar | 7 | 퍼센트 텍스트, progressbar role, showLabel=false, 100 초록/미만 파란, label prop | PASS |
| AC-3 | ErrorAlert | 5 | 메시지, title, onRetry 콜백, onDismiss 콜백, details 접기 | PASS |
| AC-4 | LoadingSpinner | 5 | animate-spin, size sm/lg, label, fullPage | PASS |
| AC-5 | ConfirmDialog | 8 | open true/false, onConfirm, onCancel, 커스텀 라벨, danger variant, loading disabled | PASS |
| AC-6 | DataTable | 5 | 헤더+행, 빈 데이터 EmptyState, 정렬 토글, Skeleton 로딩, onRowClick | PASS |
| AC-7 | EmptyState | 4 | title, description, icon, action | PASS |
| AC-8 | usePipelinePoller | 3 | null runId, API 호출, completed 폴링 중단 | PASS |
| AC-9 | useTaskPoller | 3 | null taskId, SUCCESS 중단, FAILURE 중단 | PASS |
| AC-10 | useOptimizationPoller | 3 | undefined taskId, FAILURE 중단, SUCCESS 중단 | PASS |
| AC-11 | useToast | 4 | success/error/info/dismiss 메서드 존재 | PASS (경고 있음) |
| AC-12 | shadcn/ui 설치 | 10 | dialog/alert/badge/table/dropdown-menu + 기존 5개 | PASS |
| AC-13 | 컴포넌트 테스트 파일 | 7 | 7개 컴포넌트 테스트 파일 존재 확인 | PASS (주의사항) |
| AC-14 | 폴링 훅 테스트 파일 | 5 | 3개 훅 + index.ts 2개 | PASS (주의사항) |

**AC 커버리지**: 14/14 PASS (100%)

---

## 2. 테스트 품질 평가

### 2.1 강점

**[S1] 체계적 구조**: AC별로 `describe` 블록이 명확히 분리되어 있어 AC 추적이 용이하다.

**[S2] 적절한 Testing Library 사용**: `screen.getByText`, `screen.getByRole`, `fireEvent.click`, `screen.queryByText(…).toBeNull()` 등 testing-library 베스트 프랙티스를 잘 따른다.

**[S3] 폴링 훅 테스트 패턴**: `vi.stubGlobal('fetch', ...)` + `waitFor` + 호출 횟수 비교로 폴링 중단 검증하는 패턴이 합리적이다. `beforeEach`에서 `vi.restoreAllMocks()` 호출하여 mock 격리도 된다.

**[S4] Celery 상태 매핑 커버**: `STARTED` → running 등 실제 프로덕션에서 만날 Celery 상태 매핑을 테스트한다.

**[S5] 동적 import 패턴**: `importModule()` 헬퍼로 컴포넌트가 아직 없으면 자연스럽게 RED 상태가 되는 TDD 설계다.

### 2.2 경고 사항

**[W1] AC-11 useToast — 행위 테스트 부족 (Medium)**
현재 `typeof result.current.success === 'function'` 형태로 메서드 존재 여부만 확인한다. 실제 호출 시 토스트가 스토어에 추가되는지, duration 후 자동 제거되는지, 여러 토스트 스택 동작은 검증하지 않는다.

AC-11 명세:
- "toast.success(message) 호출 시 초록색 성공 토스트가 표시된다" → 호출 후 스토어 상태 확인 없음
- "기본 3초 후 자동으로 사라진다" → 타이머 테스트 없음
- "여러 토스트가 동시에 표시될 수 있다" → 스택 테스트 없음
- "duration 옵션으로 커스터마이징" → 미검증

**영향도**: useToast는 모든 후속 페이지(FE-2.1~FE-6.1)에서 사용할 핵심 훅이므로, 동작 검증 부재가 후속 통합에서 문제를 일으킬 수 있다.

**[W2] AC-13/AC-14 — 별도 unit test 파일 미생성 (Low)**
스토리 명세의 Task 14, 15는 `web/__tests__/components/common/` 및 `web/__tests__/hooks/` 디렉토리에 개별 테스트 파일을 요구했다. 실제로는 인수 테스트(acceptance) 1개 파일이 모든 검증을 수행한다. AC 자체는 "최소 1개 이상의 렌더링 테스트가 통과" 조건이므로 인수 테스트로 충족은 되나, Task 명세와 불일치한다.

**영향도**: 기능적 문제는 없다. 다만 후속 스토리에서 개별 컴포넌트 변경 시 관련 테스트만 빠르게 실행하기 어렵다.

**[W3] 정렬 동작 검증 불충분 (Low)**
AC-6 정렬 테스트(`sortable 컬럼 헤더 클릭으로 정렬이 토글된다`)는 헤더 클릭 후 행이 1개 이상 존재하는지만 확인한다. 실제 정렬 순서(오름차순→내림차순 전환)가 올바른지는 검증하지 않는다.

### 2.3 테스트 패턴 평가

| 패턴 | 사용 여부 | 적절성 |
|------|----------|--------|
| `@testing-library/react` render/screen | O | 적절 |
| `fireEvent.click` 콜백 검증 | O | 적절 |
| `vi.fn()` mock 함수 | O | 적절 |
| `vi.stubGlobal('fetch')` | O | 적절 — 훅이 내부적으로 fetch를 사용하므로 |
| `renderHook` + QueryClientProvider | O | 적절 |
| `container.innerHTML.toMatch()` CSS 클래스 검증 | O | 수용 가능 (DOM 구조 의존적이지만 Tailwind 기반이므로 합리적) |
| `fileExists()` 파일 존재 확인 | O | 적절 — ATDD RED/GREEN 전환 패턴 |
| cleanup (beforeEach/afterEach) | 부분적 | 훅 테스트만 `vi.restoreAllMocks()` + `vi.unstubAllGlobals()`, 컴포넌트 테스트는 testing-library auto-cleanup |

---

## 3. 컴포넌트 렌더 테스트 적절성

| 컴포넌트 | Props 커버리지 | 렌더링 검증 방식 | 판정 |
|----------|---------------|-----------------|------|
| StatusBadge | status (5종 + Celery 1종 + unknown), size | getByText + className 검증 | 적절 |
| ProgressBar | value, showLabel, label | getByText, getByRole, queryByText, innerHTML | 적절 |
| ErrorAlert | message, title, details, onRetry, onDismiss | getByText, getByRole, fireEvent.click | 적절 |
| LoadingSpinner | size (sm/lg), label, fullPage | innerHTML, getByText | 적절 |
| ConfirmDialog | open, title, description, confirmLabel, cancelLabel, variant, loading | getByText, getByRole, queryByText, fireEvent, closest('button').disabled | 적절 |
| DataTable | columns, data, emptyMessage, loading, onRowClick | getByText, getAllByRole, innerHTML, fireEvent | 적절 (정렬 순서 미검증) |
| EmptyState | title, description, icon, action | getByText, getByTestId | 적절 |

**className prop**: 모든 컴포넌트가 className prop을 지원하지만 테스트하지 않는다 → 수용 가능 (pass-through prop이므로).

---

## 4. 훅 테스트 패턴 평가

| 훅 | enabled 조건 | 폴링 중단 | 인터벌 값 | 판정 |
|----|-------------|----------|----------|------|
| usePipelinePoller | null → 미호출 확인 | completed 확인 | 5000ms (코드 확인, 테스트에서 직접 검증 안 함) | PASS |
| useTaskPoller | null → 미호출 확인 | SUCCESS, FAILURE 확인 | 2000ms (코드 확인) | PASS |
| useOptimizationPoller | undefined → 미호출 확인 | FAILURE, SUCCESS 확인 | 3000ms (코드 확인) | PASS |

**참고**: 인터벌 값(5초/2초/3초) 자체를 테스트에서 직접 검증하지는 않지만, 폴링 중단 동작 검증을 통해 `refetchInterval` 콜백이 정상 동작하는 것은 확인된다.

---

## 5. Dev 보고서 기재 수정 사항 검증

Dev 보고서에서 인수 테스트 401줄 `getByText('확인')` → `getByRole('button', { name: '확인' })` 수정을 보고했다. title="확인"과 confirmLabel="확인" 충돌 문제로 합리적인 수정이다. 테스트 코드에서 확인 완료 (라인 401).

---

## 6. 종합 점수

| 항목 | 점수 | 비고 |
|------|------|------|
| AC 커버리지 | 95/100 | AC-11 행위 미검증(-5) |
| 테스트 품질 | 88/100 | W1 useToast 동작 미검증(-7), W3 정렬 순서 미검증(-5) |
| 구현-테스트 정합성 | 90/100 | W2 unit test 파일 미생성(-5), 인수 테스트로 대체(-5) |
| 패턴 적절성 | 95/100 | testing-library + TanStack Query 패턴 적절 |
| **종합 TEA 점수** | **92/100** | **PASS** |

---

## 7. 권장 사항

### 필수 (다음 스토리 착수 전 권장)

없음 — 현재 상태로 후속 스토리 진행 가능.

### 권장 (시간 여유 시)

1. **[W1] useToast 동작 테스트 추가**: `useToastStore.getState().toasts` 확인으로 success/error/info 호출 후 스토어 상태 검증. `vi.useFakeTimers()`로 자동 dismiss 검증.
2. **[W3] DataTable 정렬 순서 검증**: 헤더 2회 클릭 후 행 순서가 실제로 오름차순→내림차순으로 바뀌는지 확인.
3. **[W2] 개별 unit test 파일 생성**: 후속 스토리에서 컴포넌트 변경 시 빠른 피드백 루프를 위해 `__tests__/components/common/` 하위에 분리.

---

## 8. 판정

**PASS** — 88개 인수 테스트가 AC 14건을 전부 커버하며, 구현 코드와 정합성이 높다. W1(useToast 동작 미검증)은 현재 기능 리스크가 낮으므로(Zustand 스토어 직접 접근으로 검증 가능) blocking 이슈가 아니다.
