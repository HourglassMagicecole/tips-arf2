"""M2 Test Evaluation 페이지 헬퍼 함수.

Streamlit 페이지(3_test_evaluation.py)에서 사용하는 유틸리티 함수를 분리한다.
Streamlit import 없이 순수 Python으로 작성하여 단위 테스트가 용이하도록 한다.
"""

from __future__ import annotations


def _build_transfer_results(ui_results: list[dict]) -> list[dict]:
    """UI 테이블용 result dict 리스트를 EvaluationResult 호환 형식으로 변환.

    evaluator._build_results()가 생성하는 dict에는 query, expected_output 등
    EvaluationResult 스키마에 없는 필드가 포함되어 있고, latency_ms 같은 필수 필드가
    누락되어 있어 TransferResultsRequest 파싱 시 422 에러가 발생한다.

    이 함수는:
    - EvaluationResult에 없는 필드(query, expected_output)를 제거
    - 누락된 필수 필드(latency_ms)에 기본값(0.0)을 채움

    Args:
        ui_results: evaluator._build_results()가 생성한 UI용 dict 리스트.

    Returns:
        EvaluationResult 스키마로 파싱 가능한 dict 리스트.
    """
    converted: list[dict] = []
    for r in ui_results:
        item = {
            "testcase_id": r.get("testcase_id"),
            "actual_output": r.get("actual_output", ""),
            "metrics": r.get("metrics", {}),
            "pass_status": r.get("pass_status", False),
            "latency_ms": r.get("latency_ms", 0.0),
        }
        converted.append(item)
    return converted
