# Hotfix: 전문가 평가 actual_response 자동 평가 재사용

## 문제
전문가 평가 탭과 자동 평가 탭이 같은 TestCase에 대해 각각 `test-agent /chat`를 다시 호출한다.
이 때문에 비교 대시보드에서 동일 질문이라도 서로 다른 실제 응답을 비교할 수 있어 결과 신뢰성이 떨어진다.

## 변경 범위

### 백엔드
- `modules/m2/schemas.py`
  - `SingleCaseEvaluationRequest.actual_response` 선택 필드 추가
- `app/api/v1/m2.py`
  - 단건 평가 엔드포인트가 선택 `actual_response`를 evaluator로 전달
- `modules/m2/evaluator.py`
  - `actual_response`가 요청에 포함되면 `/chat` 재호출 없이 그 값을 평가에 사용

### 프론트엔드
- `frontend/pages/3_test_evaluation.py`
  - 전문가 평가 결과를 `suite_id`와 함께 저장
  - 자동 평가 실행 시 같은 `suite_id`의 전문가 평가 결과가 있으면 `actual_response`를 요청에 포함

### 테스트
- 요청 스키마 테스트
- evaluator 단위 테스트
- 전문가 평가 페이지 회귀 테스트

## AC
- AC-1: 같은 TestSuite에 대해 자동 평가는 전문가 평가에서 수집한 `actual_response`를 우선 재사용한다
- AC-2: `actual_response`가 없는 기존 경로는 계속 `/chat`를 호출한다
- AC-3: 비교 대시보드는 동일 실제 응답 기준으로 비교된다

## 검증 계획
- 경량 검증: 변경 파일 `ruff check`, 관련 단위 테스트
- 전체 품질 게이트:
  - `black .`
  - `ruff check .`
  - `pytest --cov=app --cov=core --cov=modules --cov-report=term-missing`
