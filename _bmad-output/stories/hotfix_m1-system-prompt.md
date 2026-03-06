# Story: M1 시스템 프롬프트 자동 조합 및 test-agent 동기화

Status: dev-complete

## Story

As a QA 엔지니어,
I want M1에서 입력한 도메인/Agent유형/설명 정보가 test-agent의 시스템 프롬프트로 자동 반영되기를,
so that TestSuite마다 적절한 시스템 프롬프트가 적용된 상태로 평가를 실행할 수 있다.

## 배경

현재 M1 합성 데이터 생성 시 사용자가 입력하는 Agent유형, 도메인카테고리, 도메인설명, 언어 정보가 test-agent의 시스템 프롬프트에 반영되지 않는다. TestSuite마다 다른 시스템 프롬프트가 필요하며, 이를 자동으로 조합하여 DB에 저장하고, M2에서 TestSuite 선택 시 test-agent에 즉시 적용해야 한다.

## 시스템 프롬프트 조합 공식

```
"당신은 {도메인카테고리} 분야의 {Agent유형} AI 어시스턴트입니다. {도메인설명}. 주어진 문서를 기반으로 정확하게 답변하세요. {언어}로 응답합니다."
```

**변수 매핑 (GenerationRequest 필드):**
- `{Agent유형}` = `template.agent_type` (TemplateResponse에서 가져옴)
- `{도메인카테고리}` = `request.domain` (GenerationRequest.domain)
- `{도메인설명}` = `request.domain_description` (GenerationRequest.domain_description)
- `{언어}` = `request.language` (GenerationRequest.language, 기본값 "ko")

**Edge case 처리:**
- `domain`이 None이면 `"일반"` 사용
- `domain_description`이 None이면 해당 문구 생략
- `language`가 "ko"이면 `"한국어"`, "en"이면 `"영어"` 매핑

## 데이터 흐름

```
M1 페이지 입력 (도메인/Agent유형/설명/언어)
    |
    v
M1 Service.generate_test_cases() -- 시스템 프롬프트 자동 조합
    |                                (GenerationResponse.system_prompt에 포함)
    v
M1 Service.transfer_to_m2() -- TestSuiteRecord 생성 시 system_prompt 저장
    |
    v
[DB: test_suites.system_prompt 컬럼]
    |
    v
M2 페이지 -- TestSuite 선택 시 API로 system_prompt 조회
    |
    v
test-agent /configure -- 프론트엔드에서 직접 HTTP 호출
    |
    v
Agent 상태 패널 -- /status에서 system_prompt 표시 (기존 구현 활용)
```

## Acceptance Criteria

### AC-1: 시스템 프롬프트 자동 조합

**Given** M1 GenerationRequest에 template_id, domain, domain_description, language가 설정되어 있을 때
**When** M1Service.generate_test_cases()가 호출되면
**Then** 조합 공식에 따라 시스템 프롬프트 문자열이 생성되고, GenerationResponse.system_prompt 필드에 포함된다

**검증 방법:**
- 단위 테스트: `_compose_system_prompt()` 메서드에 대한 직접 테스트
- domain=None, domain_description=None, language="en" 등 edge case 포함
- 조합 결과 문자열이 공식과 일치하는지 assertEqual

### AC-2: TestSuiteRecord에 system_prompt 저장

**Given** M1에서 생성된 TestCase들을 M2로 전달할 때
**When** M1Service.transfer_to_m2()가 호출되면
**Then** TestSuiteRecord에 system_prompt 컬럼이 함께 저장된다

**검증 방법:**
- DB 마이그레이션 적용 후 test_suites 테이블에 system_prompt 컬럼 존재 확인
- transfer_to_m2() 호출 후 DB에서 TestSuiteRecord 조회하여 system_prompt 값 검증
- system_prompt=None인 기존 레코드도 정상 동작 확인 (nullable)

### AC-3: TestSuite 스키마에 system_prompt 필드 추가

**Given** TestSuite Pydantic 스키마가 사용될 때
**When** system_prompt 필드가 포함된 JSON을 파싱하거나 직렬화하면
**Then** system_prompt 필드가 정상 처리된다 (Optional[str], 기본값 None)

**검증 방법:**
- 스키마 유효성 테스트: system_prompt 포함/미포함 JSON 모두 파싱 성공
- model_dump_json()에서 system_prompt 필드가 직렬화되는지 확인

### AC-4: M2 페이지에서 TestSuite 선택 시 test-agent /configure 호출

**Given** M2 테스트 실행 페이지에서 TestSuite를 선택했을 때
**When** 해당 TestSuite에 system_prompt가 DB에 저장되어 있으면
**Then** 프론트엔드가 test-agent /configure 엔드포인트를 직접 호출하여 system_prompt를 적용한다

**검증 방법:**
- AppTest로 TestSuite 선택 동작 테스트
- /configure 호출 성공 시 st.success 메시지 표시 확인
- /configure 호출 실패 시 st.warning 표시 + 테스트 실행은 계속 가능하도록

### AC-5: 배치 생성(process_batch)에서 system_prompt 전파

**Given** 배치 생성(process_batch)이 실행될 때
**When** 각 배치 항목에서 generate_test_cases()가 호출되면
**Then** 마지막으로 생성된 system_prompt가 BatchResultResponse 또는 TestSuiteRecord에 저장된다

**검증 방법:**
- process_batch() 호출 후 DB TestSuiteRecord에 system_prompt 저장 확인
- 배치 항목 간 domain/language가 다른 경우 마지막 항목의 system_prompt 사용

### AC-6: 기존 기능 회귀 없음

**Given** system_prompt 변경이 적용된 후
**When** 기존 M1 생성, 검증, 전달, 배치 생성, 피드백 생성 기능을 실행하면
**Then** 기존 동작이 모두 정상이며 테스트 커버리지 80% 이상 유지

**검증 방법:**
- `pytest --cov=app --cov=core --cov=modules --cov-report=term-missing` 전체 통과
- system_prompt=None인 기존 데이터와의 호환성 확인
- `ruff check .` 린트 통과

## Tasks / Subtasks

### Task 1: DB 스키마 변경 (AC: #2)

- [x] `core/models/test_suite.py` — TestSuiteRecord에 `system_prompt` 컬럼 추가
  - `system_prompt: Mapped[str | None] = mapped_column(Text, nullable=True, default=None)`
  - `from sqlalchemy import Text` import 추가
  - docstring에 system_prompt 설명 추가
- [x] `alembic/versions/2b7b34151914_add_system_prompt_to_test_suites.py` — Alembic 마이그레이션 생성
  - `op.add_column('test_suites', sa.Column('system_prompt', sa.Text(), nullable=True))` 확인
  - downgrade에 `op.drop_column('test_suites', 'system_prompt')` 확인

### Task 2: 스키마 변경 (AC: #3, #1)

- [x] `core/schemas/test_case.py` — TestSuite 스키마에 `system_prompt` 필드 추가
  - `system_prompt: str | None = Field(default=None, description="test-agent에 적용할 시스템 프롬프트")`
  - 기존 field_validator는 변경 없음
- [x] `modules/m1/schemas.py` — GenerationResponse에 `system_prompt` 필드 추가
  - `system_prompt: str | None = None`
  - TransferTestCasesRequest에 `system_prompt` 필드 추가 (Optional)
  - TransferTestCasesResponse에 변경 불필요 (전달 확인용, system_prompt는 DB에 저장되므로)
- [x] 스키마 단위 테스트 작성
  - TestSuite: system_prompt 포함/미포함 모두 파싱 성공
  - GenerationResponse: system_prompt 직렬화 확인

### Task 3: M1 Service 시스템 프롬프트 조합 로직 (AC: #1, #5)

- [x] `modules/m1/service.py` — `_compose_system_prompt()` 메서드 추가
  ```python
  def _compose_system_prompt(
      self,
      request: GenerationRequest,
      template: TemplateResponse,
  ) -> str:
      """M1 입력값으로 시스템 프롬프트를 자동 조합한다."""
      agent_type = template.agent_type
      domain = request.domain or "일반"
      lang_map = {"ko": "한국어", "en": "영어"}
      language = lang_map.get(request.language, request.language)

      parts = [f"당신은 {domain} 분야의 {agent_type} AI 어시스턴트입니다."]
      if request.domain_description:
          parts.append(f"{request.domain_description}.")
      parts.append("주어진 문서를 기반으로 정확하게 답변하세요.")
      parts.append(f"{language}로 응답합니다.")

      return " ".join(parts)
  ```
- [x] `generate_test_cases()` 내부에서 `_compose_system_prompt()` 호출하여 `system_prompt` 생성
  - GenerationResponse 반환 시 `system_prompt=system_prompt` 추가
- [x] `transfer_to_m2()` 수정 — TransferTestCasesRequest에서 system_prompt를 받아 TestSuiteRecord에 저장
  - `record = TestSuiteRecord(..., system_prompt=request.system_prompt)`
- [x] `process_batch()` 수정 — 배치 내 마지막 generate_test_cases 결과의 system_prompt를 TestSuiteRecord에 저장
- [x] `generate_from_feedback()` 수정 — 피드백 생성 시에도 system_prompt=None으로 TestSuiteRecord에 저장 (피드백은 시스템 프롬프트 생성 대상 아님)
- [x] 단위 테스트: `_compose_system_prompt()` 정상 동작 + edge case
- [x] 단위 테스트: `transfer_to_m2()` 호출 시 system_prompt DB 저장 확인
- [x] 단위 테스트: `process_batch()` 호출 시 system_prompt DB 저장 확인

### Task 4: M2 프론트엔드 — TestSuite 선택 시 /configure 호출 (AC: #4)

- [x] `frontend/pages/3_test_evaluation.py` — TestSuite 선택 드롭다운 변경 시 시스템 프롬프트 적용
  - API로 TestSuite 상세 조회 시 system_prompt 포함 (기존 list_test_suites에 추가하거나 별도 API)
  - system_prompt가 있으면 test-agent `/configure` 엔드포인트에 `{"system_prompt": system_prompt}` POST 호출
  - 호출 방식: `httpx.Client`로 직접 호출 (기존 `_fetch_agent_status`와 동일한 패턴)
  - 성공 시: `st.success("시스템 프롬프트가 Agent에 적용되었습니다")`
  - 실패 시: `st.warning("시스템 프롬프트 적용 실패. 테스트는 계속 진행 가능합니다")`
  - system_prompt가 None이면 /configure 호출 생략
- [x] fatal_implications #9 해당 없음 확인: test-agent는 DB/S3가 아닌 독립 HTTP 서비스 (hotfix_agent-status-ui, hotfix_m2-simplify와 동일한 판단 근거)

### Task 5: M2 API — TestSuite 목록에 system_prompt 포함 (AC: #4)

- [x] TestSuiteRecord에 system_prompt 컬럼이 추가되었으므로 기존 `list_test_suites` API 응답에 자동 포함
  - `modules/m2/schemas.py` — TestSuiteListItem에 `system_prompt: str | None = None` 추가
  - `app/api/v1/m2.py` — list_suites 핸들러에서 `system_prompt=r.system_prompt` 매핑 추가

### Task 6: 테스트 작성 (AC: #1~#6)

- [x] `tests/unit/core/test_schemas_test_case.py` — TestSuite system_prompt 필드 테스트 추가
  - system_prompt 포함 생성, system_prompt=None 생성, JSON 직렬화/역직렬화
- [x] `tests/unit/modules/test_m1_service.py` — 시스템 프롬프트 관련 테스트 추가
  - `_compose_system_prompt()` 정상 조합 (domain + description + language)
  - `_compose_system_prompt()` domain=None 시 "일반" 대체
  - `_compose_system_prompt()` domain_description=None 시 해당 문구 생략
  - `_compose_system_prompt()` language="en" 시 "영어" 매핑
  - `generate_test_cases()` 반환 시 system_prompt 포함 확인
  - `transfer_to_m2()` 호출 시 TestSuiteRecord.system_prompt 저장 확인
  - `process_batch()` 호출 시 TestSuiteRecord.system_prompt 저장 확인
- [x] `tests/unit/modules/test_m1_schemas.py` — GenerationResponse, TransferTestCasesRequest 테스트 추가
- [x] `tests/integration/test_api_m2_evaluation_runs.py` — Mock 객체에 system_prompt 속성 추가 (회귀 수정)
- [x] 기존 테스트 회귀 확인: `pytest --cov=app --cov=core --cov=modules --cov-report=term-missing`

## Dev Notes

### 아키텍처 제약 검증 결과

| 제약 (fatal_implications) | 판정 | 근거 |
|---|---|---|
| #1 외부 라이브러리 import | PASS | 시스템 프롬프트 조합은 순수 Python 문자열 연산 |
| #2 모듈 간 import | PASS | M1→M2 데이터 전달은 기존 TransferTestCasesRequest 경유 |
| #3 내부 스키마 | PASS | system_prompt는 Pydantic 스키마 필드로 추가 |
| #4 Celery 데이터 | PASS | Celery 작업에 system_prompt를 직접 전달하지 않음 (DB 경유) |
| #9 Streamlit DB/S3 | PASS | test-agent /configure는 독립 HTTP 서비스 (DB/S3 아님) |
| DB 마이그레이션 | 필요 | Alembic 마이그레이션으로 system_prompt 컬럼 추가 |

### 기존 코드 패턴 참조

**TestSuiteRecord 생성 위치 (system_prompt 추가 필요):**
1. `modules/m1/service.py` — `transfer_to_m2()` (라인 546-548)
2. `modules/m1/service.py` — `process_batch()` (라인 675-681)
3. `modules/m1/service.py` — `generate_from_feedback()` (라인 425-430)

**프론트엔드 test-agent 직접 호출 패턴 (기존 구현 참조):**
- `frontend/pages/3_test_evaluation.py` — `_fetch_agent_status()` 함수 (라인 137-150)
- httpx.Client로 직접 HTTP 호출, 예외 처리 패턴 동일하게 적용

**GenerationRequest 필드 (시스템 프롬프트 소스):**
- `template_id` → TemplateResponse.agent_type 조회
- `domain` → 도메인카테고리 (Optional[str])
- `domain_description` → 도메인설명 (Optional[str])
- `language` → 언어 (str, 기본값 "ko")

### Project Structure Notes

**변경 파일 목록:**

| # | 파일 | 변경 유형 | 변경 내용 |
|---|------|----------|----------|
| 1 | `core/models/test_suite.py` | 수정 | system_prompt 컬럼 추가 (Text, nullable) |
| 2 | `alembic/versions/xxxx_*.py` | 신규 | DB 마이그레이션 파일 |
| 3 | `core/schemas/test_case.py` | 수정 | TestSuite.system_prompt 필드 추가 |
| 4 | `modules/m1/schemas.py` | 수정 | GenerationResponse.system_prompt, TransferTestCasesRequest.system_prompt 추가 |
| 5 | `modules/m1/service.py` | 수정 | _compose_system_prompt(), generate/transfer/batch 수정 |
| 6 | `frontend/pages/3_test_evaluation.py` | 수정 | TestSuite 선택 시 /configure 호출 |
| 7 | `tests/unit/core/test_schemas.py` | 수정 | TestSuite system_prompt 테스트 |
| 8 | `tests/unit/modules/test_m1_service.py` | 수정 | 시스템 프롬프트 조합 + 전달 테스트 |

### 주의사항

- **M1 UI 변경 없음**: 기존 입력 필드(도메인카테고리, 도메인설명, 언어, 템플릿)만 활용
- **시드 데이터는 RAG 지식으로 분리**: 시스템 프롬프트에 시드 데이터 파일명이나 내용을 넣지 않음
- **nullable 컬럼**: 기존 TestSuiteRecord와의 호환성을 위해 system_prompt는 반드시 nullable
- **test-agent /configure 호출은 best-effort**: 실패해도 테스트 실행은 가능해야 함
- **Alembic 마이그레이션**: `uv run alembic revision --autogenerate` 사용, 생성 후 수동 검토

### References

- [Source: _bmad-output/brainstorming/brainstorming-session-2026-03-05.md#Action Plan]
- [Source: .team/decisions.md#TRIAGE M1 시스템 프롬프트]
- [Source: core/models/test_suite.py] — 현재 TestSuiteRecord 구조 (system_prompt 컬럼 없음)
- [Source: modules/m1/service.py#transfer_to_m2] — TestSuiteRecord 생성 코드
- [Source: modules/m1/service.py#process_batch] — 배치 생성 시 TestSuiteRecord 생성 코드
- [Source: frontend/pages/3_test_evaluation.py#_fetch_agent_status] — test-agent 직접 호출 패턴
- [Source: _bmad-output/project-context.md] — 구현 규칙 전체

## Dev Agent Record

### Agent Model Used

Claude Opus 4.6

### Debug Log References

- Alembic autogenerate 시 불필요한 index drop 감지 -> 마이그레이션 수동 정리
- ruff lint: Alembic 파일 old-style typing 임포트 -> collections.abc.Sequence, str | None 변환
- test_list_suites_success 회귀: Mock 객체에 system_prompt 속성 누락 -> 추가 수정

### Completion Notes List

- 6개 Task 모두 완료
- ruff check: All checks passed
- pytest: 4830 passed, 8 failed (모두 기존 실패), coverage 86.41%
- 신규 회귀 0건 (test_list_suites_success 회귀 수정 완료)

### File List

| # | 파일 | 변경 유형 |
|---|------|----------|
| 1 | `core/models/test_suite.py` | 수정 |
| 2 | `alembic/versions/2b7b34151914_add_system_prompt_to_test_suites.py` | 신규 |
| 3 | `core/schemas/test_case.py` | 수정 |
| 4 | `modules/m1/schemas.py` | 수정 |
| 5 | `modules/m1/service.py` | 수정 |
| 6 | `modules/m2/schemas.py` | 수정 |
| 7 | `app/api/v1/m2.py` | 수정 |
| 8 | `frontend/pages/3_test_evaluation.py` | 수정 |
| 9 | `tests/unit/core/test_schemas_test_case.py` | 수정 |
| 10 | `tests/unit/modules/test_m1_service.py` | 수정 |
| 11 | `tests/unit/modules/test_m1_schemas.py` | 수정 |
| 12 | `tests/integration/test_api_m2_evaluation_runs.py` | 수정 |
