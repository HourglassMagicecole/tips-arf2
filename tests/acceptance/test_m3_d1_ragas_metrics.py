"""M3-D1 인수 테스트 -- MetricRegistry RAGAS 전환 + 스키마 업데이트.

Story: M3-D1
목표:
    - MetricRegistry가 RAGAS 메트릭(ragas/custom) 기반으로 재정의되었는지 검증
    - OptimizationStartRequest.objective_metric이 str | None 타입인지 검증
    - M3Service 메트릭 매핑이 간소화되었는지 검증
    - PipelineConfigBuilder가 RAGAS 메트릭을 방어적으로 처리하는지 검증

RED 상태: 구현 전이므로 모든 테스트가 FAIL 해야 함.

Mock 규칙:
    - 외부 서비스만 Mock: AutoRAGAdapter, StorageAdapter (autospec=True)
    - 내부 모듈(MetricRegistry, M3Service, PipelineConfigBuilder)은 실제 객체 사용
"""

from __future__ import annotations

from unittest.mock import create_autospec

import pytest

from core.adapters.autorag_adapter import AutoRAGAdapter
from core.adapters.storage_adapter import StorageAdapter
from core.exceptions import OptimizationError
from modules.m3.analyzer import M3Analyzer
from modules.m3.pipeline_config import PipelineConfigBuilder
from modules.m3.pipeline_registry import MetricRegistry
from modules.m3.schemas import OptimizationStartRequest
from modules.m3.service import M3Service

# ==============================================================================
# Fixtures
# ==============================================================================


@pytest.fixture()
def real_m3_service() -> M3Service:
    """외부 의존성만 Mock한 실제 M3Service."""
    mock_autorag = create_autospec(AutoRAGAdapter, instance=True)
    mock_storage = create_autospec(StorageAdapter, instance=True)
    mock_storage.default_bucket = "tips-arf2"
    analyzer = M3Analyzer(threshold=0.7)
    return M3Service(
        autorag_adapter=mock_autorag,
        storage_adapter=mock_storage,
        analyzer=analyzer,
    )


# ==============================================================================
# AC-1: MetricRegistry에 ragas, custom 카테고리만 존재
# ==============================================================================


@pytest.mark.acceptance
class TestAC1MetricRegistryCategories:
    """AC-1: MetricRegistry에 ragas, custom 카테고리만 존재, retrieval/generation 없음."""

    def test_categories_are_ragas_and_custom_only(self) -> None:
        """get_all_categories()는 ['ragas', 'custom']만 반환한다."""
        categories = MetricRegistry.get_all_categories()
        assert set(categories) == {"ragas", "custom"}

    def test_retrieval_category_does_not_exist(self) -> None:
        """retrieval 카테고리가 존재하지 않는다."""
        categories = MetricRegistry.get_all_categories()
        assert "retrieval" not in categories

    def test_generation_category_does_not_exist(self) -> None:
        """generation 카테고리가 존재하지 않는다."""
        categories = MetricRegistry.get_all_categories()
        assert "generation" not in categories

    def test_exactly_two_categories(self) -> None:
        """카테고리가 정확히 2개다."""
        categories = MetricRegistry.get_all_categories()
        assert len(categories) == 2


# ==============================================================================
# AC-2: ragas 카테고리에 RAGAS 4대 메트릭 포함
# ==============================================================================


@pytest.mark.acceptance
class TestAC2RagasCategoryMetrics:
    """AC-2: ragas 카테고리에 faithfulness, answer_relevancy, context_precision, context_recall 포함."""

    def test_ragas_category_has_four_metrics(self) -> None:
        """ragas 카테고리는 4개 메트릭을 포함한다."""
        metrics = MetricRegistry.get_metrics_by_category("ragas")
        assert len(metrics) == 4

    def test_ragas_category_contains_faithfulness(self) -> None:
        """ragas 카테고리에 faithfulness가 포함된다."""
        metrics = MetricRegistry.get_metrics_by_category("ragas")
        assert "faithfulness" in metrics

    def test_ragas_category_contains_answer_relevancy(self) -> None:
        """ragas 카테고리에 answer_relevancy가 포함된다."""
        metrics = MetricRegistry.get_metrics_by_category("ragas")
        assert "answer_relevancy" in metrics

    def test_ragas_category_contains_context_precision(self) -> None:
        """ragas 카테고리에 context_precision이 포함된다."""
        metrics = MetricRegistry.get_metrics_by_category("ragas")
        assert "context_precision" in metrics

    def test_ragas_category_contains_context_recall(self) -> None:
        """ragas 카테고리에 context_recall이 포함된다."""
        metrics = MetricRegistry.get_metrics_by_category("ragas")
        assert "context_recall" in metrics

    def test_ragas_category_exact_metrics(self) -> None:
        """ragas 카테고리에 정확히 4개 RAGAS 메트릭만 존재한다."""
        metrics = set(MetricRegistry.get_metrics_by_category("ragas"))
        expected = {"faithfulness", "answer_relevancy", "context_precision", "context_recall"}
        assert metrics == expected


# ==============================================================================
# AC-3: custom 카테고리에 커스텀 2개 메트릭 포함
# ==============================================================================


@pytest.mark.acceptance
class TestAC3CustomCategoryMetrics:
    """AC-3: custom 카테고리에 context_f1, ndcg 포함."""

    def test_custom_category_has_two_metrics(self) -> None:
        """custom 카테고리는 2개 메트릭을 포함한다."""
        metrics = MetricRegistry.get_metrics_by_category("custom")
        assert len(metrics) == 2

    def test_custom_category_contains_context_f1(self) -> None:
        """custom 카테고리에 context_f1이 포함된다."""
        metrics = MetricRegistry.get_metrics_by_category("custom")
        assert "context_f1" in metrics

    def test_custom_category_contains_ndcg(self) -> None:
        """custom 카테고리에 ndcg가 포함된다."""
        metrics = MetricRegistry.get_metrics_by_category("custom")
        assert "ndcg" in metrics

    def test_custom_category_exact_metrics(self) -> None:
        """custom 카테고리에 정확히 context_f1, ndcg만 존재한다."""
        metrics = set(MetricRegistry.get_metrics_by_category("custom"))
        assert metrics == {"context_f1", "ndcg"}


# ==============================================================================
# AC-4: baseline 비교 가능 메트릭이 전체 6개
# ==============================================================================


@pytest.mark.acceptance
class TestAC4BaselineComparableMetrics:
    """AC-4: get_baseline_comparable_metrics()가 전체 6개 메트릭 반환."""

    def test_baseline_comparable_returns_six_metrics(self) -> None:
        """get_baseline_comparable_metrics()는 6개 메트릭을 반환한다."""
        comparable = MetricRegistry.get_baseline_comparable_metrics()
        assert len(comparable) == 6

    def test_baseline_comparable_contains_all_ragas_metrics(self) -> None:
        """baseline 비교 가능 메트릭에 RAGAS 4개 메트릭이 모두 포함된다."""
        comparable = set(MetricRegistry.get_baseline_comparable_metrics())
        ragas_metrics = {"faithfulness", "answer_relevancy", "context_precision", "context_recall"}
        assert ragas_metrics.issubset(comparable)

    def test_baseline_comparable_contains_custom_metrics(self) -> None:
        """baseline 비교 가능 메트릭에 커스텀 2개 메트릭이 모두 포함된다."""
        comparable = set(MetricRegistry.get_baseline_comparable_metrics())
        custom_metrics = {"context_f1", "ndcg"}
        assert custom_metrics.issubset(comparable)

    def test_baseline_comparable_equals_all_metrics(self) -> None:
        """baseline 비교 가능 메트릭 == 전체 메트릭 (모두 RAGAS/커스텀이므로)."""
        comparable = set(MetricRegistry.get_baseline_comparable_metrics())
        all_metrics = set(MetricRegistry.get_all_metrics())
        assert comparable == all_metrics

    def test_all_metrics_returns_exactly_six(self) -> None:
        """get_all_metrics()는 정확히 6개를 반환한다."""
        all_metrics = MetricRegistry.get_all_metrics()
        assert len(all_metrics) == 6


# ==============================================================================
# AC-5: OptimizationStartRequest.objective_metric이 str | None 타입
# ==============================================================================


@pytest.mark.acceptance
class TestAC5ObjectiveMetricSchema:
    """AC-5: OptimizationStartRequest.objective_metric이 str | None 타입."""

    def test_objective_metric_field_exists(self) -> None:
        """objective_metric 필드가 존재한다."""
        fields = OptimizationStartRequest.model_fields
        assert "objective_metric" in fields

    def test_objective_metric_singular_is_primary(self) -> None:
        """주 필드는 objective_metric (단수형, str | None)이다. 하위 호환용 복수형도 공존."""
        fields = OptimizationStartRequest.model_fields
        assert "objective_metric" in fields

    def test_objective_metric_accepts_none(self) -> None:
        """objective_metric=None으로 생성 가능하다."""
        from modules.m3.schemas import ModuleSelection, NodeSelection, PipelineConfigRequest

        config = PipelineConfigRequest(
            nodes=[
                NodeSelection(
                    node_type="retrieval",
                    modules=[ModuleSelection(module_type="bm25", parameters={"top_k": 10})],
                ),
            ],
            metrics=["faithfulness"],
            project_dir="/tmp/test",
            qa_data_path="s3://bucket/qa.parquet",
            corpus_data_path="s3://bucket/corpus.parquet",
        )
        request = OptimizationStartRequest(
            config=config,
            experiment_id="exp-123",
            objective_metric=None,
        )
        assert request.objective_metric is None

    def test_objective_metric_accepts_string(self) -> None:
        """objective_metric='faithfulness'로 생성 가능하다."""
        from modules.m3.schemas import ModuleSelection, NodeSelection, PipelineConfigRequest

        config = PipelineConfigRequest(
            nodes=[
                NodeSelection(
                    node_type="retrieval",
                    modules=[ModuleSelection(module_type="bm25", parameters={"top_k": 10})],
                ),
            ],
            metrics=["faithfulness"],
            project_dir="/tmp/test",
            qa_data_path="s3://bucket/qa.parquet",
            corpus_data_path="s3://bucket/corpus.parquet",
        )
        request = OptimizationStartRequest(
            config=config,
            experiment_id="exp-123",
            objective_metric="faithfulness",
        )
        assert request.objective_metric == "faithfulness"

    def test_default_objective_metric_is_none(self) -> None:
        """objective_metric의 기본값은 None이다."""
        from modules.m3.schemas import ModuleSelection, NodeSelection, PipelineConfigRequest

        config = PipelineConfigRequest(
            nodes=[
                NodeSelection(
                    node_type="retrieval",
                    modules=[ModuleSelection(module_type="bm25", parameters={"top_k": 10})],
                ),
            ],
            metrics=["faithfulness"],
            project_dir="/tmp/test",
            qa_data_path="s3://bucket/qa.parquet",
            corpus_data_path="s3://bucket/corpus.parquet",
        )
        request = OptimizationStartRequest(
            config=config,
            experiment_id="exp-123",
        )
        assert request.objective_metric is None


# ==============================================================================
# AC-6: _M3_TO_M2_BASELINE_METRIC_MAP에 retrieval_* 접두사 키 없음
# ==============================================================================


@pytest.mark.acceptance
class TestAC6BaselineMetricMapSimplified:
    """AC-6: _M3_TO_M2_BASELINE_METRIC_MAP에 retrieval_* 키 없음, RAGAS 6개 1:1 매핑만 존재."""

    def test_no_retrieval_prefix_keys(self) -> None:
        """매핑에 retrieval_ 접두사 키가 없다."""
        metric_map = M3Service._M3_TO_M2_BASELINE_METRIC_MAP
        retrieval_keys = [k for k in metric_map if k.startswith("retrieval_")]
        assert retrieval_keys == [], f"retrieval_* 키가 여전히 존재: {retrieval_keys}"

    def test_no_retrieval_precision_key(self) -> None:
        """retrieval_precision 키가 없다."""
        assert "retrieval_precision" not in M3Service._M3_TO_M2_BASELINE_METRIC_MAP

    def test_no_retrieval_recall_key(self) -> None:
        """retrieval_recall 키가 없다."""
        assert "retrieval_recall" not in M3Service._M3_TO_M2_BASELINE_METRIC_MAP

    def test_no_retrieval_f1_key(self) -> None:
        """retrieval_f1 키가 없다."""
        assert "retrieval_f1" not in M3Service._M3_TO_M2_BASELINE_METRIC_MAP

    def test_no_retrieval_ndcg_key(self) -> None:
        """retrieval_ndcg 키가 없다."""
        assert "retrieval_ndcg" not in M3Service._M3_TO_M2_BASELINE_METRIC_MAP

    def test_exactly_six_identity_mappings(self) -> None:
        """매핑이 정확히 6개 엔트리다."""
        metric_map = M3Service._M3_TO_M2_BASELINE_METRIC_MAP
        assert len(metric_map) == 6

    def test_all_mappings_are_identity(self) -> None:
        """모든 매핑이 key == value인 identity 매핑이다."""
        metric_map = M3Service._M3_TO_M2_BASELINE_METRIC_MAP
        for key, value in metric_map.items():
            assert key == value, f"non-identity 매핑 발견: {key} -> {value}"

    def test_contains_all_ragas_and_custom_metrics(self) -> None:
        """매핑에 RAGAS 4개 + 커스텀 2개 메트릭이 모두 존재한다."""
        metric_map = M3Service._M3_TO_M2_BASELINE_METRIC_MAP
        expected_keys = {
            "faithfulness",
            "answer_relevancy",
            "context_precision",
            "context_recall",
            "context_f1",
            "ndcg",
        }
        assert set(metric_map.keys()) == expected_keys


# ==============================================================================
# AC-7: _get_internal_generation_metric_names 메서드 삭제
# ==============================================================================


@pytest.mark.acceptance
class TestAC7GenerationMetricMethodRemoved:
    """AC-7: _get_internal_generation_metric_names 메서드 미존재, GENERATION_METRIC_REQUIRED 검증 없음."""

    def test_no_get_internal_generation_metric_names_method(self) -> None:
        """M3Service에 _get_internal_generation_metric_names 메서드가 없다."""
        assert not hasattr(
            M3Service, "_get_internal_generation_metric_names"
        ), "_get_internal_generation_metric_names 메서드가 여전히 존재함"

    def test_no_generation_metric_required_error_on_validation(
        self,
        real_m3_service: M3Service,
    ) -> None:
        """prompt_maker+generator 노드 선택 시 GENERATION_METRIC_REQUIRED 에러가 발생하지 않는다.

        RAGAS 메트릭만 선택해도 검증을 통과해야 한다.
        """
        from modules.m3.schemas import ModuleSelection, NodeSelection, PipelineConfigRequest

        config_request = PipelineConfigRequest(
            nodes=[
                NodeSelection(
                    node_type="retrieval",
                    modules=[ModuleSelection(module_type="bm25", parameters={"top_k": 10})],
                ),
                NodeSelection(
                    node_type="prompt_maker",
                    modules=[ModuleSelection(module_type="fstring", parameters={})],
                ),
                NodeSelection(
                    node_type="generator",
                    modules=[ModuleSelection(module_type="openai_llm", parameters={"llm": "gpt-4o-mini"})],
                ),
            ],
            metrics=["faithfulness", "answer_relevancy"],
            project_dir="/tmp/test",
            qa_data_path="s3://bucket/qa.parquet",
            corpus_data_path="s3://bucket/corpus.parquet",
        )

        # RAGAS 메트릭만 선택해도 GENERATION_METRIC_REQUIRED 에러가 나면 안 됨
        try:
            real_m3_service.validate_optimization_request(config_request)
        except OptimizationError as e:
            assert (
                e.error_code != "GENERATION_METRIC_REQUIRED"
            ), f"GENERATION_METRIC_REQUIRED 에러가 여전히 발생함: {e.message}"


# ==============================================================================
# H-1 방어: PipelineConfigBuilder RAGAS 메트릭 방어 처리
# ==============================================================================


@pytest.mark.acceptance
class TestH1PipelineConfigBuilderRagasDefense:
    """H-1: PipelineConfigBuilder가 RAGAS 메트릭을 받아도 깨지지 않는다."""

    def _build_config_with_metrics(self, metrics: list[str]) -> object:
        """빌더 패턴으로 PipelineConfigBuilder를 구성하고 build()를 호출한다."""
        from core.adapters.autorag_adapter import ModuleConfig

        builder = PipelineConfigBuilder()
        builder.add_node(
            "retrieval",
            [ModuleConfig(module_type="bm25", parameters={"top_k": 10})],
        )
        builder.set_metrics(metrics)
        builder.set_project_config(
            project_dir="/tmp/test",
            qa_data_path="s3://bucket/qa.parquet",
            corpus_data_path="s3://bucket/corpus.parquet",
        )
        return builder.build()

    def test_build_with_ragas_metrics_does_not_raise(self) -> None:
        """RAGAS 메트릭으로 build() 호출 시 예외가 발생하지 않는다."""
        config = self._build_config_with_metrics(["faithfulness", "context_precision"])
        assert config is not None

    def test_build_with_mixed_ragas_and_custom_metrics_does_not_raise(self) -> None:
        """RAGAS + 커스텀 메트릭 혼합으로 build() 호출 시 예외가 발생하지 않는다."""
        config = self._build_config_with_metrics(["faithfulness", "context_precision", "context_f1"])
        assert config is not None

    def test_build_with_only_ragas_metrics_has_nonempty_node_metrics(self) -> None:
        """RAGAS 메트릭만 전달해도 각 노드의 strategy.metrics가 비어 있지 않다.

        RAGAS 메트릭은 AutoRAG에 전달되지 않으므로, 최소 더미 메트릭이 채워져야 한다.
        """
        config = self._build_config_with_metrics(["faithfulness", "context_recall"])
        # 각 node_line 내의 각 노드의 strategy.metrics가 비어 있으면 안 됨
        for node_line in config.node_lines:
            for node in node_line.nodes:
                assert len(node.strategy.metrics) > 0, f"노드 {node.node_type}의 strategy.metrics가 비어 있음"
