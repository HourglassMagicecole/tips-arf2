"""M3 모듈 전용 요청/응답 Pydantic v2 스키마.

파이프라인 구성 요청, 레지스트리 응답, 최적화 시작/결과 등 M3 API의 입출력 모델을 정의한다.

사용 규칙:
    - Pydantic v2 모델: model_config 사용, class Config 금지
    - 외부 라이브러리 직접 import 금지
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from modules.m3.pipeline_registry import ModuleInfo


class ModuleSelection(BaseModel):
    """모듈 선택 정보."""

    module_type: str
    parameters: dict[str, Any] = Field(default_factory=dict)


class NodeSelection(BaseModel):
    """노드 선택 정보."""

    node_type: str
    modules: list[ModuleSelection]


class PipelineConfigRequest(BaseModel):
    """파이프라인 구성 요청."""

    nodes: list[NodeSelection] = Field(..., min_length=1)
    metrics: list[str] = Field(..., min_length=1)
    project_dir: str
    qa_data_path: str
    corpus_data_path: str
    speed_threshold: float | None = None
    top_k: int | None = None


class PipelineRegistryResponse(BaseModel):
    """파이프라인 레지스트리 응답."""

    nodes: dict[str, list[ModuleInfo]]
    metrics: dict[str, list[str]]


class OptimizationStartRequest(BaseModel):
    """최적화 시작 요청."""

    config: PipelineConfigRequest
    evaluation_run_id: str
    experiment_id: str


class OptimizationStartResponse(BaseModel):
    """최적화 시작 응답."""

    task_id: str
    optimization_status: str = "queued"


class OptimizationRunResponse(BaseModel):
    """최적화 실행 기록 응답."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    experiment_id: str
    evaluation_run_id: str
    status: str
    total_trials: int
    best_trial_id: int | None = None
    improvement_rate: float | None = None
    best_config: dict | None = None
    weak_points: list[dict] | None = None
    artifact_path: str | None = None
    started_at: datetime | None = None
    completed_at: datetime | None = None
    created_at: datetime
