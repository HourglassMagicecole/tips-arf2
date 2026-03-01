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
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from core.adapters.storage_adapter import StorageAdapter
from core.exceptions import EvaluationError, StorageError
from core.models.evaluation_run import EvaluationRunRecord
from core.models.experiment import Experiment
from core.models.test_suite import TestSuiteRecord
from core.schemas.test_case import TestSuite
from modules.m2.schemas import (
    AgentConnectionResult,
    AgentEndpointConfig,
    TestSuiteSummary,
    TestSuiteUploadRequest,
    TestSuiteUploadResponse,
    TransferResultsRequest,
    TransferResultsResponse,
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
        updated_suite = request.test_suite.model_copy(update={"id": suite_id, "name": request.suite_name})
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

    async def create_evaluation_run(
        self,
        experiment_id: UUID,
        suite_id: UUID,
        agent_endpoint: str,
    ) -> EvaluationRunRecord:
        """평가 실행 기록을 생성한다.

        Args:
            experiment_id: 연결할 Experiment UUID.
            suite_id: 평가 대상 TestSuite UUID.
            agent_endpoint: 평가 대상 Agent URL.

        Returns:
            생성된 EvaluationRunRecord.

        Raises:
            EvaluationError: EXPERIMENT_NOT_FOUND, SUITE_NOT_FOUND, CREATE_EVALUATION_RUN_FAILED.
        """
        # Experiment 존재 확인
        experiment = await self._session.get(Experiment, experiment_id)
        if experiment is None:
            raise EvaluationError(
                message=f"Experiment를 찾을 수 없습니다: {experiment_id}",
                error_code="EXPERIMENT_NOT_FOUND",
                details={"experiment_id": str(experiment_id)},
            )

        # TestSuite 존재 확인
        suite = await self._session.get(TestSuiteRecord, suite_id)
        if suite is None:
            raise EvaluationError(
                message=f"TestSuite를 찾을 수 없습니다: {suite_id}",
                error_code="SUITE_NOT_FOUND",
                details={"suite_id": str(suite_id)},
            )

        try:
            record = EvaluationRunRecord(
                experiment_id=experiment_id,
                suite_id=suite_id,
                agent_endpoint=agent_endpoint,
            )
            self._session.add(record)
            await self._session.commit()
            await self._session.refresh(record)
        except Exception as e:
            await self._session.rollback()
            raise EvaluationError(
                message=f"평가 실행 기록 생성 실패: {e}",
                error_code="CREATE_EVALUATION_RUN_FAILED",
                details={"original_error": str(e)},
            ) from e

        self._logger.info(
            "evaluation_run_created",
            run_id=str(record.id),
            experiment_id=str(experiment_id),
            suite_id=str(suite_id),
        )
        return record

    async def update_evaluation_run(
        self,
        run_id: UUID,
        status: str,
        aggregate_metrics: dict | None = None,
        total_cases: int | None = None,
        passed_cases: int | None = None,
        security_findings_count: int | None = None,
        artifact_path: str | None = None,
    ) -> EvaluationRunRecord:
        """평가 실행 기록을 갱신한다.

        Args:
            run_id: 갱신할 실행 기록 UUID.
            status: 새 상태 값.
            aggregate_metrics: 집계 메트릭 (JSONB).
            total_cases: 전체 TestCase 수 (None이면 기존 값 유지).
            passed_cases: 통과 TestCase 수 (None이면 기존 값 유지).
            security_findings_count: 보안 이슈 건수 (None이면 기존 값 유지).
            artifact_path: S3 결과 경로.

        Returns:
            갱신된 EvaluationRunRecord.

        Raises:
            EvaluationError: EVALUATION_RUN_NOT_FOUND, UPDATE_EVALUATION_RUN_FAILED.
        """
        record = await self._session.get(EvaluationRunRecord, run_id)
        if record is None:
            raise EvaluationError(
                message=f"평가 실행 기록을 찾을 수 없습니다: {run_id}",
                error_code="EVALUATION_RUN_NOT_FOUND",
                details={"run_id": str(run_id)},
            )

        try:
            record.status = status
            if aggregate_metrics is not None:
                record.aggregate_metrics = aggregate_metrics
            if total_cases is not None:
                record.total_cases = total_cases
            if passed_cases is not None:
                record.passed_cases = passed_cases
            if security_findings_count is not None:
                record.security_findings_count = security_findings_count
            if artifact_path is not None:
                record.artifact_path = artifact_path

            from datetime import datetime as dt
            from datetime import timezone as tz

            if status == "running" and record.started_at is None:
                record.started_at = dt.now(tz.utc)
            if status in ("completed", "failed"):
                record.completed_at = dt.now(tz.utc)

            await self._session.commit()
            await self._session.refresh(record)
        except EvaluationError:
            raise
        except Exception as e:
            await self._session.rollback()
            raise EvaluationError(
                message=f"평가 실행 기록 갱신 실패: {e}",
                error_code="UPDATE_EVALUATION_RUN_FAILED",
                details={"run_id": str(run_id), "original_error": str(e)},
            ) from e

        self._logger.info(
            "evaluation_run_updated",
            run_id=str(run_id),
            status=status,
        )
        return record

    async def get_evaluation_run(self, run_id: UUID) -> EvaluationRunRecord:
        """평가 실행 기록을 조회한다.

        Args:
            run_id: 조회할 실행 기록 UUID.

        Returns:
            EvaluationRunRecord.

        Raises:
            EvaluationError: EVALUATION_RUN_NOT_FOUND.
        """
        record = await self._session.get(EvaluationRunRecord, run_id)
        if record is None:
            raise EvaluationError(
                message=f"평가 실행 기록을 찾을 수 없습니다: {run_id}",
                error_code="EVALUATION_RUN_NOT_FOUND",
                details={"run_id": str(run_id)},
            )
        return record

    async def list_evaluation_runs(
        self,
        experiment_id: UUID | None = None,
    ) -> list[EvaluationRunRecord]:
        """평가 실행 목록을 조회한다.

        Args:
            experiment_id: 필터링할 Experiment UUID (선택).

        Returns:
            EvaluationRunRecord 리스트.
        """
        stmt = select(EvaluationRunRecord).order_by(
            EvaluationRunRecord.created_at.desc(),
        )
        if experiment_id is not None:
            stmt = stmt.where(EvaluationRunRecord.experiment_id == experiment_id)

        result = await self._session.execute(stmt)
        return list(result.scalars().all())

    async def list_test_suites(self) -> list[TestSuiteRecord]:
        """TestSuite 목록을 조회한다 (UI 드롭다운용).

        Returns:
            TestSuiteRecord 리스트 (created_at 내림차순).
        """
        stmt = select(TestSuiteRecord).order_by(
            TestSuiteRecord.created_at.desc(),
        )
        result = await self._session.execute(stmt)
        return list(result.scalars().all())

    async def transfer_to_m3(
        self,
        request: TransferResultsRequest,
    ) -> TransferResultsResponse:
        """M2→M3 평가 결과를 S3에 저장하고 DB 메타데이터를 갱신한다.

        EvaluationResult 배열과 aggregate_metrics를 JSON 직렬화하여
        S3에 업로드하고, EvaluationRunRecord의 artifact_path를 갱신한다.

        Args:
            request: 전달 요청 (evaluation_run_id, results, aggregate_metrics).

        Returns:
            TransferResultsResponse (evaluation_run_id, artifact_path, total_results,
            total_passed, total_failed).

        Raises:
            EvaluationError: EVALUATION_RUN_NOT_FOUND, EVALUATION_NOT_COMPLETED,
                             TRANSFER_FAILED.
        """
        # 1. EvaluationRunRecord 존재 확인
        record = await self._session.get(
            EvaluationRunRecord,
            request.evaluation_run_id,
        )
        if record is None:
            raise EvaluationError(
                message=f"평가 실행 기록을 찾을 수 없습니다: {request.evaluation_run_id}",
                error_code="EVALUATION_RUN_NOT_FOUND",
                details={"evaluation_run_id": str(request.evaluation_run_id)},
            )

        # 2. status == "completed" 확인
        if record.status != "completed":
            raise EvaluationError(
                message=f"평가가 완료되지 않았습니다 (현재 상태: {record.status})",
                error_code="EVALUATION_NOT_COMPLETED",
                details={
                    "evaluation_run_id": str(request.evaluation_run_id),
                    "current_status": record.status,
                },
            )

        # 3. JSON 직렬화
        artifact_path = f"evaluations/{request.evaluation_run_id}/results.json"
        json_data = json.dumps(
            {
                "results": [r.model_dump(mode="json") for r in request.results],
                "aggregate_metrics": request.aggregate_metrics.model_dump(mode="json"),
            },
            ensure_ascii=False,
        ).encode("utf-8")

        # 4. S3 업로드
        try:
            self._storage_adapter.upload(
                self._storage_adapter.default_bucket,
                artifact_path,
                json_data,
            )
        except StorageError as e:
            raise EvaluationError(
                message=f"평가 결과 전달 실패: {e}",
                error_code="TRANSFER_FAILED",
                details={
                    "evaluation_run_id": str(request.evaluation_run_id),
                    "original_error": str(e),
                },
            ) from e

        # 5. DB artifact_path 갱신 (best-effort cleanup on failure)
        try:
            record.artifact_path = artifact_path
            await self._session.commit()
        except Exception as e:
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
                self._logger.warning(
                    "s3_compensating_delete_failed",
                    artifact_path=artifact_path,
                    cleanup_error=str(cleanup_err),
                )
            raise EvaluationError(
                message=f"평가 결과 저장 실패: {e}",
                error_code="TRANSFER_FAILED",
                details={
                    "evaluation_run_id": str(request.evaluation_run_id),
                    "original_error": str(e),
                },
            ) from e

        # 6. pass_status 집계
        total_passed = sum(1 for r in request.results if r.pass_status)
        total_failed = len(request.results) - total_passed

        self._logger.info(
            "evaluation_results_transferred",
            evaluation_run_id=str(request.evaluation_run_id),
            artifact_path=artifact_path,
            total_results=len(request.results),
            total_passed=total_passed,
            total_failed=total_failed,
        )

        return TransferResultsResponse(
            evaluation_run_id=request.evaluation_run_id,
            artifact_path=artifact_path,
            total_results=len(request.results),
            total_passed=total_passed,
            total_failed=total_failed,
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
            headers: dict[str, str] = {}
            if config.api_key:
                headers["Authorization"] = f"Bearer {config.api_key}"

            start = time.monotonic()
            async with httpx.AsyncClient(timeout=config.timeout_seconds) as client:
                response = await client.get(str(config.url), headers=headers)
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
