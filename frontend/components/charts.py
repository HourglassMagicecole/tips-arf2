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
    colors = ["#2ecc71" if v >= 0.8 else "#f39c12" if v >= 0.5 else "#e74c3c" for v in values]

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


# ==============================================================================
# M3 최적화 대시보드 차트
# ==============================================================================


def create_trial_comparison_charts(
    trials_data: list[dict],
) -> list[go.Figure]:
    """메트릭별 Trial 점수 비교 차트를 생성한다.

    메트릭마다 별도 bar chart를 만들어 Trial 간 차이를 명확히 보여준다.
    y축 범위를 해당 메트릭의 실제 값 범위에 맞춰 차이가 잘 드러나게 한다.

    Args:
        trials_data: Trial 목록. 각 dict 구조:
            {"trial_id": int, "metric_scores": {"metric_name": float, ...}}

    Returns:
        메트릭별 go.Figure 리스트. 빈 입력 시 빈 리스트 반환.
    """
    if not trials_data:
        return []

    metric_names: list[str] = []
    for trial in trials_data:
        for name in trial.get("metric_scores", {}):
            if name not in metric_names:
                metric_names.append(name)

    trial_labels = [f"Trial {t.get('trial_id', '?')}" for t in trials_data]
    figures: list[go.Figure] = []

    for metric_name in metric_names:
        scores = [t.get("metric_scores", {}).get(metric_name, 0.0) for t in trials_data]
        min_score = min(scores) if scores else 0.0
        max_score = max(scores) if scores else 1.0
        margin = max((max_score - min_score) * 0.2, 0.01)
        y_min = max(0, min_score - margin)
        y_max = min(1, max_score + margin)

        fig = go.Figure()
        fig.add_trace(
            go.Bar(
                x=trial_labels,
                y=scores,
                text=[f"{s:.4f}" for s in scores],
                textposition="outside",
                hovertemplate="<b>%{x}</b><br>" + f"{metric_name}: " + "%{y:.4f}<extra></extra>",
            )
        )
        fig.update_layout(
            title=metric_name,
            xaxis={"title": "Trial"},
            yaxis={"title": "점수", "range": [y_min, y_max]},
            height=300,
            margin={"t": 40, "b": 40},
        )
        figures.append(fig)

    return figures


def create_parameter_impact_chart(
    node_configs: list[dict],
    metric_scores: dict[str, float],
) -> go.Figure:
    """노드별 모듈/파라미터가 성능에 미치는 영향도 차트를 생성한다.

    노드별로 선택된 모듈 타입과 해당 Trial의 메트릭 점수를 시각화한다.
    Horizontal bar chart로 표현한다.

    Args:
        node_configs: 노드별 설정 리스트. 각 dict 구조:
            {"node_type": str, "module_type": str, "parameters": dict}
        metric_scores: 해당 Trial의 메트릭 점수 dict.

    Returns:
        Plotly go.Figure.
        빈 입력 시 빈 Figure 반환.
    """
    if not node_configs or not metric_scores:
        return go.Figure()

    # 대표 메트릭: 평균 점수
    avg_score = sum(metric_scores.values()) / len(metric_scores) if metric_scores else 0.0

    labels = []
    scores = []
    colors = []
    hover_texts = []

    for config in node_configs:
        node_type = config.get("node_type", "unknown")
        module_type = config.get("module_type", "unknown")
        parameters = config.get("parameters", {})

        label = f"{node_type}: {module_type}"
        labels.append(label)
        scores.append(avg_score)

        # 색상: 점수에 따라 gradational
        if avg_score >= 0.8:
            colors.append("#2ecc71")
        elif avg_score >= 0.5:
            colors.append("#f39c12")
        else:
            colors.append("#e74c3c")

        # 호버: 파라미터 상세값 표시
        param_str = ", ".join(f"{k}={v}" for k, v in parameters.items()) if parameters else "없음"
        hover_texts.append(f"노드: {node_type}<br>모듈: {module_type}<br>파라미터: {param_str}")

    fig = go.Figure(
        data=[
            go.Bar(
                y=labels,
                x=scores,
                orientation="h",
                marker_color=colors,
                hovertext=hover_texts,
                hoverinfo="text",
            )
        ]
    )
    fig.update_layout(
        title="노드별 모듈 구성 및 성능",
        xaxis={"title": "평균 메트릭 점수", "range": [0, 1]},
        yaxis={"title": ""},
    )
    return fig


def create_trial_progress_chart(
    trial_metrics: list[dict],
) -> go.Figure:
    """Trial별 메트릭 점수 라인 차트를 생성한다.

    X축: Trial ID, Y축: 메트릭 점수 (0.0~1.0).
    각 메트릭을 별도 trace(라인)로 표시한다.
    실패한 Trial(status != 'completed')은 'x' 마커 심볼로 표시한다.

    Args:
        trial_metrics: Trial 목록. 각 dict 구조:
            {"trial_id": int, "metrics": {"metric_name": float, ...}, "status": str}

    Returns:
        Plotly go.Figure (라인 차트).
        빈 리스트 입력 시 빈 Figure 반환.
    """
    if not trial_metrics:
        return go.Figure()

    # 모든 Trial에서 메트릭 이름 수집 (순서 유지)
    metric_names: list[str] = []
    for trial in trial_metrics:
        for name in trial.get("metrics", {}):
            if name not in metric_names:
                metric_names.append(name)

    trial_ids = [t.get("trial_id", 0) for t in trial_metrics]
    statuses = [t.get("status", "completed") for t in trial_metrics]

    # 성공/실패 마커 심볼 매핑
    marker_symbols = ["circle" if s == "completed" else "x" for s in statuses]

    fig = go.Figure()
    for metric_name in metric_names:
        scores = [t.get("metrics", {}).get(metric_name, 0.0) for t in trial_metrics]
        fig.add_trace(
            go.Scatter(
                x=trial_ids,
                y=scores,
                mode="lines+markers",
                name=metric_name,
                marker={"symbol": marker_symbols, "size": 8},
                hovertemplate=("<b>Trial %{x}</b><br>" f"{metric_name}: " + "%{y:.3f}<extra></extra>"),
            )
        )

    fig.update_layout(
        title="Trial별 메트릭 진행",
        xaxis={"title": "Trial ID", "dtick": 1},
        yaxis={"title": "메트릭 점수", "range": [0, 1]},
        hovermode="x unified",
    )
    return fig


def create_improvement_gauge(
    improvement_rate: float | None,
    target: float = 5.0,
) -> go.Figure:
    """성능 개선율 게이지 차트를 생성한다.

    NFR-P06 목표(기본 5%) 대비 개선율을 게이지로 표시한다.

    Args:
        improvement_rate: 성능 개선율 (%). None이면 0.0으로 처리.
        target: NFR-P06 목표 개선율 (%). 기본 5.0.

    Returns:
        Plotly go.Figure (indicator gauge).
    """
    rate = improvement_rate if improvement_rate is not None else 0.0
    is_achieved = rate >= target
    bar_color = "#2ecc71" if is_achieved else "#e74c3c"

    fig = go.Figure(
        go.Indicator(
            mode="gauge+number+delta",
            value=rate,
            title={"text": "성능 개선율 (%)"},
            delta={"reference": target, "relative": False},
            gauge={
                "axis": {"range": [0, max(rate * 1.5, target * 2, 10)]},
                "bar": {"color": bar_color},
                "threshold": {
                    "line": {"color": "red", "width": 4},
                    "thickness": 0.75,
                    "value": target,
                },
            },
        )
    )
    return fig


# ==============================================================================
# M1 벤치마크 차트 (NFR-P02)
# ==============================================================================


def create_confusion_matrix_chart(
    tp: int,
    fp: int,
    fn: int,
    tn: int,
) -> go.Figure:
    """Confusion Matrix 히트맵 차트를 생성한다.

    Args:
        tp: True Positive (시스템 PASSED, 전문가 PASSED).
        fp: False Positive (시스템 PASSED, 전문가 FAILED).
        fn: False Negative (시스템 FAILED, 전문가 PASSED).
        tn: True Negative (시스템 FAILED, 전문가 FAILED).

    Returns:
        Plotly go.Figure 히트맵 차트.
    """
    z = [[tp, fp], [fn, tn]]
    labels = [["TP", "FP"], ["FN", "TN"]]
    text = [[f"{labels[i][j]}<br>{z[i][j]}" for j in range(2)] for i in range(2)]

    fig = go.Figure(
        data=go.Heatmap(
            z=z,
            x=["PASSED (전문가)", "FAILED (전문가)"],
            y=["PASSED (시스템)", "FAILED (시스템)"],
            text=text,
            texttemplate="%{text}",
            colorscale="Blues",
            showscale=False,
        )
    )
    fig.update_layout(
        title="Confusion Matrix",
        xaxis={"title": "전문가 판정 (골드 레이블)"},
        yaxis={"title": "시스템 판정 (RAGAS)", "autorange": "reversed"},
    )
    return fig
