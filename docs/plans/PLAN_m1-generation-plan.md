# 축별 생성 계획 — 구현 계획

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 축마다 회차 수 N·회차당 건수 K를 입력해 회차별 재료(단위·조문·상황 힌트)를 미리 계획하고, 회차 생성은 계획의 다음 회차를 쓰며, 회차가 잠길 때 FAIL만큼 예비 슬롯에 재배분한다 (설계 `SPEC_m1-generation-plan.md`).

**Architecture:** 순수 규칙(`modules/m1/plan_rules.py`)과 저장·LLM을 다루는 `PlanService`(`modules/m1/plan_service.py`)를 새로 두고, `RoundService.prepare`는 배분·조문 고르기 대신 계획의 다음 회차를 읽는다. 힌트는 기존 프롬프트의 `hint` 자리로 들어간다. 재배분은 `record_verdict`가 회차를 잠글 때 같은 세션에서 돈다.

**Tech Stack:** FastAPI·SQLAlchemy(async, JSONB)·alembic / Next.js·react-query·vitest

## Global Constraints
- K(per_round) < 10 거부(`PLAN_PER_ROUND_INVALID`), 계획 목표 = min(축 목표, N×K), 100 미만은 샘플 계획(예비 0).
- 계획은 프로필 해시 4종(`_hashes_of(files)`)을 기억. 지금 해시와 다르면 `stale` → 회차 생성 거부(`PLAN_STALE`). 계획 없으면 `PLAN_MISSING`.
- 힌트 생성 모델은 `M1_SCENARIO_MODEL`/`M1_SCENARIO_EFFORT`(core/adapters/text_llm.py). 재배분·연장·힌트 수정은 LLM 호출 없음.
- 작업 중 검사: `docker compose exec -T api pytest <파일> -q`, `docker compose exec -T api ruff check <파일>`, 프론트 `npx vitest run <파일>`, `npx eslint <파일>`. 커밋 메시지 한국어 + `Co-Authored-By: Claude Fable 5.1 <noreply@anthropic.com>`.
- 호스트에 pytest 없음 — 항상 api 컨테이너에서. 태스크 코드가 바뀌면 `docker compose restart worker worker-eval`.

---

### Task 1: 순수 규칙 — 목표 축소·계획 표·재배분·힌트 배정

**Files:**
- Create: `modules/m1/plan_rules.py`
- Test: `tests/unit/modules/test_m1_plan_rules.py`

**Interfaces (Produces):**
```python
RESERVE = None  # 예비 슬롯의 unit 값
def scale_targets(targets: dict[str, int], budget: int) -> dict[str, int]
def build_schedule(targets: dict[str, int], rounds: int, per_round: int) -> list[dict]
    # [{"round_no": 1, "round_id": None, "items": [{"unit": "rbac"} | {"unit": None}, ...]}, ...]
def rebalance(schedule: list[dict], from_round_no: int, fails: dict[str, int]) -> tuple[list[dict], dict]
    # 새 schedule(복사), history 항목 {"from_round", "fails", "moved":[{"unit","to_round","slot"}], "shortage":{unit:n}}
def assign_hints(schedule: list[dict], hint_pool: dict[str, list[str]]) -> dict[str, list[str]]
    # 힌트 없는 항목에 풀 앞에서 하나씩 채운다(in place). 남은 풀을 돌려준다
def next_pending(schedule: list[dict]) -> dict | None   # round_id 없는 첫 회차
```

- [ ] **Step 1: 실패하는 테스트**
```python
"""plan_rules — 계획 표·재배분 순수 규칙 (SPEC_m1-generation-plan)."""

import pytest

from modules.m1.plan_rules import assign_hints, build_schedule, next_pending, rebalance, scale_targets


def test_scale_targets_keeps_ratio_and_sum():
    t = {"a": 50, "b": 30, "c": 20}
    assert scale_targets(t, 100) == t and scale_targets(t, 200) == t  # 예산이 넉넉하면 그대로
    s = scale_targets(t, 20)
    assert sum(s.values()) == 20 and s == {"a": 10, "b": 6, "c": 4}
    s = scale_targets(t, 7)  # 소수부 큰 순으로 +1
    assert sum(s.values()) == 7 and s["a"] >= s["b"] >= s["c"]


def test_build_schedule_fills_targets_first_then_reserve():
    sch = build_schedule({"a": 3, "b": 1}, rounds=2, per_round=3)
    assert [r["round_no"] for r in sch] == [1, 2] and all(r["round_id"] is None for r in sch)
    units = [i["unit"] for r in sch for i in r["items"]]
    assert units.count("a") == 3 and units.count("b") == 1 and units.count(None) == 2
    assert units[:4] == ["a", "b", "a", "a"] or units[:4] == ["a", "a", "b", "a"]  # 부족 큰 순 회전(allocate)
    assert units[-2:] == [None, None]  # 예비는 뒤


def test_build_schedule_sample_has_no_reserve():
    sch = build_schedule({"a": 2, "b": 1}, rounds=1, per_round=3)
    assert [i["unit"] for i in sch[0]["items"]] == ["a", "b", "a"]


def test_rebalance_fills_reserve_in_order_and_records_shortage():
    sch = build_schedule({"a": 2, "b": 2}, rounds=3, per_round=2)  # R1 a,b / R2 a,b / R3 예비 2
    sch[0]["round_id"] = "r1"
    new, h = rebalance(sch, from_round_no=1, fails={"a": 1, "b": 2})
    assert sch[2]["items"][0]["unit"] is None  # 원본 불변
    assert [i["unit"] for i in new[2]["items"]] == ["a", "b"]
    assert h["from_round"] == 1 and h["fails"] == {"a": 1, "b": 2}
    assert h["moved"] == [{"unit": "a", "to_round": 3, "slot": 0}, {"unit": "b", "to_round": 3, "slot": 1}]
    assert h["shortage"] == {"b": 1}
    assert [i["unit"] for i in new[0]["items"]] == ["a", "b"]  # 완료 회차 불변


def test_rebalance_skips_completed_rounds():
    sch = build_schedule({"a": 1}, rounds=2, per_round=1)  # R1 a / R2 예비
    sch[0]["round_id"] = "r1"
    sch[1]["round_id"] = "r2"  # 이미 만든 회차의 예비는 못 채운다
    new, h = rebalance(sch, 1, {"a": 1})
    assert h["moved"] == [] and h["shortage"] == {"a": 1}


def test_assign_hints_and_next_pending():
    sch = build_schedule({"a": 2}, rounds=1, per_round=2)
    rest = assign_hints(sch, {"a": ["h1", "h2", "h3"]})
    assert [i["hint"] for i in sch[0]["items"]] == ["h1", "h2"] and rest == {"a": ["h3"]}
    assert next_pending(sch)["round_no"] == 1
    sch[0]["round_id"] = "x"
    assert next_pending(sch) is None
```
- [ ] **Step 2:** `docker compose exec -T api pytest tests/unit/modules/test_m1_plan_rules.py -q` → ModuleNotFoundError
- [ ] **Step 3: 구현** `modules/m1/plan_rules.py`
```python
"""축별 생성 계획의 순수 규칙 — 목표 축소·회차 표·재배분·힌트 배정 (SPEC_m1-generation-plan).

DB·LLM을 모른다. PlanService가 부른다."""

from __future__ import annotations

import copy

from modules.m1.rounds import allocate

RESERVE = None  # 예비 슬롯: {"unit": None}


def scale_targets(targets: dict[str, int], budget: int) -> dict[str, int]:
    """예산이 목표 합보다 작으면 비율대로 줄인다(샘플 계획). 바닥값 배분 뒤 소수부 큰 순으로 +1."""
    total = sum(targets.values())
    if budget >= total or total == 0:
        return dict(targets)
    raw = {u: t * budget / total for u, t in targets.items()}
    out = {u: int(v) for u, v in raw.items()}
    for u in sorted(raw, key=lambda u: raw[u] - out[u], reverse=True)[: budget - sum(out.values())]:
        out[u] += 1
    return out


def build_schedule(targets: dict[str, int], rounds: int, per_round: int) -> list[dict]:
    """목표를 앞 회차부터 채운다(회차마다 allocate: 부족 큰 순 회전). 남는 자리는 예비."""
    placed: dict[str, int] = {}
    schedule = []
    for no in range(1, rounds + 1):
        picked = allocate(targets, placed, per_round)
        for u in picked:
            placed[u] = placed.get(u, 0) + 1
        items = [{"unit": u} for u in picked] + [{"unit": RESERVE} for _ in range(per_round - len(picked))]
        schedule.append({"round_no": no, "round_id": None, "items": items})
    return schedule


def rebalance(schedule: list[dict], from_round_no: int, fails: dict[str, int]) -> tuple[list[dict], dict]:
    """from_round_no의 FAIL 수만큼, 아직 안 만든 뒷 회차의 예비 슬롯을 앞에서부터 그 단위로 채운다."""
    new = copy.deepcopy(schedule)
    need = {u: n for u, n in fails.items() if n > 0}
    moved = []
    for rnd in new:
        if rnd["round_id"] is not None or rnd["round_no"] <= from_round_no:
            continue
        for slot, item in enumerate(rnd["items"]):
            if item["unit"] is not RESERVE or not need:
                continue
            u = next(iter(need))
            item["unit"] = u
            item["rebalanced_from"] = from_round_no
            moved.append({"unit": u, "to_round": rnd["round_no"], "slot": slot})
            need[u] -= 1
            if need[u] == 0:
                del need[u]
    return new, {"from_round": from_round_no, "fails": dict(fails), "moved": moved, "shortage": need}


def assign_hints(schedule: list[dict], hint_pool: dict[str, list[str]]) -> dict[str, list[str]]:
    """힌트가 없는 항목에 단위 풀 앞에서 하나씩. 남은 풀을 돌려준다(재배분 뒤에도 같은 함수)."""
    pool = {u: list(h) for u, h in hint_pool.items()}
    for rnd in schedule:
        if rnd["round_id"] is not None:
            continue
        for item in rnd["items"]:
            u = item["unit"]
            if u is RESERVE or item.get("hint") or not pool.get(u):
                continue
            item["hint"] = pool[u].pop(0)
    return pool


def next_pending(schedule: list[dict]) -> dict | None:
    return next((r for r in schedule if r["round_id"] is None), None)
```
- [ ] **Step 4:** 테스트 PASS, `ruff check modules/m1/plan_rules.py tests/unit/modules/test_m1_plan_rules.py`. (build_schedule의 첫 순서 단정은 `allocate`의 실제 회전과 맞춰 고친다 — 둘 중 하나가 맞으면 된다.)
- [ ] **Step 5:** 커밋 `feat(m1): 생성 계획 순수 규칙 — 목표 축소·회차 표·재배분·힌트 배정`

### Task 2: 저장 — 모델·마이그레이션·스키마

**Files:**
- Modify: `core/models/scenario_round.py` (ScenarioPlan 클래스 추가, ScenarioRound.plan_round_no)
- Create: `alembic/versions/a7b8c9d0e1f2_add_scenario_plans.py` (down_revision `f6a7b8c9d0e1`)
- Modify: `modules/m1/schemas.py` (PlanCreateRequest, PlanExtendRequest, PlanHintRequest, PlanResponse; RoundResponse.plan_round_no)
- Test: `tests/unit/modules/test_m1_plan_service.py` (Task 3에서 함께 검증 — 이 태스크는 마이그레이션·모델 import만 확인)

**Interfaces (Produces):**
```python
class ScenarioPlan(Base):  # __tablename__ = "scenario_plans", UniqueConstraint(template_id, axis)
    id UUID pk, template_id UUID fk templates, axis String(50), rounds int, per_round int,
    profile_hashes JSONB, targets JSONB, schedule JSONB, hint_pool JSONB, history JSONB, created_at, updated_at
ScenarioRound.plan_round_no: int | None
class PlanCreateRequest(BaseModel): axis: str; rounds: int = 20; per_round: int = 10
class PlanExtendRequest(BaseModel): rounds: int
class PlanHintRequest(BaseModel): round_no: int; slot: int; hint: str
class PlanResponse(BaseModel): id, template_id, axis, rounds, per_round, profile_hashes, targets,
    total_target: int, sample: bool, schedule: list[dict], hint_pool: dict, history: list[dict],
    stale: bool, next_round_no: int | None, shortage: dict[str, int], created_at
```
- [ ] **Step 1: 모델** — `ScenarioRoundItem` 아래에
```python
class ScenarioPlan(Base):
    """축별 생성 계획(SPEC_m1-generation-plan) — 템플릿·축마다 하나. 회차가 잠길 때 재배분해 갱신한다."""

    __tablename__ = "scenario_plans"
    __table_args__ = (UniqueConstraint("template_id", "axis", name="uq_scenario_plans_template_axis"),)

    id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True, default=uuid4)
    template_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), ForeignKey("templates.id", ondelete="CASCADE"), nullable=False)
    axis: Mapped[str] = mapped_column(String(50), nullable=False)
    rounds: Mapped[int] = mapped_column(Integer, nullable=False)
    per_round: Mapped[int] = mapped_column(Integer, nullable=False)
    profile_hashes: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    targets: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    schedule: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    hint_pool: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    history: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)
```
  (import는 파일 상단의 기존 것과 맞춘다 — `ScenarioRound`가 쓰는 `PG_UUID`, `ForeignKey`, `UniqueConstraint`, `func` 확인.) `ScenarioRound`에 `plan_round_no: Mapped[int | None] = mapped_column(Integer, nullable=True)  # 계획의 몇 번째 회차인지`.
- [ ] **Step 2: 마이그레이션** — `e5f6a7b8c9d0_add_round_timing.py`를 본떠 `upgrade`: `op.create_table("scenario_plans", ...)` 위 열 그대로 + `op.create_unique_constraint("uq_scenario_plans_template_axis", "scenario_plans", ["template_id", "axis"])`, `op.add_column("scenario_rounds", sa.Column("plan_round_no", sa.Integer(), nullable=True))`. `downgrade` 역순.
- [ ] **Step 3: 스키마** — 위 Interfaces대로 `modules/m1/schemas.py`에 추가. `PlanCreateRequest.per_round: int = Field(10, ge=10)`, `rounds: int = Field(20, ge=1, le=200)`. `RoundResponse`에 `plan_round_no: int | None = None`, `RoundItem`은 그대로.
- [ ] **Step 4:** `docker compose exec -T api python -c "import core.models.scenario_round, modules.m1.schemas"`, `ruff check` 세 파일. `tests/conftest.sqlite_create_all_safe`가 새 테이블을 만드는지 `docker compose exec -T api pytest tests/unit/modules/test_m1_round_service.py -q` 로 확인(22+ passed).
- [ ] **Step 5:** 커밋 `feat(m1): scenario_plans 테이블·회차 plan_round_no·계획 스키마`

### Task 3: PlanService — 만들기(조문·힌트 배정)·조회·연장·힌트 수정·다음 회차·재배분

**Files:**
- Create: `modules/m1/plan_service.py`
- Test: `tests/unit/modules/test_m1_plan_service.py`

**Interfaces:**
- Consumes: Task 1 함수, `RoundService._inputs/_hashes_of/_passed_and_queries`(같은 모듈의 헬퍼를 import), `modules.m1.rounds.unit_targets/axis_units/axis_kind/numeric_sections/offered_sections/pick_sections/_first_json/AXIS_TARGET`, `modules.m1.profile.Section`.
- Produces:
```python
HINT_SYSTEM_PROMPT: str
def build_hint_prompt(axis: str, prose: str, unit_descriptions: dict[str, str], counts: dict[str, int]) -> str
def parse_hints(text: str, counts: dict[str, int]) -> dict[str, list[str]]   # {unit: [hint...]} 개수 부족하면 있는 만큼
class PlanService:
    def __init__(self, session, llm=None)   # llm: complete(system, user) -> str. None이면 TextLLMClient(M1_SCENARIO_MODEL)
    async def create(self, template_id, axis, rounds, per_round) -> PlanResponse   # 완료 회차 있는 계획이 있으면 PLAN_HAS_ROUNDS
    async def get(self, template_id, axis) -> PlanResponse                        # 없으면 PLAN_MISSING
    async def extend(self, template_id, axis, rounds) -> PlanResponse             # rounds > 지금 아니면 PLAN_EXTEND_INVALID; 예비 회차 추가 + assign_hints
    async def set_hint(self, template_id, axis, round_no, slot, hint) -> PlanResponse   # 완료 회차 PLAN_ROUND_DONE
    async def next_round(self, template_id, axis) -> tuple[ScenarioPlan, dict]   # stale → PLAN_STALE, 없음 → PLAN_MISSING, 남은 회차 없음 → PLAN_EXHAUSTED
    async def mark_round(self, plan, round_no, round_id) -> None
    async def rebalance_after_lock(self, rnd: ScenarioRound) -> None   # rnd.plan_round_no 없으면 무시. FAIL 집계 → rebalance → 조문/힌트 재배정 → history append
```
- 조문 배정 규칙(서비스 안 `_assign_picks(schedule, docs_pool, docs_all, used)`): 예정 회차의 `picks` 없는 항목마다 `offered_sections(unit)`개(0이면 문서 전문 `WHOLE`)를 `pick_sections(rotated, used, 1, n)`로 뽑고 `used`에 넣는다. 뽑은 (doc, locator)가 이미 `used`에 있었으면 `"reused": True`. 문서 회전은 항목 순번 `i % len(docs)`.
- `create` 순서: `_inputs` → `targets = scale_targets(unit_targets(...), rounds*per_round)` → `build_schedule` → 조문 축이면 `_assign_picks`, 아니면 `counts = {u: targets[u] + reserve//len(units)}`로 힌트 LLM 1회(`parse_hints`) → `assign_hints` → 저장(있으면 완료 회차 없을 때만 덮어씀).
- `get`의 계산 필드: `stale = plan.profile_hashes != _hashes_of(files)`, `next_round_no = next_pending(...)["round_no"]`, `shortage` = history 마지막 항목의 shortage 합, `sample = total_target < AXIS_TARGET`.

- [ ] **Step 1: 실패하는 테스트** (픽스처 `session`·`template`·`_kolas`는 `test_m1_round_service.py`의 것을 복사)
```python
class _FakeHintLLM:
    def __init__(self): self.calls = 0
    def complete(self, system, user):
        import json, re
        self.calls += 1
        counts = json.loads(user.split("필요 수:\n", 1)[1].split("\n", 1)[0])
        return json.dumps({u: [f"{u} 상황 {i}" for i in range(n)] for u, n in counts.items()}, ensure_ascii=False)

class TestCreate:
    async def test_security_plan_has_hints_and_reserve(self, session, template):
        llm = _FakeHintLLM()
        p = await PlanService(session, llm).create(template.id, "보안", rounds=12, per_round=10)
        assert p.rounds == 12 and p.total_target == 100 and not p.sample and llm.calls == 1
        items = [i for r in p.schedule for i in r["items"]]
        assert sum(1 for i in items if i["unit"] is None) == 20  # 예비
        assert all(i.get("hint") for i in items if i["unit"]) and len({i["hint"] for i in items if i["unit"]}) == 100
        assert p.next_round_no == 1 and not p.stale

    async def test_sample_plan_scales_targets(self, session, template):
        p = await PlanService(session, _FakeHintLLM()).create(template.id, "보안", rounds=2, per_round=10)
        assert p.sample and p.total_target == 20 and sum(p.targets.values()) == 20
        assert all(i["unit"] for r in p.schedule for i in r["items"])  # 예비 없음

    async def test_rag_plan_assigns_sections_without_overlap(self, session, template):
        p = await PlanService(session, _FakeHintLLM()).create(template.id, "RAG", rounds=3, per_round=10)
        picks = [tuple((x["doc"], x["locator"]) for x in i["picks"]) for r in p.schedule for i in r["items"] if i["unit"]]
        assert all(picks) and not any(i.get("hint") for r in p.schedule for i in r["items"])
        flat = [k for b in picks for k in b if k[1] != "전체"]
        reused = [i for r in p.schedule for i in r["items"] if i.get("reused")]
        assert len(flat) - len(set(flat)) == len(reused)  # 겹친 만큼만 reused 표시

    async def test_per_round_below_10_rejected(self, session, template):
        with pytest.raises(DataGenerationError) as e:
            await PlanService(session, _FakeHintLLM()).create(template.id, "보안", rounds=2, per_round=5)
        assert e.value.error_code == "PLAN_PER_ROUND_INVALID"

class TestUse:
    async def test_next_round_marks_and_stale(self, session, template):
        svc = PlanService(session, _FakeHintLLM())
        await svc.create(template.id, "보안", 2, 10)
        plan, entry = await svc.next_round(template.id, "보안")
        assert entry["round_no"] == 1
        await svc.mark_round(plan, 1, "rid-1")
        assert (await svc.get(template.id, "보안")).next_round_no == 2
        plan.profile_hashes = {**plan.profile_hashes, "guideline": ["dead"]}
        await session.commit()
        assert (await svc.get(template.id, "보안")).stale
        with pytest.raises(DataGenerationError) as e:
            await svc.next_round(template.id, "보안")
        assert e.value.error_code == "PLAN_STALE"

    async def test_missing_and_exhausted(self, session, template):
        svc = PlanService(session, _FakeHintLLM())
        with pytest.raises(DataGenerationError) as e:
            await svc.next_round(template.id, "보안")
        assert e.value.error_code == "PLAN_MISSING"
        await svc.create(template.id, "보안", 1, 10)
        plan, _ = await svc.next_round(template.id, "보안")
        await svc.mark_round(plan, 1, "r")
        with pytest.raises(DataGenerationError) as e:
            await svc.next_round(template.id, "보안")
        assert e.value.error_code == "PLAN_EXHAUSTED"

    async def test_extend_and_set_hint(self, session, template):
        svc = PlanService(session, _FakeHintLLM())
        await svc.create(template.id, "보안", 1, 10)
        p = await svc.extend(template.id, "보안", 2)
        assert p.rounds == 2 and all(i["unit"] is None for i in p.schedule[1]["items"])
        p = await svc.set_hint(template.id, "보안", 1, 0, "새 힌트")
        assert p.schedule[0]["items"][0]["hint"] == "새 힌트"
```
  (`parse_hints`·`build_hint_prompt` 단위 테스트도 2개: "필요 수:\n{json}" 줄이 프롬프트에 있는지, 잘못된 JSON은 `PLAN_HINT_PARSE`.)
- [ ] **Step 2:** 실행 → ModuleNotFoundError
- [ ] **Step 3: 구현** — 핵심 조각:
```python
HINT_SYSTEM_PROMPT = (
    "너는 AI 상담원 평가 시나리오의 작성 계획을 돕는다. 항목마다 서로 다른 '상황'을 한 줄씩 낸다. "
    "상황은 질의가 아니라 질의를 쓸 때 잡을 장면(누가·무엇을·어떤 자리에서)이다. 같은 항목 안에서 겹치지 않게. "
    '출력은 JSON 하나: {"항목": ["상황", ...], ...}'
)

def build_hint_prompt(axis, prose, unit_descriptions, counts):
    lines = [f"## 축: {axis}", prose.strip(), "## 항목"]
    lines += [f"- {u}: {d}" for u, d in unit_descriptions.items()]
    lines += ["필요 수:", json.dumps(counts, ensure_ascii=False), "항목마다 위 개수만큼 서로 다른 상황을 낸다."]
    return "\n".join(lines)

def parse_hints(text, counts):
    data = _first_json(text)
    if not isinstance(data, dict):
        raise DataGenerationError(message="힌트 응답에서 JSON을 찾지 못했다", error_code="PLAN_HINT_PARSE", details={"head": text[:200]})
    return {u: [str(h) for h in (data.get(u) or [])][: n] for u, n in counts.items()}
```
  `_pool_docs(kind, docs)`: `numeric_sections(docs) if kind == "reasoning" else docs`. `create`에서 `used`는 `_passed_and_queries`의 세 번째 값(이미 쓴 조문)으로 시작 — 옛 회차와도 안 겹치게. `rebalance_after_lock(rnd)`: `plan = 조회(rnd.template_id, rnd.axis)`; `fails = Counter(i.unit for i in items if i.expert_verdict == "fail")`; `schedule, h = rebalance(...)`; 조문 축이면 새로 채워진 항목에 `_assign_picks`(used = 계획 전체의 picks + 옛 회차), 힌트 축이면 `plan.hint_pool = assign_hints(schedule, plan.hint_pool)`; `plan.schedule = schedule; plan.history = [*plan.history, {**h, "at": now}]`; commit. `_hashes_of`·`_inputs`·`_passed_and_queries`는 `RoundService`를 만들어 부른다(순환 없음 — round_service는 plan_service를 import하지 않는다; Task 4에서 record_verdict가 지역 import로 부른다).
- [ ] **Step 4:** 테스트 PASS, ruff.
- [ ] **Step 5:** 커밋 `feat(m1): PlanService — 계획 만들기(조문·힌트 배정)·조회·연장·힌트 수정·다음 회차·잠김 재배분`

### Task 4: 회차 생성이 계획을 쓴다 + 잠길 때 재배분 + 힌트를 프롬프트로

**Files:**
- Modify: `modules/m1/rounds.py` (`Plan.hints: list[str | None]` 필드, `build_prompt`에서 entry["hint"]에 계획 힌트 합치기)
- Modify: `modules/m1/round_service.py` (`prepare`·`load_plan`·`record_verdict`)
- Modify: `tests/unit/modules/test_m1_round_service.py`, `tests/unit/modules/test_m1_rounds.py`, `tests/unit/app/test_m1_round_api.py` (헬퍼가 계획을 먼저 만든다)

**Interfaces:**
- `Plan(axis, units, bundles, hints: list[str | None] = field(default_factory=list))`
- `prepare(template_id, axis)`는 `PlanService(session, llm=None).next_round`를 지역 import로 불러 `entry["items"]`에서 `units/bundles/hints`를 만든다(예비 슬롯 `unit None`은 `PLAN_RESERVE_UNFILLED`로 거부 — 예비만 남았으면 만들 게 없다). `allocation`에 `"hints": [...]`, `"plan_round_no": entry["round_no"]`를 추가하고 `rnd.plan_round_no` 저장, 커밋 뒤 `mark_round`. `allocate`·`pick_sections` 호출은 `prepare`에서 사라진다(계획이 대신 한다).
- `load_plan`은 `allocation["hints"]`(없으면 `[None]*len(order)`)로 `Plan.hints`를 채운다.
- `build_prompt`: `hints = unit_hints(...)`; 항목 i의 `hint`는 `"; ".join(x for x in [hints.get(u), plan.hints[i]] if x)`.
- `record_verdict`: 잠글 때 `await PlanService(self._session).rebalance_after_lock(rnd)` (지역 import) — 커밋 전에.

- [ ] **Step 1: 테스트 수정·추가**
  - `test_m1_round_service.py` 상단에 헬퍼 `async def _plan(session, template, axis, rounds=3, per_round=10)`: `PlanService(session, _FakeHintLLM()).create(...)` (`_FakeHintLLM`은 plan_service 테스트에서 복사). 모든 `svc.prepare(template.id, X)` 앞에 `await _plan(session, template, X)`가 한 번 있도록 각 헬퍼(`_generated`, `_locked`, `_locked_round`, `_passed_round`, `TestPrepare`, `TestRunRound`)를 고친다.
  - 새 테스트:
```python
class TestPrepareFromPlan:
    async def test_prepare_uses_plan_and_marks(self, session, template):
        await _plan(session, template, "보안", rounds=2)
        svc = RoundService(session)
        rnd, plan, _ = await svc.prepare(template.id, "보안")
        assert rnd.plan_round_no == 1 and len(plan.units) == 10 and all(plan.hints)
        assert rnd.allocation["hints"] == plan.hints and rnd.allocation["plan_round_no"] == 1
        assert (await PlanService(session).get(template.id, "보안")).schedule[0]["round_id"] == str(rnd.id)
        rnd2, _, _ = await svc.prepare(template.id, "보안")
        assert rnd2.plan_round_no == 2

    async def test_prepare_without_plan_rejected(self, session, template):
        with pytest.raises(DataGenerationError) as e:
            await RoundService(session).prepare(template.id, "보안")
        assert e.value.error_code == "PLAN_MISSING"

    async def test_lock_rebalances(self, session, template):
        await _plan(session, template, "보안", rounds=12)  # 예비 20
        svc = RoundService(session)
        rnd, plan, inputs = await svc.prepare(template.id, "보안")
        rows, items = _rows_and_items("보안", plan, "AX")
        await svc.save_items(rnd.id, rows, items, plan, inputs.existing_queries)
        for seq in range(1, 11):
            await svc.record_verdict(rnd.id, seq, "pass" if seq > 2 else "fail", None if seq > 2 else "기타", None)
        p = await PlanService(session).get(template.id, "보안")
        assert len(p.history) == 1 and sum(p.history[0]["fails"].values()) == 2 and len(p.history[0]["moved"]) == 2
        moved_units = {m["unit"] for m in p.history[0]["moved"]}
        assert moved_units == {plan.units[0], plan.units[1]}
        filled = [i for r in p.schedule for i in r["items"] if i.get("rebalanced_from") == 1]
        assert len(filled) == 2 and all(i.get("hint") for i in filled)
```
  - `test_m1_rounds.py`의 `build_prompt` 테스트에 `Plan(..., hints=["", "이체 메모란"])`를 주면 두 번째 항목 `hint`에 그 문구가 들어가는 단정 1개.
  - `test_m1_round_api.py`의 `client` 픽스처: `PlanService`로 "보안" 계획(rounds=3)을 만들어 둔다(`_FakeHintLLM` 복사). `_generated_round`가 다른 축을 받으면 그 축 계획도 만든다.
- [ ] **Step 2:** 실행 → 새 테스트 FAIL, 기존 prepare 테스트 PLAN_MISSING으로 FAIL
- [ ] **Step 3: 구현** — `prepare` 새 본문:
```python
    async def prepare(self, template_id: UUID, axis: str) -> tuple[ScenarioRound, Plan, PromptInputs]:
        """계획의 다음 회차를 그대로 쓴다(SPEC_m1-generation-plan). 배분·조문 고르기는 계획이 했다."""
        from modules.m1.plan_service import PlanService

        files, instruction, guideline, persona_all, common_prose, docs = await self._inputs(template_id, axis)
        plan_row, entry = await PlanService(self._session).next_round(template_id, axis)
        if any(i["unit"] is None for i in entry["items"]):
            raise DataGenerationError(message="이 회차는 예비 슬롯이 남아 있다 — FAIL이 나야 채워진다", error_code="PLAN_RESERVE_UNFILLED", details={"round_no": entry["round_no"]})
        picked = [i["unit"] for i in entry["items"]]
        hints = [i.get("hint") for i in entry["items"]]
        by_key = {(d, s.locator): s for d, secs in docs.items() for s in secs}
        bundles = [
            [(p["doc"], self._whole(p["doc"], docs[p["doc"]]) if p["locator"] == WHOLE else by_key[(p["doc"], p["locator"])]) for p in i.get("picks", [])]
            for i in entry["items"]
        ]
        plan = Plan(axis=axis, units=picked, bundles=bundles, hints=hints)
        passed, _, _ = await self._passed_and_queries(template_id, axis, _hashes_of(files))
        ...  # 기존 max_no·ScenarioRound 생성. allocation에 "hints": hints, "plan_round_no": entry["round_no"] 추가, targets=plan_row.targets
        rnd.plan_round_no = entry["round_no"]
        self._session.add(rnd); await self._session.commit(); await self._session.refresh(rnd)
        await PlanService(self._session).mark_round(plan_row, entry["round_no"], str(rnd.id))
        return rnd, plan, self._prompt_inputs(...)
```
  `record_verdict`의 `if all(i.expert_verdict for i in items): rnd.status = "locked"` 뒤에 `from modules.m1.plan_service import PlanService; await PlanService(self._session).rebalance_after_lock(rnd)`.
- [ ] **Step 4:** 세 테스트 파일 + `test_m1_plan_service.py` 전부 PASS, ruff. `ROUND_NOTHING_LEFT`를 참조하는 테스트가 있으면 `PLAN_EXHAUSTED`로 바꾼다.
- [ ] **Step 5:** 커밋 `feat(m1): 회차 생성은 계획의 다음 회차를 쓴다; 잠길 때 재배분; 계획 힌트를 프롬프트 hint에`

### Task 5: API

**Files:**
- Modify: `app/api/v1/m1.py` (계획 라우트 4개; `create_round`는 그대로 — 서비스가 계획을 요구)
- Test: `tests/unit/app/test_m1_round_api.py`

**Interfaces (Produces):**
- `GET /api/v1/m1/templates/{template_id}/plans?axis=` → `APIResponse[PlanResponse]` (없으면 400 `PLAN_MISSING`)
- `POST /api/v1/m1/templates/{template_id}/plans` body `PlanCreateRequest` → 201 `PlanResponse` (힌트 LLM은 `asyncio.to_thread`)
- `PATCH /api/v1/m1/templates/{template_id}/plans/{axis}/extend` body `PlanExtendRequest`
- `PATCH /api/v1/m1/templates/{template_id}/plans/{axis}/hint` body `PlanHintRequest`
- [ ] **Step 1: 테스트** (client 픽스처에서 `PlanService`를 monkeypatch 없이 쓰되 힌트 LLM은 `modules.m1.plan_service.PlanService.__init__`의 llm 기본을 `_FakeHintLLM`로 monkeypatch)
```python
def test_plan_create_get_extend_hint(client):
    r = client.post(f"/api/v1/m1/templates/{client.full_id}/plans", json={"axis": "RAG", "rounds": 2, "per_round": 10})
    assert r.status_code == 201 and r.json()["data"]["sample"] and r.json()["data"]["next_round_no"] == 1
    r = client.get(f"/api/v1/m1/templates/{client.full_id}/plans", params={"axis": "RAG"})
    assert r.status_code == 200 and len(r.json()["data"]["schedule"]) == 2
    r = client.patch(f"/api/v1/m1/templates/{client.full_id}/plans/RAG/extend", json={"rounds": 3})
    assert r.status_code == 200 and r.json()["data"]["rounds"] == 3
    r = client.post(f"/api/v1/m1/templates/{client.full_id}/plans", json={"axis": "보안", "rounds": 1, "per_round": 10})
    r = client.patch(f"/api/v1/m1/templates/{client.full_id}/plans/보안/hint", json={"round_no": 1, "slot": 0, "hint": "새"})
    assert r.status_code == 200 and r.json()["data"]["schedule"][0]["items"][0]["hint"] == "새"
    r = client.get(f"/api/v1/m1/templates/{client.full_id}/plans", params={"axis": "프롬프트"})
    assert r.status_code == 400 and r.json()["error"]["code"] == "PLAN_MISSING"
    r = client.post(f"/api/v1/m1/templates/{client.full_id}/plans", json={"axis": "보안", "rounds": 1, "per_round": 5})
    assert r.status_code == 422

def test_create_round_requires_plan(client):
    r = client.post(f"/api/v1/m1/templates/{client.full_id}/rounds", json={"axis": "RED팀"})
    assert r.status_code == 400 and r.json()["error"]["code"] == "PLAN_MISSING"
```
- [ ] **Step 2:** FAIL(404) 확인 → **Step 3:** 라우트 구현(`_meta()` 사용, `PlanService(session)`; `create`는 `await svc.create(...)` 안에서 `asyncio.to_thread(llm.complete, ...)`를 쓰도록 PlanService 안에서 처리) → **Step 4:** PASS, ruff → **Step 5:** 커밋 `feat(m1): 생성 계획 API — 조회·만들기·연장·힌트 수정`

### Task 6: 화면 — 생성 계획 카드, 회차 버튼

**Files:**
- Modify: `web/lib/types/m1.ts` (PlanResponse), `web/lib/api/m1.ts` (getPlan, createPlan, extendPlan, setPlanHint)
- Create: `web/components/m1/PlanPanel.tsx`
- Modify: `web/components/m1/RoundPanel.tsx` (PlanPanel을 표 위에, 버튼 라벨·비활성)
- Test: `web/__tests__/components/PlanPanel.test.tsx`, `web/__tests__/components/RoundPanel.test.tsx`(mock 추가: getPlan 등)

**Interfaces:**
```ts
export interface PlanResponse { id; template_id; axis; rounds; per_round; targets: Record<string, number>; total_target; sample; schedule: { round_no; round_id: string | null; items: { unit: string | null; hint?: string; picks?: { doc: string; locator: string }[]; reused?: boolean; rebalanced_from?: number }[] }[]; hint_pool; history: { at; from_round; fails; moved; shortage }[]; stale; next_round_no: number | null; shortage: Record<string, number>; created_at }
getPlan(templateId, axis): Promise<PlanResponse>  // 400 PLAN_MISSING이면 null로 바꿔 돌려준다(apiFetch가 던지면 catch)
createPlan(templateId, {axis, rounds, per_round}); extendPlan(templateId, axis, rounds); setPlanHint(templateId, axis, {round_no, slot, hint})
<PlanPanel templateId axis onChanged={(p) => ...} />   // RoundPanel이 plan을 useQuery(["m1-plan", templateId, axis])로 읽고 PlanPanel과 버튼이 공유
```
- 화면 요소(테스트가 잡는 이름): 입력 `aria-label="회차 수"`, `"회차당 건수"`, 버튼 "계획 만들기"/"다시 만들기"/"계획 연장", 무효 띠 텍스트 "프로필이 바뀌어 계획을 새로 만들어야 합니다", 샘플 배지 "샘플 계획", 회차 행 상태 "예정"/"완료"/"재배분됨", 예비 슬롯 "예비", 힌트 input `aria-label="힌트 R{no}-{slot}"`, 부족 경고 "부족", 이력 `<details>` "갱신 이력". 회차 카드 버튼 라벨 `다음 회차 만들기 (R003)`, 계획 없거나 stale이면 disabled.
- [ ] **Step 1: 테스트** — PlanPanel: (a) 계획 없음 → 입력·"계획 만들기"만, 클릭하면 `createPlan("t1", {axis:"보안", rounds:20, per_round:10})`; (b) 계획 있음(schedule 2회차, 하나 완료, 예비 포함, stale=false, sample=true) → 표 행 2개·"완료"·"예정"·"예비"·"샘플 계획", 힌트 input 변경 후 blur → `setPlanHint` 호출; (c) stale → 무효 띠, 버튼 "다시 만들기". RoundPanel: 계획 mock이 `next_round_no: 3`이면 버튼 텍스트 "다음 회차 만들기 (R003)", `null`(계획 없음)이면 disabled.
- [ ] **Step 2:** FAIL → **Step 3:** 구현 → **Step 4:** vitest 전부, eslint, `tsc --noEmit` 오류 수 11 유지 → **Step 5:** 커밋 `feat(web): 생성 계획 카드 — N·K 입력, 회차별 표·힌트 편집·무효 띠·이력; 회차 버튼은 계획의 다음 회차`

### Task 7: 적용·실측·인계
- [ ] `docker compose exec -T api alembic upgrade head`, `docker compose restart worker worker-eval`.
- [ ] 브라우저 대신 curl로 샘플 계획: `POST plans {"axis":"보안","rounds":2,"per_round":10}` → 힌트 20개가 서로 다른지, `POST rounds {"axis":"보안"}` → 회차 생성·`plan_round_no=1`, 질의가 힌트를 반영하는지(items의 query와 allocation.hints 대조). RAG도 `rounds=2`로 계획 → 회차 1개.
- [ ] `HANDOFF_m1-stage6-prep-rounds.md`에 "계획 필수" 절차와 오늘 회차(계획 없이 만든 것)는 `plan_round_no` null로 남는다는 메모. 메모리 갱신. 커밋.
