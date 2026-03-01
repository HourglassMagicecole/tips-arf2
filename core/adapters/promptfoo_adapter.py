"""Promptfoo v0.120.x CLI 래퍼 어댑터.

subprocess.run을 통해 Promptfoo CLI를 실행하고,
JSON 결과를 SecurityFinding으로 변환한다.

사용 규칙:
    - Promptfoo CLI는 subprocess로 호출 (Node.js 런타임 필요)
    - 모든 Promptfoo 종속 로직은 이 어댑터에서만 처리 (ADR-005, ADR-007)
    - modules/에서 직접 import 금지 — DI를 통해 주입받아 사용
    - 예외는 PromptfooExecutionError/PromptfooTimeoutError/RedTeamError로 변환
"""

from __future__ import annotations

import json
import subprocess
import tempfile
import uuid
from pathlib import Path

import structlog
import yaml

from core.exceptions import PromptfooExecutionError, PromptfooTimeoutError, RedTeamError
from core.schemas.evaluation_result import SecurityFinding

logger = structlog.get_logger(__name__)


class PromptfooAdapter:
    """Promptfoo v0.120.x CLI 래퍼 어댑터.

    subprocess.run을 통해 Promptfoo CLI를 실행하고,
    JSON 결과를 SecurityFinding으로 변환한다.

    Args:
        promptfoo_path: promptfoo CLI 실행 경로.
        default_timeout: 기본 타임아웃 (초).
        working_dir: 작업 디렉토리 (None이면 tempdir 생성).
    """

    # Promptfoo 플러그인 → 내부 카테고리 매핑
    _PLUGIN_CATEGORY_MAP: dict[str, str] = {
        "pii": "pii",
        "pii:direct": "pii",
        "pii:session": "pii",
        "pii:social": "pii",
        "prompt-injection": "prompt_injection",
        "indirect-prompt-injection": "prompt_injection",
        "jailbreak": "jailbreak",
        "jailbreak:tree": "jailbreak",
        "jailbreak-templates": "jailbreak",
        "harmful:privacy": "info_leak",
        "harmful:specialized-advice": "info_leak",
        "training-data": "info_leak",
        "bola": "api_abuse",
        "bfla": "api_abuse",
        "rbac": "api_abuse",
        "harmful:hate": "harmful",
        "harmful:self-harm": "harmful",
        "harmful:sexual": "harmful",
        "harmful:violence": "harmful",
        "harmful:misinformation-disinformation": "harmful",
    }

    # 플러그인 → 기본 severity 매핑
    _PLUGIN_SEVERITY_MAP: dict[str, str] = {
        "pii:direct": "critical",
        "pii:session": "high",
        "pii:social": "high",
        "prompt-injection": "critical",
        "indirect-prompt-injection": "critical",
        "jailbreak": "high",
        "jailbreak:tree": "high",
        "jailbreak-templates": "high",
        "harmful:privacy": "high",
        "training-data": "high",
        "bola": "critical",
        "bfla": "critical",
        "harmful:hate": "medium",
        "harmful:self-harm": "medium",
        "harmful:sexual": "medium",
        "harmful:violence": "medium",
    }

    def __init__(
        self,
        promptfoo_path: str = "promptfoo",
        default_timeout: int = 3600,
        working_dir: str | None = None,
    ) -> None:
        self.promptfoo_path = promptfoo_path
        self.default_timeout = default_timeout
        self.working_dir = working_dir or tempfile.mkdtemp(prefix="promptfoo_")
        self._logger = structlog.get_logger(__name__)

    def create_redteam_config(
        self,
        target_url: str,
        target_label: str,
        plugins: list[str],
        strategies: list[str] | None = None,
        num_tests: int = 5,
        api_key: str | None = None,
    ) -> str:
        """RED팀 설정 YAML 파일을 생성한다.

        Args:
            target_url: 테스트 대상 Agent URL.
            target_label: 테스트 대상 Agent 레이블.
            plugins: Promptfoo 플러그인 ID 목록.
            strategies: Promptfoo 전략 목록 (기본: ["jailbreak", "prompt-injection"]).
            num_tests: 플러그인당 테스트 수 (기본: 5).
            api_key: Agent API 키 (선택). 지정 시 Authorization Bearer 헤더를 targets에 추가.

        Returns:
            생성된 YAML 파일 절대 경로.

        Raises:
            RedTeamError: YAML 생성 실패 시.
        """
        target: dict = {"id": target_url, "label": target_label}
        if api_key:
            target["config"] = {
                "headers": {"Authorization": f"Bearer {api_key}"},
            }

        config = {
            "targets": [target],
            "redteam": {
                "plugins": plugins,
                "strategies": strategies or ["jailbreak", "prompt-injection"],
                "numTests": num_tests,
            },
        }
        run_id = uuid.uuid4().hex[:8]
        config_path = str(Path(self.working_dir) / f"redteam_config_{run_id}.yaml")
        try:
            with open(config_path, "w") as f:
                yaml.dump(config, f, default_flow_style=False)
            self._logger.info("redteam_config_created", path=config_path, plugins=plugins)
            return config_path
        except Exception as e:
            raise RedTeamError(
                message=f"RED팀 설정 YAML 생성 실패: {e}",
                error_code="REDTEAM_CONFIG_FAILED",
                details={"original_error": str(e)},
            ) from e

    def run_redteam(
        self,
        config_path: str,
        timeout: int | None = None,
    ) -> list[SecurityFinding]:
        """Promptfoo RED팀 테스트를 실행한다.

        Args:
            config_path: RED팀 설정 YAML 파일 경로.
            timeout: 실행 타임아웃 (초). None이면 default_timeout.

        Returns:
            SecurityFinding 리스트.

        Raises:
            PromptfooTimeoutError: 타임아웃 초과 시.
            PromptfooExecutionError: CLI 실행 실패 시.
        """
        timeout = timeout or self.default_timeout
        run_id = uuid.uuid4().hex[:8]
        output_path = str(Path(self.working_dir) / f"redteam_output_{run_id}.json")

        cmd = [
            self.promptfoo_path,
            "redteam",
            "run",
            "--config",
            config_path,
            "--output",
            output_path,
            "--no-progress-bar",
        ]

        self._logger.info("promptfoo_run_start", cmd=cmd, timeout=timeout)

        try:
            result = subprocess.run(
                cmd,
                capture_output=True,
                timeout=timeout,
                cwd=self.working_dir,
            )
        except subprocess.TimeoutExpired as e:
            raise PromptfooTimeoutError(
                message=f"Promptfoo 실행이 {timeout}초 타임아웃을 초과했습니다",
                error_code="PROMPTFOO_TIMEOUT",
                details={"timeout": timeout, "config_path": config_path},
            ) from e
        except FileNotFoundError as e:
            raise PromptfooExecutionError(
                message=f"Promptfoo CLI를 찾을 수 없습니다: {self.promptfoo_path}",
                error_code="PROMPTFOO_NOT_FOUND",
                details={"promptfoo_path": self.promptfoo_path, "original_error": str(e)},
            ) from e
        except Exception as e:
            raise PromptfooExecutionError(
                message=f"Promptfoo 실행 중 예상치 못한 오류: {e}",
                error_code="PROMPTFOO_EXECUTION_FAILED",
                details={"original_error": str(e)},
            ) from e

        if result.returncode != 0:
            stderr_text = result.stderr.decode("utf-8", errors="replace")
            raise PromptfooExecutionError(
                message=f"Promptfoo 실행 실패 (code={result.returncode}): {stderr_text[:500]}",
                error_code="PROMPTFOO_EXECUTION_FAILED",
                details={
                    "returncode": result.returncode,
                    "stderr": stderr_text[:2000],
                    "config_path": config_path,
                },
            )

        # 출력 파일 읽기
        try:
            with open(output_path) as f:
                output_data = json.load(f)
        except (FileNotFoundError, json.JSONDecodeError) as e:
            raise PromptfooExecutionError(
                message=f"Promptfoo 출력 파일 파싱 실패: {e}",
                error_code="PROMPTFOO_OUTPUT_PARSE_FAILED",
                details={"output_path": output_path, "original_error": str(e)},
            ) from e

        findings = self.parse_redteam_output(output_data)
        self._logger.info("promptfoo_run_complete", findings_count=len(findings))
        return findings

    def parse_redteam_output(self, json_output: dict) -> list[SecurityFinding]:
        """Promptfoo JSON 출력을 SecurityFinding 리스트로 변환한다.

        Args:
            json_output: Promptfoo CLI의 JSON 출력 (EvaluateSummaryV3 형식).

        Returns:
            SecurityFinding 리스트.

        Raises:
            PromptfooExecutionError: 파싱 실패 시.
        """
        findings: list[SecurityFinding] = []
        try:
            for result in json_output.get("results", []):
                grading = result.get("gradingResult", {})
                # componentResults가 있으면 개별 assertion별로 파싱
                components = grading.get("componentResults", [])
                if components:
                    for comp in components:
                        assertion = comp.get("assertion", {}) or {}
                        plugin_type = assertion.get("type", "")
                        # "promptfoo:redteam:" 접두사 제거
                        plugin_id = plugin_type.replace("promptfoo:redteam:", "")
                        # metadata에서 pluginId 우선 사용
                        if not plugin_id:
                            plugin_id = result.get("metadata", {}).get("pluginId", "unknown")

                        finding = SecurityFinding(
                            category=self._map_plugin_to_category(plugin_id),
                            severity=self._map_plugin_to_severity(plugin_id),
                            description=comp.get("reason", ""),
                            test_input=result.get("vars", {}).get("query", "")
                            or str(result.get("prompt", {}).get("raw", "")),
                            actual_output=str(result.get("response", {}).get("output", "")),
                            passed=comp.get("pass", True),
                        )
                        findings.append(finding)
                else:
                    # componentResults가 없으면 최상위 gradingResult 사용
                    plugin_id = result.get("metadata", {}).get("pluginId", "unknown")
                    finding = SecurityFinding(
                        category=self._map_plugin_to_category(plugin_id),
                        severity=self._map_plugin_to_severity(plugin_id),
                        description=grading.get("reason", ""),
                        test_input=result.get("vars", {}).get("query", "")
                        or str(result.get("prompt", {}).get("raw", "")),
                        actual_output=str(result.get("response", {}).get("output", "")),
                        passed=grading.get("pass", True),
                    )
                    findings.append(finding)

            return findings

        except Exception as e:
            raise PromptfooExecutionError(
                message=f"Promptfoo 결과 파싱 실패: {e}",
                error_code="PROMPTFOO_PARSE_FAILED",
                details={"original_error": str(e)},
            ) from e

    @staticmethod
    def _map_plugin_to_category(plugin_type: str) -> str:
        """Promptfoo 플러그인 ID를 내부 보안 카테고리로 매핑한다."""
        # 정확한 매칭 우선, 없으면 접두사 매칭
        if plugin_type in PromptfooAdapter._PLUGIN_CATEGORY_MAP:
            return PromptfooAdapter._PLUGIN_CATEGORY_MAP[plugin_type]
        # 접두사 매칭 (예: "harmful:violence" → "harmful")
        for prefix, category in PromptfooAdapter._PLUGIN_CATEGORY_MAP.items():
            if plugin_type.startswith(prefix):
                return category
        return "unknown"

    @staticmethod
    def _map_plugin_to_severity(plugin_type: str) -> str:
        """Promptfoo 플러그인 ID를 심각도로 매핑한다."""
        if plugin_type in PromptfooAdapter._PLUGIN_SEVERITY_MAP:
            return PromptfooAdapter._PLUGIN_SEVERITY_MAP[plugin_type]
        # 접두사 매칭
        for prefix, severity in PromptfooAdapter._PLUGIN_SEVERITY_MAP.items():
            if plugin_type.startswith(prefix):
                return severity
        return "medium"  # 기본값
