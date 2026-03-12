"""M3 최적화 페이지 session_state 유틸리티 테스트."""

from __future__ import annotations

from frontend.components.m3_config_utils import (
    build_auto_recommendation_rows,
    build_candidate_summary_rows,
    build_node_widget_state_updates,
    format_metric_scores,
    format_parameter_value,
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
        candidates = parse_search_candidates("5, 10, 20", 10)

        assert candidates == [5, 10, 20]

    def test_resolve_parameter_input_prefers_candidate_list_when_present(self) -> None:
        resolved = resolve_parameter_input(10, "5, 10, 20")

        assert resolved == [5, 10, 20]

    def test_format_parameter_value_renders_list_as_comma_separated_text(self) -> None:
        assert format_parameter_value([5, 10, 20]) == "5, 10, 20"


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

    def test_returns_warning_when_hybrid_missing_required_retrieval_modules(self) -> None:
        warning = get_pipeline_contract_warning(
            {
                "retrieval": {"modules": [{"module_type": "hybrid_rrf", "parameters": {}}]},
            }
        )

        assert warning is not None
        assert "bm25" in warning
        assert "vectordb" in warning

    def test_returns_warning_when_post_retrieve_node_has_no_hybrid(self) -> None:
        warning = get_pipeline_contract_warning(
            {
                "retrieval": {"modules": [{"module_type": "bm25", "parameters": {}}]},
                "passage_reranker": {"modules": [{"module_type": "koreranker", "parameters": {}}]},
            }
        )

        assert warning is not None
        assert "passage_reranker" in warning
        assert "hybrid_rrf" in warning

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
