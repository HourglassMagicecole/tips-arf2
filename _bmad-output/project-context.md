# tips-arf2 — Project Context (Implementation Rules)

> 이 문서는 구현 Phase에서 모든 팀원이 참조하는 프로젝트 구현 규칙 문서입니다.
> Phase 0 산출물(architecture.md, prd.md)에서 추출되었습니다.

---

## 1. Technology Stack & Versions

| 계층 | 기술 | 버전 | 비고 |
|------|------|------|------|
| Language | Python | 3.10+ | 주 런타임 |
| Language | Node.js | 20 LTS | Promptfoo CLI 실행 전용 |
| Backend | FastAPI | latest | REST API, async/await, Pydantic 통합 |
| Frontend | Streamlit | latest | 5개 페이지(대시보드, M1, M2, M3, 설정) |
| Task Queue | Celery + Redis | latest | 4개 큐(default, generation, evaluation, optimization) |
| Database | PostgreSQL + SQLAlchemy 2.0 + asyncpg | latest | async 세션, 메타데이터/설정/결과 요약 저장 |
| Object Storage | MinIO/S3 (boto3) | latest | 아티팩트 저장, S3 호환 API만 사용 |
| Schema Validation | Pydantic | v2 | 내부 표준 스키마, 설정 관리 |
| Settings | pydantic-settings | latest | 환경 변수 기반 설정 |
| Logging | structlog | latest | 구조화 JSON 로깅 |
| Migration | Alembic | latest | DB 마이그레이션 |
| Container | Docker, Docker Compose | latest | multi-stage build (Python + Node.js) |
| Lint | ruff | latest | `ruff check .` |
| Formatter | black | latest | `black .` |
| Test | pytest + pytest-asyncio | latest | TDD 필수 |
| External Library | AutoRAG | v0.3.21 (고정) | M1 Data Creation, M3 Pipeline Optimization |
| External Library | RAGAS | v0.4.3 | M1 품질 검증, M2 메트릭 평가 |
| External Library | Promptfoo | v0.120.x | M2 RED팀 테스트 (CLI subprocess) |

---

## 2. Critical Implementation Rules

### 2.1 어댑터 패턴 필수 (ADR-005)

- **모든 외부 라이브러리(AutoRAG, RAGAS, Promptfoo, S3/MinIO)는 Adapter 패턴으로 격리한다**
- 비즈니스 로직(`modules/`)에서 외부 라이브러리를 직접 import하지 않는다
- 외부 라이브러리 import는 `core/adapters/` 에서만 허용한다
- 어댑터 클래스: `AutoRAGAdapter`, `RAGASAdapter`, `PromptfooAdapter`, `StorageAdapter`

### 2.2 내부 스키마 필수 사용 (ADR-002)

- **모든 모듈 간 데이터 교환은 Pydantic v2 내부 스키마를 경유한다**
- 내부 스키마: `TestCase`, `TestSuite`, `EvaluationResult`, `MetricScores`, `OptimizationResult`, `PipelineStatus`
- 외부 형식(Parquet, RAGAS Dataset, Promptfoo YAML/JSON)은 어댑터 계층에서만 변환한다
- 스키마 경로: `core/schemas/`

### 2.3 모듈 간 통신 규칙 (ADR-003)

- **내부 모듈 간**: 동기 함수 호출 (Service 레이어)
- **REST API**: Streamlit → FastAPI 경계에서만 사용
- **모듈 간 직접 import 금지**: `modules/m1/` → `modules/m2/` 직접 import 불가. 반드시 `core/`를 경유
- **의존성 방향**: `app` → `modules` → `core` (단방향만 허용)

### 2.4 Celery 작업 데이터 전달 규칙 (ADR-006)

- **Celery 작업 인자로 대용량 데이터를 직접 전달하지 않는다**
- S3 파일 경로(artifact_path)만 전달하고 Worker가 S3에서 직접 읽는다
- 큐 라우팅: `m1.*` → generation, `m2.*` → evaluation, `m3.*` → optimization, `pipeline.*` → default
- JSON 직렬화, UTC 타임존, `task_track_started=True`, `task_acks_late=True`

### 2.5 에러 처리 계층 (ADR-008)

- **ARFBaseError 최상위 예외 클래스** (message, error_code, details 필드 포함)
- 모듈별 예외: `DataGenerationError`, `ValidationError`, `EvaluationError`, `RedTeamError`, `OptimizationError`, `PipelineError`
- 인프라 예외: `StorageError`, `ExternalServiceError`, `PromptfooExecutionError`, `PromptfooTimeoutError`, `LLMAPIError`, `CostLimitExceededError`
- FastAPI 전역 핸들러가 ARFBaseError를 HTTP 상태 코드(400/422/429/502/500)와 통합 에러 응답(APIResponse 형식)으로 변환
- 서비스 메서드에서 외부 예외를 잡아 도메인 예외로 변환 필수

### 2.6 구조화 로깅 (ADR-008)

- **structlog 기반 JSON 형식 로그** 출력
- 로그 포함 항목: 타임스탬프(ISO), 로그 레벨, 컨텍스트 변수
- 로그 레벨은 `Settings.log_level`에 따라 필터링
- 시스템 로그 보존: 30일, 로그 로테이션 적용

### 2.7 LLM API 비용 추적 (ADR-008)

- **모든 LLM API 호출은 LLMCostTracker를 통해 비용을 기록한다**
- `track_call(module, operation, provider, model, input_tokens, output_tokens)` 메서드 사용
- `check_budget(pipeline_run_id, limit_usd)` 메서드로 비용 상한 초과 검사
- 비용 상한 초과 시 `CostLimitExceededError` 예외 발생
- LLM 비용 기록 보존: 1년

### 2.8 성능 계측 필수 (NFR)

- **LLM API 호출 시간과 시스템 처리 시간을 분리 측정한다**
- 함수 데코레이터 또는 컨텍스트 매니저 형태로 처리 시간 기록
- 기록된 시간은 structlog을 통해 구조화된 JSON으로 출력
- NFR 기준: 시스템 처리 시간 기준 (LLM API 호출 시간 제외)

### 2.9 테스트 규칙

- **TDD 필수**: red → green → refactor 순서
- 테스트 프레임워크: pytest + pytest-asyncio
- 커버리지 목표: 80% 이상
- 테스트 명령어: `pytest --cov=app --cov=core --cov=modules --cov-report=term-missing`
- 단위 테스트: 모든 Service, Adapter, Schema에 대해 작성
- 통합 테스트: API 엔드포인트, DB 접근에 대해 작성
- 인수 테스트: Story AC 기반, `tests/acceptance/`에 배치
- **Mock은 외부 서비스(LLM API, AutoRAG, RAGAS, Promptfoo, S3)에만 허용**
- 내부 모듈 간은 실제 객체 사용

---

## 3. Code Patterns

### 3.1 API 통합 응답 구조 (APIResponse)

```python
# core/schemas/response.py
from pydantic import BaseModel
from typing import Any, Generic, TypeVar, Optional

T = TypeVar("T")

class APIResponse(BaseModel, Generic[T]):
    status: str  # "success" | "error"
    data: Optional[T] = None
    error: Optional[dict] = None  # {"code": str, "message": str, "details": dict}
    metadata: Optional[dict] = None  # 페이지네이션, 실행 시간 등
```

### 3.2 어댑터 클래스 패턴

```python
# core/adapters/{library}_adapter.py
class SomeAdapter:
    """외부 라이브러리를 래핑. 내부 스키마만 입출력으로 사용."""

    def internal_to_external(self, data: InternalSchema) -> ExternalFormat:
        """내부 스키마 → 외부 형식 변환"""
        ...

    def external_to_internal(self, data: ExternalFormat) -> InternalSchema:
        """외부 형식 → 내부 스키마 변환"""
        ...

    def execute(self, config: dict) -> InternalSchema:
        """외부 라이브러리 실행. 실패 시 도메인 예외로 변환."""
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

### 3.3 서비스 에러 핸들링 패턴

```python
# modules/m{n}/service.py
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

### 3.4 Pydantic v2 모델 패턴

```python
from pydantic import BaseModel, Field, field_validator
from uuid import UUID, uuid4
from datetime import datetime

class DomainModel(BaseModel):
    id: UUID = Field(default_factory=uuid4)
    name: str = Field(..., min_length=1)
    created_at: datetime = Field(default_factory=datetime.utcnow)

    @field_validator("name")
    @classmethod
    def validate_name(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("이름은 빈 문자열일 수 없습니다")
        return v.strip()
```

### 3.5 Celery 작업 패턴

```python
# core/tasks/mn_tasks.py
@celery_app.task(
    bind=True,
    name="mn.operation",
    autoretry_for=(ConnectionError, TimeoutError),
    retry_backoff=True,
    retry_backoff_max=600,
    retry_jitter=True,
    max_retries=3,
)
def run_operation(self, artifact_path: str, config: dict) -> dict:
    """비동기 작업. 데이터는 S3 경로로 전달."""
    ...
```

---

## 4. Testing Rules

| 구분 | 위치 | 대상 | Mock 허용 |
|------|------|------|----------|
| 단위 테스트 | `tests/unit/` | Service, Adapter, Schema, Exception | 외부 서비스만 Mock |
| 통합 테스트 | `tests/integration/` | API 엔드포인트, DB 접근, 서비스 간 연동 | 외부 서비스만 Mock |
| 인수 테스트 | `tests/acceptance/` | Story AC 기반, 사용자 시나리오 | 외부 서비스만 Mock |
| E2E 테스트 | `tests/e2e/` | Epic 완료 시 전체 흐름 | 가능하면 실제 호출 |

**테스트 파일 1:1 대응 규칙:**
- `core/schemas/test_case.py` → `tests/unit/core/test_schemas.py`
- `core/adapters/autorag_adapter.py` → `tests/unit/core/test_adapters.py`
- `modules/m1/service.py` → `tests/unit/modules/test_m1_service.py`

**필수 테스트 항목:**
- Pydantic 스키마 유효성 검증 (필수 필드, 범위, 타입)
- 어댑터 변환 정확성 (내부 → 외부, 외부 → 내부)
- 예외 계층 동작 (ARFBaseError 하위 예외 발생/전파)
- API 응답 형식 (APIResponse 구조 준수)
- DI 배선 검증 (의존성 주입이 올바르게 연결되는지)

---

## 5. Naming Conventions

| 대상 | 규칙 | 예시 |
|------|------|------|
| Python 파일명 | snake_case | `test_case.py`, `autorag_adapter.py` |
| Python 클래스명 | PascalCase | `TestCase`, `AutoRAGAdapter` |
| Python 함수/메서드명 | snake_case | `generate_test_cases`, `run_evaluation` |
| Python 상수 | UPPER_SNAKE_CASE | `MAX_RETRIES`, `DEFAULT_TIMEOUT` |
| API 엔드포인트 | kebab-case, `/api/v1/` 접두사 | `/api/v1/transfer/testcases` |
| DB 테이블명 | snake_case, 복수형 | `test_suites`, `evaluation_runs` |
| DB 컬럼명 | snake_case | `created_at`, `artifact_path` |
| Celery 작업명 | 모듈.동작 | `m1.generate`, `m2.evaluate`, `pipeline.run_full` |
| S3 경로 | kebab-case | `datasets/`, `test-suites/`, `evaluations/` |
| 환경 변수 | UPPER_SNAKE_CASE | `DATABASE_URL`, `OPENAI_API_KEY` |
| Pydantic 모델 | PascalCase, 도메인 의미 반영 | `TestCase`, `MetricScores` |

---

## 6. Directory Structure

```
tips-arf2/
├── docker-compose.yml              # 전체 서비스 구성
├── Dockerfile                      # FastAPI + Node.js 런타임 (multi-stage)
├── Dockerfile.streamlit             # Streamlit 프론트엔드
├── Dockerfile.worker                # Celery Worker
├── requirements.txt                 # Python 의존성
├── .env.example                     # 환경 변수 템플릿
├── pyproject.toml                   # 프로젝트 설정, ruff, black, pytest
├── alembic.ini                      # DB 마이그레이션 설정
├── alembic/                         # DB 마이그레이션 스크립트
│   ├── env.py
│   └── versions/
│
├── app/                             # FastAPI 애플리케이션 진입점
│   ├── __init__.py
│   ├── main.py                      # FastAPI 앱 생성, 미들웨어, 라우터 등록
│   ├── error_handlers.py            # 전역 예외 핸들러
│   ├── dependencies.py              # FastAPI 의존성 주입
│   └── api/                         # API 라우터
│       ├── __init__.py
│       ├── v1/
│       │   ├── __init__.py
│       │   ├── transfer.py          # /api/v1/transfer/* (API-001~003)
│       │   ├── pipeline.py          # /api/v1/pipeline/* (API-004~005)
│       │   ├── m1.py                # /api/v1/m1/* (M1 모듈 전용)
│       │   ├── m2.py                # /api/v1/m2/* (M2 모듈 전용)
│       │   ├── m3.py                # /api/v1/m3/* (M3 모듈 전용)
│       │   └── settings.py          # /api/v1/settings/*
│       └── router.py                # 라우터 통합
│
├── core/                            # 핵심 공유 계층
│   ├── __init__.py
│   ├── config.py                    # Pydantic Settings (환경 변수)
│   ├── exceptions.py                # 예외 클래스 계층
│   ├── logging.py                   # structlog 설정
│   ├── database.py                  # async 세션 팩토리, engine
│   │
│   ├── schemas/                     # Pydantic v2 내부 스키마
│   │   ├── __init__.py
│   │   ├── test_case.py             # TestCase, TestSuite, TestType, ValidationStatus
│   │   ├── evaluation_result.py     # EvaluationResult, MetricScores, SecurityFinding
│   │   ├── optimization_result.py   # OptimizationResult, TrialResult, WeakPoint
│   │   ├── pipeline.py              # PipelineConfig, PipelineStatus, PipelineStage
│   │   └── response.py              # APIResponse (통합 응답 구조)
│   │
│   ├── models/                      # SQLAlchemy ORM 모델
│   │   ├── __init__.py
│   │   ├── base.py                  # DeclarativeBase, 공통 믹스인 (id UUID PK, created_at, updated_at)
│   │   ├── experiment.py            # experiments 테이블
│   │   ├── test_suite.py            # test_suites 테이블
│   │   ├── evaluation_run.py        # evaluation_runs 테이블
│   │   ├── optimization_run.py      # optimization_runs 테이블
│   │   ├── pipeline_run.py          # pipeline_runs 테이블
│   │   └── cost.py                  # llm_cost_tracking 테이블
│   │
│   ├── adapters/                    # 외부 라이브러리 어댑터
│   │   ├── __init__.py
│   │   ├── autorag_adapter.py       # AutoRAG v0.3.21 래퍼
│   │   ├── ragas_adapter.py         # RAGAS v0.4.3 래퍼
│   │   ├── promptfoo_adapter.py     # Promptfoo v0.120.x CLI 래퍼
│   │   └── storage_adapter.py       # S3/MinIO boto3 래퍼
│   │
│   ├── tasks/                       # Celery 작업 정의
│   │   ├── __init__.py
│   │   ├── celery_app.py            # Celery 인스턴스 + 설정
│   │   ├── m1_tasks.py              # M1 비동기 작업
│   │   ├── m2_tasks.py              # M2 비동기 작업
│   │   ├── m3_tasks.py              # M3 비동기 작업
│   │   └── pipeline_tasks.py        # 파이프라인 오케스트레이션
│   │
│   └── middleware/                   # 미들웨어
│       ├── __init__.py
│       └── cost_tracker.py          # LLM 비용 추적 (LLMCostTracker)
│
├── modules/                         # 비즈니스 로직 모듈
│   ├── __init__.py
│   │
│   ├── m1/                          # 합성데이터 생성 모듈
│   │   ├── __init__.py
│   │   ├── service.py               # M1Service (생성, 검증, 전달)
│   │   ├── generator.py             # 데이터 생성 로직
│   │   ├── validator.py             # 품질 검증 로직 (RAGAS 기반)
│   │   ├── templates.py             # 기본 템플릿 관리
│   │   └── schemas.py               # M1 전용 요청/응답 스키마
│   │
│   ├── m2/                          # 테스트 자동화 모듈
│   │   ├── __init__.py
│   │   ├── service.py               # M2Service (평가, RED팀, 대시보드)
│   │   ├── evaluator.py             # RAGAS 기반 메트릭 평가
│   │   ├── redteam.py               # Promptfoo 기반 RED팀 테스트
│   │   ├── custom_metrics.py        # NDCG, Context F1 자체 구현
│   │   └── schemas.py               # M2 전용 요청/응답 스키마
│   │
│   └── m3/                          # LLM/RAG 최적화 모듈
│       ├── __init__.py
│       ├── service.py               # M3Service (최적화, 분석, 피드백)
│       ├── optimizer.py             # AutoRAG 기반 최적화 실행
│       ├── analyzer.py              # 약점 분석, 피드백 생성
│       └── schemas.py               # M3 전용 요청/응답 스키마
│
├── frontend/                        # Streamlit 프론트엔드
│   ├── app.py                       # Streamlit 앱 진입점
│   ├── api_client.py                # FastAPI HTTP 클라이언트
│   ├── pages/
│   │   ├── 1_dashboard.py           # 메인 대시보드
│   │   ├── 2_data_generation.py     # M1 합성데이터 생성
│   │   ├── 3_test_evaluation.py     # M2 테스트 실행/결과
│   │   ├── 4_optimization.py        # M3 최적화 관리
│   │   └── 5_settings.py            # 설정 (API 키, Provider)
│   ├── components/                  # 재사용 Streamlit 컴포넌트
│   │   ├── charts.py                # Plotly/Altair 차트
│   │   ├── tables.py                # 데이터 테이블
│   │   └── status.py                # 상태 표시 컴포넌트
│   └── utils.py                     # 프론트엔드 유틸리티
│
├── tests/                           # 테스트
│   ├── conftest.py                  # 공통 픽스처
│   ├── unit/
│   │   ├── core/
│   │   │   ├── test_schemas.py
│   │   │   ├── test_adapters.py
│   │   │   └── test_exceptions.py
│   │   ├── modules/
│   │   │   ├── test_m1_service.py
│   │   │   ├── test_m2_service.py
│   │   │   └── test_m3_service.py
│   │   └── test_tasks.py
│   ├── integration/
│   │   ├── test_api_transfer.py
│   │   ├── test_api_pipeline.py
│   │   └── test_database.py
│   ├── acceptance/                  # ATDD 인수 테스트 (Story별 생성)
│   └── e2e/                         # E2E 통합 테스트
│
├── scripts/                         # 유틸리티 스크립트
│   ├── init_db.py                   # DB 초기화
│   ├── seed_templates.py            # 기본 템플릿 시드 데이터
│   └── health_check.py              # 헬스 체크
│
└── _bmad-output/                    # 기획 산출물
    ├── project-context.md           # 본 문서
    └── planning-artifacts/
        ├── prd.md
        ├── architecture.md
        └── epics.md
```

**디렉토리 배치 규칙:**
- 새 어댑터는 `core/adapters/` 에 생성
- 새 스키마는 `core/schemas/` 에 생성
- 새 ORM 모델은 `core/models/` 에 생성
- 모듈별 비즈니스 로직은 `modules/m{n}/` 에 생성
- 테스트 파일은 소스와 1:1 대응 (`core/schemas/test_case.py` → `tests/unit/core/test_schemas.py`)
- Celery 작업은 `core/tasks/` 에 정의, 비즈니스 로직 직접 포함 금지 (Service 호출만)

---

## 7. Data Architecture

### 7.1 내부 표준 스키마

| 스키마 | 파일 | 주요 모델 |
|--------|------|----------|
| TestCase | `core/schemas/test_case.py` | TestType, ValidationStatus, TestCaseInput, TestCaseExpectedOutput, TestCaseMetadata, TestCase, TestSuite |
| EvaluationResult | `core/schemas/evaluation_result.py` | MetricScores(6개 메트릭, 0.0~1.0), SecurityFinding, EvaluationResult, EvaluationSummary |
| OptimizationResult | `core/schemas/optimization_result.py` | TrialResult, WeakPoint, SuggestedTestCase, OptimizationResult |
| Pipeline | `core/schemas/pipeline.py` | PipelineStage, PipelineConfig, PipelineStatus |
| Response | `core/schemas/response.py` | APIResponse[T] (Generic) |

### 7.2 PostgreSQL 테이블

| 테이블 | 용도 | 보존 정책 |
|--------|------|----------|
| experiments | 실험 메타데이터 | 무기한 |
| test_suites | TestSuite 메타데이터 + S3 경로 | 무기한 |
| evaluation_runs | 평가 실행 메타데이터 + 집계 메트릭(JSONB) | 무기한 |
| optimization_runs | 최적화 실행 메타데이터 + best_config/weak_points(JSONB) | 무기한 |
| pipeline_runs | 파이프라인 실행 상태/진행률 | 무기한 |
| templates | Agent 유형별 기본 템플릿 + 커스텀 템플릿 | 무기한 |
| llm_cost_tracking | LLM API 호출 비용 기록 | 1년 |

### 7.3 S3 버킷 구조

```
tips-arf2/
├── datasets/{experiment_id}/        # M1 생성 데이터 (Parquet)
├── test-suites/{suite_id}.json      # M1→M2 전달 TestSuite
├── evaluations/{evaluation_id}/     # M2 평가 결과 상세 (JSON)
├── optimizations/{optimization_id}/ # M3 최적화 결과 (Trial JSON, best YAML)
└── configs/{config_id}.yaml         # 사용자 설정 파일
```

### 7.4 데이터 형식 변환 흐름

```
내부 스키마 (Pydantic)
    │
    ├──► AutoRAG Parquet       (autorag_adapter)
    │    ├── qa.parquet (question, answer, retrieval_gt)
    │    └── corpus.parquet (doc_id, contents, metadata)
    │
    ├──► RAGAS Dataset          (ragas_adapter)
    │    ├── SingleTurnSample(user_input, response, reference, ...)
    │    └── EvaluationDataset([SingleTurnSample, ...])
    │
    └──► Promptfoo YAML         (promptfoo_adapter)
         ├── targets: [{id, label, config}]
         ├── redteam: {plugins, strategies, numTests}
         └── output: JSON → SecurityFinding[]
```

---

## 8. External Services Integration

| 외부 서비스 | 어댑터 | 통합 방식 | 실패 처리 |
|-----------|--------|----------|----------|
| AutoRAG v0.3.21 | AutoRAGAdapter | Python 직접 호출 | DataGenerationError / OptimizationError |
| RAGAS v0.4.3 | RAGASAdapter | Python evaluate()/ascore() | EvaluationError |
| Promptfoo v0.120.x | PromptfooAdapter | CLI subprocess | PromptfooExecutionError / PromptfooTimeoutError |
| LLM Provider (OpenAI/Anthropic) | 직접 (각 모듈에서) | HTTP REST/JSON | LLMAPIError, 재시도 3회 + 지수 백오프 |
| S3/MinIO | StorageAdapter | boto3 S3 호환 API | StorageError, 재시도 3회 |
| PostgreSQL | SQLAlchemy async | TCP, asyncpg | 연결 풀 재시도 |
| Redis | Celery broker/backend | TCP | 자동 재연결 |

---

## 9. Security Rules

- API 키(OpenAI, Anthropic)는 환경 변수 또는 `SecretStr`로 관리, UI에서 마스킹 처리
- CORS: `Settings.cors_origins` 기반 화이트리스트 (기본값: `http://localhost:8501`)
- RED팀 테스트: 별도 Celery 큐(evaluation)에서 격리 실행, 테스트 환경 메타데이터 기록
- MinIO Python SDK(minio) 사용 금지, boto3 S3 호환 API만 사용

---

## 10. NFR Performance Targets

| ID | 항목 | 목표값 | 측정 기준 |
|----|------|--------|----------|
| NFR-P01 | 합성데이터 생성 속도 | 300ms/건 이하 | 시스템 처리 시간 (LLM API 호출 시간 제외) |
| NFR-P02 | 합성데이터 검증 정확도 | F1 >= 0.9 | 전문가 수동 검증 대비 |
| NFR-P03 | 테스트 처리 속도 | 300ms/건 이하 | 시스템 처리 시간 (LLM API 호출 시간 제외) |
| NFR-P04 | 테스트 정확도 | Loss <= 0.1 | 전문가 수동 평가 대비 |
| NFR-P05 | 최적화 처리 속도 | 3분/Trial 이하 | 단일 Trial 평균 탐색 시간 |
| NFR-P06 | 최적화 개선도 | 5% 이상 | 최적화 전 대비 후의 메트릭 개선율 |
| - | API 응답 시간 | 500ms 이내 | 단순 조회 API |
| - | 대시보드 로딩 | 3초 이내 | 페이지 초기 로딩 |
| - | 동시 사용자 | 최소 5명 | - |

---

*-- 문서 끝 --*
