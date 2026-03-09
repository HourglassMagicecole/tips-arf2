# Hotfix: Template.prompt_template 완전 제거

Status: done

## Story

As a 시스템 관리자,
I want Template 모델에서 사용되지 않는 `prompt_template` 컬럼을 완전히 제거하길 원합니다,
so that 실제 생성 로직(`_compose_system_prompt`)에서 사용하지 않는 장식 필드가 사라지고 코드가 단순해집니다.

## Background

`M1Service._compose_system_prompt()`는 `template.agent_type`만 사용하고 `template.prompt_template`은 참조하지 않는다. 시드 템플릿의 긴 프롬프트 텍스트는 실제 생성에 영향을 주지 않는 장식이다.

## Acceptance Criteria

- AC-1: Template ORM에서 `prompt_template` 컬럼이 제거되고 Alembic migration이 생성된다
- AC-2: M1 스키마(TemplateCreateRequest, TemplateUpdateRequest, TemplateResponse)에서 `prompt_template` 필드가 제거된다
- AC-3: 프론트엔드에서 prompt_template 관련 UI(text_area, 표시)가 제거된다
- AC-4: 시드 데이터에서 `prompt_template` 키가 제거된다
- AC-5: 전체 테스트가 회귀 없이 통과한다

## Tasks

### Task 1: ORM + DB Migration (AC-1)
- [x] 1.1 `core/models/template.py` — `prompt_template` 컬럼 제거
- [x] 1.2 `core/models/template.py` — docstring 수정
- [x] 1.3 Alembic migration 수동 생성 (`a7b8c9d0e1f2_remove_template_prompt_template.py`)
  - upgrade: drop prompt_template column
  - downgrade: add prompt_template column back (Text, nullable=False, server_default='')

### Task 2: M1 스키마 (AC-2)
- [x] 2.1 `modules/m1/schemas.py` — `TemplateCreateRequest.prompt_template` 필드 제거
- [x] 2.2 `modules/m1/schemas.py` — `TemplateUpdateRequest.prompt_template` 필드 제거, `at_least_one_field` 검증 수정
- [x] 2.3 `modules/m1/schemas.py` — `TemplateResponse.prompt_template` 필드 제거

### Task 3: M1 비즈니스 로직 (AC-2)
- [x] 3.1 `modules/m1/templates.py` — `create_template()`: `prompt_template=request.prompt_template` 제거
- [x] 3.2 `modules/m1/templates.py` — `update_template()`: prompt_template 업데이트 블록 제거
- [x] 3.3 `modules/m1/templates.py` — 관련 로깅/에러에서 prompt_template 참조 제거

### Task 4: 시드 데이터 (AC-4)
- [x] 4.1 `scripts/seed_templates.py` — 각 시드 dict에서 `"prompt_template"` 키 제거
- [x] 4.2 `scripts/seed_templates.py` — Template 생성자에서 `prompt_template=...` 인자 제거
- [x] 4.3 docstring 수정

### Task 5: 프론트엔드 (AC-3)
- [x] 5.1 `frontend/pages/2_data_generation.py` — 생성 폼에서 "프롬프트 템플릿" text_area 제거
- [x] 5.2 `frontend/pages/2_data_generation.py` — 수정 폼에서 prompt_template text_area 제거
- [x] 5.3 `frontend/pages/2_data_generation.py` — create_req에서 "prompt_template" 제거
- [x] 5.4 `frontend/pages/2_data_generation.py` — update 비교 로직에서 prompt_template 제거
- [x] 5.5 `frontend/pages/2_data_generation.py` — 생성 폼 필수 검증에서 prompt_template 체크 제거

### Task 6: API (AC-2)
- [x] 6.1 `app/api/v1/m1.py` — docstring에서 prompt_template 설명 제거

### Task 7: 테스트 수정 (AC-5, 18파일)
- [x] 7.1 모든 테스트에서 `prompt_template=` 인자 제거 (Template/TemplateCreateRequest 생성 시)
- [x] 7.2 모든 테스트에서 `"prompt_template":` 키 제거 (dict 기반 요청/응답)
- [x] 7.3 시드 데이터 테스트 수정
- [x] 7.4 UI 테스트에서 prompt_template 관련 assertion 수정

### Task 8: 품질 검증 (AC-5)
- [x] 8.1 `uv run black .` — 1 file reformatted
- [x] 8.2 `uv run ruff check .` — 기존 4건만 (변경 무관)
- [x] 8.3 `uv run pytest` — 4848 passed, 1 skipped, coverage 86.11%

## Dev Notes

### 유지 대상 (변경 금지)
- `modules/m2/` 전체
- `modules/m3/pipeline_registry.py` — 여기의 `prompt_template`은 AutoRAG 파이프라인 설정용 파라미터. Template 모델과 무관. 절대 변경 금지.
- `core/schemas/evaluation_result.py`, `core/schemas/optimization_result.py`
- `frontend/pages/3_test_evaluation.py`

### TemplateCreateRequest 필수 필드 변경
prompt_template 제거 후 필수 필드: `agent_type` (+ optional: `parameters`)
- 프론트엔드 생성 폼 필수 검증도 agent_type만 체크하도록 변경

## Dev Agent Record

### 수정 파일 목록 (20+1 파일)

**소스 코드 (7파일)**
1. `core/models/template.py` — prompt_template 컬럼 제거, Text import 제거
2. `modules/m1/schemas.py` — 3개 스키마에서 prompt_template 필드 제거, validator 수정
3. `modules/m1/templates.py` — create/update 로직에서 prompt_template 참조 제거
4. `scripts/seed_templates.py` — 3개 시드 dict에서 prompt_template 제거
5. `frontend/pages/2_data_generation.py` — 생성/수정 폼에서 prompt_template UI 제거
6. `app/api/v1/m1.py` — docstring 수정
7. `alembic/versions/a7b8c9d0e1f2_remove_template_prompt_template.py` — 신규 마이그레이션

**테스트 (18파일)**
1. `tests/unit/core/test_template_model.py`
2. `tests/unit/modules/test_m1_schemas.py`
3. `tests/unit/modules/test_m1_templates.py`
4. `tests/unit/modules/test_m1_service.py`
5. `tests/unit/scripts/test_seed_templates.py`
6. `tests/unit/app/test_m1_api.py`
7. `tests/integration/test_m1_integration.py`
8. `tests/acceptance/test_story_1_7_seed.py`
9. `tests/acceptance/test_story_2_2_model_migration.py`
10. `tests/acceptance/test_story_2_2_api_seed.py`
11. `tests/acceptance/test_story_2_3_m1_service.py`
12. `tests/acceptance/test_story_2_4_m1_api_celery.py`
13. `tests/acceptance/test_story_2_5_ui.py`
14. `tests/acceptance/test_story_2_7_feedback.py`
15. `tests/acceptance/test_story_2_8_template_crud_service.py`
16. `tests/acceptance/test_story_2_8_template_crud_api.py`
17. `tests/acceptance/test_story_2_8_template_generation.py`
18. `tests/acceptance/test_story_2_8_template_ui.py`

### 품질 결과
- black: 1 file reformatted
- ruff: 기존 4건만 (test_performance.py, 변경 무관)
- pytest: **4848 passed**, 1 skipped, 10 deselected, **coverage 86.11%** (기준 80%)
