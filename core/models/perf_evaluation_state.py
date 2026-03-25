"""성능 평가 진행 상태 ORM 모델.

실험별 + 모듈별(M1/M2/M3) 성능 평가 진행 상태를 JSON으로 저장한다.
페이지 이동/새로고침 후에도 이전 진행 상태를 복원할 수 있다.
"""

from uuid import UUID

from sqlalchemy import JSON, String, UniqueConstraint, Uuid, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column

from core.models.base import Base, TimestampMixin


class PerfEvaluationState(TimestampMixin, Base):
    """성능 평가 진행 상태.

    Attributes:
        experiment_id: 실험 FK.
        module: 모듈 식별자 (M1, M2, M3).
        state_json: 프론트엔드 Zustand store 상태를 그대로 저장하는 JSON 필드.
    """

    __tablename__ = "perf_evaluation_states"
    __table_args__ = (
        UniqueConstraint("experiment_id", "module", name="uq_perf_eval_experiment_module"),
    )

    experiment_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey("experiments.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    module: Mapped[str] = mapped_column(
        String(10),
        nullable=False,
    )
    state_json: Mapped[dict] = mapped_column(
        JSON,
        nullable=False,
        default=dict,
    )
