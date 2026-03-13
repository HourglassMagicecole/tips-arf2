"""Story 4.2 인수 테스트 -- AC-1 시나리오 2, 3 + AC-2 시나리오 2: PipelineConfigBuilder.

RED 상태: 구현 전 실패해야 함.
PipelineConfigBuilder가 아직 존재하지 않으므로 ImportError로 실패한다.

Tests verify:
  - PipelineConfigBuilder: 기본 빌드 흐름 (노드 추가 -> 모듈 추가 -> 지표 설정 -> build)
  - build() 결과가 OptimizationYAMLConfig 타입
  - 설정된 노드, 모듈, strategy.metrics 올바르게 포함
  - add_node: 유효/무효 노드
  - add_module: 유효/무효 모듈
  - set_metrics: 유효/빈 목록
  - set_project_config: 프로젝트 설정 반영
  - build: 노드 없이/지표 없이/project_dir 미설정 -> OptimizationError
  - 하이퍼파라미터 리스트 설정 -> 그대로 포함
  - node_lines 구조 검증
  - set_strategy_options: speed_threshold, top_k 설정 반영

Mock: 없음 (순수 빌더, 외부 의존 없음)
Internal: PipelineConfigBuilder, PipelineNodeRegistry, MetricRegistry, OptimizationYAMLConfig -- 실제 객체
"""

from __future__ import annotations

import pytest

from core.adapters.autorag_adapter import ModuleConfig, OptimizationYAMLConfig
from core.exceptions import OptimizationError
from modules.m3.pipeline_config import PipelineConfigBuilder

# ==============================================================================
# Fixtures
# ==============================================================================


@pytest.fixture
def builder() -> PipelineConfigBuilder:
    """기본 PipelineConfigBuilder 인스턴스."""
    return PipelineConfigBuilder()


@pytest.fixture
def configured_builder() -> PipelineConfigBuilder:
    """노드, 모듈, 지표, 프로젝트 설정이 완료된 빌더."""
    b = PipelineConfigBuilder()
    b.add_node("retrieval")
    b.add_module(
        "retrieval",
        ModuleConfig(module_type="bm25", parameters={"top_k": [3, 5, 10]}),
    )
    b.add_module(
        "retrieval",
        ModuleConfig(module_type="vectordb", parameters={"top_k": 5}),
    )
    b.set_metrics(["faithfulness", "context_recall"])
    b.set_project_config(
        project_dir="/tmp/test-project",
        qa_data_path="s3://bucket/qa.parquet",
        corpus_data_path="s3://bucket/corpus.parquet",
    )
    return b


# ==============================================================================
# 기본 빌드 흐름
# ==============================================================================


@pytest.mark.acceptance
class TestPipelineConfigBuilderBasicFlow:
    """AC-1 시나리오 2: 기본 빌드 흐름 검증."""

    def test_build_returns_optimization_yaml_config(self, configured_builder: PipelineConfigBuilder) -> None:
        """build()는 OptimizationYAMLConfig 타입을 반환한다."""
        config = configured_builder.build()
        assert isinstance(config, OptimizationYAMLConfig)

    def test_build_contains_configured_node(self, configured_builder: PipelineConfigBuilder) -> None:
        """build() 결과에 설정된 노드가 포함된다."""
        config = configured_builder.build()
        assert len(config.node_lines) >= 1
        node_types = [nl.nodes[0].node_type for nl in config.node_lines if nl.nodes]
        assert "retrieval" in node_types

    def test_build_contains_configured_modules(self, configured_builder: PipelineConfigBuilder) -> None:
        """build() 결과에 설정된 모듈이 포함된다."""
        config = configured_builder.build()
        # retrieval 노드 라인 찾기
        retrieval_line = None
        for nl in config.node_lines:
            if nl.nodes and nl.nodes[0].node_type == "retrieval":
                retrieval_line = nl
                break
        assert retrieval_line is not None
        module_types = [m.module_type for m in retrieval_line.nodes[0].modules]
        assert "bm25" in module_types
        assert "vectordb" in module_types

    def test_build_contains_configured_metrics(self, configured_builder: PipelineConfigBuilder) -> None:
        """build() 결과의 모든 노드에 노드 타입별 더미 메트릭이 할당된다."""
        retrieval_types = {"query_expansion", "retrieval"}
        config = configured_builder.build()
        for nl in config.node_lines:
            for node in nl.nodes:
                expected = ["retrieval_f1"] if node.node_type in retrieval_types else ["bleu"]
                assert node.strategy.metrics == expected

    def test_build_contains_project_dir(self, configured_builder: PipelineConfigBuilder) -> None:
        """build() 결과에 project_dir가 설정된다."""
        config = configured_builder.build()
        assert config.project_dir == "/tmp/test-project"

    def test_build_contains_qa_data_path(self, configured_builder: PipelineConfigBuilder) -> None:
        """build() 결과에 qa_data_path가 설정된다."""
        config = configured_builder.build()
        assert config.qa_data_path == "s3://bucket/qa.parquet"

    def test_build_contains_corpus_data_path(self, configured_builder: PipelineConfigBuilder) -> None:
        """build() 결과에 corpus_data_path가 설정된다."""
        config = configured_builder.build()
        assert config.corpus_data_path == "s3://bucket/corpus.parquet"


# ==============================================================================
# add_node 검증
# ==============================================================================


@pytest.mark.acceptance
class TestPipelineConfigBuilderAddNode:
    """AC-1 시나리오 2: add_node 동작 검증."""

    def test_add_node_valid_type(self, builder: PipelineConfigBuilder) -> None:
        """유효한 노드 타입을 추가하면 예외가 발생하지 않는다."""
        result = builder.add_node("query_expansion")
        # 빌더 패턴: self 반환
        assert result is builder

    def test_add_node_invalid_type_raises_error(self, builder: PipelineConfigBuilder) -> None:
        """무효한 노드 타입 추가 시 OptimizationError가 발생한다."""
        with pytest.raises(OptimizationError) as exc_info:
            builder.add_node("nonexistent_node")
        assert exc_info.value.error_code == "INVALID_NODE_TYPE"

    def test_add_multiple_nodes(self, builder: PipelineConfigBuilder) -> None:
        """여러 노드를 추가할 수 있다."""
        builder.add_node("query_expansion")
        builder.add_node("retrieval")
        builder.add_node("generator")
        # 3개 노드 추가 후 build 전이므로 에러 없으면 성공


# ==============================================================================
# add_module 검증
# ==============================================================================


@pytest.mark.acceptance
class TestPipelineConfigBuilderAddModule:
    """AC-1 시나리오 2: add_module 동작 검증."""

    def test_add_module_valid(self, builder: PipelineConfigBuilder) -> None:
        """유효한 모듈을 추가하면 예외가 발생하지 않는다."""
        builder.add_node("retrieval")
        result = builder.add_module(
            "retrieval",
            ModuleConfig(module_type="bm25", parameters={"top_k": 5}),
        )
        assert result is builder

    def test_add_module_invalid_module_type_raises_error(self, builder: PipelineConfigBuilder) -> None:
        """무효한 module_type 추가 시 OptimizationError가 발생한다."""
        builder.add_node("retrieval")
        with pytest.raises(OptimizationError) as exc_info:
            builder.add_module(
                "retrieval",
                ModuleConfig(module_type="nonexistent_module", parameters={}),
            )
        assert exc_info.value.error_code == "INVALID_MODULE_TYPE"

    def test_add_module_to_nonexistent_node_raises_error(self, builder: PipelineConfigBuilder) -> None:
        """등록되지 않은 노드에 모듈 추가 시 OptimizationError(NODE_NOT_CONFIGURED)가 발생한다."""
        with pytest.raises(OptimizationError) as exc_info:
            builder.add_module(
                "retrieval",
                ModuleConfig(module_type="bm25", parameters={}),
            )
        assert exc_info.value.error_code == "NODE_NOT_CONFIGURED"


# ==============================================================================
# set_metrics 검증
# ==============================================================================


@pytest.mark.acceptance
class TestPipelineConfigBuilderSetMetrics:
    """AC-2 시나리오 2: set_metrics 동작 검증."""

    def test_set_metrics_valid(self, builder: PipelineConfigBuilder) -> None:
        """유효한 지표 목록 설정은 예외 없이 성공한다."""
        result = builder.set_metrics(["faithfulness", "context_recall"])
        assert result is builder

    def test_set_metrics_empty_list_raises_error(self, builder: PipelineConfigBuilder) -> None:
        """빈 지표 목록 설정 시 OptimizationError가 발생한다."""
        with pytest.raises(OptimizationError) as exc_info:
            builder.set_metrics([])
        assert exc_info.value.error_code == "NO_METRICS_SELECTED"

    def test_set_metrics_invalid_metric_raises_error(self, builder: PipelineConfigBuilder) -> None:
        """무효한 지표 포함 시 OptimizationError가 발생한다."""
        with pytest.raises(OptimizationError) as exc_info:
            builder.set_metrics(["faithfulness", "nonexistent_metric"])
        assert exc_info.value.error_code == "INVALID_METRIC"


# ==============================================================================
# set_project_config 검증
# ==============================================================================


@pytest.mark.acceptance
class TestPipelineConfigBuilderProjectConfig:
    """AC-1 시나리오 2: 프로젝트 설정 반영 검증."""

    def test_set_project_config_reflected_in_build(self, builder: PipelineConfigBuilder) -> None:
        """set_project_config로 설정한 값이 build 결과에 반영된다."""
        builder.add_node("retrieval")
        builder.add_module(
            "retrieval",
            ModuleConfig(module_type="bm25", parameters={}),
        )
        builder.set_metrics(["faithfulness"])
        builder.set_project_config(
            project_dir="/my/project",
            qa_data_path="s3://data/qa.parquet",
            corpus_data_path="s3://data/corpus.parquet",
        )
        config = builder.build()
        assert config.project_dir == "/my/project"
        assert config.qa_data_path == "s3://data/qa.parquet"
        assert config.corpus_data_path == "s3://data/corpus.parquet"


# ==============================================================================
# build 에러 검증
# ==============================================================================


@pytest.mark.acceptance
class TestPipelineConfigBuilderBuildErrors:
    """AC-1, AC-2: build() 전제 조건 미충족 시 에러."""

    def test_build_without_nodes_raises_error(self, builder: PipelineConfigBuilder) -> None:
        """노드 없이 build() 호출 시 OptimizationError가 발생한다."""
        builder.set_metrics(["faithfulness"])
        builder.set_project_config(
            project_dir="/tmp/project",
            qa_data_path="s3://qa",
            corpus_data_path="s3://corpus",
        )
        with pytest.raises(OptimizationError):
            builder.build()

    def test_build_without_metrics_raises_error(self, builder: PipelineConfigBuilder) -> None:
        """지표 없이 build() 호출 시 OptimizationError가 발생한다."""
        builder.add_node("retrieval")
        builder.add_module(
            "retrieval",
            ModuleConfig(module_type="bm25", parameters={}),
        )
        builder.set_project_config(
            project_dir="/tmp/project",
            qa_data_path="s3://qa",
            corpus_data_path="s3://corpus",
        )
        with pytest.raises(OptimizationError):
            builder.build()

    def test_build_without_project_dir_raises_error(self, builder: PipelineConfigBuilder) -> None:
        """project_dir 미설정 시 build() 호출하면 OptimizationError가 발생한다."""
        builder.add_node("retrieval")
        builder.add_module(
            "retrieval",
            ModuleConfig(module_type="bm25", parameters={}),
        )
        builder.set_metrics(["faithfulness"])
        with pytest.raises(OptimizationError):
            builder.build()


# ==============================================================================
# 하이퍼파라미터 리스트 (시나리오 3)
# ==============================================================================


@pytest.mark.acceptance
class TestPipelineConfigBuilderHyperparameters:
    """AC-1 시나리오 3: 하이퍼파라미터 범위 설정."""

    def test_parameter_list_preserved_in_build(self, configured_builder: PipelineConfigBuilder) -> None:
        """parameters={"top_k": [3, 5, 10]} 설정이 build 결과에 그대로 포함된다."""
        config = configured_builder.build()
        # retrieval 노드 라인에서 bm25 모듈 찾기
        retrieval_line = None
        for nl in config.node_lines:
            if nl.nodes and nl.nodes[0].node_type == "retrieval":
                retrieval_line = nl
                break
        assert retrieval_line is not None
        bm25_module = None
        for m in retrieval_line.nodes[0].modules:
            if m.module_type == "bm25":
                bm25_module = m
                break
        assert bm25_module is not None
        assert bm25_module.parameters["top_k"] == [3, 5, 10]


# ==============================================================================
# node_lines 구조 검증
# ==============================================================================


@pytest.mark.acceptance
class TestPipelineConfigBuilderNodeLineStructure:
    """AC-1 시나리오 2: node_lines 구조가 AutoRAG YAML 계층과 일치."""

    def test_node_line_name_format(self, configured_builder: PipelineConfigBuilder) -> None:
        """node_line_name이 '{node_type}_line' 형식이다."""
        config = configured_builder.build()
        for nl in config.node_lines:
            # 형식 검증: "{node_type}_line"
            assert nl.node_line_name.endswith("_line")

    def test_node_type_matches_line(self, configured_builder: PipelineConfigBuilder) -> None:
        """node_line은 AutoRAG 2-line 구조 이름을 사용하고 내부 노드는 올바른 타입을 가진다."""
        config = configured_builder.build()
        for nl in config.node_lines:
            assert len(nl.nodes) >= 1
            assert nl.node_line_name in {"retrieve_node_line", "post_retrieve_node_line"}
            for node in nl.nodes:
                assert node.node_type in {
                    "query_expansion",
                    "retrieval",
                    "passage_augmenter",
                    "passage_reranker",
                    "passage_filter",
                    "passage_compressor",
                    "prompt_maker",
                    "generator",
                }

    def test_strategy_metrics_in_each_node(self, configured_builder: PipelineConfigBuilder) -> None:
        """각 노드는 strategy.metrics에 노드 타입별 더미 메트릭을 가진다."""
        retrieval_types = {"query_expansion", "retrieval"}
        config = configured_builder.build()
        for nl in config.node_lines:
            for node in nl.nodes:
                expected = ["retrieval_f1"] if node.node_type in retrieval_types else ["bleu"]
                assert node.strategy.metrics == expected

    def test_modules_in_node(self, configured_builder: PipelineConfigBuilder) -> None:
        """노드의 modules에 추가한 모듈이 포함된다."""
        config = configured_builder.build()
        retrieval_line = None
        for nl in config.node_lines:
            if nl.nodes and nl.nodes[0].node_type == "retrieval":
                retrieval_line = nl
                break
        assert retrieval_line is not None
        module_types = [m.module_type for m in retrieval_line.nodes[0].modules]
        assert "bm25" in module_types
        assert "vectordb" in module_types


# ==============================================================================
# set_strategy_options 검증
# ==============================================================================


@pytest.mark.acceptance
class TestPipelineConfigBuilderStrategyOptions:
    """AC-1 시나리오 2: strategy 옵션 설정."""

    def test_speed_threshold_reflected(self) -> None:
        """set_strategy_options의 speed_threshold가 build 결과에 반영된다."""
        b = PipelineConfigBuilder()
        b.add_node("retrieval")
        b.add_module(
            "retrieval",
            ModuleConfig(module_type="bm25", parameters={}),
        )
        b.set_metrics(["faithfulness"])
        b.set_project_config(
            project_dir="/tmp/p",
            qa_data_path="s3://qa",
            corpus_data_path="s3://corpus",
        )
        b.set_strategy_options(speed_threshold=10.0)
        config = b.build()
        for nl in config.node_lines:
            for node in nl.nodes:
                assert node.strategy.speed_threshold == 10.0

    def test_top_k_reflected(self) -> None:
        """set_strategy_options의 top_k가 build 결과에 반영된다."""
        b = PipelineConfigBuilder()
        b.add_node("retrieval")
        b.add_module(
            "retrieval",
            ModuleConfig(module_type="bm25", parameters={}),
        )
        b.set_metrics(["faithfulness"])
        b.set_project_config(
            project_dir="/tmp/p",
            qa_data_path="s3://qa",
            corpus_data_path="s3://corpus",
        )
        b.set_strategy_options(top_k=20)
        config = b.build()
        for nl in config.node_lines:
            for node in nl.nodes:
                assert node.top_k == 20

    def test_strategy_options_chaining(self, builder: PipelineConfigBuilder) -> None:
        """set_strategy_options는 빌더 패턴(self 반환)을 지원한다."""
        result = builder.set_strategy_options(speed_threshold=5.0, top_k=10)
        assert result is builder


# ==============================================================================
# 복합 시나리오: 여러 노드 구성
# ==============================================================================


@pytest.mark.acceptance
class TestPipelineConfigBuilderMultiNode:
    """AC-1 시나리오 2: 여러 노드를 포함한 파이프라인 구성."""

    def test_multi_node_build(self) -> None:
        """여러 노드를 추가하고 build하면 AutoRAG 2-line 구조로 생성된다."""
        b = PipelineConfigBuilder()
        b.add_node("query_expansion")
        b.add_module(
            "query_expansion",
            ModuleConfig(module_type="hyde", parameters={}),
        )
        b.add_node("retrieval")
        b.add_module(
            "retrieval",
            ModuleConfig(module_type="bm25", parameters={"top_k": 5}),
        )
        b.add_node("generator")
        b.add_module(
            "generator",
            ModuleConfig(module_type="openai_llm", parameters={"model": "gpt-4"}),
        )
        b.set_metrics(["faithfulness", "context_f1"])
        b.set_project_config(
            project_dir="/tmp/multi",
            qa_data_path="s3://qa",
            corpus_data_path="s3://corpus",
        )
        config = b.build()
        assert len(config.node_lines) == 2
        retrieve_line = next(nl for nl in config.node_lines if nl.node_line_name == "retrieve_node_line")
        post_line = next(nl for nl in config.node_lines if nl.node_line_name == "post_retrieve_node_line")
        assert {node.node_type for node in retrieve_line.nodes} == {"query_expansion", "retrieval"}
        assert {node.node_type for node in post_line.nodes} == {"generator"}
