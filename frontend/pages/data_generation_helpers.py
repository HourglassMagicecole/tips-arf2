"""2_data_generation.py 페이지의 헬퍼 함수 모듈.

Streamlit 페이지 코드의 순수 로직을 분리하여 단위 테스트를 가능하게 한다.
"""

from __future__ import annotations


def _sync_validation_status(
    test_cases: list[dict],
    predicted_labels: list[str],
) -> None:
    """벤치마크 결과의 predicted_labels로 test_cases의 validation_status를 동기화한다.

    Args:
        test_cases: benchmark_test_cases 리스트 (dict 참조, in-place 수정)
        predicted_labels: 벤치마크 API 응답의 predicted_labels (PASSED/FAILED 문자열)

    Note:
        - predicted_labels가 비어있거나 길이가 test_cases와 불일치하면 업데이트를 건너뛴다.
        - test_cases는 dict 참조이므로, in-place 수정이 session_state에 자동 반영된다.
    """
    if not predicted_labels:
        return
    if len(predicted_labels) != len(test_cases):
        return
    for i, tc in enumerate(test_cases):
        tc["validation_status"] = predicted_labels[i]
