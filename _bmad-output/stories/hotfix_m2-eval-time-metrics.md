# Hotfix: M2 자동 평가 시간 계측 분리 보정

Status: ready-for-dev

## Story

운영자로서,
자동 평가 화면의 "평가 처리 시간"과 "건당 평가 처리 시간"이 실제 로컬 처리 시간만 반영되길 원한다.
그래야 Agent 응답 대기 시간 때문에 시스템 처리 시간이 과대 표시되지 않고, 수치를 믿고 해석할 수 있다.

## Scope

- `system_time_ms`에서 Agent 응답 수집 시간을 제외한다
- 필요 시 `agent_time_ms`를 별도 필드로 노출한다
- 프런트 라벨/도움말을 실제 계산식과 일치시킨다
- 관련 단위 테스트와 프런트 회귀 테스트를 추가/수정한다

## Acceptance Criteria

- `system_time_ms`는 로컬 처리 시간만 의미한다
- 자동 평가 결과에 Agent 응답 시간과 RAGAS 평가 시간이 구분되어 표현된다
- 프런트 도움말이 실제 계산과 일치한다
- 관련 regression test가 추가된다
