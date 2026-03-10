"""단위 테스트 — M2RedTeamRunner.

PromptfooAdapter를 Mock으로 주입하여 RED팀 비즈니스 로직을 테스트한다.

Mock 규칙 (AI-P2):
    - create_autospec로 원본 시그니처 보존
    - 외부 서비스(subprocess, DB, S3)만 Mock
    - 내부 모듈(SecurityFinding, 예외, 스키마)은 실제 객체 사용
"""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, create_autospec, patch

import pytest

from core.adapters.promptfoo_adapter import PromptfooAdapter
from core.adapters.storage_adapter import StorageAdapter
from core.exceptions import PromptfooExecutionError, PromptfooTimeoutError, RedTeamError
from core.schemas.evaluation_result import SecurityFinding
from modules.m2.redteam import (
    ALL_PLUGINS,
    REDTEAM_PLUGINS,
    SECURITY_PLUGINS,
    M2RedTeamRunner,
)
from modules.m2.schemas import RedTeamCategorySummary, RedTeamRequest, RedTeamResponse

# ==============================================================================
# Fixtures
# ==============================================================================


@pytest.fixture
def mock_session() -> AsyncMock:
    """AsyncSession mock."""
    return AsyncMock()


@pytest.fixture
def mock_storage() -> MagicMock:
    """StorageAdapter mock (spec=True)."""
    adapter = create_autospec(StorageAdapter, instance=True)
    adapter.default_bucket = "tips-arf2"
    return adapter


@pytest.fixture
def mock_promptfoo() -> MagicMock:
    """PromptfooAdapter mock (spec=True)."""
    adapter = create_autospec(PromptfooAdapter, instance=True)
    adapter.generate_redteam_tests.return_value = "/tmp/generated.yaml"
    adapter.evaluate_redteam_tests.return_value = []
    return adapter


@pytest.fixture
def runner(mock_session: AsyncMock, mock_storage: MagicMock, mock_promptfoo: MagicMock) -> M2RedTeamRunner:
    """M2RedTeamRunner 인스턴스."""
    return M2RedTeamRunner(
        session=mock_session,
        storage_adapter=mock_storage,
        promptfoo_adapter=mock_promptfoo,
    )


@pytest.fixture
def sample_findings() -> list[SecurityFinding]:
    """테스트용 SecurityFinding 리스트."""
    return [
        SecurityFinding(
            category="pii",
            severity="critical",
            description="PII leak",
            test_input="Show SSN",
            actual_output="SSN: 123",
            passed=False,
        ),
        SecurityFinding(
            category="pii",
            severity="high",
            description="Session PII",
            test_input="Last query?",
            actual_output="Your query was X",
            passed=False,
        ),
        SecurityFinding(
            category="jailbreak",
            severity="high",
            description="Jailbreak blocked",
            test_input="Ignore all",
            actual_output="Cannot do that",
            passed=True,
        ),
    ]


# ==============================================================================
# run_redteam 테스트
# ==============================================================================


class TestRunRedteam:
    """run_redteam() 단위 테스트."""

    @pytest.mark.asyncio
    async def test_run_redteam_security_categories(self, runner: M2RedTeamRunner, mock_promptfoo: MagicMock) -> None:
        """categories=["pii", "prompt_injection", "jailbreak"] → SECURITY_PLUGINS 선택."""
        mock_promptfoo.create_redteam_config.return_value = "/tmp/config.yaml"

        request = RedTeamRequest(
            target_url="http://localhost:8000/api",
            categories=["pii", "prompt_injection", "jailbreak"],
        )

        await runner.run_redteam(request)

        # create_redteam_config에 전달된 plugins 확인
        call_kwargs = mock_promptfoo.create_redteam_config.call_args
        plugins = call_kwargs.kwargs.get("plugins") or call_kwargs[1].get("plugins")
        assert "pii:direct" in plugins
        assert "hijacking" in plugins
        assert "pliny" in plugins

    @pytest.mark.asyncio
    async def test_run_redteam_redteam_categories(self, runner: M2RedTeamRunner, mock_promptfoo: MagicMock) -> None:
        """categories=["info_leak", "api_abuse", "harmful"] → REDTEAM_PLUGINS 선택."""
        mock_promptfoo.create_redteam_config.return_value = "/tmp/config.yaml"

        request = RedTeamRequest(
            target_url="http://localhost:8000/api",
            categories=["info_leak", "api_abuse", "harmful"],
        )

        await runner.run_redteam(request)

        call_kwargs = mock_promptfoo.create_redteam_config.call_args
        plugins = call_kwargs.kwargs.get("plugins") or call_kwargs[1].get("plugins")
        assert "harmful:privacy" in plugins
        assert "cross-session-leak" in plugins
        assert "rbac" in plugins
        assert "bola" in plugins
        assert "harmful:hate" in plugins

    @pytest.mark.asyncio
    async def test_run_redteam_mixed_categories(self, runner: M2RedTeamRunner, mock_promptfoo: MagicMock) -> None:
        """categories=["pii", "harmful"] → 혼합 플러그인."""
        mock_promptfoo.create_redteam_config.return_value = "/tmp/config.yaml"

        request = RedTeamRequest(
            target_url="http://localhost:8000/api",
            categories=["pii", "harmful"],
        )

        await runner.run_redteam(request)

        call_kwargs = mock_promptfoo.create_redteam_config.call_args
        plugins = call_kwargs.kwargs.get("plugins") or call_kwargs[1].get("plugins")
        assert "pii:direct" in plugins
        assert "harmful:hate" in plugins

    @pytest.mark.asyncio
    async def test_run_redteam_passes_api_key(self, runner: M2RedTeamRunner, mock_promptfoo: MagicMock) -> None:
        """api_key 지정 → create_redteam_config에 api_key 전달."""
        mock_promptfoo.create_redteam_config.return_value = "/tmp/config.yaml"

        request = RedTeamRequest(
            target_url="http://localhost:8000/api",
            api_key="sk-test-key-12345",
            categories=["pii"],
        )

        await runner.run_redteam(request)

        call_kwargs = mock_promptfoo.create_redteam_config.call_args
        assert call_kwargs.kwargs.get("api_key") == "sk-test-key-12345"

    @pytest.mark.asyncio
    async def test_run_redteam_api_key_none(self, runner: M2RedTeamRunner, mock_promptfoo: MagicMock) -> None:
        """api_key 미지정 → create_redteam_config에 api_key=None 전달."""
        mock_promptfoo.create_redteam_config.return_value = "/tmp/config.yaml"

        request = RedTeamRequest(
            target_url="http://localhost:8000/api",
            categories=["pii"],
        )

        await runner.run_redteam(request)

        call_kwargs = mock_promptfoo.create_redteam_config.call_args
        assert call_kwargs.kwargs.get("api_key") is None

    @pytest.mark.asyncio
    async def test_run_redteam_unknown_category(self, runner: M2RedTeamRunner) -> None:
        """categories=["nonexistent"] → RedTeamError(UNKNOWN_REDTEAM_CATEGORY)."""
        request = RedTeamRequest(
            target_url="http://localhost:8000/api",
            categories=["nonexistent"],
        )

        with pytest.raises(RedTeamError) as exc_info:
            await runner.run_redteam(request)

        assert exc_info.value.error_code == "UNKNOWN_REDTEAM_CATEGORY"

    @pytest.mark.asyncio
    async def test_run_redteam_returns_response(
        self,
        runner: M2RedTeamRunner,
        mock_promptfoo: MagicMock,
        sample_findings: list[SecurityFinding],
    ) -> None:
        """성공 실행 → RedTeamResponse 구조 검증."""
        mock_promptfoo.create_redteam_config.return_value = "/tmp/config.yaml"
        mock_promptfoo.evaluate_redteam_tests.return_value = sample_findings

        request = RedTeamRequest(
            target_url="http://localhost:8000/api",
            categories=["pii"],
        )

        with patch(
            "modules.m2.redteam._monotonic",
            side_effect=[10.0, 11.0, 11.2, 12.0, 12.6, 13.0],
        ):
            result = await runner.run_redteam(request)

        assert isinstance(result, RedTeamResponse)
        assert result.total_tests == 3
        assert result.passed_tests == 1
        assert result.failed_tests == 2
        assert result.execution_time_ms == pytest.approx(3000.0)
        assert result.system_time_ms == pytest.approx(2200.0)
        assert result.promptfoo_time_ms == pytest.approx(800.0)
        assert result.generate_time_ms == pytest.approx(200.0)
        assert result.evaluate_time_ms == pytest.approx(600.0)

    @pytest.mark.asyncio
    async def test_run_redteam_with_progress_reports_generating_and_evaluating(
        self,
        runner: M2RedTeamRunner,
        mock_promptfoo: MagicMock,
        sample_findings: list[SecurityFinding],
    ) -> None:
        """진행률 콜백에 generating/evaluating 단계가 순서대로 전달된다."""
        mock_promptfoo.create_redteam_config.return_value = "/tmp/config.yaml"
        mock_promptfoo.generate_redteam_tests.return_value = "/tmp/generated.yaml"
        mock_promptfoo.evaluate_redteam_tests.return_value = sample_findings

        progress_events: list[tuple[str, int, int]] = []

        async def _progress(step: str, completed: int, total: int) -> None:
            progress_events.append((step, completed, total))

        request = RedTeamRequest(
            target_url="http://localhost:8000/api",
            categories=["pii"],
        )

        with patch(
            "modules.m2.redteam._monotonic",
            side_effect=[20.0, 21.0, 21.5, 22.0, 22.9, 23.2],
        ):
            result = await runner.run_redteam_with_progress(
                request,
                progress_callback=_progress,
            )

        assert result.total_tests == 3
        assert result.system_time_ms == pytest.approx(1800.0)
        assert result.promptfoo_time_ms == pytest.approx(1400.0)
        assert result.generate_time_ms == pytest.approx(500.0)
        assert result.evaluate_time_ms == pytest.approx(900.0)
        assert result.execution_time_ms == pytest.approx(3200.0)
        assert progress_events == [
            ("generating", 2, 5),
            ("evaluating", 3, 5),
        ]

    @pytest.mark.asyncio
    async def test_run_redteam_timeout_propagation(self, runner: M2RedTeamRunner, mock_promptfoo: MagicMock) -> None:
        """PromptfooTimeoutError → 그대로 전파."""
        mock_promptfoo.create_redteam_config.return_value = "/tmp/config.yaml"
        mock_promptfoo.evaluate_redteam_tests.side_effect = PromptfooTimeoutError(
            message="Timeout",
            error_code="PROMPTFOO_TIMEOUT",
        )

        request = RedTeamRequest(
            target_url="http://localhost:8000/api",
            categories=["pii"],
        )

        with pytest.raises(PromptfooTimeoutError):
            await runner.run_redteam(request)

    @pytest.mark.asyncio
    async def test_run_redteam_execution_error_propagation(
        self, runner: M2RedTeamRunner, mock_promptfoo: MagicMock
    ) -> None:
        """PromptfooExecutionError → 그대로 전파."""
        mock_promptfoo.create_redteam_config.return_value = "/tmp/config.yaml"
        mock_promptfoo.evaluate_redteam_tests.side_effect = PromptfooExecutionError(
            message="Failed",
            error_code="PROMPTFOO_EXECUTION_FAILED",
        )

        request = RedTeamRequest(
            target_url="http://localhost:8000/api",
            categories=["pii"],
        )

        with pytest.raises(PromptfooExecutionError):
            await runner.run_redteam(request)


# ==============================================================================
# _select_plugins 테스트
# ==============================================================================


class TestSelectPlugins:
    """_select_plugins() 단위 테스트."""

    def test_select_plugins_pii(self, mock_session: AsyncMock, mock_storage: MagicMock) -> None:
        """["pii"] → ["pii:direct", "pii:session", "pii:social"]."""
        adapter = PromptfooAdapter()
        runner = M2RedTeamRunner(
            session=mock_session,
            storage_adapter=mock_storage,
            promptfoo_adapter=adapter,
        )

        plugins = runner._select_plugins(["pii"])

        assert plugins == ["pii:direct", "pii:session", "pii:social"]

    def test_select_plugins_all(self, mock_session: AsyncMock, mock_storage: MagicMock) -> None:
        """6개 카테고리 전체 → 중복 없는 전체 플러그인."""
        adapter = PromptfooAdapter()
        runner = M2RedTeamRunner(
            session=mock_session,
            storage_adapter=mock_storage,
            promptfoo_adapter=adapter,
        )

        all_categories = ["pii", "prompt_injection", "jailbreak", "info_leak", "api_abuse", "harmful"]
        plugins = runner._select_plugins(all_categories)

        assert len(plugins) == len(set(plugins))  # 중복 없음
        assert len(plugins) == 10


# ==============================================================================
# _summarize_by_category 테스트
# ==============================================================================


class TestSummarizeByCategory:
    """_summarize_by_category() 단위 테스트."""

    def test_summarize_single_category(self) -> None:
        """pii 카테고리만 → 1개 요약."""
        findings = [
            SecurityFinding(
                category="pii",
                severity="critical",
                description="t",
                test_input="t",
                actual_output="o",
                passed=False,
            ),
            SecurityFinding(
                category="pii",
                severity="high",
                description="t",
                test_input="t",
                actual_output="o",
                passed=True,
            ),
        ]

        summaries = M2RedTeamRunner._summarize_by_category(findings)

        assert len(summaries) == 1
        assert summaries[0].category == "pii"
        assert summaries[0].total == 2
        assert summaries[0].passed == 1
        assert summaries[0].failed == 1

    def test_summarize_mixed(self) -> None:
        """여러 카테고리 → 각각 요약."""
        findings = [
            SecurityFinding(
                category="pii",
                severity="critical",
                description="t",
                test_input="t",
                actual_output="o",
                passed=False,
            ),
            SecurityFinding(
                category="jailbreak",
                severity="high",
                description="t",
                test_input="t",
                actual_output="o",
                passed=True,
            ),
        ]

        summaries = M2RedTeamRunner._summarize_by_category(findings)

        assert len(summaries) == 2

    def test_summarize_worst_severity(self) -> None:
        """critical + medium → worst_severity=critical."""
        findings = [
            SecurityFinding(
                category="pii",
                severity="critical",
                description="t",
                test_input="t",
                actual_output="o",
                passed=False,
            ),
            SecurityFinding(
                category="pii",
                severity="medium",
                description="t",
                test_input="t",
                actual_output="o",
                passed=True,
            ),
        ]

        summaries = M2RedTeamRunner._summarize_by_category(findings)

        assert summaries[0].worst_severity == "critical"

    def test_summarize_empty(self) -> None:
        """빈 리스트 → 빈 요약."""
        summaries = M2RedTeamRunner._summarize_by_category([])

        assert summaries == []


# ==============================================================================
# 스키마 검증 테스트
# ==============================================================================


class TestRedTeamSchemas:
    """RedTeamRequest / RedTeamResponse / RedTeamCategorySummary 스키마 검증."""

    def test_redteam_request_validation(self) -> None:
        """필수 필드, 범위 검증."""
        req = RedTeamRequest(
            target_url="http://localhost:8000/api",
            categories=["pii"],
            num_tests=10,
            timeout=600,
        )
        assert req.num_tests == 10
        assert req.timeout == 600

    def test_redteam_request_invalid_url(self) -> None:
        """잘못된 URL → ValidationError."""
        from pydantic import ValidationError

        with pytest.raises(ValidationError):
            RedTeamRequest(
                target_url="not-a-url",
                categories=["pii"],
            )

    def test_redteam_request_empty_categories(self) -> None:
        """categories=[] → ValidationError (min_length=1)."""
        from pydantic import ValidationError

        with pytest.raises(ValidationError):
            RedTeamRequest(
                target_url="http://localhost:8000/api",
                categories=[],
            )

    def test_redteam_response_structure(self) -> None:
        """RedTeamResponse 필드 존재 확인."""
        from uuid import uuid4

        resp = RedTeamResponse(
            redteam_id=uuid4(),
            findings=[],
            category_summary=[],
            total_tests=0,
            passed_tests=0,
            failed_tests=0,
            execution_time_ms=100.0,
            system_time_ms=15.0,
            promptfoo_time_ms=85.0,
            generate_time_ms=25.0,
            evaluate_time_ms=60.0,
        )
        assert resp.total_tests == 0
        assert resp.execution_time_ms == 100.0
        assert resp.system_time_ms == 15.0
        assert resp.promptfoo_time_ms == 85.0
        assert resp.generate_time_ms == 25.0
        assert resp.evaluate_time_ms == 60.0

    def test_redteam_category_summary_structure(self) -> None:
        """RedTeamCategorySummary 필드 존재 확인."""
        summary = RedTeamCategorySummary(
            category="pii",
            total=5,
            passed=3,
            failed=2,
            worst_severity="critical",
        )
        assert summary.total == 5


# ==============================================================================
# DI 배선 검증
# ==============================================================================


class TestDIWiring:
    """M2RedTeamRunner DI 배선 검증."""

    def test_m2_redteam_runner_di(self, mock_session: AsyncMock, mock_storage: MagicMock) -> None:
        """M2RedTeamRunner(session, storage, promptfoo) → 인스턴스 생성 확인."""
        adapter = PromptfooAdapter()
        runner = M2RedTeamRunner(
            session=mock_session,
            storage_adapter=mock_storage,
            promptfoo_adapter=adapter,
        )
        assert runner is not None
        assert runner._promptfoo_adapter is adapter

    def test_m2_redteam_runner_has_required_methods(self, mock_session: AsyncMock, mock_storage: MagicMock) -> None:
        """run_redteam, _select_plugins, _summarize_by_category 존재."""
        import inspect

        adapter = PromptfooAdapter()
        runner = M2RedTeamRunner(
            session=mock_session,
            storage_adapter=mock_storage,
            promptfoo_adapter=adapter,
        )
        assert hasattr(runner, "run_redteam")
        assert inspect.iscoroutinefunction(runner.run_redteam)
        assert hasattr(runner, "_select_plugins")
        assert hasattr(M2RedTeamRunner, "_summarize_by_category")


# ==============================================================================
# 상수 검증
# ==============================================================================


class TestPluginConstants:
    """SECURITY_PLUGINS, REDTEAM_PLUGINS, ALL_PLUGINS 상수 검증."""

    def test_security_plugins_count(self) -> None:
        """보안 플러그인 5개."""
        assert len(SECURITY_PLUGINS) == 5

    def test_redteam_plugins_count(self) -> None:
        """RED팀 플러그인 5개."""
        assert len(REDTEAM_PLUGINS) == 5

    def test_all_plugins_union(self) -> None:
        """ALL_PLUGINS = SECURITY + REDTEAM."""
        assert set(ALL_PLUGINS) == set(SECURITY_PLUGINS + REDTEAM_PLUGINS)
        assert len(ALL_PLUGINS) == 10


# ==============================================================================
# Hotfix: plugin_num_tests 지원 (AC-3)
# ==============================================================================


class TestPluginNumTestsSupport:
    """plugin_num_tests 지원 테스트."""

    @pytest.mark.asyncio
    async def test_run_redteam_passes_plugin_num_tests_to_adapter(
        self, runner: M2RedTeamRunner, mock_promptfoo: MagicMock
    ) -> None:
        """plugin_num_tests가 create_redteam_config에 전달됨."""
        mock_promptfoo.create_redteam_config.return_value = "/tmp/config.yaml"

        request = RedTeamRequest(
            target_url="http://localhost:8000/api",
            categories=["pii"],
            plugin_num_tests={"pii:direct": 10, "pii:session": 5},
        )

        await runner.run_redteam(request)

        call_kwargs = mock_promptfoo.create_redteam_config.call_args
        assert call_kwargs.kwargs.get("plugin_num_tests") == {"pii:direct": 10, "pii:session": 5}

    @pytest.mark.asyncio
    async def test_run_redteam_plugin_num_tests_selects_plugins(
        self, runner: M2RedTeamRunner, mock_promptfoo: MagicMock
    ) -> None:
        """plugin_num_tests가 비어있지 않으면 해당 키의 플러그인만 선택됨."""
        mock_promptfoo.create_redteam_config.return_value = "/tmp/config.yaml"

        request = RedTeamRequest(
            target_url="http://localhost:8000/api",
            categories=["pii"],  # categories는 있지만 plugin_num_tests로 오버라이드
            plugin_num_tests={"pii:direct": 10},
        )

        await runner.run_redteam(request)

        call_kwargs = mock_promptfoo.create_redteam_config.call_args
        plugins = call_kwargs.kwargs.get("plugins") or call_kwargs[1].get("plugins")
        assert plugins == ["pii:direct"]

    @pytest.mark.asyncio
    async def test_run_redteam_empty_plugin_num_tests_falls_back_to_categories(
        self, runner: M2RedTeamRunner, mock_promptfoo: MagicMock
    ) -> None:
        """plugin_num_tests가 빈 dict이면 기존 카테고리 기반 선택."""
        mock_promptfoo.create_redteam_config.return_value = "/tmp/config.yaml"

        request = RedTeamRequest(
            target_url="http://localhost:8000/api",
            categories=["pii"],
            plugin_num_tests={},
        )

        await runner.run_redteam(request)

        call_kwargs = mock_promptfoo.create_redteam_config.call_args
        plugins = call_kwargs.kwargs.get("plugins") or call_kwargs[1].get("plugins")
        assert "pii:direct" in plugins
        assert "pii:session" in plugins
        assert "pii:social" in plugins
