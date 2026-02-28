"""Unit tests for core.schemas.pipeline module.

Tests for PipelineStage, PipelineConfig, PipelineStatus.
No Mocks — all tests use real Pydantic model instances.
"""

from datetime import datetime
from uuid import uuid4

import pytest
from pydantic import ValidationError


class TestPipelineStage:
    """PipelineStage enum tests."""

    def test_has_nine_values(self) -> None:
        from core.schemas.pipeline import PipelineStage

        assert len(PipelineStage) == 9

    def test_idle_value(self) -> None:
        from core.schemas.pipeline import PipelineStage

        assert PipelineStage.IDLE == "idle"

    def test_m1_running_value(self) -> None:
        from core.schemas.pipeline import PipelineStage

        assert PipelineStage.M1_RUNNING == "m1_running"

    def test_m1_completed_value(self) -> None:
        from core.schemas.pipeline import PipelineStage

        assert PipelineStage.M1_COMPLETED == "m1_completed"

    def test_m2_running_value(self) -> None:
        from core.schemas.pipeline import PipelineStage

        assert PipelineStage.M2_RUNNING == "m2_running"

    def test_m2_completed_value(self) -> None:
        from core.schemas.pipeline import PipelineStage

        assert PipelineStage.M2_COMPLETED == "m2_completed"

    def test_m3_running_value(self) -> None:
        from core.schemas.pipeline import PipelineStage

        assert PipelineStage.M3_RUNNING == "m3_running"

    def test_m3_completed_value(self) -> None:
        from core.schemas.pipeline import PipelineStage

        assert PipelineStage.M3_COMPLETED == "m3_completed"

    def test_completed_value(self) -> None:
        from core.schemas.pipeline import PipelineStage

        assert PipelineStage.COMPLETED == "completed"

    def test_failed_value(self) -> None:
        from core.schemas.pipeline import PipelineStage

        assert PipelineStage.FAILED == "failed"

    def test_is_str_instance(self) -> None:
        from core.schemas.pipeline import PipelineStage

        assert isinstance(PipelineStage.IDLE, str)


class TestPipelineConfig:
    """PipelineConfig model tests."""

    def test_valid_creation_with_defaults(self) -> None:
        from core.schemas.pipeline import PipelineConfig

        exp_id = uuid4()
        config = PipelineConfig(experiment_id=exp_id)
        assert config.experiment_id == exp_id
        assert config.m1_config == {}
        assert config.m2_config == {}
        assert config.m3_config == {}
        assert config.run_m1 is True
        assert config.run_m2 is True
        assert config.run_m3 is True

    def test_with_module_configs(self) -> None:
        from core.schemas.pipeline import PipelineConfig

        config = PipelineConfig(
            experiment_id=uuid4(),
            m1_config={"num_questions": 100},
            m2_config={"metrics": ["precision"]},
            m3_config={"max_trials": 50},
            run_m1=True,
            run_m2=True,
            run_m3=False,
        )
        assert config.m1_config["num_questions"] == 100
        assert config.run_m3 is False

    def test_missing_experiment_id_raises(self) -> None:
        from core.schemas.pipeline import PipelineConfig

        with pytest.raises(ValidationError):
            PipelineConfig()  # type: ignore[call-arg]


class TestPipelineStatus:
    """PipelineStatus model tests."""

    def test_valid_creation_with_defaults(self) -> None:
        from core.schemas.pipeline import PipelineStage, PipelineStatus

        run_id = uuid4()
        exp_id = uuid4()
        status = PipelineStatus(pipeline_run_id=run_id, experiment_id=exp_id)
        assert status.pipeline_run_id == run_id
        assert status.experiment_id == exp_id
        assert status.stage == PipelineStage.IDLE
        assert status.m1_progress == 0
        assert status.m2_progress == 0
        assert status.m3_progress == 0
        assert status.error_message is None
        assert status.started_at is None
        assert status.completed_at is None

    def test_with_progress(self) -> None:
        from core.schemas.pipeline import PipelineStage, PipelineStatus

        status = PipelineStatus(
            pipeline_run_id=uuid4(),
            experiment_id=uuid4(),
            stage=PipelineStage.M2_RUNNING,
            m1_progress=100,
            m2_progress=50,
            m3_progress=0,
        )
        assert status.stage == PipelineStage.M2_RUNNING
        assert status.m1_progress == 100
        assert status.m2_progress == 50

    def test_with_timestamps(self) -> None:
        from core.schemas.pipeline import PipelineStage, PipelineStatus

        now = datetime.utcnow()
        status = PipelineStatus(
            pipeline_run_id=uuid4(),
            experiment_id=uuid4(),
            stage=PipelineStage.COMPLETED,
            started_at=now,
            completed_at=now,
        )
        assert status.started_at == now
        assert status.completed_at == now

    def test_m1_progress_above_100_raises(self) -> None:
        from core.schemas.pipeline import PipelineStatus

        with pytest.raises(ValidationError):
            PipelineStatus(
                pipeline_run_id=uuid4(),
                experiment_id=uuid4(),
                m1_progress=101,
            )

    def test_m1_progress_below_0_raises(self) -> None:
        from core.schemas.pipeline import PipelineStatus

        with pytest.raises(ValidationError):
            PipelineStatus(
                pipeline_run_id=uuid4(),
                experiment_id=uuid4(),
                m1_progress=-1,
            )

    def test_m2_progress_above_100_raises(self) -> None:
        from core.schemas.pipeline import PipelineStatus

        with pytest.raises(ValidationError):
            PipelineStatus(
                pipeline_run_id=uuid4(),
                experiment_id=uuid4(),
                m2_progress=150,
            )

    def test_m3_progress_below_0_raises(self) -> None:
        from core.schemas.pipeline import PipelineStatus

        with pytest.raises(ValidationError):
            PipelineStatus(
                pipeline_run_id=uuid4(),
                experiment_id=uuid4(),
                m3_progress=-10,
            )

    def test_missing_required_fields_raises(self) -> None:
        from core.schemas.pipeline import PipelineStatus

        with pytest.raises(ValidationError):
            PipelineStatus()  # type: ignore[call-arg]
