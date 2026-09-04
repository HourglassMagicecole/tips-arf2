"""PipelineNodeRegistry + MetricRegistry 단위 테스트.

Task 1, 2: 노드/모듈/지표 레지스트리 검증.

Mock: 없음 (순수 Python 레지스트리, 외부 의존 없음)
Internal: PipelineNodeRegistry, MetricRegistry, ModuleInfo -- 실제 객체 사용
"""

from __future__ import annotations

import pytest

from core.exceptions import OptimizationError
from modules.m3.pipeline_registry import MetricRegistry, ModuleInfo, PipelineNodeRegistry


@pytest.fixture(autouse=True)
def _reset_registry_availability() -> None:
    """각 테스트 전에 레지스트리 가용성 상태를 초기화한다."""
    PipelineNodeRegistry._availability_applied = False
    for modules in PipelineNodeRegistry._REGISTRY.values():
        for module_info in modules:
            module_info.is_available = True
            module_info.missing_env_vars = []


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
            ("passage_augmenter", 2),
            ("passage_reranker", 17),
            ("passage_filter", 6),
            ("passage_compressor", 4),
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

    def test_passage_augmenter_module_types(self) -> None:
        """passage_augmenter 모듈 타입이 정확하다."""
        modules = set(PipelineNodeRegistry.get_available_modules("passage_augmenter"))
        expected = {"prev_next_augmenter", "pass_passage_augmenter"}
        assert modules == expected

    def test_passage_reranker_contains_key_modules(self) -> None:
        """passage_reranker에 핵심 모듈들이 포함된다."""
        modules = set(PipelineNodeRegistry.get_available_modules("passage_reranker"))
        key_modules = {
            "upr",
            "tart",
            "monot5",
            "koreranker",
            "pass_reranker",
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
            "mixedbreadai_reranker",
        }
        assert modules == key_modules

    def test_passage_filter_contains_passthrough_modules(self) -> None:
        """passage_filter에 pass/filter cutoff 계열 모듈이 포함된다."""
        modules = set(PipelineNodeRegistry.get_available_modules("passage_filter"))
        assert {"pass_passage_filter", "percentile_cutoff"}.issubset(modules)

    def test_passage_compressor_contains_passthrough_module(self) -> None:
        """passage_compressor에 pass_compressor가 포함된다."""
        modules = set(PipelineNodeRegistry.get_available_modules("passage_compressor"))
        assert "pass_compressor" in modules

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

    def test_cohere_reranker_has_required_env_requirement(self) -> None:
        """cohere_reranker는 API 키 환경변수 요구사항을 가진다."""
        env_requirements = PipelineNodeRegistry.get_module_env_requirements("passage_reranker", "cohere_reranker")
        assert env_requirements == (("COHERE_API_KEY", "CO_API_KEY"),)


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

    def test_validate_module_type_alias_is_accepted(self) -> None:
        """이전 alias 이름도 정규화되어 허용된다."""
        PipelineNodeRegistry.validate_module_type("passage_reranker", "ko_reranker")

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

    def test_normalize_module_type_alias(self) -> None:
        """별칭 module_type은 실제 AutoRAG 이름으로 정규화된다."""
        normalized = PipelineNodeRegistry.normalize_module_type("passage_reranker", "mixedbread_reranker")
        assert normalized == "mixedbreadai_reranker"

    def test_expand_node_modules_auto_includes_hybrid_prerequisites(self) -> None:
        """hybrid retrieval 선택 시 bm25, vectordb가 자동 포함된다."""
        expanded = PipelineNodeRegistry.expand_node_modules("retrieval", ["hybrid_rrf"])
        assert expanded == ["bm25", "vectordb", "hybrid_rrf"]

    def test_validate_pipeline_compatibility_accepts_hybrid_without_prerequisites(self) -> None:
        """hybrid prerequisite는 expand_node_modules에서 자동 포함되므로 검증만 통과한다."""
        PipelineNodeRegistry.validate_pipeline_compatibility(
            {
                "retrieval": ["hybrid_rrf"],
            }
        )

    def test_validate_pipeline_compatibility_accepts_hybrid_with_prerequisites(self) -> None:
        """hybrid retrieval + prerequisite 조합은 허용된다."""
        PipelineNodeRegistry.validate_pipeline_compatibility(
            {
                "retrieval": ["bm25", "vectordb", "hybrid_rrf"],
            }
        )


# ==============================================================================
# MetricRegistry
# ==============================================================================


class TestMetricRegistryCategories:
    """Task 2: 카테고리 목록 검증."""

    def test_returns_2_categories(self) -> None:
        """2개 카테고리가 반환된다."""
        assert len(MetricRegistry.get_all_categories()) == 2

    def test_contains_expected_categories(self) -> None:
        """ragas, custom 카테고리가 포함된다."""
        assert set(MetricRegistry.get_all_categories()) == {"ragas", "custom"}


class TestMetricRegistryByCategory:
    """Task 2: 카테고리별 지표 검증."""

    def test_ragas_has_5_metrics(self) -> None:
        metrics = MetricRegistry.get_metrics_by_category("ragas")
        assert len(metrics) == 5

    def test_ragas_metric_values(self) -> None:
        metrics = set(MetricRegistry.get_metrics_by_category("ragas"))
        expected = {
            "faithfulness",
            "answer_relevancy",
            "context_precision",
            "context_recall",
            "semantic_similarity",
        }
        assert metrics == expected

    def test_custom_has_2_metrics(self) -> None:
        metrics = MetricRegistry.get_metrics_by_category("custom")
        assert len(metrics) == 2

    def test_custom_metric_values(self) -> None:
        metrics = set(MetricRegistry.get_metrics_by_category("custom"))
        expected = {"context_f1", "ndcg"}
        assert metrics == expected

    def test_old_categories_removed(self) -> None:
        """retrieval, generation, token 카테고리는 제거되어 OptimizationError가 발생한다."""
        for category in ("retrieval", "generation", "token"):
            with pytest.raises(OptimizationError) as exc_info:
                MetricRegistry.get_metrics_by_category(category)
            assert exc_info.value.error_code == "INVALID_METRIC_CATEGORY"

    def test_invalid_category_raises_optimization_error(self) -> None:
        with pytest.raises(OptimizationError) as exc_info:
            MetricRegistry.get_metrics_by_category("nonexistent")
        assert exc_info.value.error_code == "INVALID_METRIC_CATEGORY"


class TestMetricRegistryAllMetrics:
    """Task 2: 전체 지표 목록 검증."""

    def test_returns_7_metrics(self) -> None:
        assert len(MetricRegistry.get_all_metrics()) == 7

    def test_superset_of_all_categories(self) -> None:
        all_metrics = set(MetricRegistry.get_all_metrics())
        for category in MetricRegistry.get_all_categories():
            category_metrics = set(MetricRegistry.get_metrics_by_category(category))
            assert category_metrics.issubset(all_metrics)

    def test_returns_baseline_comparable_metrics(self) -> None:
        """모든 메트릭이 baseline 비교 가능하다."""
        comparable = MetricRegistry.get_baseline_comparable_metrics()
        assert set(comparable) == {
            "faithfulness",
            "answer_relevancy",
            "context_precision",
            "context_recall",
            "semantic_similarity",
            "context_f1",
            "ndcg",
        }

    def test_filters_requested_metrics_for_baseline_comparable_subset(self) -> None:
        comparable = MetricRegistry.get_baseline_comparable_metrics(["context_f1", "faithfulness", "ndcg"])
        assert set(comparable) == {"context_f1", "faithfulness", "ndcg"}


class TestMetricRegistryValidation:
    """Task 2: 지표 유효성 검증."""

    def test_valid_metrics_pass(self) -> None:
        MetricRegistry.validate_metrics(["faithfulness", "context_f1"])

    def test_single_metric_valid(self) -> None:
        MetricRegistry.validate_metrics(["ndcg"])

    def test_empty_list_raises_error(self) -> None:
        with pytest.raises(OptimizationError) as exc_info:
            MetricRegistry.validate_metrics([])
        assert exc_info.value.error_code == "NO_METRICS_SELECTED"

    def test_invalid_metric_raises_error(self) -> None:
        with pytest.raises(OptimizationError) as exc_info:
            MetricRegistry.validate_metrics(["faithfulness", "nonexistent"])
        assert exc_info.value.error_code == "INVALID_METRIC"

    def test_all_invalid_raises_error(self) -> None:
        with pytest.raises(OptimizationError) as exc_info:
            MetricRegistry.validate_metrics(["fake1", "fake2"])
        assert exc_info.value.error_code == "INVALID_METRIC"


# ==============================================================================
# GPU 가용성 검사
# ==============================================================================


class TestPipelineNodeRegistryGpuAvailability:
    """GPU 필요 모듈의 is_available=False 검증."""

    GPU_MODULES = [
        ("passage_reranker", "monot5"),
        ("passage_reranker", "koreranker"),
        ("passage_reranker", "colbert_reranker"),
        ("passage_reranker", "sentence_transformer_reranker"),
        ("passage_reranker", "flag_embedding_reranker"),
        ("passage_reranker", "flag_embedding_llm_reranker"),
        ("passage_reranker", "upr"),
        ("passage_reranker", "tart"),
        ("passage_reranker", "openvino_reranker"),
        ("passage_compressor", "longllmlingua"),
        ("generator", "vllm"),
        ("generator", "vllm_api"),
    ]

    @pytest.mark.parametrize("node_type,module_type", GPU_MODULES)
    def test_gpu_module_is_unavailable(self, node_type: str, module_type: str) -> None:
        """GPU 필요 모듈은 is_available=False이다."""
        info = PipelineNodeRegistry.get_module_info(node_type, module_type)
        assert info.is_available is False

    @pytest.mark.parametrize("node_type,module_type", GPU_MODULES)
    def test_gpu_module_has_gpu_missing_env_var(self, node_type: str, module_type: str) -> None:
        """GPU 필요 모듈은 missing_env_vars에 GPU 안내가 포함된다."""
        info = PipelineNodeRegistry.get_module_info(node_type, module_type)
        assert any("GPU" in var for var in info.missing_env_vars)

    def test_non_gpu_reranker_is_available(self) -> None:
        """GPU가 필요 없는 reranker는 is_available=True이다."""
        non_gpu_rerankers = {"pass_reranker", "rankgpt", "flashrank_reranker", "time_reranker"}
        for module_type in non_gpu_rerankers:
            info = PipelineNodeRegistry.get_module_info("passage_reranker", module_type)
            assert info.is_available is True, f"{module_type} should be available"

    def test_non_gpu_generator_is_available(self) -> None:
        """GPU가 필요 없는 generator는 is_available=True이다."""
        info = PipelineNodeRegistry.get_module_info("generator", "llama_index_llm")
        assert info.is_available is True
        info = PipelineNodeRegistry.get_module_info("generator", "openai_llm")
        assert info.is_available is True


class TestHelperLlmModelDefaults:
    """generator 밖에서 LLM을 부르는 모듈(질의 확장·rankgpt·압축)과 openai_llm의 기본 모델은 운영 모델 하나로 통일한다
    (2026-09-03 사용자 결정: 판 전체가 같은 모델로 돌아야 결과를 읽기 쉽다)."""

    def test_every_helper_gpt_default_is_the_operating_model(self):
        from modules.m3.pipeline_registry import PipelineNodeRegistry

        seen = {}
        # generator는 설정(M3_GENERATOR_LLM_MODEL / DEFAULT_LLM_MODEL)이 덮어쓰므로 여기서 안 본다
        for node_type in (t for t in PipelineNodeRegistry.get_all_node_types() if t != "generator"):
            for module_type in PipelineNodeRegistry.get_available_modules(node_type):
                params = PipelineNodeRegistry.get_module_info(node_type, module_type).default_parameters
                for key in ("model", "chat_model", "llm"):
                    value = params.get(key)
                    if isinstance(value, str) and value.startswith("gpt-"):
                        seen[f"{node_type}/{module_type}.{key}"] = value
        assert seen, "gpt 기본값이 하나도 없다 — 검사 대상이 사라졌다"
        assert set(seen.values()) == {"gpt-5.6-luna"}, seen
