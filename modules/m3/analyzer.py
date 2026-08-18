"""M3 최적화 대상 식별기.

EvaluationResult에서 메트릭을 분석하여 최적화 대상 영역을 식별하고,
WeakPoint/SuggestedTestCase를 생성한다.

사용 규칙:
    - modules/m3/에서 modules/m2/ import 절대 금지 (#2)
    - 내부 스키마만 사용: EvaluationResult, WeakPoint, SuggestedTestCase (core/schemas/)
    - 외부 라이브러리 직접 import 금지 — DI로 주입받아 사용
"""

from __future__ import annotations

import structlog

from core.schemas.evaluation_result import EvaluationResult
from core.schemas.optimization_result import SuggestedTestCase, WeakPoint


class M3Analyzer:
    """M3 최적화 대상 식별기.

    EvaluationResult에서 메트릭을 분석하여 최적화 대상 영역을 식별하고,
    WeakPoint/SuggestedTestCase를 생성한다.
    """

    # NOTE: web/lib/utils/m3ConfigUtils.ts의 RETRIEVAL/GENERATION_RECOMMENDATION_METRICS와
    # 같은 분류표다. 메트릭을 추가·삭제할 때 양쪽을 동기화해야 한다.
    # 여기 없는 메트릭은 _identify_weak_metrics에서 영역 분류가 안 되어 WeakPoint가
    # 생성되지 않으므로, 프리셋에 쓰일 수 있는 메트릭은 모두 등재해 둔다.
    RETRIEVAL_METRICS = {"context_precision", "context_recall", "context_f1", "ndcg"}
    GENERATION_METRICS = {"answer_relevancy", "faithfulness", "semantic_similarity"}

    def __init__(self, threshold: float = 0.7) -> None:
        self._threshold = threshold
        self._logger = structlog.get_logger(__name__)

    def identify_optimization_targets(
        self,
        results: list[EvaluationResult],
        threshold: float | None = None,
    ) -> tuple[list[WeakPoint], list[SuggestedTestCase]]:
        """평가 결과에서 최적화 대상 영역을 식별한다.

        Args:
            results: EvaluationResult 리스트
            threshold: 약점 판정 임계값 (None이면 생성자 기본값 사용)

        Returns:
            (WeakPoint 리스트, SuggestedTestCase 리스트) 튜플
        """
        if not results:
            return [], []

        effective_threshold = threshold if threshold is not None else self._threshold

        # 전체 결과에서 메트릭 평균 계산
        avg_metrics = self._compute_average_metrics(results)

        # 임계값 미만 메트릭 식별
        weak_points = self._identify_weak_metrics(avg_metrics, effective_threshold)

        if not weak_points:
            return [], []

        # WeakPoint에 기반한 SuggestedTestCase 생성
        suggestions = self._generate_suggestions(weak_points)

        self._logger.info(
            "optimization_targets_identified",
            weak_point_count=len(weak_points),
            suggestion_count=len(suggestions),
            threshold=effective_threshold,
        )

        return weak_points, suggestions

    def _compute_average_metrics(self, results: list[EvaluationResult]) -> dict[str, float]:
        """EvaluationResult 리스트에서 메트릭 평균을 계산한다."""
        metric_sums: dict[str, float] = {}
        metric_counts: dict[str, int] = {}

        all_metric_names = self.RETRIEVAL_METRICS | self.GENERATION_METRICS

        for result in results:
            metrics = result.metrics
            for name in all_metric_names:
                value = getattr(metrics, name, None)
                if value is not None:
                    metric_sums[name] = metric_sums.get(name, 0.0) + value
                    metric_counts[name] = metric_counts.get(name, 0) + 1

        avg: dict[str, float] = {}
        for name in metric_sums:
            count = metric_counts.get(name, 1)
            avg[name] = metric_sums[name] / count

        return avg

    def _identify_weak_metrics(
        self,
        avg_metrics: dict[str, float],
        threshold: float,
    ) -> list[WeakPoint]:
        """평균 메트릭에서 임계값 미만인 약점을 추출한다."""
        weak_points: list[WeakPoint] = []

        for metric_name, score in avg_metrics.items():
            if score >= threshold:
                continue

            # 영역 분류
            if metric_name in self.RETRIEVAL_METRICS:
                area = "retrieval"
            elif metric_name in self.GENERATION_METRICS:
                area = "generation"
            else:
                continue

            weak_points.append(
                WeakPoint(
                    area=area,
                    metric_name=metric_name,
                    current_score=score,
                    target_score=threshold,
                    description=(
                        f"{area} 영역의 {metric_name} 평균 점수({score:.2f})가 " f"임계값({threshold:.2f}) 미만입니다"
                    ),
                )
            )

        return weak_points

    def _generate_suggestions(
        self,
        weak_points: list[WeakPoint],
    ) -> list[SuggestedTestCase]:
        """WeakPoint에 기반한 SuggestedTestCase를 생성한다."""
        suggestions: list[SuggestedTestCase] = []

        for wp in weak_points:
            priority = self._assign_priority(wp.current_score)

            suggestions.append(
                SuggestedTestCase(
                    test_type=f"{wp.area}_optimization",
                    focus_area=wp.area,
                    description=(
                        f"{wp.metric_name} 개선을 위한 {wp.area} 최적화 테스트. "
                        f"현재 점수: {wp.current_score:.2f}, 목표: {wp.target_score:.2f}"
                    ),
                    priority=priority,
                )
            )

        return suggestions

    @staticmethod
    def _assign_priority(score: float) -> str:
        """점수에 따른 우선순위를 결정한다.

        - 0.3 미만: high
        - 0.3 이상 0.5 미만: medium
        - 0.5 이상: low
        """
        if score < 0.3:
            return "high"
        if score < 0.5:
            return "medium"
        return "low"
