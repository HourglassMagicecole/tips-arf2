# TEA Test Quality Review: FE-6.1

**Story**: FE-6.1 실험/TestSuite/M2 평가 관리
**Reviewer**: TEA (Master Test Architect)
**Date**: 2026-03-20
**Scope**: single (fe-6.1.test.tsx + test_m2_delete_evaluation_run.py)

---

## Overall Score: 92 / 100 (Grade: A)

| Dimension        | Weight | Score | Grade |
|------------------|--------|-------|-------|
| Determinism      | 30%    | 95    | A     |
| Isolation        | 30%    | 95    | A     |
| Maintainability  | 25%    | 85    | B     |
| Performance      | 15%    | 93    | A     |

**Weighted Total**: (95 * 0.30) + (95 * 0.30) + (85 * 0.25) + (93 * 0.15) = 28.5 + 28.5 + 21.25 + 13.95 = **92.2 -> 92**

---

## Dimension Details

### 1. Determinism (95/100)

**Violations: 1 LOW**

| Severity | File | Line | Category | Description |
|----------|------|------|----------|-------------|
| LOW | fe-6.1.test.tsx | 119-131 | time-format-dependency | `apiSuccessResponse`/`apiErrorResponse` 헬퍼가 `Promise.resolve`로 즉시 응답을 반환하여 결정적이다. 하지만 `new Date(dateStr)` 기반 날짜 포맷팅 검증 시 UTC 기준으로 고정한 점은 좋으나, 테스트 환경의 TZ 설정이 다를 경우 `2026-03-10 09:30` 매칭이 실패할 수 있는 잠재 리스크 존재. |

**긍정적 요소:**
- Hard wait(`waitForTimeout`) 없음 -- 모든 비동기 대기가 `waitFor(() => {...})`로 조건 기반
- `Math.random()` 없음 -- 모든 테스트 데이터가 정적 상수(`MOCK_EXPERIMENTS` 등)
- `Date.now()` / `new Date()` 직접 사용 없음 -- mock 데이터에 고정 ISO 문자열 사용
- 외부 API 호출 완전 mock -- `vi.stubGlobal("fetch", fetchMock)` 패턴
- 조건문(if/else) 기반 흐름 제어 없음 -- 모든 테스트가 단일 실행 경로
- 백엔드 테스트도 `SQLite in-memory`로 외부 의존성 완전 격리

**점수 근거**: LOW 1건(-2), 나머지 전부 통과 = 100 - 2 = 98, 날짜 포맷 잠재 리스크 고려하여 95.

---

### 2. Isolation (95/100)

**Violations: 1 LOW**

| Severity | File | Line | Category | Description |
|----------|------|------|----------|-------------|
| LOW | fe-6.1.test.tsx | 258-266 | cleanup-redundancy | `beforeEach`에서 `vi.restoreAllMocks()`, `vi.useRealTimers()`, `vi.unstubAllGlobals()` 호출하고, `afterEach`에서도 `vi.useRealTimers()` 중복 호출. 해로운 것은 아니지만 불필요한 중복. |

**긍정적 요소:**
- 각 테스트가 `createQueryWrapper()`로 독립 QueryClient 인스턴스 생성 -- 캐시 격리 양호
- `beforeEach`에서 모든 mock/stub/timer를 복원 -- 테스트 간 상태 오염 방지
- `vi.stubGlobal("fetch", fetchMock)`이 각 테스트에서 독립적으로 설정됨
- `createExperimentsFetchMock` 팩토리가 테스트별 독립 mock 인스턴스 생성
- 전역 변수 변경(mutation) 없음
- 테스트 순서 의존성 없음 -- 각 AC별 describe 블록이 독립적
- 백엔드 테스트: 각 fixture가 in-memory DB를 새로 생성하여 완전 격리

**점수 근거**: LOW 1건(-2), cleanup 패턴이 견고함 = 100 - 2 - 3(중복 cleanup 관례) = 95.

---

### 3. Maintainability (85/100)

**Violations: 2 MEDIUM, 2 LOW**

| Severity | File | Line | Category | Description |
|----------|------|------|----------|-------------|
| MEDIUM | fe-6.1.test.tsx | 전체 | file-too-long | 1469줄 -- 단일 파일에 43개 테스트. 300줄 기준의 약 5배. AC별로 파일을 분리하면 유지보수성이 크게 향상됨. |
| MEDIUM | fe-6.1.test.tsx | 670-727, 709-716, 840-843 등 | duplicate-panel-lookup | TestSuite/평가 패널 내 삭제 버튼을 찾는 패턴(`closest("table") || closest("[class*='panel']") || closest("section")`)이 AC-4, AC-6, AC-8에서 약 8회 반복. 헬퍼 함수로 추출 가능. |
| LOW | fe-6.1.test.tsx | 21-34 | local-type-redefinition | `ApiResponse<T>` 타입이 테스트 파일 내에서 로컬 정의됨. 프로젝트의 실제 API 응답 타입과의 일관성이 보장되지 않음. 다른 테스트 파일에서도 같은 패턴이면 공유 테스트 유틸로 추출 권장. |
| LOW | fe-6.1.test.tsx | 21-30, 각 컴포넌트 | formatDate-duplication | `formatDate` 함수가 ExperimentList, TestSuiteList, EvaluationRunList 3개 컴포넌트에 동일하게 중복 정의됨. 공유 유틸로 추출 권장 (구현 코드 이슈이나 테스트 리뷰 시 발견). |

**긍정적 요소:**
- AC별 `describe` 블록으로 명확한 그루핑 -- 8개 AC가 8개 describe로 매핑
- 테스트 이름이 한국어로 명확한 의도 표현 (`"페이지 로드 시 GET /api/v1/experiments API를 호출한다"`)
- `createExperimentsFetchMock` 팩토리가 옵션 패턴으로 mock 데이터 커스터마이징 지원
- `renderPage`, `getFetchCalls`, `navigateToEvaluationList` 등 적절한 헬퍼 함수 추출
- 매직 넘버/문자열이 상수(`MOCK_EXPERIMENTS` 등)로 상단에 정의됨
- 백엔드 테스트: 161줄로 적정 크기, 3개 테스트 케이스가 명확한 시나리오 커버

**점수 근거**: MEDIUM 2건(-10), LOW 2건(-4), 좋은 구조화(+상쇄 일부) = 100 - 10 - 4 - 1 = 85.

---

### 4. Performance (93/100)

**Violations: 1 LOW**

| Severity | File | Line | Category | Description |
|----------|------|------|----------|-------------|
| LOW | fe-6.1.test.tsx | 304-329 | pending-promise-pattern | 로딩 테스트에서 `new Promise(() => {})` (영원히 pending)을 사용. 이것은 의도적이며 로딩 상태 검증에 적합하지만, 테스트 환경에서 리소스 정리가 안 될 수 있음. timeout 설정으로 보호됨(Vitest 기본 timeout). |

**긍정적 요소:**
- Hard wait 전무 -- 모든 대기가 `waitFor`/`findByRole` 조건 기반
- API mock이 즉시 응답(`Promise.resolve`) -- 네트워크 지연 없음
- `QueryClient`의 `retry: false` 설정 -- 실패 시 재시도 없어 테스트 빠름
- `act(async () => {...})` 패턴으로 React 상태 업데이트 올바르게 처리
- 백엔드 테스트: SQLite in-memory로 DB 오버헤드 최소화
- 각 테스트가 독립적이므로 병렬 실행 가능

**점수 근거**: LOW 1건(-2), 전반적으로 빠른 실행 구조, 병렬화 가능 = 100 - 2 - 5(1469줄 파싱 오버헤드) = 93.

---

## Violations Summary

| Severity | Count |
|----------|-------|
| HIGH     | 0     |
| MEDIUM   | 2     |
| LOW      | 5     |
| **TOTAL** | **7** |

---

## AC Coverage Mapping

| AC | Describe Block | Test Count | Status |
|----|---------------|------------|--------|
| AC-1 | 실험 목록 테이블 | 5 | Covered |
| AC-2 | 실험 삭제 -- 확인 다이얼로그 | 6 | Covered |
| AC-3 | TestSuite 목록 표시 | 5 | Covered |
| AC-4 | TestSuite 삭제 | 5 | Covered |
| AC-5 | M2 평가 실행 목록 표시 | 7 | Covered |
| AC-6 | M2 평가 개별 삭제 | 5 | Covered |
| AC-7 | 3단 드릴다운 레이아웃 | 4 | Covered |
| AC-8 | 백엔드 삭제 API Mock 검증 | 6 | Covered |
| **Total** | **8 ACs** | **43 FE + 3 BE = 46** | **All Covered** |

---

## Top Recommendations (Priority Order)

1. **(MEDIUM) 파일 분리 권장**: `fe-6.1.test.tsx` 1469줄을 AC별로 분리하면 유지보수성이 크게 향상된다. 예: `fe-6.1-ac1-experiment-list.test.tsx`, `fe-6.1-ac2-experiment-delete.test.tsx` 등. 그러나 이것은 인수 테스트 파일의 관례적 구조이므로 즉시 필수는 아니다.

2. **(MEDIUM) 패널 삭제 버튼 탐색 헬퍼 추출**: `closest("table") || closest("[class*='panel']") || closest("section")` 패턴이 8회 반복된다. 아래와 같은 헬퍼로 추출 가능:
   ```typescript
   function findDeleteButtonsInPanel(panelLabel: RegExp): HTMLElement[] {
     const panel = screen.getByText(panelLabel).closest("section") || ...;
     return panel ? within(panel).getAllByRole("button", { name: /삭제/i }) : [];
   }
   ```

3. **(LOW) formatDate 공유 유틸 추출**: 3개 컴포넌트에 동일한 `formatDate` 함수가 중복 정의됨. `web/lib/utils/formatDate.ts`로 추출 권장.

4. **(LOW) 테스트 타입 공유화**: `ApiResponse<T>` 타입이 테스트 파일 내에서 로컬 정의됨. 여러 인수 테스트에서 동일한 패턴이면 `web/__tests__/helpers/types.ts`로 추출 권장.

5. **(LOW) TZ 환경변수 고정**: 날짜 포맷 테스트의 TZ 의존성 리스크를 제거하려면 vitest.setup에서 `process.env.TZ = 'UTC'`를 설정하면 된다.

---

## Backend Test (test_m2_delete_evaluation_run.py) Review

**Score: 95/100** -- 별도 채점이지만 전체 점수에 포함됨.

**긍정적 요소:**
- SQLite in-memory DB로 외부 의존성 없이 실제 DB 동작 검증
- 3개 시나리오(정상 삭제, 404, 멱등성)가 핵심 케이스를 커버
- JSONB -> JSON 변환 로직으로 PostgreSQL 스키마를 SQLite에서 재현
- `create_app(settings=test_settings)` + dependency override 패턴이 표준적
- Mock 사용 없이 실제 DB 동작 검증 (프로젝트 규칙 AI-P2 준수)

**개선 가능 사항:**
- (LOW) `seed_data` fixture에서 생성한 데이터의 정리(cleanup)가 명시적이지 않음. in-memory DB이므로 실질적 문제는 없으나, 패턴 일관성 측면에서 `yield` + cleanup이면 더 좋음.

---

## Implementation Quality Notes (Test Review 중 발견)

테스트 코드가 아닌 구현 코드에서 발견된 참고 사항:

1. **formatDate 3중 중복**: ExperimentList.tsx, TestSuiteList.tsx, EvaluationRunList.tsx에 동일 함수. 리팩토링 대상.
2. **EvaluationRunList의 sr-only 패턴**: `run.id`와 `completed` 상태를 `sr-only` span으로 출력하는 것은 테스트 접근성을 위한 워크어라운드로 보임. 근본적으로는 `data-testid`가 더 적합할 수 있음.
3. **agent_endpoint URL 파싱**: `new URL().host`로 호스트만 추출하는 것은 좋은 UX이나, try-catch 내에서 호출하는 것은 에러 핸들링이 적절함.

---

## Conclusion

FE-6.1의 테스트 스위트는 **92점 (Grade A)**으로 TEA 기준 90점 이상을 충족한다.

**강점:**
- 8개 AC 전체를 43개 FE 테스트 + 3개 BE 테스트로 빠짐없이 커버
- 결정적이고 격리된 테스트 설계 -- hard wait 없음, 독립 QueryClient, mock 격리
- `createExperimentsFetchMock` 팩토리 패턴이 재사용성과 커스터마이징을 잘 지원
- cascade 삭제 시 하위 패널 초기화 검증까지 포함한 상태 관리 테스트

**개선 영역:**
- 파일 크기(1469줄)가 유지보수 리스크. 다만 인수 테스트 관례상 허용 범위.
- 패널 탐색 중복 패턴 추출이 가독성 향상에 기여할 것.

**판정: PASS** -- 테스트 품질이 충분하며 커밋 진행 가능.
