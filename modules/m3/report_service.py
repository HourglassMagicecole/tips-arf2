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
from modules.m3.schemas import (
    NodeConfigDetail,
    OptimizationReportResponse,
)

NFR_P06_IMPROVEMENT_TARGET = 5.0  # %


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
        best_config: dict | None,
        weak_points: list[dict] | None,
        artifact_path: str | None,
        started_at: str | None,
        completed_at: str | None,
    ) -> OptimizationReportResponse:
        """최적화 결과를 리포트로 변환한다.

        Args:
            optimization_run_id: 최적화 실행 ID
            status: 실행 상태 (completed 외에는 에러)
            total_trials: 총 Trial 수
            best_trial_id: 최적 Trial 번호
            improvement_rate: 기준 대비 성능 개선율 (%)
            best_config: 최적 파이프라인 설정 (JSONB)
            weak_points: 약점 리스트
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
        meets_target = (improvement_rate or 0.0) >= NFR_P06_IMPROVEMENT_TARGET

        self._logger.info(
            "generate_report_success",
            optimization_run_id=optimization_run_id,
            node_configs_count=len(node_configs),
            improvement_rate=improvement_rate,
            meets_target=meets_target,
        )

        return OptimizationReportResponse(
            optimization_run_id=optimization_run_id,
            status=status,
            total_trials=total_trials,
            best_trial_id=best_trial_id,
            improvement_rate=improvement_rate,
            meets_improvement_target=meets_target,
            improvement_target_pct=NFR_P06_IMPROVEMENT_TARGET,
            node_configs=node_configs,
            weak_points=weak_points,
            artifact_path=artifact_path,
            started_at=started_at,
            completed_at=completed_at,
        )

    def _parse_node_configs(
        self, best_config: dict | None
    ) -> list[NodeConfigDetail]:
        """best_config JSONB에서 노드별 구조를 추출한다.

        두 가지 구조를 모두 처리한다:
        1. node_lines 구조: {"node_lines": [{"node_type": ..., "modules": [...]}]}
        2. flat dict 구조: {"node_type": {"module_type": ..., **params}}

        best_config가 None이거나 빈 dict이면 빈 리스트를 반환한다.
        예상과 다른 구조일 경우에도 빈 리스트를 반환한다 (방어적 파싱).
        """
        if not best_config:
            return []

        # 구조 1: node_lines 배열 형태 (AutoRAG YAML 출력 기반)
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

    def _parse_node_lines(
        self, node_lines: list[dict]
    ) -> list[NodeConfigDetail]:
        """node_lines 배열에서 NodeConfigDetail 리스트를 추출한다."""
        configs = []
        for node_line in node_lines:
            if not isinstance(node_line, dict):
                continue

            node_type = node_line.get("node_type")
            if not node_type:
                continue

            modules = node_line.get("modules")
            if not isinstance(modules, list) or not modules:
                continue

            # 첫 번째 module에서 module_type과 parameters 추출
            first_module = modules[0]
            if not isinstance(first_module, dict):
                continue

            module_type = first_module.get("module_type", "unknown")
            parameters = {
                k: v for k, v in first_module.items() if k != "module_type"
            }
            configs.append(
                NodeConfigDetail(
                    node_type=node_type,
                    module_type=module_type,
                    parameters=parameters,
                )
            )
        return configs

    def generate_yaml_bytes(
        self, best_config: dict | None
    ) -> bytes:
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
