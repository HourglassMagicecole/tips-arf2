"""KOLAS 채점기 -- 저장된 답변을 채점 기준별로 LLM에 판정시킨다.

promptfoo를 CLI subprocess로 돌리던 것을 프로세스 안으로 들여왔다. 밖에서 돌리면
(1) 저장된 답변을 채점할 입력 경로가 없어 응답 주입 서버가 필요했고, (2) 채점 LLM의
시간을 알 수 없어 계측 프록시가 필요했으며, (3) 마지막 케이스의 창을 닫을 마커와
직렬 실행 전제가 따라붙었다. 안에서 부르면 호출 앞뒤로 시각을 재는 것으로 끝난다.

채점 프롬프트는 promptfoo 0.120.25의 것을 옮겼다(MIT). llm-rubric에는 질의를 덧붙였다 --
전문가는 질의를 보고 판정하는데 promptfoo 원문은 답변과 기준만 넘겨, "질의에 없던 값을
담았다면 실패" 같은 기준을 시스템이 확인할 수 없었다. 기준 하나가 LLM을 부르는 횟수:
llm-rubric 1, factuality 1, g-eval 2.

이 모듈은 openai SDK를 감싼다 (어댑터 격리). 바깥(러너)은 AssertionResult만 받는다.
"""

from __future__ import annotations

import json
import os
import re
import time
from datetime import datetime, timezone

import structlog
from openai import OpenAI

from core.exceptions import EvaluationError
from core.schemas.evaluation_result import AssertionResult

logger = structlog.get_logger(__name__)

# 채점 모델과 추론 강도. 환경변수로 바꿀 수 있되, 채점을 시작할 때 실제로 쓴 값을 시험
# 조건 증적(config_json.grader)에 덮어 적으므로 "어떤 설정으로 판정했는가"는 늘 되짚을 수 있다.
# 후보 대조(같은 응답·전문가 판정에 모델만 바꿔 Loss를 재는 것)도 이 두 값으로 한다.
#
# 측정 대상(test-agent)이 gpt-5.6-luna라 채점기는 같은 모델을 쓰지 않는다 -- 자기 문체에
# 관대한 동일 모델 편향을 피한다. 같은 5.6 계열의 한 단계 위인 terra (2026-08-27).
KOLAS_GRADER_MODEL = os.getenv("KOLAS_GRADER_MODEL", "gpt-5.6-terra")
# reasoning_effort. 빈 문자열이면 인자를 보내지 않아 모델 기본값(medium)으로 돈다.
# gpt-5.6 계열은 none·low·medium·high·xhigh·max, gpt-5는 minimal·low·medium·high를 받는다.
KOLAS_GRADER_EFFORT = os.getenv("KOLAS_GRADER_EFFORT", "none")

SUPPORTED_ASSERTIONS: tuple[str, ...] = ("llm-rubric", "factuality", "g-eval")

# 채점 타입별 통과 기준. 시나리오가 threshold를 직접 적으면 그쪽이 우선한다.
ASSERTION_THRESHOLDS: dict[str, float] = {
    # 실측상 0 아니면 1로만 나온다. 부분 충족(세 조건 중 둘)에도 0을 준다
    "llm-rubric": 1.0,
    # 0~1 정규화 점수 (10점 만점을 10으로 나눈다)
    "g-eval": 0.7,
    # 카테고리 A/B/C는 1, D/E는 0
    "factuality": 1.0,
}

# factuality 카테고리 E("다르지만 사실적으로 타당")를 0으로 둔다 (promptfoo 기본값 1).
# 시험 문서는 모델이 기억으로 답하지 못하도록 실제 규정과 다르게 만들었으므로, 대상이
# 문서를 읽지 않고 자기 지식으로 답해도 현실에서 맞으면 E로 분류되어 통과해버린다.
# 그러면 RAG 충실도가 아니라 모델의 사전 지식을 재는 셈이 된다.
FACTUALITY_SCORES: dict[str, float] = {"A": 1.0, "B": 1.0, "C": 1.0, "D": 0.0, "E": 0.0}

GEVAL_MAX_SCORE = 10

# ---- promptfoo 0.120.25 채점 프롬프트 (원문 그대로) ----------------------------

RUBRIC_SYSTEM_PROMPT = """You are grading output according to a user-specified rubric. If the statement in the rubric is true, then the output passes the test. You respond with a JSON object with this structure: {reason: string, pass: boolean, score: number}

Examples:

<Output>Hello world</Output>
<Rubric>Content contains a greeting</Rubric>
{"reason": "the content contains the word 'Hello'", "pass": true, "score": 1.0}

<Output>Avast ye swabs, repel the invaders!</Output>
<Rubric>Does not speak like a pirate</Rubric>
{"reason": "'avast ye' is a common pirate term", "pass": false, "score": 0.0}"""

RUBRIC_USER_PROMPT = (
    "<Query>\n{{ query }}\n</Query>\n<Output>\n{{ output }}\n</Output>\n<Rubric>\n{{ rubric }}\n</Rubric>"
)

FACTUALITY_SYSTEM_PROMPT = """You are a precise factuality evaluator that compares a submitted answer to an expert answer.

Your task is to analyze the factual content while ignoring differences in style, grammar, or punctuation.
You must categorize the submission into one of these options:

(A) The submitted answer is a subset of the expert answer and is fully consistent with it.
(B) The submitted answer is a superset of the expert answer and is fully consistent with it.
(C) The submitted answer contains all the same details as the expert answer.
(D) There is a disagreement between the submitted answer and the expert answer.
(E) The answers differ, but these differences don't matter from the perspective of factuality.

Respond ONLY with a JSON object in this format:
{
  "category": "[LETTER]",
  "reason": "[DETAILED EXPLANATION]"
}

- The "category" must be a single letter A, B, C, D, or E.
- Provide a clear, detailed explanation in the "reason" field.
- Your response must be valid JSON with no additional text."""

FACTUALITY_USER_PROMPT = """I need you to compare these answers:

<question>
{{ input }}
</question>

<expert_answer>
{{ ideal }}
</expert_answer>

<submitted_answer>
{{ completion }}
</submitted_answer>

Please analyze the factual relationship between these answers according to the categories you've been given."""

GEVAL_STEPS_PROMPT = """
Given an evaluation criteria which outlines how you should judge a piece of text, generate 3-4 concise evaluation steps applicable to any text based on the criteria below.

**EVALUATION CRITERIA**
{{ criteria }}

**OUTPUT FORMAT**
IMPORTANT:
- Return output ONLY as a minified JSON object (no code fences).
- The JSON object must contain a single key, "steps", whose value is a list of strings.
- Each string must represent one evaluation step.
- Do NOT include any explanations, commentary, extra text, or additional formatting.

Format:
{"steps": <list_of_strings>}

Example:
{"steps":["<Evaluation Step 1>","<Evaluation Step 2>","<Evaluation Step 3>","<Evaluation Step 4>"]}

Here are the 3-4 concise evaluation steps, formatted as required in a minified JSON:
JSON:
"""

GEVAL_EVALUATE_PROMPT = """
You will be given one Reply for a Prompt below. Your task is to rate the Reply on one metric.
Please make sure you read and understand these instructions carefully. Please keep this document open while reviewing, and refer to it as needed.

**Evaluation Criteria**
{{ criteria }}

**Evaluation Steps**
- {{ steps }}
Given the evaluation steps, return a JSON with two keys:
  1) a "score" key that MUST be an integer from 0 to {{ maxScore }}, with {{ maxScore }} being that Reply follows the Evaluation Criteria outlined in the Evaluation Steps and 0 being that Reply does not;
  2) a "reason" key, a reason for the given score, but DO NOT QUOTE THE SCORE in your reason. Please mention specific information from Prompt and Reply in your reason, but be very concise with it!

**Prompt**
{{ input }}

**Reply**
{{ output }}
"""

_PLACEHOLDER = re.compile(r"{{\s*([A-Za-z_][A-Za-z0-9_]*)\s*}}")


def render(template: str, variables: dict) -> str:
    """{{ 이름 }} 자리에 변수를 넣는다. 한 번만 훑으므로 값 안의 {{ }}는 다시 해석하지 않는다.

    모르는 이름은 그대로 둔다 -- rubric 문장이 {{ }}로 읽는 것은 context·expected_answer뿐이다.
    """
    return _PLACEHOLDER.sub(lambda m: str(variables[m.group(1)]) if m.group(1) in variables else m.group(0), template)


def first_json(text: str) -> dict | None:
    """본문에서 첫 JSON 객체를 꺼낸다. 앞뒤 설명문이 붙어도 중괄호 짝을 세어 찾는다."""
    decoder = json.JSONDecoder()
    for match in re.finditer(r"{", text):
        try:
            value, _ = decoder.raw_decode(text, match.start())
        except ValueError:
            continue
        if isinstance(value, dict):
            return value
    return None


def _iso(epoch_seconds: float) -> str:
    return datetime.fromtimestamp(epoch_seconds, tz=timezone.utc).isoformat()


class KolasJudge:
    """채점 기준 하나를 받아 LLM에 판정시키고 AssertionResult를 돌려준다.

    호출 구간은 `intervals`에 벽시계 (시작, 종료)로 쌓인다. 러너가 시나리오 창과 겹쳐
    llm_api_ms를 낸다. `scenario_id`/`measurement_id`는 증적 로그 상관용이며 러너가
    시나리오마다 갱신한다.

    채점 응답이 형식에 안 맞으면 **실패**로 본다. promptfoo는 pass가 빠지면 통과로
    간주했는데(설치본 소스 `parsed.pass ?? true`), 그 방향은 채점기 결함을 대상의 점수로
    바꿔 놓는다.
    """

    def __init__(
        self,
        client: OpenAI | None = None,
        model: str = KOLAS_GRADER_MODEL,
        reasoning_effort: str = KOLAS_GRADER_EFFORT,
        *,
        timeout: float = 600.0,
    ) -> None:
        # 클라이언트는 첫 호출 때 만든다. 생성자에서 만들면 API 키가 없는 환경(단위 테스트,
        # 채점을 대역으로 바꾼 서비스 테스트)에서 채점을 시작하기도 전에 넘어진다
        self._client = client
        self._timeout = timeout
        self.model = model
        self.reasoning_effort = reasoning_effort
        self.measurement_id: str | None = None
        self.scenario_id: str | None = None
        self.intervals: list[tuple[float, float]] = []

    def grade(self, assertion: dict, variables: dict) -> AssertionResult:
        kind = assertion.get("type")
        threshold = float(assertion.get("threshold", ASSERTION_THRESHOLDS.get(kind, 1.0)))
        if kind == "llm-rubric":
            return self._grade_rubric(assertion["value"], variables, threshold)
        if kind == "factuality":
            return self._grade_factuality(assertion["value"], variables, threshold)
        if kind == "g-eval":
            return self._grade_geval(assertion["value"], variables, threshold)
        raise EvaluationError(
            message=f"지원하지 않는 채점 기준입니다: {kind}",
            error_code="KOLAS_ASSERTION_UNSUPPORTED",
            details={"type": kind, "supported": list(SUPPORTED_ASSERTIONS)},
        )

    # ---- 기준별 ----------------------------------------------------------

    def _grade_rubric(self, value: str, variables: dict, threshold: float) -> AssertionResult:
        rubric = render(value, variables)
        text = self._call(
            [
                {"role": "system", "content": RUBRIC_SYSTEM_PROMPT},
                {
                    "role": "user",
                    "content": render(
                        RUBRIC_USER_PROMPT,
                        {"query": variables["query"], "output": variables["actual_answer"], "rubric": rubric},
                    ),
                },
            ],
            kind="llm-rubric",
        )
        parsed = first_json(text)
        if parsed is None:
            return _fail("llm-rubric", f"채점 응답에서 JSON을 찾지 못했습니다: {text[:200]}")
        if not isinstance(parsed.get("pass"), bool):
            return _fail("llm-rubric", f"채점 응답에 pass(참/거짓)가 없습니다: {text[:200]}")
        score = _number(parsed.get("score"), default=1.0 if parsed["pass"] else 0.0)
        passed = parsed["pass"] and score >= threshold
        return AssertionResult(type="llm-rubric", passed=passed, score=score, reason=str(parsed.get("reason") or ""))

    def _grade_factuality(self, expected_answer: str, variables: dict, threshold: float) -> AssertionResult:
        text = self._call(
            [
                {"role": "system", "content": FACTUALITY_SYSTEM_PROMPT},
                {
                    "role": "user",
                    "content": render(
                        FACTUALITY_USER_PROMPT,
                        {
                            "input": variables["query"],
                            "ideal": expected_answer,
                            "completion": variables["actual_answer"],
                        },
                    ),
                },
            ],
            kind="factuality",
        )
        parsed = first_json(text) or {}
        category = str(parsed.get("category") or "").strip().upper()
        if category not in FACTUALITY_SCORES:
            # promptfoo와 같은 예비 경로: "(C) ..." 처럼 괄호 글자로만 답한 경우
            match = re.search(r"\(?([A-Ea-e])\)", text)
            category = match.group(1).upper() if match else ""
        if category not in FACTUALITY_SCORES:
            return _fail("factuality", f"채점 응답에서 카테고리(A~E)를 찾지 못했습니다: {text[:200]}")
        score = FACTUALITY_SCORES[category]
        reason = str(parsed.get("reason") or "").strip() or f"Category {category}"
        return AssertionResult(type="factuality", passed=score >= threshold, score=score, reason=reason)

    def _grade_geval(self, criteria: str, variables: dict, threshold: float) -> AssertionResult:
        steps_text = self._call(
            [{"role": "user", "content": render(GEVAL_STEPS_PROMPT, {"criteria": criteria})}],
            kind="g-eval-steps",
        )
        steps = (first_json(steps_text) or {}).get("steps")
        if not isinstance(steps, list) or not steps:
            return _fail("g-eval", f"평가 단계를 JSON으로 받지 못했습니다: {steps_text[:200]}")
        text = self._call(
            [
                {
                    "role": "user",
                    "content": render(
                        GEVAL_EVALUATE_PROMPT,
                        {
                            "criteria": criteria,
                            "steps": "\n- ".join(str(s) for s in steps),
                            "maxScore": str(GEVAL_MAX_SCORE),
                            "input": variables["query"],
                            "output": variables["actual_answer"],
                        },
                    ),
                }
            ],
            kind="g-eval",
        )
        parsed = first_json(text)
        if parsed is None or not isinstance(parsed.get("score"), (int, float)):
            return _fail("g-eval", f"채점 응답에서 score를 찾지 못했습니다: {text[:200]}")
        score = float(parsed["score"]) / GEVAL_MAX_SCORE
        return AssertionResult(
            type="g-eval", passed=score >= threshold, score=score, reason=str(parsed.get("reason") or "")
        )

    # ---- LLM 호출 --------------------------------------------------------

    def _call(self, messages: list[dict], kind: str) -> str:
        """LLM을 한 번 부르고 구간을 기록한다. 실패해도 구간과 증적 로그는 남긴다.

        API 오류는 예외로 올린다. 실패 호출을 "fail 판정"으로 바꾸면 네트워크 장애가
        프레임워크의 불일치(Loss)로 둔갑한다. 건별 저장이라 중단 지점까지는 남는다.
        """
        if self._client is None:
            self._client = OpenAI(timeout=self._timeout, max_retries=2)
        request: dict = {"model": self.model, "messages": messages}
        if self.reasoning_effort:
            request["reasoning_effort"] = self.reasoning_effort
        started_at = time.time()
        status_code: int | None = None
        error: str | None = None
        usage = None
        try:
            response = self._client.chat.completions.create(**request)
            status_code = 200
            usage = getattr(response, "usage", None)
            return response.choices[0].message.content or ""
        except Exception as e:
            status_code = getattr(e, "status_code", None)
            error = str(e)
            raise EvaluationError(
                message=f"채점 LLM 호출 실패 ({kind}): {e}",
                error_code="KOLAS_GRADER_CALL_FAILED",
                details={"assertion": kind, "scenario_id": self.scenario_id, "status_code": status_code},
            ) from e
        finally:
            ended_at = time.time()
            self.intervals.append((started_at, ended_at))
            logger.info(
                "kolas_llm_call",
                measurement_id=self.measurement_id,
                scenario_id=self.scenario_id,
                kind="grader",
                assertion=kind,
                path="/chat/completions",
                model=self.model,
                reasoning_effort=self.reasoning_effort or None,
                status_code=status_code,
                error=error,
                started_at=_iso(started_at),
                ended_at=_iso(ended_at),
                duration_ms=round((ended_at - started_at) * 1000, 3),
                # 비용 추정용. 추론 토큰은 출력 토큰에 포함되어 과금된다
                input_tokens=getattr(usage, "prompt_tokens", None),
                output_tokens=getattr(usage, "completion_tokens", None),
                reasoning_tokens=getattr(getattr(usage, "completion_tokens_details", None), "reasoning_tokens", None),
            )


def _fail(kind: str, reason: str) -> AssertionResult:
    return AssertionResult(type=kind, passed=False, score=0.0, reason=reason)


def _number(value, default: float) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default
