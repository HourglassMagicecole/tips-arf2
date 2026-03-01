"""Story 2.5 인수 테스트 — AC-1+AC-3: process_batch 오케스트레이션, S3 저장, 성능 계측.

AC-1: M1Service.process_batch() 정상 흐름, 부분 성공, progress_callback
AC-3: S3 저장 (test-suites/), DB 기록, 성능 계측 (generation_time vs llm_time)

Mock: AutoRAGAdapter, StorageAdapter, LLMCostTracker, DB Session (외부만).
Internal: TestCase, BatchItemRequest, M1Service 등 실제 객체 사용.
"""

from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

import pytest

from core.exceptions import DataGenerationError
from core.schemas.test_case import (
    TestCase,
    TestCaseExpectedOutput,
    TestCaseInput,
    TestType,
)

# ==============================================================================
# Fixtures + Helpers
# ==============================================================================


@pytest.fixture
def mock_db_session():
    """AsyncSession mock."""
    s = AsyncMock()
    s.add = MagicMock()
    s.commit = AsyncMock()
    s.refresh = AsyncMock()
    return s


@pytest.fixture
def mock_autorag_adapter():
    """AutoRAGAdapter mock."""
    from core.adapters.autorag_adapter import AutoRAGAdapter

    a = MagicMock(spec=AutoRAGAdapter)
    a.create_qa_data.return_value = "datasets/test/qa.parquet"
    a.parquet_to_testcases.return_value = [
        TestCase(
            input=TestCaseInput(query="질문 1", context=["문서 1"]),
            expected_output=TestCaseExpectedOutput(response="응답 1", retrieval_gt=["d1"]),
            test_type=TestType.TESTING,
        ),
        TestCase(
            input=TestCaseInput(query="질문 2", context=["문서 2"]),
            expected_output=TestCaseExpectedOutput(response="응답 2", retrieval_gt=["d2"]),
            test_type=TestType.TESTING,
        ),
    ]
    return a


@pytest.fixture
def mock_cost_tracker():
    """LLMCostTracker mock."""
    from core.middleware.cost_tracker import LLMCostTracker

    t = AsyncMock(spec=LLMCostTracker)
    t.track_call.return_value = MagicMock(estimated_cost_usd=0.05)
    return t


@pytest.fixture
def mock_storage_adapter():
    """StorageAdapter mock."""
    from core.adapters.storage_adapter import StorageAdapter

    a = MagicMock(spec=StorageAdapter)
    a.download.return_value = b"seed data"
    a.upload.return_value = None
    a.default_bucket = "tips-arf2"
    return a


def _tmpl(t_id=None):
    """Template 생성 헬퍼."""
    from core.models.template import Template

    t_id = t_id or uuid4()
    now = datetime.now(timezone.utc)
    t = Template(
        id=t_id,
        name="t",
        agent_type="역량진단",
        category="testing",
        prompt_template="p",
        parameters={"language": "ko"},
        is_default=True,
    )
    t.created_at = now
    t.updated_at = now
    return t


def _svc(db, autorag, tracker, storage, templates=None):
    """M1Service 생성 헬퍼."""
    from modules.m1.service import M1Service

    if templates:
        db.get.side_effect = lambda m, id_: templates.get(id_)
    return M1Service(db, autorag, tracker, storage)


# ==============================================================================
# AC-1: process_batch 흐름
# ==============================================================================


@pytest.mark.acceptance
class TestAC1ProcessBatchFlow:
    """AC-1: process_batch 정상/부분성공/콜백."""

    @pytest.mark.asyncio
    async def test_normal_3_items(self, mock_db_session, mock_autorag_adapter, mock_cost_tracker, mock_storage_adapter):
        """[P0] 3개 item → create_qa_data 3회 호출."""
        from modules.m1.schemas import BatchItemRequest, BatchResultResponse

        ts = {t.id: t for t in [_tmpl() for _ in range(3)]}
        svc = _svc(mock_db_session, mock_autorag_adapter, mock_cost_tracker, mock_storage_adapter, ts)
        items = [
            BatchItemRequest(template_id=tid, test_type=TestType.TESTING, num_questions=5, seed_data_path=f"s{i}.txt")
            for i, tid in enumerate(ts)
        ]
        result = await svc.process_batch(uuid4(), "batch", items)
        assert isinstance(result, BatchResultResponse)
        assert mock_autorag_adapter.create_qa_data.call_count == 3

    @pytest.mark.asyncio
    async def test_partial_success(
        self, mock_db_session, mock_autorag_adapter, mock_cost_tracker, mock_storage_adapter
    ):
        """[P0] 2번째 실패 → 1,3번째만 포함 (4 cases)."""
        from modules.m1.schemas import BatchItemRequest, BatchResultResponse

        ts = {t.id: t for t in [_tmpl() for _ in range(3)]}
        cnt = [0]
        orig = mock_autorag_adapter.create_qa_data.return_value

        def fx(*a, **k):
            cnt[0] += 1
            if cnt[0] == 2:
                raise DataGenerationError(message="fail", error_code="FAIL")
            return orig

        mock_autorag_adapter.create_qa_data.side_effect = fx
        svc = _svc(mock_db_session, mock_autorag_adapter, mock_cost_tracker, mock_storage_adapter, ts)
        items = [
            BatchItemRequest(template_id=tid, test_type=TestType.TESTING, num_questions=5, seed_data_path=f"s{i}.txt")
            for i, tid in enumerate(ts)
        ]
        result = await svc.process_batch(uuid4(), "partial", items)
        assert isinstance(result, BatchResultResponse)
        assert result.total_cases == 4

    @pytest.mark.asyncio
    async def test_progress_callback(
        self, mock_db_session, mock_autorag_adapter, mock_cost_tracker, mock_storage_adapter
    ):
        """[P0] progress_callback이 item당 1회 호출."""
        from modules.m1.schemas import BatchItemRequest

        t = _tmpl()
        mock_db_session.get.return_value = t
        svc = _svc(mock_db_session, mock_autorag_adapter, mock_cost_tracker, mock_storage_adapter)
        items = [
            BatchItemRequest(template_id=t.id, test_type=TestType.TESTING, num_questions=5, seed_data_path=f"s{i}.txt")
            for i in range(2)
        ]
        cb = MagicMock()
        await svc.process_batch(uuid4(), "cb", items, progress_callback=cb)
        assert cb.call_count == 2


# ==============================================================================
# AC-3: S3 + DB + 성능
# ==============================================================================


@pytest.mark.acceptance
class TestAC3StorageAndPerformance:
    """AC-3: S3 저장, DB 기록, 시간 분리 측정."""

    @pytest.mark.asyncio
    async def test_s3_upload_path(self, mock_db_session, mock_autorag_adapter, mock_cost_tracker, mock_storage_adapter):
        """[P0] S3에 test-suites/*.json 경로로 업로드."""
        from modules.m1.schemas import BatchItemRequest

        t = _tmpl()
        mock_db_session.get.return_value = t
        svc = _svc(mock_db_session, mock_autorag_adapter, mock_cost_tracker, mock_storage_adapter)
        items = [
            BatchItemRequest(template_id=t.id, test_type=TestType.TESTING, num_questions=5, seed_data_path="s.txt")
        ]
        await svc.process_batch(uuid4(), "s3", items)
        mock_storage_adapter.upload.assert_called()
        args = mock_storage_adapter.upload.call_args[0]
        key = args[1] if len(args) > 1 else mock_storage_adapter.upload.call_args.kwargs.get("key", "")
        assert "test-suites/" in key and key.endswith(".json")

    @pytest.mark.asyncio
    async def test_time_separation(
        self, mock_db_session, mock_autorag_adapter, mock_cost_tracker, mock_storage_adapter
    ):
        """[P0] generation_time_seconds와 llm_time_seconds 분리."""
        from modules.m1.schemas import BatchItemRequest, BatchResultResponse

        t = _tmpl()
        mock_db_session.get.return_value = t
        svc = _svc(mock_db_session, mock_autorag_adapter, mock_cost_tracker, mock_storage_adapter)
        items = [
            BatchItemRequest(template_id=t.id, test_type=TestType.TESTING, num_questions=5, seed_data_path="s.txt")
        ]
        r = await svc.process_batch(uuid4(), "perf", items)
        assert isinstance(r, BatchResultResponse)
        assert isinstance(r.generation_time_seconds, float) and r.generation_time_seconds >= 0
        assert isinstance(r.llm_time_seconds, float) and r.llm_time_seconds >= 0

    @pytest.mark.asyncio
    async def test_artifact_path(self, mock_db_session, mock_autorag_adapter, mock_cost_tracker, mock_storage_adapter):
        """[P0] result에 test-suites/ artifact_path 포함."""
        from modules.m1.schemas import BatchItemRequest

        t = _tmpl()
        mock_db_session.get.return_value = t
        svc = _svc(mock_db_session, mock_autorag_adapter, mock_cost_tracker, mock_storage_adapter)
        items = [
            BatchItemRequest(template_id=t.id, test_type=TestType.TESTING, num_questions=5, seed_data_path="s.txt")
        ]
        r = await svc.process_batch(uuid4(), "art", items)
        assert r.artifact_path and "test-suites/" in r.artifact_path

    @pytest.mark.asyncio
    async def test_db_record(self, mock_db_session, mock_autorag_adapter, mock_cost_tracker, mock_storage_adapter):
        """[P0] session.add + commit 호출 (DB 기록)."""
        from modules.m1.schemas import BatchItemRequest

        t = _tmpl()
        mock_db_session.get.return_value = t
        svc = _svc(mock_db_session, mock_autorag_adapter, mock_cost_tracker, mock_storage_adapter)
        items = [
            BatchItemRequest(template_id=t.id, test_type=TestType.TESTING, num_questions=5, seed_data_path="s.txt")
        ]
        await svc.process_batch(uuid4(), "db", items)
        mock_db_session.add.assert_called()
        mock_db_session.commit.assert_called()
