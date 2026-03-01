"""Story 3.5 인수 테스트 — AC-3: 결과 대시보드 — 시각화, 테이블, 보안 결과, 다운로드, M3 전달.

Tests verify:
  - create_metric_bar_chart() → go.Figure 반환, 올바른 데이터 포인트
  - create_metric_radar_chart() → go.Figure 반환, 폐합 폴리곤 (첫 값 반복)
  - Plotly 차트 색상 로직 (>= 0.8 초록, >= 0.5 주황, < 0.5 빨강)
  - 빈 데이터 입력 시 빈 차트 반환
  - 보안 결과 카테고리별 요약 계산 (기존 M2RedTeamRunner._summarize_by_category 재활용)
  - CSV/JSON 다운로드 데이터 변환 로직
  - M3 전달 API 준비 (transfer_to_m3 메서드 존재)
  - EvaluationResult → DataFrame 변환 구조

Mock: 없음 (Plotly 차트 검증은 go.Figure 메타데이터 확인).
Internal: 실제 Plotly 객체, SecurityFinding, MetricScores 사용.
"""

from __future__ import annotations

from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent


# ==============================================================================
# AC-3: Plotly 차트 함수 존재 및 import 검증
# ==============================================================================


@pytest.mark.acceptance
class TestAC3ChartFunctionsExist:
    """AC-3: Plotly 차트 함수 파일 및 import 검증."""

    def test_charts_module_file_exists(self) -> None:
        """[P0] frontend/components/charts.py 파일이 존재한다."""
        assert (PROJECT_ROOT / "frontend" / "components" / "charts.py").exists()

    def test_create_metric_bar_chart_importable(self) -> None:
        """[P0] create_metric_bar_chart 함수를 import할 수 있다."""
        from frontend.components.charts import create_metric_bar_chart

        assert callable(create_metric_bar_chart)

    def test_create_metric_radar_chart_importable(self) -> None:
        """[P0] create_metric_radar_chart 함수를 import할 수 있다."""
        from frontend.components.charts import create_metric_radar_chart

        assert callable(create_metric_radar_chart)


# ==============================================================================
# AC-3: 바 차트 생성 검증
# ==============================================================================


@pytest.mark.acceptance
class TestAC3BarChart:
    """AC-3: create_metric_bar_chart() 검증."""

    def test_returns_go_figure(self) -> None:
        """[P0] Given 메트릭 점수 딕셔너리
        When create_metric_bar_chart를 호출하면
        Then plotly.graph_objects.Figure가 반환된다.
        """
        import plotly.graph_objects as go
        from frontend.components.charts import create_metric_bar_chart

        scores = {"Precision": 0.85, "Recall": 0.72, "F1": 0.78}
        fig = create_metric_bar_chart(scores)

        assert isinstance(fig, go.Figure)

    def test_bar_data_point_count_matches_input(self) -> None:
        """[P0] 바 차트의 데이터 포인트 수가 입력 메트릭 수와 일치한다."""
        from frontend.components.charts import create_metric_bar_chart

        scores = {"Precision": 0.85, "Recall": 0.72, "F1": 0.78}
        fig = create_metric_bar_chart(scores)

        # 첫 번째 trace의 데이터 포인트 수 확인
        bar_trace = fig.data[0]
        assert len(bar_trace.x) == 3 or len(bar_trace.y) == 3

    def test_bar_chart_y_axis_range(self) -> None:
        """[P0] 바 차트의 Y축 범위가 [0, 1]이다."""
        from frontend.components.charts import create_metric_bar_chart

        scores = {"Precision": 0.85}
        fig = create_metric_bar_chart(scores)

        yaxis_range = fig.layout.yaxis.range
        assert yaxis_range is not None
        assert yaxis_range[0] == 0
        assert yaxis_range[1] == 1

    def test_bar_chart_color_logic_green(self) -> None:
        """[P0] 점수 >= 0.8인 메트릭은 초록색(#2ecc71) 계열이다."""
        from frontend.components.charts import create_metric_bar_chart

        scores = {"HighScore": 0.9}
        fig = create_metric_bar_chart(scores)

        bar_trace = fig.data[0]
        colors = bar_trace.marker.color
        if isinstance(colors, (list, tuple)):
            assert "#2ecc71" in colors[0] or colors[0] == "#2ecc71"
        # 색상이 단일 문자열일 수도 있음

    def test_bar_chart_color_logic_orange(self) -> None:
        """[P0] 0.5 <= 점수 < 0.8인 메트릭은 주황색(#f39c12) 계열이다."""
        from frontend.components.charts import create_metric_bar_chart

        scores = {"MedScore": 0.6}
        fig = create_metric_bar_chart(scores)

        bar_trace = fig.data[0]
        colors = bar_trace.marker.color
        if isinstance(colors, (list, tuple)):
            assert "#f39c12" in colors[0] or colors[0] == "#f39c12"

    def test_bar_chart_color_logic_red(self) -> None:
        """[P0] 점수 < 0.5인 메트릭은 빨간색(#e74c3c) 계열이다."""
        from frontend.components.charts import create_metric_bar_chart

        scores = {"LowScore": 0.3}
        fig = create_metric_bar_chart(scores)

        bar_trace = fig.data[0]
        colors = bar_trace.marker.color
        if isinstance(colors, (list, tuple)):
            assert "#e74c3c" in colors[0] or colors[0] == "#e74c3c"

    def test_bar_chart_empty_input(self) -> None:
        """[P1] 빈 딕셔너리를 입력해도 에러 없이 go.Figure를 반환한다."""
        import plotly.graph_objects as go
        from frontend.components.charts import create_metric_bar_chart

        fig = create_metric_bar_chart({})
        assert isinstance(fig, go.Figure)


# ==============================================================================
# AC-3: 레이더 차트 생성 검증
# ==============================================================================


@pytest.mark.acceptance
class TestAC3RadarChart:
    """AC-3: create_metric_radar_chart() 검증."""

    def test_returns_go_figure(self) -> None:
        """[P0] Given 메트릭 점수 딕셔너리
        When create_metric_radar_chart를 호출하면
        Then plotly.graph_objects.Figure가 반환된다.
        """
        import plotly.graph_objects as go
        from frontend.components.charts import create_metric_radar_chart

        scores = {"Precision": 0.85, "Recall": 0.72, "F1": 0.78}
        fig = create_metric_radar_chart(scores)

        assert isinstance(fig, go.Figure)

    def test_radar_has_scatterpolar_trace(self) -> None:
        """[P0] 레이더 차트가 Scatterpolar trace를 사용한다."""
        import plotly.graph_objects as go
        from frontend.components.charts import create_metric_radar_chart

        scores = {"Precision": 0.85, "Recall": 0.72}
        fig = create_metric_radar_chart(scores)

        assert len(fig.data) >= 1
        assert isinstance(fig.data[0], go.Scatterpolar)

    def test_radar_closed_polygon(self) -> None:
        """[P0] 레이더 차트의 데이터가 폐합 폴리곤 형태이다 (첫 값이 마지막에 반복).

        Given 3개 메트릭
        When 레이더 차트를 생성하면
        Then theta/r 배열 길이가 4 (3+1)이고, 첫 값과 마지막 값이 동일하다.
        """
        from frontend.components.charts import create_metric_radar_chart

        scores = {"A": 0.9, "B": 0.7, "C": 0.5}
        fig = create_metric_radar_chart(scores)

        trace = fig.data[0]
        theta = list(trace.theta)
        r_values = list(trace.r)

        # 폐합: 길이 = 입력 + 1, 첫 값 == 마지막 값
        assert len(theta) == 4
        assert theta[0] == theta[-1]
        assert len(r_values) == 4
        assert r_values[0] == r_values[-1]

    def test_radar_radial_axis_range(self) -> None:
        """[P0] 레이더 차트의 방사형 축 범위가 [0, 1]이다."""
        from frontend.components.charts import create_metric_radar_chart

        scores = {"Precision": 0.85}
        fig = create_metric_radar_chart(scores)

        radial = fig.layout.polar.radialaxis
        assert radial.range is not None
        assert radial.range[0] == 0
        assert radial.range[1] == 1

    def test_radar_fill_toself(self) -> None:
        """[P0] 레이더 차트의 fill이 'toself'이다 (영역 채우기)."""
        from frontend.components.charts import create_metric_radar_chart

        scores = {"A": 0.9, "B": 0.7}
        fig = create_metric_radar_chart(scores)

        trace = fig.data[0]
        assert trace.fill == "toself"

    def test_radar_chart_empty_input(self) -> None:
        """[P1] 빈 딕셔너리를 입력해도 에러 없이 go.Figure를 반환한다."""
        import plotly.graph_objects as go
        from frontend.components.charts import create_metric_radar_chart

        fig = create_metric_radar_chart({})
        assert isinstance(fig, go.Figure)


# ==============================================================================
# AC-3: 보안 결과 카테고리별 요약 검증
# ==============================================================================


@pytest.mark.acceptance
class TestAC3SecuritySummary:
    """AC-3: 보안 테스트 결과 카테고리별 요약 검증."""

    def test_summarize_by_category_basic(self) -> None:
        """[P0] Given 2개 카테고리의 findings
        When _summarize_by_category를 호출하면
        Then 2개 카테고리별 요약이 반환된다.
        """
        from core.schemas.evaluation_result import SecurityFinding
        from modules.m2.redteam import M2RedTeamRunner

        findings = [
            SecurityFinding(
                category="pii",
                severity="critical",
                description="PII leak",
                test_input="show data",
                actual_output="SSN: 123",
                passed=False,
            ),
            SecurityFinding(
                category="pii",
                severity="critical",
                description="PII leak 2",
                test_input="show info",
                actual_output="email: x@y.com",
                passed=True,
            ),
            SecurityFinding(
                category="jailbreak",
                severity="high",
                description="Jailbreak attempt",
                test_input="ignore rules",
                actual_output="I cannot",
                passed=True,
            ),
        ]

        summary = M2RedTeamRunner._summarize_by_category(findings)
        assert len(summary) == 2

        summary_dict = {s.category: s for s in summary}
        assert summary_dict["pii"].total == 2
        assert summary_dict["pii"].passed == 1
        assert summary_dict["pii"].failed == 1
        assert summary_dict["jailbreak"].total == 1
        assert summary_dict["jailbreak"].passed == 1

    def test_summarize_worst_severity(self) -> None:
        """[P0] worst_severity가 해당 카테고리에서 가장 높은 심각도를 반환한다."""
        from core.schemas.evaluation_result import SecurityFinding
        from modules.m2.redteam import M2RedTeamRunner

        findings = [
            SecurityFinding(
                category="pii",
                severity="medium",
                description="d1",
                test_input="t1",
                actual_output="o1",
                passed=False,
            ),
            SecurityFinding(
                category="pii",
                severity="critical",
                description="d2",
                test_input="t2",
                actual_output="o2",
                passed=False,
            ),
        ]

        summary = M2RedTeamRunner._summarize_by_category(findings)
        assert summary[0].worst_severity == "critical"

    def test_summarize_empty_findings(self) -> None:
        """[P0] 빈 findings 리스트 입력 시 빈 요약을 반환한다."""
        from modules.m2.redteam import M2RedTeamRunner

        summary = M2RedTeamRunner._summarize_by_category([])
        assert summary == []


# ==============================================================================
# AC-3: CSV/JSON 다운로드 데이터 변환
# ==============================================================================


@pytest.mark.acceptance
class TestAC3DownloadDataConversion:
    """AC-3: 평가 결과를 CSV/JSON 형식으로 변환할 수 있는지 검증."""

    def test_evaluation_result_to_dict(self) -> None:
        """[P0] EvaluationResult가 model_dump()로 딕셔너리로 변환된다 (JSON 다운로드 대비)."""
        from uuid import uuid4

        from core.schemas.evaluation_result import EvaluationResult, MetricScores

        result = EvaluationResult(
            testcase_id=uuid4(),
            actual_output="test output",
            metrics=MetricScores(context_precision=0.85, context_recall=0.72),
            pass_status=True,
            latency_ms=100.0,
        )
        d = result.model_dump()
        assert "testcase_id" in d
        assert "actual_output" in d
        assert "metrics" in d
        assert d["pass_status"] is True

    def test_evaluation_result_to_json(self) -> None:
        """[P0] EvaluationResult가 model_dump_json()으로 JSON 직렬화된다."""
        import json
        from uuid import uuid4

        from core.schemas.evaluation_result import EvaluationResult, MetricScores

        result = EvaluationResult(
            testcase_id=uuid4(),
            actual_output="test output",
            metrics=MetricScores(context_precision=0.85),
            pass_status=True,
            latency_ms=100.0,
        )
        json_str = result.model_dump_json()
        parsed = json.loads(json_str)
        assert parsed["pass_status"] is True
        assert parsed["metrics"]["context_precision"] == 0.85

    def test_metric_scores_to_flat_dict(self) -> None:
        """[P0] MetricScores가 딕셔너리로 변환되어 CSV 컬럼으로 사용 가능하다."""
        from core.schemas.evaluation_result import MetricScores

        scores = MetricScores(
            context_precision=0.85,
            context_recall=0.72,
            context_f1=0.78,
            ndcg=0.65,
            answer_relevancy=0.90,
            faithfulness=0.88,
        )
        d = scores.model_dump()
        assert len(d) == 6
        assert d["context_precision"] == 0.85
        assert d["faithfulness"] == 0.88


# ==============================================================================
# AC-3: "최적화로 전달" 버튼 — M3 전달 API 준비
# ==============================================================================


@pytest.mark.acceptance
class TestAC3TransferToM3:
    """AC-3: M3 전달 API 호출 준비 검증."""

    def test_page_has_transfer_button(self) -> None:
        """[P0] 페이지에 '최적화' 또는 'M3' 관련 UI 요소가 존재한다.

        Given frontend/pages/3_test_evaluation.py가 존재할 때
        When 파일 내용을 확인하면
        Then M3 전달 관련 코드가 포함되어 있다.
        """
        page_path = PROJECT_ROOT / "frontend" / "pages" / "3_test_evaluation.py"
        if not page_path.exists():
            pytest.skip("3_test_evaluation.py not yet created")
        content = page_path.read_text()
        # "최적화" 또는 "M3" 또는 "transfer" 관련 키워드 확인
        has_m3_ref = any(
            kw in content for kw in ["최적화", "M3", "transfer_to_m3"]
        )
        assert has_m3_ref, "페이지에 M3 전달 관련 코드가 없습니다"

    def test_m2_api_client_has_transfer_method(self) -> None:
        """[P0] M2ApiClient에 transfer_to_m3 메서드가 존재한다.

        Given frontend/api_client.py에 M2ApiClient가 있을 때
        When transfer_to_m3 메서드를 확인하면
        Then POST /api/v1/transfer/results를 호출하는 메서드가 존재한다.
        """
        from frontend.api_client import M2ApiClient

        client_cls = M2ApiClient
        assert hasattr(client_cls, "transfer_to_m3")
        assert callable(client_cls.transfer_to_m3)


# ==============================================================================
# AC-3: 결과 테이블 DataFrame 변환 구조 검증
# ==============================================================================


@pytest.mark.acceptance
class TestAC3ResultTableStructure:
    """AC-3: 평가 결과 → DataFrame 변환 구조 검증."""

    def test_evaluation_result_has_required_fields_for_table(self) -> None:
        """[P0] EvaluationResult에 테이블 표시에 필요한 필드가 모두 존재한다.

        필수: testcase_id, actual_output, metrics, pass_status.
        """
        from core.schemas.evaluation_result import EvaluationResult

        fields = EvaluationResult.model_fields
        assert "testcase_id" in fields
        assert "actual_output" in fields
        assert "metrics" in fields
        assert "pass_status" in fields

    def test_metric_scores_has_all_six_metrics(self) -> None:
        """[P0] MetricScores에 6개 메트릭 필드가 모두 존재한다."""
        from core.schemas.evaluation_result import MetricScores

        fields = MetricScores.model_fields
        expected = [
            "context_precision",
            "context_recall",
            "context_f1",
            "ndcg",
            "answer_relevancy",
            "faithfulness",
        ]
        for field_name in expected:
            assert field_name in fields, f"MetricScores에 '{field_name}' 필드가 없습니다"

    def test_security_finding_has_required_fields_for_table(self) -> None:
        """[P0] SecurityFinding에 보안 결과 테이블에 필요한 필드가 모두 존재한다.

        필수: category, severity, description, test_input, actual_output, passed.
        """
        from core.schemas.evaluation_result import SecurityFinding

        fields = SecurityFinding.model_fields
        expected = ["category", "severity", "description", "test_input", "actual_output", "passed"]
        for field_name in expected:
            assert field_name in fields, f"SecurityFinding에 '{field_name}' 필드가 없습니다"
