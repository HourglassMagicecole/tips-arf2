# ATDD Checklist — Story 2.2: Agent 유형별 템플릿 및 테스트 타입 관리

## 생성된 인수 테스트 파일

| 파일 | AC 커버리지 | 테스트 수 | 줄 수 |
|------|------------|----------|------|
| `tests/acceptance/test_story_2_2_model_migration.py` | AC-1, AC-2 | 32 | ~310 |
| `tests/acceptance/test_story_2_2_service.py` | AC-4, AC-6 | 28 | ~295 |
| `tests/acceptance/test_story_2_2_api_seed.py` | AC-3, AC-5 | 24 | ~295 |
| `tests/acceptance/test_story_2_2_di_wiring.py` | DI 배선 | 14 | ~210 |
| **합계** | **AC-1~6 + DI** | **98** | **~1110** |

## AC → 테스트 매핑

### AC-1: templates DB 테이블 생성 (Alembic 마이그레이션)
| 테스트 | 우선순위 | 검증 항목 |
|--------|---------|----------|
| `test_ac1_migration_file_exists` | P0 | 003 마이그레이션 파일 존재 |
| `test_ac1_migration_has_upgrade_function` | P0 | upgrade() 함수 존재 |
| `test_ac1_migration_has_downgrade_function` | P0 | downgrade() 함수 존재 |
| `test_ac1_migration_revision_chain` | P0 | revision 003→002 체인 |
| `test_ac1_migration_creates_templates_table` | P0 | templates 테이블 생성 |
| `test_ac1_migration_has_id_column` | P0 | id UUID PK |
| `test_ac1_migration_has_name_column` | P0 | name VARCHAR(255) |
| `test_ac1_migration_has_agent_type_column` | P0 | agent_type VARCHAR(100) |
| `test_ac1_migration_has_category_column` | P0 | category VARCHAR(100) |
| `test_ac1_migration_has_prompt_template_column` | P0 | prompt_template TEXT |
| `test_ac1_migration_has_parameters_json_column` | P0 | parameters JSON(B) |
| `test_ac1_migration_has_is_default_column` | P0 | is_default BOOLEAN |
| `test_ac1_migration_has_timestamp_columns` | P0 | created_at/updated_at |
| `test_ac1_migration_has_agent_type_index` | P1 | ix_templates_agent_type |
| `test_ac1_migration_has_category_index` | P1 | ix_templates_category |

### AC-2: Template ORM 모델
| 테스트 | 우선순위 | 검증 항목 |
|--------|---------|----------|
| `test_ac2_template_file_exists` | P0 | core/models/template.py 존재 |
| `test_ac2_template_importable` | P0 | import 가능 |
| `test_ac2_template_is_class` | P0 | 클래스 타입 |
| `test_ac2_template_inherits_base` | P0 | Base 상속 |
| `test_ac2_template_inherits_timestamp_mixin` | P0 | TimestampMixin 상속 |
| `test_ac2_template_tablename_is_templates` | P0 | __tablename__ = "templates" |
| `test_ac2_template_has_name_field` | P0 | name 필드 |
| `test_ac2_template_has_agent_type_field` | P0 | agent_type 필드 |
| `test_ac2_template_has_category_field` | P0 | category 필드 |
| `test_ac2_template_has_prompt_template_field` | P0 | prompt_template 필드 |
| `test_ac2_template_has_parameters_field` | P0 | parameters 필드 |
| `test_ac2_template_has_is_default_field` | P0 | is_default 필드 |
| `test_ac2_template_has_id_field_from_mixin` | P0 | id 필드 (TimestampMixin) |
| `test_ac2_template_has_created_at_from_mixin` | P0 | created_at (TimestampMixin) |
| `test_ac2_template_has_updated_at_from_mixin` | P0 | updated_at (TimestampMixin) |
| `test_ac2_template_instance_creation` | P0 | 인스턴스 생성 + 필드값 |
| `test_ac2_template_default_is_default_false` | P1 | is_default 기본값 False |
| `test_ac2_template_parameters_nullable` | P1 | parameters None 허용 |
| `test_ac2_template_has_repr` | P1 | __repr__ 동작 |
| `test_ac2_template_exported_from_models_init` | P0 | core.models에서 re-export |
| `test_ac2_models_init_all_contains_template` | P0 | __all__에 포함 |
| `test_ac2_template_name_max_length_255` | P2 | name 최대 길이 |
| `test_ac2_template_agent_type_max_length_100` | P2 | agent_type 최대 길이 |
| `test_ac2_template_category_max_length_100` | P2 | category 최대 길이 |

### AC-3: 기본 템플릿 시드 데이터
| 테스트 | 우선순위 | 검증 항목 |
|--------|---------|----------|
| `test_ac3_seed_script_exists` | P0 | scripts/seed_templates.py 존재 |
| `test_ac3_seed_data_importable` | P0 | 시드 데이터 접근 가능 |
| `test_ac3_seed_data_minimum_count` | P0 | 최소 9개 |
| `test_ac3_seed_data_three_agent_types` | P0 | 3개 이상 agent_type |
| `test_ac3_seed_data_has_required_agent_types` | P0 | 역량진단/상담/학습멘토 |
| `test_ac3_seed_data_three_categories_per_type` | P0 | 각 유형별 3개 카테고리 |
| `test_ac3_seed_data_has_name_field` | P0 | name 필드 존재 |
| `test_ac3_seed_data_has_prompt_template` | P0 | prompt_template 비어있지 않음 |
| `test_ac3_seed_data_is_default_true` | P0 | is_default=True |
| `test_ac3_seed_data_has_parameters` | P1 | parameters dict 존재 |
| `test_ac3_seed_data_parameters_has_qa_count` | P1 | default_qa_count 포함 |
| `test_ac3_seed_data_parameters_has_language` | P1 | language 포함 |
| `test_ac3_seed_data_prompt_template_differentiated` | P1 | 카테고리별 차별화 |

### AC-4: TemplateService
| 테스트 | 우선순위 | 검증 항목 |
|--------|---------|----------|
| `test_ac4_templates_file_exists` | P0 | modules/m1/templates.py 존재 |
| `test_ac4_template_service_importable` | P0 | import 가능 |
| `test_ac4_template_service_is_class` | P0 | 클래스 타입 |
| `test_ac4_constructor_accepts_session` | P0 | session 파라미터 |
| `test_ac4_has_list_templates_method` | P0 | list_templates 메서드 |
| `test_ac4_list_templates_accepts_agent_type_param` | P0 | agent_type 파라미터 |
| `test_ac4_has_get_template_method` | P0 | get_template 메서드 |
| `test_ac4_get_template_accepts_template_id` | P0 | template_id 파라미터 |
| `test_ac4_has_get_templates_by_category_method` | P0 | get_templates_by_category |
| `test_ac4_get_templates_by_category_accepts_category` | P0 | category 파라미터 |
| `test_ac4_list_templates_is_async` | P0 | async 확인 |
| `test_ac4_get_template_is_async` | P0 | async 확인 |
| `test_ac4_get_templates_by_category_is_async` | P0 | async 확인 |
| `test_ac4_list_templates_returns_list` | P0 | 리스트 반환 |
| `test_ac4_list_templates_filter_by_agent_type` | P0 | agent_type 필터링 |
| `test_ac4_list_templates_empty_result` | P1 | 빈 리스트 반환 |
| `test_ac4_list_templates_nonexistent_agent_type` | P1 | 존재하지 않는 유형 |
| `test_ac4_get_template_returns_template` | P0 | TemplateResponse 반환 |
| `test_ac4_get_template_not_found_raises_error` | P0 | DataGenerationError |
| `test_ac4_get_template_not_found_has_template_id_in_details` | P0 | details 검증 |
| `test_ac4_get_template_error_is_arf_base_error` | P0 | ARFBaseError 하위 |
| `test_ac4_get_by_category_returns_filtered` | P0 | 카테고리 필터링 |
| `test_ac4_get_by_category_invalid_returns_empty` | P1 | 유효하지 않은 카테고리 |

### AC-5: GET /api/v1/m1/templates API
| 테스트 | 우선순위 | 검증 항목 |
|--------|---------|----------|
| `test_ac5_api_list_templates_200` | P0 | 200 OK |
| `test_ac5_api_list_templates_apiresponse_format` | P0 | APIResponse 형식 |
| `test_ac5_api_list_templates_data_has_templates` | P0 | templates 리스트 |
| `test_ac5_api_list_templates_data_has_total` | P0 | total 필드 |
| `test_ac5_api_list_templates_has_metadata` | P1 | metadata 존재 |
| `test_ac5_api_list_templates_filter_by_agent_type` | P0 | agent_type 필터링 |
| `test_ac5_api_list_templates_empty_result` | P1 | 빈 리스트 + total=0 |
| `test_ac5_api_template_response_has_required_fields` | P0 | 필수 필드 |
| `test_ac5_api_get_template_200` | P0 | 단일 조회 200 |
| `test_ac5_api_get_template_apiresponse_format` | P0 | APIResponse 형식 |
| `test_ac5_api_get_template_not_found` | P0 | 에러 상태 코드 |
| `test_ac5_api_get_template_error_has_error_code` | P0 | TEMPLATE_NOT_FOUND |

### AC-6: 테스트 타입 연동
| 테스트 | 우선순위 | 검증 항목 |
|--------|---------|----------|
| `test_ac6_testing_category_maps_to_testing_testtype` | P0 | testing ↔ TESTING |
| `test_ac6_training_category_maps_to_training_testtype` | P0 | training ↔ TRAINING |
| `test_ac6_security_category_maps_to_security_testtype` | P0 | security ↔ SECURITY |
| `test_ac6_all_categories_have_corresponding_testtype` | P0 | 전체 매핑 확인 |
| `test_ac6_testtype_enum_has_exactly_three_values` | P0 | 정확히 3개 |
| `test_ac6_template_category_values_match_testtype_values` | P0 | 값 집합 일치 |
| `test_ac6_templates_by_category_testing_correspond_to_testtype` | P0 | 서비스 통합 검증 |
| `test_ac6_each_category_prompt_template_differentiated` | P1 | 차별화 확인 |

### DI 배선 검증
| 테스트 | 우선순위 | 검증 항목 |
|--------|---------|----------|
| `test_di_template_service_accepts_async_session` | P0 | AsyncSession 주입 |
| `test_di_template_service_stores_session` | P0 | 세션 저장 확인 |
| `test_di_no_separate_factory_needed` | P1 | 팩토리 없음 (설계 결정) |
| `test_di_m1_router_file_has_router` | P0 | m1.py에 라우터 |
| `test_di_m1_router_has_templates_endpoint` | P0 | /templates 엔드포인트 |
| `test_di_router_py_includes_m1` | P0 | router.py에 m1 include |
| `test_di_m1_router_importable` | P0 | router import 가능 |
| `test_di_m1_api_accessible` | P0 | /api/v1/m1/templates 접근 |
| `test_di_schemas_file_exists` | P0 | schemas.py 존재 |
| `test_di_template_response_importable` | P0 | TemplateResponse import |
| `test_di_template_response_is_pydantic_model` | P0 | BaseModel 상속 |
| `test_di_template_response_has_from_attributes` | P0 | from_attributes=True |
| `test_di_template_response_has_required_fields` | P0 | 필수 필드 |
| `test_di_template_response_from_orm_instance` | P0 | ORM → Pydantic 변환 |
| `test_di_template_list_response_importable` | P0 | TemplateListResponse |
| `test_di_template_list_response_has_templates_and_total` | P0 | templates+total |
| `test_di_template_list_response_instantiation` | P1 | 인스턴스 생성 |

## 구현 체크리스트 (Dev에게 전달)

Dev는 아래 테스트들을 통과시켜야 합니다:

### Phase 1: ORM 모델 (AC-1, AC-2)
- [ ] `core/models/template.py` — Template(TimestampMixin, Base) 클래스 구현
- [ ] `core/models/__init__.py` — Template re-export + __all__ 추가
- [ ] `alembic/versions/003_create_templates_table.py` — 마이그레이션 생성
- [ ] `alembic/env.py` — Template import 추가

### Phase 2: M1 스키마 (DI 배선)
- [ ] `modules/m1/schemas.py` — TemplateResponse(from_attributes=True), TemplateListResponse

### Phase 3: TemplateService (AC-4, AC-6)
- [ ] `modules/m1/templates.py` — TemplateService(session) 구현
  - [ ] `list_templates(agent_type=None)` — 전체/필터 조회
  - [ ] `get_template(template_id)` — 단일 조회, 미존재 시 DataGenerationError
  - [ ] `get_templates_by_category(category)` — 카테고리 필터 조회

### Phase 4: API 엔드포인트 (AC-5)
- [ ] `app/api/v1/m1.py` — GET /templates, GET /templates/{template_id}
- [ ] `app/api/router.py` — m1 라우터 include 활성화

### Phase 5: 시드 데이터 (AC-3)
- [ ] `scripts/seed_templates.py` — 3 유형 × 3 카테고리 = 9개 이상 기본 템플릿
  - [ ] SEED_TEMPLATES 또는 동등한 상수/함수로 데이터 노출
  - [ ] 각 템플릿: name, agent_type, category, prompt_template, parameters, is_default=True
  - [ ] parameters: default_qa_count, language 포함
  - [ ] 카테고리별 prompt_template 차별화

## Mock 정책 준수 확인

| 대상 | Mock 사용 | 규칙 |
|------|----------|------|
| AsyncSession | O (허용) | 외부 서비스 (PostgreSQL) |
| Template ORM 인스턴스 | X (금지) | 내부 모듈 — 실제 객체 사용 |
| TemplateResponse Pydantic | X (금지) | 내부 모듈 — 실제 객체 사용 |
| DataGenerationError | X (금지) | 내부 모듈 — 실제 예외 사용 |
| TestType Enum | X (금지) | 내부 모듈 — 실제 Enum 사용 |
| TemplateService (API에서) | X (금지) | 내부 모듈 — DB 세션만 mock |

## RED 상태 확인

모든 테스트는 현재 RED 상태입니다:
- `core/models/template.py` 미존재 → import 실패 (AC-1, AC-2 관련 테스트)
- `modules/m1/schemas.py` 미존재 → import 실패 (DI 스키마 테스트)
- `modules/m1/templates.py` 미존재 → import 실패 (AC-4, AC-6 관련 테스트)
- `app/api/v1/m1.py` 라우터 미구현 → import 실패 (AC-5, DI 라우터 테스트)
- `scripts/seed_templates.py` 미존재 → import 실패 (AC-3 관련 테스트)
- `alembic/versions/003_*` 미존재 → glob 결과 빈 리스트 (AC-1 마이그레이션 테스트)

## 린트 검사

```
ruff check — All checks passed!
```
