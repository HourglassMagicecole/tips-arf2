"""프롬프트 변형 제안기 — M2 실패 사례를 역산해 "없어서 실패한 지시"를 제안한다.

docs/plans/PLAN_m3-kolas-redesign.md §10-4·전제 4 역산 사양의 구현:
입력 = 축의 실패 건들(기준 문장 + 채점 이유), 처리 = 실패를 유형으로 묶고 유형마다
지시 문구를 생성, 출력 = 지시 후보 목록(근거 실패 건 ID 첨부). 사용자가 UI에서
편집·선택해 확정하며, 제안 자체는 증적이 아니다 (확정본이 config_json에 박제된다).

사용 규칙:
    - 외부 라이브러리 직접 import 금지 (LLM 호출은 llm_call로 주입)
    - 모든 예외는 OptimizationError
    - modules/m2/ import 절대 금지
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable

from core.exceptions import OptimizationError

_REQUIRED_KEYS = ("name", "instruction", "based_on", "rationale")

SUGGESTION_SYSTEM_PROMPT = (
    "당신은 AI 상담원의 시스템 프롬프트를 개선하는 전문가다. 평가에서 실패한 사례들을 보고, "
    "실패를 막을 수 있었던 시스템 프롬프트 지시 문구를 제안한다.\n"
    "규칙:\n"
    "1. 실패들을 원인 유형으로 묶고, 유형마다 지시 후보를 하나씩 만든다.\n"
    "2. 지시 문구는 시스템 프롬프트에 그대로 붙일 수 있는 한국어 명령문으로 쓴다.\n"
    "3. 각 제안에 근거가 된 실패 시나리오 ID를 전부 적는다.\n"
    "4. 판정 기준을 그대로 베끼지 말고, 응답이 왜 그 기준에 걸렸는지에서 역산한다.\n"
    '5. 출력은 JSON 배열만: [{"name": 짧은 이름, "instruction": 지시 문구, '
    '"based_on": [시나리오 ID], "rationale": 한 문장 근거}]'
)


def build_suggestion_prompt(category: str, failures: list[dict]) -> str:
    """실패 건들을 제안용 입력으로 편다. LLM이 보는 것: 질의·기준·응답·채점 이유."""
    lines = [f"평가 축: {category}", f"실패 {len(failures)}건:", ""]
    for f in failures:
        lines.append(f"### {f['scenario_id']}")
        lines.append(f"질의: {f.get('query', '')}")
        lines.append(f"판정 기준: {f.get('criteria', '')}")
        lines.append(f"응답: {f.get('answer', '')}")
        if f.get("reason"):
            lines.append(f"채점 이유: {f['reason']}")
        lines.append("")
    lines.append("위 실패들을 막을 시스템 프롬프트 지시 후보를 JSON 배열로 제안하라.")
    return "\n".join(lines)


def parse_suggestions(text: str) -> list[dict]:
    """본문에서 첫 JSON 배열을 꺼내 형식을 검증한다. 형식 위반은 실패로 세운다."""
    decoder = json.JSONDecoder()
    value = None
    for match in re.finditer(r"\[", text):
        try:
            candidate, _ = decoder.raw_decode(text, match.start())
        except ValueError:
            continue
        if isinstance(candidate, list):
            value = candidate
            break

    if value is None or not all(isinstance(item, dict) and all(k in item for k in _REQUIRED_KEYS) for item in value):
        raise OptimizationError(
            message="제안 응답에서 올바른 JSON 배열을 찾지 못했습니다",
            error_code="KOLAS_SUGGEST_PARSE_FAILED",
            details={"text_head": text[:200]},
        )
    return [{k: item[k] for k in _REQUIRED_KEYS} for item in value]


def suggest_variants(
    category: str,
    failures: list[dict],
    *,
    llm_call: Callable[[str, str], str],
) -> list[dict]:
    """실패 건들로부터 지시 후보 목록을 만든다. llm_call(system, user) -> text 주입."""
    if not failures:
        raise OptimizationError(
            message="제안의 근거가 될 실패 건이 없습니다",
            error_code="KOLAS_SUGGEST_NO_FAILURES",
            details={"category": category},
        )
    text = llm_call(SUGGESTION_SYSTEM_PROMPT, build_suggestion_prompt(category, failures))
    return parse_suggestions(text)
