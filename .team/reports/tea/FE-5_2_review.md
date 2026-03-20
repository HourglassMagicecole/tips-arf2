# TEA Test Quality Review: FE-5.2 최적화 결과 대시보드

---
stepsCompleted: ['step-01-load-context', 'step-02-discover-tests', 'step-03-quality-evaluation', 'step-03f-aggregate-scores', 'step-04-generate-report']
lastStep: 'step-04-generate-report'
lastSaved: '2026-03-19'
inputDocuments:
  - _bmad-output/stories/FE-5_2.md
  - web/__tests__/acceptance/fe-5.2.test.tsx
  - web/components/m3/ResultsDashboard.tsx
  - web/lib/types/m3.ts
  - web/lib/utils/m3ConfigUtils.ts
  - web/lib/store/m3Store.ts
  - web/lib/api/m3.ts
  - web/app/optimization/page.tsx
  - web/vitest.setup.tsx
---

## 1. 리뷰 개요

| 항목 | 내용 |
|------|------|
| 스토리 | FE-5.2: 최적화 결과 대시보드 |
| 리뷰 범위 | single (`web/__tests__/acceptance/fe-5.2.test.tsx`) |
| 테스트 프레임워크 | Vitest + React Testing Library + jsdom |
| 스택 | frontend (Next.js / TypeScript / React) |
| 테스트 실행 결과 | **47/47 PASS** (2.05s) |
| AC 커버리지 | AC-1 ~ AC-7 전체 커버 |

## 2. 전체 품질 점수

| 차원 | 점수 | 등급 | 가중치 |
|------|------|------|--------|
| Determinism (결정론성) | 95/100 | A | 30% |
| Isolation (격리성) | 95/100 | A | 30% |
| Maintainability (유지보수성) | 85/100 | B | 25% |
| Performance (성능) | 90/100 | A | 15% |
| **총점** | **92/100** | **A** | **100%** |

> 산출식: (95 x 0.30) + (95 x 0.30) + (85 x 0.25) + (90 x 0.15) = 28.5 + 28.5 + 21.25 + 13.5 = **91.75 -> 92**

## 3. 차원별 상세 평가

### 3A. Determinism (결정론성) - 95점

테스트가 실행할 때마다 동일한 결과를 보장하는지 평가한다.

**양호한 점:**
- 모든 API 호출이 `vi.fn()` fetch mock으로 결정론적으로 처리됨
- Mock 데이터가 상수(`MOCK_REPORT_DATA`)로 고정되어 `Math.random()` 사용 없음
- `vi.restoreAllMocks()`와 `vi.unstubAllGlobals()`로 매 테스트 전 상태 초기화
- recharts가 정적 mock으로 대체되어 렌더링 비결정성 제거
- 각 시나리오별 mock 데이터 변형(`MOCK_REPORT_UNAVAILABLE_IMPROVEMENT`, `MOCK_REPORT_NO_FEEDBACK` 등)이 명확하게 분리됨

**위반 사항:**

| 심각도 | 위치 | 설명 | 개선안 |
|--------|------|------|--------|
| MEDIUM | L446-449 | `setTimeout(r, 500)` 하드 대기 사용 - "optimizationRunId가 없으면 리포트 API를 호출하지 않는다" 테스트에서 500ms 고정 대기 | `waitFor` + 타임아웃이나 negative assertion 패턴(`expect(...).not.toHaveBeenCalled()`)으로 대체 권장 |

**점수 산출:** 100 - 5(MEDIUM 1건) = **95**

### 3B. Isolation (격리성) - 95점

테스트 간 상태 오염 없이 독립적으로 실행 가능한지 평가한다.

**양호한 점:**
- `beforeEach`에서 `vi.restoreAllMocks()`, `vi.useRealTimers()`, `vi.unstubAllGlobals()` 호출
- `vitest.setup.tsx`에서 `afterEach`마다 m3Store `resetAll()`, useToastStore 클리어
- `createQueryWrapper()`가 매 테스트마다 새 `QueryClient` 생성 - 캐시 오염 방지
- 각 테스트마다 `renderWithReport()`로 새로운 m3Store 상태를 설정
- fetch mock이 각 describe 블록 내부에서 생성됨

**위반 사항:**

| 심각도 | 위치 | 설명 | 개선안 |
|--------|------|------|--------|
| MEDIUM | L355-356 | `renderWithReport()`에서 `import()` 동적 import로 m3Store를 가져옴 - Vitest 모듈 캐시로 인해 이전 테스트의 store 상태가 잔존할 수 있으나, `resetAll()`이 setup에서 보장하므로 실질적 문제는 낮음 | 현재 구조로 충분하나, store import를 파일 최상위로 이동하면 더 명시적 |

**점수 산출:** 100 - 5(MEDIUM 1건) = **95**

### 3C. Maintainability (유지보수성) - 85점

코드의 가독성, 구조화, 재사용성을 평가한다.

**양호한 점:**
- AC별로 `describe` 블록이 명확하게 분리됨 (AC-1 ~ AC-7)
- 테스트명이 한국어로 명확한 행위 기술 ("optimizationRunId가 존재하면 GET /optimization/{id}/report API를 호출한다")
- `createReportFetchMock()` 팩토리 패턴으로 mock 생성 로직 재사용
- `getFetchCalls()` 헬퍼로 fetch 호출 필터링 로직 추출
- `apiSuccessResponse()`, `blobSuccessResponse()` 등 응답 빌더 헬퍼 활용
- Mock 데이터 변형이 스프레드 연산자로 깔끔하게 생성 (`{ ...MOCK_REPORT_DATA, improvement_rate: null }`)

**위반 사항:**

| 심각도 | 위치 | 설명 | 개선안 |
|--------|------|------|--------|
| MEDIUM | 전체 | 파일 1057줄로 상당히 긴 편 - TEA 가이드라인 300줄 제한 초과 | acceptance 테스트는 AC 전체를 커버해야 하므로 길이 자체는 부득이하나, mock 데이터(L74-212)와 헬퍼(L226-297)를 별도 파일로 추출하면 테스트 파일 자체는 ~700줄로 감소 가능 |
| LOW | L48-63 | `ApiResponse<T>` 타입 재선언 - FE-5.1 테스트에서도 동일 타입이 있을 가능성 | 공유 테스트 유틸리티 파일(`__tests__/helpers/api-mocks.ts`)로 추출 권장 |
| LOW | L307-347 | `createReportFetchMock` 내부에 FE-5.1용 API (experiments, registry) mock이 포함 - 페이지 전체 렌더링으로 인한 불가피한 의존성이지만 의도가 불분명 | 주석으로 "페이지 전체 렌더링에 필요한 의존 API" 명시 (이미 L300-306에 있으나 더 구체화) |

**점수 산출:** 100 - 5(MEDIUM 1건) - 2(LOW 1건) - 2(LOW 1건) - 1(파일 길이 경고이나 acceptance 특성 감안 감산 경감) = **85**

### 3E. Performance (성능) - 90점

테스트 실행 속도와 효율성을 평가한다.

**양호한 점:**
- 전체 47개 테스트가 2.05초에 실행 (테스트당 ~43ms) - 매우 빠름
- recharts mock으로 차트 렌더링 비용 제거
- `staleTime: Infinity` 설정으로 불필요한 리페치 방지
- 네트워크 요청 없이 mock fetch로 즉시 응답

**위반 사항:**

| 심각도 | 위치 | 설명 | 개선안 |
|--------|------|------|--------|
| MEDIUM | 다수 테스트 | 각 테스트에서 전체 OptimizationPage를 렌더링 - FE-5.2 AC만 확인하는데 전체 페이지 렌더링은 비효율적 | ResultsDashboard 컴포넌트만 독립 렌더링하는 테스트를 추가하면 속도 향상 가능. 다만 현재 acceptance 테스트의 목적(페이지 통합 검증)에는 전체 렌더링이 적절 |

**점수 산출:** 100 - 5(MEDIUM 1건, 다만 실제 실행 시간은 양호) - 5(하드 대기 연계 감점) = **90**

## 4. 위반 요약

| 심각도 | 건수 |
|--------|------|
| HIGH | 0 |
| MEDIUM | 4 |
| LOW | 2 |
| **합계** | **6** |

## 5. AC 대비 테스트 커버리지 매핑

| AC | 테스트 수 | 커버 상태 | 비고 |
|----|----------|----------|------|
| AC-1: 리포트 자동 로드 | 4 | 완전 | API 호출, 캐시, 에러, 미호출 |
| AC-2: 요약 MetricCard 4개 | 8 | 완전 | 총 Trial, 최적 Trial, 개선율, 소요 시간, null 케이스, 캡션, 추가 카드 |
| AC-3: 개선 내역 테이블 | 7 | 완전 | expandable, basis_label, 소수점, 개선율, unavailable, 컬럼 헤더 |
| AC-4: Trial 비교 테이블 | 9 | 완전 | 제목, 캡션, Trial ID, 노드 조합 영문, 메트릭 분리, average_score, duration, ragas, is_selected |
| AC-5: 바 차트 | 4 | 완전 | 서브헤더, BarChart 수, 2열 그리드, 1개 Trial시 미렌더링 |
| AC-6: 약점/피드백 | 6 | 완전 | 캡션, 약점 컬럼, 약점 데이터, 테스트케이스 컬럼/데이터, null, 빈 배열 |
| AC-7: YAML 다운로드 | 4 | 완전 | 버튼 표시, API 호출, 에러 토스트, 파일명 |
| **합계** | **47** | | |

## 6. 구현 코드 품질 소견 (ResultsDashboard.tsx)

| 항목 | 평가 |
|------|------|
| 컴포넌트 분리 | 양호 - SummaryCards, MetricImprovementTable 등 6개 내부 컴포넌트로 분리 |
| 타입 안전성 | 양호 - `OptimizationReportResponse` 타입이 백엔드와 1:1 대응 |
| 에러 처리 | 양호 - useQuery 에러, 다운로드 에러 모두 처리 |
| null/빈배열 처리 | 양호 - `Array.isArray(x) && x.length === 0` 명시 검사 |
| 유틸 함수 | 양호 - formatDuration, splitMetricScores 등 재사용 가능한 유틸로 분리 |
| ZWS 패턴 | 주의 - Zero-width space(`\u200B`)를 텍스트 충돌 방지에 사용. 테스트와 구현 간 결합도를 높이며, 향후 유지보수 시 혼란 야기 가능. `data-testid` 속성 사용이 더 안정적 |

## 7. 최종 권장 사항 (우선순위순)

| 순위 | 차원 | 권장 사항 | 영향도 |
|------|------|----------|--------|
| 1 | Determinism | L446의 `setTimeout(r, 500)` 하드 대기를 제거하고 `vi.advanceTimersByTime` 또는 negative assertion으로 대체 | MEDIUM |
| 2 | Maintainability | ZWS(`\u200B`) 패턴 대신 `data-testid` 사용 검토 - 테스트-구현 간 암묵적 결합 해소 | MEDIUM |
| 3 | Maintainability | Mock 데이터와 헬퍼를 `__tests__/helpers/` 공유 파일로 추출 (FE-5.1과 중복 타입 제거) | LOW |
| 4 | Performance | AC별 단위 테스트를 ResultsDashboard 컴포넌트 독립 렌더링으로 추가 작성 고려 (선택적) | LOW |

## 8. 결론

FE-5.2 인수 테스트는 **TEA 점수 92점 (A등급)**으로, 90점 기준을 통과한다.

- HIGH 심각도 위반 없음
- AC 7개 전체를 47개 테스트로 완전 커버
- 결정론성과 격리성이 우수하며, 모든 테스트가 2초 내 실행
- Mock 데이터 설계가 백엔드 스키마와 정확히 대응하여 계약 검증 신뢰도 높음
- 유지보수성은 파일 길이와 ZWS 패턴 개선 여지가 있으나, acceptance 테스트 특성상 수용 가능

**PASS** - 커밋 진행 가능.
