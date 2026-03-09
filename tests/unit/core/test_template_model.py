"""Template ORM 모델 단위 테스트.

Template 인스턴스 생성, 기본값, __repr__, TimestampMixin 상속을 검증한다.
Mock 사용: 없음 (ORM 모델 검증 — 외부 서비스 미사용).
"""

from core.models.base import Base, TimestampMixin
from core.models.template import Template


class TestTemplateModel:
    """Template ORM 모델 구조 및 기본 동작 검증."""

    def test_template_inherits_base(self) -> None:
        """Template이 Base를 상속한다."""
        assert issubclass(Template, Base)

    def test_template_inherits_timestamp_mixin(self) -> None:
        """Template이 TimestampMixin을 상속한다."""
        assert issubclass(Template, TimestampMixin)

    def test_template_tablename(self) -> None:
        """__tablename__이 'templates'이다."""
        assert Template.__tablename__ == "templates"

    def test_template_instance_creation(self) -> None:
        """모든 필수 필드로 인스턴스를 생성할 수 있다."""
        template = Template(
            agent_type="역량진단",
            parameters={"default_qa_count": 50},
            is_default=True,
        )
        assert template.agent_type == "역량진단"
        assert template.parameters == {"default_qa_count": 50}
        assert template.is_default is True

    def test_template_default_is_default_false(self) -> None:
        """is_default 미지정 시 기본값 False."""
        template = Template(
            agent_type="역량진단",
        )
        assert template.is_default is False

    def test_template_parameters_nullable(self) -> None:
        """parameters는 None 허용."""
        template = Template(
            agent_type="역량진단",
            parameters=None,
        )
        assert template.parameters is None

    def test_template_repr(self) -> None:
        """__repr__이 Template과 agent_type을 포함한다."""
        template = Template(
            agent_type="역량진단",
        )
        repr_str = repr(template)
        assert "Template" in repr_str
        assert "역량진단" in repr_str

    def test_template_repr_no_name(self) -> None:
        """__repr__에 name이 포함되지 않는다."""
        template = Template(
            agent_type="역량진단",
        )
        repr_str = repr(template)
        assert "name=" not in repr_str

    def test_template_has_id_field(self) -> None:
        """TimestampMixin에서 상속한 id 필드가 존재한다."""
        assert "id" in Template.__table__.columns

    def test_template_has_created_at_field(self) -> None:
        """TimestampMixin에서 상속한 created_at 필드가 존재한다."""
        assert "created_at" in Template.__table__.columns

    def test_template_has_updated_at_field(self) -> None:
        """TimestampMixin에서 상속한 updated_at 필드가 존재한다."""
        assert "updated_at" in Template.__table__.columns

    def test_template_no_name_column(self) -> None:
        """name 컬럼이 존재하지 않는다."""
        assert "name" not in Template.__table__.columns

    def test_template_agent_type_max_length(self) -> None:
        """agent_type 컬럼의 최대 길이가 100이다."""
        col = Template.__table__.columns["agent_type"]
        assert col.type.length == 100

    def test_template_agent_type_unique(self) -> None:
        """agent_type 컬럼에 unique 제약이 있다."""
        col = Template.__table__.columns["agent_type"]
        assert col.unique is True

    def test_template_exported_from_models_init(self) -> None:
        """core.models에서 Template이 re-export된다."""
        from core.models import Template as ImportedTemplate

        assert ImportedTemplate is Template

    def test_models_init_all_contains_template(self) -> None:
        """core.models.__all__에 'Template'이 포함된다."""
        import core.models

        assert "Template" in core.models.__all__
