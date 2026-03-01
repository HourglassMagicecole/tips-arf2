# Story 3.3: 커스텀 메트릭 구현 (Context F1, NDCG)

Status: done

## Story

As a QA 엔지니어,
I want RAGAS가 미지원하는 Context F1과 NDCG 메트릭도 계산할 수 있기를,
So that RAG 검색 성능을 더 다양한 관점에서 평가할 수 있다.

## 커버하는 요구사항

| FR ID | 설명 | 우선순위 |
|-------|------|---------|
| FR-M2-005 (부분) | RAG 검색 성능 평가 — Context F1, NDCG | P0 |
| 보류사항 #7 | NFR-P04 벤치마크 방법 (골드 스탠다드 데이터셋 비교) | P0 |

---

## Acceptance Criteria (BDD)

### AC-1: Context F1 계산

**Given** RAGAS가 Context F1을 지원하지 않을 때
**When** `modules/m2/custom_metrics.py`에서 Context F1을 구현하면
**Then** Context F1이 Context Precision과 Context Recall을 기반으로 계산된다
**And** F1 = 2 * Precision * Recall / (Precision + Recall) 공식이 적용된다
**And** Precision 또는 Recall이 None이면 F1도 None을 반환한다
**And** Precision과 Recall이 모두 0이면 F1은 0.0을 반환한다 (zero-division 방어)
**And** 결과가 0~1 사이의 정규화된 점수로 반환된다

### AC-2: NDCG 계산

**Given** RAGAS가 NDCG를 지원하지 않을 때
**When** `modules/m2/custom_metrics.py`에서 NDCG를 구현하면
**Then** `sklearn.metrics.ndcg_score`를 활용하여 검색 결과 순위 기반 NDCG가 계산된다
**And** TestCase의 `input.context`(검색된 문서 텍스트)와 `expected_output.retrieval_gt`(정답 문서 ID)를 부분 문자열 포함 매칭으로 근사적으로 비교하여 관련도 벡터를 생성한다
**And** context↔retrieval_gt 직접 매칭 한계가 Dev Notes에 명시된다
**And** 결과가 0~1 사이의 정규화된 점수로 반환된다
**And** retrieval_gt가 비어 있으면 NDCG는 None을 반환한다 (계산 불가)
**And** context가 비어 있으면 NDCG는 0.0을 반환한다 (검색 결과 없음)

### AC-3: 벤치마크 정확도 측정

**Given** 평가 정확도를 측정해야 할 때
**When** 벤치마크 데이터셋(골드 스탠다드)을 사용하여 정확도를 측정하면
**Then** NFR-P04 기준(Loss <= 0.1)을 만족하는지 확인할 수 있다
**And** Context F1은 결정적(deterministic) 계산이므로 Loss = 0이다
**And** NDCG도 결정적(deterministic) 계산이므로 Loss = 0이다
**And** 벤치마크 유틸리티 함수가 예상값(골드)과 실제 계산값을 비교하여 오차를 측정한다

> **설계 결정**: Context F1과 NDCG는 모두 결정적(deterministic) 계산이다. LLM 기반 메트릭과 달리 동일 입력에 대해 항상 동일 출력을 반환한다. 따라서 NFR-P04 "Loss <= 0.1" 기준은 자동으로 만족된다 (Loss = 0). 벤치마크 테스트는 이를 명시적으로 검증하는 역할을 한다.

### AC-4: M2Evaluator 통합 (커스텀 메트릭 활성화)

**Given** Story 3.2에서 source="custom"인 메트릭이 METRIC_NOT_IMPLEMENTED로 거부되었을 때
**When** 커스텀 메트릭이 구현 완료되면
**Then** M2Evaluator.validate_metric_selection()에서 source="custom"인 메트릭도 실행 가능해진다
**And** M2Evaluator.run_evaluation()에서 NDCG는 독립 실행 가능하고, context_f1은 내부적으로 RAGAS precision/recall을 자동 요청하여 실행된다
**And** 혼합 실행 시 (예: ["context_precision", "context_recall", "context_f1", "ndcg"]) RAGAS 메트릭은 RAGASAdapter로, 커스텀 메트릭은 custom_metrics 모듈로 분기된다
**And** EvaluationResponse.metric_scores에 커스텀 메트릭 점수가 포함된다

---

## Tasks / Subtasks

### [x] Task 1: CustomMetrics 클래스 구현 (AC: #1, #2)

**파일**: `modules/m2/custom_metrics.py` (신규 생성)

**클래스 구조:**
```python
import numpy as np
from sklearn.metrics import ndcg_score as sklearn_ndcg_score

from core.schemas.evaluation_result import MetricScores
from core.schemas.test_case import TestCase


class CustomMetrics:
    """RAGAS 미지원 커스텀 메트릭 계산기.

    Context F1과 NDCG를 자체 구현한다.
    모든 메서드는 stateless이므로 @staticmethod로 구현한다.
    """

    @staticmethod
    def compute_context_f1(
        precision: float | None,
        recall: float | None,
    ) -> float | None:
        """Context Precision과 Recall로부터 F1을 계산한다."""
        ...

    @staticmethod
    def compute_ndcg(test_case: TestCase) -> float | None:
        """단일 TestCase의 NDCG를 계산한다."""
        ...

    @staticmethod
    def compute_all(
        test_cases: list[TestCase],
        ragas_scores: list[MetricScores],
    ) -> list[MetricScores]:
        """TestCase 리스트에 대해 커스텀 메트릭을 계산하고
        기존 MetricScores에 병합하여 반환한다."""
        ...
```

**1.1 compute_context_f1(precision, recall) -> float | None**

구현 절차:
1. precision 또는 recall이 None이면 → None 반환 (계산 불가)
2. precision + recall == 0이면 → 0.0 반환 (zero-division 방어)
3. F1 = 2 * precision * recall / (precision + recall) 계산
4. 결과를 0.0~1.0 범위로 클램핑 (min(1.0, max(0.0, f1)))
5. 반환

> **참고**: Context Precision과 Recall 자체가 0~1 범위이므로 F1도 자연스럽게 0~1 범위.
> 클램핑은 부동소수점 오차에 대한 방어적 처리이다.

**1.2 compute_ndcg(test_case) -> float | None**

구현 절차:
1. `test_case.expected_output.retrieval_gt`가 비어 있으면 → None 반환 (정답 문서 없어 계산 불가)
2. `test_case.input.context`가 비어 있으면 → 0.0 반환 (검색 결과 없음 = 최악 점수)
3. 관련도 벡터 생성:
   - `retrieval_gt` = 정답 문서 ID 집합
   - `context` = 검색된 문서 리스트 (순서가 곧 순위)
   - 각 검색 문서에 대해: 정답 문서에 포함되면 1.0, 아니면 0.0 → `y_true` 벡터
   - 예측 점수: 순위 역순으로 점수 부여 → `y_score` 벡터 (첫 번째 문서가 가장 높은 점수)
4. `sklearn.metrics.ndcg_score` 호출:
   ```python
   y_true_2d = np.array([y_true])  # shape: (1, n_docs)
   y_score_2d = np.array([y_score])  # shape: (1, n_docs)
   score = sklearn_ndcg_score(y_true_2d, y_score_2d)
   ```
5. ndcg_score 반환값은 이미 0~1 범위이므로 그대로 반환

> **sklearn.metrics.ndcg_score API 참조:**
> - `ndcg_score(y_true, y_score, *, k=None, sample_weight=None, ignore_ties=False)`
> - y_true: shape (n_samples, n_labels) — 실제 관련도 점수
> - y_score: shape (n_samples, n_labels) — 예측 점수 (순위 결정용)
> - 반환값: 0~1 사이의 NDCG 점수

> **NDCG 구현 알고리즘 (부분 문자열 포함 매칭 방식):**
>
> 현재 TestCase 스키마에서 context는 문서 **내용**(텍스트)이고, retrieval_gt는 문서 **ID** 리스트이다.
> 이 두 가지는 직접 1:1 매칭이 불가능하므로, 부분 문자열 포함 여부로 근사한다.
>
> 1. `retrieval_gt`가 비어있으면 → None 반환 (정답 문서 없어 계산 불가)
> 2. `context`가 비어있으면 → 0.0 반환 (검색 결과 없음 = 최악 점수)
> 3. 각 `context[i]`에 대해 `retrieval_gt`의 어떤 항목이든 부분 문자열로 포함되면 관련도 1.0, 아니면 0.0 → `y_true` 벡터 생성
> 4. 순위 점수: 첫 번째 context가 가장 높은 점수 → `y_score` 벡터 생성 (예: [n, n-1, ..., 1])
> 5. `sklearn.metrics.ndcg_score(y_true_2d, y_score_2d)` 호출
> 6. 모든 `y_true`가 0이면 `ndcg_score`에서 ideal DCG = 0 → division by zero 발생 가능 → 0.0 반환으로 방어
>
> **한계점**: 부분 문자열 매칭은 문서 내용에 문서 ID가 포함되어 있을 때만 정확하게 동작한다.
> 향후 TestCase 스키마에 `document_ids` 필드가 추가되면 정확한 매칭으로 개선 가능하다.

**1.3 compute_all(test_cases, ragas_scores) -> list[MetricScores]**

구현 절차:
1. `test_cases`와 `ragas_scores`의 길이가 동일한지 검증 (불일치 시 EvaluationError)
2. 각 (test_case, ragas_score) 쌍에 대해:
   a. `compute_context_f1(ragas_score.context_precision, ragas_score.context_recall)` → context_f1
   b. `compute_ndcg(test_case)` → ndcg
   c. 기존 `ragas_score`를 복사하고 context_f1, ndcg를 병합하여 새 MetricScores 생성:
      ```python
      updated = ragas_score.model_copy(update={
          "context_f1": context_f1,
          "ndcg": ndcg,
      })
      ```
3. 업데이트된 MetricScores 리스트 반환

### [x] Task 2: M2Evaluator 커스텀 메트릭 통합 (AC: #4)

**파일**: `modules/m2/evaluator.py` (수정)

**2.1 validate_metric_selection 수정 — 이름 기반 검증**

source 기반 허용이 아닌, **이름 기반**으로 구현 완료된 커스텀 메트릭만 허용한다.
이렇게 해야 미구현 custom 메트릭이 잘못 통과되는 것을 방지할 수 있다.

먼저 CustomMetrics 클래스에 구현 완료된 메트릭 이름 상수를 정의한다:

```python
# modules/m2/custom_metrics.py
class CustomMetrics:
    IMPLEMENTED_CUSTOM_METRICS: set[str] = {"context_f1", "ndcg"}
    ...
```

그리고 validate_metric_selection의 검증 로직을 변경한다:

```python
# 변경 전 (Story 3.2)
if metric.source not in ("ragas",):
    raise EvaluationError(...)

# 변경 후 (Story 3.3) — 이름 기반 검증
from modules.m2.custom_metrics import CustomMetrics

if metric.source == "ragas":
    pass  # RAGAS 메트릭은 기존 로직 유지
elif metric.source == "custom" and metric.name in CustomMetrics.IMPLEMENTED_CUSTOM_METRICS:
    pass  # 구현 완료된 커스텀 메트릭만 허용
else:
    raise EvaluationError(
        message=f"아직 구현되지 않은 메트릭입니다: {name} (source={metric.source})",
        error_code="METRIC_NOT_IMPLEMENTED",
        details={"metric_name": name, "source": metric.source},
    )
```

**2.2 run_evaluation 수정**

커스텀 메트릭 분기 로직 추가. RAGAS 메트릭과 커스텀 메트릭을 분리하여 각각 실행한 후 결과를 병합한다.

```python
async def run_evaluation(self, suite_id: UUID, metric_names: list[str]) -> EvaluationResponse:
    # ... 기존 검증, TestSuite 로딩 동일 ...

    # 메트릭 분류
    ragas_metrics = [m for m in validated_metrics if self._get_metric_source(m) == "ragas"]
    custom_metrics = [m for m in validated_metrics if self._get_metric_source(m) == "custom"]

    # context_f1 의존성 해결: context_f1이 커스텀 메트릭에 포함되면
    # RAGAS에 context_precision, context_recall을 자동으로 추가 요청한다
    if "context_f1" in [m for m in validated_metrics if self._get_metric_source(m) == "custom"]:
        for dep in ["context_precision", "context_recall"]:
            if dep not in ragas_metrics:
                ragas_metrics.append(dep)

    # RAGAS 평가 (RAGAS 메트릭이 있을 때만)
    if ragas_metrics:
        # ... 기존 RAGAS 호출 로직 ...
        per_case_scores = self._ragas_adapter.run_evaluation(test_suite.test_cases, ragas_metrics)
    else:
        # 커스텀 메트릭만 요청되었고 context_f1도 없는 경우 (예: ndcg만), 빈 MetricScores 리스트 생성
        per_case_scores = [MetricScores() for _ in test_suite.test_cases]

    # 커스텀 메트릭 계산 (커스텀 메트릭이 있을 때만)
    if custom_metrics:
        per_case_scores = CustomMetrics.compute_all(test_suite.test_cases, per_case_scores)

    # ... 나머지 (aggregate, response 생성) 동일 ...
```

**2.3 _get_metric_source 헬퍼 추가**

```python
@staticmethod
def _get_metric_source(metric_name: str) -> str:
    """메트릭 이름으로 source를 조회한다."""
    known = {m.name: m.source for m in AVAILABLE_METRICS}
    return known.get(metric_name, "unknown")
```

**2.4 _aggregate_scores 수정**

기존 _aggregate_scores 메서드에서 context_f1과 ndcg도 집계되도록 확인:
- 현재 구현은 `metric_names`에 포함된 이름만 집계하므로, `validated_metrics`에 "context_f1", "ndcg"가 포함되면 자동으로 집계됨
- 추가 변경 불필요 (기존 로직이 이미 범용적)

### [x] Task 3: 벤치마크 유틸리티 (AC: #3)

**파일**: `modules/m2/custom_metrics.py` (Task 1 파일에 추가)

```python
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
    ...
```

구현 절차:
1. gold_scores와 computed_scores 길이 동일 검증
2. 각 metric_name에 대해:
   a. gold와 computed에서 해당 필드 값 추출
   b. 둘 다 None이 아닌 쌍만 필터링
   c. MAE = sum(|gold - computed|) / n 계산
   d. 유효 쌍이 없으면 None (비교 불가)
3. `{"{metric_name}_mae": mae_value}` 딕셔너리 반환

### [x] Task 4: 의존성 추가 (AC: #2)

**파일**: `requirements.txt` (수정)

```
scikit-learn>=1.4.0
```

> **설계 결정**: sklearn은 수학적 유틸리티 라이브러리이며, fatal_implications에 명시된
> 외부 라이브러리(AutoRAG, RAGAS, Promptfoo, boto3)가 아니다.
> NDCG는 순위 기반 검색 메트릭의 표준 구현이므로 자체 구현보다 sklearn 사용이 적절하다.
> 아키텍처 문서(architecture.md)에서도 "sklearn.metrics.ndcg_score"를 명시적으로 언급한다.
> 따라서 `modules/m2/custom_metrics.py`에서 직접 import하는 것이 허용된다.

**pyproject.toml** (수정 — dependencies 섹션에 추가)

### [x] Task 5: DI 배선 + 스키마 검증 테스트 (AC: #1, #2, #4)

**파일**: `tests/unit/modules/test_m2_custom_metrics.py` (신규 생성)

**5.1 CustomMetrics 인스턴스 테스트:**
- `test_custom_metrics_has_required_methods`: compute_context_f1, compute_ndcg, compute_all, benchmark_accuracy 존재

**5.2 compute_context_f1 테스트:**
- `test_context_f1_normal`: precision=0.8, recall=0.6 → F1 ≈ 0.6857
- `test_context_f1_perfect`: precision=1.0, recall=1.0 → F1 = 1.0
- `test_context_f1_zero`: precision=0.0, recall=0.0 → F1 = 0.0 (zero-division 방어)
- `test_context_f1_precision_none`: precision=None → F1 = None
- `test_context_f1_recall_none`: recall=None → F1 = None
- `test_context_f1_both_none`: precision=None, recall=None → F1 = None
- `test_context_f1_one_zero`: precision=1.0, recall=0.0 → F1 = 0.0
- `test_context_f1_range`: 다양한 입력에 대해 결과가 0.0~1.0 범위 확인

**5.3 compute_ndcg 테스트:**
- `test_ndcg_perfect_ranking`: context에 모든 정답 문서가 상위에 위치 → NDCG 높은 값
- `test_ndcg_worst_ranking`: context에 정답 문서가 하위에 위치 → NDCG 낮은 값
- `test_ndcg_no_match`: context에 정답 문서 없음 → NDCG = 0.0
- `test_ndcg_empty_retrieval_gt`: retrieval_gt 비어 있음 → None
- `test_ndcg_empty_context`: context 비어 있음 → 0.0
- `test_ndcg_single_document`: context 1개, 정답 1개 매칭 → 1.0
- `test_ndcg_range`: 결과가 0.0~1.0 범위 확인

**5.4 compute_all 테스트:**
- `test_compute_all_merges_scores`: RAGAS 점수에 context_f1, ndcg가 병합
- `test_compute_all_preserves_ragas`: 기존 RAGAS 메트릭 값이 변경되지 않음
- `test_compute_all_length_mismatch`: test_cases와 ragas_scores 길이 불일치 → 에러
- `test_compute_all_empty`: 빈 리스트 → 빈 리스트

### [x] Task 6: 단위 테스트 — M2Evaluator 커스텀 메트릭 통합 (AC: #4)

**파일**: `tests/unit/modules/test_m2_evaluator.py` (기존 파일에 추가)

**Mock 규칙 (AI-P2 적용):**
```python
from unittest.mock import AsyncMock, create_autospec, patch
from sqlalchemy.ext.asyncio import AsyncSession
from core.adapters.ragas_adapter import RAGASAdapter
from core.adapters.storage_adapter import StorageAdapter
from core.middleware.cost_tracker import LLMCostTracker

mock_ragas = create_autospec(RAGASAdapter, instance=True)
mock_storage = create_autospec(StorageAdapter, instance=True)
mock_session = AsyncMock(spec=AsyncSession)
mock_cost_tracker = create_autospec(LLMCostTracker, instance=True)
```

**6.1 validate_metric_selection 커스텀 메트릭 테스트:**
- `test_validate_custom_metric_context_f1_allowed`: ["context_f1"] → 성공 (더 이상 METRIC_NOT_IMPLEMENTED 아님)
- `test_validate_custom_metric_ndcg_allowed`: ["ndcg"] → 성공
- `test_validate_mixed_ragas_and_custom`: ["context_precision", "context_f1"] → 성공
- `test_validate_promptfoo_still_blocked`: ["security_redteam"] → EvaluationError(METRIC_NOT_IMPLEMENTED) 유지

**6.2 run_evaluation 커스텀 메트릭 테스트:**
- `test_run_evaluation_custom_only_ndcg`:
  - metric_names = ["ndcg"]
  - RAGAS 호출이 발생하지 않음 (ragas_adapter.run_evaluation 호출 안 됨)
  - CustomMetrics.compute_all이 호출됨
  - 결과: ndcg 값이 반환됨

- `test_run_evaluation_custom_only_context_f1`:
  - metric_names = ["context_f1"]
  - context_f1은 내부적으로 RAGAS에 precision/recall을 자동 요청하므로 ragas_adapter.run_evaluation이 호출됨
  - CustomMetrics.compute_all이 RAGAS 결과 위에 호출됨
  - 결과: context_f1 값이 반환됨

- `test_run_evaluation_mixed_ragas_custom`:
  - metric_names = ["context_precision", "context_recall", "context_f1", "ndcg"]
  - RAGAS가 context_precision, context_recall만으로 호출됨
  - CustomMetrics.compute_all이 RAGAS 결과 위에 호출됨
  - 결과: 4개 메트릭 모두 반환됨

- `test_run_evaluation_custom_context_f1_uses_ragas_scores`:
  - metric_names = ["context_precision", "context_recall", "context_f1"]
  - RAGAS 결과의 precision=0.8, recall=0.6 → context_f1 ≈ 0.6857 확인

### [x] Task 7: 벤치마크 테스트 (AC: #3)

**파일**: `tests/unit/modules/test_m2_custom_metrics.py` (Task 5 파일에 추가)

- `test_benchmark_context_f1_deterministic`:
  - 알려진 precision, recall 값으로 gold MetricScores 생성
  - 같은 입력으로 compute_context_f1 실행 → computed MetricScores
  - benchmark_accuracy 호출 → context_f1_mae = 0.0

- `test_benchmark_ndcg_deterministic`:
  - 알려진 context, retrieval_gt를 가진 TestCase로 gold MetricScores 생성
  - 같은 입력으로 compute_ndcg 실행 → computed MetricScores
  - benchmark_accuracy 호출 → ndcg_mae = 0.0

- `test_benchmark_nfr_p04_satisfaction`:
  - 여러 TestCase에 대해 벤치마크 실행
  - 모든 메트릭의 MAE가 0.1 이하인지 (NFR-P04 기준) 확인 → 결정적 계산이므로 항상 0.0

### [x] Task 8: 통합 테스트 — 커스텀 메트릭 API (AC: #4)

**파일**: `tests/integration/test_api_m2.py` (기존 파일에 추가)

- `test_evaluate_custom_metrics_only`:
  - POST /api/v1/m2/evaluate (metric_names=["context_f1", "ndcg"])
  - Mock: storage → 유효 TestSuite, session → TestSuiteRecord
  - RAGAS adapter가 호출되지 않음 확인
  - 응답: 200, data.metric_scores에 context_f1, ndcg 포함

- `test_evaluate_mixed_metrics`:
  - POST /api/v1/m2/evaluate (metric_names=["context_precision", "context_f1"])
  - Mock: RAGAS → context_precision=0.8, context_recall=0.7 반환
  - 응답: 200, data.metric_scores에 context_precision=0.8, context_f1 계산값 포함

- `test_evaluate_custom_metric_context_f1_accepted`:
  - POST /api/v1/m2/evaluate (metric_names=["context_f1"])
  - 이전에 METRIC_NOT_IMPLEMENTED이었으나 이제 200 성공

### [x] Task 9: 품질 검사 실행 (전체)

```bash
black .
ruff check .
pytest --cov=app --cov=core --cov=modules --cov-report=term-missing
```

- 린트 에러 0건 확인
- 기존 테스트 회귀 없음 확인 (특히 Story 3.2 M2Evaluator 테스트)
- 전체 커버리지 80% 이상 유지
- custom_metrics.py 커버리지 확인
- evaluator.py 수정 부분 커버리지 확인

---

## Dev Notes

### Architecture Compliance

#### 어댑터 패턴 준수 (ADR-005, fatal_implications #1)

- `modules/m2/custom_metrics.py`에서 AutoRAG, RAGAS, Promptfoo, boto3를 **직접 import하지 않는다**
- **sklearn은 어댑터 패턴 적용 대상이 아니다**:
  - fatal_implications에 명시된 외부 라이브러리는 AutoRAG, RAGAS, Promptfoo, boto3 4가지
  - sklearn은 수학적 유틸리티 라이브러리이며, 비즈니스 로직과 데이터 형식 변환이 필요 없음
  - 아키텍처 문서(architecture.md)에서 "sklearn.metrics.ndcg_score"를 `modules/m2/custom_metrics.py`에서 사용하도록 설계
  - project-context.md 디렉토리 구조에서도 `modules/m2/custom_metrics.py`가 "NDCG, Context F1 자체 구현"으로 명시
- 따라서 `from sklearn.metrics import ndcg_score`를 `modules/m2/custom_metrics.py`에서 직접 import하는 것이 허용됨

> **단, numpy도 직접 import가 허용된다**: ndcg_score의 입력이 ndarray를 요구하므로,
> `import numpy as np`가 필요하다. numpy 역시 수학적 유틸리티이며 fatal_implications 대상이 아니다.

#### 예외 처리 (ADR-008)

- `CustomMetrics`의 정적 메서드들은 입력 유효성 검증 실패 시 `EvaluationError`를 raise
- compute_all에서 test_cases와 ragas_scores 길이 불일치 → `EvaluationError(error_code="CUSTOM_METRIC_INPUT_MISMATCH")`
- sklearn ndcg_score 호출 실패 → `EvaluationError(error_code="NDCG_CALCULATION_FAILED")`

#### 의존성 방향 (ADR-001)

- `modules/m2/custom_metrics.py` → `core/schemas/evaluation_result.py`, `core/schemas/test_case.py`, `core/exceptions.py`
- `modules/m2/evaluator.py` → `modules/m2/custom_metrics.py` (같은 모듈 내 import 허용)
- `modules/m2/`에서 `modules/m1/`을 import하지 않는다

#### Pydantic v2 스키마 (ADR-002)

- MetricScores 기존 필드(`context_f1: float | None`, `ndcg: float | None`)를 활용
- 새 스키마 추가 없음. 기존 MetricScores의 `model_copy(update=...)` 메서드로 값 병합
- 이미 `core/schemas/evaluation_result.py`에 context_f1, ndcg 필드가 `Field(default=None, ge=0.0, le=1.0)`으로 정의됨

### Existing Code References

#### MetricScores (core/schemas/evaluation_result.py) — 이미 필드 존재

```python
class MetricScores(BaseModel):
    context_precision: float | None = Field(default=None, ge=0.0, le=1.0)
    context_recall: float | None = Field(default=None, ge=0.0, le=1.0)
    context_f1: float | None = Field(default=None, ge=0.0, le=1.0)  # 이 Story에서 활성화
    ndcg: float | None = Field(default=None, ge=0.0, le=1.0)  # 이 Story에서 활성화
    answer_relevancy: float | None = Field(default=None, ge=0.0, le=1.0)
    faithfulness: float | None = Field(default=None, ge=0.0, le=1.0)
```

#### M2Evaluator (modules/m2/evaluator.py) — 수정 대상

현재 `validate_metric_selection`에서 source="custom"을 거부하는 조건:
```python
if metric.source not in ("ragas",):
    raise EvaluationError(
        message=f"아직 구현되지 않은 메트릭입니다: {name} (source={metric.source})",
        error_code="METRIC_NOT_IMPLEMENTED",
        details={"metric_name": name, "source": metric.source},
    )
```
→ 이름 기반 검증으로 변경 (Task 2.1 참조: source="custom"이면 CustomMetrics.IMPLEMENTED_CUSTOM_METRICS에 있는지 확인)

#### AVAILABLE_METRICS (modules/m2/schemas.py) — 변경 없음

context_f1과 ndcg 메트릭이 이미 source="custom"으로 정의됨:
```python
AvailableMetric(name="context_f1", ..., source="custom", ...),
AvailableMetric(name="ndcg", ..., source="custom", ...),
```

#### RAGASAdapter (core/adapters/ragas_adapter.py) — 변경 없음

- RAGAS 4개 메트릭만 처리. context_f1, ndcg는 RAGAS에서 처리하지 않음
- `dataset_to_metric_scores`에서 이미 `context_f1=None, ndcg=None`을 설정
- 커스텀 메트릭은 M2Evaluator 레벨에서 RAGAS 결과 위에 덮어쓰기

#### TestCase (core/schemas/test_case.py) — NDCG 입력 참조

```python
class TestCaseInput(BaseModel):
    query: str = Field(..., min_length=1)
    context: list[str] = Field(default_factory=list)  # 검색된 문서 텍스트 목록

class TestCaseExpectedOutput(BaseModel):
    response: str = Field(...)
    retrieval_gt: list[str] = Field(default_factory=list)  # 정답 문서 ID 목록
```

> **NDCG 구현 시 핵심 주의사항**:
> `context`는 문서 텍스트 리스트이고, `retrieval_gt`는 문서 ID 리스트이다.
> 직접적인 1:1 매칭이 불가능하므로, 부분 문자열 포함 여부로 근사해야 한다.
> 이 한계는 Dev Notes에 명시하고, 향후 스키마 개선 시 정확한 매칭으로 전환한다.

### Project Structure Notes

#### 신규 생성 파일

| 파일 경로 | 설명 |
|-----------|------|
| `modules/m2/custom_metrics.py` | CustomMetrics 클래스 (Context F1, NDCG, benchmark_accuracy) |
| `tests/unit/modules/test_m2_custom_metrics.py` | CustomMetrics 단위 테스트 + 벤치마크 테스트 |

#### 수정 파일

| 파일 경로 | 변경 내용 |
|-----------|----------|
| `modules/m2/evaluator.py` | validate_metric_selection에서 source="custom" 허용, run_evaluation에 커스텀 메트릭 분기 추가, _get_metric_source 헬퍼 추가 |
| `requirements.txt` | scikit-learn 의존성 추가 |
| `pyproject.toml` | scikit-learn 의존성 추가 (있을 경우) |
| `tests/unit/modules/test_m2_evaluator.py` | 커스텀 메트릭 통합 테스트 추가 |
| `tests/integration/test_api_m2.py` | 커스텀 메트릭 API 통합 테스트 추가 |

#### 변경 없는 기존 파일 (참조만)

| 파일 경로 | 참조 이유 |
|-----------|----------|
| `core/schemas/evaluation_result.py` | MetricScores — context_f1, ndcg 필드 이미 정의됨 |
| `core/schemas/test_case.py` | TestCase — input.context, expected_output.retrieval_gt (NDCG 입력) |
| `core/adapters/ragas_adapter.py` | RAGASAdapter — run_evaluation, _SUPPORTED_METRICS |
| `core/exceptions.py` | EvaluationError (예외 처리) |
| `modules/m2/schemas.py` | AVAILABLE_METRICS — context_f1, ndcg 이미 source="custom"으로 정의 |
| `app/api/v1/m2.py` | POST /evaluate 엔드포인트 — 변경 없음 (M2Evaluator 내부 변경으로 자동 반영) |
| `app/dependencies.py` | DI 팩토리 — 변경 없음 |

### References

| 문서 | 경로 | 참조 목적 |
|------|------|----------|
| Project Context | `_bmad-output/project-context.md` | 구현 규칙, 코드 패턴, 디렉토리 구조 |
| Architecture | `_bmad-output/planning-artifacts/architecture.md` | ADR-001~009, sklearn.ndcg_score 언급, custom_metrics.py 위치 |
| PRD | `_bmad-output/planning-artifacts/prd.md` | FR-M2-005, NFR-P04 |
| Epics | `_bmad-output/planning-artifacts/epics.md` | Story 3.3 AC (650~673줄) |
| CLAUDE.md | 프로젝트 루트 `CLAUDE.md` | critical_rules, fatal_implications |
| Story 3.2 | `_bmad-output/implementation-artifacts/3-2-ragas-rag-quality-evaluation.md` | M2Evaluator 패턴, validate_metric_selection, _aggregate_scores |
| Story 3.1 | `_bmad-output/implementation-artifacts/3-1-testsuite-loading-agent-endpoint.md` | M2Service, TestCase 스키마 참조 |
| sklearn ndcg_score | https://scikit-learn.org/stable/modules/generated/sklearn.metrics.ndcg_score.html | API 시그니처, 입력 형식 |

### Technical Notes

#### Context F1 수식

F1은 Precision과 Recall의 조화 평균(harmonic mean)이다:

```
F1 = 2 * P * R / (P + R)
```

- P = Context Precision (RAGAS가 계산)
- R = Context Recall (RAGAS가 계산)
- P + R = 0이면 F1 = 0 (zero-division 방어)
- P 또는 R이 None이면 F1 = None (계산 불가)

Context F1은 RAGAS의 출력을 입력으로 사용하므로, 반드시 RAGAS Precision/Recall이 먼저 계산되어야 한다. 커스텀 메트릭만 요청된 경우 ("context_f1"만 요청하고 "context_precision", "context_recall"은 요청하지 않은 경우)에는:
- **방안 1 (채택)**: context_f1이 요청되면 내부적으로 context_precision과 context_recall도 RAGAS에서 계산한다 (암묵적 의존성 해결). 사용자에게는 context_f1만 반환하되, RAGAS에는 precision+recall을 함께 요청.
- **방안 2**: context_f1은 precision/recall이 함께 요청된 경우에만 계산 가능하다고 에러 반환 → 사용자 경험 저하

**M2Evaluator에서의 구현**:
```python
# context_f1이 요청되었으면 precision, recall도 RAGAS에서 계산 필요
if "context_f1" in custom_metrics:
    for dep in ["context_precision", "context_recall"]:
        if dep not in ragas_metrics:
            ragas_metrics.append(dep)
```

#### NDCG (Normalized Discounted Cumulative Gain)

NDCG는 순위 기반 검색 품질 메트릭이다. 상위 순위에 관련 문서가 많을수록 높은 점수를 받는다.

```
DCG@k = sum(rel_i / log2(i + 1)) for i = 1..k
NDCG@k = DCG@k / IDCG@k
```

- rel_i: i번째 위치 문서의 관련도 (binary: 0 또는 1)
- IDCG: 이상적 배치에서의 DCG (관련 문서가 모두 상위에 위치한 경우)
- NDCG는 자연스럽게 0~1 범위

sklearn.metrics.ndcg_score 사용법:
```python
import numpy as np
from sklearn.metrics import ndcg_score

# y_true: 실제 관련도 (2D array)
# y_score: 예측 점수/순위 (2D array)
y_true = np.array([[1.0, 0.0, 1.0, 0.0]])  # 4개 문서, 1,3번이 관련
y_score = np.array([[0.9, 0.8, 0.7, 0.6]])  # 순위 점수 (높을수록 상위)

score = ndcg_score(y_true, y_score)  # 0~1 사이 값
```

#### M2Evaluator 메트릭 분기 흐름

```
1. 사용자 요청: metric_names = ["context_precision", "context_recall", "context_f1", "ndcg"]
2. validate_metric_selection: 모든 메트릭 유효 확인
3. 분류:
   - ragas_metrics = ["context_precision", "context_recall"]
   - custom_metrics = ["context_f1", "ndcg"]
4. context_f1 의존성 해결:
   - context_f1이 custom에 있고 precision/recall이 ragas에 없으면 → ragas에 추가
   - 이 경우 이미 포함되어 있으므로 변경 없음
5. RAGAS 실행: run_evaluation(cases, ["context_precision", "context_recall"])
   → per_case_scores: [MetricScores(precision=0.8, recall=0.6, f1=None, ndcg=None), ...]
6. 커스텀 메트릭: CustomMetrics.compute_all(test_cases, per_case_scores)
   → [MetricScores(precision=0.8, recall=0.6, f1=0.6857, ndcg=0.85), ...]
7. Aggregate + Response 반환
```

#### Mock 계약 검증 강화 (AI-P2 적용)

```python
# CustomMetrics는 stateless이므로 Mock 불필요 — 실제 로직으로 테스트
# sklearn ndcg_score만 필요 시 patch 가능

# M2Evaluator 테스트에서 커스텀 메트릭 통합 검증 시:
mock_ragas = create_autospec(RAGASAdapter, instance=True)
mock_ragas.run_evaluation.return_value = [
    MetricScores(context_precision=0.8, context_recall=0.6)
]
# CustomMetrics는 실제 로직 실행 (Mock 안 함 — 내부 모듈이므로)
```

#### 향후 확장 고려사항

- Story 3.4 (Promptfoo RED팀): source="promptfoo" 메트릭 활성화 필요 → validate_metric_selection에 "promptfoo" 추가
- Story 3.5 (대시보드): 커스텀 메트릭 결과도 UI에 표시
- Story 3.7 (Celery 비동기 실행): 커스텀 메트릭도 비동기 실행 대상

---

## Dev Agent Record
### Agent Model Used
Claude Opus 4.6 (Dev Amelia)

### Completion Notes List
1. Task 1: CustomMetrics 클래스 구현 완료 (compute_context_f1, compute_ndcg, compute_all, benchmark_accuracy)
2. Task 2: M2Evaluator에 커스텀 메트릭 분기 로직 추가 (validate_metric_selection, run_evaluation, _get_metric_source)
3. Task 3: benchmark_accuracy 유틸리티 구현 완료
4. Task 4: scikit-learn 의존성 추가 (requirements.txt, pyproject.toml via uv add)
5. Task 5-7: 단위 테스트 + 벤치마크 테스트 작성 완료 (test_m2_custom_metrics.py)
6. Task 6: M2Evaluator 커스텀 메트릭 통합 테스트 추가 (test_m2_evaluator.py에 추가)
7. Task 8: 통합 테스트 추가 (test_api_m2.py에 3개 테스트 추가)
8. Task 9: 전체 품질 검사 통과 — 2319 passed, ruff 0 errors, 커버리지 95.95%
9. **설계 결정**: sklearn ndcg_score는 문서 1개일 때 에러 발생 → context 1개인 경우 직접 판정 로직 추가 (매칭=1.0, 비매칭=0.0)
10. Story 3.2 인수 테스트 `test_custom_metric_not_implemented` → `test_custom_metric_now_implemented`로 변경 (context_f1 이제 허용)

### Change Log
| 변경 | 사유 |
|------|------|
| sklearn ndcg_score 단일 문서 방어 코드 추가 | sklearn이 n_labels=1일 때 ValueError 발생하므로 직접 계산 |
| Story 3.2 인수 테스트 갱신 | context_f1이 Story 3.3에서 구현 완료되어 더 이상 METRIC_NOT_IMPLEMENTED가 아님 |
| Story 3.2 단위 테스트 갱신 | test_validate_custom_metric_not_implemented → context_f1/ndcg 허용 테스트로 교체 |

### File List

**신규 생성:**
| 파일 경로 | 설명 |
|-----------|------|
| `modules/m2/custom_metrics.py` | CustomMetrics 클래스 (compute_context_f1, compute_ndcg, compute_all, benchmark_accuracy) |
| `tests/unit/modules/test_m2_custom_metrics.py` | CustomMetrics 단위 테스트 + 벤치마크 테스트 (33개 테스트) |
| `tests/acceptance/test_story_3_3_context_f1.py` | 인수 테스트 (AC-1: Context F1 계산) |
| `tests/acceptance/test_story_3_3_ndcg.py` | 인수 테스트 (AC-2: NDCG 계산) |
| `tests/acceptance/test_story_3_3_benchmark.py` | 인수 테스트 (AC-3: 벤치마크 정확도 측정) |
| `tests/acceptance/test_story_3_3_evaluator_custom.py` | 인수 테스트 (AC-4: M2Evaluator 통합) |

**수정:**
| 파일 경로 | 변경 내용 |
|-----------|----------|
| `modules/m2/evaluator.py` | CustomMetrics import, validate_metric_selection 이름 기반 검증, run_evaluation 커스텀 메트릭 분기, _get_metric_source 헬퍼 |
| `requirements.txt` | scikit-learn>=1.4.0 추가 |
| `pyproject.toml` | scikit-learn 의존성 (uv add로 자동 추가) |
| `tests/unit/modules/test_m2_evaluator.py` | 커스텀 메트릭 validate/run 테스트 추가 (8개), 기존 테스트 갱신 |
| `tests/integration/test_api_m2.py` | 커스텀 메트릭 API 통합 테스트 3개 추가 |
| `tests/acceptance/test_story_3_2_metric_selection.py` | test_custom_metric_not_implemented → test_custom_metric_now_implemented (수정됨) |
