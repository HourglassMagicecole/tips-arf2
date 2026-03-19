---
stepsCompleted: ['step-01-preflight-and-context', 'step-02-generation-mode', 'step-03-test-strategy', 'step-04-generate-tests']
lastStep: 'step-04-generate-tests'
lastSaved: '2026-03-19'
storyId: FE-5.1
inputDocuments:
  - _bmad-output/stories/FE-5_1.md
  - _bmad-output/project-context.md
  - web/__tests__/acceptance/fe-4.2.test.tsx
  - web/__tests__/acceptance/fe-4.1.test.tsx
  - web/lib/api/m3.ts
  - web/lib/types/m3.ts
  - web/lib/hooks/useOptimizationPoller.ts
  - web/lib/store/m2Store.ts
  - web/lib/api/experiments.ts
---

# ATDD Checklist — FE-5.1: 파이프라인 설정 + 최적화 실행

## Step 1: Preflight & Context

- **Detected Stack:** frontend (Next.js + Vitest + React Testing Library)
- **Story:** FE-5.1 — 파이프라인 설정 + 최적화 실행
- **Test Framework:** Vitest + React Testing Library (기존 패턴 준수)
- **AC 수:** 7개 (AC-1 ~ AC-7)
- **생성 모드:** AI Generation (명확한 AC 기반)

## Step 2: Generation Mode

- **선택:** AI Generation
- **사유:** AC가 명확하고 표준 CRUD/폼/폴링 패턴이므로 AI 생성 적합

## Step 3: Test Strategy

| AC | 시나리오 | 우선순위 | 레벨 | 테스트 수 |
|----|---------|---------|------|----------|
| AC-1 | 실험/Suite/M2 baseline 선택 + 경로 자동 채움 | P0 | Component | 7 |
| AC-2 | 노드별 동적 설정 폼 (아코디언+체크박스+모듈+파라미터) | P0 | Component | 6 |
| AC-3 | 평가 메트릭 + 기준 메트릭 선택 | P1 | Component | 4 |
| AC-4 | 자동 추천 + 비교 대상 요약 | P1 | Component | 4 |
| AC-5 | 필수 경로 3개 입력 | P1 | Component | 3 |
| AC-6 | 최적화 시작 + 입력 검증 | P0 | Component | 7 |
| AC-7 | 폴링 + Trial 진행 차트 | P0 | Component | 8 |
| 엣지 | config 실패, step 라벨, hybrid 캡션, empty state | P2 | Component | 4 |
| **합계** | | | | **43** |

## Step 4: Test Generation (RED Phase)

### 산출물
- **파일:** `web/__tests__/acceptance/fe-5.1.test.tsx`
- **테스트 수:** 44개 (43 시나리오 + 1 step 라벨 통합 테스트)
- **상태:** RED (전체 실패) -- 최적화 페이지가 PageHeader만 있는 빈 상태

### TDD RED Phase 확인
- 실행 결과: 44 failed (44)
- 실패 사유: 최적화 페이지에 combobox, checkbox, button 등 UI 요소가 아직 존재하지 않음
- 구현 시작 후 GREEN으로 전환 예정

### FE-4.2 교훈 반영 사항
| 교훈 | 반영 |
|------|------|
| within() 스코프로 label-value 쌍 검증 | within() 활용 (AC-7 ProgressBar, MetricCard 등) |
| toBeInTheDocument() 사용 | 전체 테스트에서 toBeInTheDocument() 사용 |
| OR 정규식 최소화 | 정확한 한글 텍스트 매칭 우선, 정규식은 불가피한 경우만 |
| 폴링 중 탭 전환 엣지 | AC-7 네트워크 에러 내성 테스트 포함 |

### 패턴 준수 사항
- `createOptimizationFetchMock` 팩토리 패턴 (FE-4.2의 createRedteamFetchMock 패턴)
- `apiSuccessResponse` / `apiErrorResponse` 헬퍼 재사용
- `getFetchCalls` / `getFetchBody` 헬퍼 재사용
- `setupFullSelection` 공통 셋업 함수
- describe 블록 AC 단위 구조화
- recharts LineChart mock 추가
- pollingSequence 패턴으로 폴링 시나리오 제어

### 구현 체크리스트 (Dev 참조용)

- [ ] Task 1: M3 타입 정의 수정 (`web/lib/types/m3.ts`)
- [ ] Task 2: M3 API 함수 타입 강화 (`web/lib/api/m3.ts`)
- [ ] Task 3: m3Store 생성 (`web/lib/store/m3Store.ts`)
- [ ] Task 4: useOptimizationPoller 훅 타입 강화
- [ ] Task 5: PipelineConfigForm 컴포넌트 구현
- [ ] Task 6: TrialProgressChart 컴포넌트 구현
- [ ] Task 7: OptimizationRunner 컴포넌트 구현
- [ ] Task 8: 페이지 통합 (`web/app/optimization/page.tsx`)
- [ ] Task 9: m3ConfigUtils 유틸리티
