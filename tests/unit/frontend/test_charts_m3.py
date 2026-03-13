"""M3 차트 함수 단위 테스트.

Task 5.2: create_trial_comparison_chart, create_parameter_impact_chart,
create_improvement_gauge 단위 테스트.

Mock 불필요: Plotly는 프레젠테이션 라이브러리. go.Figure 속성 직접 검증.
"""

from __future__ import annotations

import plotly.graph_objects as go

from frontend.components.charts import (
    create_improvement_gauge,
    create_parameter_impact_chart,
    create_trial_comparison_charts,
)

# ==============================================================================
# create_trial_comparison_charts 테스트
# ==============================================================================


class TestTrialComparisonCharts:
    """create_trial_comparison_charts 검증."""

    def test_returns_list_of_figures(self) -> None:
        """메트릭 수만큼 Figure 리스트를 반환한다."""
        trials = [{"trial_id": 1, "metric_scores": {"precision": 0.85}}]
        figs = create_trial_comparison_charts(trials)
        assert len(figs) == 1
        assert isinstance(figs[0], go.Figure)

    def test_figure_count_matches_metrics(self) -> None:
        """Figure 수가 메트릭 수와 일치한다."""
        trials = [
            {"trial_id": 1, "metric_scores": {"precision": 0.85, "recall": 0.7}},
            {"trial_id": 2, "metric_scores": {"precision": 0.9, "recall": 0.65}},
        ]
        figs = create_trial_comparison_charts(trials)
        assert len(figs) == 2  # precision, recall

    def test_empty_input(self) -> None:
        """빈 리스트 입력 시 빈 리스트를 반환한다."""
        figs = create_trial_comparison_charts([])
        assert figs == []

    def test_each_figure_has_trial_bars(self) -> None:
        """각 Figure의 bar 수가 Trial 수와 일치한다."""
        trials = [
            {"trial_id": 1, "metric_scores": {"a": 0.8, "b": 0.6}},
            {"trial_id": 2, "metric_scores": {"a": 0.9, "b": 0.5}},
        ]
        figs = create_trial_comparison_charts(trials)
        # 각 메트릭 차트에 Trial 2개분의 bar가 하나의 trace에 들어감
        assert len(figs[0].data) == 1
        assert list(figs[0].data[0].y) == [0.8, 0.9]

    def test_y_values_match_input(self) -> None:
        """차트의 y값이 입력 점수와 일치한다."""
        trials = [{"trial_id": 1, "metric_scores": {"precision": 0.85}}]
        figs = create_trial_comparison_charts(trials)
        assert list(figs[0].data[0].y) == [0.85]


# ==============================================================================
# create_parameter_impact_chart 테스트
# ==============================================================================


class TestParameterImpactChart:
    """create_parameter_impact_chart 검증."""

    def test_returns_go_figure(self) -> None:
        """go.Figure를 반환한다."""
        configs = [
            {"node_type": "retrieval", "module_type": "bm25", "parameters": {"top_k": 10}},
        ]
        scores = {"precision": 0.85}
        fig = create_parameter_impact_chart(configs, scores)
        assert isinstance(fig, go.Figure)

    def test_empty_input(self) -> None:
        """빈 입력 시 빈 Figure를 반환한다."""
        fig = create_parameter_impact_chart([], {})
        assert isinstance(fig, go.Figure)
        assert len(fig.data) == 0

    def test_has_data_for_multiple_nodes(self) -> None:
        """복수 노드일 때 데이터가 존재한다."""
        configs = [
            {"node_type": "retrieval", "module_type": "bm25", "parameters": {}},
            {"node_type": "generation", "module_type": "openai_llm", "parameters": {}},
        ]
        scores = {"precision": 0.85, "recall": 0.72}
        fig = create_parameter_impact_chart(configs, scores)
        assert len(fig.data) >= 1

    def test_node_type_in_chart_data(self) -> None:
        """차트 데이터에 노드 타입 정보가 반영된다."""
        configs = [
            {"node_type": "retrieval", "module_type": "bm25", "parameters": {}},
        ]
        scores = {"precision": 0.85}
        fig = create_parameter_impact_chart(configs, scores)
        fig_str = str(fig.to_dict()).lower()
        assert "retrieval" in fig_str


# ==============================================================================
# create_improvement_gauge 테스트
# ==============================================================================


class TestImprovementGauge:
    """create_improvement_gauge 검증."""

    def test_returns_go_figure(self) -> None:
        """go.Figure를 반환한다."""
        fig = create_improvement_gauge(10.0, 5.0)
        assert isinstance(fig, go.Figure)

    def test_has_indicator_trace(self) -> None:
        """Indicator 트레이스를 포함한다."""
        fig = create_improvement_gauge(7.0)
        assert len(fig.data) >= 1
        assert isinstance(fig.data[0], go.Indicator)

    def test_target_achieved_green(self) -> None:
        """목표 달성 시 초록 색상."""
        fig = create_improvement_gauge(10.0, 5.0)
        fig_str = str(fig.to_dict()).lower()
        assert any(c in fig_str for c in ["green", "#2ecc71", "#27ae60"])

    def test_target_not_achieved_red(self) -> None:
        """목표 미달 시 빨강 색상."""
        fig = create_improvement_gauge(2.0, 5.0)
        fig_str = str(fig.to_dict()).lower()
        assert any(c in fig_str for c in ["red", "#e74c3c", "#c0392b"])

    def test_none_input_treated_as_zero(self) -> None:
        """None 입력 시 0.0으로 처리된다."""
        fig = create_improvement_gauge(None, 5.0)
        assert isinstance(fig, go.Figure)
        # 0.0이므로 목표 미달 -> 빨강
        fig_str = str(fig.to_dict()).lower()
        assert any(c in fig_str for c in ["red", "#e74c3c", "#c0392b"])

    def test_default_target_is_5(self) -> None:
        """target 기본값이 5.0이다."""
        import inspect

        sig = inspect.signature(create_improvement_gauge)
        target_param = sig.parameters.get("target")
        assert target_param is not None
        assert target_param.default == 5.0
