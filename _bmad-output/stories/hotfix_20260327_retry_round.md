# Hotfix: M1/M2 성능 평가 라운드 재시도 기능

- **ID**: hotfix_20260327_retry_round
- **Severity**: P1
- **Route**: Lightweight
- **Created**: 2026-03-27

## 문제

M1/M2 성능 평가에서 라운드 실행 후 재시도할 방법이 없음.
- M2: 자동 평가 실패 시 에러 메시지는 표시되지만 재시도 버튼 없음
- M1: 에러 메시지 표시조차 없고 재시도 불가

## 요구사항

1. **M1/M2 공통**: 현재 라운드에 "재시도" 버튼 추가
   - 실패/성공 무관하게 현재 라운드에서 항상 사용 가능
   - 재시도 시 해당 라운드 기록을 overwrite (새 결과가 이전 결과 대체)
2. **M1 추가**: 생성/벤치마크 실패 시 에러 메시지 UI 표시

## 수정 대상

| 파일 | 변경 내용 |
|------|----------|
| `web/lib/store/m2PerfStore.ts` | 라운드 재시도 액션 추가 (상태 초기화 + overwrite) |
| `web/components/m2/M2PerfEvaluationTab.tsx` | 재시도 버튼 UI + 핸들러 |
| `web/lib/store/m1PerfStore.ts` | 라운드 재시도 액션 + 에러 상태 추가 |
| `web/components/m1/PerfEvaluationTab.tsx` | 재시도 버튼 UI + 에러 표시 + 핸들러 |

## AC (Acceptance Criteria)

- [x] AC-1: M2 성능 평가에서 현재 라운드 완료(성공/실패) 후 "재시도" 버튼이 표시된다
- [x] AC-2: M2 재시도 클릭 시 해당 라운드 상태가 초기화되고 자동 평가가 다시 실행된다
- [x] AC-3: M2 재시도 완료 시 roundHistory에서 해당 라운드 기록이 overwrite된다
- [x] AC-4: M1 성능 평가에서 현재 라운드 완료(성공/실패) 후 "재시도" 버튼이 표시된다
- [x] AC-5: M1 재시도 클릭 시 해당 라운드 상태가 초기화되고 생성+벤치마크가 다시 실행된다
- [x] AC-6: M1 재시도 완료 시 roundHistory에서 해당 라운드 기록이 overwrite된다
- [x] AC-7: M1 생성/벤치마크 실패 시 에러 메시지가 UI에 표시된다

## Regression Test

- 재시도 없이 정상 라운드 진행 시 기존 동작 유지 확인
- 재시도 후 다음 라운드 진행 시 라운드 번호 정상 증가 확인
- 재시도 후 measurements 배열에서 해당 라운드 데이터가 교체(overwrite)되었는지 확인

## Dev Agent Record

### Implementation Notes
- **m2PerfStore.ts**: `retryRound()` 액션 추가. 현재 라운드의 roundExpertResults/roundAutoSnapshot/autoEvalStatus 등을 idle로 초기화하고, roundHistory/measurements에서 해당 라운드 데이터를 filter로 제거.
- **M2PerfEvaluationTab.tsx**: `autoEvalStatus === "done"` 또는 `autoError` 상태일 때 "재시도" 버튼(data-testid="m2-retry-round-btn") 표시. 클릭 시 retryRound() 후 collectResponses() 재실행.
- **m1PerfStore.ts**: `retryRound()` 액션 추가 + `errorMessage: string | null` 상태 추가. 재시도 시 roundTestCases/roundSpeed/roundBenchmarkResult/benchmarkDone/errorMessage를 초기화하고 measurements/roundHistory에서 해당 라운드 제거.
- **PerfEvaluationTab.tsx**: 에러 발생 시 errorMessage를 설정하여 UI에 빨간 배너로 표시(data-testid="m1-error-message"). 에러 상태 및 벤치마크 완료 시 "재시도" 버튼 표시. 클릭 시 retryRound() 후 generateMutation 재실행.

### File List
| 파일 | 변경 |
|------|------|
| web/lib/store/m2PerfStore.ts | modified — retryRound() 액션 추가 |
| web/components/m2/M2PerfEvaluationTab.tsx | modified — 재시도 버튼 UI + 핸들러 |
| web/lib/store/m1PerfStore.ts | modified — retryRound() 액션 + errorMessage 상태 추가 |
| web/components/m1/PerfEvaluationTab.tsx | modified — 재시도 버튼 UI + 에러 메시지 표시 + 핸들러 |
| web/__tests__/acceptance/hotfix-retry-round.test.ts | new — Regression 테스트 (9건) |

### Quality Gate
- Regression test: 9/9 통과
- 기존 M1/M2 성능 평가 테스트(fe-9.1, fe-9.2): 94/94 통과
- 전체 스위트에서 기존 실패 외 신규 실패 없음
- TypeScript 체크: 기존 에러만 존재, 신규 에러 없음

### Change Log
- 2026-03-27: M1/M2 성능 평가 라운드 재시도 기능 구현 + 에러 메시지 UI 표시 (hotfix)

## Status
review

## Lifecycle Log

### HOTFIX_USER_VERIFY — 2026-03-27 15:58
- Approved — 사용자 확인 완료. M1 TestSuite 중복 및 M2 EvaluationRun 중복 문제 추가 수정 포함.


### HOTFIX_IMPL — 2026-03-27 14:50
- done — M1/M2 재시도 구현. Regression 9/9 통과, 기존 fe-9.1/9.2 94/94 통과.


### BUG_TRIAGE — 2026-03-27 14:42
- P1 분류, Lightweight 경로 선택. M1/M2 성능 평가 라운드 재시도 기능.

### HOTFIX_IMPL — 2026-03-27
- 4개 파일 수정, 1개 테스트 파일 신규 생성
- 모든 AC 충족, regression 테스트 통과
