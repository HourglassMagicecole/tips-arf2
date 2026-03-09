# Hotfix: M2 테스트 실행 페이지 성능 지표 0ms 표시

## 문제
M2 테스트 실행 페이지의 `시스템 처리 시간`, `건당 처리 시간`이 반복적으로 `0ms`로 표시된다.
UI 계산식 자체보다는 단건 평가 응답의 `system_time_ms` 계측 범위가 너무 좁아 실제 처리 시간이 누락되는 문제가 의심된다.

## 원인 요약
- 프론트엔드 [3_test_evaluation.py](/Users/bhahn/MyProject/tips-arf2/frontend/pages/3_test_evaluation.py)는 API 응답의 `system_time_ms`를 그대로 합산한다.
- 백엔드 [evaluator.py](/Users/bhahn/MyProject/tips-arf2/modules/m2/evaluator.py)의 `evaluate_single_case()`는 Agent 호출 후에 전체 시간 측정을 시작한다.
- 그래서 Agent 응답 대기 시간이 시스템 처리 시간에서 빠지고, 남은 값이 매우 작아 UI에서 `0ms`로 보일 수 있다.

## 변경 범위

### 백엔드
- `modules/m2/evaluator.py`
  - `evaluate_single_case()`의 전체 시간 측정 시작 위치를 Agent 호출 전으로 이동
  - `system_time_ms`가 단건 평가의 실제 시스템 처리 흐름을 반영하도록 수정

### 테스트
- `tests/unit/modules/test_m2_evaluator.py`
  - Agent 호출 지연이 `system_time_ms`에 반영되는 회귀 테스트 추가

## AC
- AC-1: 단건 평가 응답의 `system_time_ms`가 Agent 호출 대기 시간을 포함해 계산된다
- AC-2: 테스트 실행 페이지 집계용 `system_time_ms` 값이 0으로 고정되지 않는다
- AC-3: 기존 단건 평가 기능과 메트릭 계산에 회귀가 없다

## 검증 계획
- 경량 검증: 변경 파일 `ruff check`, 관련 단위 테스트 실행
- 전체 품질 게이트:
  - `black .`
  - `ruff check .`
  - `pytest --cov=app --cov=core --cov=modules --cov-report=term-missing`
