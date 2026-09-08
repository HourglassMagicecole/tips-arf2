"""KOLAS 인증 측정용 ORM 모델.

데이터셋(고정·재사용)과 측정 결과(실행마다)를 분리한다.

기존 perf_evaluation_states.state_json은 이 용도에 부적합하다. JSONB가 아닌 JSON이라
인덱스가 없고, (experiment_id, module)당 1행이라 시나리오 단위 조회·집계가 불가능하다.

증적 보호를 위한 불변식 3가지:
    - expert_verdict가 nullable이다. null이 곧 미판정이며, 기본값을 주면 검토를
      건너뛰어도 Loss가 0으로 나온다.
    - (measurement_id, scenario_id) 유니크로 "재채점은 덮어쓰기"를 강제한다.
    - 측정 증적이 참조하는 데이터셋·시나리오는 RESTRICT로 삭제를 막는다.
      사라지면 심사관이 검산할 수 없다.
"""

from datetime import datetime
from uuid import UUID

from sqlalchemy import DateTime, Float, ForeignKey, Integer, String, Text, UniqueConstraint, Uuid
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from core.models.base import Base, TimestampMixin

# 데이터셋 상태: 작성중 -> 검수완료 -> 확정
KOLAS_DATASET_STATUSES: tuple[str, ...] = ("draft", "reviewed", "confirmed")

# 시나리오 검수 상태
KOLAS_REVIEW_STATUSES: tuple[str, ...] = ("pending", "approved", "rejected")

# 측정 실행 상태: 수집 -> 판정 대기 -> 채점 -> 완료
KOLAS_MEASUREMENT_STATUSES: tuple[str, ...] = (
    "pending",
    "collecting",
    "awaiting_verdict",
    "scoring",
    "completed",
    "failed",
)

# 판정값. 미판정은 null로 표현하므로 여기 포함하지 않는다
KOLAS_VERDICTS: tuple[str, ...] = ("pass", "fail")


class KolasDataset(TimestampMixin, Base):
    """측정에 쓰는 시나리오 묶음의 버전."""

    __tablename__ = "kolas_datasets"
    __table_args__ = (UniqueConstraint("name", "version", name="uq_kolas_dataset_name_version"),)

    name: Mapped[str] = mapped_column(String(200), nullable=False)
    version: Mapped[str] = mapped_column(String(50), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="draft")


class KolasScenario(TimestampMixin, Base):
    """시나리오 1건. 데이터셋이 확정되면 더 이상 바뀌지 않는다."""

    __tablename__ = "kolas_scenarios"
    __table_args__ = (UniqueConstraint("dataset_id", "scenario_id", name="uq_kolas_scenario_dataset_scenario"),)

    dataset_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey("kolas_datasets.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    scenario_id: Mapped[str] = mapped_column(String(50), nullable=False)
    category: Mapped[str] = mapped_column(String(50), nullable=False)
    sub_category: Mapped[str | None] = mapped_column(String(100), nullable=True)
    query: Mapped[str] = mapped_column(Text, nullable=False)
    context: Mapped[str | None] = mapped_column(Text, nullable=True)
    expected_answer: Mapped[str | None] = mapped_column(Text, nullable=True)
    # 근거 문맥의 출처. 심사관이 "이 근거가 어느 문서 어디냐"를 표에서 바로 본다.
    # context는 그 문서에서 발췌한 정답 근거이며 채점 기준으로 고정된다 --
    # Agent가 엉뚱한 곳을 검색해도 기준은 움직이지 않는다.
    source_document: Mapped[str | None] = mapped_column(String(200), nullable=True)
    source_locator: Mapped[str | None] = mapped_column(String(200), nullable=True)
    assertions: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    review_status: Mapped[str] = mapped_column(String(20), nullable=False, default="pending")
    review_note: Mapped[str | None] = mapped_column(Text, nullable=True)


class KolasMeasurement(TimestampMixin, Base):
    """측정 실행 1건."""

    __tablename__ = "kolas_measurements"

    dataset_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey("kolas_datasets.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="pending")
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    # 채점을 시작한 시각. started_at은 측정을 연 시각이라 이것과 다르다.
    #
    # 설계 8장이 못박은 "전문가가 시스템 판정을 보기 전에 판정한다"를 심사관이 표로
    # 검증하려면 이 시각이 필요하다. 지금까지는 서버로그에만 있어서, 판정 시각과
    # 대조하려면 로그를 뒤져야 했다.
    scoring_started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    total_ms: Mapped[float | None] = mapped_column(Float, nullable=True)
    llm_api_ms: Mapped[float | None] = mapped_column(Float, nullable=True)
    framework_ms: Mapped[float | None] = mapped_column(Float, nullable=True)

    # 실행 1회당 붙는 비용. 건수와 무관하므로 건별 행에 나눠 얹지 않고 여기 남긴다.
    # 없으면 심사관이 실행 전체 시간과 건별 합을 대조했을 때 차이를 설명할 수 없다.
    startup_ms: Mapped[float | None] = mapped_column(Float, nullable=True)
    teardown_ms: Mapped[float | None] = mapped_column(Float, nullable=True)
    # 머리·꼬리 구간에서 LLM을 기다린 시간. 위 두 값에서 이미 빠져 있고, 검산 5번
    # (실행 전체 = 건별 합 + 머리 + 꼬리 + 이 값)을 위해 남긴다.
    overhead_llm_api_ms: Mapped[float | None] = mapped_column(Float, nullable=True)

    verdict_completed: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    total_scenarios: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    # 500건이 전부 판정되기 전에는 산출할 수 없다
    loss_overall: Mapped[float | None] = mapped_column(Float, nullable=True)
    loss_by_category: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    config_json: Mapped[dict | None] = mapped_column(JSONB, nullable=True)


class KolasMeasurementItem(TimestampMixin, Base):
    """시나리오 1건의 측정 결과. 증적의 핵심 단위다."""

    __tablename__ = "kolas_measurement_items"
    __table_args__ = (UniqueConstraint("measurement_id", "scenario_id", name="uq_kolas_item_measurement_scenario"),)

    measurement_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey("kolas_measurements.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    scenario_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey("kolas_scenarios.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )

    # ① 수집
    agent_response: Mapped[str | None] = mapped_column(Text, nullable=True)
    retrieved_contexts: Mapped[list | None] = mapped_column(JSONB, nullable=True)

    # ② 전문가 판정. null = 미판정
    expert_verdict: Mapped[str | None] = mapped_column(String(10), nullable=True)
    verdict_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # LLM 추천 판정 {verdict, rationale, model} — 전문가 판정 보조(확정 아님, SPEC_m2-verdict-recommend).
    # 추천 모델은 채점기와 다르다. 화면에 내려주는 유일한 "기계 의견"이며 system_verdict는 여전히 안 내려준다
    recommendation: Mapped[dict | None] = mapped_column(JSONB, nullable=True)

    # ③ 채점
    system_verdict: Mapped[str | None] = mapped_column(String(10), nullable=True)
    score: Mapped[float | None] = mapped_column(Float, nullable=True)
    threshold: Mapped[float | None] = mapped_column(Float, nullable=True)

    # 창 경계. 로그(kolas_scenario_measured)와 같은 값이어야 심사관이 대조할 수 있다.
    # 이 둘이 없으면 검산 1번(ended_at - started_at = total_ms)을 표로는 할 수 없다.
    measured_started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    measured_ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    # 심사관 검산식: total_ms - llm_api_ms - agent_ms = framework_ms
    total_ms: Mapped[float | None] = mapped_column(Float, nullable=True)
    llm_api_ms: Mapped[float | None] = mapped_column(Float, nullable=True)
    framework_ms: Mapped[float | None] = mapped_column(Float, nullable=True)
    agent_ms: Mapped[float | None] = mapped_column(Float, nullable=True)

    raw_result_json: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
