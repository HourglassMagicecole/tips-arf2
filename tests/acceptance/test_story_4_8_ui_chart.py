"""Story 4.8 인수 테스트 -- AC-5, AC-6: UI 진행 표시 + 차트 컴포넌트 검증.

AC-5: Streamlit UI 실시간 모니터링 섹션 (간접 검증)
AC-6: Trial 메트릭 실시간 차트
    - create_trial_progress_chart 함수 반환값 검증
    - 빈 데이터, 단일 메트릭, 다중 메트릭 시나리오
    - 실패 Trial 마커 검증

TDD Red Phase: create_trial_progress_chart가 미구현이므로 ImportError/AttributeError로 실패.
Mock: 없음 (순수 함수 검증).
AI-P2: Mock 미사용.
"""

import pytest

# ==============================================================================
# Fixtures
# ==============================================================================


@pytest.fixture
def empty_trial_metrics():
    """빈 trial_metrics 리스트."""
    return []


@pytest.fixture
def single_metric_trial_metrics():
    """단일 메트릭을 포함한 trial_metrics 리스트."""
    return [
        {"trial_id": 1, "metrics": {"retrieval_f1": 0.80}, "status": "completed"},
        {"trial_id": 2, "metrics": {"retrieval_f1": 0.85}, "status": "completed"},
        {"trial_id": 3, "metrics": {"retrieval_f1": 0.90}, "status": "completed"},
    ]


@pytest.fixture
def multi_metric_trial_metrics():
    """다중 메트릭을 포함한 trial_metrics 리스트."""
    return [
        {
            "trial_id": 1,
            "metrics": {"retrieval_f1": 0.80, "bleu": 0.70, "precision": 0.85},
            "status": "completed",
        },
        {
            "trial_id": 2,
            "metrics": {"retrieval_f1": 0.85, "bleu": 0.75, "precision": 0.88},
            "status": "completed",
        },
        {
            "trial_id": 3,
            "metrics": {"retrieval_f1": 0.90, "bleu": 0.78, "precision": 0.92},
            "status": "completed",
        },
    ]


@pytest.fixture
def trial_metrics_with_failure():
    """실패 Trial을 포함한 trial_metrics 리스트."""
    return [
        {"trial_id": 1, "metrics": {"retrieval_f1": 0.80}, "status": "completed"},
        {"trial_id": 2, "metrics": {"retrieval_f1": 0.0}, "status": "failed"},
        {"trial_id": 3, "metrics": {"retrieval_f1": 0.85}, "status": "completed"},
        {"trial_id": 4, "metrics": {"retrieval_f1": 0.0}, "status": "timeout"},
    ]


# ==============================================================================
# AC-6: create_trial_progress_chart 함수 존재 및 기본 검증
# ==============================================================================


@pytest.mark.acceptance
class TestAC6TrialProgressChartExists:
    """AC-6: create_trial_progress_chart 함수 존재 및 import 가능."""

    def test_function_importable(self):
        """[P0] Given frontend.components.charts 모듈
        When create_trial_progress_chart를 import하면
        Then 성공한다.
        """
        from frontend.components.charts import create_trial_progress_chart

        assert callable(create_trial_progress_chart)

    def test_returns_plotly_figure(self, single_metric_trial_metrics):
        """[P0] Given 유효한 trial_metrics 데이터
        When create_trial_progress_chart() 호출하면
        Then plotly.graph_objects.Figure 인스턴스를 반환한다.
        """
        import plotly.graph_objects as go

        from frontend.components.charts import create_trial_progress_chart

        fig = create_trial_progress_chart(single_metric_trial_metrics)
        assert isinstance(fig, go.Figure)


# ==============================================================================
# AC-6: 빈 데이터 시나리오
# ==============================================================================


@pytest.mark.acceptance
class TestAC6EmptyData:
    """AC-6: 빈 trial_metrics 처리."""

    def test_empty_list_returns_figure(self, empty_trial_metrics):
        """[P0] Given 빈 trial_metrics 리스트
        When create_trial_progress_chart() 호출하면
        Then 빈 Figure를 반환한다 (에러 없이).
        """
        import plotly.graph_objects as go

        from frontend.components.charts import create_trial_progress_chart

        fig = create_trial_progress_chart(empty_trial_metrics)
        assert isinstance(fig, go.Figure)

    def test_empty_list_no_traces(self, empty_trial_metrics):
        """[P0] Given 빈 trial_metrics 리스트
        When create_trial_progress_chart() 호출하면
        Then Figure에 trace가 없다.
        """
        from frontend.components.charts import create_trial_progress_chart

        fig = create_trial_progress_chart(empty_trial_metrics)
        assert len(fig.data) == 0


# ==============================================================================
# AC-6: 단일 메트릭 시나리오
# ==============================================================================


@pytest.mark.acceptance
class TestAC6SingleMetric:
    """AC-6: 단일 메트릭을 가진 trial_metrics 차트 생성."""

    def test_single_metric_creates_one_trace(self, single_metric_trial_metrics):
        """[P0] Given 단일 메트릭(retrieval_f1)만 있는 trial_metrics
        When create_trial_progress_chart() 호출하면
        Then Figure에 1개 trace가 생성된다.
        """
        from frontend.components.charts import create_trial_progress_chart

        fig = create_trial_progress_chart(single_metric_trial_metrics)
        assert len(fig.data) == 1

    def test_single_metric_trace_has_correct_data_points(
        self, single_metric_trial_metrics
    ):
        """[P0] Given 3개 Trial의 단일 메트릭 데이터
        When create_trial_progress_chart() 호출하면
        Then trace에 3개 데이터 포인트가 있다.
        """
        from frontend.components.charts import create_trial_progress_chart

        fig = create_trial_progress_chart(single_metric_trial_metrics)
        assert len(fig.data) >= 1
        # 첫 번째 trace의 데이터 포인트 수 확인
        trace = fig.data[0]
        assert len(trace.y) == 3


# ==============================================================================
# AC-6: 다중 메트릭 시나리오
# ==============================================================================


@pytest.mark.acceptance
class TestAC6MultiMetric:
    """AC-6: 다중 메트릭을 가진 trial_metrics 차트 생성."""

    def test_multi_metric_creates_multiple_traces(self, multi_metric_trial_metrics):
        """[P0] Given 3개 메트릭(retrieval_f1, bleu, precision)이 있는 trial_metrics
        When create_trial_progress_chart() 호출하면
        Then Figure에 3개 trace가 생성된다 (메트릭별 1개).
        """
        from frontend.components.charts import create_trial_progress_chart

        fig = create_trial_progress_chart(multi_metric_trial_metrics)
        assert len(fig.data) == 3

    def test_multi_metric_each_trace_is_scatter(self, multi_metric_trial_metrics):
        """[P0] Given 다중 메트릭 trial_metrics
        When create_trial_progress_chart() 호출하면
        Then 각 trace가 Scatter 타입이다 (라인 차트).
        """
        import plotly.graph_objects as go

        from frontend.components.charts import create_trial_progress_chart

        fig = create_trial_progress_chart(multi_metric_trial_metrics)
        for trace in fig.data:
            assert isinstance(trace, go.Scatter)

    def test_multi_metric_traces_have_names(self, multi_metric_trial_metrics):
        """[P0] Given 다중 메트릭 trial_metrics
        When create_trial_progress_chart() 호출하면
        Then 각 trace에 메트릭 이름이 설정되어 있다.
        """
        from frontend.components.charts import create_trial_progress_chart

        fig = create_trial_progress_chart(multi_metric_trial_metrics)
        trace_names = [trace.name for trace in fig.data]
        assert "retrieval_f1" in trace_names
        assert "bleu" in trace_names
        assert "precision" in trace_names


# ==============================================================================
# AC-6: 실패 Trial 시나리오
# ==============================================================================


@pytest.mark.acceptance
class TestAC6FailedTrialMarker:
    """AC-6: 실패 Trial은 다른 마커로 표시."""

    def test_chart_handles_failed_trials(self, trial_metrics_with_failure):
        """[P0] Given 실패 Trial이 포함된 trial_metrics
        When create_trial_progress_chart() 호출하면
        Then 에러 없이 Figure가 생성된다.
        """
        import plotly.graph_objects as go

        from frontend.components.charts import create_trial_progress_chart

        fig = create_trial_progress_chart(trial_metrics_with_failure)
        assert isinstance(fig, go.Figure)

    def test_chart_includes_all_trials(self, trial_metrics_with_failure):
        """[P0] Given 4개 Trial(2 completed, 1 failed, 1 timeout)이 있을 때
        When create_trial_progress_chart() 호출하면
        Then 모든 4개 Trial이 차트에 포함된다.
        """
        from frontend.components.charts import create_trial_progress_chart

        fig = create_trial_progress_chart(trial_metrics_with_failure)
        # 최소 1개 trace가 있고, 4개 데이터 포인트가 있어야 함
        assert len(fig.data) >= 1
        # 첫 번째 trace의 데이터 포인트 확인
        trace = fig.data[0]
        assert len(trace.y) == 4
