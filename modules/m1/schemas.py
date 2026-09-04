"""M1 모듈 전용 요청/응답 Pydantic v2 스키마.

TemplateResponse: Template ORM 모델 → API 응답 변환용.
TemplateListResponse: 템플릿 목록 응답용.
GenerationRequest: 합성 테스트케이스 생성 요청.
GenerationResponse: 합성 테스트케이스 생성 응답.
ValidationResult: 품질 검증 결과.
BenchmarkResult: 벤치마크 정확도 측정 결과.
ValidateRequest: 품질 검증 요청.
"""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from core.schemas.optimization_result import SuggestedTestCase, WeakPoint
from core.schemas.test_case import TestCase, ValidationStatus

# =============================================================================
# 커스텀 템플릿 CRUD 스키마 (Story 2.8)
# =============================================================================


class TemplateCreateRequest(BaseModel):
    """커스텀 템플릿 생성 요청 스키마.

    Args:
        agent_type: Agent 유형 (필수, 1~100자). 유일한 식별자.
        parameters: 기본 파라미터 (선택, JSON dict).
    """

    agent_type: str = Field(..., min_length=1, max_length=100)
    parameters: dict | None = None


class TemplateUpdateRequest(BaseModel):
    """커스텀 템플릿 수정 요청 스키마.

    최소 1개 필드가 설정되어야 한다.

    Args:
        agent_type: Agent 유형 (선택).
        parameters: 기본 파라미터 (선택).
    """

    agent_type: str | None = None
    parameters: dict | None = None

    @model_validator(mode="after")
    def at_least_one_field(self) -> "TemplateUpdateRequest":
        """최소 1개 필드가 설정되어야 한다."""
        fields = [self.agent_type, self.parameters]
        if all(f is None for f in fields):
            raise ValueError("최소 1개 필드를 설정해야 합니다")
        return self


class TemplateDeleteResponse(BaseModel):
    """커스텀 템플릿 삭제 응답 스키마.

    Args:
        message: 삭제 성공 메시지.
        deleted_id: 삭제된 템플릿 ID.
    """

    message: str
    deleted_id: UUID


class TemplateResponse(BaseModel):
    """템플릿 조회 응답 스키마.

    Template ORM 모델에서 model_validate()로 직접 변환 가능.
    """

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    agent_type: str
    parameters: dict | None
    is_default: bool
    created_at: datetime
    updated_at: datetime


class TemplateListResponse(BaseModel):
    """템플릿 목록 응답 스키마."""

    templates: list[TemplateResponse]
    total: int


class GenerationRequest(BaseModel):
    """합성 테스트케이스 생성 요청 스키마.

    Args:
        template_id: 사용할 템플릿 ID.
        num_questions: 생성할 질문 수 (1~1000, 기본값 50).
        difficulty_distribution: 난이도 분포 (합이 1.0, 허용 오차 0.01).
        domain: 도메인 카테고리 (선택).
        domain_description: 도메인 설명 텍스트 (선택).
        seed_data_path: 시드 데이터 S3 경로.
        language: 생성 언어 (기본값 "ko").
    """

    template_id: UUID
    num_questions: int = Field(default=50, ge=1, le=1000)
    difficulty_distribution: dict[str, float] | None = None
    domain: str | None = None
    domain_description: str | None = None
    seed_data_path: str
    language: str = "ko"

    @field_validator("difficulty_distribution")
    @classmethod
    def validate_difficulty_distribution(cls, v: dict[str, float] | None) -> dict[str, float] | None:
        """difficulty_distribution 값의 합이 1.0이어야 한다 (허용 오차 0.01)."""
        if v is None:
            return v
        total = sum(v.values())
        if abs(total - 1.0) > 0.01:
            raise ValueError(f"difficulty_distribution 합이 1.0이어야 합니다 (현재: {total})")
        return v


class GenerationTimingDetail(BaseModel):
    """생성 파이프라인 단계별 소요 시간."""

    read_documents_sec: float = 0.0
    chunking_sec: float = 0.0
    llm_generation_sec: float = 0.0
    upload_sec: float = 0.0


class GenerationTokenUsage(BaseModel):
    """LLM API 실제 토큰 사용량."""

    input_tokens: int = 0
    output_tokens: int = 0


class ChunkGenerationStat(BaseModel):
    """청크별 LLM 호출 통계."""

    chunk_index: int
    requested: int
    generated: int
    llm_sec: float
    system_sec: float
    total_sec: float
    llm_per_item: float
    sys_per_item: float
    input_tokens: int = 0
    output_tokens: int = 0


class GenerationResponse(BaseModel):
    """합성 테스트케이스 생성 응답 스키마.

    Args:
        test_cases: 생성된 테스트케이스 목록.
        total_generated: 생성된 총 건수.
        generation_time_seconds: 시스템 처리 시간 (LLM 호출 시간 제외).
            성능지표(기술목표 1-1, 300ms 미만)의 측정 대상 값이다.
        llm_time_seconds: LLM API 호출 시간. adapter가 잰 순수 LLM 구간
            (qa_parallel_dispatch ~ 마지막 chunk_worker_done).
        total_time_seconds: 체감 전체 소요 시간 (Celery Task received ~ succeeded).
            generation_time_seconds + llm_time_seconds와 같다. Celery 로그의
            "succeeded in Xs"와 대조할 때 쓴다. 동기 실행/테스트 등 Celery signal이
            발화하지 않는 경로에서는 None.
        estimated_cost_usd: 추정 비용 (USD).
        timing_detail: 단계별 소요 시간 상세.
        token_usage: LLM 실제 토큰 사용량.
        system_prompt: M1 입력값으로 자동 조합된 시스템 프롬프트.
    """

    test_cases: list[TestCase]
    total_generated: int
    generation_time_seconds: float
    llm_time_seconds: float | None = None
    total_time_seconds: float | None = None
    estimated_cost_usd: float | None = None
    timing_detail: GenerationTimingDetail | None = None
    token_usage: GenerationTokenUsage | None = None
    chunk_stats: list[ChunkGenerationStat] | None = None
    system_prompt: str | None = None


class ValidationResult(BaseModel):
    """품질 검증 결과 스키마.

    M1Validator.validate_test_cases() 반환값.
    """

    validated_cases: list[TestCase]
    total: int
    passed: int
    failed: int
    validation_time_seconds: float
    estimated_cost_usd: float | None = None
    # RAGAS evaluate() 구간 (ragas_evaluate_call ~ ragas_evaluate_done). LLM 시간 차감용.
    ragas_time_seconds: float = 0.0


class BenchmarkResult(BaseModel):
    """벤치마크 정확도 측정 결과 스키마.

    M1Validator.benchmark_accuracy() 반환값.
    골드 스탠다드 데이터셋과 비교한 Precision/Recall/F1.
    """

    precision: float
    recall: float
    f1: float
    meets_nfr: bool
    total: int
    true_positive: int
    false_positive: int
    true_negative: int
    false_negative: int
    predicted_labels: list[str] = Field(default_factory=list)
    # RAGAS evaluate() 구간 (ragas_evaluate_call ~ ragas_evaluate_done). LLM 시간 차감용.
    ragas_time_seconds: float = 0.0


class BenchmarkRequest(BaseModel):
    """벤치마크 정확도 측정 요청 스키마.

    POST /api/v1/m1/benchmark 요청 바디.
    test_cases와 gold_labels의 길이가 일치해야 하고,
    test_cases는 최소 1개 이상이어야 한다.
    """

    test_cases: list[TestCase]
    gold_labels: list[ValidationStatus]

    @model_validator(mode="after")
    def validate_lengths_match(self) -> "BenchmarkRequest":
        """test_cases와 gold_labels의 길이가 일치하는지 검증한다."""
        if len(self.test_cases) != len(self.gold_labels):
            raise ValueError(
                f"test_cases({len(self.test_cases)})와 "
                f"gold_labels({len(self.gold_labels)}) 길이가 일치하지 않습니다"
            )
        return self

    @field_validator("test_cases")
    @classmethod
    def test_cases_not_empty(cls, v: list[TestCase]) -> list[TestCase]:
        """test_cases는 최소 1개 이상이어야 한다."""
        if len(v) == 0:
            raise ValueError("test_cases must contain at least one TestCase")
        return v


class ValidateRequest(BaseModel):
    """품질 검증 요청 스키마.

    POST /api/v1/m1/validate 요청 바디.
    """

    test_cases: list[TestCase]

    @field_validator("test_cases")
    @classmethod
    def test_cases_not_empty(cls, v: list[TestCase]) -> list[TestCase]:
        """test_cases는 최소 1개 이상이어야 한다."""
        if len(v) == 0:
            raise ValueError("test_cases must contain at least one TestCase")
        return v


# =============================================================================
# 배치 생성 관련 스키마 (Story 2.5)
# =============================================================================

# 배치 항목 최대 수 (과도한 배치 방지)
MAX_BATCH_ITEMS = 20


class BatchItemRequest(BaseModel):
    """배치 생성 개별 항목 요청 스키마.

    GenerationRequest와 필드 구조가 동일하나 명시적으로 분리.
    향후 리팩토링 시 통합 가능.

    Args:
        template_id: 사용할 템플릿 ID.
        num_questions: 생성할 질문 수 (1~1000, 기본값 50).
        difficulty_distribution: 난이도 분포 (합이 1.0, 허용 오차 0.01).
        domain: 도메인 카테고리 (선택).
        domain_description: 도메인 설명 텍스트 (선택).
        seed_data_path: 시드 데이터 S3 경로.
        language: 생성 언어 (기본값 "ko").
    """

    template_id: UUID
    num_questions: int = Field(default=50, ge=1, le=1000)
    difficulty_distribution: dict[str, float] | None = None
    domain: str | None = None
    domain_description: str | None = None
    seed_data_path: str
    language: str = "ko"

    @field_validator("difficulty_distribution")
    @classmethod
    def validate_difficulty_distribution(cls, v: dict[str, float] | None) -> dict[str, float] | None:
        """difficulty_distribution 값의 합이 1.0이어야 한다 (허용 오차 0.01).

        각 값은 0.0~1.0 범위여야 한다.
        """
        if v is None:
            return v
        for key, val in v.items():
            if val < 0.0 or val > 1.0:
                raise ValueError(f"difficulty_distribution 값은 0.0~1.0 범위여야 합니다: {key}={val}")
        total = sum(v.values())
        if abs(total - 1.0) > 0.01:
            raise ValueError(f"difficulty_distribution 합이 1.0이어야 합니다 (현재: {total})")
        return v


class BatchGenerationRequest(BaseModel):
    """배치 생성 요청 스키마.

    Args:
        experiment_id: 실험 ID (experiments FK).
        suite_name: TestSuite 이름.
        items: 배치 항목 목록 (1~20개).
    """

    experiment_id: UUID
    suite_name: str = Field(..., min_length=1, max_length=255)
    items: list[BatchItemRequest]

    @field_validator("items")
    @classmethod
    def items_not_empty(cls, v: list[BatchItemRequest]) -> list[BatchItemRequest]:
        """items는 최소 1개 이상이어야 한다."""
        if len(v) == 0:
            raise ValueError("items must contain at least one BatchItemRequest")
        return v

    @field_validator("items")
    @classmethod
    def items_max_limit(cls, v: list[BatchItemRequest]) -> list[BatchItemRequest]:
        """items 최대 20개 제한 (과도한 배치 방지)."""
        if len(v) > MAX_BATCH_ITEMS:
            raise ValueError(f"items는 최대 {MAX_BATCH_ITEMS}개까지 허용됩니다 (현재: {len(v)}개)")
        return v


class BatchGenerationResponse(BaseModel):
    """배치 생성 응답 스키마.

    Celery 작업 등록 후 반환.

    Args:
        task_id: Celery 작업 ID.
        suite_name: TestSuite 이름.
        total_items: 전체 배치 항목 수.
        status: 작업 상태 ("queued").
    """

    task_id: str
    suite_name: str
    total_items: int
    status: str = "queued"


class BatchResultResponse(BaseModel):
    """배치 결과 응답 스키마.

    배치 완료 시 결과.

    Args:
        suite_id: 생성된 TestSuite ID.
        artifact_path: S3 저장 경로.
        total_cases: 전체 생성된 TestCase 수.
        generation_time_seconds: 시스템 처리 시간.
        llm_time_seconds: LLM API 호출 시간.
        estimated_cost_usd: 추정 비용.
    """

    suite_id: UUID
    artifact_path: str
    total_cases: int
    generation_time_seconds: float
    llm_time_seconds: float
    estimated_cost_usd: float | None = None


class BatchProgressResponse(BaseModel):
    """배치 진행률 응답 스키마.

    Args:
        task_id: Celery 작업 ID.
        status: 작업 상태 (PENDING/STARTED/PROGRESS/SUCCESS/FAILURE).
        completed_items: 완료된 항목 수.
        total_items: 전체 항목 수.
        progress_percent: 진행률 (0.0~100.0).
        result: 완료 시 결과.
        error: 실패 시 에러 메시지.
    """

    task_id: str
    status: str
    completed_items: int = 0
    total_items: int = 0
    progress_percent: float = Field(default=0.0, ge=0.0, le=100.0)
    result: BatchResultResponse | None = None
    error: str | None = None


# =============================================================================
# Transfer 관련 스키마 (Story 2.6)
# =============================================================================


class TransferTestCasesRequest(BaseModel):
    """M1→M2 TestSuite 전달 요청 스키마.

    검증 완료된 TestCase 배열을 받아 시스템 판정(validation_status)과
    전문가 판정(gold_labels) 모두 PASSED인 항목만 필터링하여
    M2 테스트 모듈로 전달하기 위한 요청.

    Args:
        experiment_id: 실험 ID (experiments FK).
        suite_name: 생성할 TestSuite 이름.
        test_cases: 전달할 TestCase 배열 (빈 리스트 금지).
        gold_labels: 전문가 판정 배열. test_cases와 1:1 대응.
        system_prompt: test-agent에 적용할 시스템 프롬프트 (Optional).
        source_document_path: 원본 문서 S3 경로 (Optional). M2에서 test-agent /configure 시 s3_document_paths로 전달.
    """

    experiment_id: UUID
    suite_name: str = Field(..., min_length=1, max_length=255)
    test_cases: list[TestCase]
    gold_labels: list[ValidationStatus]
    system_prompt: str | None = None
    source_document_path: str | None = None

    @field_validator("test_cases")
    @classmethod
    def test_cases_not_empty(cls, v: list[TestCase]) -> list[TestCase]:
        """test_cases는 최소 1개 이상이어야 한다."""
        if len(v) == 0:
            raise ValueError("test_cases must contain at least one TestCase")
        return v

    @model_validator(mode="after")
    def validate_gold_labels_length(self) -> "TransferTestCasesRequest":
        """test_cases와 gold_labels의 길이가 일치하는지 검증한다."""
        if len(self.test_cases) != len(self.gold_labels):
            raise ValueError(
                f"test_cases({len(self.test_cases)})와 "
                f"gold_labels({len(self.gold_labels)}) 길이가 일치하지 않습니다"
            )
        return self


class TransferTestCasesResponse(BaseModel):
    """M1→M2 TestSuite 전달 응답 스키마.

    전달 결과 상세 (원본/PASSED/제외 건수)를 포함한다.

    Args:
        suite_id: 생성된 TestSuite ID.
        artifact_path: S3 저장 경로 (test-suites/{suite_id}.json).
        total_received: 수신된 전체 TestCase 수.
        total_passed: PASSED 필터 후 포함된 TestCase 수.
        total_excluded: 제외된 TestCase 수 (FAILED/PENDING).
    """

    suite_id: UUID
    artifact_path: str
    total_received: int
    total_passed: int
    total_excluded: int

    @model_validator(mode="after")
    def validate_totals(self) -> "TransferTestCasesResponse":
        """total_received == total_passed + total_excluded 합계 검증."""
        if self.total_received != self.total_passed + self.total_excluded:
            raise ValueError(
                f"total_received({self.total_received}) != "
                f"total_passed({self.total_passed}) + total_excluded({self.total_excluded})"
            )
        return self


# =============================================================================
# 피드백 기반 자동 생성 스키마 (Story 5.2)
# =============================================================================


class FeedbackGenerationRequest(BaseModel):
    """피드백 기반 테스트케이스 생성 요청 스키마.

    M3로부터 수신된 WeakPoint/SuggestedTestCase를 M1에서
    자동으로 추가 테스트케이스를 생성하기 위한 요청.

    Args:
        optimization_run_id: 최적화 실행 ID (UUID, 필수).
        weak_points: 약점 목록 (기본값 빈 리스트).
        suggested_testcases: 제안 테스트케이스 목록 (기본값 빈 리스트).
        experiment_id: 실험 ID (UUID, 필수).
        template_id: 피드백 생성에 사용할 기본 템플릿 ID (UUID, 필수).
        seed_data_path: 피드백 기반 생성에 사용할 시드 데이터 S3 경로 (str, 필수).
        base_num_questions: priority별 조정 전 기본 생성 건수 (1~500, 기본값 20).
    """

    optimization_run_id: UUID
    weak_points: list[WeakPoint] = Field(default_factory=list)
    suggested_testcases: list[SuggestedTestCase] = Field(default_factory=list)
    experiment_id: UUID
    template_id: UUID
    seed_data_path: str
    base_num_questions: int = Field(default=20, ge=1, le=500)


class FeedbackGenerationResponse(BaseModel):
    """피드백 기반 테스트케이스 생성 응답 스키마.

    Args:
        suite_id: 생성된 TestSuite ID (UUID).
        artifact_path: S3 저장 경로.
        total_generated: 생성된 총 TestCase 건수.
        generation_sources: 생성 소스별 요약 (예: "weak_point: retrieval (20건)").
    """

    suite_id: UUID
    artifact_path: str
    total_generated: int
    generation_sources: list[str] = Field(default_factory=list)


# =============================================================================
# Agent 프로필 (PLAN_m1-m2-link.md §4, PLAN_m1-stage2.md)
# =============================================================================


class ProfileFileItem(BaseModel):
    filename: str
    sha256: str
    size: int


class ProfileKindItem(BaseModel):
    kind: str
    files: list[ProfileFileItem]
    summary: dict
    uploaded_at: datetime


class ProfileResponse(BaseModel):
    """kinds의 키는 4종 전부. 아직 안 올린 종류는 None."""

    template_id: UUID
    kinds: dict[str, ProfileKindItem | None]
    complete: bool


# =============================================================================
# 회차 (PLAN_m1-stage3.md)
# =============================================================================


class RoundCreateRequest(BaseModel):
    axis: str = Field(..., min_length=1, max_length=50)


class RoundItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    seq: int
    scenario_id: str
    category: str
    sub_category: str
    unit: str
    query: str
    context: str
    expected_answer: str
    source_document: str
    source_locator: str
    assertions: list
    machine_ok: bool
    machine_reasons: list[str]
    generated: dict
    expert_verdict: str | None
    expert_reason: str | None = None
    expert_memo: str | None = None
    verdict_at: datetime | None = None
    system_verdict: str | None = None
    system_reason: str | None = None
    system_detail: dict | None = None
    judged_at: datetime | None = None
    recommendation: dict | None = None


class VerdictRequest(BaseModel):
    """전문가 판정. fail이면 reason 필수(RoundResponse.fail_reasons 중 하나), memo 선택."""

    verdict: str = Field(..., description="pass 또는 fail")
    reason: str | None = None
    memo: str | None = None


class PoolUnit(BaseModel):
    unit: str
    target: int
    passed: int


class PoolStatus(BaseModel):
    """7단계 — 축 풀(지금 프로필 해시와 같은 회차의 전문가 PASS) 현황."""

    axis: str
    units: list[PoolUnit]
    total_target: int
    total_passed: int
    complete: bool
    hashes: dict


class RoundResponse(BaseModel):
    id: UUID
    template_id: UUID
    axis: str
    round_no: int
    status: str
    allocation: dict
    profile_hashes: dict
    item_count: int
    total_ms: float | None
    llm_ms: float | None
    per_item_ms: float | None
    task_id: str | None
    error: str | None
    created_at: datetime
    verdict_completed: int = 0
    fail_reasons: list[str] = []
    agreement: dict | None = None
    judge_ms: float | None = None
    judged_at: datetime | None = None
    timing: dict | None = None
    plan_round_no: int | None = None
    items: list[RoundItem]


# ── 축별 생성 계획 (SPEC_m1-generation-plan) ─────────────────────────────


class PlanCreateRequest(BaseModel):
    """회차 수 N·회차당 건수 K. K는 10 이상(F1 민감도). N×K가 축 목표(100) 미만이면 샘플 계획."""

    axis: str = Field(..., min_length=1, max_length=50)
    rounds: int = Field(20, ge=1, le=200)
    per_round: int = Field(10, ge=10, le=50)


class PlanExtendRequest(BaseModel):
    rounds: int = Field(..., ge=1, le=200)


class PlanHintRequest(BaseModel):
    round_no: int = Field(..., ge=1)
    slot: int = Field(..., ge=0)
    hint: str = Field(..., max_length=500)


class PlanResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    template_id: UUID
    axis: str
    rounds: int
    per_round: int
    profile_hashes: dict
    targets: dict
    schedule: list[dict]
    hint_pool: dict
    history: list[dict]
    created_at: datetime
    # 조회 때 계산
    total_target: int = 0
    sample: bool = False
    stale: bool = False
    next_round_no: int | None = None
    shortage: dict = {}
