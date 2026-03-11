"""Hotfix: M2→M3 transfer_request 변환 로직 테스트.

프론트엔드에서 eval_data["results"] (UI 테이블용 dict 리스트)를
TransferResultsRequest 호환 형식으로 변환하는 _build_transfer_results() 함수를 검증한다.

AC-1: 변환 후 결과가 EvaluationResult 스키마로 파싱 가능해야 한다 (422 방지).
AC-2: 기존 테스트 회귀 없음.
"""

from uuid import uuid4

from core.schemas.evaluation_result import EvaluationResult, MetricScores


def _sample_ui_result(*, testcase_id: str | None = None) -> dict:
    """evaluator._build_results()가 생성하는 UI용 dict를 재현."""
    return {
        "testcase_id": testcase_id or str(uuid4()),
        "query": "RAG 시스템이란 무엇인가?",
        "actual_output": "RAG는 검색 증강 생성입니다.",
        "expected_output": "RAG는 Retrieval-Augmented Generation입니다.",
        "metrics": {"context_precision": 0.85, "context_recall": 0.78},
        "pass_status": True,
    }


def _sample_ui_result_none_metrics() -> dict:
    """metrics에 None 값이 포함된 UI 결과."""
    return {
        "testcase_id": str(uuid4()),
        "query": "테스트 질문",
        "actual_output": "테스트 응답",
        "expected_output": "기대 응답",
        "metrics": {"context_precision": 0.85, "faithfulness": None},
        "pass_status": False,
    }


def _sample_ui_result_empty_metrics() -> dict:
    """metrics가 빈 dict인 UI 결과 (exclude_none 이후)."""
    return {
        "testcase_id": str(uuid4()),
        "query": "질문",
        "actual_output": "응답",
        "expected_output": "-",
        "metrics": {},
        "pass_status": True,
    }


class TestBuildTransferResults:
    """_build_transfer_results() 변환 로직 테스트."""

    def test_import_succeeds(self):
        """_build_transfer_results 함수가 import 가능하다."""
        from frontend.pages.three_test_evaluation_helpers import _build_transfer_results

        assert callable(_build_transfer_results)

    def test_converts_single_result_to_evaluation_result_compatible(self):
        """단일 UI result dict가 EvaluationResult로 파싱 가능한 dict로 변환된다."""
        from frontend.pages.three_test_evaluation_helpers import _build_transfer_results

        ui_results = [_sample_ui_result()]
        converted = _build_transfer_results(ui_results)

        assert len(converted) == 1
        # EvaluationResult로 파싱 가능해야 함 (이것이 핵심 — 422 방지)
        er = EvaluationResult(**converted[0])
        assert er.pass_status is True
        assert er.latency_ms == 0.0
        assert er.actual_output == "RAG는 검색 증강 생성입니다."

    def test_removes_query_and_expected_output(self):
        """EvaluationResult에 없는 필드(query, expected_output)가 제거된다."""
        from frontend.pages.three_test_evaluation_helpers import _build_transfer_results

        ui_results = [_sample_ui_result()]
        converted = _build_transfer_results(ui_results)

        assert "query" not in converted[0]
        assert "expected_output" not in converted[0]

    def test_adds_latency_ms_default(self):
        """누락된 latency_ms에 0.0 기본값이 채워진다."""
        from frontend.pages.three_test_evaluation_helpers import _build_transfer_results

        ui_results = [_sample_ui_result()]
        converted = _build_transfer_results(ui_results)

        assert converted[0]["latency_ms"] == 0.0

    def test_metrics_dict_compatible_with_metric_scores(self):
        """metrics dict가 MetricScores 스키마로 파싱 가능하다."""
        from frontend.pages.three_test_evaluation_helpers import _build_transfer_results

        ui_results = [_sample_ui_result()]
        converted = _build_transfer_results(ui_results)

        ms = MetricScores(**converted[0]["metrics"])
        assert ms.context_precision == 0.85
        assert ms.context_recall == 0.78

    def test_handles_none_metric_values(self):
        """metrics에 None 값이 있어도 변환 성공한다."""
        from frontend.pages.three_test_evaluation_helpers import _build_transfer_results

        ui_results = [_sample_ui_result_none_metrics()]
        converted = _build_transfer_results(ui_results)

        er = EvaluationResult(**converted[0])
        assert er.metrics.context_precision == 0.85
        assert er.metrics.faithfulness is None

    def test_handles_empty_metrics(self):
        """빈 metrics dict도 변환 성공한다."""
        from frontend.pages.three_test_evaluation_helpers import _build_transfer_results

        ui_results = [_sample_ui_result_empty_metrics()]
        converted = _build_transfer_results(ui_results)

        er = EvaluationResult(**converted[0])
        assert er.metrics.context_precision is None

    def test_multiple_results_all_converted(self):
        """여러 건의 UI result가 모두 변환된다."""
        from frontend.pages.three_test_evaluation_helpers import _build_transfer_results

        ui_results = [_sample_ui_result() for _ in range(5)]
        converted = _build_transfer_results(ui_results)

        assert len(converted) == 5
        for item in converted:
            er = EvaluationResult(**item)
            assert er.latency_ms == 0.0

    def test_preserves_testcase_id(self):
        """testcase_id가 보존된다."""
        from frontend.pages.three_test_evaluation_helpers import _build_transfer_results

        tc_id = str(uuid4())
        ui_results = [_sample_ui_result(testcase_id=tc_id)]
        converted = _build_transfer_results(ui_results)

        assert converted[0]["testcase_id"] == tc_id

    def test_preserves_pass_status(self):
        """pass_status가 보존된다."""
        from frontend.pages.three_test_evaluation_helpers import _build_transfer_results

        ui_results = [_sample_ui_result()]
        ui_results[0]["pass_status"] = False
        converted = _build_transfer_results(ui_results)

        assert converted[0]["pass_status"] is False

    def test_empty_results_returns_empty_list(self):
        """빈 리스트 입력 시 빈 리스트 반환."""
        from frontend.pages.three_test_evaluation_helpers import _build_transfer_results

        converted = _build_transfer_results([])
        assert converted == []
