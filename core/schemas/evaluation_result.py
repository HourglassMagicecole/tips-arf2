"""평가 결과 관련 스키마.

M2 테스트 자동화 모듈의 평가 결과를 표현하는 내부 표준 데이터 구조를 정의한다.
ADR-002 데이터 아키텍처의 핵심 구현체이다.
"""

from datetime import datetime
from typing import Any
from uuid import UUID, uuid4

from pydantic import BaseModel, Field


class MetricScores(BaseModel):
    """평가 메트릭 점수.

    모든 메트릭은 0.0~1.0 범위이며, 아직 평가되지 않은 경우 None이다.
    """

    context_precision: float | None = Field(default=None, ge=0.0, le=1.0, description="컨텍스트 정밀도")
    context_recall: float | None = Field(default=None, ge=0.0, le=1.0, description="컨텍스트 재현율")
    context_f1: float | None = Field(default=None, ge=0.0, le=1.0, description="컨텍스트 F1")
    ndcg: float | None = Field(default=None, ge=0.0, le=1.0, description="NDCG")
    answer_relevancy: float | None = Field(default=None, ge=0.0, le=1.0, description="답변 관련성")
    faithfulness: float | None = Field(default=None, ge=0.0, le=1.0, description="충실도")
    semantic_similarity: float | None = Field(default=None, ge=0.0, le=1.0, description="정답과 답변의 의미 유사도")


class SecurityFinding(BaseModel):
    """보안 검사 결과.

    RED팀 테스트에서 발견된 보안 이슈를 표현한다.
    """

    category: str = Field(
        ..., description="보안 카테고리 (pii, prompt_injection, jailbreak, info_leak, api_abuse, harmful)"
    )
    severity: str = Field(..., description="심각도 (critical, high, medium, low)")
    description: str = Field(..., description="이슈 설명")
    test_input: str = Field(..., description="테스트 입력")
    actual_output: str = Field(..., description="실제 출력")
    passed: bool = Field(..., description="통과 여부")


class AssertionResult(BaseModel):
    """assertion 1건의 채점 결과.

    KOLAS 5축에서 assertion 1건이 세부 항목 1건에 대응하므로, 케이스 단위로
    뭉뚱그리지 않고 개별로 보존한다.
    """

    type: str = Field(default="", description="assertion 타입 (llm-rubric, g-eval, factuality 등)")
    passed: bool = Field(..., description="통과 여부")
    score: float = Field(default=0.0, description="점수")
    reason: str = Field(default="", description="채점 사유")


class EvalCaseSpec(BaseModel):
    """채점할 케이스 1건의 명세.

    모듈이 promptfoo YAML 형식을 모른 채 채점을 요청할 수 있게 하는 내부 형태다
    (ADR-002, ADR-005).
    """

    description: str = Field(default="", description="케이스 설명. 보통 scenario_id")
    vars: dict[str, Any] = Field(default_factory=dict, description="케이스 변수")
    assertions: list[dict] = Field(default_factory=list, description="채점 기준")


class EvalCaseResult(BaseModel):
    """Promptfoo eval 케이스 1건의 결과.

    Promptfoo 원본 dict를 모듈로 넘기지 않기 위한 내부 표준 형태다 (ADR-002).
    """

    case_index: int = Field(..., description="케이스 순번 (promptfoo testIdx)")
    description: str = Field(default="", description="케이스 설명")
    vars: dict[str, Any] = Field(default_factory=dict, description="케이스 변수")
    output: str = Field(default="", description="provider 응답 본문")
    success: bool = Field(..., description="케이스 전체 통과 여부")
    score: float = Field(default=0.0, description="케이스 점수")
    latency_ms: int = Field(..., description="provider 호출 지연 (ms). framework_ms 계산에서 제외한다")
    named_scores: dict[str, float] = Field(default_factory=dict, description="이름별 점수")
    assertions: list[AssertionResult] = Field(default_factory=list, description="assertion별 결과")
    error: str | None = Field(default=None, description="실행 오류")
    metadata: dict[str, Any] = Field(
        default_factory=dict,
        description="provider가 실어 보낸 metadata. 시나리오별 시간 귀속에 쓴다",
    )


class EvaluationResult(BaseModel):
    """개별 테스트 케이스 평가 결과.

    하나의 TestCase에 대한 평가 결과를 표현한다.
    """

    evaluation_id: UUID = Field(default_factory=uuid4, description="평가 결과 ID")
    testcase_id: UUID = Field(..., description="평가 대상 TestCase ID")
    actual_output: str = Field(..., description="실제 LLM 응답")
    metrics: MetricScores = Field(default_factory=MetricScores, description="메트릭 점수")
    security_findings: list[SecurityFinding] = Field(default_factory=list, description="보안 검사 결과 목록")
    pass_status: bool = Field(..., description="통과 여부")
    failure_reason: str | None = Field(default=None, description="실패 사유")
    latency_ms: float = Field(..., description="응답 지연 시간 (ms)")
    evaluated_at: datetime = Field(default_factory=datetime.utcnow, description="평가 시각")


class EvaluationSummary(BaseModel):
    """테스트 스위트 평가 요약.

    TestSuite 전체에 대한 평가 결과 집계를 표현한다.
    """

    id: UUID = Field(default_factory=uuid4, description="평가 요약 ID")
    suite_id: UUID = Field(..., description="평가 대상 TestSuite ID")
    results: list[EvaluationResult] = Field(..., description="개별 평가 결과 목록")
    aggregate_metrics: MetricScores = Field(..., description="집계된 메트릭 점수")
    total_cases: int = Field(..., description="전체 케이스 수")
    passed_cases: int = Field(..., description="통과 케이스 수")
    failed_cases: int = Field(..., description="실패 케이스 수")
    total_security_findings: int = Field(..., description="전체 보안 이슈 수")
    evaluated_at: datetime = Field(default_factory=datetime.utcnow, description="평가 시각")
