# Story 2.4: RAGAS 기반 자동 품질 검증

Status: done

## Story

As a AI Agent 개발자,
I want 생성된 테스트케이스의 품질이 자동으로 검증되기를,
So that 품질이 보장된 테스트케이스만 테스트에 활용할 수 있다.

## Acceptance Criteria (BDD)

### AC-1: RAGASAdapter 클래스 구현

**Given** RAGAS 어댑터가 없을 때
**When** `core/adapters/ragas_adapter.py`를 구현하면
**Then** `RAGASAdapter` 클래스가 RAGAS v0.4.3의 검증 기능을 래핑한다
**And** `testcases_to_dataset(cases: list[TestCase]) -> EvaluationDataset` 메서드로 TestCase 리스트를 RAGAS EvaluationDataset으로 변환한다
**And** `run_evaluation(cases: list[TestCase], metrics: list[str] | None = None) -> list[MetricScores]` 메서드로 TestCase 리스트를 받아 RAGAS evaluate() 함수를 호출하고 결과를 MetricScores 리스트로 변환한다
**And** RAGAS 관련 예외가 발생하면 `DataGenerationError`로 변환된다

### AC-2: Validator 품질 검증 로직

**Given** 생성된 테스트케이스가 있을 때
**When** `modules/m1/validator.py`의 품질 검증을 실행하면
**Then** 각 테스트케이스에 대해 RAGAS 기반 품질 검증이 자동으로 실행된다
**And** 검증 결과가 PASSED/FAILED/PENDING 상태로 TestCase.validation_status에 설정된다
**And** 스키마 유효성 검사를 통과하지 못하는 데이터는 FAILED로 자동 필터링된다
**And** LLMCostTracker를 통해 RAGAS evaluate() 호출 비용이 기록된다

### AC-3: 벤치마크 정확도 측정

**Given** 검증 정확도를 측정해야 할 때
**When** 벤치마크 데이터셋을 사용하여 검증 정확도를 측정하면
**Then** 검증 정확도가 NFR-P02 기준(F1 >= 0.9)을 만족하는지 확인할 수 있다
**And** 벤치마크 데이터셋(골드 스탠다드)과 비교하여 정확도를 측정할 수 있다

**커버하는 요구사항:** FR-M1-008, AR-002(RAGAS 어댑터), 보류사항 #7(벤치마크 방법)

---

## Tasks / Subtasks

### Task 1: RAGASAdapter 기본 구조 및 변환 메서드 구현 (AC: #1)

RAGASAdapter 클래스의 기본 구조와 TestCase ↔ RAGAS 데이터 변환을 구현한다.

- [x] Task 1.1: `core/adapters/ragas_adapter.py` 파일 생성
  - `RAGASAdapter` 클래스 정의
  - 생성자: `__init__(self)`
    - structlog logger 초기화
    - RAGAS 라이브러리 lazy import (AutoRAGAdapter 패턴 참조)
  - `_handle_error(self, operation: str, error: Exception, details: dict | None = None) -> None` 내부 메서드
    - 모든 RAGAS 관련 예외를 `DataGenerationError`로 변환
    - `error_code` 형식: `RAGAS_{OPERATION}_FAILED`
    - `details`에 `original_error` 및 추가 컨텍스트 포함

- [x] Task 1.2: `testcases_to_dataset(self, cases: list[TestCase]) -> EvaluationDataset` 메서드 구현
  - TestCase 리스트를 RAGAS `SingleTurnSample` 리스트로 변환:
    - 필드 매핑:
      - `TestCase.input.query` → `SingleTurnSample.user_input`
      - `TestCase.input.context` → `SingleTurnSample.retrieved_contexts`
      - `TestCase.expected_output.response` → `SingleTurnSample.reference`
      - `TestCase.expected_output.response` → `SingleTurnSample.response` (검증 시에는 생성된 응답이 곧 검증 대상이므로 response에도 할당)
  - `SingleTurnSample` 리스트를 `EvaluationDataset(samples=[...])` 으로 묶어 반환
  - 빈 리스트 입력 시 빈 EvaluationDataset 반환
  - 변환 실패 시 `_handle_error("DATASET_CONVERSION", error)` 호출

- [x] Task 1.3: `dataset_to_metric_scores(self, ragas_result) -> list[MetricScores]` 메서드 구현
  - RAGAS `evaluate()` 반환값(EvaluationResult)에서 각 샘플별 메트릭 점수를 추출
  - RAGAS 메트릭명 → 내부 MetricScores 필드 매핑:
    - `faithfulness` → `MetricScores.faithfulness`
    - `answer_relevancy` → `MetricScores.answer_relevancy`
    - `context_precision` → `MetricScores.context_precision`
    - `context_recall` → `MetricScores.context_recall`
  - RAGAS에서 지원하지 않는 메트릭(context_f1, ndcg)은 None으로 설정
  - 변환 실패 시 `_handle_error("RESULT_PARSING", error)` 호출

- [x] Task 1.4: `core/adapters/__init__.py` 업데이트
  - `from core.adapters.ragas_adapter import RAGASAdapter` 추가
  - `__all__`에 `"RAGASAdapter"` 추가

- [x] Task 1.5: 단위 테스트 — `tests/unit/core/test_ragas_adapter.py`
  - RAGASAdapter 인스턴스 생성 검증
  - `_handle_error`가 일반 예외를 `DataGenerationError`로 변환하는지 검증
  - `testcases_to_dataset` 정상 변환 검증:
    - TestCase → SingleTurnSample 필드 매핑이 올바른지 검증
    - 빈 리스트 입력 시 빈 dataset 반환 검증
  - `testcases_to_dataset` 오류 시 DataGenerationError 발생 검증
  - `dataset_to_metric_scores` 정상 변환 검증:
    - RAGAS 결과 → MetricScores 매핑이 올바른지 검증
    - 지원하지 않는 메트릭(context_f1, ndcg)이 None인지 검증
  - `dataset_to_metric_scores` 오류 시 DataGenerationError 발생 검증

---

### Task 2: RAGASAdapter evaluate 메서드 구현 (AC: #1)

RAGAS evaluate() 함수를 래핑하여 품질 검증을 실행하는 메서드를 구현한다.

- [x] Task 2.1: `run_evaluation(self, cases: list[TestCase], metrics: list[str] | None = None) -> list[MetricScores]` 메서드 구현
  - 전체 흐름:
    1. `testcases_to_dataset(cases)` 호출하여 EvaluationDataset 생성
    2. 메트릭 인스턴스 생성: `_get_metrics(metrics)` 내부 메서드 호출
    3. RAGAS `evaluate(dataset=dataset, metrics=metric_instances)` 호출
    4. `dataset_to_metric_scores(ragas_result)` 호출하여 결과 변환
    5. `list[MetricScores]` 반환
  - `_get_metrics(self, metric_names: list[str] | None = None) -> list` 내부 메서드:
    - `metric_names`가 None이면 기본 메트릭 세트 사용: `["faithfulness", "answer_relevancy"]`
    - 지원 메트릭 맵:
      - `"faithfulness"` → `Faithfulness()`
      - `"answer_relevancy"` → `AnswerRelevancy()`
      - `"context_precision"` → `ContextPrecision()` (M1 검증에서는 선택적)
      - `"context_recall"` → `ContextRecall()` (M1 검증에서는 선택적)
    - 지원하지 않는 메트릭명이 입력되면 structlog 경고 로그 출력 후 무시
  - RAGAS 라이브러리 lazy import: `from ragas import evaluate` 등을 메서드 내부에서 import
  - 모든 RAGAS 예외를 `_handle_error("EVALUATION", error)` 로 변환

- [x] Task 2.2: 단위 테스트 — `tests/unit/core/test_ragas_adapter.py`에 추가
  - `run_evaluation` 정상 흐름 테스트:
    - RAGAS `evaluate()` 함수를 mock하여 호출 순서 검증 (testcases_to_dataset → evaluate → dataset_to_metric_scores)
    - 반환값이 `list[MetricScores]`인지 검증
  - 기본 메트릭 세트 테스트: metrics 파라미터 None 시 faithfulness, answer_relevancy 사용 검증
  - 커스텀 메트릭 목록 테스트: 특정 메트릭 이름 전달 시 해당 메트릭만 사용 검증
  - 지원하지 않는 메트릭명 입력 시 경고 로그 출력 및 무시 검증
  - RAGAS evaluate() 호출 실패 시 DataGenerationError 발생 검증
  - Mock 범위: `ragas.evaluate`, `ragas.metrics` (외부 라이브러리) → Mock 허용

---

### Task 3: M1Validator 클래스 구현 (AC: #2)

품질 검증 비즈니스 로직을 modules/m1/validator.py에 구현한다.

- [x] Task 3.1: `modules/m1/validator.py` 파일 생성
  - `M1Validator` 클래스 정의
  - 생성자: `__init__(self, ragas_adapter: RAGASAdapter, cost_tracker: LLMCostTracker)`
    - `RAGASAdapter` 인스턴스를 DI로 주입받음
    - `LLMCostTracker` 인스턴스를 DI로 주입받음
    - structlog logger 초기화
    - 검증 임계값 상수: `_VALIDATION_THRESHOLD = 0.5` (faithfulness + answer_relevancy 평균이 이 값 이상이면 PASSED)

- [x] Task 3.2: `async def validate_test_cases(self, cases: list[TestCase]) -> ValidationResult` 메서드 구현
  - 전체 흐름:
    1. 스키마 유효성 사전 검사: `_pre_validate(cases)` — 필수 필드 누락 등을 검사하여 FAILED로 필터링
    2. 유효한 TestCase만 RAGASAdapter에 전달: `ragas_adapter.run_evaluation(valid_cases)`
    3. 각 TestCase의 `validation_status` 설정:
       - MetricScores의 faithfulness와 answer_relevancy 평균이 `_VALIDATION_THRESHOLD` 이상이면 PASSED
       - 그 외 FAILED
    4. LLM 비용 추적: `await cost_tracker.track_call(module="m1", operation="validate", provider=..., model=..., input_tokens=estimated, output_tokens=estimated)` (track_call은 async 메서드이므로 반드시 await 필요)
    5. `ValidationResult` 반환

- [x] Task 3.3: `_pre_validate(self, cases: list[TestCase]) -> tuple[list[TestCase], list[TestCase]]` 내부 메서드
  - 각 TestCase의 필수 필드를 검사:
    - `input.query`가 비어있으면 FAILED
    - `expected_output.response`가 비어있으면 FAILED
  - 유효한 TestCase 리스트와 유효하지 않은 TestCase 리스트를 분리하여 반환
  - 유효하지 않은 TestCase의 `validation_status`를 FAILED로 설정

- [x] Task 3.4: `ValidationResult` 스키마 추가 — `modules/m1/schemas.py`
  - `ValidationResult` Pydantic 모델:
    - `validated_cases: list[TestCase]` — 검증 완료된 전체 TestCase (PASSED + FAILED)
    - `total: int` — 전체 건수
    - `passed: int` — PASSED 건수
    - `failed: int` — FAILED 건수
    - `validation_time_seconds: float` — 검증 소요 시간
    - `estimated_cost_usd: float | None = None` — 추정 비용

- [x] Task 3.5: `modules/m1/__init__.py` 업데이트
  - `from modules.m1.validator import M1Validator` 추가

- [x] Task 3.6: 단위 테스트 — `tests/unit/modules/test_m1_validator.py`
  - **validate_test_cases 정상 흐름:**
    - RAGASAdapter.run_evaluation을 mock하여 MetricScores 반환
    - 임계값 이상 → PASSED, 미만 → FAILED로 설정되는지 검증
    - ValidationResult의 total, passed, failed 필드가 올바른지 검증
  - **스키마 사전 검사 테스트:**
    - query 빈 문자열인 TestCase → FAILED로 필터링 검증
    - response 빈 문자열인 TestCase → FAILED로 필터링 검증
    - 사전 검사 실패한 TestCase가 RAGASAdapter에 전달되지 않는지 검증
  - **LLM 비용 추적 테스트:**
    - LLMCostTracker.track_call이 올바른 인자(module="m1", operation="validate")로 호출되는지 검증
  - **에러 처리 테스트:**
    - RAGASAdapter.run_evaluation 실패 시 DataGenerationError 전파 검증
  - **빈 리스트 입력 테스트:**
    - 빈 리스트 입력 시 ValidationResult(total=0, passed=0, failed=0) 반환 검증
  - **Mock 범위:**
    - RAGASAdapter → Mock 허용 (외부 라이브러리 래퍼)
    - LLMCostTracker → Mock 허용 (외부 DB 의존)
    - TestCase, ValidationResult → Mock 금지 (내부 스키마)

---

### Task 4: 벤치마크 정확도 측정 유틸리티 (AC: #3)

골드 스탠다드 데이터셋과 비교하여 검증 정확도를 측정하는 유틸리티를 구현한다.

- [x] Task 4.1: `modules/m1/validator.py`에 벤치마크 메서드 추가
  - `async def benchmark_accuracy(self, cases: list[TestCase], gold_labels: list[ValidationStatus]) -> BenchmarkResult` 메서드:
    - `cases`: 검증 대상 TestCase 리스트
    - `gold_labels`: 전문가가 부여한 정답 레이블 (PASSED/FAILED) 리스트
    - 전체 흐름:
      1. `validate_test_cases(cases)` 실행하여 시스템 판정 수행
      2. 시스템 판정 결과(predicted_labels)와 gold_labels를 비교
      3. Precision, Recall, F1 계산:
         - True Positive: 시스템 PASSED & 골드 PASSED
         - False Positive: 시스템 PASSED & 골드 FAILED
         - True Negative: 시스템 FAILED & 골드 FAILED
         - False Negative: 시스템 FAILED & 골드 PASSED
      4. F1 >= 0.9 여부를 `meets_nfr` 필드에 설정
    - 길이 불일치 시 ValueError 발생

- [x] Task 4.2: `BenchmarkResult` 스키마 추가 — `modules/m1/schemas.py`
  - `BenchmarkResult` Pydantic 모델:
    - `precision: float` — 정밀도
    - `recall: float` — 재현율
    - `f1: float` — F1 스코어
    - `meets_nfr: bool` — NFR-P02 충족 여부 (F1 >= 0.9)
    - `total: int` — 전체 건수
    - `true_positive: int`
    - `false_positive: int`
    - `true_negative: int`
    - `false_negative: int`

- [x] Task 4.3: 단위 테스트 — `tests/unit/modules/test_m1_validator.py`에 추가
  - **benchmark_accuracy 정상 흐름:**
    - 골드 레이블과 시스템 판정을 비교하여 F1 계산 검증
    - meets_nfr이 올바르게 설정되는지 검증
  - **F1 >= 0.9 조건 테스트:**
    - 높은 정확도 시나리오에서 meets_nfr=True 검증
    - 낮은 정확도 시나리오에서 meets_nfr=False 검증
  - **입력 길이 불일치 테스트:**
    - cases와 gold_labels 길이가 다를 때 ValueError 발생 검증
  - **경계값 테스트:**
    - 전부 PASSED인 경우
    - 전부 FAILED인 경우
    - F1이 정확히 0.9인 경우

---

### Task 5: 검증 API 엔드포인트 구현 (AC: #2)

POST /api/v1/m1/validate 엔드포인트를 구현한다.

- [x] Task 5.1: `app/api/v1/m1.py` 업데이트
  - `POST /validate` 엔드포인트 추가:
    ```python
    @router.post("/validate")
    async def validate_test_cases(
        request: ValidateRequest,
        ragas_adapter: RAGASAdapter = Depends(get_ragas_adapter),
        cost_tracker: LLMCostTracker = Depends(get_cost_tracker),
    ) -> APIResponse[ValidationResult]:
        validator = M1Validator(ragas_adapter, cost_tracker)
        result = await validator.validate_test_cases(request.test_cases)
        return APIResponse(
            status="success",
            data=result,
            metadata={"requested_at": datetime.now(timezone.utc).isoformat()},
        )
    ```

- [x] Task 5.2: `ValidateRequest` 스키마 추가 — `modules/m1/schemas.py`
  - `ValidateRequest` Pydantic 모델:
    - `test_cases: list[TestCase]` — 검증할 TestCase 목록
    - validator: `test_cases`가 빈 리스트이면 ValueError

- [x] Task 5.3: 단위 테스트 — `tests/unit/app/test_m1_api.py`에 추가
  - **POST /api/v1/m1/validate:**
    - 정상 요청: APIResponse 형식으로 ValidationResult 반환 검증
    - 빈 test_cases: 422 Validation Error 응답 검증
    - RAGASAdapter 실패 시: 에러 응답 검증
  - **테스트 방법:**
    - `app.dependency_overrides[get_ragas_adapter]`으로 RAGASAdapter mock
    - `app.dependency_overrides[get_cost_tracker]`으로 LLMCostTracker mock
    - M1Validator는 mock하지 않는다 (내부 모듈 mock 금지)

---

### Task 6: DI 배선 구현 (AC: #1)

RAGASAdapter를 FastAPI 의존성으로 등록한다.

- [x] Task 6.1: `app/dependencies.py`에 `get_ragas_adapter()` 함수 추가
  - `RAGASAdapter()` 인스턴스 생성 (의존성 없음, 싱글턴)
  - `@lru_cache` 적용

- [x] Task 6.2: DI 배선 검증 테스트 — `tests/unit/app/test_dependencies.py`에 추가
  - `get_ragas_adapter()`가 RAGASAdapter 인스턴스를 반환하는지 검증
  - 싱글턴 동작 검증 (두 번 호출 시 동일 인스턴스)

---

### Task 7: 전체 품질 검사 (AC: #1~#3)

- [x] Task 7.1: 린트 + 포매팅 검사
  ```bash
  black .
  ruff check .
  ```

- [x] Task 7.2: 전체 테스트 + 커버리지 실행
  ```bash
  pytest --cov=app --cov=core --cov=modules --cov-report=term-missing
  ```
  - 기존 Story 1.1~2.3 테스트 리그레션 없음 확인
  - 커버리지 80% 이상 유지 확인

---

## Dev Notes

### 아키텍처 준수 사항

#### ADR-005: 외부 라이브러리 격리 전략

이 Story는 ADR-005의 두 번째 어댑터인 RAGASAdapter를 구현한다. architecture.md에서 정의된 어댑터 구조:

```
core/adapters/
├── autorag_adapter.py      # AutoRAG ↔ 내부 스키마 (Story 2.1, 구현 완료)
├── ragas_adapter.py         # RAGAS ↔ 내부 스키마 (이 Story)
├── promptfoo_adapter.py     # Promptfoo ↔ 내부 스키마 (Story 3.4)
└── storage_adapter.py       # S3/MinIO 스토리지 (Story 1.6, 구현 완료)
```

RAGASAdapter는 AutoRAGAdapter와 달리 StorageAdapter에 의존하지 않는다. RAGAS는 인메모리 데이터셋을 사용하므로 S3 I/O가 불필요하다.

#### ADR-001: 모듈러 모놀리스 — 의존성 방향

이 Story의 의존성:
```
core/adapters/ragas_adapter.py  ← ragas (외부 라이브러리, core 내부에서만 import)
                                  ← core/schemas/test_case.py (TestCase, ValidationStatus)
                                  ← core/schemas/evaluation_result.py (MetricScores)
                                  ← core/exceptions.py (DataGenerationError)

modules/m1/validator.py          ← core/adapters/ragas_adapter.py (RAGASAdapter, DI 주입)
                                  ← core/middleware/cost_tracker.py (LLMCostTracker, DI 주입)
                                  ← core/schemas/test_case.py (TestCase, ValidationStatus)
                                  ← core/schemas/evaluation_result.py (MetricScores)
                                  ← core/exceptions.py (DataGenerationError)
                                  ← modules/m1/schemas.py (ValidationResult)

app/api/v1/m1.py                 ← modules/m1/validator.py (M1Validator)
                                  ← modules/m1/schemas.py (ValidateRequest, ValidationResult)
                                  ← app/dependencies.py (get_ragas_adapter, get_cost_tracker)
                                  ← core/schemas/response.py (APIResponse)
```

의존성 방향: `app` → `modules` → `core` (정방향). 역방향 참조 없음.

### Library/Framework Requirements — RAGAS v0.4.3

#### RAGAS v0.4.3 API (리서치 및 공식 문서 기반)

**SingleTurnSample 구조:**
```python
from ragas.dataset_schema import SingleTurnSample

sample = SingleTurnSample(
    user_input="사용자 질문",
    retrieved_contexts=["검색된 문서 1", "검색된 문서 2"],
    response="시스템이 생성한 응답",
    reference="기대 응답 (Ground Truth)",
)
```

**EvaluationDataset 생성:**
```python
from ragas import EvaluationDataset

dataset = EvaluationDataset(samples=[sample1, sample2, ...])
```

**evaluate() 함수 시그니처:**
```python
from ragas import evaluate

result = evaluate(
    dataset=dataset,             # EvaluationDataset (필수)
    metrics=[faithfulness, ...], # 메트릭 인스턴스 리스트 (선택, None이면 기본 세트)
    llm=evaluator_llm,           # BaseRagasLLM (선택)
    embeddings=embeddings,       # BaseRagasEmbeddings (선택)
    show_progress=True,          # 진행 표시 (선택)
    raise_exceptions=False,      # 예외 전파 (선택)
)
# 반환: EvaluationResult 객체
```

**메트릭 임포트 (RAGAS v0.4.x):**
```python
from ragas.metrics import Faithfulness, AnswerRelevancy, ContextPrecision, ContextRecall

# 메트릭 인스턴스 생성
faithfulness = Faithfulness()
answer_relevancy = AnswerRelevancy()
context_precision = ContextPrecision()
context_recall = ContextRecall()
```

**M1 품질 검증에 사용할 메트릭:**
- `Faithfulness` — 생성된 응답이 컨텍스트에 충실한지 평가
- `AnswerRelevancy` — 생성된 응답이 질문에 관련성 있는지 평가
- 참고: M2에서는 ContextPrecision, ContextRecall도 추가 사용

**v0.3 → v0.4 주요 변경사항 (주의):**
- `ground_truths` (list[str]) → `reference` (str)로 변경
- 메트릭 import 경로가 `ragas.metrics`에서 변경될 수 있음 — lazy import로 대응
- `evaluate()` 대신 `@experiment()` 데코레이터 권장 (단, 이 프로젝트에서는 프로그래밍 방식의 `evaluate()` 사용)
- **RAGAS v0.4.x API 이름 변경 주의**: `AnswerRelevancy`가 `ResponseRelevancy`로 변경되었을 수 있음. Dev는 구현 시 Context7 또는 `pip show ragas`로 실제 API를 확인하고 lazy import 패턴으로 대응할 것

**EvaluationResult 반환값 구조:**
- `result.scores` 또는 `result.to_pandas()` 등으로 접근
- 각 샘플별 메트릭 스코어가 딕셔너리 형태로 반환됨
- 예: `{'faithfulness': 0.85, 'answer_relevancy': 0.92}`

**RAGAS의 LLM 호출 주의사항:**
- RAGAS의 평가 메트릭은 대부분 LLM을 내부적으로 호출한다
- 기본 LLM은 OpenAI GPT를 사용하며, 환경변수 `OPENAI_API_KEY`가 필요
- LLM 호출 비용이 발생하므로 LLMCostTracker로 추적 필수

### TestCase ↔ RAGAS 데이터 변환 매핑

```
내부 스키마 (TestCase)                    RAGAS SingleTurnSample
──────────────────                        ──────────────────────
TestCase.input.query (str)           →    user_input (str)
TestCase.input.context (list[str])   →    retrieved_contexts (list[str])
TestCase.expected_output.response    →    reference (str)
TestCase.expected_output.response    →    response (str)  ← M1 검증에서는 생성된 응답 자체를 검증
```

**변환 시 주의사항:**
1. M1 검증에서는 Agent가 아직 응답을 생성하지 않았으므로, `TestCase.expected_output.response`를 `response`와 `reference` 모두에 설정한다. 이는 "자기 자신과 비교"하는 것이 아니라, RAGAS의 faithfulness 등 메트릭이 response를 context 대비로 평가하기 때문이다.
2. `retrieved_contexts`는 `TestCase.input.context`를 그대로 전달한다. 비어있으면 빈 리스트를 전달한다.

### Previous Story Intelligence

#### Story 2.1 (AutoRAGAdapter) 학습 사항 — 패턴 참조
- **lazy import 패턴**: 외부 라이브러리(autorag)를 메서드 내부에서 import. RAGASAdapter도 동일 패턴 적용
- **_handle_error 패턴**: 모든 외부 예외를 `DataGenerationError`로 변환. error_code 형식: `RAGAS_{OPERATION}_FAILED`
- **structlog 기반 로깅**: 각 메서드에서 성공/실패 이벤트 로깅
- **DI 배선**: `app/dependencies.py`에 `@lru_cache` 적용 싱글턴 패턴

#### Story 2.3 (M1Service) 학습 사항 — 비용 추적 패턴
- **LLMCostTracker 파이프라인 단위 추정**: RAGAS도 내부에서 LLM을 호출하므로 정확한 토큰 추적 불가. 파이프라인 단위로 추정
- **추정 상수**: `_ESTIMATED_TOKENS_PER_VALIDATION = {"input": 500, "output": 200}` (RAGAS evaluate 호출당 추정)
- **성능 계측**: `measure_time` 컨텍스트 매니저로 검증 시간 측정

### 설계 결정 사항

1. **RAGASAdapter 무의존 생성**: AutoRAGAdapter와 달리 StorageAdapter가 불필요하다. RAGAS는 인메모리 데이터셋을 사용하므로 S3 I/O가 없다. 생성자에 의존성 없이 `RAGASAdapter()`로 생성한다.

2. **M1 검증에서의 response 처리**: M1 모듈의 품질 검증은 "생성된 테스트케이스의 품질"을 검증하는 것이다. Agent의 실제 응답이 아닌, 생성된 expected_output.response 자체의 품질을 검증한다. 따라서 `SingleTurnSample.response`에 `expected_output.response`를 할당하고, faithfulness/answer_relevancy 메트릭으로 context 대비 응답 품질을 평가한다.

3. **검증 임계값 결정**: faithfulness와 answer_relevancy의 평균이 0.5 이상이면 PASSED로 판정한다. 이 임계값은 향후 실측 데이터로 조정할 수 있도록 `_VALIDATION_THRESHOLD` 상수로 분리한다.

4. **벤치마크 방법 (보류사항 #7)**: 골드 스탠다드 데이터셋은 전문가가 수동으로 PASSED/FAILED 레이블을 부여한 TestCase 세트이다. `benchmark_accuracy()` 메서드에 이 데이터를 입력하면 시스템 판정과 비교하여 Precision/Recall/F1을 계산한다. NFR-P02는 F1 >= 0.9이므로, `BenchmarkResult.meets_nfr`로 확인한다.

5. **RAGAS LLM 비용 추정**: RAGAS evaluate()가 내부적으로 LLM을 호출하므로 개별 토큰 추적이 불가능하다. `_ESTIMATED_TOKENS_PER_VALIDATION` 상수로 테스트케이스당 추정 토큰을 정의하고, 파이프라인 단위로 비용을 기록한다.

6. **M1Validator vs M1Service 분리**: 검증 로직은 생성 로직(M1Service)과 분리한다. 이유:
   - 단일 책임 원칙: 생성과 검증은 별개 관심사
   - 독립 호출 가능: 생성 없이 기존 TestCase를 검증할 수 있음
   - DI 의존성 차이: M1Service는 AutoRAGAdapter+StorageAdapter, M1Validator는 RAGASAdapter

7. **RAGAS 메트릭 선택 (M1 vs M2)**: M1 품질 검증에서는 `faithfulness`와 `answer_relevancy`만 기본 사용한다. `context_precision`과 `context_recall`은 M2 테스트 평가(Story 3.2)에서 사용한다. 단, RAGASAdapter는 모든 메트릭을 지원하도록 구현하여 M2에서도 재사용 가능하게 한다.

8. **스키마 유효성 사전 검사**: RAGAS에 전달하기 전에 기본적인 스키마 유효성 검사를 수행한다. query나 response가 비어있는 TestCase는 RAGAS 호출 없이 즉시 FAILED로 처리하여 불필요한 LLM 호출 비용을 방지한다.

### LLM 비용 추적 고려사항

RAGAS의 `evaluate()` 함수는 내부적으로 LLM API를 호출한다 (각 메트릭 평가 시). 그러나 RAGAS v0.4.3은 개별 호출 단위의 토큰 추적 API를 제공하지 않는다.

**대응 방안:**
1. `validate_test_cases` 실행 전후의 비용을 **검증 단위**로 추정 기록한다
2. 테스트케이스 수 × 사용 메트릭 수 × 메트릭당 평균 토큰을 기반으로 추정
3. 추정 상수: `_ESTIMATED_TOKENS_PER_VALIDATION = {"input": 500, "output": 200}` (메트릭당)
4. LLMCostTracker.track_call: `module="m1"`, `operation="validate"`, `input_tokens=estimated`, `output_tokens=estimated`

### Testing Requirements

#### TDD 순서 (red → green → refactor)

**Phase 1: RAGASAdapter 기본 구조 (Task 1.5 → Task 1.1, 1.2, 1.3, 1.4)**
1. RED: RAGASAdapter 인스턴스 생성 테스트, _handle_error 테스트, testcases_to_dataset 테스트, dataset_to_metric_scores 테스트 → 실패
2. GREEN: ragas_adapter.py 기본 구조 + 변환 메서드 구현 → 통과
3. REFACTOR: 매핑 로직 정리

**Phase 2: RAGASAdapter evaluate (Task 2.2 → Task 2.1)**
1. RED: run_evaluation 흐름 테스트 → 실패
2. GREEN: run_evaluation 구현 → 통과
3. REFACTOR: 메트릭 관리 정리

**Phase 3: M1Validator (Task 3.6 → Task 3.1, 3.2, 3.3, 3.4, 3.5)**
1. RED: validate_test_cases 테스트, 스키마 사전 검사 테스트 → 실패
2. GREEN: validator.py + ValidationResult 스키마 구현 → 통과
3. REFACTOR: 임계값 로직 정리

**Phase 4: 벤치마크 (Task 4.3 → Task 4.1, 4.2)**
1. RED: benchmark_accuracy 테스트 → 실패
2. GREEN: benchmark_accuracy + BenchmarkResult 구현 → 통과
3. REFACTOR: F1 계산 정리

**Phase 5: API (Task 5.3 → Task 5.1, 5.2)**
1. RED: POST /validate 테스트 → 실패
2. GREEN: 엔드포인트 + ValidateRequest 구현 → 통과
3. REFACTOR: 정리

**Phase 6: DI (Task 6.2 → Task 6.1)**
1. RED: get_ragas_adapter DI 테스트 → 실패
2. GREEN: dependencies.py 업데이트 → 통과
3. REFACTOR: 정리

#### Mock 사용 범위

| 대상 | Mock 허용 여부 | 이유 |
|------|-------------|------|
| `ragas` 패키지 (evaluate, SingleTurnSample, EvaluationDataset, 메트릭 클래스) | **허용** | 외부 라이브러리. 실제 evaluate()는 LLM API 호출 의존 |
| `LLMCostTracker` (track_call) | **허용** | 외부 DB 세션 의존 |
| `RAGASAdapter` (M1Validator 테스트에서) | **허용** | 외부 라이브러리 래퍼. Story 2.4에서 이미 단위 테스트 완료 |
| `TestCase`, `TestType`, `ValidationStatus` | **금지** | 내부 모듈. 실제 인스턴스로 테스트 |
| `MetricScores` | **금지** | 내부 모듈. 실제 인스턴스로 테스트 |
| `DataGenerationError` | **금지** | 내부 모듈. 실제 예외 클래스 사용 |
| `ValidationResult`, `BenchmarkResult` | **금지** | 내부 모듈. 실제 인스턴스로 테스트 |
| `M1Validator` (API 테스트에서) | **금지** | 내부 모듈. RAGASAdapter만 mock하고 Validator는 실제 동작 |

#### 테스트 픽스처 구조

```python
import pytest
from unittest.mock import MagicMock, AsyncMock, patch
from uuid import uuid4

from core.adapters.ragas_adapter import RAGASAdapter
from core.exceptions import DataGenerationError
from core.middleware.cost_tracker import LLMCostTracker
from core.schemas.test_case import (
    TestCase,
    TestCaseInput,
    TestCaseExpectedOutput,
    TestCaseMetadata,
    TestType,
    ValidationStatus,
)
from core.schemas.evaluation_result import MetricScores


@pytest.fixture
def ragas_adapter():
    """RAGASAdapter 인스턴스 (실제 객체, RAGAS 라이브러리만 mock)."""
    return RAGASAdapter()


@pytest.fixture
def mock_ragas_adapter():
    """RAGASAdapter mock (M1Validator 테스트용)."""
    adapter = MagicMock(spec=RAGASAdapter)
    adapter.run_evaluation.return_value = [
        MetricScores(
            faithfulness=0.85,
            answer_relevancy=0.92,
            context_precision=None,
            context_recall=None,
            context_f1=None,
            ndcg=None,
        ),
    ]
    return adapter


@pytest.fixture
def mock_cost_tracker():
    """LLMCostTracker mock."""
    tracker = AsyncMock(spec=LLMCostTracker)
    return tracker


@pytest.fixture
def sample_test_cases():
    """테스트용 TestCase 리스트."""
    return [
        TestCase(
            input=TestCaseInput(
                query="RAG 시스템의 정확도를 어떻게 측정하나요?",
                context=["RAG 시스템은 검색과 생성을 결합한 아키텍처입니다."],
            ),
            expected_output=TestCaseExpectedOutput(
                response="RAG 시스템의 정확도는 Context Precision, Recall, Faithfulness 등의 메트릭으로 측정합니다.",
                retrieval_gt=["doc_1"],
            ),
            test_type=TestType.TESTING,
        ),
        TestCase(
            input=TestCaseInput(
                query="프롬프트 인젝션이란 무엇인가요?",
                context=["프롬프트 인젝션은 악의적인 입력으로 LLM을 조작하는 공격 기법입니다."],
            ),
            expected_output=TestCaseExpectedOutput(
                response="프롬프트 인젝션은 LLM에 악의적인 입력을 전달하여 의도하지 않은 동작을 유발하는 보안 위협입니다.",
                retrieval_gt=["doc_2"],
            ),
            test_type=TestType.SECURITY,
        ),
    ]


@pytest.fixture
def invalid_test_case():
    """스키마 유효성 실패 TestCase (빈 query)."""
    return TestCase(
        input=TestCaseInput(
            query=" ",  # 공백만 있는 경우 (strip 후 빈 문자열)
            context=[],
        ),
        expected_output=TestCaseExpectedOutput(
            response="일부 응답",
            retrieval_gt=[],
        ),
        test_type=TestType.TESTING,
    )
```

### fatal_implications Compliance

| # | 규칙 | 이 Story에서의 적용 | 위반 위험 |
|---|------|-------------------|----------|
| 1 | `modules/`에서 외부 라이브러리 직접 import 금지 | **핵심**: `modules/m1/validator.py`에서 `ragas` 직접 import 절대 금지. RAGASAdapter를 DI로 주입받아 사용 | **핵심 — 반드시 준수** |
| 2 | 모듈 간 직접 import 금지 | `modules/m1/`만 변경. `modules/m2/`나 `modules/m3/` 참조 없음 | 없음 |
| 3 | 내부 스키마 없이 외부 데이터 형식 전달 금지 | **핵심**: RAGAS EvaluationDataset은 어댑터 내부에서만 다루고, 외부로는 TestCase, MetricScores(내부 스키마)만 노출 | **핵심 — 반드시 준수** |
| 4 | Celery 작업에 대용량 데이터 직접 전달 금지 | 이 Story에서는 Celery 미사용 | 없음 |
| 5 | ARFBaseError 계층 사용하지 않는 예외 처리 금지 | `DataGenerationError(ARFBaseError)` 하위 예외만 사용 | **준수 필수** |
| 6 | LLMCostTracker 없이 LLM API 호출 금지 | **핵심**: RAGAS evaluate()가 내부적으로 LLM을 호출하므로, M1Validator에서 LLMCostTracker.track_call()로 파이프라인 단위 비용 추정 기록 | **핵심 — 반드시 준수** |
| 7 | Mock으로 내부 모듈 테스트 금지 | **주의**: ragas(외부 라이브러리)와 LLMCostTracker(외부 DB)만 mock. TestCase, MetricScores, M1Validator 등 내부 모듈은 실제 객체 사용 | **주의 — 준수 필수** |
| 8 | MinIO Python SDK 사용 금지 | 이 Story에서 S3 미사용 | 없음 |
| 9 | Streamlit에서 DB/S3 직접 접근 금지 | 프론트엔드 미관련 | 없음 |
| 10 | 테스트 없이 코드 커밋 금지 | TDD (red → green → refactor) 필수 | **필수 준수** |

### 이 Story의 범위와 후속 Story 관계

| 이 Story에서 하는 것 | 하지 않는 것 (후속 Story) |
|---------------------|-------------------------|
| RAGASAdapter 클래스 (TestCase → RAGAS 변환 + evaluate 래핑) | M2에서의 RAGASAdapter 활용 (ContextPrecision, ContextRecall 평가) — Story 3.2 |
| M1Validator 클래스 (품질 검증 로직) | 배치 검증 비동기 처리 — Story 2.5 |
| POST /api/v1/m1/validate API | M2로 TestSuite 전달 API — Story 2.6 |
| 벤치마크 정확도 측정 유틸리티 | 실제 벤치마크 데이터셋 수집 — 운영 단계 |
| DI 배선 (get_ragas_adapter) | Celery 작업에서의 검증 호출 — Story 2.5 |
| LLMCostTracker 파이프라인 단위 비용 추정 | 정확한 토큰 추적 — RAGAS 콜백 지원 시 |
| 단위 테스트 (RAGAS mock) | 실환경 연동 검증 — Epic 2 완료 시 |

### Epic 1 회고 액션 아이템 반영

| ID | 항목 | Story 2.4 적용 |
|----|------|---------------|
| AI-P2 | 인수 테스트 파일 분할 (AC 3+이면 분할, 300줄 이하) | AC 3개이므로 파일 분할 적용: AC-1 (어댑터) + AC-2 (검증) / AC-3 (벤치마크) |
| AI-P3 | Dev 자기 검증에 lifespan 통합 확인 | RAGASAdapter는 lifespan 등록 불필요 (무의존 싱글턴). M1Validator도 요청별 생성이므로 불필요 |
| AI-C1 | 외부 라이브러리 API 조사를 SM Step 1에서 수행 | RAGAS v0.4.3 API 조사 완료: SingleTurnSample, EvaluationDataset, evaluate(), 메트릭 import 경로 확인. Context7 API 키 이슈로 공식 문서 + 리서치 보고서 기반 |
| AI-C2 | 어댑터 패턴 검증 첫 번째 항목 | Step 3 코드 리뷰 체크리스트 첫 항목: "modules/m1/validator.py에서 ragas 직접 import가 없는가?" |
| AI-C3 | TEA 스코어 90 이상 유지 | Step 2.5 TEA 리뷰 시 확인 |

### References

| 문서 | 경로 | 참조 섹션 |
|------|------|----------|
| architecture.md | `_bmad-output/planning-artifacts/architecture.md` | ADR-005 (line 607-688): 어댑터 격리 전략, RAGASAdapter 핵심 메서드 (line 658-669), RAGAS v0.4.3 통합 패턴 (line 173-179), 데이터 형식 변환 흐름 (line 621-638) |
| project-context.md | `_bmad-output/project-context.md` | Section 2.1 (어댑터 패턴 필수), Section 2.5 (에러 처리: DataGenerationError), Section 2.7 (LLM 비용 추적), Section 3.2 (어댑터 클래스 패턴), Section 4 (테스트 규칙), Section 7.1 (MetricScores 스키마), Section 7.4 (RAGAS 변환 흐름), Section 8 (RAGASAdapter 통합 방식) |
| epics.md | `_bmad-output/planning-artifacts/epics.md` | Story 2.4 AC (line 450-475), FR-M1-008 (line 106), 보류사항 #7 (line 1123), NFR-P02 (line 67) |
| prd.md | `_bmad-output/planning-artifacts/prd.md` | FR-M1-008 (line 434-440): LLM 기반 자동 품질 검증 상세, NFR-P02 (line 67): F1 >= 0.9 |
| technical-research-report.md | `_bmad-output/planning-artifacts/research/technical-research-report.md` | RAGAS Section (line 95-161): API 적합성, 메트릭 지원 범위, 주의사항, LLM 의존성 |
| Story 2.1 | `_bmad-output/implementation-artifacts/2-1-autorag-adapter.md` | AutoRAGAdapter 패턴 전체: lazy import, _handle_error, DI 배선, 테스트 전략 |
| Story 2.3 | `_bmad-output/implementation-artifacts/2-3-llm-synthetic-testcase-generation.md` | M1Service 패턴: LLMCostTracker 사용법, 비용 추정 패턴, measure_time 사용법 |
| CLAUDE.md | `CLAUDE.md` (프로젝트 루트) | critical_rules (어댑터 패턴 필수), fatal_implications (10개), patterns (어댑터/에러 핸들링) |
| RAGAS 공식 문서 | https://docs.ragas.io/en/stable/ | evaluate() 시그니처, SingleTurnSample 구조, 메트릭 import |
| core/schemas/test_case.py | `core/schemas/test_case.py` | TestCase, TestCaseInput, TestCaseExpectedOutput, ValidationStatus 스키마 정의 |
| core/schemas/evaluation_result.py | `core/schemas/evaluation_result.py` | MetricScores 스키마 정의 (6개 메트릭, 0.0~1.0 범위) |
| core/exceptions.py | `core/exceptions.py` | DataGenerationError 정의 (line 48-49) |
| app/dependencies.py | `app/dependencies.py` | get_autorag_adapter, get_cost_tracker 패턴 참조 |

---

## Dev Agent Record

### Debug Log
- ruff N813/N814 이슈: RAGAS lazy import에서 alias 명명 규칙 위반. noqa 주석으로 해결.
- ruff B905 이슈: zip() 호출에 strict=True 파라미터 추가하여 해결.
- ruff B009 이슈: getattr() 대신 직접 속성 접근으로 변경하여 해결.

### Completion Notes
- 인수 테스트 68/68 통과
- 단위 테스트 전체 통과 (기존 + 신규)
- 커버리지 96.97% (80% 기준 초과)
- 기존 테스트 리그레션 없음 (실패 2건은 Docker 서비스 테스트로 기존 실패)
- ruff check 통과
- black 포매팅 완료

### Implementation Plan
Task 1~2: RAGASAdapter (lazy import, 변환 메서드, evaluate 래핑) → Task 3: M1Validator (검증 로직, 사전 검사, 비용 추적) → Task 4: 벤치마크 (F1 계산, BenchmarkResult) → Task 5: API 엔드포인트 → Task 6: DI 배선 → Task 7: 품질 검사

## File List

### 신규 생성

| 파일 | 설명 |
|------|------|
| `core/adapters/ragas_adapter.py` | RAGASAdapter 클래스 (TestCase ↔ RAGAS 변환 + evaluate 래핑) |
| `modules/m1/validator.py` | M1Validator 클래스 (품질 검증 로직 + 벤치마크) |
| `tests/unit/core/test_ragas_adapter.py` | RAGASAdapter 단위 테스트 |
| `tests/unit/modules/test_m1_validator.py` | M1Validator 단위 테스트 |

### 수정

| 파일 | 변경 내용 |
|------|----------|
| `core/adapters/__init__.py` | RAGASAdapter re-export 추가 |
| `modules/m1/__init__.py` | M1Validator re-export 추가 |
| `modules/m1/schemas.py` | ValidationResult, BenchmarkResult, ValidateRequest 스키마 추가 |
| `app/api/v1/m1.py` | POST /validate 엔드포인트 추가 |
| `app/dependencies.py` | `get_ragas_adapter()` 함수 추가 |
| `tests/unit/app/test_m1_api.py` | POST /validate 테스트 추가 |
| `tests/unit/app/test_dependencies.py` | get_ragas_adapter DI 테스트 추가 |
| `tests/unit/modules/test_m1_schemas.py` | ValidationResult, BenchmarkResult, ValidateRequest 테스트 추가 |

### 이 Story에서의 디렉토리 구조 변경

```
core/
└── adapters/
    ├── __init__.py              <- 업데이트 (RAGASAdapter export)
    ├── ragas_adapter.py         <- 신규 생성
    ├── autorag_adapter.py       (기존, 변경 없음)
    └── storage_adapter.py       (기존, 변경 없음)

modules/
└── m1/
    ├── __init__.py              <- 업데이트 (M1Validator export)
    ├── validator.py             <- 신규 생성
    ├── schemas.py               <- 업데이트 (ValidationResult, BenchmarkResult, ValidateRequest 추가)
    ├── service.py               (기존, 변경 없음)
    └── templates.py             (기존, 변경 없음)

app/
├── dependencies.py              <- 업데이트 (get_ragas_adapter 추가)
└── api/
    └── v1/
        └── m1.py                <- 업데이트 (POST /validate 추가)

tests/
├── unit/
│   ├── core/
│   │   └── test_ragas_adapter.py   <- 신규 생성
│   ├── modules/
│   │   ├── test_m1_validator.py    <- 신규 생성
│   │   └── test_m1_schemas.py      <- 업데이트
│   └── app/
│       ├── test_m1_api.py          <- 업데이트
│       └── test_dependencies.py    <- 업데이트
```

## Change Log

| 날짜 | 변경 내용 |
|------|----------|
| 2026-03-01 | Story 2.4 스토리 파일 초기 생성 (SM 작성) |
| 2026-03-01 | Dev 구현 완료: RAGASAdapter, M1Validator, BenchmarkResult, API, DI. 인수 테스트 68/68, 커버리지 96.97%, ruff 통과. Status → review |
