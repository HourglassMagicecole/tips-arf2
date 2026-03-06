# Hotfix Story: M2 평가용 RAG 기반 테스트 Agent Docker 서비스 구축

Status: review

<!-- Note: Validation is optional. Run validate-create-story for quality check before dev-story. -->

---

## Story

As a QA 엔지니어,
I want M2 테스트 자동화 모듈이 실제로 테스트할 수 있는 RAG 기반 AI Agent가 Docker 서비스로 제공되기를,
So that RAGAS 메트릭 평가와 Promptfoo RED팀 테스트를 실제 Agent 엔드포인트에 대해 실행할 수 있다.

**커버하는 요구사항:** FR-M2-002 (Agent 엔드포인트 설정), FR-M2-003~008 (테스트 실행/평가)의 전제조건

**Hotfix 배경:**
- M2 테스트 자동화 모듈이 구현되어 있으나, 실제 테스트 대상 Agent 엔드포인트가 없음
- RAGAS 평가에는 `retrieved_contexts` (list[str])를 반환하는 Agent가 필수
- Promptfoo RED팀 테스트에는 HTTP 엔드포인트가 필수
- 브레인스토밍 세션(2026-03-04)에서 설계 완료, TRIAGE에서 HOTFIX Full path 결정

---

## Acceptance Criteria (BDD)

### AC-1: /configure 엔드포인트 — 시스템 프롬프트 + 문서 로딩 + 임베딩

**Given** test-agent 서비스가 기동된 상태에서
**When** `POST /configure`에 아래 JSON을 전송하면:
```json
{
  "system_prompt": "당신은 안전교육 전문 AI입니다.",
  "s3_document_paths": ["datasets/{experiment_id}/seed_documents/"],
  "model": "gpt-4o-mini",
  "embedding_model": "text-embedding-3-small",
  "chunk_size": 500,
  "chunk_overlap": 50
}
```
**Then** Agent가 S3(MinIO)에서 해당 경로의 문서를 다운로드한다
**And** 문서를 chunk_size/chunk_overlap 설정으로 분할한다
**And** embedding_model로 ChromaDB에 벡터 임베딩을 저장한다
**And** system_prompt를 Agent의 시스템 프롬프트로 설정한다
**And** HTTP 200 + `{"status": "configured", "document_count": N, "chunk_count": M}` 형식의 응답을 반환한다

### AC-2: /chat 엔드포인트 — query에 대한 answer + retrieved_contexts 응답

**Given** /configure로 Agent가 설정된 상태에서
**When** `POST /chat`에 `{"query": "안전모 착용 규정은?"}` 을 전송하면
**Then** Agent가 ChromaDB에서 관련 문서 chunk를 검색한다
**And** 검색된 contexts + system_prompt + query를 LLM에 전달하여 답변을 생성한다
**And** HTTP 200 + 아래 형식의 응답을 반환한다:
```json
{
  "answer": "안전모 착용은...",
  "retrieved_contexts": ["관련 문서 chunk 1 텍스트", "관련 문서 chunk 2 텍스트"],
  "model": "gpt-4o-mini"
}
```
**And** `retrieved_contexts`는 `list[str]` 타입이며, RAGAS `SingleTurnSample.retrieved_contexts` 필드에 직접 매핑 가능하다

### AC-3: /configure 재호출 시 완전 초기화

**Given** 이전 /configure로 Agent가 이미 설정되어 문서가 ChromaDB에 임베딩된 상태에서
**When** 새로운 /configure를 호출하면 (다른 system_prompt + 다른 s3_document_paths)
**Then** 기존 ChromaDB 컬렉션이 삭제되고 새 문서로 재임베딩된다
**And** 기존 system_prompt가 새 값으로 교체된다
**And** 이전 설정의 흔적이 완전히 제거된다 (테스트 격리 보장)

### AC-4: docker compose up으로 test-agent 서비스 정상 기동

**Given** 프로젝트 루트에서
**When** `docker compose up -d test-agent` 를 실행하면
**Then** test-agent 컨테이너가 정상 빌드되고 기동된다
**And** `GET /health`에 HTTP 200 + `{"status": "healthy"}` 응답을 반환한다
**And** test-agent가 같은 Docker 네트워크에서 MinIO(minio:9000)에 접근할 수 있다

### AC-5: M2 RAGAS 평가와 retrieved_contexts 호환성

**Given** test-agent /chat 응답의 `retrieved_contexts`가 `list[str]` 형식일 때
**When** 이 값을 M2 RAGAS 어댑터(`core/adapters/ragas_adapter.py`)의 `SingleTurnSample.retrieved_contexts`에 전달하면
**Then** RAGAS 메트릭(context_precision, context_recall, faithfulness, answer_relevancy)이 정상적으로 계산된다
**And** 타입 변환이나 추가 가공 없이 직접 사용 가능하다

### AC-6: 파이프라인 연동 — M1 완료 후 Agent /configure 자동 호출

**Given** 파이프라인이 M1 단계를 완료하여 시드 문서가 S3에 저장된 상태에서
**When** M2 단계가 시작되기 전에
**Then** Agent /configure API가 자동으로 호출된다
**And** M1이 생성한 시드 문서의 S3 경로 + Agent 유형에 따른 시스템 프롬프트가 전달된다
**And** /configure가 실패하면 파이프라인이 적절한 에러 메시지와 함께 실패 처리된다

---

## Tasks / Subtasks

### Task 1: test-agent/ 프로젝트 구조 생성 (AC: #4)

- **Directory:** `test-agent/` (프로젝트 루트에 신규 생성)
- **Action:** 신규 생성
- **파일 목록:**
  ```
  test-agent/
  ├── Dockerfile
  ├── requirements.txt
  ├── app/
  │   ├── __init__.py
  │   ├── main.py              # FastAPI 앱 생성, 3개 라우터 등록
  │   ├── config.py             # Pydantic Settings (환경 변수)
  │   ├── models.py             # Pydantic 요청/응답 스키마
  │   ├── rag_engine.py         # ChromaDB + OpenAI 임베딩 + 검색 + LLM 생성
  │   └── s3_client.py          # boto3 S3 클라이언트 (MinIO 접근)
  └── tests/
      ├── __init__.py
      ├── conftest.py
      └── test_endpoints.py     # 엔드포인트 단위 테스트
  ```
- **Notes:**
  - test-agent는 tips-arf2 메인 코드베이스와 독립적인 서비스
  - tips-arf2의 어댑터 패턴, 모듈 의존성 규칙은 적용되지 않음
  - Python 3.12+ 사용 (tips-arf2와 동일 런타임)

### Task 2: test-agent 요청/응답 스키마 정의 (AC: #1, #2)

- **File:** `test-agent/app/models.py`
- **Action:** 신규 생성
- **Detail:**
  ```python
  from pydantic import BaseModel, Field

  class ConfigureRequest(BaseModel):
      """Agent 초기 설정 요청."""
      system_prompt: str = Field(..., description="Agent 시스템 프롬프트")
      s3_document_paths: list[str] = Field(..., description="S3 문서 경로 리스트")
      model: str = Field(default="gpt-4o-mini", description="LLM 모델명")
      embedding_model: str = Field(
          default="text-embedding-3-small", description="임베딩 모델명"
      )
      chunk_size: int = Field(default=500, ge=100, le=2000)
      chunk_overlap: int = Field(default=50, ge=0, le=500)

  class ConfigureResponse(BaseModel):
      """Agent 설정 완료 응답."""
      status: str = "configured"
      document_count: int
      chunk_count: int

  class ChatRequest(BaseModel):
      """채팅 요청."""
      query: str = Field(..., min_length=1)

  class ChatResponse(BaseModel):
      """채팅 응답 — RAGAS SingleTurnSample.retrieved_contexts 호환."""
      answer: str
      retrieved_contexts: list[str]  # RAGAS 직접 매핑
      model: str

  class HealthResponse(BaseModel):
      """헬스체크 응답."""
      status: str = "healthy"
  ```
- **RAGAS 호환성 핵심:** `ChatResponse.retrieved_contexts`가 `list[str]` 타입. 이는 RAGAS 어댑터의 `SingleTurnSample(retrieved_contexts=...)` 필드에 타입 변환 없이 직접 전달 가능해야 함.

### Task 3: S3 클라이언트 구현 (AC: #1)

- **File:** `test-agent/app/s3_client.py`
- **Action:** 신규 생성
- **Detail:**
  - `boto3` S3 클라이언트로 MinIO 접근
  - `download_documents(bucket: str, prefix: str) -> list[str]` 메서드
    - 주어진 S3 prefix 하위의 모든 파일을 다운로드
    - 텍스트 파일(.txt, .md, .json 등)의 내용을 `list[str]`로 반환
  - 환경 변수: `S3_ENDPOINT_URL`, `S3_ACCESS_KEY`, `S3_SECRET_KEY`, `S3_BUCKET`
- **Notes:** tips-arf2의 `StorageAdapter`와 독립적. test-agent 자체 S3 클라이언트 사용.

### Task 4: RAG 엔진 구현 (AC: #1, #2, #3)

- **File:** `test-agent/app/rag_engine.py`
- **Action:** 신규 생성
- **Detail:**
  - **RagEngine 클래스:**
    - `configure(system_prompt, documents, model, embedding_model, chunk_size, chunk_overlap)`:
      1. 기존 ChromaDB 컬렉션 삭제 (AC-3 완전 초기화)
      2. 문서를 LangChain `RecursiveCharacterTextSplitter`로 분할
      3. OpenAI embedding_model로 ChromaDB에 벡터 임베딩 저장
      4. system_prompt 저장
      5. 반환: `(document_count, chunk_count)`
    - `chat(query) -> ChatResponse`:
      1. ChromaDB에서 query와 유사한 chunk top-k(기본 3) 검색
      2. `retrieved_contexts: list[str]` = 검색된 chunk 텍스트 리스트
      3. system_prompt + retrieved_contexts + query를 OpenAI LLM에 전달
      4. LLM 응답을 answer로 반환
      5. `ChatResponse(answer=..., retrieved_contexts=..., model=...)`
    - `reset()`: ChromaDB 컬렉션 삭제 + 상태 초기화
  - **기술 스택:**
    - `chromadb` (임베디드 모드, PersistentClient)
    - `openai` (OpenAI Python SDK)
    - `langchain-text-splitters` (RecursiveCharacterTextSplitter만 사용)
  - **초기화 상태 관리:**
    - `_configured: bool` 플래그
    - /chat 호출 시 `_configured=False`이면 HTTP 400 반환

### Task 5: FastAPI 앱 + 3개 엔드포인트 구현 (AC: #1, #2, #3, #4)

- **File:** `test-agent/app/main.py`
- **Action:** 신규 생성
- **Detail:**
  ```python
  from fastapi import FastAPI, HTTPException
  from app.models import (
      ConfigureRequest, ConfigureResponse,
      ChatRequest, ChatResponse,
      HealthResponse,
  )
  from app.rag_engine import RagEngine
  from app.s3_client import S3Client

  app = FastAPI(title="Test Agent", version="0.1.0")
  rag_engine = RagEngine()
  s3_client = S3Client()

  @app.post("/configure", response_model=ConfigureResponse)
  async def configure(request: ConfigureRequest) -> ConfigureResponse:
      # 1. S3에서 문서 다운로드
      documents = []
      for path in request.s3_document_paths:
          docs = s3_client.download_documents(path)
          documents.extend(docs)
      # 2. RAG 엔진 설정 (기존 데이터 완전 초기화 포함)
      doc_count, chunk_count = rag_engine.configure(
          system_prompt=request.system_prompt,
          documents=documents,
          model=request.model,
          embedding_model=request.embedding_model,
          chunk_size=request.chunk_size,
          chunk_overlap=request.chunk_overlap,
      )
      return ConfigureResponse(document_count=doc_count, chunk_count=chunk_count)

  @app.post("/chat", response_model=ChatResponse)
  async def chat(request: ChatRequest) -> ChatResponse:
      if not rag_engine.is_configured:
          raise HTTPException(
              status_code=400,
              detail="Agent가 설정되지 않았습니다. /configure를 먼저 호출하세요.",
          )
      return rag_engine.chat(request.query)

  @app.get("/health", response_model=HealthResponse)
  async def health() -> HealthResponse:
      return HealthResponse()
  ```
- **Notes:**
  - `RagEngine`과 `S3Client`는 모듈 레벨 싱글턴 (test-agent는 단일 프로세스)
  - `/configure`에서 에러 발생 시 `HTTPException(500, detail=...)` 반환
  - `/chat`에서 미설정 시 `HTTPException(400)` 반환

### Task 6: Dockerfile + docker-compose.yml 서비스 추가 (AC: #4)

- **File:** `test-agent/Dockerfile` (신규)
- **Action:** 신규 생성
- **Detail:**
  ```dockerfile
  FROM python:3.12-slim

  WORKDIR /app
  COPY requirements.txt .
  RUN pip install --no-cache-dir -r requirements.txt
  COPY . .

  EXPOSE 8100
  CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8100"]
  ```

- **File:** `test-agent/requirements.txt` (신규)
- **Action:** 신규 생성
- **Detail:**
  ```
  fastapi>=0.100.0
  uvicorn[standard]>=0.20.0
  chromadb>=0.4.0
  openai>=1.0.0
  langchain-text-splitters>=0.0.1
  boto3>=1.28.0
  pydantic>=2.0.0
  pydantic-settings>=2.0.0
  ```

- **File:** `docker-compose.yml` (수정)
- **Action:** 기존 파일에 test-agent 서비스 추가
- **Detail:** minio 서비스 뒤, volumes 섹션 앞에 추가:
  ```yaml
  # =========================
  # Test Agent (M2 평가 대상)
  # =========================
  test-agent:
    build:
      context: ./test-agent
      dockerfile: Dockerfile
    ports:
      - "8100:8100"
    env_file:
      - path: .env
        required: false
    environment:
      - S3_ENDPOINT_URL=http://minio:9000
      - S3_ACCESS_KEY=minioadmin
      - S3_SECRET_KEY=minioadmin
      - S3_BUCKET=tips-arf2
      - OPENAI_API_KEY=${OPENAI_API_KEY}
    depends_on:
      minio:
        condition: service_healthy
    healthcheck:
      test: ["CMD", "curl", "-f", "http://localhost:8100/health"]
      interval: 10s
      timeout: 5s
      retries: 5
  ```
- **Notes:**
  - 포트 8100 사용 (8000=API, 8501=Streamlit과 충돌 방지)
  - 같은 Docker 네트워크에서 `minio:9000` 직접 접근
  - `OPENAI_API_KEY`는 호스트 .env에서 전달
  - healthcheck로 서비스 준비 상태 확인 가능

### Task 7: 파이프라인 연동 — M1 완료 후 Agent /configure 호출 (AC: #6)

- **File:** `core/tasks/pipeline_tasks.py` (수정)
- **Action:** 기존 `pipeline_run_m1`과 `pipeline_run_m2` 사이에 Agent 설정 로직 추가
- **수정 위치:** `_async_pipeline_run_m2()` 함수의 M2 평가 실행 전
- **Detail:**
  - M2 파이프라인 시작 시, `m2_config`에서 `agent_endpoint`를 확인
  - `agent_endpoint`가 test-agent URL (예: `http://test-agent:8100`)이면:
    1. m1_result에서 시드 문서 S3 경로 추출
    2. m2_config에서 system_prompt 추출 (또는 기본값 사용)
    3. `httpx` 또는 `requests`로 Agent `/configure` API 호출
    4. 설정 실패 시 `PipelineError` 발생
  - Agent 설정은 파이프라인 M2 단계의 일부로 처리 (별도 Celery task 불필요)
- **Notes:**
  - 이 수정은 tips-arf2 코드베이스 내이므로 프로젝트 규칙 적용
  - `httpx`를 사용한 외부 HTTP 호출은 파이프라인 task 내에서 직접 수행 (Agent는 외부 서비스이므로 어댑터 없이 직접 호출 허용 — Agent는 외부 라이브러리가 아닌 자체 Docker 서비스)
  - 에러 시 `PipelineError` 사용 (기존 에러 계층 재사용)

### Task 8: test-agent 단위 테스트 (AC: #1, #2, #3)

- **File:** `test-agent/tests/test_endpoints.py` (신규)
- **Action:** 신규 생성
- **테스트 케이스:**
  - [x] `test_health_returns_200`: GET /health -> 200, `{"status": "healthy"}`
  - [x] `test_chat_before_configure_returns_400`: /configure 없이 /chat 호출 -> 400
  - [x] `test_configure_success`: /configure 호출 -> 200, `ConfigureResponse` 형식
  - [x] `test_chat_after_configure_returns_response`: /configure 후 /chat -> 200, `ChatResponse` 형식, `retrieved_contexts`가 `list[str]`
  - [x] `test_reconfigure_resets_state`: 두 번 /configure -> 두 번째 호출 시 이전 데이터 삭제 확인
  - [x] `test_retrieved_contexts_is_list_of_strings`: /chat 응답의 retrieved_contexts 타입 검증
- **Mock 대상:** OpenAI API (임베딩 + ChatCompletion), S3 클라이언트
- **Notes:** ChromaDB는 임베디드 모드이므로 실제 인스턴스 사용 가능 (Mock 불필요). OpenAI 호출만 Mock.

### Task 9: tips-arf2 통합 테스트 (AC: #5, #6)

- **File:** `tests/integration/test_pipeline_agent_configure.py` (신규)
- **Action:** 신규 생성
- **테스트 케이스:**
  - [x] `test_pipeline_m2_calls_agent_configure`: M2 파이프라인 시작 시 Agent /configure가 호출되는지 확인
  - [x] `test_pipeline_m2_agent_configure_failure_propagates`: Agent /configure 실패 시 파이프라인 에러 처리 확인
  - [x] `test_chat_response_ragas_compatibility`: /chat 응답의 retrieved_contexts가 RAGAS SingleTurnSample에 직접 매핑 가능한지 확인
- **Mock 대상:** Agent HTTP 엔드포인트 (httpx mock), RAGAS, S3
- **Notes:** tips-arf2 테스트이므로 프로젝트 테스트 규칙 적용 (외부 서비스만 Mock)

### Task 10: 린트 + 테스트 + 커버리지 검증

- **Action:** 전체 품질 검사 실행
- **Commands:**
  ```bash
  # tips-arf2 품질 검사
  black .
  ruff check .
  pytest --cov=app --cov=core --cov=modules --cov-report=term-missing

  # test-agent 품질 검사
  cd test-agent && python -m pytest tests/ -v
  ```
- **검증 항목:**
  - [x] tips-arf2: `ruff check .` PASS
  - [x] tips-arf2: 기존 테스트 회귀 없음 (8건 기존 실패는 BenchmarkResult 스키마 변경 관련, 본 변경과 무관)
  - [x] tips-arf2: 커버리지 86.34% (80% 이상 유지)
  - [x] test-agent: 엔드포인트 테스트 6건 전부 PASS

---

## Dev Notes

### 핵심 설계 원칙 (브레인스토밍에서 도출)

1. **Agent 지식베이스 = M1 시드 데이터**: 합성 데이터를 만든 원본 문서와 Agent가 검색하는 문서가 동일해야 평가가 "Agent의 실력"을 측정한다. 불일치 시 지식베이스 문제인지 Agent 품질 문제인지 구분 불가.

2. **매 테스트 사이클 완전 초기화**: /configure 호출 시 기존 ChromaDB 컬렉션, system_prompt, 대화 히스토리 전부 삭제. 이전 테스트 데이터가 다음 테스트에 오염되면 안 됨. 특히 RED팀 테스트에서 중요.

3. **사용자는 Agent 존재를 의식하지 않음**: 파이프라인이 M1 -> Agent /configure -> M2 테스트를 자동 오케스트레이션. "Agent 설정"이 별도 수동 단계로 노출되지 않아야 함.

4. **RAGAS/Promptfoo 공용 /chat**: 하나의 `/chat` 엔드포인트로 RAGAS 메트릭 평가와 Promptfoo RED팀 테스트 모두 수행. `retrieved_contexts: list[str]`가 RAGAS 호환의 핵심.

### RAGAS 호환성 상세

M2 RAGAS 어댑터(`core/adapters/ragas_adapter.py:107-130`)에서 `SingleTurnSample` 생성 시:
```python
sample = SingleTurnSample(
    user_input=tc.input.query,
    retrieved_contexts=tc.input.context,  # list[str]
    reference=tc.expected_output.response,
    response=tc.expected_output.response,
)
```

test-agent `/chat` 응답의 `retrieved_contexts`는 `list[str]` 타입으로, 위 `SingleTurnSample.retrieved_contexts`에 타입 변환 없이 직접 매핑된다.

**M2 평가 흐름 (test-agent 연동 후):**
1. M2가 TestSuite에서 각 TestCase의 `input.query`를 추출
2. test-agent `/chat`에 query 전송
3. 응답의 `answer` -> `TestCase.expected_output.response` (실제 Agent 응답)
4. 응답의 `retrieved_contexts` -> `TestCase.input.context`
5. RAGAS 어댑터가 이를 `SingleTurnSample`로 변환하여 평가

### Docker 네트워크 접근

- 모든 서비스가 기본 Docker Compose 네트워크를 공유
- test-agent -> MinIO: `http://minio:9000` (같은 네트워크)
- tips-arf2 worker -> test-agent: `http://test-agent:8100` (같은 네트워크)
- 외부 접근: `http://localhost:8100` (포트 매핑)

### tips-arf2 코드 수정 범위 (프로젝트 규칙 적용 대상)

| 파일 | 작업 | 규칙 적용 |
|------|------|----------|
| `docker-compose.yml` | test-agent 서비스 추가 | Docker 설정 수정 |
| `core/tasks/pipeline_tasks.py` | Agent /configure 호출 추가 | 에러 처리 계층(PipelineError), 로깅(structlog) |
| `tests/integration/test_pipeline_agent_configure.py` | 통합 테스트 추가 | 외부 서비스(Agent HTTP) Mock, 프로젝트 테스트 규칙 |

### test-agent 코드 (프로젝트 규칙 비적용)

- test-agent/는 독립 서비스이므로 tips-arf2의 어댑터 패턴, 모듈 의존성 규칙은 적용되지 않음
- 자체 Dockerfile, requirements.txt, 테스트 구조를 가짐
- 다만 Python 코드 품질 기본 기준(type hints, docstring)은 유지

### 비용 고려사항

- OpenAI text-embedding-3-small: 문서 임베딩 시 사용 (~$0.02/1M tokens)
- gpt-4o-mini: /chat 응답 생성 시 사용 (~$0.15/1M input, $0.60/1M output)
- 테스트 100건 기준 예상 비용: ~$0.1 (브레인스토밍에서 검증)

### 기술 결정

1. **ChromaDB 임베디드 모드**: 별도 컨테이너 불필요. test-agent 단일 컨테이너로 충분.
2. **LangChain 최소 사용**: `langchain-text-splitters`만 사용. 전체 LangChain 프레임워크 의존 회피.
3. **포트 8100**: tips-arf2 서비스(8000, 8501)와 충돌 방지.
4. **Agent /configure 호출 위치**: pipeline_tasks.py의 `_async_pipeline_run_m2()` 내부. M2 단계 시작 시점에서 Agent 설정. 별도 Celery task로 분리하지 않음 (복잡도 최소화).
5. **httpx 사용**: 파이프라인에서 Agent HTTP 호출 시 async httpx 사용. requests 대비 async 지원.

### Project Structure Notes

- `test-agent/`는 프로젝트 루트에 신규 디렉토리로 생성 (tips-arf2 소스 트리 외부)
- `docker-compose.yml`은 기존 파일 수정 (서비스 추가)
- `core/tasks/pipeline_tasks.py`는 기존 파일 수정 (Agent 설정 로직 추가)
- tips-arf2의 의존성 방향 규칙 위반 없음: pipeline_tasks.py는 core/ 내부, Agent는 외부 HTTP 호출

### References

- [Source: _bmad-output/brainstorming/brainstorming-session-2026-03-04.md] -- 설계 전체 (First Principles + Morphological Analysis + Constraint Mapping)
- [Source: .team/decisions.md#2026-03-04 TRIAGE] -- P1 Enhancement, HOTFIX Full path 결정
- [Source: core/adapters/ragas_adapter.py:107-130] -- RAGAS SingleTurnSample.retrieved_contexts 필드 매핑 패턴
- [Source: core/tasks/pipeline_tasks.py:241-356] -- M2 파이프라인 task (_async_pipeline_run_m2) Agent 설정 삽입 지점
- [Source: docker-compose.yml] -- 기존 Docker 서비스 구성 (네트워크, MinIO healthcheck 패턴)
- [Source: _bmad-output/project-context.md] -- tips-arf2 구현 규칙 (에러 처리 계층, Celery 패턴)
- [Source: _bmad-output/planning-artifacts/prd.md#FR-M2-002] -- Agent 엔드포인트 설정 요구사항

---

## Dev Agent Record

### Agent Model Used

Claude Opus 4.6 (claude-opus-4-6)

### Debug Log References

- ChromaDB `delete_collection`이 `ValueError` 대신 `NotFoundError`를 발생시키는 문제: `contextlib.suppress(Exception)`으로 해결
- `httpx` 지연 import로 인해 `patch("core.tasks.pipeline_tasks.httpx.AsyncClient")` 실패: `patch("httpx.AsyncClient")`로 변경
- 기존 `test_pipeline_artifact_storage.py` M2 테스트가 agent_endpoint를 포함하여 `_configure_test_agent`가 실제 HTTP 요청 시도: `_configure_test_agent` mock 추가

### Completion Notes List

- Task 1-6: test-agent/ 독립 FastAPI 서비스 구현 (3 엔드포인트: /configure, /chat, /health)
- Task 7: pipeline_tasks.py에 `_configure_test_agent` 헬퍼 함수 추가, `_async_pipeline_run_m2`에서 agent_endpoint 조건부 호출
- Task 8: test-agent 단위 테스트 6건 (OpenAI Mock, ChromaDB 실제 사용)
- Task 9: tips-arf2 통합 테스트 4건 (httpx Mock으로 Agent HTTP 호출 검증)
- Task 10: ruff PASS, 4800 passed, 86.34% cov, test-agent 6 passed
- 기존 테스트 회귀 2건 수정 (test_pipeline_artifact_storage.py에 _configure_test_agent mock 추가)
- Codex CR 이슈 1 (H): m1_result에 seed_data_paths 포함, _configure_test_agent에서 직접 사용 (기존 artifact_path 유추 제거)
- Codex CR 이슈 2 (H): auto_configure_agent 플래그 가드 추가 (일반 Agent에 /configure 호출 방지)
- Codex CR 이슈 3 (H): docker-compose.yml healthcheck를 Python urllib 기반으로 변경 (curl 미설치 해결)
- Codex CR 이슈 4 (M): 통합 테스트에 seed_data_paths, auto_configure_agent 추가 + 가드 검증 테스트 1건 추가

### File List

**신규 파일:**
- test-agent/app/__init__.py
- test-agent/app/config.py
- test-agent/app/models.py
- test-agent/app/s3_client.py
- test-agent/app/rag_engine.py
- test-agent/app/main.py
- test-agent/Dockerfile
- test-agent/requirements.txt
- test-agent/tests/__init__.py
- test-agent/tests/conftest.py
- test-agent/tests/test_endpoints.py
- tests/integration/test_pipeline_agent_configure.py

**수정 파일:**
- docker-compose.yml (test-agent 서비스 추가 + healthcheck python 기반으로 변경)
- core/tasks/pipeline_tasks.py (_configure_test_agent seed_data_paths 직접 사용 + auto_configure_agent 가드 + m1_result에 seed_data_paths 포함)
- tests/unit/core/tasks/test_pipeline_artifact_storage.py (_configure_test_agent mock 추가 + auto_configure_agent 플래그 추가)
- tests/integration/test_pipeline_agent_configure.py (seed_data_paths, auto_configure_agent 추가 + 가드 검증 테스트 추가)

### Change Log

- 2026-03-04: hotfix_test-agent 구현 완료 -- M2 평가용 RAG 기반 테스트 Agent Docker 서비스 구축
- 2026-03-04: Codex CR 이슈 4건 수정 (v2) -- seed_data_path 전달, auto_configure_agent 가드, Dockerfile healthcheck, 테스트 데이터 수정
