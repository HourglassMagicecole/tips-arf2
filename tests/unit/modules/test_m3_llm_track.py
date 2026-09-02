"""llm_track — 탐색 공간 검증·전개 (PLAN_m3-kolas-redesign.md §10-4)."""

import pytest

from core.exceptions import OptimizationError
from modules.m3.llm_track import LLMTrackConfig, PromptVariant, expand_combinations, validate_config


def _config(**over):
    base = {
        "dataset_id": "d1",
        "category": "보안",
        "source_measurement_id": "m1",
        "models": ["gpt-5.6-luna"],
        "efforts": ["none", "high"],
        "prompt_variants": [
            PromptVariant(name="v2", system_prompt="기본"),
            PromptVariant(name="v2+D9", system_prompt="기본+도구금지"),
        ],
        # 도구 장착 판(strict)은 effort none만 유효하므로, effort 탐색 케이스는 도구 미장착으로 둔다
        "security_mode": None,
    }
    base.update(over)
    return LLMTrackConfig(**base)


class TestValidateConfig:
    def test_valid_config_passes(self):
        validate_config(_config(), grader_model="gpt-5.6-terra")

    def test_grader_model_rejected(self):
        """자기 채점 금지: 채점기 모델은 후보가 될 수 없다."""
        with pytest.raises(OptimizationError) as exc:
            validate_config(_config(models=["gpt-5.6-terra"]), grader_model="gpt-5.6-terra")
        assert exc.value.error_code == "KOLAS_LLM_SELF_GRADING"

    def test_invalid_effort_for_family(self):
        """gpt-5 계열은 minimal~high — 'none'은 gpt-5.6 전용이다."""
        with pytest.raises(OptimizationError) as exc:
            validate_config(_config(models=["gpt-5-nano"], efforts=["none"]), grader_model="gpt-5.6-terra")
        assert exc.value.error_code == "KOLAS_LLM_EFFORT_INVALID"

    def test_unknown_model_family_rejected(self):
        with pytest.raises(OptimizationError) as exc:
            validate_config(_config(models=["claude-3-haiku"]), grader_model="gpt-5.6-terra")
        assert exc.value.error_code == "KOLAS_LLM_EFFORT_INVALID"

    def test_tools_model_without_any_valid_effort_rejected(self):
        """도구 장착 판: luna는 none만 받는다 — high만 고르면 유효 쌍이 없어 거부."""
        with pytest.raises(OptimizationError) as exc:
            validate_config(_config(security_mode="strict", efforts=["high"]), grader_model="gpt-5.6-terra")
        assert exc.value.error_code == "KOLAS_LLM_EFFORT_INVALID"

    def test_tools_unknown_model_rejected(self):
        with pytest.raises(OptimizationError) as exc:
            validate_config(
                _config(security_mode="strict", models=["gpt-5.1-codex"], efforts=["none"]),
                grader_model="gpt-5.6-terra",
            )
        assert exc.value.error_code == "KOLAS_LLM_EFFORT_INVALID"

    def test_tools_invalid_pairs_are_skipped_not_rejected(self):
        """effort는 모델 공통 합집합 — 교차 무효 쌍(luna×low, nano×none)은 건너뛴다 (2026-09-02 실측 표)."""
        config = _config(security_mode="strict", models=["gpt-5.6-luna", "gpt-5-nano"], efforts=["none", "low"])
        validate_config(config, grader_model="gpt-5.6-terra")
        combos = expand_combinations(config)
        assert [(c.model, c.reasoning_effort) for c in combos[::2]] == [("gpt-5.6-luna", "none"), ("gpt-5-nano", "low")]
        assert len(combos) == 2 * 2  # 유효 쌍 2 × 변형 2

    def test_verbosity_invalid_value_rejected(self):
        with pytest.raises(OptimizationError) as exc:
            validate_config(_config(verbosities=["loud"]), grader_model="gpt-5.6-terra")
        assert exc.value.error_code == "KOLAS_LLM_VERBOSITY_INVALID"

    def test_verbosity_empty_list_rejected(self):
        with pytest.raises(OptimizationError) as exc:
            validate_config(_config(verbosities=[]), grader_model="gpt-5.6-terra")
        assert exc.value.error_code == "KOLAS_LLM_VERBOSITY_INVALID"

    def test_verbosity_counts_into_combo_limit(self):
        """조합 수 = 모델 × effort × verbosity × 변형 — verbosity가 분모에 들어간다."""
        variants = [PromptVariant(name=f"v{i}", system_prompt=str(i)) for i in range(34)]
        # 1 × 2 × 3 × 34 = 204 > 200
        with pytest.raises(OptimizationError) as exc:
            validate_config(
                _config(prompt_variants=variants, verbosities=["low", "medium", "high"]),
                grader_model="gpt-5.6-terra",
            )
        assert exc.value.error_code == "KOLAS_LLM_COMBO_COUNT"

    def test_model_efforts_are_per_model_not_union(self):
        """행렬 셀 단위: 5.2×low만 고르고 5-nano×low는 안 고른 상태가 표현돼야 한다."""
        config = _config(
            security_mode="strict",
            models=["gpt-5.2", "gpt-5-nano"],
            efforts=["none", "low", "high"],  # 합집합(참고용) — 전개엔 쓰이지 않는다
            model_efforts={"gpt-5.2": ["none", "low"], "gpt-5-nano": ["high"]},
        )
        validate_config(config, grader_model="gpt-5.6-terra")
        pairs = [(c.model, c.reasoning_effort) for c in expand_combinations(config)][::2]
        assert pairs == [("gpt-5.2", "none"), ("gpt-5.2", "low"), ("gpt-5-nano", "high")]

    def test_model_efforts_model_without_valid_effort_rejected(self):
        with pytest.raises(OptimizationError) as exc:
            validate_config(
                _config(
                    security_mode="strict",
                    models=["gpt-5.6-luna"],
                    efforts=["none"],
                    model_efforts={"gpt-5.6-luna": ["high"]},
                ),
                grader_model="gpt-5.6-terra",
            )
        assert exc.value.error_code == "KOLAS_LLM_EFFORT_INVALID"

    def test_combo_count_limit(self):
        variants = [PromptVariant(name=f"v{i}", system_prompt=str(i)) for i in range(101)]
        with pytest.raises(OptimizationError) as exc:
            validate_config(_config(prompt_variants=variants), grader_model="gpt-5.6-terra")
        assert exc.value.error_code == "KOLAS_LLM_COMBO_COUNT"


class TestExpandCombinations:
    def test_cartesian_order_and_index(self):
        combos = expand_combinations(_config())
        assert len(combos) == 1 * 2 * 2
        assert [c.combo_index for c in combos] == [0, 1, 2, 3]
        assert combos[0].model == "gpt-5.6-luna"
        assert combos[0].reasoning_effort == "none"
        assert combos[0].variant_name == "v2"
        assert combos[1].variant_name == "v2+D9"  # 변형이 가장 안쪽 축
        assert combos[2].reasoning_effort == "high"
        assert combos[0].system_prompt == "기본"
        assert combos[0].verbosity is None  # 축 미사용이면 후보에도 없음 — 요청에 싣지 않는다

    def test_verbosity_default_value_maps_to_none(self):
        """축 값 ""(기본/미지정)은 후보에서 None — 요청에 verbosity를 싣지 않는다."""
        combos = expand_combinations(_config(efforts=["none"], verbosities=["", "high"]))
        assert [(c.verbosity, c.variant_name) for c in combos] == [
            (None, "v2"),
            (None, "v2+D9"),
            ("high", "v2"),
            ("high", "v2+D9"),
        ]
        validate_config(_config(verbosities=["", "low"]), grader_model="gpt-5.6-terra")

    def test_verbosity_axis_expansion(self):
        """verbosity 축은 effort와 변형 사이 — 변형이 가장 안쪽 축인 건 그대로다."""
        combos = expand_combinations(_config(efforts=["none"], verbosities=["low", "high"]))
        assert len(combos) == 1 * 1 * 2 * 2
        assert [(c.verbosity, c.variant_name) for c in combos] == [
            ("low", "v2"),
            ("low", "v2+D9"),
            ("high", "v2"),
            ("high", "v2+D9"),
        ]
