# Story 3.1: TestSuite 로딩 및 Agent 엔드포인트 설정

Status: done

## Story

As a QA 엔지니어,
I want M1에서 전달받은 TestSuite를 로딩하고 테스트 대상 Agent를 설정할 수 있기를,
So that 테스트 실행 준비를 갖출 수 있다.

## 커버하는 요구사항

| FR ID | 설명 | 우선순위 |
|-------|------|---------|
| FR-M2-001 | M1 TestSuite 자동 로딩 | P0 |
| FR-M2-002 | Agent 엔드포인트 설정 | P0 |

---

## Acceptance Criteria (BDD 형식)

### AC-1: ISynthToTest를 통한 TestSuite 자동 로딩 + 요약 정보 조회

**Scenario 1-1: S3에서 TestSuite 정상 로딩**

**Given** M1에서 ISynthToTest 인터페이스(POST /api/v1/transfer/testcases)를 통해 TestSuite가 S3(test-suites/{suite_id}.json)에 저장되었을 때
**And** test_suites DB 테이블에 해당 suite_id의 레코드(artifact_path 포함)가 존재할 때
**When** GET /api/v1/m2/suites/{suite_id}를 호출하면
**Then** S3에서 TestSuite JSON을 다운로드한다
**And** 다운로드된 JSON을 TestSuite Pydantic 스키마로 파싱하고 유효성 검증을 수행한다
**And** 파싱된 TestSuite의 기본 정보(suite_id, name, total_cases, artifact_path)를 APIResponse 형식으로 반환한다

**Scenario 1-2: TestSuite 요약 정보 조회**

**Given** 로딩 가능한 TestSuite가 존재할 때
**When** GET /api/v1/m2/suites/{suite_id}/summary를 호출하면
**Then** TestSuite 요약 정보가 APIResponse 형식으로 반환된다:
  - total_cases: 전체 TestCase 건수
  - type_distribution: TestType(testing/training/security)별 건수 (예: {"testing": 5, "security": 3})
  - domain_distribution: 도메인별 건수 (예: {"교육": 4, "금융": 2, "unknown": 2})
  - status_distribution: ValidationStatus(PASSED/FAILED/PENDING)별 건수

**Scenario 1-3: 존재하지 않는 suite_id 로딩 시도**

**Given** test_suites DB 테이블에 해당 suite_id의 레코드가 존재하지 않을 때
**When** GET /api/v1/m2/suites/{invalid_suite_id}를 호출하면
**Then** EvaluationError(error_code="SUITE_NOT_FOUND")가 발생한다
**And** HTTP 400 응답과 함께 APIResponse 에러 형식이 반환된다:
```json
{
  "status": "error",
  "data": null,
  "error": {
    "code": "SUITE_NOT_FOUND",
    "message": "TestSuite를 찾을 수 없습니다: {suite_id}",
    "details": {"suite_id": "..."}
  }
}
```

**Scenario 1-4: S3에서 다운로드된 JSON이 유효하지 않을 때**

**Given** test_suites DB 레코드는 존재하지만 S3의 JSON 파일이 손상되었을 때
**When** GET /api/v1/m2/suites/{suite_id}를 호출하면
**Then** EvaluationError(error_code="INVALID_TESTSUITE")가 발생한다
**And** details에 JSON 파싱 실패 사유가 포함된다

### AC-2: 수동 TestSuite JSON 업로드 + 스키마 유효성 검증

**Scenario 2-1: 유효한 TestSuite 업로드 성공**

**Given** 사용자가 유효한 TestSuite JSON을 직접 업로드하려고 할 때
**When** POST /api/v1/m2/suites/upload에 TestSuiteUploadRequest를 전송하면:
```json
{
  "experiment_id": "uuid",
  "suite_name": "Manual Test Suite",
  "test_suite": {
    "name": "Manual Test Suite",
    "test_cases": [
      {
        "input": {"query": "테스트 질문", "context": ["문서1"]},
        "expected_output": {"response": "기대 응답", "retrieval_gt": ["doc1"]},
        "test_type": "testing",
        "metadata": {"domain": "교육"}
      }
    ]
  }
}
```
**Then** TestSuite Pydantic 스키마 유효성 검증이 통과한다
**And** 새 UUID가 할당되어 S3(test-suites/{new_suite_id}.json)에 저장된다
**And** test_suites DB 테이블에 메타데이터가 기록된다
**And** 저장 결과가 APIResponse 형식으로 반환된다:
```json
{
  "status": "success",
  "data": {
    "suite_id": "new-uuid",
    "artifact_path": "test-suites/new-uuid.json",
    "total_cases": 1
  },
  "metadata": {"requested_at": "..."}
}
```

**Scenario 2-2: 빈 test_cases로 업로드 시도**

**Given** test_cases가 빈 배열인 TestSuite가 업로드될 때
**When** POST /api/v1/m2/suites/upload를 호출하면
**Then** Pydantic 유효성 검증에서 실패한다 (TestSuite.test_cases_must_not_be_empty)
**And** HTTP 422 Unprocessable Entity 응답이 반환된다

**Scenario 2-3: 필수 필드 누락으로 업로드 시도**

**Given** TestCase에서 input.query 필수 필드가 누락된 JSON이 업로드될 때
**When** POST /api/v1/m2/suites/upload를 호출하면
**Then** Pydantic 유효성 검증에서 즉시 실패한다
**And** HTTP 422 응답에 누락된 필드 정보가 포함된다

**Scenario 2-4: DB 저장 실패 시 S3 보상 삭제**

**Given** S3 업로드는 성공했지만 DB commit이 실패할 때
**When** upload_test_suite()의 DB 저장이 SQLAlchemyError를 발생시키면
**Then** S3에 업로드된 파일이 best-effort로 삭제된다 (보상 로직)
**And** EvaluationError(error_code="UPLOAD_FAILED")가 발생한다

### AC-3: Agent 엔드포인트 설정 + 연결 테스트(ping) + API 키 마스킹

**Scenario 3-1: Agent 연결 성공 (2xx 응답)**

**Given** 사용자가 테스트 대상 Agent의 접속 정보를 설정하려고 할 때
**When** POST /api/v1/m2/agent/test-connection에 다음 요청을 전송하면:
```json
{
  "url": "https://agent.example.com/api",
  "api_key": "sk-1234abcdefghijkl",
  "name": "My Agent",
  "timeout_seconds": 10
}
```
**And** Agent가 HTTP 200 응답을 반환하면
**Then** 연결 성공 결과가 APIResponse 형식으로 반환된다:
```json
{
  "status": "success",
  "data": {
    "reachable": true,
    "status_code": 200,
    "latency_ms": 150.5,
    "error_message": null,
    "masked_api_key": "sk-1****"
  }
}
```

**Scenario 3-2: Agent 연결 실패 (4xx/5xx 응답)**

**Given** Agent가 HTTP 500 응답을 반환할 때
**When** POST /api/v1/m2/agent/test-connection을 호출하면
**Then** 연결 실패 결과가 반환된다:
  - reachable: false
  - status_code: 500
  - error_message: "Agent가 500 상태 코드로 응답했습니다"
  - masked_api_key: 마스킹된 API 키

**Scenario 3-3: 연결 타임아웃**

**Given** Agent가 지정된 timeout_seconds 내에 응답하지 않을 때
**When** POST /api/v1/m2/agent/test-connection을 호출하면
**Then** 연결 실패 결과가 반환된다:
  - reachable: false
  - status_code: null
  - error_message: "연결 시간 초과"
  - masked_api_key: 마스킹된 API 키

**Scenario 3-4: 연결 에러 (DNS 실패, 네트워크 불가)**

**Given** Agent URL의 호스트로 네트워크 연결이 불가능할 때
**When** POST /api/v1/m2/agent/test-connection을 호출하면
**Then** 연결 실패 결과가 반환된다:
  - reachable: false
  - status_code: null
  - error_message: 구체적인 연결 에러 메시지

**Scenario 3-5: API 키 마스킹**

**Given** api_key가 "sk-1234abcdefghijkl" (4자 이상)일 때
**When** 연결 테스트 결과를 반환하면
**Then** masked_api_key는 "sk-1****"이다

**Given** api_key가 "abc" (4자 미만)일 때
**When** 연결 테스트 결과를 반환하면
**Then** masked_api_key는 "abc****"이다

**Scenario 3-6: 유효하지 않은 URL**

**Given** url이 빈 문자열이거나 "not-a-url" 같은 유효하지 않은 URL 형식일 때
**When** POST /api/v1/m2/agent/test-connection을 호출하면
**Then** Pydantic HttpUrl 유효성 검증에서 즉시 HTTP 422 에러가 반환된다

---

## Tasks / Subtasks

### Task 1: M2 전용 Pydantic v2 스키마 정의 (AC: #1, #2, #3)

**파일**: `modules/m2/schemas.py` (신규 생성)

**스키마 목록:**

**1.1 TestSuiteSummary**
```python
class TestSuiteSummary(BaseModel):
    suite_id: UUID
    name: str
    total_cases: int
    type_distribution: dict[str, int]    # {"testing": 5, "security": 3}
    domain_distribution: dict[str, int]  # {"교육": 4, "unknown": 1}
    status_distribution: dict[str, int]  # {"PASSED": 7, "FAILED": 1}
    created_at: datetime
```

**1.2 TestSuiteUploadRequest**
```python
class TestSuiteUploadRequest(BaseModel):
    experiment_id: UUID
    suite_name: str = Field(..., min_length=1, max_length=255)
    test_suite: TestSuite  # core/schemas/test_case.py의 TestSuite를 직접 포함
```

**1.3 TestSuiteUploadResponse**
```python
class TestSuiteUploadResponse(BaseModel):
    suite_id: UUID
    artifact_path: str
    total_cases: int
```

**1.4 TestSuiteLoadResponse**
```python
class TestSuiteLoadResponse(BaseModel):
    suite_id: UUID
    name: str
    total_cases: int
    artifact_path: str
```

**1.5 AgentEndpointConfig**
```python
class AgentEndpointConfig(BaseModel):
    url: HttpUrl
    api_key: str = Field(..., min_length=1)
    name: str = Field(default="", description="Agent 식별 이름")
    timeout_seconds: int = Field(default=10, ge=1, le=60)

    def mask_api_key(self) -> str:
        """API 키를 마스킹한다. 앞 4자만 표시하고 나머지는 '****'로 대체."""
        key = self.api_key
        if len(key) <= 4:
            return key + "****"
        return key[:4] + "****"
```

**1.6 AgentConnectionResult**
```python
class AgentConnectionResult(BaseModel):
    reachable: bool
    status_code: int | None = None
    latency_ms: float | None = None
    error_message: str | None = None
    masked_api_key: str
```

### Task 2: M2Service 핵심 클래스 구현 (AC: #1, #2)

**파일**: `modules/m2/service.py` (신규 생성)

**클래스 구조:**
```python
class M2Service:
    def __init__(
        self,
        session: AsyncSession,
        storage_adapter: StorageAdapter,
    ) -> None:
        self._session = session
        self._storage_adapter = storage_adapter
        self._logger = structlog.get_logger(__name__).bind(service="M2Service")
```

**2.1 load_test_suite(suite_id: UUID) -> TestSuite**

구현 절차:
1. `self._session.get(TestSuiteRecord, suite_id)`로 DB 레코드 조회
2. 레코드가 None이면 `EvaluationError(error_code="SUITE_NOT_FOUND")` 발생
3. `self._storage_adapter.download(bucket, record.artifact_path)`로 S3에서 JSON bytes 다운로드
4. `TestSuite.model_validate_json(data)` 으로 Pydantic 파싱
5. 파싱 실패(pydantic.ValidationError, json.JSONDecodeError) 시 `EvaluationError(error_code="INVALID_TESTSUITE")` 발생
6. StorageError 발생 시 `EvaluationError(error_code="SUITE_LOAD_FAILED")` 로 변환
7. 성공 시 TestSuite 객체 반환

**2.2 get_suite_summary(suite_id: UUID) -> TestSuiteSummary**

구현 절차:
1. `load_test_suite(suite_id)` 호출하여 TestSuite 획득
2. DB 레코드에서 name, created_at 추출
3. test_cases를 순회하며 분포 집계:
   - type_distribution: `tc.test_type.value` 기준 Counter
   - domain_distribution: `tc.metadata.domain or "unknown"` 기준 Counter
   - status_distribution: `tc.validation_status.value` 기준 Counter
4. TestSuiteSummary 인스턴스 생성하여 반환

**2.3 upload_test_suite(request: TestSuiteUploadRequest) -> TestSuiteUploadResponse**

구현 절차:
1. request.experiment_id로 Experiment 존재 확인 (session.get)
2. Experiment 미존재 시 `EvaluationError(error_code="EXPERIMENT_NOT_FOUND")` 발생
3. 새 UUID 할당: `suite_id = uuid4()`
4. TestSuite에 새 id 설정: 요청의 test_suite를 기반으로 새 TestSuite 생성
5. `test_suite.model_dump_json()` 으로 JSON 직렬화
6. S3 업로드: `storage_adapter.upload(bucket, f"test-suites/{suite_id}.json", json_str)`
7. DB 저장: TestSuiteRecord 생성 + session.add + session.commit
8. DB commit 실패 시 best-effort S3 보상 삭제 (M1 패턴 참조)
9. TestSuiteUploadResponse 반환

**2.4 test_agent_connection(config: AgentEndpointConfig) -> AgentConnectionResult** (`@staticmethod`)

> DB/S3 의존성이 없는 순수 네트워크 호출이므로 `@staticmethod`로 구현한다.
> 라우터에서 `M2Service.test_agent_connection(config)`로 직접 호출 가능하다.

구현 절차:
1. `import httpx` (함수 내 또는 모듈 상단)
2. `import time` (latency 측정)
3. masked_key = config.mask_api_key()
4. try 블록:
   - start = time.monotonic()
   - async with httpx.AsyncClient(timeout=config.timeout_seconds) as client:
   - response = await client.get(str(config.url))
   - elapsed_ms = (time.monotonic() - start) * 1000
   - 2xx 응답 시: AgentConnectionResult(reachable=True, status_code=response.status_code, latency_ms=elapsed_ms, masked_api_key=masked_key)
   - 4xx/5xx 응답 시: AgentConnectionResult(reachable=False, status_code=response.status_code, error_message=f"Agent가 {response.status_code} 상태 코드로 응답했습니다", masked_api_key=masked_key)
5. except httpx.TimeoutException: AgentConnectionResult(reachable=False, error_message="연결 시간 초과", masked_api_key=masked_key)
6. except httpx.ConnectError as e: AgentConnectionResult(reachable=False, error_message=f"연결 실패: {e}", masked_api_key=masked_key)
7. except httpx.RequestError as e: AgentConnectionResult(reachable=False, error_message=f"요청 에러: {e}", masked_api_key=masked_key)
8. except Exception as e: AgentConnectionResult(reachable=False, error_message=f"알 수 없는 에러: {e}", masked_api_key=masked_key)

**참고**: test_agent_connection은 에러를 raise하지 않고, 모든 실패를 AgentConnectionResult(reachable=False)로 반환한다. 이는 "연결 테스트"의 목적상 연결 불가도 유효한 결과이기 때문이다.

### Task 3: M2 API 라우터 구현 (AC: #1, #2, #3)

**파일**: `app/api/v1/m2.py` (기존 스텁 교체)

**엔드포인트 상세:**

**3.1 GET /suites/{suite_id}**
```python
@router.get("/suites/{suite_id}")
async def get_suite(
    suite_id: UUID,
    session: AsyncSession = Depends(get_db_session),
    storage_adapter: StorageAdapter = Depends(get_storage_adapter),
) -> APIResponse[TestSuiteLoadResponse]:
    service = M2Service(session=session, storage_adapter=storage_adapter)
    test_suite = await service.load_test_suite(suite_id)
    # TestSuite → TestSuiteLoadResponse 변환 (DB 레코드에서 artifact_path 필요)
    record = await session.get(TestSuiteRecord, suite_id)
    return APIResponse(
        status="success",
        data=TestSuiteLoadResponse(
            suite_id=test_suite.id,
            name=test_suite.name,
            total_cases=len(test_suite.test_cases),
            artifact_path=record.artifact_path if record else "",
        ),
        metadata={"requested_at": datetime.now(timezone.utc).isoformat()},
    )
```

**3.2 GET /suites/{suite_id}/summary**
```python
@router.get("/suites/{suite_id}/summary")
async def get_suite_summary(
    suite_id: UUID,
    session: AsyncSession = Depends(get_db_session),
    storage_adapter: StorageAdapter = Depends(get_storage_adapter),
) -> APIResponse[TestSuiteSummary]:
    service = M2Service(session=session, storage_adapter=storage_adapter)
    summary = await service.get_suite_summary(suite_id)
    return APIResponse(
        status="success",
        data=summary,
        metadata={"requested_at": datetime.now(timezone.utc).isoformat()},
    )
```

**3.3 POST /suites/upload**
```python
@router.post("/suites/upload")
async def upload_suite(
    request: TestSuiteUploadRequest,
    session: AsyncSession = Depends(get_db_session),
    storage_adapter: StorageAdapter = Depends(get_storage_adapter),
) -> APIResponse[TestSuiteUploadResponse]:
    service = M2Service(session=session, storage_adapter=storage_adapter)
    result = await service.upload_test_suite(request)
    return APIResponse(
        status="success",
        data=result,
        metadata={"requested_at": datetime.now(timezone.utc).isoformat()},
    )
```

**3.4 POST /agent/test-connection**

> **설계 포인트**: ping은 순수 네트워크 체크이므로 DB/S3 의존성을 주입하지 않는다.
> M2Service 인스턴스 없이 `test_agent_connection()` 정적/모듈 레벨 함수로 호출한다.
> 이렇게 하면 DB/S3 장애 시에도 ping 기능이 독립적으로 동작한다.

```python
@router.post("/agent/test-connection")
async def test_agent_connection_endpoint(
    config: AgentEndpointConfig,
) -> APIResponse[AgentConnectionResult]:
    result = await M2Service.test_agent_connection(config)
    return APIResponse(
        status="success",
        data=result,
        metadata={"requested_at": datetime.now(timezone.utc).isoformat()},
    )
```

> **주의**: `test_agent_connection`은 `@staticmethod`로 구현한다.
> session/storage_adapter가 필요 없는 순수 네트워크 호출이므로 인스턴스 메서드일 필요가 없다.

### Task 4: DI 의존성 배선 및 라우터 등록 (AC: #1, #2, #3)

**파일**: `app/dependencies.py`

- 변경 불필요. 기존 `get_db_session()`과 `get_storage_adapter()`를 M2 라우터에서 그대로 사용

**파일**: `app/api/router.py` (수정)

- M2 라우터를 v1_router에 등록 확인. 아직 등록되지 않았다면 추가:
```python
from app.api.v1 import m2
v1_router.include_router(m2.router, prefix="/m2", tags=["M2"])
```

**파일**: `app/main.py`

- lifespan에 M2 관련 초기화 추가 여부 확인 → 불필요 (M2Service는 요청 시 인스턴스화)

### Task 5: DI 배선 검증 테스트 (AC: #1, #2, #3)

**파일**: `tests/unit/modules/test_m2_service.py` (신규 생성)

테스트 케이스:
- `test_m2service_instantiation`: M2Service(session, storage_adapter)가 정상 생성되는지 검증
- `test_m2service_has_required_methods`: load_test_suite, get_suite_summary, upload_test_suite, test_agent_connection 메서드가 존재하는지 검증
- `test_m2service_dependencies_stored`: 생성자에서 주입된 의존성이 내부 속성에 올바르게 저장되는지 검증

### Task 6: 단위 테스트 — M2 스키마 (AC: #1, #2, #3)

**파일**: `tests/unit/modules/test_m2_schemas.py` (신규 생성)

**6.1 TestSuiteSummary 테스트:**
- `test_suite_summary_valid`: 모든 필드가 유효한 값으로 생성 성공
- `test_suite_summary_empty_distributions`: 빈 dict로도 생성 가능

**6.2 TestSuiteUploadRequest 테스트:**
- `test_upload_request_valid`: 정상 요청 생성 성공
- `test_upload_request_empty_suite_name`: suite_name="" → ValidationError
- `test_upload_request_empty_test_cases`: test_suite에 빈 test_cases → ValidationError (TestSuite 검증자 작동)

**6.3 AgentEndpointConfig 테스트:**
- `test_agent_config_valid`: 유효한 URL, API 키로 생성 성공
- `test_agent_config_invalid_url`: "not-a-url" → ValidationError
- `test_agent_config_empty_api_key`: api_key="" → ValidationError (min_length=1)
- `test_agent_config_timeout_range`: timeout_seconds=0 → ValidationError (ge=1), timeout_seconds=61 → ValidationError (le=60)
- `test_agent_config_default_timeout`: timeout_seconds 생략 → 기본값 10

**6.4 AgentEndpointConfig.mask_api_key() 테스트:**
- `test_mask_api_key_long`: "sk-1234abcdefgh" → "sk-1****"
- `test_mask_api_key_exactly_four`: "abcd" → "abcd****"
- `test_mask_api_key_short`: "abc" → "abc****"
- `test_mask_api_key_single_char`: "x" → "x****"

**6.5 AgentConnectionResult 테스트:**
- `test_connection_result_success`: reachable=True, status_code=200, latency_ms=100.5
- `test_connection_result_failure`: reachable=False, error_message="timeout"
- `test_connection_result_optional_fields`: status_code, latency_ms, error_message가 None일 수 있음

**6.6 TestSuiteLoadResponse 테스트:**
- `test_load_response_valid`: 모든 필드가 유효한 값으로 생성 성공

### Task 7: 단위 테스트 — M2Service (AC: #1, #2, #3)

**파일**: `tests/unit/modules/test_m2_service.py` (Task 5 파일에 추가)

**Mock 규칙 (AI-P2 적용):**
```python
from unittest.mock import AsyncMock, MagicMock, create_autospec, patch
from core.adapters.storage_adapter import StorageAdapter
from sqlalchemy.ext.asyncio import AsyncSession

# StorageAdapter Mock — spec으로 시그니처 검증
mock_storage = create_autospec(StorageAdapter, instance=True)

# AsyncSession Mock
mock_session = AsyncMock(spec=AsyncSession)
```

**7.1 load_test_suite 테스트:**

- `test_load_test_suite_success`:
  - mock_session.get → TestSuiteRecord(artifact_path="test-suites/uuid.json") 반환
  - mock_storage.download → 유효한 TestSuite JSON bytes 반환
  - 결과: TestSuite 객체, test_cases 건수 일치 확인

- `test_load_test_suite_not_found`:
  - mock_session.get → None 반환
  - pytest.raises(EvaluationError, match="SUITE_NOT_FOUND")

- `test_load_test_suite_invalid_json`:
  - mock_session.get → TestSuiteRecord 반환
  - mock_storage.download → b"invalid json" 반환
  - pytest.raises(EvaluationError, match="INVALID_TESTSUITE")

- `test_load_test_suite_storage_error`:
  - mock_session.get → TestSuiteRecord 반환
  - mock_storage.download → StorageError raise
  - pytest.raises(EvaluationError) — StorageError가 EvaluationError로 변환되었는지 확인

**7.2 get_suite_summary 테스트:**

- `test_get_suite_summary_distribution`:
  - 3개 TestCase 준비: testing 2개(domain "교육"), security 1개(domain "금융")
  - load_test_suite Mock → 위 TestSuite 반환
  - 결과 검증: type_distribution == {"testing": 2, "security": 1}
  - 결과 검증: domain_distribution == {"교육": 2, "금융": 1}

- `test_get_suite_summary_null_domain`:
  - domain이 None인 TestCase → domain_distribution에 "unknown"으로 집계되는지 확인

**7.3 upload_test_suite 테스트:**

- `test_upload_test_suite_success`:
  - mock_session.get(Experiment, ...) → Experiment 반환
  - mock_storage.upload → 성공
  - mock_session.commit → 성공
  - 결과: TestSuiteUploadResponse의 suite_id, artifact_path, total_cases 확인

- `test_upload_test_suite_experiment_not_found`:
  - mock_session.get(Experiment, ...) → None
  - pytest.raises(EvaluationError, match="EXPERIMENT_NOT_FOUND")

- `test_upload_test_suite_db_failure_cleanup`:
  - mock_storage.upload → 성공
  - mock_session.commit → SQLAlchemyError raise
  - mock_storage.delete가 호출되었는지 확인 (best-effort cleanup)
  - pytest.raises(EvaluationError, match="UPLOAD_FAILED")

- `test_upload_test_suite_db_failure_cleanup_s3_also_fails`:
  - mock_session.commit → SQLAlchemyError
  - mock_storage.delete → Exception raise (cleanup 실패)
  - 결과: EvaluationError는 여전히 발생 (cleanup 실패는 로깅만)

**7.4 test_agent_connection 테스트:**

- `test_agent_connection_success`:
  - httpx.AsyncClient Mock → Response(status_code=200) 반환
  - 결과: reachable=True, status_code=200, latency_ms > 0

- `test_agent_connection_server_error`:
  - httpx Mock → Response(status_code=500) 반환
  - 결과: reachable=False, status_code=500, error_message 포함

- `test_agent_connection_timeout`:
  - httpx Mock → httpx.TimeoutException raise
  - 결과: reachable=False, error_message="연결 시간 초과"

- `test_agent_connection_connect_error`:
  - httpx Mock → httpx.ConnectError raise
  - 결과: reachable=False, error_message에 "연결 실패" 포함

- `test_agent_connection_api_key_masking`:
  - api_key="sk-1234abcdefgh"
  - 결과: masked_api_key="sk-1****"

### Task 8: 통합 테스트 — M2 API (AC: #1, #2, #3)

**파일**: `tests/integration/test_api_m2.py` (신규 생성)

기존 통합 테스트 패턴(test_api_transfer.py 등) 참조하여 TestClient 사용.
StorageAdapter와 DB 세션은 dependency_overrides로 교체.

- `test_get_suite_success`:
  - 사전 조건: DB에 TestSuiteRecord + S3에 유효한 JSON 존재 (Mock)
  - GET /api/v1/m2/suites/{suite_id} → 200
  - 응답 body에 status="success", data.suite_id, data.name 확인

- `test_get_suite_not_found`:
  - GET /api/v1/m2/suites/{random_uuid} → 400
  - 응답 body에 status="error", error.code="SUITE_NOT_FOUND" 확인

- `test_get_suite_summary`:
  - GET /api/v1/m2/suites/{suite_id}/summary → 200
  - 응답 body에 data.total_cases, data.type_distribution 확인

- `test_upload_suite_success`:
  - POST /api/v1/m2/suites/upload → 200
  - 응답 body에 data.suite_id, data.artifact_path 확인

- `test_upload_suite_empty_test_cases`:
  - POST /api/v1/m2/suites/upload (빈 test_cases) → 422

- `test_agent_connection_success`:
  - POST /api/v1/m2/agent/test-connection (httpx Mock) → 200
  - 응답 body에 data.reachable 확인

- `test_agent_connection_invalid_url`:
  - POST /api/v1/m2/agent/test-connection (url="not-a-url") → 422

- `test_api_response_format`:
  - 모든 응답이 {"status", "data", "error", "metadata"} 키를 포함하는지 확인

### Task 9: 품질 검사 실행 (전체)

```bash
black .
ruff check .
pytest --cov=app --cov=core --cov=modules --cov-report=term-missing
```

- 린트 에러 0건 확인
- 기존 테스트 회귀 없음 확인
- 전체 커버리지 80% 이상 유지 확인
- 새로 추가한 파일(modules/m2/schemas.py, modules/m2/service.py)의 커버리지 확인

---

## Dev Notes

### Architecture Compliance

#### 어댑터 패턴 준수 (ADR-005, fatal_implications #1)
- `modules/m2/service.py`에서 `boto3` 등 fatal_implications에 명시된 외부 라이브러리를 **직접 import하지 않는다**
- S3 접근: `StorageAdapter`를 DI로 주입받아 사용 (이미 `core/adapters/storage_adapter.py`에 구현됨)
- HTTP 요청(Agent ping): `httpx`는 Agent 연결 테스트 전용으로, M2Service 내부에서 직접 사용한다
  - httpx는 테스트 대상 Agent에 대한 일회성 ping 요청이며, 어댑터로 격리할 만한 반복적 통합 패턴이 아님
  - httpx는 AutoRAG/RAGAS/Promptfoo/S3와 달리 fatal_implications에 명시된 외부 라이브러리가 아님
  - 단, httpx import는 `modules/m2/service.py` 내에서만 허용하고, httpx 관련 예외를 반드시 처리한다
  - 향후 Story 3.2+ 에서 Agent 호출이 확장되면 별도 어댑터로 분리를 검토할 것

#### 의존성 방향 (ADR-001, AR-013)
- 의존성 흐름: `app/api/v1/m2.py` → `modules/m2/service.py` → `core/schemas/`, `core/adapters/`, `core/exceptions.py`
- `modules/m2/`에서 `modules/m1/`을 직접 import하지 않는다 (fatal_implications #2)
- M1에서 M2로의 데이터 전달은 `core/schemas/test_case.py`의 TestSuite 스키마를 통해 S3 경유로 이루어짐

#### 에러 핸들링 (ADR-008)
- 모든 서비스 메서드에서 외부 예외를 잡아 `EvaluationError`(ARFBaseError 하위)로 변환
- 예외 변환 매핑:
  - `StorageError` → `EvaluationError(SUITE_LOAD_FAILED 또는 UPLOAD_FAILED)`
  - `pydantic.ValidationError` → `EvaluationError(INVALID_TESTSUITE)`
  - `json.JSONDecodeError` → `EvaluationError(INVALID_TESTSUITE)`
  - `SQLAlchemyError` → `EvaluationError(UPLOAD_FAILED)`
  - `httpx.*` 예외 → 에러를 raise하지 않고 AgentConnectionResult(reachable=False) 반환
- FastAPI 전역 핸들러(`app/error_handlers.py`)가 `EvaluationError`를 HTTP 400 + APIResponse 에러 형식으로 변환

#### Pydantic v2 스키마 (ADR-002)
- 모든 요청/응답은 Pydantic v2 BaseModel 사용
- v1 스타일 `class Config` 금지 → `model_config = ConfigDict(...)` 사용
- `@validator` 금지 → `@field_validator` 사용
- `HttpUrl` 타입으로 URL 유효성 자동 검증

#### REST API 경계 (ADR-003)
- REST API는 Streamlit → FastAPI 경계에서만 사용
- M2Service 내부 메서드 호출은 async 함수 호출 (HTTP 경유 아님)

#### Celery 데이터 전달 (ADR-006)
- 이 Story에서는 Celery 작업 없음 (비동기 평가 실행은 Story 3.7에서 구현)
- TestSuite 데이터는 S3 경로(artifact_path)로만 참조

### Project Structure Notes

#### 신규 생성 파일

| 파일 경로 | 설명 |
|-----------|------|
| `modules/m2/schemas.py` | M2 전용 요청/응답 Pydantic v2 스키마 (6개 모델) |
| `modules/m2/service.py` | M2Service 핵심 비즈니스 로직 (4개 메서드) |
| `tests/unit/modules/test_m2_schemas.py` | M2 스키마 단위 테스트 |
| `tests/unit/modules/test_m2_service.py` | M2Service 단위 테스트 + DI 배선 검증 |
| `tests/integration/test_api_m2.py` | M2 API 통합 테스트 |

#### 수정 파일

| 파일 경로 | 변경 내용 |
|-----------|----------|
| `app/api/v1/m2.py` | 스텁(5줄) → 4개 엔드포인트 라우터 구현 |
| `app/api/router.py` | M2 라우터 등록 확인/추가 |

#### 변경 없는 기존 파일 (참조만)

| 파일 경로 | 참조 이유 |
|-----------|----------|
| `core/schemas/test_case.py` | TestSuite, TestCase, TestType, ValidationStatus 스키마 |
| `core/schemas/response.py` | APIResponse[T] 제네릭 패턴 |
| `core/adapters/storage_adapter.py` | download(), upload(), delete() 메서드 |
| `core/exceptions.py` | EvaluationError(ARFBaseError 하위) 예외 클래스 |
| `core/models/test_suite.py` | TestSuiteRecord ORM 모델 (Epic 2 Story 2.5에서 생성) |
| `core/models/experiment.py` | Experiment ORM 모델 (upload_test_suite에서 FK 검증) |
| `app/dependencies.py` | get_db_session(), get_storage_adapter() DI 팩토리 |
| `app/error_handlers.py` | ARFBaseError → HTTP 응답 변환 전역 핸들러 |
| `modules/m1/service.py` | best-effort cleanup 패턴 참조 (transfer_to_m2 메서드) |

### References

| 문서 | 경로 | 참조 목적 |
|------|------|----------|
| Project Context | `_bmad-output/project-context.md` | 구현 규칙, 코드 패턴, 디렉토리 구조 |
| Architecture | `_bmad-output/planning-artifacts/architecture.md` | ADR-001~009, 데이터 아키텍처 |
| PRD | `_bmad-output/planning-artifacts/prd.md` | FR-M2-001, FR-M2-002 요구사항 상세 |
| Epics | `_bmad-output/planning-artifacts/epics.md` | Story 3.1 AC 원문 (589~612줄) |
| CLAUDE.md | 프로젝트 루트 `CLAUDE.md` | critical_rules, fatal_implications, patterns |
| httpx 공식 문서 | https://www.python-httpx.org/async/ | AsyncClient 사용법, 예외 계층 |

### Technical Notes

#### httpx 사용 시 주의사항

httpx는 Python용 비동기 HTTP 클라이언트로, Agent 엔드포인트 연결 테스트에 사용한다.

- `httpx.AsyncClient`를 사용하여 비동기 HTTP 요청을 보낸다
- 연결 테스트 목적이므로 매 요청마다 새 클라이언트를 생성하는 것이 적절하다 (connection pool 불필요)
- `async with httpx.AsyncClient(timeout=N) as client:` 패턴으로 자동 리소스 정리
- 타임아웃은 사용자 설정값(timeout_seconds)을 사용한다 (기본 10초, 범위 1~60초)
- httpx 패키지가 requirements.txt에 이미 포함되어 있는지 확인 필요. 없으면 추가:
  ```
  httpx>=0.27.0
  ```
- httpx 예외 계층:
  - `httpx.TimeoutException`: 연결/읽기 타임아웃 (base: `httpx.RequestError`)
  - `httpx.ConnectError`: 연결 실패 — DNS, 네트워크 (base: `httpx.RequestError`)
  - `httpx.HTTPStatusError`: 4xx/5xx 응답 (`response.raise_for_status()` 사용 시)
  - `httpx.RequestError`: 모든 요청 에러의 기반 클래스
- **이 Story에서는 `raise_for_status()`를 사용하지 않는다**. 대신 status_code를 직접 확인하여 2xx 여부를 판단한다

#### TestSuite JSON 형식 (S3 저장 구조)

기존 M1에서 S3에 저장한 TestSuite JSON 형식을 그대로 읽어야 한다.
M1Service.transfer_to_m2()에서 `test_suite.model_dump_json()`으로 직렬화하므로, M2에서는 `TestSuite.model_validate_json(data)`로 역직렬화한다.

S3 경로 규칙: `test-suites/{suite_id}.json`
S3 버킷: Settings.s3_bucket_name (StorageAdapter.default_bucket)

JSON 구조 예시:
```json
{
  "id": "550e8400-e29b-41d4-a716-446655440000",
  "name": "테스트 스위트 이름",
  "test_cases": [
    {
      "id": "6ba7b810-9dad-11d1-80b4-00c04fd430c8",
      "input": {
        "query": "Python에서 리스트 컴프리헨션이란?",
        "context": ["Python 리스트 컴프리헨션은..."]
      },
      "expected_output": {
        "response": "리스트 컴프리헨션은 간결한 리스트 생성 방법입니다.",
        "retrieval_gt": ["doc-001"]
      },
      "test_type": "testing",
      "metadata": {
        "domain": "코딩교육",
        "difficulty": "medium",
        "tags": ["python", "list"],
        "agent_type": "학습멘토",
        "created_at": "2026-02-28T12:00:00"
      },
      "validation_status": "PASSED"
    }
  ],
  "created_at": "2026-02-28T12:00:00"
}
```

#### test_suites DB 테이블 (이미 존재)

Epic 2 Story 2.5에서 생성된 `TestSuiteRecord` ORM 모델을 재사용한다:
- 테이블: `test_suites`
- 컬럼: id(UUID PK), experiment_id(FK → experiments), name(str), total_cases(int), artifact_path(str), created_at(datetime)
- 위치: `core/models/test_suite.py`

M2에서 TestSuite를 로딩할 때 이 테이블에서 artifact_path를 조회한다.
M2에서 수동 업로드 시 이 테이블에 새 레코드를 추가한다.

#### API 키 마스킹 규칙

보안을 위해 API 키는 응답에 전체가 노출되지 않도록 마스킹한다:
- 길이 4자 이상: 앞 4자 표시 + '****' (예: "sk-1234abcdef" → "sk-1****")
- 길이 4자 미만: 전체 표시 + '****' (예: "abc" → "abc****")
- 빈 문자열: 빈 문자열 반환 (Pydantic min_length=1로 방지되지만 방어적 처리)

이 마스킹은 AgentEndpointConfig의 인스턴스 메서드로 구현한다 (FR-M2-002 AC3 충족).

#### M2Service와 M1Service 패턴 비교

| 항목 | M1Service | M2Service (Story 3.1) |
|------|-----------|----------------------|
| 의존성 | session, autorag, cost_tracker, storage | session, storage |
| 예외 클래스 | DataGenerationError | EvaluationError |
| S3 경로 | datasets/, test-suites/ | test-suites/ |
| 비동기 작업 | Story 2.5 (Celery) | Story 3.7 (예정) |
| best-effort cleanup | transfer_to_m2 | upload_test_suite |

M2Service 생성자는 확장을 고려하여 설계하되, 현재 Story에서 필요한 의존성만 주입한다.
향후 확장 계획:
- Story 3.2: `ragas_adapter` 추가 (RAGAS 기반 평가)
- Story 3.4: `promptfoo_adapter` 추가 (RED팀 테스트)
- Story 3.7: `cost_tracker` 추가 (LLM 비용 추적)

#### best-effort cleanup 패턴 (AI-C3 적용)

upload_test_suite()에서 DB commit 실패 시 S3에 이미 업로드된 파일을 삭제하는 보상 로직.
이 패턴은 M1Service.transfer_to_m2()에서 이미 검증되었다:

```python
# S3 업로드 성공 후 DB commit
try:
    await self._session.commit()
except SQLAlchemyError as e:
    # best-effort S3 보상 삭제 (orphan 방지)
    try:
        self._storage_adapter.delete(
            self._storage_adapter.default_bucket,
            artifact_path,
        )
    except Exception:
        self._logger.warning("s3_cleanup_failed", artifact_path=artifact_path)
    raise EvaluationError(
        message=f"TestSuite 저장 실패: {e}",
        error_code="UPLOAD_FAILED",
        details={"original_error": str(e)},
    ) from e
```

원칙:
- S3 업로드 먼저, DB commit 나중
- DB 실패 시 S3 파일 삭제 시도 (best-effort — 삭제 실패해도 예외를 삼키고 로깅만)
- 최종적으로 사용자에게는 EvaluationError를 전달

#### Mock 계약 검증 강화 (AI-P2 적용)

Epic 2 회고에서 도출된 액션 아이템: 모든 Mock에 `spec=True` 또는 `create_autospec` 사용.

```python
from unittest.mock import AsyncMock, MagicMock, create_autospec, patch

# StorageAdapter Mock — spec으로 실제 메서드 시그니처 검증
mock_storage = create_autospec(StorageAdapter, instance=True)

# AsyncSession Mock — spec으로 실제 인터페이스 검증
mock_session = AsyncMock(spec=AsyncSession)

# httpx.AsyncClient Mock — 응답 Mock
mock_response = MagicMock()
mock_response.status_code = 200
```

이렇게 하면:
- 실제 클래스에 없는 메서드를 호출하면 AttributeError 발생
- 잘못된 인자 수/타입으로 호출하면 TypeError 발생
- 결과적으로 Mock과 실제 구현 간 불일치를 조기 발견

#### lifespan 통합 확인 (AI-P3 적용)

- `app/main.py`의 lifespan 핸들러에서 M2 관련 초기화가 필요한지 확인
- 현재: DB init + S3 bucket ensure → M2에 별도 추가 불필요
- M2Service는 요청 시 인스턴스화되므로 lifespan 변경 없음
- S3 버킷은 이미 lifespan에서 ensure_buckets()로 보장됨 (test-suites/ 경로는 버킷 내 prefix이므로 별도 보장 불필요)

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
