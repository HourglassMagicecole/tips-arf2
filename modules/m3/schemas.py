"""M3 모듈 전용 요청/응답 Pydantic v2 스키마.

파이프라인 구성 요청, 레지스트리 응답, 최적화 시작/결과 등 M3 API의 입출력 모델을 정의한다.

사용 규칙:
    - Pydantic v2 모델: model_config 사용, class Config 금지
    - 외부 라이브러리 직접 import 금지
"""

from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from core.schemas.optimization_result import SuggestedTestCase, WeakPoint
from modules.m3.llm_track import LLMTrackConfig, RetrievalSetting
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
    # RAG 판 조합 표식(SPEC_m3-fixed-plans §1): 이 조합이 쓰는 corpus의 청크 크기, 기본 반복(같은 날 기준선) 여부
    chunk_size: int | None = None
    baseline: bool | None = None


class PipelineRegistryResponse(BaseModel):
    """파이프라인 레지스트리 응답."""

    nodes: dict[str, list[ModuleInfo]]
    metrics: dict[str, list[str]]
    baseline_metrics: list[str] = Field(default_factory=list)


class RAGTrackStartRequest(BaseModel):
    """RAG 판 시작 요청 (PLAN_m3-kolas-stage4.md Task C).

    pipeline은 탐색 공간(8노드 조합)이며, qa/corpus 경로는 setup이 KOLAS
    데이터셋으로부터 만들어 덮어쓴다 — 요청의 값은 자리표시로 무시된다.
    """

    dataset_id: str = Field(..., description="RAG 축 KOLAS 데이터셋 id")
    pipeline: PipelineConfigRequest
    experiment_id: str
    source_measurement_id: str | None = Field(
        default=None,
        description="개선도 기준선이 될 M2 측정 id (뒤집힘 재검토의 이전 판정 출처)",
    )
    documents_dir: str = Field(
        default="/app/seed-data/kolas/documents",
        description="corpus 원본 문서 디렉토리 (컨테이너 경로)",
    )
    # 검색 손잡이(SPEC_m3-fixed-plans §1): 청크 크기마다 corpus를 따로 만들어 조합에 곱한다
    chunk_sizes: list[int] = Field(default=[500], min_length=1, description="corpus 청크 크기 목록 (100~2000)")
    chunk_overlap: int = Field(default=50, ge=0, le=500)
    baseline_repeats: int = Field(default=0, ge=0, le=10, description="기준 구성 반복 수 — 같은 날 기준선·잡음 폭")
    fixed_plan: dict | None = Field(default=None, description="고정 계획으로 시작했으면 {sha256} — 증적")

    @field_validator("chunk_sizes")
    @classmethod
    def _chunk_sizes_range(cls, v: list[int]) -> list[int]:
        out = sorted(set(v))
        if any(x < 100 or x > 2000 for x in out):
            raise ValueError("chunk_sizes는 100~2000 사이여야 합니다")
        return out


class ReviewItem(BaseModel):
    """뒤집힘 재검토 항목 하나 (PLAN_m3-kolas-redesign.md §5 [4])."""

    scenario_id: str
    direction: str  # fail_to_pass | pass_to_fail
    system_verdict: str  # 이후(시스템) 판정
    expert_verdict: str | None = None  # 재검토 결과 (미결이면 None)
    decided_at: str | None = None
    # 추천 판정 (LLM 보조 — 확정 아님, 사람이 승인해야 expert_verdict가 된다)
    recommended_verdict: str | None = None
    recommendation_reason: str | None = None
    recommended_by: str | None = None  # "모델/effort" — 증적
    # 화면 재료 (GET에서만 채움)
    query: str | None = None
    criteria: str | None = None
    answer: str | None = None
    system_reason: str | None = None


class ReviewStatusResponse(BaseModel):
    """재검토 상태. 개선도 필드는 complete 후에만 값이 있다."""

    optimization_run_id: str
    status: str  # in_review | completed
    source_measurement_id: str | None = None
    flip_count: int = 0
    decided_count: int = 0
    items: list[ReviewItem] = Field(default_factory=list)
    baseline_fail_count: int | None = None
    final_fail_count: int | None = None
    improvement_rate: float | None = None
    meets_improvement_target: bool | None = None
    # 안전판: {scenario_count, flip_count, overridden_count, review_mismatch_rate}. complete 후에만
    review_mismatch: dict | None = None


class TrialItem(BaseModel):
    """판의 조합 1건 결과 (LLM·RAG 공용 — m3_llm_trials 행). verdicts 전문은 무거워 제외."""

    combo_index: int
    combo_config: dict
    status: str
    pass_count: int | None = None
    fail_count: int | None = None
    duration_seconds: float | None = None
    error_message: str | None = None
    # 기준(M2 전문가 판정) 대비 변화 — source_measurement_id가 있는 판만 채워진다
    improved: int | None = None  # 실패→통과
    regressed: int | None = None  # 통과→실패
    net: int | None = None
    baseline_fail_count: int | None = None  # 기준의 전문가 실패 수 (판 공통)
    # 기준 검색 설정 (판 공통, PLAN §13 확정 4). 새 판은 박제값(run), 옛 판은 M2 측정의 agent 박제(m2_measurement)
    baseline_agent: dict | None = None
    baseline_source: str | None = None


class ReviewVerdictRequest(BaseModel):
    """뒤집힌 건 하나에 대한 전문가 판정."""

    scenario_id: str
    expert_verdict: str = Field(..., pattern="^(pass|fail)$")


class VariantSuggestion(BaseModel):
    """제안기 출력 한 건 — 사용자가 UI에서 편집·선택하는 지시 후보."""

    name: str
    instruction: str
    based_on: list[str] = Field(default_factory=list, description="근거 실패 시나리오 ID")
    rationale: str = ""
    # False면 계획이 100 근처를 맞추느라 보류한 후보 — 화면에 보이되 자동 채택하지 않는다
    adopted: bool = True


class SuggestVariantsRequest(BaseModel):
    """M2 측정의 전문가 실패 건으로 탐색 계획(갈래별 손잡이·지시 후보)을 제안받는다 (PLAN §13)."""

    measurement_id: str
    documents_dir: str = Field(
        default="/app/seed-data/kolas/documents",
        description="근거 조문 원본 문서 디렉토리 (컨테이너 경로) — 검색 누락 규칙 판별·청크 수 계산에 쓴다",
    )


class PlanBranch(BaseModel):
    """실패 원인 갈래 하나 — 어떤 실패가, 어떤 손잡이로, 얼마나 강한 근거로."""

    cause: str = Field(..., description="retrieval_miss | instruction | format | reasoning")
    scenario_ids: list[str] = Field(default_factory=list)
    knob: str = Field(..., description="retrieval | prompt | verbosity | model")
    strength: str = Field(..., description="strong | medium | weak")
    notes: list[str] = Field(default_factory=list)


class SearchPlan(BaseModel):
    """탐색 계획 — UI가 판 구성을 자동으로 채우는 초기값. 사용자가 고쳐 확정한다."""

    branches: list[PlanBranch] = Field(default_factory=list)
    retrieval_settings: list[RetrievalSetting] | None = Field(default=None, description="None이면 검색 축 미사용")
    verbosities: list[str] | None = None
    models: list[str] = Field(default_factory=list)
    efforts: list[str] = Field(default_factory=list)
    baseline_repeats: int = 0
    estimated_combo_count: int = 0
    notes: list[str] = Field(default_factory=list)
    current: dict = Field(default_factory=dict, description="test-agent 운영 구성(/status) 요약 — 기준 표시용")


class SuggestVariantsResponse(BaseModel):
    """제안 결과. 제안 자체는 증적이 아니다 — 확정본이 실행 시 config_json에 박제된다."""

    measurement_id: str
    category: str
    failure_count: int
    suggestions: list[VariantSuggestion] = Field(default_factory=list)
    plan: SearchPlan | None = Field(
        default=None, description="탐색 계획 (PLAN §13). suggestions는 plan의 지시 후보와 같다"
    )


class RagPlanCandidate(BaseModel):
    """RAG 계획의 노드별 후보 하나 — 모듈 + 파라미터별 시험할 값 목록 (값마다 조합 하나)."""

    module_type: str
    parameters: dict[str, list] = Field(default_factory=dict)
    strength: str = Field(..., description="strong | medium | weak | baseline")
    based_on: list[str] = Field(default_factory=list, description="근거 실패 시나리오 ID")
    rationale: str = ""


class RagPlanNode(BaseModel):
    node_type: str
    candidates: list[RagPlanCandidate] = Field(default_factory=list)


class RagDeferredCandidate(RagPlanCandidate):
    """조합 수를 100 근처로 맞추느라 뺀 후보 — 화면에 보이되 폼에는 넣지 않는다."""

    node_type: str


class RagSearchPlan(BaseModel):
    """RAG 판 탐색 계획 (PLAN §14) — 8노드 폼을 자동으로 채우는 초기값. 사용자가 고쳐 확정한다."""

    branches: list[PlanBranch] = Field(default_factory=list)
    nodes: list[RagPlanNode] = Field(default_factory=list)
    deferred: list[RagDeferredCandidate] = Field(default_factory=list)
    estimated_combo_count: int = 0
    estimated_seconds: float = 0
    notes: list[str] = Field(default_factory=list)


class RagSuggestRequest(BaseModel):
    """M2 RAG 축 측정의 전문가 실패 건으로 RAG 탐색 계획을 제안받는다 (PLAN §14)."""

    measurement_id: str
    documents_dir: str = Field(
        default="/app/seed-data/kolas/documents",
        description="근거 조문 원본 문서 디렉토리 (컨테이너 경로) — 검색 누락 규칙 판별에 쓴다",
    )


class RagSuggestResponse(BaseModel):
    measurement_id: str
    category: str
    failure_count: int
    plan: RagSearchPlan


class LLMOptimizationStartRequest(BaseModel):
    """LLM 트랙 최적화 시작 요청 (PLAN_m3-kolas-stage3.md Task E).

    config는 UI가 동적으로 구성한 탐색 공간이며, 시작 시 OptimizationRun.config_json에
    박제된다.
    """

    config: LLMTrackConfig
    experiment_id: str


class OptimizationStartRequest(BaseModel):
    """최적화 시작 요청."""

    config: PipelineConfigRequest
    evaluation_run_id: str | None = None
    experiment_id: str
    objective_metrics: list[str] | None = None


class OptimizationStartResponse(BaseModel):
    """최적화 시작 응답."""

    task_id: str
    optimization_status: str = "queued"


class OptimizationRunResponse(BaseModel):
    """최적화 실행 기록 응답."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    experiment_id: str
    evaluation_run_id: str | None = None
    status: str
    track: str | None = None
    category: str | None = None  # 평가 축 (KOLAS 판)
    review_status: str | None = None  # not_started | in_review | completed
    meets_improvement_target: bool | None = None
    # 3-1 처리 속도 — 판 마감 때 저장된 조합당 평균 초와 180초 목표 판정 (09-09: 판 기록 표에 안 보이던 것)
    avg_trial_seconds: float | None = None
    meets_speed_target: bool | None = None
    total_trials: int
    best_trial_id: int | None = None
    improvement_rate: float | None = None
    best_config: dict | None = None
    weak_points: list[dict] | None = None
    artifact_path: str | None = None
    started_at: datetime | None = None
    completed_at: datetime | None = None
    created_at: datetime


class NodeConfigDetail(BaseModel):
    """리포트용 노드별 최적 설정 상세.

    best_config에서 추출된 각 노드의 모듈 타입과 하이퍼파라미터를 구조화한다.
    """

    node_type: str
    module_type: str
    parameters: dict[str, Any] = Field(default_factory=dict)


class CandidateComparisonDetail(BaseModel):
    """리포트용 노드별 후보 비교 상세."""

    node_type: str
    module_type: str
    parameters: dict[str, Any] = Field(default_factory=dict)
    metric_scores: dict[str, float] = Field(default_factory=dict)
    primary_metric_name: str | None = None
    improvement_vs_worst_pct: float | None = None
    is_selected: bool = False


class TrialComparisonDetail(BaseModel):
    """리포트용 Trial별 조합 비교 상세.

    duration_seconds: Trial 전체 실행 시간 (Celery task received~succeeded 구간, 초).
        signal 미발화 시 AutoRAG adapter가 파싱한 값(fallback).
    """

    trial_id: int
    node_configs: list[NodeConfigDetail] = Field(default_factory=list)
    metrics: dict[str, float] = Field(default_factory=dict)
    average_score: float | None = None
    improvement_vs_worst_pct: float | None = None
    duration_seconds: float = Field(
        ...,
        description=(
            "Trial 전체 실행 시간 (Celery task received~succeeded 구간, 초). "
            "signal 미발화 시 AutoRAG adapter가 파싱한 값(fallback)."
        ),
    )
    ragas_duration_seconds: float | None = None
    status: str
    is_selected: bool = False


class OptimizationReportResponse(BaseModel):
    """최적 파라미터 조합 리포트 응답.

    최적화 완료 후 노드별 최적 모듈/파라미터, 성능 개선율,
    NFR-P06 달성 여부를 포함하는 리포트 스키마.
    """

    optimization_run_id: str
    status: str = "completed"
    total_trials: int
    best_trial_id: int | None = None
    improvement_rate: float | None = None
    improvement_basis: str | None = None
    baseline_score: float | None = None
    optimized_score: float | None = None
    improvement_metric_names: list[str] = Field(default_factory=list)
    improvement_best_metric: str | None = None
    per_metric_improvements: list[dict] = Field(default_factory=list)
    improvement_reference: str | None = None
    meets_improvement_target: bool
    improvement_target_pct: float = 5.0  # NFR-P06
    # KOLAS 기술목표 3 판정 (docs/plans/PLAN_m3-kolas-redesign.md §5·§6)
    baseline_fail_count: int | None = None
    final_fail_count: int | None = None
    avg_trial_seconds: float | None = None
    meets_speed_target: bool | None = None
    speed_target_seconds: float = 180.0  # NFR-P05
    node_configs: list[NodeConfigDetail] = Field(default_factory=list)
    candidate_comparisons: list[CandidateComparisonDetail] = Field(default_factory=list)
    trial_comparisons: list[TrialComparisonDetail] = Field(default_factory=list)
    weak_points: list[dict] | None = None
    suggested_testcases: list[dict] | None = None
    artifact_path: str | None = None
    started_at: str | None = None
    completed_at: str | None = None


# ==============================================================================
# Transfer Feedback 스키마 (Story 4.6 — IOptimizeToSynth: M3→M1)
# ==============================================================================


# ==============================================================================
# YAML 설정 관리 스키마 (Story 4.7 — FR-M3-004)
# ==============================================================================


class OptimizationConfigYAML(BaseModel):
    """파이프라인 설정 YAML 스키마.

    PipelineConfigRequest의 필드에 name/description/version을 추가한 상위 호환.
    YAML 내보내기/불러오기/저장에 사용한다.
    """

    nodes: list[NodeSelection] = Field(..., min_length=1)
    metrics: list[str] = Field(..., min_length=1)
    project_dir: str = Field(..., min_length=1)
    qa_data_path: str = Field(..., min_length=1)
    corpus_data_path: str = Field(..., min_length=1)
    speed_threshold: float | None = None
    top_k: int | None = None
    name: str = Field(..., min_length=1, max_length=255)
    description: str | None = None
    version: str = Field(default="1.0")


class OptConfigExportRequest(BaseModel):
    """YAML 내보내기 요청."""

    nodes: list[NodeSelection] = Field(..., min_length=1)
    metrics: list[str] = Field(..., min_length=1)
    project_dir: str = Field(..., min_length=1)
    qa_data_path: str = Field(..., min_length=1)
    corpus_data_path: str = Field(..., min_length=1)
    speed_threshold: float | None = None
    top_k: int | None = None
    name: str = Field(..., min_length=1, max_length=255)


class OptConfigExportResponse(BaseModel):
    """YAML 내보내기 응답."""

    yaml_content: str
    name: str


class OptConfigImportRequest(BaseModel):
    """YAML 불러오기 요청."""

    yaml_content: str


class OptConfigImportResponse(BaseModel):
    """YAML 불러오기 응답."""

    config: OptimizationConfigYAML
    validation_warnings: list[str] = Field(default_factory=list)


class OptConfigSaveResponse(BaseModel):
    """설정 S3 저장 응답."""

    config_id: UUID
    s3_path: str
    name: str


class OptConfigListItem(BaseModel):
    """저장된 설정 목록 항목."""

    config_id: str
    name: str
    last_modified: datetime | None = None


# ==============================================================================
# 진행 상태 모니터링 스키마 (Story 4.8 — FR-M3-007)
# ==============================================================================


class TrialProgressEntry(BaseModel):
    """Trial별 진행 상태 경량 스키마.

    TrialResult(core/schemas/optimization_result.py)의 경량화 서브셋.
    Celery 태스크 meta와 API 폴링 응답에서 사용한다.
    """

    model_config = ConfigDict(frozen=True)

    trial_id: int
    metrics: dict[str, float]
    status: str


class OptimizationProgressResponse(BaseModel):
    """최적화 진행 상태 API 응답 스키마.

    GET /api/v1/m3/optimization/task/{task_id}/status 엔드포인트의
    구조화된 응답 타입이다.
    """

    model_config = ConfigDict()

    task_id: str
    state: str
    current_trial: int | None = None
    total_trials: int | None = None
    trial_metrics: list[TrialProgressEntry] | None = None
    optimization_run_id: str | None = None
    step: str | None = None
    ragas_current_trial: int | None = None
    ragas_total_trials: int | None = None
    result: dict | None = None
    error: dict | None = None


class TransferFeedbackRequest(BaseModel):
    """M3→M1 피드백 전달 요청.

    최적화 결과의 약점(WeakPoint)과 제안 테스트케이스(SuggestedTestCase)를
    M1에 전달하기 위한 요청 스키마이다.

    Args:
        optimization_run_id: 최적화 실행 ID (UUID)
        weak_points: 약점 목록 (빈 리스트 허용)
        suggested_testcases: 제안 테스트케이스 목록 (빈 리스트 허용)
        experiment_id: 자동 생성 시 필요한 실험 ID (Optional, Story 5.2)
        template_id: 자동 생성 시 사용할 템플릿 ID (Optional, Story 5.2)
        seed_data_path: 자동 생성 시 사용할 시드 데이터 S3 경로 (Optional, Story 5.2)
    """

    optimization_run_id: UUID
    weak_points: list[WeakPoint] = Field(default_factory=list)
    suggested_testcases: list[SuggestedTestCase] = Field(default_factory=list)
    experiment_id: UUID | None = None
    template_id: UUID | None = None
    seed_data_path: str | None = None


class TransferFeedbackResponse(BaseModel):
    """M3→M1 피드백 전달 응답.

    피드백 데이터의 S3 저장 결과를 반환한다.

    Args:
        feedback_id: 피드백 고유 ID (UUID)
        artifact_path: S3 저장 경로
        total_weak_points: 약점 개수
        total_suggestions: 제안 테스트케이스 개수
        generation_task_id: 자동 생성 Celery task ID (None이면 미트리거, Story 5.2)
    """

    feedback_id: UUID
    artifact_path: str
    total_weak_points: int = Field(..., ge=0)
    total_suggestions: int = Field(..., ge=0)
    generation_task_id: str | None = None
