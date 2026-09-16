"""RoundService — 회차의 준비(배분·조문)·저장·조회. LLM·시계는 Celery 태스크가 든다.

PLAN_m1-m2-link.md §6, PLAN_m1-stage3.md 결정 1·2.
"""

from __future__ import annotations

import json
from collections import Counter
from dataclasses import dataclass
from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from core.exceptions import DataGenerationError
from core.models.agent_profile_file import AgentProfileFile
from core.models.scenario_round import ScenarioRound, ScenarioRoundItem
from modules.m1.profile import (
    KINDS,
    VERDICT_NAME,
    Axis,
    Rule,
    Section,
    parse_document,
    parse_guideline,
    parse_instruction,
    parse_persona,
)
from modules.m1.rounds import (
    ABSENT_LOCATOR,
    ANSWER_KEY_NAME,
    VERDICTS,
    Plan,
    agreement,
    axis_kind,
    axis_units,
    fail_reasons,
    machine_check,
    select_pool,
    unit_targets,
)
from modules.m1.rounds import _axis_code as axis_code
from modules.m1.schemas import PoolStatus, PoolUnit, RoundItem, RoundResponse

CSV_FIELDS = [
    "scenario_id",
    "category",
    "sub_category",
    "query",
    "context",
    "expected_answer",
    "source_document",
    "source_locator",
    "assertions",
]
WHOLE = "전체"
# 결과 CSV(SPEC_m1-results-csv) 열. agreement의 양성 = PASS(rounds.agreement 규약)
RESULT_FIELDS = {
    "timing": (
        "axis",
        "round_no",
        "round_id",
        "received_at",
        "succeeded_at",
        "llm_started_at",
        "llm_ended_at",
        "total_ms",
        "llm_ms",
        "system_ms",
        "per_item_ms",
    ),
    "agreement": (
        "axis",
        "round_no",
        "round_id",
        "item_count",
        "expert_pass",
        "expert_fail",
        "system_pass",
        "system_fail",
        "tp",
        "fp",
        "fn",
        "tn",
        "precision",
        "recall",
        "f1",
    ),
}


@dataclass
class PromptInputs:
    instruction: dict[str, Axis]
    common_prose: str
    guideline_rows: list[dict]
    persona: list[Rule] | None
    persona_filename: str | None
    existing_queries: set[str]
    outline: dict[str, list[str]] | None = None  # 문서를 근거로 안 쓰는 축에 주는 문서 개요


def _hashes_of(files: dict[str, list[AgentProfileFile]]) -> dict[str, list[str]]:
    """회차에 남기는 프로필 해시 {kind: [sha256, ...]} — 풀 기준(7단계)도 이것과 같은지로 본다."""
    return {k: [f.sha256 for f in v] for k, v in files.items()}


def _axis_uses_documents(guideline: list[dict], axis_name: str) -> bool:
    """정답형 행이 있는 축이 문서를 쓴다(RAG·사고 과정). 도메인 낱말 없이 가이드라인 모양으로 판정."""
    return any(r["category"] == axis_name and r["name"] == ANSWER_KEY_NAME for r in guideline)


def _axis_uses_persona(axis_name: str, guideline: list[dict], persona_texts: set[str]) -> bool:
    """단위 행 description이 페르소나 규칙 원문이면 그 축은 페르소나를 쓴다(프롬프트)."""
    return any(r["category"] == axis_name and r["description"] in persona_texts for r in guideline)


def _not_found(round_id: UUID) -> DataGenerationError:
    return DataGenerationError(
        message=f"회차를 찾을 수 없습니다: {round_id}",
        error_code="ROUND_NOT_FOUND",
        details={"round_id": str(round_id)},
    )


class RoundService:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    # ── 프로필 읽기 ──────────────────────────────────────────────────────

    async def _profile(self, template_id: UUID) -> dict[str, list[AgentProfileFile]]:
        stmt = (
            select(AgentProfileFile)
            .where(AgentProfileFile.template_id == template_id)
            .order_by(AgentProfileFile.filename)
        )
        rows = (await self._session.execute(stmt)).scalars().all()
        by_kind = {k: [r for r in rows if r.kind == k] for k in KINDS}
        missing = [k for k, v in by_kind.items() if not v]
        if missing:
            raise DataGenerationError(
                message=f"프로필이 갖춰지지 않았다. 없는 종류: {missing}",
                error_code="PROFILE_INCOMPLETE",
                details={"missing": missing},
            )
        return by_kind

    async def _inputs(self, template_id: UUID, axis: str):
        """프로필 4종을 읽고 파싱한다. (files, instruction, guideline, persona_all, common_prose, docs)."""
        files = await self._profile(template_id)
        guideline = parse_guideline(files["guideline"][0].content)
        instruction = parse_instruction(files["instruction"][0].content)
        if axis not in instruction or axis not in {r["category"] for r in guideline}:
            raise DataGenerationError(
                message=f"축이 프로필에 없다: {axis}",
                error_code="ROUND_AXIS_UNKNOWN",
                details={"axis": axis, "known": list(instruction)},
            )
        persona_all = parse_persona(files["persona"][0].content)
        common_prose = files["instruction"][0].content.split("\n## ", 1)[0].strip()
        docs = {f.filename: parse_document(f.content)[0] for f in files["documents"]}
        return files, instruction, guideline, persona_all, common_prose, docs

    @staticmethod
    def _whole(doc: str, sections: list[Section]) -> Section:
        return Section(WHOLE, doc, " ".join(s.body for s in sections))

    async def _passed_and_queries(
        self, template_id: UUID, axis: str, current_hashes: dict | None = None
    ) -> tuple[Counter, set[str], set[tuple[str, str]]]:
        """(단위별 전문가 PASS 수, 축의 모든 질의, 쓴 조문 (파일명, locator)).

        current_hashes를 주면 PASS는 프로필 해시가 그것과 같은 회차만 센다(7단계 풀 기준 — 파일을
        고치면 풀이 비고 배분이 처음부터 다시 간다). 질의·조문 중복은 모든 회차를 본다."""
        stmt = (
            select(
                ScenarioRoundItem.unit,
                ScenarioRoundItem.query,
                ScenarioRoundItem.expert_verdict,
                ScenarioRoundItem.source_document,
                ScenarioRoundItem.source_locator,
                ScenarioRound.profile_hashes,
            )
            .join(ScenarioRound, ScenarioRound.id == ScenarioRoundItem.round_id)
            .where(ScenarioRound.template_id == template_id, ScenarioRound.axis == axis)
        )
        passed: Counter = Counter()
        queries: set[str] = set()
        used: set[tuple[str, str]] = set()
        for unit, query, verdict, doc, loc, hashes in (await self._session.execute(stmt)).all():
            queries.add(query)
            if verdict == "pass" and (current_hashes is None or hashes == current_hashes):
                passed[unit] += 1
            if loc == ABSENT_LOCATOR or not doc:
                continue
            # source_document "a.md, b.md" ↔ source_locator "a 제12조 · b 제7조"
            for d, part in zip(doc.split(", "), loc.split(" · "), strict=False):
                used.add((d, part.split(" ", 1)[-1]))
        return passed, queries, used

    def _prompt_inputs(
        self, files, instruction, guideline, persona_all, common_prose, axis, queries, docs
    ) -> PromptInputs:
        uses_persona = _axis_uses_persona(axis, guideline, {r.text for r in persona_all})
        # 문서를 근거로 안 쓰는 축(프롬프트·보안·RED팀)에는 문서 개요만 준다 — hallucination이 실제 조문 목록을 안다
        outline = (
            None if _axis_uses_documents(guideline, axis) else {d: [x.title for x in secs] for d, secs in docs.items()}
        )
        return PromptInputs(
            instruction,
            common_prose,
            guideline,
            persona_all if uses_persona else None,
            files["persona"][0].filename if uses_persona else None,
            queries,
            outline,
        )

    # ── 준비 ────────────────────────────────────────────────────────────

    def _bundles_from_picks(
        self, picks: list[list[dict]], docs: dict[str, list[Section]]
    ) -> list[list[tuple[str, Section]]]:
        """allocation.picks / 계획 항목의 picks → (문서, 조문) 묶음. WHOLE은 문서 전문."""
        by_key = {(d, s.locator): s for d, secs in docs.items() for s in secs}
        return [
            [
                (
                    p["doc"],
                    (
                        self._whole(p["doc"], docs[p["doc"]])
                        if p["locator"] == WHOLE
                        else by_key[(p["doc"], p["locator"])]
                    ),
                )
                for p in pick
            ]
            for pick in picks
        ]

    async def prepare(self, template_id: UUID, axis: str) -> tuple[ScenarioRound, Plan, PromptInputs]:
        """계획의 다음 회차를 그대로 쓴다(SPEC_m1-generation-plan) — 배분·조문 고르기는 계획이 했다."""
        from modules.m1.plan_service import PlanService

        files, instruction, guideline, persona_all, common_prose, docs = await self._inputs(template_id, axis)
        psvc = PlanService(self._session)
        plan_row, entry = await psvc.next_round(template_id, axis)
        picked = [i["unit"] for i in entry["items"]]
        hints = [i.get("hint") for i in entry["items"]]
        bundles = self._bundles_from_picks([i.get("picks") or [] for i in entry["items"]], docs)
        plan = Plan(axis=axis, units=picked, bundles=bundles, hints=hints)
        targets = plan_row.targets
        passed, queries, _ = await self._passed_and_queries(template_id, axis, _hashes_of(files))

        uses_docs = _axis_uses_documents(guideline, axis)
        uses_persona = _axis_uses_persona(axis, guideline, {r.text for r in persona_all})
        g = {r["name"]: r for r in guideline if r["category"] == axis}

        max_no = (
            await self._session.execute(
                select(func.coalesce(func.max(ScenarioRound.round_no), 0)).where(
                    ScenarioRound.template_id == template_id, ScenarioRound.axis == axis
                )
            )
        ).scalar_one()
        rnd = ScenarioRound(
            template_id=template_id,
            axis=axis,
            round_no=max_no + 1,
            status="generating",
            allocation={
                "units": dict(Counter(picked)),
                "order": picked,
                "targets": targets,
                "passed": dict(passed),
                "picks": [[{"doc": d, "locator": s.locator} for d, s in b] for b in bundles],
                "hints": hints,
                "plan_round_no": entry["round_no"],
                # 전문가 화면 스냅샷(§7) — 조회 때 프로필을 다시 읽지 않고, 그때 본 것이 남는다
                "axis_kind": axis_kind(axis, uses_docs, uses_persona),
                "unit_descriptions": {u: g.get(u, {}).get("description", "") for u in dict.fromkeys(picked)},
                "verdict_text": g.get(VERDICT_NAME, {}).get("rubric", ""),
                "prose": instruction[axis].prose,
            },
            profile_hashes=_hashes_of(files),
            plan_round_no=entry["round_no"],
        )
        self._session.add(rnd)
        await self._session.commit()
        await self._session.refresh(rnd)
        await psvc.mark_round(plan_row, entry["round_no"], str(rnd.id))
        return (
            rnd,
            plan,
            self._prompt_inputs(files, instruction, guideline, persona_all, common_prose, axis, queries, docs),
        )

    async def load_plan(self, round_id: UUID) -> tuple[ScenarioRound, Plan, PromptInputs]:
        """회차 행의 allocation(order·picks)에서 Plan을 되살린다. Celery 태스크가 쓴다."""
        rnd = await self._session.get(ScenarioRound, round_id)
        if rnd is None:
            raise _not_found(round_id)
        files, instruction, guideline, persona_all, common_prose, docs = await self._inputs(rnd.template_id, rnd.axis)
        bundles = self._bundles_from_picks(rnd.allocation["picks"], docs)
        hints = list(rnd.allocation.get("hints") or [None] * len(rnd.allocation["order"]))
        plan = Plan(axis=rnd.axis, units=list(rnd.allocation["order"]), bundles=bundles, hints=hints)
        _, queries, _ = await self._passed_and_queries(rnd.template_id, rnd.axis)
        return (
            rnd,
            plan,
            self._prompt_inputs(files, instruction, guideline, persona_all, common_prose, rnd.axis, queries, docs),
        )

    # ── 저장 ────────────────────────────────────────────────────────────

    async def save_items(
        self, round_id: UUID, rows: list[dict], items: list[dict], plan: Plan, existing_queries: set[str]
    ) -> ScenarioRound:
        rnd = await self._session.get(ScenarioRound, round_id)
        if rnd is None:
            raise _not_found(round_id)
        seen = set(existing_queries)
        for seq, (row, item, bundle) in enumerate(zip(rows, items, plan.bundles, strict=True), 1):
            check = machine_check(row, item, bundle, seen)
            seen.add(row["query"])
            self._session.add(
                ScenarioRoundItem(
                    round_id=round_id,
                    seq=seq,
                    scenario_id=row["scenario_id"],
                    category=row["category"],
                    sub_category=row["sub_category"],
                    unit=item["unit"],
                    query=row["query"],
                    context=row["context"],
                    expected_answer=row["expected_answer"],
                    source_document=row["source_document"],
                    source_locator=row["source_locator"],
                    assertions=json.loads(row["assertions"]),
                    machine_ok=check["ok"],
                    machine_reasons=check["reasons"],
                    generated=item,
                )
            )
        rnd.status = "generated"
        rnd.item_count = len(rows)
        await self._session.commit()
        await self._session.refresh(rnd)
        return rnd

    async def set_timing(self, round_id: UUID, total_ms: float, llm_ms: float, steps: dict | None = None) -> None:
        rnd = await self._session.get(ScenarioRound, round_id)
        if rnd is None:
            raise _not_found(round_id)
        rnd.total_ms, rnd.llm_ms = total_ms, llm_ms
        rnd.timing = steps
        rnd.per_item_ms = round(max(total_ms - llm_ms, 0.0) / max(rnd.item_count, 1), 3)
        await self._session.commit()

    async def set_task(self, round_id: UUID, task_id: str) -> None:
        rnd = await self._session.get(ScenarioRound, round_id)
        if rnd is None:
            raise _not_found(round_id)
        rnd.task_id = task_id
        await self._session.commit()

    async def fail(self, round_id: UUID, error: str) -> None:
        rnd = await self._session.get(ScenarioRound, round_id)
        if rnd is None:
            raise _not_found(round_id)
        rnd.status, rnd.error = "failed", error[:2000]
        await self._session.commit()

    # ── 전문가 판정 (§7) ─────────────────────────────────────────────────

    async def record_verdict(
        self, round_id: UUID, seq: int, verdict: str, reason: str | None, memo: str | None
    ) -> RoundResponse:
        """pass/fail 저장. fail은 이유 필수. 10건이 다 차도 잠그지 않는다 — 잠금은 시스템 채점 시작(lock_for_judging)이
        한다 (2026-09-09 사용자 결정: 채점 전까지는 몇 번이든 고칠 수 있어야 한다)."""
        rnd = await self._session.get(ScenarioRound, round_id)
        if rnd is None:
            raise _not_found(round_id)
        if rnd.status in ("locked", "judged"):
            raise DataGenerationError(
                message="시스템 채점이 시작되어 잠긴 회차다. 판정은 더 바꿀 수 없다",
                error_code="ROUND_LOCKED",
                details={"round_id": str(round_id)},
            )
        if rnd.status != "generated":
            raise DataGenerationError(
                message=f"판정할 수 없는 상태다: {rnd.status}",
                error_code="ROUND_NOT_JUDGEABLE",
                details={"status": rnd.status},
            )
        item = (
            await self._session.execute(
                select(ScenarioRoundItem).where(ScenarioRoundItem.round_id == round_id, ScenarioRoundItem.seq == seq)
            )
        ).scalar_one_or_none()
        if item is None:
            raise DataGenerationError(
                message=f"회차에 {seq}번 항목이 없다", error_code="ROUND_ITEM_NOT_FOUND", details={"seq": seq}
            )
        if verdict not in VERDICTS:
            raise DataGenerationError(
                message=f"판정값은 pass/fail이다: {verdict}", error_code="VERDICT_INVALID", details={"verdict": verdict}
            )
        allowed = fail_reasons(rnd.allocation.get("axis_kind", "answer_key"))
        if verdict == "fail":
            if not reason:
                raise DataGenerationError(
                    message="FAIL은 이유가 필요하다", error_code="VERDICT_REASON_REQUIRED", details={"allowed": allowed}
                )
            if reason not in allowed:
                raise DataGenerationError(
                    message=f"이 축의 이유 목록에 없다: {reason}",
                    error_code="VERDICT_REASON_INVALID",
                    details={"allowed": allowed},
                )
        item.expert_verdict = verdict
        item.expert_reason = reason if verdict == "fail" else None
        item.expert_memo = ((memo or "").strip() or None) if verdict == "fail" else None
        item.verdict_at = datetime.now(timezone.utc)
        await self._session.commit()
        return self._to_response(rnd, await self._items(round_id))

    async def lock_for_judging(self, round_id: UUID) -> ScenarioRound:
        """시스템 채점 시작 — 10건 판정이 다 있으면 회차를 잠그고 생성 계획을 갱신한다(FAIL만큼 뒷 회차 바꿔치기).
        이미 잠긴(또는 판정된) 회차는 그대로 돌려준다(다시 실행)."""
        rnd = await self._session.get(ScenarioRound, round_id)
        if rnd is None:
            raise _not_found(round_id)
        if rnd.status != "generated":
            return rnd
        items = await self._items(round_id)
        missing = [i.seq for i in items if not i.expert_verdict]
        if missing:
            raise DataGenerationError(
                message=f"전문가 판정이 {len(missing)}건 남아 있다 — 다 판정한 뒤 시스템 채점을 시작한다",
                error_code="VERDICT_INCOMPLETE",
                details={"missing": missing},
            )
        rnd.status = "locked"
        from modules.m1.plan_service import PlanService

        await PlanService(self._session).rebalance_after_lock(rnd)
        await self._session.commit()
        return rnd

    # ── 7단계: 축 풀 확정·내려받기 ───────────────────────────────────────

    async def _pool(self, template_id: UUID, axis: str) -> tuple[dict[str, int], dict, list[ScenarioRoundItem]]:
        """(단위별 목표, 지금 해시, 풀 항목 — 해시가 같은 회차의 PASS를 회차 만든 순·seq 순으로)."""
        files, instruction, guideline, *_ = await self._inputs(template_id, axis)
        hashes = _hashes_of(files)
        targets = unit_targets(instruction[axis], axis_units(axis, guideline))
        stmt = (
            select(ScenarioRoundItem, ScenarioRound.profile_hashes)
            .join(ScenarioRound, ScenarioRound.id == ScenarioRoundItem.round_id)
            .where(
                ScenarioRound.template_id == template_id,
                ScenarioRound.axis == axis,
                ScenarioRoundItem.expert_verdict == "pass",
            )
            .order_by(ScenarioRound.created_at, ScenarioRoundItem.seq)
        )
        items = [it for it, h in (await self._session.execute(stmt)).all() if h == hashes]
        return targets, hashes, items

    async def pool_status(self, template_id: UUID, axis: str) -> PoolStatus:
        targets, hashes, items = await self._pool(template_id, axis)
        passed = Counter(i.unit for i in items)
        units = [PoolUnit(unit=u, target=t, passed=min(passed[u], t)) for u, t in targets.items()]
        total = sum(u.passed for u in units)
        return PoolStatus(
            axis=axis,
            units=units,
            total_target=sum(targets.values()),
            total_passed=total,
            complete=total >= sum(targets.values()),
            hashes=hashes,
        )

    async def pool_rows(self, template_id: UUID, axis: str) -> list[dict]:
        """확정 CSV 행 — 단위마다 목표까지 뽑고 번호를 S-<축코드>-001부터 다시 붙인다."""
        targets, _, items = await self._pool(template_id, axis)
        picked = select_pool([{"unit": i.unit, "item": i} for i in items], targets)
        code = axis_code(axis)
        return [
            {
                **{k: getattr(p["item"], k) for k in CSV_FIELDS if k not in ("scenario_id", "assertions")},
                "scenario_id": f"S-{code}-{n:03d}",
                "assertions": json.dumps(p["item"].assertions, ensure_ascii=False),
            }
            for n, p in enumerate(picked, 1)
        ]

    # ── 올린 문서 본문 (판정 재료·전문가 화면) ──────────────────────────

    async def documents_text(self, template_id: UUID, expected_hashes: list[str] | None = None) -> dict[str, str]:
        """{파일명: 본문}. expected_hashes(회차의 profile_hashes["documents"])를 주면 지금 문서와
        다를 때 빈 dict — 회차를 만든 뒤 문서를 바꿨으면 그 문서로 판정하지 않는다."""
        stmt = (
            select(AgentProfileFile)
            .where(AgentProfileFile.template_id == template_id, AgentProfileFile.kind == "documents")
            .order_by(AgentProfileFile.filename)
        )
        rows = (await self._session.execute(stmt)).scalars().all()
        if expected_hashes is not None and [r.sha256 for r in rows] != list(expected_hashes):
            return {}
        return {r.filename: r.content for r in rows}

    # ── LLM 추천 (전문가 판정 보조 — 확정 아님) ─────────────────────────

    async def recommend_inputs(self, round_id: UUID) -> tuple[ScenarioRound, list[ScenarioRoundItem]]:
        """판정 중(generated)인 회차와 항목. 잠긴 회차엔 추천할 것이 없다."""
        rnd = await self._session.get(ScenarioRound, round_id)
        if rnd is None:
            raise _not_found(round_id)
        if rnd.status != "generated":
            raise DataGenerationError(
                message=f"판정 중인 회차만 추천을 받는다 (지금: {rnd.status})",
                error_code="ROUND_NOT_RECOMMENDABLE",
                details={"status": rnd.status},
            )
        return rnd, await self._items(round_id)

    async def set_recommendation(self, round_id: UUID, seq: int, rec: dict) -> None:
        """건별로 바로 커밋한다 — 도중에 죽어도 거기까지는 남는다."""
        item = (
            await self._session.execute(
                select(ScenarioRoundItem).where(ScenarioRoundItem.round_id == round_id, ScenarioRoundItem.seq == seq)
            )
        ).scalar_one_or_none()
        if item is None:
            raise DataGenerationError(
                message=f"회차에 {seq}번 항목이 없다", error_code="ROUND_ITEM_NOT_FOUND", details={"seq": seq}
            )
        item.recommendation = rec
        await self._session.commit()

    # ── 시스템 판정 (§8.2·§12) ───────────────────────────────────────────

    async def judge_inputs(self, round_id: UUID) -> tuple[ScenarioRound, list[ScenarioRoundItem]]:
        """잠긴(또는 이미 판정된) 회차와 항목. 잠금은 lock_for_judging이 한다 — 잠기기 전엔 시스템 판정을 돌리지 않는다(§7)."""
        rnd = await self._session.get(ScenarioRound, round_id)
        if rnd is None:
            raise _not_found(round_id)
        if rnd.status not in ("locked", "judged"):
            raise DataGenerationError(
                message=f"전문가 판정이 끝나 잠긴 회차만 시스템 판정을 돌린다 (지금: {rnd.status})",
                error_code="ROUND_NOT_LOCKED",
                details={"status": rnd.status},
            )
        return rnd, await self._items(round_id)

    async def set_system_verdict(
        self, round_id: UUID, seq: int, verdict: str, reason: str | None, detail: dict
    ) -> None:
        """건별로 바로 커밋한다 — 도중에 죽어도 거기까지는 남는다."""
        item = (
            await self._session.execute(
                select(ScenarioRoundItem).where(ScenarioRoundItem.round_id == round_id, ScenarioRoundItem.seq == seq)
            )
        ).scalar_one_or_none()
        if item is None:
            raise DataGenerationError(
                message=f"회차에 {seq}번 항목이 없다", error_code="ROUND_ITEM_NOT_FOUND", details={"seq": seq}
            )
        item.system_verdict = verdict
        item.system_reason = reason if verdict == "fail" else None
        item.system_detail = detail
        item.judged_at = datetime.now(timezone.utc)
        await self._session.commit()

    async def set_system_refused(self, round_id: UUID, seq: int, error: str) -> None:
        """채점기(LLM)가 거부한 항목 — 판정 없이 흔적만 남긴다(system_detail.source='refused'). 회차는 안 멈춘다.
        2026-09-16 서버 실측: OpenAI cyber_policy 필터가 공격 질의 하나(1,684자)를 47분간 거부하다 통과 — 같은 입력이라
        코드로 못 막는다. 통과한 항목은 살리고 이 항목만 필터가 풀린 뒤 다시 채점한다(SPEC_m1-judge-refusal)."""
        item = (
            await self._session.execute(
                select(ScenarioRoundItem).where(ScenarioRoundItem.round_id == round_id, ScenarioRoundItem.seq == seq)
            )
        ).scalar_one_or_none()
        if item is None:
            raise DataGenerationError(
                message=f"회차에 {seq}번 항목이 없다", error_code="ROUND_ITEM_NOT_FOUND", details={"seq": seq}
            )
        item.system_verdict = None
        item.system_reason = None
        item.system_detail = {"source": "refused", "error": error[:500]}
        item.judged_at = None
        await self._session.commit()

    async def finish_judging(self, round_id: UUID, judge_ms: float) -> RoundResponse:
        """10건이 다 판정됐으면 judged + F1. 거부된 항목이 남았으면 locked 그대로 두고 error에 건수를 적는다(다시 채점 대상)."""
        rnd, items = await self.judge_inputs(round_id)
        refused = [i.seq for i in items if not i.system_verdict]
        rnd.judge_ms = round((rnd.judge_ms or 0.0) + judge_ms, 3) if rnd.status == "locked" else judge_ms
        if refused:
            # judged 회차를 다시 돌리다 거부되면 잠김으로 되돌린다 — 판정 완료 표시와 옛 F1이 남으면 안 된다
            rnd.status = "locked"
            rnd.agreement = None
            rnd.judged_at = None
            rnd.error = f"채점기 거부 {len(refused)}건 (항목 {', '.join(map(str, refused))}) — 필터가 풀린 뒤 다시 채점"
            await self._session.commit()
            return self._to_response(rnd, await self._items(round_id))
        rnd.agreement = agreement([RoundItem.model_validate(i).model_dump() for i in items])
        rnd.judged_at = datetime.now(timezone.utc)
        rnd.status = "judged"
        rnd.error = None
        await self._session.commit()
        return self._to_response(rnd, await self._items(round_id))

    async def judge_failed(self, round_id: UUID, error: str) -> None:
        rnd = await self._session.get(ScenarioRound, round_id)
        if rnd is None:
            raise _not_found(round_id)
        rnd.error = error[:2000]  # status는 locked 그대로 — 다시 돌릴 수 있다
        await self._session.commit()

    # ── 조회 ────────────────────────────────────────────────────────────

    async def _items(self, round_id: UUID) -> list[ScenarioRoundItem]:
        stmt = select(ScenarioRoundItem).where(ScenarioRoundItem.round_id == round_id).order_by(ScenarioRoundItem.seq)
        return list((await self._session.execute(stmt)).scalars().all())

    def _to_response(self, rnd: ScenarioRound, items: list[ScenarioRoundItem]) -> RoundResponse:
        return RoundResponse(
            id=rnd.id,
            template_id=rnd.template_id,
            axis=rnd.axis,
            round_no=rnd.round_no,
            status=rnd.status,
            allocation=rnd.allocation,
            profile_hashes=rnd.profile_hashes,
            item_count=rnd.item_count,
            total_ms=rnd.total_ms,
            llm_ms=rnd.llm_ms,
            per_item_ms=rnd.per_item_ms,
            task_id=rnd.task_id,
            error=rnd.error,
            created_at=rnd.created_at,
            verdict_completed=sum(1 for i in items if i.expert_verdict),
            agreement=rnd.agreement,
            judge_ms=rnd.judge_ms,
            judged_at=rnd.judged_at,
            timing=rnd.timing,
            plan_round_no=rnd.plan_round_no,
            fail_reasons=fail_reasons(rnd.allocation.get("axis_kind", "answer_key")),
            items=[RoundItem.model_validate(i) for i in items],
        )

    async def get(self, round_id: UUID) -> RoundResponse:
        rnd = await self._session.get(ScenarioRound, round_id)
        if rnd is None:
            raise _not_found(round_id)
        return self._to_response(rnd, await self._items(round_id))

    async def list(self, template_id: UUID, axis: str | None = None) -> list[RoundResponse]:
        stmt = (
            select(ScenarioRound)
            .where(ScenarioRound.template_id == template_id)
            .order_by(ScenarioRound.axis, ScenarioRound.round_no.desc())
        )
        if axis:
            stmt = stmt.where(ScenarioRound.axis == axis)
        out = []
        for rnd in (await self._session.execute(stmt)).scalars().all():
            out.append(self._to_response(rnd, await self._items(rnd.id)))
        return out

    async def result_rows(self, template_id: UUID, kind: str) -> tuple[list[str], list[dict]]:
        """결과 CSV(SPEC_m1-results-csv) — 회차 1건 = 1행, 전 축, 축·회차 순. (열 이름, 행) 반환.

        kind=timing: 시각 4개(새 회차만 있음, 옛 회차는 빈칸)·ms. kind=agreement: 판정 수·혼동행렬·F1(채점 전이면 빈칸)."""
        stmt = (
            select(ScenarioRound)
            .where(ScenarioRound.template_id == template_id)
            .order_by(ScenarioRound.axis, ScenarioRound.round_no)
        )
        rows = []
        for rnd in (await self._session.execute(stmt)).scalars().all():
            head = {"axis": rnd.axis, "round_no": rnd.round_no, "round_id": str(rnd.id)}
            if kind == "timing":
                t = rnd.timing or {}
                has = rnd.total_ms is not None and rnd.llm_ms is not None
                rows.append(
                    {
                        **head,
                        **{k: t.get(k, "") for k in ("received_at", "succeeded_at", "llm_started_at", "llm_ended_at")},
                        "total_ms": rnd.total_ms if has else "",
                        "llm_ms": rnd.llm_ms if has else "",
                        "system_ms": round(rnd.total_ms - rnd.llm_ms, 3) if has else "",
                        "per_item_ms": rnd.per_item_ms if has else "",
                    }
                )
            else:
                items = await self._items(rnd.id)
                ev = Counter(i.expert_verdict for i in items)
                sv = Counter(i.system_verdict for i in items)
                ag = rnd.agreement or {}
                rows.append(
                    {
                        **head,
                        "item_count": rnd.item_count,
                        "expert_pass": ev["pass"],
                        "expert_fail": ev["fail"],
                        "system_pass": sv["pass"],
                        "system_fail": sv["fail"],
                        **{k: ag.get(k, "") for k in ("tp", "fp", "fn", "tn", "precision", "recall", "f1")},
                    }
                )
        return list(RESULT_FIELDS[kind]), rows

    async def rows_for_download(self, round_id: UUID) -> list[dict]:
        await self.get(round_id)
        return [
            {
                **{k: getattr(i, k) for k in CSV_FIELDS if k != "assertions"},
                "assertions": json.dumps(i.assertions, ensure_ascii=False),
            }
            for i in await self._items(round_id)
        ]
