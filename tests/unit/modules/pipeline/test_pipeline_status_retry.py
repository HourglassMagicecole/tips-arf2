"""Task 5 단위 테스트 — _record_to_status_response retry 필드 확장.

is_retryable, failed_stage, retry_from_run_id, retry_from_stage 필드가
_record_to_status_response에서 올바르게 추론/반영되는지 확인한다.
"""

from unittest.mock import MagicMock, create_autospec
from uuid import uuid4

import pytest


class TestRecordToStatusResponseRetryFields:
    """_record_to_status_response() retry 필드 확장 테스트."""

    @pytest.fixture
    def service(self):
        from sqlalchemy.ext.asyncio import AsyncSession

        from modules.pipeline.service import PipelineService

        session = create_autospec(AsyncSession, instance=True)
        return PipelineService(session=session)

    def _make_record(self, **overrides):
        """PipelineRunRecord mock 생성 헬퍼."""
        from core.models.pipeline_run import PipelineRunRecord

        defaults = {
            "id": uuid4(),
            "experiment_id": uuid4(),
            "status": "running",
            "current_stage": "m1",
            "m1_progress": 50,
            "m2_progress": 0,
            "m3_progress": 0,
            "started_at": None,
            "completed_at": None,
            "error_message": None,
            "retry_from_run_id": None,
            "retry_from_stage": None,
        }
        defaults.update(overrides)
        record = MagicMock(spec=PipelineRunRecord)
        for k, v in defaults.items():
            setattr(record, k, v)
        return record

    def test_failed_m2_is_retryable_true(self, service):
        """status=failed, current_stage=m2 -> is_retryable=True."""
        record = self._make_record(status="failed", current_stage="m2", m1_progress=100)
        resp = service._record_to_status_response(record)
        assert resp.is_retryable is True

    def test_failed_m1_is_retryable_true(self, service):
        """status=failed, current_stage=m1 -> is_retryable=True."""
        record = self._make_record(status="failed", current_stage="m1")
        resp = service._record_to_status_response(record)
        assert resp.is_retryable is True

    def test_failed_m3_is_retryable_true(self, service):
        """status=failed, current_stage=m3 -> is_retryable=True."""
        record = self._make_record(status="failed", current_stage="m3", m1_progress=100, m2_progress=100)
        resp = service._record_to_status_response(record)
        assert resp.is_retryable is True

    def test_failed_completed_stage_is_retryable_false(self, service):
        """status=failed, current_stage=completed -> is_retryable=False."""
        record = self._make_record(status="failed", current_stage="completed")
        resp = service._record_to_status_response(record)
        assert resp.is_retryable is False

    def test_failed_none_stage_is_retryable_false(self, service):
        """status=failed, current_stage=None -> is_retryable=False."""
        record = self._make_record(status="failed", current_stage=None)
        resp = service._record_to_status_response(record)
        assert resp.is_retryable is False

    def test_completed_is_retryable_false(self, service):
        """status=completed -> is_retryable=False."""
        record = self._make_record(status="completed", current_stage="completed")
        resp = service._record_to_status_response(record)
        assert resp.is_retryable is False

    def test_running_is_retryable_false(self, service):
        """status=running -> is_retryable=False."""
        record = self._make_record(status="running", current_stage="m2")
        resp = service._record_to_status_response(record)
        assert resp.is_retryable is False

    def test_failed_stage_m2(self, service):
        """status=failed, current_stage=m2 -> failed_stage=m2."""
        record = self._make_record(status="failed", current_stage="m2")
        resp = service._record_to_status_response(record)
        assert resp.failed_stage == "m2"

    def test_running_failed_stage_none(self, service):
        """status=running -> failed_stage=None."""
        record = self._make_record(status="running", current_stage="m2")
        resp = service._record_to_status_response(record)
        assert resp.failed_stage is None

    def test_retry_metadata_populated(self, service):
        """retry_from_run_id/retry_from_stage가 있는 record -> 응답에 포함."""
        original_id = uuid4()
        record = self._make_record(
            status="running",
            current_stage="m2",
            retry_from_run_id=original_id,
            retry_from_stage="m2",
        )
        resp = service._record_to_status_response(record)
        assert resp.retry_from_run_id == original_id
        assert resp.retry_from_stage == "m2"

    def test_retry_metadata_absent(self, service):
        """retry 메타데이터 없는 record -> 모두 None."""
        record = self._make_record(
            retry_from_run_id=None,
            retry_from_stage=None,
        )
        resp = service._record_to_status_response(record)
        assert resp.retry_from_run_id is None
        assert resp.retry_from_stage is None
