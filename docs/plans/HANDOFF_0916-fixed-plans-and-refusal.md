# 인계 — 09-15~16: 사전 테스트 피드백 대응, M3 고정 계획, 채점기 거부 처리(M1 완료 · M2/M3 다음)

> 다음 세션이 이 문서만 읽고 이어갈 수 있게 쓴다. 코드·커밋에 있는 것은 반복하지 않고 결정·상태·다음 할 일을 적는다.
> 이전 인계: HANDOFF_0915-server-and-cyber-policy.md (서버 운영 절차 §2는 그대로 유효)

## 1. 지금 상태

| 항목 | 상태 |
|---|---|
| 브랜치 | feat/m1-stage1-kolas-profiles. main(6812461)에 09-16 오전 병합·push 완료. 그 뒤 **47266d9(M1 거부 처리) 1커밋이 main보다 앞서 있고 미push** |
| 서버 211.233.205.131 | 09-16 09:53 KST에 main 6812461 반영(고정 계획·해석·결과 CSV). **47266d9는 미반영**. 사전 테스트 진행 중 |
| 로컬 | 스모크 자료 남아 있음: 데이터셋 smoke-RAG(d60f526c)·smoke-프롬프트(0e69f426), 측정 e56199c6(RAG, Loss 0.05)·4f756ebc(프롬프트, 0.03), 판 72cf3680(3조합)·9d11be43(RAG 115조합)·d69edb0b(LLM 100조합). 지우려면 화면에서 |
| 로컬 워커 | 47266d9 코드로 재시작돼 있음 |

## 2. 09-15~16에 끝낸 것 (전부 커밋)

1. **M1 결과 CSV**(cb53dd0) — `GET /m1/templates/{id}/results?kind=timing|agreement`. 시각 4개는 새 회차부터. 양성=PASS.
2. **M1·M2 프롬프트 축 해석**(c743fa0·aee15d4) — 기준서 CSV는 평가 업체와 공유된 파일이라 안 고치고 코드에 붙임
   (`modules/m1/rounds.py` PERSONA_VERDICT_NOTES, `modules/m2/kolas_rubrics.py` PERSONA_INTERPRETATIONS). 서버 100건 재채점 12→0 불일치.
   **사전 테스트의 "전문가 판정"은 M1 210건·M2 100건 모두 LLM 추천(sol)과 100% 동일** — F1·Loss는 추천기 vs 채점기 일치도였다.
3. **M3 고정 계획**(0c1a1d8, SPEC_m3-fixed-plans.md) — 축별 조합을 `seed-data/m3/fixed_plans/{track}/{축}.json`으로 고정, 화면은 [고정 계획 불러오기]만.
   RAG 115조합(검색 4모듈×top_k 5×청크 3×모델 2 + 반복 3), LLM 4축 각 100조합(지시 5개 부분집합 31 + 기본 × verbosity 3 + 반복 4).
   RAG 트랙에 청크 크기·기본 반복 손잡이 추가. **RAG 판이 M2보다 나빴던 원인 = passage_filter가 정답 조문을 버린 것**(기준선 문제 아님, SPEC §결정 5).
   로컬 전체 판: RAG 9d11be43 개선도 75%(12→3)·71.8초/조합, LLM 프롬프트 d69edb0b 63.6%(11→4)·50.9초. 재검토 18건 전부 PASS 확인.
4. **M1 채점기 거부 처리**(47266d9, SPEC_m1-judge-refusal.md) — 아래 §3.

## 3. 채점기 거부(OpenAI cyber_policy) — 알아낸 것과 M1 구현

- 09-16 서버: 보안 6회차 sql-injection 항목(입력 **1,684자**)이 11:31~12:18 KST 7번 거부, 12:35 같은 입력으로 통과. 24h 다른 거부 0건.
  → 09-15 입력 축소는 정상 적용됨. **공격 질의 내용 자체가 걸리면 코드로 못 막는다.** 근본 대책 Trusted Access for Cyber(미신청).
- 사용자 결정: 성공분 저장 + LLM 오류분만 **버튼**으로 재실행(자동 재시도 X — 필터가 풀리는 데 수십 분). 추천 불가 항목은 전문가가 직접 판정.
- M1 구현: `_async_run_judge`가 항목별 `EvaluationError`를 잡아 `system_detail={source:'refused'}`, 회차 locked+error "채점기 거부 N건", 재실행은 판정 없는 항목만.
  추천은 `recommendation={verdict:null, refused:true}`. 화면 배지·"거부된 N건 다시 채점". 로컬 재현(임시 raise) 2단계 통과.

## 4. (09-16 오후 완료) M2·M3 거부 처리 — 구현·로컬 재현 끝, 상세는 SPEC_m1-judge-refusal.md 'M2·M3 확장' 절

아래 설계 메모는 그대로 두되, 실제 구현은 SPEC을 본다. 달라진 점: M2 재채점은 새 API 없이 같은 `/score`가 `scoring_partial`이면 판정 없는 항목만 돈다.
머리·꼬리는 두 실행 합산(사용자 결정). M3는 거부가 이미 조합 실패로 흡수돼 있었고, 재실행 API `/rerun-failed` + `save_llm_trial` 행 교체 + 화면 버튼만 추가했다.
서버 반영은 47266d9와 함께 아직이다(§4-그 밖의 미결 2번 절차 그대로).

### (원래 설계 메모) M2·M3 거부 처리 (같은 원리)

### M2 (단위: 항목)
- 지금: `KolasService.score_measurement`(kolas_service.py:748)가 100건을 돌며 `runner.judge_one`(kolas_runner.py:~340)이 `judge.grade`를 부른다.
  예외가 나면 `kolas_tasks._mark_failed`(:143)가 측정을 `failed`로. 재시작은 상태를 awaiting_verdict로 되돌려 100건 전부 재채점.
- 만들 것: (a) judge_one에서 `EvaluationError`를 잡아 그 항목을 `system_verdict=null`+`raw_result_json={refused:true, error}`로 저장하고 계속.
  (b) 끝에 거부가 남으면 측정 상태를 새 값(예: `scoring_partial`)으로 두고 Loss는 계산하지 않음(100건 전부 판정돼야 산출). 화면에 "거부 N건" + 버튼.
  (c) 버튼 = `POST /measurements/{id}/score`가 **거부 항목만** 채점하는 별도 실행. **시간 측정 주의**: 건별 창(`_boundary`·`_first_interval`)이
  이전 실행과 이어지지 않으므로 별도 실행의 첫 항목 창은 새로 `begin()`해야 하고, 측정 전체 시간(total_ms=received~succeeded)은
  두 실행의 합으로 적을지 첫 실행 값만 둘지 정해야 한다(09-15 결정: 별도 실행 + `_first_interval` 보정 필수). 재채점 결과 검산식(total=건별 합+머리+꼬리)이 깨지지 않게.
  (d) 추천(`/recommend`)은 이미 항목별 gather이나 하나 실패 시 전체 실패 — M1처럼 항목별 try/except로 `refused` 저장.
- 테스트 자리: tests/unit/modules/test_kolas_runner_scoring.py, test_kolas_service.py.

### M3 (단위: 조합)
- 지금: `run_llm_combination`/`run_rag_combination`이 `OptimizationError`를 잡아 `save_llm_trial(status="failed", error_message)`로 남기고 체인은 계속(m3_tasks.py:~1180).
  best 선정(`_best_trial`, :983)은 completed만 본다. 즉 "실패 조합은 결과에서 빠진다"까지는 이미 됨.
  단 채점기 `EvaluationError`가 `OptimizationError`로 감싸지는지 확인 필요(감싸지지 않으면 태스크 예외 → celery retry 3회 뒤 체인 중단 가능).
- 만들 것: (a) 채점기 거부를 조합 실패로 확실히 흡수(`except (OptimizationError, EvaluationError)`), error_message에 'cyber_policy' 표기.
  (b) 판 화면에 "실패 조합 N개 다시 실행" 버튼 → 실패한 combo_index들만 같은 combo_config로 재실행하는 태스크(체인) + 끝나면 finalize 재계산(best·avg_trial_seconds·meets_speed_target).
  재실행 조합의 시간은 재실행 값을 쓴다(09-15 결정). 고정 계획 해시는 그대로 유지.
- 테스트 자리: tests/unit/core/test_m3_rag_tasks.py, tests/unit/modules/test_m3_service.py.

### 그 밖의 미결
1. **LLM 4축 지시문 20개 검토**(SPEC_m3-fixed-plans.md §5, 내 초안). 고치면 해시가 바뀌므로 서버 재반영 필요.
2. **47266d9 서버 반영**: push → main 병합(--no-ff) → §2 두 줄. 진행 중 작업 확인은 아래 명령.
3. **Trusted Access for Cyber 신청**(https://chatgpt.com/cyber).
4. 서버에서 RAG 고정 계획 판 1회(115조합 ~2.5h) → 서버 데이터로 개선도 5% 확인. 서버 RAG 판 004ebbbf는 09-16 08:49 재검토 완료됨(업체).
5. 템플릿 없을 때 프로필 올리기 버튼 안내 없음(피드백 후보).

## 5. 명령 모음 (세션은 운영 서버 읽기·쓰기를 못 하니 사용자가 `!`로 실행)

```bash
# 진행 중 작업 확인 (M3 running / M2 미완료 / M1 생성·채점 중 / 워커 active)
ssh -i ~/.ssh/id_ed25519 root@211.233.205.131 'cd /opt/tips-arf2 && docker compose -f docker-compose.prod.yml --env-file .env.prod exec -T postgres psql -U tips_arf2 -d tips_arf2 -tA -c "select left(id::text,8),track,status from optimization_runs where status not in ('"'"'completed'"'"','"'"'failed'"'"');" -c "select left(id::text,8),status,verdict_completed from kolas_measurements where status<>'"'"'completed'"'"';" -c "select axis,round_no,status from scenario_rounds where status in ('"'"'generating'"'"','"'"'locked'"'"');"' ; ssh -i ~/.ssh/id_ed25519 root@211.233.205.131 'cd /opt/tips-arf2 && docker compose -f docker-compose.prod.yml --env-file .env.prod exec -T worker celery -A core.tasks.celery_app inspect active 2>/dev/null | grep -v "^$"'
# 반영 (로컬 → 서버 전송, 서버 빌드·재기동; web 1~2분 끊김)
git archive --format=tar main | ssh -i ~/.ssh/id_ed25519 root@211.233.205.131 'tar -x -C /opt/tips-arf2'
ssh -i ~/.ssh/id_ed25519 root@211.233.205.131 'cd /opt/tips-arf2 && docker compose -f docker-compose.prod.yml --env-file .env.prod build api worker worker-eval web 2>&1 | tail -3 && docker compose -f docker-compose.prod.yml --env-file .env.prod up -d 2>&1 | tail -6'
```

## 6. 함정 (이번에 걸린 것)
- 서버 **호스트는 KST, DB·컨테이너 로그는 UTC**. 업체가 보내는 시각은 KST. DB 시각 비교 시 9시간.
- `bash -s < script.sh`로 서버 스크립트를 돌릴 때 `docker compose exec -T …`·`logs`가 **stdin(스크립트 본문)을 삼킨다** → `< /dev/null` 필수.
- macOS에 `timeout` 없음. 대기는 `python3 -c "import time; time.sleep(N)"`.
- API 경로에 한글 축 이름은 `urllib.parse.quote` 필수(야간 LLM 판이 이걸로 죽었다).
- 로컬 pytest·ruff·black은 호스트에 없다 → `docker compose exec -T api python -m pytest …`. 기준: 184 failed·5 errors(옛 자산), web vitest 34 failed.
- 판 스크립트를 세션 밖에서 돌리려면 `docker compose exec -d api python …`(detached). 세션 background bash는 10분 상한.
- 로컬 채점기 거부 재현: `core/adapters/kolas_judge.py grade()`에 특정 scenario_id면 `raise EvaluationError` 임시 삽입 → 워커 재시작 → 확인 → `git checkout -- core/adapters/kolas_judge.py` → 재시작. 커밋 금지.
