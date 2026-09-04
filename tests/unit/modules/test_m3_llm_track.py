"""llm_track — 탐색 공간 검증·전개 (PLAN_m3-kolas-redesign.md §10-4)."""

import pytest

from core.exceptions import OptimizationError
from modules.m3.llm_track import (
    LLMTrackConfig,
    PromptVariant,
    RetrievalSetting,
    baseline_retrieval_summary,
    expand_combinations,
    validate_config,
)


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

    def test_no_upper_limit_on_combo_count(self):
        """조합 수 상한 없음 (2026-09-03 사용자 결정) — 1 × 2 × 3 × 34 = 204도 허용되고 전개 수와 같다."""
        variants = [PromptVariant(name=f"v{i}", system_prompt=str(i)) for i in range(34)]
        config = _config(prompt_variants=variants, verbosities=["low", "medium", "high"])
        validate_config(config, grader_model="gpt-5.6-terra")
        assert len(expand_combinations(config)) == 204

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


def _rs(top_k: int, chunk_size: int) -> RetrievalSetting:
    return RetrievalSetting(top_k=top_k, chunk_size=chunk_size)


_BASELINE = {
    "system_prompt": "페르소나",
    "model": "gpt-5.6-luna",
    "reasoning_effort": "none",
    "verbosity": None,
    "top_k": 5,
    "chunk_size": 500,
}


class TestRetrievalAxis:
    """PLAN §13 검색 축 — (top_k, chunk_size) 쌍 목록. 서버는 받은 쌍을 그대로 돈다."""

    def test_retrieval_settings_expand_outside_model_and_variant(self):
        combos = expand_combinations(_config(efforts=["none"], retrieval_settings=[_rs(5, 500), _rs(8, 500)]))
        assert [(c.top_k, c.chunk_size, c.variant_name) for c in combos] == [
            (5, 500, "v2"),
            (5, 500, "v2+D9"),
            (8, 500, "v2"),
            (8, 500, "v2+D9"),
        ]

    def test_retrieval_settings_grouped_by_chunk_size(self):
        """같은 chunk끼리 연속 — 재인덱싱을 줄인다. chunk 안에서는 준 순서를 지킨다."""
        combos = expand_combinations(
            _config(
                efforts=["none"],
                prompt_variants=[PromptVariant(name="v2", system_prompt="기본")],
                retrieval_settings=[_rs(5, 1000), _rs(5, 500), _rs(8, 1000), _rs(8, 500)],
            )
        )
        assert [(c.chunk_size, c.top_k) for c in combos] == [(500, 5), (500, 8), (1000, 5), (1000, 8)]

    def test_no_retrieval_axis_leaves_candidate_fields_none(self):
        """축 미사용이면 후보에도 없음 — 요청에 싣지 않아 test-agent 현재 값 유지."""
        combo = expand_combinations(_config())[0]
        assert combo.top_k is None
        assert combo.chunk_size is None
        assert combo.baseline is False

    def test_empty_retrieval_settings_rejected(self):
        with pytest.raises(OptimizationError):
            validate_config(_config(retrieval_settings=[]), grader_model="gpt-5.6-terra")

    def test_retrieval_setting_bounds(self):
        with pytest.raises(ValueError):
            _rs(0, 500)
        with pytest.raises(ValueError):
            _rs(21, 500)
        with pytest.raises(ValueError):
            _rs(5, 50)


class TestBaselineRepeats:
    """PLAN §13 기본 조합 3회 — 같은 날 기준선·잡음 폭 증적. 판의 맨 앞에 온다."""

    def test_baseline_repeats_come_first_from_snapshot(self):
        combos = expand_combinations(_config(efforts=["none"], baseline_repeats=3), baseline=_BASELINE)
        assert len(combos) == 3 + 2
        assert [c.combo_index for c in combos] == [0, 1, 2, 3, 4]
        first = combos[0]
        assert first.baseline is True
        assert first.variant_name == "기본"
        assert first.system_prompt == "페르소나"
        assert first.model == "gpt-5.6-luna"
        assert first.reasoning_effort == "none"
        assert first.top_k == 5
        assert first.chunk_size == 500
        assert combos[2].model_dump() == {**first.model_dump(), "combo_index": 2}
        assert combos[3].baseline is False
        assert combos[3].variant_name == "v2"

    def test_default_is_zero_repeats(self):
        """기본값 0 — 잡음 폭이 필요한 축에서만 켠다 (2026-09-03 사용자 결정)."""
        assert len(expand_combinations(_config(efforts=["none"]), baseline=_BASELINE)) == 2
        assert len(expand_combinations(_config(efforts=["none"], baseline_repeats=3), baseline=None)) == 2

    def test_combo_count_includes_retrieval_axis_and_baseline(self):
        variants = [PromptVariant(name=f"v{i}", system_prompt="p") for i in range(50)]
        settings = [_rs(k, 500) for k in (5, 8, 10, 15)]
        # 1 × 4 × 50 + 기본 3 = 203 — 상한이 없으므로 허용되고, 전개 수가 계산식과 같다
        config = _config(efforts=["none"], prompt_variants=variants, retrieval_settings=settings, baseline_repeats=3)
        validate_config(config, grader_model="gpt-5.6-terra")
        assert len(expand_combinations(config, baseline=_BASELINE)) == 203


class TestBaselineRetrievalSummary:
    """PLAN §13 확정 4 — 기준 줄의 검색 설정: 새 판은 박제값, 옛 판은 M2 측정의 agent 박제값(현재 /status 금지)."""

    def test_new_run_uses_agent_baseline(self):
        summary, source = baseline_retrieval_summary(
            {"top_k": 8, "chunk_size": 1000, "chunk_count": 21, "embedding_model": "e"}, {"top_k": 5, "chunk_count": 34}
        )
        assert source == "run"
        assert summary == {"top_k": 8, "chunk_size": 1000, "chunk_count": 21, "embedding_model": "e"}

    def test_legacy_run_falls_back_to_m2_agent_snapshot(self):
        """옛 판 agent_baseline엔 top_k가 없다. chunk_count 34는 문서 10개를 500자로 잘랐을 때만 나온다."""
        summary, source = baseline_retrieval_summary(
            {"system_prompt": "p", "model": "m"},
            {"top_k": 5, "chunk_count": 34, "embedding_model": "text-embedding-3-small"},
        )
        assert source == "m2_measurement"
        assert summary == {
            "top_k": 5,
            "chunk_size": 500,
            "chunk_count": 34,
            "embedding_model": "text-embedding-3-small",
        }

    def test_unknown_chunk_count_leaves_chunk_size_none(self):
        summary, _ = baseline_retrieval_summary(None, {"top_k": 5, "chunk_count": 40})
        assert summary["chunk_size"] is None

    def test_nothing_known_returns_none(self):
        assert baseline_retrieval_summary(None, None) == (None, None)
        assert baseline_retrieval_summary({"model": "m"}, {}) == (None, None)
