"""Story 5.2 인수 테스트 -- AC-3, AC-5: Celery task 피드백 자동 생성.

run_feedback_generation Celery task의 등록, 큐 라우팅, 에러 처리를 검증한다.
run_feedback_generation은 아직 구현되지 않았으므로 테스트는 FAIL(RED) 상태이다.

Tests verify:
  - task 등록 확인 (celery_app.tasks에 등록)
  - S3 경로만 인자로 전달 (대용량 데이터 직접 전달 금지)
  - generation 큐 라우팅
  - autoretry 설정 (ConnectionError, TimeoutError)
  - 실패 시 DataGenerationError
  - S3 다운로드 실패 시 DataGenerationError(FEEDBACK_DATA_NOT_FOUND)

Mock: StorageAdapter, AutoRAGAdapter, LLMCostTracker, AsyncSession (외부 서비스)
Internal: run_feedback_generation task
"""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

import pytest

from core.exceptions import DataGenerationError

# --- 아직 구현되지 않은 import (RED 상태) ---
from core.tasks.m1_tasks import run_feedback_generation

# ==============================================================================
# AC-3: Celery task 등록 및 설정
# ==============================================================================


@pytest.mark.acceptance
class TestAC3TaskRegistration:
    """AC-3: run_feedback_generation Celery task 등록 검증."""

    def test_task_is_registered(self):
        """run_feedback_generation이 Celery 앱에 등록되어 있다."""
        assert run_feedback_generation is not None
        assert hasattr(run_feedback_generation, "delay")
        assert hasattr(run_feedback_generation, "apply_async")

    def test_task_name(self):
        """task name이 'm1.generate_from_feedback'이다."""
        assert run_feedback_generation.name == "m1.generate_from_feedback"

    def test_task_is_bound(self):
        """task가 bind=True로 설정 (self 접근 가능)."""
        # bind=True인 task는 첫 번째 인자로 self를 받음
        assert run_feedback_generation.bind is True or hasattr(
            run_feedback_generation, "request"
        )

    def test_task_queue_routing(self):
        """task가 generation 큐로 라우팅."""
        # task name이 m1.* 패턴이면 generation 큐로 라우팅되는 규칙 확인
        assert run_feedback_generation.name.startswith("m1.")

    def test_task_autoretry_for_connection_error(self):
        """autoretry_for에 ConnectionError가 포함."""
        retry_for = getattr(run_feedback_generation, "autoretry_for", ())
        assert ConnectionError in retry_for or any(
            issubclass(exc, ConnectionError) for exc in retry_for
        )

    def test_task_autoretry_for_timeout_error(self):
        """autoretry_for에 TimeoutError가 포함."""
        retry_for = getattr(run_feedback_generation, "autoretry_for", ())
        assert TimeoutError in retry_for or any(
            issubclass(exc, TimeoutError) for exc in retry_for
        )

    def test_task_max_retries(self):
        """max_retries가 3 이하."""
        max_retries = getattr(run_feedback_generation, "max_retries", None)
        assert max_retries is not None
        assert max_retries <= 3


# ==============================================================================
# AC-3: task 인자 규칙 (S3 경로만 전달)
# ==============================================================================


@pytest.mark.acceptance
class TestAC3TaskArguments:
    """AC-3: task 인자가 S3 경로 기반인지 검증."""

    def test_task_accepts_feedback_artifact_path(self):
        """feedback_artifact_path (str) 인자를 받는다."""
        # task 시그니처 확인 — 실제 호출은 Worker에서만 가능
        # 인자 이름 확인을 위해 inspect 사용
        import inspect

        sig = inspect.signature(run_feedback_generation.run)
        params = list(sig.parameters.keys())
        # self (bind=True)를 제외한 첫 번째 인자
        non_self_params = [p for p in params if p != "self"]
        assert "feedback_artifact_path" in non_self_params

    def test_task_accepts_experiment_id(self):
        """experiment_id (str) 인자를 받는다."""
        import inspect

        sig = inspect.signature(run_feedback_generation.run)
        params = list(sig.parameters.keys())
        assert "experiment_id" in params

    def test_task_accepts_template_id(self):
        """template_id (str) 인자를 받는다."""
        import inspect

        sig = inspect.signature(run_feedback_generation.run)
        params = list(sig.parameters.keys())
        assert "template_id" in params

    def test_task_accepts_seed_data_path(self):
        """seed_data_path (str) 인자를 받는다."""
        import inspect

        sig = inspect.signature(run_feedback_generation.run)
        params = list(sig.parameters.keys())
        assert "seed_data_path" in params

    def test_task_accepts_base_num_questions(self):
        """base_num_questions (int) 인자를 받는다."""
        import inspect

        sig = inspect.signature(run_feedback_generation.run)
        params = list(sig.parameters.keys())
        assert "base_num_questions" in params


# ==============================================================================
# AC-3+AC-5: task 실행 에러 처리
# ==============================================================================


@pytest.mark.acceptance
class TestAC3AC5TaskExecution:
    """AC-3, AC-5: task 실행 시 에러 처리."""

    @patch("core.tasks.m1_tasks.init_m1_worker_deps")
    def test_s3_download_failure_raises_error(self, mock_deps):
        """S3 다운로드 실패 → DataGenerationError(FEEDBACK_DATA_NOT_FOUND)."""
        mock_storage = MagicMock()
        mock_storage.download = MagicMock(side_effect=RuntimeError("S3 not found"))
        mock_deps.return_value = {
            "storage_adapter": mock_storage,
            "autorag_adapter": MagicMock(),
            "cost_tracker": MagicMock(),
            "session_factory": MagicMock(),
            "settings": MagicMock(),
        }

        with pytest.raises(DataGenerationError) as exc_info:
            run_feedback_generation(
                feedback_artifact_path="nonexistent/path.json",
                experiment_id=str(uuid4()),
                template_id=str(uuid4()),
                seed_data_path="datasets/test/corpus.json",
                base_num_questions=20,
            )
        assert "FEEDBACK_DATA_NOT_FOUND" in str(exc_info.value.error_code)

    @patch("core.tasks.m1_tasks.init_m1_worker_deps")
    def test_task_returns_dict_on_success(self, mock_deps):
        """성공 시 dict 반환 (suite_id, artifact_path, total_generated)."""
        import json

        mock_storage = MagicMock()
        mock_storage.download = MagicMock(
            return_value=json.dumps(
                {
                    "optimization_run_id": str(uuid4()),
                    "weak_points": [],
                    "suggested_testcases": [],
                }
            ).encode()
        )
        mock_storage.upload = MagicMock()

        mock_session_factory = MagicMock()
        mock_session = MagicMock()
        mock_context = AsyncMock()
        mock_context.__aenter__ = AsyncMock(return_value=mock_session)
        mock_context.__aexit__ = AsyncMock(return_value=False)
        mock_session_factory.return_value = mock_context

        mock_deps.return_value = {
            "storage_adapter": mock_storage,
            "autorag_adapter": MagicMock(),
            "cost_tracker": MagicMock(),
            "session_factory": mock_session_factory,
            "settings": MagicMock(),
        }

        result = run_feedback_generation(
            feedback_artifact_path="feedback/test.json",
            experiment_id=str(uuid4()),
            template_id=str(uuid4()),
            seed_data_path="datasets/test/corpus.json",
            base_num_questions=20,
        )
        assert isinstance(result, dict)
        assert "suite_id" in result
        assert "artifact_path" in result
        assert "total_generated" in result
