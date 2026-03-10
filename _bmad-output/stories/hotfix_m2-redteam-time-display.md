# Hotfix: RED팀 단계별 시간 표시 보강

Status: ready-for-dev

## Story

운영자로서,
RED팀 보안 테스트 결과에서 전체 실행 시간뿐 아니라 테스트 생성 시간과 Agent 평가 시간을 나눠 보고 싶다.
그래야 어떤 단계에서 시간이 오래 걸리는지 쉽게 이해하고, 자동 평가 화면과도 비슷한 방식으로 결과를 해석할 수 있다.

## Scope

- `RedTeamResponse`에 `generate_time_ms`, `evaluate_time_ms`를 추가한다
- RED팀 실행에서 generate/evaluate 단계 시간을 각각 계측한다
- 기존 `execution_time_ms`는 전체 실행 시간으로 유지한다
- Streamlit RED팀 결과 카드에 총 시간, 생성 시간, 평가 시간을 표시한다
- 관련 단위 테스트와 인수/프런트 회귀 테스트를 추가 또는 수정한다

## Acceptance Criteria

- RED팀 결과에 전체 실행 시간, 테스트 생성 시간, Agent 평가 시간이 함께 포함된다
- `generate_time_ms + evaluate_time_ms`가 전체 시간 해석에 도움이 되도록 UI에 별도 노출된다
- 기존 총 테스트/통과/실패 요약은 유지된다
- 관련 regression test가 추가된다
