"""core/models/experiment.py 단위 테스트.

Experiment ORM 모델의 테이블 이름, 컬럼 정의, 상속 관계를 검증한다.
"""

from core.models.base import Base, TimestampMixin
from core.models.experiment import Experiment


class TestExperimentModel:
    """Experiment ORM 모델 검증."""

    def test_tablename_is_experiments(self) -> None:
        """__tablename__이 'experiments'이다."""
        assert Experiment.__tablename__ == "experiments"

    def test_inherits_base(self) -> None:
        """Experiment는 Base를 상속한다."""
        assert issubclass(Experiment, Base)

    def test_inherits_timestamp_mixin(self) -> None:
        """Experiment는 TimestampMixin을 상속한다."""
        assert issubclass(Experiment, TimestampMixin)

    def test_has_id_column(self) -> None:
        """id 컬럼이 존재한다 (TimestampMixin에서 상속)."""
        assert "id" in Experiment.__table__.c

    def test_has_name_column(self) -> None:
        """name 컬럼이 존재한다."""
        assert "name" in Experiment.__table__.c

    def test_has_description_column(self) -> None:
        """description 컬럼이 존재한다."""
        assert "description" in Experiment.__table__.c

    def test_has_status_column(self) -> None:
        """status 컬럼이 존재한다."""
        assert "status" in Experiment.__table__.c

    def test_has_created_at_column(self) -> None:
        """created_at 컬럼이 존재한다 (TimestampMixin에서 상속)."""
        assert "created_at" in Experiment.__table__.c

    def test_has_updated_at_column(self) -> None:
        """updated_at 컬럼이 존재한다 (TimestampMixin에서 상속)."""
        assert "updated_at" in Experiment.__table__.c

    def test_name_is_string_255_not_nullable(self) -> None:
        """name 컬럼이 String(255), nullable=False이다."""
        col = Experiment.__table__.c.name
        col_type_name = type(col.type).__name__
        assert col_type_name in ("String", "VARCHAR")
        assert col.type.length == 255
        assert col.nullable is False

    def test_description_is_text_nullable(self) -> None:
        """description 컬럼이 Text, nullable=True이다."""
        col = Experiment.__table__.c.description
        col_type_name = type(col.type).__name__
        assert col_type_name in ("Text", "TEXT")
        assert col.nullable is True

    def test_status_is_string_50_not_nullable(self) -> None:
        """status 컬럼이 String(50), nullable=False이다."""
        col = Experiment.__table__.c.status
        col_type_name = type(col.type).__name__
        assert col_type_name in ("String", "VARCHAR")
        assert col.type.length == 50
        assert col.nullable is False

    def test_status_default_created(self) -> None:
        """status 컬럼의 기본값이 'created'이다."""
        col = Experiment.__table__.c.status
        has_default = False
        if col.default is not None:
            default_val = col.default.arg
            if callable(default_val):
                default_val = default_val({})
            has_default = default_val == "created"
        if col.server_default is not None:
            has_default = has_default or "created" in str(col.server_default.arg)
        assert has_default

    def test_id_is_uuid_primary_key(self) -> None:
        """id 컬럼이 UUID primary key이다."""
        col = Experiment.__table__.c.id
        assert col.primary_key
        col_type_name = type(col.type).__name__
        assert col_type_name in ("Uuid", "UUID")

    def test_total_column_count(self) -> None:
        """Experiment 테이블은 정확히 6개 컬럼을 가진다."""
        expected = {"id", "name", "description", "status", "created_at", "updated_at"}
        actual = {c.name for c in Experiment.__table__.columns}
        assert actual == expected

    def test_has_repr(self) -> None:
        """__repr__ 메서드가 정의되어 있다."""
        assert hasattr(Experiment, "__repr__")
        assert Experiment.__repr__ is not object.__repr__


class TestModelsInit:
    """core/models/__init__.py export 검증."""

    def test_exports_base(self) -> None:
        """core.models에서 Base를 import할 수 있다."""
        from core.models import Base

        assert Base is not None

    def test_exports_timestamp_mixin(self) -> None:
        """core.models에서 TimestampMixin을 import할 수 있다."""
        from core.models import TimestampMixin

        assert TimestampMixin is not None

    def test_exports_experiment(self) -> None:
        """core.models에서 Experiment를 import할 수 있다."""
        from core.models import Experiment

        assert Experiment is not None
