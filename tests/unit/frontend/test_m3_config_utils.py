"""M3 최적화 페이지 session_state 유틸리티 테스트."""

from __future__ import annotations

from frontend.components.m3_config_utils import (
    build_auto_recommendation_rows,
    build_candidate_summary_rows,
    build_node_widget_state_updates,
    format_metric_scores,
    format_parameter_value,
    get_pipeline_auto_adjust_info,
    get_pipeline_contract_warning,
    normalize_node_selections,
    parse_search_candidates,
    resolve_parameter_input,
    serialize_node_selections,
    split_metric_scores,
)


class TestNormalizeNodeSelections:
    def test_normalizes_legacy_single_module_shape(self) -> None:
        raw = {
            "retrieval": {
                "module_type": "bm25",
                "parameters": {"top_k": 10},
            }
        }

        normalized = normalize_node_selections(raw)

        assert normalized == {
            "retrieval": {
                "modules": [
                    {
                        "module_type": "bm25",
                        "parameters": {"top_k": 10},
                    }
                ]
            }
        }

    def test_normalizes_api_node_list_shape(self) -> None:
        raw = [
            {
                "node_type": "retrieval",
                "modules": [
                    {"module_type": "bm25", "parameters": {"top_k": 10}},
                    {"module_type": "hybrid_rrf", "parameters": {"weight": 60}},
                ],
            }
        ]

        normalized = normalize_node_selections(raw)

        assert [module["module_type"] for module in normalized["retrieval"]["modules"]] == [
            "bm25",
            "hybrid_rrf",
        ]


class TestSerializeNodeSelections:
    def test_serializes_multi_module_selection(self) -> None:
        node_selections = {
            "retrieval": {
                "modules": [
                    {"module_type": "bm25", "parameters": {"top_k": 10}},
                    {"module_type": "hybrid_rrf", "parameters": {"weight": 60}},
                ]
            }
        }

        serialized = serialize_node_selections(node_selections)

        assert serialized == [
            {
                "node_type": "retrieval",
                "modules": [
                    {"module_type": "bm25", "parameters": {"top_k": 10}},
                    {"module_type": "hybrid_rrf", "parameters": {"weight": 60}},
                ],
            }
        ]


class TestBuildNodeWidgetStateUpdates:
    def test_creates_widget_keys_for_modules_and_parameters(self) -> None:
        node_selections = {
            "retrieval": {
                "modules": [
                    {"module_type": "bm25", "parameters": {"top_k": 10}},
                    {"module_type": "hybrid_rrf", "parameters": {"weight": 60}},
                ]
            }
        }

        updates = build_node_widget_state_updates(node_selections)

        assert updates["m3_node_retrieval_include"] is True
        assert updates["m3_node_retrieval_modules"] == ["bm25", "hybrid_rrf"]
        assert updates["m3_param_retrieval_bm25_top_k"] == 10
        assert updates["m3_param_retrieval_hybrid_rrf_weight"] == 60


class TestBuildCandidateSummaryRows:
    def test_summarizes_candidate_count_per_node(self) -> None:
        node_selections = {
            "retrieval": {
                "modules": [
                    {"module_type": "bm25", "parameters": {"top_k": 10}},
                    {"module_type": "vectordb", "parameters": {"top_k": 10}},
                    {"module_type": "hybrid_rrf", "parameters": {"weight": 60}},
                ]
            },
            "generator": {
                "modules": [
                    {"module_type": "openai_llm", "parameters": {"model": "gpt-4o-mini"}},
                ]
            },
        }

        rows = build_candidate_summary_rows(node_selections)

        assert rows == [
            {
                "node_type": "retrieval",
                "candidate_count": 3,
                "module_types": "bm25, vectordb, hybrid_rrf",
            },
            {
                "node_type": "generator",
                "candidate_count": 1,
                "module_types": "openai_llm",
            },
        ]


class TestParameterSearchCandidates:
    def test_parses_numeric_candidates_from_comma_separated_input(self) -> None:
        candidates = parse_search_candidates("5, 10, 20")

        assert candidates == [5, 10, 20]

    def test_resolve_parameter_input_returns_candidate_list(self) -> None:
        resolved = resolve_parameter_input(param_name="top_k", search_candidates="5, 10, 20")

        assert resolved == [5, 10, 20]

    def test_format_parameter_value_renders_list_as_comma_separated_text(self) -> None:
        assert format_parameter_value([5, 10, 20]) == "5, 10, 20"


class TestResolveParameterInputSimplified:
    """M3-D4 Task 11: resolve_parameter_input에서 fixed_value 제거, param_name + search_candidates만 사용."""

    def test_no_fixed_value_parameter_in_resolve(self) -> None:
        """resolve_parameter_input 시그니처에 fixed_value가 없다."""
        import inspect

        sig = inspect.signature(resolve_parameter_input)
        assert "fixed_value" not in sig.parameters

    def test_has_param_name_and_search_candidates(self) -> None:
        """resolve_parameter_input에 param_name, search_candidates 파라미터가 있다."""
        import inspect

        sig = inspect.signature(resolve_parameter_input)
        assert "param_name" in sig.parameters
        assert "search_candidates" in sig.parameters

    def test_returns_list_for_valid_candidates(self) -> None:
        """resolve_parameter_input(param_name='top_k', search_candidates='10, 20, 30') → [10, 20, 30]."""
        result = resolve_parameter_input(param_name="top_k", search_candidates="10, 20, 30")
        assert result == [10, 20, 30]

    def test_returns_empty_list_for_empty_input(self) -> None:
        """resolve_parameter_input(param_name='top_k', search_candidates='') → []."""
        result = resolve_parameter_input(param_name="top_k", search_candidates="")
        assert result == []

    def test_returns_float_candidates(self) -> None:
        """소수점 후보가 float으로 파싱된다."""
        result = resolve_parameter_input(param_name="weight", search_candidates="0.5, 0.7, 0.9")
        assert result == [0.5, 0.7, 0.9]

    def test_returns_string_candidates(self) -> None:
        """문자열 후보가 str로 유지된다."""
        result = resolve_parameter_input(param_name="model", search_candidates="gpt-4o, gpt-4o-mini")
        assert result == ["gpt-4o", "gpt-4o-mini"]

    def test_no_fixed_value_in_parse_search_candidates(self) -> None:
        """parse_search_candidates 시그니처에도 fixed_value가 없다."""
        import inspect

        sig = inspect.signature(parse_search_candidates)
        assert "fixed_value" not in sig.parameters


class TestAutoRecommendationRows:
    def test_builds_recommendations_for_weak_retrieval_and_generation_metrics(self) -> None:
        rows = build_auto_recommendation_rows(
            {
                "context_precision": 0.45,
                "answer_relevancy": 0.52,
            }
        )

        assert rows == [
            {
                "focus_area": "retrieval",
                "recommended_nodes": ["retrieval"],
                "trigger_metrics": "context_precision=0.45",
                "source": "M2 aggregate_metrics (< 0.70)",
            },
            {
                "focus_area": "generation",
                "recommended_nodes": ["prompt_maker", "generator"],
                "trigger_metrics": "answer_relevancy=0.52",
                "source": "M2 aggregate_metrics (< 0.70)",
            },
        ]

    def test_returns_empty_when_metrics_are_healthy(self) -> None:
        rows = build_auto_recommendation_rows(
            {
                "context_precision": 0.80,
                "answer_relevancy": 0.82,
            }
        )

        assert rows == []


class TestMetricScoreFormatting:
    def test_split_metric_scores_separates_objective_from_reference(self) -> None:
        objective_scores, reference_scores = split_metric_scores(
            {"context_precision": 0.76, "bleu": 0.22},
            ["context_precision"],
        )

        assert objective_scores == {"context_precision": 0.76}
        assert reference_scores == {"bleu": 0.22}

    def test_format_metric_scores_renders_named_scores(self) -> None:
        rendered = format_metric_scores({"context_precision": 0.76, "bleu": 0.22})

        assert rendered == "bleu=0.2200, context_precision=0.7600"


class TestGetPipelineContractWarning:
    def test_returns_warning_when_generator_has_no_prompt_maker(self) -> None:
        warning = get_pipeline_contract_warning(
            {
                "retrieval": {"modules": [{"module_type": "bm25", "parameters": {}}]},
                "generator": {"modules": [{"module_type": "openai_llm", "parameters": {}}]},
            }
        )

        assert warning is not None
        assert "prompt_maker" in warning

    def test_returns_none_when_hybrid_missing_prerequisites(self) -> None:
        """hybrid prerequisite 누락은 자동 보정 대상이므로 warning이 아니다."""
        warning = get_pipeline_contract_warning(
            {
                "retrieval": {"modules": [{"module_type": "hybrid_rrf", "parameters": {}}]},
            }
        )

        assert warning is None

    def test_returns_none_when_post_retrieve_node_has_no_hybrid(self) -> None:
        """middle node + non-hybrid는 자동 보정 대상이므로 warning이 아니다."""
        warning = get_pipeline_contract_warning(
            {
                "retrieval": {"modules": [{"module_type": "bm25", "parameters": {}}]},
                "passage_reranker": {"modules": [{"module_type": "koreranker", "parameters": {}}]},
            }
        )

        assert warning is None

    def test_returns_none_for_supported_contract(self) -> None:
        warning = get_pipeline_contract_warning(
            {
                "retrieval": {
                    "modules": [
                        {"module_type": "bm25", "parameters": {}},
                        {"module_type": "vectordb", "parameters": {}},
                        {"module_type": "hybrid_rrf", "parameters": {}},
                    ]
                },
                "prompt_maker": {"modules": [{"module_type": "fstring", "parameters": {}}]},
                "generator": {"modules": [{"module_type": "openai_llm", "parameters": {}}]},
            }
        )

        assert warning is None


class TestGetPipelineAutoAdjustInfo:
    def test_returns_info_when_hybrid_missing_prerequisites(self) -> None:
        info = get_pipeline_auto_adjust_info(
            {
                "retrieval": {"modules": [{"module_type": "hybrid_rrf", "parameters": {}}]},
            }
        )

        assert info is not None
        assert "자동 추가" in info

    def test_returns_info_when_middle_node_needs_hybrid(self) -> None:
        info = get_pipeline_auto_adjust_info(
            {
                "retrieval": {"modules": [{"module_type": "bm25", "parameters": {}}]},
                "passage_reranker": {"modules": [{"module_type": "koreranker", "parameters": {}}]},
            }
        )

        assert info is not None
        assert "passage_reranker" in info
        assert "자동 추가" in info

    def test_returns_info_when_special_prompt_maker_needs_hybrid(self) -> None:
        info = get_pipeline_auto_adjust_info(
            {
                "retrieval": {"modules": [{"module_type": "bm25", "parameters": {}}]},
                "prompt_maker": {"modules": [{"module_type": "long_context_reorder", "parameters": {}}]},
            }
        )

        assert info is not None
        assert "long_context_reorder" in info
        assert "자동 추가" in info

    def test_returns_none_when_no_adjustment_needed(self) -> None:
        info = get_pipeline_auto_adjust_info(
            {
                "retrieval": {
                    "modules": [
                        {"module_type": "bm25", "parameters": {}},
                        {"module_type": "vectordb", "parameters": {}},
                        {"module_type": "hybrid_rrf", "parameters": {}},
                    ]
                },
                "prompt_maker": {"modules": [{"module_type": "fstring", "parameters": {}}]},
            }
        )

        assert info is None
