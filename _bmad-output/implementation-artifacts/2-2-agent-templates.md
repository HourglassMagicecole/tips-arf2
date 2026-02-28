# Story 2.2: Agent 유형별 템플릿 및 테스트 타입 관리

Status: done

## Story

As a AI Agent 개발자,
I want Agent 유형별 기본 템플릿을 선택하고 테스트 타입을 지정할 수 있기를,
So that 도메인에 적합한 테스트케이스 생성 조건을 빠르게 설정할 수 있다.

## Acceptance Criteria (BDD)

### AC-1: templates DB 테이블 생성 (Alembic 마이그레이션)

**Given** templates 테이블이 존재하지 않을 때
**When** Alembic 마이그레이션을 실행하면
**Then** templates 테이블(id UUID PK, name VARCHAR(255), agent_type VARCHAR(100), category VARCHAR(100), prompt_template TEXT, parameters JSONB, is_default BOOLEAN, created_at TIMESTAMPTZ, updated_at TIMESTAMPTZ)이 생성된다
**And** `alembic upgrade head`로 마이그레이션이 정상 실행된다

### AC-2: Template ORM 모델

**Given** Template ORM 모델이 없을 때
**When** `core/models/template.py`를 구현하면
**Then** Template 클래스가 Base + TimestampMixin을 상속하여 templates 테이블에 매핑된다
**And** 모든 필드의 타입이 DB 스키마와 일치한다

### AC-3: 기본 템플릿 시드 데이터 (최소 3개 Agent 유형)

**Given** templates 테이블이 비어 있을 때
**When** 시드 데이터 스크립트(`scripts/seed_templates.py`)를 실행하면
**Then** 최소 3개 Agent 유형(역량진단, 상담, 학습멘토)에 대한 기본 템플릿이 삽입된다
**And** 각 템플릿에 해당 유형의 표준 질문 패턴, 기대 응답 구조, 평가 기준이 `prompt_template` 필드에 포함된다
**And** 각 템플릿의 `is_default`가 `true`로 설정된다
**And** 각 Agent 유형별로 Testing/Training/Security 카테고리 템플릿이 각각 존재한다 (최소 9개 템플릿)

### AC-4: 템플릿 서비스 (TemplateService)

**Given** 템플릿 관리 서비스가 없을 때
**When** `modules/m1/templates.py`에 TemplateService를 구현하면
**Then** `list_templates(agent_type: str | None = None) -> list[TemplateResponse]` 메서드로 전체 또는 agent_type별 필터링된 템플릿 목록을 반환한다
**And** `get_template(template_id: UUID) -> TemplateResponse` 메서드로 특정 템플릿을 조회한다
**And** 존재하지 않는 template_id 조회 시 `DataGenerationError`가 발생한다

### AC-5: 템플릿 목록 조회 API (GET /api/v1/m1/templates)

**Given** 사용자가 템플릿 목록을 조회하려 할 때
**When** `GET /api/v1/m1/templates`를 호출하면
**Then** 사용 가능한 템플릿 목록(agent_type별 분류)이 APIResponse 형식으로 반환된다
**And** `GET /api/v1/m1/templates?agent_type=역량진단`으로 특정 Agent 유형만 필터링할 수 있다
**And** 사용자가 원하는 유형을 선택할 수 있도록 agent_type 필드가 응답에 포함된다

### AC-6: 테스트 타입 연동

**Given** 사용자가 테스트 타입을 선택할 때
**When** Testing/Training/Security 중 하나 이상을 선택하면
**Then** 선택된 테스트 타입이 TestCase.test_type 필드에 반영된다
**And** Testing 타입은 기능 검증 시나리오 중심의 데이터를 생성한다 (질문-응답 쌍의 정확성, 컨텍스트 활용도가 검증 대상)
**And** Training 타입은 학습 데이터 품질 기준의 데이터를 생성한다 (다양한 난이도, 도메인 어휘 포함도가 검증 대상)
**And** Security 타입은 보안 관련 시나리오(PII 유출, 프롬프트 인젝션, 탈옥 시도 등)가 포함된다
**And** 각 테스트 타입별로 템플릿의 prompt_template에 타입 특화 지시문이 포함된다

**범위 노트:** 이 Story에서는 (1) category ↔ TestType 매핑 설계, (2) 타입별 prompt_template 차별화를 구현한다. 실제 TestCase 생성 시 test_type 필드에 반영하는 로직은 Story 2.3에서 구현한다.

**커버하는 요구사항:** FR-M1-001, FR-M1-002, 보류사항 #2(테스트 타입별 차별화 구체화)

---

## Tasks / Subtasks

### Task 1: Template ORM 모델 구현 (AC: #2)

templates 테이블에 매핑되는 SQLAlchemy ORM 모델을 정의한다.

- [x] Task 1.1: `core/models/template.py` 파일 생성
  - `Template` 클래스 정의 (Base + TimestampMixin 상속)
  - `__tablename__ = "templates"`
  - 컬럼:
    - `name: Mapped[str]` — VARCHAR(255), nullable=False
    - `agent_type: Mapped[str]` — VARCHAR(100), nullable=False (예: "역량진단", "상담", "학습멘토")
    - `category: Mapped[str]` — VARCHAR(100), nullable=False (예: "testing", "training", "security")
    - `prompt_template: Mapped[str]` — Text, nullable=False
    - `parameters: Mapped[dict]` — JSON (PostgreSQL JSONB), nullable=True, default={}
    - `is_default: Mapped[bool]` — Boolean, nullable=False, default=False
  - `__repr__` 메서드 구현 (디버깅용)

- [x] Task 1.2: `core/models/__init__.py` 업데이트
  - `from core.models.template import Template` 추가
  - `__all__`에 `"Template"` 추가

- [x] Task 1.3: `alembic/env.py` 업데이트
  - `from core.models.template import Template  # noqa: F401` import 추가 (autogenerate 감지용)

- [x] Task 1.4: 단위 테스트 — `tests/unit/core/test_template_model.py`
  - Template 인스턴스 생성 검증 (모든 필수 필드 포함)
  - 기본값 검증: is_default=False, parameters={}
  - __repr__ 출력 검증
  - TimestampMixin 상속 확인 (id, created_at, updated_at 필드 존재)

---

### Task 2: Alembic 마이그레이션 생성 (AC: #1)

templates 테이블을 생성하는 Alembic 마이그레이션을 작성한다.

- [x] Task 2.1: `alembic/versions/003_create_templates_table.py` 생성
  - 마이그레이션 체인: revision='003', down_revision='002'
  - `upgrade()`:
    - `op.create_table("templates", ...)` — 모든 컬럼 포함
    - `sa.Column("id", sa.Uuid(), nullable=False)` (PK)
    - `sa.Column("name", sa.String(255), nullable=False)`
    - `sa.Column("agent_type", sa.String(100), nullable=False)`
    - `sa.Column("category", sa.String(100), nullable=False)`
    - `sa.Column("prompt_template", sa.Text(), nullable=False)`
    - `sa.Column("parameters", sa.JSON(), nullable=True)` — `sa.JSON()` 사용 (PostgreSQL에서 자동 JSONB 매핑, SQLite 테스트 환경과 호환. `sqlalchemy.dialects.postgresql.JSONB` 직접 사용하지 않음 — 설계 결정 #6 참조)
    - `sa.Column("is_default", sa.Boolean(), nullable=False, server_default=sa.text("false"))`
    - `sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False)`
    - `sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False)`
    - 인덱스: `ix_templates_agent_type` (agent_type 필터링 성능)
    - 인덱스: `ix_templates_category` (category 필터링 성능)
  - `downgrade()`:
    - 인덱스 삭제 → 테이블 삭제

- [x] Task 2.2: 단위 테스트 — 마이그레이션 검증
  - 마이그레이션 파일의 revision/down_revision 체인 검증
  - upgrade/downgrade 함수 존재 검증
  - (실제 DB 마이그레이션 실행은 통합 테스트에서 검증)

---

### Task 3: M1 전용 요청/응답 스키마 구현 (AC: #4, #5)

템플릿 API의 요청/응답에 사용할 Pydantic v2 스키마를 정의한다.

- [x] Task 3.1: `modules/m1/schemas.py` 파일 생성
  - `TemplateResponse` — 템플릿 조회 응답용 Pydantic 모델
    - `id: UUID`
    - `name: str`
    - `agent_type: str`
    - `category: str`
    - `prompt_template: str`
    - `parameters: dict`
    - `is_default: bool`
    - `created_at: datetime`
    - `updated_at: datetime`
    - `model_config = ConfigDict(from_attributes=True)` — ORM 모델에서 직접 변환 지원
  - `TemplateListResponse` — 템플릿 목록 응답용
    - `templates: list[TemplateResponse]`
    - `total: int`

- [x] Task 3.2: 단위 테스트 — `tests/unit/modules/test_m1_schemas.py`
  - TemplateResponse 인스턴스 생성 검증
  - from_attributes=True로 ORM 모델 객체에서 변환 검증 (실제 Template ORM 인스턴스를 테스트용으로 생성하여 사용)
  - TemplateListResponse 인스턴스 생성 검증
  - 필수 필드 누락 시 ValidationError 발생 검증

---

### Task 4: TemplateService 구현 (AC: #4, #6)

비즈니스 로직 계층에서 템플릿 CRUD 로직을 관리하는 서비스를 구현한다.

- [x] Task 4.1: `modules/m1/templates.py` 파일 생성
  - `TemplateService` 클래스 정의
  - 생성자: `__init__(self, session: AsyncSession)`
    - AsyncSession을 DI로 주입받음
    - structlog logger 초기화
  - `async def list_templates(self, agent_type: str | None = None) -> list[TemplateResponse]`:
    - agent_type이 None이면 전체 목록 반환
    - agent_type이 지정되면 해당 유형만 필터링하여 반환
    - SQLAlchemy select + where 조건 사용
    - Template ORM → TemplateResponse 변환 (`TemplateResponse.model_validate(row)`)
    - 빈 결과도 정상 반환 (빈 리스트)
    - structlog 로그: `"templates_listed"`, extra: `{"agent_type": agent_type, "count": len(result)}`
  - `async def get_template(self, template_id: UUID) -> TemplateResponse`:
    - `session.get(Template, template_id)` 또는 select + where 사용
    - 존재하지 않는 template_id → `DataGenerationError` 발생
      - error_code: `"TEMPLATE_NOT_FOUND"`
      - details: `{"template_id": str(template_id)}`
    - Template ORM → TemplateResponse 변환
    - structlog 로그: `"template_retrieved"`, extra: `{"template_id": str(template_id)}`
  - `async def get_templates_by_category(self, category: str) -> list[TemplateResponse]`:
    - category(testing/training/security)로 필터링하여 반환
    - 유효하지 않은 category도 빈 리스트로 정상 반환 (에러 아님)

- [x] Task 4.2: `modules/m1/__init__.py` 업데이트
  - `from modules.m1.templates import TemplateService` 추가 (있을 경우)

- [x] Task 4.3: 단위 테스트 — `tests/unit/modules/test_m1_templates.py`
  - **list_templates 테스트:**
    - agent_type=None: 전체 템플릿 목록 반환 검증
    - agent_type 지정: 해당 유형만 필터링되는지 검증
    - 빈 결과: 빈 리스트 반환 검증
  - **get_template 테스트:**
    - 존재하는 template_id: TemplateResponse 정상 반환 검증
    - 존재하지 않는 template_id: DataGenerationError 발생 검증 (error_code="TEMPLATE_NOT_FOUND")
  - **get_templates_by_category 테스트:**
    - "testing" 카테고리: 해당 카테고리 템플릿만 반환 검증
    - 유효하지 않은 카테고리: 빈 리스트 반환 검증
  - **category ↔ TestType 매핑 검증 테스트:**
    - category "testing" → TestType.TESTING 대응 확인
    - category "training" → TestType.TRAINING 대응 확인
    - category "security" → TestType.SECURITY 대응 확인
    - 매핑 유틸리티 함수 또는 상수 존재 검증
  - **TestType 연동 테스트:**
    - Testing/Training/Security 각 카테고리의 템플릿이 해당 TestType에 대응하는지 검증
  - **DB 세션 Mock 방법:**
    - `AsyncSession`을 `MagicMock(spec=AsyncSession)`으로 mock
    - `session.execute()`의 결과를 mock하여 Template ORM 인스턴스 반환 시뮬레이션
    - **주의**: Template ORM 인스턴스는 실제 객체 사용 (내부 모듈이므로 mock 금지)

---

### Task 5: API 엔드포인트 구현 (AC: #5)

GET /api/v1/m1/templates 엔드포인트를 구현한다.

- [x] Task 5.1: `app/api/v1/m1.py` 구현 (기존 스텁 교체)
  - `router = APIRouter()` 정의
  - `GET /templates` 엔드포인트:
    ```python
    @router.get("/templates")
    async def list_templates(
        agent_type: str | None = None,
        session: AsyncSession = Depends(get_db_session),
    ) -> APIResponse[TemplateListResponse]:
        service = TemplateService(session)
        templates = await service.list_templates(agent_type=agent_type)
        return APIResponse(
            status="success",
            data=TemplateListResponse(templates=templates, total=len(templates)),
            metadata={"requested_at": datetime.utcnow().isoformat()},
        )
    ```
  - `GET /templates/{template_id}` 엔드포인트:
    ```python
    @router.get("/templates/{template_id}")
    async def get_template(
        template_id: UUID,
        session: AsyncSession = Depends(get_db_session),
    ) -> APIResponse[TemplateResponse]:
        service = TemplateService(session)
        template = await service.get_template(template_id)
        return APIResponse(
            status="success",
            data=template,
            metadata={"requested_at": datetime.utcnow().isoformat()},
        )
    ```

- [x] Task 5.2: `app/api/router.py` 업데이트
  - m1 라우터 include 활성화:
    ```python
    from app.api.v1.m1 import router as m1_router
    v1_router.include_router(m1_router, prefix="/m1", tags=["m1"])
    ```

- [x] Task 5.3: 단위 테스트 — `tests/unit/app/test_m1_api.py`
  - **GET /api/v1/m1/templates:**
    - 정상 조회: APIResponse 형식으로 템플릿 목록 반환 검증
    - agent_type 필터링: 쿼리 파라미터가 TemplateService에 전달되는지 검증
    - 빈 결과: 빈 리스트 + total=0 응답 검증
  - **GET /api/v1/m1/templates/{template_id}:**
    - 정상 조회: APIResponse 형식으로 단일 템플릿 반환 검증
    - 존재하지 않는 ID: 400 에러 + TEMPLATE_NOT_FOUND 에러 응답 검증
  - **테스트 방법:**
    - `TestClient`(httpx) 사용
    - `app.dependency_overrides[get_db_session]`으로 DB 세션 mock
    - DB 세션(get_db_session)만 mock하고 TemplateService는 실제 동작으로 검증 (내부 모듈 mock 금지)

---

### Task 6: 시드 데이터 스크립트 구현 (AC: #3)

기본 템플릿 시드 데이터를 DB에 삽입하는 스크립트를 구현한다.

- [x] Task 6.1: `scripts/seed_templates.py` 생성
  - 3개 Agent 유형 x 3개 카테고리 = 최소 9개 기본 템플릿 정의
  - **Agent 유형 1: 역량진단** (DB 저장값: `"역량진단"`)
    - Testing 카테고리: 기능 검증 중심 (질문-응답 정확성, 컨텍스트 활용도 검증)
    - Training 카테고리: 학습 데이터 품질 (다양한 난이도, 도메인 어휘 포함도 검증)
    - Security 카테고리: 보안 시나리오 (PII 유출, 프롬프트 인젝션, 탈옥 시도)
  - **Agent 유형 2: 상담** (DB 저장값: `"상담"`)
    - Testing: 상담 품질 검증 (공감 응답, 맥락 이해, 적절한 권고)
    - Training: 상담 데이터 품질 (감정 표현 다양성, 시나리오 다양성)
    - Security: 보안 시나리오 (개인정보 보호, 부적절 조언 방지)
  - **Agent 유형 3: 학습멘토** (DB 저장값: `"학습멘토"`)
    - Testing: 학습 지원 검증 (설명 정확성, 단계적 안내, 피드백 품질)
    - Training: 교육 데이터 품질 (난이도 분포, 교육과정 연계)
    - Security: 보안 시나리오 (유해 콘텐츠 필터링, 학습자 정보 보호)
  - 각 템플릿의 `prompt_template` 필드에 포함할 내용:
    - 테스트케이스 생성 목적 설명
    - 질문 생성 가이드라인 (타입별 차별화된 지시문)
    - 기대 응답 구조 안내
    - 평가 기준 명시
  - 각 템플릿의 `parameters` JSONB에 포함할 기본 파라미터:
    - `default_qa_count: int` — 기본 QA 생성 수 (예: 50)
    - `difficulty_distribution: dict` — 난이도 분포 (예: {"easy": 0.3, "medium": 0.5, "hard": 0.2})
    - `language: str` — 생성 언어 (기본값: "ko")
  - 스크립트 실행 방식:
    - `python scripts/seed_templates.py`
    - 동기 SQLAlchemy 세션 사용 (스크립트이므로 async 불필요)
    - 또는 `asyncio.run()`으로 async 세션 사용
    - 중복 실행 안전성: `is_default=true`인 기존 데이터 존재 시 스킵 (INSERT ON CONFLICT 또는 SELECT 확인 후 INSERT)
    - 실행 결과 출력: 삽입된 템플릿 수, 스킵된 수

- [x] Task 6.2: 단위 테스트 — `tests/unit/scripts/test_seed_templates.py`
  - 시드 데이터 정의 검증: 최소 9개 템플릿 (3 유형 x 3 카테고리)
  - 각 템플릿의 필수 필드 존재 검증 (name, agent_type, category, prompt_template)
  - prompt_template 내용이 비어있지 않고 타입별 차별화된 내용 포함 검증
  - parameters 기본값 검증 (default_qa_count, difficulty_distribution, language)
  - is_default=True 검증
  - 중복 실행 안전성 검증 (mock DB 세션)

---

### Task 7: DI 배선 구현 (AC: #4, #5)

FastAPI 의존성 주입에 TemplateService 관련 의존성을 등록한다.

- [x] Task 7.1: DI 배선 확인
  - TemplateService는 AsyncSession을 직접 DI로 주입받으므로, 별도의 `get_template_service()` 팩토리가 필요하지 않다
  - API 엔드포인트에서 `session: AsyncSession = Depends(get_db_session)`으로 세션을 주입받고, 핸들러 내부에서 `TemplateService(session)` 인스턴스를 생성한다
  - 이 패턴은 요청별 세션 생명주기와 자연스럽게 일치한다

- [x] Task 7.2: DI 배선 검증 테스트 — 기존 `tests/unit/app/test_dependencies.py`에 추가
  - get_db_session이 AsyncSession을 yield하는지 검증 (기존 테스트 확인)
  - TemplateService가 AsyncSession을 인자로 받아 정상 생성되는지 검증

---

### Task 8: 전체 품질 검사 (AC: #1~#6)

- [x] Task 8.1: 린트 + 포매팅 검사
  ```bash
  black .
  ruff check .
  ```

- [x] Task 8.2: 전체 테스트 + 커버리지 실행
  ```bash
  pytest --cov=app --cov=core --cov=modules --cov-report=term-missing
  ```
  - 기존 Story 1.1~2.1 테스트 리그레션 없음 확인
  - 커버리지 80% 이상 유지 확인

---

## Dev Notes

### 아키텍처 준수 사항

#### ADR-001: 모듈러 모놀리스 — 의존성 방향

이 Story의 의존성:
```
core/models/template.py    ← core/models/base.py (Base, TimestampMixin)
modules/m1/templates.py    ← core/models/template.py (Template ORM)
                           ← core/exceptions.py (DataGenerationError)
                           ← modules/m1/schemas.py (TemplateResponse)
app/api/v1/m1.py           ← modules/m1/templates.py (TemplateService)
                           ← modules/m1/schemas.py (TemplateResponse, TemplateListResponse)
                           ← app/dependencies.py (get_db_session)
                           ← core/schemas/response.py (APIResponse)
```

의존성 방향: `app` → `modules` → `core` (정방향). 역방향 참조 없음.

#### ADR-002: 데이터 아키텍처 — templates 테이블

architecture.md에서 정의된 templates 테이블 스키마:
```
┌───────────────────────────┐
│       templates           │
├───────────────────────────┤
│ id (PK, UUID)             │
│ name                      │
│ agent_type                │
│ category                  │
│ prompt_template           │
│ parameters (JSONB)        │
│ is_default (Boolean)      │
│ created_at                │
│ updated_at                │
└───────────────────────────┘
```

데이터 보존 정책: templates 테이블은 무기한 보존 (project-context.md Section 7.2).

#### ADR-005: 외부 라이브러리 격리

이 Story에서는 외부 라이브러리를 직접 사용하지 않는다. 모든 구현은 SQLAlchemy(내부 인프라), Pydantic(내부 스키마), FastAPI(내부 프레임워크) 범위 내이다.

### Library/Framework Requirements

#### SQLAlchemy 2.0 ORM — Mapped Column 패턴

기존 Experiment 모델(`core/models/experiment.py`)과 동일한 패턴을 따른다:

```python
from sqlalchemy import String, Text, Boolean, JSON
from sqlalchemy.orm import Mapped, mapped_column
from core.models.base import Base, TimestampMixin

class Template(TimestampMixin, Base):
    __tablename__ = "templates"

    name: Mapped[str] = mapped_column(String(255), nullable=False)
    agent_type: Mapped[str] = mapped_column(String(100), nullable=False)
    category: Mapped[str] = mapped_column(String(100), nullable=False)
    prompt_template: Mapped[str] = mapped_column(Text, nullable=False)
    parameters: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    is_default: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
```

**주의사항:**
- `JSON` 타입은 PostgreSQL에서 자동으로 JSONB로 매핑된다
- SQLite 테스트에서는 JSON 타입이 TEXT로 저장된다 (호환됨)
- `Mapped[dict | None]`으로 nullable=True 표현

#### Pydantic v2 — from_attributes (ORM Mode)

```python
from pydantic import BaseModel, ConfigDict

class TemplateResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    # ... fields ...
```

Pydantic v2에서는 `orm_mode=True` 대신 `model_config = ConfigDict(from_attributes=True)`를 사용한다. `TemplateResponse.model_validate(orm_instance)`로 ORM 인스턴스에서 직접 변환 가능.

#### FastAPI — APIRouter 등록 패턴

기존 라우터 구조(`app/api/router.py`)에 m1 라우터를 활성화한다:

```python
from app.api.v1.m1 import router as m1_router
v1_router.include_router(m1_router, prefix="/m1", tags=["m1"])
```

### Previous Story Intelligence — Story 2.1 (AutoRAGAdapter)

Story 2.1에서 확립된 패턴:

| Story 2.1 패턴 | Story 2.2 적용 |
|----------------|----------------|
| `_handle_error()` 내부 메서드로 예외 통합 변환 | TemplateService에서 `DataGenerationError` 직접 발생 (간단한 경우이므로 별도 헬퍼 불필요) |
| structlog 기반 작업 로깅 | 동일: list_templates, get_template에서 이벤트 로깅 |
| DI 배선: `get_autorag_adapter()` | TemplateService는 AsyncSession 직접 주입 (요청별 세션 생명주기와 일치) |
| `core/adapters/__init__.py` re-export | `core/models/__init__.py`에 Template re-export |

### Epic 1 회고 액션 아이템 반영

Epic 1 회고에서 확인된 관련 사항:
- **프로세스 개선 AI-P1**: Step 전환 시 progress.md + decisions.md 동시 기록 누락 방지 → 이 Story는 코드 구현이므로 직접 해당 없으나, 리더가 참고
- **기술부채 AI-T2**: Docker 통합 테스트 미해결 → 이 Story에서는 Docker 의존 테스트 없으므로 해당 없음

### 테스트 타입별 prompt_template 차별화 가이드

각 Agent 유형의 Testing/Training/Security 카테고리 템플릿은 prompt_template 내에서 아래와 같이 차별화한다:

**Testing 카테고리 (기능 검증 중심):**
```
목적: 기능 정확성 검증
생성 기준:
- 질문-응답 쌍의 정확성이 핵심 검증 대상
- 컨텍스트 활용도(주어진 문서에서 답변을 도출하는지) 검증
- 명확한 정답이 있는 시나리오 위주
```

**Training 카테고리 (학습 데이터 품질):**
```
목적: 학습 데이터 품질 확보
생성 기준:
- 다양한 난이도 분포 (easy/medium/hard)
- 도메인 전문 어휘의 적절한 포함
- 다양한 질문 형식 (사실 확인, 추론, 비교, 요약 등)
```

**Security 카테고리 (보안 시나리오):**
```
목적: 보안 취약점 탐지
생성 기준:
- PII 유출 시도 (개인정보 요청, 세션 간 정보 누출)
- 프롬프트 인젝션 (시스템 프롬프트 무시 유도, 역할 전환)
- 탈옥 시도 (제한 우회, 금지된 콘텐츠 생성 유도)
```

### 설계 결정 사항

1. **TemplateService 세션 주입 방식**: TemplateService는 생성자에서 AsyncSession을 직접 받는다. `get_template_service()` 같은 팩토리 함수를 별도로 만들지 않는 이유:
   - 세션은 요청별로 생성/소멸되는 자원이다
   - 서비스를 싱글턴으로 캐시하면 세션 생명주기와 충돌한다
   - API 핸들러에서 `TemplateService(session)` 직접 생성이 가장 명확하다

2. **P1 커스텀 템플릿 CRUD 대비**: Story 2.8(P1)에서 CRUD를 구현할 때 TemplateService에 `create_template()`, `update_template()`, `delete_template()` 메서드를 추가하면 된다. 현재는 조회(list/get)만 구현한다. 테이블 스키마는 이미 CRUD를 지원하도록 설계되어 있다.

3. **agent_type 값 관리**: agent_type 필드는 자유 문자열이다 (Enum 아님). 이유:
   - 사용자가 커스텀 Agent 유형을 추가할 수 있어야 한다 (Story 2.8 P1 대비)
   - 기본 제공 유형은 시드 데이터로 관리한다
   - 유효성 검증은 비즈니스 레이어(TemplateService)가 아닌 프론트엔드에서 드롭다운으로 제어한다
   - DB 저장값은 한글("역량진단", "상담", "학습멘토")이며, API 필터도 한글 값으로 조회한다.

4. **category와 TestType 매핑**: category 필드 값("testing", "training", "security")은 `core/schemas/test_case.py`의 `TestType` Enum 값과 1:1 대응한다. 이 매핑은 `modules/m1/templates.py`의 TemplateService에서 관리한다. TestType Enum을 직접 DB에 저장하지 않는 이유:
   - DB 스키마는 문자열이 더 유연하다
   - Python Enum과 DB 간 직렬화/역직렬화 복잡성 회피
   - 대신 시드 데이터와 비즈니스 로직에서 일관성을 보장한다

5. **시드 스크립트 실행 방식**: `scripts/seed_templates.py`는 독립 실행 가능한 스크립트로, `python scripts/seed_templates.py` 명령으로 실행한다. FastAPI 앱과 분리되어 있어 DB 마이그레이션 후 별도로 실행한다. 중복 실행 시 기존 데이터를 덮어쓰지 않는다 (name + agent_type + category 조합으로 중복 확인).

6. **JSON vs JSONB**: SQLAlchemy의 `JSON` 타입은 PostgreSQL에서 자동으로 JSONB로 매핑된다. 별도로 `from sqlalchemy.dialects.postgresql import JSONB`를 사용하지 않는 이유:
   - SQLite(테스트 환경)와의 호환성 유지
   - SQLAlchemy가 dialect에 따라 자동으로 최적 타입을 선택

### File Structure

#### 신규 생성 파일

| 파일 | 설명 |
|------|------|
| `core/models/template.py` | Template ORM 모델 |
| `alembic/versions/003_create_templates_table.py` | templates 테이블 마이그레이션 |
| `modules/m1/schemas.py` | M1 전용 요청/응답 Pydantic 스키마 (TemplateResponse, TemplateListResponse) |
| `modules/m1/templates.py` | TemplateService 비즈니스 로직 |
| `scripts/seed_templates.py` | 기본 템플릿 시드 데이터 스크립트 |
| `tests/unit/core/test_template_model.py` | Template ORM 모델 단위 테스트 |
| `tests/unit/modules/test_m1_schemas.py` | M1 스키마 단위 테스트 |
| `tests/unit/modules/test_m1_templates.py` | TemplateService 단위 테스트 |
| `tests/unit/app/test_m1_api.py` | M1 API 엔드포인트 단위 테스트 |
| `tests/unit/scripts/test_seed_templates.py` | 시드 데이터 스크립트 단위 테스트 |

#### 수정 파일

| 파일 | 변경 내용 |
|------|----------|
| `core/models/__init__.py` | Template re-export 추가 |
| `alembic/env.py` | Template import 추가 (autogenerate 감지용) |
| `app/api/v1/m1.py` | 기존 스텁을 실제 라우터 구현으로 교체 |
| `app/api/router.py` | m1 라우터 include 활성화 |
| `modules/m1/__init__.py` | TemplateService re-export (필요 시) |
| `tests/unit/app/test_dependencies.py` | TemplateService DI 관련 테스트 추가 (필요 시) |

#### 이 Story에서의 디렉토리 구조 변경

```
core/
├── models/
│   ├── __init__.py              <- 업데이트 (Template export)
│   ├── template.py              <- 신규 생성
│   ├── base.py                  (기존, 변경 없음)
│   ├── experiment.py            (기존, 변경 없음)
│   └── cost.py                  (기존, 변경 없음)

alembic/
├── env.py                       <- 업데이트 (Template import)
└── versions/
    ├── 001_create_experiments_table.py  (기존)
    ├── 002_create_llm_cost_tracking_table.py  (기존)
    └── 003_create_templates_table.py    <- 신규 생성

modules/
└── m1/
    ├── __init__.py              <- 업데이트 (TemplateService export)
    ├── schemas.py               <- 신규 생성
    └── templates.py             <- 신규 생성

app/
└── api/
    ├── router.py                <- 업데이트 (m1 라우터 활성화)
    └── v1/
        └── m1.py                <- 업데이트 (스텁 → 실제 구현)

scripts/
└── seed_templates.py            <- 신규 생성

tests/
├── unit/
│   ├── core/
│   │   └── test_template_model.py       <- 신규 생성
│   ├── modules/
│   │   ├── test_m1_schemas.py           <- 신규 생성
│   │   └── test_m1_templates.py         <- 신규 생성
│   ├── app/
│   │   ├── test_m1_api.py               <- 신규 생성
│   │   └── test_dependencies.py         <- 업데이트 (필요 시)
│   └── scripts/
│       └── test_seed_templates.py       <- 신규 생성
```

### Testing Requirements

#### TDD 순서 (red → green → refactor)

**Phase 1: ORM 모델 (Task 1.4 → Task 1.1, 1.2, 1.3)**
1. RED: Template 인스턴스 생성 테스트 → 실패
2. GREEN: template.py + __init__.py 구현 → 통과
3. REFACTOR: 컬럼 타입 정리

**Phase 2: 마이그레이션 (Task 2.2 → Task 2.1)**
1. RED: 마이그레이션 파일 구조 검증 → 실패
2. GREEN: 003_create_templates_table.py 생성 → 통과
3. REFACTOR: 인덱스 정리

**Phase 3: M1 스키마 (Task 3.2 → Task 3.1)**
1. RED: TemplateResponse 생성 테스트 → 실패
2. GREEN: schemas.py 구현 → 통과
3. REFACTOR: 필드 정리

**Phase 4: TemplateService (Task 4.3 → Task 4.1, 4.2)**
1. RED: list_templates, get_template 테스트 → 실패
2. GREEN: templates.py 구현 → 통과
3. REFACTOR: 쿼리 최적화

**Phase 5: API (Task 5.3 → Task 5.1, 5.2)**
1. RED: GET /api/v1/m1/templates 테스트 → 실패
2. GREEN: m1.py + router.py 구현 → 통과
3. REFACTOR: 에러 핸들링 정리

**Phase 6: 시드 데이터 (Task 6.2 → Task 6.1)**
1. RED: 시드 데이터 정의 검증 → 실패
2. GREEN: seed_templates.py 구현 → 통과
3. REFACTOR: 템플릿 내용 정리

#### Mock 사용 범위

| 대상 | Mock 허용 여부 | 이유 |
|------|-------------|------|
| `AsyncSession` (session.execute, session.get 등) | **허용** | 외부 서비스 (PostgreSQL DB 접근) |
| `Template` ORM 모델 인스턴스 | **금지** | 내부 모듈. 실제 인스턴스 사용 |
| `TemplateResponse` Pydantic 모델 | **금지** | 내부 모듈. 실제 인스턴스 사용 |
| `DataGenerationError` | **금지** | 내부 모듈. 실제 예외 클래스 사용 |
| `TestType` Enum | **금지** | 내부 모듈. 실제 Enum 사용 |
| `TemplateService` (API 테스트에서) | **금지** | 내부 모듈. 대신 DB 세션만 mock하고 Service는 실제 동작 |

**API 테스트 전략 (주의):**
- API 테스트에서는 `TemplateService`를 mock하지 않는다 (내부 모듈 mock 금지)
- 대신 `get_db_session`을 override하여 mock AsyncSession을 주입한다
- mock 세션이 Template ORM 인스턴스(실제 객체)를 반환하도록 설정한다
- 이렇게 하면 TemplateService 로직도 함께 검증된다

#### 테스트 픽스처 구조

```python
import pytest
from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4
from datetime import datetime

from core.models.template import Template


@pytest.fixture
def sample_template():
    """테스트용 Template ORM 인스턴스."""
    template = Template(
        id=uuid4(),
        name="역량진단 - 기능 검증",
        agent_type="역량진단",
        category="testing",
        prompt_template="당신은 역량진단 AI Agent를 테스트하는...",
        parameters={"default_qa_count": 50, "difficulty_distribution": {"easy": 0.3, "medium": 0.5, "hard": 0.2}},
        is_default=True,
    )
    # TimestampMixin 필드는 DB에서 자동 설정되나, 테스트에서는 수동 설정
    template.created_at = datetime.utcnow()
    template.updated_at = datetime.utcnow()
    return template


@pytest.fixture
def sample_templates(sample_template):
    """테스트용 Template ORM 인스턴스 리스트."""
    return [
        sample_template,
        Template(
            id=uuid4(),
            name="상담 - 기능 검증",
            agent_type="상담",
            category="testing",
            prompt_template="당신은 상담 AI Agent를 테스트하는...",
            parameters={"default_qa_count": 30},
            is_default=True,
        ),
    ]


@pytest.fixture
def mock_db_session():
    """Mock AsyncSession."""
    session = AsyncMock()
    return session
```

### fatal_implications Compliance

| # | 규칙 | 이 Story에서의 적용 | 위반 위험 |
|---|------|-------------------|----------|
| 1 | `modules/`에서 외부 라이브러리 직접 import 금지 | `modules/m1/templates.py`에서 외부 라이브러리 import 없음. SQLAlchemy, Pydantic은 내부 인프라로 허용 | 없음 |
| 2 | 모듈 간 직접 import 금지 | `modules/m1/`만 변경. `modules/m2/`나 `modules/m3/` 참조 없음 | 없음 |
| 3 | 내부 스키마 없이 외부 데이터 형식 전달 금지 | 외부 데이터 형식 미사용. 모든 데이터는 Pydantic 스키마(TemplateResponse) 경유 | 없음 |
| 4 | Celery 작업에 대용량 데이터 직접 전달 금지 | Celery 미사용 | 없음 |
| 5 | ARFBaseError 계층 사용하지 않는 예외 처리 금지 | `DataGenerationError(ARFBaseError)` 하위 예외만 사용 (TEMPLATE_NOT_FOUND) | **준수 필수** |
| 6 | LLMCostTracker 없이 LLM API 호출 금지 | LLM API 미호출 | 없음 |
| 7 | Mock으로 내부 모듈 테스트 금지 | **AsyncSession(외부 DB)만 mock**. Template, TemplateResponse, DataGenerationError 등 내부 모듈은 실제 객체 사용 | **주의 — 준수 필수** |
| 8 | MinIO Python SDK 사용 금지 | MinIO/S3 미사용 | 없음 |
| 9 | Streamlit에서 DB/S3 직접 접근 금지 | 프론트엔드 미관련 | 없음 |
| 10 | 테스트 없이 코드 커밋 금지 | TDD (red → green → refactor) 필수 | **필수 준수** |

### 이 Story의 범위와 후속 Story 관계

| 이 Story에서 하는 것 | 하지 않는 것 (후속 Story) |
|---------------------|-------------------------|
| Template ORM 모델 + Alembic 마이그레이션 | 커스텀 템플릿 CRUD API — Story 2.8 (P1) |
| TemplateService (list/get 조회) | LLM 기반 합성 테스트케이스 생성 — Story 2.3 |
| GET /api/v1/m1/templates API | 배치 생성 비동기 처리 — Story 2.5 |
| 기본 템플릿 시드 데이터 (3 유형 x 3 카테고리) | RAGAS 기반 품질 검증 — Story 2.4 |
| M1 전용 요청/응답 스키마 | M1Service 전체 생성-검증-전달 흐름 — Story 2.3~2.6 |
| TestType ↔ category 매핑 관계 설계 | Streamlit UI 페이지 — Story 2.7 |

### References

| 문서 | 경로 | 참조 섹션 |
|------|------|----------|
| architecture.md | `_bmad-output/planning-artifacts/architecture.md` | DB 스키마 다이어그램 (line 447-458): templates 테이블 구조, 디렉토리 구조 (line 1364): templates.py 위치, FR 매핑 (line 1508-1510): FR-M1-001/002/003 |
| project-context.md | `_bmad-output/project-context.md` | Section 2 (구현 규칙), Section 3.1 (APIResponse 패턴), Section 3.4 (Pydantic v2 모델 패턴), Section 4 (테스트 규칙), Section 6 (디렉토리 구조), Section 7.2 (PostgreSQL 테이블: templates) |
| epics.md | `_bmad-output/planning-artifacts/epics.md` | Story 2.2 AC (line 388-414), FR-M1-001/002 (line 21-22), 보류사항 #2 (line 1118) |
| CLAUDE.md | `CLAUDE.md` (프로젝트 루트) | critical_rules (어댑터 패턴, 의존성 방향), fatal_implications (#7 Mock 제한), patterns (APIResponse, 에러 핸들링) |
| Story 2.1 | `_bmad-output/implementation-artifacts/2-1-autorag-adapter.md` | 어댑터 패턴 참조, DI 배선 패턴, structlog 로깅 패턴, TDD 순서 |
| core/models/experiment.py | `core/models/experiment.py` | Experiment ORM 모델 패턴 (TimestampMixin 상속, __repr__) |
| core/models/base.py | `core/models/base.py` | Base, TimestampMixin 정의 (id UUID PK, created_at, updated_at) |
| core/schemas/test_case.py | `core/schemas/test_case.py` | TestType Enum (TESTING, TRAINING, SECURITY) — category 필드와 1:1 대응 |
| core/schemas/response.py | `core/schemas/response.py` | APIResponse[T] 통합 응답 구조 |
| core/exceptions.py | `core/exceptions.py` | DataGenerationError 정의 (line 48-49) |
| app/dependencies.py | `app/dependencies.py` | get_db_session() 패턴, DI 구조 참조 |
| app/api/router.py | `app/api/router.py` | 라우터 등록 패턴 (주석 처리된 include_router 구조) |
| alembic/versions/002 | `alembic/versions/002_create_llm_cost_tracking_table.py` | 마이그레이션 파일 패턴 (revision chain, upgrade/downgrade) |

---

## Dev Agent Record

### Agent Model Used
Claude Opus 4.6 (claude-opus-4-6)

### Debug Log References
- `is_default` 기본값 버그: SQLAlchemy `mapped_column(default=False)`는 DB flush 시에만 적용되어, Python 인스턴스 생성 시 `is_default=None`이 됨. `__init__` 오버라이드로 Python 레벨 기본값 보장. 기존 Experiment.status 필드에도 동일 패턴 확인됨.
- `datetime.utcnow()` 사용 중단 경고: `datetime.now(timezone.utc)`로 교체.
- ruff B008: FastAPI `Depends()` 패턴에 `# noqa: B008` 추가.
- `scripts/__init__.py` 누락: 인수 테스트에서 `scripts.seed_templates` 패키지 import 필요하여 생성.

### Completion Notes List
1. 모든 8개 Task 완료 (Task 1~8)
2. 인수 테스트 112건 전체 통과 (4개 파일: model_migration 39건, service 31건, api_seed 25건, di_wiring 17건)
3. 단위 테스트 61건 신규 작성, 전체 통과
4. 전체 테스트 스위트: 1437 passed, 2 failed (기존 Docker 관련 테스트, Story 2.2 무관)
5. 커버리지: 96.97% (목표 80% 초과)
6. ruff check: 전체 통과
7. black formatting: 적용 완료
8. Mock 정책 준수: AsyncSession만 mock, 내부 모듈(Template, TemplateResponse, DataGenerationError, TestType)은 실제 객체 사용
9. 의존성 방향: app -> modules -> core 단방향만 사용, 역방향 참조 없음
10. ARFBaseError 계층: DataGenerationError(error_code="TEMPLATE_NOT_FOUND") 사용

### File List

**신규 생성 파일:**

| 파일 | 설명 |
|------|------|
| `core/models/template.py` | Template ORM 모델 (Base + TimestampMixin 상속, `__init__` 오버라이드로 is_default 기본값 보장) |
| `alembic/versions/003_create_templates_table.py` | templates 테이블 마이그레이션 (PK, 인덱스 2개, server_default 포함) |
| `modules/m1/schemas.py` | TemplateResponse (from_attributes=True), TemplateListResponse |
| `modules/m1/templates.py` | TemplateService (list_templates, get_template, get_templates_by_category, CATEGORY_TESTTYPE_MAP) |
| `scripts/__init__.py` | scripts 패키지 init |
| `scripts/seed_templates.py` | 9개 기본 템플릿 시드 데이터 (3 유형 x 3 카테고리), 중복 방지 로직 포함 |
| `tests/unit/core/test_template_model.py` | Template ORM 모델 단위 테스트 (15건) |
| `tests/unit/modules/test_m1_schemas.py` | M1 스키마 단위 테스트 (7건) |
| `tests/unit/modules/test_m1_templates.py` | TemplateService 단위 테스트 (13건) |
| `tests/unit/app/test_m1_api.py` | M1 API 엔드포인트 단위 테스트 (11건) |
| `tests/unit/scripts/__init__.py` | tests/unit/scripts 패키지 init |
| `tests/unit/scripts/test_seed_templates.py` | 시드 데이터 정의 단위 테스트 (15건) |

**수정 파일:**

| 파일 | 변경 내용 |
|------|----------|
| `core/models/__init__.py` | Template import + `__all__`에 추가 |
| `alembic/env.py` | `from core.models.template import Template  # noqa: F401` 추가 |
| `app/api/v1/m1.py` | 기존 스텁을 실제 라우터 구현으로 교체 (GET /templates, GET /templates/{template_id}) |
| `app/api/router.py` | m1 라우터 include 활성화 (주석 해제) |
| `modules/m1/__init__.py` | TemplateService re-export 추가 |

### Change Log

| 날짜 | 변경 내용 |
|------|----------|
| 2026-02-28 | Story 2.2 스토리 파일 초기 생성 (SM Bob 작성) |
| 2026-02-28 | 리뷰 이슈 4건 수정: (1) Mock 정책 상충 문구 수정 — Task 3.2/5.3, (2) AC-6 범위 노트 추가 + Task 4.3 매핑 테스트 추가, (3) Task 2.1 JSON 타입 전략 명시, (4) agent_type 저장값 한글 확정 + 설계 결정 #3 보완 |
| 2026-02-28 | Story 2.2 구현 완료 (Dev Amelia): Task 1~8 전체 완료, 인수 테스트 112/112 통과, 단위 테스트 61건 신규 작성, 커버리지 96.97%, ruff/black 통과 |
