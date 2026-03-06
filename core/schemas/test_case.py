"""TestCase 관련 스키마.

모든 모듈이 공유하는 테스트 케이스 내부 표준 데이터 구조를 정의한다.
ADR-002 데이터 아키텍처의 핵심 구현체이다.
"""

from datetime import datetime
from enum import Enum
from uuid import UUID, uuid4

from pydantic import BaseModel, Field, field_validator


class TestType(str, Enum):
    """테스트 유형."""

    TESTING = "testing"
    TRAINING = "training"
    SECURITY = "security"

    def __str__(self) -> str:
        return self.value


class ValidationStatus(str, Enum):
    """검증 상태."""

    PENDING = "PENDING"
    PASSED = "PASSED"
    FAILED = "FAILED"

    def __str__(self) -> str:
        return self.value


class TestCaseInput(BaseModel):
    """테스트 케이스 입력.

    사용자 질문과 RAG 컨텍스트 문서 목록을 포함한다.
    """

    query: str = Field(..., min_length=1, description="사용자 질문")
    context: list[str] = Field(default_factory=list, description="RAG 컨텍스트 문서 목록")


class TestCaseExpectedOutput(BaseModel):
    """테스트 케이스 기대 출력.

    Ground Truth 응답과 검색 정답 문서 ID 목록을 포함한다.
    """

    response: str = Field(..., description="기대 응답 (Ground Truth)")
    retrieval_gt: list[str] = Field(default_factory=list, description="검색 정답 문서 ID 목록")


class TestCaseMetadata(BaseModel):
    """테스트 케이스 메타데이터.

    도메인, 난이도, 태그 등 부가 정보를 포함한다.
    """

    domain: str | None = Field(default=None, description="도메인")
    difficulty: str | None = Field(default=None, description="난이도")
    tags: list[str] = Field(default_factory=list, description="태그 목록")
    agent_type: str | None = Field(default=None, description="에이전트 유형")
    created_at: datetime = Field(default_factory=datetime.utcnow, description="생성 시각")
    llm_ms: int | None = Field(default=None, description="건당 LLM 호출 시간 (ms)")
    sys_us: int | None = Field(default=None, description="건당 시스템 처리 시간 (μs)")


class TestCase(BaseModel):
    """테스트 케이스.

    FR-M1-006 필수 필드: id, input.query, input.context,
    expected_output, test_type, metadata, validation_status.
    """

    id: UUID = Field(default_factory=uuid4, description="테스트 케이스 ID")
    input: TestCaseInput = Field(..., description="테스트 케이스 입력")
    expected_output: TestCaseExpectedOutput = Field(..., description="테스트 케이스 기대 출력")
    test_type: TestType = Field(..., description="테스트 유형")
    metadata: TestCaseMetadata = Field(default_factory=TestCaseMetadata, description="메타데이터")
    validation_status: ValidationStatus = Field(default=ValidationStatus.PENDING, description="검증 상태")


class TestSuite(BaseModel):
    """테스트 스위트.

    최소 1개 이상의 TestCase를 포함해야 한다.
    """

    id: UUID = Field(default_factory=uuid4, description="테스트 스위트 ID")
    name: str = Field(..., description="테스트 스위트 이름")
    test_cases: list[TestCase] = Field(..., description="테스트 케이스 목록")
    system_prompt: str | None = Field(default=None, description="test-agent에 적용할 시스템 프롬프트")
    created_at: datetime = Field(default_factory=datetime.utcnow, description="생성 시각")

    @field_validator("test_cases")
    @classmethod
    def test_cases_must_not_be_empty(
        cls,
        v: list[TestCase],
    ) -> list[TestCase]:
        """test_cases는 최소 1개 이상이어야 한다."""
        if len(v) == 0:
            raise ValueError("test_cases must contain at least one TestCase")
        return v
