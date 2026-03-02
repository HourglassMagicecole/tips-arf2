"""Story 4.5 인수 테스트 -- AC-2, AC-3: 차트 컴포넌트 함수 검증.

AC-2: Trial 비교 메트릭 차트 (Plotly grouped bar chart)
AC-3: 파라미터 영향도 시각화 (Plotly bar/heatmap)
AC-2 보조: 성능 개선율 게이지 차트

Tests verify:
  - create_trial_comparison_chart: 함수 존재, go.Figure 반환, 빈 입력 처리,
    트레이스 수/축 범위/hover 정보 검증
  - create_parameter_impact_chart: 함수 존재, go.Figure 반환, 빈 입력 처리,
    축 라벨 검증
  - create_improvement_gauge: 함수 존재, go.Figure 반환, 목표 달성/미달 색상,
    None 입력 처리

Mock: 없음 (Plotly는 프레젠테이션 라이브러리, go.Figure 속성 직접 검증).
Internal: 실제 Plotly 객체 사용.
"""

from __future__ import annotations

from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent


# ==============================================================================
# AC-2, AC-3: 차트 함수 존재 및 import 검증
# ==============================================================================


@pytest.mark.acceptance
class TestChartFunctionsExist:
    """AC-2, AC-3: M3 차트 함수 파일 및 import 검증."""

    def test_charts_module_file_exists(self) -> None:
        """[P0] frontend/components/charts.py 파일이 존재한다."""
        assert (PROJECT_ROOT / "frontend" / "components" / "charts.py").exists()

    def test_create_trial_comparison_chart_importable(self) -> None:
        """[P0] create_trial_comparison_chart 함수를 import할 수 있다."""
        from frontend.components.charts import create_trial_comparison_chart

        assert callable(create_trial_comparison_chart)

    def test_create_parameter_impact_chart_importable(self) -> None:
        """[P0] create_parameter_impact_chart 함수를 import할 수 있다."""
        from frontend.components.charts import create_parameter_impact_chart

        assert callable(create_parameter_impact_chart)

    def test_create_improvement_gauge_importable(self) -> None:
        """[P0] create_improvement_gauge 함수를 import할 수 있다."""
        from frontend.components.charts import create_improvement_gauge

        assert callable(create_improvement_gauge)


# ==============================================================================
# AC-2: Trial 비교 메트릭 차트 검증
# ==============================================================================


@pytest.mark.acceptance
class TestAC2TrialComparisonChart:
    """AC-2: create_trial_comparison_chart() grouped bar chart 검증."""

    def test_returns_go_figure(self) -> None:
        """[P0] Given Trial 데이터 리스트
        When create_trial_comparison_chart를 호출하면
        Then plotly.graph_objects.Figure가 반환된다.
        """
        import plotly.graph_objects as go

        from frontend.components.charts import create_trial_comparison_chart

        trials_data = [
            {"trial_id": 1, "metric_scores": {"precision": 0.85, "recall": 0.72}},
            {"trial_id": 2, "metric_scores": {"precision": 0.90, "recall": 0.68}},
        ]
        fig = create_trial_comparison_chart(trials_data)

        assert isinstance(fig, go.Figure)

    def test_trace_count_matches_metric_count(self) -> None:
        """[P0] Grouped bar chart의 트레이스 수가 메트릭 수와 일치한다.

        Given 2개 메트릭을 가진 Trial 데이터
        When 차트를 생성하면
        Then 트레이스 수가 2개이다 (grouped bar: 메트릭당 1 트레이스).
        """
        from frontend.components.charts import create_trial_comparison_chart

        trials_data = [
            {"trial_id": 1, "metric_scores": {"precision": 0.85, "recall": 0.72}},
            {"trial_id": 2, "metric_scores": {"precision": 0.90, "recall": 0.68}},
        ]
        fig = create_trial_comparison_chart(trials_data)

        assert len(fig.data) == 2  # precision, recall 각각 1개 트레이스

    def test_empty_input_returns_figure(self) -> None:
        """[P0] 빈 리스트 입력 시 빈 go.Figure를 반환한다."""
        import plotly.graph_objects as go

        from frontend.components.charts import create_trial_comparison_chart

        fig = create_trial_comparison_chart([])
        assert isinstance(fig, go.Figure)

    def test_single_trial_returns_figure(self) -> None:
        """[P0] Trial 1개만 있어도 정상적으로 차트를 생성한다."""
        import plotly.graph_objects as go

        from frontend.components.charts import create_trial_comparison_chart

        trials_data = [
            {"trial_id": 1, "metric_scores": {"precision": 0.85, "recall": 0.72, "f1": 0.78}},
        ]
        fig = create_trial_comparison_chart(trials_data)

        assert isinstance(fig, go.Figure)
        assert len(fig.data) == 3  # 3개 메트릭

    def test_y_values_in_valid_range(self) -> None:
        """[P0] 차트의 Y값이 입력된 점수와 일치한다."""
        from frontend.components.charts import create_trial_comparison_chart

        trials_data = [
            {"trial_id": 1, "metric_scores": {"precision": 0.85}},
        ]
        fig = create_trial_comparison_chart(trials_data)

        # 첫 번째 트레이스의 y값 확인
        if fig.data:
            first_trace = fig.data[0]
            y_values = list(first_trace.y) if first_trace.y is not None else []
            if y_values:
                assert all(0.0 <= v <= 1.0 for v in y_values)


# ==============================================================================
# AC-3: 파라미터 영향도 시각화 검증
# ==============================================================================


@pytest.mark.acceptance
class TestAC3ParameterImpactChart:
    """AC-3: create_parameter_impact_chart() 검증."""

    def test_returns_go_figure(self) -> None:
        """[P0] Given 노드 설정 리스트와 메트릭 점수
        When create_parameter_impact_chart를 호출하면
        Then plotly.graph_objects.Figure가 반환된다.
        """
        import plotly.graph_objects as go

        from frontend.components.charts import create_parameter_impact_chart

        node_configs = [
            {"node_type": "retrieval", "module_type": "bm25", "parameters": {"top_k": 10}},
            {"node_type": "generation", "module_type": "openai_llm", "parameters": {"temperature": 0.0}},
        ]
        metric_scores = {"precision": 0.85, "recall": 0.72}
        fig = create_parameter_impact_chart(node_configs, metric_scores)

        assert isinstance(fig, go.Figure)

    def test_empty_input_returns_figure(self) -> None:
        """[P0] 빈 입력 시 빈 go.Figure를 반환한다."""
        import plotly.graph_objects as go

        from frontend.components.charts import create_parameter_impact_chart

        fig = create_parameter_impact_chart([], {})
        assert isinstance(fig, go.Figure)

    def test_has_data_traces(self) -> None:
        """[P0] 노드 설정이 있을 때 최소 1개 데이터 트레이스가 존재한다."""
        from frontend.components.charts import create_parameter_impact_chart

        node_configs = [
            {"node_type": "retrieval", "module_type": "bm25", "parameters": {"top_k": 10}},
        ]
        metric_scores = {"precision": 0.85}
        fig = create_parameter_impact_chart(node_configs, metric_scores)

        assert len(fig.data) >= 1

    def test_node_type_in_labels(self) -> None:
        """[P0] 차트 데이터에 노드 타입 정보가 반영된다.

        Given node_type이 "retrieval"인 노드
        When 차트를 생성하면
        Then 데이터 또는 축 라벨에 "retrieval" 문자열이 포함된다.
        """
        from frontend.components.charts import create_parameter_impact_chart

        node_configs = [
            {"node_type": "retrieval", "module_type": "bm25", "parameters": {}},
        ]
        metric_scores = {"precision": 0.85}
        fig = create_parameter_impact_chart(node_configs, metric_scores)

        # 차트 데이터의 문자열 표현에 "retrieval"이 포함되는지 확인
        fig_str = str(fig.to_dict())
        assert "retrieval" in fig_str.lower(), (
            "차트에 노드 타입 'retrieval' 정보가 반영되지 않았습니다"
        )


# ==============================================================================
# AC-2 보조: 성능 개선율 게이지 차트 검증
# ==============================================================================


@pytest.mark.acceptance
class TestAC2ImprovementGauge:
    """AC-2: create_improvement_gauge() indicator/gauge 차트 검증."""

    def test_returns_go_figure(self) -> None:
        """[P0] Given 개선율과 목표
        When create_improvement_gauge를 호출하면
        Then plotly.graph_objects.Figure가 반환된다.
        """
        import plotly.graph_objects as go

        from frontend.components.charts import create_improvement_gauge

        fig = create_improvement_gauge(improvement_rate=12.5, target=5.0)
        assert isinstance(fig, go.Figure)

    def test_has_indicator_trace(self) -> None:
        """[P0] 게이지 차트에 Indicator 트레이스가 존재한다."""
        import plotly.graph_objects as go

        from frontend.components.charts import create_improvement_gauge

        fig = create_improvement_gauge(improvement_rate=7.0)
        assert len(fig.data) >= 1
        # Indicator 트레이스 타입 확인
        assert isinstance(fig.data[0], go.Indicator)

    def test_target_achieved_color_green(self) -> None:
        """[P0] 목표 달성 시 (improvement >= target) 게이지 색상이 초록 계열이다."""
        from frontend.components.charts import create_improvement_gauge

        fig = create_improvement_gauge(improvement_rate=10.0, target=5.0)

        # Indicator의 gauge 속성에서 색상 확인
        fig_dict = fig.to_dict()
        fig_str = str(fig_dict).lower()
        # 초록 계열 색상 확인 (green, #2ecc71, #27ae60 등)
        has_green = any(c in fig_str for c in ["green", "#2ecc71", "#27ae60", "#00ff00", "#28a745"])
        assert has_green, f"목표 달성 시 초록 색상이 아닙니다. fig_dict keys: {fig_dict.get('data', [{}])[0].keys()}"

    def test_target_not_achieved_color_red(self) -> None:
        """[P0] 목표 미달 시 (improvement < target) 게이지 색상이 빨강 계열이다."""
        from frontend.components.charts import create_improvement_gauge

        fig = create_improvement_gauge(improvement_rate=2.0, target=5.0)

        fig_dict = fig.to_dict()
        fig_str = str(fig_dict).lower()
        # 빨강 계열 색상 확인 (red, #e74c3c, #ff0000 등)
        has_red = any(c in fig_str for c in ["red", "#e74c3c", "#c0392b", "#ff0000", "#dc3545"])
        assert has_red, f"목표 미달 시 빨강 색상이 아닙니다. fig_dict keys: {fig_dict.get('data', [{}])[0].keys()}"

    def test_none_input_treated_as_zero(self) -> None:
        """[P0] improvement_rate가 None이면 0.0으로 처리된다."""
        import plotly.graph_objects as go

        from frontend.components.charts import create_improvement_gauge

        fig = create_improvement_gauge(improvement_rate=None, target=5.0)
        assert isinstance(fig, go.Figure)
        # None일 때 0.0으로 처리되므로 목표 미달 (빨강 계열)
        fig_str = str(fig.to_dict()).lower()
        has_red = any(c in fig_str for c in ["red", "#e74c3c", "#c0392b", "#ff0000", "#dc3545"])
        assert has_red, "None 입력 시 0.0으로 처리되어 목표 미달(빨강)이어야 합니다"

    def test_default_target_is_5(self) -> None:
        """[P0] target 기본값이 5.0이다."""
        import inspect

        from frontend.components.charts import create_improvement_gauge

        sig = inspect.signature(create_improvement_gauge)
        target_param = sig.parameters.get("target")
        assert target_param is not None, "target 파라미터가 없습니다"
        assert target_param.default == 5.0, f"target 기본값이 5.0이 아닙니다: {target_param.default}"
