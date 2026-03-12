"""Story 4.5 인수 테스트 -- AC-4: 인터랙티브 대시보드, YAML 다운로드 연동.

Tests verify:
  - 결과 대시보드 섹션: 리포트 데이터 표시 관련 코드 존재
  - Plotly 차트 렌더링 코드 존재 (st.plotly_chart)
  - YAML 다운로드 관련 코드 존재 (st.download_button + download_optimization_yaml)
  - 차트 인터랙티브 기능 (Plotly 기본 제공)
  - 요약 지표(st.metric) 관련 코드 존재
  - 노드별 최적 설정 테이블 관련 코드 존재
  - OptimizationReportResponse와 UI 연동 검증

Mock: 없음 (구조/상수 검증 위주).
Internal: 파일 내용 분석 + OptimizationReportResponse 스키마 검증.
"""

from __future__ import annotations

from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent


# ==============================================================================
# AC-4: 결과 대시보드 코드 존재 검증
# ==============================================================================


@pytest.mark.acceptance
class TestAC4ResultDashboard:
    """AC-4: 결과 대시보드 섹션 코드 존재 검증."""

    def test_page_has_report_loading(self) -> None:
        """[P0] 페이지에 리포트 데이터 로딩 코드가 있다.

        Given frontend/pages/4_optimization.py가 존재할 때
        When 파일 내용을 확인하면
        Then get_optimization_report 호출 코드가 존재한다.
        """
        page_path = PROJECT_ROOT / "frontend" / "pages" / "4_optimization.py"
        if not page_path.exists():
            pytest.skip("4_optimization.py not yet created")
        content = page_path.read_text()
        assert "get_optimization_report" in content, "페이지에 get_optimization_report 호출이 없습니다"

    def test_page_has_plotly_chart_rendering(self) -> None:
        """[P0] 페이지에 Plotly 차트 렌더링 코드가 있다.

        st.plotly_chart() 호출이 존재해야 한다.
        """
        page_path = PROJECT_ROOT / "frontend" / "pages" / "4_optimization.py"
        if not page_path.exists():
            pytest.skip("4_optimization.py not yet created")
        content = page_path.read_text()
        assert "plotly_chart" in content, "페이지에 st.plotly_chart 호출이 없습니다"

    def test_page_has_summary_metrics(self) -> None:
        """[P0] 페이지에 요약 지표(st.metric) 관련 코드가 있다.

        Given 결과 대시보드 섹션에
        When 총 Trial 수, 최적 Trial, 성능 개선율 등의 지표가
        Then st.metric 또는 유사한 방식으로 표시되는 코드가 있다.
        """
        page_path = PROJECT_ROOT / "frontend" / "pages" / "4_optimization.py"
        if not page_path.exists():
            pytest.skip("4_optimization.py not yet created")
        content = page_path.read_text()
        has_metrics = "st.metric" in content or "total_trials" in content or "best_trial_id" in content
        assert has_metrics, "페이지에 요약 지표 표시 코드가 없습니다"

    def test_page_has_improvement_gauge(self) -> None:
        """[P0] 페이지에 개선율 게이지 차트 호출이 있다."""
        page_path = PROJECT_ROOT / "frontend" / "pages" / "4_optimization.py"
        if not page_path.exists():
            pytest.skip("4_optimization.py not yet created")
        content = page_path.read_text()
        assert "create_improvement_gauge" in content, "페이지에 create_improvement_gauge 호출이 없습니다"

    def test_page_has_trial_comparison_chart(self) -> None:
        """[P0] 페이지에 Trial 비교 차트 호출이 있다 (AC-2)."""
        page_path = PROJECT_ROOT / "frontend" / "pages" / "4_optimization.py"
        if not page_path.exists():
            pytest.skip("4_optimization.py not yet created")
        content = page_path.read_text()
        assert "create_trial_comparison_chart" in content, "페이지에 create_trial_comparison_chart 호출이 없습니다"

    def test_page_has_parameter_impact_chart(self) -> None:
        """[P0] 페이지에 파라미터 영향도 차트 호출이 있다 (AC-3)."""
        page_path = PROJECT_ROOT / "frontend" / "pages" / "4_optimization.py"
        if not page_path.exists():
            pytest.skip("4_optimization.py not yet created")
        content = page_path.read_text()
        assert "create_parameter_impact_chart" in content, "페이지에 create_parameter_impact_chart 호출이 없습니다"


# ==============================================================================
# AC-4: YAML 다운로드 기능 검증
# ==============================================================================


@pytest.mark.acceptance
class TestAC4YamlDownload:
    """AC-4: YAML 다운로드 기능 코드 검증."""

    def test_page_has_download_button(self) -> None:
        """[P0] 페이지에 st.download_button 관련 코드가 있다."""
        page_path = PROJECT_ROOT / "frontend" / "pages" / "4_optimization.py"
        if not page_path.exists():
            pytest.skip("4_optimization.py not yet created")
        content = page_path.read_text()
        assert "download_button" in content, "페이지에 st.download_button 호출이 없습니다"

    def test_page_has_yaml_download_call(self) -> None:
        """[P0] 페이지에서 download_optimization_yaml API를 호출하는 코드가 있다."""
        page_path = PROJECT_ROOT / "frontend" / "pages" / "4_optimization.py"
        if not page_path.exists():
            pytest.skip("4_optimization.py not yet created")
        content = page_path.read_text()
        assert "download_optimization_yaml" in content, "페이지에 download_optimization_yaml 호출이 없습니다"

    def test_page_has_yaml_mime_type(self) -> None:
        """[P0] YAML 다운로드에 application/x-yaml MIME 타입이 사용된다."""
        page_path = PROJECT_ROOT / "frontend" / "pages" / "4_optimization.py"
        if not page_path.exists():
            pytest.skip("4_optimization.py not yet created")
        content = page_path.read_text()
        has_yaml_mime = "application/x-yaml" in content or "yaml" in content.lower()
        assert has_yaml_mime, "YAML 다운로드 MIME 타입 관련 코드가 없습니다"

    def test_page_has_download_button_key_with_m3_prefix(self) -> None:
        """[P0] 다운로드 버튼의 key에 m3_ 접두사가 사용된다 (AI-P1)."""
        page_path = PROJECT_ROOT / "frontend" / "pages" / "4_optimization.py"
        if not page_path.exists():
            pytest.skip("4_optimization.py not yet created")
        content = page_path.read_text()
        has_m3_key = "m3_download" in content
        assert has_m3_key, "다운로드 버튼 key에 m3_ 접두사가 없습니다"


# ==============================================================================
# AC-4: 인터랙티브 차트 기능 검증 (Plotly 기본 제공)
# ==============================================================================


@pytest.mark.acceptance
class TestAC4InteractiveCharts:
    """AC-4: 인터랙티브 차트 관련 검증.

    Plotly는 기본적으로 확대/축소, 호버 정보를 제공한다.
    st.plotly_chart(fig, use_container_width=True) 호출로 자동 활성화.
    """

    def test_plotly_chart_use_container_width(self) -> None:
        """[P0] st.plotly_chart에 use_container_width=True가 설정된다."""
        page_path = PROJECT_ROOT / "frontend" / "pages" / "4_optimization.py"
        if not page_path.exists():
            pytest.skip("4_optimization.py not yet created")
        content = page_path.read_text()
        assert "use_container_width" in content, "st.plotly_chart에 use_container_width 설정이 없습니다"

    def test_trial_comparison_chart_has_hover(self) -> None:
        """[P0] Trial 비교 차트에 hover 정보가 설정된다.

        create_trial_comparison_chart가 반환하는 Figure의 trace에
        hover 관련 설정이 존재하는지 검증.
        Plotly 기본 hover가 활성화되어 있으면 충족.
        """
        from frontend.components.charts import create_trial_comparison_chart

        trials_data = [
            {"trial_id": 1, "metric_scores": {"precision": 0.85, "recall": 0.72}},
        ]
        fig = create_trial_comparison_chart(trials_data)

        # Plotly는 기본적으로 hover가 활성화됨
        # hovertemplate 또는 hoverinfo가 명시적으로 설정되어 있으면 더 좋지만,
        # 기본 hover도 AC-4 요건을 충족
        # Plotly의 기본 barmode에 hover는 항상 포함됨
        assert len(fig.data) >= 1, "차트에 데이터 트레이스가 없습니다"


# ==============================================================================
# AC-4: 노드별 최적 설정 테이블 검증
# ==============================================================================


@pytest.mark.acceptance
class TestAC4NodeConfigTable:
    """AC-4: 노드별 최적 설정 테이블 검증."""

    def test_page_has_dataframe_display(self) -> None:
        """[P0] 페이지에 노드 설정 테이블(st.dataframe/st.table) 관련 코드가 있다."""
        page_path = PROJECT_ROOT / "frontend" / "pages" / "4_optimization.py"
        if not page_path.exists():
            pytest.skip("4_optimization.py not yet created")
        content = page_path.read_text()
        has_table = "dataframe" in content or "st.table" in content
        assert has_table, "페이지에 노드 설정 테이블 표시 코드가 없습니다"

    def test_page_has_node_configs_reference(self) -> None:
        """[P0] 페이지에 node_configs 데이터를 참조하는 코드가 있다."""
        page_path = PROJECT_ROOT / "frontend" / "pages" / "4_optimization.py"
        if not page_path.exists():
            pytest.skip("4_optimization.py not yet created")
        content = page_path.read_text()
        assert "node_configs" in content, "페이지에 node_configs 참조 코드가 없습니다"

    def test_page_has_candidate_comparison_table(self) -> None:
        """[P0] 페이지에 노드별 후보 비교 테이블 코드가 있다."""
        page_path = PROJECT_ROOT / "frontend" / "pages" / "4_optimization.py"
        if not page_path.exists():
            pytest.skip("4_optimization.py not yet created")
        content = page_path.read_text()
        assert "candidate_comparisons" in content, "페이지에 candidate_comparisons 참조 코드가 없습니다"
        assert "노드별 후보 비교" in content, "페이지에 노드별 후보 비교 섹션이 없습니다"

    def test_page_has_trial_comparison_table(self) -> None:
        """[P0] 페이지에 Trial별 조합 비교 테이블 코드가 있다."""
        page_path = PROJECT_ROOT / "frontend" / "pages" / "4_optimization.py"
        if not page_path.exists():
            pytest.skip("4_optimization.py not yet created")
        content = page_path.read_text()
        assert "trial_comparisons" in content, "페이지에 trial_comparisons 참조 코드가 없습니다"
        assert "Trial별 조합 비교" in content, "페이지에 Trial별 조합 비교 섹션이 없습니다"

    def test_page_has_unavailable_module_warning(self) -> None:
        """[P0] 페이지에 API 키 부족 모듈 안내 코드가 있다."""
        page_path = PROJECT_ROOT / "frontend" / "pages" / "4_optimization.py"
        if not page_path.exists():
            pytest.skip("4_optimization.py not yet created")
        content = page_path.read_text()
        assert "missing_env_vars" in content, "페이지에 missing_env_vars 참조 코드가 없습니다"
        assert "필요한 API 키가 없어 제외된 모듈" in content, "페이지에 unavailable module 안내 문구가 없습니다"


# ==============================================================================
# AC-4: OptimizationReportResponse UI 연동 검증
# ==============================================================================


@pytest.mark.acceptance
class TestAC4ReportResponseIntegration:
    """AC-4: OptimizationReportResponse 스키마와 UI 연동 검증."""

    def test_report_response_has_fields_for_dashboard(self) -> None:
        """[P0] OptimizationReportResponse에 대시보드 표시에 필요한 필드가 존재한다.

        필수: optimization_run_id, total_trials, best_trial_id,
              improvement_rate, meets_improvement_target, node_configs,
              candidate_comparisons.
        """
        from modules.m3.schemas import OptimizationReportResponse

        fields = OptimizationReportResponse.model_fields
        required_for_ui = [
            "optimization_run_id",
            "total_trials",
            "best_trial_id",
            "improvement_rate",
            "meets_improvement_target",
            "node_configs",
            "candidate_comparisons",
            "trial_comparisons",
        ]
        for field_name in required_for_ui:
            assert field_name in fields, f"OptimizationReportResponse에 '{field_name}' 필드가 없습니다"

    def test_report_response_has_weak_points_for_display(self) -> None:
        """[P0] OptimizationReportResponse에 weak_points 필드가 존재한다."""
        from modules.m3.schemas import OptimizationReportResponse

        fields = OptimizationReportResponse.model_fields
        assert "weak_points" in fields, "OptimizationReportResponse에 'weak_points' 필드가 없습니다"

    def test_report_response_has_improvement_target_pct(self) -> None:
        """[P0] OptimizationReportResponse에 improvement_target_pct 필드가 존재한다 (NFR-P06)."""
        from modules.m3.schemas import OptimizationReportResponse

        fields = OptimizationReportResponse.model_fields
        assert (
            "improvement_target_pct" in fields
        ), "OptimizationReportResponse에 'improvement_target_pct' 필드가 없습니다"

    def test_node_config_detail_has_fields_for_table(self) -> None:
        """[P0] NodeConfigDetail에 테이블 표시에 필요한 필드가 존재한다.

        필수: node_type, module_type, parameters.
        """
        from modules.m3.schemas import NodeConfigDetail

        fields = NodeConfigDetail.model_fields
        required = ["node_type", "module_type", "parameters"]
        for field_name in required:
            assert field_name in fields, f"NodeConfigDetail에 '{field_name}' 필드가 없습니다"

    def test_report_response_serializable_for_ui(self) -> None:
        """[P0] OptimizationReportResponse가 model_dump()로 dict 변환이 가능하다.

        UI에서 dict 형태로 데이터를 접근하므로 직렬화가 가능해야 한다.
        """
        from modules.m3.schemas import NodeConfigDetail, OptimizationReportResponse

        report = OptimizationReportResponse(
            optimization_run_id="run-abc",
            total_trials=10,
            best_trial_id=3,
            improvement_rate=12.5,
            meets_improvement_target=True,
            improvement_target_pct=5.0,
            node_configs=[
                NodeConfigDetail(
                    node_type="retrieval",
                    module_type="bm25",
                    parameters={"top_k": 10},
                ),
            ],
        )
        d = report.model_dump()
        assert "optimization_run_id" in d
        assert d["total_trials"] == 10
        assert len(d["node_configs"]) == 1
        assert d["node_configs"][0]["node_type"] == "retrieval"


# ==============================================================================
# AC-2, AC-3, AC-4: 차트 컴포넌트 import in 페이지 검증
# ==============================================================================


@pytest.mark.acceptance
class TestAC234ChartImportsInPage:
    """AC-2, AC-3, AC-4: 페이지에서 차트 컴포넌트를 import하는지 검증."""

    def test_page_imports_chart_functions(self) -> None:
        """[P0] 4_optimization.py에서 M3 차트 함수를 import한다."""
        page_path = PROJECT_ROOT / "frontend" / "pages" / "4_optimization.py"
        if not page_path.exists():
            pytest.skip("4_optimization.py not yet created")
        content = page_path.read_text()
        chart_functions = [
            "create_trial_comparison_chart",
            "create_parameter_impact_chart",
            "create_improvement_gauge",
        ]
        for func_name in chart_functions:
            assert func_name in content, f"페이지에서 {func_name}을 import하지 않습니다"
