"""M2 모듈 전용 Pydantic v2 스키마.

TestSuite 로딩/업로드 요청·응답, Agent 엔드포인트 설정, 연결 테스트 결과,
평가 메트릭 선택/응답 스키마를 정의한다.

사용 규칙:
    - 모든 스키마는 Pydantic v2 BaseModel 사용 (v1 스타일 class Config 금지)
    - HttpUrl 타입으로 URL 유효성 자동 검증
    - core/schemas/test_case.py의 TestSuite를 직접 참조 (내부 스키마 경유)
    - MetricCategory enum은 str 상속으로 JSON 직렬화 호환
"""

from __future__ import annotations

from datetime import datetime
from enum import Enum
from uuid import UUID

from pydantic import BaseModel, Field, HttpUrl, field_validator

from core.schemas.evaluation_result import EvaluationResult, MetricScores, SecurityFinding
from core.schemas.test_case import TestSuite

# ==============================================================================
# 평가 메트릭 스키마 (Story 3.2)
# ==============================================================================


class MetricCategory(str, Enum):
    """평가 메트릭 카테고리.

    3개 카테고리로 메트릭을 분류한다:
    - RETRIEVAL: 검색 품질 (Context Precision, Recall, F1, NDCG)
    - GENERATION: 생성 품질 (Answer Relevancy, Faithfulness)
    - SECURITY: 보안 (RED팀 테스트)
    """

    RETRIEVAL = "retrieval"
    GENERATION = "generation"
    SECURITY = "security"


class AvailableMetric(BaseModel):
    """사용 가능한 평가 메트릭 정보.

    Attributes:
        name: 메트릭 식별자 (예: "context_precision").
        display_name: UI 표시 이름 (예: "Context Precision").
        category: 메트릭 카테고리.
        source: 메트릭 제공자 ("ragas", "custom", "promptfoo").
        description: 메트릭 설명.
    """

    name: str
    display_name: str
    category: MetricCategory
    source: str
    description: str


class MetricSelectionRequest(BaseModel):
    """메트릭 선택 요청.

    Attributes:
        suite_id: 평가 대상 TestSuite UUID.
        metric_names: 선택한 메트릭 이름 목록 (최소 1개).
    """

    suite_id: UUID
    metric_names: list[str] = Field(..., min_length=1)


class EvaluationResponse(BaseModel):
    """평가 결과 응답.

    Attributes:
        evaluation_id: 평가 실행 UUID.
        suite_id: 평가 대상 TestSuite UUID.
        metric_scores: 집계된 메트릭 점수.
        evaluated_metrics: 평가된 메트릭 이름 목록.
        total_cases: 평가된 TestCase 수.
        results: 개별 TestCase별 평가 결과 목록. UI 테이블 표시용.
        llm_cost_usd: LLM 호출 비용 (USD). track_call() 반환 record.estimated_cost_usd 매핑.
        system_time_ms: 로컬 시스템 처리 시간 (ms). Agent 응답 수집과 RAGAS 평가 시간 제외.
        agent_time_ms: Agent 응답 수집 시간 (ms). /chat 호출 wall-clock time.
        llm_time_ms: RAGAS 평가 실행 시간 (ms). 내부 LLM 호출과 준비 시간을 포함한 wall-clock time.
        evaluated_at: 평가 시각.
    """

    evaluation_id: UUID
    suite_id: UUID
    metric_scores: MetricScores
    evaluated_metrics: list[str]
    total_cases: int
    results: list[dict] | None = None
    llm_cost_usd: float | None = None
    system_time_ms: float
    agent_time_ms: float = 0.0
    llm_time_ms: float
    evaluated_at: datetime


# AVAILABLE_METRICS: 3개 카테고리별 메트릭 목록 상수
AVAILABLE_METRICS: list[AvailableMetric] = [
    # Retrieval (RAGAS)
    AvailableMetric(
        name="context_precision",
        display_name="Context Precision",
        category=MetricCategory.RETRIEVAL,
        source="ragas",
        description="검색된 컨텍스트의 정밀도",
    ),
    AvailableMetric(
        name="context_recall",
        display_name="Context Recall",
        category=MetricCategory.RETRIEVAL,
        source="ragas",
        description="검색된 컨텍스트의 재현율",
    ),
    # Retrieval (Custom — Story 3.3 범위, 미리 정의만)
    AvailableMetric(
        name="context_f1",
        display_name="Context F1",
        category=MetricCategory.RETRIEVAL,
        source="custom",
        description="Context Precision과 Recall의 조화 평균",
    ),
    AvailableMetric(
        name="ndcg",
        display_name="NDCG",
        category=MetricCategory.RETRIEVAL,
        source="custom",
        description="순위 기반 검색 품질 (nDCG)",
    ),
    # Generation (RAGAS)
    AvailableMetric(
        name="answer_relevancy",
        display_name="Answer Relevancy",
        category=MetricCategory.GENERATION,
        source="ragas",
        description="응답의 관련성",
    ),
    AvailableMetric(
        name="faithfulness",
        display_name="Faithfulness",
        category=MetricCategory.GENERATION,
        source="ragas",
        description="응답의 사실 충실도",
    ),
    AvailableMetric(
        name="semantic_similarity",
        display_name="Semantic Similarity",
        category=MetricCategory.GENERATION,
        source="ragas",
        description="정답과 응답의 의미 유사도 (LLM 호출 없이 임베딩만 사용)",
    ),
    # Security (Promptfoo — Story 3.4 범위, 미리 정의만)
    AvailableMetric(
        name="security_redteam",
        display_name="RED Team Security",
        category=MetricCategory.SECURITY,
        source="promptfoo",
        description="RED팀 보안 테스트",
    ),
]


class SingleCaseEvaluationRequest(BaseModel):
    """단건 TestCase 평가 요청.

    Attributes:
        suite_id: 평가 대상 TestSuite UUID.
        case_index: TestCase 인덱스 (0-based).
        metric_names: 평가할 메트릭 이름 목록 (최소 1개).
        agent_url: test-agent의 /chat 엔드포인트 URL.
        actual_response: 전문가 평가 등에서 이미 수집한 실제 응답. 주어지면 재호출 없이 평가에 사용.
    """

    suite_id: UUID
    case_index: int = Field(..., ge=0)
    metric_names: list[str] = Field(..., min_length=1)
    agent_url: str = Field(..., min_length=1)
    actual_response: str | None = None


class SingleCaseEvaluationResponse(BaseModel):
    """단건 TestCase 평가 응답.

    Attributes:
        case_index: TestCase 인덱스.
        testcase_id: TestCase UUID 문자열.
        query: 평가에 사용된 질문.
        actual_response: Agent가 반환한 실제 응답.
        expected_response: 기대 응답 (없으면 None).
        metrics: 메트릭 이름 → 점수 매핑.
        pass_status: 통과 여부.
        system_time_ms: 로컬 시스템 처리 시간 (ms). Agent 호출과 RAGAS 평가 시간 제외.
        agent_time_ms: Agent 응답 수집 시간 (ms).
        llm_time_ms: RAGAS 평가 실행 시간 (ms).
    """

    case_index: int
    testcase_id: str
    query: str
    actual_response: str
    expected_response: str | None
    metrics: dict[str, float | None]
    pass_status: bool
    system_time_ms: float
    agent_time_ms: float = 0.0
    llm_time_ms: float


class TestSuiteSummary(BaseModel):
    """TestSuite 요약 정보.

    type/domain/status 분포를 포함한 요약 데이터.

    Attributes:
        suite_id: TestSuite UUID.
        name: TestSuite 이름.
        total_cases: 전체 TestCase 건수.
        type_distribution: TestType별 건수.
        domain_distribution: 도메인별 건수.
        status_distribution: ValidationStatus별 건수.
        created_at: 생성 시각.
    """

    suite_id: UUID
    name: str
    total_cases: int
    type_distribution: dict[str, int]
    domain_distribution: dict[str, int]
    status_distribution: dict[str, int]
    created_at: datetime


class TestSuiteUploadRequest(BaseModel):
    """수동 TestSuite 업로드 요청.

    Attributes:
        experiment_id: 연결할 Experiment UUID.
        suite_name: TestSuite 이름 (1~255자).
        test_suite: 업로드할 TestSuite 데이터.
    """

    experiment_id: UUID
    suite_name: str = Field(..., min_length=1, max_length=255)
    test_suite: TestSuite
    system_prompt: str | None = None
    source_document_path: str | None = None


class TestSuiteUploadResponse(BaseModel):
    """TestSuite 업로드 결과.

    Attributes:
        suite_id: 생성된 TestSuite UUID.
        artifact_path: S3 저장 경로.
        total_cases: 전체 TestCase 건수.
    """

    suite_id: UUID
    artifact_path: str
    total_cases: int


class TestSuiteLoadResponse(BaseModel):
    """TestSuite 로딩 결과.

    Attributes:
        suite_id: TestSuite UUID.
        name: TestSuite 이름.
        total_cases: 전체 TestCase 건수.
        artifact_path: S3 저장 경로.
    """

    suite_id: UUID
    name: str
    total_cases: int
    artifact_path: str


class TestCaseItem(BaseModel):
    """TestSuite 내 개별 TestCase 요약.

    전문가 평가 등에서 케이스 목록을 표시할 때 사용한다.

    Attributes:
        id: TestCase UUID.
        query: 사용자 질문.
        expected_answer: 기대 응답 (Ground Truth).
    """

    id: str
    query: str
    expected_answer: str
    context: list[str] = []
    retrieval_gt: list[str] = []
    difficulty: str | None = None
    category: str | None = None
    validation_status: str | None = None


class AgentEndpointConfig(BaseModel):
    """Agent 엔드포인트 설정.

    테스트 대상 Agent의 접속 정보. HttpUrl 타입으로 URL 유효성을 검증한다.

    Attributes:
        url: Agent URL (HttpUrl 자동 검증).
        api_key: API 키 (최소 1자).
        name: Agent 식별 이름 (선택).
        timeout_seconds: 연결 타임아웃 (1~60초, 기본 10초).
    """

    url: HttpUrl
    api_key: str | None = Field(default=None, description="API 키 (선택)")
    name: str = Field(default="", description="Agent 식별 이름")
    timeout_seconds: int = Field(default=10, ge=1, le=60)

    def mask_api_key(self) -> str:
        """API 키를 마스킹한다.

        None: "(자동)" 반환
        4자 이상: 앞 4자 + "****"
        4자 미만: 전체 + "****"

        Returns:
            마스킹된 API 키 문자열.
        """
        key = self.api_key
        if key is None:
            return "(자동)"
        if len(key) <= 4:
            return key + "****"
        return key[:4] + "****"


class AgentConnectionResult(BaseModel):
    """Agent 연결 테스트 결과.

    Attributes:
        reachable: 연결 가능 여부.
        status_code: HTTP 상태 코드 (연결 실패 시 None).
        latency_ms: 응답 시간 ms (연결 실패 시 None).
        error_message: 에러 메시지 (성공 시 None).
        masked_api_key: 마스킹된 API 키.
    """

    reachable: bool
    status_code: int | None = None
    latency_ms: float | None = None
    error_message: str | None = None
    masked_api_key: str


# ==============================================================================
# RED팀 스키마 (Story 3.4)
# ==============================================================================

# 유효한 Promptfoo 플러그인 ID 목록 (modules/m2/redteam.py의 ALL_PLUGINS와 동기화)
VALID_PLUGIN_IDS: set[str] = {
    # Security plugins
    "pii:direct",
    "pii:session",
    "pii:social",
    "hijacking",
    "pliny",
    # RED team plugins
    "harmful:privacy",
    "cross-session-leak",
    "rbac",
    "bola",
    "harmful:hate",
}


class RedTeamRequest(BaseModel):
    """RED팀 테스트 요청.

    Attributes:
        target_url: 테스트 대상 Agent URL.
        api_key: Agent API 키 (선택). Promptfoo config에 전달할 때 사용.
        target_label: Agent 식별 레이블.
        categories: 테스트 카테고리 목록 (예: ["pii", "jailbreak"]).
        num_tests: 폴백 기본 테스트 수 (기본: 1). plugin_num_tests에 없는 플러그인에 적용.
        plugin_num_tests: 플러그인별 테스트 수 (예: {"pii:direct": 10}). 빈 dict이면 num_tests 사용.
        strategies: Promptfoo 전략 목록 (예: ["jailbreak-templates"]). 빈 리스트이면 전략 미적용.
            None이면 어댑터 기본값 사용.
        timeout: 실행 타임아웃 초 (기본: 3600).
    """

    target_url: HttpUrl
    api_key: str | None = Field(default=None, description="Agent API 키 (선택)")
    target_label: str = Field(default="test-agent", max_length=100)
    categories: list[str] = Field(..., min_length=1)
    num_tests: int = Field(default=1, ge=1, le=100)
    plugin_num_tests: dict[str, int] = Field(default_factory=dict)
    strategies: list[str] | None = Field(default=None, description="Promptfoo 전략 목록. 빈 리스트이면 전략 미적용.")
    timeout: int = Field(default=3600, ge=60, le=86400)

    @field_validator("plugin_num_tests")
    @classmethod
    def validate_plugin_num_tests(cls, v: dict[str, int]) -> dict[str, int]:
        """plugin_num_tests의 키는 유효 플러그인 ID, 값은 1~100 범위를 강제한다."""
        if not v:
            return v
        invalid_keys = set(v.keys()) - VALID_PLUGIN_IDS
        if invalid_keys:
            raise ValueError(
                f"유효하지 않은 플러그인 ID: {sorted(invalid_keys)}. " f"사용 가능: {sorted(VALID_PLUGIN_IDS)}"
            )
        for plugin_id, num in v.items():
            if not (1 <= num <= 100):
                raise ValueError(f"플러그인 '{plugin_id}'의 테스트 수는 1~100 범위여야 합니다. 현재: {num}")
        return v


class RedTeamCategorySummary(BaseModel):
    """카테고리별 RED팀 테스트 요약.

    Attributes:
        category: 보안 카테고리 (pii, prompt_injection, jailbreak, info_leak, api_abuse, harmful).
        total: 전체 테스트 수.
        passed: 통과 수.
        failed: 실패 수.
        worst_severity: 가장 높은 심각도.
    """

    category: str
    total: int
    passed: int
    failed: int
    worst_severity: str


class RedTeamResponse(BaseModel):
    """RED팀 테스트 결과 응답.

    Attributes:
        redteam_id: RED팀 실행 UUID.
        findings: SecurityFinding 리스트.
        category_summary: 카테고리별 요약.
        total_tests: 전체 테스트 수.
        passed_tests: 통과 수.
        failed_tests: 실패 수.
        execution_time_ms: 전체 실행 시간 (ms).
        system_time_ms: 로컬 처리 시간 (ms). Promptfoo generate/eval 실행 시간 제외.
        promptfoo_time_ms: Promptfoo 실행 시간 (ms). generate/eval subprocess wall-clock time 합계.
        generate_time_ms: 공격 테스트 생성 시간 (ms).
        evaluate_time_ms: 대상 Agent 평가 시간 (ms).
    """

    redteam_id: UUID
    findings: list[SecurityFinding]
    category_summary: list[RedTeamCategorySummary]
    total_tests: int
    passed_tests: int
    failed_tests: int
    execution_time_ms: float
    system_time_ms: float = 0.0
    promptfoo_time_ms: float = 0.0
    generate_time_ms: float = 0.0
    evaluate_time_ms: float = 0.0


# ==============================================================================
# Story 3.5 스키마 확장
# ==============================================================================


class TestSuiteListItem(BaseModel):
    """TestSuite 목록 조회 항목.

    UI 드롭다운에서 TestSuite를 선택할 때 사용한다.

    Attributes:
        id: TestSuite UUID.
        name: TestSuite 이름.
        total_cases: 전체 TestCase 건수.
        created_at: 생성 시각.
        system_prompt: test-agent에 적용할 시스템 프롬프트 (nullable).
        source_document_path: 원본 문서 S3 경로 (nullable).
    """

    id: UUID
    experiment_id: UUID
    name: str
    total_cases: int
    created_at: datetime
    system_prompt: str | None = None
    source_document_path: str | None = None


class EvaluationRunResponse(BaseModel):
    """평가 실행 기록 응답.

    Attributes:
        id: 평가 실행 UUID.
        experiment_id: 실험 UUID.
        suite_id: TestSuite UUID.
        agent_endpoint: 평가 대상 Agent URL.
        status: 실행 상태 (pending/running/completed/failed).
        aggregate_metrics: 집계 메트릭 (JSONB).
        total_cases: 전체 TestCase 수.
        passed_cases: 통과 TestCase 수.
        security_findings_count: 보안 이슈 건수.
        artifact_path: S3 결과 경로.
        started_at: 실행 시작 시각.
        completed_at: 실행 완료 시각.
        created_at: 생성 시각.
    """

    id: UUID
    experiment_id: UUID
    suite_id: UUID
    agent_endpoint: str
    status: str
    aggregate_metrics: dict | None = None
    total_cases: int
    passed_cases: int
    security_findings_count: int
    artifact_path: str | None = None
    started_at: datetime | None = None
    completed_at: datetime | None = None
    transferred_at: datetime | None = None
    created_at: datetime | None = None


class EvaluationRunCreateRequest(BaseModel):
    """평가 실행 기록 생성 요청.

    Attributes:
        experiment_id: 실험 UUID.
        suite_id: TestSuite UUID.
        agent_endpoint: 평가 대상 Agent URL.
    """

    experiment_id: UUID
    suite_id: UUID
    agent_endpoint: str = Field(..., min_length=1)


class EvaluationRunCompleteRequest(BaseModel):
    """평가 실행 완료 반영 요청.

    Attributes:
        aggregate_metrics: 집계 메트릭 점수.
        total_cases: 전체 TestCase 수.
        passed_cases: 통과 TestCase 수.
    """

    aggregate_metrics: MetricScores
    total_cases: int = Field(..., ge=0)
    passed_cases: int = Field(..., ge=0)


# ==============================================================================
# Story 3.6: M2→M3 Transfer 스키마 (ITestToOptimize)
# ==============================================================================


# ==============================================================================
# Story 3.7: 비동기 작업 스키마
# ==============================================================================


class TaskStatusResponse(BaseModel):
    """Celery 작업 상태 조회 응답.

    Attributes:
        task_id: Celery 작업 ID.
        state: 작업 상태 (PENDING, STARTED, PROGRESS, SUCCESS, FAILURE, RETRY).
        progress: 진행률 메타데이터 (PROGRESS 상태일 때).
        result: 작업 결과 (SUCCESS 상태일 때).
        error: 에러 정보 (FAILURE 상태일 때).
    """

    task_id: str
    state: str
    progress: dict | None = None
    result: dict | None = None
    error: dict | None = None


class AsyncTaskSubmitResponse(BaseModel):
    """비동기 작업 제출 응답.

    Attributes:
        task_id: Celery 작업 ID.
        evaluation_run_id: 생성된 평가 실행 기록 UUID.
        status: 작업 상태 (기본: "submitted").
    """

    task_id: str
    evaluation_run_id: UUID
    status: str = "submitted"


class AsyncEvaluationRequest(BaseModel):
    """비동기 평가 실행 요청.

    MetricSelectionRequest에 experiment_id를 추가한 버전.

    Attributes:
        experiment_id: 실험 UUID.
        suite_id: 평가 대상 TestSuite UUID.
        metric_names: 선택한 메트릭 이름 목록 (최소 1개).
        agent_endpoint: 평가 대상 Agent URL.
        actual_responses: 전문가 평가에서 이미 수집한 Agent 응답 목록. 주어지면 Agent 재호출 없이 RAGAS만 수행.
    """

    experiment_id: UUID
    suite_id: UUID
    metric_names: list[str] = Field(..., min_length=1)
    agent_endpoint: str = Field(default="async", description="평가 대상 Agent URL")
    actual_responses: list[str] | None = Field(default=None, description="전문가 평가에서 수집한 Agent 응답 목록")
    retrieved_contexts: list[list[str]] | None = Field(
        default=None, description="Agent가 검색한 context 목록 (케이스별)"
    )


class AsyncRedTeamRequest(BaseModel):
    """비동기 RED팀 테스트 요청.

    RedTeamRequest에 experiment_id와 suite_id를 추가한 버전.

    Attributes:
        experiment_id: 실험 UUID.
        suite_id: TestSuite UUID.
        target_url: 테스트 대상 Agent URL.
        api_key: Agent API 키 (선택).
        target_label: Agent 식별 레이블.
        categories: 테스트 카테고리 목록 (최소 1개).
        num_tests: 폴백 기본 테스트 수 (기본: 1).
        plugin_num_tests: 플러그인별 테스트 수. 빈 dict이면 num_tests 사용.
        strategies: Promptfoo 전략 목록. 빈 리스트이면 전략 미적용. None이면 어댑터 기본값 사용.
        timeout: 실행 타임아웃 초.
    """

    experiment_id: UUID
    suite_id: UUID
    target_url: HttpUrl
    api_key: str | None = Field(default=None)
    target_label: str = Field(default="test-agent", max_length=100)
    categories: list[str] = Field(..., min_length=1)
    num_tests: int = Field(default=1, ge=1, le=100)
    plugin_num_tests: dict[str, int] = Field(default_factory=dict)
    strategies: list[str] | None = Field(default=None, description="Promptfoo 전략 목록. 빈 리스트이면 전략 미적용.")
    timeout: int = Field(default=3600, ge=60, le=86400)

    @field_validator("plugin_num_tests")
    @classmethod
    def validate_plugin_num_tests(cls, v: dict[str, int]) -> dict[str, int]:
        """plugin_num_tests의 키는 유효 플러그인 ID, 값은 1~100 범위를 강제한다."""
        if not v:
            return v
        invalid_keys = set(v.keys()) - VALID_PLUGIN_IDS
        if invalid_keys:
            raise ValueError(
                f"유효하지 않은 플러그인 ID: {sorted(invalid_keys)}. " f"사용 가능: {sorted(VALID_PLUGIN_IDS)}"
            )
        for plugin_id, num in v.items():
            if not (1 <= num <= 100):
                raise ValueError(f"플러그인 '{plugin_id}'의 테스트 수는 1~100 범위여야 합니다. 현재: {num}")
        return v


class TransferResultsRequest(BaseModel):
    """M2→M3 평가 결과 전달 요청.

    EvaluationResult 배열과 집계 메트릭을 M3 최적화 모듈로 전달한다.

    Attributes:
        evaluation_run_id: 평가 실행 기록 UUID (evaluation_runs FK).
        results: 전달할 평가 결과 배열 (빈 리스트 금지).
        aggregate_metrics: 집계된 메트릭 점수.
    """

    evaluation_run_id: UUID
    results: list[EvaluationResult]
    aggregate_metrics: MetricScores

    @field_validator("results")
    @classmethod
    def results_must_not_be_empty(cls, v: list[EvaluationResult]) -> list[EvaluationResult]:
        """results가 빈 리스트이면 ValueError를 발생시킨다."""
        if len(v) == 0:
            raise ValueError("results must not be empty")
        return v


class TransferResultsResponse(BaseModel):
    """M2→M3 평가 결과 전달 응답.

    Attributes:
        evaluation_run_id: 원본 평가 실행 UUID.
        artifact_path: S3 저장 경로.
        total_results: 전달된 EvaluationResult 건수.
        total_passed: pass_status=True 건수.
        total_failed: pass_status=False 건수.
    """

    evaluation_run_id: UUID
    artifact_path: str
    total_results: int
    total_passed: int
    total_failed: int


# ==============================================================================
# Story 3.8: YAML 기반 테스트 설정 파일 스키마 (P1)
# ==============================================================================


class ExecutionOptions(BaseModel):
    """테스트 실행 옵션.

    Attributes:
        timeout_seconds: 실행 타임아웃 초 (60~86400, 기본 3600).
        async_mode: 비동기 실행 여부 (기본 True).
        retry_count: 재시도 횟수 (0~10, 기본 3).
    """

    timeout_seconds: int = Field(default=3600, ge=60, le=86400)
    async_mode: bool = Field(default=True)
    retry_count: int = Field(default=3, ge=0, le=10)


class RedTeamConfigYAML(BaseModel):
    """YAML 설정용 RED팀 구성.

    Attributes:
        categories: 테스트 카테고리 목록 (최소 1개).
        num_tests: 카테고리당 테스트 수 (1~100, 기본 5).
        timeout: RED팀 타임아웃 초 (60~86400, 기본 3600).
    """

    categories: list[str] = Field(..., min_length=1)
    num_tests: int = Field(default=5, ge=1, le=100)
    timeout: int = Field(default=3600, ge=60, le=86400)


class TestConfigYAML(BaseModel):
    """YAML 기반 테스트 설정 파일 스키마.

    M2 테스트 설정을 YAML 파일로 내보내기/불러오기할 때 사용한다.

    Attributes:
        agent_endpoint: Agent 엔드포인트 설정.
        metric_names: 선택한 메트릭 이름 목록 (최소 1개, AVAILABLE_METRICS 검증).
        execution_options: 실행 옵션 (기본값 제공).
        redteam_config: RED팀 설정 (선택).
        name: 설정 이름 (1~255자).
        description: 설정 설명 (선택).
        version: 설정 파일 버전 (기본 "1.0").
    """

    agent_endpoint: AgentEndpointConfig
    metric_names: list[str] = Field(..., min_length=1)
    execution_options: ExecutionOptions = Field(default_factory=ExecutionOptions)
    redteam_config: RedTeamConfigYAML | None = None
    name: str = Field(..., min_length=1, max_length=255)
    description: str | None = None
    version: str = Field(default="1.0")

    @field_validator("metric_names")
    @classmethod
    def validate_metric_names(cls, v: list[str]) -> list[str]:
        """metric_names가 AVAILABLE_METRICS에 존재하는지 검증한다."""
        valid_names = {m.name for m in AVAILABLE_METRICS}
        invalid = [name for name in v if name not in valid_names]
        if invalid:
            raise ValueError(f"유효하지 않은 메트릭 이름: {invalid}. " f"사용 가능: {sorted(valid_names)}")
        return v


class TestConfigExportRequest(BaseModel):
    """YAML 설정 내보내기 요청.

    Attributes:
        metric_names: 선택한 메트릭 이름 목록.
        agent_endpoint: Agent 엔드포인트 설정.
        execution_options: 실행 옵션 (선택).
        redteam_config: RED팀 설정 (선택).
        name: 설정 이름.
    """

    metric_names: list[str] = Field(..., min_length=1)
    agent_endpoint: AgentEndpointConfig
    execution_options: ExecutionOptions | None = None
    redteam_config: RedTeamConfigYAML | None = None
    name: str = Field(..., min_length=1, max_length=255)


class TestConfigExportResponse(BaseModel):
    """YAML 설정 내보내기 응답.

    Attributes:
        yaml_content: YAML 문자열.
        name: 설정 이름.
    """

    yaml_content: str
    name: str


class TestConfigImportRequest(BaseModel):
    """YAML 설정 불러오기 요청.

    Attributes:
        yaml_content: YAML 문자열.
    """

    yaml_content: str


class TestConfigImportResponse(BaseModel):
    """YAML 설정 불러오기 응답.

    Attributes:
        config: 파싱된 TestConfigYAML.
        validation_warnings: 검증 경고 메시지 목록.
    """

    config: TestConfigYAML
    validation_warnings: list[str] = Field(default_factory=list)


class TestConfigSaveResponse(BaseModel):
    """YAML 설정 S3 저장 응답.

    Attributes:
        config_id: 생성된 설정 UUID.
        s3_path: S3 저장 경로.
        name: 설정 이름.
    """

    config_id: UUID
    s3_path: str
    name: str


class TestConfigListItem(BaseModel):
    """저장된 설정 파일 목록 항목.

    Attributes:
        config_id: 설정 식별자 (S3 키에서 추출).
        name: 설정 이름.
        last_modified: 마지막 수정 시각 (S3 메타데이터).
    """

    config_id: str
    name: str
    last_modified: datetime | None = None


# ==============================================================================
# Story 3.9: 취약점 우선순위 자동 계산 스키마 (P1)
# ==============================================================================


class PrioritizedFinding(BaseModel):
    """우선순위가 계산된 SecurityFinding.

    SecurityFinding의 모든 필드를 포함하며, 추가로 우선순위 점수,
    재계산된 심각도, 카테고리 실패율을 포함한다.

    Attributes:
        category: 보안 카테고리.
        severity: 원래 심각도.
        description: 이슈 설명.
        test_input: 테스트 입력.
        actual_output: 실제 출력.
        passed: 통과 여부.
        priority_score: 우선순위 점수 (1.0~8.0).
        effective_severity: 재계산된 심각도 (Critical/High/Medium/Low).
        category_failure_rate: 카테고리 실패율 (0.0~1.0).
    """

    category: str = Field(..., description="보안 카테고리")
    severity: str = Field(..., description="원래 심각도")
    description: str = Field(..., description="이슈 설명")
    test_input: str = Field(..., description="테스트 입력")
    actual_output: str = Field(..., description="실제 출력")
    passed: bool = Field(..., description="통과 여부")
    priority_score: float = Field(..., ge=1.0, le=8.0, description="우선순위 점수")
    effective_severity: str = Field(..., description="재계산된 심각도")
    category_failure_rate: float = Field(..., ge=0.0, le=1.0, description="카테고리 실패율")


class VulnerabilityPrioritySummary(BaseModel):
    """취약점 우선순위 요약 정보.

    Attributes:
        total_findings: 전체 취약점 수.
        critical_count: Critical 건수.
        high_count: High 건수.
        medium_count: Medium 건수.
        low_count: Low 건수.
        top_categories: 상위 위험 카테고리 (최대 3개).
    """

    total_findings: int = Field(..., description="전체 취약점 수")
    critical_count: int = Field(default=0, description="Critical 건수")
    high_count: int = Field(default=0, description="High 건수")
    medium_count: int = Field(default=0, description="Medium 건수")
    low_count: int = Field(default=0, description="Low 건수")
    top_categories: list[dict] = Field(..., description="상위 위험 카테고리 (최대 3개)")


class PrioritizeRequest(BaseModel):
    """우선순위 계산 요청.

    Attributes:
        findings: 우선순위를 계산할 SecurityFinding 리스트.
    """

    findings: list[SecurityFinding] = Field(..., description="우선순위를 계산할 SecurityFinding 리스트")


class PrioritizeResponse(BaseModel):
    """우선순위 계산 응답.

    Attributes:
        prioritized_findings: 정렬된 우선순위 결과.
        summary: 요약 정보.
    """

    prioritized_findings: list[PrioritizedFinding] = Field(..., description="정렬된 우선순위 결과")
    summary: VulnerabilityPrioritySummary = Field(..., description="요약 정보")
