"""M3ReportService 단위 테스트.

Story 4.4 Task 1: generate_report(), _parse_node_configs(), generate_yaml_bytes() 검증.

Mock: 없음 (M3ReportService는 순수 로직, DB 접근 없음)
Internal: M3ReportService, 스키마 -- 실제 객체 사용
"""

from __future__ import annotations

import pytest
import yaml

from core.exceptions import OptimizationError
from modules.m3.report_service import NFR_P06_IMPROVEMENT_TARGET, M3ReportService
from modules.m3.schemas import NodeConfigDetail, OptimizationReportResponse


@pytest.fixture
def service() -> M3ReportService:
    """M3ReportService 인스턴스."""
    return M3ReportService()


@pytest.fixture
def sample_best_config_node_lines() -> dict:
    """node_lines 구조의 best_config."""
    return {
        "node_lines": [
            {
                "node_line_name": "retrieve_node_line",
                "nodes": [
                    {
                        "node_type": "query_expansion",
                        "strategy": {"metrics": ["faithfulness"]},
                        "modules": [
                            {
                                "module_type": "query_decompose",
                                "llm": "openai",
                                "temperature": 0.2,
                            }
                        ],
                    },
                    {
                        "node_type": "retrieval",
                        "strategy": {"metrics": ["faithfulness"]},
                        "modules": [
                            {
                                "module_type": "bm25",
                                "top_k": 10,
                            }
                        ],
                    },
                ],
            },
        ]
    }


@pytest.fixture
def sample_best_config_flat() -> dict:
    """flat dict 구조의 best_config (_parse_single_trial 기반)."""
    return {
        "query_expansion": {
            "module_type": "query_decompose",
            "llm": "openai",
            "temperature": 0.2,
        },
        "retrieval": {
            "module_type": "bm25",
            "top_k": 10,
        },
    }


@pytest.fixture
def sample_best_config_composite_retrieval() -> dict:
    """retrieval에 여러 모듈이 함께 선택된 best_config."""
    return {
        "node_lines": [
            {
                "node_line_name": "retrieve_node_line",
                "nodes": [
                    {
                        "node_type": "retrieval",
                        "modules": [
                            {"module_type": "bm25", "top_k": 10},
                            {"module_type": "vectordb", "top_k": 10, "embedding_model": "openai"},
                            {"module_type": "hybrid_rrf", "top_k": 10, "rrf_k": 60, "weight": 4.0},
                        ],
                    }
                ],
            }
        ]
    }


@pytest.fixture
def completed_kwargs(sample_best_config_node_lines: dict) -> dict:
    """generate_report()에 전달할 완료 상태 kwargs."""
    return {
        "optimization_run_id": "run-abc-123",
        "status": "completed",
        "total_trials": 10,
        "best_trial_id": 3,
        "improvement_rate": 12.5,
        "best_config": sample_best_config_node_lines,
        "candidate_comparisons": [
            {
                "node_type": "retrieval",
                "module_type": "bm25",
                "parameters": {"top_k": 10},
                "metric_scores": {"faithfulness": 0.82},
                "primary_metric_name": "faithfulness",
                "improvement_vs_worst_pct": 11.1,
                "is_selected": True,
            }
        ],
        "trial_results": [
            {
                "trial_id": 2,
                "config": {
                    "node_lines": [
                        {
                            "node_line_name": "retrieve_node_line",
                            "nodes": [{"node_type": "retrieval", "modules": [{"module_type": "bm25", "top_k": 10}]}],
                        }
                    ]
                },
                "metrics": {"faithfulness": 0.72, "context_precision": 0.31},
                "duration_seconds": 11.0,
                "status": "completed",
            },
            {
                "trial_id": 3,
                "config": {
                    "node_lines": [
                        {
                            "node_line_name": "retrieve_node_line",
                            "nodes": [
                                {
                                    "node_type": "retrieval",
                                    "modules": [
                                        {"module_type": "bm25", "top_k": 10},
                                        {"module_type": "vectordb", "top_k": 10, "embedding_model": "openai"},
                                        {"module_type": "hybrid_rrf", "top_k": 10, "rrf_k": 60, "weight": 4.0},
                                    ],
                                }
                            ],
                        }
                    ]
                },
                "metrics": {"faithfulness": 0.82, "context_precision": 0.36},
                "duration_seconds": 14.0,
                "status": "completed",
            },
        ],
        "weak_points": [{"area": "retrieval", "metric_name": "recall"}],
        "suggested_testcases": [{"test_type": "retrieval_optimization", "focus_area": "retrieval"}],
        "artifact_path": "s3://results/opt.json",
        "started_at": "2026-03-01T10:00:00",
        "completed_at": "2026-03-01T11:00:00",
    }


class TestNFRP06Constant:
    """NFR_P06_IMPROVEMENT_TARGET 상수 검증."""

    def test_value_is_5(self) -> None:
        assert NFR_P06_IMPROVEMENT_TARGET == 5.0


class TestGenerateReportNormalFlow:
    """generate_report() 정상 플로우 검증."""

    def test_returns_optimization_report_response(self, service: M3ReportService, completed_kwargs: dict) -> None:
        result = service.generate_report(**completed_kwargs)
        assert isinstance(result, OptimizationReportResponse)

    def test_fields_match_input(self, service: M3ReportService, completed_kwargs: dict) -> None:
        result = service.generate_report(**completed_kwargs)
        assert result.optimization_run_id == "run-abc-123"
        assert result.status == "completed"
        assert result.total_trials == 10
        assert result.best_trial_id == 3
        assert result.improvement_rate == 12.5
        assert result.artifact_path == "s3://results/opt.json"
        assert result.started_at == "2026-03-01T10:00:00"
        assert result.completed_at == "2026-03-01T11:00:00"

    def test_weak_points_included(self, service: M3ReportService, completed_kwargs: dict) -> None:
        result = service.generate_report(**completed_kwargs)
        assert result.weak_points is not None
        assert len(result.weak_points) == 1
        assert result.weak_points[0]["area"] == "retrieval"

    def test_suggested_testcases_included(self, service: M3ReportService, completed_kwargs: dict) -> None:
        result = service.generate_report(**completed_kwargs)
        assert result.suggested_testcases is not None
        assert len(result.suggested_testcases) == 1
        assert result.suggested_testcases[0]["focus_area"] == "retrieval"

    def test_candidate_comparisons_included(self, service: M3ReportService, completed_kwargs: dict) -> None:
        result = service.generate_report(**completed_kwargs)
        assert len(result.candidate_comparisons) == 1
        assert result.candidate_comparisons[0].module_type == "bm25"
        assert result.candidate_comparisons[0].improvement_vs_worst_pct == 11.1

    def test_trial_comparisons_included(self, service: M3ReportService, completed_kwargs: dict) -> None:
        result = service.generate_report(**completed_kwargs)
        assert len(result.trial_comparisons) == 2
        assert result.trial_comparisons[1].trial_id == 3
        assert result.trial_comparisons[1].is_selected is True
        assert result.trial_comparisons[1].improvement_vs_worst_pct is not None
        assert result.trial_comparisons[1].node_configs[0].module_type == "bm25 + vectordb + hybrid_rrf"

    def test_trial_average_score_uses_improvement_metric_names_only(
        self,
        service: M3ReportService,
        completed_kwargs: dict,
    ) -> None:
        result = service.generate_report(
            **completed_kwargs,
            improvement_metric_names=["faithfulness"],
        )

        assert result.trial_comparisons[0].average_score == pytest.approx(0.72)
        assert result.trial_comparisons[1].average_score == pytest.approx(0.82)

    def test_trial_average_score_is_empty_when_improvement_metrics_are_unavailable(
        self,
        service: M3ReportService,
        completed_kwargs: dict,
    ) -> None:
        result = service.generate_report(
            **completed_kwargs,
            improvement_basis="unavailable",
            improvement_metric_names=[],
        )

        assert result.trial_comparisons[0].average_score is None
        assert result.trial_comparisons[1].average_score is None

    def test_improvement_target_pct(self, service: M3ReportService, completed_kwargs: dict) -> None:
        result = service.generate_report(**completed_kwargs)
        assert result.improvement_target_pct == 5.0


class TestMeetsImprovementTarget:
    """meets_improvement_target 필드 검증."""

    def test_true_when_above_5(self, service: M3ReportService) -> None:
        result = service.generate_report(
            optimization_run_id="r1",
            status="completed",
            total_trials=10,
            best_trial_id=1,
            improvement_rate=12.5,
            best_config=None,
            weak_points=None,
            artifact_path=None,
            started_at=None,
            completed_at=None,
        )
        assert result.meets_improvement_target is True

    def test_true_at_exactly_5(self, service: M3ReportService) -> None:
        result = service.generate_report(
            optimization_run_id="r2",
            status="completed",
            total_trials=10,
            best_trial_id=1,
            improvement_rate=5.0,
            best_config=None,
            weak_points=None,
            artifact_path=None,
            started_at=None,
            completed_at=None,
        )
        assert result.meets_improvement_target is True

    def test_false_when_below_5(self, service: M3ReportService) -> None:
        result = service.generate_report(
            optimization_run_id="r3",
            status="completed",
            total_trials=10,
            best_trial_id=1,
            improvement_rate=3.2,
            best_config=None,
            weak_points=None,
            artifact_path=None,
            started_at=None,
            completed_at=None,
        )
        assert result.meets_improvement_target is False

    def test_false_when_none(self, service: M3ReportService) -> None:
        result = service.generate_report(
            optimization_run_id="r4",
            status="completed",
            total_trials=10,
            best_trial_id=None,
            improvement_rate=None,
            best_config=None,
            weak_points=None,
            artifact_path=None,
            started_at=None,
            completed_at=None,
        )
        assert result.meets_improvement_target is False


class TestGenerateReportErrorCases:
    """미완료 상태 에러 검증."""

    @pytest.mark.parametrize("bad_status", ["running", "pending", "failed"])
    def test_non_completed_raises_optimization_error(self, service: M3ReportService, bad_status: str) -> None:
        with pytest.raises(OptimizationError) as exc_info:
            service.generate_report(
                optimization_run_id="run-err",
                status=bad_status,
                total_trials=0,
                best_trial_id=None,
                improvement_rate=None,
                best_config=None,
                weak_points=None,
                artifact_path=None,
                started_at=None,
                completed_at=None,
            )
        assert exc_info.value.error_code == "OPTIMIZATION_NOT_COMPLETED"


class TestParseNodeConfigsNodeLines:
    """node_lines 구조의 best_config 파싱 검증."""

    def test_correct_count(self, service: M3ReportService, sample_best_config_node_lines: dict) -> None:
        result = service.generate_report(
            optimization_run_id="r",
            status="completed",
            total_trials=5,
            best_trial_id=1,
            improvement_rate=10.0,
            best_config=sample_best_config_node_lines,
            weak_points=None,
            artifact_path=None,
            started_at=None,
            completed_at=None,
        )
        assert len(result.node_configs) == 2

    def test_node_types_correct(self, service: M3ReportService, sample_best_config_node_lines: dict) -> None:
        result = service.generate_report(
            optimization_run_id="r",
            status="completed",
            total_trials=5,
            best_trial_id=1,
            improvement_rate=10.0,
            best_config=sample_best_config_node_lines,
            weak_points=None,
            artifact_path=None,
            started_at=None,
            completed_at=None,
        )
        node_types = [nc.node_type for nc in result.node_configs]
        assert "query_expansion" in node_types
        assert "retrieval" in node_types

    def test_module_types_correct(self, service: M3ReportService, sample_best_config_node_lines: dict) -> None:
        result = service.generate_report(
            optimization_run_id="r",
            status="completed",
            total_trials=5,
            best_trial_id=1,
            improvement_rate=10.0,
            best_config=sample_best_config_node_lines,
            weak_points=None,
            artifact_path=None,
            started_at=None,
            completed_at=None,
        )
        module_types = [nc.module_type for nc in result.node_configs]
        assert "query_decompose" in module_types
        assert "bm25" in module_types

    def test_parameters_extracted(self, service: M3ReportService, sample_best_config_node_lines: dict) -> None:
        result = service.generate_report(
            optimization_run_id="r",
            status="completed",
            total_trials=5,
            best_trial_id=1,
            improvement_rate=10.0,
            best_config=sample_best_config_node_lines,
            weak_points=None,
            artifact_path=None,
            started_at=None,
            completed_at=None,
        )
        qe_node = next(nc for nc in result.node_configs if nc.node_type == "query_expansion")
        assert qe_node.parameters["llm"] == "openai"
        assert qe_node.parameters["temperature"] == 0.2

    def test_node_config_detail_types(self, service: M3ReportService, sample_best_config_node_lines: dict) -> None:
        result = service.generate_report(
            optimization_run_id="r",
            status="completed",
            total_trials=5,
            best_trial_id=1,
            improvement_rate=10.0,
            best_config=sample_best_config_node_lines,
            weak_points=None,
            artifact_path=None,
            started_at=None,
            completed_at=None,
        )
        for nc in result.node_configs:
            assert isinstance(nc, NodeConfigDetail)


class TestParseNodeConfigsFlatDict:
    """flat dict 구조의 best_config 파싱 검증."""

    def test_correct_count(self, service: M3ReportService, sample_best_config_flat: dict) -> None:
        result = service.generate_report(
            optimization_run_id="r",
            status="completed",
            total_trials=5,
            best_trial_id=1,
            improvement_rate=10.0,
            best_config=sample_best_config_flat,
            weak_points=None,
            artifact_path=None,
            started_at=None,
            completed_at=None,
        )
        assert len(result.node_configs) == 2

    def test_node_types_correct(self, service: M3ReportService, sample_best_config_flat: dict) -> None:
        result = service.generate_report(
            optimization_run_id="r",
            status="completed",
            total_trials=5,
            best_trial_id=1,
            improvement_rate=10.0,
            best_config=sample_best_config_flat,
            weak_points=None,
            artifact_path=None,
            started_at=None,
            completed_at=None,
        )
        node_types = [nc.node_type for nc in result.node_configs]
        assert "query_expansion" in node_types
        assert "retrieval" in node_types


class TestParseNodeConfigsCompositeModules:
    """복합 retrieval 조합 표시 검증."""

    def test_module_types_are_combined_for_multi_module_node(
        self,
        service: M3ReportService,
        sample_best_config_composite_retrieval: dict,
    ) -> None:
        result = service.generate_report(
            optimization_run_id="r",
            status="completed",
            total_trials=9,
            best_trial_id=8,
            improvement_rate=10.0,
            best_config=sample_best_config_composite_retrieval,
            weak_points=None,
            artifact_path=None,
            started_at=None,
            completed_at=None,
        )
        assert result.node_configs[0].module_type == "bm25 + vectordb + hybrid_rrf"

    def test_parameters_are_prefixed_by_module_for_multi_module_node(
        self,
        service: M3ReportService,
        sample_best_config_composite_retrieval: dict,
    ) -> None:
        result = service.generate_report(
            optimization_run_id="r",
            status="completed",
            total_trials=9,
            best_trial_id=8,
            improvement_rate=10.0,
            best_config=sample_best_config_composite_retrieval,
            weak_points=None,
            artifact_path=None,
            started_at=None,
            completed_at=None,
        )
        retrieval_node = result.node_configs[0]
        assert retrieval_node.parameters["bm25.top_k"] == 10
        assert retrieval_node.parameters["vectordb.embedding_model"] == "openai"
        assert retrieval_node.parameters["hybrid_rrf.rrf_k"] == 60


class TestParseNodeConfigsEdgeCases:
    """best_config 엣지 케이스 파싱 검증."""

    def test_none_returns_empty(self, service: M3ReportService) -> None:
        result = service.generate_report(
            optimization_run_id="r",
            status="completed",
            total_trials=5,
            best_trial_id=1,
            improvement_rate=3.0,
            best_config=None,
            weak_points=None,
            artifact_path=None,
            started_at=None,
            completed_at=None,
        )
        assert result.node_configs == []

    def test_empty_dict_returns_empty(self, service: M3ReportService) -> None:
        result = service.generate_report(
            optimization_run_id="r",
            status="completed",
            total_trials=5,
            best_trial_id=1,
            improvement_rate=3.0,
            best_config={},
            weak_points=None,
            artifact_path=None,
            started_at=None,
            completed_at=None,
        )
        assert result.node_configs == []

    def test_malformed_returns_empty(self, service: M3ReportService) -> None:
        result = service.generate_report(
            optimization_run_id="r",
            status="completed",
            total_trials=5,
            best_trial_id=1,
            improvement_rate=3.0,
            best_config={"unexpected_key": "value"},
            weak_points=None,
            artifact_path=None,
            started_at=None,
            completed_at=None,
        )
        assert result.node_configs == []


class TestParseNodeLinesDefensiveBranches:
    """_parse_node_lines 내부 방어적 continue 분기 검증 (M-1)."""

    def test_non_dict_node_line_skipped(self, service: M3ReportService) -> None:
        """node_lines에 dict가 아닌 항목이 있으면 건너뛴다."""
        result = service.generate_report(
            optimization_run_id="r",
            status="completed",
            total_trials=1,
            best_trial_id=1,
            improvement_rate=1.0,
            best_config={
                "node_lines": [
                    "not-a-dict",
                    {"node_type": "ret", "modules": [{"module_type": "bm25"}]},
                ]
            },
            weak_points=None,
            artifact_path=None,
            started_at=None,
            completed_at=None,
        )
        assert len(result.node_configs) == 1
        assert result.node_configs[0].node_type == "ret"

    def test_missing_node_type_skipped(self, service: M3ReportService) -> None:
        """node_type이 없는 항목은 건너뛴다."""
        result = service.generate_report(
            optimization_run_id="r",
            status="completed",
            total_trials=1,
            best_trial_id=1,
            improvement_rate=1.0,
            best_config={"node_lines": [{"modules": [{"module_type": "bm25"}]}]},
            weak_points=None,
            artifact_path=None,
            started_at=None,
            completed_at=None,
        )
        assert len(result.node_configs) == 0

    def test_non_list_modules_skipped(self, service: M3ReportService) -> None:
        """modules가 list가 아닌 항목은 건너뛴다."""
        result = service.generate_report(
            optimization_run_id="r",
            status="completed",
            total_trials=1,
            best_trial_id=1,
            improvement_rate=1.0,
            best_config={"node_lines": [{"node_type": "ret", "modules": "not-a-list"}]},
            weak_points=None,
            artifact_path=None,
            started_at=None,
            completed_at=None,
        )
        assert len(result.node_configs) == 0

    def test_non_dict_first_module_skipped(self, service: M3ReportService) -> None:
        """첫 번째 module이 dict가 아니면 건너뛴다."""
        result = service.generate_report(
            optimization_run_id="r",
            status="completed",
            total_trials=1,
            best_trial_id=1,
            improvement_rate=1.0,
            best_config={"node_lines": [{"node_type": "ret", "modules": [42]}]},
            weak_points=None,
            artifact_path=None,
            started_at=None,
            completed_at=None,
        )
        assert len(result.node_configs) == 0


class TestReportServiceRagasMetrics:
    """Task 13 (M3-D5): ReportService가 RAGAS 메트릭을 정상 표시하는지 검증."""

    def _ragas_trial_results(self) -> list[dict]:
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
                "metrics": {"faithfulness": 0.85, "context_precision": 0.90},
                "duration_seconds": 9.0,
                "status": "completed",
            },
        ]

    def test_trial_metrics_contain_ragas_keys(self, service: M3ReportService) -> None:
        """TrialComparisonDetail.metrics에 RAGAS 메트릭이 포함된다."""
        report = service.generate_report(
            optimization_run_id="r",
            status="completed",
            total_trials=2,
            best_trial_id=1,
            improvement_rate=10.0,
            best_config={"retrieval": {"module_type": "vectordb", "top_k": 10}},
            trial_results=self._ragas_trial_results(),
            improvement_metric_names=["faithfulness", "context_precision"],
        )
        for c in report.trial_comparisons:
            assert "faithfulness" in c.metrics
            assert "context_precision" in c.metrics

    def test_average_score_from_ragas_metrics(self, service: M3ReportService) -> None:
        """average_score가 RAGAS 메트릭 기준으로 계산된다."""
        report = service.generate_report(
            optimization_run_id="r",
            status="completed",
            total_trials=2,
            best_trial_id=1,
            improvement_rate=10.0,
            best_config={"retrieval": {"module_type": "vectordb", "top_k": 10}},
            trial_results=self._ragas_trial_results(),
            improvement_metric_names=["faithfulness", "context_precision"],
        )
        best = [c for c in report.trial_comparisons if c.is_selected][0]
        # trial 1: (0.85 + 0.90) / 2 = 0.875
        assert best.average_score == pytest.approx(0.875)

    def test_improvement_vs_worst_from_ragas(self, service: M3ReportService) -> None:
        """improvement_vs_worst_pct가 RAGAS 메트릭 기준으로 계산된다."""
        report = service.generate_report(
            optimization_run_id="r",
            status="completed",
            total_trials=2,
            best_trial_id=1,
            improvement_rate=10.0,
            best_config={"retrieval": {"module_type": "vectordb", "top_k": 10}},
            trial_results=self._ragas_trial_results(),
            improvement_metric_names=["faithfulness", "context_precision"],
        )
        best = [c for c in report.trial_comparisons if c.is_selected][0]
        assert best.improvement_vs_worst_pct is not None
        assert best.improvement_vs_worst_pct > 0

    def test_improvement_metric_names_are_ragas(self, service: M3ReportService) -> None:
        """improvement_metric_names에 RAGAS 메트릭명이 포함된다."""
        report = service.generate_report(
            optimization_run_id="r",
            status="completed",
            total_trials=2,
            best_trial_id=1,
            improvement_rate=10.0,
            best_config={"retrieval": {"module_type": "vectordb"}},
            trial_results=self._ragas_trial_results(),
            improvement_metric_names=["faithfulness", "context_precision"],
        )
        assert "faithfulness" in report.improvement_metric_names
        assert "context_precision" in report.improvement_metric_names


class TestGenerateYamlBytes:
    """generate_yaml_bytes() 메서드 검증."""

    def test_returns_bytes(self, service: M3ReportService, sample_best_config_node_lines: dict) -> None:
        result = service.generate_yaml_bytes(sample_best_config_node_lines)
        assert isinstance(result, bytes)

    def test_yaml_content_valid(self, service: M3ReportService, sample_best_config_node_lines: dict) -> None:
        yaml_bytes = service.generate_yaml_bytes(sample_best_config_node_lines)
        parsed = yaml.safe_load(yaml_bytes)
        assert isinstance(parsed, dict)
        assert "node_lines" in parsed

    def test_none_raises_optimization_error(self, service: M3ReportService) -> None:
        with pytest.raises(OptimizationError) as exc_info:
            service.generate_yaml_bytes(None)
        assert exc_info.value.error_code == "BEST_CONFIG_EMPTY"

    def test_empty_dict_raises_optimization_error(self, service: M3ReportService) -> None:
        with pytest.raises(OptimizationError) as exc_info:
            service.generate_yaml_bytes({})
        assert exc_info.value.error_code == "BEST_CONFIG_EMPTY"
