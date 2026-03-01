# Story 2.6: M2로 TestSuite 전달 API (ISynthToTest)

Status: done

## Story

As a AI Agent 개발자,
I want 검증을 통과한 테스트케이스를 M2 테스트 모듈로 자동 전달할 수 있기를,
So that 생성한 테스트 데이터로 바로 평가를 시작할 수 있다.

## Acceptance Criteria (BDD)

### AC-1: 검증 통과 TestCase만 필터링하여 전달

**Given** 검증 완료된 TestSuite가 있을 때
**When** POST /api/v1/transfer/testcases API를 호출하면
**Then** 검증 통과(PASSED) 테스트케이스만 TestSuite에 포함되어 전달된다
**And** Request Body의 TestCase 스키마 배열에 대한 유효성 검증이 수행된다
**And** 유효한 데이터가 저장소(S3 `test-suites/` 경로)에 JSON으로 저장된다
**And** test_suites DB 테이블에 메타데이터가 기록된다

### AC-2: 전달 결과 APIResponse 반환

**Given** 전달이 완료되었을 때
**When** 응답을 확인하면
**Then** 전달 결과(성공/실패, 전달 건수, 필터링 건수, S3 경로)가 APIResponse 형식으로 반환된다
**And** 전달 상세(원본/PASSED/제외 건수)가 TransferTestCasesResponse의 data 필드에 포함된다

> **범위 노트**: epics.md 원문의 "전달 결과가 사용자에게 표시된다"는 Streamlit UI 구현이 필요하며, Story 2.7 (M1 Streamlit UI 페이지)에서 구현한다. 이 Story에서는 API 응답으로 전달 결과를 반환하는 것까지만 범위에 포함.

**커버하는 요구사항:** FR-M1-009, FR-API-001

---

## Tasks / Subtasks

### Task 1: Transfer 요청/응답 스키마 정의 (AC: #1, #2)

전달 API의 요청/응답 Pydantic v2 스키마를 정의한다.

- [x] Task 1.1: `modules/m1/schemas.py`에 Transfer 관련 스키마 추가
  - `TransferTestCasesRequest` Pydantic 모델:
    - `experiment_id: UUID` — 실험 ID (experiments FK)
    - `suite_name: str = Field(..., min_length=1, max_length=255)` — TestSuite 이름
    - `test_cases: list[TestCase]` — 전달할 TestCase 배열
    - `@field_validator("test_cases")`: test_cases가 빈 리스트이면 ValueError
  - `TransferTestCasesResponse` Pydantic 모델:
    - `suite_id: UUID` — 생성된 TestSuite ID
    - `artifact_path: str` — S3 저장 경로 (`test-suites/{suite_id}.json`)
    - `total_received: int` — 수신된 전체 TestCase 수
    - `total_passed: int` — PASSED 필터 후 포함된 TestCase 수
    - `total_excluded: int` — 제외된 TestCase 수 (FAILED/PENDING)
    - 계산 검증: `total_received == total_passed + total_excluded`

- [x] Task 1.2: 단위 테스트 — `tests/unit/modules/test_m1_schemas.py`에 추가
  - TransferTestCasesRequest: 빈 test_cases → ValueError 검증
  - TransferTestCasesRequest: 정상 생성 검증
  - TransferTestCasesResponse: 정상 생성 검증
  - TransferTestCasesResponse: 필드 값 정합성 확인

---

### Task 2: Transfer Service 비즈니스 로직 (AC: #1, #2)

M1에서 M2로 TestSuite를 전달하는 비즈니스 로직을 구현한다.

- [x] Task 2.1: `modules/m1/service.py`에 M1Service.transfer_to_m2() 메서드 추가
  - `async def transfer_to_m2(self, request: TransferTestCasesRequest) -> TransferTestCasesResponse`
  - 전체 흐름:
    1. Request Body의 test_cases 유효성 검증 (Pydantic 자동 처리)
    2. PASSED 필터링: `[tc for tc in request.test_cases if tc.validation_status == ValidationStatus.PASSED]`
    3. PASSED가 0건이면 DataGenerationError 발생 (전달할 데이터 없음)
    4. 필터링된 TestCase로 TestSuite 스키마 생성 (신규 UUID)
    5. TestSuite를 JSON으로 직렬화하여 S3에 업로드
       - S3 경로: `test-suites/{suite_id}.json`
       - `StorageAdapter.upload(bucket, key, json_data)` 호출
    6. test_suites DB 테이블에 메타데이터 저장
       - TestSuiteRecord(id=suite_id, experiment_id, name, total_cases, artifact_path)
    7. TransferTestCasesResponse 반환

  - **에러 처리**: StorageError / SQLAlchemyError → DataGenerationError로 래핑
  - **의존성**: M1Service에 이미 주입된 StorageAdapter, AsyncSession 사용
  - **모듈 간 통신 규칙**: 이 메서드는 `modules/m1/` 내부에서 M1 도메인 로직으로 처리. M2 모듈을 직접 import하지 않는다. API 레벨(`app/api/v1/transfer.py`)에서 엔드포인트로 노출하면, Streamlit이나 파이프라인 오케스트레이터가 이 API를 호출하여 M2에 데이터를 전달한다.

- [x] Task 2.2: 단위 테스트 — `tests/unit/modules/test_m1_service.py`에 추가
  - **transfer_to_m2 정상 흐름:**
    - 5건 TestCase (3건 PASSED, 2건 FAILED) → PASSED 3건만 TestSuite에 포함 검증
    - TransferTestCasesResponse.total_received == 5 검증
    - TransferTestCasesResponse.total_passed == 3 검증
    - TransferTestCasesResponse.total_excluded == 2 검증
    - S3 업로드 호출 검증 (bucket, key, data)
    - DB 저장 호출 검증 (TestSuiteRecord)
  - **전부 FAILED 시:**
    - 모든 TestCase가 FAILED → DataGenerationError 발생 검증
    - error_code: "NO_PASSED_TESTCASES"
  - **전부 PASSED 시:**
    - total_excluded == 0 검증
  - **PENDING 포함 시:**
    - PENDING 상태도 제외 대상 → total_excluded에 포함 검증
  - **S3 저장 실패 시:**
    - StorageError → DataGenerationError 래핑 검증
  - Mock 범위: StorageAdapter, DB Session → Mock 허용 (외부 서비스). TestCase, TestSuite, TransferTestCasesRequest → 실제 객체 사용

---

### Task 3: Transfer API 엔드포인트 (AC: #1, #2)

POST /api/v1/transfer/testcases 엔드포인트를 구현한다.

- [x] Task 3.1: `app/api/v1/transfer.py` 구현
  - 기존 placeholder 파일을 실제 라우터로 대체
  - `router = APIRouter()`
  - `POST /testcases` 엔드포인트:
    ```python
    @router.post("/testcases")
    async def transfer_testcases(
        request: TransferTestCasesRequest,
        session: AsyncSession = Depends(get_db_session),
        storage_adapter: StorageAdapter = Depends(get_storage_adapter),
        autorag_adapter: AutoRAGAdapter = Depends(get_autorag_adapter),
        cost_tracker: LLMCostTracker = Depends(get_cost_tracker),
        settings: Settings = Depends(get_settings),
    ) -> APIResponse[TransferTestCasesResponse]:
        # 1. experiment_id 존재 확인 (DB 조회)
        # 2. M1Service 인스턴스 생성 (4개 의존성 모두 전달)
        #    service = M1Service(
        #        session=session,
        #        autorag_adapter=autorag_adapter,
        #        cost_tracker=cost_tracker,
        #        storage_adapter=storage_adapter,
        #    )
        # 3. M1Service.transfer_to_m2(request) 호출
        # 4. APIResponse(status="success", data=result) 반환
    ```
  - **설계 결정**: M1Service는 생성자에서 autorag_adapter, cost_tracker를 필수로 받으므로, transfer API에서도 전체 DI를 주입한다. 이는 M1Service의 단일 인스턴스 생성 방식을 유지하기 위함이다.

- [x] Task 3.2: `app/api/router.py` 업데이트
  - transfer_router를 v1_router에 include
  - `from app.api.v1.transfer import router as transfer_router`
  - `v1_router.include_router(transfer_router, prefix="/transfer", tags=["transfer"])`

- [x] Task 3.3: 단위 테스트 — `tests/unit/app/test_transfer_api.py` 신규 생성
  - **POST /api/v1/transfer/testcases:**
    - 정상 요청 (혼합 PASSED/FAILED) → TransferTestCasesResponse 반환, total_passed 검증
    - 빈 test_cases → 422 Validation Error
    - 전부 FAILED → 400 에러 (DataGenerationError: NO_PASSED_TESTCASES)
    - experiment_id 미존재 → 400 에러 (EXPERIMENT_NOT_FOUND)
    - APIResponse 형식 준수 검증 (status, data, metadata)
  - Mock 범위: DB Session, StorageAdapter, AutoRAGAdapter, LLMCostTracker → Mock 허용 (외부 서비스)

---

### Task 4: DI 배선 업데이트 및 검증 (AC: #1)

- [x] Task 4.1: Transfer API에서 M1Service DI 확인
  - get_autorag_adapter, get_cost_tracker, get_storage_adapter, get_db_session이 transfer.py에서 정상 주입되는지 확인
  - M1Service 인스턴스가 transfer_to_m2에 필요한 의존성(session, storage_adapter)을 올바르게 사용하는지 확인

- [x] Task 4.2: 라우터 등록 검증 테스트 — `tests/unit/app/test_transfer_api.py`에 추가 (Task 3.3과 같은 파일)
  - transfer_router가 v1_router에 정상 등록되었는지 확인 — test_transfer_api.py에서 검증
  - POST /api/v1/transfer/testcases 경로가 등록된 라우트에 포함되는지 확인
  - **주의**: `test_dependencies.py`에는 DI 함수(get_db_session, get_storage_adapter 등) 관련 테스트만 포함한다. 라우터 등록 검증은 test_transfer_api.py에서 수행한다.

---

### Task 5: 전체 품질 검사 (AC: #1~#2)

- [x] Task 5.1: 린트 + 포매팅 검사
  ```bash
  black .
  ruff check .
  ```

- [x] Task 5.2: 전체 테스트 + 커버리지 실행
  ```bash
  pytest --cov=app --cov=core --cov=modules --cov-report=term-missing
  ```
  - 기존 Story 1.1~2.5 테스트 리그레션 없음 확인
  - 커버리지 80% 이상 유지 확인

---

## Dev Notes

### Architecture Notes

#### ADR-001: 모듈러 모놀리스 — 의존성 방향

이 Story의 의존성:
```
app/api/v1/transfer.py             ← modules/m1/service.py (M1Service)
                                     ← modules/m1/schemas.py (TransferTestCasesRequest, TransferTestCasesResponse)
                                     ← core/schemas/response.py (APIResponse)
                                     ← core/schemas/test_case.py (TestCase, ValidationStatus)
                                     ← app/dependencies.py (DI 함수들)

modules/m1/service.py (transfer_to_m2) ← core/adapters/storage_adapter.py (StorageAdapter, DI)
                                         ← core/schemas/test_case.py (TestCase, TestSuite, ValidationStatus)
                                         ← core/models/test_suite.py (TestSuiteRecord)
                                         ← modules/m1/schemas.py (TransferTestCasesRequest, TransferTestCasesResponse)
```

의존성 방향: `app` → `modules` → `core` (정방향). 역방향 참조 없음.

#### ADR-003: 모듈 간 통신 패턴 — ISynthToTest 구현 방식

**핵심**: 이 Story는 ISynthToTest (M1→M2) 인터페이스를 구현한다.

아키텍처 결정(ADR-003):
- `ISynthToTest` = FastAPI 엔드포인트 + Service 레이어 함수 호출
- Streamlit → FastAPI는 HTTP 통신 (별도 프로세스)
- FastAPI 내부 모듈 간은 Service 레이어의 함수 호출 (네트워크 오버헤드 없음)

**구현 패턴**:
```
[Streamlit UI "테스트 실행으로 전달" 버튼]
  → HTTP POST /api/v1/transfer/testcases
    → app/api/v1/transfer.py (API 레이어)
      → M1Service.transfer_to_m2() (Service 레이어)
        → PASSED 필터링
        → StorageAdapter.upload() (S3 저장)
        → TestSuiteRecord DB 저장
      ← TransferTestCasesResponse 반환
    ← APIResponse 반환
  ← HTTP 200 + JSON 응답
```

M1 → M2 간의 실제 데이터 전달은 S3를 통한 간접 전달이다:
1. M1이 검증된 TestSuite를 S3에 저장 (`test-suites/{suite_id}.json`)
2. M2가 해당 S3 경로를 읽어 TestSuite를 로딩 (Story 3.1에서 구현)

**modules/m1/에서 modules/m2/를 직접 import하지 않는다** — 이것이 핵심 제약이다.

#### ADR-005: 외부 라이브러리 격리 전략

Transfer 로직에서 외부 서비스 접근:
- S3 저장: StorageAdapter (DI) → OK
- DB 저장: AsyncSession (DI) → OK
- AutoRAG/RAGAS: 미사용 → 해당 없음

#### S3 저장 경로 규약

architecture.md 버킷 구조:
```
test-suites/{suite_id}.json       # M1→M2 전달 TestSuite
```

Story 2.5의 process_batch()에서 동일한 경로 규약을 사용하고 있으며,
이 Story에서도 동일한 패턴을 따른다.

### Technical Requirements

#### PASSED 필터링 로직

M1Validator (Story 2.4)가 설정한 ValidationStatus를 기반으로 필터링한다:

```python
from core.schemas.test_case import ValidationStatus

passed_cases = [
    tc for tc in request.test_cases
    if tc.validation_status == ValidationStatus.PASSED
]
```

- `PASSED`: 포함 (RAGAS 품질 검증 통과)
- `FAILED`: 제외 (품질 미달 또는 스키마 유효성 실패)
- `PENDING`: 제외 (아직 검증 미실행)

0건이면 전달 불가 → DataGenerationError 발생.

#### TestSuite S3 저장 패턴

Story 2.5의 process_batch()와 동일한 패턴:

```python
from uuid import uuid4
from core.schemas.test_case import TestSuite

suite_id = uuid4()
test_suite = TestSuite(id=suite_id, name=suite_name, test_cases=passed_cases)
artifact_path = f"test-suites/{suite_id}.json"
suite_json = test_suite.model_dump_json()

storage_adapter.upload(
    storage_adapter.default_bucket,
    artifact_path,
    suite_json,
)
```

#### TestSuiteRecord DB 저장 패턴

Story 2.5에서 구현된 TestSuiteRecord ORM 모델을 재사용:

```python
from core.models.test_suite import TestSuiteRecord

record = TestSuiteRecord(
    id=suite_id,  # TimestampMixin이 별도 UUID를 생성하지 않도록 명시적으로 지정 (응답 ID와 DB ID 일치 보장)
    experiment_id=request.experiment_id,
    name=request.suite_name,
    total_cases=len(passed_cases),
    artifact_path=artifact_path,
)
session.add(record)
await session.commit()
```

#### Experiment 존재 확인 패턴

Story 2.5의 batch API와 동일한 패턴:

```python
from core.models.experiment import Experiment

experiment = await session.get(Experiment, request.experiment_id)
if experiment is None:
    raise DataGenerationError(
        message=f"실험을 찾을 수 없습니다: {request.experiment_id}",
        error_code="EXPERIMENT_NOT_FOUND",
        details={"experiment_id": str(request.experiment_id)},
    )
```

### Library/Framework Requirements

이 Story에서 새로 사용하는 외부 라이브러리는 없다. 기존 구현체를 재사용한다:
- FastAPI (API 라우터, DI)
- Pydantic v2 (요청/응답 스키마)
- SQLAlchemy 2.0 async (DB 세션, ORM)
- boto3 (StorageAdapter 경유)

### File Structure

```
modules/
└── m1/
    ├── schemas.py               <- 업데이트 (TransferTestCasesRequest, TransferTestCasesResponse 추가)
    └── service.py               <- 업데이트 (M1Service.transfer_to_m2 메서드 추가)

app/
└── api/
    ├── router.py                <- 업데이트 (transfer_router include 추가)
    └── v1/
        └── transfer.py          <- 재작성 (placeholder → 실제 라우터 구현)

tests/
└── unit/
    ├── modules/
    │   ├── test_m1_service.py   <- 업데이트 (transfer_to_m2 테스트 추가)
    │   └── test_m1_schemas.py   <- 업데이트 (Transfer 스키마 테스트 추가)
    └── app/
        ├── test_transfer_api.py <- 신규 생성 (라우터 등록 검증 포함)
        └── test_dependencies.py <- 업데이트 (DI 함수 관련 테스트만, 라우터 등록 검증은 test_transfer_api.py에서)
```

### Testing Requirements

#### TDD 순서 (red -> green -> refactor)

**Phase 1: 스키마 (Task 1.2 -> Task 1.1)**
1. RED: TransferTestCasesRequest, TransferTestCasesResponse 유효성 테스트 -> 실패
2. GREEN: schemas.py Transfer 스키마 구현 -> 통과
3. REFACTOR: 정리

**Phase 2: 비즈니스 로직 (Task 2.2 -> Task 2.1)**
1. RED: transfer_to_m2 오케스트레이션 테스트 -> 실패
2. GREEN: M1Service.transfer_to_m2 구현 -> 통과
3. REFACTOR: 정리

**Phase 3: API (Task 3.3 -> Task 3.1, 3.2)**
1. RED: POST /api/v1/transfer/testcases 테스트 -> 실패
2. GREEN: transfer.py + router.py 업데이트 -> 통과
3. REFACTOR: 정리

**Phase 4: DI (Task 4.2 -> Task 4.1)**
1. RED: DI 검증 테스트 -> 실패 (필요 시)
2. GREEN: 배선 수정 -> 통과
3. REFACTOR: 정리

#### Mock 사용 범위

| 대상 | Mock 허용 여부 | 이유 |
|------|-------------|------|
| `StorageAdapter` (upload) | **허용** | 외부 서비스 (S3/MinIO) |
| `DB Session` (AsyncSession) | **허용** | 외부 DB 의존 |
| `AutoRAGAdapter` | **허용** | 외부 라이브러리 래퍼 (M1Service 생성자 필수) |
| `LLMCostTracker` | **허용** | 외부 DB 세션 의존 (M1Service 생성자 필수) |
| `TestCase`, `TestSuite` | **금지** | 내부 스키마. 실제 인스턴스 사용 |
| `TransferTestCasesRequest/Response` | **금지** | 내부 스키마 |
| `TestSuiteRecord` | **금지** | 내부 ORM 모델 (인스턴스 생성만 테스트) |
| `DataGenerationError` | **금지** | 내부 예외 클래스 |
| `M1Service` | **금지** | 내부 모듈. AutoRAGAdapter/StorageAdapter mock으로 간접 테스트 |
| `M1Validator` | **금지** | 내부 모듈. transfer_to_m2에서 직접 호출하지 않음 |

#### 테스트 픽스처 구조

```python
import pytest
from uuid import uuid4

from core.schemas.test_case import (
    TestCase, TestCaseInput, TestCaseExpectedOutput,
    TestType, ValidationStatus, TestSuite,
)
from modules.m1.schemas import TransferTestCasesRequest, TransferTestCasesResponse


@pytest.fixture
def passed_test_case():
    """PASSED 상태 TestCase."""
    return TestCase(
        input=TestCaseInput(
            query="RAG 시스템의 정확도를 어떻게 측정하나요?",
            context=["RAG 시스템은 검색과 생성을 결합한 아키텍처입니다."],
        ),
        expected_output=TestCaseExpectedOutput(
            response="RAG 시스템의 정확도는 여러 메트릭으로 측정합니다.",
            retrieval_gt=["doc_1"],
        ),
        test_type=TestType.TESTING,
        validation_status=ValidationStatus.PASSED,
    )


@pytest.fixture
def failed_test_case():
    """FAILED 상태 TestCase."""
    return TestCase(
        input=TestCaseInput(
            query="실패한 테스트케이스입니다.",
            context=["컨텍스트"],
        ),
        expected_output=TestCaseExpectedOutput(
            response="응답",
        ),
        test_type=TestType.TESTING,
        validation_status=ValidationStatus.FAILED,
    )


@pytest.fixture
def pending_test_case():
    """PENDING 상태 TestCase."""
    return TestCase(
        input=TestCaseInput(
            query="검증 대기 중인 테스트케이스입니다.",
            context=["컨텍스트"],
        ),
        expected_output=TestCaseExpectedOutput(
            response="응답",
        ),
        test_type=TestType.TESTING,
        validation_status=ValidationStatus.PENDING,
    )


@pytest.fixture
def mixed_test_cases(passed_test_case, failed_test_case, pending_test_case):
    """PASSED/FAILED/PENDING 혼합 TestCase 목록."""
    return [
        passed_test_case,
        failed_test_case,
        passed_test_case,  # 2번째 PASSED
        pending_test_case,
        passed_test_case,  # 3번째 PASSED
    ]


@pytest.fixture
def transfer_request(mixed_test_cases):
    """Transfer 요청 픽스처."""
    return TransferTestCasesRequest(
        experiment_id=uuid4(),
        suite_name="M2 전달용 TestSuite",
        test_cases=mixed_test_cases,
    )
```

### Previous Story Intelligence

#### Story 2.5 (process_batch) 학습 사항 — 핵심 재사용 패턴
- **S3 저장 패턴**: TestSuite.model_dump_json() → StorageAdapter.upload() — 동일 패턴 재사용
- **TestSuiteRecord DB 저장**: session.add() + session.commit() — 동일 패턴 재사용
- **experiment_id 검증**: session.get(Experiment, id) — 동일 패턴 재사용
- **에러 처리**: DataGenerationError로 통합 — 동일 패턴 재사용
- **DI 패턴**: @lru_cache 싱글턴 + Depends() — 동일 패턴 재사용

#### Story 2.4 (M1Validator) 학습 사항
- **ValidationStatus 판정**: RAGAS 기반 PASSED/FAILED 판정은 Story 2.4에서 완료
- **이 Story에서는 판정 결과만 활용**: validation_status == PASSED 필터링만 수행
- M1Validator를 직접 호출하지 않음 — 이미 검증된 TestCase만 수신

#### Story 2.3 (M1Service) 학습 사항
- **M1Service 구조**: 생성자에서 session, autorag_adapter, cost_tracker, storage_adapter를 DI
- **메서드 추가 패턴**: process_batch()와 동일하게 M1Service에 transfer_to_m2() 메서드 추가
- **이유**: 같은 의존성(session, storage_adapter)을 공유, 클래스 수 최소화

### 설계 결정 사항

1. **M1Service에 transfer_to_m2 메서드 추가**: 별도 TransferService를 만들지 않고, 기존 M1Service에 메서드를 추가한다.
   - 이유: process_batch()와 동일한 의존성(session, storage_adapter)을 공유
   - 이유: 별도 Service 클래스를 만들면 불필요한 DI 복잡도 증가
   - 트레이드오프: M1Service의 책임이 늘어나지만, Transfer는 M1 도메인의 "전달" 기능으로 응집도 유지

2. **PASSED 필터링은 서비스에서 수행**: API 레이어가 아닌 Service 레이어에서 PASSED 필터링을 수행한다.
   - 이유: 비즈니스 로직이므로 Service 레이어에 배치
   - 이유: Celery 파이프라인에서도 동일 로직을 재사용할 수 있음

3. **PASSED 0건 시 에러 반환**: 빈 TestSuite를 생성하지 않고 에러를 반환한다.
   - 이유: TestSuite validator가 "최소 1개 TestCase 필수"를 강제하고 있음
   - 이유: M2에 빈 데이터를 전달하는 것은 무의미

4. **Transfer API는 동기 처리**: Celery 비동기 작업이 아닌 동기 API로 구현한다.
   - 이유: Transfer는 PASSED 필터링 + S3 업로드 + DB 저장만 수행하며, LLM 호출 없음
   - 이유: 10,000건 TestSuite도 JSON 직렬화 + S3 업로드로 수 초 이내 처리 가능
   - 이유: 비동기 처리 시 불필요한 복잡도 증가 (Celery 작업 + 진행률 추적)

5. **전달 결과에 필터링 상세 포함**: total_received, total_passed, total_excluded를 반환하여 사용자가 어떤 TestCase가 제외되었는지 파악할 수 있게 한다.
   - 이유: 원본 대비 전달된 건수 차이를 명확히 전달
   - 이유: Streamlit UI에서 "N건 중 M건 전달됨" 표시에 활용

6. **transfer.py에 transfer_testcases만 구현**: Story 3.6 (ITestToOptimize), Story 4.6 (IOptimizeToSynth)의 엔드포인트는 해당 Story에서 추가한다. 이 Story에서는 ISynthToTest만 구현.

7. **M1Service 전체 DI 주입**: transfer_to_m2는 autorag_adapter, cost_tracker를 사용하지 않지만, M1Service 생성자가 이를 필수로 요구하므로 전체 DI를 주입한다.
   - 대안: transfer_to_m2에 필요한 의존성만 받는 별도 클래스 생성 → 과도한 분리
   - 대안: M1Service 생성자에서 선택적 매개변수로 변경 → 기존 코드 영향

### fatal_implications Compliance

| # | 규칙 | 이 Story에서의 적용 | 위반 위험 |
|---|------|-------------------|----------|
| 1 | `modules/`에서 외부 라이브러리 직접 import 금지 | `modules/m1/service.py`에서 boto3 직접 import 절대 금지. StorageAdapter DI로 S3 접근 | **준수 필수** |
| 2 | 모듈 간 직접 import 금지 | **핵심**: `modules/m1/`에서 `modules/m2/` import 절대 금지. transfer_to_m2는 M1 도메인 내부 로직으로 처리, M2로의 실제 연결은 API 레벨에서 수행 | **핵심 -- 반드시 준수** |
| 3 | 내부 스키마 없이 외부 데이터 형식 전달 금지 | TestSuite Pydantic 스키마로 JSON 직렬화. 외부 형식 사용 없음 | **준수 필수** |
| 4 | Celery 작업에 대용량 데이터 직접 전달 금지 | 이 Story에서 Celery 미사용 (동기 API). 해당 없음 | 없음 |
| 5 | ARFBaseError 계층 사용하지 않는 예외 처리 금지 | DataGenerationError(ARFBaseError 하위) 사용 | **준수 필수** |
| 6 | LLMCostTracker 없이 LLM API 호출 금지 | LLM API 호출 없음. 해당 없음 | 없음 |
| 7 | Mock으로 내부 모듈 테스트 금지 | StorageAdapter, DB Session만 Mock. TestCase/TestSuite/M1Service는 실제 객체 | **주의 -- 준수 필수** |
| 8 | MinIO Python SDK 사용 금지 | StorageAdapter(boto3)만 사용 | **자동 준수** |
| 9 | Streamlit에서 DB/S3 직접 접근 금지 | Streamlit은 HTTP API를 통해 transfer 호출 | **자동 준수** |
| 10 | 테스트 없이 코드 커밋 금지 | TDD (red -> green -> refactor) 필수 | **필수 준수** |

### 이 Story의 범위와 후속 Story 관계

| 이 Story에서 하는 것 | 하지 않는 것 (후속 Story) |
|---------------------|-------------------------|
| POST /api/v1/transfer/testcases 엔드포인트 | POST /api/v1/transfer/results — Story 3.6 |
| PASSED 필터링 + S3 저장 + DB 메타데이터 | POST /api/v1/transfer/feedback — Story 4.6 |
| transfer_router를 v1_router에 등록 | M2에서 TestSuite 로딩 — Story 3.1 |
| TransferTestCasesRequest/Response 스키마 | Streamlit UI "전달" 버튼 — Story 2.7 |
| M1Service.transfer_to_m2 메서드 | 파이프라인 자동 트리거 — Story 5.1 |
| 동기 API 처리 (LLM 미호출) | 전달 결과 알림 — 별도 기능 |

### Epic 1 회고 액션 아이템 반영

| ID | 항목 | Story 2.6 적용 |
|----|------|---------------|
| AI-P2 | 인수 테스트 파일 분할 (AC 3+이면 분할, 300줄 이하) | AC 2개이므로 단일 파일 유지 |
| AI-P3 | Dev 자기 검증에 lifespan 통합 확인 | transfer.py 라우터는 router.py에서 include. lifespan 등록 불필요 (라우터 등록만). 확인 항목: router.py에서 transfer_router가 include되어 있는지 |
| AI-C1 | 외부 라이브러리 API 조사를 SM Step 1에서 수행 | 새로운 외부 라이브러리 없음. 기존 StorageAdapter, SQLAlchemy 패턴 재사용 |
| AI-C2 | 어댑터 패턴 검증 첫 번째 항목 | Step 3 코드 리뷰 체크리스트 첫 항목: "modules/m1/service.py의 transfer_to_m2에서 modules/m2/ import가 없는가?" |
| AI-C3 | TEA 스코어 90 이상 유지 | Step 2.5 TEA 리뷰 시 확인 |

### Project Structure Notes

#### Transfer API 배치 규칙 (app/api/v1/transfer.py)
- `POST /api/v1/transfer/testcases` — ISynthToTest (M1→M2), 이 Story
- `POST /api/v1/transfer/results` — ITestToOptimize (M2→M3), Story 3.6
- `POST /api/v1/transfer/feedback` — IOptimizeToSynth (M3→M1), Story 4.6

이 파일은 3개의 모듈 간 전달 API를 모두 담는 구조이다.
각 Story에서 해당 엔드포인트를 추가한다.

### References

| 문서 | 경로 | 참조 섹션 |
|------|------|----------|
| architecture.md | `_bmad-output/planning-artifacts/architecture.md` | ADR-003 (모듈 간 통신 패턴, ISynthToTest 구현), ADR-001 (모듈러 모놀리스), ADR-005 (어댑터 격리), S3 버킷 구조 |
| project-context.md | `_bmad-output/project-context.md` | Section 2.3 (모듈 간 통신 규칙), Section 3.1 (APIResponse), Section 7.3 (S3 버킷 구조) |
| epics.md | `_bmad-output/planning-artifacts/epics.md` | Story 2.6 AC (line 506-525), FR-M1-009 (line 29), FR-API-001 (line 56) |
| Story 2.5 | `_bmad-output/implementation-artifacts/2-5-batch-generation.md` | S3 저장 패턴, TestSuiteRecord DB 저장, experiment 검증, DI 패턴 |
| Story 2.4 | `_bmad-output/implementation-artifacts/2-4-ragas-quality-validation.md` | M1Validator, ValidationStatus 판정 |
| CLAUDE.md | `CLAUDE.md` (프로젝트 루트) | critical_rules (모듈 간 import 금지), fatal_implications (10개) |
| core/schemas/test_case.py | `core/schemas/test_case.py` | TestCase, TestSuite, ValidationStatus 정의 |
| core/models/test_suite.py | `core/models/test_suite.py` | TestSuiteRecord ORM 모델 (Story 2.5) |
| modules/m1/service.py | `modules/m1/service.py` | M1Service 생성자, process_batch 패턴 |
| modules/m1/schemas.py | `modules/m1/schemas.py` | 기존 스키마 구조, 추가 위치 |
| app/api/v1/transfer.py | `app/api/v1/transfer.py` | 현재 placeholder 상태 |
| app/api/router.py | `app/api/router.py` | 라우터 등록 구조, transfer_router 주석 |
| app/dependencies.py | `app/dependencies.py` | DI 함수 목록 (get_storage_adapter 등) |
| core/exceptions.py | `core/exceptions.py` | DataGenerationError, StorageError 정의 |

---

## Dev Agent Record

### Agent Model Used
Claude Opus 4.6 (Amelia, Senior Software Engineer)

### Debug Log References
- 린트 B008 경고: `Depends()` 기본 인자 → `# noqa: B008` 추가 (기존 m1.py와 동일 패턴)

### Completion Notes List
- Task 1~5 모두 완료
- 인수 테스트 26/26 PASS
- 단위 테스트: 스키마 7개 + 서비스 8개 + API 7개 = 22개 신규 추가
- 전체 테스트 1883 passed (기존 2 failed는 Story 1.1 Docker 테스트, 무관)
- 커버리지 95.66%
- 린트 통과

### File List

**신규:**
- `tests/unit/app/test_transfer_api.py` — Transfer API 단위 테스트 (7개)

**수정:**
- `modules/m1/schemas.py` — TransferTestCasesRequest/Response 스키마 추가
- `modules/m1/service.py` — M1Service.transfer_to_m2() 메서드 추가
- `app/api/v1/transfer.py` — POST /testcases 엔드포인트 구현
- `app/api/router.py` — transfer_router include 활성화
- `tests/unit/modules/test_m1_schemas.py` — Transfer 스키마 단위 테스트 추가
- `tests/unit/modules/test_m1_service.py` — transfer_to_m2 서비스 단위 테스트 추가
- `tests/unit/app/test_m1_api.py` — 기존 테스트 경미 수정
- `tests/unit/core/test_m1_tasks.py` — 기존 테스트 경미 수정
- `tests/unit/core/test_models_test_suite.py` — 불필요 줄 제거

**TEA 생성 (인수 테스트):**
- `tests/acceptance/test_story_2_6_transfer_api.py` — ATDD 인수 테스트 (26개)

### Implementation Plan

Task 1 (스키마) -> Task 2 (비즈니스 로직) -> Task 3 (API 엔드포인트 + 라우터) -> Task 4 (DI 검증) -> Task 5 (품질 검사)

## Change Log

| 날짜 | 변경 내용 |
|------|----------|
| 2026-03-01 | Story 2.6 스토리 파일 초기 생성 (SM Bob 작성) |
| 2026-03-01 | 외부 리뷰 이슈 5건 반영: (1) Task 3.1 DI 시그니처에 autorag_adapter/cost_tracker 추가 (HIGH), (2) DB 저장 예시에 id=suite_id 명시 (HIGH), (3) AC-2에 "사용자 표시" 범위 노트 추가 (MEDIUM), (4) Task 4.2 테스트 위치 test_transfer_api.py로 수정 (MEDIUM), (5) AC-2 metadata 중복 건수 문구 data 필드로 수정 (LOW) |
| 2026-03-01 | Dev 구현 완료 — Task 1~5 모두 완료, 인수 테스트 26/26 PASS, 커버리지 95.66% |
