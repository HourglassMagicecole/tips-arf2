"""Plotly 차트 컴포넌트.

M2 평가 결과 대시보드에서 사용하는 메트릭 시각화 차트를 정의한다.
- create_metric_bar_chart: 메트릭별 점수 바 차트
- create_metric_radar_chart: 전체 메트릭 프로파일 레이더 차트
"""

from __future__ import annotations

import plotly.graph_objects as go


def create_metric_bar_chart(metric_scores: dict[str, float]) -> go.Figure:
    """메트릭별 점수 바 차트를 생성한다.

    점수에 따라 색상을 구분한다:
    - >= 0.8: 초록 (#2ecc71)
    - >= 0.5: 주황 (#f39c12)
    - < 0.5: 빨강 (#e74c3c)

    Args:
        metric_scores: 메트릭 이름 → 점수 (0.0~1.0) 딕셔너리.

    Returns:
        Plotly go.Figure 바 차트.
    """
    names = list(metric_scores.keys())
    values = list(metric_scores.values())
    colors = [
        "#2ecc71" if v >= 0.8 else "#f39c12" if v >= 0.5 else "#e74c3c"
        for v in values
    ]

    fig = go.Figure(
        data=[
            go.Bar(
                x=names,
                y=values,
                marker_color=colors,
            )
        ]
    )
    fig.update_layout(
        title="메트릭별 점수",
        yaxis={"range": [0, 1], "title": "점수"},
        xaxis={"title": "메트릭"},
    )
    return fig


def create_metric_radar_chart(metric_scores: dict[str, float]) -> go.Figure:
    """메트릭 프로파일 레이더 차트를 생성한다.

    폐합 폴리곤 형태로 첫 값을 마지막에 반복한다.
    방사형 축 범위는 [0, 1]이다.

    Args:
        metric_scores: 메트릭 이름 → 점수 (0.0~1.0) 딕셔너리.

    Returns:
        Plotly go.Figure 레이더 차트.
    """
    categories = list(metric_scores.keys())
    values = list(metric_scores.values())

    # 폐합 폴리곤: 첫 값을 마지막에 추가
    if categories:
        categories_closed = categories + [categories[0]]
        values_closed = values + [values[0]]
    else:
        categories_closed = []
        values_closed = []

    fig = go.Figure(
        data=go.Scatterpolar(
            r=values_closed,
            theta=categories_closed,
            fill="toself",
        )
    )
    fig.update_layout(
        title="메트릭 프로파일",
        polar={"radialaxis": {"visible": True, "range": [0, 1]}},
    )
    return fig
