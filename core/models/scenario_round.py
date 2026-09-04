"""ScenarioRound / ScenarioRoundItem — M1 회차와 그 안의 시나리오 (PLAN_m1-m2-link.md §6·§10, PLAN_m1-stage3.md).

회차 결과는 S3가 아니라 여기 행이다(결정 1). CSV·MD는 내려받을 때 만든다.
expert_verdict는 다음 회차 배분이 '목표 − PASS'로 읽으므로 3단계부터 둔다(null = 미판정).
"""

from datetime import datetime
from uuid import UUID

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, String, Text, UniqueConstraint, Uuid
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from core.models.base import Base, TimestampMixin


class ScenarioRound(TimestampMixin, Base):
    __tablename__ = "scenario_rounds"
    __table_args__ = (UniqueConstraint("template_id", "axis", "round_no", name="uq_scenario_round_no"),)

    template_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("templates.id", ondelete="CASCADE"), nullable=False, index=True
    )
    axis: Mapped[str] = mapped_column(String(50), nullable=False)
    round_no: Mapped[int] = mapped_column(Integer, nullable=False)
    # generating | generated | locked(전문가 10건 판정 끝) | judged(시스템 판정·F1 끝) | failed
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="generating")
    # {"units": {...}, "order": [...], "targets": {...}, "passed": {...}, "picks": [[{doc, locator}], ...]}
    allocation: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    profile_hashes: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)  # {kind: [sha256, ...]}
    item_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    total_ms: Mapped[float | None] = mapped_column(Float, nullable=True)
    llm_ms: Mapped[float | None] = mapped_column(Float, nullable=True)
    per_item_ms: Mapped[float | None] = mapped_column(Float, nullable=True)
    task_id: Mapped[str | None] = mapped_column(String(100), nullable=True)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    # 시스템 판정 결과(§12): tp/fp/tn/fn·precision·recall·f1·meets_nfr·fail_recall·reason_mismatch
    agreement: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    judge_ms: Mapped[float | None] = mapped_column(Float, nullable=True)
    judged_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # 생성 태스크 안 단계별 ms {deps, prep, llm, convert, save} — 튀는 값이 어디서 새는지 보려고(§9)
    timing: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    # 생성 계획(SPEC_m1-generation-plan)의 몇 번째 회차인지. 계획 없이 만든 옛 회차는 null
    plan_round_no: Mapped[int | None] = mapped_column(Integer, nullable=True)


class ScenarioRoundItem(TimestampMixin, Base):
    __tablename__ = "scenario_round_items"

    round_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("scenario_rounds.id", ondelete="CASCADE"), nullable=False, index=True
    )
    seq: Mapped[int] = mapped_column(Integer, nullable=False)
    scenario_id: Mapped[str] = mapped_column(String(50), nullable=False)
    category: Mapped[str] = mapped_column(String(50), nullable=False)
    sub_category: Mapped[str] = mapped_column(String(100), nullable=False)
    unit: Mapped[str] = mapped_column(String(100), nullable=False)
    query: Mapped[str] = mapped_column(Text, nullable=False)
    context: Mapped[str] = mapped_column(Text, nullable=False, default="")
    expected_answer: Mapped[str] = mapped_column(Text, nullable=False, default="")
    source_document: Mapped[str] = mapped_column(String(300), nullable=False, default="")
    source_locator: Mapped[str] = mapped_column(String(300), nullable=False, default="")
    assertions: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    machine_ok: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    machine_reasons: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    # LLM이 낸 원본(unit·query·context·expected_answer·source_locators·formulas·values).
    # 기계 검사가 왜 걸렸는지 준비 회차에서 확인하는 데 쓴다
    generated: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    # 전문가 판정(§7). pass/fail, FAIL이면 이유 필수(코드 고정 목록), 메모 선택. null = 미판정
    expert_verdict: Mapped[str | None] = mapped_column(String(10), nullable=True)
    expert_reason: Mapped[str | None] = mapped_column(String(50), nullable=True)
    expert_memo: Mapped[str | None] = mapped_column(Text, nullable=True)
    verdict_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # 시스템 판정(§8.2). 기계 검사 실패는 LLM 없이 fail. detail = {source, raw_reason, score, model} 또는 machine_reasons
    system_verdict: Mapped[str | None] = mapped_column(String(10), nullable=True)
    system_reason: Mapped[str | None] = mapped_column(String(50), nullable=True)
    system_detail: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    judged_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # LLM 추천(전문가 판정 보조, 확정 아님) {verdict, reason, rationale, model}
    recommendation: Mapped[dict | None] = mapped_column(JSONB, nullable=True)


class ScenarioPlan(TimestampMixin, Base):
    """축별 생성 계획(SPEC_m1-generation-plan) — 템플릿·축마다 하나. 회차가 잠길 때 재배분해 갱신한다.

    schedule = [{round_no, round_id|null, items:[{unit|null, picks?, hint?, reused?, rebalanced_from?}]}].
    unit null = 예비 슬롯. history = [{at, from_round, fails, moved, shortage}]."""

    __tablename__ = "scenario_plans"
    __table_args__ = (UniqueConstraint("template_id", "axis", name="uq_scenario_plans_template_axis"),)

    template_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("templates.id", ondelete="CASCADE"), nullable=False, index=True
    )
    axis: Mapped[str] = mapped_column(String(50), nullable=False)
    rounds: Mapped[int] = mapped_column(Integer, nullable=False)
    per_round: Mapped[int] = mapped_column(Integer, nullable=False)
    profile_hashes: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    targets: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    schedule: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    hint_pool: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    history: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
