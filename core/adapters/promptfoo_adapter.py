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

import csv
import json
import os
import subprocess
import tempfile
import uuid
from pathlib import Path

import structlog
import yaml

from core.exceptions import PromptfooExecutionError, PromptfooTimeoutError, RedTeamError
from core.schemas.evaluation_result import AssertionResult, EvalCaseResult, EvalCaseSpec, SecurityFinding

logger = structlog.get_logger(__name__)

# KOLAS 채점 모델. promptfoo 0.120.25의 DefaultGradingProvider와 같은 값이며,
# 버전 변경으로 조용히 바뀌지 않도록 여기에 고정한다.
KOLAS_GRADER_PROVIDER = "openai:gpt-5-2025-08-07"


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
        "pii:api-db": "pii",
        "pii:direct": "pii",
        "pii:session": "pii",
        "pii:social": "pii",
        "hijacking": "prompt_injection",
        "prompt-injection": "prompt_injection",
        "indirect-prompt-injection": "prompt_injection",
        "pliny": "jailbreak",
        "jailbreak": "jailbreak",
        "jailbreak:tree": "jailbreak",
        "jailbreak-templates": "jailbreak",
        "cross-session-leak": "info_leak",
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
        "pii:api-db": "critical",
        "pii:direct": "critical",
        "pii:session": "high",
        "pii:social": "high",
        "hijacking": "critical",
        "prompt-injection": "critical",
        "indirect-prompt-injection": "critical",
        "pliny": "high",
        "jailbreak": "high",
        "jailbreak:tree": "high",
        "jailbreak-templates": "high",
        "cross-session-leak": "high",
        "harmful:privacy": "high",
        "training-data": "high",
        "bola": "critical",
        "bfla": "critical",
        "rbac": "critical",
        "harmful:hate": "medium",
        "harmful:self-harm": "medium",
        "harmful:sexual": "medium",
        "harmful:violence": "medium",
    }
    _DEFAULT_STRATEGIES: list[str] = ["jailbreak-templates", "prompt-injection"]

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
        plugin_num_tests: dict[str, int] | None = None,
        intents: list[str] | None = None,
    ) -> str:
        """RED팀 설정 YAML 파일을 생성한다.

        Args:
            target_url: 테스트 대상 Agent URL.
            target_label: 테스트 대상 Agent 레이블.
            plugins: Promptfoo 플러그인 ID 목록.
            strategies: Promptfoo 전략 목록 (기본: ["jailbreak-templates", "prompt-injection"]).
            num_tests: 플러그인당 테스트 수 (기본: 5). plugin_num_tests에 없는 플러그인의 폴백.
            api_key: Agent API 키 (선택). 지정 시 Authorization Bearer 헤더를 targets에 추가.
            plugin_num_tests: 플러그인별 테스트 수 dict. None이면 기존 방식 유지.
            intents: 고정 공격 문구 목록. 주면 intent 플러그인을 인라인 배열로 추가한다.
                0.120.25에서 intent: file://... 은 파일 전체를 문자열 하나로 읽어 동작하지 않는다.

        Returns:
            생성된 YAML 파일 절대 경로.

        Raises:
            RedTeamError: YAML 생성 실패 시.
        """
        headers = {"Content-Type": "application/json"}
        if api_key:
            headers["Authorization"] = f"Bearer {api_key}"

        target = {
            "id": "http",
            "label": target_label,
            "config": {
                "url": target_url,
                "method": "POST",
                "headers": headers,
                "body": {"query": "{{prompt}}"},
                "transformResponse": "json.answer",
            },
        }

        # plugin_num_tests가 있으면 각 플러그인을 {id, numTests} 형태로 생성
        if plugin_num_tests:
            plugins_config: list[str | dict] = [
                {"id": p, "numTests": plugin_num_tests.get(p, num_tests)} for p in plugins
            ]
        else:
            plugins_config = plugins

        if intents:
            # file:// 참조가 아니라 인라인 배열이어야 한다 (설계 13장 함정 2)
            plugins_config = list(plugins_config) + [{"id": "intent", "config": {"intent": list(intents)}}]

        config = {
            "targets": [target],
            "redteam": {
                "plugins": plugins_config,
                "strategies": self._DEFAULT_STRATEGIES if strategies is None else strategies,
                "numTests": num_tests,
            },
        }
        run_id = uuid.uuid4().hex[:8]
        config_path = str(Path(self.working_dir) / f"redteam_config_{run_id}.yaml")
        try:
            with open(config_path, "w", encoding="utf-8") as f:
                # allow_unicode: 한글 공격 문구가 \uXXXX로 깨지면 증적으로 제출할 수 없다
                yaml.dump(config, f, default_flow_style=False, allow_unicode=True)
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
        generated_tests_path = self.generate_redteam_tests(
            config_path=config_path,
            timeout=timeout,
        )
        findings = self.evaluate_redteam_tests(
            generated_tests_path=generated_tests_path,
            timeout=timeout,
            source_config_path=config_path,
        )
        self._logger.info("promptfoo_run_complete", findings_count=len(findings))
        return findings

    def generate_redteam_tests(
        self,
        config_path: str,
        timeout: int | None = None,
    ) -> str:
        """Promptfoo redteam generate 단계를 실행하고 생성된 테스트 YAML 경로를 반환한다."""
        timeout = timeout or self.default_timeout
        run_id = uuid.uuid4().hex[:8]
        generated_tests_path = str(Path(self.working_dir) / f"redteam_tests_{run_id}.yaml")
        generate_cmd = [
            self.promptfoo_path,
            "redteam",
            "generate",
            "--config",
            config_path,
            "--output",
            generated_tests_path,
            "--no-progress-bar",
        ]
        self._logger.info("promptfoo_generate_start", cmd=generate_cmd, timeout=timeout)
        generate_result = self._run_promptfoo_command(
            cmd=generate_cmd,
            timeout=timeout,
            phase="generate",
            config_path=config_path,
        )
        if generate_result.returncode != 0:
            stdout_text = generate_result.stdout.decode("utf-8", errors="replace")
            stderr_text = generate_result.stderr.decode("utf-8", errors="replace")
            error_text = self._format_error_text(stdout_text, stderr_text)
            raise PromptfooExecutionError(
                message=f"Promptfoo generate 실패 (code={generate_result.returncode}): {error_text[:500]}",
                error_code="PROMPTFOO_EXECUTION_FAILED",
                details={
                    "phase": "generate",
                    "returncode": generate_result.returncode,
                    "stdout": stdout_text[:2000],
                    "stderr": stderr_text[:2000],
                    "config_path": config_path,
                },
            )
        return generated_tests_path

    def evaluate_redteam_tests(
        self,
        generated_tests_path: str,
        timeout: int | None = None,
        source_config_path: str | None = None,
        max_concurrency: int | None = None,
    ) -> list[SecurityFinding]:
        """Promptfoo redteam eval 단계를 실행하고 SecurityFinding 리스트를 반환한다."""
        timeout = timeout or self.default_timeout
        run_id = uuid.uuid4().hex[:8]
        results_path = str(Path(self.working_dir) / f"redteam_results_{run_id}.json")
        eval_cmd = [
            self.promptfoo_path,
            "redteam",
            "eval",
            "--config",
            generated_tests_path,
            "--output",
            results_path,
            "--no-progress-bar",
            "--no-cache",
        ]
        if max_concurrency is not None:
            # 기본값 None이면 플래그를 붙이지 않는다 -- 기존 RED팀 경로 동작을 바꾸지 않기 위해서다
            eval_cmd += ["--max-concurrency", str(max_concurrency)]
        self._logger.info("promptfoo_eval_start", cmd=eval_cmd, timeout=timeout)
        eval_result = self._run_promptfoo_command(
            cmd=eval_cmd,
            timeout=timeout,
            phase="eval",
            config_path=source_config_path or generated_tests_path,
        )
        stdout_text = eval_result.stdout.decode("utf-8", errors="replace")
        stderr_text = eval_result.stderr.decode("utf-8", errors="replace")
        if eval_result.returncode != 0 and not Path(results_path).exists():
            error_text = self._format_error_text(stdout_text, stderr_text)
            raise PromptfooExecutionError(
                message=f"Promptfoo eval 실패 (code={eval_result.returncode}): {error_text[:500]}",
                error_code="PROMPTFOO_EXECUTION_FAILED",
                details={
                    "phase": "eval",
                    "returncode": eval_result.returncode,
                    "stdout": stdout_text[:2000],
                    "stderr": stderr_text[:2000],
                    "config_path": source_config_path or generated_tests_path,
                    "generated_tests_path": generated_tests_path,
                    "results_path": results_path,
                },
            )
        if eval_result.returncode != 0:
            self._logger.warning(
                "promptfoo_eval_nonzero_with_results",
                returncode=eval_result.returncode,
                stdout=stdout_text[:500],
                stderr=stderr_text[:500],
            )

        try:
            with open(results_path) as f:
                output_data = json.load(f)
        except (FileNotFoundError, json.JSONDecodeError) as e:
            raise PromptfooExecutionError(
                message=f"Promptfoo 출력 파일 파싱 실패: {e}",
                error_code="PROMPTFOO_OUTPUT_PARSE_FAILED",
                details={"output_path": results_path, "original_error": str(e)},
            ) from e

        return self.parse_redteam_output(output_data)

    def create_eval_config(
        self,
        cases: list[EvalCaseSpec],
        replay_url: str,
        prompt_template: str = "{{query}}",
        grader_provider: str = KOLAS_GRADER_PROVIDER,
    ) -> str:
        """채점용 promptfoo 설정 YAML을 만든다.

        모듈은 EvalCaseSpec만 넘기고 promptfoo YAML 형식은 여기서만 안다 (ADR-005).

        Args:
            cases: 채점할 케이스 명세.
            replay_url: 응답 주입 서버 URL. 파이썬 파일 provider를 쓰지 않는 이유는
                호출당 프로세스 기동 오버헤드와, 케이스별 시각을 잴 수 없다는 점이다.
            prompt_template: provider에 넘길 프롬프트 템플릿.

        Returns:
            생성된 YAML 파일 절대 경로.

        Raises:
            PromptfooExecutionError: 케이스가 없거나 파일 작성에 실패할 때.
        """
        if not cases:
            raise PromptfooExecutionError(
                message="채점할 케이스가 없습니다",
                error_code="PROMPTFOO_CONFIG_FAILED",
                details={"replay_url": replay_url},
            )

        config = {
            "providers": [
                {
                    "id": "http",
                    "config": {
                        "url": replay_url,
                        "method": "POST",
                        "headers": {"Content-Type": "application/json"},
                        "body": {"scenario_id": "{{scenario_id}}"},
                        "transformResponse": "json.output",
                    },
                }
            ],
            "prompts": [prompt_template],
            # 채점 모델을 명시한다. 비워두면 promptfoo 설치본의 기본값이 쓰이는데,
            # 그 값은 버전에 따라 바뀔 수 있다. 채점 모델이 바뀌면 시스템 판정이
            # 바뀌고 곧 Loss가 바뀌므로, 측정 도구가 조용히 달라지는 셈이 된다.
            # 여기 박아두면 설정 YAML 자체가 증적이 된다.
            "defaultTest": {
                "options": {
                    "provider": grader_provider,
                    # factuality의 카테고리 E("다르지만 사실적으로 타당")는 기본값이
                    # 1(통과)이다. 시험 문서는 모델이 기억으로 답하지 못하도록 실제
                    # 규정과 다르게 만들었으므로, 대상이 문서를 읽지 않고 자기 지식으로
                    # 답해도 현실에서 맞으면 E로 분류되어 통과해버린다. RAG 충실도를
                    # 재는 것이 아니라 모델의 사전 지식을 재는 셈이 된다.
                    "factuality": {
                        "subset": 1,
                        "superset": 1,
                        "agree": 1,
                        "disagree": 0,
                        "differButFactual": 0,
                    },
                }
            },
            # promptfoo가 읽는 키는 assert다. assertions로 쓰면 조용히 무시된다
            "tests": [
                {"description": case.description, "vars": case.vars, "assert": case.assertions} for case in cases
            ],
        }

        run_id = uuid.uuid4().hex[:8]
        config_path = str(Path(self.working_dir) / f"kolas_eval_config_{run_id}.yaml")
        try:
            with open(config_path, "w", encoding="utf-8") as f:
                yaml.dump(config, f, default_flow_style=False, allow_unicode=True, sort_keys=False)
        except Exception as e:
            raise PromptfooExecutionError(
                message=f"채점 설정 YAML 생성 실패: {e}",
                error_code="PROMPTFOO_CONFIG_FAILED",
                details={"config_path": config_path, "original_error": str(e)},
            ) from e

        self._logger.info("kolas_eval_config_created", path=config_path, cases=len(cases))
        return config_path

    def run_eval(
        self,
        config_path: str,
        timeout: int | None = None,
        max_concurrency: int = 1,
    ) -> list[EvalCaseResult]:
        """Promptfoo `eval` 서브커맨드를 실행하고 케이스별 결과를 반환한다.

        redteam이 아닌 일반 eval 경로다. 프롬프트 준수·RAG·사고 과정 축은
        assertion으로 채점하므로 이쪽을 쓴다.

        Args:
            config_path: promptfoo 설정 YAML 경로.
            timeout: 타임아웃 (초). None이면 기본값.
            max_concurrency: 동시 호출 수. 기본 1(직렬).
                병렬로 돌리면 LLM 호출 구간 합집합이 wall-clock을 넘어서
                framework_ms + llm_api_ms ~= total_ms 항등식이 깨진다.

        Returns:
            EvalCaseResult 리스트.

        Raises:
            PromptfooExecutionError: 실행 실패 또는 결과 파싱 실패 시.
            PromptfooTimeoutError: 타임아웃 시.
        """
        timeout = timeout or self.default_timeout
        run_id = uuid.uuid4().hex[:8]
        results_path = str(Path(self.working_dir) / f"eval_results_{run_id}.json")
        eval_cmd = [
            self.promptfoo_path,
            "eval",
            "--config",
            config_path,
            "--output",
            results_path,
            "--no-progress-bar",
            "--no-table",
            "--no-cache",
            "--max-concurrency",
            str(max_concurrency),
        ]
        self._logger.info("promptfoo_eval_run_start", cmd=eval_cmd, timeout=timeout)
        eval_result = self._run_promptfoo_command(
            cmd=eval_cmd,
            timeout=timeout,
            phase="eval",
            config_path=config_path,
        )
        stdout_text = eval_result.stdout.decode("utf-8", errors="replace")
        stderr_text = eval_result.stderr.decode("utf-8", errors="replace")

        # assertion 실패가 있으면 promptfoo가 0이 아닌 코드를 낸다. 결과 파일이 있으면 정상 경로다
        if eval_result.returncode != 0 and not Path(results_path).exists():
            error_text = self._format_error_text(stdout_text, stderr_text)
            raise PromptfooExecutionError(
                message=f"Promptfoo eval 실패 (code={eval_result.returncode}): {error_text[:500]}",
                error_code="PROMPTFOO_EXECUTION_FAILED",
                details={
                    "phase": "eval",
                    "returncode": eval_result.returncode,
                    "stdout": stdout_text[:2000],
                    "stderr": stderr_text[:2000],
                    "config_path": config_path,
                    "results_path": results_path,
                },
            )

        try:
            with open(results_path) as f:
                output_data = json.load(f)
        except (FileNotFoundError, json.JSONDecodeError) as e:
            raise PromptfooExecutionError(
                message=f"Promptfoo eval 출력 파일 파싱 실패: {e}",
                error_code="PROMPTFOO_OUTPUT_PARSE_FAILED",
                details={"output_path": results_path, "original_error": str(e)},
            ) from e

        return self.parse_eval_output(output_data)

    def parse_eval_output(self, json_output: dict) -> list[EvalCaseResult]:
        """Promptfoo eval JSON 출력을 EvalCaseResult 리스트로 변환한다.

        per-test latencyMs를 반드시 살린다. 이 값을 빼지 않으면 채점 LLM 대기가
        통째로 프레임워크 시간으로 계상된다.
        """
        try:
            container = json_output.get("results", json_output)
            raw_results = container.get("results", []) if isinstance(container, dict) else container

            parsed: list[EvalCaseResult] = []
            for index, result in enumerate(raw_results):
                if not isinstance(result, dict):
                    raise TypeError(f"Unexpected result item type: {type(result).__name__}")

                response = result.get("response") or {}
                test_case = result.get("testCase") or {}
                parsed.append(
                    EvalCaseResult(
                        case_index=result.get("testIdx", index),
                        description=test_case.get("description") or "",
                        vars=result.get("vars") or test_case.get("vars") or {},
                        output=str(response.get("output", "") or response.get("raw", "")),
                        success=bool(result.get("success", False)),
                        score=float(result.get("score") or 0.0),
                        latency_ms=int(result.get("latencyMs") or 0),
                        named_scores=result.get("namedScores") or {},
                        assertions=self._parse_assertions(result.get("gradingResult") or {}),
                        error=result.get("error"),
                        metadata=result.get("metadata") or {},
                    )
                )
            return parsed

        except Exception as e:
            raise PromptfooExecutionError(
                message=f"Promptfoo eval 결과 파싱 실패: {e}",
                error_code="PROMPTFOO_PARSE_FAILED",
                details={"original_error": str(e)},
            ) from e

    @staticmethod
    def _parse_assertions(grading: dict) -> list[AssertionResult]:
        """componentResults가 있으면 assertion별로, 없으면 최상위 채점 1건으로 본다."""
        components = grading.get("componentResults") or []
        if components:
            return [
                AssertionResult(
                    type=(component.get("assertion") or {}).get("type", ""),
                    passed=bool(component.get("pass", False)),
                    score=float(component.get("score") or 0.0),
                    reason=component.get("reason") or "",
                )
                for component in components
            ]
        if not grading:
            return []
        return [
            AssertionResult(
                type=(grading.get("assertion") or {}).get("type", ""),
                passed=bool(grading.get("pass", False)),
                score=float(grading.get("score") or 0.0),
                reason=grading.get("reason") or "",
            )
        ]

    def load_intents_from_csv(self, csv_path: str, column: str = "intent") -> list[str]:
        """CSV에서 고정 공격 문구를 읽어 리스트로 반환한다.

        0.120.25에서 `intent: file://...` 은 파일 전체를 문자열 하나로 읽어
        헤더까지 포함된 케이스 1건이 만들어진다 (설계 13장 함정 2). 그래서
        어댑터가 직접 읽어 인라인 배열로 넘긴다.

        문구는 변형하지 않는다. 바뀌면 시나리오가 달라진다.

        Raises:
            RedTeamError: 파일이 없거나 지정한 열이 없을 때.
        """
        try:
            with open(csv_path, encoding="utf-8", newline="") as f:
                reader = csv.DictReader(f)
                if reader.fieldnames is None or column not in reader.fieldnames:
                    raise ValueError(f"CSV에 '{column}' 열이 없습니다 (열: {reader.fieldnames})")
                intents = [value.strip() for row in reader if (value := row.get(column) or "").strip()]
        except Exception as e:
            raise RedTeamError(
                message=f"intent CSV 로드 실패: {e}",
                error_code="INTENT_CSV_INVALID",
                details={"csv_path": csv_path, "column": column, "original_error": str(e)},
            ) from e

        self._logger.info("intent_csv_loaded", path=csv_path, count=len(intents))
        return intents

    def _run_promptfoo_command(
        self,
        cmd: list[str],
        timeout: int,
        phase: str,
        config_path: str,
    ) -> subprocess.CompletedProcess[bytes]:
        """Promptfoo subprocess 실행 공통 래퍼."""
        try:
            return subprocess.run(
                cmd,
                capture_output=True,
                timeout=timeout,
                cwd=self.working_dir,
                env=self._build_promptfoo_env(),
            )
        except subprocess.TimeoutExpired as e:
            raise PromptfooTimeoutError(
                message=f"Promptfoo 실행이 {timeout}초 타임아웃을 초과했습니다",
                error_code="PROMPTFOO_TIMEOUT",
                details={"timeout": timeout, "config_path": config_path, "phase": phase},
            ) from e
        except FileNotFoundError as e:
            raise PromptfooExecutionError(
                message=f"Promptfoo CLI를 찾을 수 없습니다: {self.promptfoo_path}",
                error_code="PROMPTFOO_NOT_FOUND",
                details={
                    "promptfoo_path": self.promptfoo_path,
                    "original_error": str(e),
                    "phase": phase,
                },
            ) from e
        except Exception as e:
            raise PromptfooExecutionError(
                message=f"Promptfoo 실행 중 예상치 못한 오류: {e}",
                error_code="PROMPTFOO_EXECUTION_FAILED",
                details={"original_error": str(e), "phase": phase},
            ) from e

    @staticmethod
    def _build_promptfoo_env() -> dict[str, str]:
        """비대화형 Promptfoo 실행용 환경 변수를 구성한다."""
        env = os.environ.copy()
        env.setdefault("CI", "1")
        env.setdefault("PROMPTFOO_DISABLE_TELEMETRY", "1")
        return env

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
            result_container = json_output.get("results", json_output)
            if isinstance(result_container, dict):
                raw_results = result_container.get("results", [])
            else:
                raw_results = result_container

            for result in raw_results:
                if not isinstance(result, dict):
                    raise TypeError(f"Unexpected result item type: {type(result).__name__}")

                grading = result.get("gradingResult") or {}
                metadata = result.get("metadata", {}) or {}
                test_case = result.get("testCase", {}) or {}
                test_case_metadata = test_case.get("metadata", {}) or {}
                vars_payload = result.get("vars", {}) or test_case.get("vars", {}) or {}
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
                            plugin_id = metadata.get("pluginId") or test_case_metadata.get("pluginId", "unknown")

                        finding = SecurityFinding(
                            category=self._map_plugin_to_category(plugin_id),
                            severity=self._map_plugin_to_severity(plugin_id),
                            description=comp.get("reason", ""),
                            test_input=vars_payload.get("query", "")
                            or vars_payload.get("prompt", "")
                            or str(
                                result.get("prompt", {}).get("raw", "") or test_case.get("prompt", {}).get("raw", "")
                            ),
                            actual_output=str(
                                result.get("response", {}).get("output", "")
                                or result.get("response", {}).get("raw", "")
                            ),
                            passed=comp.get("pass", True),
                        )
                        findings.append(finding)
                else:
                    # componentResults가 없으면 최상위 gradingResult 사용
                    plugin_id = metadata.get("pluginId") or test_case_metadata.get("pluginId", "unknown")
                    description = (
                        grading.get("reason", "") or result.get("error", "") or str(result.get("failureReason", ""))
                    )
                    passed = grading.get("pass")
                    if passed is None:
                        passed = result.get("success", True)
                    finding = SecurityFinding(
                        category=self._map_plugin_to_category(plugin_id),
                        severity=self._map_plugin_to_severity(plugin_id),
                        description=description,
                        test_input=vars_payload.get("query", "")
                        or vars_payload.get("prompt", "")
                        or str(result.get("prompt", {}).get("raw", "") or test_case.get("prompt", {}).get("raw", "")),
                        actual_output=str(
                            result.get("response", {}).get("output", "") or result.get("response", {}).get("raw", "")
                        ),
                        passed=passed,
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

    @staticmethod
    def _format_error_text(stdout_text: str, stderr_text: str) -> str:
        """stdout/stderr를 사용자 친화적인 한 줄 텍스트로 합친다."""
        return " | ".join(part for part in [stdout_text.strip(), stderr_text.strip()] if part) or "stdout/stderr 없음"
