"""M2Service — 테스트 자동화 핵심 비즈니스 로직.

TestSuite 로딩/업로드, 요약 정보 조회, Agent 연결 테스트를 수행한다.

사용 규칙:
    - S3 접근: StorageAdapter를 DI로 주입받아 사용 (ADR-005)
    - httpx: Agent ping 전용, fatal_implications 대상 아님 (Dev Notes 참조)
    - 모든 예외는 EvaluationError(ARFBaseError 하위)로 변환 (#5)
    - test_agent_connection은 @staticmethod (DB/S3 독립)
"""

from __future__ import annotations

import json
import time
from collections import Counter
from uuid import UUID, uuid4

import httpx
import structlog
from sqlalchemy.ext.asyncio import AsyncSession

from core.adapters.storage_adapter import StorageAdapter
from core.exceptions import EvaluationError, StorageError
from core.models.experiment import Experiment
from core.models.test_suite import TestSuiteRecord
from core.schemas.test_case import TestSuite
from modules.m2.schemas import (
    AgentConnectionResult,
    AgentEndpointConfig,
    TestSuiteSummary,
    TestSuiteUploadRequest,
    TestSuiteUploadResponse,
)

logger = structlog.get_logger(__name__)


class M2Service:
    """테스트 자동화 서비스.

    생성자에서 AsyncSession, StorageAdapter를 주입받는다.
    API 핸들러에서 요청별로 인스턴스를 생성한다.

    Args:
        session: DB 세션 (요청별 DI).
        storage_adapter: S3 스토리지 어댑터 (싱글턴 DI).
    """

    def __init__(
        self,
        session: AsyncSession,
        storage_adapter: StorageAdapter,
    ) -> None:
        self._session = session
        self._storage_adapter = storage_adapter
        self._logger = structlog.get_logger(__name__).bind(service="M2Service")

    async def load_test_suite(self, suite_id: UUID) -> TestSuite:
        """S3에서 TestSuite JSON을 다운로드하여 파싱한다.

        Args:
            suite_id: 로딩할 TestSuite의 UUID.

        Returns:
            파싱된 TestSuite 객체.

        Raises:
            EvaluationError: SUITE_NOT_FOUND, INVALID_TESTSUITE, SUITE_LOAD_FAILED.
        """
        # 1. DB 레코드 조회
        record = await self._session.get(TestSuiteRecord, suite_id)
        if record is None:
            raise EvaluationError(
                message=f"TestSuite를 찾을 수 없습니다: {suite_id}",
                error_code="SUITE_NOT_FOUND",
                details={"suite_id": str(suite_id)},
            )

        # 2. S3에서 JSON 다운로드
        try:
            data = self._storage_adapter.download(
                self._storage_adapter.default_bucket,
                record.artifact_path,
            )
        except StorageError as e:
            raise EvaluationError(
                message=f"TestSuite 로딩 실패: {e}",
                error_code="SUITE_LOAD_FAILED",
                details={"suite_id": str(suite_id), "artifact_path": record.artifact_path},
            ) from e

        # 3. JSON 파싱 + Pydantic 유효성 검증
        try:
            test_suite = TestSuite.model_validate_json(data)
        except (json.JSONDecodeError, Exception) as e:
            raise EvaluationError(
                message=f"TestSuite JSON이 유효하지 않습니다: {e}",
                error_code="INVALID_TESTSUITE",
                details={"suite_id": str(suite_id), "parse_error": str(e)},
            ) from e

        self._logger.info(
            "test_suite_loaded",
            suite_id=str(suite_id),
            total_cases=len(test_suite.test_cases),
        )
        return test_suite

    async def get_suite_summary(self, suite_id: UUID) -> TestSuiteSummary:
        """TestSuite 요약 정보를 반환한다.

        Args:
            suite_id: 요약할 TestSuite의 UUID.

        Returns:
            TestSuiteSummary 객체 (type/domain/status 분포 포함).

        Raises:
            EvaluationError: load_test_suite에서 발생하는 에러를 그대로 전파.
        """
        # DB 레코드 조회 (name, created_at 추출)
        record = await self._session.get(TestSuiteRecord, suite_id)
        if record is None:
            raise EvaluationError(
                message=f"TestSuite를 찾을 수 없습니다: {suite_id}",
                error_code="SUITE_NOT_FOUND",
                details={"suite_id": str(suite_id)},
            )

        test_suite = await self.load_test_suite(suite_id)

        # 분포 집계
        type_counter: Counter[str] = Counter()
        domain_counter: Counter[str] = Counter()
        status_counter: Counter[str] = Counter()

        for tc in test_suite.test_cases:
            type_counter[tc.test_type.value] += 1

            domain = "unknown"
            if tc.metadata and tc.metadata.domain:
                domain = tc.metadata.domain
            domain_counter[domain] += 1

            status_counter[tc.validation_status.value] += 1

        return TestSuiteSummary(
            suite_id=suite_id,
            name=record.name,
            total_cases=len(test_suite.test_cases),
            type_distribution=dict(type_counter),
            domain_distribution=dict(domain_counter),
            status_distribution=dict(status_counter),
            created_at=record.created_at,
        )

    async def upload_test_suite(self, request: TestSuiteUploadRequest) -> TestSuiteUploadResponse:
        """TestSuite를 S3에 업로드하고 DB에 메타데이터를 기록한다.

        best-effort cleanup: DB commit 실패 시 S3 업로드를 보상 삭제한다.

        Args:
            request: 업로드 요청 (experiment_id, suite_name, test_suite).

        Returns:
            TestSuiteUploadResponse (suite_id, artifact_path, total_cases).

        Raises:
            EvaluationError: EXPERIMENT_NOT_FOUND, UPLOAD_FAILED.
        """
        # 1. Experiment 존재 확인
        experiment = await self._session.get(Experiment, request.experiment_id)
        if experiment is None:
            raise EvaluationError(
                message=f"Experiment를 찾을 수 없습니다: {request.experiment_id}",
                error_code="EXPERIMENT_NOT_FOUND",
                details={"experiment_id": str(request.experiment_id)},
            )

        # 2. 새 UUID 할당 및 S3 경로 생성
        suite_id = uuid4()
        artifact_path = f"test-suites/{suite_id}.json"

        # 3. JSON 직렬화 (suite_id와 name을 일관되게 설정)
        updated_suite = request.test_suite.model_copy(
            update={"id": suite_id, "name": request.suite_name}
        )
        json_data = updated_suite.model_dump_json()

        # 4. S3 업로드
        try:
            self._storage_adapter.upload(
                self._storage_adapter.default_bucket,
                artifact_path,
                json_data.encode("utf-8"),
            )
        except StorageError as e:
            raise EvaluationError(
                message=f"TestSuite S3 업로드 실패: {e}",
                error_code="UPLOAD_FAILED",
                details={"suite_id": str(suite_id), "original_error": str(e)},
            ) from e

        # 5. DB 저장 (best-effort cleanup on failure)
        try:
            record = TestSuiteRecord(
                id=suite_id,
                experiment_id=request.experiment_id,
                name=request.suite_name,
                total_cases=len(request.test_suite.test_cases),
                artifact_path=artifact_path,
            )
            self._session.add(record)
            await self._session.commit()
        except Exception as e:
            # 세션 롤백
            await self._session.rollback()
            # best-effort S3 보상 삭제
            try:
                self._storage_adapter.delete(
                    self._storage_adapter.default_bucket,
                    artifact_path,
                )
                self._logger.warning(
                    "s3_compensating_delete_success",
                    artifact_path=artifact_path,
                )
            except Exception as cleanup_err:
                self._logger.error(
                    "s3_compensating_delete_failed",
                    artifact_path=artifact_path,
                    cleanup_error=str(cleanup_err),
                )

            raise EvaluationError(
                message=f"TestSuite 저장 실패: {e}",
                error_code="UPLOAD_FAILED",
                details={"suite_id": str(suite_id), "original_error": str(e)},
            ) from e

        self._logger.info(
            "test_suite_uploaded",
            suite_id=str(suite_id),
            artifact_path=artifact_path,
            total_cases=len(request.test_suite.test_cases),
        )

        return TestSuiteUploadResponse(
            suite_id=suite_id,
            artifact_path=artifact_path,
            total_cases=len(request.test_suite.test_cases),
        )

    @staticmethod
    async def test_agent_connection(
        config: AgentEndpointConfig,
    ) -> AgentConnectionResult:
        """Agent 연결 테스트 (ping).

        DB/S3 의존성 없는 순수 네트워크 호출. 모든 실패를
        AgentConnectionResult(reachable=False)로 반환한다 (에러 raise 안 함).

        Args:
            config: Agent 접속 정보.

        Returns:
            AgentConnectionResult (reachable, status_code, latency_ms, error_message, masked_api_key).
        """
        masked_key = config.mask_api_key()

        try:
            start = time.monotonic()
            async with httpx.AsyncClient(timeout=config.timeout_seconds) as client:
                response = await client.get(str(config.url))
            elapsed_ms = (time.monotonic() - start) * 1000

            if 200 <= response.status_code < 300:
                return AgentConnectionResult(
                    reachable=True,
                    status_code=response.status_code,
                    latency_ms=round(elapsed_ms, 2),
                    masked_api_key=masked_key,
                )
            else:
                return AgentConnectionResult(
                    reachable=False,
                    status_code=response.status_code,
                    error_message=f"Agent가 {response.status_code} 상태 코드로 응답했습니다",
                    masked_api_key=masked_key,
                )

        except httpx.TimeoutException:
            return AgentConnectionResult(
                reachable=False,
                error_message="연결 시간 초과",
                masked_api_key=masked_key,
            )
        except httpx.ConnectError as e:
            return AgentConnectionResult(
                reachable=False,
                error_message=f"연결 실패: {e}",
                masked_api_key=masked_key,
            )
        except httpx.RequestError as e:
            return AgentConnectionResult(
                reachable=False,
                error_message=f"요청 에러: {e}",
                masked_api_key=masked_key,
            )
        except Exception as e:
            return AgentConnectionResult(
                reachable=False,
                error_message=f"알 수 없는 에러: {e}",
                masked_api_key=masked_key,
            )
