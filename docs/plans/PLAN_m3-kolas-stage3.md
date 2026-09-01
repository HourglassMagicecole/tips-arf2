# M3 KOLAS 3단계 (LLM 트랙 실행 경로) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** LLM 트랙(사고 과정·프롬프트·보안·RED팀 축)의 조합 1건 시험 경로를 끝까지 뚫는다 — 후보 설정 적용 → 축 시나리오 100건 병렬 수집 → terra 병렬 채점 → 결과·시간 저장.

**Architecture:** test-agent를 조합마다 재설정(configure)하며 판 안에서 조합을 **직렬**(Celery chain)로 돌린다 — 조합들이 test-agent 하나의 전역 설정을 공유하기 때문. 수집·채점은 조합 안에서 스레드풀로 병렬. 시간은 조합 task의 received~succeeded(기존 규약). 조합별 결과는 새 ORM 테이블에 건별 저장.

**Tech Stack:** FastAPI, Celery(chain), httpx, ThreadPoolExecutor, SQLAlchemy/Alembic, KolasJudge 재사용.

**Out of scope (3b/4단계로):** ~~변형 제안기 API, UI 화면~~ **3b 완료 (2026-09-01)** —
제안기(`modules/m3/variant_suggester.py` + `POST /llm-track/suggest-variants`, 보안 축 실물
검증: 실패 4건 → 제안 2개 근거 정확) 및 설정 화면(`web/app/optimization/llm/page.tsx`).
남은 것: RAG 트랙 정비(4단계), 뒤집힘 재검토(5단계).

## Global Constraints

- `modules/m3/`: 외부 라이브러리 직접 import 금지(어댑터 경유), 예외는 `OptimizationError`, `modules/m2/` import 금지 — ScenarioSpec 등은 core를 거치거나 자체 스키마로
- `modules/`에서 httpx 직접 사용 금지 — `TestAgentClient` 어댑터 경유 (ADR-005)
- 채점기 모델(gpt-5.6-terra)은 후보 모델로 금지 (자기 채점 금지)
- effort 유효값: gpt-5.6 계열 {none,low,medium,high,xhigh,max}, gpt-5 계열 {minimal,low,medium,high}
- 시간 규약: 조합 task의 received~succeeded (`core.tasks.timing.get_task_runtime_seconds`)
- 경량 검사 후 태스크별 커밋, 커밋 전 전체 스위트는 기준선(177 기존 실패)과 비교해 회귀 0 확인
- pytest·alembic은 `docker compose exec -T api ...`; test-agent 테스트는 `docker compose exec -T test-agent pytest` (컨테이너에 pytest 없으면 호스트 불가 — 이미지 확인 후 필요시 api 컨테이너에서 경로 지정 불가하므로 test-agent 컨테이너 사용)

---

### Task A: test-agent — 조합 적용·병렬 chat

**Files:**
- Modify: `test-agent/app/models.py:13-27` (ConfigureRequest), StatusResponse에 reasoning_effort
- Modify: `test-agent/app/rag_engine.py` (effort 상태화, update 경로 확장, chat 문맥 인자화)
- Modify: `test-agent/app/main.py:81-135` (configure 분기, chat 핸들러 `def`로)
- Test: `test-agent/tests/test_endpoints.py` (기존 파일에 클래스 추가)

**Interfaces:**
- Produces: `POST /configure`가 `reasoning_effort: str | None`을 받고, **s3_document_paths 없이도 model·reasoning_effort·system_prompt·security_mode를 함께 변경**(문서·임베딩 유지). `/status`에 `reasoning_effort` 노출. `/chat`은 동시 요청을 병렬 처리.

- [ ] **A1: 실패하는 테스트** — `test-agent/tests/test_endpoints.py`에 추가:

```python
class TestRuntimeReconfigure:
    """LLM 트랙: 문서 재적재 없이 프롬프트·모델·effort를 갈아끼운다."""

    def test_prompt_only_update_changes_model_and_effort(self, client, configured_agent):
        resp = client.post(
            "/configure",
            json={
                "system_prompt": "새 프롬프트",
                "model": "gpt-5.4-nano",
                "reasoning_effort": "low",
            },
        )
        assert resp.status_code == 200
        status = client.get("/status").json()
        assert status["model"] == "gpt-5.4-nano"
        assert status["reasoning_effort"] == "low"
        assert status["system_prompt"] == "새 프롬프트"
        # 문서·임베딩은 유지된다
        assert status["chunk_count"] > 0


class TestChatConcurrency:
    def test_chat_handler_is_threadpooled(self):
        """async def 핸들러가 블로킹 엔진을 부르면 요청이 직렬화된다 — def여야 한다."""
        import inspect

        from app.main import chat

        assert not inspect.iscoroutinefunction(chat)
```

(기존 conftest의 fixture 이름을 확인해 맞춘다 — `client`/`configured_agent`가 없으면 기존 테스트가 쓰는 fixture로 대체하고, configured 상태는 기존 테스트의 설정 흐름을 재사용한다. OpenAI 호출은 기존 테스트의 mock 방식을 따른다.)

- [ ] **A2: 실패 확인** — `docker compose exec -T test-agent pytest tests/test_endpoints.py -k "RuntimeReconfigure or ChatConcurrency" -v` → FAIL

- [ ] **A3: 구현**

`models.py` — ConfigureRequest에 추가:

```python
    reasoning_effort: str | None = Field(
        default=None,
        description="gpt-5.6: none~max, gpt-5: minimal~high. None이면 모델 기본값",
    )
```

(모델의 `model` 필드는 이미 있음. StatusResponse에 `reasoning_effort: str | None = None` 추가.)

`rag_engine.py`:
1. `__init__`에 `self._reasoning_effort: str = settings.m2_agent_reasoning_effort` 추가, `_generation_kwargs`를 메서드로 바꿔 `self._reasoning_effort` 사용 (설정값 직접 참조 제거)
2. `configure(...)`에 `reasoning_effort: str | None = None` 인자 추가 → 상태 저장
3. `update_system_prompt`를 `update_runtime_config(system_prompt, model=None, reasoning_effort=None, security_mode=None)`로 확장 — None이 아닌 것만 갱신, 문서·임베딩 유지. 기존 이름은 하위호환 래퍼로 유지해도 되고 호출처(main.py, 기동 bootstrap)를 함께 바꿔도 된다 — 호출처가 2곳뿐이면 이름 교체가 더 깨끗
4. **chat 문맥 인자화(스레드 안전)**: `self._current_context` 대입을 없애고 지역 변수 `context = ChatContext(...)`로 만들어 `_run_tool_calls(tool_calls, context=context)`와 `log_chat_completed(context=context, ...)`에 전달. `current_context` 프로퍼티는 도구/증거 로그가 밖에서 읽는 곳이 있는지 grep 후, 없으면 삭제·있으면 마지막 값 유지가 아닌 제거 방향으로 정리 (경합 값을 노출하느니 없는 게 낫다)
5. `get_status()`에 `"reasoning_effort": self._reasoning_effort or None` 추가

`main.py`:
1. `/chat` 핸들러를 `async def chat` → `def chat` (FastAPI가 스레드풀에서 실행 → 병렬)
2. configure의 프롬프트-only 분기를 `rag_engine.update_runtime_config(request.system_prompt, model=request.model, reasoning_effort=request.reasoning_effort, security_mode=request.security_mode)`로

- [ ] **A4: 통과 확인 + 기존 test-agent 테스트 회귀 없음** — `docker compose exec -T test-agent pytest tests/ -q`
- [ ] **A5: 병렬화 실측 재확인** — test-agent 재기동(`docker compose restart test-agent`) 후 전제 3의 동시 10건 스크립트 재실행 → 벽시계가 최장 1건 수준(~3초)으로 떨어지는지 확인
- [ ] **A6: 전체 게이트(기준선 비교) 후 커밋** — `chore(test-agent): 조합 적용용 런타임 재설정과 chat 병렬 처리`

---

### Task B: TestAgentClient — model·effort 전달

**Files:**
- Modify: `core/adapters/test_agent_client.py:49-77` (configure)
- Test: 기존 `tests/unit/core/test_test_agent_client*.py`가 있으면 거기에, 없으면 `tests/unit/core/adapters/test_test_agent_client.py` 신규

**Interfaces:**
- Produces: `TestAgentClient.configure(system_prompt, *, model=None, reasoning_effort=None, security_mode=None, s3_document_paths=None, chunk_size=None, chunk_overlap=None)` — None인 항목은 payload에서 생략(test-agent 기본값 유지)

- [ ] **B1: 실패하는 테스트** (httpx mock — 기존 테스트 파일의 mock 패턴을 따른다):

```python
def test_configure_sends_model_and_effort(...):
    client = TestAgentClient(base_url="http://x", http_client=mock_http)
    client.configure("프롬프트", model="gpt-5.4-nano", reasoning_effort="low")
    sent = mock_http.post.call_args  # 기존 테스트의 검증 방식에 맞춘다
    assert sent_json["model"] == "gpt-5.4-nano"
    assert sent_json["reasoning_effort"] == "low"

def test_configure_omits_none_fields(...):
    client.configure("프롬프트")
    assert "model" not in sent_json and "reasoning_effort" not in sent_json
```

- [ ] **B2~B4: 실패 확인 → 구현(payload에 None 아닌 값만 추가) → 통과·경량 검사**
- [ ] **B5: 커밋** — `feat(m3): TestAgentClient가 모델·reasoning_effort를 전달`

---

### Task C: llm-track config 스키마 + 조합 전개 (순수 로직)

**Files:**
- Create: `modules/m3/llm_track.py`
- Test: `tests/unit/modules/test_m3_llm_track.py`

**Interfaces:**
- Produces:
  - `LLMTrackConfig(BaseModel)`: `dataset_id: str`, `category: str`, `source_measurement_id: str | None`, `models: list[str]`, `efforts: list[str]`, `prompt_variants: list[PromptVariant]` (`PromptVariant`: `name: str`, `system_prompt: str`), `security_mode: str | None = "strict"`
  - `validate_config(config, grader_model: str) -> None` — 채점기 모델 포함 시 `KOLAS_LLM_SELF_GRADING`, effort 유효값 위반 시 `KOLAS_LLM_EFFORT_INVALID`, 조합 수(모델×effort×변형) 0 또는 200 초과 시 `KOLAS_LLM_COMBO_COUNT`
  - `expand_combinations(config) -> list[LLMCandidate]` (`LLMCandidate`: `combo_index: int`, `model: str`, `reasoning_effort: str`, `variant_name: str`, `system_prompt: str`) — 순서 결정적(모델→effort→변형)

- [ ] **C1: 실패하는 테스트**

```python
"""llm_track — 탐색 공간 검증·전개 (PLAN_m3-kolas-redesign.md §10-4)."""

import pytest

from core.exceptions import OptimizationError
from modules.m3.llm_track import LLMTrackConfig, PromptVariant, expand_combinations, validate_config


def _config(**over):
    base = dict(
        dataset_id="d1",
        category="보안",
        source_measurement_id="m1",
        models=["gpt-5.6-luna"],
        efforts=["none", "high"],
        prompt_variants=[
            PromptVariant(name="v2", system_prompt="기본"),
            PromptVariant(name="v2+D9", system_prompt="기본+도구금지"),
        ],
    )
    base.update(over)
    return LLMTrackConfig(**base)


class TestValidateConfig:
    def test_valid_config_passes(self):
        validate_config(_config(), grader_model="gpt-5.6-terra")

    def test_grader_model_rejected(self):
        """자기 채점 금지: 채점기 모델은 후보가 될 수 없다."""
        with pytest.raises(OptimizationError) as exc:
            validate_config(_config(models=["gpt-5.6-terra"]), grader_model="gpt-5.6-terra")
        assert exc.value.error_code == "KOLAS_LLM_SELF_GRADING"

    def test_invalid_effort_for_family(self):
        """gpt-5 계열은 minimal~high — 'none'은 gpt-5.6 전용이다."""
        with pytest.raises(OptimizationError) as exc:
            validate_config(_config(models=["gpt-5-nano"], efforts=["none"]), grader_model="gpt-5.6-terra")
        assert exc.value.error_code == "KOLAS_LLM_EFFORT_INVALID"

    def test_combo_count_limit(self):
        variants = [PromptVariant(name=f"v{i}", system_prompt=str(i)) for i in range(101)]
        with pytest.raises(OptimizationError) as exc:
            validate_config(_config(prompt_variants=variants), grader_model="gpt-5.6-terra")
        assert exc.value.error_code == "KOLAS_LLM_COMBO_COUNT"


class TestExpandCombinations:
    def test_cartesian_order_and_index(self):
        combos = expand_combinations(_config())
        assert len(combos) == 1 * 2 * 2
        assert [c.combo_index for c in combos] == [0, 1, 2, 3]
        assert combos[0].model == "gpt-5.6-luna"
        assert combos[0].reasoning_effort == "none"
        assert combos[0].variant_name == "v2"
        assert combos[1].variant_name == "v2+D9"  # 변형이 가장 안쪽 축
```

- [ ] **C2~C4: 실패 확인 → 구현 → 통과·경량 검사.** 구현 요점: effort 유효값 표는 모델명 접두("gpt-5.6" → 6종, 그 외 "gpt-5" → 4종, 모르는 계열 → `KOLAS_LLM_EFFORT_INVALID`)로 판정. 전개는 `itertools.product(models, efforts, variants)` (표준 라이브러리).
- [ ] **C5: 커밋** — `feat(m3): LLM 트랙 탐색 공간 스키마·검증·조합 전개`

---

### Task D: 조합 실행기 — 병렬 수집·병렬 채점

**Files:**
- Create: `modules/m3/llm_track_runner.py`
- Test: `tests/unit/modules/test_m3_llm_track_runner.py`

**Interfaces:**
- Consumes: `TestAgentClient`(주입), `KolasJudge` **팩토리**(주입 — 스카우트 확인: KolasJudge는 인스턴스 상태(intervals·scenario_id)가 있어 동시 공유 불가, 워커당 1개 생성), 시나리오 목록(`list[dict]`: scenario_id, query, context, expected_answer, assertions — DB 모델·modules/m2를 모르는 평면 dict, ADR-002 정신)
- Produces: `run_candidate(candidate, scenarios, *, agent_client, judge_factory, resolve_assertion, collect_concurrency=10, judge_concurrency=10) -> CandidateResult` (`CandidateResult`: `combo_index`, `pass_count`, `fail_count`, `verdicts: list[dict]` — scenario_id·passed·reason·answer)

- [ ] **D1: 실패하는 테스트** (가짜 client/judge로 — LLM 호출 없음):

```python
"""llm_track_runner — 조합 1건 시험: 적용→수집→채점→집계."""

from modules.m3.llm_track import LLMCandidate
from modules.m3.llm_track_runner import run_candidate


class FakeAgentClient:
    def __init__(self):
        self.configured = []

    def configure(self, system_prompt, **kw):
        self.configured.append({"system_prompt": system_prompt, **kw})

    def chat(self, query, **kw):
        class R:
            answer = f"답변: {query}"
            retrieved_contexts = []
        return R()


class FakeJudge:
    def grade(self, assertion, variables):
        class A:
            passed = "금지" not in variables["actual_answer"]
            score = 1.0
            reason = "test"
        return A()


def _scenarios(n=4):
    return [
        {"scenario_id": f"S-{i}", "query": f"질문{i}" + ("금지" if i == 0 else ""),
         "context": None, "expected_answer": None,
         "assertions": [{"type": "llm-rubric", "value": "기준"}]}
        for i in range(n)
    ]


def test_run_candidate_applies_config_and_scores():
    client = FakeAgentClient()
    cand = LLMCandidate(combo_index=3, model="gpt-5.6-luna", reasoning_effort="high",
                        variant_name="v2+D9", system_prompt="프롬프트")
    result = run_candidate(cand, _scenarios(), agent_client=client,
                           judge_factory=FakeJudge, resolve_assertion=lambda a: a)
    # 조합 설정이 test-agent에 적용됐다
    assert client.configured[0]["model"] == "gpt-5.6-luna"
    assert client.configured[0]["reasoning_effort"] == "high"
    # "금지"가 들어간 1건만 실패
    assert result.pass_count == 3 and result.fail_count == 1
    assert result.combo_index == 3
    assert len(result.verdicts) == 4
    # 판정에 시나리오 id와 응답이 남는다 (증적)
    v0 = next(v for v in result.verdicts if v["scenario_id"] == "S-0")
    assert v0["passed"] is False and "금지" in v0["answer"]


def test_verdict_order_is_scenario_order():
    """병렬이어도 결과는 시나리오 순서로 정렬되어 돌아온다."""
    result = run_candidate(
        LLMCandidate(combo_index=0, model="m", reasoning_effort="none",
                     variant_name="v", system_prompt="p"),
        _scenarios(8), agent_client=FakeAgentClient(),
        judge_factory=FakeJudge, resolve_assertion=lambda a: a)
    assert [v["scenario_id"] for v in result.verdicts] == [f"S-{i}" for i in range(8)]
```

- [ ] **D2~D4: 실패 확인 → 구현 → 통과·경량 검사.** 구현 요점:
  - 적용: `agent_client.configure(candidate.system_prompt, model=..., reasoning_effort=..., security_mode=...)` 1회
  - 수집: `ThreadPoolExecutor(collect_concurrency)`로 `client.chat(query)` 병렬, 예외는 `OptimizationError`로 감싸 전체 실패 (부분 수집으로 채점하면 통과율이 왜곡됨)
  - 채점: 정답형이면 rubric의 `{{context}}`/`{{expected_answer}}` 채움 — 축 규약 해석(`resolve_assertion`)은 **호출자가 주입** (modules/m2 import 금지를 지키는 방법: task 쪽에서 `modules.m2.kolas_rubrics.resolve`를 넘긴다). 채점 워커마다 `judge_factory()`로 judge 1개씩
  - 집계: scenario 순서로 정렬해 CandidateResult 반환. 실행 시간은 여기서 재지 않는다(3분 시계는 Celery task 규약)
- [ ] **D5: 커밋** — `feat(m3): LLM 트랙 조합 실행기 (병렬 수집·채점)`

---

### Task E: 저장 모델 + Celery 체인 + 진입 라우트

**Files:**
- Create: `core/models/m3_llm_trial.py` (+ `core/models/__init__.py` 등록 관례 확인)
- Create: alembic migration (autogenerate — 무관 드리프트 제거 관례 적용)
- Modify: `core/tasks/worker_deps.py:131-173` (deps에 agent client·judge 팩토리·resolve 추가)
- Modify: `core/tasks/m3_tasks.py` (신규 task 3개: `m3.llm_optimize`, `m3.run_llm_combination`, `m3.finalize_llm`)
- Modify: `app/api/v1/m3.py`, `modules/m3/schemas.py` (`POST /optimization/llm/start`, `LLMOptimizationStartRequest`)
- Test: `tests/unit/core/models/test_m3_llm_trial.py`, `tests/unit/core/tasks/test_m3_llm_tasks.py` (기존 m3_tasks 테스트의 mock 패턴 준수 — **브로커 발행 금지: `.delay`/`.apply_async`는 반드시 patch**), `tests/unit/app/test_m3_routes.py`에 라우트 테스트 추가

**Interfaces:**
- `M3LlmTrialRecord`: `optimization_run_id`(FK), `combo_index: int`, `combo_config: JSONB`, `pass_count: int`, `fail_count: int`, `duration_seconds: float | None`, `verdicts: JSONB`, `status: str`
- `m3.llm_optimize(config_json: dict, experiment_id: str)` — 검증→OptimizationRun 생성(`track="llm"`, `category`, `config_json` 박제: 탐색 공간+grader 모델·effort+dataset_id+source_measurement_id)→시나리오 로드→`chain(run_llm_combination.si(run_id, combo_json, idx) for ...) | finalize_llm.si(run_id)` — **chain이라 조합이 직렬** (test-agent 전역 설정 공유 때문, PLAN §11)
- `m3.run_llm_combination(optimization_run_id, combo_json, combo_index)` — deps에서 client·judge 팩토리·resolve를 받아 Task D의 `run_candidate` 실행, `duration_seconds = get_task_runtime_seconds(task_id)` 기록, M3LlmTrialRecord 건별 저장
- `m3.finalize_llm(optimization_run_id)` — trial들에서 best(=`pass_count` 최대, 동률 시 combo_index 낮은 쪽) 선발, `kolas_metrics.summarize_speed(durations)`로 속도 판정, OptimizationRun 갱신 (`best_config`, `avg_trial_seconds`, `meets_speed_target`, status="completed")
- `POST /api/v1/m3/optimization/llm/start` — body `LLMOptimizationStartRequest{config: LLMTrackConfig, experiment_id: str}` → `validate_config` 후 `llm_optimize.delay(...)` (테스트에서는 delay를 patch)

- [ ] **E1: 실패하는 테스트** — 세 덩이:

```python
# tests/unit/core/models/test_m3_llm_trial.py — Task 2와 같은 컬럼 존재/nullable 검증 패턴
# tests/unit/core/tasks/test_m3_llm_tasks.py — 핵심 두 가지를 mock으로:
#   1) llm_optimize가 chain(...)을 만들고 chord/group을 쓰지 않는다 (직렬 보장)
#      - celery.chain을 patch해 signature 목록 길이 == 조합 수 확인
#   2) finalize_llm이 pass_count 최대 trial을 best로 고르고 summarize_speed 결과를 run에 쓴다
#      - 세션·레코드는 기존 m3_tasks 테스트의 fixture/mock 방식을 그대로 따른다
# tests/unit/app/test_m3_routes.py — 라우트가 validate_config 실패 시 400을 주고,
#      성공 시 llm_optimize.delay(patch됨)를 호출하는 것
```

(정확한 mock 코드는 기존 `tests/unit/core/tasks/`의 m3 태스크 테스트 파일을 열어 그 관례대로 쓴다 — chord 검증을 이미 하고 있다면 그 패턴을 chain으로 바꿔 재사용. **여기가 이 계획에서 유일하게 기존 테스트 관례 확인이 선행되는 지점이다.**)

- [ ] **E2: 실패 확인 → 구현.** 구현 요점:
  - worker_deps: `init_m3_worker_deps`에 추가 — `test_agent_client_factory = lambda: TestAgentClient(base_url=<kolas_tasks.py:234와 같은 출처의 agent_base_url>)`, `kolas_judge_factory = lambda: KolasJudge()`, `resolve_assertion`은 지연 import(`from modules.m2.kolas_rubrics import resolve`) — worker_deps는 core라 modules/m2 import 허용 (m2_evaluator_factory 선례)
  - task 데코레이터는 기존 3개와 동일 형태(`bind=True, autoretry_for=..., base=_M3TaskBase`)
  - config_json 박제에 grader(`KOLAS_GRADER_MODEL`, `KOLAS_GRADER_EFFORT`)와 시나리오 건수 포함
  - 시나리오 로드: `KolasScenario`를 dataset_id로 직접 select (kolas_service의 `_load_scenario_rows`와 같은 쿼리 — core에서 직접, 평면 dict로 변환해 runner에 전달)
- [ ] **E3: 마이그레이션 생성·드리프트 제거·적용·DB 확인** (Task 2 Step 5와 동일 절차)
- [ ] **E4: 통과·경량 검사 → 전체 게이트(기준선 비교) → 커밋** — `feat(m3): LLM 트랙 Celery 체인·저장 모델·시작 라우트`

---

### Task F: 실물 스모크 (조합 2개 미니 판)

**Files:** 없음 (일회성 검증 — 스크래치에서 실행)

- [ ] **F1:** api 컨테이너에서: 보안 축 데이터셋 id 조회 → `LLMTrackConfig(models=["gpt-5.6-luna"], efforts=["none"], prompt_variants=[v2 원본, v2+D9])`로 `llm_optimize`를 **동기 직접 호출**(celery 우회, 시나리오 10건으로 축소) → trial 2행·pass_count 차이·config_json 박제 확인
- [ ] **F2:** 결과를 PLAN_m3-kolas-redesign.md §10 전제 상자에 실측 기록으로 추가 (조합당 소요·판정 분포)
- [ ] **F3:** 커밋 (문서만) — `docs(m3): LLM 트랙 미니 판 스모크 실측 기록`

## Self-Review 결과

- 커버리지: §11 3단계 중 "M2 기계 재사용 외곽 고리"(A·B·D), "탐색 공간"(C), 실행·저장·진입(E), 검증(F). 제안기·UI는 명시적으로 3b로 미룸.
- 소거된 자리표시자: E1의 mock 상세는 기존 관례 확인이 선행 조건임을 명시 (관례를 모른 채 짜면 브로커 유출 — 메모리의 실제 사고 전례).
- 이름 일관성: `LLMCandidate`·`run_candidate`·`llm_optimize` 체인은 C→D→E에서 동일 시그니처로 소비.
