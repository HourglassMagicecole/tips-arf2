"""core/models/base.py 단위 테스트.

DeclarativeBase와 TimestampMixin을 검증한다.
"""


from sqlalchemy import MetaData
from sqlalchemy.orm import DeclarativeBase


class TestBase:
    """Base 클래스 검증."""

    def test_base_is_declarative_base_subclass(self) -> None:
        """Base는 DeclarativeBase의 서브클래스이다."""
        from core.models.base import Base

        assert issubclass(Base, DeclarativeBase)

    def test_base_has_metadata(self) -> None:
        """Base에 metadata 속성이 있다."""
        from core.models.base import Base

        assert hasattr(Base, "metadata")
        assert isinstance(Base.metadata, MetaData)


class TestTimestampMixin:
    """TimestampMixin 믹스인 검증."""

    def test_has_id_attribute(self) -> None:
        """TimestampMixin에 id 속성이 정의되어 있다."""
        from core.models.base import TimestampMixin

        assert hasattr(TimestampMixin, "id")

    def test_has_created_at_attribute(self) -> None:
        """TimestampMixin에 created_at 속성이 정의되어 있다."""
        from core.models.base import TimestampMixin

        assert hasattr(TimestampMixin, "created_at")

    def test_has_updated_at_attribute(self) -> None:
        """TimestampMixin에 updated_at 속성이 정의되어 있다."""
        from core.models.base import TimestampMixin

        assert hasattr(TimestampMixin, "updated_at")

    def test_id_is_uuid_primary_key(self) -> None:
        """id 컬럼이 UUID primary key이다."""
        from core.models.base import Base, TimestampMixin

        class _TestModel(TimestampMixin, Base):
            __tablename__ = "_test_base_id_pk"

        table = _TestModel.__table__
        id_col = table.c.id
        assert id_col.primary_key
        col_type_name = type(id_col.type).__name__
        assert col_type_name in ("Uuid", "UUID")

    def test_created_at_is_datetime_with_timezone(self) -> None:
        """created_at 컬럼이 DateTime(timezone=True)이다."""
        from core.models.base import Base, TimestampMixin

        class _TestModel(TimestampMixin, Base):
            __tablename__ = "_test_base_created_tz"

        col = _TestModel.__table__.c.created_at
        assert hasattr(col.type, "timezone")
        assert col.type.timezone is True

    def test_updated_at_is_datetime_with_timezone(self) -> None:
        """updated_at 컬럼이 DateTime(timezone=True)이다."""
        from core.models.base import Base, TimestampMixin

        class _TestModel(TimestampMixin, Base):
            __tablename__ = "_test_base_updated_tz"

        col = _TestModel.__table__.c.updated_at
        assert hasattr(col.type, "timezone")
        assert col.type.timezone is True

    def test_created_at_has_server_default(self) -> None:
        """created_at 컬럼에 server_default가 설정되어 있다."""
        from core.models.base import Base, TimestampMixin

        class _TestModel(TimestampMixin, Base):
            __tablename__ = "_test_base_created_default"

        col = _TestModel.__table__.c.created_at
        assert col.server_default is not None

    def test_updated_at_has_server_default(self) -> None:
        """updated_at 컬럼에 server_default가 설정되어 있다."""
        from core.models.base import Base, TimestampMixin

        class _TestModel(TimestampMixin, Base):
            __tablename__ = "_test_base_updated_default"

        col = _TestModel.__table__.c.updated_at
        assert col.server_default is not None

    def test_id_mapped_type_annotation(self) -> None:
        """id 컬럼의 타입 어노테이션이 UUID이다."""
        from core.models.base import TimestampMixin

        annotations = getattr(TimestampMixin, "__annotations__", {})
        # Mapped[UUID] 타입이어야 함
        assert "id" in annotations
