"""PipelineNodeRegistry + MetricRegistry 단위 테스트.

Task 1, 2: 노드/모듈/지표 레지스트리 검증.

Mock: 없음 (순수 Python 레지스트리, 외부 의존 없음)
Internal: PipelineNodeRegistry, MetricRegistry, ModuleInfo -- 실제 객체 사용
"""

from __future__ import annotations

import pytest

from core.exceptions import OptimizationError
from modules.m3.pipeline_registry import MetricRegistry, ModuleInfo, PipelineNodeRegistry

# ==============================================================================
# PipelineNodeRegistry
# ==============================================================================


class TestPipelineNodeRegistryNodeTypes:
    """Task 1: 노드 타입 목록 검증."""

    def test_returns_8_node_types(self) -> None:
        """8개 노드 타입이 반환된다."""
        assert len(PipelineNodeRegistry.get_all_node_types()) == 8

    def test_contains_all_expected_types(self) -> None:
        """8개 표준 노드 타입이 모두 포함된다."""
        expected = {
            "query_expansion",
            "retrieval",
            "passage_augmenter",
            "passage_reranker",
            "passage_filter",
            "passage_compressor",
            "prompt_maker",
            "generator",
        }
        assert set(PipelineNodeRegistry.get_all_node_types()) == expected

    def test_return_type_is_list(self) -> None:
        """반환 타입이 list이다."""
        result = PipelineNodeRegistry.get_all_node_types()
        assert isinstance(result, list)


class TestPipelineNodeRegistryModules:
    """Task 1: 노드별 모듈 목록 검증."""

    @pytest.mark.parametrize(
        "node_type,expected_count",
        [
            ("query_expansion", 4),
            ("retrieval", 4),
            ("passage_augmenter", 1),
            ("passage_reranker", 16),
            ("passage_filter", 4),
            ("passage_compressor", 3),
            ("prompt_maker", 4),
            ("generator", 4),
        ],
    )
    def test_module_count_per_node(self, node_type: str, expected_count: int) -> None:
        """각 노드의 모듈 수가 정확하다."""
        modules = PipelineNodeRegistry.get_available_modules(node_type)
        assert len(modules) == expected_count

    def test_query_expansion_module_types(self) -> None:
        """query_expansion 모듈 타입이 정확하다."""
        modules = set(PipelineNodeRegistry.get_available_modules("query_expansion"))
        expected = {"query_decompose", "hyde", "multi_query_expansion", "pass_query_expansion"}
        assert modules == expected

    def test_retrieval_module_types(self) -> None:
        """retrieval 모듈 타입이 정확하다."""
        modules = set(PipelineNodeRegistry.get_available_modules("retrieval"))
        expected = {"bm25", "vectordb", "hybrid_rrf", "hybrid_cc"}
        assert modules == expected

    def test_passage_reranker_contains_key_modules(self) -> None:
        """passage_reranker에 핵심 모듈들이 포함된다."""
        modules = set(PipelineNodeRegistry.get_available_modules("passage_reranker"))
        key_modules = {
            "upr",
            "tart",
            "monot5",
            "ko_reranker",
            "cohere_reranker",
            "rankgpt",
            "jina_reranker",
            "colbert_reranker",
            "sentence_transformer_reranker",
            "flag_embedding_reranker",
            "flag_embedding_llm_reranker",
            "flashrank_reranker",
            "time_reranker",
            "openvino_reranker",
            "voyageai_reranker",
            "mixedbread_reranker",
        }
        assert modules == key_modules

    def test_return_type_is_list_of_str(self) -> None:
        """반환 타입이 list[str]이다."""
        modules = PipelineNodeRegistry.get_available_modules("retrieval")
        assert all(isinstance(m, str) for m in modules)


class TestPipelineNodeRegistryModuleInfo:
    """Task 1: 모듈 상세 정보 검증."""

    def test_returns_module_info_instance(self) -> None:
        """ModuleInfo 인스턴스를 반환한다."""
        info = PipelineNodeRegistry.get_module_info("retrieval", "bm25")
        assert isinstance(info, ModuleInfo)

    def test_module_type_matches(self) -> None:
        """module_type이 요청과 일치한다."""
        info = PipelineNodeRegistry.get_module_info("retrieval", "vectordb")
        assert info.module_type == "vectordb"

    def test_has_description(self) -> None:
        """description이 비어 있지 않다."""
        info = PipelineNodeRegistry.get_module_info("retrieval", "bm25")
        assert isinstance(info.description, str)
        assert len(info.description) > 0

    def test_has_default_parameters(self) -> None:
        """default_parameters가 dict이다."""
        info = PipelineNodeRegistry.get_module_info("retrieval", "bm25")
        assert isinstance(info.default_parameters, dict)

    def test_bm25_has_top_k_parameter(self) -> None:
        """bm25의 default_parameters에 top_k가 있다."""
        info = PipelineNodeRegistry.get_module_info("retrieval", "bm25")
        assert "top_k" in info.default_parameters


class TestPipelineNodeRegistryErrors:
    """Task 1: 에러 처리 검증."""

    def test_invalid_node_type_raises_optimization_error(self) -> None:
        """유효하지 않은 node_type에 OptimizationError가 발생한다."""
        with pytest.raises(OptimizationError) as exc_info:
            PipelineNodeRegistry.get_available_modules("nonexistent")
        assert exc_info.value.error_code == "INVALID_NODE_TYPE"

    def test_invalid_module_type_raises_optimization_error(self) -> None:
        """유효하지 않은 module_type에 OptimizationError가 발생한다."""
        with pytest.raises(OptimizationError) as exc_info:
            PipelineNodeRegistry.get_module_info("retrieval", "nonexistent")
        assert exc_info.value.error_code == "INVALID_MODULE_TYPE"

    def test_validate_node_type_valid(self) -> None:
        """유효한 node_type은 예외 없이 통과한다."""
        PipelineNodeRegistry.validate_node_type("retrieval")

    def test_validate_node_type_invalid(self) -> None:
        """유효하지 않은 node_type에 OptimizationError가 발생한다."""
        with pytest.raises(OptimizationError) as exc_info:
            PipelineNodeRegistry.validate_node_type("wrong_type")
        assert exc_info.value.error_code == "INVALID_NODE_TYPE"

    def test_validate_module_type_valid(self) -> None:
        """유효한 모듈 조합은 예외 없이 통과한다."""
        PipelineNodeRegistry.validate_module_type("retrieval", "bm25")

    def test_validate_module_type_invalid(self) -> None:
        """유효하지 않은 module_type에 OptimizationError가 발생한다."""
        with pytest.raises(OptimizationError) as exc_info:
            PipelineNodeRegistry.validate_module_type("retrieval", "nonexistent")
        assert exc_info.value.error_code == "INVALID_MODULE_TYPE"

    def test_get_module_info_invalid_node_type(self) -> None:
        """get_module_info에서 잘못된 node_type이면 INVALID_NODE_TYPE."""
        with pytest.raises(OptimizationError) as exc_info:
            PipelineNodeRegistry.get_module_info("bad_node", "bm25")
        assert exc_info.value.error_code == "INVALID_NODE_TYPE"


# ==============================================================================
# MetricRegistry
# ==============================================================================


class TestMetricRegistryCategories:
    """Task 2: 카테고리 목록 검증."""

    def test_returns_3_categories(self) -> None:
        """3개 카테고리가 반환된다."""
        assert len(MetricRegistry.get_all_categories()) == 3

    def test_contains_expected_categories(self) -> None:
        """retrieval, token, generation 카테고리가 포함된다."""
        assert set(MetricRegistry.get_all_categories()) == {"retrieval", "token", "generation"}


class TestMetricRegistryByCategory:
    """Task 2: 카테고리별 지표 검증."""

    def test_retrieval_has_5_metrics(self) -> None:
        metrics = MetricRegistry.get_metrics_by_category("retrieval")
        assert len(metrics) == 5

    def test_retrieval_metric_values(self) -> None:
        metrics = set(MetricRegistry.get_metrics_by_category("retrieval"))
        expected = {"retrieval_f1", "retrieval_recall", "retrieval_precision", "retrieval_ndcg", "retrieval_mrr"}
        assert metrics == expected

    def test_token_has_3_metrics(self) -> None:
        metrics = MetricRegistry.get_metrics_by_category("token")
        assert len(metrics) == 3

    def test_token_metric_values(self) -> None:
        metrics = set(MetricRegistry.get_metrics_by_category("token"))
        expected = {"token_f1", "token_recall", "token_precision"}
        assert metrics == expected

    def test_generation_has_6_metrics(self) -> None:
        metrics = MetricRegistry.get_metrics_by_category("generation")
        assert len(metrics) == 6

    def test_generation_metric_values(self) -> None:
        metrics = set(MetricRegistry.get_metrics_by_category("generation"))
        expected = {"bleu", "meteor", "rouge", "sem_score", "g_eval", "bert_score"}
        assert metrics == expected

    def test_invalid_category_raises_optimization_error(self) -> None:
        with pytest.raises(OptimizationError) as exc_info:
            MetricRegistry.get_metrics_by_category("nonexistent")
        assert exc_info.value.error_code == "INVALID_METRIC_CATEGORY"


class TestMetricRegistryAllMetrics:
    """Task 2: 전체 지표 목록 검증."""

    def test_returns_14_metrics(self) -> None:
        assert len(MetricRegistry.get_all_metrics()) == 14

    def test_superset_of_all_categories(self) -> None:
        all_metrics = set(MetricRegistry.get_all_metrics())
        for category in MetricRegistry.get_all_categories():
            category_metrics = set(MetricRegistry.get_metrics_by_category(category))
            assert category_metrics.issubset(all_metrics)


class TestMetricRegistryValidation:
    """Task 2: 지표 유효성 검증."""

    def test_valid_metrics_pass(self) -> None:
        MetricRegistry.validate_metrics(["retrieval_f1", "meteor"])

    def test_single_metric_valid(self) -> None:
        MetricRegistry.validate_metrics(["bleu"])

    def test_empty_list_raises_error(self) -> None:
        with pytest.raises(OptimizationError) as exc_info:
            MetricRegistry.validate_metrics([])
        assert exc_info.value.error_code == "NO_METRICS_SELECTED"

    def test_invalid_metric_raises_error(self) -> None:
        with pytest.raises(OptimizationError) as exc_info:
            MetricRegistry.validate_metrics(["retrieval_f1", "nonexistent"])
        assert exc_info.value.error_code == "INVALID_METRIC"

    def test_all_invalid_raises_error(self) -> None:
        with pytest.raises(OptimizationError) as exc_info:
            MetricRegistry.validate_metrics(["fake1", "fake2"])
        assert exc_info.value.error_code == "INVALID_METRIC"
