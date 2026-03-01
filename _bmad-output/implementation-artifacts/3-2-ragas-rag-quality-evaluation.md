# Story 3.2: RAGAS 기반 RAG 품질 평가 (Retrieval + Generation)

Status: done

## Story

As a QA 엔지니어,
I want RAG 파이프라인의 검색 성능과 생성 품질을 정량적으로 평가할 수 있기를,
So that Agent의 RAG 품질을 객관적 지표로 파악할 수 있다.

## Acceptance Criteria (BDD)

### AC-1: 메트릭 선택 인터페이스

**Given** 평가 메트릭을 선택해야 할 때
**When** 사용자가 메트릭 선택 화면에 접근하면
**Then** 3개 카테고리(Retrieval, Generation, Security)별 사용 가능한 메트릭 목록이 표시된다
**And** 사용자가 체크박스로 메트릭을 선택/해제할 수 있다

> **구현 범위**: MetricCategory enum과 AVAILABLE_METRICS 매핑 정의. 실제 UI는 Story 3.5 범위.
> 이 AC에서는 프로그래밍 인터페이스(스키마 + 서비스 메서드)를 제공하는 것이 핵심.

### AC-2: Retrieval 메트릭 평가

**Given** Retrieval 메트릭 평가를 실행할 때
**When** Context Precision과 Context Recall을 선택하여 평가를 실행하면
**Then** RAGAS를 통해 Context Precision이 계산된다
**And** RAGAS를 통해 Context Recall이 계산된다
**And** 각 메트릭이 0~1 사이의 정규화된 점수로 반환된다

### AC-3: Generation 메트릭 평가

**Given** Generation 메트릭 평가를 실행할 때
**When** Answer Relevancy와 Faithfulness를 선택하여 평가를 실행하면
**Then** RAGAS를 통해 Answer Relevancy(응답 관련성)가 계산된다
**And** RAGAS를 통해 Faithfulness(사실 충실도)가 계산된다
**And** 각 메트릭이 0~1 사이의 정규화된 점수로 반환된다

### AC-4: LLM 비용 추적 및 성능 분리 측정

**Given** LLM API가 호출될 때
**When** 평가 메트릭이 계산되면
**Then** LLMCostTracker를 통해 호출 비용이 기록된다
**And** 시스템 처리 시간이 LLM API 호출 시간과 분리되어 측정된다 (NFR-P03 검증 가능)

**커버하는 요구사항:** FR-M2-003, FR-M2-005(부분: Precision, Recall), FR-M2-006, 보류사항 #3(LLM 시간 제외), 보류사항 #6(성능 분리 측정)

---

## Tasks / Subtasks

### Task 1: M2 평가 스키마 정의 (AC: #1, #2, #3, #4)

**파일**: `modules/m2/schemas.py` (기존 파일에 추가)

신규 스키마:

**1.1 MetricCategory (Enum)**
```python
class MetricCategory(str, Enum):
    RETRIEVAL = "retrieval"
    GENERATION = "generation"
    SECURITY = "security"
```

**1.2 AvailableMetric (BaseModel)**
```python
class AvailableMetric(BaseModel):
    name: str          # "context_precision" 등
    display_name: str  # "Context Precision" 등
    category: MetricCategory
    source: str        # "ragas", "custom", "promptfoo"
    description: str
```

**1.3 MetricSelectionRequest (BaseModel)**
```python
class MetricSelectionRequest(BaseModel):
    suite_id: UUID
    metric_names: list[str] = Field(..., min_length=1)
    # metric_names는 AVAILABLE_METRICS의 name 값만 허용
```

**1.4 EvaluationResponse (BaseModel)**
```python
class EvaluationResponse(BaseModel):
    evaluation_id: UUID
    suite_id: UUID
    metric_scores: MetricScores  # core/schemas/evaluation_result.py에서 import
    evaluated_metrics: list[str]
    total_cases: int
    llm_cost_usd: float | None = None  # track_call() 반환 record.estimated_cost_usd
    system_time_ms: float
    llm_time_ms: float
    evaluated_at: datetime
```
> `llm_cost_usd`는 `LLMCostTracker.track_call()` 반환값인 `LLMCostRecord.estimated_cost_usd`를 매핑한다.

**1.5 AVAILABLE_METRICS 상수 정의**

모듈 레벨 상수로 3개 카테고리별 메트릭 목록을 정의한다:
```python
AVAILABLE_METRICS: list[AvailableMetric] = [
    # Retrieval (RAGAS)
    AvailableMetric(name="context_precision", display_name="Context Precision", category=MetricCategory.RETRIEVAL, source="ragas", description="검색된 컨텍스트의 정밀도"),
    AvailableMetric(name="context_recall", display_name="Context Recall", category=MetricCategory.RETRIEVAL, source="ragas", description="검색된 컨텍스트의 재현율"),
    # Retrieval (Custom — Story 3.3 범위, 미리 정의만)
    AvailableMetric(name="context_f1", display_name="Context F1", category=MetricCategory.RETRIEVAL, source="custom", description="Context Precision과 Recall의 조화 평균"),
    AvailableMetric(name="ndcg", display_name="NDCG", category=MetricCategory.RETRIEVAL, source="custom", description="순위 기반 검색 품질 (nDCG)"),
    # Generation (RAGAS)
    AvailableMetric(name="answer_relevancy", display_name="Answer Relevancy", category=MetricCategory.GENERATION, source="ragas", description="응답의 관련성"),
    AvailableMetric(name="faithfulness", display_name="Faithfulness", category=MetricCategory.GENERATION, source="ragas", description="응답의 사실 충실도"),
    # Security (Promptfoo — Story 3.4 범위, 미리 정의만)
    AvailableMetric(name="security_redteam", display_name="RED Team Security", category=MetricCategory.SECURITY, source="promptfoo", description="RED팀 보안 테스트"),
]
```

> **주의**: context_f1, ndcg는 Story 3.3에서 구현. security_redteam은 Story 3.4에서 구현.
> 이 Story에서는 RAGAS 4개 메트릭(context_precision, context_recall, answer_relevancy, faithfulness)만 실행 가능.

### Task 2: M2 Evaluator 서비스 구현 (AC: #2, #3, #4)

**파일**: `modules/m2/evaluator.py` (신규 생성)

> **설계 결정**: M2Service에 평가 로직을 직접 추가하지 않고, 별도 M2Evaluator 클래스를 생성한다.
> - M2Service는 이미 TestSuite 관리 역할(Story 3.1)을 담당하고 있다
> - 평가 로직은 RAGASAdapter + LLMCostTracker + 성능 계측이 필요하여 의존성이 다르다
> - M2Evaluator는 M2Service와 동일한 패턴으로 DI를 통해 주입받는다
> - 향후 Story 3.3(커스텀 메트릭), 3.4(RED팀 테스트)에서 M2Evaluator를 확장한다

```python
class M2Evaluator:
    """M2 RAG 품질 평가 서비스.

    RAGASAdapter를 통해 Retrieval/Generation 메트릭을 평가하고,
    LLMCostTracker로 비용을 추적한다.

    Args:
        session: DB 세션 (요청별 DI).
        storage_adapter: S3 스토리지 어댑터.
        ragas_adapter: RAGAS 어댑터 (평가 실행).
        cost_tracker: LLM 비용 추적기.
    """

    def __init__(
        self,
        session: AsyncSession,
        storage_adapter: StorageAdapter,
        ragas_adapter: RAGASAdapter,
        cost_tracker: LLMCostTracker,
    ) -> None:
        ...
```

**2.1 get_available_metrics() -> list[AvailableMetric]** (static)
- AVAILABLE_METRICS 상수를 반환한다.
- category별 필터링 옵션: `get_available_metrics(category: MetricCategory | None = None)`

**2.2 validate_metric_selection(metric_names: list[str]) -> list[str]**
- 요청된 metric_names가 AVAILABLE_METRICS에 존재하는지 검증
- source가 "ragas"인 메트릭만 현재 실행 가능
  - 존재하지 않는 메트릭 이름 → `EvaluationError(UNSUPPORTED_METRIC)` (정의되지 않은 이름)
  - 정의되었으나 source가 "custom"/"promptfoo"인 메트릭 → `EvaluationError(METRIC_NOT_IMPLEMENTED)` (정의되었으나 비활성)
- 유효한 메트릭 이름 리스트 반환

**2.3 run_evaluation(suite_id: UUID, metric_names: list[str]) -> EvaluationResponse**

구현 절차:
1. validate_metric_selection()으로 메트릭 검증
2. M2Service를 통해 TestSuite 로딩 (self._storage_adapter, self._session 사용)
   - 또는 직접 load: DB에서 TestSuiteRecord → S3에서 JSON → TestSuite 파싱
   - **추천**: M2Service.load_test_suite() 패턴을 재사용하되, M2Service 인스턴스를 내부에서 생성하지 않고 동일 로직을 M2Evaluator 내부에 중복 없이 구현
   - **방법**: 공유 헬퍼 함수를 만들거나, service.py의 load_test_suite를 호출
   - **선택**: M2Evaluator 생성자에서 M2Service 인스턴스를 받지 않는다 (순환 의존 방지). 대신 동일한 DB/S3 의존성을 통해 직접 로딩한다
3. 성능 측정 시작: `system_start = time.monotonic()`
4. RAGASAdapter.run_evaluation(cases, metric_names) 호출
   - 이 호출이 LLM API를 사용하므로 비용 추적이 필요
   - **LLM 시간 측정**: run_evaluation 호출 전후로 `llm_start`/`llm_end` 기록
5. 성능 측정 종료: `system_end = time.monotonic()`
   - `total_time = system_end - system_start`
   - `llm_time = llm_end - llm_start` (RAGAS evaluate 호출 시간 = LLM 시간으로 근사)
   - `system_time = total_time - llm_time`
6. LLMCostTracker.track_call() 호출 — 전체 시그니처 준수 필수:
   ```python
   record = await self._cost_tracker.track_call(
       module="m2",
       operation="ragas_evaluation",
       provider="openai",        # 또는 Settings에서 LLM provider 조회
       model="gpt-4o",           # 또는 Settings에서 LLM model 조회
       input_tokens=0,           # RAGAS 내부 관리, 추정 불가 시 0
       output_tokens=0,          # RAGAS 내부 관리, 추정 불가 시 0
   )
   llm_cost_usd = record.estimated_cost_usd  # 반환된 LLMCostRecord에서 비용 추출
   ```
   - RAGAS 결과에서 토큰 사용량을 추출할 수 없으므로 0으로 기록
   - estimated_cost_usd는 토큰 기반 추정이므로, 토큰이 0이면 비용도 0이 됨 (현재 한계)
   - 향후 RAGAS 콜백 연동으로 실제 토큰 추적이 가능해지면 개선
7. MetricScores 생성 (RAGASAdapter.dataset_to_metric_scores 결과에서 aggregate)
   - 여러 TestCase의 점수를 평균하여 aggregate MetricScores 생성
8. EvaluationResponse 반환

**예외 처리:**
- TestSuite 미존재: `EvaluationError(SUITE_NOT_FOUND)`
- S3 로딩 실패: `EvaluationError(SUITE_LOAD_FAILED)`
- RAGAS 실행 실패: `DataGenerationError`를 잡아서 `EvaluationError(EVALUATION_FAILED)`로 변환
  - RAGASAdapter는 `DataGenerationError`를 raise하므로, M2Evaluator에서 이를 잡아 `EvaluationError`로 변환해야 함
  - 이유: M2 모듈의 예외는 `EvaluationError`를 사용 (ADR-008, 모듈별 예외 규칙)
- 메트릭 이름이 AVAILABLE_METRICS에 없음: `EvaluationError(UNSUPPORTED_METRIC)`
- 메트릭이 정의되어 있으나 source가 "custom"/"promptfoo": `EvaluationError(METRIC_NOT_IMPLEMENTED)`

**중요 — RAGASAdapter 예외 변환 설계:**
현재 RAGASAdapter는 모든 예외를 `DataGenerationError`로 변환한다 (M1 범위에서 작성됨).
M2에서 사용할 때는 이 예외를 잡아서 `EvaluationError`로 재변환해야 한다:
```python
try:
    scores = self._ragas_adapter.run_evaluation(cases, metric_names)
except DataGenerationError as e:
    raise EvaluationError(
        message=f"RAGAS 평가 실패: {e.message}",
        error_code="EVALUATION_FAILED",
        details=e.details,
    ) from e
```

> **향후 개선 (이 Story 범위 밖)**: RAGASAdapter의 예외를 `ExternalServiceError`로 변경하고,
> M1/M2 각각의 서비스에서 모듈별 예외로 변환하는 패턴이 더 깔끔하지만,
> 기존 M1 테스트에 영향을 주므로 이 Story에서는 현행 유지.

### Task 3: M2 평가 API 엔드포인트 (AC: #1, #2, #3)

**파일**: `app/api/v1/m2.py` (기존 파일에 추가)

**3.1 GET /metrics**
```python
@router.get("/metrics")
async def get_available_metrics(
    category: MetricCategory | None = None,  # FastAPI가 Enum 유효성 자동 검증 → 422
) -> APIResponse[list[AvailableMetric]]:
    metrics = M2Evaluator.get_available_metrics(category=category)
    return APIResponse(
        status="success",
        data=metrics,
        metadata={"requested_at": datetime.now(timezone.utc).isoformat()},
    )
```
> **주의**: `category`를 `MetricCategory | None`으로 선언하면 FastAPI가 Enum 유효성을 자동 검증한다.
> 유효하지 않은 값(예: `category=invalid`) → FastAPI가 자동으로 422 반환. 수동 변환 불필요.

**3.2 POST /evaluate**
```python
@router.post("/evaluate")
async def run_evaluation(
    request: MetricSelectionRequest,
    session: AsyncSession = Depends(get_db_session),  # noqa: B008
    storage_adapter: StorageAdapter = Depends(get_storage_adapter),  # noqa: B008
    ragas_adapter: RAGASAdapter = Depends(get_ragas_adapter),  # noqa: B008
    cost_tracker: LLMCostTracker = Depends(get_cost_tracker),  # noqa: B008
) -> APIResponse[EvaluationResponse]:
    evaluator = M2Evaluator(
        session=session,
        storage_adapter=storage_adapter,
        ragas_adapter=ragas_adapter,
        cost_tracker=cost_tracker,
    )
    result = await evaluator.run_evaluation(
        suite_id=request.suite_id,
        metric_names=request.metric_names,
    )
    return APIResponse(
        status="success",
        data=result,
        metadata={"requested_at": datetime.now(timezone.utc).isoformat()},
    )
```

> **DI 함수 재사용**: `app/dependencies.py`에 `get_ragas_adapter()`, `get_cost_tracker()` 팩토리 함수가 이미 존재한다. 그대로 `Depends()`로 사용한다.

### Task 4: DI 의존성 배선 (AC: #1, #2, #3, #4)

**파일**: `app/dependencies.py` (수정)

기존 DI 함수가 모두 존재함을 확인. 새로 추가할 것 없음. 아래는 현재 구현 확인용 참조:

**4.1 get_ragas_adapter() — 이미 존재, 재사용**
```python
# app/dependencies.py (현재 코드)
@lru_cache
def get_ragas_adapter() -> RAGASAdapter:
    return RAGASAdapter()
```
> RAGASAdapter는 무인자 생성자. @lru_cache 싱글턴.

**4.2 get_cost_tracker() — 이미 존재, 재사용**

현재 `app/dependencies.py`에 이미 구현되어 있다:
```python
@lru_cache
def get_cost_tracker() -> LLMCostTracker:
    session_factory = get_session_factory()
    return LLMCostTracker(session_factory=session_factory)
```
> **주의**: LLMCostTracker 생성자는 `session_factory: async_sessionmaker[AsyncSession]`을 받는다 (session이 아님).
> `get_session_factory()` 기반 패턴을 사용한다. 이 함수를 그대로 재사용한다.

**4.3 lifespan 확인**
- M2Evaluator는 요청 시 인스턴스화되므로 lifespan 변경 불필요
- RAGASAdapter는 무상태이므로 싱글턴으로 관리해도 되지만, 요청별 생성도 무방

### Task 5: DI 배선 + 스키마 검증 테스트 (AC: #1, #2, #3, #4)

**파일**: `tests/unit/modules/test_m2_evaluator_schemas.py` (신규)

**5.1 MetricCategory 테스트:**
- `test_metric_category_values`: RETRIEVAL="retrieval", GENERATION="generation", SECURITY="security"
- `test_metric_category_from_string`: MetricCategory("retrieval") == MetricCategory.RETRIEVAL

**5.2 AvailableMetric 테스트:**
- `test_available_metric_valid`: 모든 필드 정상 생성
- `test_available_metric_required_fields`: name, display_name, category, source, description 모두 필수

**5.3 MetricSelectionRequest 테스트:**
- `test_metric_selection_valid`: suite_id + metric_names 정상
- `test_metric_selection_empty_metrics`: metric_names=[] → ValidationError (min_length=1)

**5.4 EvaluationResponse 테스트:**
- `test_evaluation_response_valid`: 모든 필드 정상 생성
- `test_evaluation_response_optional_cost`: llm_cost_usd=None 허용

**5.5 AVAILABLE_METRICS 상수 테스트:**
- `test_available_metrics_count`: 7개 메트릭 정의
- `test_available_metrics_categories`: retrieval 4개, generation 2개, security 1개
- `test_available_metrics_ragas_source`: RAGAS source 메트릭 4개 (precision, recall, relevancy, faithfulness)
- `test_available_metrics_unique_names`: 이름 중복 없음

**5.6 DI 배선 테스트:**
- `test_m2evaluator_instantiation`: M2Evaluator(session, storage, ragas, cost_tracker) 정상 생성
- `test_m2evaluator_has_required_methods`: run_evaluation, get_available_metrics, validate_metric_selection 존재
- `test_m2evaluator_dependencies_stored`: 주입된 의존성이 내부 속성에 저장

### Task 6: 단위 테스트 — M2Evaluator 서비스 (AC: #2, #3, #4)

**파일**: `tests/unit/modules/test_m2_evaluator.py` (신규)

**Mock 규칙 (AI-P2 적용):**
```python
from unittest.mock import AsyncMock, MagicMock, create_autospec, patch
from core.adapters.ragas_adapter import RAGASAdapter
from core.adapters.storage_adapter import StorageAdapter
from core.middleware.cost_tracker import LLMCostTracker

mock_ragas = create_autospec(RAGASAdapter, instance=True)
mock_storage = create_autospec(StorageAdapter, instance=True)
mock_session = AsyncMock(spec=AsyncSession)
mock_cost_tracker = create_autospec(LLMCostTracker, instance=True)
```

**6.1 get_available_metrics 테스트:**
- `test_get_available_metrics_all`: 전체 → 7개
- `test_get_available_metrics_retrieval`: category=RETRIEVAL → 4개
- `test_get_available_metrics_generation`: category=GENERATION → 2개
- `test_get_available_metrics_security`: category=SECURITY → 1개

**6.2 validate_metric_selection 테스트:**
- `test_validate_valid_ragas_metrics`: ["context_precision", "faithfulness"] → 성공
- `test_validate_unsupported_metric`: ["nonexistent"] → EvaluationError(UNSUPPORTED_METRIC)
- `test_validate_custom_metric_not_implemented`: ["context_f1"] → EvaluationError(METRIC_NOT_IMPLEMENTED)
- `test_validate_promptfoo_metric_not_implemented`: ["security_redteam"] → EvaluationError(METRIC_NOT_IMPLEMENTED)

**6.3 run_evaluation 테스트:**
- `test_run_evaluation_retrieval_success`:
  - mock_session.get → TestSuiteRecord 반환
  - mock_storage.download → 유효한 TestSuite JSON
  - mock_ragas.run_evaluation → [MetricScores(context_precision=0.85, context_recall=0.9)] 반환
  - 결과: EvaluationResponse, metric_scores.context_precision == 0.85
  - mock_cost_tracker.track_call 호출 확인

- `test_run_evaluation_generation_success`:
  - metric_names = ["answer_relevancy", "faithfulness"]
  - mock_ragas.run_evaluation → [MetricScores(answer_relevancy=0.92, faithfulness=0.88)] 반환
  - 결과: metric_scores.answer_relevancy == 0.92, metric_scores.faithfulness == 0.88

- `test_run_evaluation_all_ragas_metrics`:
  - metric_names = ["context_precision", "context_recall", "answer_relevancy", "faithfulness"]
  - 4개 메트릭 모두 결과에 포함

- `test_run_evaluation_aggregate_multi_case`:
  - 3개 TestCase에 대한 평가 → aggregate(평균) MetricScores 확인
  - 예: case1 precision=0.8, case2 precision=0.9, case3 precision=0.7 → aggregate=0.8

- `test_run_evaluation_suite_not_found`:
  - mock_session.get → None
  - pytest.raises(EvaluationError, match="SUITE_NOT_FOUND")

- `test_run_evaluation_ragas_failure`:
  - mock_ragas.run_evaluation → DataGenerationError raise
  - pytest.raises(EvaluationError, match="EVALUATION_FAILED")
  - DataGenerationError가 EvaluationError로 변환되었는지 확인

- `test_run_evaluation_time_tracking`:
  - 실행 후 EvaluationResponse.system_time_ms >= 0, llm_time_ms >= 0
  - system_time_ms + llm_time_ms 가 대략 total 실행 시간과 일치

- `test_run_evaluation_cost_tracking`:
  - mock_cost_tracker.track_call이 정확한 전체 인자로 호출되었는지 확인
  - module="m2", operation="ragas_evaluation", provider="openai", model="gpt-4o", input_tokens=0, output_tokens=0
  - 반환값 record.estimated_cost_usd가 EvaluationResponse.llm_cost_usd에 매핑되는지 확인

### Task 7: 통합 테스트 — 평가 API (AC: #1, #2, #3)

**파일**: `tests/integration/test_api_m2.py` (기존 파일에 추가)

기존 통합 테스트 패턴(TestClient, dependency_overrides) 참조.

- `test_get_metrics_all`:
  - GET /api/v1/m2/metrics → 200
  - 응답: 7개 메트릭, status="success"

- `test_get_metrics_by_category`:
  - GET /api/v1/m2/metrics?category=retrieval → 200
  - 응답: 4개 메트릭 (retrieval만)

- `test_get_metrics_invalid_category`:
  - GET /api/v1/m2/metrics?category=invalid → 422 (FastAPI Enum 자동 검증)

- `test_run_evaluation_success`:
  - POST /api/v1/m2/evaluate (mock ragas, cost_tracker)
  - 응답: 200, data에 evaluation_id, metric_scores 포함

- `test_run_evaluation_unsupported_metric`:
  - POST /api/v1/m2/evaluate (metric_names=["nonexistent"])
  - 응답: 400, error.code="UNSUPPORTED_METRIC"

- `test_run_evaluation_suite_not_found`:
  - POST /api/v1/m2/evaluate (존재하지 않는 suite_id)
  - 응답: 400, error.code="SUITE_NOT_FOUND"

### Task 8: 품질 검사 실행 (전체)

```bash
black .
ruff check .
pytest --cov=app --cov=core --cov=modules --cov-report=term-missing
```

- 린트 에러 0건 확인
- 기존 테스트 회귀 없음 확인
- 전체 커버리지 80% 이상 유지
- evaluator.py 커버리지 확인

---

## Dev Notes

### Architecture Compliance

#### 어댑터 패턴 준수 (ADR-005, fatal_implications #1)
- `modules/m2/evaluator.py`에서 RAGAS를 **직접 import하지 않는다**
- RAGAS 접근: `RAGASAdapter`를 DI로 주입받아 사용
- RAGASAdapter는 이미 `core/adapters/ragas_adapter.py`에 구현되어 있음
- RAGASAdapter.run_evaluation(cases, metrics)으로 평가 실행
- RAGASAdapter.dataset_to_metric_scores()로 결과 파싱
- RAGASAdapter._SUPPORTED_METRICS: faithfulness, answer_relevancy, context_precision, context_recall

#### 예외 변환 체인 (ADR-008)
- RAGASAdapter → `DataGenerationError` raise (기존 M1 패턴)
- M2Evaluator → `DataGenerationError` 잡아서 `EvaluationError`로 재변환
- 이유: M2 모듈은 `EvaluationError`를 사용 (모듈별 예외 규칙)
- 변환 패턴:
  ```python
  except DataGenerationError as e:
      raise EvaluationError(
          message=f"RAGAS 평가 실패: {e.message}",
          error_code="EVALUATION_FAILED",
          details=e.details,
      ) from e
  ```

#### 의존성 방향 (ADR-001)
- `app/api/v1/m2.py` → `modules/m2/evaluator.py` → `core/adapters/ragas_adapter.py`, `core/middleware/cost_tracker.py`
- `modules/m2/`에서 `modules/m1/`을 import하지 않는다

#### LLM 비용 추적 (ADR-008, fatal_implications #6)
- 모든 RAGAS 평가 호출에 `LLMCostTracker.track_call()` 필수
- RAGAS 내부에서 LLM API를 호출하므로, RAGAS evaluate 호출 = LLM API 호출
- 토큰 사용량: RAGAS가 내부적으로 관리. 현재 추출 불가하므로 0으로 기록
- track_call 전체 인자: `module="m2", operation="ragas_evaluation", provider="openai", model="gpt-4o", input_tokens=0, output_tokens=0`
- 반환값 `record.estimated_cost_usd`를 `EvaluationResponse.llm_cost_usd`에 매핑

#### 성능 분리 측정 (NFR-P03, 보류사항 #3, #6)
- LLM API 호출 시간: RAGAS evaluate() 호출 시간으로 근사
- 시스템 처리 시간: 전체 시간 - LLM 시간
- 구현 패턴:
  ```python
  total_start = time.monotonic()

  # RAGAS 평가 (LLM 호출 포함)
  llm_start = time.monotonic()
  scores = self._ragas_adapter.run_evaluation(cases, metric_names)
  llm_end = time.monotonic()

  total_end = time.monotonic()

  llm_time_ms = (llm_end - llm_start) * 1000
  system_time_ms = ((total_end - total_start) - (llm_end - llm_start)) * 1000
  ```

#### Pydantic v2 스키마 (ADR-002)
- MetricCategory: `str, Enum` 상속 (JSON 직렬화 호환)
- AvailableMetric, MetricSelectionRequest, EvaluationResponse: BaseModel 사용
- `model_config = ConfigDict(...)` 스타일 (v1 `class Config` 금지)
- `@field_validator` 사용 (`@validator` 금지)

### Existing Code References

#### RAGASAdapter (core/adapters/ragas_adapter.py) — 핵심 참조
```python
class RAGASAdapter:
    _SUPPORTED_METRICS: dict[str, tuple[str, str]] = {
        "faithfulness": ("ragas.metrics", "Faithfulness"),
        "answer_relevancy": ("ragas.metrics", "AnswerRelevancy"),
        "context_precision": ("ragas.metrics", "ContextPrecision"),
        "context_recall": ("ragas.metrics", "ContextRecall"),
    }
    _DEFAULT_METRICS: list[str] = ["faithfulness", "answer_relevancy"]

    def run_evaluation(self, cases: list[TestCase], metrics: list[str] | None = None) -> list[MetricScores]:
        ...

    def testcases_to_dataset(self, cases: list[TestCase]) -> object:
        ...

    def dataset_to_metric_scores(self, ragas_result: object) -> list[MetricScores]:
        ...
```

#### MetricScores (core/schemas/evaluation_result.py) — 결과 스키마
```python
class MetricScores(BaseModel):
    context_precision: float | None = Field(default=None, ge=0.0, le=1.0)
    context_recall: float | None = Field(default=None, ge=0.0, le=1.0)
    context_f1: float | None = Field(default=None, ge=0.0, le=1.0)  # Story 3.3
    ndcg: float | None = Field(default=None, ge=0.0, le=1.0)  # Story 3.3
    answer_relevancy: float | None = Field(default=None, ge=0.0, le=1.0)
    faithfulness: float | None = Field(default=None, ge=0.0, le=1.0)
```

#### M2Service (modules/m2/service.py) — TestSuite 로딩 패턴 참조
- `load_test_suite(suite_id)`: DB 레코드 조회 → S3 다운로드 → JSON 파싱 → TestSuite 반환
- M2Evaluator에서 같은 로직이 필요하므로 패턴 재사용 권장
- **방법 1 (추천)**: M2Evaluator 내부에서 동일한 DB/S3 의존성으로 직접 로딩
- **방법 2**: M2Service 인스턴스를 M2Evaluator에 주입 (DI 체인 복잡해짐)
- **방법 3**: 공유 헬퍼 함수를 `modules/m2/` 패키지 레벨로 분리

#### LLMCostTracker (core/middleware/cost_tracker.py) — 비용 추적
```python
class LLMCostTracker:
    async def track_call(
        self, module: str, operation: str, provider: str, model: str,
        input_tokens: int, output_tokens: int,
    ) -> LLMCostRecord:
        ...

    async def check_budget(self, pipeline_run_id: UUID, limit_usd: float) -> bool:
        ...
```

#### M2 기존 스키마 (modules/m2/schemas.py)
이미 정의된 스키마: TestSuiteSummary, TestSuiteUploadRequest, TestSuiteUploadResponse, TestSuiteLoadResponse, AgentEndpointConfig, AgentConnectionResult
→ 이 파일에 MetricCategory, AvailableMetric, MetricSelectionRequest, EvaluationResponse를 추가

#### 기존 DI 함수 (app/dependencies.py) — 모두 이미 존재, 재사용
이미 존재하는 것 (새로 추가할 필요 없음):
- `get_db_session()`: AsyncSession yield (async generator)
- `get_storage_adapter()`: StorageAdapter 싱글턴 (@lru_cache)
- `get_ragas_adapter()`: RAGASAdapter 싱글턴 (@lru_cache) — `RAGASAdapter()` 무인자 생성
- `get_cost_tracker()`: LLMCostTracker 싱글턴 (@lru_cache) — `LLMCostTracker(session_factory=get_session_factory())` 패턴

> **주의**: `get_cost_tracker()`는 `session_factory` (async_sessionmaker)를 사용한다. `session` (AsyncSession)이 아님.
> Task 4 DI 배선에서 이 함수들을 `Depends()`로 그대로 사용한다.

### Project Structure Notes

#### 신규 생성 파일

| 파일 경로 | 설명 |
|-----------|------|
| `modules/m2/evaluator.py` | M2Evaluator 평가 서비스 (run_evaluation, get_available_metrics, validate_metric_selection) |
| `tests/unit/modules/test_m2_evaluator_schemas.py` | 평가 스키마 + DI 배선 테스트 |
| `tests/unit/modules/test_m2_evaluator.py` | M2Evaluator 단위 테스트 |

#### 수정 파일

| 파일 경로 | 변경 내용 |
|-----------|----------|
| `modules/m2/schemas.py` | MetricCategory, AvailableMetric, MetricSelectionRequest, EvaluationResponse, AVAILABLE_METRICS 추가 |
| `app/api/v1/m2.py` | GET /metrics, POST /evaluate 엔드포인트 추가 |
| `app/dependencies.py` | get_ragas_adapter(), get_cost_tracker() DI 팩토리 추가 |
| `tests/integration/test_api_m2.py` | 평가 API 통합 테스트 추가 |

#### 변경 없는 기존 파일 (참조만)

| 파일 경로 | 참조 이유 |
|-----------|----------|
| `core/adapters/ragas_adapter.py` | RAGASAdapter — run_evaluation, _SUPPORTED_METRICS |
| `core/schemas/evaluation_result.py` | MetricScores, EvaluationResult, EvaluationSummary |
| `core/middleware/cost_tracker.py` | LLMCostTracker — track_call, check_budget |
| `core/exceptions.py` | EvaluationError, DataGenerationError (예외 변환 체인) |
| `core/schemas/test_case.py` | TestSuite, TestCase |
| `modules/m2/service.py` | M2Service — load_test_suite 패턴 참조 |
| `app/error_handlers.py` | ARFBaseError → HTTP 응답 변환 |

### References

| 문서 | 경로 | 참조 목적 |
|------|------|----------|
| Project Context | `_bmad-output/project-context.md` | 구현 규칙, 코드 패턴 |
| Architecture | `_bmad-output/planning-artifacts/architecture.md` | ADR-001~009, RAGAS 통합 패턴 |
| PRD | `_bmad-output/planning-artifacts/prd.md` | FR-M2-003, FR-M2-005, FR-M2-006 |
| Epics | `_bmad-output/planning-artifacts/epics.md` | Story 3.2 AC (616~647줄) |
| CLAUDE.md | 프로젝트 루트 `CLAUDE.md` | critical_rules, fatal_implications |
| Story 3.1 | `_bmad-output/implementation-artifacts/3-1-testsuite-loading-agent-endpoint.md` | M2Service 패턴, DI 배선 |

### Technical Notes

#### RAGAS 메트릭 평가 흐름 (M2 관점)

```
1. 사용자가 메트릭 선택 (metric_names)
2. M2Evaluator.run_evaluation(suite_id, metric_names) 호출
3. TestSuite 로딩 (DB → S3 → JSON 파싱)
4. TestCase 리스트 추출
5. RAGASAdapter.run_evaluation(cases, metric_names) 호출
   → 내부적으로:
   a. testcases_to_dataset(): TestCase → RAGAS SingleTurnSample/EvaluationDataset
   b. _get_metrics(): 메트릭 이름 → RAGAS 메트릭 인스턴스 생성
   c. ragas.evaluate(dataset, metrics): RAGAS 평가 실행 (LLM API 호출 발생)
   d. dataset_to_metric_scores(): RAGAS 결과 → MetricScores 리스트
6. MetricScores 리스트를 aggregate (평균)
7. EvaluationResponse 구성하여 반환
```

#### Aggregate MetricScores 계산 방법

여러 TestCase에 대한 MetricScores를 하나의 aggregate MetricScores로 합산:
```python
def _aggregate_scores(self, scores_list: list[MetricScores]) -> MetricScores:
    """MetricScores 리스트를 평균하여 aggregate를 생성한다."""
    if not scores_list:
        return MetricScores()

    def _avg(values: list[float | None]) -> float | None:
        valid = [v for v in values if v is not None]
        return sum(valid) / len(valid) if valid else None

    return MetricScores(
        context_precision=_avg([s.context_precision for s in scores_list]),
        context_recall=_avg([s.context_recall for s in scores_list]),
        answer_relevancy=_avg([s.answer_relevancy for s in scores_list]),
        faithfulness=_avg([s.faithfulness for s in scores_list]),
        context_f1=None,  # Story 3.3
        ndcg=None,  # Story 3.3
    )
```

#### M2Evaluator vs M2Service 설계 분리

| 클래스 | 역할 | 의존성 | Story |
|--------|------|--------|-------|
| M2Service | TestSuite 관리 (로딩, 업로드, 요약, Agent ping) | session, storage_adapter | 3.1 |
| M2Evaluator | RAG 품질 평가 (RAGAS 메트릭) | session, storage, ragas, cost_tracker | 3.2 |

분리 이유:
- 단일 책임 원칙: TestSuite 관리와 평가 실행은 별개 관심사
- 의존성 차이: M2Evaluator는 RAGASAdapter, LLMCostTracker가 추가로 필요
- 확장성: Story 3.3(커스텀 메트릭), 3.4(RED팀)에서 M2Evaluator를 확장

#### Mock 계약 검증 강화 (AI-P2 적용)

```python
# RAGASAdapter Mock — spec으로 실제 메서드 시그니처 검증
mock_ragas = create_autospec(RAGASAdapter, instance=True)
mock_ragas.run_evaluation.return_value = [
    MetricScores(context_precision=0.85, context_recall=0.9)
]

# LLMCostTracker Mock
mock_cost_tracker = create_autospec(LLMCostTracker, instance=True)
mock_cost_tracker.track_call = AsyncMock()
```

#### LLMCostTracker 생성자 확인 사항

Dev는 구현 전에 `core/middleware/cost_tracker.py`의 LLMCostTracker 생성자 시그니처를 확인해야 한다:
- `LLMCostTracker(session)` 인지 `LLMCostTracker()` 인지
- track_call이 sync인지 async인지
- 이에 따라 DI 팩토리와 Mock 구성이 달라짐

---

## Dev Agent Record
### Agent Model Used
(Dev 에이전트 작업 후 기록)

### Completion Notes List
(Dev 에이전트 작업 후 기록)

### Change Log
| 변경 | 사유 |
|------|------|
| (작업 후 기록) | |

### File List
(Dev 에이전트 작업 후 생성된 파일 목록)
