# SPEC — M1 채점기 거부(OpenAI cyber_policy) 시 항목만 남기고 계속 (2026-09-16)

## 배경
서버 실측(09-16 11:31~12:35 KST): 보안 6회차 10번(sql-injection, 입력 1,684자)이 시스템 채점에서 7번 거부되다 같은 입력으로 통과.
09-15 입력 축소는 적용돼 있었고(24h 다른 거부 0건), 이번은 공격 질의 내용 자체가 필터에 걸린 것 — 코드로 못 막는다.
지금까지는 항목 하나 거부 → 회차 채점 전체 실패(locked+error) → 다시 누르면 10건 전부 재채점. 추천도 10건 전부 유실.

## 결정 (사용자)
- 성공한 것은 저장하고 LLM 오류로 실패한 것만 나중에 다시 돌린다. 재시도는 자동이 아니라 버튼(필터가 풀리는 데 수십 분).
- 추천 불가 항목은 전문가가 직접 판정하면 된다(추천은 참고일 뿐).
- M2·M3도 같은 원리로 뒤에 이어서(단위: M2 항목, M3 조합). 이 문서는 M1만.

## 동작
- 채점 태스크: 항목별 `EvaluationError`(채점기 호출 실패)를 잡아 `system_detail={source:'refused', error}`만 남기고 다음 항목으로.
  끝에 거부가 남으면 회차는 `locked` 그대로, `error="채점기 거부 N건 (항목 …)"`, agreement 없음. judge_ms는 누적.
- 재실행(`POST /rounds/{id}/judge`): locked 회차는 판정 없는 항목만 채점(통과한 9건 재채점 안 함). judged 회차는 전부 다시(기존 동작).
- 추천 API: 거부된 항목은 `recommendation={verdict:null, refused:true, rationale:'추천 불가 — …'}`로 저장, 다른 항목 추천은 그대로 저장.
  다음 추천 호출은 추천 없는 항목 + refused 항목만 부른다.
- 화면(RoundVerdictList): 잠긴 회차에 "채점기 거부 N건" 경고와 버튼 "거부된 N건 다시 채점". 카드에 "추천 불가" 띠(추천값으로 눌리지 않음,
  시스템 채점 버튼 조건에서 추천 없음으로 취급).

## 테스트
- `test_refused_item_is_marked_and_rejudged_alone`: 거부 1건 → locked·9건 저장 → 재실행 시 1회 호출로 judged.
- RoundVerdictList: 거부 경고·버튼 라벨, 추천 불가 띠·판정 버튼 활성.
