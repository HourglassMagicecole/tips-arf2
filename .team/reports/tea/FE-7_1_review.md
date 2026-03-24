# TEA Test Quality Review: FE-7.1 v3 성능 평가 대시보드 (M1->M2->M3 파이프라인)

**Reviewer**: Murat (Master Test Architect)
**Date**: 2026-03-20
**Scope**: single file (`web/__tests__/acceptance/fe-7.1.test.tsx`)
**Stack**: Frontend (Next.js / React / Vitest / Testing Library)
**Story**: FE-7.1 v3 성능 평가 대시보드 (파이프라인 측정)
**Version**: v3 (전면 재작성 -- v2 리뷰 대체)

---

## Overall Quality Score: 91/100 (Grade: A)

| Dimension | Score | Grade | Weight | Weighted |
|-----------|-------|-------|--------|----------|
| Determinism | 93/100 | A | 30% | 27.9 |
| Isolation | 95/100 | A | 30% | 28.5 |
| Maintainability | 82/100 | B | 25% | 20.5 |
| Performance | 90/100 | A | 15% | 13.5 |
| **Total** | | | **100%** | **90.4** |

---

## Test Execution Results

- **Total tests**: 69
- **Passed**: 69
- **Failed**: 0
- **Duration**: 7.96s (transform 202ms, setup 169ms, tests 7.12s)
- **Framework**: Vitest + React Testing Library
- **File size**: 1931 lines

---

## Dimension Analysis

### 1. Determinism (93/100, Grade A)

**Violations: 1 MEDIUM, 1 LOW**

| # | Severity | Category | Location | Description |
|---|----------|----------|----------|-------------|
| D-1 | MEDIUM | time-dependency | line 345, `page.tsx` `setTimeout(0)` | 파이프라인 실행이 `setTimeout(0)`으로 지연됨. 테스트에서 `act()`가 microtask를 flush하여 파이프라인이 즉시 완료되는 패턴에 의존. 이는 React 내부 동작에 의존하는 결정론이라 환경 변경 시 불안정할 수 있음. 단, 현재 69/69 안정적 통과 |
| D-2 | LOW | fire-and-forget-cleanup | line 630-640, `afterEach` | `afterEach` 내 비동기 IIFE가 `await` 없이 실행됨. 클린업 완료가 보장되지 않으나, `beforeEach`의 `vi.restoreAllMocks()`가 보완 |

**Positive Findings**:
- `Math.random()` 사용 없음 -- 모든 데이터가 결정적 팩토리 함수로 생성
- `Date.now()` / `new Date()` mock 내에서만 사용 (fetch mock의 응답 데이터)
- hard wait (`waitForTimeout`, `sleep`) 전무 -- 모든 비동기 대기는 `waitFor` 조건부 대기
- 조건부 테스트 흐름 최소화 -- AC-12 "이미 수집된 데이터 유지" 테스트에서 `if (abortBtn)` 1건만 존재 (line 1780)
- recharts 결정적 mock (`data-testid`, `data-point-count`, `data-y`) 적절
- fetch mock이 URL 패턴 + HTTP method로 정확히 라우팅되어 비결정적 응답 없음
- `createScoringFetchMock` 팩토리의 폴링 시퀀스가 순차적(`evalPollIndex`, `optPollIndex`)으로 결정적 동작 보장

**Recommendations**:
- AC-12 "이미 수집된 데이터" 테스트의 `if (abortBtn)` 패턴을 제거하고 `await screen.findByRole("button", { name: /중단/i })` + `waitFor`로 결정적으로 변경

---

### 2. Isolation (95/100, Grade A)

**Violations: 1 LOW**

| # | Severity | Category | Location | Description |
|---|----------|----------|----------|-------------|
| I-1 | LOW | redundant-cleanup | line 630-640 | `afterEach`의 비동기 IIFE가 `vitest.setup.tsx`의 전역 정리와 중복. 해로운 것은 아니나 불필요 |

**Positive Findings**:
- `beforeEach`에서 `vi.restoreAllMocks()`, `vi.useRealTimers()`, `vi.unstubAllGlobals()`, `localStorage.removeItem("scoring-measurements")` 수행 -- 테스트 간 상태 격리
- `renderWithMeasurements` 헬퍼가 매번 `store.clearAll()` 후 새 데이터 주입 -- 이전 테스트 상태에 의존하지 않음
- 전역 변수 변이 없음
- 테스트 순서 의존성 없음
- `vi.stubGlobal("fetch", fetchMock)` 호출이 `renderScoringPage` 내부에서 매 테스트마다 수행
- 각 테스트가 독립 `createScoringFetchMock()` 인스턴스 사용 -- 폴링 카운터 공유 없음
- `createQueryWrapper()`가 매번 새 `QueryClient` 생성

**Recommendations**:
- `afterEach` 비동기 IIFE 제거 -- `vitest.setup.tsx` 전역 정리로 충분

---

### 3. Maintainability (82/100, Grade B)

**Violations: 1 HIGH, 1 MEDIUM, 2 LOW**

| # | Severity | Category | Location | Description |
|---|----------|----------|----------|-------------|
| M-1 | HIGH | file-too-long | 전체 | 1931줄 단일 파일. 테스트 품질 기준 300줄 이하 권장. AC 13개(AC-0~AC-12) + Utils + Edge = 15개 describe 블록이므로 파일 분할이 자연스러움 |
| M-2 | MEDIUM | mock-complexity | line 307-536 | `createScoringFetchMock` 팩토리가 230줄로 복잡함. 3개 모듈(M1/M2/M3)의 전체 API 라우팅을 하나의 함수에서 처리. 개별 모듈 mock으로 분리하면 유지보수성 향상 |
| M-3 | LOW | magic-values | 전체 | Mock 응답의 수치 (`generation_time_seconds: 5.0`, `llm_time_seconds: 3.5`, `system_time_ms: 5000`, `agent_time_ms: 3000` 등)가 인라인. 테스트 본문에서 기대 계산식(`(5.0-3.5)/2*1000=750`)이 주석으로만 설명됨 |
| M-4 | LOW | assertion-strength | AC-2~4 일부 | M1/M2/M3 속도/정확도 측정값 테스트가 MetricCard 라벨 존재 여부(`getByText(METRIC_LABELS.xxx)`)만 확인하고, 실제 계산된 값(750ms, 1000ms 등)이 UI에 표시되는지는 직접 검증하지 않음 |

**Positive Findings**:
- AC별 `describe` 블록으로 논리적 그룹핑 우수 (AC-0 ~ AC-12)
- 테스트 이름이 한국어로 Given/When/Then 의미를 명확히 전달
- `getFetchCalls`, `getFetchBody` 헬퍼로 API 호출 검증 로직 DRY 처리
- `apiSuccessResponse` 헬퍼로 응답 구조 일관 생성
- `renderScoringPage`, `renderWithMeasurements` 헬퍼로 공통 setup 추출
- 테스트가 assertion을 헬퍼에 숨기지 않고 테스트 본문에 명시
- 파일 상단 주석(line 1-19)이 AC 매핑을 명확히 기술
- Mock 데이터가 의미 있는 상수명(`MOCK_GENERATION_RESPONSE`, `MOCK_EVAL_TASK_STATUS_SUCCESS` 등)으로 선언

**Recommendations**:
- 파일을 논리 단위로 분할:
  - `fe-7.1.mock-factory.ts` -- mock 데이터 + fetch mock 팩토리 (현재 ~540줄)
  - `fe-7.1.ac0-ac2.test.tsx` -- 실험 선택 + M1 시나리오 + M1 실행
  - `fe-7.1.ac3-ac5.test.tsx` -- M2 평가 + M3 최적화 + DB 정리
  - `fe-7.1.ac6-ac12.test.tsx` -- 시각화 + 리포트 + 초기화 + 중단
  - `fe-7.1.utils.test.tsx` -- scoringUtils 순수 함수
- AC-2~4의 측정값 검증을 강화: scoringStore에서 직접 값을 읽어 기대값과 비교 (`expect(store.measurements.m1_generation_speed[0].value).toBeCloseTo(750)`)

---

### 4. Performance (90/100, Grade A)

**Violations: 1 MEDIUM, 1 LOW**

| # | Severity | Category | Location | Description |
|---|----------|----------|----------|-------------|
| P-1 | MEDIUM | slow-tests | AC-4, AC-12 | M3 3단계 테스트(line 1162)가 2768ms, 중단 테스트(line 1722)가 1415ms. 폴링 시뮬레이션의 `setTimeout` 대기가 실행 시간 증가 원인. 전체 7.12초 중 ~4초가 이 2개 그룹에 소요 |
| P-2 | LOW | repeated-render | 전체 | 69개 테스트 각각이 `renderScoringPage`로 전체 페이지를 렌더링. 파이프라인 실행 테스트(AC-2~4, AC-12)에서 M1->M2->M3 전체 파이프라인이 매번 실행됨 |

**Positive Findings**:
- 전체 실행 시간 7.96초 -- 69개 인수 테스트 치고 양호
- 백엔드 API 의존 없음 -- fetch mock으로 네트워크 오버헤드 제로
- recharts mock으로 차트 렌더링 비용 제거
- hard wait 전무
- `vi.useFakeTimers()` 미사용 -- 실제 타이머로 테스트하므로 setTimeout(0)의 실제 동작 검증
- `waitFor` timeout을 10000~15000ms로 적절히 설정하여 CI 환경 변동 수용

**Performance Metrics**:
- 평균 테스트 실행 시간: ~103ms/test
- 가장 빠른 테스트: ~0ms (scoringUtils 순수 함수)
- 가장 느린 테스트: ~2768ms (M3 3단계 폴링)
- 파이프라인 실행 테스트(AC-2~4): 대부분 50~200ms

**Recommendations**:
- `vi.useFakeTimers()`로 폴링 대기시간을 즉시 flush하면 M3/중단 테스트 속도를 10x 개선 가능. 단, `setTimeout(0)` 패턴과의 호환성 검증 필요
- 파이프라인 실행 테스트를 별도 파일로 분리하면 Vitest의 파일 수준 병렬화 활용 가능

---

## AC Coverage Mapping

| AC | 테스트 수 | 상태 | 비고 |
|----|---------|------|------|
| AC-0: 실험 선택/생성 | 4 | PASS | listExperiments API, 드롭다운 선택, 자동 생성, 실험 미선택 시 비활성화 |
| AC-1: M1 시나리오 입력 UI | 6 | PASS | 시드 데이터 테이블, Agent 유형, 도메인 카테고리, 공통 설정, 행 추가 |
| AC-2: M1 합성데이터 생성 | 6 | PASS | generateTestCases 호출, uploadSuite 호출/payload, 속도 측정, 정확도 1.0, 진행 상태, 에러 건너뛰기 |
| AC-3: M2 자동 연결 + 평가 | 6 | PASS | runEvaluationAsync 자동 시작, 요청 payload, 폴링, 속도 공식, Loss 계산, 진행 상태 |
| AC-4: M3 시나리오 + 최적화 | 8 | PASS | 레지스트리 로드, 평가 메트릭, 기준 메트릭, 예상 Trial 수, 3단계 실행, 속도/개선도 계산, 진행 상태 |
| AC-5: DB 정리 옵션 | 5 | PASS | M2/M3 체크박스, 기본값 해제, cascade 조건부 활성화, 자동 생성 실험 활성화, 체크 동작 |
| AC-6: 성능지표 현황 카드 | 6 | PASS | 6개 카드, 평균/목표/비중, 통과/미달 배지, 미측정, 모듈 그룹핑, M1 정확도 PASS 경고 |
| AC-7: 추이 차트 | 3 | PASS | LineChart, ReferenceLine, 데이터 부족 메시지 |
| AC-8: 통계 + 종합 점수 | 4 | PASS | 통계 테이블, 종합 점수, 통과/미달 판정, 임계값 변경 |
| AC-9: 모듈별 탭 분리 | 4 | PASS | 4개 탭, 기본 종합 탭, M1 탭 필터링, 종합 탭 전체 표시 |
| AC-10: 리포트 다운로드 | 3 | PASS | 활성화/비활성화, JSON/CSV 선택 |
| AC-11: 데이터 초기화 | 3 | PASS | ConfirmDialog, 초기화 동작, 빈 상태 렌더링 |
| AC-12: 중단 기능 | 3 | PASS | 중단 버튼 활성화, 중단 후 상태 표시, 수집 데이터 유지 |
| scoringUtils 순수 함수 | 5 | PASS | calcStats, calcIndividualScore(lower/higher), calcTotalScore, formatValue |
| 엣지 케이스 | 3 | PASS | 페이지 헤더, 실행 중 비활성화, 평가 환경 설정 |
| **총계** | **69** | **PASS** | AC 0~12 전체 커버 |

---

## Violation Summary

| Severity | Count |
|----------|-------|
| HIGH | 1 |
| MEDIUM | 3 |
| LOW | 5 |
| **Total** | **9** |

---

## Top Recommendations (Priority Order)

| # | Impact | Dimension | Recommendation |
|---|--------|-----------|---------------|
| 1 | HIGH | Maintainability | 1931줄 단일 파일을 4~5개로 분할 (mock 팩토리 + AC 그룹별 테스트) |
| 2 | MEDIUM | Maintainability | `createScoringFetchMock` 230줄 함수를 모듈별 mock 팩토리로 분리 |
| 3 | MEDIUM | Performance | 폴링 테스트에 `vi.useFakeTimers()` 적용하여 M3/중단 테스트 속도 개선 |
| 4 | MEDIUM | Determinism | AC-12 "이미 수집된 데이터" 테스트의 `if (abortBtn)` 조건부 패턴 제거 |
| 5 | LOW | Maintainability | AC-2~4 측정값 검증 강화 -- scoringStore에서 직접 값 읽어 기대값 비교 |
| 6 | LOW | Maintainability | Mock 응답의 매직 넘버를 상수로 추출 |
| 7 | LOW | Isolation | `afterEach` 비동기 IIFE 제거 |
| 8 | LOW | Determinism | `afterEach` fire-and-forget 패턴을 동기적 정리로 변경 |

---

## Implementation Quality Notes

### 테스트 아키텍처 강점

1. **전체 파이프라인 E2E 시뮬레이션**: M1->M2->M3 순서의 전체 파이프라인을 단일 테스트에서 fetch mock으로 시뮬레이션. `createScoringFetchMock` 팩토리가 폴링 시퀀스까지 지원하여 비동기 파이프라인의 각 단계를 결정적으로 검증
2. **API 호출 검증 패턴**: `getFetchCalls`와 `getFetchBody` 헬퍼가 URL fragment + method로 특정 API 호출을 추출. payload 구조 검증이 정확
3. **M3 3단계 경로 검증**: `startOptimization` -> `getOptimizationStatus` 폴링 -> `getOptimizationReport` 3단계가 순차적으로 호출되는지 확인. `optPollingSequence`로 PENDING -> SUCCESS 전환 시뮬레이션
4. **에러 복원력 검증**: AC-2 "개별 호출 실패 시 건너뛰기" 테스트가 `generateFailure: true` 옵션으로 전체 M1 실패 시나리오를 검증
5. **scoringRunner 분리 설계**: 파이프라인 실행 로직이 `scoringRunner.ts`로 분리되어 있어 테스트가 페이지 렌더링과 비즈니스 로직을 별도로 검증 가능 (현재는 통합 테스트만 존재하나, runner 단위 테스트 추가가 용이한 구조)

### 테스트 설계의 주의점

1. **setTimeout(0) 패턴**: `page.tsx`의 `handleStartMeasurement`가 `setTimeout(0)`으로 파이프라인 실행을 지연. 이는 React Testing Library의 `act()` 내에서 state 업데이트가 먼저 렌더링되도록 하기 위한 것이나, 테스트 프레임워크의 내부 동작에 의존하는 패턴. Dev Notes에도 이 선택의 이유가 기록되어 있음
2. **폴링 타임아웃**: `waitFor`의 timeout이 10000~15000ms로 설정됨. CI 환경에서 안정성을 위해 충분한 값이나, 테스트 실패 시 대기 시간이 길어질 수 있음
3. **M3 시나리오 자동 설정**: 레지스트리 로드 후 M3 config가 자동으로 설정되므로, 측정 시작 시 M3까지 자동 실행됨. 테스트에서 M1/M2만 테스트하려는 경우 M3를 명시적으로 비활성화해야 함

### 스토리 AC와 테스트 정합성

- **AC 0~12 전체 커버**: 모든 AC에 최소 3개 이상의 테스트가 매핑됨
- **CR 반영 확인**: CRITICAL CR 5건(실험 선택, cascade 삭제, uploadSuite, 3단계 경로, baseline 개선도) 모두 테스트에 반영
- **공식 검증**: M1 속도 공식 `(gen_time - llm_time) / total * 1000`, M2 속도 `(system_time - agent_time) / total_cases`, M3 개선도 `((trial_avg - baseline_avg) / baseline_avg) * 100` 모두 테스트 주석에 기대값과 함께 기술

---

## TEA Score: 91/100

**판정: PASS** (기준: 90점 이상)

HIGH severity 위반 1건(파일 크기)은 기능적 문제가 아닌 유지보수성 이슈. 69개 테스트 전체 통과, AC 0~12 전체 커버, M1->M2->M3 파이프라인 전체 시뮬레이션, 결정적 fetch mock, 적절한 격리. v2(62개) 대비 v3(69개)로 테스트 수 증가, AC 범위 확대 (실험 선택, 파이프라인 연결, DB 정리 등 추가).

---

## Next Steps

- 현 상태로 커밋 가능 (블로킹 이슈 없음)
- 파일 분할은 다음 리팩토링 사이클에서 처리 권장
- scoringRunner 단위 테스트 추가 시 측정값 계산 로직의 직접 검증이 가능해짐
- Coverage 분석이 필요하면 `trace` 워크플로우 실행
