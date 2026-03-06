"""LLMCostRecord ORM 모델 단위 테스트.

LLMCostRecord의 테이블명, 컬럼 타입/nullable, 상속 관계,
__repr__ 출력을 검증한다.

Mock 사용: 없음 (ORM 모델은 내부 모듈이므로 실제 객체로 테스트).
"""

from uuid import uuid4

from sqlalchemy import Float, Integer, String, Uuid

from core.models.base import Base, TimestampMixin
from core.models.cost import LLMCostRecord


class TestLLMCostRecordTableStructure:
    """LLMCostRecord 테이블 구조 검증."""

    def test_tablename_is_llm_cost_tracking(self) -> None:
        """__tablename__이 'llm_cost_tracking'인지 검증."""
        assert LLMCostRecord.__tablename__ == "llm_cost_tracking"

    def test_inherits_base(self) -> None:
        """Base를 상속하는지 검증."""
        assert issubclass(LLMCostRecord, Base)

    def test_inherits_timestamp_mixin(self) -> None:
        """TimestampMixin을 상속하는지 검증."""
        assert issubclass(LLMCostRecord, TimestampMixin)

    def test_has_id_column(self) -> None:
        """id 컬럼이 존재하는지 검증 (TimestampMixin 상속)."""
        columns = {c.key for c in LLMCostRecord.__table__.columns}
        assert "id" in columns

    def test_has_created_at_column(self) -> None:
        """created_at 컬럼이 존재하는지 검증 (TimestampMixin 상속)."""
        columns = {c.key for c in LLMCostRecord.__table__.columns}
        assert "created_at" in columns

    def test_has_updated_at_column(self) -> None:
        """updated_at 컬럼이 존재하는지 검증 (TimestampMixin 상속)."""
        columns = {c.key for c in LLMCostRecord.__table__.columns}
        assert "updated_at" in columns


class TestLLMCostRecordColumns:
    """LLMCostRecord 컬럼 타입 및 nullable 검증."""

    def test_pipeline_run_id_type_uuid(self) -> None:
        """pipeline_run_id 컬럼 타입이 Uuid인지 검증."""
        col = LLMCostRecord.__table__.columns["pipeline_run_id"]
        assert isinstance(col.type, Uuid)

    def test_pipeline_run_id_nullable(self) -> None:
        """pipeline_run_id가 nullable인지 검증."""
        col = LLMCostRecord.__table__.columns["pipeline_run_id"]
        assert col.nullable is True

    def test_pipeline_run_id_has_fk_to_pipeline_runs(self) -> None:
        """pipeline_run_id가 pipeline_runs.id FK를 갖는지 검증 (TD-5)."""
        col = LLMCostRecord.__table__.columns["pipeline_run_id"]
        fk_targets = {fk.target_fullname for fk in col.foreign_keys}
        assert (
            "pipeline_runs.id" in fk_targets
        ), f"pipeline_run_id FK target should be pipeline_runs.id, got {fk_targets}"

    def test_module_type_string(self) -> None:
        """module 컬럼 타입이 String인지 검증."""
        col = LLMCostRecord.__table__.columns["module"]
        assert isinstance(col.type, String)

    def test_module_not_nullable(self) -> None:
        """module이 not nullable인지 검증."""
        col = LLMCostRecord.__table__.columns["module"]
        assert col.nullable is False

    def test_operation_type_string(self) -> None:
        """operation 컬럼 타입이 String인지 검증."""
        col = LLMCostRecord.__table__.columns["operation"]
        assert isinstance(col.type, String)

    def test_operation_not_nullable(self) -> None:
        """operation이 not nullable인지 검증."""
        col = LLMCostRecord.__table__.columns["operation"]
        assert col.nullable is False

    def test_provider_type_string(self) -> None:
        """provider 컬럼 타입이 String인지 검증."""
        col = LLMCostRecord.__table__.columns["provider"]
        assert isinstance(col.type, String)

    def test_provider_not_nullable(self) -> None:
        """provider가 not nullable인지 검증."""
        col = LLMCostRecord.__table__.columns["provider"]
        assert col.nullable is False

    def test_model_type_string(self) -> None:
        """model 컬럼 타입이 String인지 검증."""
        col = LLMCostRecord.__table__.columns["model"]
        assert isinstance(col.type, String)

    def test_model_not_nullable(self) -> None:
        """model이 not nullable인지 검증."""
        col = LLMCostRecord.__table__.columns["model"]
        assert col.nullable is False

    def test_input_tokens_type_integer(self) -> None:
        """input_tokens 컬럼 타입이 Integer인지 검증."""
        col = LLMCostRecord.__table__.columns["input_tokens"]
        assert isinstance(col.type, Integer)

    def test_input_tokens_not_nullable(self) -> None:
        """input_tokens가 not nullable인지 검증."""
        col = LLMCostRecord.__table__.columns["input_tokens"]
        assert col.nullable is False

    def test_output_tokens_type_integer(self) -> None:
        """output_tokens 컬럼 타입이 Integer인지 검증."""
        col = LLMCostRecord.__table__.columns["output_tokens"]
        assert isinstance(col.type, Integer)

    def test_output_tokens_not_nullable(self) -> None:
        """output_tokens가 not nullable인지 검증."""
        col = LLMCostRecord.__table__.columns["output_tokens"]
        assert col.nullable is False

    def test_estimated_cost_usd_type_float(self) -> None:
        """estimated_cost_usd 컬럼 타입이 Float인지 검증."""
        col = LLMCostRecord.__table__.columns["estimated_cost_usd"]
        assert isinstance(col.type, Float)

    def test_estimated_cost_usd_not_nullable(self) -> None:
        """estimated_cost_usd가 not nullable인지 검증."""
        col = LLMCostRecord.__table__.columns["estimated_cost_usd"]
        assert col.nullable is False


class TestLLMCostRecordInstance:
    """LLMCostRecord 인스턴스 생성 및 __repr__ 검증."""

    def test_create_instance_with_required_fields(self) -> None:
        """필수 필드로 인스턴스를 생성할 수 있는지 검증."""
        record = LLMCostRecord(
            module="m1",
            operation="generate",
            provider="openai",
            model="gpt-4o",
            input_tokens=1000,
            output_tokens=500,
            estimated_cost_usd=0.0075,
        )
        assert record.module == "m1"
        assert record.operation == "generate"
        assert record.provider == "openai"
        assert record.model == "gpt-4o"
        assert record.input_tokens == 1000
        assert record.output_tokens == 500
        assert record.estimated_cost_usd == 0.0075

    def test_create_instance_with_pipeline_run_id(self) -> None:
        """pipeline_run_id를 지정하여 인스턴스를 생성할 수 있는지 검증."""
        run_id = uuid4()
        record = LLMCostRecord(
            module="m2",
            operation="evaluate",
            provider="anthropic",
            model="claude-3-5-sonnet",
            input_tokens=2000,
            output_tokens=1000,
            estimated_cost_usd=0.021,
            pipeline_run_id=run_id,
        )
        assert record.pipeline_run_id == run_id

    def test_create_instance_without_pipeline_run_id(self) -> None:
        """pipeline_run_id 없이 인스턴스를 생성할 수 있는지 검증."""
        record = LLMCostRecord(
            module="m1",
            operation="generate",
            provider="openai",
            model="gpt-4o",
            input_tokens=100,
            output_tokens=50,
            estimated_cost_usd=0.001,
        )
        assert record.pipeline_run_id is None

    def test_repr_contains_module(self) -> None:
        """__repr__에 module이 포함되는지 검증."""
        record = LLMCostRecord(
            module="m1",
            operation="generate",
            provider="openai",
            model="gpt-4o",
            input_tokens=1000,
            output_tokens=500,
            estimated_cost_usd=0.0075,
        )
        repr_str = repr(record)
        assert "m1" in repr_str

    def test_repr_contains_model(self) -> None:
        """__repr__에 model이 포함되는지 검증."""
        record = LLMCostRecord(
            module="m1",
            operation="generate",
            provider="openai",
            model="gpt-4o",
            input_tokens=1000,
            output_tokens=500,
            estimated_cost_usd=0.0075,
        )
        repr_str = repr(record)
        assert "gpt-4o" in repr_str

    def test_repr_contains_cost(self) -> None:
        """__repr__에 cost가 포함되는지 검증."""
        record = LLMCostRecord(
            module="m1",
            operation="generate",
            provider="openai",
            model="gpt-4o",
            input_tokens=1000,
            output_tokens=500,
            estimated_cost_usd=0.0075,
        )
        repr_str = repr(record)
        assert "0.007500" in repr_str

    def test_repr_starts_with_class_name(self) -> None:
        """__repr__이 클래스명으로 시작하는지 검증."""
        record = LLMCostRecord(
            module="m1",
            operation="generate",
            provider="openai",
            model="gpt-4o",
            input_tokens=1000,
            output_tokens=500,
            estimated_cost_usd=0.0075,
        )
        repr_str = repr(record)
        assert repr_str.startswith("<LLMCostRecord(")
