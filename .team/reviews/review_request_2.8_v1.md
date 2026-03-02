# Code Review Request — Story 2.8 v1

## Story Information
- **Story**: 2.8 — 커스텀 템플릿 CRUD
- **Story File**: `_bmad-output/stories/2.8.md`
- **AC**: 6건 (Create, Update, Delete, Generation integration, is_default filter, Streamlit UI)

## Change Summary
커스텀 테스트 케이스 템플릿의 CRUD 기능을 M1 모듈에 추가. 사용자가 기본 제공 템플릿 외에 직접 템플릿을 생성/수정/삭제하고, 데이터 생성에 활용할 수 있도록 함. 기본 템플릿(`is_default=True`)은 수정/삭제 불가.

## Changed Files

### Source Code (5 files, +548 lines)

| File | Changes | Purpose |
|------|---------|---------|
| `modules/m1/schemas.py` | +85 | TemplateCreateRequest, TemplateUpdateRequest, TemplateDeleteResponse Pydantic v2 스키마 |
| `modules/m1/templates.py` | +187/-5 | TemplateService에 create/update/delete async 메서드 + is_default 필터 |
| `app/api/v1/m1.py` | +84/-1 | POST/PUT/DELETE /templates 엔드포인트 + is_default 쿼리 파라미터 |
| `frontend/api_client.py` | +12 | M1ApiClient에 CRUD HTTP 메서드 |
| `frontend/pages/2_data_generation.py` | +185 | 커스텀 템플릿 관리 expander (생성 폼, 목록, 수정/삭제) |

### Test Code (5 files, +721 lines)

| File | Changes | Purpose |
|------|---------|---------|
| `tests/acceptance/conftest.py` | +63 | SQLite in-memory client fixture + JSONB→JSON 호환 |
| `tests/unit/modules/test_m1_schemas.py` | +166 | CRUD 스키마 유효성 테스트 13건 |
| `tests/unit/modules/test_m1_templates.py` | +281/-1 | CRUD 서비스 메서드 테스트 14건 |
| `tests/integration/test_m1_integration.py` | +211 | API CRUD 통합 8건 + DI 배선 1건 |
| (신규 4파일 — 인수 테스트) | +64건 | ATDD acceptance tests |

### Acceptance Test Files (created by TEA, not part of diff)
- `tests/acceptance/test_story_2_8_template_crud_service.py` — AC-1,2,3 서비스 레벨 (20건)
- `tests/acceptance/test_story_2_8_template_crud_api.py` — AC-1,2,3,5 API + DI (17건)
- `tests/acceptance/test_story_2_8_template_generation.py` — AC-4 생성 통합 (4건)
- `tests/acceptance/test_story_2_8_template_ui.py` — AC-6 UI (23건)

## Quality Results
- **Tests**: 3981 passed, 1 skipped (acceptance: 63/64 PASS)
- **Coverage**: 85.31% (기준 80% 충족)
- **Lint**: ruff check 통과
- **TEA Review**: 88/100 (A-, Approve with Comments)
  - P1 1건: AsyncSession Mock autospec 미사용 (비블로킹)
  - P2 2건: 파일 길이, UI 테스트 문자열 검증
  - P0 없음

## Architecture Review Checklist

- [x] **Adapter Pattern**: 외부 라이브러리가 `core/adapters/`에서만 import — 해당 없음 (이번 Story는 내부 CRUD만)
- [x] **Internal Schema**: 모듈 간 데이터 교환이 Pydantic v2 스키마 경유 — TemplateCreateRequest/UpdateRequest/DeleteResponse
- [x] **Error Handling**: DataGenerationError(ARFBaseError 하위) 사용, error_code 포함
- [x] **Test Coverage**: 85.31% > 80% 기준
- [x] **Dependency Direction**: app → modules → core 단방향만
- [x] **APIResponse Format**: 모든 엔드포인트가 APIResponse[T] 사용
- [x] **is_default Protection**: is_default=True 템플릿의 수정/삭제 차단 (서비스 레이어)

## AC Coverage (TEA 확인)

| AC | Coverage | Key Verification |
|----|----------|-----------------|
| AC-1 Create | FULL | 정상 생성 + is_default=False 강제 + 유효성 실패(422) + DB 에러 변환 |
| AC-2 Update | FULL | 정상 수정 + IMMUTABLE(400) + NOT_FOUND(400) + partial update |
| AC-3 Delete | FULL | 정상 삭제 + IMMUTABLE(400) + NOT_FOUND(400) + 삭제 후 재조회 |
| AC-4 Generation | FULL | 커스텀 템플릿 ID로 generate_test_cases 호출 |
| AC-5 is_default | FULL | true/false/미지정 3가지 케이스 |
| AC-6 Streamlit UI | FULL | 폼, 목록, 수정/삭제 버튼, 기본 템플릿 비활성화 |

## Review Focus Points
1. `modules/m1/templates.py` — create/update/delete 메서드의 비즈니스 로직 정확성
2. `app/api/v1/m1.py` — 엔드포인트 라우팅, 에러 응답 형식
3. `modules/m1/schemas.py` — field_validator 로직, TemplateUpdateRequest model_validator
4. `frontend/pages/2_data_generation.py` — Streamlit session_state 관리 패턴
