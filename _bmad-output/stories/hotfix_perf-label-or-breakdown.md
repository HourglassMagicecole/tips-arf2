# Hotfix: 평가 시간 표시 정밀도 개선

## 문제
전문가 평가에서 수집한 `actual_response`를 자동 평가가 재사용하면, 평가 단계의 로컬 처리 시간이 매우 작아질 수 있다.
현재 UI는 `시스템 처리 시간`을 정수 `ms`로, `건당 처리 시간`을 소수점 첫째 자리 `ms`로 반올림해 표시하므로 작은 값이 `0ms`처럼 보인다.

## 변경 범위

### 프론트엔드
- `frontend/pages/3_test_evaluation.py`
  - 작은 시간 값을 `0ms`로 뭉개지지 않도록 가변 정밀도 포맷 추가
  - `ms`가 1 미만이면 `us` 단위로 표시
  - 성능 metric 라벨/도움말을 현재 의미(평가 로컬 처리 시간)에 맞게 조정

### 테스트
- 프론트엔드 회귀 테스트 추가

## AC
- AC-1: 작은 평가 로컬 처리 시간이 `0ms` 대신 정밀한 값으로 표시된다
- AC-2: 건당 시간도 같은 방식으로 정밀하게 표시된다
- AC-3: 성능 metric 도움말이 Agent 시간 제외 의미를 명확히 설명한다

## 검증 계획
- 경량 검증: 변경 파일 `ruff check`, 관련 단위 테스트
- 전체 품질 게이트:
  - `black .`
  - `ruff check .`
  - `pytest --cov=app --cov=core --cov=modules --cov-report=term-missing`
