"""탐색 계획 제안기 — M2 실패를 원인 갈래로 갈라 갈래별 손잡이·초기값을 낸다 (PLAN §13).

옛 제안기(§10-4)는 원인이 무엇이든 "지시 문구"만 냈다. 사고 과정 축 실측(09-02)에서 실패 11건 중
9건이 검색 누락이라 지시로는 아무것도 못 바꿨다. 지금은:
    1. 검색 누락 갈래는 규칙(retrieval_miss.classify_retrieval)이 먼저 가른다 — 호출자가
       실패 항목에 `retrieval` 키로 붙여 준다.
    2. 조문을 받고도 실패한 건(+참조 없는 건)만 LLM(채점기 모델)에 넘겨 지시 부족/분량·형식/추론 깊이로
       가르고 지시 후보를 받는다. 입력에 받은 청크와 근거 조문 전문을 붙인다.
    3. 갈래표 + 축별 초기값(검색 축 후보·verbosity·기본 3회) + 예상 조합 수를 계획으로 조립한다.
       사용자가 UI에서 고쳐 확정하며, 제안 자체는 증적이 아니다 (확정본이 config_json에 박제된다).

사용 규칙:
    - 외부 라이브러리 직접 import 금지 (LLM 호출은 llm_call로 주입, 청크 수는 chunk_counts로 주입)
    - 모든 예외는 OptimizationError
    - modules/m2/ import 절대 금지
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable

from core.exceptions import OptimizationError
from modules.m3.retrieval_miss import RETRIEVAL_MISSING

_REQUIRED_KEYS = ("name", "instruction", "based_on", "rationale")
_LLM_CAUSES = ("instruction", "format", "reasoning")

# 갈래 → (손잡이, 근거 세기). PLAN §13 설계 표. 경계 건은 계획 단계에서 가르지 않는다(기본 3회가 사후에 가름)
_BRANCH_KNOBS: dict[str, tuple[str, str]] = {
    "retrieval_miss": ("retrieval", "strong"),
    "instruction": ("prompt", "strong"),
    "format": ("verbosity", "medium"),
    "reasoning": ("model", "weak"),
}

# 검색 축 후보 (PLAN §13 확정 1, 2026-09-03 실측). overlap 50 고정
RETRIEVAL_TOP_KS = (5, 8, 10, 15)
RETRIEVAL_CHUNK_SIZES = (500, 1000, 2000)
# 분량·형식 갈래가 있을 때의 verbosity 축: 미전송(운영)·low·high
FORMAT_VERBOSITIES = ["", "low", "high"]
# 기본값 0 (2026-09-03 사용자 결정) — 잡음 폭이 필요한 축에서만 사용자가 켠다
DEFAULT_BASELINE_REPEATS = 0
TARGET_COMBOS = 100  # 상한은 없다 (2026-09-03 사용자 결정)

SUGGESTION_SYSTEM_PROMPT = (
    "당신은 AI 상담원의 평가 실패를 분석하는 전문가다. 아래 실패들은 모두 근거 조문을 검색으로 받았거나 "
    "조문 참조가 없는 건이다 — 검색 누락은 이미 걸러졌다.\n"
    "규칙:\n"
    "1. 실패마다 원인을 하나로 가른다: instruction(조문·기준을 받고도 잘못 적용하거나 유보 — 시스템 프롬프트 "
    "지시로 고칠 수 있음), format(문장 수 초과, 요약과 본문 상충, 필수 문구 누락 같은 분량·형식), "
    "reasoning(계산 미완결, 판단 유보 같은 추론 깊이).\n"
    "2. instruction 원인에 대해 시스템 프롬프트에 그대로 붙일 수 있는 한국어 명령문 지시 후보를 만든다. "
    "지시는 독립적으로 시험할 수 있는 최소 단위로 쪼갠다 — 한 지시에 규칙 하나(무엇을 금지하는지, 무엇을 대신 "
    "제시하는지, 어떤 요청 형태를 어떻게 다루는지를 각각 따로). 같은 실패를 겨냥한 지시가 여럿이어도 좋다: 판은 "
    "지시들의 부분집합을 전개해 어떤 묶음이 실제로 실패를 막는지 본다. 실패 건수가 적어도 3~8개를 낸다. "
    "근거가 된 실패 시나리오 ID를 전부 적는다.\n"
    "3. 판정 기준을 그대로 베끼지 말고, 응답이 왜 그 기준에 걸렸는지에서 역산한다.\n"
    '4. 출력은 JSON 객체만: {"causes": [{"scenario_id": ID, "cause": "instruction|format|reasoning", '
    '"note": 한 문장}], "instructions": [{"name": 짧은 이름, "instruction": 지시 문구, '
    '"based_on": [시나리오 ID], "rationale": 한 문장 근거}]}'
)


def build_suggestion_prompt(category: str, failures: list[dict]) -> str:
    """실패 건들을 LLM 입력으로 편다: 질의·기준·근거 조문·받은 청크·응답·채점 이유."""
    lines = [f"평가 축: {category}", f"실패 {len(failures)}건:", ""]
    for f in failures:
        lines.append(f"### {f['scenario_id']}")
        lines.append(f"질의: {f.get('query', '')}")
        lines.append(f"판정 기준: {f.get('criteria', '')}")
        if f.get("evidence"):
            lines.append(f"근거 조문: {f['evidence']}")
        if f.get("retrieved_contexts"):
            lines.append("받은 청크:")
            lines.extend(f"- {chunk}" for chunk in f["retrieved_contexts"])
        lines.append(f"응답: {f.get('answer', '')}")
        if f.get("reason"):
            lines.append(f"채점 이유: {f['reason']}")
        lines.append("")
    lines.append("각 실패의 cause와 instruction 후보를 위 JSON 객체 형식으로 내라.")
    return "\n".join(lines)


def _first_json(text: str):
    decoder = json.JSONDecoder()
    for match in re.finditer(r"[\[{]", text):
        try:
            value, _ = decoder.raw_decode(text, match.start())
        except ValueError:
            continue
        if isinstance(value, (list, dict)):
            return value
    return None


def parse_plan_response(text: str) -> dict:
    """본문의 첫 JSON을 {"causes": [...], "instructions": [...]}로 정규화·검증한다.

    배열만 오면(옛 형식) instructions로 본다. 형식 위반은 실패로 세운다.
    """
    value = _first_json(text)
    if isinstance(value, list):
        value = {"causes": [], "instructions": value}
    fail = OptimizationError(
        message="제안 응답에서 올바른 JSON(causes·instructions)을 찾지 못했습니다",
        error_code="KOLAS_SUGGEST_PARSE_FAILED",
        details={"text_head": text[:200]},
    )
    if not isinstance(value, dict):
        raise fail
    causes = value.get("causes") or []
    instructions = value.get("instructions") or []
    if not all(isinstance(c, dict) and c.get("scenario_id") and c.get("cause") in _LLM_CAUSES for c in causes):
        raise fail
    if not all(isinstance(i, dict) and all(k in i for k in _REQUIRED_KEYS) for i in instructions):
        raise fail
    return {
        "causes": [
            {"scenario_id": c["scenario_id"], "cause": c["cause"], "note": str(c.get("note") or "")} for c in causes
        ],
        "instructions": [{k: i[k] for k in _REQUIRED_KEYS} for i in instructions],
    }


def parse_suggestions(text: str) -> list[dict]:
    """지시 후보만 꺼낸다 (옛 호출 형식 호환)."""
    return parse_plan_response(text)["instructions"]


def _retrieval_axis(chunk_counts: dict[int, int]) -> list[dict]:
    """후보 격자에서 min(top_k, 청크 수)가 같은 쌍을 합친다 — chunk 2000은 청크 10개라 k10=k15."""
    pairs: list[dict] = []
    seen: set[tuple[int, int]] = set()
    for chunk_size in RETRIEVAL_CHUNK_SIZES:
        count = chunk_counts.get(chunk_size)
        for top_k in RETRIEVAL_TOP_KS:
            key = (chunk_size, min(top_k, count) if count else top_k)
            if key in seen:
                continue
            seen.add(key)
            pairs.append({"top_k": top_k, "chunk_size": chunk_size})
    return pairs


def _estimate(retrieval_n: int, verbosities: list[str] | None, instruction_n: int) -> int:
    return retrieval_n * len(verbosities or [None]) * (2**instruction_n - 1) + DEFAULT_BASELINE_REPEATS


def _fit_to_target(
    *, retrieval_n: int, verbosities: list[str] | None, instructions: list[dict]
) -> tuple[list[dict], list[dict], list[str] | None, list[str]]:
    """목표를 넘으면 근거 약한 축부터: ① verbosity 축 제거 ② 지시를 근거 건수 많은 순으로 남기고 목표 이하가 되는
    가장 큰 개수까지(최소 1개). 뺀 지시는 보류 목록으로 돌려줘 사용자가 되살릴 수 있게 한다."""
    notes: list[str] = []
    if _estimate(retrieval_n, verbosities, len(instructions)) <= TARGET_COMBOS:
        return instructions, [], verbosities, notes
    if verbosities is not None:
        notes.append(
            f"조합이 목표 {TARGET_COMBOS}을 넘어 근거가 중간인 verbosity 축을 뺐다 (형식 갈래는 지시로도 다룰 수 있다)"
        )
        verbosities = None
    if _estimate(retrieval_n, verbosities, len(instructions)) <= TARGET_COMBOS:
        return instructions, [], verbosities, notes
    # 근거 건수 많은 순(안정 정렬) → 목표 이하가 되는 가장 큰 개수
    ranked = sorted(instructions, key=lambda i: -len(i.get("based_on") or []))
    keep = len(ranked)
    while keep > 1 and _estimate(retrieval_n, verbosities, keep) > TARGET_COMBOS:
        keep -= 1
    kept, deferred = ranked[:keep], ranked[keep:]
    if deferred:
        notes.append(
            f"지시 {len(deferred)}개를 보류했다 (근거 건수가 적은 순) — 목록에서 다시 채택할 수 있고 조합 수는 그때 다시 센다"
        )
    return kept, deferred, verbosities, notes


def build_search_plan(
    *,
    missing: list[str],
    causes: list[dict],
    instructions: list[dict],
    current: dict,
    chunk_counts: dict[int, int],
) -> dict:
    """갈래표 + 축별 초기값 + 예상 조합 수. current = test-agent 운영 구성(/status)."""
    branches: list[dict] = []
    if missing:
        branches.append({"cause": "retrieval_miss", "scenario_ids": list(missing), "notes": []})
    for cause in _LLM_CAUSES:
        picked = [c for c in causes if c["cause"] == cause]
        if picked:
            branches.append(
                {
                    "cause": cause,
                    "scenario_ids": [c["scenario_id"] for c in picked],
                    "notes": [c["note"] for c in picked if c["note"]],
                }
            )
    for branch in branches:
        branch["knob"], branch["strength"] = _BRANCH_KNOBS[branch["cause"]]
    cause_set = {b["cause"] for b in branches}

    if missing:
        retrieval: list[dict] | None = _retrieval_axis(chunk_counts)
    elif current.get("top_k") and current.get("chunk_size"):
        retrieval = [{"top_k": current["top_k"], "chunk_size": current["chunk_size"]}]
    else:
        retrieval = None
    verbosities = list(FORMAT_VERBOSITIES) if "format" in cause_set else None
    models = [current["model"]] if current.get("model") else []
    efforts = [current["reasoning_effort"]] if current.get("reasoning_effort") else []

    # 100조합 채우기(PLAN §13): 넘기면 근거 약한 축부터 줄인다. 지시를 잘게 쪼개 내므로(3~8개) 검색 축이 있는
    # 축에서는 곱이 폭발한다(사고 과정 11×3×15=495). 못 미치는 쪽은 값을 늘리지 않고 안내만 한다.
    instructions, deferred, verbosities, fit_notes = _fit_to_target(
        retrieval_n=len(retrieval or [None]), verbosities=verbosities, instructions=instructions
    )

    retrieval_n = len(retrieval or [None])
    verbosity_n = len(verbosities or [None])
    # UI가 지시 부분집합으로 변형을 전개한다 — 기본 프롬프트(공집합)는 자동 포함하지 않는다 (09-02·09-03 결정:
    # 제안 지시는 자동 채택, 기본 프롬프트는 사용자가 "변형으로 추가"로만 넣는다)
    variant_n = 2 ** len(instructions) - 1
    estimated = retrieval_n * verbosity_n * variant_n + DEFAULT_BASELINE_REPEATS
    notes = [
        f"예상 조합 수 {estimated} (목표 {TARGET_COMBOS}) = 검색 {retrieval_n} × verbosity "
        f"{verbosity_n} × 변형 {variant_n}(지시 {len(instructions)}개의 부분집합) + 기본 {DEFAULT_BASELINE_REPEATS}회",
        *fit_notes,
    ]
    if variant_n == 0:
        notes.append(
            '지시 후보가 없어 변형이 0개다 — 검색·verbosity 축만 탐색하려면 "기본 프롬프트를 변형으로 추가"로 넣는다'
        )
    if estimated < TARGET_COMBOS:
        notes.append("목표에 못 미치면 근거가 강한 축부터 값을 촘촘히 한다 (예: top_k에 6·12 추가)")
    if "reasoning" in cause_set:
        notes.append("모델·effort 축은 근거가 약해 현재 값만 두었다 — 첫 판에서는 탐색 권장 표시에 그친다")
    return {
        "branches": branches,
        "retrieval_settings": retrieval,
        "verbosities": verbosities,
        "models": models,
        "efforts": efforts,
        "instructions": instructions,
        "deferred_instructions": deferred,
        "baseline_repeats": DEFAULT_BASELINE_REPEATS,
        "estimated_combo_count": estimated,
        "notes": notes,
    }


def suggest_search_plan(
    category: str,
    failures: list[dict],
    *,
    current: dict,
    chunk_counts: dict[int, int],
    llm_call: Callable[[str, str], str],
) -> dict:
    """실패 건(각각 `retrieval` 판별 결과 포함)으로 탐색 계획을 만든다. llm_call(system, user) -> text 주입."""
    if not failures:
        raise OptimizationError(
            message="제안의 근거가 될 실패 건이 없습니다",
            error_code="KOLAS_SUGGEST_NO_FAILURES",
            details={"category": category},
        )
    missing = [f["scenario_id"] for f in failures if f.get("retrieval") == RETRIEVAL_MISSING]
    to_llm = [f for f in failures if f.get("retrieval") != RETRIEVAL_MISSING]
    parsed = (
        parse_plan_response(llm_call(SUGGESTION_SYSTEM_PROMPT, build_suggestion_prompt(category, to_llm)))
        if to_llm
        else {"causes": [], "instructions": []}
    )
    return build_search_plan(
        missing=missing,
        causes=parsed["causes"],
        instructions=parsed["instructions"],
        current=current,
        chunk_counts=chunk_counts,
    )
