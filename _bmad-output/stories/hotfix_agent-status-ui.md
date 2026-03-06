# Hotfix Story: M2 테스트 실행 페이지 — test-agent 상태 확인 UI

Status: review

<!-- Note: Validation is optional. Run validate-create-story for quality check before dev-story. -->

---

## Story

As a QA 엔지니어,
I want M2 테스트 실행 페이지에서 test-agent의 연결 상태, 적용된 시스템 프롬프트, 현재 설정 정보를 확인할 수 있기를,
So that 테스트 실행 전에 Agent가 올바르게 설정되어 있는지 검증하고, 설정 문제를 조기에 발견할 수 있다.

**커버하는 요구사항:** FR-M2-002 (Agent 엔드포인트 설정)의 UX 보완

**Hotfix 배경:**
- hotfix_test-agent로 RAG 기반 테스트 Agent Docker 서비스를 구축 완료
- 현재 M2 테스트 실행 페이지에서 Agent URL 입력 + 연결 테스트(reachable 확인)만 가능
- Agent가 `/configure`로 설정된 상태인지, 어떤 시스템 프롬프트와 모델이 적용되어 있는지, 문서가 몇 건 로딩되어 있는지 확인할 수 없음
- 테스트 실행 전 Agent 상태 확인은 디버깅과 설정 검증에 필수적

---

## Acceptance Criteria (BDD)

### AC-1: test-agent GET /status 엔드포인트 -- 현재 설정 상태 반환

**Given** test-agent 서비스가 기동된 상태에서
**When** `GET /status`를 호출하면
**Then** HTTP 200 + 아래 형식의 JSON 응답을 반환한다:
```json
{
  "configured": true,
  "system_prompt": "당신은 안전교육 전문 AI입니다.",
  "model": "gpt-4o-mini",
  "embedding_model": "text-embedding-3-small",
  "document_count": 5,
  "chunk_count": 42,
  "top_k": 3
}
```
**And** `configured`가 `false`이면 다른 필드들은 기본값 또는 빈 값을 반환한다:
```json
{
  "configured": false,
  "system_prompt": "",
  "model": "gpt-4o-mini",
  "embedding_model": "text-embedding-3-small",
  "document_count": 0,
  "chunk_count": 0,
  "top_k": 3
}
```

### AC-2: Streamlit 테스트 실행 페이지 -- Agent 상태 패널 표시

**Given** M2 테스트 실행 페이지(`3_test_evaluation.py`)가 로드된 상태에서
**When** "Agent 엔드포인트 설정" 섹션에서 Agent URL이 입력되어 있을 때
**Then** Agent URL 아래에 "Agent 상태 확인" 버튼이 표시된다
**And** 버튼 클릭 시 입력된 Agent URL의 `/status` 엔드포인트를 호출하여 상태 정보를 표시한다
**And** 상태 패널에 아래 정보가 표시된다:
  - 설정 상태: "설정됨" (초록) 또는 "미설정" (빨강)
  - 시스템 프롬프트 (설정된 경우, 100자 미리보기 + 전체 보기 확장)
  - LLM 모델명
  - 임베딩 모델명
  - 로딩된 문서 수 / 청크 수
  - top_k 값

### AC-3: Agent 미연결 시 상태 패널 에러 처리

**Given** M2 테스트 실행 페이지에서 Agent URL이 입력되어 있으나 Agent 서비스가 미기동 상태일 때
**When** "Agent 상태 확인" 버튼을 클릭하면
**Then** "Agent에 연결할 수 없습니다" 경고 메시지가 표시된다
**And** 연결 타임아웃은 5초 이내로 처리된다

### AC-4: Streamlit에서 test-agent HTTP 직접 호출 허용 판단

**Given** CLAUDE.md 규칙 "Streamlit에서 DB/S3 직접 접근 금지"와 test-agent가 DB/S3가 아닌 별도 HTTP 서비스인 점을 고려할 때
**When** Streamlit이 test-agent `/status`를 호출할 때
**Then** Streamlit 페이지에서 `httpx`로 test-agent에 직접 HTTP 호출한다 (FastAPI 백엔드 프록시 불필요)
**And** 이유: test-agent는 DB/S3가 아닌 독립 HTTP 서비스이며, `/status`는 읽기 전용 단순 GET 요청이고, FastAPI 프록시 추가는 불필요한 복잡도 증가

**근거:**
- CLAUDE.md fatal_implications #9는 "DB/S3 직접 접근 금지"이며, HTTP 서비스 호출은 해당 없음
- 기존 `test_agent_connection`은 FastAPI 경유하지만, 이는 M2 서비스 로직(연결 테스트 결과 저장)이 포함되기 때문
- `/status`는 단순 상태 조회로 비즈니스 로직이 없으므로 직접 호출이 적절
- 단, `frontend/api_client.py`에 별도 경량 헬퍼를 추가하여 httpx 호출을 캡슐화하고, 에러 처리를 일관되게 유지

---

## Tasks / Subtasks

### Task 1: test-agent StatusResponse 스키마 추가 (AC: #1) [x]

- **File:** `test-agent/app/models.py`
- **Action:** 기존 파일에 `StatusResponse` 클래스 추가
- **Detail:**
  ```python
  class StatusResponse(BaseModel):
      """Agent 현재 설정 상태 응답."""

      configured: bool
      system_prompt: str = ""
      model: str = "gpt-4o-mini"
      embedding_model: str = "text-embedding-3-small"
      document_count: int = 0
      chunk_count: int = 0
      top_k: int = 3
  ```
- **Notes:** 기존 models.py의 HealthResponse 뒤에 추가

### Task 2: RagEngine에 상태 조회 메서드 추가 (AC: #1) [x]

- **File:** `test-agent/app/rag_engine.py`
- **Action:** 기존 RagEngine 클래스에 `get_status()` 메서드 추가
- **Detail:**
  ```python
  def get_status(self) -> dict:
      """현재 Agent 설정 상태를 반환한다."""
      chunk_count = 0
      if self._collection is not None:
          chunk_count = self._collection.count()

      return {
          "configured": self._configured,
          "system_prompt": self._system_prompt,
          "model": self._model,
          "embedding_model": self._embedding_model,
          "document_count": self._document_count,  # 새 필드 추가 필요
          "chunk_count": chunk_count,
          "top_k": settings.top_k,
      }
  ```
- **추가 변경:** `configure()` 메서드에서 `self._document_count = len(documents)` 저장 추가. `reset()`에서 `self._document_count = 0` 초기화 추가. `__init__()`에서 `self._document_count: int = 0` 추가.
- **Notes:** `chunk_count`는 ChromaDB 컬렉션의 `.count()`로 실시간 조회. `document_count`는 configure 시 저장된 값 사용.

### Task 3: test-agent GET /status 엔드포인트 추가 (AC: #1) [x]

- **File:** `test-agent/app/main.py`
- **Action:** 기존 파일에 `/status` 엔드포인트 추가
- **Detail:**
  ```python
  from app.models import StatusResponse  # 기존 import에 추가

  @app.get("/status", response_model=StatusResponse)
  async def status() -> StatusResponse:
      """Agent 현재 설정 상태를 반환한다."""
      status_data = rag_engine.get_status()
      return StatusResponse(**status_data)
  ```
- **Notes:**
  - `/health`와 별개의 엔드포인트: `/health`는 서비스 기동 여부, `/status`는 Agent 설정 상태
  - 인증 없이 접근 가능 (test-agent는 내부 서비스)
  - 기존 `/configure`, `/chat` 엔드포인트는 수정하지 않음

### Task 4: Streamlit Agent 상태 확인 UI 추가 (AC: #2, #3, #4) [x]

- **File:** `frontend/pages/3_test_evaluation.py`
- **Action:** 기존 "Agent 엔드포인트 설정" 섹션 내, 연결 테스트 버튼 바로 아래에 Agent 상태 패널 추가
- **Detail:**
  - "Agent 상태 확인" 버튼 추가
  - 버튼 클릭 시 `httpx.Client`로 `{agent_url_base}/status` GET 호출
    - `agent_url`에서 base URL 추출 (예: `http://localhost:8100/api/chat` -> `http://localhost:8100`)
    - 또는 Agent URL 입력 필드가 base URL(`http://localhost:8100`)을 기대하는지 확인 필요
  - 성공 시 `st.session_state["m2_agent_status"]`에 저장 + 상태 패널 렌더링
  - 실패 시 `st.warning("Agent에 연결할 수 없습니다")` 표시
  - 타임아웃: 5초
- **상태 패널 UI 구성:**
  ```
  ┌─ Agent 상태 ──────────────────────────────────┐
  │ 설정 상태: [설정됨 ✅ / 미설정 ❌]             │
  │ 모델: gpt-4o-mini                              │
  │ 임베딩 모델: text-embedding-3-small             │
  │ 문서: 5건 / 청크: 42건                          │
  │ Top-K: 3                                        │
  │ 시스템 프롬프트: "당신은 안전교육 전문..."      │
  │   [전체 보기 ▼]                                │
  └────────────────────────────────────────────────┘
  ```
- **httpx 호출 캡슐화:** `frontend/pages/3_test_evaluation.py` 내에 `_fetch_agent_status(base_url: str) -> dict | None` 헬퍼 함수 생성
  ```python
  def _fetch_agent_status(base_url: str) -> dict | None:
      """test-agent /status 엔드포인트를 직접 호출하여 상태를 반환한다.

      Returns:
          성공 시 dict (StatusResponse 형식), 실패 시 None.
      """
      try:
          with httpx.Client(timeout=5.0) as client:
              response = client.get(f"{base_url.rstrip('/')}/status")
              response.raise_for_status()
              return response.json()
      except (httpx.RequestError, httpx.HTTPStatusError):
          return None
  ```
- **session_state 추가:** `m2_agent_status: None` (기존 `_SESSION_DEFAULTS`에 추가)
- **Notes:**
  - `httpx`는 이미 `frontend/api_client.py`에서 사용 중이므로 추가 의존성 불필요
  - Agent URL 입력값에서 base URL 추출 로직 필요 (현재 placeholder가 `http://localhost:8080/api/chat`인데, test-agent는 `http://localhost:8100` base URL 사용. Agent URL 필드가 base URL인지 chat endpoint URL인지 확인 후 처리)
  - 상태 확인은 읽기 전용이므로 API Key 불필요

### Task 5: test-agent /status 단위 테스트 추가 (AC: #1) [x]

- **File:** `test-agent/tests/test_endpoints.py`
- **Action:** 기존 파일에 테스트 케이스 추가
- **테스트 케이스:**
  - [x] `test_status_before_configure`: /configure 전 /status 호출 -> 200, `configured=False`, `document_count=0`, `chunk_count=0`
  - [x] `test_status_after_configure`: /configure 후 /status 호출 -> 200, `configured=True`, `document_count>0`, `chunk_count>0`, `system_prompt` 값 확인
  - [x] `test_status_after_reset`: /configure -> 재 /configure 후 /status -> 새 설정 반영 확인
- **Mock 대상:** OpenAI API (기존 Mock 패턴 재사용)
- **Notes:** 기존 `test_endpoints.py`의 Mock 패턴(OpenAI 임베딩/ChatCompletion)을 따름

### Task 6: Streamlit 상태 패널 AppTest 테스트 (AC: #2, #3) [x]

- **File:** `tests/unit/frontend/test_3_test_evaluation_status.py` (신규)
- **Action:** 신규 생성
- **테스트 케이스:**
  - [x] `test_agent_status_button_exists`: "Agent 상태 확인" 버튼이 페이지에 렌더링되는지 확인
  - [x] `test_agent_status_fetch_success`: `_fetch_agent_status` Mock + 정상 응답 시 상태 패널 표시 확인
  - [x] `test_agent_status_fetch_failure`: `_fetch_agent_status` Mock + 연결 실패 시 경고 메시지 표시 확인
- **Mock 대상:** `_fetch_agent_status` 함수 (httpx 호출 캡슐화)
- **Notes:**
  - 기존 AppTest PoC 패턴(TD-4, `tests/unit/frontend/` 구조) 따름
  - tips-arf2 테스트이므로 프로젝트 테스트 규칙 적용

### Task 7: 린트 + 테스트 + 커버리지 검증 [x]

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
  - [x] tips-arf2: 기존 테스트 회귀 없음 (기존 8건 benchmark 실패는 hotfix 이전부터 존재)
  - [x] tips-arf2: 커버리지 86.35% (80% 이상)
  - [x] test-agent: 엔드포인트 테스트 전부 PASS (기존 6건 + 신규 3건 = 9건)

---

## Dev Notes

### 핵심 설계 결정

1. **`/status` vs `/health` 분리**: `/health`는 서비스 기동 여부(Docker healthcheck용), `/status`는 Agent 설정 상태(UI 표시용). 역할이 다르므로 분리.

2. **Streamlit 직접 호출 판단**: CLAUDE.md fatal_implications #9는 "DB/S3 직접 접근 금지"이며, test-agent는 DB도 S3도 아닌 독립 HTTP 서비스. `/status`는 읽기 전용 단순 GET이므로 FastAPI 프록시 없이 직접 호출이 적절. 기존 `test_agent_connection`은 FastAPI 경유하지만, 이는 연결 테스트 결과에 비즈니스 로직(latency 측정, API Key 마스킹)이 포함되기 때문.

3. **Agent URL 파싱**: 현재 M2 페이지의 Agent URL 입력 필드는 `http://localhost:8080/api/chat` 형태의 full endpoint URL을 기대. test-agent의 경우 `http://localhost:8100`이 base URL. `/status` 호출 시 입력된 URL에서 scheme + host + port만 추출하여 `/status`를 붙이는 방식으로 처리.

4. **RagEngine 상태 노출**: `document_count`는 configure 시 저장해야 함 (현재 RagEngine에는 저장 안 됨). `chunk_count`는 ChromaDB collection.count()로 실시간 조회 가능. `system_prompt`, `model`, `embedding_model`은 이미 인스턴스 변수로 존재.

### 현재 RagEngine 인스턴스 변수 (상태 소스)

| 변수 | 현재 존재 | /status 사용 |
|------|----------|-------------|
| `_configured: bool` | O | `configured` |
| `_system_prompt: str` | O | `system_prompt` |
| `_model: str` | O | `model` |
| `_embedding_model: str` | O | `embedding_model` |
| `_collection: Collection` | O | `chunk_count` (via `.count()`) |
| `_document_count: int` | **X (추가 필요)** | `document_count` |
| `settings.top_k` | O (Settings) | `top_k` |

### 변경 범위 요약

| 파일 | 작업 | 규칙 적용 |
|------|------|----------|
| `test-agent/app/models.py` | StatusResponse 스키마 추가 | test-agent (비적용) |
| `test-agent/app/rag_engine.py` | `get_status()` + `_document_count` 추가 | test-agent (비적용) |
| `test-agent/app/main.py` | `GET /status` 엔드포인트 추가 | test-agent (비적용) |
| `test-agent/tests/test_endpoints.py` | /status 테스트 3건 추가 | test-agent (비적용) |
| `frontend/pages/3_test_evaluation.py` | Agent 상태 패널 UI 추가 | tips-arf2 규칙 적용 |
| `tests/unit/frontend/test_3_test_evaluation_status.py` | AppTest 3건 추가 | tips-arf2 규칙 적용 |

### 기존 코드에 대한 영향

- test-agent `/configure`, `/chat` 엔드포인트: **변경 없음**
- M2 테스트 실행 로직: **변경 없음**
- DB 모델/마이그레이션: **불필요**
- `frontend/api_client.py`: **변경 없음** (직접 httpx 호출이므로)

### 선행 스토리 의존성

- hotfix_test-agent (완료): test-agent 서비스가 존재해야 함

### Project Structure Notes

- test-agent/ 수정은 tips-arf2 어댑터 패턴, 모듈 의존성 규칙 비적용
- frontend/ 수정은 tips-arf2 규칙 적용 (단, DB/S3 직접 접근이 아닌 외부 HTTP 서비스 호출이므로 fatal_implications #9 해당 없음)
- 기존 Streamlit 페이지의 session_state 네이밍 패턴(`m2_` 접두사) 유지

### References

- [Source: test-agent/app/main.py] -- 현재 3개 엔드포인트 (/configure, /chat, /health) 구조
- [Source: test-agent/app/rag_engine.py] -- RagEngine 클래스 상태 변수 (_configured, _system_prompt, _model, _embedding_model, _collection)
- [Source: test-agent/app/models.py] -- 현재 Pydantic 스키마 (ConfigureRequest/Response, ChatRequest/Response, HealthResponse)
- [Source: test-agent/app/config.py] -- Settings (top_k 등 설정값)
- [Source: frontend/pages/3_test_evaluation.py] -- M2 테스트 실행 페이지 전체 구조 (Agent 엔드포인트 설정 섹션 L117-158)
- [Source: frontend/api_client.py] -- httpx 기반 API 클라이언트 (동기 호출 패턴)
- [Source: _bmad-output/stories/hotfix_test-agent.md] -- test-agent 서비스 구축 스토리 (AC, Dev Notes, 기술 결정)
- [Source: .team/decisions.md#2026-03-05 TRIAGE] -- P1 Enhancement, HOTFIX Full path 결정
- [Source: CLAUDE.md#fatal_implications #9] -- "Streamlit에서 DB/S3 직접 접근 금지" 규칙 (test-agent HTTP 호출은 해당 없음)

---

## Dev Agent Record

### Agent Model Used

Claude Opus 4.6 (claude-opus-4-6)

### Debug Log References

- SIM102 ruff 경고: 중첩 if를 `if agent_url and st.button(...):`으로 합침
- Streamlit 모듈명 `3_test_evaluation`에 숫자 접두사가 있어 `unittest.mock.patch` 경로로 사용 불가 -> `httpx.Client`를 직접 mock하여 해결
- [CR-FIX] 이슈 3 URL 변경 감지 로직 추가 후 AppTest `test_agent_status_fetch_success` 실패 -> `m2_agent_url_prev` session_state를 테스트에서도 설정하여 해결

### Completion Notes List

- Task 1: `StatusResponse` Pydantic 모델을 `test-agent/app/models.py`에 추가 (HealthResponse 뒤)
- Task 2: `RagEngine`에 `_document_count` 필드 추가 (`__init__`, `configure`, `reset`에 반영) + `get_status()` 메서드 추가
- Task 3: `GET /status` 엔드포인트를 `test-agent/app/main.py`에 추가
- Task 4: `frontend/pages/3_test_evaluation.py`에 Agent 상태 확인 UI 추가 (`_fetch_agent_status`, `_extract_base_url` 헬퍼, 상태 패널 렌더링, session_state `m2_agent_status`)
- Task 5: `test-agent/tests/test_endpoints.py`에 `/status` 테스트 3건 추가 (전/후/재설정)
- Task 6: `tests/unit/frontend/test_3_test_evaluation_status.py` 신규 생성, AppTest 3건 (버튼 존재, 성공, 실패)
- Task 7: 품질 검사 통과 (ruff PASS, 커버리지 86.35%, test-agent 9건 전체 PASS)
- [CR-FIX] Codex CR 이슈 4건 수정:
  - 이슈 1 (H): `_extract_base_url()` try/except 감싸기 + None 반환 + 호출부 None 처리
  - 이슈 2 (H): `_fetch_agent_status()` except에 `JSONDecodeError` 추가
  - 이슈 3 (M): URL 변경 시 `m2_agent_status` None 초기화 (`m2_agent_url_prev` 추적)
  - 이슈 4 (M): `reset()`에서 `_model`, `_embedding_model` 기본값 복원
  - reset() 모델 기본값 검증 테스트 1건 추가 (test-agent 10건)
  - AppTest `m2_agent_url_prev` 설정 반영 (3건 PASS 유지)

### File List

- `test-agent/app/models.py` -- StatusResponse 클래스 추가
- `test-agent/app/rag_engine.py` -- `_document_count` 필드 + `get_status()` 메서드 추가 + [CR-FIX] reset()에서 `_model`, `_embedding_model` 기본값 복원
- `test-agent/app/main.py` -- `GET /status` 엔드포인트 + StatusResponse import 추가
- `test-agent/tests/test_endpoints.py` -- TestStatusEndpoint 3건 + [CR-FIX] TestStatusAfterResetModelDefaults 1건 추가
- `frontend/pages/3_test_evaluation.py` -- Agent 상태 확인 UI + [CR-FIX] ValueError 방어, JSONDecodeError 처리, URL 변경 시 상태 초기화
- `tests/unit/frontend/test_3_test_evaluation_status.py` -- AppTest 3건 + [CR-FIX] m2_agent_url_prev 설정 반영

### Change Log

- 2026-03-05: hotfix_agent-status-ui 구현 완료 (Task 1-7, AC 1-4 충족)
- 2026-03-05: Codex CR 이슈 4건 수정 (H2 + M2 = 4건 수용, 1건 보류)
