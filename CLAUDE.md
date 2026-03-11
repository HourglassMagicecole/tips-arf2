# tips-arf2 — 프로젝트 설정

> 이 파일은 프로젝트 루트의 `CLAUDE.md`로 배포됩니다.
> 프로젝트 독립적인 팀 모드 프레임워크는 `~/.claude/CLAUDE.md`(글로벌)에서 정의합니다.
> Claude Code가 글로벌 → 프로젝트 순서로 두 파일을 합쳐서 로드합니다.

---

## 핵심 개발 원칙

<critical_rules>
MANDATORY: For every code change:
1. Announce the change plan and wait for approval
2. During implementation, run lightweight verification scoped to the change when possible
   - Examples: changed-file `ruff check`, related unit/acceptance tests, targeted manual verification
3. Before commit, run the full quality gate:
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

**필수 참조 문서** (bmad 표준 경로 — ~/.claude/CLAUDE.md(글로벌) 참조):
- project-context.md — 구현 규칙, 기술 스택, 코드 패턴, 디렉토리 구조
- architecture.md — ADR 9건, 데이터 아키텍처, 통합 포인트
- epics.md — 5 Epics, 36 Stories (P0: 29, P1: 7)
- prd.md — 40개 FR, 6개 NFR, 5개 내부 API
</system_context>

---

## Development Workflow

<paved_path name="story-implementation">
**IMPORTANT: 모든 코드 변경에 이 절차를 따라야 한다:**

1. 구현 전: `_bmad-output/project-context.md` 읽기
2. 구현 시: 아래 `<patterns>` 코드 템플릿 기반
3. 작업 중 권장 경량 검사:
   ```bash
   # 변경 파일 또는 관련 디렉토리만 빠르게 검사
   ruff check path/to/changed_file.py

   # 관련 테스트만 우선 실행
   pytest tests/unit/path/to/test_file.py -v
   pytest tests/acceptance/path/to/test_file.py -v
   ```
4. 커밋 전 필수 검사:
   ```bash
   black .
   ruff check .
   pytest --cov=app --cov=core --cov=modules --cov-report=term-missing
   ```
※ 코드 패턴은 아래 `<patterns>`, 금지사항은 `<fatal_implications>` 참조

**REMEMBER: 품질 검사 결과를 보고하기 전에 작업 완료로 표시하지 않는다**
</paved_path>

---

## Testing & Quality

<critical_notes>
**필수 테스트 접근법:**
- TDD: red → green → refactor (이 순서를 반드시 지킨다)
- 작업 중에는 변경 범위 기준의 경량 검증을 우선할 수 있으나, 커밋 전에는 전체 품질 게이트를 반드시 통과해야 한다 (단, Hotfix/Maintenance lightweight 경로는 scoped quality check만으로 충족 — maintenance-states.md 참조)
- Mock은 외부 서비스(LLM API, AutoRAG, RAGAS, Promptfoo, S3)에만 허용. 내부 모듈 간은 실제 객체 사용
- DI 배선 검증 테스트 필수: 의존성 주입이 올바르게 연결되는지 확인하는 테스트 포함
- 어댑터 변환 정확성 테스트 필수: 내부 스키마 ↔ 외부 형식 변환이 정확한지 확인
- Pydantic 스키마 유효성 검증 테스트: 필수 필드, 범위(0.0~1.0), 타입 확인
- 인수 테스트(ATDD): Story AC 기반으로 Step 1.5에서 생성, Step 2에서 통과시킴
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

## 리더 참조 — 프로젝트 배치 전략

> 아래 섹션은 리더 AI가 팀원 배치와 검증 시 참조합니다.
> 기본 역할 구성과 bmad 스킬 매핑은 `~/.claude/CLAUDE.md`(글로벌)에서 정의합니다.

### Dev 역할 분화

| 역할 | 담당 범위 | 산출물 |
|------|-----------|--------|
| Dev (단일) | 모든 Epic/Story 구현 (Core 인프라, M1, M2, M3, 통합 파이프라인) | 코드 + 단위/통합 테스트 + Dev 보고서 |

### 전체 프로젝트 순서 (Phase 0 → Phase 1)

```
Phase 0: 기획 (완료)
  ├── Step 0.1: 리서치 → technical-research-report.md
  ├── Step 0.2: PRD → prd.md
  ├── Step 0.3: 아키텍처 → architecture.md
  ├── Step 0.4: Epic/Story 분해 → epics.md
  └── 프로젝트 CLAUDE.md + project-context.md 생성

Phase 1: 구현
  ├── Epic 1: 프로젝트 초기 설정 및 Core 인프라 (8 Stories: 1.1~1.8)
  ├── Epic 2: M1 합성데이터 생성 모듈 (8 Stories: 2.1~2.8[P1])
  ├── Epic 3: M2 테스트 자동화 모듈 (9 Stories: 3.1~3.9[P1])
  ├── Epic 4: M3 LLM/RAG 최적화 모듈 (8 Stories: 4.1~4.8[P1])
  └── Epic 5: 통합 파이프라인 및 메인 대시보드 (3 Stories: 5.1~5.3[P1])
```

### Phase별 배치 예시

```
Epic 1 (Core 인프라) — 순차 진행
  Story 1.1 → 1.2 → 1.3 → 1.4 → 1.5 → 1.6 → 1.7 → 1.8

Epic 2~4 (M1, M2, M3) — 순차 진행, Epic 간 독립 (모두 Epic 1에만 의존)
  Epic 2: Story 2.1 → 2.2 → 2.3 → 2.4 → 2.5 → 2.6 → 2.7
  Epic 3: Story 3.1 → 3.2 → 3.3 → 3.4 → 3.5 → 3.6 → 3.7
  Epic 4: Story 4.1 → 4.2 → 4.3 → 4.4 → 4.5 → 4.6

Epic 5 (통합) — Epic 2, 3, 4 모두 완료 후
  Story 5.1

P1 Stories (Post-MVP): 2.8, 3.8, 3.9, 4.7, 4.8, 5.2, 5.3
```

### 리뷰 검증 포인트

코드 리뷰 요청 시 아래 항목을 반드시 포함:
- [ ] 어댑터 패턴 준수: 외부 라이브러리가 `core/adapters/` 에서만 import되는가
- [ ] 내부 스키마 사용: 모듈 간 데이터 교환이 Pydantic v2 스키마를 경유하는가
- [ ] 에러 처리 계층: 도메인 예외가 ARFBaseError 하위 클래스이고 FastAPI 전역 핸들러에서 처리되는가
- [ ] 테스트 커버리지: 80% 이상이고 TDD로 작성되었는가
- [ ] LLM 비용 추적: 모든 LLM API 호출이 LLMCostTracker를 통해 기록되는가
- [ ] 성능 계측: LLM 호출 시간과 시스템 처리 시간이 분리 측정되는가
- [ ] 의존성 방향: app → modules → core 단방향만 사용되는가
- [ ] Celery 데이터 전달: S3 파일 경로만 전달하고 대용량 데이터를 직접 전달하지 않는가
- [ ] APIResponse 형식: 모든 API 엔드포인트가 통합 응답 구조를 사용하는가

### 외부 서비스 통합 검증 항목

Epic 완료 시 검증할 항목:

**Epic 2 (M1) 완료 시:**
- [ ] AutoRAG Data Creation 파이프라인 실행: AutoRAGAdapter를 통한 qa.parquet 생성 확인
- [ ] RAGAS 품질 검증: RAGASAdapter를 통한 검증 결과(PASSED/FAILED) 정상 동작

**Epic 3 (M2) 완료 시:**
- [ ] RAGAS 메트릭 평가: RAGASAdapter를 통한 4개 메트릭(Precision, Recall, Relevancy, Faithfulness) 정상 계산
- [ ] Promptfoo RED팀 테스트: PromptfooAdapter를 통한 CLI 실행 + JSON 파싱 정상 동작
- [ ] 커스텀 메트릭: Context F1, NDCG 자체 구현 정상 동작

**Epic 4 (M3) 완료 시:**
- [ ] AutoRAG 최적화 실행: AutoRAGAdapter를 통한 optimization YAML 생성 + 결과 파싱
- [ ] 약점 분석: WeakPoint, SuggestedTestCase 추출 정상 동작

**Epic 5 (통합) 완료 시:**
- [ ] 전체 파이프라인: M1→M2→M3 Celery Canvas chain 정상 실행
- [ ] 모든 외부 서비스 어댑터 실환경 연동 확인

---

## Quick Reference Commands

<common_tasks>

### 일상 개발
```bash
# 서비스 기동
docker compose up -d

# FastAPI 개발 서버 (로컬)
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000

# Streamlit 개발 서버 (로컬)
streamlit run frontend/app.py --server.port 8501

# Celery Worker 실행 (로컬)
celery -A core.tasks.celery_app worker -Q default,generation,evaluation,optimization -l info

# DB 마이그레이션 생성
alembic revision --autogenerate -m "description"

# DB 마이그레이션 적용
alembic upgrade head

# 기본 템플릿 시드 데이터 로딩
python scripts/seed_templates.py
```

### 품질 검사 (커밋 전 필수)
```bash
# 포매팅
black .

# 린트 검사
ruff check .

# 린트 자동 수정
ruff check . --fix

# 테스트 + 커버리지
pytest --cov=app --cov=core --cov=modules --cov-report=term-missing
```

### 작업 중 경량 검사 (권장)
```bash
# 변경 파일 빠른 린트
ruff check path/to/changed_file.py

# 관련 테스트만 우선 실행
pytest tests/unit/path/to/test_file.py -v
pytest tests/acceptance/path/to/test_file.py -v

# 특정 모듈 테스트
pytest tests/unit/modules/test_m1_service.py -v

# 인수 테스트만
pytest tests/acceptance/ -v
```

### 헬스 체크
```bash
# FastAPI 헬스체크
curl http://localhost:8000/health

# 전체 서비스 상태 확인
python scripts/health_check.py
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
│   ├── schemas/          # Pydantic v2 내부 스키마 (test_case, evaluation_result, optimization_result, pipeline, response)
│   ├── models/           # SQLAlchemy ORM 모델 (experiments, test_suites, evaluation_runs, optimization_runs, pipeline_runs, cost)
│   ├── adapters/         # 외부 라이브러리 어댑터 (autorag, ragas, promptfoo, storage)
│   ├── tasks/            # Celery 작업 정의 (m1, m2, m3, pipeline)
│   ├── middleware/       # LLM 비용 추적 미들웨어
│   ├── config.py         # Pydantic Settings (환경 변수)
│   ├── exceptions.py     # ARFBaseError 예외 계층
│   ├── logging.py        # structlog JSON 로깅
│   └── database.py       # SQLAlchemy async 세션/엔진
├── modules/              # 비즈니스 로직 — 모듈별 Service, 로직
│   ├── m1/               # M1 합성데이터 생성 (service, generator, validator, templates)
│   ├── m2/               # M2 테스트 자동화 (service, evaluator, redteam, custom_metrics)
│   └── m3/               # M3 최적화 (service, optimizer, analyzer)
├── frontend/             # Streamlit 프론트엔드
│   ├── pages/            # 5개 페이지 (dashboard, data_generation, test_evaluation, optimization, settings)
│   ├── components/       # 재사용 컴포넌트 (charts, tables, status)
│   └── api_client.py     # FastAPI HTTP 클라이언트
├── tests/                # 테스트
│   ├── unit/             # 단위 테스트 (core/, modules/)
│   ├── integration/      # 통합 테스트 (API, DB)
│   ├── acceptance/       # ATDD 인수 테스트 (Story별)
│   └── e2e/              # E2E 통합 테스트
└── scripts/              # 유틸리티 (init_db, seed_templates, health_check)
```

**디렉토리 배치 규칙:**
- 새 어댑터는 `core/adapters/` 에 생성
- 새 스키마는 `core/schemas/` 에 생성
- 새 ORM 모델은 `core/models/` 에 생성 + Alembic 마이그레이션 추가
- 모듈별 비즈니스 로직은 `modules/m{n}/` 에 생성
- 테스트 파일은 소스와 1:1 대응 (`core/schemas/test_case.py` → `tests/unit/core/test_schemas.py`)
- Celery 작업은 `core/tasks/` 에 정의, Service 호출만 수행 (비즈니스 로직 직접 포함 금지)
</file_structure>

---

## System Reminders

<system_reminder>
**모든 응답 전 확인 사항:**
1. 해당 작업이 backend/test/review 중 무엇인지 확인
2. project-context.md 규칙 준수 여부 확인
3. Architecture 결정(ADR-001~009)과 일치하는지 확인
4. 어떤 품질 검사를 실행할지 명시
5. 작업 완료 시 테스트 결과와 함께 보고

**이것은 선택 사항이 아닙니다 — 코드가 승인되기 위한 필수 요건입니다**
</system_reminder>

<recursion_anchor>
**IMPORTANT: 이 파일은 핵심 프로젝트 규칙을 담고 있습니다. 아래 상황에서 다시 읽어야 합니다:**
- 새 작업 시작 시
- 5회 이상 메시지 교환 후
- 새 Story 구현 시작 시
- 파일 작업 전
- 작업 완료 표시 전
- **세션 복구 시**: 컨텍스트 압축 감지 시, ~/.claude/CLAUDE.md(글로벌)의 "세션 복구 프로토콜" 실행
</recursion_anchor>
