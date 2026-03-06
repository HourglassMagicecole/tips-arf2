"""Task 1 단위 테스트 — PipelineRunRecord retry 컬럼 검증.

retry_from_run_id, retry_from_stage, result_metadata 컬럼이
PipelineRunRecord ORM 모델에 올바르게 정의되어 있는지 확인한다.

H-1: result_metadata JSONB 컬럼 (config와 별도 저장).
"""

from uuid import uuid4


class TestPipelineRunRecordRetryColumns:
    """PipelineRunRecord에 retry 관련 컬럼이 존재하고 올바르게 설정되어 있다."""

    def test_retry_from_run_id_column_exists(self):
        """retry_from_run_id 컬럼이 존재한다."""
        from core.models.pipeline_run import PipelineRunRecord

        col = PipelineRunRecord.__table__.c["retry_from_run_id"]
        assert col is not None

    def test_retry_from_run_id_is_nullable(self):
        """retry_from_run_id 컬럼은 nullable이다."""
        from core.models.pipeline_run import PipelineRunRecord

        col = PipelineRunRecord.__table__.c["retry_from_run_id"]
        assert col.nullable is True

    def test_retry_from_run_id_is_fk_to_pipeline_runs(self):
        """retry_from_run_id가 pipeline_runs.id를 self-reference FK로 참조한다."""
        from core.models.pipeline_run import PipelineRunRecord

        col = PipelineRunRecord.__table__.c["retry_from_run_id"]
        fk_targets = [str(fk.target_fullname) for fk in col.foreign_keys]
        assert "pipeline_runs.id" in fk_targets

    def test_retry_from_stage_column_exists(self):
        """retry_from_stage 컬럼이 존재한다."""
        from core.models.pipeline_run import PipelineRunRecord

        col = PipelineRunRecord.__table__.c["retry_from_stage"]
        assert col is not None

    def test_retry_from_stage_is_nullable(self):
        """retry_from_stage 컬럼은 nullable이다."""
        from core.models.pipeline_run import PipelineRunRecord

        col = PipelineRunRecord.__table__.c["retry_from_stage"]
        assert col.nullable is True

    def test_retry_from_stage_length_is_20(self):
        """retry_from_stage 컬럼의 길이는 20이다."""
        from core.models.pipeline_run import PipelineRunRecord

        col = PipelineRunRecord.__table__.c["retry_from_stage"]
        assert col.type.length == 20

    def test_result_metadata_column_exists(self):
        """result_metadata JSONB 컬럼이 존재한다 (H-1)."""
        from core.models.pipeline_run import PipelineRunRecord

        col = PipelineRunRecord.__table__.c["result_metadata"]
        assert col is not None

    def test_result_metadata_is_nullable(self):
        """result_metadata 컬럼은 nullable이다."""
        from core.models.pipeline_run import PipelineRunRecord

        col = PipelineRunRecord.__table__.c["result_metadata"]
        assert col.nullable is True

    def test_result_metadata_is_jsonb(self):
        """result_metadata 컬럼 타입은 JSONB이다."""
        from core.models.pipeline_run import PipelineRunRecord

        col = PipelineRunRecord.__table__.c["result_metadata"]
        col_type_str = str(col.type).upper()
        assert "JSON" in col_type_str

    def test_original_run_relationship_exists(self):
        """original_run self-referencing relationship이 정의되어 있다."""
        from core.models.pipeline_run import PipelineRunRecord

        mapper = PipelineRunRecord.__mapper__
        assert "original_run" in mapper.relationships

    def test_existing_columns_preserved(self):
        """기존 컬럼이 모두 유지된다."""
        from core.models.pipeline_run import PipelineRunRecord

        table = PipelineRunRecord.__table__
        expected_cols = [
            "id",
            "experiment_id",
            "status",
            "current_stage",
            "m1_task_id",
            "m2_task_id",
            "m3_task_id",
            "m1_progress",
            "m2_progress",
            "m3_progress",
            "config",
            "started_at",
            "completed_at",
            "error_message",
        ]
        for col_name in expected_cols:
            assert col_name in table.c, f"기존 컬럼 {col_name}이 누락됨"

    def test_nullable_allows_creation_without_retry_fields(self):
        """retry 필드 없이 기존처럼 record 생성이 가능하다 (하위 호환)."""
        from core.models.pipeline_run import PipelineRunRecord

        record = PipelineRunRecord(
            experiment_id=uuid4(),
            status="pending",
            m1_progress=0,
            m2_progress=0,
            m3_progress=0,
        )
        assert record.retry_from_run_id is None
        assert record.retry_from_stage is None
        assert record.result_metadata is None
