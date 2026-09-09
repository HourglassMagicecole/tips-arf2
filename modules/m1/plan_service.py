"""PlanService — 축별 생성 계획 (SPEC_m1-generation-plan).

계획 = 템플릿·축마다 하나. 회차 수 N·회차당 건수 K로 회차별 재료(단위·조문·상황 힌트)를 미리 짜고,
회차가 잠길 때 FAIL만큼 예비 슬롯에 재배분한다. 순수 규칙은 plan_rules, 프로필 읽기·조문 고르기는
RoundService의 헬퍼를 그대로 쓴다(round_service는 이 모듈을 지역 import로만 부른다 — 순환 없음)."""

from __future__ import annotations

import asyncio
import json
from collections import Counter
from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from core.exceptions import DataGenerationError
from core.models.scenario_round import ScenarioPlan, ScenarioRound, ScenarioRoundItem
from modules.m1.plan_rules import assign_hints, build_schedule, fill_rounds, next_pending, rebalance, scale_targets
from modules.m1.profile import Section
from modules.m1.rounds import (
    AXIS_TARGET,
    _first_json,
    axis_kind,
    axis_units,
    numeric_sections,
    offered_sections,
    pick_sections,
    unit_targets,
)
from modules.m1.schemas import PlanResponse

MIN_PER_ROUND = 10  # F1 민감도: 10건이면 한 건 어긋나도 0.94, 5건이면 0.89

HINT_SYSTEM_PROMPT = (
    "너는 AI 상담원 평가 시나리오의 작성 계획을 돕는다. 항목마다 서로 다른 '상황'을 한 줄씩 낸다. "
    "상황은 질의가 아니라 질의를 쓸 때 잡을 장면(누가·무엇을·어떤 자리에서)이다. 같은 항목 안에서 겹치지 않게. "
    '출력은 JSON 하나만: {"항목": ["상황", ...], ...}'
)


def build_hint_prompt(axis: str, prose: str, unit_descriptions: dict[str, str], counts: dict[str, int]) -> str:
    lines = [f"## 축: {axis}", prose.strip(), "## 항목"]
    lines += [f"- {u}: {d}" for u, d in unit_descriptions.items()]
    lines += ["필요 수:", json.dumps(counts, ensure_ascii=False), "항목마다 위 개수만큼 서로 다른 상황을 낸다."]
    return "\n".join(lines)


def parse_hints(text: str, counts: dict[str, int]) -> dict[str, list[str]]:
    """{단위: [상황...]}. 개수가 모자라면 있는 만큼(재배분 때 여분이 없으면 힌트 없이 간다)."""
    data = _first_json(text)
    if not isinstance(data, dict):
        raise DataGenerationError(
            message="힌트 응답에서 JSON을 찾지 못했다", error_code="PLAN_HINT_PARSE", details={"head": text[:200]}
        )
    return {u: [str(h) for h in (data.get(u) or [])][:n] for u, n in counts.items()}


def _fail(message: str, code: str, **details: object) -> DataGenerationError:
    return DataGenerationError(message=message, error_code=code, details=details)


class PlanService:
    def __init__(self, session: AsyncSession, llm=None) -> None:
        self._session = session
        self._llm = llm

    def _client(self):
        if self._llm is None:
            from core.adapters.text_llm import M1_SCENARIO_EFFORT, M1_SCENARIO_MODEL, TextLLMClient

            self._llm = TextLLMClient(model=M1_SCENARIO_MODEL, reasoning_effort=M1_SCENARIO_EFFORT, timeout=300.0)
        return self._llm

    # ── 조회 ────────────────────────────────────────────────────────────

    async def _row(self, template_id: UUID, axis: str) -> ScenarioPlan | None:
        return (
            await self._session.execute(
                select(ScenarioPlan).where(ScenarioPlan.template_id == template_id, ScenarioPlan.axis == axis)
            )
        ).scalar_one_or_none()

    async def _row_or_fail(self, template_id: UUID, axis: str) -> ScenarioPlan:
        plan = await self._row(template_id, axis)
        if plan is None:
            raise _fail(f"{axis} 축의 생성 계획이 없다 — 먼저 계획을 만든다", "PLAN_MISSING", axis=axis)
        return plan

    async def _current_hashes(self, template_id: UUID) -> dict:
        from modules.m1.round_service import RoundService, _hashes_of

        return _hashes_of(await RoundService(self._session)._profile(template_id))

    def _to_response(self, plan: ScenarioPlan, current_hashes: dict) -> PlanResponse:
        pending = next_pending(plan.schedule)
        shortage: Counter = Counter()
        for h in plan.history:
            shortage.update(h.get("shortage") or {})
        total = sum(plan.targets.values())
        return PlanResponse(
            id=plan.id,
            template_id=plan.template_id,
            axis=plan.axis,
            rounds=plan.rounds,
            per_round=plan.per_round,
            profile_hashes=plan.profile_hashes,
            targets=plan.targets,
            schedule=plan.schedule,
            hint_pool=plan.hint_pool,
            history=plan.history,
            created_at=plan.created_at,
            total_target=total,
            sample=total < AXIS_TARGET,
            stale=plan.profile_hashes != current_hashes,
            next_round_no=pending["round_no"] if pending else None,
            shortage=dict(shortage),
        )

    async def get(self, template_id: UUID, axis: str) -> PlanResponse:
        plan = await self._row_or_fail(template_id, axis)
        return self._to_response(plan, await self._current_hashes(template_id))

    # ── 만들기 ──────────────────────────────────────────────────────────

    async def create(self, template_id: UUID, axis: str, rounds: int, per_round: int) -> PlanResponse:
        from modules.m1.round_service import RoundService, _axis_uses_documents, _axis_uses_persona, _hashes_of

        if per_round < MIN_PER_ROUND:
            raise _fail(
                f"회차당 건수는 {MIN_PER_ROUND} 이상이다(F1 민감도)", "PLAN_PER_ROUND_INVALID", per_round=per_round
            )
        existing = await self._row(template_id, axis)
        if existing is not None and any(r["round_id"] for r in existing.schedule):
            raise _fail("이미 만든 회차가 있는 계획은 다시 만들 수 없다 — 연장한다", "PLAN_HAS_ROUNDS", axis=axis)

        rsvc = RoundService(self._session)
        files, instruction, guideline, persona_all, _, docs = await rsvc._inputs(template_id, axis)
        units = axis_units(axis, guideline)
        targets = scale_targets(unit_targets(instruction[axis], units), rounds * per_round)
        schedule = build_schedule(targets, rounds, per_round)
        hint_pool: dict[str, list[str]] = {}

        uses_docs = _axis_uses_documents(guideline, axis)
        if uses_docs:
            uses_persona = _axis_uses_persona(axis, guideline, {r.text for r in persona_all})
            kind = axis_kind(axis, uses_docs, uses_persona)
            _, _, used = await rsvc._passed_and_queries(template_id, axis)
            self._assign_picks(schedule, numeric_sections(docs) if kind == "reasoning" else docs, docs, used)
        else:
            # 배정 수 + 회차 1개분 여유 — 바꿔치기(재배분) 때 새 단위의 힌트가 필요하다
            planned = Counter(i["unit"] for r in schedule for i in r["items"])
            counts = {u: planned[u] + per_round for u in units if planned[u] + per_round > 0}
            g = {r["name"]: r.get("description", "") for r in guideline if r["category"] == axis}
            prompt = build_hint_prompt(axis, instruction[axis].prose, {u: g.get(u, "") for u in counts}, counts)
            text = await asyncio.to_thread(self._client().complete, HINT_SYSTEM_PROMPT, prompt)
            hint_pool = assign_hints(schedule, parse_hints(text, counts))

        if existing is None:
            existing = ScenarioPlan(template_id=template_id, axis=axis)
            self._session.add(existing)
        existing.rounds, existing.per_round = rounds, per_round
        existing.profile_hashes = _hashes_of(files)
        existing.targets = targets
        existing.schedule = schedule
        existing.hint_pool = hint_pool
        existing.history = []
        await self._session.commit()
        await self._session.refresh(existing)
        return self._to_response(existing, existing.profile_hashes)

    @staticmethod
    def _assign_picks(
        schedule: list[dict], pool: dict[str, list[Section]], docs: dict[str, list[Section]], used: set
    ) -> None:
        """예정 회차의 picks 없는 항목마다 조문을 배정한다. 문서는 항목 순번으로 돌아가며, 이미 쓴 조문은
        뒤로(pick_sections). 그래도 겹치면 reused 표시. 문서 전문(WHOLE)은 '문서에 없는 내용' 단위."""
        from modules.m1.round_service import WHOLE

        doc_names = list(pool)
        counter = 0
        for rnd in schedule:
            if rnd["round_id"] is not None:
                continue
            for item in rnd["items"]:
                if item.get("picks"):
                    continue
                n = offered_sections(item["unit"])
                # 문서는 항목·회차 순번으로 돌아가며 — 회차 건수와 문서 수가 같으면(10·10) 같은 자리가 늘 같은
                # 문서에서 시작하므로 회차 번호를 더해 어긋나게 한다
                k = (counter + rnd["round_no"]) % len(doc_names)
                counter += 1
                if n == 0:
                    doc = list(docs)[k % len(docs)]
                    item["picks"] = [{"doc": doc, "locator": WHOLE}]
                    continue
                rotated = {d: pool[d] for d in doc_names[k:] + doc_names[:k]}
                bundle = pick_sections(rotated, used, 1, n)[0]
                if any((d, s.locator) in used for d, s in bundle):
                    item["reused"] = True
                used |= {(d, s.locator) for d, s in bundle}
                item["picks"] = [{"doc": d, "locator": s.locator} for d, s in bundle]

    # ── 손보기 ──────────────────────────────────────────────────────────

    async def extend(self, template_id: UUID, axis: str, rounds: int) -> PlanResponse:
        """회차 수 늘리기 — 단위를 골고루 배정한 회차를 뒤에 붙이고 조문·힌트도 배정한다(예비 아님)."""
        plan = await self._row_or_fail(template_id, axis)
        if rounds <= plan.rounds:
            raise _fail(f"회차 수는 지금({plan.rounds})보다 커야 한다", "PLAN_EXTEND_INVALID", rounds=rounds)
        placed = Counter(i["unit"] for r in plan.schedule for i in r["items"])
        extra = fill_rounds(plan.targets, plan.rounds + 1, rounds - plan.rounds, plan.per_round, placed)
        schedule = json.loads(json.dumps(plan.schedule)) + extra
        await self._materialize(plan, schedule)
        plan.rounds = rounds
        await self._session.commit()
        return self._to_response(plan, await self._current_hashes(template_id))

    async def _materialize(self, plan: ScenarioPlan, schedule: list[dict]) -> None:
        """새로 배정된(picks·hint 없는) 항목에 조문 또는 힌트를 채우고 plan.schedule에 넣는다."""
        from modules.m1.round_service import RoundService, _axis_uses_documents, _axis_uses_persona

        rsvc = RoundService(self._session)
        _, _, guideline, persona_all, _, docs = await rsvc._inputs(plan.template_id, plan.axis)
        if _axis_uses_documents(guideline, plan.axis):
            kind = axis_kind(plan.axis, True, _axis_uses_persona(plan.axis, guideline, {r.text for r in persona_all}))
            _, _, used = await rsvc._passed_and_queries(plan.template_id, plan.axis)
            used |= {(p["doc"], p["locator"]) for r in schedule for i in r["items"] for p in (i.get("picks") or [])}
            self._assign_picks(schedule, numeric_sections(docs) if kind == "reasoning" else docs, docs, used)
        else:
            plan.hint_pool = assign_hints(schedule, plan.hint_pool)
        plan.schedule = schedule

    async def set_hint(self, template_id: UUID, axis: str, round_no: int, slot: int, hint: str) -> PlanResponse:
        plan = await self._row_or_fail(template_id, axis)
        if not 1 <= round_no <= len(plan.schedule) or not 0 <= slot < len(plan.schedule[round_no - 1]["items"]):
            raise _fail("그런 회차·자리가 없다", "PLAN_SLOT_INVALID", round_no=round_no, slot=slot)
        if plan.schedule[round_no - 1]["round_id"] is not None:
            raise _fail("이미 만든 회차의 힌트는 못 고친다", "PLAN_ROUND_DONE", round_no=round_no)
        schedule = json.loads(json.dumps(plan.schedule))
        schedule[round_no - 1]["items"][slot]["hint"] = hint.strip()
        plan.schedule = schedule
        await self._session.commit()
        return self._to_response(plan, await self._current_hashes(template_id))

    # ── 회차 생성이 쓴다 ────────────────────────────────────────────────

    async def next_round(self, template_id: UUID, axis: str) -> tuple[ScenarioPlan, dict]:
        plan = await self._row_or_fail(template_id, axis)
        if plan.profile_hashes != await self._current_hashes(template_id):
            raise _fail("프로필이 바뀌어 계획이 무효다 — 계획을 새로 만든다", "PLAN_STALE", axis=axis)
        entry = next_pending(plan.schedule)
        if entry is None:
            raise _fail("계획의 회차를 다 만들었다 — 연장하거나 새 계획", "PLAN_EXHAUSTED", axis=axis)
        return plan, entry

    async def mark_round(self, plan: ScenarioPlan, round_no: int, round_id: str) -> None:
        schedule = json.loads(json.dumps(plan.schedule))
        schedule[round_no - 1]["round_id"] = round_id
        plan.schedule = schedule
        await self._session.commit()

    async def rebalance_after_lock(self, rnd: ScenarioRound) -> None:
        """회차가 잠길 때(시스템 채점 시작). FAIL만큼 뒷 회차의 여유 자리를 바꿔치기하고 이력을 남긴다. 커밋은 호출자."""
        from modules.m1.round_service import RoundService

        if rnd.plan_round_no is None:
            return
        plan = await self._row(rnd.template_id, rnd.axis)
        if plan is None:
            return
        items = (
            (await self._session.execute(select(ScenarioRoundItem).where(ScenarioRoundItem.round_id == rnd.id)))
            .scalars()
            .all()
        )
        fails = Counter(i.unit for i in items if i.expert_verdict == "fail")
        rsvc = RoundService(self._session)
        passed, _, _ = await rsvc._passed_and_queries(rnd.template_id, rnd.axis, plan.profile_hashes)
        schedule, entry = rebalance(plan.schedule, rnd.plan_round_no, dict(fails), plan.targets, dict(passed))
        if entry["moved"]:
            await self._materialize(plan, schedule)
        else:
            plan.schedule = schedule
        plan.history = [*plan.history, {**entry, "at": datetime.now(timezone.utc).isoformat()}]
        await self._session.flush()
