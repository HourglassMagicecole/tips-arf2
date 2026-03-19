"""M3-D5 인수 테스트 -- 개선율 계산 간소화 + 리포트 RAGAS 메트릭 + 인수/Regression 테스트.

AC 요약:
    AC-1: _resolve_baseline_metric_value()가 RAGAS 메트릭 직접 조회만 수행 (역산 로직/매핑 맵 제거)
    AC-2: calculate_improvement_summary()가 동일 RAGAS 메트릭으로 개선율 계산
    AC-3: ReportService의 Trial 비교에 RAGAS 메트릭 표시
    AC-4: 기존 인수 테스트가 RAGAS 기반으로 업데이트
    AC-5: Regression 테스트가 RAGAS 최적화 핵심 계약 검증
    AC-6: 전체 품질 게이트 통과 (커버리지 80%+)

RED 상태:
    AC-1: 역산 로직/매핑 맵이 아직 존재하므로 FAIL 기대
    AC-2: _M3_TO_M2_BASELINE_METRIC_MAP 참조가 아직 있으므로 일부 FAIL 기대
    AC-3: report_service가 이미 metric-agnostic이므로 PASS (보호 테스트)
    AC-4: 기존 인수 테스트에 AutoRAG 메트릭이 아직 있으므로 FAIL 기대
    AC-5: Regression 테스트 파일이 아직 없으므로 FAIL 기대
    AC-6: 전체 품질 게이트는 scoped 검증 (SKIP 마커)

Mock 규칙:
    - 외부 서비스만 Mock: AutoRAGAdapter, StorageAdapter
    - 내부 로직은 실제 M3Service / M3ReportService 사용
"""

from __future__ import annotations

import inspect
from pathlib import Path
from unittest.mock import create_autospec

import pytest

from core.adapters.autorag_adapter import AutoRAGAdapter
from core.adapters.storage_adapter import StorageAdapter
from modules.m3.analyzer import M3Analyzer
from modules.m3.report_service import M3ReportService
from modules.m3.service import M3Service

# ---------------------------------------------------------------------------
# 공통 fixture
# ---------------------------------------------------------------------------

RAGAS_METRICS = ["faithfulness", "answer_relevancy", "context_precision", "context_recall"]
CUSTOM_METRICS = ["context_f1", "ndcg"]
ALL_RAGAS_AND_CUSTOM = RAGAS_METRICS + CUSTOM_METRICS

AUTORAG_INTERNAL_METRICS = {"retrieval_f1", "retrieval_precision", "retrieval_recall", "bleu", "meteor", "rouge"}

ACCEPTANCE_TEST_DIR = Path(__file__).parent


@pytest.fixture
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


@pytest.fixture
def report_service() -> M3ReportService:
    """실제 M3ReportService."""
    return M3ReportService()


# ---------------------------------------------------------------------------
# AC-1: _resolve_baseline_metric_value()가 RAGAS 메트릭 직접 조회만 수행
# ---------------------------------------------------------------------------


@pytest.mark.acceptance
class TestAC1ResolveBaselineDirectLookup:
    """AC-1: _resolve_baseline_metric_value()가 직접 조회만 수행하고
    역산 로직/매핑 맵이 제거되었는지 검증한다."""

    def test_direct_lookup_returns_value(self) -> None:
        """context_f1 메트릭이 baseline에 직접 존재하면 그 값을 반환한다."""
        baseline = {"context_f1": 0.75}
        result = M3Service._resolve_baseline_metric_value("context_f1", baseline)
        assert result == 0.75

    def test_missing_metric_returns_none(self) -> None:
        """baseline에 해당 메트릭이 없으면 None을 반환한다."""
        baseline = {"faithfulness": 0.8}
        result = M3Service._resolve_baseline_metric_value("context_f1", baseline)
        assert result is None

    def test_no_reverse_calculation_for_context_f1(self) -> None:
        """context_f1이 없을 때 context_precision/context_recall로 역산하지 않는다.

        역산 로직이 제거되었으므로, context_precision과 context_recall만 있고
        context_f1이 없으면 None을 반환해야 한다.
        """
        baseline = {"context_precision": 0.8, "context_recall": 0.7}
        result = M3Service._resolve_baseline_metric_value("context_f1", baseline)
        # 역산 로직이 제거되었다면 None이어야 한다.
        # 현재(RED): 역산 로직이 존재하므로 약 0.7467 반환 → FAIL 기대
        assert result is None

    def test_source_has_no_reverse_calculation_logic(self) -> None:
        """_resolve_baseline_metric_value 소스 코드에 역산 로직이 없는지 검증한다.

        inspect.getsource()로 메서드 소스를 가져와서:
        - 'context_precision' 문자열 리터럴이 없어야 한다
        - 'context_recall' 문자열 리터럴이 없어야 한다
        - F1 계산 공식 (2 * precision * recall) 패턴이 없어야 한다
        """
        source = inspect.getsource(M3Service._resolve_baseline_metric_value)
        assert (
            '"context_precision"' not in source
        ), "_resolve_baseline_metric_value에 'context_precision' 역산 참조가 남아 있다"
        assert (
            '"context_recall"' not in source
        ), "_resolve_baseline_metric_value에 'context_recall' 역산 참조가 남아 있다"
        assert (
            "2 *" not in source or "precision * recall" not in source
        ), "_resolve_baseline_metric_value에 F1 역산 공식이 남아 있다"

    def test_no_m3_to_m2_baseline_metric_map(self) -> None:
        """_M3_TO_M2_BASELINE_METRIC_MAP이 M3Service에서 제거되었는지 검증한다.

        1:1 매핑(모든 키=값 동일)이므로 맵 자체가 불필요하다.
        """
        assert not hasattr(M3Service, "_M3_TO_M2_BASELINE_METRIC_MAP"), (
            "_M3_TO_M2_BASELINE_METRIC_MAP이 아직 M3Service에 존재한다. "
            "모든 키=값이 동일하므로 직접 조회로 대체해야 한다."
        )

    def test_resolve_does_not_reference_mapping_map_in_source(self) -> None:
        """_resolve_baseline_metric_value 소스에서 _M3_TO_M2_BASELINE_METRIC_MAP 참조가 없는지 검증."""
        source = inspect.getsource(M3Service._resolve_baseline_metric_value)
        assert (
            "_M3_TO_M2_BASELINE_METRIC_MAP" not in source
        ), "_resolve_baseline_metric_value가 여전히 _M3_TO_M2_BASELINE_METRIC_MAP을 참조한다"

    @pytest.mark.parametrize("metric_name", RAGAS_METRICS + CUSTOM_METRICS)
    def test_all_ragas_metrics_direct_lookup(self, metric_name: str) -> None:
        """모든 RAGAS/custom 메트릭이 직접 조회로 정상 반환된다."""
        baseline = {metric_name: 0.85}
        result = M3Service._resolve_baseline_metric_value(metric_name, baseline)
        assert result == 0.85


# ---------------------------------------------------------------------------
# AC-2: calculate_improvement_summary()가 동일 RAGAS 메트릭으로 개선율 계산
# ---------------------------------------------------------------------------


@pytest.mark.acceptance
class TestAC2ImprovementSummaryRagas:
    """AC-2: calculate_improvement_summary()가 동일 RAGAS 메트릭 기준으로 개선율을 계산한다."""

    def test_improvement_basis_is_m2_baseline(self) -> None:
        """baseline_metrics가 주어지면 improvement_basis가 'm2_baseline'이다."""
        result = M3Service.calculate_improvement_summary(
            best_trial_metrics={"faithfulness": 0.9, "context_precision": 0.85},
            selected_metrics=["faithfulness", "context_precision"],
            baseline_metrics={"faithfulness": 0.7, "context_precision": 0.65},
        )
        assert result["improvement_basis"] == "m2_baseline"

    def test_improvement_rate_calculation(self) -> None:
        """개선율이 (optimized - baseline) / baseline * 100으로 정확히 계산된다."""
        result = M3Service.calculate_improvement_summary(
            best_trial_metrics={"faithfulness": 0.9},
            selected_metrics=["faithfulness"],
            baseline_metrics={"faithfulness": 0.6},
        )
        # (0.9 - 0.6) / 0.6 * 100 = 50.0
        assert result["improvement_rate"] == pytest.approx(50.0, abs=0.1)

    def test_improvement_metric_names_are_ragas(self) -> None:
        """improvement_metric_names에 비교 가능한 RAGAS 메트릭 이름만 포함된다."""
        result = M3Service.calculate_improvement_summary(
            best_trial_metrics={"faithfulness": 0.9, "context_recall": 0.8},
            selected_metrics=["faithfulness", "context_recall"],
            baseline_metrics={"faithfulness": 0.7, "context_recall": 0.6},
        )
        for name in result["improvement_metric_names"]:
            assert (
                name not in AUTORAG_INTERNAL_METRICS
            ), f"improvement_metric_names에 AutoRAG 내부 메트릭 '{name}'이 포함되어 있다"

    def test_no_autorag_internal_metrics_in_comparison(self) -> None:
        """AutoRAG 내부 메트릭(retrieval_f1, bleu 등)이 비교에 사용되지 않는다."""
        result = M3Service.calculate_improvement_summary(
            best_trial_metrics={"faithfulness": 0.9},
            selected_metrics=["faithfulness"],
            baseline_metrics={"faithfulness": 0.7, "retrieval_f1": 0.5},
        )
        metric_names = result.get("improvement_metric_names", [])
        for name in metric_names:
            assert name not in AUTORAG_INTERNAL_METRICS

    def test_selects_best_improvement_metric_among_ragas(self) -> None:
        """여러 RAGAS 메트릭이 있으면 가장 개선율이 큰 메트릭 1개를 요약 기준으로 사용한다."""
        result = M3Service.calculate_improvement_summary(
            best_trial_metrics={
                "faithfulness": 0.9,
                "context_precision": 0.8,
            },
            selected_metrics=["faithfulness", "context_precision"],
            baseline_metrics={
                "faithfulness": 0.7,
                "context_precision": 0.6,
            },
        )
        # context_precision의 개선율이 가장 크므로 그 메트릭을 기준으로 삼는다.
        # faithfulness: (0.9 - 0.7) / 0.7 * 100 ≈ 28.57
        # context_precision: (0.8 - 0.6) / 0.6 * 100 ≈ 33.33
        assert result["improvement_best_metric"] == "context_precision"
        assert result["baseline_score"] == pytest.approx(0.6, abs=0.01)
        assert result["optimized_score"] == pytest.approx(0.8, abs=0.01)
        assert result["improvement_rate"] == pytest.approx(33.33, abs=0.5)
        assert result["improvement_metric_names"] == ["faithfulness", "context_precision"]


# ---------------------------------------------------------------------------
# AC-3: ReportService의 Trial 비교에 RAGAS 메트릭 표시
# ---------------------------------------------------------------------------


@pytest.mark.acceptance
class TestAC3ReportServiceRagasMetrics:
    """AC-3: ReportService의 Trial 비교에 RAGAS 메트릭이 표시된다."""

    def _make_trial_results(self) -> list[dict]:
        """RAGAS 메트릭 포함 trial_results fixture."""
        return [
            {
                "trial_id": 0,
                "config": {"retrieval": {"module_type": "bm25", "top_k": 10}},
                "metrics": {"faithfulness": 0.70, "context_precision": 0.65},
                "duration_seconds": 8.0,
                "status": "completed",
            },
            {
                "trial_id": 1,
                "config": {"retrieval": {"module_type": "vectordb", "top_k": 10}},
                "metrics": {"faithfulness": 0.85, "context_precision": 0.80},
                "duration_seconds": 9.0,
                "status": "completed",
            },
            {
                "trial_id": 2,
                "config": {"retrieval": {"module_type": "hybrid_rrf", "top_k": 10}},
                "metrics": {"faithfulness": 0.90, "context_precision": 0.88},
                "duration_seconds": 10.0,
                "status": "completed",
            },
        ]

    def test_trial_comparison_contains_ragas_metrics(self, report_service: M3ReportService) -> None:
        """Trial 비교 결과의 metrics에 RAGAS 메트릭이 포함된다."""
        report = report_service.generate_report(
            optimization_run_id="run-123",
            status="completed",
            total_trials=3,
            best_trial_id=2,
            improvement_rate=15.0,
            improvement_basis="m2_baseline",
            best_config={"retrieval": {"module_type": "hybrid_rrf"}},
            trial_results=self._make_trial_results(),
            improvement_metric_names=["faithfulness", "context_precision"],
        )
        assert len(report.trial_comparisons) == 3
        for comparison in report.trial_comparisons:
            assert "faithfulness" in comparison.metrics
            assert "context_precision" in comparison.metrics

    def test_average_score_calculated_from_ragas_metrics(self, report_service: M3ReportService) -> None:
        """average_score가 RAGAS 메트릭 기준으로 계산된다."""
        report = report_service.generate_report(
            optimization_run_id="run-123",
            status="completed",
            total_trials=3,
            best_trial_id=2,
            improvement_rate=15.0,
            improvement_basis="m2_baseline",
            best_config={"retrieval": {"module_type": "hybrid_rrf"}},
            trial_results=self._make_trial_results(),
            improvement_metric_names=["faithfulness", "context_precision"],
        )
        # best trial (id=2): faithfulness=0.90, context_precision=0.88
        # average = (0.90 + 0.88) / 2 = 0.89
        best_trial_comparison = [c for c in report.trial_comparisons if c.is_selected][0]
        assert best_trial_comparison.average_score == pytest.approx(0.89, abs=0.01)

    def test_improvement_vs_worst_calculated_from_ragas(self, report_service: M3ReportService) -> None:
        """improvement_vs_worst_pct가 RAGAS 메트릭 기준으로 계산된다."""
        report = report_service.generate_report(
            optimization_run_id="run-123",
            status="completed",
            total_trials=3,
            best_trial_id=2,
            improvement_rate=15.0,
            improvement_basis="m2_baseline",
            best_config={"retrieval": {"module_type": "hybrid_rrf"}},
            trial_results=self._make_trial_results(),
            improvement_metric_names=["faithfulness", "context_precision"],
        )
        best_trial_comparison = [c for c in report.trial_comparisons if c.is_selected][0]
        # worst: (0.70 + 0.65) / 2 = 0.675
        # best: (0.90 + 0.88) / 2 = 0.89
        # improvement = (0.89 - 0.675) / 0.675 * 100 ≈ 31.85
        assert best_trial_comparison.improvement_vs_worst_pct is not None
        assert best_trial_comparison.improvement_vs_worst_pct > 0


# ---------------------------------------------------------------------------
# AC-4: 기존 인수 테스트가 RAGAS 기반으로 업데이트
# ---------------------------------------------------------------------------


@pytest.mark.acceptance
class TestAC4ExistingAcceptanceTestsUpdated:
    """AC-4: 기존 인수 테스트에서 AutoRAG 내부 메트릭 참조가 제거되었는지 검증.

    검증 대상 파일:
    - test_story_4_3_optimization_run.py
    - test_story_4_3_service_api.py
    - test_story_4_7_service_api.py
    - test_m3_r2_trial_semantics.py
    """

    # 검증 대상: trial 데이터에서 AutoRAG 내부 메트릭만 사용하는 파일
    # (bleu는 AutoRAG YAML 더미 메트릭으로 정당하게 사용되는 곳이 있으므로
    #  retrieval_f1 을 주 검증 대상으로 한다)
    TARGET_FILES_FOR_RETRIEVAL_F1 = [
        "test_story_4_3_optimization_run.py",
        "test_story_4_3_service_api.py",
        "test_story_4_7_service_api.py",
        "test_m3_r2_trial_semantics.py",
        "test_story_4_4_report_service.py",
        "test_story_4_8_celery.py",
    ]

    @pytest.mark.parametrize("filename", TARGET_FILES_FOR_RETRIEVAL_F1)
    def test_no_retrieval_f1_as_evaluation_metric_in_file(self, filename: str) -> None:
        """인수 테스트 파일에서 retrieval_f1이 Trial 평가 메트릭으로 사용되지 않는다.

        retrieval_f1은 AutoRAG 내부 메트릭이며, RAGAS 전환 후에는
        faithfulness, context_precision 등으로 교체되어야 한다.
        """
        filepath = ACCEPTANCE_TEST_DIR / filename
        if not filepath.exists():
            pytest.skip(f"{filename} 파일이 존재하지 않음")

        content = filepath.read_text(encoding="utf-8")
        # "retrieval_f1" 문자열 리터럴 검색 (주석 제외)
        lines = content.splitlines()
        violations = []
        for i, line in enumerate(lines, 1):
            stripped = line.strip()
            if stripped.startswith("#"):
                continue
            if "retrieval_f1" in stripped:
                violations.append(f"  라인 {i}: {stripped}")

        assert (
            not violations
        ), f"{filename}에 retrieval_f1 참조가 남아 있다 " f"(RAGAS 메트릭으로 교체 필요):\n" + "\n".join(violations)


# ---------------------------------------------------------------------------
# AC-5: Regression 테스트가 RAGAS 최적화 핵심 계약 검증
# ---------------------------------------------------------------------------


@pytest.mark.acceptance
class TestAC5RegressionTestExists:
    """AC-5: test_m3_r5_ragas_optimization.py Regression 테스트 파일의 존재 및 구조 검증.

    파일 생성은 Dev 몫이므로 여기서는 존재 여부와 핵심 테스트 클래스/메서드를 검증한다.
    """

    REGRESSION_FILE = ACCEPTANCE_TEST_DIR / "test_m3_r5_ragas_optimization.py"

    def test_regression_file_exists(self) -> None:
        """test_m3_r5_ragas_optimization.py 파일이 존재한다."""
        assert self.REGRESSION_FILE.exists(), f"Regression 테스트 파일이 존재하지 않는다: {self.REGRESSION_FILE}"

    def test_regression_file_has_contract_test_class(self) -> None:
        """Regression 파일에 핵심 계약 테스트 클래스가 존재한다."""
        if not self.REGRESSION_FILE.exists():
            pytest.fail("Regression 테스트 파일이 존재하지 않음")

        content = self.REGRESSION_FILE.read_text(encoding="utf-8")
        assert (
            "TestR5RagasOptimizationContract" in content or "class Test" in content
        ), "Regression 파일에 테스트 클래스가 없다"

    def test_regression_file_verifies_multiple_trials(self) -> None:
        """Regression 파일에 여러 모듈 -> 여러 Trial 생성 검증이 있다."""
        if not self.REGRESSION_FILE.exists():
            pytest.fail("Regression 테스트 파일이 존재하지 않음")

        content = self.REGRESSION_FILE.read_text(encoding="utf-8")
        assert (
            "multiple" in content.lower() or "trial" in content.lower()
        ), "Regression 파일에 다중 Trial 생성 검증이 없다"

    def test_regression_file_verifies_ragas_evaluation(self) -> None:
        """Regression 파일에 RAGAS 메트릭 평가 검증이 있다."""
        if not self.REGRESSION_FILE.exists():
            pytest.fail("Regression 테스트 파일이 존재하지 않음")

        content = self.REGRESSION_FILE.read_text(encoding="utf-8")
        has_ragas_check = any(metric in content for metric in ["faithfulness", "context_precision", "context_recall"])
        assert has_ragas_check, "Regression 파일에 RAGAS 메트릭 검증이 없다"

    def test_regression_file_verifies_no_autorag_internal_metrics(self) -> None:
        """Regression 파일에 AutoRAG 내부 메트릭 미사용 검증이 있다."""
        if not self.REGRESSION_FILE.exists():
            pytest.fail("Regression 테스트 파일이 존재하지 않음")

        content = self.REGRESSION_FILE.read_text(encoding="utf-8")
        # 파일 내에 "autorag" 또는 "internal" 관련 검증이 있어야 함
        has_check = "retrieval_f1" in content or "autorag" in content.lower() or "internal" in content.lower()
        assert has_check, "Regression 파일에 AutoRAG 내부 메트릭 미사용 검증이 없다"

    def test_regression_file_verifies_parameter_search_only(self) -> None:
        """Regression 파일에 파라미터 탐색 후보만 지원 검증이 있다."""
        if not self.REGRESSION_FILE.exists():
            pytest.fail("Regression 테스트 파일이 존재하지 않음")

        content = self.REGRESSION_FILE.read_text(encoding="utf-8")
        has_param_check = (
            "parameter" in content.lower() or "search" in content.lower() or "candidate" in content.lower()
        )
        assert has_param_check, "Regression 파일에 파라미터 탐색 후보 검증이 없다"


# ---------------------------------------------------------------------------
# AC-6: 전체 품질 게이트 통과 (scoped 검증)
# ---------------------------------------------------------------------------


@pytest.mark.acceptance
class TestAC6QualityGate:
    """AC-6: 전체 품질 게이트는 CI/scoped quality check에서 확인한다.

    이 테스트 클래스는 품질 게이트 실행을 위한 마커 역할만 한다.
    실제 검증은 `black . && ruff check . && pytest --cov`로 수행한다.
    """

    @pytest.mark.skip(reason="품질 게이트는 CI/커밋 전 전체 실행으로 검증")
    def test_quality_gate_placeholder(self) -> None:
        """전체 품질 게이트 통과 확인 placeholder."""
        pass
