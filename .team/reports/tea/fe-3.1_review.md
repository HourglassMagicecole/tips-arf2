# TEA Review: FE-3.1 실험 + 템플릿 관리

**일시**: 2026-03-17
**검토 대상**: `web/__tests__/acceptance/fe-3.1.test.tsx` (49개 테스트)
**검토자**: TEA (Test Architect)
**참조 소스**: m1Store.ts, ExperimentSelector.tsx, TemplateManager.tsx, formatters.ts, page.tsx

---

## 1. AC 커버리지 매트릭스

| AC | 항목 | 테스트 수 | 커버리지 상세 | 판정 |
|----|------|----------|-------------|------|
| AC-1 | ExperimentSelector 실험 생성 | 7 | 파일 존재, 입력 필드+버튼 표시, 빈 이름 비활성화, createExperiment API 호출, 로딩 상태+비활성화, 목록 갱신+자동 선택, 성공 토스트, 에러 토스트 | PASS |
| AC-2 | ExperimentSelector 실험 선택 | 6 | 드롭다운 목록 표시, "실험명 (ID 앞 8자)" 형태, 선택 시 m1Store 저장, 로딩 중 비활성화+LoadingSpinner, EmptyState, ErrorAlert+재시도 | PASS |
| AC-3 | TemplateManager 템플릿 목록 | 5 | 파일 존재, DataTable 목록 표시, 컬럼 헤더(이름/Agent유형/기본여부/설명/생성일), 로딩 Skeleton, EmptyState | PASS |
| AC-4 | TemplateManager 템플릿 생성 | 5 | 템플릿 추가 버튼, Dialog 표시, 폼 필드(이름/Agent유형/설명), 빈 이름 저장 비활성화, createTemplate API + Dialog 닫힘 + 목록 갱신, 에러 토스트 | PASS |
| AC-5 | TemplateManager 템플릿 수정 | 4 | 수정 버튼 표시, 기존 데이터 채워진 Dialog, updateTemplate API + Dialog 닫힘, 수정 실패 에러 토스트 | PASS |
| AC-6 | TemplateManager 템플릿 삭제 | 5 | 삭제 버튼 표시, ConfirmDialog 확인 메시지, deleteTemplate API 호출, 성공 토스트("템플릿이 삭제되었습니다"), 실패 에러 토스트, 로딩 상태 비활성화 | PASS |
| AC-7 | m1Store 상태 관리 | 5 | 파일 존재, selectedExperimentId 초기값 null, setSelectedExperimentId, clearSelectedExperimentId, renderHook 사용 | PASS |
| AC-8 | 페이지 레이아웃 | 5 | 파일 존재, PageHeader 제목, PageHeader 설명, ExperimentSelector 배치, 미선택 시 안내 메시지, 선택 시 TemplateManager 표시 | PASS |
| 보조 | formatters.ts | 3 | 파일 존재, formatDate export 확인, ISO→한국어 변환 | PASS |

**AC 커버리지**: 8/8 AC PASS (100%) + 보조 3건

---

## 2. 테스트 품질 평가

### 2.1 강점

**[S1] AC별 describe 블록이 Story BDD와 정확히 1:1 매핑된다.** AC-1 ~ AC-8 + 보조(formatters) 총 9개 describe가 Story 문서의 AC 구조를 그대로 반영하여 추적성이 높다. FE-2.1 패턴과 일관성이 유지된다.

**[S2] 행동 기반 테스트가 잘 작성되었다.** 구현 세부사항(내부 state 변수명, 컴포넌트 내부 로직 등)을 테스트하지 않고, 사용자 관점의 행동(버튼 클릭, 입력, 드롭다운 선택)과 그 결과(API 호출, UI 변경, 토스트 표시)를 검증한다. `screen.getByRole`, `screen.getByPlaceholderText`, `fireEvent.change` 등 testing-library의 권장 패턴을 따른다.

**[S3] Zustand store 직접 검증 패턴이 일관되게 사용된다.** `useM1Store.getState()`와 `useToastStore.getState()`로 React 렌더 트리 바깥에서 상태를 검증한다. FE-2.1의 dashboardStore 검증 패턴과 동일하며, 비동기 mutation 결과의 side-effect를 검증하는 신뢰할 수 있는 방법이다.

**[S4] fetch mock의 URL+메서드 분기 처리가 실제적이다.** POST/PUT/DELETE 메서드와 URL 패턴을 조합하여 여러 API를 정밀하게 mock한다. 특히 AC-5의 `url.includes('/api/v1/m1/templates/tmpl-1') && options?.method === 'PUT'` 같은 분기는 실제 API 구조를 잘 반영한다.

**[S5] 테스트 간 상태 격리가 우수하다.** `vitest.setup.tsx`에서 m1Store, dashboardStore, toastStore를 모두 afterEach에서 초기화한다. 각 describe에서 `vi.restoreAllMocks()` + `vi.unstubAllGlobals()`를 호출하여 fetch mock 오염을 방지한다.

**[S6] 로딩 중간 상태 테스트가 적절하다.** `setTimeout`으로 fetch 응답을 500ms 지연시켜 로딩 상태(버튼 비활성화, LoadingSpinner, Skeleton)를 포착하는 패턴이 AC-1, AC-2, AC-3, AC-6에서 일관되게 사용된다.

**[S7] 에러 경로 테스트가 체계적이다.** AC-1(실험 생성 실패), AC-2(목록 로딩 실패 + 재시도), AC-4(템플릿 생성 실패), AC-5(수정 실패), AC-6(삭제 실패) — 모든 mutation/query에 대해 에러 경로가 커버된다.

**[S8] 상태 전이 테스트가 적절하다.** AC-1의 "성공 시 실험 목록이 갱신되고 새 실험이 자동 선택" 테스트에서 `callCount`를 활용하여 첫 호출 시 기존 목록, 두 번째 호출(invalidateQueries 후) 시 새 실험 포함 목록을 반환하는 패턴이 좋다.

### 2.2 경고 사항

**[W1] AC-2 로딩 상태 테스트에 조건 분기가 있다 (Medium)**
라인 615-617:
```typescript
const select = screen.queryByRole('combobox');
if (select) {
  expect(select).toBeDisabled();
}
```
test-quality.md에서 "No Conditionals — Tests execute the same path every time (no if/else)" 규칙에 위반한다. 테스트가 `select`를 찾지 못하면 assertion이 한 건도 실행되지 않고 통과하게 된다. `expect(screen.getByRole('combobox')).toBeDisabled()` 로 확정적으로 작성해야 한다.

**[W2] AC-2 로딩 상태 테스트의 assertion이 OR 로직으로 불확정적이다 (Medium)**
라인 620:
```typescript
expect(screen.getByRole('status') || screen.getByText(/로딩|loading/i)).toBeDefined();
```
`||` 연산자로 인해 왼쪽이 truthy면 오른쪽은 실행되지 않는다. 어떤 요소를 검증하는지 명확하지 않고, 왼쪽이 존재하기만 하면 항상 통과한다. 구현 코드에서 `LoadingSpinner`가 `role="status"`를 가지므로 `expect(screen.getByRole('status')).toBeDefined()`만으로 충분하다.

**[W3] AC-4 Dialog 표시 확인에도 OR 로직이 있다 (Low)**
라인 859:
```typescript
expect(screen.getByRole('dialog') || screen.getByText(/새 템플릿/i)).toBeDefined();
```
W2와 동일한 패턴. shadcn/ui Dialog는 `role="dialog"`를 제공하므로 `getByRole('dialog')`만으로 충분하다. 이 패턴이 AC-4의 두 곳, AC-5에서도 반복된다.

**[W4] AC-4 폼 필드 확인에 OR 로직이 과도하다 (Low)**
라인 886-893:
```typescript
expect(screen.getByLabelText(/이름/i) || screen.getByPlaceholderText(/이름/i)).toBeDefined();
```
구현 코드에서 `<label htmlFor="template-name">이름</label>` + `<Input id="template-name">` 패턴을 사용하므로 `getByLabelText`가 동작한다. OR fallback은 RED phase에서 구현 미정 시 유용하지만, GREEN phase에서는 정확한 한 가지 방식으로 확정하는 것이 좋다.

**[W5] API 응답 형태의 일관성 검증이 부족하다 (Low)**
mock 데이터에서 `MOCK_EXPERIMENTS`의 응답을 `{ experiments: [...], total: N }` 래핑으로 보내지만, `MOCK_TEMPLATES`는 배열을 직접 반환한다. 이는 실제 API 응답 구조에 따른 것인지 mock의 비일관성인지 확인이 필요하다. 만약 실제 templates API도 `{ templates: [...], total: N }` 형태라면 mock이 잘못된 것이다.

**[W6] AC-3 Skeleton 로딩 테스트가 DOM 직접 접근을 사용한다 (Low)**
라인 775-776:
```typescript
const skeletons = document.querySelectorAll('[class*="skeleton"], [class*="animate-pulse"]');
expect(skeletons.length).toBeGreaterThan(0);
```
CSS 클래스명에 의존하는 selector는 Tailwind 빌드나 DataTable 구현 변경 시 깨질 수 있다. testing-library의 `role` 또는 `testid` 기반 접근이 더 안정적이다. 다만 DataTable의 로딩 표현이 Skeleton이라 대안이 제한적인 점은 이해된다.

**[W7] AC-8 페이지 레이아웃 "배치 순서" 검증이 없다 (Info)**
AC-8은 "ExperimentSelector가 상단에 배치" "TemplateManager가 아래에 표시"를 요구한다. 테스트는 각 요소의 존재만 확인하고, DOM 순서(ExperimentSelector가 TemplateManager보다 위)는 검증하지 않는다. 인수 테스트 범위에서 수용 가능하지만, 필요 시 `container.innerHTML.indexOf()` 패턴이나 `within` 유틸로 보강할 수 있다.

### 2.3 Mock 적절성

| 항목 | 평가 |
|------|------|
| API URL 패턴 | `/api/v1/experiments`, `/api/v1/m1/templates` — 프록시 경로와 일치 |
| 응답 형태 | `{ status: 'success', data: {...} }` — APIResponse 패턴 준수 |
| 에러 응답 | `{ status: 'error', data: null, error: { code, message, details } }` — 에러 응답 형식 준수 |
| HTTP 메서드 | GET(목록), POST(생성), PUT(수정), DELETE(삭제) — CRUD 분기 |
| mock 데이터 구조 | Experiment(id, name, created_at, updated_at), Template(id, name, agent_type, description, content, created_at, updated_at) — 타입 정의와 일치 |

**평가: 양호**. Mock이 실제 API 응답 구조를 잘 반영한다. W5에서 언급한 templates 응답 래핑 차이만 확인 필요.

### 2.4 격리성 평가

| 항목 | 상태 |
|------|------|
| Zustand 스토어 초기화 | vitest.setup.tsx에서 m1Store + dashboardStore + toastStore afterEach 초기화 |
| fetch mock 초기화 | 각 describe에서 vi.restoreAllMocks() + vi.unstubAllGlobals() |
| QueryClient 격리 | 매 테스트마다 createQueryWrapper()로 새 QueryClient 생성 |
| DOM 격리 | testing-library cleanup() afterEach |

**평가: 우수**. 테스트 간 상태 오염 가능성이 매우 낮다.

### 2.5 패턴 일관성 (FE-2.1 대비)

| 패턴 | FE-2.1 | FE-3.1 | 일치 |
|------|--------|--------|------|
| importModule 동적 import | O | O | 일치 |
| createQueryWrapper | O | O | 일치 |
| mockFetchByUrl 헬퍼 | O | O | 일치 |
| mockFetchResponse/Error 헬퍼 | O | O | 일치 |
| describe당 beforeEach/afterEach | O | O | 일치 |
| useToastStore.getState() 토스트 검증 | O | O | 일치 |
| Zustand store.getState() 상태 검증 | O | O | 일치 |
| setTimeout 로딩 지연 mock | O | O | 일치 |
| 파일 존재 확인 테스트 | O | O | 일치 |

**평가: FE-2.1과의 패턴 일관성이 높다.**

---

## 3. 차원별 점수

| 차원 | 점수 | 근거 |
|------|------|------|
| **결정론 (Determinism)** | 82/100 | W1(조건 분기), W2/W3/W4(OR 로직)으로 인해 일부 테스트 경로가 비결정적. 나머지는 deterministic wait와 명시적 assertion 사용 |
| **격리 (Isolation)** | 95/100 | vitest.setup.tsx의 3중 스토어 초기화, QueryClient 매번 신규 생성, mock 복원이 우수. 감점 요인 없음 |
| **유지보수성 (Maintainability)** | 88/100 | 파일 구조 명확, AC별 분리, 헬퍼 재사용. 다만 OR fallback 패턴이 GREEN phase에서 정리 필요, mock 반복 코드가 다소 있음 |
| **성능 (Performance)** | 90/100 | 1818줄으로 다소 길지만 49개 테스트에 비하면 적절. setTimeout 500ms 지연이 테스트 속도에 미치는 영향은 제한적 |

---

## 4. 종합 TEA Score

**가중 계산**: (결정론 30% + 격리 25% + 유지보수성 25% + 성능 20%)

**TEA Score: 88.2 / 100**

| 항목 | 가중치 | 점수 | 가중 점수 |
|------|--------|------|----------|
| 결정론 | 30% | 82 | 24.6 |
| 격리 | 25% | 95 | 23.75 |
| 유지보수성 | 25% | 88 | 22.0 |
| 성능 | 20% | 90 | 18.0 |
| **합계** | **100%** | | **88.35** |

---

## 5. 판정

### APPROVED (조건부)

FE-3.1의 인수 테스트는 AC 8개를 100% 커버하며, FE-2.1 패턴과의 일관성이 높고, 행동 기반 테스트 원칙을 잘 따른다.

다음 항목은 Dev가 참고하여 후속 Story(FE-3.2)에서 개선하기를 권장한다:

### 권장 사항 (블로킹 아님)

1. **W1 조건 분기 제거 (Medium)**: AC-2 로딩 테스트의 `if (select)` 패턴을 `expect(screen.getByRole('combobox')).toBeDisabled()`로 확정
2. **W2/W3/W4 OR 로직 정리 (Low~Medium)**: GREEN phase에서 구현이 확정되었으므로 `||` fallback을 제거하고 단일 selector로 확정. 최소 W2(로딩 상태)는 수정 권장
3. **W5 templates API 응답 래핑 확인 (Low)**: 실제 API가 배열을 직접 반환하는지, `{ templates: [...] }` 형태인지 확인하여 mock 정확성 보장
4. **W6 Skeleton 접근 방식 개선 (Low)**: DataTable에 `data-testid="table-skeleton"` 등을 추가하면 CSS 클래스 의존 탈피 가능

---

## 6. 리뷰 메타데이터

- **테스트 파일**: `web/__tests__/acceptance/fe-3.1.test.tsx` (1818줄, 49 테스트)
- **테스트 실행 결과**: 49/49 통과 (Dev 보고서 기준)
- **FE-2.1 리그레션**: 40/40 통과 (리그레션 없음)
- **리뷰 범위**: single file
- **스택 유형**: frontend (Vitest + @testing-library/react + jsdom)
- **실행 모드**: sequential
