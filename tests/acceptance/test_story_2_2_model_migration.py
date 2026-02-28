"""Story 2.2 Acceptance Tests: Template ORM 모델 및 DB 마이그레이션.

AC-1: templates DB 테이블 생성 (Alembic 마이그레이션)
AC-2: Template ORM 모델 — Base + TimestampMixin 상속, 모든 필드 DB 스키마 일치

Tests verify:
  - AC-1: Alembic 마이그레이션 파일(003)이 존재하고 올바른 체인을 가짐
  - AC-1: upgrade/downgrade 함수 존재
  - AC-1: templates 테이블 필수 컬럼 정의
  - AC-1: agent_type, category 인덱스 정의
  - AC-2: Template 클래스가 core/models/template.py에 존재
  - AC-2: Template이 Base + TimestampMixin 상속
  - AC-2: 모든 필드 타입이 DB 스키마와 일치
  - AC-2: __repr__ 메서드 존재
  - AC-2: core.models.__init__에서 re-export

All tests are in RED phase - they will fail until Story 2.2 is implemented.
Mock usage: None (ORM 모델 및 마이그레이션 검증 — 외부 서비스 미사용).
Internal modules (Base, TimestampMixin) use real objects.
"""

import inspect
from pathlib import Path

import pytest

from core.models.base import Base, TimestampMixin

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent


# ==============================================================================
# AC-1: templates DB 테이블 생성 (Alembic 마이그레이션)
# ==============================================================================


@pytest.mark.acceptance
class TestAC1AlembicMigration:
    """AC-1: templates 테이블 Alembic 마이그레이션 검증.

    Given: templates 테이블이 존재하지 않을 때
    When: Alembic 마이그레이션을 실행하면
    Then: templates 테이블이 올바른 스키마로 생성된다
    """

    def test_ac1_migration_file_exists(self) -> None:
        """[P0] Given Alembic versions 디렉토리, When 003 마이그레이션 확인, Then 파일 존재."""
        versions_dir = PROJECT_ROOT / "alembic" / "versions"
        migration_files = list(versions_dir.glob("003_*"))
        assert len(migration_files) >= 1, "003_create_templates_table.py migration file must exist"

    def test_ac1_migration_has_upgrade_function(self) -> None:
        """[P0] Given 마이그레이션 파일, When 함수 확인, Then upgrade 함수 존재."""
        versions_dir = PROJECT_ROOT / "alembic" / "versions"
        migration_files = list(versions_dir.glob("003_*"))
        assert len(migration_files) >= 1, "Migration file must exist"
        content = migration_files[0].read_text()
        assert "def upgrade" in content, "Migration must have upgrade() function"

    def test_ac1_migration_has_downgrade_function(self) -> None:
        """[P0] Given 마이그레이션 파일, When 함수 확인, Then downgrade 함수 존재."""
        versions_dir = PROJECT_ROOT / "alembic" / "versions"
        migration_files = list(versions_dir.glob("003_*"))
        assert len(migration_files) >= 1, "Migration file must exist"
        content = migration_files[0].read_text()
        assert "def downgrade" in content, "Migration must have downgrade() function"

    def test_ac1_migration_revision_chain(self) -> None:
        """[P0] Given 마이그레이션 파일, When revision chain 확인, Then 003→002 체인."""
        versions_dir = PROJECT_ROOT / "alembic" / "versions"
        migration_files = list(versions_dir.glob("003_*"))
        assert len(migration_files) >= 1, "Migration file must exist"
        content = migration_files[0].read_text()
        # revision이 '003'을 포함하고 down_revision이 '002'를 포함해야 함
        assert "003" in content, "revision must contain '003'"
        assert "002" in content, "down_revision must reference '002'"

    def test_ac1_migration_creates_templates_table(self) -> None:
        """[P0] Given 마이그레이션 파일, When 테이블 생성 확인, Then templates 테이블."""
        versions_dir = PROJECT_ROOT / "alembic" / "versions"
        migration_files = list(versions_dir.glob("003_*"))
        assert len(migration_files) >= 1, "Migration file must exist"
        content = migration_files[0].read_text()
        assert "templates" in content, "Migration must create 'templates' table"

    def test_ac1_migration_has_id_column(self) -> None:
        """[P0] Given 마이그레이션 파일, When 컬럼 확인, Then id UUID PK 존재."""
        versions_dir = PROJECT_ROOT / "alembic" / "versions"
        migration_files = list(versions_dir.glob("003_*"))
        content = migration_files[0].read_text()
        assert "id" in content, "Migration must define 'id' column"
        assert "Uuid" in content or "UUID" in content, "id column must be UUID type"

    def test_ac1_migration_has_name_column(self) -> None:
        """[P0] Given 마이그레이션 파일, When 컬럼 확인, Then name VARCHAR(255) 존재."""
        versions_dir = PROJECT_ROOT / "alembic" / "versions"
        migration_files = list(versions_dir.glob("003_*"))
        content = migration_files[0].read_text()
        assert "name" in content, "Migration must define 'name' column"
        assert "255" in content, "name column should be VARCHAR(255)"

    def test_ac1_migration_has_agent_type_column(self) -> None:
        """[P0] Given 마이그레이션 파일, When 컬럼 확인, Then agent_type VARCHAR(100) 존재."""
        versions_dir = PROJECT_ROOT / "alembic" / "versions"
        migration_files = list(versions_dir.glob("003_*"))
        content = migration_files[0].read_text()
        assert "agent_type" in content, "Migration must define 'agent_type' column"

    def test_ac1_migration_has_category_column(self) -> None:
        """[P0] Given 마이그레이션 파일, When 컬럼 확인, Then category VARCHAR(100) 존재."""
        versions_dir = PROJECT_ROOT / "alembic" / "versions"
        migration_files = list(versions_dir.glob("003_*"))
        content = migration_files[0].read_text()
        assert "category" in content, "Migration must define 'category' column"

    def test_ac1_migration_has_prompt_template_column(self) -> None:
        """[P0] Given 마이그레이션 파일, When 컬럼 확인, Then prompt_template TEXT 존재."""
        versions_dir = PROJECT_ROOT / "alembic" / "versions"
        migration_files = list(versions_dir.glob("003_*"))
        content = migration_files[0].read_text()
        assert "prompt_template" in content, "Migration must define 'prompt_template' column"

    def test_ac1_migration_has_parameters_json_column(self) -> None:
        """[P0] Given 마이그레이션 파일, When 컬럼 확인, Then parameters JSON(B) 존재."""
        versions_dir = PROJECT_ROOT / "alembic" / "versions"
        migration_files = list(versions_dir.glob("003_*"))
        content = migration_files[0].read_text()
        assert "parameters" in content, "Migration must define 'parameters' column"
        assert "JSON" in content, "parameters column must be JSON type"

    def test_ac1_migration_has_is_default_column(self) -> None:
        """[P0] Given 마이그레이션 파일, When 컬럼 확인, Then is_default BOOLEAN 존재."""
        versions_dir = PROJECT_ROOT / "alembic" / "versions"
        migration_files = list(versions_dir.glob("003_*"))
        content = migration_files[0].read_text()
        assert "is_default" in content, "Migration must define 'is_default' column"
        assert "Boolean" in content, "is_default column must be Boolean type"

    def test_ac1_migration_has_timestamp_columns(self) -> None:
        """[P0] Given 마이그레이션 파일, When 컬럼 확인, Then created_at/updated_at 존재."""
        versions_dir = PROJECT_ROOT / "alembic" / "versions"
        migration_files = list(versions_dir.glob("003_*"))
        content = migration_files[0].read_text()
        assert "created_at" in content, "Migration must define 'created_at' column"
        assert "updated_at" in content, "Migration must define 'updated_at' column"

    def test_ac1_migration_has_agent_type_index(self) -> None:
        """[P1] Given 마이그레이션 파일, When 인덱스 확인, Then agent_type 인덱스 존재."""
        versions_dir = PROJECT_ROOT / "alembic" / "versions"
        migration_files = list(versions_dir.glob("003_*"))
        content = migration_files[0].read_text()
        assert "ix_templates_agent_type" in content, "Migration must create index 'ix_templates_agent_type'"

    def test_ac1_migration_has_category_index(self) -> None:
        """[P1] Given 마이그레이션 파일, When 인덱스 확인, Then category 인덱스 존재."""
        versions_dir = PROJECT_ROOT / "alembic" / "versions"
        migration_files = list(versions_dir.glob("003_*"))
        content = migration_files[0].read_text()
        assert "ix_templates_category" in content, "Migration must create index 'ix_templates_category'"


# ==============================================================================
# AC-2: Template ORM 모델
# ==============================================================================


@pytest.mark.acceptance
class TestAC2TemplateORMModel:
    """AC-2: Template ORM 모델 검증.

    Given: Template ORM 모델이 없을 때
    When: core/models/template.py를 구현하면
    Then: Template 클래스가 Base + TimestampMixin을 상속하여 templates 테이블에 매핑된다
    """

    def test_ac2_template_file_exists(self) -> None:
        """[P0] Given core/models/, When template.py 확인, Then 파일 존재."""
        source_file = PROJECT_ROOT / "core" / "models" / "template.py"
        assert source_file.exists(), "core/models/template.py must exist"

    def test_ac2_template_importable(self) -> None:
        """[P0] Given core.models.template, When import, Then Template 클래스 존재."""
        from core.models.template import Template

        assert Template is not None

    def test_ac2_template_is_class(self) -> None:
        """[P0] Given Template, When inspect, Then 클래스이다."""
        from core.models.template import Template

        assert inspect.isclass(Template)

    def test_ac2_template_inherits_base(self) -> None:
        """[P0] Given Template 클래스, When 상속 확인, Then Base 상속."""
        from core.models.template import Template

        assert issubclass(Template, Base)

    def test_ac2_template_inherits_timestamp_mixin(self) -> None:
        """[P0] Given Template 클래스, When 상속 확인, Then TimestampMixin 상속."""
        from core.models.template import Template

        assert issubclass(Template, TimestampMixin)

    def test_ac2_template_tablename_is_templates(self) -> None:
        """[P0] Given Template 클래스, When __tablename__ 확인, Then 'templates'."""
        from core.models.template import Template

        assert Template.__tablename__ == "templates"

    def test_ac2_template_has_name_field(self) -> None:
        """[P0] Given Template 클래스, When 필드 확인, Then name 필드 존재."""
        from core.models.template import Template

        assert "name" in Template.__table__.columns

    def test_ac2_template_has_agent_type_field(self) -> None:
        """[P0] Given Template 클래스, When 필드 확인, Then agent_type 필드 존재."""
        from core.models.template import Template

        assert "agent_type" in Template.__table__.columns

    def test_ac2_template_has_category_field(self) -> None:
        """[P0] Given Template 클래스, When 필드 확인, Then category 필드 존재."""
        from core.models.template import Template

        assert "category" in Template.__table__.columns

    def test_ac2_template_has_prompt_template_field(self) -> None:
        """[P0] Given Template 클래스, When 필드 확인, Then prompt_template 필드 존재."""
        from core.models.template import Template

        assert "prompt_template" in Template.__table__.columns

    def test_ac2_template_has_parameters_field(self) -> None:
        """[P0] Given Template 클래스, When 필드 확인, Then parameters 필드 존재."""
        from core.models.template import Template

        assert "parameters" in Template.__table__.columns

    def test_ac2_template_has_is_default_field(self) -> None:
        """[P0] Given Template 클래스, When 필드 확인, Then is_default 필드 존재."""
        from core.models.template import Template

        assert "is_default" in Template.__table__.columns

    def test_ac2_template_has_id_field_from_mixin(self) -> None:
        """[P0] Given Template 클래스, When id 필드 확인, Then TimestampMixin에서 상속."""
        from core.models.template import Template

        assert "id" in Template.__table__.columns

    def test_ac2_template_has_created_at_from_mixin(self) -> None:
        """[P0] Given Template 클래스, When created_at 확인, Then TimestampMixin 상속."""
        from core.models.template import Template

        assert "created_at" in Template.__table__.columns

    def test_ac2_template_has_updated_at_from_mixin(self) -> None:
        """[P0] Given Template 클래스, When updated_at 확인, Then TimestampMixin 상속."""
        from core.models.template import Template

        assert "updated_at" in Template.__table__.columns

    def test_ac2_template_instance_creation(self) -> None:
        """[P0] Given Template 클래스, When 인스턴스 생성, Then 정상 생성."""
        from core.models.template import Template

        template = Template(
            name="역량진단 - 기능 검증",
            agent_type="역량진단",
            category="testing",
            prompt_template="테스트 프롬프트 템플릿 내용",
            parameters={"default_qa_count": 50},
            is_default=True,
        )
        assert template.name == "역량진단 - 기능 검증"
        assert template.agent_type == "역량진단"
        assert template.category == "testing"
        assert template.prompt_template == "테스트 프롬프트 템플릿 내용"
        assert template.parameters == {"default_qa_count": 50}
        assert template.is_default is True

    def test_ac2_template_default_is_default_false(self) -> None:
        """[P1] Given Template 클래스, When is_default 미지정, Then default=False."""
        from core.models.template import Template

        template = Template(
            name="테스트",
            agent_type="역량진단",
            category="testing",
            prompt_template="내용",
        )
        assert template.is_default is False

    def test_ac2_template_parameters_nullable(self) -> None:
        """[P1] Given Template 클래스, When parameters 미지정, Then None 허용."""
        from core.models.template import Template

        template = Template(
            name="테스트",
            agent_type="역량진단",
            category="testing",
            prompt_template="내용",
            parameters=None,
        )
        assert template.parameters is None

    def test_ac2_template_has_repr(self) -> None:
        """[P1] Given Template 인스턴스, When __repr__ 호출, Then 문자열 반환."""
        from core.models.template import Template

        template = Template(
            name="역량진단 - 기능 검증",
            agent_type="역량진단",
            category="testing",
            prompt_template="내용",
        )
        repr_str = repr(template)
        assert "Template" in repr_str
        assert "역량진단" in repr_str

    def test_ac2_template_exported_from_models_init(self) -> None:
        """[P0] Given core.models, When import Template, Then re-export 존재."""
        from core.models import Template

        assert Template is not None

    def test_ac2_models_init_all_contains_template(self) -> None:
        """[P0] Given core.models.__all__, When 확인, Then 'Template' 포함."""
        import core.models

        assert hasattr(core.models, "__all__")
        assert "Template" in core.models.__all__

    def test_ac2_template_name_max_length_255(self) -> None:
        """[P2] Given Template.name 컬럼, When 길이 확인, Then 최대 255."""
        from core.models.template import Template

        col = Template.__table__.columns["name"]
        assert col.type.length == 255

    def test_ac2_template_agent_type_max_length_100(self) -> None:
        """[P2] Given Template.agent_type 컬럼, When 길이 확인, Then 최대 100."""
        from core.models.template import Template

        col = Template.__table__.columns["agent_type"]
        assert col.type.length == 100

    def test_ac2_template_category_max_length_100(self) -> None:
        """[P2] Given Template.category 컬럼, When 길이 확인, Then 최대 100."""
        from core.models.template import Template

        col = Template.__table__.columns["category"]
        assert col.type.length == 100
