# 인계 — M1 6단계(준비 회차) 이어 하기

2026-09-04 세션 종료 시점. 브랜치 `feat/m1-stage1-kolas-profiles`(feat/kolas-perf-metrics에서 분기, 커밋 41개, **미push**).

## 지금 상태
- §13 1~5단계 완료(프로필 4종 → 업로드 → 회차 생성 → 전문가 판정 → 시스템 판정·F1). 계획서 `PLAN_m1-stage1~5.md`.
- 6단계(준비 회차) 진행 중. 실측으로 코드·지시문을 다듬었고, **판정용 회차 10개**(축마다 2개, 지시문 해시 `3a94ca83`)가 템플릿 "KOLAS 은행 상담원"(id `b70c6f1c…`)에 만들어져 있다. 옛 해시 회차도 목록에 남아 있다(삭제 기능 없음, 회차 표의 "지시문" 열로 구분).
- 기본 템플릿(역량진단·상담·학습멘토)은 지웠고 compose 기동 명령에서 시드 호출을 뺐다. 템플릿은 "KOLAS 은행 상담원" 하나.

## 다음 세션에서 할 일 (순서)
1. **전문가 판정**: 브라우저 `http://localhost:3000/data-generation` → "시나리오 회차" 탭(실험 선택 불필요) → 회차 카드에서 템플릿 "KOLAS 은행 상담원" → 지시문 열 `3a94ca83`인 회차를 열어 카드마다 PASS/FAIL. 10건이 끝나면 잠기고 시스템 판정이 자동으로 돌아 F1이 뜬다.
   - 09-04 저녁 추가: 판정 목록 머리줄의 **추천 판정 받기**(gpt-5.6-sol, 수십 초)로 카드마다 추천 판정·이유·근거가 보이고, **추천대로 전건 승인**으로 한 번에 넣을 수 있다. 추천은 항목 `recommendation`에 남으니 F1을 볼 때 "추천을 그대로 승인한 회차"인지 `recommendation.verdict == expert_verdict` 비율로 가려 본다. 설계 `SPEC_m1-round-recommend.md`.
2. 판정이 쌓이면 회차별 `agreement`(F1·fail_recall·reason_mismatch)를 모아 판정 문장(가이드라인 `시나리오 판정` 행)·지시문을 다듬는다. 고치면 파일을 다시 올린다(해시 바뀜).
3. 남은 미결: 조건 조합 억지 짝은 전문가 FAIL로 거르기로 했으니 FAIL 비율을 본 뒤 재검토. 프로필·회차 카드의 템플릿 선택을 하나로 합칠지(사용자에게 제안만 해 둠).
4. 그 뒤 7단계(풀에서 축별 100건 CSV 확정·내려받기), 8단계(해시 고정 후 인증 회차 100회).

## 운영 메모
- 태스크 코드를 바꾸면 `docker compose restart worker worker-eval` 둘 다. api는 uvicorn `--reload`라 재시작 불필요(재시작해도 이제 템플릿이 안 지워진다).
- 회차 생성·판정은 `generation` 큐 → worker-eval. 1-1 실측: 건당 1.2~4.5ms(콜드 프로세스 포함). 튀는 값이 나오면 회차 `timing`(deps·prep·llm·convert·save)을 본다.
- 전체 게이트 기준: 백엔드 pytest 실패 183건(브로커·DB 의존, 기준과 동일), 프론트 vitest 39건. 목록 비교 방법은 PLAN_m1-stage3 Task 6.
- 호스트 python은 3.9라 JSON에 제어 문자가 있으면 `json.loads(..., strict=False)`.
