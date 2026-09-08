"""M3 최적화 리포트 서비스.

최적화 실행 결과를 리포트로 변환하는 비즈니스 로직을 제공한다.
DB 접근은 수행하지 않는다 -- 호출자(API 엔드포인트)가 DB에서 읽어 필드를 전달한다.

사용 규칙:
    - 외부 라이브러리 직접 import 금지
    - 모든 예외는 OptimizationError로 변환
"""

from __future__ import annotations

import structlog
import yaml

from core.exceptions import OptimizationError
from core.schemas.optimization_result import TrialResult
from modules.m3.kolas_metrics import (
    NFR_P05_SPEED_TARGET_SECONDS,
    summarize_speed,
)
from modules.m3.kolas_metrics import (
    NFR_P06_IMPROVEMENT_TARGET_PCT as NFR_P06_IMPROVEMENT_TARGET,
)
from modules.m3.schemas import (
    CandidateComparisonDetail,
    NodeConfigDetail,
    OptimizationReportResponse,
    TrialComparisonDetail,
)


class M3ReportService:
    """최적화 리포트 생성 서비스.

    OptimizationRunRecord의 데이터를 리포트 형식으로 변환한다.
    DB 접근은 수행하지 않는다 -- 호출자가 DB에서 읽어 전달한다.
    """

    def __init__(self) -> None:
        self._logger = structlog.get_logger(__name__)

    def generate_report(
        self,
        *,
        optimization_run_id: str,
        status: str,
        total_trials: int,
        best_trial_id: int | None,
        improvement_rate: float | None,
        improvement_basis: str | None = None,
        baseline_fail_count: int | None = None,
        final_fail_count: int | None = None,
        review_mismatch: dict | None = None,
        baseline_score: float | None = None,
        optimized_score: float | None = None,
        improvement_metric_names: list[str] | None = None,
        improvement_best_metric: str | None = None,
        per_metric_improvements: list[dict] | None = None,
        best_config: dict | None,
        candidate_comparisons: list[dict] | None = None,
        trial_results: list[dict] | None = None,
        weak_points: list[dict] | None = None,
        suggested_testcases: list[dict] | None = None,
        artifact_path: str | None = None,
        started_at: str | None = None,
        completed_at: str | None = None,
    ) -> OptimizationReportResponse:
        """최적화 결과를 리포트로 변환한다.

        Args:
            optimization_run_id: 최적화 실행 ID
            status: 실행 상태 (completed 외에는 에러)
            total_trials: 총 Trial 수
            best_trial_id: 최적 Trial 번호
            improvement_rate: 기준 대비 성능 개선율 (%)
            improvement_basis: 개선율 계산 기준
            baseline_score: 비교 기준 점수
            optimized_score: 최적 Trial 점수
            improvement_metric_names: 개선율 계산에 사용한 메트릭
            best_config: 최적 파이프라인 설정 (JSONB)
            candidate_comparisons: 노드별 후보 비교 결과
            weak_points: 약점 리스트
            suggested_testcases: 제안 테스트케이스 리스트
            artifact_path: 아티팩트 S3 경로
            started_at: 시작 시각 (ISO 문자열)
            completed_at: 완료 시각 (ISO 문자열)

        Returns:
            OptimizationReportResponse

        Raises:
            OptimizationError: 미완료 상태일 때
        """
        if status != "completed":
            raise OptimizationError(
                message=f"최적화가 완료되지 않았습니다 (현재 상태: {status})",
                error_code="OPTIMIZATION_NOT_COMPLETED",
                details={"status": status, "optimization_run_id": optimization_run_id},
            )

        node_configs = self._parse_node_configs(best_config)
        parsed_candidate_comparisons = self._parse_candidate_comparisons(candidate_comparisons)
        score_metric_names = None if improvement_metric_names is None else list(improvement_metric_names)
        response_metric_names = list(improvement_metric_names or [])
        parsed_trial_comparisons = self._parse_trial_comparisons(
            trial_results,
            best_trial_id,
            score_metric_names=score_metric_names,
        )
        meets_target = (improvement_rate or 0.0) >= NFR_P06_IMPROVEMENT_TARGET
        durations = [
            row["duration_seconds"]
            for row in (trial_results or [])
            if isinstance(row, dict) and isinstance(row.get("duration_seconds"), (int, float))
        ]
        speed = summarize_speed(durations) if durations else None
        improvement_reference = self._build_improvement_reference(
            improvement_basis=improvement_basis,
            baseline_score=baseline_score,
            optimized_score=optimized_score,
            metric_names=response_metric_names,
            baseline_fail_count=baseline_fail_count,
            final_fail_count=final_fail_count,
            review_mismatch=review_mismatch,
        )

        self._logger.info(
            "generate_report_success",
            optimization_run_id=optimization_run_id,
            node_configs_count=len(node_configs),
            candidate_comparisons_count=len(parsed_candidate_comparisons),
            trial_comparisons_count=len(parsed_trial_comparisons),
            improvement_rate=improvement_rate,
            meets_target=meets_target,
        )

        return OptimizationReportResponse(
            optimization_run_id=optimization_run_id,
            status=status,
            total_trials=total_trials,
            best_trial_id=best_trial_id,
            improvement_rate=improvement_rate,
            improvement_basis=improvement_basis,
            baseline_score=baseline_score,
            optimized_score=optimized_score,
            improvement_metric_names=response_metric_names,
            improvement_best_metric=improvement_best_metric,
            per_metric_improvements=per_metric_improvements or [],
            improvement_reference=improvement_reference,
            meets_improvement_target=meets_target,
            improvement_target_pct=NFR_P06_IMPROVEMENT_TARGET,
            baseline_fail_count=baseline_fail_count,
            final_fail_count=final_fail_count,
            avg_trial_seconds=speed["avg_trial_seconds"] if speed else None,
            meets_speed_target=speed["meets_speed_target"] if speed else None,
            speed_target_seconds=NFR_P05_SPEED_TARGET_SECONDS,
            node_configs=node_configs,
            candidate_comparisons=parsed_candidate_comparisons,
            trial_comparisons=parsed_trial_comparisons,
            weak_points=weak_points,
            suggested_testcases=suggested_testcases,
            artifact_path=artifact_path,
            started_at=started_at,
            completed_at=completed_at,
        )

    @staticmethod
    def _build_improvement_reference(
        *,
        improvement_basis: str | None,
        baseline_score: float | None,
        optimized_score: float | None,
        metric_names: list[str],
        baseline_fail_count: int | None = None,
        final_fail_count: int | None = None,
        review_mismatch: dict | None = None,
    ) -> str | None:
        """개선율 기준 설명 문구를 생성한다."""
        if improvement_basis == "expert_baseline":
            if baseline_fail_count is not None and final_fail_count is not None:
                text = (
                    f"기준: M2 전문가 판정 실패 {baseline_fail_count}건 → "
                    f"최적화 후 {final_fail_count}건 (뒤집힌 판정은 전문가 재검토로 확정)"
                )
                if review_mismatch and review_mismatch.get("review_mismatch_rate") is not None:
                    m = review_mismatch
                    text += (
                        f" · 재검토 불일치율 {m['review_mismatch_rate']:.2f}"
                        f" = 뒤집힘 {m['flip_count']}건 중 전문가 반대 {m['overridden_count']}건 ÷ {m['scenario_count']}건"
                        " (뒤집힌 건만 전문가가 봤으므로 아래쪽 어림값, 기준 ≤ 0.1)"
                    )
                return text
            return "기준: M2 전문가 판정 (expert_baseline)"

        metrics_part = f"사용 메트릭: {', '.join(metric_names)}" if metric_names else "사용 메트릭: -"
        if improvement_basis == "m2_baseline":
            if baseline_score is not None and optimized_score is not None:
                return (
                    f"기준: M2 평가 테스트 케이스 평균(baseline) {baseline_score:.4f} → "
                    f"최적 Trial {optimized_score:.4f} ({metrics_part})"
                )
            return f"기준: M2 baseline ({metrics_part})"

        if improvement_basis == "trial_relative":
            if baseline_score is not None and optimized_score is not None:
                return (
                    f"기준: 이번 실행 최저 Trial {baseline_score:.4f} → "
                    f"최적 Trial {optimized_score:.4f} ({metrics_part})"
                )
            return f"기준: 이번 실행 내부 Trial 비교 ({metrics_part})"

        if improvement_basis == "unavailable":
            return "기준: M2 baseline과 직접 비교 가능한 메트릭이 없어 개선율을 계산하지 못했습니다."

        return None

    def _parse_node_configs(self, best_config: dict | None) -> list[NodeConfigDetail]:
        """best_config JSONB에서 노드별 구조를 추출한다.

        두 가지 구조를 모두 처리한다:
        1. node_lines 구조: {"node_lines": [{"node_type": ..., "modules": [...]}]}
        2. flat dict 구조: {"node_type": {"module_type": ..., **params}}

        best_config가 None이거나 빈 dict이면 빈 리스트를 반환한다.
        예상과 다른 구조일 경우에도 빈 리스트를 반환한다 (방어적 파싱).
        """
        if not best_config:
            return []

        # 구조 1: node_lines 배열 형태
        #   - 간이 구조: {"node_lines": [{"node_type": ..., "modules": [...]}]}
        #   - AutoRAG 구조: {"node_lines": [{"node_line_name": ..., "nodes": [...]}]}
        node_lines = best_config.get("node_lines")
        if isinstance(node_lines, list):
            return self._parse_node_lines(node_lines)

        # 구조 2: flat dict 형태 (_parse_single_trial의 summary.csv 기반)
        # {node_type: {"module_type": ..., **params}}
        configs = []
        for key, value in best_config.items():
            if isinstance(value, dict) and "module_type" in value:
                module_type = value["module_type"]
                parameters = {k: v for k, v in value.items() if k != "module_type"}
                configs.append(
                    NodeConfigDetail(
                        node_type=key,
                        module_type=module_type,
                        parameters=parameters,
                    )
                )
        return configs

    def _parse_node_lines(self, node_lines: list[dict]) -> list[NodeConfigDetail]:
        """node_lines 배열에서 NodeConfigDetail 리스트를 추출한다."""
        configs = []
        for node_line in node_lines:
            if not isinstance(node_line, dict):
                continue

            nested_nodes = node_line.get("nodes")
            if isinstance(nested_nodes, list):
                for node in nested_nodes:
                    if not isinstance(node, dict):
                        continue
                    node_type = node.get("node_type")
                    modules = node.get("modules")
                    if not node_type or not isinstance(modules, list) or not modules:
                        continue

                    detail = self._build_node_config_detail(node_type=node_type, modules=modules)
                    if detail is None:
                        continue
                    configs.append(detail)
                continue

            node_type = node_line.get("node_type")
            modules = node_line.get("modules")
            if not node_type or not isinstance(modules, list) or not modules:
                continue

            detail = self._build_node_config_detail(node_type=node_type, modules=modules)
            if detail is None:
                continue
            configs.append(detail)
        return configs

    def _build_node_config_detail(self, node_type: str, modules: list[dict]) -> NodeConfigDetail | None:
        """모듈 리스트를 사람이 읽기 쉬운 NodeConfigDetail로 변환한다."""
        valid_modules = [module for module in modules if isinstance(module, dict)]
        if not valid_modules:
            return None

        if len(valid_modules) == 1:
            module = valid_modules[0]
            module_type = module.get("module_type", "unknown")
            parameters = {k: v for k, v in module.items() if k != "module_type"}
            return NodeConfigDetail(
                node_type=node_type,
                module_type=module_type,
                parameters=parameters,
            )

        module_types: list[str] = []
        parameters: dict[str, object] = {}
        for module in valid_modules:
            module_type = str(module.get("module_type", "unknown"))
            if module_type not in module_types:
                module_types.append(module_type)

            for key, value in module.items():
                if key == "module_type":
                    continue
                parameters[f"{module_type}.{key}"] = value

        return NodeConfigDetail(
            node_type=node_type,
            module_type=" + ".join(module_types),
            parameters=parameters,
        )

    def _parse_candidate_comparisons(self, raw_rows: list[dict] | None) -> list[CandidateComparisonDetail]:
        """artifact에 저장된 후보 비교 결과를 리포트 응답 스키마로 변환한다."""
        if not raw_rows:
            return []

        parsed_rows: list[CandidateComparisonDetail] = []
        for row in raw_rows:
            if not isinstance(row, dict):
                continue

            try:
                parsed_rows.append(CandidateComparisonDetail.model_validate(row))
            except Exception:
                continue

        return parsed_rows

    @staticmethod
    def _calculate_average_metric_score(
        metrics: dict[str, float],
        metric_names: list[str] | None = None,
    ) -> float | None:
        """Trial 메트릭 평균 점수를 계산한다."""
        if not metrics:
            return None

        if metric_names is not None:
            if not metric_names:
                return None
            metric_name_set = set(metric_names)
            filtered_scores = [score for name, score in metrics.items() if name in metric_name_set]
        else:
            filtered_scores = list(metrics.values())

        if not filtered_scores:
            return None
        return sum(filtered_scores) / len(filtered_scores)

    def _parse_trial_comparisons(
        self,
        raw_rows: list[dict] | None,
        best_trial_id: int | None,
        score_metric_names: list[str] | None = None,
    ) -> list[TrialComparisonDetail]:
        """artifact의 trial 결과를 화면용 조합 비교 행으로 변환한다."""
        if not raw_rows:
            return []

        parsed_trials: list[TrialResult] = []
        for row in raw_rows:
            if not isinstance(row, dict):
                continue

            try:
                parsed_trials.append(TrialResult.model_validate(row))
            except Exception:
                continue

        if not parsed_trials:
            return []

        average_scores = {
            trial.trial_id: self._calculate_average_metric_score(trial.metrics, score_metric_names)
            for trial in parsed_trials
        }
        valid_scores = [score for score in average_scores.values() if score is not None]
        worst_score = min(valid_scores) if valid_scores else None

        rows: list[TrialComparisonDetail] = []
        for trial in sorted(parsed_trials, key=lambda item: item.trial_id):
            average_score = average_scores.get(trial.trial_id)
            improvement_vs_worst_pct = None
            if average_score is not None and worst_score is not None and len(valid_scores) > 1:
                improvement_vs_worst_pct = ((average_score - worst_score) / max(abs(worst_score), 1e-9)) * 100

            rows.append(
                TrialComparisonDetail(
                    trial_id=trial.trial_id,
                    node_configs=self._parse_node_configs(trial.config),
                    metrics=trial.metrics,
                    average_score=average_score,
                    improvement_vs_worst_pct=improvement_vs_worst_pct,
                    duration_seconds=trial.duration_seconds,
                    ragas_duration_seconds=trial.ragas_duration_seconds,
                    status=trial.status,
                    is_selected=trial.trial_id == best_trial_id,
                )
            )

        return rows

    def generate_yaml_bytes(self, best_config: dict | None) -> bytes:
        """best_config를 YAML bytes로 직렬화한다.

        Args:
            best_config: 최적 파이프라인 설정 dict

        Returns:
            YAML 형식의 bytes

        Raises:
            OptimizationError: best_config가 None이거나 빈 dict일 때
        """
        if not best_config:
            raise OptimizationError(
                message="best_config가 없어 YAML을 생성할 수 없습니다",
                error_code="BEST_CONFIG_EMPTY",
                details={},
            )

        yaml_str = yaml.safe_dump(
            best_config,
            default_flow_style=False,
            allow_unicode=True,
        )
        return yaml_str.encode("utf-8")
