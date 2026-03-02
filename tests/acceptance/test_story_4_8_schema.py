"""Story 4.8 인수 테스트 -- AC-3: TrialProgressEntry, OptimizationProgressResponse 스키마 검증.

AC-3: 진행 상태 응답 스키마 정의
    - TrialProgressEntry: trial_id(int), metrics(dict[str, float]), status(str)
    - OptimizationProgressResponse: task_id(str), state(str),
      current_trial(int|None), total_trials(int|None),
      trial_metrics(list[TrialProgressEntry]|None),
      optimization_run_id(str|None), step(str|None),
      result(dict|None), error(dict|None)

TDD Red Phase: 아직 구현되지 않은 스키마를 검증하므로 ImportError로 실패해야 한다.
Mock: 없음 (순수 스키마 검증).
AI-P2: Mock 미사용.
"""

import pytest

# ==============================================================================
# Fixtures
# ==============================================================================


@pytest.fixture
def valid_trial_entry_data():
    """유효한 TrialProgressEntry 데이터."""
    return {
        "trial_id": 1,
        "metrics": {"retrieval_f1": 0.85, "bleu": 0.72},
        "status": "completed",
    }


@pytest.fixture
def valid_trial_entries():
    """여러 개의 유효한 TrialProgressEntry 데이터 리스트."""
    return [
        {"trial_id": 1, "metrics": {"retrieval_f1": 0.80}, "status": "completed"},
        {"trial_id": 2, "metrics": {"retrieval_f1": 0.85}, "status": "completed"},
        {"trial_id": 3, "metrics": {"retrieval_f1": 0.0}, "status": "failed"},
    ]


@pytest.fixture
def valid_progress_response_data(valid_trial_entries):
    """유효한 OptimizationProgressResponse PROGRESS 상태 데이터."""
    return {
        "task_id": "celery-task-123",
        "state": "PROGRESS",
        "current_trial": 3,
        "total_trials": 10,
        "trial_metrics": valid_trial_entries,
        "optimization_run_id": "opt-run-456",
        "step": "optimizing",
        "result": None,
        "error": None,
    }


# ==============================================================================
# AC-3: TrialProgressEntry 스키마 검증
# ==============================================================================


@pytest.mark.acceptance
class TestAC3TrialProgressEntry:
    """AC-3: TrialProgressEntry Pydantic v2 스키마."""

    def test_valid_creation(self, valid_trial_entry_data):
        """[P0] Given 유효한 trial entry 데이터
        When TrialProgressEntry.model_validate() 호출하면
        Then 정상적으로 객체가 생성된다.
        """
        from modules.m3.schemas import TrialProgressEntry

        entry = TrialProgressEntry.model_validate(valid_trial_entry_data)
        assert entry.trial_id == 1
        assert entry.metrics == {"retrieval_f1": 0.85, "bleu": 0.72}
        assert entry.status == "completed"

    def test_trial_id_is_int(self, valid_trial_entry_data):
        """[P0] Given TrialProgressEntry 인스턴스
        Then trial_id는 int 타입이다.
        """
        from modules.m3.schemas import TrialProgressEntry

        entry = TrialProgressEntry.model_validate(valid_trial_entry_data)
        assert isinstance(entry.trial_id, int)

    def test_metrics_is_dict_str_float(self, valid_trial_entry_data):
        """[P0] Given TrialProgressEntry 인스턴스
        Then metrics는 dict[str, float] 타입이다.
        """
        from modules.m3.schemas import TrialProgressEntry

        entry = TrialProgressEntry.model_validate(valid_trial_entry_data)
        assert isinstance(entry.metrics, dict)
        for k, v in entry.metrics.items():
            assert isinstance(k, str)
            assert isinstance(v, float)

    def test_status_is_str(self, valid_trial_entry_data):
        """[P0] Given TrialProgressEntry 인스턴스
        Then status는 str 타입이다.
        """
        from modules.m3.schemas import TrialProgressEntry

        entry = TrialProgressEntry.model_validate(valid_trial_entry_data)
        assert isinstance(entry.status, str)

    def test_missing_trial_id_raises_error(self):
        """[P0] Given trial_id 필드가 누락된 데이터
        When TrialProgressEntry.model_validate() 호출하면
        Then ValidationError 발생.
        """
        from pydantic import ValidationError as PydanticValidationError

        from modules.m3.schemas import TrialProgressEntry

        data = {"metrics": {"f1": 0.8}, "status": "completed"}
        with pytest.raises(PydanticValidationError):
            TrialProgressEntry.model_validate(data)

    def test_missing_metrics_raises_error(self):
        """[P0] Given metrics 필드가 누락된 데이터
        When TrialProgressEntry.model_validate() 호출하면
        Then ValidationError 발생.
        """
        from pydantic import ValidationError as PydanticValidationError

        from modules.m3.schemas import TrialProgressEntry

        data = {"trial_id": 1, "status": "completed"}
        with pytest.raises(PydanticValidationError):
            TrialProgressEntry.model_validate(data)

    def test_missing_status_raises_error(self):
        """[P0] Given status 필드가 누락된 데이터
        When TrialProgressEntry.model_validate() 호출하면
        Then ValidationError 발생.
        """
        from pydantic import ValidationError as PydanticValidationError

        from modules.m3.schemas import TrialProgressEntry

        data = {"trial_id": 1, "metrics": {"f1": 0.8}}
        with pytest.raises(PydanticValidationError):
            TrialProgressEntry.model_validate(data)

    def test_empty_metrics_is_valid(self):
        """[P0] Given metrics가 빈 딕셔너리일 때
        When TrialProgressEntry.model_validate() 호출하면
        Then 정상적으로 생성된다 (빈 메트릭 허용).
        """
        from modules.m3.schemas import TrialProgressEntry

        data = {"trial_id": 1, "metrics": {}, "status": "completed"}
        entry = TrialProgressEntry.model_validate(data)
        assert entry.metrics == {}

    def test_multiple_metrics(self):
        """[P0] Given metrics에 여러 메트릭이 포함될 때
        When TrialProgressEntry.model_validate() 호출하면
        Then 모든 메트릭이 포함된다.
        """
        from modules.m3.schemas import TrialProgressEntry

        data = {
            "trial_id": 5,
            "metrics": {
                "retrieval_f1": 0.85,
                "bleu": 0.72,
                "precision": 0.90,
                "recall": 0.80,
            },
            "status": "completed",
        }
        entry = TrialProgressEntry.model_validate(data)
        assert len(entry.metrics) == 4

    def test_failed_status(self):
        """[P0] Given status가 'failed'인 데이터
        When TrialProgressEntry.model_validate() 호출하면
        Then status가 'failed'로 설정된다.
        """
        from modules.m3.schemas import TrialProgressEntry

        data = {"trial_id": 2, "metrics": {}, "status": "failed"}
        entry = TrialProgressEntry.model_validate(data)
        assert entry.status == "failed"

    def test_timeout_status(self):
        """[P0] Given status가 'timeout'인 데이터
        When TrialProgressEntry.model_validate() 호출하면
        Then status가 'timeout'으로 설정된다.
        """
        from modules.m3.schemas import TrialProgressEntry

        data = {"trial_id": 3, "metrics": {}, "status": "timeout"}
        entry = TrialProgressEntry.model_validate(data)
        assert entry.status == "timeout"


# ==============================================================================
# AC-3: OptimizationProgressResponse 스키마 검증
# ==============================================================================


@pytest.mark.acceptance
class TestAC3OptimizationProgressResponse:
    """AC-3: OptimizationProgressResponse Pydantic v2 스키마."""

    def test_valid_progress_state(self, valid_progress_response_data):
        """[P0] Given PROGRESS 상태의 유효한 데이터
        When OptimizationProgressResponse.model_validate() 호출하면
        Then 모든 필드가 정상적으로 설정된다.
        """
        from modules.m3.schemas import OptimizationProgressResponse

        resp = OptimizationProgressResponse.model_validate(valid_progress_response_data)
        assert resp.task_id == "celery-task-123"
        assert resp.state == "PROGRESS"
        assert resp.current_trial == 3
        assert resp.total_trials == 10
        assert resp.optimization_run_id == "opt-run-456"
        assert resp.step == "optimizing"
        assert resp.result is None
        assert resp.error is None
        assert len(resp.trial_metrics) == 3

    def test_pending_state_defaults(self):
        """[P0] Given PENDING 상태 데이터 (최소 필드만)
        When OptimizationProgressResponse.model_validate() 호출하면
        Then optional 필드가 None으로 기본 설정된다.
        """
        from modules.m3.schemas import OptimizationProgressResponse

        data = {"task_id": "task-001", "state": "PENDING"}
        resp = OptimizationProgressResponse.model_validate(data)
        assert resp.task_id == "task-001"
        assert resp.state == "PENDING"
        assert resp.current_trial is None
        assert resp.total_trials is None
        assert resp.trial_metrics is None
        assert resp.optimization_run_id is None
        assert resp.step is None
        assert resp.result is None
        assert resp.error is None

    def test_success_state(self):
        """[P0] Given SUCCESS 상태 데이터 (result 포함)
        When OptimizationProgressResponse.model_validate() 호출하면
        Then result에 결과 dict가 포함된다.
        """
        from modules.m3.schemas import OptimizationProgressResponse

        data = {
            "task_id": "task-002",
            "state": "SUCCESS",
            "result": {
                "optimization_run_id": "opt-123",
                "status": "completed",
                "total_trials": 10,
            },
        }
        resp = OptimizationProgressResponse.model_validate(data)
        assert resp.state == "SUCCESS"
        assert resp.result is not None
        assert resp.result["status"] == "completed"
        assert resp.current_trial is None
        assert resp.trial_metrics is None

    def test_failure_state(self):
        """[P0] Given FAILURE 상태 데이터 (error 포함)
        When OptimizationProgressResponse.model_validate() 호출하면
        Then error에 에러 dict가 포함된다.
        """
        from modules.m3.schemas import OptimizationProgressResponse

        data = {
            "task_id": "task-003",
            "state": "FAILURE",
            "error": {"code": "ASYNC_TASK_FAILED", "message": "최적화 실패"},
        }
        resp = OptimizationProgressResponse.model_validate(data)
        assert resp.state == "FAILURE"
        assert resp.error is not None
        assert resp.error["code"] == "ASYNC_TASK_FAILED"
        assert resp.current_trial is None
        assert resp.trial_metrics is None

    def test_missing_task_id_raises_error(self):
        """[P0] Given task_id 필드가 누락된 데이터
        When OptimizationProgressResponse.model_validate() 호출하면
        Then ValidationError 발생.
        """
        from pydantic import ValidationError as PydanticValidationError

        from modules.m3.schemas import OptimizationProgressResponse

        data = {"state": "PENDING"}
        with pytest.raises(PydanticValidationError):
            OptimizationProgressResponse.model_validate(data)

    def test_missing_state_raises_error(self):
        """[P0] Given state 필드가 누락된 데이터
        When OptimizationProgressResponse.model_validate() 호출하면
        Then ValidationError 발생.
        """
        from pydantic import ValidationError as PydanticValidationError

        from modules.m3.schemas import OptimizationProgressResponse

        data = {"task_id": "task-004"}
        with pytest.raises(PydanticValidationError):
            OptimizationProgressResponse.model_validate(data)

    def test_trial_metrics_contains_trial_progress_entries(
        self, valid_progress_response_data
    ):
        """[P0] Given PROGRESS 상태에서 trial_metrics가 포함될 때
        Then trial_metrics 각 항목은 TrialProgressEntry 인스턴스이다.
        """
        from modules.m3.schemas import (
            OptimizationProgressResponse,
            TrialProgressEntry,
        )

        resp = OptimizationProgressResponse.model_validate(valid_progress_response_data)
        assert resp.trial_metrics is not None
        for entry in resp.trial_metrics:
            assert isinstance(entry, TrialProgressEntry)

    def test_progress_state_with_step_info(self):
        """[P0] Given PROGRESS 상태에서 step 정보가 있을 때
        Then step 필드에 현재 단계 문자열이 포함된다.
        """
        from modules.m3.schemas import OptimizationProgressResponse

        data = {
            "task_id": "task-005",
            "state": "PROGRESS",
            "step": "initializing",
        }
        resp = OptimizationProgressResponse.model_validate(data)
        assert resp.step == "initializing"

    def test_progress_with_optimization_run_id(self):
        """[P0] Given PROGRESS 상태에서 optimization_run_id가 있을 때
        Then optimization_run_id 필드에 UUID 문자열이 포함된다.
        """
        from modules.m3.schemas import OptimizationProgressResponse

        data = {
            "task_id": "task-006",
            "state": "PROGRESS",
            "optimization_run_id": "550e8400-e29b-41d4-a716-446655440000",
        }
        resp = OptimizationProgressResponse.model_validate(data)
        assert resp.optimization_run_id == "550e8400-e29b-41d4-a716-446655440000"

    def test_progress_state_trial_progress_calculation(self):
        """[P0] Given PROGRESS 상태에서 current_trial/total_trials가 있을 때
        Then current_trial/total_trials로 진행률을 계산할 수 있다.
        """
        from modules.m3.schemas import OptimizationProgressResponse

        data = {
            "task_id": "task-007",
            "state": "PROGRESS",
            "current_trial": 5,
            "total_trials": 10,
        }
        resp = OptimizationProgressResponse.model_validate(data)
        progress_ratio = resp.current_trial / resp.total_trials
        assert progress_ratio == 0.5

    def test_empty_trial_metrics_list(self):
        """[P0] Given trial_metrics가 빈 리스트일 때
        When OptimizationProgressResponse.model_validate() 호출하면
        Then 정상적으로 생성된다.
        """
        from modules.m3.schemas import OptimizationProgressResponse

        data = {
            "task_id": "task-008",
            "state": "PROGRESS",
            "trial_metrics": [],
        }
        resp = OptimizationProgressResponse.model_validate(data)
        assert resp.trial_metrics == []
