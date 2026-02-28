"""최적화 결과 관련 스키마.

M3 LLM/RAG 최적화 모듈의 결과를 표현하는 내부 표준 데이터 구조를 정의한다.
ADR-002 데이터 아키텍처의 핵심 구현체이다.
"""

from datetime import datetime
from typing import Any
from uuid import UUID, uuid4

from pydantic import BaseModel, Field


class TrialResult(BaseModel):
    """최적화 Trial 결과.

    AutoRAG 최적화의 각 Trial 실행 결과를 표현한다.
    """

    trial_id: int = Field(..., description="Trial 고유 번호")
    config: dict[str, Any] = Field(
        ..., description="노드별 모듈 + 하이퍼파라미터"
    )
    metrics: dict[str, float] = Field(
        ..., description="평가 지표별 점수"
    )
    duration_seconds: float = Field(..., description="실행 시간 (초)")
    status: str = Field(
        ..., description="Trial 상태 (completed, failed, timeout)"
    )


class WeakPoint(BaseModel):
    """약점 분석 결과.

    최적화 과정에서 식별된 성능 약점을 표현한다.
    """

    area: str = Field(
        ..., description="약점 영역 (retrieval, generation, security)"
    )
    metric_name: str = Field(..., description="관련 메트릭명")
    current_score: float = Field(..., description="현재 점수")
    target_score: float = Field(..., description="목표 점수")
    description: str = Field(..., description="약점 설명")


class SuggestedTestCase(BaseModel):
    """추천 테스트 케이스.

    약점 보완을 위해 제안되는 테스트 케이스를 표현한다.
    """

    test_type: str = Field(..., description="제안 테스트 유형")
    focus_area: str = Field(..., description="집중 영역")
    description: str = Field(..., description="제안 설명")
    priority: str = Field(
        ..., description="우선순위 (high, medium, low)"
    )


class OptimizationResult(BaseModel):
    """최적화 결과.

    M3 최적화 모듈의 전체 실행 결과를 표현한다.
    """

    optimization_id: UUID = Field(
        default_factory=uuid4, description="최적화 결과 ID"
    )
    evaluation_id: UUID = Field(
        ..., description="최적화 기반이 된 평가 결과 ID"
    )
    best_config: dict[str, Any] = Field(
        ..., description="최적 파이프라인 설정 (YAML 직렬화 가능)"
    )
    improvement_rate: float = Field(..., description="성능 개선율 (%)")
    trials: list[TrialResult] = Field(
        default_factory=list, description="Trial 결과 목록"
    )
    weak_points: list[WeakPoint] = Field(
        default_factory=list, description="약점 분석 결과 목록"
    )
    suggested_testcases: list[SuggestedTestCase] = Field(
        default_factory=list, description="추천 테스트 케이스 목록"
    )
    total_trials: int = Field(..., description="총 Trial 수")
    best_trial_id: int = Field(..., description="최적 Trial 번호")
    optimized_at: datetime = Field(
        default_factory=datetime.utcnow, description="최적화 시각"
    )
