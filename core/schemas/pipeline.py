"""파이프라인 관련 스키마.

M1→M2→M3 파이프라인의 설정, 상태, 진행률을 표현하는 내부 표준 데이터 구조를 정의한다.
ADR-004 파이프라인 오케스트레이션의 상태 머신 준비 코드이다.
"""

from datetime import datetime
from enum import Enum
from typing import Any
from uuid import UUID

from pydantic import BaseModel, Field


class PipelineStage(str, Enum):
    """파이프라인 진행 단계.

    9개 상태로 파이프라인 진행을 표현한다.
    """

    IDLE = "idle"
    M1_RUNNING = "m1_running"
    M1_COMPLETED = "m1_completed"
    M2_RUNNING = "m2_running"
    M2_COMPLETED = "m2_completed"
    M3_RUNNING = "m3_running"
    M3_COMPLETED = "m3_completed"
    COMPLETED = "completed"
    FAILED = "failed"

    def __str__(self) -> str:
        return self.value


class PipelineConfig(BaseModel):
    """파이프라인 실행 설정.

    각 모듈별 설정과 실행 여부를 지정한다.
    """

    experiment_id: UUID = Field(..., description="연결된 실험 ID")
    m1_config: dict[str, Any] = Field(default_factory=dict, description="M1 모듈 설정")
    m2_config: dict[str, Any] = Field(default_factory=dict, description="M2 모듈 설정")
    m3_config: dict[str, Any] = Field(default_factory=dict, description="M3 모듈 설정")
    run_m1: bool = Field(default=True, description="M1 모듈 실행 여부")
    run_m2: bool = Field(default=True, description="M2 모듈 실행 여부")
    run_m3: bool = Field(default=True, description="M3 모듈 실행 여부")


class PipelineStatus(BaseModel):
    """파이프라인 실행 상태.

    파이프라인의 현재 단계, 각 모듈별 진행률, 에러 정보를 표현한다.
    """

    pipeline_run_id: UUID = Field(..., description="파이프라인 실행 ID")
    experiment_id: UUID = Field(..., description="연결된 실험 ID")
    stage: PipelineStage = Field(default=PipelineStage.IDLE, description="현재 단계")
    m1_progress: int = Field(default=0, ge=0, le=100, description="M1 진행률 (%)")
    m2_progress: int = Field(default=0, ge=0, le=100, description="M2 진행률 (%)")
    m3_progress: int = Field(default=0, ge=0, le=100, description="M3 진행률 (%)")
    error_message: str | None = Field(default=None, description="에러 메시지")
    started_at: datetime | None = Field(default=None, description="시작 시각")
    completed_at: datetime | None = Field(default=None, description="완료 시각")


# ==============================================================================
# API 요청/응답 스키마 (Story 5.1)
# ==============================================================================


class PipelineTriggerRequest(BaseModel):
    """파이프라인 실행 트리거 API 요청.

    POST /api/v1/pipeline/trigger에서 사용한다.
    PipelineConfig와 달리, API 요청 전용 스키마로서
    experiment_id만 필수이고 설정은 모두 optional(default={})이다.
    """

    experiment_id: UUID = Field(..., description="실험 ID (필수)")
    m1_config: dict[str, Any] = Field(default_factory=dict, description="M1 모듈 설정")
    m2_config: dict[str, Any] = Field(default_factory=dict, description="M2 모듈 설정")
    m3_config: dict[str, Any] = Field(default_factory=dict, description="M3 모듈 설정")


class PipelineTriggerResponse(BaseModel):
    """파이프라인 실행 트리거 API 응답.

    POST /api/v1/pipeline/trigger의 응답 데이터이다.
    """

    pipeline_run_id: UUID = Field(..., description="파이프라인 실행 ID")
    status: str = Field(..., description="파이프라인 상태")


class PipelineStatusResponse(BaseModel):
    """파이프라인 실행 상태 API 응답.

    GET /api/v1/pipeline/status/{pipeline_run_id}의 응답 데이터이다.
    """

    pipeline_run_id: UUID = Field(..., description="파이프라인 실행 ID")
    experiment_id: UUID = Field(..., description="실험 ID")
    status: str = Field(..., description="파이프라인 상태")
    current_stage: str | None = Field(default=None, description="현재 실행 단계")
    m1_progress: int = Field(default=0, ge=0, le=100, description="M1 진행률 (%)")
    m2_progress: int = Field(default=0, ge=0, le=100, description="M2 진행률 (%)")
    m3_progress: int = Field(default=0, ge=0, le=100, description="M3 진행률 (%)")
    m1_status: str = Field(default="pending", description="M1 단계 상태")
    m2_status: str = Field(default="pending", description="M2 단계 상태")
    m3_status: str = Field(default="pending", description="M3 단계 상태")
    started_at: datetime | None = Field(default=None, description="시작 시각")
    completed_at: datetime | None = Field(default=None, description="완료 시각")
    estimated_completion_at: datetime | None = Field(default=None, description="예상 완료 시각")
    error_message: str | None = Field(default=None, description="에러 메시지")
