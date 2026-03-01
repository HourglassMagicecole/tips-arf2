"""M2Service evaluation_run CRUD 단위 테스트.

create, update, get, list_evaluation_runs, list_test_suites 메서드를 검증한다.
Mock 범위: AsyncSession (DB), StorageAdapter (S3) — 허용.
Mock은 autospec=True 사용 (AI-P2 액션 아이템).
"""

from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

import pytest

from core.adapters.storage_adapter import StorageAdapter
from core.exceptions import EvaluationError
from core.models.evaluation_run import EvaluationRunRecord
from modules.m2.service import M2Service

# ==============================================================================
# Fixtures
# ==============================================================================


@pytest.fixture
def mock_session():
    """AsyncSession mock."""
    s = AsyncMock()
    s.add = MagicMock()
    s.commit = AsyncMock()
    s.refresh = AsyncMock()
    s.rollback = AsyncMock()
    s.get = AsyncMock(return_value=MagicMock())
    return s


@pytest.fixture
def mock_storage():
    """StorageAdapter mock (spec=True)."""
    a = MagicMock(spec=StorageAdapter)
    a.default_bucket = "tips-arf2"
    return a


@pytest.fixture
def service(mock_session, mock_storage):
    """M2Service 인스턴스."""
    return M2Service(session=mock_session, storage_adapter=mock_storage)


@pytest.fixture
def mock_run_record():
    """EvaluationRunRecord mock."""
    record = MagicMock(spec=EvaluationRunRecord)
    record.id = uuid4()
    record.experiment_id = uuid4()
    record.suite_id = uuid4()
    record.agent_endpoint = "https://agent.example.com/api"
    record.status = "pending"
    record.aggregate_metrics = None
    record.total_cases = 0
    record.passed_cases = 0
    record.security_findings_count = 0
    record.artifact_path = None
    record.started_at = None
    record.completed_at = None
    record.created_at = MagicMock()
    return record


# ==============================================================================
# create_evaluation_run
# ==============================================================================


class TestCreateEvaluationRun:
    """create_evaluation_run 단위 테스트."""

    @pytest.mark.asyncio
    async def test_create_success(self, service, mock_session) -> None:
        """정상 생성: Experiment + Suite 존재 -> 기록 생성."""
        exp_id = uuid4()
        suite_id = uuid4()

        # get()이 experiment, suite를 순서대로 반환
        mock_session.get = AsyncMock(side_effect=[MagicMock(), MagicMock()])

        await service.create_evaluation_run(
            experiment_id=exp_id,
            suite_id=suite_id,
            agent_endpoint="https://agent.example.com",
        )

        mock_session.add.assert_called_once()
        mock_session.commit.assert_awaited_once()
        mock_session.refresh.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_create_experiment_not_found(self, service, mock_session) -> None:
        """Experiment 미존재 -> EXPERIMENT_NOT_FOUND."""
        mock_session.get = AsyncMock(return_value=None)

        with pytest.raises(EvaluationError) as exc_info:
            await service.create_evaluation_run(
                experiment_id=uuid4(),
                suite_id=uuid4(),
                agent_endpoint="https://agent.example.com",
            )
        assert exc_info.value.error_code == "EXPERIMENT_NOT_FOUND"

    @pytest.mark.asyncio
    async def test_create_suite_not_found(self, service, mock_session) -> None:
        """Suite 미존재 -> SUITE_NOT_FOUND."""
        # experiment 존재, suite 미존재
        mock_session.get = AsyncMock(side_effect=[MagicMock(), None])

        with pytest.raises(EvaluationError) as exc_info:
            await service.create_evaluation_run(
                experiment_id=uuid4(),
                suite_id=uuid4(),
                agent_endpoint="https://agent.example.com",
            )
        assert exc_info.value.error_code == "SUITE_NOT_FOUND"

    @pytest.mark.asyncio
    async def test_create_db_failure(self, service, mock_session) -> None:
        """DB commit 실패 -> CREATE_EVALUATION_RUN_FAILED."""
        mock_session.get = AsyncMock(side_effect=[MagicMock(), MagicMock()])
        mock_session.commit = AsyncMock(side_effect=Exception("DB error"))

        with pytest.raises(EvaluationError) as exc_info:
            await service.create_evaluation_run(
                experiment_id=uuid4(),
                suite_id=uuid4(),
                agent_endpoint="https://agent.example.com",
            )
        assert exc_info.value.error_code == "CREATE_EVALUATION_RUN_FAILED"
        mock_session.rollback.assert_awaited_once()


# ==============================================================================
# update_evaluation_run
# ==============================================================================


class TestUpdateEvaluationRun:
    """update_evaluation_run 단위 테스트."""

    @pytest.mark.asyncio
    async def test_update_success(self, service, mock_session, mock_run_record) -> None:
        """정상 갱신: 상태/메트릭/케이스 수 업데이트."""
        mock_session.get = AsyncMock(return_value=mock_run_record)

        await service.update_evaluation_run(
            run_id=mock_run_record.id,
            status="completed",
            aggregate_metrics={"context_precision": 0.85},
            total_cases=10,
            passed_cases=8,
            security_findings_count=2,
            artifact_path="results/test.json",
        )

        mock_session.commit.assert_awaited_once()
        mock_session.refresh.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_update_not_found(self, service, mock_session) -> None:
        """존재하지 않는 run_id -> EVALUATION_RUN_NOT_FOUND."""
        mock_session.get = AsyncMock(return_value=None)

        with pytest.raises(EvaluationError) as exc_info:
            await service.update_evaluation_run(
                run_id=uuid4(),
                status="completed",
            )
        assert exc_info.value.error_code == "EVALUATION_RUN_NOT_FOUND"

    @pytest.mark.asyncio
    async def test_update_status_only_preserves_counts(self, service, mock_session, mock_run_record) -> None:
        """status만 변경 시 total_cases/passed_cases/security_findings_count 기존 값 유지."""
        mock_run_record.total_cases = 50
        mock_run_record.passed_cases = 45
        mock_run_record.security_findings_count = 3
        mock_session.get = AsyncMock(return_value=mock_run_record)

        await service.update_evaluation_run(
            run_id=mock_run_record.id,
            status="running",
        )

        # 기존 값이 0으로 덮어씌워지지 않고 유지되어야 함
        assert mock_run_record.total_cases == 50
        assert mock_run_record.passed_cases == 45
        assert mock_run_record.security_findings_count == 3

    @pytest.mark.asyncio
    async def test_update_partial_counts(self, service, mock_session, mock_run_record) -> None:
        """일부 카운트만 전달하면 전달한 필드만 갱신, 나머지 유지."""
        mock_run_record.total_cases = 50
        mock_run_record.passed_cases = 45
        mock_run_record.security_findings_count = 3
        mock_session.get = AsyncMock(return_value=mock_run_record)

        await service.update_evaluation_run(
            run_id=mock_run_record.id,
            status="completed",
            total_cases=100,
            # passed_cases, security_findings_count는 전달하지 않음
        )

        assert mock_run_record.total_cases == 100  # 갱신됨
        assert mock_run_record.passed_cases == 45  # 기존 값 유지
        assert mock_run_record.security_findings_count == 3  # 기존 값 유지

    @pytest.mark.asyncio
    async def test_update_running_sets_started_at(self, service, mock_session, mock_run_record) -> None:
        """status='running' -> started_at 자동 설정."""
        mock_run_record.started_at = None
        mock_session.get = AsyncMock(return_value=mock_run_record)

        await service.update_evaluation_run(
            run_id=mock_run_record.id,
            status="running",
        )

        assert mock_run_record.started_at is not None

    @pytest.mark.asyncio
    async def test_update_completed_sets_completed_at(self, service, mock_session, mock_run_record) -> None:
        """status='completed' -> completed_at 자동 설정."""
        mock_session.get = AsyncMock(return_value=mock_run_record)

        await service.update_evaluation_run(
            run_id=mock_run_record.id,
            status="completed",
        )

        assert mock_run_record.completed_at is not None

    @pytest.mark.asyncio
    async def test_update_failed_sets_completed_at(self, service, mock_session, mock_run_record) -> None:
        """status='failed' -> completed_at 자동 설정."""
        mock_session.get = AsyncMock(return_value=mock_run_record)

        await service.update_evaluation_run(
            run_id=mock_run_record.id,
            status="failed",
        )

        assert mock_run_record.completed_at is not None

    @pytest.mark.asyncio
    async def test_update_db_failure(self, service, mock_session, mock_run_record) -> None:
        """DB commit 실패 -> UPDATE_EVALUATION_RUN_FAILED."""
        mock_session.get = AsyncMock(return_value=mock_run_record)
        mock_session.commit = AsyncMock(side_effect=Exception("DB error"))

        with pytest.raises(EvaluationError) as exc_info:
            await service.update_evaluation_run(
                run_id=mock_run_record.id,
                status="completed",
            )
        assert exc_info.value.error_code == "UPDATE_EVALUATION_RUN_FAILED"
        mock_session.rollback.assert_awaited_once()


# ==============================================================================
# get_evaluation_run
# ==============================================================================


class TestGetEvaluationRun:
    """get_evaluation_run 단위 테스트."""

    @pytest.mark.asyncio
    async def test_get_success(self, service, mock_session, mock_run_record) -> None:
        """정상 조회."""
        mock_session.get = AsyncMock(return_value=mock_run_record)
        result = await service.get_evaluation_run(mock_run_record.id)
        assert result is mock_run_record

    @pytest.mark.asyncio
    async def test_get_not_found(self, service, mock_session) -> None:
        """존재하지 않는 run_id -> EVALUATION_RUN_NOT_FOUND."""
        mock_session.get = AsyncMock(return_value=None)

        with pytest.raises(EvaluationError) as exc_info:
            await service.get_evaluation_run(uuid4())
        assert exc_info.value.error_code == "EVALUATION_RUN_NOT_FOUND"


# ==============================================================================
# list_evaluation_runs
# ==============================================================================


class TestListEvaluationRuns:
    """list_evaluation_runs 단위 테스트."""

    @pytest.mark.asyncio
    async def test_list_all(self, service, mock_session) -> None:
        """전체 목록 조회."""
        mock_records = [MagicMock(), MagicMock()]
        mock_result = MagicMock()
        mock_result.scalars.return_value.all.return_value = mock_records
        mock_session.execute = AsyncMock(return_value=mock_result)

        result = await service.list_evaluation_runs()
        assert len(result) == 2
        mock_session.execute.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_list_filtered_by_experiment(self, service, mock_session) -> None:
        """experiment_id 필터링 조회."""
        mock_records = [MagicMock()]
        mock_result = MagicMock()
        mock_result.scalars.return_value.all.return_value = mock_records
        mock_session.execute = AsyncMock(return_value=mock_result)

        exp_id = uuid4()
        result = await service.list_evaluation_runs(experiment_id=exp_id)
        assert len(result) == 1
        mock_session.execute.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_list_empty(self, service, mock_session) -> None:
        """빈 목록 조회."""
        mock_result = MagicMock()
        mock_result.scalars.return_value.all.return_value = []
        mock_session.execute = AsyncMock(return_value=mock_result)

        result = await service.list_evaluation_runs()
        assert len(result) == 0


# ==============================================================================
# list_test_suites
# ==============================================================================


class TestListTestSuites:
    """list_test_suites 단위 테스트."""

    @pytest.mark.asyncio
    async def test_list_suites(self, service, mock_session) -> None:
        """TestSuite 목록 조회."""
        mock_records = [MagicMock(), MagicMock(), MagicMock()]
        mock_result = MagicMock()
        mock_result.scalars.return_value.all.return_value = mock_records
        mock_session.execute = AsyncMock(return_value=mock_result)

        result = await service.list_test_suites()
        assert len(result) == 3
        mock_session.execute.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_list_suites_empty(self, service, mock_session) -> None:
        """빈 목록."""
        mock_result = MagicMock()
        mock_result.scalars.return_value.all.return_value = []
        mock_session.execute = AsyncMock(return_value=mock_result)

        result = await service.list_test_suites()
        assert len(result) == 0


# ==============================================================================
# DI 배선 검증 (신규 메서드)
# ==============================================================================


class TestM2ServiceNewMethodsDI:
    """Story 3.5에서 추가된 메서드 존재 검증."""

    def test_has_create_evaluation_run(self) -> None:
        """create_evaluation_run 메서드 존재."""
        assert hasattr(M2Service, "create_evaluation_run")

    def test_has_update_evaluation_run(self) -> None:
        """update_evaluation_run 메서드 존재."""
        assert hasattr(M2Service, "update_evaluation_run")

    def test_has_get_evaluation_run(self) -> None:
        """get_evaluation_run 메서드 존재."""
        assert hasattr(M2Service, "get_evaluation_run")

    def test_has_list_evaluation_runs(self) -> None:
        """list_evaluation_runs 메서드 존재."""
        assert hasattr(M2Service, "list_evaluation_runs")

    def test_has_list_test_suites(self) -> None:
        """list_test_suites 메서드 존재."""
        assert hasattr(M2Service, "list_test_suites")
