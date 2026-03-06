# Hotfix Story: M2 테스트 실행 페이지 간소화 -- test-agent 자동 사용

Status: review

---

## Story

As a QA 엔지니어,
I want M2 테스트 실행 페이지에서 Agent URL과 API Key를 수동 입력하지 않고 test-agent가 자동으로 사용되기를,
So that 불필요한 설정 단계 없이 바로 테스트 실행에 집중할 수 있다.

**커버하는 요구사항:** FR-M2-002 (Agent 엔드포인트 설정) UX 간소화

**Hotfix 배경:**
- test-agent가 Docker 서비스로 고정 (`docker-compose.yml`에 정의, `http://test-agent:8100`)
- 현재 M2 페이지에서 Agent URL/API Key 수동 입력 + 연결 테스트 버튼이 있으나, test-agent 고정 환경에서 무의미
- hotfix_agent-status-ui에서 Agent 상태 확인 기능이 이미 구현되었으나, URL 수동 입력에 의존
- test-agent는 인증 불필요 (/chat, /configure, /status, /health 엔드포인트 모두 인증 없음)
- RED팀 테스트에서 필요한 LLM API Key는 백엔드 .env의 OPENAI_API_KEY를 사용

---

## Acceptance Criteria (BDD)

### AC-1: core/config.py에 TEST_AGENT_URL 환경변수 설정 추가

**Given** `core/config.py`의 `Settings` 클래스에 `test_agent_url` 필드가 없는 상태에서
**When** `TEST_AGENT_URL` 환경변수를 추가하면
**Then** `Settings.test_agent_url: str`가 기본값 `"http://test-agent:8100"`으로 정의된다
**And** `.env` 파일에 `TEST_AGENT_URL=http://test-agent:8100`이 추가된다
**And** `.env.example` 파일에도 동일하게 추가된다

### AC-2: Agent URL/API Key 수동 입력 섹션 제거 및 자동 사용

**Given** M2 테스트 실행 페이지(`3_test_evaluation.py`)가 로드된 상태에서
**When** "Agent 엔드포인트 설정" 섹션이 렌더링될 때
**Then** `st.text_input("Agent URL")` 입력 필드가 제거되어 있다
**And** `st.text_input("API Key")` 입력 필드가 제거되어 있다
**And** "연결 테스트" 버튼이 제거되어 있다
**And** 대신 `st.info()` 또는 유사한 표시로 현재 사용 중인 test-agent URL이 표시된다
**And** 관련 session_state 키(`m2_agent_url`, `m2_agent_api_key`, `m2_connection_result`)가 제거되거나 자동 설정된다

### AC-3: Agent 상태 확인 자동화 -- URL 입력 없이 동작

**Given** M2 테스트 실행 페이지가 로드된 상태에서
**When** "Agent 상태 확인" 버튼을 클릭하면
**Then** `_fetch_agent_status()`가 `Settings.test_agent_url`에서 자동으로 가져온 URL을 사용한다
**And** `_extract_base_url()` 호출이 불필요해지거나, config에서 이미 base URL 형태로 제공된다
**And** 기존 상태 패널 (설정 상태, 모델, 임베딩 모델, 문서/청크 수, top_k, 시스템 프롬프트)이 동일하게 표시된다

### AC-4: RED팀 보안 테스트 -- 자동 Agent URL 사용 + 백엔드 API Key

**Given** RED팀 보안 테스트 실행 버튼을 클릭할 때
**When** `m2_client.run_redteam()` 호출이 구성될 때
**Then** `target_url`은 config의 `test_agent_url`에서 자동으로 설정된다 (수동 입력 제거)
**And** `api_key`는 프론트엔드에서 전달하지 않는다 (백엔드 `.env`의 `OPENAI_API_KEY`를 사용)
**And** RED팀 테스트 실행 전 Agent URL/API Key 유효성 검사 경고가 더 이상 표시되지 않는다

### AC-5: 설정 관리 간소화 -- agent_endpoint 자동 처리

**Given** "설정 관리" expander에서 YAML 내보내기를 실행할 때
**When** `m2_client.export_config()` 호출이 구성될 때
**Then** `agent_endpoint.url`은 config의 `test_agent_url`에서 자동으로 설정된다
**And** `agent_endpoint.api_key`는 더 이상 사용자 입력을 요구하지 않는다 (빈 문자열 또는 "auto" 전달)
**And** YAML 내보내기 전 "Agent URL, API Key를 입력해주세요" 경고가 제거된다
**And** 설정 불러오기 시 `agent_endpoint` 복원은 무시하거나 config 값으로 대체된다
**And** "S3에 저장" 기능도 동일하게 자동 설정된다

### AC-6: 기존 테스트 회귀 없음

**Given** 모든 변경 사항이 적용된 상태에서
**When** `pytest --cov=app --cov=core --cov=modules --cov-report=term-missing`을 실행하면
**Then** 기존 테스트가 모두 통과한다 (회귀 없음)
**And** `ruff check .`이 통과한다
**And** 커버리지가 80% 이상 유지된다

---

## Tasks / Subtasks

### Task 1: core/config.py -- TEST_AGENT_URL 설정 추가 (AC: 1)

- [x] `Settings` 클래스에 `test_agent_url: str = "http://test-agent:8100"` 필드 추가
- [x] `.env`에 `TEST_AGENT_URL=http://test-agent:8100` 추가
- [x] `.env.example`에 `TEST_AGENT_URL=http://test-agent:8100` 추가 (존재하는 경우)
- [x] 단위 테스트: Settings 인스턴스에서 test_agent_url 기본값 확인

**변경 파일:**
- `core/config.py` (수정)
- `.env` (수정)
- `.env.example` (수정, 존재 시)

### Task 2: frontend/pages/3_test_evaluation.py -- Agent 입력 섹션 제거 및 자동화 (AC: 2, 3, 4, 5)

- [x] **session_state 정리**: `m2_agent_url`, `m2_agent_api_key`, `m2_connection_result`, `m2_agent_url_prev` 키 제거
- [x] **Agent 엔드포인트 설정 섹션 (120-168줄) 교체**:
  - `st.text_input("Agent URL")` 제거
  - `st.text_input("API Key")` 제거
  - "연결 테스트" 버튼 + 로직 제거
  - 대체: `st.info(f"test-agent 사용 중: {test_agent_url}")` 같은 정보 표시
  - test-agent URL은 FastAPI 백엔드에서 가져오거나 환경변수에서 직접 읽기 (아래 판단 참고)
- [x] **Agent 상태 확인 (170-256줄) 수정**:
  - `_extract_base_url()` 사용 제거 또는 간소화 (config URL이 이미 base URL 형태)
  - `_fetch_agent_status()`에 config URL 직접 전달
  - "Agent 상태 확인" 버튼 유지, URL 입력 조건 제거 (`if agent_url and` 제거)
- [x] **RED팀 테스트 (494-512줄) 수정**:
  - `if not agent_url or not agent_api_key:` 검증 제거
  - `target_url`: config의 test_agent_url + `/chat` 경로 사용
  - `api_key`: 전달하지 않음 (None). 백엔드가 .env에서 OPENAI_API_KEY를 사용하도록 함
- [x] **설정 관리 (309-460줄) 수정**:
  - 내보내기: `agent_endpoint`의 url/api_key를 자동 설정
  - 저장: 동일하게 자동 설정
  - 불러오기: `agent_endpoint` 복원 시 config 값으로 대체
  - 유효성 검사에서 agent_url/api_key 체크 제거

**변경 파일:**
- `frontend/pages/3_test_evaluation.py` (수정)

### Task 3: test-agent URL 전달 방식 결정 및 구현 (AC: 2, 3)

test-agent URL을 프론트엔드에서 사용하기 위한 방식 선택:

**방식 A (권장): 환경변수 직접 읽기**
- Streamlit 프로세스에서 `os.environ.get("TEST_AGENT_URL", "http://test-agent:8100")` 사용
- 근거: test-agent URL은 DB/S3 접근이 아님. 환경변수 읽기는 fatal_implications #9에 해당하지 않음
- 이전 hotfix_agent-status-ui에서 Streamlit->test-agent 직접 HTTP 호출이 이미 허용된 선례 있음
- 장점: FastAPI 엔드포인트 추가 불필요, 단순

**방식 B (대안): FastAPI settings 엔드포인트 경유**
- `GET /api/v1/settings/test-agent-url` 같은 엔드포인트 추가
- 프론트엔드가 api_client로 호출
- 단점: 불필요한 간접 계층, 설정값 하나를 위해 API 왕복

> Dev 판단에 맡기되, 방식 A를 권장한다. test-agent URL은 인프라 설정이지 DB/S3 데이터가 아니다.

**변경 파일:**
- 방식 A: 추가 파일 없음 (Task 2에 포함)
- 방식 B: `app/api/v1/settings.py` (수정), `frontend/api_client.py` (수정)

### Task 4: 백엔드 RED팀 api_key 자동 사용 확인 (AC: 4)

- [x] `modules/m2/schemas.py`의 `RedTeamRequest.api_key`가 이미 `Optional`(기본값 None)인지 확인 -- **확인 완료: `api_key: str | None = Field(default=None)`**
- [x] `AsyncRedTeamRequest.api_key`도 동일 확인 -- **확인 완료: `api_key: str | None = Field(default=None)`**
- [x] RED팀 실행 시 api_key가 None이면 백엔드가 .env의 OPENAI_API_KEY를 사용하는지 확인
  - `core/adapters/promptfoo_adapter.py`에서 api_key 우선순위 확인 -- **확인 완료: `if api_key:` 조건 → None이면 Authorization 헤더 미전달, subprocess가 부모 환경변수(OPENAI_API_KEY) 상속**
  - 필요하면 Promptfoo 어댑터의 config에 Settings.openai_api_key fallback 추가 -- **불필요: subprocess.run이 환경변수 자동 상속**
- [x] 프론트엔드에서 api_key 전달을 중단해도 RED팀 테스트가 정상 실행되는지 확인 -- **확인 완료: 코드 변경 불필요**

**변경 파일:**
- `core/adapters/promptfoo_adapter.py` (확인 후 필요 시 수정)
- 필요 시 `app/api/v1/m2.py` (수정)

### Task 5: 테스트 업데이트 (AC: 6)

- [x] 기존 AppTest (`tests/unit/frontend/test_3_test_evaluation_status.py`) 전면 재작성
  - Agent URL/API Key 입력 관련 테스트 제거
  - 자동 URL 표시 검증 테스트 추가 (TestAutoAgentUrl)
  - 4개 테스트 클래스, 6개 테스트 케이스
- [x] Settings 단위 테스트에 `test_agent_url` 기본값 검증 추가 (TestSettingsTestAgentUrl)
- [x] 인수 테스트 업데이트:
  - `test_story_3_5_evaluation_ui.py` -- m2_agent_url/m2_agent_api_key 필수 키 목록에서 제거
  - `test_story_3_8_ui_config.py` -- agent_endpoint 자동 설정 반영으로 전면 재작성
  - `test_story_3_1_agent_endpoint.py` -- api_key Optional 변경 반영
- [x] 전체 테스트 실행 확인: 4812 passed, 8 failed (기존 M1 벤치마크 회귀, 본 핫픽스 무관)
- [x] `ruff check .` 통과 확인
- [x] 커버리지 86.36% (80% 기준 충족)

**변경 파일:**
- `tests/unit/frontend/test_3_test_evaluation_apptest.py` (수정, 존재 시)
- `tests/unit/core/test_config.py` 또는 관련 설정 테스트 파일 (수정)

---

## Dev Notes

### 아키텍처 판단

1. **Streamlit에서 test-agent URL 환경변수 직접 읽기 허용**
   - fatal_implications #9 ("Streamlit에서 DB/S3 직접 접근 금지")는 DB/S3에 해당
   - 환경변수(`os.environ`)는 DB/S3가 아닌 프로세스 설정이므로 해당 없음
   - hotfix_agent-status-ui에서 Streamlit->test-agent 직접 HTTP 호출이 이미 허용된 선례
   - `_fetch_agent_status()`도 Streamlit에서 직접 httpx 호출 (이미 구현)

2. **AgentEndpointConfig 스키마 호환성**
   - `modules/m2/schemas.py`의 `AgentEndpointConfig`에서 `api_key`가 `Field(..., min_length=1)`로 필수
   - 설정 내보내기/저장에서 이 스키마를 사용할 때 api_key에 빈 값을 넣으면 검증 실패
   - 해결 방안: (a) api_key를 Optional로 변경, (b) 더미 값("auto") 사용, (c) 설정 관리 로직에서 AgentEndpointConfig를 우회
   - **권장**: api_key를 Optional로 변경 (`api_key: str | None = Field(default=None)`)
   - 이렇게 하면 연결 테스트 스키마 (`AgentConnectionRequest`)도 수정 필요할 수 있음
   - 영향 범위를 확인하고, 최소 변경으로 진행

3. **RED팀 api_key 우선순위**
   - `RedTeamRequest.api_key`는 이미 Optional (기본값 None)
   - Promptfoo 어댑터에서 api_key가 None일 때 `Settings.openai_api_key`를 fallback으로 사용하는지 확인 필요
   - Promptfoo는 `OPENAI_API_KEY` 환경변수를 자동으로 읽을 가능성이 높음 (CLI 프로세스가 환경변수 상속)

### 기존 코드 앵커 포인트

| 위치 | 줄 번호 | 현재 내용 | 변경 방향 |
|------|---------|----------|----------|
| `3_test_evaluation.py` | 38-39 | `m2_agent_url`, `m2_agent_api_key` session_state | 제거 |
| `3_test_evaluation.py` | 44-45 | `m2_connection_result`, `m2_agent_url_prev` session_state | 제거 |
| `3_test_evaluation.py` | 119-168 | Agent URL/API Key 입력 + 연결 테스트 | 자동 URL 표시로 교체 |
| `3_test_evaluation.py` | 170-256 | Agent 상태 확인 (URL 기반) | config URL 자동 사용 |
| `3_test_evaluation.py` | 309-460 | 설정 관리 (agent_endpoint 포함) | agent_endpoint 자동 설정 |
| `3_test_evaluation.py` | 494-512 | RED팀 테스트 (agent_url, api_key 사용) | config URL 자동, api_key 제거 |
| `core/config.py` | Settings 클래스 | TEST_AGENT_URL 없음 | 필드 추가 |
| `modules/m2/schemas.py` | 240 | `api_key: str = Field(..., min_length=1)` | Optional 변경 검토 |

### 이전 스토리 학습 (hotfix_agent-status-ui)

- `_fetch_agent_status()`, `_extract_base_url()` 함수가 이미 구현됨
- Streamlit->test-agent 직접 HTTP 호출 허용 판단이 AC-4로 명문화됨
- Agent 상태 패널 UI 구조가 확립됨 (설정 상태, 모델, 문서/청크, 프롬프트)
- AppTest에서 session_state 직접 주입 대신 버튼 클릭 트리거가 권장됨 (AI-P1)

### Regression 체크리스트

- [ ] 평가 실행 (`m2_run_evaluation_btn`) 정상 동작
- [ ] RED팀 테스트 (`m2_run_redteam_btn`) 정상 동작
- [ ] Agent 상태 확인 (`m2_check_agent_status_btn`) 정상 동작
- [ ] 설정 내보내기/저장/불러오기 정상 동작
- [ ] 최적화 전달 (M3) 정상 동작
- [ ] 기존 AppTest 통과 (수정 후)

### Project Structure Notes

- `core/config.py`: Settings 클래스에 필드 추가 (기존 패턴 준수)
- `frontend/pages/3_test_evaluation.py`: 프론트엔드 UI 수정 (기존 구조 유지)
- 의존성 방향 위반 없음 (frontend -> env var 읽기는 DI 계층과 무관)
- 새 모듈/어댑터 생성 없음

### References

- [Source: frontend/pages/3_test_evaluation.py] -- 현재 M2 페이지 전체 코드 (752줄)
- [Source: core/config.py] -- Settings 클래스 (64줄)
- [Source: modules/m2/schemas.py] -- AgentEndpointConfig, RedTeamRequest, TestConfigYAML 등
- [Source: .team/decisions.md#2026-03-05] -- TRIAGE 결정: M2 페이지 간소화
- [Source: _bmad-output/stories/hotfix_agent-status-ui.md] -- 이전 스토리 (직접 HTTP 호출 허용 선례)
- [Source: CLAUDE.md#fatal_implications] -- #9 Streamlit에서 DB/S3 직접 접근 금지 규칙

---

## Dev Agent Record

### Agent Model Used

Claude Opus 4.6 (claude-opus-4-6)

### Completion Notes List

1. **방식 A 채택**: 환경변수 직접 읽기 (`os.environ.get("TEST_AGENT_URL")`) -- fatal_implications #9 미해당 (DB/S3가 아닌 인프라 설정)
2. **AgentEndpointConfig.api_key Optional 변경**: `Field(..., min_length=1)` -> `Field(default=None)` -- test-agent 인증 불필요
3. **mask_api_key() None 처리**: api_key=None 시 `"(자동)"` 반환
4. **_extract_base_url() 제거**: config URL이 이미 base URL 형태이므로 불필요
5. **RED팀 api_key 흐름**: Promptfoo CLI subprocess가 부모 프로세스의 OPENAI_API_KEY 환경변수를 자동 상속. 코드 변경 불필요.
6. **설정 import/load**: agent_endpoint 복원 무시, 메트릭만 복원
7. **기존 실패 8건**: 모든 M1 벤치마크 관련 (본 핫픽스 무관, 원본 코드에서도 동일 실패)

### Change File Summary

| 파일 | 변경 유형 | Task |
|------|----------|------|
| `core/config.py` | 수정 (test_agent_url 필드 추가) | Task 1 |
| `.env` | 수정 (TEST_AGENT_URL 추가) | Task 1 |
| `.env.example` | 수정 (TEST_AGENT_URL 추가) | Task 1 |
| `frontend/pages/3_test_evaluation.py` | 수정 (대규모 리팩터링 -- URL/API Key 입력 제거, 자동 test-agent 사용) | Task 2, 3 |
| `modules/m2/schemas.py` | 수정 (AgentEndpointConfig.api_key Optional 변경, mask_api_key() None 처리) | Task 3 |
| `core/adapters/promptfoo_adapter.py` | 확인만 (변경 불필요) | Task 4 |
| `tests/unit/frontend/test_3_test_evaluation_status.py` | 전면 재작성 (6개 테스트) | Task 5 |
| `tests/unit/core/test_config.py` | 수정 (TestSettingsTestAgentUrl 추가) | Task 5 |
| `tests/unit/modules/test_m2_schemas.py` | 수정 (api_key Optional 반영, mask None 테스트 추가) | Task 5 |
| `tests/acceptance/test_story_3_1_agent_endpoint.py` | 수정 (api_key Optional 반영) | Task 5 |
| `tests/acceptance/test_story_3_5_evaluation_ui.py` | 수정 (필수 키 목록 갱신) | Task 5 |
| `tests/acceptance/test_story_3_8_ui_config.py` | 전면 재작성 (agent_endpoint 자동 설정 반영) | Task 5 |
