"""Story 4.2 인수 테스트 -- AC-1 시나리오 1, 4: PipelineNodeRegistry & MetricRegistry 없는 상태.

RED 상태: 구현 전 실패해야 함.
PipelineNodeRegistry, MetricRegistry 모듈이 아직 존재하지 않으므로 ImportError로 실패한다.

Tests verify:
  - PipelineNodeRegistry.get_all_node_types() -> 8개 노드 반환
  - PipelineNodeRegistry.get_available_modules(node_type) -> 노드별 모듈 목록
    - query_expansion: 4종
    - retrieval: 4종
    - passage_augmenter: 2종
    - passage_reranker: 17종
    - passage_filter: 6종
    - passage_compressor: 4종
    - prompt_maker: 4종
    - generator: 4종
  - PipelineNodeRegistry.get_module_info() -> ModuleInfo (description, default_parameters)
  - 잘못된 node_type -> OptimizationError
  - 잘못된 module_type -> OptimizationError

Mock: 없음 (순수 Python 레지스트리, 외부 의존 없음)
Internal: PipelineNodeRegistry, ModuleInfo -- 실제 객체 사용
"""

from __future__ import annotations

import pytest

from core.exceptions import OptimizationError
from modules.m3.pipeline_registry import ModuleInfo, PipelineNodeRegistry

# ==============================================================================
# PipelineNodeRegistry: 노드 타입 목록
# ==============================================================================


@pytest.mark.acceptance
class TestPipelineNodeRegistryNodeTypes:
    """AC-1 시나리오 1: 8개 노드 타입 전체 조회."""

    def test_get_all_node_types_returns_8_nodes(self) -> None:
        """get_all_node_types()는 8개 노드 타입을 반환한다."""
        node_types = PipelineNodeRegistry.get_all_node_types()
        assert len(node_types) == 8

    def test_get_all_node_types_contains_expected_types(self) -> None:
        """get_all_node_types()에 8개 표준 노드 타입이 모두 포함된다."""
        node_types = set(PipelineNodeRegistry.get_all_node_types())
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
        assert node_types == expected


# ==============================================================================
# PipelineNodeRegistry: 노드별 모듈 목록
# ==============================================================================


@pytest.mark.acceptance
class TestPipelineNodeRegistryModules:
    """AC-1 시나리오 1: 노드별 사용 가능한 모듈 목록 조회."""

    def test_query_expansion_has_4_modules(self) -> None:
        """query_expansion 노드는 4종 모듈을 제공한다."""
        modules = PipelineNodeRegistry.get_available_modules("query_expansion")
        assert len(modules) == 4

    def test_query_expansion_module_types(self) -> None:
        """query_expansion 모듈 타입이 정확하다."""
        modules = set(PipelineNodeRegistry.get_available_modules("query_expansion"))
        expected = {
            "query_decompose",
            "hyde",
            "multi_query_expansion",
            "pass_query_expansion",
        }
        assert modules == expected

    def test_retrieval_has_4_modules(self) -> None:
        """retrieval 노드는 4종 모듈을 제공한다."""
        modules = PipelineNodeRegistry.get_available_modules("retrieval")
        assert len(modules) == 4

    def test_retrieval_module_types(self) -> None:
        """retrieval 모듈 타입이 정확하다."""
        modules = set(PipelineNodeRegistry.get_available_modules("retrieval"))
        expected = {"bm25", "vectordb", "hybrid_rrf", "hybrid_cc"}
        assert modules == expected

    def test_passage_augmenter_has_2_modules(self) -> None:
        """passage_augmenter 노드는 2종 모듈을 제공한다."""
        modules = PipelineNodeRegistry.get_available_modules("passage_augmenter")
        assert len(modules) == 2

    def test_passage_augmenter_module_type(self) -> None:
        """passage_augmenter 모듈 타입이 정확하다."""
        modules = PipelineNodeRegistry.get_available_modules("passage_augmenter")
        assert set(modules) == {"prev_next_augmenter", "pass_passage_augmenter"}

    def test_passage_reranker_has_17_modules(self) -> None:
        """passage_reranker 노드는 17종 모듈을 제공한다."""
        modules = PipelineNodeRegistry.get_available_modules("passage_reranker")
        assert len(modules) == 17

    def test_passage_reranker_contains_key_modules(self) -> None:
        """passage_reranker에 핵심 모듈이 포함된다."""
        modules = set(PipelineNodeRegistry.get_available_modules("passage_reranker"))
        key_modules = {"upr", "monot5", "koreranker", "cohere_reranker", "rankgpt", "pass_reranker"}
        assert key_modules.issubset(modules)

    def test_passage_filter_has_6_modules(self) -> None:
        """passage_filter 노드는 6종 모듈을 제공한다."""
        modules = PipelineNodeRegistry.get_available_modules("passage_filter")
        assert len(modules) == 6

    def test_passage_compressor_has_4_modules(self) -> None:
        """passage_compressor 노드는 4종 모듈을 제공한다."""
        modules = PipelineNodeRegistry.get_available_modules("passage_compressor")
        assert len(modules) == 4

    def test_prompt_maker_has_4_modules(self) -> None:
        """prompt_maker 노드는 4종 모듈을 제공한다."""
        modules = PipelineNodeRegistry.get_available_modules("prompt_maker")
        assert len(modules) == 4

    def test_generator_has_4_modules(self) -> None:
        """generator 노드는 4종 모듈을 제공한다."""
        modules = PipelineNodeRegistry.get_available_modules("generator")
        assert len(modules) == 4


# ==============================================================================
# PipelineNodeRegistry: 모듈 상세 정보
# ==============================================================================


@pytest.mark.acceptance
class TestPipelineNodeRegistryModuleInfo:
    """AC-1 시나리오 1: get_module_info로 모듈 상세 정보 조회."""

    def test_get_module_info_returns_module_info(self) -> None:
        """get_module_info()는 ModuleInfo 인스턴스를 반환한다."""
        info = PipelineNodeRegistry.get_module_info("retrieval", "bm25")
        assert isinstance(info, ModuleInfo)

    def test_module_info_has_description(self) -> None:
        """ModuleInfo에 description 필드가 있다."""
        info = PipelineNodeRegistry.get_module_info("retrieval", "bm25")
        assert isinstance(info.description, str)
        assert len(info.description) > 0

    def test_module_info_has_default_parameters(self) -> None:
        """ModuleInfo에 default_parameters dict 필드가 있다."""
        info = PipelineNodeRegistry.get_module_info("retrieval", "bm25")
        assert isinstance(info.default_parameters, dict)

    def test_module_info_module_type_matches(self) -> None:
        """ModuleInfo.module_type이 요청한 모듈 타입과 일치한다."""
        info = PipelineNodeRegistry.get_module_info("retrieval", "vectordb")
        assert info.module_type == "vectordb"


# ==============================================================================
# PipelineNodeRegistry: 에러 처리 (시나리오 4)
# ==============================================================================


@pytest.mark.acceptance
class TestPipelineNodeRegistryErrors:
    """AC-1 시나리오 4: 잘못된 노드/모듈 선택 시 에러."""

    def test_invalid_node_type_raises_optimization_error(self) -> None:
        """존재하지 않는 node_type 조회 시 OptimizationError가 발생한다."""
        with pytest.raises(OptimizationError) as exc_info:
            PipelineNodeRegistry.get_available_modules("nonexistent_node")
        assert exc_info.value.error_code == "INVALID_NODE_TYPE"

    def test_invalid_node_type_in_get_module_info(self) -> None:
        """get_module_info에서 잘못된 node_type 시 OptimizationError가 발생한다."""
        with pytest.raises(OptimizationError) as exc_info:
            PipelineNodeRegistry.get_module_info("nonexistent_node", "bm25")
        assert exc_info.value.error_code == "INVALID_NODE_TYPE"

    def test_invalid_module_type_raises_optimization_error(self) -> None:
        """존재하지 않는 module_type 조회 시 OptimizationError가 발생한다."""
        with pytest.raises(OptimizationError) as exc_info:
            PipelineNodeRegistry.get_module_info("retrieval", "nonexistent_module")
        assert exc_info.value.error_code == "INVALID_MODULE_TYPE"

    def test_validate_node_type_valid(self) -> None:
        """유효한 node_type에 대해 validate_node_type는 예외 없이 통과한다."""
        # 예외가 발생하지 않으면 성공
        PipelineNodeRegistry.validate_node_type("retrieval")

    def test_validate_node_type_invalid(self) -> None:
        """무효한 node_type에 대해 validate_node_type는 OptimizationError를 발생시킨다."""
        with pytest.raises(OptimizationError) as exc_info:
            PipelineNodeRegistry.validate_node_type("wrong_type")
        assert exc_info.value.error_code == "INVALID_NODE_TYPE"

    def test_validate_module_type_valid(self) -> None:
        """유효한 모듈 조합에 대해 validate_module_type는 예외 없이 통과한다."""
        PipelineNodeRegistry.validate_module_type("retrieval", "bm25")

    def test_validate_module_type_invalid(self) -> None:
        """무효한 module_type에 대해 validate_module_type는 OptimizationError를 발생시킨다."""
        with pytest.raises(OptimizationError) as exc_info:
            PipelineNodeRegistry.validate_module_type("retrieval", "nonexistent")
        assert exc_info.value.error_code == "INVALID_MODULE_TYPE"

    def test_hybrid_retrieval_requires_bm25_and_vectordb(self) -> None:
        """hybrid retrieval 단독 선택은 실행 전 거부된다."""
        with pytest.raises(OptimizationError) as exc_info:
            PipelineNodeRegistry.validate_pipeline_compatibility({"retrieval": ["hybrid_rrf"]})
        assert exc_info.value.error_code == "INCOMPATIBLE_PIPELINE_SELECTION"

    def test_expand_node_modules_adds_hybrid_prerequisites(self) -> None:
        """hybrid_rrf 선택 시 bm25, vectordb가 자동 포함된다."""
        expanded = PipelineNodeRegistry.expand_node_modules("retrieval", ["hybrid_rrf"])
        assert expanded == ["bm25", "vectordb", "hybrid_rrf"]
