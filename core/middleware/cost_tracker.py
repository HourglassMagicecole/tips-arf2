"""LLM API 비용 추적 미들웨어.

LLMCostTracker 클래스로 LLM API 호출 비용을 추적한다 (ADR-008).
모델별 토큰 비용 테이블 기반 비용 추정, DB 저장, 비용 상한 검사를 수행한다.

사용법:
    tracker = LLMCostTracker(session_factory=get_session_factory())
    record = await tracker.track_call(
        module="m1", operation="generate", provider="openai",
        model="gpt-4o", input_tokens=1000, output_tokens=500,
    )
    await tracker.check_budget(pipeline_run_id=run_id, limit_usd=50.0)
"""

from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from core.exceptions import CostLimitExceededError
from core.logging import get_logger
from core.models.cost import LLMCostRecord

logger = get_logger(__name__)


class LLMCostTracker:
    """LLM API 호출 비용을 추적하고 상한을 검사한다.

    생성자에 async_sessionmaker를 주입받아 DB에 비용 기록을 저장한다.
    모델별 토큰 비용 테이블(COST_PER_1K_TOKENS)로 비용을 추정하고,
    미등록 모델은 기본 비용(_DEFAULT_COST)으로 처리한다.
    """

    COST_PER_1K_TOKENS: dict[str, dict[str, float]] = {
        # OpenAI
        "gpt-4o": {"input": 0.0025, "output": 0.01},
        "gpt-4o-mini": {"input": 0.00015, "output": 0.0006},
        # Anthropic
        "claude-3-5-sonnet": {"input": 0.003, "output": 0.015},
        "claude-3-haiku": {"input": 0.001, "output": 0.005},
    }

    _DEFAULT_COST: dict[str, float] = {"input": 0.003, "output": 0.015}

    def __init__(
        self, session_factory: async_sessionmaker[AsyncSession]
    ) -> None:
        """LLMCostTracker를 초기화한다.

        Args:
            session_factory: 비동기 DB 세션 팩토리.
        """
        self._session_factory = session_factory

    def _estimate_cost(
        self, model: str, input_tokens: int, output_tokens: int
    ) -> float:
        """모델별 토큰 비용 테이블 기반으로 비용을 추정한다.

        등록된 모델은 COST_PER_1K_TOKENS에서 비용률을 조회하고,
        미등록 모델은 _DEFAULT_COST를 사용한다.

        Args:
            model: LLM 모델명.
            input_tokens: 입력 토큰 수.
            output_tokens: 출력 토큰 수.

        Returns:
            추정 비용 (USD, 소수점 6자리).
        """
        rates = self.COST_PER_1K_TOKENS.get(model, self._DEFAULT_COST)
        input_cost = (input_tokens / 1000) * rates["input"]
        output_cost = (output_tokens / 1000) * rates["output"]
        return round(input_cost + output_cost, 6)

    async def track_call(
        self,
        module: str,
        operation: str,
        provider: str,
        model: str,
        input_tokens: int,
        output_tokens: int,
        pipeline_run_id: UUID | None = None,
    ) -> LLMCostRecord:
        """LLM API 호출 비용을 기록한다.

        비용을 추정하고 DB에 저장한 후 structlog 이벤트를 출력한다.

        Args:
            module: 호출 모듈명 (m1, m2, m3 등).
            operation: 수행 작업명.
            provider: LLM 제공자 (openai, anthropic 등).
            model: LLM 모델명.
            input_tokens: 입력 토큰 수.
            output_tokens: 출력 토큰 수.
            pipeline_run_id: 파이프라인 실행 ID (선택).

        Returns:
            저장된 LLMCostRecord 인스턴스.
        """
        cost = self._estimate_cost(model, input_tokens, output_tokens)
        record = LLMCostRecord(
            module=module,
            operation=operation,
            provider=provider,
            model=model,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            estimated_cost_usd=cost,
            pipeline_run_id=pipeline_run_id,
        )
        await self._save_record(record)
        logger.info(
            "llm_api_call",
            module=module,
            operation=operation,
            model=model,
            tokens=input_tokens + output_tokens,
            cost_usd=cost,
        )
        return record

    async def check_budget(
        self, pipeline_run_id: UUID, limit_usd: float
    ) -> bool:
        """파이프라인의 누적 비용이 상한을 초과하는지 검사한다.

        Args:
            pipeline_run_id: 파이프라인 실행 ID.
            limit_usd: 비용 상한 (USD).

        Returns:
            True (상한 미초과 시).

        Raises:
            CostLimitExceededError: 누적 비용이 상한 이상일 때.
        """
        total = await self._get_total_cost(pipeline_run_id)
        if total >= limit_usd:
            raise CostLimitExceededError(
                message=f"LLM 비용 상한 초과: ${total:.2f} / ${limit_usd:.2f}",
                error_code="COST_LIMIT_EXCEEDED",
                details={"total_cost": total, "limit": limit_usd},
            )
        return True

    async def _save_record(self, record: LLMCostRecord) -> None:
        """LLMCostRecord를 DB에 저장한다.

        Args:
            record: 저장할 LLMCostRecord 인스턴스.
        """
        async with self._session_factory() as session:
            session.add(record)
            await session.commit()

    async def _get_total_cost(self, pipeline_run_id: UUID) -> float:
        """파이프라인의 누적 비용을 DB에서 조회한다.

        Args:
            pipeline_run_id: 파이프라인 실행 ID.

        Returns:
            누적 비용 (USD). 레코드가 없으면 0.0.
        """
        async with self._session_factory() as session:
            result = await session.execute(
                select(
                    func.coalesce(
                        func.sum(LLMCostRecord.estimated_cost_usd), 0.0
                    )
                ).where(LLMCostRecord.pipeline_run_id == pipeline_run_id)
            )
            return float(result.scalar_one())
