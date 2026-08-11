"""M1 품질 검증 로직.

RAGAS 기반으로 생성된 테스트케이스의 품질을 자동 검증한다.
RAGASAdapter와 LLMCostTracker를 DI로 주입받아 사용한다.

사용 규칙:
    - ragas 직접 import 절대 금지 (fatal_implications #1)
    - RAGASAdapter를 통해서만 RAGAS 기능 사용
    - LLMCostTracker로 비용 추적 필수
    - 모든 예외는 DataGenerationError 계층 사용
"""

from __future__ import annotations

import asyncio
import time

import structlog

from core.adapters.ragas_adapter import RAGASAdapter
from core.exceptions import DataGenerationError
from core.middleware.cost_tracker import LLMCostTracker
from core.schemas.test_case import TestCase, ValidationStatus
from modules.m1.schemas import BenchmarkResult, ValidationResult


class M1Validator:
    """M1 품질 검증기.

    RAGAS 기반으로 TestCase 품질을 검증하고
    PASSED/FAILED 상태를 설정한다.

    Args:
        ragas_adapter: RAGAS 어댑터 인스턴스 (DI 주입)
        cost_tracker: LLM 비용 추적기 인스턴스 (DI 주입)
    """

    # faithfulness + answer_relevancy 평균이 이 값 이상이면 PASSED
    _VALIDATION_THRESHOLD = 0.5

    # RAGAS evaluate 호출당 추정 토큰 (메트릭당)
    _ESTIMATED_TOKENS_PER_VALIDATION = {"input": 500, "output": 200}

    def __init__(
        self,
        ragas_adapter: RAGASAdapter,
        cost_tracker: LLMCostTracker,
    ) -> None:
        """M1Validator를 초기화한다."""
        self._ragas_adapter = ragas_adapter
        self._cost_tracker = cost_tracker
        self._logger = structlog.get_logger(__name__)

    def _pre_validate(self, cases: list[TestCase]) -> tuple[list[TestCase], list[TestCase]]:
        """스키마 유효성 사전 검사.

        필수 필드가 비어있는 TestCase를 FAILED로 분류한다.

        Args:
            cases: 검사할 TestCase 리스트

        Returns:
            (유효한 TestCase 리스트, 유효하지 않은 TestCase 리스트)
        """
        valid: list[TestCase] = []
        invalid: list[TestCase] = []

        for tc in cases:
            query = tc.input.query.strip() if tc.input.query else ""
            response = tc.expected_output.response.strip() if tc.expected_output.response else ""

            if not query or not response:
                tc.validation_status = ValidationStatus.FAILED
                invalid.append(tc)
                self._logger.debug(
                    "pre_validate_failed",
                    testcase_id=str(tc.id),
                    reason="empty query or response",
                )
            else:
                valid.append(tc)

        return valid, invalid

    async def validate_test_cases(self, cases: list[TestCase]) -> ValidationResult:
        """TestCase 리스트의 품질을 검증한다.

        전체 흐름:
        1. 스키마 유효성 사전 검사
        2. 유효한 TestCase만 RAGAS에 전달
        3. 임계값 기반 PASSED/FAILED 판정
        4. LLM 비용 추적

        Args:
            cases: 검증할 TestCase 리스트

        Returns:
            ValidationResult
        """
        start_time = time.monotonic()

        # 빈 입력 처리
        if not cases:
            return ValidationResult(
                validated_cases=[],
                total=0,
                passed=0,
                failed=0,
                validation_time_seconds=0.0,
            )

        # Step 1: 사전 검사 — invalid case에 FAILED 상태를 설정하되 원래 순서 유지
        valid_cases, _invalid_cases = self._pre_validate(cases)

        # Step 2: 유효한 TestCase만 RAGAS에 전달
        estimated_cost = None
        ragas_time_sec = 0.0
        if valid_cases:
            try:
                metric_scores_list, _evaluate_time_ms = await asyncio.to_thread(
                    self._ragas_adapter.run_evaluation, valid_cases
                )
                # RAGAS evaluate() 구간 — m1.benchmark의 LLM 시간 차감에 사용한다
                ragas_time_sec = (_evaluate_time_ms or 0.0) / 1000.0
            except ValueError as e:
                raise DataGenerationError(
                    message=f"RAGAS 평가 결과 매핑 실패: {e}",
                    error_code="RAGAS_SCORE_MISMATCH",
                    details={"valid_cases_count": len(valid_cases), "original_error": str(e)},
                ) from e

            # Step 3: 임계값 기반 판정
            try:
                for tc, scores in zip(valid_cases, metric_scores_list, strict=True):
                    faith = scores.faithfulness or 0.0
                    relevancy = scores.answer_relevancy or 0.0
                    avg_score = (faith + relevancy) / 2.0

                    if avg_score >= self._VALIDATION_THRESHOLD:
                        tc.validation_status = ValidationStatus.PASSED
                    else:
                        tc.validation_status = ValidationStatus.FAILED
            except ValueError as e:
                raise DataGenerationError(
                    message=f"RAGAS 점수 개수와 유효 케이스 수 불일치: {e}",
                    error_code="RAGAS_SCORE_MISMATCH",
                    details={"valid_cases_count": len(valid_cases), "original_error": str(e)},
                ) from e

            # Step 4: LLM 비용 추적 — valid_cases가 있을 때만 추적
            num_metrics = 2  # 기본: faithfulness + answer_relevancy
            total_input_tokens = len(valid_cases) * num_metrics * self._ESTIMATED_TOKENS_PER_VALIDATION["input"]
            total_output_tokens = len(valid_cases) * num_metrics * self._ESTIMATED_TOKENS_PER_VALIDATION["output"]

            from core.config import get_settings

            cost_record = await self._cost_tracker.track_call(
                module="m1",
                operation="validate",
                provider="openai",
                model=get_settings().m1_llm_model or get_settings().default_llm_model,
                input_tokens=total_input_tokens,
                output_tokens=total_output_tokens,
            )

            if hasattr(cost_record, "estimated_cost_usd"):
                estimated_cost = cost_record.estimated_cost_usd

        elapsed = time.monotonic() - start_time

        # 결과 집계 — 원래 cases 순서를 보존 (이슈 1 수정)
        passed_count = sum(1 for tc in cases if tc.validation_status == ValidationStatus.PASSED)
        failed_count = sum(1 for tc in cases if tc.validation_status == ValidationStatus.FAILED)

        self._logger.info(
            "validate_test_cases_complete",
            total=len(cases),
            passed=passed_count,
            failed=failed_count,
            elapsed_seconds=round(elapsed, 3),
        )

        return ValidationResult(
            validated_cases=cases,
            total=len(cases),
            passed=passed_count,
            failed=failed_count,
            validation_time_seconds=round(elapsed, 3),
            estimated_cost_usd=estimated_cost,
            ragas_time_seconds=round(ragas_time_sec, 4),
        )

    async def benchmark_accuracy(
        self,
        cases: list[TestCase],
        gold_labels: list[ValidationStatus],
    ) -> BenchmarkResult:
        """벤치마크 정확도를 측정한다.

        시스템 판정 결과와 골드 레이블을 비교하여
        Precision/Recall/F1을 계산한다.

        Args:
            cases: 검증 대상 TestCase 리스트
            gold_labels: 전문가가 부여한 정답 레이블 리스트

        Returns:
            BenchmarkResult

        Raises:
            ValueError: cases와 gold_labels의 길이가 다를 때
        """
        if len(cases) != len(gold_labels):
            raise ValueError(f"cases({len(cases)})와 gold_labels({len(gold_labels)})의 " f"길이가 일치하지 않습니다")

        # 시스템 판정 수행
        validation_result = await self.validate_test_cases(cases)

        # 시스템 판정 결과 추출
        predicted_labels = [tc.validation_status for tc in validation_result.validated_cases]

        # Confusion matrix 계산
        tp = fp = tn = fn = 0
        for predicted, gold in zip(predicted_labels, gold_labels, strict=True):
            is_predicted_passed = predicted == ValidationStatus.PASSED
            is_gold_passed = gold == ValidationStatus.PASSED

            if is_predicted_passed and is_gold_passed:
                tp += 1
            elif is_predicted_passed and not is_gold_passed:
                fp += 1
            elif not is_predicted_passed and not is_gold_passed:
                tn += 1
            else:  # not predicted_passed and gold_passed
                fn += 1

        # Precision, Recall, F1 계산
        precision = tp / (tp + fp) if (tp + fp) > 0 else 0.0
        recall = tp / (tp + fn) if (tp + fn) > 0 else 0.0
        f1 = 2 * precision * recall / (precision + recall) if (precision + recall) > 0 else 0.0

        meets_nfr = f1 >= 0.9

        self._logger.info(
            "benchmark_accuracy_complete",
            total=len(cases),
            precision=round(precision, 4),
            recall=round(recall, 4),
            f1=round(f1, 4),
            meets_nfr=meets_nfr,
        )

        return BenchmarkResult(
            precision=round(precision, 6),
            recall=round(recall, 6),
            f1=round(f1, 6),
            meets_nfr=meets_nfr,
            total=len(cases),
            true_positive=tp,
            false_positive=fp,
            true_negative=tn,
            false_negative=fn,
            predicted_labels=[pl.value for pl in predicted_labels],
            ragas_time_seconds=validation_result.ragas_time_seconds,
        )
