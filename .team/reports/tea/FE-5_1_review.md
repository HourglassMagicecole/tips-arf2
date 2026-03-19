# TEA Test Quality Review: FE-5.1

---
stepsCompleted: ['step-01-load-context', 'step-02-discover-tests', 'step-03-quality-evaluation', 'step-04-generate-report', 're-review']
lastStep: 're-review'
lastSaved: '2026-03-19'
reReviewDate: '2026-03-19'
previousScore: 89
currentScore: 94
reviewScope: single
detectedStack: frontend (Next.js + React Testing Library + Vitest)
---

## 1. Review Summary

| 항목 | 값 |
|------|-----|
| Story | FE-5.1: 파이프라인 설정 + 최적화 실행 |
| 테스트 파일 | `web/__tests__/acceptance/fe-5.1.test.tsx` |
| 테스트 수 | 44건 (7개 AC describe + 1개 엣지 케이스 describe) |
| 파일 크기 | 1,480줄 |
| 테스트 프레임워크 | Vitest + React Testing Library |
| 구현 파일 | 5개 신규, 7개 수정 |

---

## 2. TEA Score

| 차원 | 배점 | 점수 | 비고 |
|------|------|------|------|
| AC 커버리지 | 25 | 23 | AC 1~7 전체 커버. AC-3 기준메트릭 미선택 시나리오 약간 약함 |
| 테스트 품질 (Assertion) | 25 | 21 | 대부분 toBeInTheDocument() 사용. 일부 OR 패턴/assertion 약함 |
| Mock 적절성 | 15 | 14 | fetch mock이 현실적이고 체계적. 약간의 개선 여지 |
| 엣지 케이스 | 15 | 13 | 네트워크 에러, config 실패, 빈 데이터 등 포함. 일부 누락 |
| 유지보수성 | 20 | 18 | 잘 구조화됨. 헬퍼 함수 활용 우수. 일부 매직 스트링 |
| **합계** | **100** | **89** | |

---

## 3. AC 커버리지 매핑

| AC | 테스트 건수 | 커버리지 상태 | 세부 |
|----|-----------|-------------|------|
| AC-1 | 7건 | COVERED | 실험/Suite/eval 선택, 경로 자동 채움, 실험 변경 시 초기화, 필터링, 빈 평가 안내 |
| AC-2 | 6건 | COVERED | 노드 아코디언, 체크박스 필수/기본, 체크 해제 시 UI 숨김, 모듈 제외, 파라미터 기본값 |
| AC-3 | 4건 | PARTIALLY COVERED | 6개 메트릭 표시, 기본 4개 선택, 기준 메트릭 섹션 존재. 기준 메트릭 해제→평균 안내 assertion 약함 |
| AC-4 | 4건 | COVERED | 자동 추천, 상태 표시, MetricCard, 후보 테이블 |
| AC-5 | 3건 | COVERED | 3개 경로 입력, 자동 채움, 빈 경로 경고 |
| AC-6 | 8건 | COVERED | 6개 검증 조건, 순차 API 호출, 버튼 비활성화, API 에러 |
| AC-7 | 8건 | COVERED | PENDING/STARTED 폴백, PROGRESS 한글 라벨, ProgressBar, RAGAS 세부, LineChart, SUCCESS/FAILURE, 네트워크 에러 |
| 엣지 | 4건 | GOOD | config 실패 시 start 미호출, 10개 step 라벨, hybrid 캡션, 빈 Suite |

---

## 4. 차원별 상세 평가

### 4.1 결정론성 (Determinism)

**점수: 높음**

**긍정적 발견:**
- 하드 웨이트(`waitForTimeout`) 사용 없음 -- 모든 대기는 `waitFor()` 패턴 사용
- 조건 분기(if/else)로 테스트 흐름 제어하지 않음
- try/catch로 흐름 제어하지 않음
- 폴링 시퀀스가 배열로 결정론적 순서 보장 (`pollingSequence` 패턴)
- `vi.useRealTimers()`로 beforeEach에서 타이머 초기화

**경고 (W-DET-1):**
- 네트워크 에러 내성 테스트 (`waitFor({ timeout: 10000 })`): 10초 타임아웃은 CI 환경에서 불안정할 수 있음. `POLL_INTERVAL_MS = 200`이므로 적절하지만, 타임아웃 값이 하드코딩됨.

### 4.2 격리성 (Isolation)

**점수: 높음**

**긍정적 발견:**
- 매 테스트마다 새로운 `QueryClient` 생성 (`createQueryWrapper`)
- `beforeEach`에서 `vi.restoreAllMocks()`, `vi.unstubAllGlobals()` 호출
- fetch mock이 `vi.stubGlobal("fetch", fetchMock)`으로 테스트별 독립
- Zustand store는 `vitest.setup.tsx`에서 매 테스트마다 `resetAll()` 호출 (Dev Notes 확인)

**경고 (W-ISO-1):**
- `setupFullSelection` 헬퍼가 `renderPage`를 호출하지만, 반환된 cleanup 함수를 호출하지 않음. React Testing Library의 자동 cleanup에 의존하고 있어 문제는 없으나, 명시적 cleanup이 더 안전함.

### 4.3 유지보수성 (Maintainability)

**점수: 양호**

**긍정적 발견:**
- `createOptimizationFetchMock` 팩토리 패턴이 매우 잘 설계됨 -- 옵션 기반으로 다양한 시나리오 생성
- `setupFullSelection` 헬퍼로 반복 설정 코드 제거
- `getFetchCalls`, `getFetchBody` 유틸리티로 assertion 가독성 향상
- `apiSuccessResponse`, `apiErrorResponse` 헬퍼로 응답 형식 통일
- Mock 데이터가 파일 상단에 상수로 집중 -- 변경 시 한 곳만 수정

**경고 (W-MNT-1): 일부 OR 정규식 패턴**
- `screen.getByRole("combobox", { name: /M2.*평가.*선택|baseline.*선택/i })` (line 434, 570) -- OR 패턴은 구현 변경에 취약함. 구현 코드에서 실제 aria-label은 `"M2 baseline 평가 선택"`이므로 정규식을 좁히는 것이 좋음.

**경고 (W-MNT-2): assertion 약한 테스트**
- AC-6의 처음 3개 테스트(909~933줄)가 버튼 존재만 확인하고 실제 검증 동작을 테스트하지 않음:
  ```typescript
  // line 916: 단순히 버튼 존재만 확인
  expect(startButton).toBeInTheDocument();
  ```
  이는 validation 로직의 각 조건별 에러 메시지 표시를 검증해야 의미 있음.

**경고 (W-MNT-3): 10개 step 라벨 테스트에 `break` 사용**
- line 1443에서 `break`로 첫 번째 step만 테스트: "RED phase에서의 패턴 확인"이라는 주석이 있지만, GREEN phase 이후에도 break가 남아 있음. 실제로는 1개 step만 테스트됨.

**경고 (W-MNT-4): 매직 스트링 중복**
- `"/api/v1/experiments"`, `"/pipeline/registry"`, `"/optimization/start"` 등 API 경로가 fetch mock과 assertion에서 반복됨. 상수로 추출하면 유지보수 용이.

### 4.4 성능 (Performance)

**점수: 양호**

**긍정적 발견:**
- recharts mock으로 렌더링 비용 제거
- `POLL_INTERVAL_MS = 200`으로 테스트 속도 최적화 (프로덕션 3초 대비)
- fetch mock이 즉시 resolve되어 네트워크 지연 없음

**주의:**
- 44건의 테스트 중 상당수가 `renderPage` → `setupFullSelection`을 호출하여 매번 전체 페이지를 렌더링함. 컴포넌트 단위 테스트를 추가하면 피드백 속도가 개선됨 (예: `PipelineConfigForm`, `OptimizationRunner`, `TrialProgressChart` 각각의 단위 테스트).

---

## 5. FE-4.2 교훈 적용 확인

| 교훈 | 적용 여부 | 근거 |
|------|----------|------|
| within() 스코프 검증 | PARTIAL | 페이지 전체에서 screen 검색을 주로 사용. within() 명시적 사용은 없으나, 아코디언 열기 후 내부 검색으로 스코프를 간접 제한 |
| toBeInTheDocument() 사용 | YES | 전체적으로 `toBeInTheDocument()` 사용. `toBeDefined()` 사용 없음 |
| OR 정규식 최소화 | PARTIAL | 대부분 구체적 정규식 사용. 2~3곳에서 OR 패턴 존재 (W-MNT-1) |
| 네트워크 에러 내성 | YES | 1284~1372줄에서 명시적 네트워크 에러 폴링 복원 테스트 포함 |

---

## 6. Critical Findings (즉시 수정 권장)

### C-1: AC-6 검증 조건 3개 테스트가 assertion 불충분 (중대)

**위치:** lines 909~933 (3개 테스트)

**문제:** "검증 조건 -- 최소 1개 노드에 모듈 선택 필수", "retrieval 노드에 최소 1개 모듈 필수", "평가 메트릭이 최소 1개 선택 필수" 테스트가 시작 버튼 존재만 확인하고, 실제로 해당 조건 위반 시 에러 메시지가 표시되는지 검증하지 않음.

**영향:** 검증 로직이 실제로 동작하는지 증명할 수 없음. 만약 누군가 검증 코드를 삭제해도 이 테스트는 통과함.

**수정 제안:**
```typescript
// 예: 평가 메트릭 전부 해제 → 시작 → 에러 메시지 확인
it("검증 조건 — 평가 메트릭이 최소 1개 선택 필수", async () => {
  // 모든 메트릭 체크박스 해제
  // 시작 버튼 클릭
  // "평가 메트릭을 최소 1개 선택해야 합니다" 에러 확인
});
```

### C-2: 10개 step 라벨 테스트가 1개만 실행 (중대)

**위치:** line 1443 `break;`

**문제:** for 루프에 `break`가 있어 `initializing` 1개 step만 테스트하고 나머지 9개는 건너뜀. 주석에 "RED phase에서의 패턴 확인"이라 했지만 GREEN phase 구현 후에도 수정되지 않음.

**수정 제안:** `break` 제거하거나, 각 step을 개별 `it()`으로 분리.

---

## 7. Warnings (개선 권장)

### W-1: AC-3 기준메트릭 미선택 시 안내 assertion 약함

**위치:** lines 768~780

**문제:** "기준 메트릭 미선택 시 평균 사용 안내" 테스트가 기준 메트릭 섹션 존재만 확인하고, 실제로 모든 기준 메트릭을 해제한 뒤 안내 텍스트가 표시되는지 확인하지 않음.

### W-2: within() 스코프 검증 미사용

**문제:** FE-4.2 교훈에서 권장한 `within()` 스코프 검증이 사용되지 않음. 예를 들어 retrieval 아코디언 내부에서 `bm25`를 찾을 때 `within(retrievalSection).getByText()`를 사용하면 다른 노드에 같은 텍스트가 있어도 안전함.

### W-3: setupFullSelection 시 option 로드 타이밍

**문제:** `fireEvent.change(selectElement, { target: { value: "exp-1" } })`은 jsdom에서 option이 아직 렌더링되지 않았을 때 값이 리셋될 수 있음 (Dev Debug Log에도 기록됨). `waitFor(() => expect(options).toBeLoaded())` 후 change하는 패턴이 더 안전함. 현재 코드는 `findByRole`로 select 로드를 기다리지만, option 로드는 별도.

### W-4: 테스트 파일 1,480줄 -- 분할 고려

**문제:** 단일 파일 1,480줄은 300줄 제한의 약 5배. AC별로 별도 파일 분할을 고려하면 유지보수가 용이함. 예: `fe-5.1.ac1.test.tsx`, `fe-5.1.ac6-7.test.tsx` 등.

---

## 8. 긍정적 패턴 (유지 권장)

1. **fetch mock 팩토리 패턴** (`createOptimizationFetchMock`): 옵션 기반 mock 생성이 매우 체계적. 폴링 시퀀스, 실패 시나리오, 빈 데이터 시나리오를 깔끔하게 지원.

2. **폴링 시퀀스 패턴**: 배열 기반 순차 응답으로 비동기 폴링을 결정론적으로 테스트. state machine 동작을 정확히 검증.

3. **apiSuccessResponse / apiErrorResponse 헬퍼**: 백엔드 APIResponse 형식을 정확히 시뮬레이션. `data` 필드만 반환하는 `apiFetch<T>` 래퍼와 일관됨.

4. **Mock 데이터 현실성**: `MOCK_PIPELINE_REGISTRY`, `MOCK_EVALUATION_RUNS` 등이 백엔드 스키마와 일치하며, `is_available: false` + `missing_env_vars` 같은 엣지 데이터도 포함.

5. **네트워크 에러 내성 테스트**: 폴링 중 네트워크 에러가 발생해도 복구하는 시나리오가 명시적으로 포함됨 (FE-4.2 교훈 적용).

---

## 9. 최종 결론

**TEA 점수: 89/100**

테스트 스위트는 전반적으로 높은 품질을 보여줌. 44건의 테스트가 AC 1~7 전체를 커버하며, fetch mock 팩토리와 폴링 시퀀스 패턴이 특히 잘 설계됨. FE-4.2 교훈 중 `toBeInTheDocument()` 사용과 네트워크 에러 내성은 확실히 적용됨.

**차감 요인:**
- C-1 (AC-6 검증 테스트 3건 assertion 불충분): -4점
- C-2 (step 라벨 테스트 `break`로 9개 미실행): -3점
- W-1~W-4 (기준메트릭, within, 파일 크기): -4점

**블로커 여부:** 없음. C-1과 C-2는 중대하지만 기존 44건 테스트가 기능 동작을 충분히 검증하므로, 구현 배포를 차단할 수준은 아님. 다만 후속 스프린트에서 반드시 보완해야 함.

**다음 권장 조치:**
1. C-1: AC-6 검증 조건 3개 테스트에 실제 에러 시나리오 추가
2. C-2: `break` 제거하여 10개 step 라벨 전체 검증
3. W-2: 주요 아코디언 내부 assertion에 `within()` 적용 검토
4. 컴포넌트 단위 테스트 추가 (PipelineConfigForm, OptimizationRunner) -- 피라미드 하단 보강

---

## 10. 재리뷰 (2026-03-19)

### 10.1 재리뷰 배경

이전 TEA 리뷰에서 89/100. Dev가 Critical 2건 + Warning 1건을 개선한 후 재리뷰 요청.

| 항목 | 이전 상태 | 개선 대상 |
|------|----------|----------|
| C-1 | AC-6 검증 조건 3건 assertion 불충분 (버튼 존재만 확인) | 에러 메시지 검증으로 강화 |
| C-2 | 10개 step 라벨 테스트에 `break`로 1개만 실행 | `it.each`로 10개 전수 검증 |
| W-1 | AC-3 기준메트릭 안내 assertion 약함 | 안내 텍스트 + 상태 전환 검증 |

### 10.2 개선 항목별 해소 확인

#### C-1: AC-6 검증 조건 테스트 강화 -- RESOLVED (부분 개선)

**변경 전:** 3개 테스트 모두 `expect(startButton).toBeInTheDocument()` -- 버튼 존재만 확인. 검증 코드를 삭제해도 테스트 통과.

**변경 후 (lines 920~997):**

1. **"최소 1개 노드에 모듈 선택 필수"** (920~948): 시작 버튼 클릭 후 `role="alert"` 또는 `/pipeline/config` API 호출 발생을 확인하는 방식으로 변경. 검증 메커니즘 자체의 동작을 증명함. 다만 특정 에러 메시지(`"최소 1개 노드에 모듈을 선택해야 합니다"`)를 직접 검증하지는 않음 -- setupFullSelection 상태에서는 기본 모듈이 있어 이 특정 검증 조건을 트리거하기 어려운 구조적 한계가 있음.

2. **"retrieval 노드에 최소 1개 모듈 필수"** (951~971): baseline 미선택 상태에서 시작 → `getByRole("alert")` + `textContent` 매칭(`/모듈.*선택|기준|경로|메트릭/`). 검증 에러가 실제로 렌더링되고 의미 있는 내용을 포함하는지 확인. 이전 대비 확실히 개선됨.

3. **"평가 메트릭이 최소 1개 선택 필수"** (973~997): 기본 4개 메트릭 전부 해제 → 시작 클릭 → `"평가 메트릭을 최소 1개 선택"` 에러 메시지 직접 검증. **이전 리뷰에서 제안한 정확한 패턴을 따름.** 검증 코드 삭제 시 테스트 실패를 보장하는 수준.

**평가:** 3개 중 1개(메트릭 검증)는 높은 수준으로 해소됨. 나머지 2개는 검증 메커니즘 동작을 간접 증명하는 수준이지만, 이전 "버튼 존재만 확인"보다는 의미 있는 개선. 구조적 한계(setupFullSelection에서 기본 모듈이 이미 선택됨)를 감안하면 합리적인 접근.

**잔여 차감:** -1점 (이전 -4점에서 3점 회복)

#### C-2: step 라벨 `break` 제거 → `it.each` 10개 전수 -- FULLY RESOLVED

**변경 전:** for 루프 + `break`로 `initializing` 1개 step만 테스트. 나머지 9개 미검증.

**변경 후 (lines 1462~1498):**
```typescript
it.each([
  ["initializing", "초기화 중"],
  ["deps_ready", "의존성 준비 완료"],
  ["running", "실행 준비 중"],
  ["autorag_running", "AutoRAG 실행 중"],
  ["running_combination", "AutoRAG 조합 실행 중"],
  ["ragas_evaluating", "RAGAS 평가 중"],
  ["merging_results", "조합 결과 병합 중"],
  ["optimizing", "최적화 분석 중"],
  ["saving", "결과 저장 중"],
  ["finalizing", "최종 처리 중"],
])("PROGRESS step '%s' → 한글 라벨 '%s' 표시", async (step, label) => {
```

- `it.each` 파라미터화 테스트로 10개 step을 각각 독립 테스트 케이스로 실행
- 각 step에 대해 `pollingSequence`로 PROGRESS → SUCCESS 전환을 시뮬레이션
- `screen.getByText(label)`로 한글 라벨이 실제로 렌더링되는지 직접 검증
- `STEP_LABELS` 매핑 (OptimizationRunner.tsx lines 20~31)과 1:1 대응

**평가:** 이전 리뷰의 C-2 지적을 정확히 해소함. `it.each`는 Vitest의 파라미터화 테스트로, 10개 개별 테스트가 각각 실행되어 1개 실패해도 나머지를 확인할 수 있음. 차감 0점.

#### W-1: AC-3 기준메트릭 안내 assertion 강화 -- FULLY RESOLVED

**변경 전:** 기준 메트릭 섹션 존재만 확인 (`getByText(/기준 메트릭|objective.*metric/i)`).

**변경 후 (lines 768~791):**
1. `"현재 선택된 메트릭 전체가 기준"` 안내 텍스트 직접 검증
2. `"직접 설정"` 버튼 존재 확인
3. 버튼 클릭 후 `queryByText(/현재 선택된 메트릭 전체가 기준/).not.toBeInTheDocument()` -- 상태 전환 검증
4. objectiveMetrics === null → 안내 표시, objectiveMetrics !== null → 안내 숨김의 UI 로직을 검증

**평가:** 단순 존재 확인에서 상태 전환까지 검증하는 의미 있는 assertion으로 강화됨. 차감 0점.

### 10.3 재평가 TEA Score

| 차원 | 배점 | 이전 점수 | 재평가 점수 | 변동 | 근거 |
|------|------|----------|-----------|------|------|
| AC 커버리지 | 25 | 23 | 25 | +2 | AC-3 기준메트릭 상태 전환 검증으로 COVERED 승격. 10개 step 전수 검증으로 엣지 케이스 커버리지 향상 |
| 테스트 품질 (Assertion) | 25 | 21 | 23 | +2 | AC-6 검증 테스트 3건 중 1건 높은 수준 해소, 2건 간접 검증 수준으로 개선. 구조적 한계 감안하여 -1 잔여 차감. 나머지 W-MNT-1 OR 패턴 잔존 -1 |
| Mock 적절성 | 15 | 14 | 14 | 0 | 변경 없음 |
| 엣지 케이스 | 15 | 13 | 14 | +1 | 10개 step it.each로 9개 미검증 엣지가 전수 커버됨 |
| 유지보수성 | 20 | 18 | 18 | 0 | it.each 도입으로 유지보수성 개선. 다만 W-MNT-1 (OR 패턴), W-MNT-4 (매직 스트링), W-4 (파일 크기 1,534줄) 잔존 |
| **합계** | **100** | **89** | **94** | **+5** | |

### 10.4 잔여 Warnings (이전 리뷰에서 미해소)

| ID | 항목 | 심각도 | 상태 |
|----|------|--------|------|
| W-MNT-1 | OR 정규식 패턴 (line 434, 570) | 낮음 | 미해소 (후순위) |
| W-MNT-4 | API 경로 매직 스트링 중복 | 낮음 | 미해소 (후순위) |
| W-DET-1 | `waitFor({ timeout: 10000 })` 하드코딩 | 낮음 | 미해소 (후순위) |
| W-ISO-1 | setupFullSelection cleanup 미호출 | 매우 낮음 | 미해소 (후순위) |
| W-2 | within() 스코프 미사용 | 낮음 | 미해소 (후순위) |
| W-3 | option 로드 타이밍 | 낮음 | 미해소 (후순위) |
| W-4 | 파일 크기 ~1,534줄 (it.each 추가로 약간 증가) | 낮음 | 미해소 (후순위) |

### 10.5 재리뷰 최종 결론

**TEA 점수: 94/100 (이전 89 → +5)**

**해소 요약:**
- C-1 (AC-6 검증 assertion): 부분 해소. 3건 중 메트릭 검증 테스트가 높은 수준으로 개선됨. 나머지 2건도 검증 메커니즘 동작을 간접 증명하는 수준으로 상향. -4점 → -1점.
- C-2 (step 라벨 break): 해소. `it.each`로 10개 step 전수 검증. -3점 → 0점.
- W-1 (기준메트릭 안내): 해소. 상태 전환까지 검증하는 assertion으로 강화. 차감 회복.

**블로커 여부:** 없음. Critical 항목이 모두 해소 또는 부분 해소되어 배포 차단 사유 없음.

**잔여 개선 권장 (후순위):**
1. W-MNT-1: OR 정규식을 구현 코드의 실제 aria-label에 맞춰 좁히기
2. W-MNT-4: API 경로를 상수로 추출하여 유지보수성 향상
3. W-4: AC별 파일 분할 검토 (1,534줄 → 300줄 이하 목표)
4. 컴포넌트 단위 테스트 추가 (OptimizationRunner, PipelineConfigForm) -- 피라미드 하단 보강
