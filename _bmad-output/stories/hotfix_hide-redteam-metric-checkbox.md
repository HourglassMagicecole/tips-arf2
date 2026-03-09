# Hotfix: 자동 평가 메트릭 체크박스에서 RED Team Security 숨김

## 문제
자동 평가 메트릭 체크박스에 `RED Team Security`가 함께 노출되지만, 실제 보안 테스트는 일반 평가 경로가 아니라 별도 `보안 테스트 (RED팀)` 탭에서 실행된다.
이 때문에 사용자는 체크박스를 선택하면 자동 평가에 포함될 것처럼 오해할 수 있다.

## 변경 범위

### 프론트엔드
- `frontend/pages/3_test_evaluation.py`
  - 자동 평가 메트릭 선택 체크박스에서 `security_redteam` 숨김
  - 보안 테스트 탭과 `/redteam` 실행 흐름은 유지

### 테스트
- `tests/unit/frontend/test_3_test_evaluation_expert.py`
  - 메트릭 선택 UI에 `RED Team Security` 체크박스가 나타나지 않는지 검증
  - 기존 자동 평가 메트릭 선택 UI 회귀 없음 검증

## AC
- AC-1: 자동 평가 메트릭 체크박스에 `RED Team Security`가 나타나지 않는다
- AC-2: `보안 테스트 (RED팀)` 탭과 실행 버튼은 그대로 유지된다
- AC-3: 기존 Retrieval / Generation 메트릭 선택 UI는 유지된다

## 검증 계획
- 경량 검증: 변경 파일 `ruff check`, 관련 프론트 테스트
- 전체 품질 게이트:
  - `black .`
  - `ruff check .`
  - `pytest --cov=app --cov=core --cov=modules --cov-report=term-missing`
