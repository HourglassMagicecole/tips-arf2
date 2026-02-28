# Story 2.3: LLM 기반 합성 테스트케이스 생성 (단건)

Status: done

## Story

As a AI Agent 개발자,
I want 시드 데이터와 생성 조건을 입력하여 LLM 기반으로 합성 테스트케이스를 생성할 수 있기를,
So that 수작업 없이 도메인 특화 테스트케이스를 확보할 수 있다.

## Acceptance Criteria (BDD)

### AC-1: 합성 테스트케이스 생성 (AutoRAG 파이프라인 경유)

**Given** 사용자가 시드 데이터(텍스트, PDF 등)를 업로드했을 때
**When** 생성 조건(템플릿, 테스트 타입, 질문 수, 난이도 분포)을 설정하고 생성을 요청하면
**Then** AutoRAG Data Creation 파이프라인을 통해 LLM이 테스트케이스를 생성한다
**And** 생성 결과가 지정된 건수만큼 출력된다
**And** 생성된 각 테스트케이스가 TestCase 스키마를 준수한다

### AC-2: 도메인 조건 반영

**Given** 사용자가 도메인 조건을 설정할 때
**When** 도메인 카테고리를 선택하거나 텍스트로 도메인 설명을 입력하면
**Then** 도메인 조건이 생성되는 테스트케이스의 질문/응답 내용에 반영된다
**And** 도메인 특성 요소(도메인 전문 용어, 해당 도메인의 시나리오 패턴, 도메인별 난이도 기준)가 생성 결과에 포함된다

### AC-3: 에러 처리

**Given** 생성 과정에서 에러가 발생할 때
**When** LLM API 호출 실패 또는 데이터 파싱 오류가 발생하면
**Then** DataGenerationError가 발생하고 사용자에게 명확한 에러 메시지가 표시된다

### AC-4: LLM 비용 추적 및 성능 계측

**Given** LLM API가 호출될 때
**When** 합성 데이터 생성이 실행되면
**Then** LLMCostTracker를 통해 호출 비용이 기록된다
**And** 시스템 처리 시간이 LLM API 호출 시간과 분리되어 측정된다

**커버하는 요구사항:** FR-M1-004, FR-M1-005, 보류사항 #2(도메인 특성 구체화)

---

## Tasks / Subtasks

### Task 1: M1 생성 요청/응답 스키마 정의 (AC: #1, #2)

데이터 생성 요청과 응답에 사용할 Pydantic v2 스키마를 `modules/m1/schemas.py`에 추가한다.

- [x] Task 1.1: 생성 요청 스키마 추가 — `modules/m1/schemas.py`
  - `GenerationRequest` Pydantic 모델:
    - `template_id: UUID` — 사용할 템플릿 ID
    - `test_type: TestType` — 테스트 타입 (testing/training/security)
    - `num_questions: int = Field(default=50, ge=1, le=1000)` — 생성할 질문 수
    - `difficulty_distribution: dict[str, float] | None = None` — 난이도 분포 (예: {"easy": 0.3, "medium": 0.5, "hard": 0.2})
    - `domain: str | None = None` — 도메인 카테고리 (선택)
    - `domain_description: str | None = None` — 도메인 설명 텍스트 (선택)
    - `seed_data_path: str` — 시드 데이터 S3 경로
    - `language: str = "ko"` — 생성 언어
  - `difficulty_distribution` 필드 validator: 모든 값의 합이 1.0이어야 함 (허용 오차 0.01)
  - `GenerationResponse` Pydantic 모델:
    - `test_cases: list[TestCase]` — 생성된 테스트케이스 목록
    - `total_generated: int` — 생성된 총 건수
    - `generation_time_seconds: float` — 생성 소요 시간 (시스템 처리 시간, LLM 호출 시간 제외)
    - `llm_time_seconds: float | None = None` — LLM API 호출 시간 (AutoRAG 파이프라인 실행 시간)
    - `estimated_cost_usd: float | None = None` — 추정 비용

- [x] Task 1.2: 단위 테스트 — `tests/unit/modules/test_m1_schemas.py`에 추가
  - GenerationRequest 유효한 입력 검증
  - GenerationRequest 필수 필드 누락 시 ValidationError
  - num_questions 범위 검증 (1~1000)
  - difficulty_distribution 합계 검증 (합 != 1.0이면 ValueError)
  - GenerationResponse 인스턴스 생성 검증 (llm_time_seconds 포함)
  - GenerationResponse.llm_time_seconds가 None 허용 및 float 타입 검증

---

### Task 2: M1Service 기본 구조 및 생성 메서드 구현 (AC: #1, #2, #3, #4)

합성 테스트케이스 생성의 핵심 비즈니스 로직을 M1Service 클래스에 구현한다.

- [x] Task 2.1: `modules/m1/service.py` 파일 생성
  - `M1Service` 클래스 정의
  - 생성자: `__init__(self, session: AsyncSession, autorag_adapter: AutoRAGAdapter, cost_tracker: LLMCostTracker, storage_adapter: StorageAdapter)`
    - `AsyncSession` — DB 세션 (요청별 DI)
    - `AutoRAGAdapter` — AutoRAG 어댑터 (싱글턴 DI)
    - `LLMCostTracker` — 비용 추적기 (DI)
    - `StorageAdapter` — S3 스토리지 어댑터 (싱글턴 DI). 시드 데이터 S3→로컬 다운로드에 사용
    - structlog logger 초기화
  - `async def generate_test_cases(self, request: GenerationRequest) -> GenerationResponse`:
    1. 템플릿 조회: `template = await TemplateService(session).get_template(request.template_id)`
    2. S3→로컬 스테이징: 시드 데이터를 S3에서 로컬 임시 디렉토리로 다운로드
       - `tmp_dir = tempfile.mkdtemp()` 로 임시 디렉토리 생성
       - `storage_adapter.download(request.seed_data_path, tmp_dir)` 로 S3→로컬 다운로드
       - 다운로드된 로컬 경로를 `QACreationConfig.data_path_glob`에 전달
       - 전체 로직을 `try/finally` 블록으로 감싸서 `finally`에서 `shutil.rmtree(tmp_dir)` 실행
    3. AutoRAG 파이프라인 설정 조립: `_build_qa_config(request, template, tmp_dir)` — data_path_glob에 로컬 tmp 경로 사용
    4. 성능 계측 (이중 타이머):
       ```python
       async with measure_time("m1_generate_total", category="system") as total_timer:
           # 전처리 (S3 다운로드, config 조립 등)
           ...
           async with measure_time("m1_llm_call", category="llm") as llm_timer:
               s3_path = autorag_adapter.create_qa_data(qa_config)
           # 후처리 (변환, 메타데이터 적용 등)
           ...
       system_time = total_timer.elapsed - llm_timer.elapsed
       ```
    5. AutoRAG Data Creation 실행 (llm_timer 내부): `autorag_adapter.create_qa_data(qa_config)`
    6. Parquet → TestCase 변환: `autorag_adapter.parquet_to_testcases(s3_path)`
    7. 도메인 메타데이터 적용: `_apply_domain_metadata(test_cases, request, template)`
    8. 테스트 타입 적용: 각 TestCase의 `test_type`을 `request.test_type`으로 설정
    9. LLM 비용 추적: `cost_tracker.track_call(module="m1", operation="generate", ...)`
    10. GenerationResponse 반환 (generation_time_seconds에 system_time, llm_time_seconds에 llm_timer.elapsed)
  - `_build_qa_config(self, request: GenerationRequest, template: TemplateResponse, local_data_path: str) -> QACreationConfig`:
    - 템플릿의 parameters에서 기본값 추출
    - request의 설정값으로 오버라이드
    - `data_path_glob`: `local_data_path + "/*"` (S3→로컬 다운로드된 임시 경로)
    - **도메인 조건 프롬프트 주입:**
      - `request.domain`이 있으면 `template.prompt_template`에 도메인 컨텍스트 삽입 (예: "다음 도메인에 특화된 질문을 생성하세요: {domain}")
      - `request.domain_description`이 있으면 LLM 시스템 프롬프트에 도메인 설명 추가
      - 도메인 조건이 포함된 prompt_template을 QACreationConfig에 전달
    - **llm_config 소스 우선순위:**
      - 1순위: `template.parameters`의 `llm_config` (템플릿별 기본값)
      - 2순위: 환경변수 (`OPENAI_API_KEY`, `LLM_MODEL` 등)
      - 3순위: 하드코딩 fallback (`model="gpt-4o-mini"`)
    - QACreationConfig 인스턴스 반환
  - `_apply_domain_metadata(self, test_cases: list[TestCase], request: GenerationRequest, template: TemplateResponse) -> list[TestCase]`:
    - 각 TestCase의 metadata에 domain, difficulty, agent_type 설정
    - domain: request.domain 또는 request.domain_description
    - agent_type: `template.agent_type`
    - difficulty: request.difficulty_distribution 기반으로 분배

- [x] Task 2.2: 에러 처리 구현
  - 템플릿 조회 실패 → DataGenerationError 전파 (TemplateService에서 발생)
  - AutoRAG 파이프라인 실패 → DataGenerationError 전파 (AutoRAGAdapter에서 변환)
  - Parquet 변환 실패 → DataGenerationError 전파 (AutoRAGAdapter에서 변환)
  - SQLAlchemy 예외 → DataGenerationError 변환 (`from e` 필수)
  - 모든 에러에 error_code, message, details 포함

- [x] Task 2.3: `modules/m1/__init__.py` 업데이트
  - `from modules.m1.service import M1Service` 추가

- [x] Task 2.4: 단위 테스트 — `tests/unit/modules/test_m1_service.py`
  - **generate_test_cases 정상 흐름:**
    - 템플릿 조회 → S3→로컬 다운로드 → AutoRAG 파이프라인 실행 → Parquet 변환 → 메타데이터 적용 → 응답 반환 검증
    - 반환된 TestCase가 request.test_type과 일치하는지 검증
    - 반환된 TestCase의 metadata.domain이 설정한 도메인과 일치하는지 검증
    - GenerationResponse.total_generated가 올바른 건수인지 검증
  - **S3→로컬 스테이징 테스트:**
    - StorageAdapter.download가 seed_data_path와 임시 디렉토리로 호출되는지 검증
    - QACreationConfig.data_path_glob에 로컬 임시 경로가 설정되는지 검증
    - finally 블록에서 임시 디렉토리가 정리되는지 검증 (성공/실패 모두)
  - **도메인 조건 반영 테스트:**
    - domain 카테고리 설정 시 metadata.domain에 반영되는지 검증
    - domain_description 설정 시 metadata.domain에 반영되는지 검증
    - **`_build_qa_config()` 도메인 프롬프트 주입 검증:**
      - domain 설정 시 QACreationConfig에 도메인 컨텍스트가 포함되는지 확인
      - domain_description 설정 시 QACreationConfig에 설명이 포함되는지 확인
      - (텍스트 레벨 검증은 AutoRAG가 Mock이므로 불가. 프롬프트에 도메인 조건이 주입되었는지만 검증)
  - **에러 처리 테스트:**
    - 존재하지 않는 template_id → DataGenerationError(TEMPLATE_NOT_FOUND) 발생 검증
    - AutoRAG 파이프라인 실패 → DataGenerationError 전파 검증
    - Parquet 변환 실패 → DataGenerationError 전파 검증
  - **비용 추적 테스트:**
    - LLMCostTracker.track_call이 올바른 인자로 호출되는지 검증
  - **성능 계측 테스트 (이중 타이머):**
    - measure_time이 "m1_generate_total"(system)과 "m1_llm_call"(llm) 두 번 호출되는지 검증
    - generation_time_seconds에 시스템 처리 시간(total - llm)이 포함되는지 검증
    - llm_time_seconds에 LLM 호출 시간이 포함되는지 검증
  - **Mock 범위:**
    - AutoRAGAdapter (외부 라이브러리 래퍼) → Mock 허용
    - LLMCostTracker (외부 DB 세션 의존) → Mock 허용
    - AsyncSession (외부 DB 접근) → Mock 허용
    - StorageAdapter (외부 서비스 S3) → Mock 허용
    - TemplateService → **Mock 금지** (내부 모듈이므로 AsyncSession만 mock하고 TemplateService는 실제 동작)
    - TestCase, GenerationRequest, GenerationResponse → **Mock 금지** (내부 스키마)

---

### Task 3: 생성 API 엔드포인트 구현 (AC: #1, #3)

POST /api/v1/m1/generate 엔드포인트를 구현한다.

- [x] Task 3.1: `app/api/v1/m1.py` 업데이트
  - `POST /generate` 엔드포인트 추가:
    ```python
    @router.post("/generate")
    async def generate_test_cases(
        request: GenerationRequest,
        session: AsyncSession = Depends(get_db_session),
        autorag_adapter: AutoRAGAdapter = Depends(get_autorag_adapter),
        cost_tracker: LLMCostTracker = Depends(get_cost_tracker),
        storage_adapter: StorageAdapter = Depends(get_storage_adapter),
    ) -> APIResponse[GenerationResponse]:
        service = M1Service(session, autorag_adapter, cost_tracker, storage_adapter)
        result = await service.generate_test_cases(request)
        return APIResponse(
            status="success",
            data=result,
            metadata={"requested_at": datetime.now(timezone.utc).isoformat()},
        )
    ```

- [x] Task 3.2: 단위 테스트 — `tests/unit/app/test_m1_api.py`에 추가
  - **POST /api/v1/m1/generate:**
    - 정상 요청: APIResponse 형식으로 GenerationResponse 반환 검증
    - 잘못된 template_id: 400 에러 응답 검증
    - 잘못된 num_questions (범위 초과): 422 Validation Error 응답 검증
  - **테스트 방법:**
    - `TestClient`(httpx) 사용
    - `app.dependency_overrides[get_db_session]`으로 DB 세션 mock
    - `app.dependency_overrides[get_autorag_adapter]`으로 AutoRAGAdapter mock
    - `app.dependency_overrides[get_cost_tracker]`으로 LLMCostTracker mock
    - `app.dependency_overrides[get_storage_adapter]`으로 StorageAdapter mock
    - M1Service는 mock하지 않는다 (내부 모듈 mock 금지)

---

### Task 4: DI 배선 구현 (AC: #4)

LLMCostTracker를 FastAPI 의존성으로 등록한다.

- [x] Task 4.1: `app/dependencies.py`에 `get_cost_tracker()` 함수 추가
  - `get_session_factory()`를 통해 async_sessionmaker를 가져옴
  - `LLMCostTracker(session_factory)` 인스턴스 생성
  - `@lru_cache` 적용 (싱글턴)

- [x] Task 4.2: DI 배선 검증 테스트 — `tests/unit/app/test_dependencies.py`에 추가
  - `get_cost_tracker()`가 LLMCostTracker 인스턴스를 반환하는지 검증
  - LLMCostTracker가 session_factory를 올바르게 주입받는지 검증

---

### Task 5: 시드 데이터 업로드 엔드포인트 (AC: #1)

사용자가 시드 데이터를 업로드할 수 있는 API를 구현한다.

- [x] Task 5.1: `app/api/v1/m1.py`에 시드 데이터 업로드 엔드포인트 추가
  - `POST /seed-data` 엔드포인트:
    ```python
    @router.post("/seed-data")
    async def upload_seed_data(
        file: UploadFile,
        storage_adapter: StorageAdapter = Depends(get_storage_adapter),
    ) -> APIResponse[dict]:
        ...
    ```
  - 업로드된 파일을 S3의 `datasets/{uuid}/` 경로에 저장
  - S3 경로를 응답으로 반환 (이후 GenerationRequest.seed_data_path에 사용)
  - 지원 확장자: `.txt`, `.pdf`, `.md`, `.json`
  - 지원하지 않는 파일 형식 시 DataGenerationError 발생

- [x] Task 5.2: 단위 테스트 — `tests/unit/app/test_m1_api.py`에 추가
  - 정상 업로드: S3 경로가 응답에 포함되는지 검증
  - 지원하지 않는 확장자: 400 에러 응답 검증
  - StorageAdapter.upload 호출 검증

---

### Task 6: 전체 품질 검사 (AC: #1~#4)

- [x] Task 6.1: 린트 + 포매팅 검사
  ```bash
  black .
  ruff check .
  ```

- [x] Task 6.2: 전체 테스트 + 커버리지 실행
  ```bash
  pytest --cov=app --cov=core --cov=modules --cov-report=term-missing
  ```
  - 기존 Story 1.1~2.2 테스트 리그레션 없음 확인
  - 커버리지 80% 이상 유지 확인

---

## Dev Notes

### 아키텍처 준수 사항

#### ADR-001: 모듈러 모놀리스 — 의존성 방향

이 Story의 의존성:
```
modules/m1/service.py       ← core/adapters/autorag_adapter.py (AutoRAGAdapter)
                             ← core/adapters/storage_adapter.py (StorageAdapter)
                             ← core/middleware/cost_tracker.py (LLMCostTracker)
                             ← core/middleware/performance.py (measure_time)
                             ← core/schemas/test_case.py (TestCase, TestType)
                             ← core/exceptions.py (DataGenerationError)
                             ← modules/m1/schemas.py (GenerationRequest, GenerationResponse)
                             ← modules/m1/templates.py (TemplateService)
app/api/v1/m1.py             ← modules/m1/service.py (M1Service)
                             ← modules/m1/schemas.py (GenerationRequest, GenerationResponse)
                             ← app/dependencies.py (get_db_session, get_autorag_adapter, get_cost_tracker, get_storage_adapter)
                             ← core/schemas/response.py (APIResponse)
```

의존성 방향: `app` -> `modules` -> `core` (정방향). 역방향 참조 없음.

#### ADR-005: 외부 라이브러리 격리

- M1Service는 AutoRAGAdapter를 DI로 주입받아 사용한다
- `modules/m1/service.py`에서 `autorag`, `pandas` 등 외부 라이브러리를 직접 import하지 않는다
- AutoRAG 파이프라인 실행은 AutoRAGAdapter의 `create_qa_data()` 메서드를 통해서만 수행한다
- Parquet 변환은 AutoRAGAdapter의 `parquet_to_testcases()` 메서드를 통해서만 수행한다

#### ADR-008: LLM 비용 추적

- AutoRAG 내부에서 LLM을 호출하므로 개별 호출 단위의 토큰 추적은 불가능하다
- M1Service에서 파이프라인 단위로 추정 비용을 기록한다
- QACreationConfig의 llm_config에서 모델 정보를 추출하여 추정 비용을 계산한다
- `LLMCostTracker.track_call(module="m1", operation="generate", provider=..., model=..., input_tokens=estimated, output_tokens=estimated)`

### Library/Framework Requirements

#### AutoRAG Data Creation 파이프라인 (Story 2.1에서 구현된 인터페이스)

M1Service는 AutoRAGAdapter의 아래 메서드를 사용한다:

```python
# create_qa_data: 파싱 → 청킹 → QA 생성 → S3 업로드
s3_path = autorag_adapter.create_qa_data(qa_config)  # -> str (S3 경로)

# parquet_to_testcases: S3에서 qa.parquet 다운로드 → TestCase 리스트 변환
test_cases = autorag_adapter.parquet_to_testcases(s3_path)  # -> list[TestCase]
```

QACreationConfig (Story 2.1에서 정의):
```python
QACreationConfig(
    data_path_glob="./data/*",      # 시드 데이터 로컬 경로 (S3→로컬 다운로드 후 임시 경로 사용)
    project_dir="./project_dir",    # AutoRAG 프로젝트 디렉토리
    qa_size=100,                     # 생성할 QA 쌍 수
    llm_config={...},                # LLM 설정
    lang="ko",                       # 언어
    parse_config_path=None,          # 파싱 설정 YAML
    chunk_config_path=None,          # 청킹 설정 YAML
)
```

#### TemplateService (Story 2.2에서 구현된 인터페이스)

```python
# 템플릿 조회
service = TemplateService(session)
template = await service.get_template(template_id)  # -> TemplateResponse
# template.prompt_template: str (LLM에 전달할 프롬프트 템플릿)
# template.parameters: dict (default_qa_count, difficulty_distribution, language)
# template.agent_type: str ("역량진단", "상담", "학습멘토")
# template.category: str ("testing", "training", "security")
```

CATEGORY_TESTTYPE_MAP (Story 2.2에서 정의):
```python
CATEGORY_TESTTYPE_MAP: dict[str, TestType] = {
    "testing": TestType.TESTING,
    "training": TestType.TRAINING,
    "security": TestType.SECURITY,
}
```

#### LLMCostTracker (Story 1.8에서 구현)

```python
tracker = LLMCostTracker(session_factory=async_sessionmaker)
record = await tracker.track_call(
    module="m1",
    operation="generate",
    provider="openai",
    model="gpt-4o",
    input_tokens=1000,
    output_tokens=500,
    pipeline_run_id=None,  # 단건 생성이므로 None
)
```

#### measure_time (Story 1.8에서 구현)

```python
from core.middleware.performance import measure_time

# 이중 타이머 패턴 (시스템 / LLM 시간 분리)
async with measure_time("m1_generate_total", category="system") as total_timer:
    # 전처리 (S3 다운로드, config 조립 등)
    ...
    async with measure_time("m1_llm_call", category="llm") as llm_timer:
        s3_path = autorag_adapter.create_qa_data(qa_config)
    # 후처리 (변환, 메타데이터 적용 등)
    ...
system_time = total_timer.elapsed - llm_timer.elapsed  # 시스템 처리 시간
llm_time = llm_timer.elapsed  # LLM API 호출 시간
```

### Previous Story Intelligence

#### Story 2.1 (AutoRAGAdapter) 학습 사항

- AutoRAGAdapter는 `core/adapters/autorag_adapter.py`에 있다
- `create_qa_data()` 메서드로 AutoRAG Data Creation 파이프라인을 실행한다
- `parquet_to_testcases()` 메서드로 qa.parquet을 TestCase 리스트로 변환한다
- `_handle_error()` 패턴으로 모든 예외를 DataGenerationError로 변환한다
- StorageAdapter를 컴포지션으로 사용한다 (S3 파일 I/O 위임)
- DI 배선: `app/dependencies.py`의 `get_autorag_adapter()` 사용
- 코드 리뷰 이슈: DI 배선 검증 테스트 필수, `suppress` 대신 `mock_open` 사용

#### Story 2.2 (템플릿 관리) 학습 사항

- TemplateService는 `modules/m1/templates.py`에 있다
- CATEGORY_TESTTYPE_MAP은 `dict[str, TestType]` (category -> TestType 매핑)
- TemplateResponse는 `modules/m1/schemas.py`에 있다 (from_attributes=True 설정)
- 코드 리뷰 이슈: DB 예외는 반드시 `try/except SQLAlchemyError -> DataGenerationError` 변환

#### Story 1.8 (비용 추적) 학습 사항

- LLMCostTracker는 `core/middleware/cost_tracker.py`에 있다
- `async_sessionmaker[AsyncSession]`을 생성자에 주입받는다
- `track_call()` 메서드로 비용을 기록한다
- `measure_time()` 컨텍스트 매니저로 시간을 측정한다 (`core/middleware/performance.py`)
- `measure_performance()` 데코레이터도 사용 가능

### 설계 결정 사항

1. **M1Service 의존성 주입 방식**: M1Service는 생성자에서 AsyncSession, AutoRAGAdapter, LLMCostTracker, StorageAdapter를 모두 주입받는다. API 핸들러에서 요청별로 `M1Service(session, adapter, tracker, storage_adapter)` 인스턴스를 생성한다. 이유:
   - AsyncSession은 요청별 생명주기를 가진다
   - AutoRAGAdapter, LLMCostTracker, StorageAdapter는 싱글턴이지만, M1Service가 DI 패턴을 통일하여 테스트 용이성을 확보한다
   - 팩토리 함수(`get_m1_service()`)를 만들지 않는 이유: FastAPI Depends에서 각 의존성을 개별 주입받아 핸들러에서 조립하는 것이 더 유연하다

2. **비용 추정 방식**: AutoRAG 파이프라인은 내부에서 LLM을 호출하므로 정확한 토큰 추적이 불가능하다. 대신:
   - `num_questions` 기반으로 추정: 질문당 평균 입력/출력 토큰을 설정값으로 정의
   - 기본 추정값: 질문당 입력 200토큰, 출력 300토큰 (파싱+청킹+QA생성 합산 추정)
   - 추정값은 향후 실측 데이터로 보정 가능하도록 상수로 분리
   - `_ESTIMATED_TOKENS_PER_QA = {"input": 200, "output": 300}` 상수 정의

3. **도메인 조건 반영 (프롬프트 + 메타데이터 이중 적용)**:
   - **프롬프트 주입 (생성 전):** `_build_qa_config()`에서 도메인 조건을 prompt_template에 삽입하여 AutoRAG가 도메인 특화 질문/응답을 생성하도록 유도한다. 텍스트 레벨 검증(도메인 용어 등)은 AutoRAG가 Mock이므로 불가. 대신 "프롬프트에 도메인 조건이 주입되었는지" 검증으로 대체한다.
   - **메타데이터 후처리 (생성 후):** `_apply_domain_metadata()`에서 각 TestCase의 metadata 필드를 설정한다:
     - `metadata.domain = request.domain or request.domain_description`
     - `metadata.agent_type = template.agent_type`
     - `metadata.difficulty`: difficulty_distribution 비율에 따라 랜덤 분배

4. **시드 데이터 관리**: 시드 데이터는 S3에 업로드된 후 S3 경로로 참조한다. 이유:
   - Celery 작업에 대용량 데이터 직접 전달 금지 (fatal_implications #4)
   - 향후 배치 생성(Story 2.5)에서도 동일한 패턴으로 확장 가능
   - 시드 데이터 업로드 엔드포인트(POST /api/v1/m1/seed-data)를 별도 제공

5. **difficulty_distribution 적용**: 난이도 분포는 AutoRAG 파이프라인에 직접 전달하지 않는다 (AutoRAG API가 난이도 분포를 지원하지 않음). 대신 M1Service에서 후처리로 각 TestCase의 metadata.difficulty를 분포에 따라 분배한다 (예: 100건 생성 시 easy 30건, medium 50건, hard 20건).

6. **test_type 적용**: AutoRAG가 생성한 TestCase의 기본 test_type은 TESTING이다 (parquet_to_testcases의 기본값). M1Service에서 request.test_type으로 오버라이드한다.

### Project Structure Notes

#### 신규 생성 파일

| 파일 | 설명 |
|------|------|
| `modules/m1/service.py` | M1Service 클래스 (합성 테스트케이스 생성 비즈니스 로직) |
| `tests/unit/modules/test_m1_service.py` | M1Service 단위 테스트 |

#### 수정 파일

| 파일 | 변경 내용 |
|------|----------|
| `modules/m1/schemas.py` | GenerationRequest, GenerationResponse 스키마 추가 |
| `modules/m1/__init__.py` | M1Service re-export 추가 |
| `app/api/v1/m1.py` | POST /generate, POST /seed-data 엔드포인트 추가 |
| `app/dependencies.py` | `get_cost_tracker()` 함수 추가 |
| `tests/unit/modules/test_m1_schemas.py` | GenerationRequest/Response 테스트 추가 |
| `tests/unit/app/test_m1_api.py` | POST /generate, POST /seed-data 테스트 추가 |
| `tests/unit/app/test_dependencies.py` | get_cost_tracker DI 테스트 추가 |

#### 이 Story에서의 디렉토리 구조 변경

```
modules/
└── m1/
    ├── __init__.py              <- 업데이트 (M1Service export)
    ├── service.py               <- 신규 생성
    ├── schemas.py               <- 업데이트 (GenerationRequest/Response 추가)
    └── templates.py             (기존, 변경 없음)

app/
├── dependencies.py              <- 업데이트 (get_cost_tracker 추가)
└── api/
    └── v1/
        └── m1.py                <- 업데이트 (POST /generate, POST /seed-data 추가)

tests/
├── unit/
│   ├── modules/
│   │   ├── test_m1_service.py   <- 신규 생성
│   │   └── test_m1_schemas.py   <- 업데이트 (GenerationRequest/Response 테스트)
│   └── app/
│       ├── test_m1_api.py       <- 업데이트 (POST 엔드포인트 테스트)
│       └── test_dependencies.py <- 업데이트 (get_cost_tracker 테스트)
```

### Testing Requirements

#### TDD 순서 (red -> green -> refactor)

**Phase 1: 스키마 (Task 1.2 -> Task 1.1)**
1. RED: GenerationRequest/Response 인스턴스 생성 테스트 -> 실패
2. GREEN: schemas.py에 스키마 추가 -> 통과
3. REFACTOR: 필드 검증 정리

**Phase 2: M1Service (Task 2.4 -> Task 2.1, 2.2, 2.3)**
1. RED: generate_test_cases 테스트 -> 실패
2. GREEN: service.py 구현 -> 통과
3. REFACTOR: 메서드 분리 정리

**Phase 3: API 엔드포인트 (Task 3.2 -> Task 3.1)**
1. RED: POST /generate 테스트 -> 실패
2. GREEN: m1.py 업데이트 -> 통과
3. REFACTOR: 에러 핸들링 정리

**Phase 4: DI (Task 4.2 -> Task 4.1)**
1. RED: get_cost_tracker DI 테스트 -> 실패
2. GREEN: dependencies.py 업데이트 -> 통과
3. REFACTOR: 정리

**Phase 5: 시드 데이터 (Task 5.2 -> Task 5.1)**
1. RED: POST /seed-data 테스트 -> 실패
2. GREEN: 엔드포인트 구현 -> 통과
3. REFACTOR: 파일 검증 정리

#### Mock 사용 범위

| 대상 | Mock 허용 여부 | 이유 |
|------|-------------|------|
| `AutoRAGAdapter` (create_qa_data, parquet_to_testcases) | **허용** | 외부 라이브러리 래퍼. Story 2.1에서 이미 테스트 완료 |
| `LLMCostTracker` (track_call) | **허용** | 외부 DB 세션 의존 |
| `AsyncSession` (session.execute, session.get 등) | **허용** | 외부 서비스 (PostgreSQL DB 접근) |
| `StorageAdapter` (upload, download) | **허용** | 외부 서비스 (S3). M1Service에서 S3→로컬 스테이징에 사용 |
| `TemplateService` | **금지** | 내부 모듈. 대신 AsyncSession을 mock하고 TemplateService는 실제 동작으로 검증 |
| `M1Service` (API 테스트에서) | **금지** | 내부 모듈. 의존성(adapter, tracker, session)만 mock하고 Service는 실제 동작 |
| `TestCase`, `GenerationRequest`, `GenerationResponse` | **금지** | 내부 스키마. 실제 인스턴스 사용 |
| `DataGenerationError` | **금지** | 내부 모듈. 실제 예외 클래스 사용 |
| `TestType`, `ValidationStatus` | **금지** | 내부 모듈. 실제 Enum 사용 |

#### 테스트 픽스처 구조

```python
import pytest
from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

from core.adapters.autorag_adapter import AutoRAGAdapter
from core.adapters.storage_adapter import StorageAdapter
from core.middleware.cost_tracker import LLMCostTracker
from core.schemas.test_case import (
    TestCase,
    TestCaseExpectedOutput,
    TestCaseInput,
    TestCaseMetadata,
    TestType,
    ValidationStatus,
)
from modules.m1.schemas import GenerationRequest


@pytest.fixture
def mock_autorag_adapter():
    """AutoRAGAdapter mock."""
    adapter = MagicMock(spec=AutoRAGAdapter)
    adapter.create_qa_data.return_value = "datasets/test/qa.parquet"
    adapter.parquet_to_testcases.return_value = [
        TestCase(
            input=TestCaseInput(query="테스트 질문 1", context=["문서 내용"]),
            expected_output=TestCaseExpectedOutput(
                response="기대 응답 1", retrieval_gt=["doc_1"],
            ),
            test_type=TestType.TESTING,
        ),
    ]
    return adapter


@pytest.fixture
def mock_cost_tracker():
    """LLMCostTracker mock."""
    tracker = AsyncMock(spec=LLMCostTracker)
    return tracker


@pytest.fixture
def mock_storage_adapter():
    """StorageAdapter mock (S3→로컬 다운로드용)."""
    adapter = MagicMock(spec=StorageAdapter)
    adapter.download.return_value = None  # 다운로드 성공 시 반환값 없음
    return adapter


@pytest.fixture
def sample_generation_request():
    """테스트용 GenerationRequest."""
    return GenerationRequest(
        template_id=uuid4(),
        test_type=TestType.TESTING,
        num_questions=10,
        seed_data_path="datasets/test/seed.txt",
        domain="코딩교육",
    )
```

### fatal_implications Compliance

| # | 규칙 | 이 Story에서의 적용 | 위반 위험 |
|---|------|-------------------|----------|
| 1 | `modules/`에서 외부 라이브러리 직접 import 금지 | `modules/m1/service.py`에서 autorag, pandas import 없음. AutoRAGAdapter를 DI로 주입받아 사용 | **핵심 -- 반드시 준수** |
| 2 | 모듈 간 직접 import 금지 | `modules/m1/`만 변경. `modules/m2/`나 `modules/m3/` 참조 없음 | 없음 |
| 3 | 내부 스키마 없이 외부 데이터 형식 전달 금지 | Parquet 변환은 AutoRAGAdapter 내부에서 처리. M1Service는 TestCase(내부 스키마)만 다룸 | **핵심 -- 반드시 준수** |
| 4 | Celery 작업에 대용량 데이터 직접 전달 금지 | 이 Story에서는 Celery 미사용. 시드 데이터는 S3 경로로 참조. 향후 Story 2.5 배치에서 S3 경로 전달 | 없음 |
| 5 | ARFBaseError 계층 사용하지 않는 예외 처리 금지 | `DataGenerationError(ARFBaseError)` 하위 예외만 사용 | **준수 필수** |
| 6 | LLMCostTracker 없이 LLM API 호출 금지 | `LLMCostTracker.track_call()`로 파이프라인 단위 비용 기록 | **핵심 -- 반드시 준수** |
| 7 | Mock으로 내부 모듈 테스트 금지 | AutoRAGAdapter(외부 래퍼), LLMCostTracker(외부 DB), AsyncSession(외부 DB)만 mock. M1Service, TemplateService, TestCase 등 내부 모듈은 실제 객체 사용 | **주의 -- 준수 필수** |
| 8 | MinIO Python SDK 사용 금지 | StorageAdapter를 통해 S3 접근. minio 패키지 직접 import 없음 | 없음 |
| 9 | Streamlit에서 DB/S3 직접 접근 금지 | 프론트엔드 미관련 | 없음 |
| 10 | 테스트 없이 코드 커밋 금지 | TDD (red -> green -> refactor) 필수 | **필수 준수** |

### 이 Story의 범위와 후속 Story 관계

| 이 Story에서 하는 것 | 하지 않는 것 (후속 Story) |
|---------------------|-------------------------|
| M1Service 클래스 (단건 생성) | 배치 생성 비동기 처리 -- Story 2.5 |
| GenerationRequest/Response 스키마 | RAGAS 기반 품질 검증 -- Story 2.4 |
| POST /api/v1/m1/generate API | M2로 TestSuite 전달 API -- Story 2.6 |
| POST /api/v1/m1/seed-data API | Streamlit UI -- Story 2.7 |
| AutoRAGAdapter 활용 (create_qa_data, parquet_to_testcases) | 커스텀 템플릿 CRUD -- Story 2.8 (P1) |
| LLMCostTracker 파이프라인 단위 비용 추정 | test_suites 테이블 -- Story 2.5 |
| 성능 계측 (measure_time) | |
| 도메인 조건 프롬프트 주입 + 메타데이터 후처리 | |

### Epic 1 회고 액션 아이템 반영

| ID | 항목 | Story 2.3 적용 |
|----|------|---------------|
| AI-P2 | 인수 테스트 파일 분할 (AC 3+이면 분할, 300줄 이하) | AC 4개이므로 파일 분할 권장: AC-1/AC-2 (생성/도메인) + AC-3/AC-4 (에러/비용) |
| AI-P3 | Dev 자기 검증에 lifespan 통합 확인 | M1Service가 lifespan에 등록할 필요 없음 (요청별 생성). 단, get_cost_tracker()의 @lru_cache 동작은 확인 |
| AI-C1 | 외부 라이브러리 API 조사를 SM Step 1에서 수행 | AutoRAG Data Creation API 조사 완료 (Story 2.1 스토리 파일에서 이미 상세 문서화). Context7 API 키 이슈로 온라인 조사 불가했으나 기존 문서로 충분 |
| AI-C2 | 어댑터 패턴 검증 첫 번째 항목 | Step 3 코드 리뷰 체크리스트 첫 항목: "modules/m1/service.py에서 autorag, pandas 직접 import가 없는가?" |
| AI-C3 | TEA 스코어 90 이상 유지 | Step 2.5 TEA 리뷰 시 확인 |

### References

| 문서 | 경로 | 참조 섹션 |
|------|------|----------|
| architecture.md | `_bmad-output/planning-artifacts/architecture.md` | ADR-005 (어댑터 패턴), ADR-001 (모듈러 모놀리스), ADR-008 (비용 추적), M1Service 코드 패턴, 데이터 흐름 |
| project-context.md | `_bmad-output/project-context.md` | Section 2 (구현 규칙), Section 3 (코드 패턴), Section 4 (테스트 규칙), Section 7 (데이터 아키텍처) |
| epics.md | `_bmad-output/planning-artifacts/epics.md` | Story 2.3 AC (line 418-447), FR-M1-004 (line 24), FR-M1-005 (line 25), 보류사항 #2 (line 1118) |
| prd.md | `_bmad-output/planning-artifacts/prd.md` | FR-M1-004 (line 403-410), FR-M1-005 (line 412-418) |
| Story 2.1 | `_bmad-output/implementation-artifacts/2-1-autorag-adapter.md` | AutoRAGAdapter 인터페이스, QACreationConfig, DI 패턴 |
| Story 2.2 | `_bmad-output/implementation-artifacts/2-2-agent-templates.md` | TemplateService, CATEGORY_TESTTYPE_MAP, TemplateResponse, DB 예외 변환 패턴 |
| CLAUDE.md | `CLAUDE.md` (프로젝트 루트) | critical_rules, fatal_implications, patterns |
| core/adapters/autorag_adapter.py | `core/adapters/autorag_adapter.py` | create_qa_data, parquet_to_testcases, QACreationConfig, _handle_error |
| core/middleware/cost_tracker.py | `core/middleware/cost_tracker.py` | LLMCostTracker, track_call, check_budget |
| core/middleware/performance.py | `core/middleware/performance.py` | measure_time, measure_performance, TimerResult |
| modules/m1/templates.py | `modules/m1/templates.py` | TemplateService, CATEGORY_TESTTYPE_MAP |
| modules/m1/schemas.py | `modules/m1/schemas.py` | TemplateResponse, TemplateListResponse |
| core/schemas/test_case.py | `core/schemas/test_case.py` | TestCase, TestType, ValidationStatus, TestCaseMetadata |
| core/exceptions.py | `core/exceptions.py` | DataGenerationError (line 48-49) |
| app/dependencies.py | `app/dependencies.py` | get_db_session, get_autorag_adapter, get_storage_adapter |
| app/api/v1/m1.py | `app/api/v1/m1.py` | 기존 GET /templates 패턴 참조 |

---

## Dev Agent Record

### Agent Model Used
### Debug Log References
### Completion Notes List
### File List

#### 신규 생성

| 파일 | 설명 |
|------|------|
| `modules/m1/service.py` | M1Service 클래스 (합성 테스트케이스 생성 비즈니스 로직) |
| `tests/unit/modules/test_m1_service.py` | M1Service 단위 테스트 |
| `tests/acceptance/test_story_2_3_generation.py` | 인수 테스트 (AC-1, AC-2: 생성/도메인) |
| `tests/acceptance/test_story_2_3_error_cost_di.py` | 인수 테스트 (AC-3, AC-4: 에러/비용/DI) |

#### 수정

| 파일 | 변경 내용 |
|------|----------|
| `modules/m1/schemas.py` | GenerationRequest, GenerationResponse 스키마 추가 |
| `modules/m1/__init__.py` | M1Service re-export 추가 |
| `app/api/v1/m1.py` | POST /generate, POST /seed-data 엔드포인트 추가 + Settings DI 주입 수정 |
| `app/dependencies.py` | get_cost_tracker() 함수 추가 |
| `tests/unit/modules/test_m1_schemas.py` | GenerationRequest/Response 테스트 추가 |
| `tests/unit/app/test_m1_api.py` | POST /generate, POST /seed-data 테스트 추가 |
| `tests/unit/app/test_dependencies.py` | get_cost_tracker DI 테스트 추가 |
