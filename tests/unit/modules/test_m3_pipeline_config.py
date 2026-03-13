"""PipelineConfigBuilder 단위 테스트.

Task 3: 빌더 패턴 검증, 노드/모듈/지표/프로젝트 설정 → build().

Mock: 없음 (순수 빌더, 외부 의존 없음)
Internal: PipelineConfigBuilder, PipelineNodeRegistry, MetricRegistry, OptimizationYAMLConfig -- 실제 객체
"""

from __future__ import annotations

import pytest

from core.adapters.autorag_adapter import ModuleConfig, OptimizationYAMLConfig
from core.exceptions import OptimizationError
from modules.m3.pipeline_config import PipelineConfigBuilder


@pytest.fixture
def builder() -> PipelineConfigBuilder:
    """기본 빌더 인스턴스."""
    return PipelineConfigBuilder()


@pytest.fixture
def configured_builder() -> PipelineConfigBuilder:
    """노드/모듈/지표/프로젝트 설정이 완료된 빌더."""
    b = PipelineConfigBuilder()
    b.add_node("retrieval")
    b.add_module("retrieval", ModuleConfig(module_type="bm25", parameters={"top_k": [3, 5, 10]}))
    b.add_module("retrieval", ModuleConfig(module_type="vectordb", parameters={"top_k": 5}))
    b.set_metrics(["faithfulness", "context_recall"])
    b.set_project_config(
        project_dir="/tmp/test-project",
        qa_data_path="s3://bucket/qa.parquet",
        corpus_data_path="s3://bucket/corpus.parquet",
    )
    return b


class TestPipelineConfigBuilderBasicFlow:
    """Task 3: 기본 빌드 흐름 검증."""

    def test_build_returns_optimization_yaml_config(self, configured_builder: PipelineConfigBuilder) -> None:
        config = configured_builder.build()
        assert isinstance(config, OptimizationYAMLConfig)

    def test_build_contains_node(self, configured_builder: PipelineConfigBuilder) -> None:
        config = configured_builder.build()
        node_types = [nl.nodes[0].node_type for nl in config.node_lines]
        assert "retrieval" in node_types

    def test_build_contains_modules(self, configured_builder: PipelineConfigBuilder) -> None:
        config = configured_builder.build()
        retrieval_line = next(nl for nl in config.node_lines if nl.nodes[0].node_type == "retrieval")
        module_types = [m.module_type for m in retrieval_line.nodes[0].modules]
        assert "bm25" in module_types
        assert "vectordb" in module_types

    def test_build_contains_metrics(self, configured_builder: PipelineConfigBuilder) -> None:
        """노드 타입별 더미 메트릭이 할당된다 (retrieval: retrieval_f1, generation: bleu)."""
        retrieval_types = {"query_expansion", "retrieval"}
        config = configured_builder.build()
        for nl in config.node_lines:
            for node in nl.nodes:
                if node.node_type in retrieval_types:
                    assert node.strategy.metrics == ["retrieval_f1"]
                else:
                    assert node.strategy.metrics == ["bleu"]

    def test_build_contains_project_dir(self, configured_builder: PipelineConfigBuilder) -> None:
        config = configured_builder.build()
        assert config.project_dir == "/tmp/test-project"

    def test_build_contains_qa_data_path(self, configured_builder: PipelineConfigBuilder) -> None:
        config = configured_builder.build()
        assert config.qa_data_path == "s3://bucket/qa.parquet"

    def test_build_contains_corpus_data_path(self, configured_builder: PipelineConfigBuilder) -> None:
        config = configured_builder.build()
        assert config.corpus_data_path == "s3://bucket/corpus.parquet"


class TestPipelineConfigBuilderAddNode:
    """Task 3: add_node 동작 검증."""

    def test_add_node_returns_self(self, builder: PipelineConfigBuilder) -> None:
        result = builder.add_node("query_expansion")
        assert result is builder

    def test_add_node_invalid_raises_error(self, builder: PipelineConfigBuilder) -> None:
        with pytest.raises(OptimizationError) as exc_info:
            builder.add_node("nonexistent")
        assert exc_info.value.error_code == "INVALID_NODE_TYPE"

    def test_add_multiple_nodes(self, builder: PipelineConfigBuilder) -> None:
        builder.add_node("query_expansion")
        builder.add_node("retrieval")
        builder.add_node("generator")


class TestPipelineConfigBuilderAddModule:
    """Task 3: add_module 동작 검증."""

    def test_add_module_returns_self(self, builder: PipelineConfigBuilder) -> None:
        builder.add_node("retrieval")
        result = builder.add_module("retrieval", ModuleConfig(module_type="bm25", parameters={}))
        assert result is builder

    def test_add_module_invalid_module_raises_error(self, builder: PipelineConfigBuilder) -> None:
        builder.add_node("retrieval")
        with pytest.raises(OptimizationError) as exc_info:
            builder.add_module("retrieval", ModuleConfig(module_type="nonexistent", parameters={}))
        assert exc_info.value.error_code == "INVALID_MODULE_TYPE"

    def test_add_module_to_nonexistent_node_raises_error(self, builder: PipelineConfigBuilder) -> None:
        with pytest.raises(OptimizationError) as exc_info:
            builder.add_module("retrieval", ModuleConfig(module_type="bm25", parameters={}))
        assert exc_info.value.error_code == "NODE_NOT_CONFIGURED"


class TestPipelineConfigBuilderSetMetrics:
    """Task 3: set_metrics 동작 검증."""

    def test_set_metrics_returns_self(self, builder: PipelineConfigBuilder) -> None:
        result = builder.set_metrics(["faithfulness"])
        assert result is builder

    def test_set_metrics_empty_raises_error(self, builder: PipelineConfigBuilder) -> None:
        with pytest.raises(OptimizationError) as exc_info:
            builder.set_metrics([])
        assert exc_info.value.error_code == "NO_METRICS_SELECTED"

    def test_set_metrics_invalid_raises_error(self, builder: PipelineConfigBuilder) -> None:
        with pytest.raises(OptimizationError) as exc_info:
            builder.set_metrics(["nonexistent"])
        assert exc_info.value.error_code == "INVALID_METRIC"


class TestPipelineConfigBuilderSetProjectConfig:
    """Task 3: set_project_config 검증."""

    def test_set_project_config_returns_self(self, builder: PipelineConfigBuilder) -> None:
        result = builder.set_project_config("/tmp/p", "s3://qa", "s3://corpus")
        assert result is builder

    def test_project_config_reflected_in_build(self, builder: PipelineConfigBuilder) -> None:
        builder.add_node("retrieval")
        builder.add_module("retrieval", ModuleConfig(module_type="bm25", parameters={}))
        builder.set_metrics(["faithfulness"])
        builder.set_project_config("/my/proj", "s3://qa.parquet", "s3://corpus.parquet")
        config = builder.build()
        assert config.project_dir == "/my/proj"
        assert config.qa_data_path == "s3://qa.parquet"
        assert config.corpus_data_path == "s3://corpus.parquet"

    def test_set_project_config_strips_whitespace(self, builder: PipelineConfigBuilder) -> None:
        builder.set_project_config("  /my/proj  ", "  s3://qa  ", "  s3://corpus  ")
        assert builder._project_dir == "/my/proj"
        assert builder._qa_data_path == "s3://qa"
        assert builder._corpus_data_path == "s3://corpus"


class TestPipelineConfigBuilderBuildErrors:
    """Task 3: build 전제 조건 검증."""

    def test_build_without_nodes_raises_error(self, builder: PipelineConfigBuilder) -> None:
        builder.set_metrics(["faithfulness"])
        builder.set_project_config("/tmp/p", "s3://qa", "s3://corpus")
        with pytest.raises(OptimizationError) as exc_info:
            builder.build()
        assert exc_info.value.error_code == "NO_NODES_CONFIGURED"

    def test_build_without_metrics_raises_error(self, builder: PipelineConfigBuilder) -> None:
        builder.add_node("retrieval")
        builder.add_module("retrieval", ModuleConfig(module_type="bm25", parameters={}))
        builder.set_project_config("/tmp/p", "s3://qa", "s3://corpus")
        with pytest.raises(OptimizationError) as exc_info:
            builder.build()
        assert exc_info.value.error_code == "NO_METRICS_SELECTED"

    def test_build_without_project_dir_raises_error(self, builder: PipelineConfigBuilder) -> None:
        builder.add_node("retrieval")
        builder.add_module("retrieval", ModuleConfig(module_type="bm25", parameters={}))
        builder.set_metrics(["faithfulness"])
        with pytest.raises(OptimizationError) as exc_info:
            builder.build()
        assert exc_info.value.error_code == "NO_PROJECT_CONFIG"

    def test_build_without_qa_data_path_raises_error(self, builder: PipelineConfigBuilder) -> None:
        builder.add_node("retrieval")
        builder.add_module("retrieval", ModuleConfig(module_type="bm25", parameters={}))
        builder.set_metrics(["faithfulness"])
        builder._project_dir = "/tmp/p"
        with pytest.raises(OptimizationError) as exc_info:
            builder.build()
        assert exc_info.value.error_code == "NO_QA_DATA_PATH"

    def test_build_without_corpus_data_path_raises_error(self, builder: PipelineConfigBuilder) -> None:
        builder.add_node("retrieval")
        builder.add_module("retrieval", ModuleConfig(module_type="bm25", parameters={}))
        builder.set_metrics(["faithfulness"])
        builder._project_dir = "/tmp/p"
        builder._qa_data_path = "s3://qa"
        with pytest.raises(OptimizationError) as exc_info:
            builder.build()
        assert exc_info.value.error_code == "NO_CORPUS_DATA_PATH"

    def test_build_auto_expands_hybrid_retrieval_prerequisites(self, builder: PipelineConfigBuilder) -> None:
        builder.add_node("retrieval")
        builder.add_module("retrieval", ModuleConfig(module_type="hybrid_rrf", parameters={"weight": 60}))
        builder.set_metrics(["faithfulness"])
        builder.set_project_config("/tmp/p", "s3://qa", "s3://corpus")
        config = builder.build()
        retrieval_line = next(nl for nl in config.node_lines if nl.node_line_name == "retrieve_node_line")
        retrieval_modules = [module.module_type for module in retrieval_line.nodes[0].modules]
        assert retrieval_modules == ["bm25", "vectordb", "hybrid_rrf"]


class TestPipelineConfigBuilderHyperparameters:
    """Task 3: 하이퍼파라미터 리스트 보존."""

    def test_parameter_list_preserved(self, configured_builder: PipelineConfigBuilder) -> None:
        config = configured_builder.build()
        retrieval_line = next(nl for nl in config.node_lines if nl.nodes[0].node_type == "retrieval")
        bm25 = next(m for m in retrieval_line.nodes[0].modules if m.module_type == "bm25")
        assert bm25.parameters["top_k"] == [3, 5, 10]


class TestPipelineConfigBuilderNodeLineStructure:
    """Task 3: node_lines 구조 검증 — AutoRAG 2-node-line 구조."""

    def test_node_line_name_format(self, configured_builder: PipelineConfigBuilder) -> None:
        config = configured_builder.build()
        for nl in config.node_lines:
            assert nl.node_line_name.endswith("_line")

    def test_retrieve_nodes_grouped_in_retrieve_line(self) -> None:
        """query_expansion + retrieval은 retrieve_node_line에 그룹화된다."""
        b = PipelineConfigBuilder()
        b.add_node("query_expansion")
        b.add_module("query_expansion", ModuleConfig(module_type="pass_query_expansion", parameters={}))
        b.add_node("retrieval")
        b.add_module("retrieval", ModuleConfig(module_type="bm25", parameters={}))
        b.set_metrics(["faithfulness"])
        b.set_project_config("/tmp/p", "s3://qa", "s3://corpus")
        config = b.build()

        retrieve_line = next(nl for nl in config.node_lines if nl.node_line_name == "retrieve_node_line")
        node_types = [n.node_type for n in retrieve_line.nodes]
        assert "query_expansion" in node_types
        assert "retrieval" in node_types

    def test_post_retrieve_nodes_grouped(self) -> None:
        """passage_reranker, generator는 post_retrieve_node_line에 순서대로 그룹화된다."""
        b = PipelineConfigBuilder()
        b.add_node("retrieval")
        b.add_module("retrieval", ModuleConfig(module_type="bm25", parameters={}))
        b.add_node("passage_reranker")
        b.add_module("passage_reranker", ModuleConfig(module_type="upr", parameters={}))
        b.add_node("generator")
        b.add_module("generator", ModuleConfig(module_type="openai_llm", parameters={}))
        b.set_metrics(["faithfulness"])
        b.set_project_config("/tmp/p", "s3://qa", "s3://corpus")
        config = b.build()

        assert len(config.node_lines) == 2
        post_line = next(nl for nl in config.node_lines if nl.node_line_name == "post_retrieve_node_line")
        post_types = [n.node_type for n in post_line.nodes]
        assert "passage_reranker" in post_types
        assert "generator" in post_types
        # passage_reranker가 generator 앞에 와야 함
        assert post_types.index("passage_reranker") < post_types.index("generator")

    def test_retrieval_only_produces_single_line(self, configured_builder: PipelineConfigBuilder) -> None:
        """retrieval만 있으면 retrieve_node_line 1개만 생성된다."""
        config = configured_builder.build()
        assert len(config.node_lines) == 1
        assert config.node_lines[0].node_line_name == "retrieve_node_line"

    def test_all_nodes_use_dummy_metrics(self) -> None:
        """모든 노드 타입에 더미 메트릭(bleu)만 설정된다."""
        b = PipelineConfigBuilder()
        b.add_node("retrieval")
        b.add_module("retrieval", ModuleConfig(module_type="bm25", parameters={}))
        b.add_node("prompt_maker")
        b.add_module("prompt_maker", ModuleConfig(module_type="fstring", parameters={}))
        b.add_node("generator")
        b.add_module("generator", ModuleConfig(module_type="openai_llm", parameters={}))
        b.set_metrics(["faithfulness"])
        b.set_project_config("/tmp/p", "s3://qa", "s3://corpus")

        retrieval_types = {"query_expansion", "retrieval"}
        config = b.build()
        for nl in config.node_lines:
            for node in nl.nodes:
                if node.node_type in retrieval_types:
                    assert node.strategy.metrics == ["retrieval_f1"]
                else:
                    assert node.strategy.metrics == ["bleu"]


class TestPipelineConfigBuilderStrategyOptions:
    """Task 3: strategy 옵션 검증."""

    def test_speed_threshold_reflected(self) -> None:
        b = PipelineConfigBuilder()
        b.add_node("retrieval")
        b.add_module("retrieval", ModuleConfig(module_type="bm25", parameters={}))
        b.set_metrics(["faithfulness"])
        b.set_project_config("/tmp/p", "s3://qa", "s3://corpus")
        b.set_strategy_options(speed_threshold=10.0)
        config = b.build()
        for nl in config.node_lines:
            for node in nl.nodes:
                assert node.strategy.speed_threshold == 10.0

    def test_top_k_reflected(self) -> None:
        b = PipelineConfigBuilder()
        b.add_node("retrieval")
        b.add_module("retrieval", ModuleConfig(module_type="bm25", parameters={}))
        b.set_metrics(["faithfulness"])
        b.set_project_config("/tmp/p", "s3://qa", "s3://corpus")
        b.set_strategy_options(top_k=20)
        config = b.build()
        for nl in config.node_lines:
            for node in nl.nodes:
                assert node.top_k == 20

    def test_set_strategy_options_returns_self(self, builder: PipelineConfigBuilder) -> None:
        result = builder.set_strategy_options(speed_threshold=5.0, top_k=10)
        assert result is builder


class TestPipelineConfigBuilderMultiNode:
    """Task 3: 멀티 노드 구성 검증."""

    def test_multi_node_build(self) -> None:
        b = PipelineConfigBuilder()
        b.add_node("query_expansion")
        b.add_module("query_expansion", ModuleConfig(module_type="hyde", parameters={}))
        b.add_node("retrieval")
        b.add_module("retrieval", ModuleConfig(module_type="bm25", parameters={"top_k": 5}))
        b.add_node("generator")
        b.add_module("generator", ModuleConfig(module_type="openai_llm", parameters={"model": "gpt-4"}))
        b.set_metrics(["faithfulness", "context_f1"])
        b.set_project_config("/tmp/multi", "s3://qa", "s3://corpus")
        config = b.build()
        # AutoRAG 2-node-line 구조: retrieve + post_retrieve
        assert len(config.node_lines) == 2
        all_node_types = {n.node_type for nl in config.node_lines for n in nl.nodes}
        assert all_node_types == {"query_expansion", "retrieval", "generator"}


class TestPipelineConfigBuilderNoTokenMetrics:
    """Regression: generator 노드에 token_* 메트릭이 포함되지 않아야 한다.

    AutoRAG v0.3.21 generator는 token_f1, token_recall, token_precision을 지원하지 않아
    KeyError가 발생한다. 이 테스트는 해당 메트릭이 재도입되지 않도록 방지한다.
    """

    def test_generator_node_metrics_never_contain_token_prefix(self) -> None:
        """generator 노드의 strategy.metrics에 token_ 접두사 메트릭이 없어야 한다.

        모든 노드에 더미 메트릭(bleu)만 설정되므로 token 메트릭은 자연 배제된다.
        """
        from modules.m3.pipeline_registry import MetricRegistry

        b = PipelineConfigBuilder()
        b.add_node("retrieval")
        b.add_module("retrieval", ModuleConfig(module_type="bm25", parameters={}))
        b.add_node("generator")
        b.add_module("generator", ModuleConfig(module_type="openai_llm", parameters={}))
        b.set_metrics(MetricRegistry.get_all_metrics())
        b.set_project_config("/tmp/p", "s3://qa", "s3://corpus")

        config = b.build()
        post_line = next(nl for nl in config.node_lines if nl.node_line_name == "post_retrieve_node_line")
        generator_node = next(node for node in post_line.nodes if node.node_type == "generator")

        # generation 계열 노드에는 더미 메트릭(bleu)만 설정
        assert generator_node.strategy.metrics == ["bleu"]
        token_metrics = [m for m in generator_node.strategy.metrics if m.startswith("token_")]
        assert token_metrics == [], f"generator 노드에 지원되지 않는 token 메트릭 발견: {token_metrics}"

    def test_token_metrics_not_in_registry(self) -> None:
        """MetricRegistry에 token 카테고리가 존재하지 않아야 한다."""
        from modules.m3.pipeline_registry import MetricRegistry

        all_metrics = MetricRegistry.get_all_metrics()
        token_metrics = [m for m in all_metrics if m.startswith("token_")]
        assert token_metrics == [], f"레지스트리에 지원되지 않는 token 메트릭 존재: {token_metrics}"

        categories = MetricRegistry.get_all_categories()
        assert "token" not in categories, "token 카테고리가 레지스트리에 존재하면 안 됨"


class TestPipelineConfigBuilderNoMetricAssignment:
    """Task 7: 모든 노드에 노드 타입별 더미 메트릭만 설정되고, RAGAS 메트릭은 ragas_metrics 필드에 보관."""

    def test_single_node_dummy_metrics_by_type(self) -> None:
        """retrieval 단일 노드 build() 시 strategy.metrics == ["retrieval_f1"]."""
        b = PipelineConfigBuilder()
        b.add_node("retrieval")
        b.add_module("retrieval", ModuleConfig(module_type="bm25", parameters={}))
        b.set_metrics(["faithfulness", "context_precision"])
        b.set_project_config("/tmp/p", "s3://qa", "s3://corpus")
        config = b.build()

        retrieval_types = {"query_expansion", "retrieval"}
        for nl in config.node_lines:
            for node in nl.nodes:
                if node.node_type in retrieval_types:
                    assert node.strategy.metrics == [
                        "retrieval_f1"
                    ], f"retrieval 계열 노드 {node.node_type}의 metrics가 ['retrieval_f1']이어야 하지만 {node.strategy.metrics}"
                else:
                    assert node.strategy.metrics == [
                        "bleu"
                    ], f"generation 계열 노드 {node.node_type}의 metrics가 ['bleu']이어야 하지만 {node.strategy.metrics}"

    def test_multi_node_dummy_metrics_by_type(self) -> None:
        """retrieval + prompt_maker + generator 멀티노드에서 노드 타입별 더미 메트릭 설정."""
        b = PipelineConfigBuilder()
        b.add_node("retrieval")
        b.add_module("retrieval", ModuleConfig(module_type="bm25", parameters={}))
        b.add_node("prompt_maker")
        b.add_module("prompt_maker", ModuleConfig(module_type="fstring", parameters={}))
        b.add_node("generator")
        b.add_module("generator", ModuleConfig(module_type="openai_llm", parameters={}))
        b.set_metrics(["faithfulness", "context_f1"])
        b.set_project_config("/tmp/p", "s3://qa", "s3://corpus")
        config = b.build()

        retrieval_types = {"query_expansion", "retrieval"}
        for nl in config.node_lines:
            for node in nl.nodes:
                if node.node_type in retrieval_types:
                    assert node.strategy.metrics == [
                        "retrieval_f1"
                    ], f"retrieval 계열 노드 {node.node_type}의 metrics가 ['retrieval_f1']이어야 하지만 {node.strategy.metrics}"
                else:
                    assert node.strategy.metrics == [
                        "bleu"
                    ], f"generation 계열 노드 {node.node_type}의 metrics가 ['bleu']이어야 하지만 {node.strategy.metrics}"

    def test_ragas_metrics_field_exists_and_populated(self) -> None:
        """build() 결과에 ragas_metrics 필드가 있고 사용자 설정 메트릭이 보관된다."""
        b = PipelineConfigBuilder()
        b.add_node("retrieval")
        b.add_module("retrieval", ModuleConfig(module_type="bm25", parameters={}))
        b.set_metrics(["faithfulness", "context_precision"])
        b.set_project_config("/tmp/p", "s3://qa", "s3://corpus")
        config = b.build()

        assert hasattr(config, "ragas_metrics")
        assert set(config.ragas_metrics) == {"faithfulness", "context_precision"}

    def test_ragas_metrics_default_empty_list(self) -> None:
        """OptimizationYAMLConfig의 ragas_metrics 기본값은 빈 리스트."""
        config = OptimizationYAMLConfig(
            node_lines=[],
            project_dir="/tmp",
            qa_data_path="s3://qa",
            corpus_data_path="s3://corpus",
        )
        assert config.ragas_metrics == []


class TestPipelineConfigBuilderHybridAutoInject:
    """중간 노드 선택 시 hybrid_rrf 자동 주입 검증.

    AutoRAG v0.3.21에서 lexical/semantic_retrieval은 컬럼명에 접미사를 붙이므로
    (_lexical, _semantic), post_retrieve 중간 노드가 표준 컬럼명을 기대하면 실패한다.
    hybrid_retrieval만 표준 컬럼명을 출력하므로, 중간 노드가 있으면 자동 포함해야 한다.
    """

    def test_bm25_only_with_reranker_auto_injects_hybrid(self) -> None:
        """bm25만 + passage_reranker → hybrid_rrf + prerequisites 자동 추가."""
        b = PipelineConfigBuilder()
        b.add_node("retrieval")
        b.add_module("retrieval", ModuleConfig(module_type="bm25", parameters={}))
        b.add_node("passage_reranker")
        b.add_module("passage_reranker", ModuleConfig(module_type="pass_reranker", parameters={}))
        b.set_metrics(["faithfulness"])
        b.set_project_config("/tmp/p", "s3://qa", "s3://corpus")
        config = b.build()

        retrieve_line = next(nl for nl in config.node_lines if nl.node_line_name == "retrieve_node_line")
        all_retrieval_modules = []
        for node in retrieve_line.nodes:
            if node.node_type != "query_expansion":
                for m in node.modules:
                    all_retrieval_modules.append(m.module_type)

        assert "bm25" in all_retrieval_modules
        assert "vectordb" in all_retrieval_modules
        assert "hybrid_rrf" in all_retrieval_modules

    def test_vectordb_only_with_filter_auto_injects_hybrid(self) -> None:
        """vectordb만 + passage_filter → hybrid_rrf 자동 추가."""
        b = PipelineConfigBuilder()
        b.add_node("retrieval")
        b.add_module("retrieval", ModuleConfig(module_type="vectordb", parameters={}))
        b.add_node("passage_filter")
        b.add_module("passage_filter", ModuleConfig(module_type="pass_passage_filter", parameters={}))
        b.set_metrics(["faithfulness"])
        b.set_project_config("/tmp/p", "s3://qa", "s3://corpus")
        config = b.build()

        retrieve_line = next(nl for nl in config.node_lines if nl.node_line_name == "retrieve_node_line")
        all_retrieval_modules = []
        for node in retrieve_line.nodes:
            if node.node_type != "query_expansion":
                for m in node.modules:
                    all_retrieval_modules.append(m.module_type)

        assert "hybrid_rrf" in all_retrieval_modules

    def test_hybrid_already_present_no_duplicate(self) -> None:
        """이미 hybrid_rrf가 있으면 중복 추가하지 않음."""
        b = PipelineConfigBuilder()
        b.add_node("retrieval")
        b.add_module("retrieval", ModuleConfig(module_type="hybrid_rrf", parameters={}))
        b.add_node("passage_reranker")
        b.add_module("passage_reranker", ModuleConfig(module_type="pass_reranker", parameters={}))
        b.set_metrics(["faithfulness"])
        b.set_project_config("/tmp/p", "s3://qa", "s3://corpus")
        config = b.build()

        retrieve_line = next(nl for nl in config.node_lines if nl.node_line_name == "retrieve_node_line")
        hybrid_count = sum(1 for node in retrieve_line.nodes for m in node.modules if m.module_type == "hybrid_rrf")
        assert hybrid_count == 1

    def test_no_middle_nodes_no_auto_inject(self) -> None:
        """중간 노드 없이 retrieval + generator만 → hybrid 자동 추가 안 함."""
        b = PipelineConfigBuilder()
        b.add_node("retrieval")
        b.add_module("retrieval", ModuleConfig(module_type="bm25", parameters={}))
        b.add_node("generator")
        b.add_module("generator", ModuleConfig(module_type="openai_llm", parameters={}))
        b.set_metrics(["faithfulness"])
        b.set_project_config("/tmp/p", "s3://qa", "s3://corpus")
        config = b.build()

        retrieve_line = next(nl for nl in config.node_lines if nl.node_line_name == "retrieve_node_line")
        all_retrieval_modules = []
        for node in retrieve_line.nodes:
            if node.node_type != "query_expansion":
                for m in node.modules:
                    all_retrieval_modules.append(m.module_type)

        assert "hybrid_rrf" not in all_retrieval_modules
        assert "bm25" in all_retrieval_modules


class TestPipelineConfigBuilderCompressorMetrics:
    """passage_compressor 전용 메트릭 검증.

    AutoRAG v0.3.21에서 passage_compressor는 retrieval_token_f1만 지원한다.
    bleu나 retrieval_f1을 사용하면 실행 시 에러가 발생한다.
    """

    def test_compressor_uses_retrieval_token_f1(self) -> None:
        """passage_compressor 노드의 strategy.metrics == ["retrieval_token_f1"]."""
        b = PipelineConfigBuilder()
        b.add_node("retrieval")
        b.add_module("retrieval", ModuleConfig(module_type="bm25", parameters={}))
        b.add_node("passage_compressor")
        b.add_module("passage_compressor", ModuleConfig(module_type="pass_compressor", parameters={}))
        b.add_node("generator")
        b.add_module("generator", ModuleConfig(module_type="openai_llm", parameters={}))
        b.set_metrics(["faithfulness"])
        b.set_project_config("/tmp/p", "s3://qa", "s3://corpus")
        config = b.build()

        post_line = next(nl for nl in config.node_lines if nl.node_line_name == "post_retrieve_node_line")
        compressor_node = next(n for n in post_line.nodes if n.node_type == "passage_compressor")
        assert compressor_node.strategy.metrics == ["retrieval_token_f1"]

    def test_reranker_uses_retrieval_f1(self) -> None:
        """passage_reranker 노드의 strategy.metrics == ["retrieval_f1"]."""
        b = PipelineConfigBuilder()
        b.add_node("retrieval")
        b.add_module("retrieval", ModuleConfig(module_type="bm25", parameters={}))
        b.add_node("passage_reranker")
        b.add_module("passage_reranker", ModuleConfig(module_type="pass_reranker", parameters={}))
        b.set_metrics(["faithfulness"])
        b.set_project_config("/tmp/p", "s3://qa", "s3://corpus")
        config = b.build()

        post_line = next(nl for nl in config.node_lines if nl.node_line_name == "post_retrieve_node_line")
        reranker_node = next(n for n in post_line.nodes if n.node_type == "passage_reranker")
        assert reranker_node.strategy.metrics == ["retrieval_f1"]


class TestPipelineConfigBuilderTopKExclusion:
    """passage_filter, passage_compressor에 top_k를 전달하지 않는지 검증.

    AutoRAG v0.3.21: recency_filter, threshold_cutoff, percentile_cutoff의
    _pure()가 top_k를 받지 않아 TypeError 발생.
    passage_compressor도 동일.
    """

    def test_passage_filter_has_no_top_k(self) -> None:
        """passage_filter 노드의 top_k는 None이다."""
        b = PipelineConfigBuilder()
        b.add_node("retrieval")
        b.add_module("retrieval", ModuleConfig(module_type="bm25", parameters={}))
        b.add_node("passage_filter")
        b.add_module("passage_filter", ModuleConfig(module_type="pass_passage_filter", parameters={}))
        b.set_metrics(["faithfulness"])
        b.set_project_config("/tmp/p", "s3://qa", "s3://corpus")
        b.set_strategy_options(top_k=5)
        config = b.build()

        post_line = next(nl for nl in config.node_lines if nl.node_line_name == "post_retrieve_node_line")
        filter_node = next(n for n in post_line.nodes if n.node_type == "passage_filter")
        assert filter_node.top_k is None

    def test_passage_compressor_has_no_top_k(self) -> None:
        """passage_compressor 노드의 top_k는 None이다."""
        b = PipelineConfigBuilder()
        b.add_node("retrieval")
        b.add_module("retrieval", ModuleConfig(module_type="bm25", parameters={}))
        b.add_node("passage_compressor")
        b.add_module("passage_compressor", ModuleConfig(module_type="pass_compressor", parameters={}))
        b.add_node("generator")
        b.add_module("generator", ModuleConfig(module_type="openai_llm", parameters={}))
        b.set_metrics(["faithfulness"])
        b.set_project_config("/tmp/p", "s3://qa", "s3://corpus")
        b.set_strategy_options(top_k=5)
        config = b.build()

        post_line = next(nl for nl in config.node_lines if nl.node_line_name == "post_retrieve_node_line")
        compressor_node = next(n for n in post_line.nodes if n.node_type == "passage_compressor")
        assert compressor_node.top_k is None

    def test_retrieval_retains_top_k(self) -> None:
        """retrieval 노드는 top_k가 정상 전달된다."""
        b = PipelineConfigBuilder()
        b.add_node("retrieval")
        b.add_module("retrieval", ModuleConfig(module_type="bm25", parameters={}))
        b.set_metrics(["faithfulness"])
        b.set_project_config("/tmp/p", "s3://qa", "s3://corpus")
        b.set_strategy_options(top_k=5)
        config = b.build()

        retrieve_line = next(nl for nl in config.node_lines if nl.node_line_name == "retrieve_node_line")
        retrieval_node = next(n for n in retrieve_line.nodes if n.node_type == "retrieval")
        assert retrieval_node.top_k == 5
