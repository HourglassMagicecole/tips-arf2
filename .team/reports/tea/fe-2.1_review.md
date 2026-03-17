# TEA Review: FE-2.1 파이프라인 대시보드

**일시**: 2026-03-17
**검토 대상**: `web/__tests__/acceptance/fe-2.1.test.tsx` (40개 테스트)
**검토자**: TEA (Test Architect)

---

## 1. AC 커버리지 매트릭스

| AC | 항목 | 테스트 수 | 커버리지 | 판정 |
|----|------|----------|----------|------|
| AC-1 | PipelineTriggerCard 파이프라인 트리거 | 8 | 파일 존재, 실험 드롭다운, 실행 버튼, 비활성화, API 호출, 로딩 상태, store 저장, 에러 토스트 | PASS |
| AC-2 | PipelineStatusCard 실시간 상태 모니터링 | 8 | 파일 존재, null 안내, StatusBadge, ProgressBar, current_module, ErrorAlert, 완료 토스트, 실패 토스트 | PASS |
| AC-3 | 재실행 기능 | 4 | 재실행 버튼 표시, retryPipeline API 호출, 새 run_id store 업데이트, 에러 토스트 | PASS |
| AC-4 | RecentRunsList 최근 실행 목록 | 6 | 파일 존재, 카드 표시(run ID/상태), EmptyState, LoadingSpinner, 카드 클릭 store 설정, limit=10 확인 | PASS |
| AC-5 | dashboardStore 상태 관리 | 4 | 파일 존재, currentRunId 초기값 null, setCurrentRunId, clearCurrentRunId | PASS |
| AC-6 | UI 반응성 + 에러 처리 | 5 | 페이지 파일 존재, 실험 목록 에러+재시도, 실행 목록 에러, 3개 컴포넌트 통합, PageHeader 제목 | PASS |
| 파일 존재 | 5개 파일 존재 확인 | 5 | it.each로 5개 파일 일괄 확인 | PASS |

**AC 커버리지**: 6/6 AC PASS (100%)

---

## 2. 테스트 품질 평가

### 2.1 강점

**[S1] AC별 describe 분리가 명확하다.** AC-1 ~ AC-6 + 파일 존재 종합으로 7개 describe가 스토리 AC와 1:1 매핑된다. 추적성이 높다.

**[S2] 상태 전이 시나리오 테스트가 우수하다.** AC-2의 완료/실패 토스트 테스트에서 `callCount`를 활용해 첫 호출은 running, 두 번째 호출은 completed/failed를 반환하는 패턴으로 실제 폴링 상태 전이를 재현한다. `prevStatusRef` 동작을 간접 검증하는 좋은 패턴이다.

**[S3] Zustand store 직접 검증 패턴이 적절하다.** `useDashboardStore.getState()`와 `useToastStore.getState()`로 React 렌더 트리 바깥에서 상태를 직접 확인한다. 비동기 mutation 성공 후 side-effect를 검증하는 가장 신뢰할 수 있는 방법이다.

**[S4] fetch mock의 URL 분기 처리가 실제적이다.** 단일 `mockFetchResponse`가 아닌, URL 기반 분기(`url.includes('/api/v1/experiments')`, `/api/v1/pipeline/trigger` 등)로 여러 API를 동시에 mock한다. 실제 컴포넌트가 복수 API를 호출하는 환경을 잘 반영한다.

**[S5] 테스트 간 상태 격리가 잘 되어 있다.** `vitest.setup.tsx`에서 `afterEach`마다 dashboardStore와 toastStore를 클리어하고, 각 describe에서 `vi.restoreAllMocks()` + `vi.unstubAllGlobals()`를 호출한다. Dev 보고서에 기재된 mutation onSuccess 유출 문제를 mountedRef 가드로 해결한 것도 확인된다.

**[S6] 로딩 지연 mock이 적절하다.** AC-1 로딩 상태 테스트와 AC-4 LoadingSpinner 테스트에서 `setTimeout`으로 fetch 응답을 의도적으로 지연시켜 중간 상태(로딩)를 포착한다.

### 2.2 경고 사항

**[W1] AC-2 ProgressBar 값 검증 방식이 취약하다 (Low)**
라인 582에서 `screen.getByText('45%')`로 텍스트 존재만 확인한다. `progressbar` role 요소의 `aria-valuenow` 속성을 확인하면 시맨틱하게 더 정확한 검증이 된다. 현재도 기능적으로는 충분하지만, ProgressBar 컴포넌트가 텍스트 없이 aria 속성만 제공하도록 변경되면 테스트가 깨질 수 있다.

**[W2] AC-4 완료일(completed_at) 포맷팅 검증 누락 (Low)**
스토리 AC-4는 "완료일(completed_at → 포맷팅, 없으면 '-')"을 요구한다. 테스트는 run ID와 상태 배지 존재만 확인하고(`screen.getByText(/run-1/)`), 완료일이 "-"로 표시되는지 또는 포맷된 날짜가 표시되는지는 검증하지 않는다.

**[W3] AC-1 성공 후 queryClient.invalidateQueries 동작 미검증 (Low)**
PipelineTriggerCard 구현에서 triggerPipeline 성공 시 `queryClient.invalidateQueries({ queryKey: ["pipeline-runs"] })`를 호출하여 RecentRunsList를 갱신한다. 이 동작은 테스트에서 검증하지 않는다. 인수 테스트 범위에서는 수용 가능하나 통합 테스트로 보완하면 좋다.

**[W4] AC-2 usePipelinePoller 5초 폴링 간격 직접 미검증 (Low)**
AC-2 명세에 "usePipelinePoller(currentRunId)로 5초 간격 자동 폴링"이 있지만, 테스트는 상태 전이 결과만 확인하고 실제 5초 인터벌은 검증하지 않는다. FE-1.3에서 이미 폴링 훅 자체를 테스트했으므로 여기서는 수용 가능하다.

**[W5] AC-3 재실행 후 prevStatusRef 초기화 미검증 (Low)**
스토리 Dev Notes에 "재실행 성공 시 prevStatusRef를 초기화하여 새 run의 완료/실패 토스트가 다시 동작"이라는 요구가 있다. 구현 코드(PipelineStatusCard.tsx 라인 65)에는 반영되어 있으나, 테스트는 재실행 후 새 run이 다시 completed/failed로 전이될 때 토스트가 뜨는지까지는 검증하지 않는다. 엔드투엔드 시나리오에 가까우므로 수용 가능하다.

### 2.3 테스트 패턴 평가

| 패턴 | 사용 여부 | 적절성 |
|------|----------|--------|
| `@testing-library/react` render/screen/waitFor | O | 적절 |
| `fireEvent.change` (select), `fireEvent.click` (button) | O | 적절 |
| `vi.stubGlobal('fetch')` URL 분기 | O | 적절 — API 함수가 내부적으로 fetch 사용 |
| `importModule()` 동적 import | O | 적절 — TDD RED/GREEN 전환 패턴 |
| `vi.fn().mockImplementation()` 분기 mock | O | 적절 |
| `waitFor({ timeout: 10000 })` 장시간 대기 | O | 수용 가능 — 폴링 refetchInterval 대기 |
| `container.innerHTML.toMatch(/animate-spin/)` | O | 수용 가능 — Tailwind 클래스 기반 |
| Zustand `getState()` 직접 검증 | O | 적절 |
| `createQueryWrapper()` TanStack Query 래퍼 | O | 적절 |
| `beforeEach`/`afterEach` mock 정리 | O | 적절 |

---

## 3. 컴포넌트-테스트 정합성

| 컴포넌트 | 테스트 커버 항목 | 누락 항목 | 판정 |
|----------|----------------|----------|------|
| dashboardStore | currentRunId CRUD 3개 메서드 | 없음 | 충분 |
| PipelineTriggerCard | 실험 목록, 선택, 실행, 로딩, 성공 store, 에러 토스트, mountedRef guard (간접) | invalidateQueries (W3) | 충분 |
| PipelineStatusCard | null 상태, StatusBadge, ProgressBar, current_module, ErrorAlert, 완료/실패 토스트, 재실행 버튼+API+store | prevStatusRef 초기화 (W5) | 충분 |
| RecentRunsList | 목록 표시, EmptyState, LoadingSpinner, 카드 클릭, limit=10 | completed_at 포맷 (W2) | 충분 |
| DashboardPage | 3개 영역 포함, PageHeader 제목 | 반응형 레이아웃 | 충분 |

---

## 4. Mock 전략 평가

**fetch mock 전략**: `vi.stubGlobal('fetch')`로 전역 fetch를 대체하고 URL 패턴으로 분기하는 방식이다. API 클라이언트(`@/lib/api/pipeline.ts` 등)의 내부 구현을 mock하지 않고 네트워크 레벨에서 mock하므로, API 클라이언트의 응답 파싱 로직까지 간접 검증된다. 적절한 선택이다.

**Zustand store**: mock하지 않고 실제 store를 사용한다. `getState()`로 직접 상태를 설정/검증한다. 프로젝트의 "Mock은 외부 서비스에만" 원칙에 부합한다.

**TanStack Query**: `QueryClient`를 테스트마다 새로 생성(`createQueryWrapper()`)하여 캐시 오염을 방지한다. `retry: false`로 불필요한 재시도를 차단한다.

---

## 5. Dev 보고서 검증

| Dev 보고서 기재 | 검증 결과 |
|----------------|----------|
| 40/40 인수 테스트 통과 | 테스트 파일에 40개 `it()` 블록 확인 (AC별 8+8+4+6+4+5 + 파일존재 5) |
| mountedRef guard 추가 | PipelineTriggerCard.tsx 라인 24-31 확인, 테스트에서 간접 검증 (unmount 후 store 오염 방지) |
| prevStatusRef + prevRunIdRef 패턴 | PipelineStatusCard.tsx 라인 31-32, 37-58 확인, AC-2 상태 전이 테스트에서 간접 검증 |
| toastRef 패턴 | PipelineStatusCard.tsx 라인 25-30 확인, React 19 render 중 ref 쓰기 방지 |
| vitest.setup.tsx store 초기화 | 라인 6-22 확인, dashboardStore + toastStore afterEach 클리어 |
| testTimeout 15초 | vitest.config.ts 확인 필요 (Dev 보고서 기재) |

---

## 6. 종합 점수

| 항목 | 점수 | 비고 |
|------|------|------|
| AC 커버리지 | 97/100 | W2 completed_at 포맷 미검증(-3) |
| 테스트 품질 | 92/100 | 상태 전이 패턴 우수, W1 aria 미사용(-3), W3/W5 통합 미검증(-5) |
| 구현-테스트 정합성 | 95/100 | mountedRef/toastRef/prevStatusRef 간접 검증(-5) |
| 패턴 적절성 | 96/100 | fetch mock URL 분기, Zustand 직접 검증, QueryClient 격리 모두 적절 |
| **종합 TEA 점수** | **95/100** | **PASS** |

---

## 7. 권장 사항

### 필수 (blocking)

없음 — 현재 상태로 후속 스토리 진행 가능.

### 권장 (시간 여유 시)

1. **[W2] RecentRunsList completed_at 포맷 검증 추가**: `completed_at: null`인 run의 완료일이 "-"로 표시되는지, 유효한 ISO 문자열이 포맷되는지 확인. 구현 코드(RecentRunsList.tsx 라인 83)에서 이미 처리하고 있으므로 테스트만 추가하면 된다.
2. **[W1] ProgressBar aria-valuenow 검증**: `screen.getByRole('progressbar')`의 `aria-valuenow` 속성 확인 추가. 텍스트 검증보다 시맨틱하게 안정적이다.
3. **[W5] 재실행 후 재완료 시나리오 테스트**: retry 성공 → 새 run이 completed로 전이 → 토스트 재표시. 현재 가장 복잡한 사용자 시나리오이지만 테스트되지 않는다.

---

## 8. 판정

**PASS** — 40개 인수 테스트가 AC 6건을 전부 커버하며, 상태 전이 시나리오(running→completed/failed)와 에러 처리 흐름이 잘 검증되어 있다. Zustand store 직접 검증, fetch mock URL 분기, mountedRef guard 등 Dev가 적용한 패턴이 테스트에서 간접적으로 검증된다. 경고 사항(W1~W5)은 모두 Low 등급으로 blocking 이슈가 아니다.
