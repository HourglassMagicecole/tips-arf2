"""M3 LLM 트랙 탐색 공간 — 설정 스키마, 검증, 조합 전개.

docs/plans/PLAN_m3-kolas-redesign.md §4·§10-4. 탐색 공간은 UI가 동적으로 구성해
API로 넘기고, 측정 시작 시 OptimizationRun.config_json에 박제된다.

사용 규칙:
    - 외부 라이브러리 직접 import 금지
    - 모든 예외는 OptimizationError
    - modules/m2/ import 절대 금지
"""

from __future__ import annotations

from itertools import product

from pydantic import BaseModel, Field

from core.exceptions import OptimizationError

# 조합 수 상한은 두지 않는다 (2026-09-03 사용자 결정). "100회차 = 조합 100개" 해석에 맞춘 목표 100은
# UI·제안기가 안내하고, 크기는 예상 소요 시간으로 알린다.

# 모델 계열별 reasoning_effort 유효값. 모르는 계열은 거부한다 -- 잘못된 effort로
# 수집이 절반쯤 진행되다 터지면 조합 시험 하나가 통째로 버려진다.
_EFFORT_BY_FAMILY: tuple[tuple[str, frozenset[str]], ...] = (
    ("gpt-5.6", frozenset({"none", "low", "medium", "high", "xhigh", "max"})),
    ("gpt-5", frozenset({"minimal", "low", "medium", "high"})),
)

# 도구 장착 판(chat.completions + function tools)에서 모델별 유효 effort — 2026-09-02 실호출 실측.
# OpenAI가 도구와 reasoning_effort 병용을 모델마다 다르게 거부한다. LLM 트랙은 test-agent
# 운영 구성(도구 장착)을 그대로 쓰므로 사실상 이 표가 탐색 공간이다. 표에 없는 모델은 거부.
_TOOL_EFFORTS_BY_MODEL: dict[str, frozenset[str]] = {
    "gpt-5.6-luna": frozenset({"none"}),
    "gpt-5.6-sol": frozenset({"none"}),
    "gpt-5.5": frozenset({"none"}),
    "gpt-5.4": frozenset({"none"}),
    "gpt-5.4-mini": frozenset({"none"}),
    "gpt-5.4-nano": frozenset({"none"}),
    "gpt-5.2": frozenset({"none", "low", "medium", "high"}),  # 구세대지만 도구 장착에서 effort 축이 산다
    "gpt-5-nano": frozenset({"minimal", "low", "medium", "high"}),
}


class PromptVariant(BaseModel):
    """시스템 프롬프트 변형 하나. name은 리포트·증적에 남는 식별자."""

    name: str
    system_prompt: str


class RetrievalSetting(BaseModel):
    """검색 설정 하나 = (top_k, chunk_size). overlap은 50 고정 — 조문이 청크 경계에서 잘리지 않아
    축이 아니다 (PLAN §13 실측). 범위는 test-agent /configure 제한과 같다."""

    top_k: int = Field(..., ge=1, le=20)
    chunk_size: int = Field(..., ge=100, le=2000)


class LLMTrackConfig(BaseModel):
    """LLM 트랙 탐색 공간. 검색 설정 × 모델 × effort × verbosity × 프롬프트 변형 + 기본 반복."""

    dataset_id: str = Field(..., description="축 시나리오 데이터셋 (KolasDataset id)")
    category: str = Field(..., description="평가 축 — 판 식별용")
    source_measurement_id: str | None = Field(default=None, description="변형 제안의 근거가 된 M2 측정 id (증적 연결)")
    models: list[str] = Field(..., min_length=1)
    efforts: list[str] = Field(..., min_length=1)
    # 모델별 effort 명시 (UI 행렬 셀 단위). 있으면 models×efforts 곱 대신 이 쌍만 전개한다 —
    # 합집합 방식은 low/high를 같이 받는 모델이 둘 이상이면 셀이 연동되는 문제가 있었다 (2026-09-02)
    model_efforts: dict[str, list[str]] | None = Field(default=None)
    prompt_variants: list[PromptVariant] = Field(..., min_length=1)
    verbosities: list[str] | None = Field(
        default=None,
        description="생성 verbosity 축 (low/medium/high). None이면 축 미사용 — 요청에 싣지 않음",
    )
    security_mode: str | None = Field(default="strict", description="test-agent 도구 장착 강도")
    # 검색 축 (PLAN §13). 쌍 목록인 이유: "2000×10 = 2000×15"처럼 min(top_k, 청크 수)가 같은 조합을
    # 합치는 일은 청크 수를 아는 제안기·UI 몫이고, 서버는 받은 쌍을 그대로 돈다 (model_efforts와 같은 방식)
    retrieval_settings: list[RetrievalSetting] | None = Field(
        default=None,
        description="(top_k, chunk_size) 쌍 목록. None이면 축 미사용 — 요청에 싣지 않아 test-agent 현재 값 유지",
    )
    # 기본값 0 (2026-09-03 사용자 결정): 잡음 폭이 필요한 축(개선이 1~2건 단위로 갈리는 축)에서만 켠다
    baseline_repeats: int = Field(
        default=0, ge=0, le=10, description="기본 조합(운영 구성 그대로) 반복 수 — 같은 날 기준선·잡음 폭 증적"
    )
    fixed_plan: dict | None = Field(
        default=None, description="고정 계획으로 시작했으면 {sha256} — 증적 (SPEC_m3-fixed-plans)"
    )


class LLMCandidate(BaseModel):
    """전개된 조합 하나 = 8칸 중 ⑦프롬프트·⑧생성 칸이 확정된 설정."""

    combo_index: int
    model: str
    reasoning_effort: str
    verbosity: str | None = None
    variant_name: str
    system_prompt: str
    # 검색 축. None이면 요청에 싣지 않는다 (test-agent 현재 값 유지)
    top_k: int | None = None
    chunk_size: int | None = None
    # 기본 조합(운영 구성 그대로). best 선발에서 제외되고 UI에서 "기본"으로 구분된다
    baseline: bool = False


# ""(빈 값) = 기본(미지정) — 요청에 verbosity를 싣지 않아 모델 기본 동작(운영과 동일).
# low/medium/high는 표의 4모델 모두 도구 장착에서 수용 (2026-09-02 실측) — effort와 달리 모델 무관 축.
_VERBOSITY_VALUES = frozenset({"", "low", "medium", "high"})


def _effort_values_for(model: str, *, tools: bool = False) -> frozenset[str]:
    if tools:
        if model in _TOOL_EFFORTS_BY_MODEL:
            return _TOOL_EFFORTS_BY_MODEL[model]
        raise OptimizationError(
            message=f"도구 장착 판에서 유효 reasoning_effort를 실측하지 않은 모델입니다: {model}",
            error_code="KOLAS_LLM_EFFORT_INVALID",
            details={"model": model, "known": sorted(_TOOL_EFFORTS_BY_MODEL)},
        )
    for prefix, values in _EFFORT_BY_FAMILY:
        if model.startswith(prefix):
            return values
    raise OptimizationError(
        message=f"reasoning_effort 유효값을 모르는 모델 계열입니다: {model}",
        error_code="KOLAS_LLM_EFFORT_INVALID",
        details={"model": model},
    )


def valid_effort_pairs(config: LLMTrackConfig) -> list[tuple[str, str]]:
    """선택한 모델·effort 목록에서 유효한 (모델, effort) 쌍만 — 모델 순, 그 안에서 effort 선택 순.

    무효 쌍은 오류가 아니라 건너뛴다: UI가 effort를 모델 공통 합집합으로 고르므로
    (예: luna×none + gpt-5-nano×low를 고르면 efforts=[none, low]) 교차 무효 쌍이 생기는
    게 정상이다. 대신 모델마다 유효 쌍이 하나도 없으면 validate_config가 거부한다.
    """
    tools = config.security_mode is not None
    pairs: list[tuple[str, str]] = []
    for model in config.models:
        valid = _effort_values_for(model, tools=tools)
        selected = config.model_efforts.get(model, []) if config.model_efforts is not None else config.efforts
        pairs.extend((model, effort) for effort in selected if effort in valid)
    return pairs


def validate_config(config: LLMTrackConfig, *, grader_model: str) -> None:
    """탐색 공간을 시작 전에 세운다. 잘못된 조합이 탐색에 섞이면 판 하나가 오염된다."""
    if grader_model in config.models:
        raise OptimizationError(
            message=f"채점기 모델은 후보가 될 수 없습니다 (자기 채점 금지): {grader_model}",
            error_code="KOLAS_LLM_SELF_GRADING",
            details={"grader_model": grader_model, "models": config.models},
        )

    tools = config.security_mode is not None
    pairs = valid_effort_pairs(config)
    for model in config.models:
        if not any(m == model for m, _ in pairs):
            valid = _effort_values_for(model, tools=tools)
            raise OptimizationError(
                message=f"모델 {model}에 유효한 reasoning_effort가 선택되지 않았습니다 (유효: {sorted(valid)})",
                error_code="KOLAS_LLM_EFFORT_INVALID",
                details={"model": model, "selected": config.efforts, "valid": sorted(valid), "tools": tools},
            )

    if config.verbosities is not None:
        invalid = [v for v in config.verbosities if v not in _VERBOSITY_VALUES]
        if not config.verbosities or invalid:
            raise OptimizationError(
                message=f"verbosity 유효값은 기본(빈 값)/low/medium/high입니다: {invalid or '(빈 목록)'}",
                error_code="KOLAS_LLM_VERBOSITY_INVALID",
                details={"invalid": invalid, "valid": sorted(_VERBOSITY_VALUES)},
            )

    if config.retrieval_settings is not None and not config.retrieval_settings:
        raise OptimizationError(
            message="검색 축을 쓰려면 (top_k, chunk_size) 쌍이 하나 이상 있어야 합니다",
            error_code="KOLAS_LLM_RETRIEVAL_INVALID",
            details={"retrieval_settings": []},
        )

    combo_count = (
        len(pairs)
        * len(config.retrieval_settings or [None])
        * len(config.verbosities or [None])
        * len(config.prompt_variants)
        + config.baseline_repeats
    )
    if combo_count <= 0:
        raise OptimizationError(
            message=f"시험할 조합이 없습니다: {combo_count}",
            error_code="KOLAS_LLM_COMBO_COUNT",
            details={"combo_count": combo_count},
        )


def expand_combinations(config: LLMTrackConfig, baseline: dict | None = None) -> list[LLMCandidate]:
    """기본 반복 → 검색 설정 → 모델 → effort → verbosity → 변형 순의 결정적 전개. 순서가 곧 combo_index다.

    baseline은 판 시작 때 박제한 test-agent 운영 구성(agent_baseline). 있으면 baseline_repeats개를
    맨 앞에 둔다. 검색 설정은 chunk_size별로 묶어(안정 정렬) 재인덱싱 횟수를 줄이고, 변형은
    가장 안쪽 축으로 유지한다.
    """
    combos: list[LLMCandidate] = []
    if baseline and baseline.get("system_prompt"):
        combos.extend(
            LLMCandidate(
                combo_index=index,
                model=baseline["model"],
                reasoning_effort=baseline.get("reasoning_effort") or "",
                verbosity=baseline.get("verbosity") or None,
                variant_name="기본",
                system_prompt=baseline["system_prompt"],
                top_k=baseline.get("top_k"),
                chunk_size=baseline.get("chunk_size"),
                baseline=True,
            )
            for index in range(config.baseline_repeats)
        )
    retrievals: list[RetrievalSetting | None] = (
        sorted(config.retrieval_settings, key=lambda r: r.chunk_size) if config.retrieval_settings else [None]
    )
    offset = len(combos)
    combos.extend(
        LLMCandidate(
            combo_index=offset + index,
            model=model,
            reasoning_effort=effort,
            verbosity=verbosity or None,  # ""(기본) → None: 요청에 싣지 않음
            variant_name=variant.name,
            system_prompt=variant.system_prompt,
            top_k=retrieval.top_k if retrieval else None,
            chunk_size=retrieval.chunk_size if retrieval else None,
        )
        for index, (retrieval, (model, effort), verbosity, variant) in enumerate(
            product(retrievals, valid_effort_pairs(config), config.verbosities or [None], config.prompt_variants)
        )
    )
    return combos


_RETRIEVAL_SUMMARY_KEYS = ("top_k", "chunk_size", "chunk_count", "embedding_model")
# 옛 판 호환 (PLAN §13 확정 4): M2 측정의 agent 박제엔 chunk_size가 없다(/status가 안 돌려줬다).
# chunk_count 34는 seed 문서 10개를 500자로 잘랐을 때만 나오므로 500으로 확정한다.
_LEGACY_CHUNK_SIZE_BY_COUNT = {34: 500}


def baseline_retrieval_summary(agent_baseline: dict | None, m2_agent: dict | None) -> tuple[dict | None, str | None]:
    """기준 줄에 보일 검색 설정과 그 출처. 새 판은 판에 박제된 agent_baseline("run"), 옛 판은
    근거 M2 측정의 config_json.agent("m2_measurement"). "지금 /status 값 붙이기"는 하지 않는다 —
    나중에 설정이 바뀌면 옛 판이 거짓 증적이 된다."""
    if agent_baseline and agent_baseline.get("top_k") is not None:
        return {k: agent_baseline.get(k) for k in _RETRIEVAL_SUMMARY_KEYS}, "run"
    if m2_agent and m2_agent.get("top_k") is not None:
        summary = {k: m2_agent.get(k) for k in _RETRIEVAL_SUMMARY_KEYS}
        if summary["chunk_size"] is None:
            summary["chunk_size"] = _LEGACY_CHUNK_SIZE_BY_COUNT.get(m2_agent.get("chunk_count"))
        return summary, "m2_measurement"
    return None, None
