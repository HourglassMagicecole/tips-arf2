# 코드 리뷰 요청 패키지 — Story 2.2 v1

## 변경 요약
Agent 유형별 프롬프트 템플릿 관리 기능 구현. Template ORM 모델, Alembic 마이그레이션,
TemplateService (목록/단건/카테고리별 조회), REST API 엔드포인트, 시드 데이터 스크립트를 제공한다.

## AC 범위 (AI-P1)
이 Story의 AC는 다음 6건이며, 코드 리뷰는 이 범위 내에서만 판단해야 한다:
- **AC-1**: templates 테이블 Alembic 마이그레이션 (id, name, agent_type, category, prompt_template, parameters JSON, is_default, created_at, updated_at)
- **AC-2**: Template ORM 모델 (SQLAlchemy 2.0, Base + TimestampMixin, 인덱스)
- **AC-3**: 기본 시드 데이터 — 3개 Agent 유형(역량진단/상담/학습멘토) × 3개 카테고리(Testing/Training/Security) = 9개 템플릿
- **AC-4**: TemplateService — list_templates(agent_type 필터), get_template(id), get_templates_by_category(category)
- **AC-5**: REST API — GET /api/v1/m1/templates (agent_type 쿼리 파라미터), GET /api/v1/m1/templates/{template_id}
- **AC-6**: TestType enum ↔ category 매핑 — Testing/Training/Security 연동

AC 범위 밖의 사항(예: 커스텀 CRUD, 배치 생성, 템플릿 렌더링)은 후속 Story(2.3~2.8)에서 다루므로 이 리뷰에서 제외한다.

## 변경 파일 목록
| 파일 | 변경 유형 | 설명 |
|------|-----------|------|
| `core/models/template.py` | 신규 | Template ORM 모델 (Base + TimestampMixin, 7 컬럼, __init__ override) |
| `alembic/versions/003_create_templates_table.py` | 신규 | Alembic 마이그레이션 (templates 테이블, agent_type/category 인덱스) |
| `modules/m1/schemas.py` | 신규 | TemplateResponse, TemplateListResponse (Pydantic v2, from_attributes=True) |
| `modules/m1/templates.py` | 신규 | TemplateService (list_templates, get_template, get_templates_by_category) |
| `scripts/seed_templates.py` | 신규 | 시드 데이터 스크립트 (9개 기본 템플릿 생성) |
| `scripts/__init__.py` | 신규 | Package init |
| `core/models/__init__.py` | 수정 | Template re-export 추가 |
| `alembic/env.py` | 수정 | Template import 추가 (autogenerate 감지용) |
| `app/api/v1/m1.py` | 수정 | Stub → 실제 라우터 교체 (GET /templates, GET /templates/{id}) |
| `app/api/router.py` | 수정 | m1 라우터 include 활성화 |
| `modules/m1/__init__.py` | 수정 | TemplateService re-export 추가 |

### 테스트 파일
| 파일 | 변경 유형 | 설명 |
|------|-----------|------|
| `tests/acceptance/test_story_2_2_model_migration.py` | 신규 | AC-1, AC-2 인수 테스트 (39건) |
| `tests/acceptance/test_story_2_2_service.py` | 신규 | AC-4, AC-6 인수 테스트 (31건) |
| `tests/acceptance/test_story_2_2_api_seed.py` | 신규 | AC-3, AC-5 인수 테스트 (25건) |
| `tests/acceptance/test_story_2_2_di_wiring.py` | 신규 | DI 배선 검증 (17건) |
| `tests/unit/core/test_template_model.py` | 신규 | Template ORM 단위 테스트 (15건) |
| `tests/unit/modules/test_m1_schemas.py` | 신규 | TemplateResponse 스키마 단위 테스트 (7건) |
| `tests/unit/modules/test_m1_templates.py` | 신규 | TemplateService 단위 테스트 (13건) |
| `tests/unit/app/test_m1_api.py` | 신규 | API 엔드포인트 단위 테스트 (11건) |
| `tests/unit/scripts/test_seed_templates.py` | 신규 | Seed 스크립트 단위 테스트 (15건) |

## 품질 검사 결과
- lint: PASS (`ruff check .` All checks passed)
- test: PASS (1437 passed, 인수 112/112, 커버리지 96.97%)
- 리그레션: 없음 (2 failed는 기존 Story 1.1 Docker 관련, Story 2.2 무관)

## TEA 테스트 품질 검토 결과
- 점수: 91/100 (A), Approve with Comments
- 차원별: Determinism 95, Isolation 93, Maintainability 84, Performance 90
- AC 매핑: 6/6 Complete + DI 배선 17건
- Critical 이슈: 없음
- P2-P3 권장: TestClient 헬퍼 중복(conftest 공유 가능), 마이그레이션 파일 반복 읽기 최적화

## 리뷰 검증 포인트
- [ ] **어댑터 패턴 준수 (AI-C2 — 최우선)**: 이 Story는 외부 라이브러리 어댑터를 포함하지 않지만, 기존 어댑터 패턴과의 일관성을 확인. 외부 import가 `core/adapters/`에서만 발생하는가
- [ ] 내부 스키마 사용: TemplateResponse가 Pydantic v2 from_attributes=True로 ORM→스키마 변환하는가
- [ ] 에러 처리 계층: TemplateService의 예외가 DataGenerationError(ARFBaseError 하위)로 변환되는가
- [ ] 테스트 커버리지: 80% 이상이고 TDD로 작성되었는가
- [ ] 의존성 방향: app → modules → core 단방향만 사용되는가
- [ ] DI 배선: API 엔드포인트가 get_db_session을 통해 TemplateService를 사용하는가
- [ ] Mock 정책: AsyncSession(외부 DB)만 Mock. Template, TemplateResponse, TestType 등 내부 모듈은 실제 객체
- [ ] APIResponse 패턴: 모든 엔드포인트가 APIResponse[T] 래핑을 사용하는가
- [ ] Alembic 마이그레이션: upgrade/downgrade가 쌍으로 정의되고 인덱스가 올바른가

## 참조 문서 (반드시 읽고 정합성 검증에 활용할 것)
- 구현 규칙: `_bmad-output/project-context.md`
- 아키텍처: `_bmad-output/planning-artifacts/architecture.md`
- 스토리 파일: `_bmad-output/implementation-artifacts/2-2-agent-templates.md`
- Epic/Story AC: `_bmad-output/planning-artifacts/epics.md` (Story 2.2 섹션)

## 리뷰 결과 형식
Approved 또는 Changes Requested + 이슈 목록 (심각도: H/M/L):
- 이슈 N (심각도): [파일:라인] [설명]
