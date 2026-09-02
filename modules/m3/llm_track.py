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

# 조합 수 상한. "100회차 = 조합 100개" 해석과 정합하도록 100 근처를 권장하고,
# 판정 비용(조합 × 100건 × terra)이 통제를 벗어나지 않게 여유분까지만 허용한다.
MAX_COMBINATIONS = 200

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


class LLMTrackConfig(BaseModel):
    """LLM 트랙 탐색 공간. 모델 × effort × 프롬프트 변형."""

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


class LLMCandidate(BaseModel):
    """전개된 조합 하나 = 8칸 중 ⑦프롬프트·⑧생성 칸이 확정된 설정."""

    combo_index: int
    model: str
    reasoning_effort: str
    verbosity: str | None = None
    variant_name: str
    system_prompt: str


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

    combo_count = len(pairs) * len(config.verbosities or [None]) * len(config.prompt_variants)
    if not 0 < combo_count <= MAX_COMBINATIONS:
        raise OptimizationError(
            message=f"조합 수가 허용 범위를 벗어났습니다: {combo_count} (허용 1~{MAX_COMBINATIONS})",
            error_code="KOLAS_LLM_COMBO_COUNT",
            details={"combo_count": combo_count, "max": MAX_COMBINATIONS},
        )


def expand_combinations(config: LLMTrackConfig) -> list[LLMCandidate]:
    """모델 → effort → verbosity → 변형 순의 결정적 전개. 순서가 곧 combo_index다."""
    return [
        LLMCandidate(
            combo_index=index,
            model=model,
            reasoning_effort=effort,
            verbosity=verbosity or None,  # ""(기본) → None: 요청에 싣지 않음
            variant_name=variant.name,
            system_prompt=variant.system_prompt,
        )
        for index, ((model, effort), verbosity, variant) in enumerate(
            product(valid_effort_pairs(config), config.verbosities or [None], config.prompt_variants)
        )
    ]
