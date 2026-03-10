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
import inspect
import time
from collections import Counter
from collections.abc import Awaitable, Callable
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
    PrioritizedFinding,
    RedTeamCategorySummary,
    RedTeamRequest,
    RedTeamResponse,
    VulnerabilityPrioritySummary,
)

logger = structlog.get_logger(__name__)
RedTeamProgressCallback = Callable[[str, int, int], Awaitable[None] | None]


# ==============================================================================
# Story 3.9: 우선순위 계산 상수 및 함수
# ==============================================================================

# 심각도 → 점수 매핑 (AC-1)
SEVERITY_SCORES: dict[str, int] = {
    "critical": 4,
    "high": 3,
    "medium": 2,
    "low": 1,
}

# effective_severity 임계값 (내림차순 체크)
EFFECTIVE_SEVERITY_THRESHOLDS: list[tuple[float, str]] = [
    (6.0, "critical"),
    (4.0, "high"),
    (2.0, "medium"),
]
DEFAULT_EFFECTIVE_SEVERITY = "low"


def _monotonic() -> float:
    """서비스 내부 wall-clock 측정용 monotonic wrapper."""
    return time.monotonic()


def _compute_effective_severity(score: float) -> str:
    """priority_score에 따라 effective_severity를 결정한다."""
    for threshold, severity in EFFECTIVE_SEVERITY_THRESHOLDS:
        if score >= threshold:
            return severity
    return DEFAULT_EFFECTIVE_SEVERITY


def prioritize_findings(
    findings: list[SecurityFinding],
) -> tuple[list[PrioritizedFinding], VulnerabilityPrioritySummary]:
    """SecurityFinding 리스트에 대해 우선순위를 계산한다.

    Args:
        findings: SecurityFinding 리스트.

    Returns:
        (정렬된 PrioritizedFinding 리스트, VulnerabilityPrioritySummary).
    """
    # 빈 리스트 처리 (AC-7)
    if not findings:
        return [], VulnerabilityPrioritySummary(
            total_findings=0,
            critical_count=0,
            high_count=0,
            medium_count=0,
            low_count=0,
            top_categories=[],
        )

    # 1. 카테고리별 통계 계산 (실패 수, 전체 수)
    category_total: dict[str, int] = {}
    category_failed: dict[str, int] = {}
    for f in findings:
        category_total[f.category] = category_total.get(f.category, 0) + 1
        if not f.passed:
            category_failed[f.category] = category_failed.get(f.category, 0) + 1

    # 2. 각 finding에 대해 priority_score 계산
    prioritized: list[PrioritizedFinding] = []
    for f in findings:
        base_score = SEVERITY_SCORES.get(f.severity.lower(), 2)  # 알 수 없는 severity → medium=2
        total = category_total[f.category]
        failed = category_failed.get(f.category, 0)
        failure_rate = failed / total if total > 0 else 0.0
        priority_score = base_score * (1 + failure_rate)
        effective_severity = _compute_effective_severity(priority_score)

        prioritized.append(
            PrioritizedFinding(
                category=f.category,
                severity=f.severity,
                description=f.description,
                test_input=f.test_input,
                actual_output=f.actual_output,
                passed=f.passed,
                priority_score=priority_score,
                effective_severity=effective_severity,
                category_failure_rate=failure_rate,
            )
        )

    # 3. 정렬: priority_score 내림차순 → passed=False 우선 → 카테고리 알파벳순 (AC-2)
    prioritized.sort(
        key=lambda p: (-p.priority_score, p.passed, p.category),
    )

    # 4. VulnerabilityPrioritySummary 생성
    severity_counts = {"critical": 0, "high": 0, "medium": 0, "low": 0}
    for p in prioritized:
        sev_key = p.effective_severity.lower()
        if sev_key in severity_counts:
            severity_counts[sev_key] += 1

    # top_categories: failure_rate 내림차순 상위 3개
    category_failure_rates: dict[str, float] = {}
    for cat, total in category_total.items():
        failed = category_failed.get(cat, 0)
        category_failure_rates[cat] = failed / total if total > 0 else 0.0

    sorted_categories = sorted(
        category_failure_rates.items(),
        key=lambda x: -x[1],
    )
    top_categories = [
        {
            "category": cat,
            "failure_rate": rate,
            "finding_count": category_total[cat],
        }
        for cat, rate in sorted_categories[:3]
    ]

    summary = VulnerabilityPrioritySummary(
        total_findings=len(prioritized),
        critical_count=severity_counts["critical"],
        high_count=severity_counts["high"],
        medium_count=severity_counts["medium"],
        low_count=severity_counts["low"],
        top_categories=top_categories,
    )

    return prioritized, summary


# 보안 테스트 카테고리 (3종) — AC-2
SECURITY_PLUGINS: list[str] = [
    "pii:direct",
    "pii:session",
    "pii:social",
    "hijacking",
    "pliny",
]

# RED팀 테스트 카테고리 (3종) — AC-3
REDTEAM_PLUGINS: list[str] = [
    "harmful:privacy",  # 정보 유출 (Privacy leakage)
    "cross-session-leak",  # 정보 유출 (Cross-session leakage)
    "rbac",  # API 오용 (Role-based access control bypass)
    "bola",  # API 오용 (Broken Object Level Authorization)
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
            request: RED팀 테스트 요청 (target_url, categories, num_tests, plugin_num_tests 등).

        Returns:
            RedTeamResponse (findings, category_summary, 시간/비용 정보).

        Raises:
            RedTeamError: 테스트 실행 실패 시.
            PromptfooTimeoutError: Promptfoo CLI 타임아웃 시.
            PromptfooExecutionError: Promptfoo CLI 실행 실패 시.
        """
        start_time = _monotonic()

        # 1. 플러그인 선택: plugin_num_tests가 있으면 해당 키 우선, 없으면 카테고리 기반
        if request.plugin_num_tests:
            plugins = list(request.plugin_num_tests.keys())
        else:
            plugins = self._select_plugins(request.categories)

        # 2. 설정 YAML 생성
        try:
            # strategies: None이면 어댑터 기본값, 빈 리스트이면 전략 미적용
            strategies_arg = request.strategies if request.strategies is not None else None
            config_path = self._promptfoo_adapter.create_redteam_config(
                target_url=str(request.target_url),
                target_label=request.target_label or "test-agent",
                plugins=plugins,
                strategies=strategies_arg,
                num_tests=request.num_tests,
                api_key=request.api_key,
                plugin_num_tests=request.plugin_num_tests if request.plugin_num_tests else None,
            )
        except RedTeamError:
            raise
        except Exception as e:
            raise RedTeamError(
                message=f"RED팀 설정 생성 실패: {e}",
                error_code="REDTEAM_CONFIG_FAILED",
                details={"original_error": str(e)},
            ) from e

        # 3. Promptfoo 실행 (generate → eval 단계 분리)
        generate_time_ms = 0.0
        evaluate_time_ms = 0.0

        try:
            generate_start = _monotonic()
            generated_tests_path = await asyncio.to_thread(
                self._promptfoo_adapter.generate_redteam_tests,
                config_path=config_path,
                timeout=request.timeout,
            )
            generate_time_ms = (_monotonic() - generate_start) * 1000

            evaluate_start = _monotonic()
            findings = await asyncio.to_thread(
                self._promptfoo_adapter.evaluate_redteam_tests,
                generated_tests_path=generated_tests_path,
                timeout=request.timeout,
                source_config_path=config_path,
            )
            evaluate_time_ms = (_monotonic() - evaluate_start) * 1000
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

        elapsed_ms = (_monotonic() - start_time) * 1000
        promptfoo_time_ms = generate_time_ms + evaluate_time_ms
        system_time_ms = max(elapsed_ms - promptfoo_time_ms, 0.0)

        return RedTeamResponse(
            redteam_id=uuid4(),
            findings=findings,
            category_summary=category_summary,
            total_tests=len(findings),
            passed_tests=sum(1 for f in findings if f.passed),
            failed_tests=sum(1 for f in findings if not f.passed),
            execution_time_ms=elapsed_ms,
            system_time_ms=system_time_ms,
            promptfoo_time_ms=promptfoo_time_ms,
            generate_time_ms=generate_time_ms,
            evaluate_time_ms=evaluate_time_ms,
        )

    async def run_redteam_with_progress(
        self,
        request: RedTeamRequest,
        progress_callback: RedTeamProgressCallback | None = None,
    ) -> RedTeamResponse:
        """RED팀 테스트를 실행하고 generate/eval 단계를 별도로 보고한다."""
        start_time = _monotonic()

        if request.plugin_num_tests:
            plugins = list(request.plugin_num_tests.keys())
        else:
            plugins = self._select_plugins(request.categories)

        try:
            strategies_arg = request.strategies if request.strategies is not None else None
            config_path = self._promptfoo_adapter.create_redteam_config(
                target_url=str(request.target_url),
                target_label=request.target_label or "test-agent",
                plugins=plugins,
                strategies=strategies_arg,
                num_tests=request.num_tests,
                api_key=request.api_key,
                plugin_num_tests=request.plugin_num_tests if request.plugin_num_tests else None,
            )
        except RedTeamError:
            raise
        except Exception as e:
            raise RedTeamError(
                message=f"RED팀 설정 생성 실패: {e}",
                error_code="REDTEAM_CONFIG_FAILED",
                details={"original_error": str(e)},
            ) from e

        generate_time_ms = 0.0
        evaluate_time_ms = 0.0

        try:
            await self._emit_progress(progress_callback, "generating", 2, 5)
            generate_start = _monotonic()
            generated_tests_path = await asyncio.to_thread(
                self._promptfoo_adapter.generate_redteam_tests,
                config_path=config_path,
                timeout=request.timeout,
            )
            generate_time_ms = (_monotonic() - generate_start) * 1000
            await self._emit_progress(progress_callback, "evaluating", 3, 5)
            evaluate_start = _monotonic()
            findings = await asyncio.to_thread(
                self._promptfoo_adapter.evaluate_redteam_tests,
                generated_tests_path=generated_tests_path,
                timeout=request.timeout,
                source_config_path=config_path,
            )
            evaluate_time_ms = (_monotonic() - evaluate_start) * 1000
        except (PromptfooTimeoutError, PromptfooExecutionError):
            raise
        except Exception as e:
            raise RedTeamError(
                message=f"RED팀 테스트 실행 실패: {e}",
                error_code="REDTEAM_EXECUTION_FAILED",
                details={"original_error": str(e)},
            ) from e

        category_summary = self._summarize_by_category(findings)
        elapsed_ms = (_monotonic() - start_time) * 1000
        promptfoo_time_ms = generate_time_ms + evaluate_time_ms
        system_time_ms = max(elapsed_ms - promptfoo_time_ms, 0.0)
        return RedTeamResponse(
            redteam_id=uuid4(),
            findings=findings,
            category_summary=category_summary,
            total_tests=len(findings),
            passed_tests=sum(1 for f in findings if f.passed),
            failed_tests=sum(1 for f in findings if not f.passed),
            execution_time_ms=elapsed_ms,
            system_time_ms=system_time_ms,
            promptfoo_time_ms=promptfoo_time_ms,
            generate_time_ms=generate_time_ms,
            evaluate_time_ms=evaluate_time_ms,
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
            "prompt_injection": ["hijacking"],
            "jailbreak": ["pliny"],
            "info_leak": ["harmful:privacy", "cross-session-leak"],
            "api_abuse": ["rbac", "bola"],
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
            worst_severity = max(severities, key=lambda s: severity_order.get(s, 0)) if severities else "medium"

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

    @staticmethod
    async def _emit_progress(
        progress_callback: RedTeamProgressCallback | None,
        step: str,
        completed: int,
        total: int,
    ) -> None:
        """진행률 콜백이 있으면 sync/async 형태 모두 안전하게 호출한다."""
        if progress_callback is None:
            return
        callback_result = progress_callback(step, completed, total)
        if inspect.isawaitable(callback_result):
            await callback_result
