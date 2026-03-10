# Hotfix: M2 자동 평가 배치화 + RED팀 빠른 실행 개선

Status: ready-for-dev

## Story

운영자로서,
M2 자동 평가와 RED팀 보안 테스트를 더 빠르고 예측 가능하게 실행하고 싶다.
그래야 테스트 케이스 수가 늘어도 오래 멈춘 것처럼 보이지 않고, 필요한 범위만 빠르게 검증할 수 있다.

## 배경

현재 자동 평가는 프론트엔드가 TestCase 수만큼 `/evaluate/case`를 순차 호출한다. 그 결과 케이스 수만큼 Agent 호출과 RAGAS 평가가 반복되어 체감 시간이 크게 늘어난다.

현재 RED팀 보안 테스트는 Promptfoo `generate`와 `eval`을 워커에서 순차 실행한다. 실행 자체는 비동기지만, UI 기본 선택이 넓고 진행률도 `testing` 한 단계로만 보여서 오래 걸리는 동안 사용자가 상태를 파악하기 어렵다.

## Acceptance Criteria

- **AC-1**: 자동 평가 탭은 더 이상 `/evaluate/case` 순차 루프에 의존하지 않고, 비동기 배치 평가 1회 제출 + 상태 폴링으로 실행된다
- **AC-2**: 비동기 자동 평가 백엔드는 TestSuite를 한 번 로딩한 뒤 Agent 응답을 배치로 수집하고, RAGAS 평가를 건별 반복이 아닌 배치 실행으로 처리한다
- **AC-3**: 자동 평가 작업 상태는 최소 `loading_suite`, `calling_agent`, `evaluating`, `saving` 단계를 구분해 UI에 전달한다
- **AC-4**: RED팀 UI는 빠른 실행에 적합한 프리셋 또는 기본 선택 축소를 제공해, 사용자가 의도치 않게 전체 플러그인을 한 번에 돌리지 않도록 한다
- **AC-5**: RED팀 비동기 진행률은 최소 `generating`, `evaluating`, `saving` 단계를 구분해 표시한다
- **AC-6**: 관련 회귀 테스트가 추가되어 자동 평가 배치 경로와 RED팀 빠른 실행 UX가 검증된다

## Tasks / Subtasks

- [ ] Task 1: 자동 평가 비동기 API/클라이언트 연결 정리 (AC: #1, #3)
  - [ ] 1.1 `frontend/api_client.py`에 비동기 자동 평가 호출 메서드 추가
  - [ ] 1.2 `frontend/pages/3_test_evaluation.py`에서 `/evaluate/case` 순차 루프를 비동기 제출 + 폴링 기반으로 교체
  - [ ] 1.3 자동 평가 완료 시 결과를 session_state에 적재하는 경로를 배치 결과 기준으로 정리

- [ ] Task 2: M2 배치 평가 서비스 구현 (AC: #2, #3)
  - [ ] 2.1 `modules/m2/evaluator.py`에 Agent 응답을 제한된 동시성으로 수집하는 배치 평가 경로 추가
  - [ ] 2.2 TestSuite/S3 로딩을 1회만 수행하고, 수집한 실제 응답으로 RAGAS 배치 평가를 수행
  - [ ] 2.3 진행률 콜백 또는 상태 메타데이터를 통해 `loading_suite`/`calling_agent`/`evaluating`/`saving` 단계 반영

- [ ] Task 3: 비동기 평가 태스크/라우트 보강 (AC: #1, #2, #3)
  - [ ] 3.1 `app/api/v1/m2.py` 비동기 평가 엔드포인트가 실제 Agent URL을 받도록 정리
  - [ ] 3.2 `core/tasks/m2_tasks.py`가 배치 평가 결과를 저장하고 프론트엔드가 사용할 결과 payload를 반환하도록 수정
  - [ ] 3.3 필요 시 `modules/m2/schemas.py` 비동기 평가 요청/응답 필드 보강

- [ ] Task 4: RED팀 빠른 실행 UX 개선 (AC: #4, #5)
  - [ ] 4.1 `frontend/pages/3_test_evaluation.py`에 빠른 실행 기준 프리셋 또는 축소된 기본 선택 반영
  - [ ] 4.2 RED팀 실행 요약 문구를 실제 예상 범위에 맞게 조정
  - [ ] 4.3 RED팀 진행률을 `generating`/`evaluating`/`saving` 단계로 구분 표시

- [ ] Task 5: Promptfoo 진행률 단계 세분화 (AC: #5)
  - [ ] 5.1 `core/adapters/promptfoo_adapter.py` 또는 `core/tasks/m2_tasks.py`에서 generate/eval 구간을 구분 가능한 구조로 정리
  - [ ] 5.2 기존 RED팀 결과 파싱과 저장 로직 회귀가 없는지 확인

- [ ] Task 6: 회귀 테스트 추가 및 scoped quality check (AC: #6)
  - [ ] 6.1 자동 평가 비동기 경로 단위/인수 테스트 추가 또는 수정
  - [ ] 6.2 RED팀 프리셋/진행률 관련 프론트엔드/태스크 테스트 추가 또는 수정
  - [ ] 6.3 변경 파일 `ruff check` 및 관련 `pytest` 실행

## Dev Notes

### 핵심 병목

- `frontend/pages/3_test_evaluation.py` 자동 평가 탭은 케이스 수만큼 `/evaluate/case`를 순차 호출한다
- `modules/m2/evaluator.py` 단건 평가는 매 요청마다 Agent 호출 + RAGAS 1건 평가를 수행한다
- `app/api/v1/m2.py`의 `/evaluate/async`는 존재하지만 현재 프런트에서 사용하지 않으며, 실제 Agent 응답을 반영하는 배치 평가 경로도 부족하다
- `core/tasks/m2_tasks.py` RED팀 진행률은 현재 `testing` 한 단계로만 노출된다

### 변경 대상 후보 파일

- `frontend/pages/3_test_evaluation.py`
- `frontend/api_client.py`
- `app/api/v1/m2.py`
- `modules/m2/evaluator.py`
- `modules/m2/schemas.py`
- `core/tasks/m2_tasks.py`
- `core/adapters/promptfoo_adapter.py`
- 관련 테스트 파일

### 아키텍처 메모

- 외부 라이브러리 직접 import는 계속 `core/adapters/`에만 둔다
- 비즈니스 로직은 `modules/m2/`에 유지하고, Celery task는 orchestration만 담당한다
- 대용량 결과는 가능하면 S3 artifact 저장을 유지하되, UI가 필요한 최소 데이터만 폴링 결과로 사용할 수 있게 설계한다

## 검증 계획

- 경량 검증:
  - `ruff check` 변경 파일
  - 관련 단위/인수 테스트
- 필요 시 추가 확인:
  - 자동 평가 비동기 폴링 수동 점검
  - RED팀 빠른 실행 프리셋 수동 점검

## Change Log

| 날짜 | 변경 내용 |
|------|----------|
| 2026-03-10 | HOTFIX_STORY 생성 (ready-for-dev) |
