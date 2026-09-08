# 설계 — 회차 전문가 판정에 LLM 추천 붙이기 (M3 뒤집힘 재검토와 같은 방식)

2026-09-04. 6단계(준비 회차) 전문가 판정을 빠르게 하려고, M3 `FlipReviewPanel`의 "추천 판정 받기 → 추천대로 전건 승인"을 M1 회차 판정 목록에 옮긴다.

## 결정
- **추천 모델은 채점기와 다르게 둔다.** 채점기는 gpt-5.6-terra(`KOLAS_GRADER_MODEL`), 추천은 M3와 같은 설정값 `M3_REVIEW_RECOMMENDER_MODEL`(기본 gpt-5.6-sol, medium)을 그대로 쓴다. 같은 모델을 쓰면 F1이 "같은 모델끼리 비교"가 되어 의미가 없어진다.
- **추천은 저장한다.** 새로 고침해도 남고, 나중에 "추천을 그대로 승인한 회차"인지 알 수 있어야 F1을 해석할 수 있다.
- **전건 승인은 화면에서 기존 판정 API를 순서대로 부른다.** 백엔드에 승인 API를 따로 만들지 않는다(M3와 같음).
- 추천은 시스템 판정과 **같은 재료**(`judge_material`: 질의·검토본·맥락·기대 답·축 판정 문장·이유 목록)를 본다. 채점기 어댑터 `KolasJudge`를 모델만 바꿔 재사용한다. 채점 문장 끝에 "그 뒤에 왜 그런지 한 문장을 덧붙인다"를 더해 근거를 받는다.

## 저장
`scenario_round_items.recommendation` JSONB 열 하나(마이그레이션 1개).
```
{"verdict": "pass"|"fail", "reason": <fail_reasons 중 하나, pass면 null>, "rationale": <LLM 원문 한 문장>, "model": "gpt-5.6-sol/medium"}
```
`RoundItem` 스키마에 `recommendation: dict | None = None`.

## API
`POST /api/v1/m1/rounds/{round_id}/recommend` → `RoundResponse`
- 회차 상태가 `generated`일 때만. 아니면 400 `ROUND_NOT_RECOMMENDABLE`.
- 대상: 전문가 판정이 없고 추천도 없는 항목. 대상이 없으면 그대로 회차를 돌려준다.
- 동기 호출. `asyncio.to_thread(judge.grade, …)`를 세마포어 5로 병렬. 10건에 수십 초(M3와 같은 결정, 문제 되면 Celery로).
- 건별로 바로 저장(도중에 죽어도 거기까지 남는다). 응답 파싱 실패는 그 건만 건너뛰고 나머지는 저장한다(`recommendation` 비움).
- `reason`은 `normalize_reason`으로 목록에 맞춘다. fail인데 목록에 없으면 "기타".

서비스(`RoundService`): `recommend_inputs(round_id)`(상태 검사+항목), `set_recommendation(round_id, seq, rec)`.

## 화면 (`RoundVerdictList`)
- 머리줄에 버튼 두 개. 잠긴 회차엔 안 보인다.
  - **추천 판정 받기**: 미판정·미추천 항목이 있을 때. 누르는 동안 "추천 생성 중… (수십 초)".
  - **추천대로 전건 승인**: 미판정인데 추천이 있는 항목이 있을 때. 항목 순서대로 `recordRoundVerdict`(fail이면 추천 reason). 마지막 응답으로 목록을 갱신하고, 잠기면 시스템 판정 태스크 폴링(`onChanged`가 이미 처리).
- 카드마다 추천이 있으면 판정 줄 위에 보라색 한 줄: `추천: fail · <이유> · <근거>`. 판정이 끝난 카드에도 남겨 둔다(추천과 사람 판정이 다른지 보려고).
- FAIL 버튼을 열 때 이유 선택의 기본값을 추천 reason으로 채운다.

## 테스트
- `tests/unit/modules/test_m1_round_service.py`: `recommend_inputs` 상태 검사, `set_recommendation` 저장.
- `tests/unit/app/test_m1_round_api.py`: 추천 라우트 — judge 대역으로 pass/fail 저장, 이미 판정된 항목은 건너뜀, 잠긴 회차 400.
- `web/__tests__/components/RoundVerdictList.test.tsx`: 버튼 노출 조건, 추천 표시, 전건 승인이 미판정 항목 수만큼 판정 API를 부름.

## 안 하는 것
- 추천을 자동으로 돌리기(목록을 열 때). 비용 때문에 버튼으로만.
- 회차 표에 "추천 승인 회차" 표시. 필요하면 `recommendation.verdict == expert_verdict` 비율로 뒤에 붙인다.

## 2026-09-07 추가 — 추천값을 카드에 미리 누르고 "시스템 채점"으로 마무리

사용자 요청: "추천 판정 받기"를 누르면 카드마다 PASS/FAIL이 추천값으로 눌려 있고, 다르게 보는 카드만
고친 뒤 "시스템 채점"을 누르면 채점으로 넘어가게.

- 화면만 바뀐다(`RoundVerdictList.tsx`). 서버·API·잠금 규칙은 그대로다.
- 카드 버튼의 눌린 모양 = 저장된 판정, 없으면 추천값. 도장(✓ pass·✗ fail)은 저장된 판정에만 붙는다 —
  눌려 있어도 도장이 없으면 아직 저장 전이다. 카드 버튼을 누르면 지금처럼 바로 저장된다.
- "추천대로 전건 승인" 버튼을 **"시스템 채점"**으로 바꾼다. 미판정 카드가 전부 추천값을 가질 때만 보이고,
  누르면 미판정 카드를 눌려 있는 값으로 순서대로 저장한다. 10건이 차면 기존대로 잠기고 시스템 판정이 돈다.
- F1 옆 "추천과 같은 판정 n/10" 표시는 사용자 결정으로 넣지 않는다. 추천은 항목에 저장되어 있으니 필요하면
  나중에 계산한다.
