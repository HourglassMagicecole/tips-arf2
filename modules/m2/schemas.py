"""M2 모듈 전용 Pydantic v2 스키마.

TestSuite 로딩/업로드 요청·응답, Agent 엔드포인트 설정, 연결 테스트 결과 스키마를 정의한다.

사용 규칙:
    - 모든 스키마는 Pydantic v2 BaseModel 사용 (v1 스타일 class Config 금지)
    - HttpUrl 타입으로 URL 유효성 자동 검증
    - core/schemas/test_case.py의 TestSuite를 직접 참조 (내부 스키마 경유)
"""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field, HttpUrl

from core.schemas.test_case import TestSuite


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
    api_key: str = Field(..., min_length=1)
    name: str = Field(default="", description="Agent 식별 이름")
    timeout_seconds: int = Field(default=10, ge=1, le=60)

    def mask_api_key(self) -> str:
        """API 키를 마스킹한다.

        4자 이상: 앞 4자 + "****"
        4자 미만: 전체 + "****"

        Returns:
            마스킹된 API 키 문자열.
        """
        key = self.api_key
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
