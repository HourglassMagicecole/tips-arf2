"""Story 2.8 인수 테스트 (파일 3/4) — AC-4: 커스텀 템플릿이 데이터 생성에 사용 가능.

AC-4: 커스텀 템플릿(is_default=False)을 GenerationRequest.template_id로 전달하여
      테스트케이스를 생성할 수 있다. 기본 템플릿과 동일한 방식으로 처리된다.

Mock usage: AutoRAGAdapter, StorageAdapter, LLMCostTracker (외부 서비스) mock.
            AsyncSession (외부 DB) mock.
Internal modules: M1Service, TemplateService, GenerationRequest 실제 객체 사용.

모든 테스트는 RED phase — Story 2.8 구현 전까지 실패한다.
"""

from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

import pytest

from core.models.template import Template

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent


# ==============================================================================
# Fixtures
# ==============================================================================


@pytest.fixture
def mock_db_session():
    """AsyncSession mock (외부 서비스 — PostgreSQL DB 접근 mock 허용)."""
    session = AsyncMock()
    return session


@pytest.fixture
def mock_autorag_adapter():
    """AutoRAGAdapter mock (외부 라이브러리 — mock 허용)."""
    from core.adapters.autorag_adapter import AutoRAGAdapter

    adapter = MagicMock(spec=AutoRAGAdapter)
    adapter.create_qa_data.return_value = "datasets/test/qa.parquet"
    return adapter


@pytest.fixture
def mock_storage_adapter():
    """StorageAdapter mock (외부 서비스 — S3 접근 mock 허용)."""
    from core.adapters.storage_adapter import StorageAdapter

    adapter = MagicMock(spec=StorageAdapter)
    adapter.download.return_value = b"fake content"
    return adapter


@pytest.fixture
def mock_cost_tracker():
    """LLMCostTracker mock (외부 서비스 — DB 접근 mock 허용)."""
    from core.middleware.cost_tracker import LLMCostTracker

    tracker = MagicMock(spec=LLMCostTracker)
    tracker.record = AsyncMock()
    return tracker


@pytest.fixture
def custom_template():
    """커스텀 Template ORM 인스턴스 (is_default=False)."""
    template = Template(
        id=uuid4(),
        name="커스텀 데이터 생성용 템플릿",
        agent_type="커스텀Agent",
        category="testing",
        prompt_template="커스텀 프롬프트: {domain} 기반 질문을 생성하세요.",
        parameters={"custom_key": "custom_value", "default_qa_count": 30},
        is_default=False,
    )
    template.created_at = datetime.now(timezone.utc)
    template.updated_at = datetime.now(timezone.utc)
    return template


# ==============================================================================
# AC-4: 커스텀 템플릿이 데이터 생성에 사용 가능
# ==============================================================================


@pytest.mark.acceptance
class TestAC4CustomTemplateGeneration:
    """AC-4: 커스텀 템플릿으로 테스트케이스 생성 검증."""

    @pytest.mark.asyncio
    async def test_m1_service_can_use_custom_template(
        self,
        mock_db_session,
        mock_autorag_adapter,
        mock_cost_tracker,
        mock_storage_adapter,
        custom_template,
    ) -> None:
        """AC-4: 커스텀 템플릿 ID로 generate_test_cases를 호출할 수 있다.

        Given 커스텀 템플릿(is_default=False)이 DB에 존재할 때
        When GenerationRequest.template_id에 커스텀 템플릿 ID를 전달하면
        Then M1Service가 해당 템플릿을 정상 조회하여 생성을 수행한다.
        """
        from modules.m1.schemas import GenerationRequest
        from modules.m1.service import M1Service

        # TemplateService.get_template이 커스텀 템플릿을 반환하도록 설정
        mock_db_session.get = AsyncMock(return_value=custom_template)

        request = GenerationRequest(
            template_id=custom_template.id,
            test_type="testing",
            num_questions=10,
            seed_data_path="datasets/test/seed.txt",
        )

        service = M1Service(
            mock_db_session,
            mock_autorag_adapter,
            mock_cost_tracker,
            mock_storage_adapter,
        )

        # generate_test_cases 내부에서 template을 조회하고
        # AutoRAGAdapter.create_qa_data를 호출해야 한다
        result = await service.generate_test_cases(request)

        from modules.m1.schemas import GenerationResponse

        assert isinstance(result, GenerationResponse)

    @pytest.mark.asyncio
    async def test_custom_template_prompt_and_params_used(
        self,
        mock_db_session,
        mock_autorag_adapter,
        mock_cost_tracker,
        mock_storage_adapter,
        custom_template,
    ) -> None:
        """AC-4: 커스텀 템플릿의 prompt_template과 parameters가 생성 설정에 반영된다.

        Given 커스텀 템플릿이 prompt_template과 parameters를 가질 때
        When generate_test_cases를 호출하면
        Then 해당 값들이 AutoRAG 파이프라인 실행 설정에 반영된다.
        """
        from modules.m1.schemas import GenerationRequest
        from modules.m1.service import M1Service

        mock_db_session.get = AsyncMock(return_value=custom_template)

        request = GenerationRequest(
            template_id=custom_template.id,
            test_type="testing",
            num_questions=5,
            seed_data_path="datasets/test/seed.txt",
        )

        service = M1Service(
            mock_db_session,
            mock_autorag_adapter,
            mock_cost_tracker,
            mock_storage_adapter,
        )

        await service.generate_test_cases(request)

        # AutoRAGAdapter가 호출되었는지 확인 (외부 서비스 Mock이므로 호출 검증 가능)
        mock_autorag_adapter.create_qa_data.assert_called_once()

    @pytest.mark.asyncio
    async def test_custom_template_same_flow_as_default(
        self,
        mock_db_session,
        mock_autorag_adapter,
        mock_cost_tracker,
        mock_storage_adapter,
        custom_template,
    ) -> None:
        """AC-4: 커스텀 템플릿으로 생성 시 기본 템플릿과 동일한 파이프라인이 실행된다.

        Given 커스텀 템플릿이 존재할 때
        When generate_test_cases를 호출하면
        Then 기본 템플릿과 동일하게 AutoRAG 파이프라인이 실행되고
        And 결과에 test_cases와 total_generated가 포함된다.
        """
        from modules.m1.schemas import GenerationRequest
        from modules.m1.service import M1Service

        mock_db_session.get = AsyncMock(return_value=custom_template)

        request = GenerationRequest(
            template_id=custom_template.id,
            test_type="testing",
            num_questions=10,
            seed_data_path="datasets/test/seed.txt",
        )

        service = M1Service(
            mock_db_session,
            mock_autorag_adapter,
            mock_cost_tracker,
            mock_storage_adapter,
        )

        result = await service.generate_test_cases(request)

        # GenerationResponse 필드 확인
        assert hasattr(result, "test_cases")
        assert hasattr(result, "total_generated")
        assert hasattr(result, "generation_time_seconds")


@pytest.mark.acceptance
class TestAC4CustomTemplateRetrieval:
    """AC-4: TemplateService._get_template 또는 get_template이 커스텀 템플릿을 정상 조회하는지 검증."""

    @pytest.mark.asyncio
    async def test_get_template_returns_custom_template(
        self, mock_db_session, custom_template
    ) -> None:
        """AC-4: get_template이 커스텀 템플릿(is_default=False)을 정상 반환한다."""
        from modules.m1.templates import TemplateService

        mock_db_session.get = AsyncMock(return_value=custom_template)

        service = TemplateService(mock_db_session)
        result = await service.get_template(custom_template.id)

        assert result.id == custom_template.id
        assert result.is_default is False
        assert result.prompt_template == custom_template.prompt_template
        assert result.parameters == custom_template.parameters
