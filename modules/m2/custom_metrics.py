"""RAGAS 미지원 커스텀 메트릭 계산기.

Context F1과 NDCG를 자체 구현한다.
모든 메서드는 stateless이므로 @staticmethod로 구현한다.

sklearn은 수학적 유틸리티 라이브러리이며,
fatal_implications에 명시된 외부 라이브러리(AutoRAG, RAGAS, Promptfoo, boto3)가 아니다.
따라서 modules/m2/에서 직접 import하는 것이 허용된다 (architecture.md 참조).

사용 규칙:
    - AutoRAG, RAGAS, Promptfoo, boto3 직접 import 금지 (ADR-005)
    - sklearn, numpy는 수학적 유틸리티이므로 직접 import 허용
    - 예외는 EvaluationError(ARFBaseError 하위)로 변환
"""

from __future__ import annotations

import numpy as np
from sklearn.metrics import ndcg_score as sklearn_ndcg_score

from core.exceptions import EvaluationError
from core.schemas.evaluation_result import MetricScores
from core.schemas.test_case import TestCase


class CustomMetrics:
    """RAGAS 미지원 커스텀 메트릭 계산기.

    Context F1과 NDCG를 자체 구현한다.
    모든 메서드는 stateless이므로 @staticmethod로 구현한다.
    """

    IMPLEMENTED_CUSTOM_METRICS: set[str] = {"context_f1", "ndcg"}

    @staticmethod
    def compute_context_f1(
        precision: float | None,
        recall: float | None,
    ) -> float | None:
        """Context Precision과 Recall로부터 F1을 계산한다.

        F1 = 2 * P * R / (P + R)

        Args:
            precision: Context Precision (0.0~1.0) 또는 None.
            recall: Context Recall (0.0~1.0) 또는 None.

        Returns:
            F1 점수 (0.0~1.0), 또는 None (계산 불가).
        """
        if precision is None or recall is None:
            return None
        if precision + recall == 0:
            return 0.0
        f1 = 2 * precision * recall / (precision + recall)
        # 부동소수점 오차 방어적 클램핑
        return min(1.0, max(0.0, f1))

    @staticmethod
    def compute_ndcg(test_case: TestCase) -> float | None:
        """단일 TestCase의 NDCG를 계산한다.

        context(검색된 문서 텍스트)와 retrieval_gt(정답 문서 ID)를
        부분 문자열 포함 매칭으로 근사적으로 비교하여 관련도 벡터를 생성한 뒤,
        sklearn.metrics.ndcg_score로 NDCG를 계산한다.

        한계점: 부분 문자열 매칭은 문서 내용에 문서 ID가 포함되어 있을 때만
        정확하게 동작한다. 향후 TestCase 스키마에 document_ids 필드가 추가되면
        정확한 매칭으로 개선 가능하다.

        Args:
            test_case: NDCG를 계산할 TestCase.

        Returns:
            NDCG 점수 (0.0~1.0), 또는 None (retrieval_gt가 비어 계산 불가).
        """
        retrieval_gt = test_case.expected_output.retrieval_gt
        context = test_case.input.context

        # retrieval_gt가 비어 있으면 계산 불가
        if not retrieval_gt:
            return None

        # context가 비어 있으면 검색 결과 없음 = 최악 점수
        if not context:
            return 0.0

        # 관련도 벡터 생성: 각 context에 대해 retrieval_gt의 어떤 항목이든
        # 부분 문자열로 포함되면 관련도 1.0, 아니면 0.0
        y_true = []
        for ctx in context:
            matched = any(gt_id in ctx for gt_id in retrieval_gt)
            y_true.append(1.0 if matched else 0.0)

        # 모든 y_true가 0이면 ideal DCG = 0 → division by zero 방어
        if sum(y_true) == 0:
            return 0.0

        # 문서가 1개뿐이면 sklearn ndcg_score가 에러를 발생시키므로
        # 직접 계산: 매칭되면 1.0 (이미 위에서 sum==0 체크됨)
        if len(context) == 1:
            return 1.0 if y_true[0] == 1.0 else 0.0

        # 순위 점수: 첫 번째 context가 가장 높은 점수
        n = len(context)
        y_score = [float(n - i) for i in range(n)]

        y_true_2d = np.array([y_true])
        y_score_2d = np.array([y_score])

        try:
            score = sklearn_ndcg_score(y_true_2d, y_score_2d)
        except Exception as e:
            raise EvaluationError(
                message=f"NDCG 계산 실패: {e}",
                error_code="NDCG_CALCULATION_FAILED",
                details={"original_error": str(e)},
            ) from e

        return float(score)

    @staticmethod
    def compute_all(
        test_cases: list[TestCase],
        ragas_scores: list[MetricScores],
    ) -> list[MetricScores]:
        """TestCase 리스트에 대해 커스텀 메트릭을 계산하고
        기존 MetricScores에 병합하여 반환한다.

        Args:
            test_cases: TestCase 리스트.
            ragas_scores: RAGAS 평가 결과 MetricScores 리스트.

        Returns:
            커스텀 메트릭이 병합된 MetricScores 리스트.

        Raises:
            EvaluationError: test_cases와 ragas_scores 길이 불일치.
        """
        if len(test_cases) != len(ragas_scores):
            raise EvaluationError(
                message=(
                    f"test_cases({len(test_cases)})와 "
                    f"ragas_scores({len(ragas_scores)}) 길이가 다릅니다."
                ),
                error_code="CUSTOM_METRIC_INPUT_MISMATCH",
                details={
                    "test_cases_len": len(test_cases),
                    "ragas_scores_len": len(ragas_scores),
                },
            )

        result: list[MetricScores] = []
        for test_case, ragas_score in zip(test_cases, ragas_scores, strict=True):
            context_f1 = CustomMetrics.compute_context_f1(
                ragas_score.context_precision,
                ragas_score.context_recall,
            )
            ndcg = CustomMetrics.compute_ndcg(test_case)
            updated = ragas_score.model_copy(
                update={
                    "context_f1": context_f1,
                    "ndcg": ndcg,
                }
            )
            result.append(updated)

        return result

    @staticmethod
    def benchmark_accuracy(
        gold_scores: list[MetricScores],
        computed_scores: list[MetricScores],
        metric_names: list[str],
    ) -> dict[str, float | None]:
        """골드 스탠다드 대비 계산 오차를 측정한다.

        각 메트릭별로 Mean Absolute Error(MAE)를 계산한다.
        결정적 계산의 경우 MAE = 0이 기대된다.

        Args:
            gold_scores: 정답 MetricScores 리스트.
            computed_scores: 계산된 MetricScores 리스트.
            metric_names: 비교할 메트릭 이름 목록.

        Returns:
            {"context_f1_mae": 0.0, "ndcg_mae": 0.0, ...} 형태의 오차 딕셔너리.
            유효 쌍이 없는 메트릭은 해당 키의 값이 None.

        Raises:
            ValueError: gold와 computed 길이 불일치 시.
        """
        if len(gold_scores) != len(computed_scores):
            raise ValueError(
                f"gold_scores({len(gold_scores)})와 "
                f"computed_scores({len(computed_scores)}) 길이가 다릅니다."
            )

        # 메트릭 이름이 MetricScores의 유효한 필드인지 검증
        valid_fields = set(MetricScores.model_fields.keys())
        for name in metric_names:
            if name not in valid_fields:
                raise ValueError(
                    f"'{name}'은(는) MetricScores의 유효한 필드가 아닙니다. "
                    f"유효한 필드: {sorted(valid_fields)}"
                )

        result: dict[str, float | None] = {}
        for metric_name in metric_names:
            errors: list[float] = []
            for gold, computed in zip(gold_scores, computed_scores, strict=True):
                gold_val = getattr(gold, metric_name, None)
                computed_val = getattr(computed, metric_name, None)
                if gold_val is not None and computed_val is not None:
                    errors.append(abs(gold_val - computed_val))

            if errors:
                result[f"{metric_name}_mae"] = sum(errors) / len(errors)
            else:
                result[f"{metric_name}_mae"] = None

        return result
