"""M3-R5 인수 테스트 -- UI 범위 탐색/설명성 개선.

현재 M3 화면은 내부 의미는 많이 정리됐지만,
실행 전 비교 대상 요약, 범위 입력 UX, baseline unavailable 설명,
feedback 설명성이 아직 부족하다.

이번 RED 테스트는 사용자가 화면에서 직접 읽을 수 있어야 하는 계약을 고정한다.
"""

from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from streamlit.testing.v1 import AppTest

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
OPTIMIZATION_PAGE_PATH = PROJECT_ROOT / "frontend" / "pages" / "4_optimization.py"


def _make_mock_m3_client() -> MagicMock:
    """M3ApiClient mock을 생성한다."""
    mock = MagicMock()
    mock.list_experiments.return_value = {
        "status": "success",
        "data": [{"id": "exp-1", "name": "Experiment 1"}],
    }
    mock.list_experiment_suites.return_value = {
        "status": "success",
        "data": [
            {
                "id": "suite-1",
                "name": "Suite 1",
                "total_cases": 2,
                "artifact_path": "s3://bucket/qa.parquet",
                "source_document_path": "s3://bucket/corpus.parquet",
            }
        ],
    }
    mock.get_data_hints.return_value = {"status": "success", "data": {}}
    mock.get_pipeline_registry.return_value = {
        "status": "success",
        "data": {
            "nodes": {
                "retrieval": [
                    {
                        "module_type": "bm25",
                        "default_parameters": {"top_k": 10},
                        "required_env_vars": [],
                        "missing_env_vars": [],
                        "is_available": True,
                    }
                ],
                "prompt_maker": [
                    {
                        "module_type": "fstring",
                        "default_parameters": {"prompt": "Answer: {query}"},
                        "required_env_vars": [],
                        "missing_env_vars": [],
                        "is_available": True,
                    }
                ],
                "generator": [
                    {
                        "module_type": "openai_llm",
                        "default_parameters": {"top_k": 10},
                        "required_env_vars": [],
                        "missing_env_vars": [],
                        "is_available": True,
                    }
                ],
            },
            "metrics": {
                "retrieval": ["retrieval_f1"],
                "generation": ["bleu"],
            },
            "baseline_metrics": [
                "context_precision",
                "context_recall",
                "context_f1",
                "ndcg",
                "answer_relevancy",
                "faithfulness",
            ],
        },
    }
    mock.list_configs.return_value = {"status": "success", "data": []}
    mock.download_optimization_yaml.return_value = b"nodes: []\n"
    return mock


def _make_mock_m2_client(evaluation_runs: list[dict] | None = None) -> MagicMock:
    """M2ApiClient mock을 생성한다."""
    mock = MagicMock()
    mock.get_available_metrics.return_value = {
        "status": "success",
        "data": [
            {"name": "context_precision", "category": "retrieval"},
            {"name": "answer_relevancy", "category": "generation"},
        ],
    }
    mock.list_evaluation_runs.return_value = {
        "status": "success",
        "data": evaluation_runs
        or [
            {
                "id": "eval-1",
                "suite_id": "suite-1",
                "status": "completed",
                "completed_at": "2026-03-12T13:00:00Z",
                "aggregate_metrics": {"context_precision": 0.8},
            }
        ],
    }
    return mock


def _run_app(
    session_overrides: dict | None = None,
    *,
    evaluation_runs: list[dict] | None = None,
) -> AppTest:
    """M3 최적화 페이지를 AppTest로 실행한다."""
    mock_m3_client = _make_mock_m3_client()
    mock_m2_client = _make_mock_m2_client(evaluation_runs=evaluation_runs)

    with (
        patch("frontend.api_client.M3ApiClient", return_value=mock_m3_client),
        patch("frontend.api_client.M2ApiClient", return_value=mock_m2_client),
    ):
        at = AppTest.from_file(str(OPTIMIZATION_PAGE_PATH))
        for key, value in (session_overrides or {}).items():
            at.session_state[key] = value
        at.run(timeout=10)
    return at


@pytest.mark.acceptance
class TestM3R5UiExplainability:
    """M3-R5 UI 설명성 acceptance RED."""

    def test_page_shows_execution_plan_summary_before_start(self) -> None:
        """Given 노드/메트릭/baseline 선택이 있을 때 실행 전 비교 대상 요약이 보여야 한다."""
        at = _run_app(
            {
                "m3_experiment_selectbox": 1,
                "m3_suite_selectbox": 1,
                "m3_selected_experiment_id": "exp-1",
                "m3_selected_suite_id": "suite-1",
                "m3_selected_evaluation_run_id": "eval-1",
                "m3_node_selections": {
                    "retrieval": {
                        "modules": [
                            {
                                "module_type": "bm25",
                                "parameters": {"top_k": 10},
                            }
                        ]
                    }
                },
            }
        )

        visible_texts = [subheader.value for subheader in at.subheader]
        visible_texts.extend(caption.value for caption in at.caption)
        visible_texts.extend(markdown.value for markdown in at.markdown)

        assert any("비교 대상 요약" in text for text in visible_texts)

    def test_page_distinguishes_fixed_value_and_search_candidates(self) -> None:
        """Given 파라미터 입력이 있을 때 화면이 고정값과 탐색 후보를 구분해야 한다."""
        at = _run_app({"m3_experiment_selectbox": 1, "m3_suite_selectbox": 1})

        visible_texts = [caption.value for caption in at.caption]
        visible_texts.extend(markdown.value for markdown in at.markdown)

        assert any("고정값" in text for text in visible_texts)
        assert any("탐색 후보" in text for text in visible_texts)

    def test_page_distinguishes_auto_recommendation_from_manual_selection(self) -> None:
        """Given 약점이 있는 M2 평가가 있으면 자동 추천과 수동 선택이 구분되어 보여야 한다."""
        at = _run_app(
            {
                "m3_experiment_selectbox": 1,
                "m3_suite_selectbox": 1,
                "m3_selected_experiment_id": "exp-1",
                "m3_selected_suite_id": "suite-1",
                "m3_selected_evaluation_run_id": "eval-1",
                "m3_node_selections": {
                    "retrieval": {
                        "modules": [
                            {
                                "module_type": "bm25",
                                "parameters": {"top_k": 10},
                            }
                        ]
                    }
                },
            },
            evaluation_runs=[
                {
                    "id": "eval-1",
                    "suite_id": "suite-1",
                    "status": "completed",
                    "completed_at": "2026-03-12T13:00:00Z",
                    "aggregate_metrics": {
                        "context_precision": 0.45,
                        "answer_relevancy": 0.52,
                    },
                }
            ],
        )

        visible_texts = [subheader.value for subheader in at.subheader]
        visible_texts.extend(caption.value for caption in at.caption)
        visible_texts.extend(markdown.value for markdown in at.markdown)
        visible_texts.extend(info.value for info in at.info)

        assert any("자동 추천된 최적화 대상" in text for text in visible_texts)
        assert any("사용자 직접 선택한 비교 대상" in text for text in visible_texts)
        assert any("추천 유지됨" in text or "수정됨" in text for text in visible_texts)

    def test_result_page_marks_baseline_unavailable_explicitly(self) -> None:
        """Given baseline 비교가 불가한 결과면 화면이 명시적으로 '비교 불가'를 보여야 한다."""
        at = _run_app(
            {
                "m3_optimization_run_id": "run-1",
                "m3_report_data": {
                    "optimization_run_id": "run-1",
                    "total_trials": 1,
                    "best_trial_id": 0,
                    "improvement_rate": None,
                    "meets_improvement_target": False,
                    "improvement_reference": None,
                    "node_configs": [],
                    "trial_comparisons": [],
                    "candidate_comparisons": [],
                    "weak_points": [],
                    "suggested_testcases": [],
                },
            }
        )

        visible_texts = [warning.value for warning in at.warning]
        visible_texts.extend(info.value for info in at.info)
        visible_texts.extend(caption.value for caption in at.caption)
        visible_texts.extend(markdown.value for markdown in at.markdown)

        assert any("비교 불가" in text for text in visible_texts)

    def test_result_page_shows_suggested_testcases_with_final_trial_explanation(self) -> None:
        """Given feedback 결과가 있으면 화면이 suggested_testcases와 최종 Trial 기준 설명을 보여야 한다."""
        at = _run_app(
            {
                "m3_optimization_run_id": "run-2",
                "m3_report_data": {
                    "optimization_run_id": "run-2",
                    "total_trials": 2,
                    "best_trial_id": 1,
                    "improvement_rate": 8.4,
                    "meets_improvement_target": True,
                    "improvement_reference": "기준: M2 baseline 평균점수 0.70 -> 최적 Trial 평균점수 0.76",
                    "node_configs": [],
                    "trial_comparisons": [],
                    "candidate_comparisons": [],
                    "weak_points": [
                        {
                            "area": "generation",
                            "metric_name": "answer_relevancy",
                            "current_score": 0.52,
                            "target_score": 0.7,
                            "description": "generation 약점",
                        }
                    ],
                    "suggested_testcases": [
                        {
                            "test_type": "generation_optimization",
                            "focus_area": "generation",
                            "description": "generation 개선용 테스트",
                            "priority": "medium",
                        }
                    ],
                },
            }
        )

        visible_texts = [subheader.value for subheader in at.subheader]
        visible_texts.extend(caption.value for caption in at.caption)
        visible_texts.extend(markdown.value for markdown in at.markdown)

        assert any("제안 테스트케이스" in text for text in visible_texts)
        assert any("최종 Trial 기준" in text for text in visible_texts)

    def test_result_page_separates_objective_and_reference_metrics_in_trial_table(self) -> None:
        """Given trial 비교가 있으면 화면이 최종 평가용/참고용 메트릭을 구분해 설명해야 한다."""
        at = _run_app(
            {
                "m3_optimization_run_id": "run-3",
                "m3_report_data": {
                    "optimization_run_id": "run-3",
                    "total_trials": 2,
                    "best_trial_id": 1,
                    "improvement_rate": 8.4,
                    "improvement_basis": "m2_baseline",
                    "improvement_metric_names": ["context_precision"],
                    "meets_improvement_target": True,
                    "improvement_reference": "기준: M2 baseline 평균점수 0.70 -> 최적 Trial 평균점수 0.76 (사용 메트릭: context_precision)",
                    "node_configs": [],
                    "candidate_comparisons": [],
                    "trial_comparisons": [
                        {
                            "trial_id": 0,
                            "node_configs": [],
                            "metrics": {"context_precision": 0.70, "bleu": 0.25},
                            "average_score": 0.70,
                            "improvement_vs_worst_pct": 0.0,
                            "duration_seconds": 1.2,
                            "status": "completed",
                            "is_selected": False,
                        },
                        {
                            "trial_id": 1,
                            "node_configs": [],
                            "metrics": {"context_precision": 0.76, "bleu": 0.22},
                            "average_score": 0.76,
                            "improvement_vs_worst_pct": 8.4,
                            "duration_seconds": 1.0,
                            "status": "completed",
                            "is_selected": True,
                        },
                    ],
                    "weak_points": [],
                    "suggested_testcases": [],
                },
            }
        )

        visible_texts = [caption.value for caption in at.caption]
        visible_texts.extend(markdown.value for markdown in at.markdown)
        visible_texts.extend(subheader.value for subheader in at.subheader)

        assert any("최종 평가용 메트릭" in text for text in visible_texts)
        assert any("참고용 메트릭" in text for text in visible_texts)
        assert any("선택 기준 평균" in text for text in visible_texts)
