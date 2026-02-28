"""M1 스키마 단위 테스트.

TemplateResponse, TemplateListResponse 생성, ORM 변환, 필수 필드 검증.
Mock 사용: 없음 (내부 Pydantic 스키마 검증).
"""

from datetime import datetime, timezone
from uuid import uuid4

import pytest
from pydantic import ValidationError

from core.models.template import Template
from modules.m1.schemas import TemplateListResponse, TemplateResponse


class TestTemplateResponse:
    """TemplateResponse Pydantic 모델 검증."""

    def test_create_template_response(self) -> None:
        """모든 필드로 TemplateResponse를 생성할 수 있다."""
        now = datetime.now(timezone.utc)
        resp = TemplateResponse(
            id=uuid4(),
            name="역량진단 - 기능 검증",
            agent_type="역량진단",
            category="testing",
            prompt_template="프롬프트 내용",
            parameters={"default_qa_count": 50},
            is_default=True,
            created_at=now,
            updated_at=now,
        )
        assert resp.name == "역량진단 - 기능 검증"
        assert resp.agent_type == "역량진단"
        assert resp.category == "testing"

    def test_from_orm_instance(self) -> None:
        """Template ORM 인스턴스에서 model_validate로 변환 가능하다."""
        now = datetime.now(timezone.utc)
        template = Template(
            id=uuid4(),
            name="테스트 템플릿",
            agent_type="상담",
            category="training",
            prompt_template="상담 학습 프롬프트",
            parameters={"default_qa_count": 30},
            is_default=True,
        )
        template.created_at = now
        template.updated_at = now

        resp = TemplateResponse.model_validate(template)
        assert resp.name == "테스트 템플릿"
        assert resp.agent_type == "상담"
        assert resp.category == "training"
        assert resp.parameters == {"default_qa_count": 30}

    def test_missing_required_field_raises_error(self) -> None:
        """필수 필드 누락 시 ValidationError가 발생한다."""
        with pytest.raises(ValidationError):
            TemplateResponse(
                id=uuid4(),
                name="테스트",
                # agent_type 누락
                category="testing",
                prompt_template="내용",
                parameters={},
                is_default=True,
                created_at=datetime.now(timezone.utc),
                updated_at=datetime.now(timezone.utc),
            )

    def test_parameters_nullable(self) -> None:
        """parameters가 None일 수 있다."""
        now = datetime.now(timezone.utc)
        resp = TemplateResponse(
            id=uuid4(),
            name="테스트",
            agent_type="역량진단",
            category="testing",
            prompt_template="내용",
            parameters=None,
            is_default=False,
            created_at=now,
            updated_at=now,
        )
        assert resp.parameters is None

    def test_has_from_attributes_config(self) -> None:
        """from_attributes=True가 설정되어 있다."""
        assert TemplateResponse.model_config.get("from_attributes") is True


class TestTemplateListResponse:
    """TemplateListResponse Pydantic 모델 검증."""

    def test_create_template_list_response(self) -> None:
        """templates 리스트와 total로 인스턴스를 생성할 수 있다."""
        now = datetime.now(timezone.utc)
        tmpl = TemplateResponse(
            id=uuid4(),
            name="테스트",
            agent_type="역량진단",
            category="testing",
            prompt_template="내용",
            parameters={},
            is_default=True,
            created_at=now,
            updated_at=now,
        )
        list_resp = TemplateListResponse(templates=[tmpl], total=1)
        assert list_resp.total == 1
        assert len(list_resp.templates) == 1

    def test_empty_list(self) -> None:
        """빈 templates 리스트도 허용된다."""
        list_resp = TemplateListResponse(templates=[], total=0)
        assert list_resp.total == 0
        assert list_resp.templates == []
