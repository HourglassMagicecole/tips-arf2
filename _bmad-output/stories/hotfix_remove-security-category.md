# Hotfix: M1 합성데이터 security 카테고리 제거

Status: ready-for-dev

## Story

개발자로서,
M1 합성데이터 생성 모듈에서 `security` 카테고리/TestType을 제거하고 싶다.
그래야 M2 RED팀 보안 테스트와의 기능 중복으로 인한 사용자 혼란을 해소할 수 있다.

## 배경

M1 `security` 카테고리는 "보안 관련 Q&A 합성 데이터"를 생성하지만, M2 RED팀은 Promptfoo로 "실제 공격 시나리오 자동 생성+실행"을 수행한다. 두 기능의 데이터가 서로 연결되지 않아 사용자 혼란만 유발하므로, M1 security 카테고리를 제거한다.

## Acceptance Criteria

- **AC-1**: `TestType` enum에서 `SECURITY` 값이 제거되고, 기존 `TESTING`/`TRAINING`만 유지된다
- **AC-2**: M1 관련 소스에서 security 카테고리 참조가 전부 제거된다
- **AC-3**: security 시드 템플릿 3건이 제거된다 (역량진단/상담/학습멘토 보안 시나리오)
- **AC-4**: M2 RED팀 기능(`MetricCategory.SECURITY`, `redteam.py`, 보안 테스트 탭)은 영향 없이 유지된다
- **AC-5**: 전체 테스트 스위트가 회귀 없이 통과한다

## Tasks / Subtasks

- [ ] Task 1: core 스키마 수정 (AC: #1)
  - [ ] 1.1 `core/schemas/test_case.py` — `TestType.SECURITY` enum 값 제거 (TESTING/TRAINING만 유지)
- [ ] Task 2: M1 모듈 소스 수정 (AC: #2)
  - [ ] 2.1 `modules/m1/schemas.py` — `VALID_CATEGORIES`에서 `"security"` 제거 → `("testing", "training")`
  - [ ] 2.2 `modules/m1/templates.py` — `CATEGORY_TESTTYPE_MAP`에서 `"security": TestType.SECURITY` 매핑 제거
  - [ ] 2.3 `modules/m1/templates.py` — 모듈 docstring에서 security 관련 설명 제거
- [ ] Task 3: 시드 데이터 수정 (AC: #3)
  - [ ] 3.1 `scripts/seed_templates.py` — security 카테고리 시드 템플릿 3건 제거 (역량진단/상담/학습멘토 보안 시나리오)
  - [ ] 3.2 docstring 업데이트 (9개 → 6개 템플릿으로 설명 변경)
- [ ] Task 4: 프론트엔드 UI 수정 (AC: #2)
  - [ ] 4.1 `frontend/pages/2_data_generation.py` — 카테고리 selectbox에서 `"security"` 옵션 제거
  - [ ] 4.2 테스트 타입 multiselect에서 `"security"` 옵션 제거
  - [ ] 4.3 커스텀 템플릿 수정 폼의 카테고리 selectbox에서 `"security"` 제거
- [ ] Task 5: 테스트 수정 (~29파일) (AC: #5)
  - [ ] 5.1 `TestType.SECURITY` 참조를 `TestType.TESTING` 또는 `TestType.TRAINING`으로 교체
  - [ ] 5.2 security 카테고리 매핑 테스트 케이스 제거/수정
  - [ ] 5.3 security 시드 템플릿 관련 테스트 제거/수정
  - [ ] 5.4 M2 관련 `MetricCategory.SECURITY` 참조는 **절대 변경하지 않음**을 확인
- [ ] Task 6: 전체 품질 게이트 통과 (AC: #5)
  - [ ] 6.1 `black .`
  - [ ] 6.2 `ruff check .`
  - [ ] 6.3 `pytest --cov=app --cov=core --cov=modules --cov-report=term-missing`

## Dev Notes

### 변경 대상 소스 파일 (5건)

| 파일 | 변경 내용 |
|------|----------|
| `core/schemas/test_case.py` | `TestType.SECURITY = "security"` 라인 제거 (line 19) |
| `modules/m1/schemas.py` | `VALID_CATEGORIES = ("testing", "training", "security")` → `("testing", "training")` (line 24) |
| `modules/m1/templates.py` | `CATEGORY_TESTTYPE_MAP`에서 `"security": TestType.SECURITY` 제거 (line 29), docstring 업데이트 (line 8) |
| `scripts/seed_templates.py` | security 시드 3건 제거: "역량진단 - 보안 시나리오" (lines 65-85), "상담 - 보안 시나리오" (lines 131-152), "학습멘토 - 보안 시나리오" (lines 198-219), docstring 업데이트 |
| `frontend/pages/2_data_generation.py` | 3곳의 `["testing", "training", "security"]` → `["testing", "training"]` (lines 136, 226, 371) |

### 변경 대상 테스트 파일 (~29건)

아래 파일들에서 `TestType.SECURITY` 또는 `"security"` 카테고리 참조를 수정해야 한다:

**M1 관련 (제거/교체 대상)**:
- `tests/unit/core/test_schemas_test_case.py`
- `tests/unit/modules/test_m1_schemas.py`
- `tests/unit/modules/test_m1_templates.py`
- `tests/unit/modules/test_m1_validator.py`
- `tests/unit/scripts/test_seed_templates.py`
- `tests/unit/core/test_ragas_adapter.py`
- `tests/integration/test_m1_integration.py`
- `tests/integration/test_epic1_integration.py`
- `tests/integration/test_p1_sprint_integration.py`
- `tests/acceptance/test_story_1_4_internal_schemas.py`
- `tests/acceptance/test_story_2_2_service.py`
- `tests/acceptance/test_story_2_2_api_seed.py`
- `tests/acceptance/test_story_2_4_ragas_adapter.py`
- `tests/acceptance/test_story_2_4_validation.py`
- `tests/acceptance/test_story_2_7_data_generation_page.py`
- `tests/acceptance/test_story_2_8_template_ui.py`
- `tests/acceptance/test_story_2_8_template_crud_service.py`
- `tests/acceptance/test_story_3_1_suite_loading.py`
- `tests/acceptance/test_story_3_1_suite_upload.py`
- `tests/unit/core/test_schemas_optimization_result.py`
- `tests/acceptance/test_story_4_1_parse_result.py`

**M2 관련 (절대 변경 금지)**:
- `tests/unit/modules/test_m2_schemas.py` — `MetricCategory.SECURITY` 참조 유지
- `tests/unit/modules/test_m2_service.py` — M2 RED팀 관련 security 유지
- `tests/unit/modules/test_m2_evaluator_schemas.py` — M2 메트릭 관련 유지
- `tests/integration/test_api_m2.py` — M2 API 관련 유지
- `tests/acceptance/test_story_3_2_metric_selection.py` — M2 메트릭 선택 유지
- `tests/acceptance/test_story_3_5_evaluation_ui.py` — M2 평가 UI 유지
- `tests/unit/frontend/test_3_test_evaluation_expert.py` — M2 평가 전문가 뷰 유지

### 유지 대상 (절대 변경하지 않음)

| 파일 | 이유 |
|------|------|
| `modules/m2/schemas.py` | `MetricCategory.SECURITY` — M2 RED팀 메트릭 분류용 |
| `modules/m2/redteam.py` | 보안/RED팀 Promptfoo 플러그인 |
| `frontend/pages/3_test_evaluation.py` | 보안 테스트 탭 (M2 RED팀 결과 표시) |
| M2 관련 테스트 7건 | `MetricCategory.SECURITY` 참조 유지 |

### 구분 기준

- **제거 대상**: `core.schemas.test_case.TestType.SECURITY` 참조 (M1 합성데이터 생성용)
- **유지 대상**: `modules.m2.schemas.MetricCategory.SECURITY` 참조 (M2 RED팀 보안 테스트 메트릭 분류용)
- 동일한 문자열 `"security"`라도 import 출처로 구분 가능

### Project Structure Notes

- `TestType` enum은 `core/schemas/test_case.py`에 정의된 공유 스키마이므로, 프로젝트 전역에 영향
- `MetricCategory` enum은 `modules/m2/schemas.py`에 정의된 M2 모듈 전용 스키마이므로 독립적
- 어댑터 패턴 준수: 외부 라이브러리 참조 변경 없음 (이번 변경은 내부 스키마/상수만 수정)

### References

- [Source: core/schemas/test_case.py#TestType] — SECURITY enum 값 위치 (line 19)
- [Source: modules/m1/schemas.py#VALID_CATEGORIES] — 카테고리 상수 (line 24)
- [Source: modules/m1/templates.py#CATEGORY_TESTTYPE_MAP] — 매핑 (line 26-30)
- [Source: scripts/seed_templates.py#SEED_TEMPLATES] — security 시드 3건 (lines 65-85, 131-152, 198-219)
- [Source: frontend/pages/2_data_generation.py] — security UI 참조 3곳 (lines 136, 226, 371)
- [Source: modules/m2/schemas.py#MetricCategory] — SECURITY 유지 대상 (line 40)
- [Source: .team/decisions.md#2026-03-09] — BUG_TRIAGE 결정 기록

## Dev Agent Record

### Agent Model Used

(구현 시 기록)

### Debug Log References

### Completion Notes List

### Change Log

| 날짜 | 변경 내용 |
|------|----------|
| 2026-03-09 | SM: 스토리 생성 (ready-for-dev) |
