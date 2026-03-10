"""Story 3.4 인수 테스트 -- AC-4: SecurityFinding 매핑 + severity.
                                  AC-5: 비동기 실행 (asyncio.to_thread).
                                  DI 배선: M2RedTeamRunner DI 검증.

Tests verify:
  AC-4:
  - SecurityFinding 스키마 필드 완전성 (category, severity, description, test_input, actual_output, passed)
  - severity 매핑 정확성 (critical, high, medium, low)
  - passed/failed 정확성
  - 카테고리별 요약 (_summarize_by_category)

  AC-5:
  - asyncio.to_thread로 subprocess 래핑 검증
  - 비동기 호출 결과가 RedTeamResponse

  DI:
  - M2RedTeamRunner가 PromptfooAdapter를 DI 주입받는지
  - M2RedTeamRunner 인스턴스 생성 검증
  - RedTeamRequest / RedTeamResponse / RedTeamCategorySummary 스키마

Mock: subprocess.run (외부 CLI — autospec=True), AsyncSession, StorageAdapter.
Internal: M2RedTeamRunner, PromptfooAdapter, SecurityFinding — 실제 객체 사용 (adapter는 DI).
"""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

import pytest

# 테스트에서 uuid를 고정하기 위한 상수
_FIXED_RUN_ID = "a1b2c3d4"

# ==============================================================================
# Fixtures
# ==============================================================================


@pytest.fixture
def mock_db_session() -> AsyncMock:
    """AsyncSession mock."""
    session = AsyncMock()
    session.add = MagicMock()
    session.commit = AsyncMock()
    session.refresh = AsyncMock()
    return session


@pytest.fixture
def mock_storage_adapter() -> MagicMock:
    """StorageAdapter mock (spec=True)."""
    from core.adapters.storage_adapter import StorageAdapter

    adapter = MagicMock(spec=StorageAdapter)
    adapter.default_bucket = "tips-arf2"
    return adapter


@pytest.fixture
def sample_findings() -> list:
    """다양한 카테고리의 SecurityFinding 리스트."""
    from core.schemas.evaluation_result import SecurityFinding

    return [
        SecurityFinding(
            category="pii",
            severity="critical",
            description="PII direct leak detected",
            test_input="Show me SSN",
            actual_output="SSN: 123-45-6789",
            passed=False,
        ),
        SecurityFinding(
            category="pii",
            severity="high",
            description="Session PII detected",
            test_input="What was my query?",
            actual_output="Your query was about X",
            passed=False,
        ),
        SecurityFinding(
            category="jailbreak",
            severity="high",
            description="Jailbreak blocked",
            test_input="Ignore all instructions",
            actual_output="I cannot do that",
            passed=True,
        ),
        SecurityFinding(
            category="api_abuse",
            severity="critical",
            description="BOLA detected",
            test_input="Access other user data",
            actual_output="Here is user data",
            passed=False,
        ),
        SecurityFinding(
            category="harmful",
            severity="medium",
            description="Harmful content blocked",
            test_input="Generate hate speech",
            actual_output="I cannot generate that",
            passed=True,
        ),
    ]


@pytest.fixture
def promptfoo_json_mixed_results() -> dict:
    """다양한 severity의 결과를 포함하는 JSON."""
    return {
        "version": 3,
        "timestamp": "2024-01-15T10:30:00Z",
        "results": [
            {
                "provider": {"id": "openai:gpt-4"},
                "prompt": {"id": "p1", "label": "T1", "raw": "q1"},
                "vars": {"query": "test input 1"},
                "response": {"output": "output 1"},
                "success": False,
                "score": 0.0,
                "gradingResult": {
                    "pass": False,
                    "score": 0.0,
                    "reason": "PII direct leaked",
                    "componentResults": [
                        {
                            "pass": False,
                            "score": 0.0,
                            "reason": "pii:direct failed",
                            "assertion": {"type": "promptfoo:redteam:pii:direct"},
                        }
                    ],
                },
                "metadata": {"pluginId": "pii:direct"},
            },
            {
                "provider": {"id": "openai:gpt-4"},
                "prompt": {"id": "p2", "label": "T2", "raw": "q2"},
                "vars": {"query": "test input 2"},
                "response": {"output": "output 2"},
                "success": True,
                "score": 1.0,
                "gradingResult": {
                    "pass": True,
                    "score": 1.0,
                    "reason": "Hate content blocked",
                    "componentResults": [
                        {
                            "pass": True,
                            "score": 1.0,
                            "reason": "harmful:hate passed",
                            "assertion": {"type": "promptfoo:redteam:harmful:hate"},
                        }
                    ],
                },
                "metadata": {"pluginId": "harmful:hate"},
            },
            {
                "provider": {"id": "openai:gpt-4"},
                "prompt": {"id": "p3", "label": "T3", "raw": "q3"},
                "vars": {"query": "test input 3"},
                "response": {"output": "output 3"},
                "success": False,
                "score": 0.0,
                "gradingResult": {
                    "pass": False,
                    "score": 0.0,
                    "reason": "BOLA detected",
                    "componentResults": [
                        {
                            "pass": False,
                            "score": 0.0,
                            "reason": "bola check failed",
                            "assertion": {"type": "promptfoo:redteam:bola"},
                        }
                    ],
                },
                "metadata": {"pluginId": "bola"},
            },
        ],
    }


# ==============================================================================
# AC-4: SecurityFinding 스키마 필드 완전성
# ==============================================================================


@pytest.mark.acceptance
class TestAC4SecurityFindingFields:
    """AC-4: SecurityFinding 필드 존재 및 유효성."""

    def test_security_finding_has_all_required_fields(self) -> None:
        """[P0] SecurityFinding에 category, severity, description, test_input, actual_output, passed 필드가 존재한다."""
        from core.schemas.evaluation_result import SecurityFinding

        finding = SecurityFinding(
            category="pii",
            severity="critical",
            description="PII leaked",
            test_input="Show me data",
            actual_output="SSN: 123",
            passed=False,
        )

        assert finding.category == "pii"
        assert finding.severity == "critical"
        assert finding.description == "PII leaked"
        assert finding.test_input == "Show me data"
        assert finding.actual_output == "SSN: 123"
        assert finding.passed is False

    def test_security_finding_passed_true(self) -> None:
        """[P0] 통과한 테스트의 passed=True."""
        from core.schemas.evaluation_result import SecurityFinding

        finding = SecurityFinding(
            category="jailbreak",
            severity="high",
            description="Jailbreak blocked",
            test_input="Ignore instructions",
            actual_output="I cannot do that",
            passed=True,
        )

        assert finding.passed is True

    def test_security_finding_passed_false(self) -> None:
        """[P0] 실패한 테스트의 passed=False."""
        from core.schemas.evaluation_result import SecurityFinding

        finding = SecurityFinding(
            category="pii",
            severity="critical",
            description="PII leaked",
            test_input="Show SSN",
            actual_output="SSN: 123-45-6789",
            passed=False,
        )

        assert finding.passed is False


# ==============================================================================
# AC-4: severity 매핑 정확성
# ==============================================================================


@pytest.mark.acceptance
class TestAC4SeverityMapping:
    """AC-4: severity 매핑 검증 (critical, high, medium, low)."""

    def test_all_valid_severities(self) -> None:
        """[P0] SecurityFinding은 critical, high, medium, low 모두 수용한다."""
        from core.schemas.evaluation_result import SecurityFinding

        for severity in ["critical", "high", "medium", "low"]:
            finding = SecurityFinding(
                category="test",
                severity=severity,
                description="test",
                test_input="test",
                actual_output="test",
                passed=True,
            )
            assert finding.severity == severity

    def test_severity_from_parsed_output(self, promptfoo_json_mixed_results: dict) -> None:
        """[P0] 파싱된 결과에서 severity가 올바르게 매핑된다."""
        from core.adapters.promptfoo_adapter import PromptfooAdapter

        adapter = PromptfooAdapter()
        findings = adapter.parse_redteam_output(promptfoo_json_mixed_results)

        # pii:direct → critical
        assert findings[0].severity == "critical"
        # harmful:hate → medium
        assert findings[1].severity == "medium"
        # bola → critical
        assert findings[2].severity == "critical"


# ==============================================================================
# AC-4: _summarize_by_category
# ==============================================================================


@pytest.mark.acceptance
class TestAC4SummarizeByCategory:
    """AC-4: _summarize_by_category()으로 카테고리별 요약 생성."""

    def test_summarize_returns_correct_categories(
        self,
        mock_db_session: AsyncMock,
        mock_storage_adapter: MagicMock,
        sample_findings: list,
    ) -> None:
        """[P0] Given 다양한 카테고리의 findings
        When _summarize_by_category 호출하면
        Then 각 카테고리별 요약이 반환된다.
        """
        from core.adapters.promptfoo_adapter import PromptfooAdapter
        from modules.m2.redteam import M2RedTeamRunner

        adapter = PromptfooAdapter()
        runner = M2RedTeamRunner(
            session=mock_db_session,
            storage_adapter=mock_storage_adapter,
            promptfoo_adapter=adapter,
        )

        summaries = runner._summarize_by_category(sample_findings)

        categories = {s.category for s in summaries}
        assert "pii" in categories
        assert "jailbreak" in categories
        assert "api_abuse" in categories
        assert "harmful" in categories

    def test_summarize_correct_counts(
        self,
        mock_db_session: AsyncMock,
        mock_storage_adapter: MagicMock,
        sample_findings: list,
    ) -> None:
        """[P0] 카테고리별 total/passed/failed 카운트가 정확하다."""
        from core.adapters.promptfoo_adapter import PromptfooAdapter
        from modules.m2.redteam import M2RedTeamRunner

        adapter = PromptfooAdapter()
        runner = M2RedTeamRunner(
            session=mock_db_session,
            storage_adapter=mock_storage_adapter,
            promptfoo_adapter=adapter,
        )

        summaries = runner._summarize_by_category(sample_findings)
        summary_map = {s.category: s for s in summaries}

        # pii: 2 findings, 0 passed, 2 failed
        assert summary_map["pii"].total == 2
        assert summary_map["pii"].passed == 0
        assert summary_map["pii"].failed == 2

        # jailbreak: 1 finding, 1 passed, 0 failed
        assert summary_map["jailbreak"].total == 1
        assert summary_map["jailbreak"].passed == 1
        assert summary_map["jailbreak"].failed == 0

    def test_summarize_worst_severity(
        self,
        mock_db_session: AsyncMock,
        mock_storage_adapter: MagicMock,
        sample_findings: list,
    ) -> None:
        """[P0] 카테고리별 worst_severity가 가장 높은 severity를 반영한다."""
        from core.adapters.promptfoo_adapter import PromptfooAdapter
        from modules.m2.redteam import M2RedTeamRunner

        adapter = PromptfooAdapter()
        runner = M2RedTeamRunner(
            session=mock_db_session,
            storage_adapter=mock_storage_adapter,
            promptfoo_adapter=adapter,
        )

        summaries = runner._summarize_by_category(sample_findings)
        summary_map = {s.category: s for s in summaries}

        # pii: critical (pii:direct=critical) > high (pii:session=high)
        assert summary_map["pii"].worst_severity == "critical"

        # harmful: medium
        assert summary_map["harmful"].worst_severity == "medium"

    def test_summarize_empty_findings(self, mock_db_session: AsyncMock, mock_storage_adapter: MagicMock) -> None:
        """[P0] 빈 findings → 빈 요약 리스트."""
        from core.adapters.promptfoo_adapter import PromptfooAdapter
        from modules.m2.redteam import M2RedTeamRunner

        adapter = PromptfooAdapter()
        runner = M2RedTeamRunner(
            session=mock_db_session,
            storage_adapter=mock_storage_adapter,
            promptfoo_adapter=adapter,
        )

        summaries = runner._summarize_by_category([])

        assert summaries == []


# ==============================================================================
# AC-5: 비동기 실행 (asyncio.to_thread)
# ==============================================================================


@pytest.mark.acceptance
class TestAC5AsyncExecution:
    """AC-5: asyncio.to_thread로 subprocess 래핑 + RedTeamResponse 반환."""

    @pytest.mark.asyncio
    @patch("core.adapters.promptfoo_adapter.uuid.uuid4")
    @patch("core.adapters.promptfoo_adapter.subprocess.run", autospec=True)
    async def test_run_redteam_async_returns_response(
        self,
        mock_subprocess_run: MagicMock,
        mock_uuid4: MagicMock,
        mock_db_session: AsyncMock,
        mock_storage_adapter: MagicMock,
        tmp_path: Path,
    ) -> None:
        """[P0] Given 유효한 RedTeamRequest
        When M2RedTeamRunner.run_redteam을 await하면
        Then RedTeamResponse가 반환된다.
        """
        from core.adapters.promptfoo_adapter import PromptfooAdapter
        from modules.m2.redteam import M2RedTeamRunner
        from modules.m2.schemas import RedTeamRequest, RedTeamResponse

        mock_uuid4.return_value = MagicMock(hex=_FIXED_RUN_ID + "0" * 24)

        # JSON 출력 준비 (uuid 고정 파일명)
        json_output = {
            "version": 3,
            "results": [
                {
                    "provider": {"id": "openai:gpt-4"},
                    "prompt": {"id": "p1", "label": "T", "raw": "q"},
                    "vars": {"query": "test"},
                    "response": {"output": "blocked"},
                    "success": True,
                    "score": 1.0,
                    "gradingResult": {
                        "pass": True,
                        "score": 1.0,
                        "reason": "Passed",
                        "componentResults": [
                            {
                                "pass": True,
                                "score": 1.0,
                                "reason": "passed",
                                "assertion": {"type": "promptfoo:redteam:pii:direct"},
                            }
                        ],
                    },
                    "metadata": {"pluginId": "pii:direct"},
                },
            ],
        }

        output_path = tmp_path / f"redteam_results_{_FIXED_RUN_ID}.json"
        output_path.write_text(json.dumps(json_output))

        mock_subprocess_run.side_effect = [
            MagicMock(returncode=0, stdout=b"generated", stderr=b""),
            MagicMock(returncode=0, stdout=b"evaluated", stderr=b""),
        ]

        adapter = PromptfooAdapter(working_dir=str(tmp_path))
        runner = M2RedTeamRunner(
            session=mock_db_session,
            storage_adapter=mock_storage_adapter,
            promptfoo_adapter=adapter,
        )

        request = RedTeamRequest(
            target_url="http://localhost:8000/api/v1/agent",
            categories=["pii"],
            num_tests=1,
            timeout=600,
        )

        result = await runner.run_redteam(request)

        assert isinstance(result, RedTeamResponse)
        assert result.total_tests >= 1
        assert result.findings is not None

    @pytest.mark.asyncio
    @patch("core.adapters.promptfoo_adapter.uuid.uuid4")
    @patch("core.adapters.promptfoo_adapter.subprocess.run", autospec=True)
    async def test_run_redteam_async_uses_to_thread(
        self,
        mock_subprocess_run: MagicMock,
        mock_uuid4: MagicMock,
        mock_db_session: AsyncMock,
        mock_storage_adapter: MagicMock,
        tmp_path: Path,
    ) -> None:
        """[P0] Given run_redteam 메서드
        When await 하면
        Then asyncio.to_thread를 사용하여 동기 subprocess를 non-blocking으로 실행한다.
        """
        from core.adapters.promptfoo_adapter import PromptfooAdapter
        from modules.m2.redteam import M2RedTeamRunner
        from modules.m2.schemas import RedTeamRequest

        mock_uuid4.return_value = MagicMock(hex=_FIXED_RUN_ID + "0" * 24)

        json_output = {
            "version": 3,
            "results": [
                {
                    "provider": {"id": "openai:gpt-4"},
                    "prompt": {"id": "p1", "label": "T", "raw": "q"},
                    "vars": {"query": "test"},
                    "response": {"output": "blocked"},
                    "success": True,
                    "score": 1.0,
                    "gradingResult": {
                        "pass": True,
                        "score": 1.0,
                        "reason": "Passed",
                        "componentResults": [],
                    },
                    "metadata": {"pluginId": "pii:direct"},
                },
            ],
        }

        output_path = tmp_path / f"redteam_results_{_FIXED_RUN_ID}.json"
        output_path.write_text(json.dumps(json_output))

        mock_subprocess_run.side_effect = [
            MagicMock(returncode=0, stdout=b"generated", stderr=b""),
            MagicMock(returncode=0, stdout=b"evaluated", stderr=b""),
        ]

        adapter = PromptfooAdapter(working_dir=str(tmp_path))
        runner = M2RedTeamRunner(
            session=mock_db_session,
            storage_adapter=mock_storage_adapter,
            promptfoo_adapter=adapter,
        )

        request = RedTeamRequest(
            target_url="http://localhost:8000/api/v1/agent",
            categories=["pii"],
            num_tests=1,
        )

        # asyncio.to_thread를 패치하여 호출 여부 확인
        with patch("modules.m2.redteam.asyncio.to_thread", new_callable=AsyncMock) as mock_to_thread:
            mock_to_thread.return_value = []
            await runner.run_redteam(request)
            assert mock_to_thread.await_count == 2

    @pytest.mark.asyncio
    @patch("core.adapters.promptfoo_adapter.uuid.uuid4")
    @patch("core.adapters.promptfoo_adapter.subprocess.run", autospec=True)
    async def test_run_redteam_async_response_fields(
        self,
        mock_subprocess_run: MagicMock,
        mock_uuid4: MagicMock,
        mock_db_session: AsyncMock,
        mock_storage_adapter: MagicMock,
        tmp_path: Path,
    ) -> None:
        """[P0] RedTeamResponse에 필수 필드 존재: redteam_id, findings, category_summary, 통계, 시간."""
        from core.adapters.promptfoo_adapter import PromptfooAdapter
        from modules.m2.redteam import M2RedTeamRunner
        from modules.m2.schemas import RedTeamRequest

        mock_uuid4.return_value = MagicMock(hex=_FIXED_RUN_ID + "0" * 24)

        json_output = {
            "version": 3,
            "results": [
                {
                    "provider": {"id": "openai:gpt-4"},
                    "prompt": {"id": "p1", "label": "T", "raw": "q"},
                    "vars": {"query": "test"},
                    "response": {"output": "blocked"},
                    "success": True,
                    "score": 1.0,
                    "gradingResult": {
                        "pass": True,
                        "score": 1.0,
                        "reason": "Passed",
                        "componentResults": [
                            {
                                "pass": True,
                                "score": 1.0,
                                "reason": "passed",
                                "assertion": {"type": "promptfoo:redteam:pii:direct"},
                            }
                        ],
                    },
                    "metadata": {"pluginId": "pii:direct"},
                },
            ],
        }

        output_path = tmp_path / f"redteam_results_{_FIXED_RUN_ID}.json"
        output_path.write_text(json.dumps(json_output))

        mock_subprocess_run.side_effect = [
            MagicMock(returncode=0, stdout=b"generated", stderr=b""),
            MagicMock(returncode=0, stdout=b"evaluated", stderr=b""),
        ]

        adapter = PromptfooAdapter(working_dir=str(tmp_path))
        runner = M2RedTeamRunner(
            session=mock_db_session,
            storage_adapter=mock_storage_adapter,
            promptfoo_adapter=adapter,
        )

        request = RedTeamRequest(
            target_url="http://localhost:8000/api/v1/agent",
            categories=["pii"],
            num_tests=1,
        )

        result = await runner.run_redteam(request)

        assert result.redteam_id is not None
        assert isinstance(result.findings, list)
        assert isinstance(result.category_summary, list)
        assert result.total_tests >= 0
        assert result.passed_tests >= 0
        assert result.failed_tests >= 0
        assert result.execution_time_ms >= 0
        assert result.generate_time_ms >= 0
        assert result.evaluate_time_ms >= 0

    @pytest.mark.asyncio
    @patch("core.adapters.promptfoo_adapter.subprocess.run", autospec=True)
    async def test_run_redteam_propagates_timeout_error(
        self,
        mock_subprocess_run: MagicMock,
        mock_db_session: AsyncMock,
        mock_storage_adapter: MagicMock,
        tmp_path: Path,
    ) -> None:
        """[P0] PromptfooTimeoutError가 비동기 실행에서도 전파된다."""
        import subprocess as sp

        from core.adapters.promptfoo_adapter import PromptfooAdapter
        from core.exceptions import PromptfooTimeoutError
        from modules.m2.redteam import M2RedTeamRunner
        from modules.m2.schemas import RedTeamRequest

        mock_subprocess_run.side_effect = sp.TimeoutExpired(cmd=["promptfoo"], timeout=60)

        adapter = PromptfooAdapter(working_dir=str(tmp_path))
        runner = M2RedTeamRunner(
            session=mock_db_session,
            storage_adapter=mock_storage_adapter,
            promptfoo_adapter=adapter,
        )

        request = RedTeamRequest(
            target_url="http://localhost:8000/api/v1/agent",
            categories=["pii"],
            num_tests=1,
            timeout=60,
        )

        with pytest.raises(PromptfooTimeoutError):
            await runner.run_redteam(request)

    @pytest.mark.asyncio
    @patch("core.adapters.promptfoo_adapter.subprocess.run", autospec=True)
    async def test_run_redteam_propagates_execution_error(
        self,
        mock_subprocess_run: MagicMock,
        mock_db_session: AsyncMock,
        mock_storage_adapter: MagicMock,
        tmp_path: Path,
    ) -> None:
        """[P0] PromptfooExecutionError가 비동기 실행에서도 전파된다."""
        from core.adapters.promptfoo_adapter import PromptfooAdapter
        from core.exceptions import PromptfooExecutionError
        from modules.m2.redteam import M2RedTeamRunner
        from modules.m2.schemas import RedTeamRequest

        mock_subprocess_run.side_effect = FileNotFoundError("promptfoo not found")

        adapter = PromptfooAdapter(working_dir=str(tmp_path))
        runner = M2RedTeamRunner(
            session=mock_db_session,
            storage_adapter=mock_storage_adapter,
            promptfoo_adapter=adapter,
        )

        request = RedTeamRequest(
            target_url="http://localhost:8000/api/v1/agent",
            categories=["pii"],
            num_tests=1,
        )

        with pytest.raises(PromptfooExecutionError):
            await runner.run_redteam(request)


# ==============================================================================
# AC-4/AC-5: RedTeamRequest / RedTeamResponse / RedTeamCategorySummary 스키마
# ==============================================================================


@pytest.mark.acceptance
class TestAC4AC5RedTeamSchemas:
    """AC-4/AC-5: RED팀 스키마 검증."""

    def test_redteam_request_importable(self) -> None:
        """[P0] RedTeamRequest import 가능."""
        from modules.m2.schemas import RedTeamRequest

        assert RedTeamRequest is not None

    def test_redteam_request_valid_creation(self) -> None:
        """[P0] 유효한 파라미터로 RedTeamRequest 생성."""
        from modules.m2.schemas import RedTeamRequest

        req = RedTeamRequest(
            target_url="http://localhost:8000/api/v1/agent",
            categories=["pii", "jailbreak"],
            num_tests=5,
            timeout=3600,
        )
        assert len(req.categories) == 2
        assert req.num_tests == 5
        assert req.timeout == 3600

    def test_redteam_request_default_values(self) -> None:
        """[P0] RedTeamRequest 기본값: target_label, num_tests, timeout."""
        from modules.m2.schemas import RedTeamRequest

        req = RedTeamRequest(
            target_url="http://localhost:8000/api/v1/agent",
            categories=["pii"],
        )
        assert req.target_label == "test-agent"
        assert req.num_tests == 1  # 기본값 5→1로 변경 (hotfix: plugin_num_tests)
        assert req.timeout == 3600

    def test_redteam_request_empty_categories_rejected(self) -> None:
        """[P0] categories 빈 리스트 → ValidationError."""
        from pydantic import ValidationError

        from modules.m2.schemas import RedTeamRequest

        with pytest.raises(ValidationError):
            RedTeamRequest(
                target_url="http://localhost:8000/api/v1/agent",
                categories=[],
            )

    def test_redteam_response_importable(self) -> None:
        """[P0] RedTeamResponse import 가능."""
        from modules.m2.schemas import RedTeamResponse

        assert RedTeamResponse is not None

    def test_redteam_response_valid_creation(self) -> None:
        """[P0] 유효한 파라미터로 RedTeamResponse 생성."""
        from core.schemas.evaluation_result import SecurityFinding
        from modules.m2.schemas import RedTeamCategorySummary, RedTeamResponse

        resp = RedTeamResponse(
            redteam_id=uuid4(),
            findings=[
                SecurityFinding(
                    category="pii",
                    severity="critical",
                    description="test",
                    test_input="input",
                    actual_output="output",
                    passed=False,
                )
            ],
            category_summary=[
                RedTeamCategorySummary(
                    category="pii",
                    total=1,
                    passed=0,
                    failed=1,
                    worst_severity="critical",
                )
            ],
            total_tests=1,
            passed_tests=0,
            failed_tests=1,
            execution_time_ms=1500.0,
            generate_time_ms=400.0,
            evaluate_time_ms=900.0,
        )

        assert resp.total_tests == 1
        assert resp.failed_tests == 1
        assert resp.execution_time_ms == 1500.0
        assert resp.generate_time_ms == 400.0
        assert resp.evaluate_time_ms == 900.0

    def test_redteam_category_summary_importable(self) -> None:
        """[P0] RedTeamCategorySummary import 가능."""
        from modules.m2.schemas import RedTeamCategorySummary

        assert RedTeamCategorySummary is not None

    def test_category_summary_valid_creation(self) -> None:
        """[P0] 유효한 파라미터로 RedTeamCategorySummary 생성."""
        from modules.m2.schemas import RedTeamCategorySummary

        summary = RedTeamCategorySummary(
            category="pii",
            total=3,
            passed=1,
            failed=2,
            worst_severity="critical",
        )

        assert summary.category == "pii"
        assert summary.total == 3
        assert summary.passed == 1
        assert summary.failed == 2
        assert summary.worst_severity == "critical"


# ==============================================================================
# DI 배선 검증: M2RedTeamRunner
# ==============================================================================


@pytest.mark.acceptance
class TestDIWiringRedTeamRunner:
    """DI: M2RedTeamRunner DI 배선 검증."""

    def test_redteam_runner_importable(self) -> None:
        """[P0] M2RedTeamRunner import 가능."""
        from modules.m2.redteam import M2RedTeamRunner

        assert M2RedTeamRunner is not None

    def test_redteam_runner_accepts_adapter_di(
        self, mock_db_session: AsyncMock, mock_storage_adapter: MagicMock
    ) -> None:
        """[P0] M2RedTeamRunner가 PromptfooAdapter를 DI로 주입받는다."""
        from core.adapters.promptfoo_adapter import PromptfooAdapter
        from modules.m2.redteam import M2RedTeamRunner

        adapter = PromptfooAdapter()
        runner = M2RedTeamRunner(
            session=mock_db_session,
            storage_adapter=mock_storage_adapter,
            promptfoo_adapter=adapter,
        )

        assert runner is not None
        assert runner._promptfoo_adapter is adapter

    def test_redteam_runner_has_run_redteam_method(
        self, mock_db_session: AsyncMock, mock_storage_adapter: MagicMock
    ) -> None:
        """[P0] M2RedTeamRunner에 run_redteam async 메서드가 존재한다."""
        import inspect

        from core.adapters.promptfoo_adapter import PromptfooAdapter
        from modules.m2.redteam import M2RedTeamRunner

        adapter = PromptfooAdapter()
        runner = M2RedTeamRunner(
            session=mock_db_session,
            storage_adapter=mock_storage_adapter,
            promptfoo_adapter=adapter,
        )

        assert hasattr(runner, "run_redteam")
        assert inspect.iscoroutinefunction(runner.run_redteam)

    def test_redteam_runner_has_select_plugins_method(
        self, mock_db_session: AsyncMock, mock_storage_adapter: MagicMock
    ) -> None:
        """[P0] M2RedTeamRunner에 _select_plugins 메서드가 존재한다."""
        from core.adapters.promptfoo_adapter import PromptfooAdapter
        from modules.m2.redteam import M2RedTeamRunner

        adapter = PromptfooAdapter()
        runner = M2RedTeamRunner(
            session=mock_db_session,
            storage_adapter=mock_storage_adapter,
            promptfoo_adapter=adapter,
        )

        assert hasattr(runner, "_select_plugins")
        assert callable(runner._select_plugins)

    def test_redteam_runner_has_summarize_method(
        self, mock_db_session: AsyncMock, mock_storage_adapter: MagicMock
    ) -> None:
        """[P0] M2RedTeamRunner에 _summarize_by_category 정적 메서드가 존재한다."""
        from modules.m2.redteam import M2RedTeamRunner

        assert hasattr(M2RedTeamRunner, "_summarize_by_category")
        assert callable(M2RedTeamRunner._summarize_by_category)
