"""Story 4.4 인수 테스트 -- AC-1,2,3,4: M3ReportService 리포트 서비스 로직.

RED 상태: 구현 전 실패해야 함.
modules/m3/report_service.py 파일이 아직 없으므로 import 시 실패한다.

Tests verify:
  - M3ReportService.generate_report() 정상 플로우 (AC-1, AC-2, AC-3)
  - node_configs 파싱: best_config → NodeConfigDetail 리스트 (AC-1)
  - improvement_rate, total_trials, best_trial_id 표시 (AC-2)
  - meets_improvement_target: NFR-P06(5%) 기준 boolean (AC-3)
  - 미완료 상태(status != "completed") → OptimizationError (AC-1)
  - generate_yaml_bytes() → bytes (AC-4)
  - best_config가 None일 때 generate_yaml_bytes() → OptimizationError (AC-4)
  - weak_points 포함 (AC-1)
  - DI 배선: get_m3_report_service() → M3ReportService 인스턴스 (AC-1)

Mock: 없음 (M3ReportService는 순수 로직, DB 접근 없음)
Internal: M3ReportService, 스키마 -- 실제 객체
"""

from __future__ import annotations

import pytest

from core.exceptions import OptimizationError

# ==============================================================================
# Fixtures
# ==============================================================================


@pytest.fixture
def sample_best_config() -> dict:
    """AutoRAG가 반환하는 best_config JSONB 구조 예시."""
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
def completed_report_kwargs(sample_best_config: dict) -> dict:
    """generate_report()에 전달할 완료 상태 kwargs."""
    return {
        "optimization_run_id": "run-abc-123",
        "status": "completed",
        "total_trials": 10,
        "best_trial_id": 3,
        "improvement_rate": 12.5,
        "best_config": sample_best_config,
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
        "weak_points": [{"area": "retrieval", "metric_name": "context_recall"}],
        "artifact_path": "s3://results/opt.json",
        "started_at": "2026-03-01T10:00:00",
        "completed_at": "2026-03-01T11:00:00",
    }


@pytest.fixture
def composite_retrieval_config() -> dict:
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
                            {"module_type": "hybrid_rrf", "top_k": 10, "rrf_k": 60},
                        ],
                    }
                ],
            }
        ]
    }


# ==============================================================================
# AC-1: M3ReportService 존재 및 import 검증
# ==============================================================================


@pytest.mark.acceptance
class TestM3ReportServiceExists:
    """AC-1: M3ReportService 클래스 존재 검증."""

    def test_m3_report_service_importable(self) -> None:
        """M3ReportService가 modules.m3.report_service에서 import 가능하다."""
        from modules.m3.report_service import M3ReportService

        assert M3ReportService is not None

    def test_has_generate_report_method(self) -> None:
        """M3ReportService에 generate_report 메서드가 존재한다."""
        from modules.m3.report_service import M3ReportService

        assert hasattr(M3ReportService, "generate_report")
        assert callable(M3ReportService.generate_report)

    def test_has_generate_yaml_bytes_method(self) -> None:
        """M3ReportService에 generate_yaml_bytes 메서드가 존재한다."""
        from modules.m3.report_service import M3ReportService

        assert hasattr(M3ReportService, "generate_yaml_bytes")
        assert callable(M3ReportService.generate_yaml_bytes)

    def test_nfr_p06_improvement_target_constant(self) -> None:
        """NFR_P06_IMPROVEMENT_TARGET 상수가 5.0으로 정의되어 있다."""
        from modules.m3.report_service import NFR_P06_IMPROVEMENT_TARGET

        assert NFR_P06_IMPROVEMENT_TARGET == 5.0


# ==============================================================================
# AC-1, AC-2, AC-3: generate_report 정상 플로우
# ==============================================================================


@pytest.mark.acceptance
class TestGenerateReportNormalFlow:
    """AC-1, AC-2, AC-3: generate_report() 정상 플로우 검증."""

    def test_returns_optimization_report_response(self, completed_report_kwargs: dict) -> None:
        """generate_report()은 OptimizationReportResponse를 반환한다."""
        from modules.m3.report_service import M3ReportService
        from modules.m3.schemas import OptimizationReportResponse

        service = M3ReportService()
        result = service.generate_report(**completed_report_kwargs)
        assert isinstance(result, OptimizationReportResponse)

    def test_optimization_run_id_in_report(self, completed_report_kwargs: dict) -> None:
        """리포트에 optimization_run_id가 정확히 포함된다."""
        from modules.m3.report_service import M3ReportService

        service = M3ReportService()
        result = service.generate_report(**completed_report_kwargs)
        assert result.optimization_run_id == "run-abc-123"

    def test_status_is_completed(self, completed_report_kwargs: dict) -> None:
        """리포트의 status가 'completed'이다."""
        from modules.m3.report_service import M3ReportService

        service = M3ReportService()
        result = service.generate_report(**completed_report_kwargs)
        assert result.status == "completed"

    def test_total_trials_in_report(self, completed_report_kwargs: dict) -> None:
        """AC-2: 리포트에 total_trials가 정확히 포함된다."""
        from modules.m3.report_service import M3ReportService

        service = M3ReportService()
        result = service.generate_report(**completed_report_kwargs)
        assert result.total_trials == 10

    def test_best_trial_id_in_report(self, completed_report_kwargs: dict) -> None:
        """AC-2: 리포트에 best_trial_id가 정확히 포함된다."""
        from modules.m3.report_service import M3ReportService

        service = M3ReportService()
        result = service.generate_report(**completed_report_kwargs)
        assert result.best_trial_id == 3

    def test_improvement_rate_in_report(self, completed_report_kwargs: dict) -> None:
        """AC-2: 리포트에 improvement_rate가 정확히 포함된다."""
        from modules.m3.report_service import M3ReportService

        service = M3ReportService()
        result = service.generate_report(**completed_report_kwargs)
        assert result.improvement_rate == 12.5

    def test_weak_points_in_report(self, completed_report_kwargs: dict) -> None:
        """AC-1: 리포트에 weak_points 리스트가 포함된다."""
        from modules.m3.report_service import M3ReportService

        service = M3ReportService()
        result = service.generate_report(**completed_report_kwargs)
        assert result.weak_points is not None
        assert len(result.weak_points) == 1
        assert result.weak_points[0]["area"] == "retrieval"

    def test_candidate_comparisons_in_report(self, completed_report_kwargs: dict) -> None:
        """후보 비교 결과가 리포트에 포함된다."""
        from modules.m3.report_service import M3ReportService

        service = M3ReportService()
        result = service.generate_report(**completed_report_kwargs)
        assert len(result.candidate_comparisons) == 1
        assert result.candidate_comparisons[0].module_type == "bm25"

    def test_artifact_path_in_report(self, completed_report_kwargs: dict) -> None:
        """리포트에 artifact_path가 포함된다."""
        from modules.m3.report_service import M3ReportService

        service = M3ReportService()
        result = service.generate_report(**completed_report_kwargs)
        assert result.artifact_path == "s3://results/opt.json"

    def test_started_at_in_report(self, completed_report_kwargs: dict) -> None:
        """리포트에 started_at이 포함된다."""
        from modules.m3.report_service import M3ReportService

        service = M3ReportService()
        result = service.generate_report(**completed_report_kwargs)
        assert result.started_at == "2026-03-01T10:00:00"

    def test_completed_at_in_report(self, completed_report_kwargs: dict) -> None:
        """리포트에 completed_at이 포함된다."""
        from modules.m3.report_service import M3ReportService

        service = M3ReportService()
        result = service.generate_report(**completed_report_kwargs)
        assert result.completed_at == "2026-03-01T11:00:00"


# ==============================================================================
# AC-1: node_configs 파싱 검증
# ==============================================================================


@pytest.mark.acceptance
class TestNodeConfigsParsing:
    """AC-1: best_config → NodeConfigDetail 리스트 파싱 검증."""

    def test_node_configs_populated(self, completed_report_kwargs: dict) -> None:
        """best_config에서 node_configs 리스트가 생성된다."""
        from modules.m3.report_service import M3ReportService

        service = M3ReportService()
        result = service.generate_report(**completed_report_kwargs)
        assert len(result.node_configs) > 0

    def test_node_configs_has_correct_count(self, completed_report_kwargs: dict) -> None:
        """best_config의 node_lines 수와 node_configs 수가 일치한다."""
        from modules.m3.report_service import M3ReportService

        service = M3ReportService()
        result = service.generate_report(**completed_report_kwargs)
        # sample_best_config에 2개 node_lines가 있으므로 2개 NodeConfigDetail
        assert len(result.node_configs) == 2

    def test_node_config_detail_types(self, completed_report_kwargs: dict) -> None:
        """각 node_configs 항목이 NodeConfigDetail 타입이다."""
        from modules.m3.report_service import M3ReportService
        from modules.m3.schemas import NodeConfigDetail

        service = M3ReportService()
        result = service.generate_report(**completed_report_kwargs)
        for nc in result.node_configs:
            assert isinstance(nc, NodeConfigDetail)

    def test_node_config_node_type_correct(self, completed_report_kwargs: dict) -> None:
        """NodeConfigDetail의 node_type이 best_config에서 올바르게 추출된다."""
        from modules.m3.report_service import M3ReportService

        service = M3ReportService()
        result = service.generate_report(**completed_report_kwargs)
        node_types = [nc.node_type for nc in result.node_configs]
        assert "query_expansion" in node_types
        assert "retrieval" in node_types

    def test_node_config_module_type_correct(self, completed_report_kwargs: dict) -> None:
        """NodeConfigDetail의 module_type이 첫 번째 module에서 추출된다."""
        from modules.m3.report_service import M3ReportService

        service = M3ReportService()
        result = service.generate_report(**completed_report_kwargs)
        module_types = [nc.module_type for nc in result.node_configs]
        assert "query_decompose" in module_types
        assert "bm25" in module_types

    def test_composite_retrieval_is_rendered_as_combined_module_type(self, composite_retrieval_config: dict) -> None:
        """복합 retrieval은 bm25 + vectordb + hybrid_rrf 형태로 묶여야 한다."""
        from modules.m3.report_service import M3ReportService

        service = M3ReportService()
        result = service.generate_report(
            optimization_run_id="run-composite",
            status="completed",
            total_trials=9,
            best_trial_id=8,
            improvement_rate=12.5,
            best_config=composite_retrieval_config,
            weak_points=None,
            artifact_path=None,
            started_at=None,
            completed_at=None,
        )
        assert result.node_configs[0].module_type == "bm25 + vectordb + hybrid_rrf"
        assert result.node_configs[0].parameters["hybrid_rrf.rrf_k"] == 60

    def test_node_config_parameters_extracted(self, completed_report_kwargs: dict) -> None:
        """NodeConfigDetail의 parameters가 module_type 외 키에서 추출된다."""
        from modules.m3.report_service import M3ReportService

        service = M3ReportService()
        result = service.generate_report(**completed_report_kwargs)
        # query_expansion 노드의 parameters에 llm, temperature 포함
        qe_node = next(nc for nc in result.node_configs if nc.node_type == "query_expansion")
        assert "llm" in qe_node.parameters
        assert qe_node.parameters["temperature"] == 0.2

    def test_empty_best_config_returns_empty_node_configs(self) -> None:
        """best_config가 None이면 node_configs는 빈 리스트이다."""
        from modules.m3.report_service import M3ReportService

        service = M3ReportService()
        result = service.generate_report(
            optimization_run_id="run-empty",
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

    def test_empty_dict_best_config_returns_empty_node_configs(self) -> None:
        """best_config가 빈 dict이면 node_configs는 빈 리스트이다."""
        from modules.m3.report_service import M3ReportService

        service = M3ReportService()
        result = service.generate_report(
            optimization_run_id="run-empty-dict",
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

    def test_malformed_best_config_returns_empty_node_configs(self) -> None:
        """best_config 구조가 예상과 다르면(node_lines 없음) 빈 리스트를 반환한다."""
        from modules.m3.report_service import M3ReportService

        service = M3ReportService()
        result = service.generate_report(
            optimization_run_id="run-malformed",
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


# ==============================================================================
# AC-3: NFR-P06 달성 여부 (meets_improvement_target)
# ==============================================================================


@pytest.mark.acceptance
class TestMeetsImprovementTarget:
    """AC-3: NFR-P06 달성 여부 boolean 검증."""

    def test_meets_target_when_above_5_percent(self) -> None:
        """improvement_rate >= 5.0이면 meets_improvement_target = True."""
        from modules.m3.report_service import M3ReportService

        service = M3ReportService()
        result = service.generate_report(
            optimization_run_id="run-above",
            status="completed",
            total_trials=10,
            best_trial_id=3,
            improvement_rate=12.5,
            best_config=None,
            weak_points=None,
            artifact_path=None,
            started_at=None,
            completed_at=None,
        )
        assert result.meets_improvement_target is True

    def test_does_not_meet_target_when_below_5_percent(self) -> None:
        """improvement_rate < 5.0이면 meets_improvement_target = False."""
        from modules.m3.report_service import M3ReportService

        service = M3ReportService()
        result = service.generate_report(
            optimization_run_id="run-below",
            status="completed",
            total_trials=10,
            best_trial_id=3,
            improvement_rate=3.2,
            best_config=None,
            weak_points=None,
            artifact_path=None,
            started_at=None,
            completed_at=None,
        )
        assert result.meets_improvement_target is False

    def test_meets_target_at_exactly_5_percent(self) -> None:
        """improvement_rate == 5.0이면 meets_improvement_target = True (경계값)."""
        from modules.m3.report_service import M3ReportService

        service = M3ReportService()
        result = service.generate_report(
            optimization_run_id="run-exact",
            status="completed",
            total_trials=10,
            best_trial_id=3,
            improvement_rate=5.0,
            best_config=None,
            weak_points=None,
            artifact_path=None,
            started_at=None,
            completed_at=None,
        )
        assert result.meets_improvement_target is True

    def test_does_not_meet_target_when_none(self) -> None:
        """improvement_rate가 None이면 meets_improvement_target = False."""
        from modules.m3.report_service import M3ReportService

        service = M3ReportService()
        result = service.generate_report(
            optimization_run_id="run-none",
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

    def test_improvement_target_pct_is_5(self) -> None:
        """리포트의 improvement_target_pct가 5.0이다."""
        from modules.m3.report_service import M3ReportService

        service = M3ReportService()
        result = service.generate_report(
            optimization_run_id="run-pct",
            status="completed",
            total_trials=5,
            best_trial_id=1,
            improvement_rate=7.0,
            best_config=None,
            weak_points=None,
            artifact_path=None,
            started_at=None,
            completed_at=None,
        )
        assert result.improvement_target_pct == 5.0


# ==============================================================================
# AC-1: 미완료 상태 에러 검증
# ==============================================================================


@pytest.mark.acceptance
class TestGenerateReportErrorCases:
    """AC-1: 미완료 상태 시 OptimizationError 발생 검증."""

    def test_status_running_raises_optimization_error(self) -> None:
        """status='running' 레코드 → OptimizationError 발생."""
        from modules.m3.report_service import M3ReportService

        service = M3ReportService()
        with pytest.raises(OptimizationError):
            service.generate_report(
                optimization_run_id="run-running",
                status="running",
                total_trials=0,
                best_trial_id=None,
                improvement_rate=None,
                best_config=None,
                weak_points=None,
                artifact_path=None,
                started_at=None,
                completed_at=None,
            )

    def test_status_pending_raises_optimization_error(self) -> None:
        """status='pending' 레코드 → OptimizationError 발생."""
        from modules.m3.report_service import M3ReportService

        service = M3ReportService()
        with pytest.raises(OptimizationError):
            service.generate_report(
                optimization_run_id="run-pending",
                status="pending",
                total_trials=0,
                best_trial_id=None,
                improvement_rate=None,
                best_config=None,
                weak_points=None,
                artifact_path=None,
                started_at=None,
                completed_at=None,
            )

    def test_status_failed_raises_optimization_error(self) -> None:
        """status='failed' 레코드 → OptimizationError 발생."""
        from modules.m3.report_service import M3ReportService

        service = M3ReportService()
        with pytest.raises(OptimizationError):
            service.generate_report(
                optimization_run_id="run-failed",
                status="failed",
                total_trials=0,
                best_trial_id=None,
                improvement_rate=None,
                best_config=None,
                weak_points=None,
                artifact_path=None,
                started_at=None,
                completed_at=None,
            )


# ==============================================================================
# AC-4: generate_yaml_bytes 검증
# ==============================================================================


@pytest.mark.acceptance
class TestGenerateYamlBytes:
    """AC-4: generate_yaml_bytes() 메서드 검증."""

    def test_returns_bytes(self, sample_best_config: dict) -> None:
        """generate_yaml_bytes()는 bytes를 반환한다."""
        from modules.m3.report_service import M3ReportService

        service = M3ReportService()
        result = service.generate_yaml_bytes(sample_best_config)
        assert isinstance(result, bytes)

    def test_yaml_content_is_valid(self, sample_best_config: dict) -> None:
        """반환된 bytes가 유효한 YAML이다."""
        import yaml

        from modules.m3.report_service import M3ReportService

        service = M3ReportService()
        yaml_bytes = service.generate_yaml_bytes(sample_best_config)
        parsed = yaml.safe_load(yaml_bytes)
        assert isinstance(parsed, dict)
        assert "node_lines" in parsed

    def test_none_best_config_raises_optimization_error(self) -> None:
        """best_config가 None이면 OptimizationError가 발생한다."""
        from modules.m3.report_service import M3ReportService

        service = M3ReportService()
        with pytest.raises(OptimizationError):
            service.generate_yaml_bytes(None)

    def test_empty_dict_best_config_raises_optimization_error(self) -> None:
        """best_config가 빈 dict이면 OptimizationError가 발생한다."""
        from modules.m3.report_service import M3ReportService

        service = M3ReportService()
        with pytest.raises(OptimizationError):
            service.generate_yaml_bytes({})


# ==============================================================================
# AC-1: DI 배선 검증
# ==============================================================================


@pytest.mark.acceptance
class TestM3ReportServiceDIWiring:
    """AC-1: DI 배선 검증 — get_m3_report_service()."""

    def test_get_m3_report_service_importable(self) -> None:
        """get_m3_report_service 팩토리 함수가 import 가능하다."""
        from app.dependencies import get_m3_report_service

        assert get_m3_report_service is not None

    def test_get_m3_report_service_returns_correct_type(self) -> None:
        """get_m3_report_service()가 M3ReportService 인스턴스를 반환한다."""
        from app.dependencies import get_m3_report_service
        from modules.m3.report_service import M3ReportService

        instance = get_m3_report_service()
        assert isinstance(instance, M3ReportService)

    def test_get_m3_report_service_singleton(self) -> None:
        """get_m3_report_service()가 동일 인스턴스를 반환한다 (@lru_cache)."""
        from app.dependencies import get_m3_report_service

        # lru_cache 초기화 후 테스트
        get_m3_report_service.cache_clear()
        instance1 = get_m3_report_service()
        instance2 = get_m3_report_service()
        assert instance1 is instance2
        get_m3_report_service.cache_clear()
