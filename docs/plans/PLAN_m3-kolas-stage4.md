# M3 KOLAS 4단계 (RAG 트랙 KOLAS 판 신설) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: superpowers:executing-plans. Steps use checkbox 문법.

**Goal:** RAG 축의 KOLAS 판 경로를 새로 만든다 — KOLAS 시나리오·약관으로 qa/corpus를 만들고, 조합마다 AutoRAG 실행 → 생성 답변을 terra로 채점 → 통과율로 best 선발.

**Architecture:** LLM 트랙과 대칭. 조합은 chain 직렬(공유 project_dir 충돌 회피 — 병렬화는 project_dir 격리 확인 후), 결과는 `M3LlmTrialRecord` 재사용(트랙 구분은 run.track), finalize는 `m3.finalize_llm` 그대로 재사용. **구 RAGAS 흐름은 이번에 건드리지 않는다** (사용자 결정 2026-09-01: 신설만, 삭제는 검증 후 별도 정리).

**Out of scope:** 구 RAGAS 흐름 삭제, RAG 판 UI(기존 PipelineConfigForm 연결), 뒤집힘 재검토(5단계).

## Global Constraints

- pandas·autorag import는 `autorag_adapter.py`에서만 (fatal_implications #1); modules/는 순수 파이썬
- qa.parquet의 **qid는 KolasScenario의 DB UUID** — AutoRAG가 비UUID qid를 무작위 UUID로 바꾼다 (`autorag_adapter.py:1204-1208`)
- qa 행 순서 = scenario_id 정렬 순서 — 생성 답변과 시나리오의 대응은 순서로 잇고 길이를 검증한다
- retrieval_gt는 근사(문서 내 최유사 청크 1개) — 조합 랭킹은 terra 통과율이므로 검색 지표는 참고용 (PLAN_m3-kolas-redesign.md 전제 7 상자)
- 나머지는 stage2·3과 동일 (경량 검사, 기준선 비교, 컨테이너 실행)

---

### Task A: 데이터 준비 — 시나리오→qa, 약관→corpus

**Files:** Create `modules/m3/rag_track_data.py`, Test `tests/unit/modules/test_m3_rag_track_data.py`; Modify `core/tasks/task_db_helpers.py`(`load_kolas_scenarios_flat`에 `row_id`·`source_document` 추가), `core/adapters/autorag_adapter.py`(parquet 직렬화·업로드 헬퍼)

**Interfaces:**
- `build_corpus_rows(documents: dict[str, str], chunk_size=500, chunk_overlap=50) -> list[dict]` — {doc_id: "파일명#i", contents} (어댑터 `_chunk_texts`와 같은 규칙의 순수 재구현)
- `build_qa_rows(scenarios: list[dict], corpus_rows: list[dict]) -> list[dict]` — {qid(=row_id), query, retrieval_gt: [[doc_id]], generation_gt: [expected]}; retrieval_gt는 source_document 청크 중 context 최유사(difflib), 정렬은 scenario_id
- `AutoRAGAdapter.upload_kolas_rag_data(qa_rows, corpus_rows, *, prefix) -> (qa_s3_path, corpus_s3_path)` — pandas parquet 직렬화 + storage_adapter.upload

- [ ] A1 테스트(청킹 경계·최유사 청크 선택·정렬·qid=row_id) → A2 실패 확인 → A3 구현 → A4 통과·경량 검사 → A5 커밋

### Task B: 채점 공용화 — judge_answers 추출

**Files:** Modify `modules/m3/llm_track_runner.py`, Test 기존 runner 테스트 회귀 + 추출 함수 직접 테스트 추가

**Interfaces:** `judge_answers(scenarios, answers, *, judge_factory, resolve_assertion, judge_concurrency=10) -> tuple[int, int, list[dict]]` — run_candidate의 채점 블록을 함수로 추출, run_candidate는 이를 호출 (동작 불변)

- [ ] B1 추출 → B2 기존 4건 + 신규 길이 불일치 에러 테스트 통과 → B3 커밋

### Task C: Celery 경로 + 라우트

**Files:** Modify `core/tasks/m3_tasks.py`(`m3.rag_optimize`, `m3.run_rag_combination`), `modules/m3/schemas.py`(`RAGTrackStartRequest`), `app/api/v1/m3.py`(`POST /optimization/rag/start`), Test `tests/unit/core/test_m3_rag_tasks.py`(등록·chain·finalize 재사용), 라우트 테스트

**Interfaces:**
- `m3.rag_optimize(config_json: dict, experiment_id: str)` — config = {dataset_id, documents_dir(기본 `/app/seed-data/kolas/documents`), pipeline: PipelineConfigRequest 직렬화}. setup(asyncio.run 1회): 시나리오 로드 → corpus/qa 빌드·업로드 → run 생성(track="rag", category="RAG", config_json 박제: pipeline+데이터 경로+grader) → `service.build_combination_requests`로 조합 전개(qa/corpus 경로 주입) → `chain(run_rag_combination.si(...)…, finalize_llm.si(run_id))`
- `m3.run_rag_combination(optimization_run_id, combo_json, combo_index)` — run_single_combination(AutoRAG) → 첫 trial의 project_dir/local_trial_id로 `extract_trial_evaluation_batch` → 시나리오 로드(정렬 순서) → `judge_answers` → `save_llm_trial`(duration=received~succeeded). 실패 시 실패 행 저장 후 체인 유지 (LLM 트랙과 동일)
- finalize는 **`m3.finalize_llm` 재사용** (트랙 무관: trials→best(pass_count)→속도 판정)

- [ ] C1 테스트 → C2 실패 확인 → C3 구현 → C4 통과·회귀·경량 검사 → C5 커밋

### Task D: AutoRAG에 gpt-5.6 계열 토큰 등록

**Files:** Modify `core/adapters/autorag_adapter.py`(모듈 import 시 `MAX_TOKEN_DICT`에 gpt-5.6-luna/terra·gpt-5.4-nano 등록, try 가드), Test 등록 확인

- [ ] D1 테스트 → D2 구현(전제 7 실측의 패치를 어댑터 책임으로) → D3 커밋

### Task E: 실물 미니 스모크 (조합 2 × RAG 시나리오 10)

- [ ] E1 기준 구성 번역본(vectordb+페르소나 fstring+luna) vs 변형 1개(예: bm25)로 `rag_optimize` 구성 요소를 동기 직접 실행(시나리오 10건 축소) — trial 2행·통과율 차이·config_json 박제·조합당 시간 확인
- [ ] E2 결과를 PLAN_m3-kolas-redesign.md 전제 상자에 기록, 커밋

## 비고

- 기준 구성 번역본은 코드가 아니라 **구성값**이다 — 스모크에서 쓰는 JSON을 `seed-data/kolas/m3-rag-baseline-config.json`으로 저장해 UI·절차서가 참조하게 한다.
- `M3LlmTrialRecord`를 RAG 판에도 재사용한다 — 이름의 "llm"은 부정확해졌지만 필드가 그대로 맞는다. ponytail: 이름 정리는 구 RAGAS 흐름 삭제 정리 때 함께.
