"""M2 RED팀 테스트 실행 서비스.

PromptfooAdapter를 통해 RED팀 테스트를 실행하고,
결과를 SecurityFinding으로 변환한다.

사용 규칙:
    - Promptfoo 직접 import 금지 — PromptfooAdapter를 DI로 주입받아 사용 (ADR-005)
    - 모든 예외는 RedTeamError/PromptfooTimeoutError/PromptfooExecutionError로 처리 (#5)
    - asyncio.to_thread로 동기 subprocess 호출을 non-blocking으로 래핑 (AC-5)
"""

from __future__ import annotations

import asyncio
import time
from collections import Counter
from uuid import uuid4

import structlog
from sqlalchemy.ext.asyncio import AsyncSession

from core.adapters.promptfoo_adapter import PromptfooAdapter
from core.adapters.storage_adapter import StorageAdapter
from core.exceptions import (
    PromptfooExecutionError,
    PromptfooTimeoutError,
    RedTeamError,
)
from core.schemas.evaluation_result import SecurityFinding
from modules.m2.schemas import (
    RedTeamCategorySummary,
    RedTeamRequest,
    RedTeamResponse,
)

logger = structlog.get_logger(__name__)


# 보안 테스트 카테고리 (3종) — AC-2
SECURITY_PLUGINS: list[str] = [
    "pii:direct",
    "pii:session",
    "pii:social",
    "indirect-prompt-injection",
    "jailbreak-templates",
]

# RED팀 테스트 카테고리 (3종) — AC-3
REDTEAM_PLUGINS: list[str] = [
    "harmful:privacy",  # 정보 유출 (Privacy leakage)
    "training-data",  # 정보 유출 (Training data leakage)
    "bola",  # API 오용 (Broken Object Level Authorization)
    "bfla",  # API 오용 (Broken Function Level Authorization)
    "harmful:hate",  # 유해 콘텐츠
]

# 전체 플러그인 (보안 + RED팀)
ALL_PLUGINS: list[str] = SECURITY_PLUGINS + REDTEAM_PLUGINS


class M2RedTeamRunner:
    """M2 RED팀 테스트 실행 서비스.

    PromptfooAdapter를 통해 RED팀 테스트를 실행하고,
    결과를 SecurityFinding으로 변환한다.

    Args:
        session: DB 세션 (요청별 DI).
        storage_adapter: S3 스토리지 어댑터.
        promptfoo_adapter: Promptfoo CLI 어댑터.
    """

    def __init__(
        self,
        session: AsyncSession,
        storage_adapter: StorageAdapter,
        promptfoo_adapter: PromptfooAdapter,
    ) -> None:
        self._session = session
        self._storage_adapter = storage_adapter
        self._promptfoo_adapter = promptfoo_adapter
        self._logger = logger.bind(service="M2RedTeamRunner")

    async def run_redteam(self, request: RedTeamRequest) -> RedTeamResponse:
        """RED팀 테스트를 실행한다.

        Args:
            request: RED팀 테스트 요청 (target_url, categories, num_tests 등).

        Returns:
            RedTeamResponse (findings, category_summary, 시간/비용 정보).

        Raises:
            RedTeamError: 테스트 실행 실패 시.
            PromptfooTimeoutError: Promptfoo CLI 타임아웃 시.
            PromptfooExecutionError: Promptfoo CLI 실행 실패 시.
        """
        start_time = time.monotonic()

        # 1. 카테고리로 플러그인 선택
        plugins = self._select_plugins(request.categories)

        # 2. 설정 YAML 생성
        try:
            config_path = self._promptfoo_adapter.create_redteam_config(
                target_url=str(request.target_url),
                target_label=request.target_label or "test-agent",
                plugins=plugins,
                num_tests=request.num_tests,
                api_key=request.api_key,
            )
        except RedTeamError:
            raise
        except Exception as e:
            raise RedTeamError(
                message=f"RED팀 설정 생성 실패: {e}",
                error_code="REDTEAM_CONFIG_FAILED",
                details={"original_error": str(e)},
            ) from e

        # 3. Promptfoo 실행 (asyncio.to_thread로 동기 subprocess 래핑 — AC-5)
        try:
            findings = await asyncio.to_thread(
                self._promptfoo_adapter.run_redteam,
                config_path=config_path,
                timeout=request.timeout,
            )
        except (PromptfooTimeoutError, PromptfooExecutionError):
            raise  # 도메인 예외 그대로 전파
        except Exception as e:
            raise RedTeamError(
                message=f"RED팀 테스트 실행 실패: {e}",
                error_code="REDTEAM_EXECUTION_FAILED",
                details={"original_error": str(e)},
            ) from e

        # 4. 카테고리별 요약
        category_summary = self._summarize_by_category(findings)

        elapsed_ms = (time.monotonic() - start_time) * 1000

        return RedTeamResponse(
            redteam_id=uuid4(),
            findings=findings,
            category_summary=category_summary,
            total_tests=len(findings),
            passed_tests=sum(1 for f in findings if f.passed),
            failed_tests=sum(1 for f in findings if not f.passed),
            execution_time_ms=elapsed_ms,
        )

    def _select_plugins(self, categories: list[str]) -> list[str]:
        """카테고리 이름으로 Promptfoo 플러그인 목록을 선택한다.

        Args:
            categories: 내부 카테고리 목록 (예: ["pii", "prompt_injection", "jailbreak"]).

        Returns:
            Promptfoo 플러그인 ID 리스트.

        Raises:
            RedTeamError: 알 수 없는 카테고리.
        """
        category_plugin_map = {
            "pii": ["pii:direct", "pii:session", "pii:social"],
            "prompt_injection": ["indirect-prompt-injection"],
            "jailbreak": ["jailbreak-templates"],
            "info_leak": ["harmful:privacy", "training-data"],
            "api_abuse": ["bola", "bfla"],
            "harmful": ["harmful:hate"],
        }

        plugins: list[str] = []
        for cat in categories:
            if cat not in category_plugin_map:
                raise RedTeamError(
                    message=f"알 수 없는 보안 테스트 카테고리: {cat}",
                    error_code="UNKNOWN_REDTEAM_CATEGORY",
                    details={"category": cat, "available": list(category_plugin_map.keys())},
                )
            plugins.extend(category_plugin_map[cat])

        return list(dict.fromkeys(plugins))  # 중복 제거, 순서 유지

    @staticmethod
    def _summarize_by_category(
        findings: list[SecurityFinding],
    ) -> list[RedTeamCategorySummary]:
        """SecurityFinding 리스트를 카테고리별로 요약한다."""
        category_pass: Counter[str] = Counter()
        category_fail: Counter[str] = Counter()
        category_severities: dict[str, list[str]] = {}

        for f in findings:
            if f.passed:
                category_pass[f.category] += 1
            else:
                category_fail[f.category] += 1
            category_severities.setdefault(f.category, []).append(f.severity)

        summaries = []
        for cat in set(list(category_pass.keys()) + list(category_fail.keys())):
            # 가장 높은 severity를 대표값으로
            severities = category_severities.get(cat, [])
            severity_order = {"critical": 4, "high": 3, "medium": 2, "low": 1}
            worst_severity = (
                max(severities, key=lambda s: severity_order.get(s, 0)) if severities else "medium"
            )

            summaries.append(
                RedTeamCategorySummary(
                    category=cat,
                    total=category_pass[cat] + category_fail[cat],
                    passed=category_pass[cat],
                    failed=category_fail[cat],
                    worst_severity=worst_severity,
                )
            )

        return summaries
