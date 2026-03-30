# Hotfix: M2 pass/fail 판정 기준 변경 (4개 메트릭 평균 ≥ 0.7)

- **ID**: hotfix_20260327_metric_avg
- **Severity**: P1
- **Route**: Lightweight
- **Created**: 2026-03-27

## 문제

M2 자동 평가의 pass/fail 판정이 "선택된 모든 메트릭이 0.5 이상"이라서, 답변이 맞는데도 하나의 메트릭이 낮으면 Fail이 됨. 메트릭 선택도 가변적이어서 결과 일관성이 떨어짐.

## 요구사항

1. **pass/fail 판정 변경**: 4개 메트릭(context_precision, context_recall, answer_relevancy, faithfulness) 평균 ≥ 0.7이면 Pass
2. **메트릭 선택 고정**: M2/M3에서 4개 메트릭을 항상 전부 사용 (선택/해제 UI 제거 또는 비활성화)

## 수정 대상

| 파일 | 변경 내용 |
|------|----------|
| `modules/m2/evaluator.py` | pass_status 판정 로직: all >= 0.5 → 평균 >= 0.7 |
| M2 프론트엔드 (메트릭 선택 UI) | 4개 메트릭 고정, 선택 UI 제거/비활성화 |
| M3 관련 (필요 시) | 메트릭 선택 고정 확인 |

## AC (Acceptance Criteria)

- [x] AC-1: M2 자동 평가에서 pass_status가 4개 메트릭 평균 ≥ 0.7으로 판정된다
- [x] AC-2: 개별 메트릭이 0.5 미만이어도 평균이 0.7 이상이면 Pass
- [x] AC-3: 4개 메트릭이 고정되어 선택/해제할 수 없다
- [x] AC-4: 기존 테스트에서 regression 없음

## Tasks

- [x] evaluator.py `_build_case_results()` pass_status 로직 변경 (all >= 0.5 → 평균 >= 0.7)
- [x] evaluator.py `evaluate_single_case()` pass_status 로직 변경
- [x] M2 프론트엔드 메트릭 선택 UI → 4개 고정 (disabled checkbox)
- [x] M3 프론트엔드 메트릭 선택 UI → 4개 고정 (multiselect 제거)
- [x] Regression 테스트 7건 작성 (TestPassStatusAverage)
- [x] 기존 테스트 전체 통과 확인

## File List

| 파일 | 변경 유형 |
|------|----------|
| `modules/m2/evaluator.py` | Modified |
| `frontend/pages/1_test_evaluation.py` | Modified |
| `frontend/pages/3_optimization.py` | Modified |
| `tests/unit/modules/test_m2_evaluator.py` | Modified |

## Dev Agent Record

### Implementation Plan
- evaluator.py의 2곳(evaluate_single_case, _build_case_results)에서 `all(v >= 0.5)` → `mean(v) >= 0.7` 변경
- M2 프론트엔드: 메트릭 선택 checkbox를 disabled=True로 4개 고정
- M3 프론트엔드: multiselect를 제거하고 4개 고정 표시

### Completion Notes
- evaluator.py 2곳 pass_status 로직 일관 변경 완료
- M2 프론트엔드: 메트릭 선택 UI를 고정 checkbox(disabled)로 변경, info 메시지 추가
- M3 프론트엔드: multiselect 제거, 고정 4개 표시, objective_metrics도 4개 고정
- 테스트 7건 추가 (build_case_results 4건 + evaluate_single_case 3건)
- 기존 전체 테스트 regression 없음 (M2 evaluator 50/50, acceptance 124/124, M3 81/81)

## Change Log
- 2026-03-27: pass/fail 판정 로직을 4개 메트릭 평균 ≥ 0.7으로 변경, 메트릭 선택 UI 고정

## Status
review

## Lifecycle Log

### HOTFIX_USER_VERIFY — 2026-03-27 19:05
- Approved — 사용자 확인 완료.


### HOTFIX_IMPL — 2026-03-27 18:17
- done — pass/fail 평균 ≥ 0.7 변경, 메트릭 4개 고정 (M2+M3). 테스트 50/50 통과.


### BUG_TRIAGE — 2026-03-27 18:06
- P1 분류, Lightweight 경로. pass/fail 판정 4개 메트릭 평균 ≥ 0.7로 변경.

### BUG_FIX — 2026-03-27
- Dev 구현 완료. evaluator.py 2곳 + M2/M3 프론트엔드 메트릭 고정 + 테스트 7건 추가.
