"""LLMCostTracker 단위 테스트.

비용 추정(_estimate_cost), 호출 추적(track_call), 예산 검사(check_budget),
DI 배선을 검증한다.

Mock 허용 범위:
- DB 세션 (AsyncSession): 허용 (외부 서비스)
- async_sessionmaker: 허용 (외부 서비스)
- structlog 로거: 허용 (로그 출력 검증용)
- LLMCostTracker 내부 메서드: 금지 (내부 모듈)
- LLMCostRecord ORM: 금지 (내부 모듈)
"""

from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

import pytest
from sqlalchemy.ext.asyncio import async_sessionmaker

from core.exceptions import CostLimitExceededError
from core.middleware.cost_tracker import LLMCostTracker
from core.models.cost import LLMCostRecord


class TestEstimateCost:
    """_estimate_cost 비용 추정 테스트."""

    def setup_method(self) -> None:
        """테스트 픽스처: mock session_factory로 LLMCostTracker 생성."""
        self.mock_factory = MagicMock(spec=async_sessionmaker)
        self.tracker = LLMCostTracker(session_factory=self.mock_factory)

    def test_gpt_4o_cost_calculation(self) -> None:
        """gpt-4o 모델의 비용 계산 정확성 검증."""
        # gpt-4o: input=0.0025/1K, output=0.01/1K
        # 1000 input + 500 output = (1000/1000)*0.0025 + (500/1000)*0.01 = 0.0025 + 0.005 = 0.0075
        cost = self.tracker._estimate_cost("gpt-4o", 1000, 500)
        assert cost == 0.0075

    def test_gpt_4o_mini_cost_calculation(self) -> None:
        """gpt-4o-mini 모델의 비용 계산 정확성 검증."""
        # gpt-4o-mini: input=0.00015/1K, output=0.0006/1K
        # 2000 input + 1000 output = (2000/1000)*0.00015 + (1000/1000)*0.0006 = 0.0003 + 0.0006 = 0.0009
        cost = self.tracker._estimate_cost("gpt-4o-mini", 2000, 1000)
        assert cost == 0.0009

    def test_claude_3_5_sonnet_cost_calculation(self) -> None:
        """claude-3-5-sonnet 모델의 비용 계산 정확성 검증."""
        # claude-3-5-sonnet: input=0.003/1K, output=0.015/1K
        # 1000 input + 500 output = (1000/1000)*0.003 + (500/1000)*0.015 = 0.003 + 0.0075 = 0.0105
        cost = self.tracker._estimate_cost("claude-3-5-sonnet", 1000, 500)
        assert cost == 0.0105

    def test_claude_3_haiku_cost_calculation(self) -> None:
        """claude-3-haiku 모델의 비용 계산 정확성 검증."""
        # claude-3-haiku: input=0.001/1K, output=0.005/1K
        # 1000 input + 1000 output = 0.001 + 0.005 = 0.006
        cost = self.tracker._estimate_cost("claude-3-haiku", 1000, 1000)
        assert cost == 0.006

    def test_unregistered_model_uses_default_cost(self) -> None:
        """미등록 모델은 기본 비용(fallback)으로 계산 검증."""
        # _DEFAULT_COST: input=0.003/1K, output=0.015/1K
        # 1000 input + 500 output = 0.003 + 0.0075 = 0.0105
        cost = self.tracker._estimate_cost("unknown-model-v1", 1000, 500)
        assert cost == 0.0105

    def test_zero_tokens_returns_zero_cost(self) -> None:
        """input_tokens=0, output_tokens=0일 때 비용 0 검증."""
        cost = self.tracker._estimate_cost("gpt-4o", 0, 0)
        assert cost == 0.0

    def test_cost_rounded_to_six_decimals(self) -> None:
        """비용이 소수점 6자리로 반올림되는지 검증."""
        cost = self.tracker._estimate_cost("gpt-4o", 1, 1)
        # (1/1000)*0.0025 + (1/1000)*0.01 = 0.0000025 + 0.00001 = 0.0000125
        assert cost == 0.000013  # round(0.0000125, 6) = 0.000013


class TestTrackCall:
    """track_call 호출 추적 테스트."""

    def setup_method(self) -> None:
        """테스트 픽스처: mock DB 세션으로 LLMCostTracker 생성."""
        self.mock_session = AsyncMock()
        # SQLAlchemy session.add()는 동기 메서드이므로 MagicMock으로 교체
        self.mock_session.add = MagicMock()
        self.mock_factory = MagicMock(spec=async_sessionmaker)
        # async context manager 동작 설정
        self.mock_factory.return_value.__aenter__ = AsyncMock(return_value=self.mock_session)
        self.mock_factory.return_value.__aexit__ = AsyncMock(return_value=None)
        self.tracker = LLMCostTracker(session_factory=self.mock_factory)

    @pytest.mark.asyncio
    async def test_track_call_returns_llm_cost_record(self) -> None:
        """track_call이 LLMCostRecord 인스턴스를 반환하는지 검증."""
        record = await self.tracker.track_call(
            module="m1",
            operation="generate",
            provider="openai",
            model="gpt-4o",
            input_tokens=1000,
            output_tokens=500,
        )
        assert isinstance(record, LLMCostRecord)

    @pytest.mark.asyncio
    async def test_track_call_record_has_correct_fields(self) -> None:
        """track_call이 반환한 record에 올바른 필드값이 있는지 검증."""
        record = await self.tracker.track_call(
            module="m2",
            operation="evaluate",
            provider="anthropic",
            model="claude-3-5-sonnet",
            input_tokens=2000,
            output_tokens=1000,
        )
        assert record.module == "m2"
        assert record.operation == "evaluate"
        assert record.provider == "anthropic"
        assert record.model == "claude-3-5-sonnet"
        assert record.input_tokens == 2000
        assert record.output_tokens == 1000

    @pytest.mark.asyncio
    async def test_track_call_calculates_estimated_cost(self) -> None:
        """track_call이 비용을 올바르게 계산하는지 검증."""
        record = await self.tracker.track_call(
            module="m1",
            operation="generate",
            provider="openai",
            model="gpt-4o",
            input_tokens=1000,
            output_tokens=500,
        )
        assert record.estimated_cost_usd == 0.0075

    @pytest.mark.asyncio
    async def test_track_call_saves_to_db(self) -> None:
        """track_call이 DB에 저장하는지 검증 (session.add + commit)."""
        await self.tracker.track_call(
            module="m1",
            operation="generate",
            provider="openai",
            model="gpt-4o",
            input_tokens=1000,
            output_tokens=500,
        )
        self.mock_session.add.assert_called_once()
        self.mock_session.commit.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_track_call_logs_llm_api_call_event(self) -> None:
        """track_call이 structlog llm_api_call 이벤트를 출력하는지 검증."""
        with patch("core.middleware.cost_tracker.logger") as mock_logger:
            await self.tracker.track_call(
                module="m1",
                operation="generate",
                provider="openai",
                model="gpt-4o",
                input_tokens=1000,
                output_tokens=500,
            )
            mock_logger.info.assert_called_once_with(
                "llm_api_call",
                module="m1",
                operation="generate",
                model="gpt-4o",
                tokens=1500,
                cost_usd=0.0075,
            )

    @pytest.mark.asyncio
    async def test_track_call_pipeline_run_id_none_allowed(self) -> None:
        """pipeline_run_id=None이 허용되는지 검증."""
        record = await self.tracker.track_call(
            module="m1",
            operation="generate",
            provider="openai",
            model="gpt-4o",
            input_tokens=100,
            output_tokens=50,
        )
        assert record.pipeline_run_id is None

    @pytest.mark.asyncio
    async def test_track_call_pipeline_run_id_included(self) -> None:
        """pipeline_run_id 지정 시 레코드에 포함되는지 검증."""
        run_id = uuid4()
        record = await self.tracker.track_call(
            module="m1",
            operation="generate",
            provider="openai",
            model="gpt-4o",
            input_tokens=100,
            output_tokens=50,
            pipeline_run_id=run_id,
        )
        assert record.pipeline_run_id == run_id


class TestCheckBudget:
    """check_budget 예산 검사 테스트."""

    def setup_method(self) -> None:
        """테스트 픽스처: mock DB 세션으로 LLMCostTracker 생성."""
        self.mock_session = AsyncMock()
        self.mock_factory = MagicMock(spec=async_sessionmaker)
        self.mock_factory.return_value.__aenter__ = AsyncMock(return_value=self.mock_session)
        self.mock_factory.return_value.__aexit__ = AsyncMock(return_value=None)
        self.tracker = LLMCostTracker(session_factory=self.mock_factory)

    @pytest.mark.asyncio
    async def test_check_budget_under_limit_returns_true(self) -> None:
        """누적 비용 < limit일 때 True 반환 검증."""
        mock_result = MagicMock()
        mock_result.scalar_one.return_value = 10.0
        self.mock_session.execute = AsyncMock(return_value=mock_result)

        result = await self.tracker.check_budget(pipeline_run_id=uuid4(), limit_usd=50.0)
        assert result is True

    @pytest.mark.asyncio
    async def test_check_budget_over_limit_raises_error(self) -> None:
        """누적 비용 >= limit일 때 CostLimitExceededError 발생 검증."""
        mock_result = MagicMock()
        mock_result.scalar_one.return_value = 55.0
        self.mock_session.execute = AsyncMock(return_value=mock_result)

        with pytest.raises(CostLimitExceededError):
            await self.tracker.check_budget(pipeline_run_id=uuid4(), limit_usd=50.0)

    @pytest.mark.asyncio
    async def test_check_budget_equal_limit_raises_error(self) -> None:
        """누적 비용 == limit일 때 CostLimitExceededError 발생 검증."""
        mock_result = MagicMock()
        mock_result.scalar_one.return_value = 50.0
        self.mock_session.execute = AsyncMock(return_value=mock_result)

        with pytest.raises(CostLimitExceededError):
            await self.tracker.check_budget(pipeline_run_id=uuid4(), limit_usd=50.0)

    @pytest.mark.asyncio
    async def test_check_budget_error_code(self) -> None:
        """예외의 error_code가 'COST_LIMIT_EXCEEDED'인지 검증."""
        mock_result = MagicMock()
        mock_result.scalar_one.return_value = 55.0
        self.mock_session.execute = AsyncMock(return_value=mock_result)

        with pytest.raises(CostLimitExceededError) as exc_info:
            await self.tracker.check_budget(pipeline_run_id=uuid4(), limit_usd=50.0)
        assert exc_info.value.error_code == "COST_LIMIT_EXCEEDED"

    @pytest.mark.asyncio
    async def test_check_budget_error_details(self) -> None:
        """예외의 details에 total_cost와 limit가 포함되는지 검증."""
        mock_result = MagicMock()
        mock_result.scalar_one.return_value = 55.0
        self.mock_session.execute = AsyncMock(return_value=mock_result)

        with pytest.raises(CostLimitExceededError) as exc_info:
            await self.tracker.check_budget(pipeline_run_id=uuid4(), limit_usd=50.0)
        assert exc_info.value.details["total_cost"] == 55.0
        assert exc_info.value.details["limit"] == 50.0

    @pytest.mark.asyncio
    async def test_check_budget_no_records_returns_true(self) -> None:
        """pipeline_run_id에 레코드가 없을 때 누적 비용 0, True 반환 검증."""
        mock_result = MagicMock()
        mock_result.scalar_one.return_value = 0.0
        self.mock_session.execute = AsyncMock(return_value=mock_result)

        result = await self.tracker.check_budget(pipeline_run_id=uuid4(), limit_usd=50.0)
        assert result is True


class TestDIWiring:
    """DI 배선 검증 테스트."""

    def test_cost_tracker_accepts_session_factory(self) -> None:
        """LLMCostTracker가 session_factory를 주입받아 생성되는지 검증."""
        mock_factory = MagicMock(spec=async_sessionmaker)
        tracker = LLMCostTracker(session_factory=mock_factory)
        assert tracker._session_factory is mock_factory

    def test_cost_tracker_session_factory_stored(self) -> None:
        """LLMCostTracker._session_factory에 팩토리가 저장되는지 검증."""
        mock_factory = MagicMock(spec=async_sessionmaker)
        tracker = LLMCostTracker(session_factory=mock_factory)
        assert tracker._session_factory is not None
