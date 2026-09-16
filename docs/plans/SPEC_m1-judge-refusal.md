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

---

## M2·M3 확장 (2026-09-16 오후, 같은 원리)

### M2 (단위: 항목)
- 러너 `ScoringRun.judge_one`이 항목별 `EvaluationError`를 잡아 `system_verdict=None`·`refused=<오류>`로 돌려주고 계속. 창(시간)은 그대로 닫힌다.
- 서비스: 거부 항목은 `raw_result_json={assertions, refused:true, error}`. 거부가 남으면 측정 상태 **`scoring_partial`**(Loss 미산출·이전 Loss 비움·보고서 잠김, 건별 대조는 볼 수 있음). 없으면 `completed`.
- 재채점 = 기존 `POST /measurements/{id}/score`. 상태가 `scoring_partial`이면 **판정 없는 항목만** 돈다(새 ScoringRun이라 `begin()`·`_first_interval`은 새로 잡힘).
- 시간(09-16 결정): 재채점 항목의 건별 시간은 재실행 값으로 덮어쓴다. 머리·꼬리(startup/teardown/overhead_llm)는 **두 실행의 합**. 실행별 검산(Σ건별+머리+꼬리)은 `kolas_run_measured` 로그가 실행마다 남긴다(`refused` 필드 추가). 첫 실행에서 거부된 창의 시간은 덮어써서 DB 합계에서 빠진다 — 그만큼 두 실행 합보다 작다.
- 추천(`/recommend`): 항목별 try/except로 `recommendation={verdict:null, refused:true, error, model}` 저장. 재추천 대상에 거부 항목 포함. 화면은 "추천 거부" 배지, 전체 저장 대상에서 제외.
- 화면: 표 채점 열 "거부 남음", 채점 탭 경고 "채점기가 N건을 거부했습니다" + 버튼 "거부된 N건 다시 채점". 요약 응답에 `refused` 건수.
- 로컬 재현(09-16): 임시 raise로 100건 중 97 거부 → 3건 저장·scoring_partial → 범위 줄여 재채점 → 97건만 돌고 통과 건 시각 유지·꼬리 합산 확인 → 원복 후 실제 채점기로 94건 재채점 → completed·Loss 0.02.

### M3 (단위: 조합)
- 채점기 거부는 `judge_answers`가 `OptimizationError(KOLAS_LLM_JUDGE_FAILED)`로 감싸 조합 실패 행으로 남는다(error_message에 원문 cyber_policy 포함). 체인은 계속. 이미 그렇게 동작하고 있었다.
- 재실행 = `POST /m3/optimization/{id}/rerun-failed`: 실패 행만 같은 `combo_config`·`combo_index`로 트랙별 조합 태스크 체인 + `finalize_llm`(best·평균 시간 재계산). 판 상태 running으로. 진행 중·재검토 시작된 판·llm/rag 아닌 판·실패 없음은 거절.
- `save_llm_trial`이 같은 combo_index의 이전 행을 지우고 새 결과로 바꾼다(행이 둘이면 best·평균이 같은 조합을 두 번 센다). 재실행 시간은 재실행 값(09-15 결정). 고정 계획 해시 불변.
- 화면: 판 기록 상세에 "실패 조합 N개 다시 실행" 버튼(실패 0 또는 재검토 시작이면 숨김).
- 로컬 재현(09-16): RAG 판 72cf3680 조합 2를 SQL로 failed 처리 → 버튼 → 조합 2만 113초 재실행 → 행 1개로 교체 → finalize 평균 91.6→88.1초.

### 테스트
- `tests/unit/modules/test_kolas_runner_scoring.py::TestJudgeRefusal`, `test_kolas_service.py::TestScoringRefusal`(부분 상태·재채점 필터·머리꼬리 합산)
- `tests/unit/core/test_m3_rag_tasks.py::TestBuildRerunChain`, `tests/unit/app/test_m3_routes.py::TestRerunFailedRoute`
