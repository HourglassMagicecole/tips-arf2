"""M3-D3 인수 테스트 -- PipelineConfigBuilder 단순화 + AutoRAG 어댑터 메트릭 정리.

Story: M3-D3
목표:
    - build()가 모든 노드에 더미 메트릭(bleu)만 설정하는지 검증 (AC-1)
    - RAGAS 메트릭이 OptimizationYAMLConfig.ragas_metrics에 별도 보관되는지 검증 (AC-2)
    - 노드별 메트릭 분배 로직 하드코딩이 제거되었는지 검증 (AC-3)
    - _RETRIEVAL_METRICS, _GENERATION_METRICS 상수가 제거되었는지 검증 (AC-4)
    - _classify_metric_area() 제거, _extract_weak_points()가 분류 없이 동작하는지 검증 (AC-5)

RED 상태: 구현 전이므로 모든 테스트가 FAIL 해야 함.

Mock 규칙:
    - 외부 서비스만 Mock: AutoRAGAdapter, StorageAdapter (autospec=True)
    - 내부 모듈(PipelineConfigBuilder, MetricRegistry)은 실제 객체 사용
"""

from __future__ import annotations

import inspect

import pytest

from core.adapters.autorag_adapter import (
    AutoRAGAdapter,
    ModuleConfig,
    OptimizationYAMLConfig,
)
from modules.m3.pipeline_config import PipelineConfigBuilder

# ==============================================================================
# Fixtures
# ==============================================================================


@pytest.fixture()
def basic_builder() -> PipelineConfigBuilder:
    """retrieval 노드 1개 + RAGAS 메트릭으로 구성된 기본 빌더."""
    builder = PipelineConfigBuilder()
    builder.add_node(
        "retrieval",
        [ModuleConfig(module_type="bm25", parameters={"top_k": 10})],
    )
    builder.set_metrics(["faithfulness", "context_precision"])
    builder.set_project_config(
        project_dir="/tmp/test",
        qa_data_path="s3://bucket/qa.parquet",
        corpus_data_path="s3://bucket/corpus.parquet",
    )
    return builder


@pytest.fixture()
def multi_node_builder() -> PipelineConfigBuilder:
    """retrieval + prompt_maker + generator 멀티노드 빌더."""
    builder = PipelineConfigBuilder()
    builder.add_node(
        "retrieval",
        [ModuleConfig(module_type="bm25", parameters={"top_k": 10})],
    )
    builder.add_node(
        "prompt_maker",
        [ModuleConfig(module_type="fstring", parameters={})],
    )
    builder.add_node(
        "generator",
        [ModuleConfig(module_type="openai_llm", parameters={"llm": "gpt-4o-mini"})],
    )
    builder.set_metrics(["faithfulness", "context_precision", "context_recall"])
    builder.set_project_config(
        project_dir="/tmp/test",
        qa_data_path="s3://bucket/qa.parquet",
        corpus_data_path="s3://bucket/corpus.parquet",
    )
    return builder


# ==============================================================================
# AC-1: build()가 AutoRAG YAML에 더미 메트릭(bleu)만 설정한다
# ==============================================================================


@pytest.mark.acceptance
class TestAC1DummyMetricOnly:
    """AC-1: build() 결과의 모든 노드 strategy.metrics에 ["bleu"]만 포함."""

    def test_single_node_strategy_metrics_is_dummy_only(
        self,
        basic_builder: PipelineConfigBuilder,
    ) -> None:
        """retrieval 단일 노드 build() 시 strategy.metrics가 노드 타입별 더미 메트릭만 포함한다."""
        retrieval_types = {"query_expansion", "retrieval"}
        config = basic_builder.build()

        for node_line in config.node_lines:
            for node in node_line.nodes:
                expected = ["retrieval_f1"] if node.node_type in retrieval_types else ["bleu"]
                assert node.strategy.metrics == expected, (
                    f"노드 {node.node_type}의 strategy.metrics가 {expected}이어야 하지만 " f"{node.strategy.metrics}임"
                )

    def test_multi_node_all_strategies_are_dummy_only(
        self,
        multi_node_builder: PipelineConfigBuilder,
    ) -> None:
        """retrieval + prompt_maker + generator 멀티노드에서 노드 타입별 더미 메트릭이 할당된다."""
        retrieval_types = {"query_expansion", "retrieval"}
        config = multi_node_builder.build()

        for node_line in config.node_lines:
            for node in node_line.nodes:
                expected = ["retrieval_f1"] if node.node_type in retrieval_types else ["bleu"]
                assert node.strategy.metrics == expected, (
                    f"노드 {node.node_type}의 strategy.metrics가 {expected}이어야 하지만 " f"{node.strategy.metrics}임"
                )

    def test_ragas_metrics_not_in_node_strategy(
        self,
        basic_builder: PipelineConfigBuilder,
    ) -> None:
        """RAGAS 메트릭(faithfulness, context_precision)이 노드 strategy.metrics에 포함되지 않는다."""
        config = basic_builder.build()
        ragas_metrics = {"faithfulness", "context_precision", "context_recall", "answer_relevancy"}

        for node_line in config.node_lines:
            for node in node_line.nodes:
                for metric in node.strategy.metrics:
                    assert metric not in ragas_metrics, (
                        f"노드 {node.node_type}의 strategy.metrics에 " f"RAGAS 메트릭 '{metric}'이 포함되어 있음"
                    )

    def test_node_type_specific_dummy_metrics(
        self,
        basic_builder: PipelineConfigBuilder,
    ) -> None:
        """각 노드에 타입별 더미 메트릭만 설정된다 (retrieval 계열: retrieval_f1, 나머지: bleu)."""
        config = basic_builder.build()

        retrieval_types = {"query_expansion", "retrieval"}
        for node_line in config.node_lines:
            for node in node_line.nodes:
                if node.node_type in retrieval_types:
                    assert node.strategy.metrics == [
                        "retrieval_f1"
                    ], f"retrieval 계열 노드 {node.node_type}의 metrics가 ['retrieval_f1']이어야 함"
                else:
                    assert node.strategy.metrics == [
                        "bleu"
                    ], f"generation 계열 노드 {node.node_type}의 metrics가 ['bleu']이어야 함"


# ==============================================================================
# AC-2: RAGAS 메트릭이 OptimizationYAMLConfig.ragas_metrics에 별도 보관된다
# ==============================================================================


@pytest.mark.acceptance
class TestAC2RagasMetricsSeparateStorage:
    """AC-2: build() 결과에 ragas_metrics 필드가 존재하고 사용자 설정 RAGAS 메트릭이 보관된다."""

    def test_ragas_metrics_field_exists_on_config(
        self,
        basic_builder: PipelineConfigBuilder,
    ) -> None:
        """OptimizationYAMLConfig에 ragas_metrics 필드가 존재한다."""
        assert (
            "ragas_metrics" in OptimizationYAMLConfig.model_fields
        ), "OptimizationYAMLConfig에 ragas_metrics 필드가 없음"

    def test_ragas_metrics_is_list_str_type(self) -> None:
        """ragas_metrics 필드가 list[str] 타입이다."""
        field_info = OptimizationYAMLConfig.model_fields.get("ragas_metrics")
        assert field_info is not None, "ragas_metrics 필드가 없음"

        # 기본값이 list factory인지 확인 (list[str] 타입)
        config = OptimizationYAMLConfig(
            node_lines=[],
            project_dir="/tmp",
            qa_data_path="s3://qa",
            corpus_data_path="s3://corpus",
        )
        assert isinstance(
            config.ragas_metrics, list
        ), f"ragas_metrics의 기본값이 list가 아님: {type(config.ragas_metrics)}"

    def test_build_stores_ragas_metrics(
        self,
        basic_builder: PipelineConfigBuilder,
    ) -> None:
        """build() 결과의 ragas_metrics에 설정한 RAGAS 메트릭이 보관된다."""
        config = basic_builder.build()

        assert hasattr(config, "ragas_metrics"), "build() 결과에 ragas_metrics 속성이 없음"
        assert set(config.ragas_metrics) == {"faithfulness", "context_precision"}, (
            f"ragas_metrics에 설정한 메트릭이 보관되어야 하지만 " f"{config.ragas_metrics}임"
        )

    def test_multi_node_build_stores_all_ragas_metrics(
        self,
        multi_node_builder: PipelineConfigBuilder,
    ) -> None:
        """멀티노드 build() 시에도 모든 RAGAS 메트릭이 ragas_metrics에 보관된다."""
        config = multi_node_builder.build()

        expected = {"faithfulness", "context_precision", "context_recall"}
        assert set(config.ragas_metrics) == expected, (
            f"ragas_metrics에 {expected}가 보관되어야 하지만 " f"{set(config.ragas_metrics)}임"
        )

    def test_ragas_metrics_default_is_empty_list(self) -> None:
        """ragas_metrics의 기본값은 빈 리스트이다."""
        config = OptimizationYAMLConfig(
            node_lines=[],
            project_dir="/tmp",
            qa_data_path="s3://qa",
            corpus_data_path="s3://corpus",
        )
        assert config.ragas_metrics == [], f"ragas_metrics 기본값이 빈 리스트가 아님: {config.ragas_metrics}"


# ==============================================================================
# AC-3: 기존 노드별 메트릭 분배 로직이 제거된다
# ==============================================================================


@pytest.mark.acceptance
class TestAC3MetricDistributionLogicRemoved:
    """AC-3: build() 소스코드에서 메트릭 분배 하드코딩이 제거됐는지 검증."""

    def test_no_retrieval_metric_prefixes_in_build(self) -> None:
        """build() 소스에 retrieval_metric_prefixes 변수가 없다."""
        source = inspect.getsource(PipelineConfigBuilder.build)
        assert (
            "retrieval_metric_prefixes" not in source
        ), "build() 소스에 retrieval_metric_prefixes가 여전히 존재 — 제거되어야 함"

    def test_no_generation_metric_names_in_build(self) -> None:
        """build() 소스에 generation_metric_names 변수가 없다."""
        source = inspect.getsource(PipelineConfigBuilder.build)
        assert (
            "generation_metric_names" not in source
        ), "build() 소스에 generation_metric_names가 여전히 존재 — 제거되어야 함"

    def test_no_ragas_metric_names_hardcoded_in_build(self) -> None:
        """build() 소스에 ragas_metric_names 하드코딩 세트가 없다."""
        source = inspect.getsource(PipelineConfigBuilder.build)
        assert "ragas_metric_names" not in source, "build() 소스에 ragas_metric_names가 여전히 존재 — 제거되어야 함"

    def test_no_node_metrics_conditional_assignment(self) -> None:
        """build() 소스에 'node_metrics = generation_metrics if' 패턴이 없다."""
        source = inspect.getsource(PipelineConfigBuilder.build)
        assert (
            "generation_metrics if" not in source
        ), "build() 소스에 'generation_metrics if' 분배 로직이 여전히 존재 — 제거되어야 함"

    def test_no_generation_node_types_in_build(self) -> None:
        """build() 소스에 generation_node_types 변수가 없다."""
        source = inspect.getsource(PipelineConfigBuilder.build)
        assert (
            "generation_node_types" not in source
        ), "build() 소스에 generation_node_types가 여전히 존재 — 제거되어야 함"


# ==============================================================================
# AC-4: _RETRIEVAL_METRICS, _GENERATION_METRICS 상수가 AutoRAG 어댑터에서 제거된다
# ==============================================================================


@pytest.mark.acceptance
class TestAC4AdapterMetricConstantsRemoved:
    """AC-4: AutoRAGAdapter에서 _RETRIEVAL_METRICS, _GENERATION_METRICS 상수 제거."""

    def test_no_retrieval_metrics_class_attr(self) -> None:
        """AutoRAGAdapter에 _RETRIEVAL_METRICS 클래스 속성이 없다."""
        assert not hasattr(
            AutoRAGAdapter, "_RETRIEVAL_METRICS"
        ), "AutoRAGAdapter에 _RETRIEVAL_METRICS가 여전히 존재 — 제거되어야 함"

    def test_no_generation_metrics_class_attr(self) -> None:
        """AutoRAGAdapter에 _GENERATION_METRICS 클래스 속성이 없다."""
        assert not hasattr(
            AutoRAGAdapter, "_GENERATION_METRICS"
        ), "AutoRAGAdapter에 _GENERATION_METRICS가 여전히 존재 — 제거되어야 함"

    def test_node_summary_non_metric_fields_still_exists(self) -> None:
        """_NODE_SUMMARY_NON_METRIC_FIELDS는 유지된다 (CSV 파싱용, 메트릭 분류와 무관)."""
        assert hasattr(
            AutoRAGAdapter, "_NODE_SUMMARY_NON_METRIC_FIELDS"
        ), "_NODE_SUMMARY_NON_METRIC_FIELDS가 삭제됨 — 이 상수는 유지되어야 함"


# ==============================================================================
# AC-5: AutoRAG 출력 메트릭이 분류 없이 그대로 TrialResult.metrics에 저장된다
# ==============================================================================


@pytest.mark.acceptance
class TestAC5MetricClassificationRemoved:
    """AC-5: _classify_metric_area() 제거, _extract_weak_points()가 분류 없이 동작."""

    def test_no_classify_metric_area_method(self) -> None:
        """AutoRAGAdapter에 _classify_metric_area 메서드가 없다."""
        assert not hasattr(
            AutoRAGAdapter, "_classify_metric_area"
        ), "AutoRAGAdapter에 _classify_metric_area가 여전히 존재 — 제거되어야 함"

    def test_extract_weak_points_uses_metric_name_as_area(self) -> None:
        """_extract_weak_points()가 area에 메트릭 이름 자체를 사용한다.

        변경 전: area = _classify_metric_area(metric_name) → "retrieval" 또는 "generation"
        변경 후: area = 메트릭 이름 자체 (예: "faithfulness", "bleu")
        """
        from unittest.mock import create_autospec

        from core.adapters.storage_adapter import StorageAdapter

        mock_storage = create_autospec(StorageAdapter, instance=True)
        adapter = AutoRAGAdapter(storage_adapter=mock_storage)

        metrics = {
            "faithfulness": 0.3,
            "context_precision": 0.5,
            "bleu": 0.2,
        }
        threshold = 0.7

        weak_points = adapter._extract_weak_points(metrics, threshold)

        # 모든 메트릭이 임계값 미만이므로 3개의 WeakPoint가 생성되어야 함
        assert len(weak_points) == 3, (
            f"모든 메트릭이 임계값({threshold}) 미만이므로 WeakPoint 3개여야 하지만 "
            f"{len(weak_points)}개 생성됨 — _classify_metric_area()의 None 반환으로 "
            f"일부가 건너뛰어진 것일 수 있음"
        )

        # area가 메트릭 이름 자체여야 함 ("retrieval"/"generation"이 아님)
        areas = {wp.area for wp in weak_points}
        assert (
            "retrieval" not in areas
        ), f"WeakPoint.area에 'retrieval'이 포함됨 — 메트릭 이름 자체를 사용해야 함. areas={areas}"
        assert (
            "generation" not in areas
        ), f"WeakPoint.area에 'generation'이 포함됨 — 메트릭 이름 자체를 사용해야 함. areas={areas}"

    def test_extract_weak_points_no_metrics_skipped(self) -> None:
        """_extract_weak_points()가 미분류 메트릭을 건너뛰지 않는다.

        변경 전: _classify_metric_area()가 None을 반환하면 해당 메트릭을 건너뜀
        변경 후: 모든 메트릭이 WeakPoint 추출 대상
        """
        from unittest.mock import create_autospec

        from core.adapters.storage_adapter import StorageAdapter

        mock_storage = create_autospec(StorageAdapter, instance=True)
        adapter = AutoRAGAdapter(storage_adapter=mock_storage)

        # faithfulness는 기존 분류에서 _RETRIEVAL_METRICS에도 _GENERATION_METRICS에도 없음
        # → _classify_metric_area()가 None 반환 → 건너뜀
        metrics = {
            "faithfulness": 0.3,
            "context_recall": 0.4,
        }
        threshold = 0.7

        weak_points = adapter._extract_weak_points(metrics, threshold)

        # 두 메트릭 모두 WeakPoint로 추출되어야 함 (건너뛰지 않음)
        metric_names_in_wp = {wp.metric_name for wp in weak_points}
        assert (
            "faithfulness" in metric_names_in_wp
        ), "faithfulness가 WeakPoint에 포함되지 않음 — 미분류 메트릭도 추출 대상이어야 함"
        assert (
            "context_recall" in metric_names_in_wp
        ), "context_recall이 WeakPoint에 포함되지 않음 — 미분류 메트릭도 추출 대상이어야 함"

    def test_extract_weak_points_no_generation_normalization(self) -> None:
        """_extract_weak_points()에서 generation 영역 정규화 로직이 제거됐는지 검증.

        변경 전: area == "generation" and score > 1.0 → score / 100.0
        변경 후: 정규화 로직 없음 (RAGAS 메트릭은 0.0~1.0 범위)
        """
        source = inspect.getsource(AutoRAGAdapter._extract_weak_points)
        assert 'area == "generation"' not in source, (
            "_extract_weak_points 소스에 'area == \"generation\"' 정규화 로직이 " "여전히 존재 — 제거되어야 함"
        )

    def test_extract_weak_points_source_no_classify_call(self) -> None:
        """_extract_weak_points() 소스에서 _classify_metric_area 호출이 없다."""
        source = inspect.getsource(AutoRAGAdapter._extract_weak_points)
        assert (
            "_classify_metric_area" not in source
        ), "_extract_weak_points 소스에 _classify_metric_area 호출이 여전히 존재 — 제거되어야 함"
