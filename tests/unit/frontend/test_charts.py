"""Plotly 차트 함수 단위 테스트.

create_metric_bar_chart, create_metric_radar_chart의 반환값,
데이터 포인트 수, 색상 매핑, 빈 입력 처리를 검증한다.
"""

import plotly.graph_objects as go

from frontend.components.charts import create_metric_bar_chart, create_metric_radar_chart

# ==============================================================================
# create_metric_bar_chart
# ==============================================================================


class TestCreateMetricBarChart:
    """create_metric_bar_chart 단위 테스트."""

    def test_returns_figure(self) -> None:
        """go.Figure 객체를 반환한다."""
        scores = {"precision": 0.9, "recall": 0.7}
        fig = create_metric_bar_chart(scores)
        assert isinstance(fig, go.Figure)

    def test_data_count_matches_input(self) -> None:
        """바 차트의 데이터 포인트 수가 입력 메트릭 수와 일치한다."""
        scores = {"a": 0.8, "b": 0.5, "c": 0.3}
        fig = create_metric_bar_chart(scores)
        bar_data = fig.data[0]
        assert len(bar_data.x) == 3
        assert len(bar_data.y) == 3

    def test_values_match_input(self) -> None:
        """바 차트 값이 입력과 일치한다."""
        scores = {"precision": 0.85, "recall": 0.72}
        fig = create_metric_bar_chart(scores)
        bar_data = fig.data[0]
        assert tuple(bar_data.y) == (0.85, 0.72)

    def test_names_match_input(self) -> None:
        """바 차트 이름이 입력과 일치한다."""
        scores = {"precision": 0.85, "recall": 0.72}
        fig = create_metric_bar_chart(scores)
        bar_data = fig.data[0]
        assert tuple(bar_data.x) == ("precision", "recall")

    def test_color_green_for_high_score(self) -> None:
        """점수 >= 0.8 -> 초록색 (#2ecc71)."""
        scores = {"high": 0.9}
        fig = create_metric_bar_chart(scores)
        bar_data = fig.data[0]
        assert tuple(bar_data.marker.color) == ("#2ecc71",)

    def test_color_orange_for_mid_score(self) -> None:
        """0.5 <= 점수 < 0.8 -> 주황색 (#f39c12)."""
        scores = {"mid": 0.6}
        fig = create_metric_bar_chart(scores)
        bar_data = fig.data[0]
        assert tuple(bar_data.marker.color) == ("#f39c12",)

    def test_color_red_for_low_score(self) -> None:
        """점수 < 0.5 -> 빨강색 (#e74c3c)."""
        scores = {"low": 0.3}
        fig = create_metric_bar_chart(scores)
        bar_data = fig.data[0]
        assert tuple(bar_data.marker.color) == ("#e74c3c",)

    def test_mixed_colors(self) -> None:
        """다양한 점수에 대해 색상이 올바르게 매핑된다."""
        scores = {"high": 0.85, "mid": 0.65, "low": 0.3}
        fig = create_metric_bar_chart(scores)
        bar_data = fig.data[0]
        assert tuple(bar_data.marker.color) == ("#2ecc71", "#f39c12", "#e74c3c")

    def test_boundary_08_is_green(self) -> None:
        """경계값 0.8 -> 초록."""
        scores = {"boundary": 0.8}
        fig = create_metric_bar_chart(scores)
        bar_data = fig.data[0]
        assert tuple(bar_data.marker.color) == ("#2ecc71",)

    def test_boundary_05_is_orange(self) -> None:
        """경계값 0.5 -> 주황."""
        scores = {"boundary": 0.5}
        fig = create_metric_bar_chart(scores)
        bar_data = fig.data[0]
        assert tuple(bar_data.marker.color) == ("#f39c12",)

    def test_yaxis_range(self) -> None:
        """Y축 범위가 [0, 1]이다."""
        scores = {"a": 0.5}
        fig = create_metric_bar_chart(scores)
        assert fig.layout.yaxis.range == (0, 1)

    def test_empty_input(self) -> None:
        """빈 딕셔너리 입력 -> 빈 데이터."""
        fig = create_metric_bar_chart({})
        assert isinstance(fig, go.Figure)
        bar_data = fig.data[0]
        assert len(bar_data.x) == 0
        assert len(bar_data.y) == 0

    def test_single_metric(self) -> None:
        """단일 메트릭 입력."""
        scores = {"only": 0.75}
        fig = create_metric_bar_chart(scores)
        bar_data = fig.data[0]
        assert len(bar_data.x) == 1
        assert bar_data.y[0] == 0.75


# ==============================================================================
# create_metric_radar_chart
# ==============================================================================


class TestCreateMetricRadarChart:
    """create_metric_radar_chart 단위 테스트."""

    def test_returns_figure(self) -> None:
        """go.Figure 객체를 반환한다."""
        scores = {"precision": 0.9, "recall": 0.7}
        fig = create_metric_radar_chart(scores)
        assert isinstance(fig, go.Figure)

    def test_closed_polygon(self) -> None:
        """레이더 차트는 폐합 폴리곤이다 (첫 값이 마지막에 반복)."""
        scores = {"a": 0.8, "b": 0.6, "c": 0.4}
        fig = create_metric_radar_chart(scores)
        polar_data = fig.data[0]
        # 3개 입력 + 1개 폐합 = 4개
        assert len(polar_data.r) == 4
        assert len(polar_data.theta) == 4
        # 첫 값과 마지막 값이 동일
        assert polar_data.r[0] == polar_data.r[-1]
        assert polar_data.theta[0] == polar_data.theta[-1]

    def test_values_match_input(self) -> None:
        """레이더 차트 값이 입력과 일치한다 (폐합 전)."""
        scores = {"a": 0.8, "b": 0.6}
        fig = create_metric_radar_chart(scores)
        polar_data = fig.data[0]
        assert polar_data.r[0] == 0.8
        assert polar_data.r[1] == 0.6

    def test_fill_toself(self) -> None:
        """fill="toself"이 설정되어 있다."""
        scores = {"a": 0.8}
        fig = create_metric_radar_chart(scores)
        polar_data = fig.data[0]
        assert polar_data.fill == "toself"

    def test_radial_axis_range(self) -> None:
        """방사형 축 범위가 [0, 1]이다."""
        scores = {"a": 0.5}
        fig = create_metric_radar_chart(scores)
        radial_range = fig.layout.polar.radialaxis.range
        assert tuple(radial_range) == (0, 1)

    def test_radial_axis_visible(self) -> None:
        """방사형 축이 visible이다."""
        scores = {"a": 0.5}
        fig = create_metric_radar_chart(scores)
        assert fig.layout.polar.radialaxis.visible is True

    def test_empty_input(self) -> None:
        """빈 딕셔너리 입력 -> 빈 데이터."""
        fig = create_metric_radar_chart({})
        assert isinstance(fig, go.Figure)
        polar_data = fig.data[0]
        assert len(polar_data.r) == 0
        assert len(polar_data.theta) == 0

    def test_single_metric_closed(self) -> None:
        """단일 메트릭 -> 2개 포인트 (1 + 폐합)."""
        scores = {"only": 0.75}
        fig = create_metric_radar_chart(scores)
        polar_data = fig.data[0]
        assert len(polar_data.r) == 2
        assert polar_data.r[0] == polar_data.r[1]
