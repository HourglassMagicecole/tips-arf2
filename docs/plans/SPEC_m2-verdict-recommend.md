# 설계 — M2 전문가 판정에 LLM 추천 붙이기 (M1 회차 추천과 같은 흐름)

2026-09-07. 사용자 요청: "M2 전문가 판정에서도 M1에서처럼 LLM 추천 기능을." `SPEC_m1-round-recommend.md`의 흐름(추천 받기 → 카드에 미리 눌림 → 다른 것만 고침 → 한 번에 저장)을 M2 측정 판정 화면에 옮긴다.

## 짚어 둔 것 (사용자 결정 A)
M2의 Loss는 전문가 판정 대 시스템 판정의 인증 숫자다. 추천값이 카드에 미리 눌리면 전문가가 그대로 넘기기 쉽고, 그러면 Loss는 사실상 추천 모델(sol) 대 채점 모델(terra) 비교가 된다. 사용자가 이를 알고 **M1과 같은 강도(A)**를 골랐다. 대신 추천을 항목과 증적에 남겨 나중에 "추천과 같은 판정 n/N"을 셀 수 있게 한다.

## 결정
- **모델**: `KOLAS_RECOMMENDER_MODEL` / `KOLAS_RECOMMENDER_EFFORT`(기본 gpt-5.6-sol / medium). 채점기(`KOLAS_GRADER_*`, terra)와 다르게 둔다. 기본값이 있어 .env 변경 없음.
- **재료**: 채점기와 같은 `grading_variables(scenario, response)` + 같은 기준 문장(`kolas_rubrics.resolve`). 채점 프롬프트(promptfoo)가 이미 reason을 돌려주므로 문장을 덧붙이지 않는다. 기준이 여럿이면 채점기와 같은 규칙(하나라도 걸리면 fail), 근거는 걸린 기준의 reason을 " / "로 잇는다. M2엔 FAIL 이유 코드가 없으므로 추천은 verdict·근거뿐.
- **저장**: `kolas_measurement_items.recommendation` JSONB(마이그레이션 1개). `{"verdict": "pass"|"fail", "rationale": str, "model": "gpt-5.6-sol/medium"}`. 측정 `config_json["recommender"] = {"model", "reasoning_effort"}`도 적어 증적에 보조 도구 사용이 남게 한다.
- **API**: `POST /api/v1/kolas/measurements/{id}/recommend` → `{"recommended": n, "remaining": m}`.
  - 수집이 끝난 측정만(`collected`/`scoring`/`completed` 중 응답이 있는 항목). 도는 중(`collecting`/`scoring`)이면 `require_not_running`이 거른다.
  - 대상 = 응답이 있고, 전문가 판정이 없고, 추천도 없는 항목. **한 번에 최대 10건**(순서대로)만 처리하고 남은 수를 돌려준다. 화면이 0이 될 때까지 반복해서 부른다 — Celery·상태값·폴링 없이 진행률이 보이고 중간에 끊겨도 거기까지 남는다.
  - 동기, `asyncio.to_thread(judge.grade)` 세마포어 5. 파싱 실패는 그 건만 건너뛴다(추천 비움, 다음 호출에서 다시 대상이 된다 → 무한 반복을 막으려 응답 `failed` 수도 돌려주고 화면은 `recommended == 0`이면 멈춘다).
  - 건별로 바로 저장.
- **화면** (`KolasVerdictPanel`): 머리줄에 **추천 판정 받기**(미판정·미추천 항목이 있을 때, 누르는 동안 "추천 생성 중… k/N"). 카드 버튼의 눌린 모양 = 저장된 판정, 없으면 추천값; 도장(✓/✗)은 저장된 판정에만. 카드마다 추천이 있으면 보라색 한 줄 `추천: fail · <근거>`(판정 뒤에도 남긴다). **이 페이지의** 미판정 카드가 전부 추천값을 가지면 **추천대로 저장** 버튼 — 그 카드들을 눌린 값으로 순서대로 기존 판정 API에 저장(20건 페이지 단위, 100건이면 5번). 채점은 지금처럼 채점 탭.
- **응답 스키마**: `ReviewItem.recommendation: dict | None`. 시스템 판정은 지금처럼 내려주지 않는다.

## 안 하는 것
- 자동 추천(목록 열 때) — 비용. 추천과 같은 판정 비율 표시 — M1과 같은 사용자 결정.
- 페이지 밖 항목의 추천 — API는 측정 전체를 대상으로 하므로 화면 페이지와 무관하다.

## 검사
- `tests/unit/modules/test_kolas_service.py`: 대상 고르기(판정된 것·추천된 것·응답 없는 것 제외, 10건 상한), 저장.
- `tests/unit/app/test_kolas_api.py`(있으면 그 파일에): judge 대역으로 pass/fail 저장·남은 수, 도는 측정 거부.
- `web/__tests__/acceptance/kolas.test.tsx`: 버튼 노출, 추천 표시, "추천대로 저장"이 미판정 수만큼 판정 API를 부름.
- 구현·검사 완료(09-07 밤): 서비스·API 테스트 5건, 화면 테스트 2건. 마이그레이션 `b7c8d9e0f1a2` 적용.
- 실행은 api 컨테이너 pytest, web 컨테이너 vitest(인계 메모). 워커 코드는 안 건드리므로 재시작 불필요.
