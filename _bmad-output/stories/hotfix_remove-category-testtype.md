# Story Hotfix: category/test_type 완전 제거 및 시드 템플릿 통합

Status: ready-for-dev

## Story

As a 시스템 관리자,
I want M1에서 기능적 영향이 없는 `category`(Template)와 `test_type`(TestCase)을 완전히 제거하고 시드 템플릿을 agent_type당 1개로 통합하길 원합니다,
so that 불필요한 분류 레이어가 사라지고, 코드/스키마/UI가 단순해져 유지보수성이 향상됩니다.

## Acceptance Criteria

- AC-1: `TestType` enum이 완전히 제거되고, `TestCase`에서 `test_type` 필드가 제거된다
- AC-2: `Template` ORM 모델에서 `category` 컬럼이 제거되고, Alembic 마이그레이션이 생성된다
- AC-3: M1 스키마(GenerationRequest, BatchItemRequest, TemplateCreateRequest, TemplateUpdateRequest, TemplateResponse)에서 `category`/`test_type` 관련 필드가 모두 제거된다
- AC-4: 시드 템플릿이 agent_type당 1개(총 3개)로 통합되고, 기존 템플릿(testing/training 6개 + security 3개)을 DB에서 삭제하는 로직이 포함된다
- AC-5: 프론트엔드에서 category selectbox와 test_type multiselect가 제거된다
- AC-6: M2 관련 기능(MetricCategory, SecurityFinding.category, 보안 테스트 탭)이 영향 없이 유지된다
- AC-7: 전체 테스트 스위트가 회귀 없이 통과한다

## Tasks / Subtasks

### Task 1: Core 스키마 변경 (AC: #1)
- [ ] 1.1 `core/schemas/test_case.py` — `TestType` enum 클래스 삭제
- [ ] 1.2 `core/schemas/test_case.py` — `TestCase.test_type` 필드 제거, docstring에서 test_type 언급 제거
- [ ] 1.3 `core/schemas/optimization_result.py` — `SuggestedTestCase.test_type` 확인 (문자열 필드이므로 유지. M3에서 `f"{wp.area}_optimization"`으로 설정하며 TestType enum과 무관)

### Task 2: ORM 모델 + DB 마이그레이션 (AC: #2)
- [ ] 2.1 `core/models/template.py` — `category` 컬럼 제거 (Mapped, mapped_column 행 삭제)
- [ ] 2.2 `core/models/template.py` — `__repr__`에서 `category={self.category!r}` 제거
- [ ] 2.3 `core/models/template.py` — `__init__` 메서드에서 category 기본값 로직 불필요 (확인만)
- [ ] 2.4 `core/models/template.py` — docstring에서 category 설명 제거
- [ ] 2.5 새 Alembic 마이그레이션 생성: `alembic revision --autogenerate -m "remove_template_category_column"`
  - `upgrade()`: `op.drop_index('ix_templates_category', table_name='templates')` (인덱스가 있는 경우), `op.drop_column('templates', 'category')`
  - `downgrade()`: `op.add_column('templates', sa.Column('category', sa.String(100), nullable=False, server_default='testing'))`, 인덱스 재생성

### Task 3: M1 스키마 변경 (AC: #3)
- [ ] 3.1 `modules/m1/schemas.py` — `VALID_CATEGORIES` 상수 삭제
- [ ] 3.2 `modules/m1/schemas.py` — `TemplateCreateRequest`에서 `category` 필드 + `validate_category` 삭제
- [ ] 3.3 `modules/m1/schemas.py` — `TemplateUpdateRequest`에서 `category` 필드 + `validate_category` 삭제, `at_least_one_field`에서 `self.category` 제거
- [ ] 3.4 `modules/m1/schemas.py` — `TemplateResponse`에서 `category: str` 필드 삭제
- [ ] 3.5 `modules/m1/schemas.py` — `GenerationRequest`에서 `test_type: TestType` 필드 삭제, docstring 수정
- [ ] 3.6 `modules/m1/schemas.py` — `BatchItemRequest`에서 `test_type: TestType` 필드 삭제, docstring 수정
- [ ] 3.7 `modules/m1/schemas.py` — import 문에서 `TestType` 제거 (TestCase, ValidationStatus만 유지)

### Task 4: M1 비즈니스 로직 변경 (AC: #3)
- [ ] 4.1 `modules/m1/templates.py` — `CATEGORY_TESTTYPE_MAP` 상수 삭제
- [ ] 4.2 `modules/m1/templates.py` — `get_templates_by_category()` 메서드 전체 삭제
- [ ] 4.3 `modules/m1/templates.py` — `create_template()`: `category=request.category` 제거 (Template 생성자에서)
- [ ] 4.4 `modules/m1/templates.py` — `update_template()`: `if request.category is not None: template.category = request.category` 블록 삭제
- [ ] 4.5 `modules/m1/templates.py` — import 문에서 `TestType` 제거, docstring 수정
- [ ] 4.6 `modules/m1/service.py` — 라인 150 부근 `tc.test_type = request.test_type` 삭제
- [ ] 4.7 `modules/m1/service.py` — 배치 생성 로직에서 `test_type=item.test_type` 관련 코드 삭제 (해당 부분 확인 필요)

### Task 5: 시드 데이터 통합 (AC: #4)
- [ ] 5.1 `scripts/seed_templates.py` — `SEED_TEMPLATES`를 3개로 통합 (아래 통합 프롬프트 참조)
- [ ] 5.2 `scripts/seed_templates.py` — 각 시드 dict에서 `"category"` 키 제거
- [ ] 5.3 `scripts/seed_templates.py` — `remove_security_templates()` → `remove_legacy_templates()`로 확장: `category` 컬럼이 있는 기존 기본 템플릿 모두 삭제 (testing 3개 + training 3개 + security 3개 = 최대 9개)
- [ ] 5.4 `scripts/seed_templates.py` — `seed_templates()` 중복 확인 로직: `name + agent_type + category` → `name + agent_type`으로 변경
- [ ] 5.5 `scripts/seed_templates.py` — Template 생성자에서 `category=...` 인자 제거
- [ ] 5.6 docstring 수정: "3개 Agent 유형 x 2개 카테고리 = 6개" → "3개 Agent 유형 = 3개"

### Task 6: 프론트엔드 변경 (AC: #5)
- [ ] 6.1 `frontend/pages/2_data_generation.py` — 템플릿 생성 폼에서 `new_tmpl_category` selectbox 삭제 및 `create_req`에서 `"category"` 제거
- [ ] 6.2 `frontend/pages/2_data_generation.py` — 템플릿 수정 폼에서 `edit_category` selectbox 삭제 및 `update_req`에서 `"category"` 제거
- [ ] 6.3 `frontend/pages/2_data_generation.py` — 템플릿 목록 표시에서 `/ {tmpl_category}` 제거 (라인 205: `f"**{badge} {tmpl_name}** — {tmpl_agent_type}"`)
- [ ] 6.4 `frontend/pages/2_data_generation.py` — 생성 조건 폼에서 `test_types` multiselect 제거 (라인 369~373)
- [ ] 6.5 `frontend/pages/2_data_generation.py` — 폼 제출 검증에서 `test_types` 관련 검증 제거 (라인 422~423)
- [ ] 6.6 `frontend/pages/2_data_generation.py` — 단건/배치 분기 로직 변경: `len(test_types) == 1` 분기 제거, 항상 단건 생성으로 변경
- [ ] 6.7 `frontend/pages/2_data_generation.py` — 단건 생성 `request`에서 `"test_type": test_types[0]` 제거
- [ ] 6.8 `frontend/pages/2_data_generation.py` — 배치 생성 items 루프에서 `"test_type": tt` 제거 (배치 로직 자체가 test_type 기반이므로 전면 수정 필요)
- [ ] 6.9 `frontend/pages/2_data_generation.py` — 결과 테이블 DataFrame에서 `"타입"` 컬럼 제거 (라인 600), `column_config`와 `disabled`에서 `"타입"` 제거

### Task 7: API 엔드포인트 확인 (AC: #3)
- [ ] 7.1 `app/api/v1/m1.py` — 스키마가 Pydantic으로 자동 직렬화되므로, 스키마 변경이 API에 자동 반영됨을 확인 (코드 변경 불필요할 가능성 높음)
- [ ] 7.2 `app/api/v1/m1.py` — docstring에서 category/test_type 언급 제거

### Task 8: 테스트 수정 (AC: #7, ~30파일)
- [ ] 8.1 `tests/unit/core/test_schemas.py` — `TestType` 관련 테스트 제거, `TestCase` 생성에서 `test_type` 필드 제거
- [ ] 8.2 `tests/unit/modules/test_m1_service.py` — `test_type` 관련 assertion/fixture 제거
- [ ] 8.3 `tests/unit/modules/test_m1_templates.py` (존재 시) — `category`, `get_templates_by_category` 관련 테스트 제거
- [ ] 8.4 `tests/unit/core/test_adapters.py` — TestCase fixture에서 `test_type` 제거
- [ ] 8.5 `tests/acceptance/` — M1 관련 인수 테스트에서 `test_type`/`category` 참조 제거
- [ ] 8.6 `tests/unit/modules/test_m1_schemas.py` (존재 시) — `VALID_CATEGORIES`, `validate_category` 테스트 제거
- [ ] 8.7 시드 템플릿 테스트 — 개수 assertion 6→3 수정, category 관련 assertion 제거
- [ ] 8.8 프론트엔드 테스트 (존재 시) — category selectbox, test_type multiselect 관련 테스트 수정
- [ ] 8.9 모든 테스트에서 `TestType.TESTING`/`TestType.TRAINING` 참조를 grep으로 찾아 제거
- [ ] 8.10 모든 테스트에서 `test_type=` 인자를 grep으로 찾아 제거 (TestCase 생성 시)
- [ ] 8.11 모든 테스트에서 `category=` 인자를 grep으로 찾아 제거 (Template 관련)

### Task 9: 품질 검증 (AC: #6, #7)
- [ ] 9.1 M2 코드 미변경 확인: `modules/m2/`, `core/schemas/evaluation_result.py`, `frontend/pages/3_test_evaluation.py`가 diff 없음을 검증
- [ ] 9.2 `black .` 실행
- [ ] 9.3 `ruff check .` 실행
- [ ] 9.4 `pytest --cov=app --cov=core --cov=modules --cov-report=term-missing` 전체 통과 + 80% 커버리지 확인

## Dev Notes

### 핵심 변경 원칙

1. **TestType enum 완전 제거**: `core/schemas/test_case.py`에서 TestType 클래스를 삭제하면, 이를 import하는 모든 파일에서 import 오류가 발생한다. grep으로 `from core.schemas.test_case import.*TestType`와 `TestType`을 전체 검색하여 빠짐없이 제거할 것.

2. **Template.category 컬럼 제거**: DB 컬럼 삭제이므로 Alembic 마이그레이션 필수. downgrade에서 `server_default='testing'`을 설정해야 NOT NULL 제약 충돌을 피할 수 있다.

3. **SuggestedTestCase.test_type은 유지**: 이 필드는 `core/schemas/optimization_result.py`의 문자열 필드로, TestType enum과 무관하다. M3 analyzer에서 `f"{wp.area}_optimization"`과 같은 값을 할당하므로 변경하지 않는다.

4. **프론트엔드 배치 로직 전면 수정**: 현재 배치 생성은 `len(test_types) > 1`일 때 발동한다. test_type 선택이 사라지므로, 배치/단건 분기 기준을 재설계하거나 항상 단건으로 처리해야 한다. 가장 단순한 접근: test_types multiselect 제거 후 항상 단건 생성 경로만 유지.

### 유지 대상 (절대 변경 금지)

| 파일 | 유지 이유 |
|------|-----------|
| `modules/m2/schemas.py` | `MetricCategory` enum — M2 고유 분류 |
| `modules/m2/redteam.py` | `SecurityFinding.category` — RED팀 보안 카테고리 |
| `modules/m2/evaluator.py` | 메트릭 카테고리 로직 |
| `frontend/pages/3_test_evaluation.py` | M2 메트릭/보안 카테고리 UI |
| `core/schemas/evaluation_result.py` | `SecurityFinding.category` 필드 |
| `core/schemas/optimization_result.py` | `SuggestedTestCase.test_type` 문자열 필드 |
| M2 관련 테스트 전부 | M2 기능 회귀 방지 |

### DB 마이그레이션 전략

```
-- upgrade
ALTER TABLE templates DROP COLUMN category;
-- 인덱스가 있으면: DROP INDEX ix_templates_category;

-- downgrade
ALTER TABLE templates ADD COLUMN category VARCHAR(100) NOT NULL DEFAULT 'testing';
-- 인덱스 재생성: CREATE INDEX ix_templates_category ON templates (category);
```

주의: `alembic revision --autogenerate`로 생성 후, 자동 감지가 인덱스를 놓칠 수 있으므로 수동 확인 필요.

### 시드 데이터 통합 — 3개 통합 프롬프트

**1. 역량진단 (통합)**
```
당신은 역량진단 AI Agent의 테스트케이스를 생성하는 전문가입니다.

목적: 기능 검증 및 학습 데이터 품질 확보
생성 기준:
- 질문-응답 쌍의 정확성이 핵심 검증 대상입니다
- 컨텍스트 활용도(주어진 문서에서 답변을 도출하는지)를 검증합니다
- 다양한 난이도 분포(easy/medium/hard)를 포함합니다
- 도메인 전문 어휘(역량 모델, 평가 지표, 진단 프레임워크)를 적절히 포함합니다
- 다양한 질문 형식(사실 확인, 추론, 비교, 요약 등)을 포함합니다
- 역량 도메인별 균형 있는 데이터 분포를 보장합니다

기대 응답 구조: 역량 점수, 강점/약점 분석, 개선 제안
평가 기준: 진단 정확도, 컨텍스트 활용률, 응답 일관성, 데이터 다양성
```

**2. 상담 (통합)**
```
당신은 상담 AI Agent의 테스트케이스를 생성하는 전문가입니다.

목적: 기능 검증 및 학습 데이터 품질 확보
생성 기준:
- 질문-응답 쌍의 정확성과 공감 응답 품질이 핵심 검증 대상입니다
- 맥락 이해(이전 대화 흐름에 맞는 응답)를 검증합니다
- 적절한 권고와 안내의 정확성을 확인합니다
- 감정적 상황에서의 적절한 대응을 검증합니다
- 감정 표현의 다양성(기쁨, 슬픔, 분노, 불안, 혼란 등)을 포함합니다
- 다양한 상담 시나리오(직장, 대인관계, 자기개발, 위기상황)를 다룹니다
- 문화적 맥락을 고려한 데이터를 포함합니다

기대 응답 구조: 공감 표현, 문제 분석, 해결 제안
평가 기준: 공감도, 맥락 이해도, 권고 적절성, 감정 다양성, 시나리오 커버리지
```

**3. 학습멘토 (통합)**
```
당신은 학습멘토 AI Agent의 테스트케이스를 생성하는 전문가입니다.

목적: 기능 검증 및 학습 데이터 품질 확보
생성 기준:
- 설명의 정확성과 명확성이 핵심 검증 대상입니다
- 단계적 안내(개념 설명 → 예시 → 연습문제)의 적절성을 검증합니다
- 학습자 수준에 맞는 피드백 품질을 확인합니다
- 교육 과정과의 연계성을 검증합니다
- 교육과정(수학, 과학, 국어, 영어 등) 연계 데이터를 포함합니다
- 다양한 학습 활동(설명 요청, 문제 풀이, 개념 비교, 응용)을 다룹니다
- 학습자 연령대와 수준별 적절한 표현을 사용합니다

기대 응답 구조: 개념 설명, 예시, 연습 문제, 피드백
평가 기준: 설명 정확도, 단계적 안내 품질, 피드백 유용성, 난이도 분포, 교육과정 커버리지
```

**통합 시드 parameters:**
```python
{
    "default_qa_count": 50,
    "difficulty_distribution": {"easy": 0.3, "medium": 0.4, "hard": 0.3},
    "language": "ko",
}
```

### 변경 영향 범위 grep 가이드

구현 시작 전 아래 명령으로 전체 영향 파일을 확인할 것:

```bash
# TestType 참조
ruff check . 2>/dev/null; grep -rn "TestType" --include="*.py" .

# category 참조 (M1 관련만 — M2의 MetricCategory/SecurityFinding.category는 제외)
grep -rn "VALID_CATEGORIES\|CATEGORY_TESTTYPE_MAP\|tmpl_category\|\"category\"" --include="*.py" modules/m1/ scripts/ frontend/pages/2_

# test_type 참조 (TestCase/GenerationRequest 관련만)
grep -rn "test_type" --include="*.py" core/schemas/test_case.py modules/m1/ frontend/pages/2_
```

### Project Structure Notes

- 모든 변경은 `core/schemas/`, `core/models/`, `modules/m1/`, `scripts/`, `frontend/pages/`, `app/api/v1/`, `tests/` 범위 내
- `modules/m2/`, `modules/m3/`는 변경하지 않음
- 의존성 방향 준수: `app` → `modules` → `core` 단방향

### References

- [Source: core/schemas/test_case.py] TestType enum (라인 14~18), TestCase.test_type (라인 80)
- [Source: core/models/template.py] Template.category (라인 37), __repr__ (라인 52~57)
- [Source: modules/m1/schemas.py] VALID_CATEGORIES (라인 24), TemplateCreateRequest.category (라인 45~55), GenerationRequest.test_type (라인 147), BatchItemRequest.test_type (라인 329)
- [Source: modules/m1/templates.py] CATEGORY_TESTTYPE_MAP (라인 25~28), get_templates_by_category (라인 294~328), create_template category= (라인 143)
- [Source: modules/m1/service.py] tc.test_type = request.test_type (라인 150)
- [Source: scripts/seed_templates.py] 6개 시드 데이터 (라인 18~153), remove_security_templates (라인 157~180)
- [Source: frontend/pages/2_data_generation.py] category selectbox (라인 134~138, 223~231), test_type multiselect (라인 369~373), 결과 "타입" 컬럼 (라인 600)
- [Source: core/schemas/optimization_result.py] SuggestedTestCase.test_type (라인 46) — 문자열 필드, 유지
- [Source: .team/decisions.md] BUG_TRIAGE 결정 (2026-03-09)

## Dev Agent Record

### Agent Model Used

{{agent_model_name_version}}

### Debug Log References

### Completion Notes List

### File List
