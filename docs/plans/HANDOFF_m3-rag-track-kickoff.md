---
artifact_contract: "ce-handoff/v1"
created_at: "2026-09-03T06:21:34Z"
title: "M3 RAG 트랙 착수 — §13 LLM 트랙 구현 완료 뒤, RAG 판의 '이전 대비 나쁜 결과' 규명과 100조합 계획"
summary: "09-03: PLAN §13(검색 축·기본 반복·탐색 계획 제안기·UI) 4단계 구현·실물 검증 완료, 사용자 결정 여러 건 반영(기본 반복 0, 상한 없음, 모델 luna·5.4-mini, 지시 최소 단위+자동 조절, 운영 페르소나 출처). 3커밋으로 커밋 완료(HEAD 3cc0381, 미push 8커밋). 다음은 RAG 트랙."
keywords: ["m3", "kolas", "rag-track", "autorag", "section13", "retrieval-miss", "search-plan", "uncommitted"]
cwd: "/Users/bhahn/MyProject/agent-reliability-framework"
resume_focus: "RAG 트랙 진행 — 먼저 push 여부 확인, 그다음 RAG 판이 M2보다 나빴던 원인(기준 구성 번역본 검증)과 RAG 100조합 계획"
repository: "agent-reliability-framework"
repo_root_sha: "ec3e5189010b27b3327ada83cebcd2f8ba4fcf79"
branch: "feat/kolas-perf-metrics"
head: "384b360"
---
# M3 RAG 트랙 착수 (2026-09-03 세션 인계)

**먼저 읽을 것**: 메모리 `m3-redesign-settled`(끝의 "09-03" 문단들)·`one-item-at-a-time`. `docs/plans/PLAN_m3-kolas-redesign.md`
§4(두 트랙 표)·§12 "RAG 판 미니 스모크"·"전제 7 확인 결과" 상자·§13(오늘 구현·실측 기록이 각 "손댈 곳"에 붙어 있음),
`docs/plans/PLAN_m3-kolas-stage4.md`(RAG 판 설계·함정), stage5 §RAG(source_measurement_id). 이전 인계 `/tmp/compound-engineering-501/ce-handoff/agent-reliability-framework-ec3e5189/m3-section13-implement.md`(tmp라
사라질 수 있음)의 "함정" 절은 그대로 유효 — 핵심은 아래 함정 절에 옮겨 적었다.

## 현재 상태 (사실)

- 브랜치 `feat/kolas-perf-metrics`, HEAD `3cc0381`. 오늘 작업은 **3커밋으로 커밋 완료**(54c1e16 백엔드·test-agent / b80eca6 웹 / 3cc0381 문서), **미push 8커밋**(65fbd02…3cc0381). 오늘 바뀐 파일 목록(참고):
  새 파일: `modules/m3/retrieval_miss.py`, `core/adapters/chunk_counter.py`, `scripts/m3_retrieval_hit_sim.py`, `web/components/m3/Hint.tsx`,
  테스트 2개. 수정: `app/api/v1/m3.py`, `core/tasks/m3_tasks.py`, `core/adapters/test_agent_client.py`, `modules/m3/{llm_track,llm_track_runner,
  schemas,variant_suggester}.py`, `test-agent/app/{main,models,rag_engine}.py`, web(page.tsx·TrialResultsTable·types·variantExpansion·rag/page.tsx),
  PLAN·매뉴얼. **전체 품질 게이트 실행함**: ruff 17건(alembic 등 기존)·black 1파일(test_policy_refusal, 기존)·pytest 183 실패(원본 HEAD를
  워크트리에 꺼내 돌린 결과와 목록이 완전히 동일 — Streamlit 화면·구 RAGAS 등 기존 실패). 즉 회귀 없음. push는 사용자 미결.
- 컨테이너: 전부 기동. test-agent는 오늘 **3번 재빌드**(top_k configure·/status에 chunk_size·chunk_overlap·document_paths·
  bootstrap_system_prompt 노출) — 운영 구성 복구 확인(luna·none·strict·top_k 5·chunk 500·청크 34·페르소나 sha 8a7d3798c498).
  worker·worker-eval은 재시작됨(오늘 코드). api·web은 자동 리로드.
- DB(`tips_arf2`) 판: **사용자가 판 기록을 정리해 2건만 남음** — 보안 `0146c699`(3조합, 재검토 확정 +100%), RED팀 `cbee24c8`
  (7조합 전부 100/100, best 0, **재검토 미시작** — M2 실패 2건이 다 통과했으니 재검토 확정하면 +100%). 오늘 돌린 사고 과정 판
  (c962d85e 7조합, d1eb4cbc 36조합 개선도 90.9% 확정)과 RAG 판 3건(42e18fd7·b3e4fd68·6c7e19f6)은 **삭제됨**(api 로그 DELETE).
  수치는 PLAN §12·§13에 기록돼 있어 증적으로는 남는다. `m3_llm_trials` 고아 행 0.
- M2 RAG 축 측정: `10b9f051`(kolas-500-RAG, completed, 전문가 실패 9/100).

## 오늘 확정된 것 (재논의 금지 — 근거는 PLAN §13 각 "구현·실측" 문단)

1. §13 4단계 전부 구현·실물 검증: test-agent top_k → LLM 트랙 `retrieval_settings`(쌍 목록)·`baseline_repeats`·chunk 변경 시만 재인덱싱 → 제안기
   = 규칙(검색 누락) + LLM(조문 있음 실패) + 계획 조립 → UI 자동 채움·조합 표 기준 줄. 실물: 사고 과정 M2 누락 8건이 top_k 8에서 6건,
   chunk 1000에서 8건 통과; 36조합 판 best k10·c2000·high 실패 1(순 +10). chunk 2000×k≥10은 "문서 통째"(검색 없음 천장)임을 해석 시 주의.
2. `baseline_repeats` **기본값 0**(필요한 축에서 2회 이상). 조합 수 **상한 없음**(목표 100 안내 + 예상 소요 시간 표시), 서버는 0개만 거부.
3. 화면 후보 모델 **luna·5.4-mini만**, 3번은 모델 체크 목록(effort는 none 자동), 조합 표 effort 열은 값이 갈릴 때만. 5.6-sol은 재검토
   추천기와 같은 모델이라 제외, 5.5는 정책 거부 사고, 5.2는 느림. Claude 후보 추가는 test-agent에 Anthropic 경로가 필요한 별도 작업(보류).
4. 제안 지시는 **최소 단위(한 지시 = 규칙 하나, 3~8개)**로 내고 제안받은 지시는 **자동 채택**, 기본 프롬프트 변형은 수동 버튼으로만(09-02 ③ 유지).
   예상 조합이 100을 넘으면 **자동 조절**: verbosity 축 제거 → 지시를 근거 건수 순으로 보류(`adopted=false`, 화면 '보류'). 사고 과정 495→77.
5. 운영 페르소나 출처 = test-agent 기동 시 S3 원본(`/status.bootstrap_system_prompt`), 판 도는 중 변형 프롬프트가 섞이던 사고 해결.
6. RAG 판에는 기준 검색 설정(top_k·chunk) 줄을 붙이지 않는다(조합 API가 track=rag면 None). 설명 문구는 ⓘ 툴팁/접기, 화면 폭 max-w-6xl.

## RAG 트랙 — 지금 있는 것

- 구현(stage4·5 완료, 09-01): `modules/m3/rag_track_data.py`(시나리오→qa, 약관→corpus), `core/tasks/m3_tasks.py` `rag_optimize`(:1313,
  setup: 문서→corpus/qa 업로드→run 생성 track=rag→`service.build_combination_requests`(:557)로 8노드 조합 전개→chain)·`run_rag_combination`
  (:1402, AutoRAG 실행→답변 추출→`judge_answers`→저장)·finalize는 `finalize_llm` 재사용, `core/autorag_cli.py`(토큰 표 등록 래퍼),
  `core/adapters/autorag_adapter.py`, API `POST /optimization/rag/start`(`RAGTrackStartRequest`: dataset_id·pipeline·source_measurement_id·
  documents_dir), UI `web/app/optimization/rag/page.tsx`(PipelineConfigForm 재사용, FlipReviewPanel 연결됨, RunHistoryPanel track=rag).
- 실측(PLAN §12): 조합당 74.3초(100건), 변별 확인(vectordb 9/10 vs bm25 10/10 — 10건 스모크). **본 판 결과는 개선도 −22.2%·−33.3%
  미충족**(뒤집힘 16건 양방향, 퇴행 순반영). 기준 구성 번역본 = vectordb top_k5 + prompt_maker fstring(페르소나) + generator luna.
- RAG 판은 §13 계획 제안·기본 반복·검색 축 개념이 **없다**(LLM 트랙 전용). 검색 누락 규칙 `retrieval_miss.classify_retrieval`은 축 무관
  (RAG 축 시나리오 80/100이 조문 참조 있음)이라 RAG 축 M2 실패 9건의 갈래 판별에 그대로 쓸 수 있다.

## RAG 판 제안기 (2026-09-03 오후, 미커밋)

PLAN §14. LLM 트랙처럼 RAG 판도 "실패 사례에서 제안 받기"로 8노드 폼이 자동으로 채워진다. 새 파일
`modules/m3/rag_plan_suggester.py`·`tests/unit/modules/test_m3_rag_plan_suggester.py`·`tests/unit/modules/m3/test_m3_service_combinations.py`,
수정 `app/api/v1/m3.py`(실패 모으기 헬퍼 공용화 + `POST /optimization/rag/suggest`)·`core/tasks/m3_tasks.py`(`expand_parameter_grid`)·
`modules/m3/service.py`(retrieval 같은 모듈 여러 줄 수정)·`modules/m3/schemas.py`·web(rag/page.tsx·api·types)·PLAN §14.
사용자 결정 4건은 PLAN §14에. 실물 호출 3회(52초, 조합 30→48) 확인, 화면 자동 채움 확인. **판은 안 돌렸다.**
함정: 중간 노드가 있으면 기준 구성(vectordb 단독)이 판에 못 들어간다(빌더 hybrid 강제) — 안내 문구로만 알린다.
첫 판 a4c78710에서 잡은 것 3건(PLAN §14 실물): 5.4-mini 토큰 표 등록(`autorag_adapter.py`), chat_fstring 제안 제외,
AutoRAG 실패 원인은 stdout에 찍힘 → `run_cli_or_raise`가 stdout·stderr 꼬리를 메시지에 붙임. 토큰 표 목록은 `core/autorag_models.py`
한 곳(어댑터·CLI 래퍼 공유). 재실행 판 25034abd: mini 92 · luna 90/93 (같은 구성 두 번이 ±3건 흔들림 — RAG 판에도 기본 반복 필요).
워커 재시작함(07:25). RAG 판 2건은 사용자가 UI에서 삭제(수치는 PLAN §14). 판 삭제 API가 로컬 `m3_rag/trial_*/<run_id>`·
`autorag/<run_id>`도 지운다(`core/autorag_workdir.py`), `m3_rag/`는 gitignore. 커밋 aa8c6b1·c90e87e·0300941·+1(삭제 정리).

오후 추가(커밋 e935133·a9a5f39·379bc42·+1): RAG 조합 표에 노드 열, 채점 로그 id, 느린 모듈(LLM 호출) 표시·가중치(실측:
query_decompose +4·rankgpt +40·refine +38초, 기준 138초), 보조 노드 기본 모델 luna 통일. 실측 판 4개(db476fa3·39bc7191·
6e2aef5d·3a70ce57)는 DB에 남아 있음(삭제는 사용자 결정, 삭제 API가 로컬 산출물도 지움).

## RAG 트랙 — 열린 질문 (다음 세션이 정할 것, 순서는 제안)

1. **왜 RAG 판 best가 M2보다 나쁜가.** AutoRAG 생성 경로는 test-agent 운영과 다르다(도구 미장착, fstring 템플릿, top_k·청크 규칙이
   같은지 미검증). "기준 구성 번역본"이 M2 기준(test-agent 운영)과 같은 답을 내는지부터 확인해야 개선도의 '이전'이 성립한다.
   삭제된 판의 뒤집힘 목록은 없으니 짧은 판(기준 구성 1조합 × 100건)을 다시 돌려 M2 판정과 대조하는 것이 첫 실측.
2. **RAG 100조합 공식.** 8노드×모듈×파라미터 전개는 UI(PipelineConfigForm)가 정하며 §12/§13 같은 채우기 규칙이 없다. 조합당 74초라
   100조합 ≈ 2시간. 근거 강한 축(검색 모듈·top_k·청크?)부터 채우는 규칙을 RAG용으로 정할지, §13 제안기를 RAG 축에 확장할지 결정.
3. 기본 반복(같은 날 기준선)·기준 줄을 RAG 판에도 둘지 — 지금은 없음(오늘은 LLM 판만).
4. 후속 정리(§11 끝): 구 RAGAS 흐름 삭제(KOLAS 경로 검증 후), `m3_llm_trials` 이름(RAG 공용).
5. 시작 전: 미push 8커밋 push 여부 — 사용자 결정.

## 함정

이전 인계 함정 전부 유효(판 도는 중 /configure·재기동 금지, 120초 제한, revoke 중단, DB명 tips_arf2, run id≠task id, 호스트 python 3.9라
검사는 `docker compose exec -T api …`, test-agent 검사는 `docker compose run --rm --no-deps -v "$PWD/test-agent:/app" test-agent python -m pytest tests -q`).
오늘 추가:
- RAG 판 `project_dir`는 상대 이름(S3 키), CLI는 `python -m core.autorag_cli` 래퍼(토큰 표), PYTHONPATH 주입(stage4 함정).
- test-agent는 빌드 복사본 — 코드 바꾸면 `docker compose up -d --build test-agent`(12초, 판 없을 때만). 재기동하면 bootstrap이 운영 구성 복구.
- 제안기 LLM 판정은 호출마다 다르다(034를 한 번은 reasoning, 한 번은 instruction). 검색 누락 규칙만 결정적.
- `tests/unit/app/test_m3_routes.py` 실패 2건은 원본에도 있던 기존 실패. `test-agent` `test_status_before_configure`도 환경(.env 모델명).
- 브라우저 자동화에서 select 직후 ref 클릭이 안 먹는 일이 잦다 — 좌표 클릭으로.

## 스킬

설계 논의는 한 항목씩·쉬운 말(15세)·비유. 코드 변경 전 계획 발표·승인(CLAUDE.md). 구현은 TDD(superpowers), 버그는 systematic-debugging,
커밋은 ce-commit. 인계 갱신은 ce-handoff.
