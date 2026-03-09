# Hotfix: Template → Agent 유형 UI 전환 + name 필드 제거

Status: ready-for-dev

## Story

As a 시스템 관리자,
I want "커스텀 템플릿 관리"를 "Agent 유형 관리"로 전환하고 Template.name을 제거하여 agent_type이 유일한 식별자가 되길 원합니다,
so that 템플릿과 Agent 유형의 1:1 관계가 명확해지고 UI가 단순해집니다.

## Acceptance Criteria

- AC-1: Template ORM에서 `name` 컬럼이 제거되고, `agent_type`에 unique 제약이 추가되며, Alembic migration이 생성된다
- AC-2: M1 스키마(TemplateCreateRequest, TemplateUpdateRequest, TemplateResponse)에서 `name` 필드가 제거된다
- AC-3: 프론트엔드에서 "커스텀 템플릿 관리" → "Agent 유형 관리"로 변경되고, 템플릿 selectbox가 제거되며 Agent 유형 선택으로 template_id가 자동 매칭된다
- AC-4: 시드 데이터에서 `name` 필드가 제거되고, 중복 확인이 `agent_type`으로만 수행된다
- AC-5: 전체 테스트가 회귀 없이 통과한다

## Tasks

### Task 1: ORM + DB Migration (AC-1)
- [ ] 1.1 `core/models/template.py` — `name` 컬럼 제거 (Mapped, mapped_column 행 삭제)
- [ ] 1.2 `core/models/template.py` — `agent_type`에 `unique=True` 추가
- [ ] 1.3 `core/models/template.py` — `__repr__`에서 `name={self.name!r}` 제거
- [ ] 1.4 `core/models/template.py` — docstring 수정
- [ ] 1.5 Alembic migration 생성: `uv run alembic revision --autogenerate -m "remove_template_name_add_agent_type_unique"`
  - upgrade: drop name column, add unique constraint on agent_type
  - downgrade: add name column back, remove unique constraint

### Task 2: M1 스키마 (AC-2)
- [ ] 2.1 `modules/m1/schemas.py` — `TemplateCreateRequest.name` 필드 제거
- [ ] 2.2 `modules/m1/schemas.py` — `TemplateUpdateRequest.name` 필드 제거, `at_least_one_field` 검증에서 name 제거
- [ ] 2.3 `modules/m1/schemas.py` — `TemplateResponse.name` 필드 제거

### Task 3: M1 비즈니스 로직 (AC-2)
- [ ] 3.1 `modules/m1/templates.py` — `create_template()`: `name=request.name` 제거, 에러/로깅에서 name 참조를 agent_type으로 변경
- [ ] 3.2 `modules/m1/templates.py` — `update_template()`: `template.name = request.name` 블록 제거

### Task 4: 시드 데이터 (AC-4)
- [ ] 4.1 `scripts/seed_templates.py` — 각 시드 dict에서 `"name"` 키 제거
- [ ] 4.2 `scripts/seed_templates.py` — `seed_templates()` 중복 확인: `name + agent_type` → `agent_type`만으로 변경
- [ ] 4.3 `scripts/seed_templates.py` — Template 생성자에서 `name=...` 인자 제거
- [ ] 4.4 `scripts/seed_templates.py` — `remove_legacy_templates()`: name 기반 삭제 → 기존 기본 템플릿 전부 삭제 후 재삽입 방식으로 변경
- [ ] 4.5 docstring 수정

### Task 5: 프론트엔드 (AC-3)
- [ ] 5.1 `frontend/pages/2_data_generation.py` — expander "커스텀 템플릿 관리" → "Agent 유형 관리"
- [ ] 5.2 생성 폼: "템플릿 이름" 입력 제거, "Agent 유형"이 핵심 식별자
- [ ] 5.3 기존 목록: `tmpl_name` 대신 `tmpl_agent_type`으로 표시, badge는 유지 `[기본]/[커스텀]`
- [ ] 5.4 수정 폼: "이름" 입력 제거
- [ ] 5.5 생성 조건: 템플릿 selectbox 제거, Agent 유형 selectbox를 templates에서 동적으로 구성
- [ ] 5.6 Agent 유형 선택 시 해당 agent_type의 template_id 자동 매칭하여 생성 요청에 포함
- [ ] 5.7 삭제 확인 메시지에서 name → agent_type 사용
- [ ] 5.8 create_req에서 "name" 키 제거
- [ ] 5.9 update_req에서 "name" 관련 변경 감지 로직 제거

### Task 6: API 엔드포인트 (AC-2)
- [ ] 6.1 `app/api/v1/m1.py` — docstring에서 name 필드 설명 제거

### Task 7: 테스트 수정 (AC-5)
- [ ] 7.1 `tests/unit/core/test_template_model.py` — name 관련 테스트 수정/제거, agent_type unique 테스트 추가
- [ ] 7.2 `tests/unit/modules/test_m1_schemas.py` — TemplateCreateRequest/UpdateRequest에서 name 제거
- [ ] 7.3 `tests/unit/modules/test_m1_templates.py` — create/update에서 name 참조 제거
- [ ] 7.4 `tests/unit/scripts/test_seed_templates.py` — name 관련 assertion 수정
- [ ] 7.5 `tests/acceptance/test_story_2_8_template_ui.py` — name 입력 필드 테스트 수정
- [ ] 7.6 `tests/acceptance/test_story_2_8_template_crud_*.py` — name 참조 제거
- [ ] 7.7 모든 테스트에서 `Template(..., name=...)` 생성자 호출 수정
- [ ] 7.8 모든 테스트에서 `"name":` 키를 포함한 template 관련 dict 수정

### Task 8: 품질 검증 (AC-5)
- [ ] 8.1 `uv run black .`
- [ ] 8.2 `uv run ruff check .`
- [ ] 8.3 `uv run pytest --cov=app --cov=core --cov=modules --cov-report=term-missing`

## Dev Notes

### 핵심 변경 원칙
1. **Template.name 완전 제거**: agent_type이 유일한 사람이 읽을 수 있는 식별자
2. **agent_type unique**: 같은 agent_type으로 중복 템플릿 생성 불가
3. **프론트엔드 자동 매칭**: Agent 유형 선택 → templates 목록에서 matching template_id 찾아서 요청

### 유지 대상 (변경 금지)
- `modules/m2/` 전체
- `core/schemas/evaluation_result.py`
- `core/schemas/optimization_result.py`
- `frontend/pages/3_test_evaluation.py`
- api_client의 `create_template`, `update_template`, `delete_template`, `list_templates` — 메서드 시그니처 유지 (요청 dict에서 name만 빠짐)

### Alembic migration 전략
```sql
-- upgrade
ALTER TABLE templates DROP COLUMN name;
ALTER TABLE templates ADD CONSTRAINT uq_templates_agent_type UNIQUE (agent_type);

-- downgrade
ALTER TABLE templates DROP CONSTRAINT uq_templates_agent_type;
ALTER TABLE templates ADD COLUMN name VARCHAR(255) NOT NULL DEFAULT '';
UPDATE templates SET name = agent_type;
```

### 프론트엔드 Agent 유형 동적 구성
```python
# 기존: 하드코딩
agent_type = st.selectbox("Agent 유형", options=["전체", "역량진단", "상담", "학습멘토"])

# 변경: templates에서 동적 추출
agent_types = sorted(set(t.get("agent_type", "") for t in templates))
agent_type = st.selectbox("Agent 유형", options=agent_types)

# template_id 자동 매칭
matched = [t for t in templates if t.get("agent_type") == agent_type]
template_id = matched[0]["id"] if matched else None
```
