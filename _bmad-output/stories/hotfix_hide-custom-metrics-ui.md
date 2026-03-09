# Hotfix: 자동 평가 UI에서 보조 메트릭 숨김

## 문제
자동 평가 UI에 `context_f1`, `ndcg`가 함께 노출되면서, 핵심 품질 지표보다 해석이 어려운 보조 메트릭이 먼저 보인다.
현재 목적은 자동 평가 화면을 더 단순하게 유지하는 것이므로, 두 메트릭은 계산은 유지하되 UI에서는 숨기는 편이 적절하다.

## 변경 범위

### 프론트엔드
- `frontend/pages/3_test_evaluation.py`
  - 메트릭 선택 UI에서 `context_f1`, `ndcg` 숨김
  - 자동 평가 결과 차트에서 `context_f1`, `ndcg` 숨김
  - 테스트케이스별 결과 표에서 `F1`, `NDCG` 컬럼 제거

### 테스트
- `tests/unit/frontend/test_3_test_evaluation_expert.py`
  - 선택 UI에서 두 메트릭이 노출되지 않는지 검증
  - 결과 차트와 결과 표에서도 숨겨지는지 검증

## AC
- AC-1: 메트릭 선택 체크박스에 `context_f1`, `ndcg`가 나타나지 않는다
- AC-2: 자동 평가 결과 차트에 `context_f1`, `ndcg`가 나타나지 않는다
- AC-3: 테스트케이스별 결과 표에 `F1`, `NDCG` 컬럼이 나타나지 않는다
- AC-4: 백엔드 계산 로직과 다운로드 데이터는 유지된다

## 검증 계획
- 경량 검증: 변경 파일 `ruff check`, 관련 프론트 테스트
- 전체 품질 게이트:
  - `black .`
  - `ruff check .`
  - `pytest --cov=app --cov=core --cov=modules --cov-report=term-missing`
