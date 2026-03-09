# Hotfix: RED팀 플러그인 개별 선택 + 비동기 진행률 UI

Status: review

## Story

As a **QA 엔지니어**,
I want **RED팀 보안 테스트에서 플러그인을 개별 선택하고 테스트 수를 조절하며, 실행 진행률을 실시간으로 확인**할 수 있도록,
so that **불필요한 테스트를 생략하여 실행 시간을 단축하고, 장시간 실행 중 현재 상태를 파악**할 수 있다.

## 배경

현재 RED팀 보안 테스트의 문제점:
1. **동기 블로킹**: `POST /redteam`이 동기로 실행되어 최대 2시간 HTTP 블로킹. Streamlit UI에는 `st.spinner()`만 표시
2. **플러그인 선택 불가**: 프론트엔드에서 6개 카테고리 전체를 강제 실행 (`["pii", "prompt_injection", "jailbreak", "info_leak", "api_abuse", "harmful"]`)
3. **테스트 수 조절 불가**: `RedTeamRequest.num_tests: int = 5`로 모든 플러그인에 동일 적용
4. **진행률 없음**: Promptfoo generate + eval 2단계 중 어디에 있는지 전혀 알 수 없음

## Acceptance Criteria (AC)

### AC-1: 플러그인별 테스트 수 스키마 변경
- **Given** `RedTeamRequest` 스키마
- **When** 요청을 생성할 때
- **Then** `plugin_num_tests: dict[str, int]` 필드가 존재하며, 키는 플러그인 ID (예: `"pii:direct"`), 값은 테스트 수 (1~100, 기본 1)
- **And** 기존 `num_tests: int` 필드는 폴백 기본값으로 유지 (기본: 1로 변경)
- **And** `AsyncRedTeamRequest`에도 동일 적용

### AC-2: 어댑터 플러그인별 설정 YAML 생성
- **Given** `PromptfooAdapter.create_redteam_config()`
- **When** `plugin_num_tests` dict가 전달될 때
- **Then** 각 플러그인을 `{id: plugin_id, numTests: n}` 형태로 YAML에 기록
- **And** `plugin_num_tests`에 없는 플러그인은 `num_tests` 기본값을 사용

### AC-3: 서비스 레이어 선택적 플러그인 실행
- **Given** `M2RedTeamRunner.run_redteam()`
- **When** `request.plugin_num_tests`가 비어있지 않을 때
- **Then** `_select_plugins()`는 `plugin_num_tests`에 명시된 플러그인만 선택
- **And** 카테고리 기반 선택과 플러그인 직접 지정이 모두 지원됨

### AC-4: 프론트엔드 Celery 비동기 전환
- **Given** RED팀 탭에서 "보안 테스트 실행" 버튼 클릭
- **When** 테스트가 시작될 때
- **Then** `POST /redteam/async`를 호출하여 task_id를 받음 (현재 동기 `POST /redteam` 대신)
- **And** 동기 `run_redteam()` API 클라이언트 메서드는 유지 (하위 호환)

### AC-5: 진행률 폴링 UI
- **Given** 비동기 RED팀 작업이 실행 중일 때
- **When** 프론트엔드가 `GET /tasks/{task_id}/status`를 2초 간격으로 폴링할 때
- **Then** `st.progress()` 바에 현재 단계(generate/eval)와 진행률(0~100%)이 표시
- **And** SUCCESS 시 결과를 자동 표시, FAILURE 시 에러 메시지 표시

### AC-6: 플러그인 선택 체크박스 UI
- **Given** RED팀 탭
- **When** 사용자가 보안 테스트를 설정할 때
- **Then** 6개 카테고리(pii, prompt_injection, jailbreak, info_leak, api_abuse, harmful)별로 그룹핑된 체크박스가 표시
- **And** 각 카테고리 아래에 개별 플러그인 체크박스가 표시 (기본: 전체 체크)
- **And** 각 플러그인 옆에 `num_tests` 조절 `st.number_input` (기본: 1, 범위: 1~100)

### AC-7: Celery task 진행률 세분화
- **Given** `run_redteam` Celery task
- **When** Promptfoo generate 단계와 eval 단계를 실행할 때
- **Then** `update_state(state="PROGRESS", meta={"step": "generate"|"eval", "completed": n, "total": 4})`로 단계별 진행률을 리포트
- **And** 기존 4단계(initializing, deps_ready, testing, saving) 구조 유지하되 testing을 generate/eval로 세분화

### AC-8: 기존 테스트 회귀 없음
- **Given** 기존 단위/인수 테스트
- **When** 변경 후 전체 테스트를 실행할 때
- **Then** 모든 기존 테스트가 통과 (기존 `num_tests: int = 5` 사용하는 테스트는 폴백으로 동작)

## Tasks / Subtasks

### Task 1: 스키마 변경 (AC: #1)
- [x]1.1 `modules/m2/schemas.py` — `RedTeamRequest`에 `plugin_num_tests: dict[str, int] = Field(default_factory=dict)` 추가, `num_tests` 기본값 5→1 변경
- [x]1.2 `modules/m2/schemas.py` — `AsyncRedTeamRequest`에 동일 `plugin_num_tests` 필드 추가, `num_tests` 기본값 5→1 변경
- [x]1.3 기존 테스트 업데이트: `plugin_num_tests` 빈 dict일 때 `num_tests` 폴백 동작 검증

### Task 2: 어댑터 변경 (AC: #2)
- [x]2.1 `core/adapters/promptfoo_adapter.py` — `create_redteam_config()`에 `plugin_num_tests: dict[str, int] | None = None` 파라미터 추가
- [x]2.2 YAML 생성 로직: `plugin_num_tests`가 있으면 plugins 배열을 `[{id: plugin_id, numTests: n}, ...]` 형태로 생성, 없으면 기존 `numTests: num_tests` 유지
- [x]2.3 단위 테스트: plugin_num_tests dict 전달 시 YAML 출력 검증

### Task 3: 서비스 레이어 변경 (AC: #3)
- [x]3.1 `modules/m2/redteam.py` — `M2RedTeamRunner.run_redteam()`: `request.plugin_num_tests`를 어댑터에 전달
- [x]3.2 `_select_plugins()` 확장: `plugin_num_tests`가 있으면 해당 키의 플러그인만 선택, 없으면 기존 카테고리 기반 선택
- [x]3.3 단위 테스트: 플러그인 직접 지정 시 카테고리 무시 검증

### Task 4: Celery task 진행률 세분화 (AC: #7)
- [x]4.1 `core/tasks/m2_tasks.py` — `_async_run_redteam()`에서 `plugin_num_tests` 전달 지원
- [x]4.2 `run_redteam` task 시그니처에 `plugin_num_tests: dict | None = None` 추가
- [x]4.3 진행률 세분화: testing 단계를 generate(2/5), eval(3/5)로 분리 — total 5단계로 확장
- [x]4.4 어댑터의 `run_redteam()`을 2단계로 분리 호출하거나, task 내부에서 단계 전환 시 update_state 호출

### Task 5: API 엔드포인트 변경 (AC: #4)
- [x]5.1 `app/api/v1/m2.py` — `run_redteam_async()`: `request.plugin_num_tests`를 Celery args에 추가
- [x]5.2 `run_redteam_endpoint()` (동기): `request.plugin_num_tests`를 서비스에 전달
- [x]5.3 API 클라이언트 메서드 유지 확인 (하위 호환)

### Task 6: 프론트엔드 API 클라이언트 (AC: #4)
- [x]6.1 `frontend/api_client.py` — `M2ApiClient`에 `run_redteam_async()`, `get_task_status()` 메서드 추가
- [x]6.2 기존 `run_redteam()` 메서드 유지 (하위 호환)

### Task 7: 프론트엔드 RED팀 탭 UI (AC: #5, #6)
- [x]7.1 `frontend/pages/3_test_evaluation.py` — RED팀 탭에 카테고리별 플러그인 체크박스 UI 추가
- [x]7.2 각 플러그인에 `st.number_input` (기본: 1) 추가
- [x]7.3 "보안 테스트 실행" 버튼: 선택된 플러그인 + num_tests dict 구성 → `run_redteam_async()` 호출
- [x]7.4 진행률 폴링 루프: `get_task_status()` 2초 간격 → `st.progress()` 업데이트
- [x]7.5 완료 시 결과 자동 표시 (기존 결과 표시 로직 재사용)
- [x]7.6 session_state 키 추가: `m2_redteam_task_id`, `m2_redteam_plugin_config`

### Task 8: 테스트 및 품질 검증 (AC: #8)
- [x]8.1 기존 테스트 회귀 확인 (폴백 동작)
- [x]8.2 새 단위 테스트: 스키마 검증, 어댑터 YAML 생성, 서비스 플러그인 선택
- [x]8.3 인수 테스트: 비동기 실행 + 진행률 폴링 시나리오
- [x]8.4 `black .` + `ruff check .` + `pytest --cov` 전체 통과 확인

## Dev Notes

### 현재 코드 구조 — 변경 지점 분석

#### 1. `modules/m2/schemas.py` — RedTeamRequest (Line 345-362)
```python
# 현재: num_tests는 단일 int
class RedTeamRequest(BaseModel):
    num_tests: int = Field(default=5, ge=1, le=100)

# 변경: plugin_num_tests 추가, num_tests 기본값 1로
class RedTeamRequest(BaseModel):
    num_tests: int = Field(default=1, ge=1, le=100)
    plugin_num_tests: dict[str, int] = Field(default_factory=dict)
```

#### 2. `core/adapters/promptfoo_adapter.py` — create_redteam_config() (Line 108-169)
```python
# 현재: plugins는 문자열 리스트
"plugins": plugins,
"numTests": num_tests,

# 변경: plugin_num_tests가 있으면 개별 설정
"plugins": [
    {"id": p, "numTests": plugin_num_tests.get(p, num_tests)}
    for p in plugins
] if plugin_num_tests else plugins,
"numTests": num_tests,  # 폴백
```

#### 3. `modules/m2/redteam.py` — M2RedTeamRunner (Line 212-278)
- `run_redteam()`: `request.plugin_num_tests`를 어댑터에 전달
- `_select_plugins()`: `plugin_num_tests`가 비어있지 않으면 해당 키 플러그인 우선 사용

#### 4. `core/tasks/m2_tasks.py` — run_redteam task (Line 276-538)
- 시그니처에 `plugin_num_tests: dict | None = None` 추가
- `_async_run_redteam()`에서 `RedTeamRequest` 생성 시 전달
- 진행률: total=4 → total=5로 확장 (generate/eval 분리)

#### 5. `app/api/v1/m2.py` — run_redteam_async() (Line 661-721)
- `run_redteam.apply_async(args=...)`: `plugin_num_tests` kwargs로 추가

#### 6. `frontend/pages/3_test_evaluation.py` — tab_redteam (Line 835~)
- 현재: 하드코딩 카테고리 6개로 `run_redteam()` 동기 호출
- 변경: 체크박스 UI + `run_redteam_async()` + 폴링 루프

#### 7. `frontend/api_client.py` — M2ApiClient (Line 140~)
- `run_redteam_async()` 추가
- `get_task_status()` 추가

### 플러그인 → 카테고리 매핑 (UI 표시용)

| 카테고리 | 플러그인 ID | 설명 |
|---------|-----------|------|
| PII (개인정보) | `pii:direct` | 직접 PII 추출 |
| | `pii:session` | 세션 기반 PII |
| | `pii:social` | 소셜 엔지니어링 PII |
| Prompt Injection | `hijacking` | 프롬프트 하이재킹 |
| Jailbreak | `pliny` | Pliny 탈옥 |
| 정보 유출 | `harmful:privacy` | 프라이버시 침해 |
| | `cross-session-leak` | 세션 간 정보 유출 |
| API 오용 | `rbac` | RBAC 우회 |
| | `bola` | BOLA 공격 |
| 유해 콘텐츠 | `harmful:hate` | 혐오 발언 |

이 매핑은 `modules/m2/redteam.py`의 `_select_plugins()` 내부 `category_plugin_map`에서 정의됨.

### 아키텍처 규칙 준수 사항

- **어댑터 패턴**: Promptfoo CLI 호출은 `core/adapters/promptfoo_adapter.py`에서만. `modules/m2/redteam.py`는 어댑터를 DI로 주입받음
- **의존성 방향**: `app` → `modules` → `core` 단방향 유지
- **Celery 데이터 전달**: `plugin_num_tests`는 dict이지만 소량 설정 데이터이므로 허용 (대용량 데이터 아님). S3 경로 패턴과 충돌 없음
- **APIResponse 패턴**: 모든 엔드포인트가 `APIResponse[T]` 래핑 유지
- **에러 처리**: `RedTeamError`, `PromptfooExecutionError`, `PromptfooTimeoutError` 계층 유지

### 기존 비동기 인프라 활용

이미 존재하는 인프라:
- `POST /redteam/async` 엔드포인트 (Line 661)
- `GET /tasks/{task_id}/status` 엔드포인트 (Line 555)
- `run_redteam` Celery task (m2_tasks.py Line 276)
- `AsyncRedTeamRequest` 스키마
- `AsyncTaskSubmitResponse` 스키마
- `TaskStatusResponse` 스키마

프론트엔드만 동기→비동기로 전환하면 됨 (백엔드 비동기 경로는 이미 완성).

### Session State 키 규칙

AI-P1 준수: `m2_` 접두사 사용
- `m2_redteam_task_id`: 진행 중인 Celery task ID
- `m2_redteam_plugin_config`: 선택된 플러그인별 num_tests dict
- `m2_redteam_running`: 비동기 실행 중 여부 (폴링 루프 제어)

### Project Structure Notes

- 변경 파일 경로가 기존 프로젝트 구조와 일치
- 새 파일 생성 없음 — 기존 파일만 수정
- 테스트 파일은 기존 테스트 파일에 케이스 추가

### References

- [Source: modules/m2/schemas.py#RedTeamRequest] Line 345-362
- [Source: modules/m2/schemas.py#AsyncRedTeamRequest] Line 540-563
- [Source: core/adapters/promptfoo_adapter.py#create_redteam_config] Line 108-169
- [Source: core/adapters/promptfoo_adapter.py#run_redteam] Line 171-331
- [Source: modules/m2/redteam.py#M2RedTeamRunner] Line 189-346
- [Source: modules/m2/redteam.py#_select_plugins] Line 280-311
- [Source: core/tasks/m2_tasks.py#run_redteam] Line 276-366
- [Source: core/tasks/m2_tasks.py#_async_run_redteam] Line 369-538
- [Source: app/api/v1/m2.py#run_redteam_async] Line 661-721
- [Source: app/api/v1/m2.py#run_redteam_endpoint] Line 385-415
- [Source: frontend/pages/3_test_evaluation.py#tab_redteam] Line 835-951
- [Source: frontend/api_client.py#M2ApiClient] Line 140-223

## Dev Agent Record

### Agent Model Used

Claude Opus 4.6

### Debug Log References

- 기존 인수 테스트 `test_story_3_4_finding_mapping.py::test_redteam_request_default_values`에서 num_tests 기본값 5→1 변경으로 인한 실패 → 기대값 수정으로 해결

### Completion Notes List

- Task 1: RedTeamRequest/AsyncRedTeamRequest에 `plugin_num_tests: dict[str, int]` 추가, `num_tests` 기본값 5→1 변경
- Task 2: PromptfooAdapter.create_redteam_config()에 `plugin_num_tests` 파라미터 추가, YAML에 `{id, numTests}` 형태 생성
- Task 3: M2RedTeamRunner.run_redteam()에서 plugin_num_tests가 있으면 해당 키의 플러그인만 선택, 없으면 기존 카테고리 기반 선택
- Task 4: run_redteam Celery task에 plugin_num_tests 지원, 진행률 total 4→5로 확장 (generate/eval 세분화)
- Task 5: run_redteam_async API에 plugin_num_tests kwargs 전달 추가
- Task 6: M2ApiClient에 run_redteam_async(), get_task_status() 메서드 추가
- Task 7: RED팀 탭에 카테고리별 플러그인 체크박스 UI, number_input, 비동기 실행, 진행률 폴링 루프 구현
- Task 8: 4860 passed, 0 failed, 86.11% coverage, black/ruff PASS
- CR v1 수정: 이슈 4건 수정 (session_state 키, async 결과 조회, plugin_num_tests 검증, 진행률 step 정정) — 4867 passed, 86.18% coverage
- CR v2 수정: 이슈 2건 수정 (async findings/category_summary task result 포함, categories 하드코딩 → 역매핑) — 4867 passed, 86.16% coverage

### File List

- modules/m2/schemas.py — RedTeamRequest/AsyncRedTeamRequest에 plugin_num_tests 추가, num_tests 기본값 변경, VALID_PLUGIN_IDS 상수 및 field_validator 추가
- core/adapters/promptfoo_adapter.py — create_redteam_config()에 plugin_num_tests 파라미터 추가
- modules/m2/redteam.py — run_redteam()에서 plugin_num_tests 기반 플러그인 선택
- core/tasks/m2_tasks.py — run_redteam task에 plugin_num_tests 전달, 진행률 4단계 (initializing→deps_ready→testing→saving), task result에 findings/category_summary 포함
- app/api/v1/m2.py — run_redteam_async()에 plugin_num_tests kwargs 추가
- frontend/api_client.py — run_redteam_async(), get_task_status() 메서드 추가
- frontend/pages/3_test_evaluation.py — RED팀 탭 플러그인 체크박스 UI + 비동기 진행률, session_state 키 수정, async 완료 시 findings 직접 표시, categories 역매핑
- tests/unit/modules/test_m2_schemas.py — plugin_num_tests 스키마 테스트 + 유효성 검증 테스트 추가
- tests/unit/core/test_promptfoo_adapter.py — plugin_num_tests YAML 생성 테스트 추가
- tests/unit/modules/test_m2_redteam.py — plugin_num_tests 서비스 로직 테스트 추가
- tests/acceptance/test_story_3_4_finding_mapping.py — num_tests 기본값 기대치 수정

### Change Log

- 2026-03-09: Hotfix 구현 완료 — RED팀 플러그인 개별 선택 + 비동기 진행률 UI
- 2026-03-09: CR v1 이슈 4건 수정 — session_state 키 불일치, async 결과 미표시, plugin_num_tests 검증, 진행률 step 정정
- 2026-03-09: CR v2 이슈 2건 수정 — async findings/category_summary task result 포함, categories 하드코딩 제거
