# tips-arf2 — 프로젝트 설정

> 이 파일은 프로젝트 루트의 `CLAUDE.md`로 배포됩니다.
> 팀 오케스트레이션 절차는 `project-orchestrator` 스킬에서 관리한다 (`/project-orchestrator` 호출 시 활성화).
> 이 파일에는 **모든 대화에 적용되는 프로젝트 기술 규칙**만 포함한다.

---

## 핵심 개발 원칙

<critical_rules>
MANDATORY: For every code change:
1. Announce the change plan and wait for approval
2. During implementation (STORY_IMPL, STORY_FIX): scoped verification ONLY (전체 품질 게이트 실행 금지)
   - Changed-file lint: `ruff check path/to/changed_file.py`
   - Related tests only: `pytest tests/unit/path/to/test_file.py -v`
3. Before commit (STORY_COMPLETE): full quality gate — 이 시점에서만 전체 스위트 실행
   - `black .`
   - `ruff check .`
   - `pytest --cov=app --cov=core --cov=modules --cov-report=term-missing`
4. Confirm no existing test regressions and explicitly report results
※ Hotfix/Maintenance 시에는 전체 품질 게이트 대신 경량 검사만 수행한다 (maintenance-states.md 참조)
※ See `<fatal_implications>` below for prohibited actions

ARCHITECTURE RULES (non-negotiable):
- Adapter pattern MANDATORY for all external libraries (AutoRAG, RAGAS, Promptfoo, S3)
  - Business logic in `modules/` must NEVER directly import external libraries
  - External library imports are ONLY allowed in `core/adapters/`
- Internal Pydantic v2 schemas MANDATORY for all inter-module data exchange
  - External data formats (Parquet, RAGAS Dataset, Promptfoo YAML) are converted ONLY in adapters
- Dependency direction: `app` → `modules` → `core` (unidirectional ONLY)
  - Cross-module imports forbidden: `modules/m1/` must NEVER import from `modules/m2/`
- Celery task arguments: pass S3 file paths ONLY, never pass large data directly
- Error handling: all service methods must catch external exceptions and convert to domain exceptions (ARFBaseError hierarchy)
- LLM cost tracking: every LLM API call must be recorded via LLMCostTracker
- Performance measurement: LLM API call time and system processing time must be measured separately
- REST API: used ONLY at Streamlit → FastAPI boundary. Internal module communication uses synchronous function calls
</critical_rules>

---

## Project Overview

<system_context>
AI Agent의 신뢰성을 체계적으로 평가하고 최적화하기 위한 통합 웹 애플리케이션 (tips-arf2)

**핵심 목표:**
- 3개 모듈 순환 파이프라인: M1(합성데이터 생성) → M2(테스트 자동화) → M3(LLM/RAG 최적화)
- AutoML 방식 자동 최적화: 8개 RAG 파이프라인 노드의 모듈/하이퍼파라미터 자동 탐색
- 보안 테스트 내장: 기능 평가(6개 메트릭)와 RED팀 테스트(6개 카테고리) 통합

**기술 스택:**
- Backend: FastAPI (Python 3.10+), Celery + Redis (4개 큐), PostgreSQL + SQLAlchemy 2.0 async
- Frontend: Streamlit (5개 페이지)
- Storage: MinIO/S3 (boto3 S3 호환 API만 사용)
- External: AutoRAG v0.3.21, RAGAS v0.4.3, Promptfoo v0.120.x (Node.js CLI)
- Test: pytest + pytest-asyncio, 80% 커버리지 필수

**아키텍처:**
- 모듈러 모놀리스 (ADR-001): app → modules → core 단방향 의존성
- 어댑터 패턴 (ADR-005): 모든 외부 라이브러리를 core/adapters/에서 격리
- Celery Canvas 오케스트레이션 (ADR-004): chain으로 M1→M2→M3 파이프라인 실행
</system_context>

---

## Testing & Quality

<critical_notes>
- TDD: red → green → refactor (이 순서를 반드시 지킨다)
- 작업 중에는 경량 검증만, 전체 품질 게이트는 커밋 시점에서만 (`<critical_rules>` 참조)
- Mock은 외부 서비스(LLM API, AutoRAG, RAGAS, Promptfoo, S3)에만 허용. 내부 모듈 간은 실제 객체 사용
- DI 배선 검증 테스트 필수
- 어댑터 변환 정확성 테스트 필수
- Pydantic 스키마 유효성 검증 테스트: 필수 필드, 범위(0.0~1.0), 타입 확인
- 커버리지: 80% 이상 유지 필수. `frontend/`, `scripts/`, `alembic/` 제외
</critical_notes>

---

## Code Patterns

<patterns>
### Python 규칙
- Python 3.10+ 기능 사용 (match/case, union type `X | Y`, etc.)
- Pydantic v2 모델 사용 (v1 스타일 금지: `class Config` 대신 `model_config` 사용)
- async/await: DB 접근, 외부 API 호출 시 비동기 사용
- Type hints 필수: 모든 함수 시그니처에 타입 힌트 작성

### APIResponse 패턴 (신규 API 엔드포인트 필수 준수)
```python
from core.schemas.response import APIResponse

@router.get("/api/v1/resource")
async def get_resource() -> APIResponse[ResourceResponse]:
    result = await service.get_resource()
    return APIResponse(
        status="success",
        data=result,
        metadata={"requested_at": datetime.utcnow().isoformat()},
    )
```

### 어댑터 패턴 (신규 외부 라이브러리 통합 시 필수 준수)
```python
# core/adapters/{library}_adapter.py
class LibraryAdapter:
    def internal_to_external(self, data: InternalSchema) -> ExternalFormat:
        ...
    def external_to_internal(self, data: ExternalFormat) -> InternalSchema:
        ...
    def execute(self, config: dict) -> InternalSchema:
        try:
            result = external_lib.run(config)
            return self.external_to_internal(result)
        except ExternalError as e:
            raise DomainSpecificError(
                message=f"실행 실패: {e}",
                error_code="SPECIFIC_ERROR_CODE",
                details={"original_error": str(e)},
            )
```

### 서비스 에러 핸들링 패턴 (모든 Service 메서드 필수 준수)
```python
class MnService:
    async def operation(self, config: Config) -> Result:
        try:
            raw_data = await self.adapter.execute(config)
            return self._process(raw_data)
        except ExternalError as e:
            raise DomainError(
                message=f"작업 실패: {e}",
                error_code="OPERATION_FAILED",
                details={"original_error": str(e), "config": config.dict()},
            )
```

### 에러 응답 형식
```json
{
    "status": "error",
    "data": null,
    "error": {
        "code": "ERROR_CODE",
        "message": "Human-readable error message",
        "details": {}
    },
    "metadata": null
}
```
</patterns>

---

## Project Conventions

<fatal_implications>
**이 규칙 위반 시 구현이 거부된다:**

1. `modules/` 에서 외부 라이브러리(AutoRAG, RAGAS, Promptfoo, boto3) 직접 import 금지 — 반드시 `core/adapters/` 경유
2. 모듈 간 직접 import 금지 — `modules/m1/` 에서 `modules/m2/` import 불가. `core/` 경유만 허용
3. 내부 스키마 없이 외부 데이터 형식을 모듈 간 전달 금지 — Pydantic v2 내부 스키마 필수 경유
4. Celery 작업에 대용량 데이터 직접 전달 금지 — S3 파일 경로만 전달
5. ARFBaseError 계층 사용하지 않는 예외 처리 금지 — 모든 도메인 예외는 ARFBaseError 하위 클래스
6. LLMCostTracker 없이 LLM API 호출 금지 — 모든 호출에 비용 기록 필수
7. Mock으로 내부 모듈 테스트 금지 — Mock은 외부 서비스(LLM API, S3, 외부 라이브러리)에만 허용
8. MinIO Python SDK(minio 패키지) 사용 금지 — boto3 S3 호환 API만 사용
9. Streamlit에서 DB/S3 직접 접근 금지 — 반드시 FastAPI 백엔드를 통해 접근
10. 테스트 없이 코드 커밋 금지 — TDD(red → green → refactor) 필수
</fatal_implications>

---

## Quick Reference Commands

<common_tasks>

### 일상 개발
```bash
docker compose up -d
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
streamlit run frontend/app.py --server.port 8501
celery -A core.tasks.celery_app worker -Q default,generation,evaluation,optimization -l info
alembic revision --autogenerate -m "description"
alembic upgrade head
```

### 작업 중 경량 검사 (필수 — 커밋 전까지는 이것만 실행)
```bash
ruff check path/to/changed_file.py
pytest tests/unit/path/to/test_file.py -v
```

### 전체 품질 게이트 (커밋 전 필수)
```bash
black .
ruff check .
pytest --cov=app --cov=core --cov=modules --cov-report=term-missing
```
</common_tasks>

---

## Project Structure

<file_structure>
```
tips-arf2/
├── app/                  # API 계층 — FastAPI 앱, 라우터, 미들웨어, 에러 핸들러
│   ├── api/v1/           # API 엔드포인트 (transfer, pipeline, m1, m2, m3, settings)
│   ├── main.py           # FastAPI 앱 생성, CORS, 라우터 등록
│   ├── error_handlers.py # 전역 예외 핸들러
│   └── dependencies.py   # FastAPI 의존성 주입
├── core/                 # 핵심 공유 계층 — 스키마, 어댑터, 모델, 작업, 설정
│   ├── schemas/          # Pydantic v2 내부 스키마
│   ├── models/           # SQLAlchemy ORM 모델
│   ├── adapters/         # 외부 라이브러리 어댑터 (autorag, ragas, promptfoo, storage)
│   ├── tasks/            # Celery 작업 정의
│   ├── config.py         # Pydantic Settings (환경 변수)
│   ├── exceptions.py     # ARFBaseError 예외 계층
│   └── database.py       # SQLAlchemy async 세션/엔진
├── modules/              # 비즈니스 로직 — 모듈별 Service
│   ├── m1/               # M1 합성데이터 생성
│   ├── m2/               # M2 테스트 자동화
│   └── m3/               # M3 최적화
├── frontend/             # Streamlit 프론트엔드
├── tests/                # 테스트 (unit, integration, acceptance, e2e)
└── scripts/              # 유틸리티
```

**디렉토리 배치 규칙:**
- 새 어댑터는 `core/adapters/`, 스키마는 `core/schemas/`, ORM 모델은 `core/models/` + Alembic 마이그레이션
- 모듈별 비즈니스 로직은 `modules/m{n}/`
- 테스트 파일은 소스와 1:1 대응
- Celery 작업은 `core/tasks/` — Service 호출만, 비즈니스 로직 직접 포함 금지
</file_structure>

---

## System Reminders

<system_reminder>
모든 응답 전: (1) 작업 유형 확인 (2) 아키텍처 규칙 준수 확인 (3) 품질 검사 범위 명시 (4) 완료 시 결과 보고
</system_reminder>
