"""KOLAS 측정 내부 스키마.

러너 입출력은 전부 이 스키마를 경유한다 (ADR-002). DB 모델과 분리되어 있어
러너를 DB 없이 테스트할 수 있고, 저장은 Celery 태스크가 맡는다.
"""

from pydantic import BaseModel, Field

# 규격 목표치. 속도는 미만, 정확도는 이하다
KOLAS_SPEED_TARGET_MS: float = 300.0
KOLAS_LOSS_TARGET: float = 0.1


class ScenarioOutcome(BaseModel):
    """시나리오 1건의 판정과 시간.

    expert_verdict가 None이면 미판정이다. 기본값을 주지 않는다 --
    검토를 건너뛰어도 Loss가 0으로 나오는 것이 이 프로젝트의 원래 결함이었다.
    """

    scenario_id: str = Field(..., description="시나리오 식별자")
    category: str = Field(..., description="평가 축 (프롬프트/RAG/사고과정/보안/RED팀)")
    expert_verdict: str | None = Field(default=None, description="전문가 판정. None이면 미판정")
    system_verdict: str | None = Field(default=None, description="시스템 판정. None이면 미채점")
    total_ms: float | None = Field(default=None, description="채점 전체 소요 시간")
    llm_api_ms: float | None = Field(default=None, description="LLM 호출 구간 합집합")
    provider_ms: float | None = Field(default=None, description="promptfoo provider 지연")
    framework_ms: float | None = Field(default=None, description="프레임워크 순수 처리 시간")


class CategoryLoss(BaseModel):
    """축 하나의 불일치 집계."""

    category: str
    total: int
    mismatched: int
    loss: float


class LossReport(BaseModel):
    """정확도 지표. Loss = 전문가 판정과 시스템 판정의 불일치율."""

    total: int
    mismatched: int
    loss_overall: float
    by_category: dict[str, CategoryLoss] = Field(default_factory=dict)
    meets_target: bool = Field(..., description=f"Loss <= {KOLAS_LOSS_TARGET}")


class SpeedReport(BaseModel):
    """처리 속도 지표. 채점 단계 framework_ms의 1건당 평균."""

    measured_scenarios: int
    total_framework_ms: float
    average_framework_ms: float
    meets_target: bool = Field(..., description=f"평균 < {KOLAS_SPEED_TARGET_MS}ms")
