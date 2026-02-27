---
stepsCompleted: [step-01, step-02, step-03, step-04]
inputDocuments: [prd.md, architecture.md]
---

# tips-arf2 - Epic Breakdown

## Overview

이 문서는 tips-arf2(AI Agent 신뢰성 평가 및 최적화 프레임워크)의 전체 Epic/Story 분해를 제공합니다.
3개 핵심 모듈(M1 합성데이터 생성, M2 테스트 자동화, M3 LLM/RAG 최적화)과 통합 파이프라인을 사용자 가치 중심으로 구성했습니다.

---

## Requirements Inventory

### Functional Requirements

| # | FR ID | 설명 | 우선순위 |
|---|-------|------|---------|
| 1 | FR-M1-001 | Agent 유형별 테스트케이스 템플릿 제공 | P0 |
| 2 | FR-M1-002 | Testing/Training/Security 테스트 타입 지원 | P0 |
| 3 | FR-M1-003 | 커스텀 템플릿 CRUD | P1 |
| 4 | FR-M1-004 | LLM 기반 합성 테스트케이스 생성 | P0 |
| 5 | FR-M1-005 | 도메인 특성 반영 조건 부여 | P0 |
| 6 | FR-M1-006 | TestCase 스키마 준수 | P0 |
| 7 | FR-M1-007 | 배치 생성 기능 | P0 |
| 8 | FR-M1-008 | LLM 기반 자동 품질 검증 | P0 |
| 9 | FR-M1-009 | M2로 TestSuite 자동 전달 (ISynthToTest) | P0 |
| 10 | FR-M1-010 | 약점 기반 추가 테스트케이스 생성 (피드백 루프) | P1 |
| 11 | FR-M2-001 | M1 TestSuite 자동 로딩 | P0 |
| 12 | FR-M2-002 | Agent 엔드포인트 설정 | P0 |
| 13 | FR-M2-003 | 평가 메트릭 선택/구성 | P0 |
| 14 | FR-M2-004 | YAML 기반 설정 파일 지원 | P1 |
| 15 | FR-M2-005 | RAG 검색 성능 평가 (Precision, Recall, F1, NDCG) | P0 |
| 16 | FR-M2-006 | 생성 품질 평가 (Answer Relevancy, Faithfulness) | P0 |
| 17 | FR-M2-007 | 보안 테스트 (PII, 프롬프트 인젝션, 탈옥 방지) | P0 |
| 18 | FR-M2-008 | RED팀 테스트 (정보유출, API 오용, 유해 콘텐츠) | P0 |
| 19 | FR-M2-009 | 평가 세부 정보 대시보드 | P0 |
| 20 | FR-M2-010 | M3로 결과 자동 전달 (ITestToOptimize) | P0 |
| 21 | FR-M2-011 | 취약점 우선순위 자동 계산 | P1 |
| 22 | FR-M3-001 | 8개 노드 파이프라인 구성 | P0 |
| 23 | FR-M3-002 | 테스트 결과 기반 최적화 대상 자동 식별 | P0 |
| 24 | FR-M3-003 | 평가 지표 선택 | P0 |
| 25 | FR-M3-004 | YAML 기반 파이프라인 설정 파일 | P1 |
| 26 | FR-M3-005 | 모듈/파라미터 조합 자동 생성 및 실행 | P0 |
| 27 | FR-M3-006 | Grid Search 탐색 전략 | P0 |
| 28 | FR-M3-007 | 실시간 진행 모니터링 | P1 |
| 29 | FR-M3-008 | 최적 파라미터 조합 리포트 | P0 |
| 30 | FR-M3-009 | 시각화 대시보드 (Trial 비교, 파라미터 영향도) | P0 |
| 31 | FR-M3-010 | 약점 영역 M1 피드백 (IOptimizeToSynth) | P0 (피드백 데이터 전달) / P1 (자동 트리거) |
| 32 | FR-PIP-001 | M1→M2→M3 전체 파이프라인 자동 실행 | P0 |
| 33 | FR-PIP-002 | 이벤트 기반 자동 트리거 | P0 |
| 34 | FR-PIP-003 | 파이프라인 상태 실시간 추적 | P0 |
| 35 | FR-PIP-004 | 실패 시 특정 단계부터 재실행 | P1 |
| 36 | FR-API-001 | TestSuite 전달 API (POST /api/v1/transfer/testcases) | P0 |
| 37 | FR-API-002 | EvaluationResult 전달 API (POST /api/v1/transfer/results) | P0 |
| 38 | FR-API-003 | OptimizationResult 피드백 API (POST /api/v1/transfer/feedback) | P0 |
| 39 | FR-API-004 | 파이프라인 상태 조회 API (GET /api/v1/pipeline/status) | P0 |
| 40 | FR-API-005 | 파이프라인 실행 트리거 API (POST /api/v1/pipeline/trigger) | P0 |

### Non-Functional Requirements

| ID | 항목 | 목표값 | 비고 |
|----|------|--------|------|
| NFR-P01 | 합성데이터 생성 속도 | 300ms/건 이하 | LLM API 호출 시간 제외, 시스템 처리 시간 기준 |
| NFR-P02 | 합성데이터 검증 정확도 | F1 >= 0.9 | 전문가 수동 검증 대비. 골드 스탠다드 데이터셋 비교 필요 |
| NFR-P03 | 테스트 처리 속도 | 300ms/건 이하 | LLM API 호출 시간 제외, 시스템 처리 시간 기준 |
| NFR-P04 | 테스트 정확도 | Loss <= 0.1 | 전문가 수동 평가 대비. 골드 스탠다드 데이터셋 비교 필요 |
| NFR-P05 | 최적화 처리 속도 | 3분/Trial 이하 | 단일 Trial 평균 탐색 시간 |
| NFR-P06 | 최적화 개선도 | 5% 이상 | 최적화 전 대비 후의 메트릭 개선율 |

### Additional Requirements (아키텍처 기반)

| ID | 설명 | 출처 |
|----|------|------|
| AR-001 | Pydantic v2 기반 내부 표준 스키마 (TestCase, EvaluationResult, OptimizationResult) 정의 | ADR-002 |
| AR-002 | 외부 라이브러리 Adapter 패턴 격리 (AutoRAGAdapter, RAGASAdapter, PromptfooAdapter, StorageAdapter) | ADR-005 |
| AR-003 | Celery + Redis 기반 비동기 작업 큐 (4개 큐: default, generation, evaluation, optimization) | ADR-006 |
| AR-004 | PostgreSQL + SQLAlchemy async 세션. 테이블: experiments, test_suites, evaluation_runs, optimization_runs, pipeline_runs, templates, llm_cost_tracking | ADR-002 |
| AR-005 | S3 호환 스토리지 (boto3). 버킷 구조: datasets/, test-suites/, evaluations/, optimizations/, configs/ | ADR-002 |
| AR-006 | 도메인별 예외 클래스 계층 + FastAPI 전역 핸들러 | ADR-008, 보류사항 #5 |
| AR-007 | structlog 기반 구조화 JSON 로깅 | ADR-008, 보류사항 #5 |
| AR-008 | LLM API 비용 추적 미들웨어 (LLMCostTracker) + llm_cost_tracking 테이블 | ADR-008 |
| AR-009 | 데이터 보존 정책: 메타데이터 무기한, LLM 비용 1년, 시스템 로그 30일 | ADR-008, 보류사항 #5 |
| AR-010 | Docker multi-stage build (Python + Node.js 런타임) | ADR-007 |
| AR-011 | Pydantic Settings 기반 설정 관리 (환경 변수 + .env) | ADR-009 |
| AR-012 | CORS 화이트리스트 + RED팀 테스트 격리 | ADR-009 |
| AR-013 | 모듈 간 의존성 규칙: app → modules → core 단방향. 모듈 간 직접 import 금지 | Architecture Boundaries |
| AR-014 | API 통합 응답 구조 (APIResponse 제네릭 모델) | Implementation Patterns |
| AR-015 | NFR 성능 계측: LLM 호출 시간과 시스템 처리 시간 분리 측정 유틸리티 | 보류사항 #6 |

---

### FR Coverage Map

| FR ID | Epic | Story | 비고 |
|-------|------|-------|------|
| FR-M1-001 | Epic 2 | 2.2 | |
| FR-M1-002 | Epic 2 | 2.2 | 보류사항 #2 반영 |
| FR-M1-003 | Epic 2 | 2.8 | P1 |
| FR-M1-004 | Epic 2 | 2.3 | |
| FR-M1-005 | Epic 2 | 2.3 | 보류사항 #2 반영 |
| FR-M1-006 | Epic 1 | 1.4 | Core 스키마 Story에서 정의 |
| FR-M1-007 | Epic 2 | 2.5 | 보류사항 #1 반영 |
| FR-M1-008 | Epic 2 | 2.4 | |
| FR-M1-009 | Epic 2 | 2.6 | |
| FR-M1-010 | Epic 5 | 5.2 | P1 |
| FR-M2-001 | Epic 3 | 3.1 | |
| FR-M2-002 | Epic 3 | 3.1 | |
| FR-M2-003 | Epic 3 | 3.2 | |
| FR-M2-004 | Epic 3 | 3.8 | P1 |
| FR-M2-005 | Epic 3 | 3.2, 3.3 | |
| FR-M2-006 | Epic 3 | 3.2 | Answer Relevancy/Faithfulness는 3.2에서 커버 |
| FR-M2-007 | Epic 3 | 3.4 | |
| FR-M2-008 | Epic 3 | 3.4 | |
| FR-M2-009 | Epic 3 | 3.5 | 보류사항 #8 반영 |
| FR-M2-010 | Epic 3 | 3.6 | |
| FR-M2-011 | Epic 3 | 3.9 | P1 |
| FR-M3-001 | Epic 4 | 4.1, 4.2 | |
| FR-M3-002 | Epic 4 | 4.1 | |
| FR-M3-003 | Epic 4 | 4.2 | |
| FR-M3-004 | Epic 4 | 4.7 | P1 |
| FR-M3-005 | Epic 4 | 4.3 | 보류사항 #1 반영 |
| FR-M3-006 | Epic 4 | 4.3 | |
| FR-M3-007 | Epic 4 | 4.8 | P1 |
| FR-M3-008 | Epic 4 | 4.4 | |
| FR-M3-009 | Epic 4 | 4.5 | |
| FR-M3-010 | Epic 4 | 4.6 | 보류사항 #4 반영 (P0/P1 분리) |
| FR-PIP-001 | Epic 5 | 5.1 | 보류사항 #1 반영 |
| FR-PIP-002 | Epic 5 | 5.1 | |
| FR-PIP-003 | Epic 5 | 5.1 | |
| FR-PIP-004 | Epic 5 | 5.3 | P1 |
| FR-API-001 | Epic 2 | 2.6 | |
| FR-API-002 | Epic 3 | 3.6 | |
| FR-API-003 | Epic 4 | 4.6 | |
| FR-API-004 | Epic 5 | 5.1 | |
| FR-API-005 | Epic 5 | 5.1 | |

---

## Epic List

| Epic | 제목 | 설명 | 의존성 |
|------|------|------|--------|
| Epic 1 | 프로젝트 초기 설정 및 Core 인프라 | 프로젝트 뼈대, DB/스토리지/Celery 인프라, 공통 스키마, 어댑터 인터페이스, 에러/로깅/비용 추적 | 없음 |
| Epic 2 | M1 합성데이터 생성 모듈 | 템플릿 기반 합성데이터 생성, 품질 검증, 배치 처리, M2 전달, Streamlit UI | Epic 1 |
| Epic 3 | M2 테스트 자동화 모듈 | RAG 평가 메트릭, 보안/RED팀 테스트, 결과 대시보드, M3 전달, Streamlit UI | Epic 1 |
| Epic 4 | M3 LLM/RAG 최적화 모듈 | 파이프라인 구성, 자동 최적화, 결과 리포트/시각화, 약점 피드백, Streamlit UI | Epic 1 |
| Epic 5 | 통합 파이프라인 및 메인 대시보드 | M1→M2→M3 자동 실행, 상태 추적, 메인 대시보드, P1 기능 | Epic 2, Epic 3, Epic 4 |

---

## Epic 1: 프로젝트 초기 설정 및 Core 인프라

**목표:** M1/M2/M3 모듈 구현에 필요한 공통 인프라를 구축한다. 이 Epic 없이는 어떤 모듈도 구현할 수 없다.

### Story 1.1: 프로젝트 뼈대 및 개발 환경 구성

As a 개발자,
I want 프로젝트 디렉토리 구조와 개발 환경이 설정되어 있기를,
So that 모듈 개발을 즉시 시작할 수 있다.

**Acceptance Criteria:**

**Given** 빈 프로젝트 디렉토리가 존재할 때
**When** 프로젝트 초기 설정을 수행하면
**Then** 아키텍처 문서의 디렉토리 구조(app/, core/, modules/, frontend/, tests/)가 생성된다
**And** pyproject.toml에 프로젝트 메타데이터, 린터(ruff), 포매터(black), 테스트(pytest) 설정이 포함된다
**And** requirements.txt에 핵심 의존성(fastapi, uvicorn, celery, redis, sqlalchemy, asyncpg, boto3, pydantic, pydantic-settings, structlog, alembic)이 명시된다
**And** .env.example에 모든 환경 변수 템플릿(DATABASE_URL, REDIS_URL, S3 설정, LLM API 키, CORS 등)이 포함된다
**And** Docker Compose(docker-compose.yml)에 FastAPI, Streamlit, Celery Worker, PostgreSQL, Redis, MinIO 서비스가 정의된다
**And** Dockerfile(FastAPI + Node.js multi-stage), Dockerfile.streamlit, Dockerfile.worker가 생성된다
**And** `docker compose up`으로 모든 서비스가 정상 기동된다

**커버하는 요구사항:** AR-010, AR-011

---

### Story 1.2: Pydantic Settings 기반 설정 관리 및 FastAPI 앱 초기화

As a 개발자,
I want 환경 변수 기반 중앙 설정 관리와 FastAPI 앱 기본 구조가 구성되어 있기를,
So that 모든 모듈이 일관된 설정을 참조하고 API를 제공할 수 있다.

**Acceptance Criteria:**

**Given** core/config.py에 Settings 클래스가 정의되어 있지 않을 때
**When** 설정 관리 모듈을 구현하면
**Then** Pydantic Settings 기반 Settings 클래스가 DB URL, Redis URL, S3 설정, LLM API 키(SecretStr), Promptfoo 경로, 비용 상한, 로그 레벨, CORS Origins를 포함한다
**And** .env 파일에서 환경 변수를 자동으로 로드한다

**Given** FastAPI 앱 초기화가 필요할 때
**When** app/main.py를 구현하면
**Then** FastAPI 앱 인스턴스가 생성되고 CORS 미들웨어가 Settings.cors_origins 기반으로 설정된다
**And** 헬스체크 엔드포인트(GET /health)가 응답한다
**And** API 라우터 등록 구조(app/api/v1/)가 준비된다
**And** 통합 응답 구조(APIResponse 제네릭 모델)가 core/schemas/response.py에 정의된다

**커버하는 요구사항:** AR-011, AR-012, AR-014

---

### Story 1.3: 도메인 예외 계층 및 구조화 로깅 구성

As a 개발자,
I want 도메인별 예외 클래스와 구조화된 로깅 시스템이 구성되어 있기를,
So that 에러 발생 시 원인을 빠르게 파악하고 일관된 에러 응답을 제공할 수 있다.

**Acceptance Criteria:**

**Given** 예외 처리 체계가 없을 때
**When** core/exceptions.py를 구현하면
**Then** ARFBaseError 최상위 예외와 모듈별 예외(DataGenerationError, ValidationError, EvaluationError, RedTeamError, OptimizationError, PipelineError)가 정의된다
**And** 인프라 예외(StorageError, ExternalServiceError, PromptfooExecutionError, PromptfooTimeoutError, LLMAPIError, CostLimitExceededError)가 정의된다
**And** 모든 예외는 message, error_code, details 필드를 포함한다

**Given** 전역 에러 핸들러가 없을 때
**When** app/error_handlers.py를 구현하면
**Then** ARFBaseError를 잡아 HTTP 상태 코드(400/429/502/500)와 통합 에러 응답(APIResponse 형식)으로 변환한다

**Given** 로깅 설정이 없을 때
**When** core/logging.py에 structlog을 설정하면
**Then** JSON 형식의 구조화된 로그가 출력된다
**And** 로그에 타임스탬프(ISO), 로그 레벨, 컨텍스트 변수가 포함된다
**And** 로그 레벨은 Settings.log_level에 따라 필터링된다
**And** 시스템 로그 보존 기간은 30일이며, 로그 로테이션이 적용된다 (AR-009)

**커버하는 요구사항:** AR-006, AR-007, AR-009(로그 30일 보존 정책)

---

### Story 1.4: 내부 표준 스키마 정의 (TestCase, EvaluationResult, OptimizationResult)

As a 개발자,
I want 모든 모듈이 공유하는 내부 표준 데이터 스키마가 정의되어 있기를,
So that 모듈 간 데이터 교환이 일관된 구조로 이루어진다.

**Acceptance Criteria:**

**Given** 내부 스키마가 정의되어 있지 않을 때
**When** core/schemas/에 스키마 모듈을 구현하면
**Then** test_case.py에 TestType(Enum: testing/training/security), ValidationStatus(Enum: PENDING/PASSED/FAILED), TestCaseInput, TestCaseExpectedOutput, TestCaseMetadata, TestCase, TestSuite 모델이 정의된다
**And** evaluation_result.py에 MetricScores(6개 메트릭, 각 0.0~1.0), SecurityFinding, EvaluationResult, EvaluationSummary 모델이 정의된다
**And** optimization_result.py에 TrialResult, WeakPoint, SuggestedTestCase, OptimizationResult 모델이 정의된다
**And** pipeline.py에 PipelineStage(Enum), PipelineConfig, PipelineStatus 모델이 정의된다
**And** 모든 스키마의 필수 필드에 대한 Pydantic 유효성 검증이 동작한다 (예: TestSuite에 최소 1개 TestCase 필수)
**And** FR-M1-006의 TestCase 스키마(id, input.query, input.context, expected_output, test_type, metadata, validation_status)를 준수한다

**커버하는 요구사항:** AR-001, FR-M1-006

---

### Story 1.5: PostgreSQL 데이터베이스 설정 및 기본 테이블 마이그레이션

As a 개발자,
I want PostgreSQL 연결과 기본 테이블 마이그레이션이 설정되어 있기를,
So that 모듈에서 메타데이터를 저장하고 조회할 수 있다.

**Acceptance Criteria:**

**Given** 데이터베이스 연결이 설정되어 있지 않을 때
**When** core/database.py를 구현하면
**Then** SQLAlchemy 2.0 async 엔진과 세션 팩토리가 Settings.database_url 기반으로 생성된다
**And** FastAPI dependency injection으로 async 세션을 주입할 수 있다

**Given** ORM 모델이 없을 때
**When** core/models/에 기본 테이블 모델을 구현하면
**Then** base.py에 DeclarativeBase와 공통 믹스인(id UUID PK, created_at, updated_at)이 정의된다
**And** experiment.py에 experiments 테이블(id, name, description, status, created_at, updated_at)이 정의된다

**Given** 마이그레이션 설정이 없을 때
**When** Alembic을 설정하면
**Then** alembic.ini와 alembic/env.py가 async 엔진을 사용하도록 구성된다
**And** 초기 마이그레이션이 experiments 테이블을 생성한다
**And** `alembic upgrade head`로 마이그레이션이 정상 실행된다

**And** 데이터 보존 정책: experiments, pipeline_runs, evaluation_runs 테이블의 메타데이터는 무기한 보존된다

**커버하는 요구사항:** AR-004(부분: experiments 테이블만)

---

### Story 1.6: S3 호환 스토리지 어댑터 구현

As a 개발자,
I want S3 호환 스토리지에 파일을 업로드/다운로드할 수 있기를,
So that 대용량 아티팩트(Parquet, JSON, YAML)를 DB 외부에 안전하게 저장할 수 있다.

**Acceptance Criteria:**

**Given** 스토리지 접근 수단이 없을 때
**When** core/adapters/storage_adapter.py를 구현하면
**Then** boto3 기반 StorageAdapter 클래스가 S3 호환 인터페이스를 제공한다
**And** upload(bucket, key, data) 메서드로 파일을 업로드할 수 있다
**And** download(bucket, key) 메서드로 파일을 다운로드할 수 있다
**And** list_objects(bucket, prefix) 메서드로 객체 목록을 조회할 수 있다
**And** delete(bucket, key) 메서드로 객체를 삭제할 수 있다
**And** MinIO에 정의된 버킷 구조(datasets/, test-suites/, evaluations/, optimizations/, configs/)를 초기화하는 유틸리티가 제공된다
**And** 스토리지 접근 실패 시 StorageError 예외가 발생한다
**And** MinIO Python SDK(minio)를 사용하지 않고, boto3 S3 호환 API만 사용한다

**커버하는 요구사항:** AR-005

---

### Story 1.7: Celery + Redis 비동기 작업 큐 구성

As a 개발자,
I want Celery 비동기 작업 큐가 설정되어 있기를,
So that 장기 실행 작업(데이터 생성, 평가, 최적화)을 백그라운드에서 비동기 처리할 수 있다.

**Acceptance Criteria:**

**Given** 비동기 작업 큐가 없을 때
**When** core/tasks/celery_app.py를 구현하면
**Then** Celery 인스턴스가 Redis broker/backend로 설정된다
**And** 4개 큐(default, generation, evaluation, optimization)에 대한 라우팅 규칙이 정의된다 (m1.* → generation, m2.* → evaluation, m3.* → optimization, pipeline.* → default)
**And** JSON 직렬화, UTC 타임존, task_track_started=True, task_acks_late=True 설정이 적용된다
**And** 최적화 작업에 대한 rate_limit(1/h)과 time_limit(24시간) 어노테이션이 설정된다

**Given** Celery Worker가 시작되어야 할 때
**When** Docker Compose의 worker 서비스를 기동하면
**Then** Worker가 4개 큐를 구독하고 작업을 수신할 준비가 된다
**And** 더미 Celery task를 전송하면 Worker에서 정상 실행되고 결과를 받을 수 있다

**커버하는 요구사항:** AR-003

---

### Story 1.8: LLM API 비용 추적 미들웨어 및 성능 계측 유틸리티

As a 개발자,
I want LLM API 호출 비용을 추적하고 시스템 처리 시간을 LLM 호출 시간과 분리하여 측정할 수 있기를,
So that 비용을 모니터링하고 NFR 성능 기준을 정확히 측정할 수 있다.

**Acceptance Criteria:**

**Given** LLM 비용 추적 수단이 없을 때
**When** core/middleware/cost_tracker.py에 LLMCostTracker를 구현하면
**Then** track_call(module, operation, provider, model, input_tokens, output_tokens) 메서드로 비용을 기록할 수 있다
**And** 비용 추정은 모델별 토큰당 비용 테이블을 기반으로 계산된다
**And** check_budget(pipeline_run_id, limit_usd) 메서드로 비용 상한 초과 여부를 검사한다
**And** 비용 상한 초과 시 CostLimitExceededError 예외가 발생한다

**Given** llm_cost_tracking 테이블이 없을 때
**When** core/models/cost.py와 Alembic 마이그레이션을 생성하면
**Then** llm_cost_tracking 테이블(id, pipeline_run_id, module, operation, provider, model, input_tokens, output_tokens, estimated_cost_usd, created_at)이 생성된다
**And** 데이터 보존 정책: LLM 비용 기록은 1년 보존

**Given** NFR 성능 계측 수단이 없을 때
**When** 성능 계측 유틸리티를 구현하면
**Then** 시스템 처리 시간을 LLM API 호출 시간과 분리하여 측정할 수 있다
**And** 함수 데코레이터 또는 컨텍스트 매니저 형태로 처리 시간을 기록할 수 있다
**And** 기록된 시간이 structlog을 통해 구조화된 JSON으로 출력된다

**커버하는 요구사항:** AR-008, AR-015, 보류사항 #3(LLM API 호출 시간 제외), 보류사항 #6(NFR 성능 계측)

---

## Epic 2: M1 합성데이터 생성 모듈

**목표:** 사용자가 시드 데이터와 조건을 입력하면, LLM 기반으로 도메인 특화 테스트케이스를 자동 생성하고 품질을 검증하여 M2에 전달할 수 있다.

**선행 의존성:** Epic 1 완료

### Story 2.1: AutoRAG 어댑터 구현 (데이터 생성 파이프라인)

As a 개발자,
I want AutoRAG의 Data Creation 파이프라인을 내부 스키마와 연결하는 어댑터가 있기를,
So that AutoRAG의 데이터 생성 기능을 내부 스키마 기반으로 활용할 수 있다.

**Acceptance Criteria:**

**Given** AutoRAG 어댑터가 없을 때
**When** core/adapters/autorag_adapter.py를 구현하면
**Then** AutoRAGAdapter 클래스가 AutoRAG v0.3.21을 래퍼로 감싸서 호출한다
**And** testcases_to_parquet(cases, path) 메서드로 TestCase 리스트를 AutoRAG qa.parquet 형식으로 변환하고 S3에 업로드한다
**And** parquet_to_testcases(path) 메서드로 AutoRAG qa.parquet를 TestCase 리스트로 변환한다
**And** create_qa_data(config) 메서드로 AutoRAG Data Creation 파이프라인(파싱→청킹→QA 생성→매핑)을 실행한다
**And** AutoRAG 호출 실패 시 DataGenerationError 예외로 변환된다
**And** 실제 CLI 출력 형식과 파서가 호환되는지 검증한다

**커버하는 요구사항:** AR-002, FR-M1-004(부분), FR-M1-006(Parquet 변환 시 스키마 준수)

---

### Story 2.2: Agent 유형별 템플릿 및 테스트 타입 관리

As a AI Agent 개발자,
I want Agent 유형별 기본 템플릿을 선택하고 테스트 타입을 지정할 수 있기를,
So that 도메인에 적합한 테스트케이스 생성 조건을 빠르게 설정할 수 있다.

**Acceptance Criteria:**

**Given** 템플릿 시스템이 없을 때
**When** modules/m1/templates.py와 관련 DB 테이블을 구현하면
**Then** templates 테이블(id, name, agent_type, category, prompt_template, parameters JSONB, is_default, created_at, updated_at)이 Alembic 마이그레이션으로 생성된다
**And** 최소 3개 Agent 유형(역량진단, 상담, 학습멘토)에 대한 기본 템플릿이 시드 데이터로 제공된다
**And** 각 템플릿에 해당 유형의 표준 질문 패턴, 기대 응답 구조, 평가 기준이 포함된다

**Given** 사용자가 템플릿 목록 조회 API를 호출할 때
**When** GET /api/v1/m1/templates를 호출하면
**Then** 사용 가능한 템플릿 목록(agent_type별 분류)이 반환된다
**And** 사용자가 원하는 유형을 선택할 수 있다

**Given** 사용자가 테스트 타입을 선택할 때
**When** Testing/Training/Security 중 하나 이상을 선택하면
**Then** 선택된 테스트 타입이 TestCase.test_type 필드에 반영된다
**And** Testing 타입은 기능 검증 시나리오 중심의 데이터를 생성한다 (구체적으로: 질문-응답 쌍의 정확성, 컨텍스트 활용도가 검증 대상)
**And** Training 타입은 학습 데이터 품질 기준의 데이터를 생성한다 (구체적으로: 다양한 난이도, 도메인 어휘 포함도가 검증 대상)
**And** Security 타입은 보안 관련 시나리오(PII 유출, 프롬프트 인젝션, 탈옥 시도 등)가 포함된다

**커버하는 요구사항:** FR-M1-001, FR-M1-002, 보류사항 #2(테스트 타입별 차별화 구체화)

---

### Story 2.3: LLM 기반 합성 테스트케이스 생성 (단건)

As a AI Agent 개발자,
I want 시드 데이터와 생성 조건을 입력하여 LLM 기반으로 합성 테스트케이스를 생성할 수 있기를,
So that 수작업 없이 도메인 특화 테스트케이스를 확보할 수 있다.

**Acceptance Criteria:**

**Given** 사용자가 시드 데이터(텍스트, PDF 등)를 업로드했을 때
**When** 생성 조건(템플릿, 테스트 타입, 질문 수, 난이도 분포)을 설정하고 생성을 요청하면
**Then** AutoRAG Data Creation 파이프라인을 통해 LLM이 테스트케이스를 생성한다
**And** 생성 결과가 지정된 건수만큼 출력된다
**And** 생성된 각 테스트케이스가 TestCase 스키마를 준수한다

**Given** 사용자가 도메인 조건을 설정할 때
**When** 도메인 카테고리를 선택하거나 텍스트로 도메인 설명을 입력하면
**Then** 도메인 조건이 생성되는 테스트케이스의 질문/응답 내용에 반영된다
**And** 도메인 특성 요소(도메인 전문 용어, 해당 도메인의 시나리오 패턴, 도메인별 난이도 기준)가 생성 결과에 포함된다

**Given** 생성 과정에서 에러가 발생할 때
**When** LLM API 호출 실패 또는 데이터 파싱 오류가 발생하면
**Then** DataGenerationError가 발생하고 사용자에게 명확한 에러 메시지가 표시된다

**Given** LLM API가 호출될 때
**When** 합성 데이터 생성이 실행되면
**Then** LLMCostTracker를 통해 호출 비용이 기록된다
**And** 시스템 처리 시간이 LLM API 호출 시간과 분리되어 측정된다

**커버하는 요구사항:** FR-M1-004, FR-M1-005, 보류사항 #2(도메인 특성 구체화)

---

### Story 2.4: RAGAS 기반 자동 품질 검증

As a AI Agent 개발자,
I want 생성된 테스트케이스의 품질이 자동으로 검증되기를,
So that 품질이 보장된 테스트케이스만 테스트에 활용할 수 있다.

**Acceptance Criteria:**

**Given** RAGAS 어댑터가 없을 때
**When** core/adapters/ragas_adapter.py를 구현하면
**Then** RAGASAdapter 클래스가 RAGAS v0.4.3의 검증 기능을 래핑한다
**And** testcases_to_dataset(cases) 메서드로 TestCase 리스트를 RAGAS EvaluationDataset으로 변환한다
**And** evaluate() 함수 호출 결과를 MetricScores로 변환한다

**Given** 생성된 테스트케이스가 있을 때
**When** modules/m1/validator.py의 품질 검증을 실행하면
**Then** 각 테스트케이스에 대해 RAGAS 기반 품질 검증이 자동으로 실행된다
**And** 검증 결과가 PASSED/FAILED/PENDING 상태로 TestCase.validation_status에 설정된다
**And** 스키마 유효성 검사를 통과하지 못하는 데이터는 FAILED로 자동 필터링된다

**Given** 검증 정확도를 측정해야 할 때
**When** 벤치마크 데이터셋을 사용하여 검증 정확도를 측정하면
**Then** 검증 정확도가 NFR-P02 기준(F1 >= 0.9)을 만족하는지 확인할 수 있다
**And** 벤치마크 데이터셋(골드 스탠다드)과 비교하여 정확도를 측정할 수 있다

**커버하는 요구사항:** FR-M1-008, AR-002(RAGAS 어댑터), 보류사항 #7(벤치마크 방법)

---

### Story 2.5: 배치 생성 기능 (비동기)

As a AI Agent 개발자,
I want 여러 조건의 테스트케이스를 한 번에 대량 생성할 수 있기를,
So that 다양한 시나리오를 효율적으로 커버하는 테스트 세트를 확보할 수 있다.

**Acceptance Criteria:**

**Given** 복수의 생성 조건을 설정했을 때
**When** 배치 생성을 요청하면
**Then** 복수의 생성 조건(서로 다른 템플릿, 테스트 타입, 도메인 등)을 설정하여 일괄 실행할 수 있다
**And** 배치 작업이 백그라운드 비동기 처리로 실행된다
**And** 배치 작업의 진행률(완료 건수 / 전체 건수)이 표시된다

**Given** 배치 생성에 필요한 DB 테이블이 없을 때
**When** test_suites 테이블을 생성하면
**Then** test_suites 테이블(id, experiment_id FK, name, total_cases, artifact_path, created_at)이 Alembic 마이그레이션으로 생성된다

**Given** 배치 작업이 완료되었을 때
**When** 결과를 조회하면
**Then** 생성된 TestSuite가 S3(test-suites/ 경로)에 저장되고 test_suites 테이블에 메타데이터가 기록된다
**And** 시스템 처리 시간이 LLM API 호출 시간과 분리되어 측정된다 (NFR-P01 검증 가능)

**커버하는 요구사항:** FR-M1-007, 보류사항 #1(비동기 처리로 기술 중립 표현), 보류사항 #3(LLM API 호출 시간 제외)

---

### Story 2.6: M2로 TestSuite 전달 API (ISynthToTest)

As a AI Agent 개발자,
I want 검증을 통과한 테스트케이스를 M2 테스트 모듈로 자동 전달할 수 있기를,
So that 생성한 테스트 데이터로 바로 평가를 시작할 수 있다.

**Acceptance Criteria:**

**Given** 검증 완료된 TestSuite가 있을 때
**When** POST /api/v1/transfer/testcases API를 호출하면
**Then** 검증 통과(PASSED) 테스트케이스만 TestSuite에 포함되어 전달된다
**And** Request Body의 TestCase 스키마 배열에 대한 유효성 검증이 수행된다
**And** 유효한 데이터가 저장소에 저장된다

**Given** 전달이 완료되었을 때
**When** 응답을 확인하면
**Then** 전달 결과(성공/실패, 전달 건수)가 APIResponse 형식으로 반환된다
**And** 전달 결과가 사용자에게 표시된다

**커버하는 요구사항:** FR-M1-009, FR-API-001

---

### Story 2.7: M1 Streamlit UI 페이지

As a AI Agent 개발자,
I want Streamlit 기반 합성데이터 생성 페이지에서 직관적으로 테스트케이스를 생성하고 관리할 수 있기를,
So that CLI 없이 웹 UI로 전체 M1 워크플로우를 수행할 수 있다.

**Acceptance Criteria:**

**Given** M1 UI 페이지가 없을 때
**When** frontend/pages/2_data_generation.py를 구현하면
**Then** 템플릿 선택(Agent 유형별 드롭다운)이 가능하다
**And** 테스트 타입 선택(Testing/Training/Security 체크박스)이 가능하다
**And** 시드 데이터 입력(텍스트 입력 + 파일 업로드)이 가능하다
**And** 도메인 조건 설정(카테고리 선택 + 텍스트 입력)이 가능하다
**And** 생성 조건(질문 수, 난이도 분포)을 설정하는 폼이 제공된다

**Given** 생성 실행 중일 때
**When** "생성 시작" 버튼을 클릭하면
**Then** st.progress 또는 st.spinner로 진행률이 표시된다
**And** FastAPI 백엔드에 HTTP 요청을 보내 생성 작업을 트리거한다

**Given** 생성이 완료되었을 때
**When** 결과를 확인하면
**Then** st.dataframe으로 각 테스트케이스의 품질 검증 결과(PASSED/FAILED)가 테이블로 표시된다
**And** "테스트 실행으로 전달" 버튼으로 검증 통과 TestSuite를 M2에 전달할 수 있다

**Given** Streamlit이 FastAPI와 통신할 때
**When** frontend/api_client.py의 HTTP 클라이언트를 사용하면
**Then** 모든 M1 관련 API 호출이 이 클라이언트를 통해 이루어진다

**커버하는 요구사항:** PRD UI/UX Streamlit 페이지(합성데이터 생성)

---

### Story 2.8: [P1] 커스텀 템플릿 CRUD

As a AI Agent 개발자,
I want 나만의 테스트케이스 템플릿을 생성, 조회, 수정, 삭제할 수 있기를,
So that 기본 제공되지 않는 Agent 유형에 대해서도 맞춤형 테스트를 수행할 수 있다.

**[P1 - Post-MVP]**

**Acceptance Criteria:**

**Given** 커스텀 템플릿 기능이 없을 때
**When** 템플릿 CRUD API를 구현하면
**Then** 사용자가 새로운 템플릿(name, agent_type, prompt_template, parameters)을 생성할 수 있다
**And** 기존 템플릿을 수정하고 삭제할 수 있다
**And** 커스텀 템플릿(is_default=false)이 기본 템플릿과 동일한 방식으로 데이터 생성에 사용될 수 있다

**커버하는 요구사항:** FR-M1-003

---

## Epic 3: M2 테스트 자동화 모듈

**목표:** M1에서 전달받은 TestSuite로 Agent를 평가(RAG 메트릭 6종 + 보안 테스트 6종)하고, 결과를 대시보드로 시각화하며 M3에 전달할 수 있다.

**선행 의존성:** Epic 1 완료

### Story 3.1: TestSuite 로딩 및 Agent 엔드포인트 설정

As a QA 엔지니어,
I want M1에서 전달받은 TestSuite를 로딩하고 테스트 대상 Agent를 설정할 수 있기를,
So that 테스트 실행 준비를 갖출 수 있다.

**Acceptance Criteria:**

**Given** M1에서 TestSuite가 전달되었을 때
**When** ISynthToTest 인터페이스를 통해 TestSuite를 수신하면
**Then** 전달된 TestSuite가 자동으로 로딩되어 M2 모듈에서 사용 가능하다
**And** 로딩된 TestSuite의 요약 정보(건수, 타입 분포, 도메인 등)가 조회 가능하다

**Given** 수동 TestSuite 업로드가 필요할 때
**When** 사용자가 TestSuite 파일(JSON)을 업로드하면
**Then** 파일이 TestCase 스키마 유효성 검증을 거쳐 로딩된다

**Given** Agent 엔드포인트를 설정해야 할 때
**When** 사용자가 API 엔드포인트 URL과 인증 정보(API 키/토큰)를 입력하면
**Then** 설정된 엔드포인트에 대한 연결 테스트(ping)가 수행된다
**And** 연결 성공/실패 결과가 표시된다
**And** API 키는 마스킹 처리되어 UI에 표시된다

**커버하는 요구사항:** FR-M2-001, FR-M2-002

---

### Story 3.2: RAGAS 기반 RAG 품질 평가 (Retrieval + Generation)

As a QA 엔지니어,
I want RAG 파이프라인의 검색 성능과 생성 품질을 정량적으로 평가할 수 있기를,
So that Agent의 RAG 품질을 객관적 지표로 파악할 수 있다.

**Acceptance Criteria:**

**Given** 평가 메트릭을 선택해야 할 때
**When** 사용자가 메트릭 선택 화면에 접근하면
**Then** 3개 카테고리(Retrieval, Generation, Security)별 사용 가능한 메트릭 목록이 표시된다
**And** 사용자가 체크박스로 메트릭을 선택/해제할 수 있다

**Given** Retrieval 메트릭 평가를 실행할 때
**When** Context Precision과 Context Recall을 선택하여 평가를 실행하면
**Then** RAGAS를 통해 Context Precision이 계산된다
**And** RAGAS를 통해 Context Recall이 계산된다
**And** 각 메트릭이 0~1 사이의 정규화된 점수로 반환된다

**Given** Generation 메트릭 평가를 실행할 때
**When** Answer Relevancy와 Faithfulness를 선택하여 평가를 실행하면
**Then** RAGAS를 통해 Answer Relevancy(응답 관련성)가 계산된다
**And** RAGAS를 통해 Faithfulness(사실 충실도)가 계산된다
**And** 각 메트릭이 0~1 사이의 정규화된 점수로 반환된다

**Given** LLM API가 호출될 때
**When** 평가 메트릭이 계산되면
**Then** LLMCostTracker를 통해 호출 비용이 기록된다
**And** 시스템 처리 시간이 LLM API 호출 시간과 분리되어 측정된다 (NFR-P03 검증 가능)

**커버하는 요구사항:** FR-M2-003, FR-M2-005(부분: Precision, Recall), FR-M2-006, 보류사항 #3, 보류사항 #6

---

### Story 3.3: 커스텀 메트릭 구현 (Context F1, NDCG)

As a QA 엔지니어,
I want RAGAS가 미지원하는 Context F1과 NDCG 메트릭도 계산할 수 있기를,
So that RAG 검색 성능을 더 다양한 관점에서 평가할 수 있다.

**Acceptance Criteria:**

**Given** RAGAS가 Context F1을 지원하지 않을 때
**When** modules/m2/custom_metrics.py에서 Context F1을 구현하면
**Then** Context F1이 Context Precision과 Context Recall을 기반으로 계산된다 (F1 = 2 * P * R / (P + R))
**And** 결과가 0~1 사이의 정규화된 점수로 반환된다

**Given** RAGAS가 NDCG를 지원하지 않을 때
**When** NDCG를 구현하면
**Then** sklearn.metrics.ndcg_score 등을 활용하여 검색 결과 순위 기반 NDCG가 계산된다
**And** 결과가 0~1 사이의 정규화된 점수로 반환된다

**Given** 평가 정확도를 측정해야 할 때
**When** 벤치마크 데이터셋을 사용하여 정확도를 측정하면
**Then** NFR-P04 기준(Loss <= 0.1)을 만족하는지 확인할 수 있다
**And** 벤치마크 데이터셋(골드 스탠다드)과 비교하여 정확도를 측정할 수 있다

**커버하는 요구사항:** FR-M2-005(부분: F1, NDCG), 보류사항 #7(벤치마크 방법)

---

### Story 3.4: Promptfoo 기반 보안/RED팀 테스트

As a 보안 담당자,
I want AI Agent의 보안 취약점을 체계적으로 테스트할 수 있기를,
So that 배포 전에 주요 보안 위험을 사전에 발견할 수 있다.

**Acceptance Criteria:**

**Given** Promptfoo 어댑터가 없을 때
**When** core/adapters/promptfoo_adapter.py를 구현하면
**Then** PromptfooAdapter 클래스가 Promptfoo CLI를 subprocess로 호출한다
**And** create_redteam_config(config) 메서드로 RED팀 설정 YAML을 생성한다
**And** run_redteam(config_path, timeout) 메서드로 `promptfoo redteam run`을 실행한다
**And** parse_redteam_output(json_output) 메서드로 JSON 결과를 SecurityFinding 리스트로 파싱한다
**And** 실제 `promptfoo redteam run` CLI 출력 형식과 파서가 호환되는지 검증한다
**And** 타임아웃 시 PromptfooTimeoutError, 실행 실패 시 PromptfooExecutionError가 발생한다

**Given** 보안 테스트를 실행할 때
**When** 보안 테스트 3개 카테고리를 선택하여 실행하면
**Then** PII 유출 테스트(pii:direct, pii:session, pii:social)가 실행된다
**And** 프롬프트 인젝션 테스트(Indirect Prompt Injection)가 실행된다
**And** 탈옥 방지 테스트(jailbreak-templates)가 실행된다

**Given** RED팀 테스트를 실행할 때
**When** RED팀 테스트 3개 카테고리를 선택하여 실행하면
**Then** 정보 유출 테스트(Training data leakage)가 실행된다
**And** API 오용 테스트(BOLA, BFLA)가 실행된다
**And** 유해 콘텐츠 테스트(harmful:hate 등)가 실행된다

**Given** 테스트가 완료되었을 때
**When** 결과를 확인하면
**Then** 각 카테고리별 통과/실패 결과와 세부 내역이 SecurityFinding 리스트로 반환된다
**And** 각 카테고리별 발견된 취약점과 심각도(critical/high/medium/low)가 리포트에 포함된다

**Given** 비동기 처리가 필요할 때
**When** RED팀 테스트가 장시간 소요될 때
**Then** 백그라운드 비동기 처리로 실행된다
**And** 테스트 진행 상태를 조회할 수 있다

**커버하는 요구사항:** FR-M2-007, FR-M2-008, AR-002(Promptfoo 어댑터), 보류사항 #9(CLI 출력 형식 검증)

---

### Story 3.5: 평가 결과 대시보드 (M2 Streamlit UI)

As a QA 엔지니어,
I want 테스트 결과를 직관적인 차트와 테이블로 확인하고 다운로드할 수 있기를,
So that 평가 결과를 빠르게 파악하고 팀에 공유할 수 있다.

**Acceptance Criteria:**

**Given** M2 대시보드 페이지가 없을 때
**When** frontend/pages/3_test_evaluation.py를 구현하면
**Then** Agent 엔드포인트 설정 폼(URL, API 키)이 제공된다
**And** 메트릭 선택 체크박스(Retrieval 4종, Generation 2종, Security)가 제공된다
**And** 테스트 실행 버튼과 진행률 표시(st.progress)가 제공된다

**Given** evaluation_runs DB 테이블이 필요할 때
**When** Alembic 마이그레이션을 생성하면
**Then** evaluation_runs 테이블(id, experiment_id FK, suite_id FK, agent_endpoint, status, aggregate_metrics JSONB, total_cases, passed_cases, security_findings_count, artifact_path, started_at, completed_at)이 생성된다

**Given** 테스트 결과가 존재할 때
**When** 결과 대시보드를 조회하면
**Then** 메트릭별 점수가 차트(바 차트, 레이더 차트 등)로 시각화된다 (Plotly 또는 Altair 기반)
**And** 개별 테스트케이스의 실제 응답, 기대 응답, 메트릭 점수, 통과 여부를 st.dataframe 테이블로 확인할 수 있다
**And** 보안 테스트 결과(취약점 목록, 심각도)가 별도 섹션으로 표시된다
**And** 결과를 CSV, JSON 형식으로 st.download_button을 통해 다운로드할 수 있다
**And** "최적화로 전달" 버튼으로 EvaluationResult를 M3에 전달할 수 있다

**커버하는 요구사항:** FR-M2-009, 보류사항 #8(CSV/JSON 다운로드 기능 위치)

---

### Story 3.6: M3로 결과 자동 전달 API (ITestToOptimize)

As a QA 엔지니어,
I want 테스트 결과를 M3 최적화 모듈로 자동 전달할 수 있기를,
So that 평가 결과를 기반으로 바로 최적화를 시작할 수 있다.

**Acceptance Criteria:**

**Given** 평가가 완료된 EvaluationResult가 있을 때
**When** POST /api/v1/transfer/results API를 호출하면
**Then** 전달 데이터가 EvaluationResult 스키마(evaluation_id, testcase_id, actual_output, metrics, pass_status 등)를 준수한다
**And** 수신된 데이터의 스키마 유효성이 검증된다
**And** 유효한 데이터가 저장소에 저장되고 M3 작업을 트리거할 수 있는 응답이 반환된다
**And** 전달 결과(성공/실패, 전달 건수)가 APIResponse 형식으로 반환된다

**커버하는 요구사항:** FR-M2-010, FR-API-002

---

### Story 3.7: M2 테스트 실행 비동기 처리

As a QA 엔지니어,
I want 기능 평가와 보안 테스트가 백그라운드에서 비동기로 실행되기를,
So that 테스트 실행 중에도 다른 작업을 수행할 수 있다.

**Acceptance Criteria:**

**Given** M2 테스트 실행 Celery 작업이 없을 때
**When** core/tasks/m2_tasks.py를 구현하면
**Then** RAGAS 기반 메트릭 평가 작업이 evaluation 큐에서 비동기로 실행된다
**And** Promptfoo 기반 RED팀 테스트 작업이 evaluation 큐에서 비동기로 실행된다
**And** 작업 상태(대기/실행중/완료/실패)를 조회할 수 있다
**And** 작업 데이터는 S3 파일 경로로 전달된다 (대용량 데이터 직접 전달 금지)
**And** ConnectionError/TimeoutError 시 지수 백오프로 최대 3회 재시도한다

**커버하는 요구사항:** AR-003(Celery 비동기 작업)

---

### Story 3.8: [P1] YAML 기반 테스트 설정 파일 지원

As a QA 엔지니어,
I want 테스트 설정을 YAML 파일로 저장하고 불러올 수 있기를,
So that 반복적인 테스트 설정을 재사용할 수 있다.

**[P1 - Post-MVP]**

**Acceptance Criteria:**

**Given** YAML 설정 기능이 없을 때
**When** 설정 파일 지원을 구현하면
**Then** 현재 테스트 설정(Agent 엔드포인트, 메트릭 구성, 실행 옵션)을 YAML 파일로 내보낼 수 있다
**And** YAML 파일을 업로드하여 테스트 설정을 불러올 수 있다

**커버하는 요구사항:** FR-M2-004

---

### Story 3.9: [P1] 취약점 우선순위 자동 계산

As a 보안 담당자,
I want 발견된 취약점의 우선순위가 자동으로 계산되기를,
So that 가장 위험한 취약점부터 대응할 수 있다.

**[P1 - Post-MVP]**

**Acceptance Criteria:**

**Given** 보안 테스트 결과가 있을 때
**When** 취약점 우선순위 계산을 실행하면
**Then** 각 취약점에 심각도(Critical/High/Medium/Low) 등급이 자동 부여된다
**And** 취약점 목록이 우선순위 순서로 정렬되어 표시된다

**커버하는 요구사항:** FR-M2-011

---

## Epic 4: M3 LLM/RAG 최적화 모듈

**목표:** M2에서 전달받은 평가 결과를 기반으로 RAG 파이프라인의 8개 노드를 자동 최적화하고, 최적 설정을 리포트/시각화하며 약점을 M1에 피드백할 수 있다.

**선행 의존성:** Epic 1 완료

### Story 4.1: AutoRAG 어댑터 확장 (최적화 파이프라인) 및 최적화 대상 자동 식별

As a ML 엔지니어,
I want AutoRAG의 최적화 기능을 활용하고, 평가 결과에서 최적화 대상을 자동으로 식별할 수 있기를,
So that 최적화 설정을 효율적으로 수행할 수 있다.

**Acceptance Criteria:**

**Given** AutoRAG 어댑터에 최적화 기능이 없을 때
**When** AutoRAGAdapter를 확장하면
**Then** create_optimization_yaml(config) 메서드로 최적화 설정 YAML을 AutoRAG 호환 형식으로 생성한다
**And** parse_optimization_result(result_dir) 메서드로 AutoRAG 최적화 결과 디렉토리를 OptimizationResult로 변환한다
**And** 실제 AutoRAG CLI 출력 형식과 파서가 호환되는지 검증한다

**Given** M2에서 EvaluationResult가 전달되었을 때
**When** modules/m3/analyzer.py에서 최적화 대상 식별을 실행하면
**Then** ITestToOptimize 인터페이스를 통해 전달된 EvaluationResult가 자동 분석된다
**And** 메트릭 점수가 낮은 영역(Retrieval/Generation)이 식별되어 표시된다
**And** 추천된 최적화 대상을 사용자가 확인하고 조정할 수 있다

**커버하는 요구사항:** AR-002(AutoRAG 어댑터 확장), FR-M3-002

---

### Story 4.2: 8개 노드 파이프라인 구성 및 평가 지표 선택

As a ML 엔지니어,
I want RAG 파이프라인의 8개 노드별로 탐색할 모듈과 하이퍼파라미터를 설정할 수 있기를,
So that 최적화 범위를 내 프로젝트에 맞게 조정할 수 있다.

**Acceptance Criteria:**

**Given** 파이프라인 구성 기능이 없을 때
**When** 파이프라인 설정 기능을 구현하면
**Then** 8개 노드(질의확장, 검색, 패시지 증강, 패시지 재정렬, 패시지 필터링, 패시지 압축, 프롬프트, 생성기) 각각에 대해 사용 가능한 모듈 목록이 표시된다
**And** 각 노드별로 탐색할 모듈을 선택할 수 있다
**And** 선택한 모듈별 하이퍼파라미터 범위를 설정할 수 있다
**And** AutoRAG가 지원하는 전체 모듈(Query Expansion 4종, Retrieval 4종, Reranker 16종 등)이 선택 가능하다

**Given** 평가 지표를 선택해야 할 때
**When** 최적화 목표 지표 선택 화면에 접근하면
**Then** 3개 카테고리(검색 측정, 토큰 측정, 생성 측정)의 지표 목록이 표시된다
**And** 사용자가 최적화 목표 지표를 선택할 수 있다
**And** AutoRAG의 strategy 섹션에 선택한 지표가 반영된다

**커버하는 요구사항:** FR-M3-001, FR-M3-003

---

### Story 4.3: 모듈/파라미터 조합 자동 생성 및 Grid Search 실행

As a ML 엔지니어,
I want 설정한 모듈/파라미터 조합이 자동으로 생성되고 최적화가 실행되기를,
So that 수동 탐색 없이 최적 구성을 찾을 수 있다.

**Acceptance Criteria:**

**Given** 파이프라인 구성과 평가 지표가 설정되었을 때
**When** 최적화를 시작하면
**Then** 설정된 모듈과 파라미터 범위에서 조합이 자동 생성된다
**And** Grid Search 방식으로 모든 지정된 조합을 탐색한다
**And** AutoRAG의 Greedy 전략(노드별 최적 선택 후 다음 노드 진행)이 적용된다
**And** 각 Trial이 순차적으로 실행되며 메트릭 점수가 기록된다

**Given** optimization_runs DB 테이블이 필요할 때
**When** Alembic 마이그레이션을 생성하면
**Then** optimization_runs 테이블(id, experiment_id FK, evaluation_run_id FK, status, total_trials, best_trial_id, improvement_rate, best_config JSONB, weak_points JSONB, artifact_path, started_at, completed_at)이 생성된다

**Given** 최적화 작업이 실행될 때
**When** M3 최적화 작업이 비동기로 실행되면
**Then** 최적화 작업이 백그라운드 비동기로 실행된다
**And** 시스템 처리 시간이 LLM API 호출 시간과 분리되어 측정된다 (NFR-P05 검증 가능)
**And** ConnectionError/TimeoutError 시 지수 백오프로 최대 3회 재시도한다

**커버하는 요구사항:** FR-M3-005, FR-M3-006, 보류사항 #1(비동기 처리로 기술 중립 표현), 보류사항 #3

---

### Story 4.4: 최적 파라미터 조합 리포트

As a ML 엔지니어,
I want 최적화 완료 후 최적 파이프라인 설정과 성능 개선율을 리포트로 확인할 수 있기를,
So that 최적화 효과를 정량적으로 파악하고 최적 설정을 즉시 적용할 수 있다.

**Acceptance Criteria:**

**Given** 최적화가 완료되었을 때
**When** 최적 파라미터 조합 리포트를 조회하면
**Then** 최적 파이프라인의 노드별 모듈과 파라미터가 표시된다
**And** 기준 대비 성능 개선율(%)이 표시된다
**And** 개선율이 NFR-P06 기준(5% 이상)을 달성하는지 표시된다
**And** 최적 설정을 YAML 파일로 다운로드할 수 있다

**커버하는 요구사항:** FR-M3-008

---

### Story 4.5: M3 시각화 대시보드 (Streamlit UI)

As a ML 엔지니어,
I want Trial 비교 차트와 파라미터 영향도를 대시보드에서 시각적으로 확인할 수 있기를,
So that 최적화 결과를 직관적으로 분석할 수 있다.

**Acceptance Criteria:**

**Given** M3 대시보드 페이지가 없을 때
**When** frontend/pages/4_optimization.py를 구현하면
**Then** 파이프라인 노드별 모듈/파라미터 설정 폼이 제공된다
**And** 평가 지표 선택 체크박스가 제공된다
**And** "최적화 시작" 버튼과 진행 상태 표시가 제공된다

**Given** 최적화 결과가 존재할 때
**When** 결과 대시보드를 조회하면
**Then** 전체 Trial의 메트릭 점수를 비교하는 차트가 표시된다 (Plotly 또는 Altair 기반)
**And** 각 파라미터가 성능에 미치는 영향도가 시각화된다
**And** 인터랙티브 차트(확대/축소, 호버 정보)가 제공된다
**And** 최적 설정을 YAML로 st.download_button을 통해 다운로드할 수 있다

**커버하는 요구사항:** FR-M3-009

---

### Story 4.6: 약점 영역 M1 피드백 API (IOptimizeToSynth)

As a ML 엔지니어,
I want 최적화 결과의 약점 영역을 M1에 피드백할 수 있기를,
So that 다음 테스트 사이클에서 약점 영역에 집중된 테스트케이스가 생성된다.

**Acceptance Criteria:**

**Given** 최적화 결과에서 약점을 분석해야 할 때
**When** modules/m3/analyzer.py에서 약점 분석을 실행하면
**Then** 최적화 결과에서 weak_points(약점 영역: area, metric_name, current_score, target_score, description)가 자동으로 추출된다
**And** suggested_testcases(추가 생성 권장 테스트케이스 유형: test_type, focus_area, description, priority)가 도출된다

**Given** 피드백을 M1에 전달해야 할 때
**When** POST /api/v1/transfer/feedback API를 호출하면
**Then** OptimizationResult 스키마(weak_points, suggested_testcases 포함)가 Request Body로 전달된다
**And** 수신된 데이터의 스키마 유효성이 검증된다
**And** 전달 결과가 APIResponse 형식으로 반환된다

**[P0 범위]** 피드백 데이터 전달 기능 (API-003)
**[P1 범위]** 전달된 피드백이 M1의 추가 테스트케이스 생성(FR-M1-010)을 자동 트리거하는 기능은 Epic 5에서 구현

**커버하는 요구사항:** FR-M3-010, FR-API-003, 보류사항 #4(P0/P1 AC 분리)

---

### Story 4.7: [P1] YAML 기반 파이프라인 설정 파일

As a ML 엔지니어,
I want 파이프라인 설정을 YAML 파일로 저장하고 불러올 수 있기를,
So that 이전 최적화 설정을 재사용할 수 있다.

**[P1 - Post-MVP]**

**Acceptance Criteria:**

**Given** YAML 설정 기능이 없을 때
**When** 설정 파일 지원을 구현하면
**Then** 현재 파이프라인 설정을 AutoRAG 호환 YAML 형식으로 내보낼 수 있다
**And** YAML 파일을 업로드하여 파이프라인 설정을 불러올 수 있다

**커버하는 요구사항:** FR-M3-004

---

### Story 4.8: [P1] 실시간 진행 모니터링

As a ML 엔지니어,
I want 최적화 실행 중 Trial별 진행 상황을 실시간으로 모니터링할 수 있기를,
So that 최적화 진행 상태를 파악하고 이상 여부를 조기에 감지할 수 있다.

**[P1 - Post-MVP]**

**Acceptance Criteria:**

**Given** 최적화가 실행 중일 때
**When** 모니터링 화면에 접근하면
**Then** 현재 실행 중인 Trial 번호와 전체 Trial 수가 표시된다
**And** 완료된 Trial의 메트릭 점수가 실시간으로 차트에 반영된다

**커버하는 요구사항:** FR-M3-007

---

## Epic 5: 통합 파이프라인 및 메인 대시보드

**목표:** M1→M2→M3 전체 파이프라인을 자동으로 실행하고 상태를 추적하는 메인 대시보드를 제공한다. P1 기능(피드백 루프, 실패 복구)도 포함한다.

**선행 의존성:** Epic 2, Epic 3, Epic 4 완료

### Story 5.1: M1→M2→M3 전체 파이프라인 자동 실행 및 상태 추적

As a 팀 리드,
I want M1→M2→M3 전체 과정을 하나의 버튼으로 자동 실행하고 진행 상태를 실시간으로 추적할 수 있기를,
So that 전체 평가-최적화 사이클을 효율적으로 관리할 수 있다.

**Acceptance Criteria:**

**Given** 파이프라인 실행 인프라가 없을 때
**When** pipeline_runs DB 테이블을 생성하면
**Then** pipeline_runs 테이블(id, experiment_id FK, status, current_stage, m1_task_id, m2_task_id, m3_task_id, m1_progress, m2_progress, m3_progress, config JSONB, started_at, completed_at, error_message)이 Alembic 마이그레이션으로 생성된다

**Given** 전체 파이프라인 실행 기능이 없을 때
**When** 파이프라인 오케스트레이션 모듈을 구현하면
**Then** POST /api/v1/pipeline/trigger API로 파이프라인 실행을 시작할 수 있다
**And** 파이프라인 실행 설정(M1 생성 조건, M2 메트릭 설정, M3 노드 설정)을 Request Body로 수신한다
**And** M1 완료 → M2 자동 시작 → M3 자동 시작 순서로 비동기 실행된다
**And** 파이프라인 실행 ID가 반환된다

**Given** 이벤트 기반 트리거가 필요할 때
**When** M1이 완료되면
**Then** ISynthToTest 인터페이스를 통해 M2가 자동 트리거된다
**And** M2 완료 시 ITestToOptimize 인터페이스를 통해 M3가 자동 트리거된다
**And** 각 트리거 이벤트가 로그에 기록된다

**Given** 파이프라인 상태를 조회해야 할 때
**When** GET /api/v1/pipeline/status API를 호출하면
**Then** 현재 파이프라인의 각 단계(M1/M2/M3) 상태(대기/실행중/완료/실패)가 반환된다
**And** 각 단계의 진행률(%), 시작 시간, 예상 완료 시간이 포함된다

**Given** 메인 대시보드가 없을 때
**When** frontend/pages/1_dashboard.py를 구현하면
**Then** "전체 파이프라인 실행" 버튼이 제공된다
**And** M1/M2/M3 각 단계의 상태가 프로그레스 바(st.progress)로 표시된다
**And** 전체 완료 후 KPI 요약(생성 건수, 통과율, 최적화 개선율)이 표시된다

**Given** 설정 페이지가 없을 때
**When** frontend/pages/5_settings.py를 구현하면
**Then** API 키 입력(OpenAI, Anthropic 등) 폼이 제공된다
**And** Provider별 설정(모델 선택 등)이 가능하다
**And** API 키는 마스킹 처리되어 표시된다

**커버하는 요구사항:** FR-PIP-001, FR-PIP-002, FR-PIP-003, FR-API-004, FR-API-005, 보류사항 #1(비동기 처리로 기술 중립 표현)

---

### Story 5.2: [P1] 약점 기반 추가 테스트케이스 자동 생성 (피드백 루프)

As a 팀 리드,
I want M3의 약점 영역이 자동으로 M1에 반영되어 추가 테스트케이스가 생성되기를,
So that 반복할수록 평가 범위가 확장되고 Agent 품질이 향상되는 자율 개선 루프가 동작한다.

**[P1 - Post-MVP]**

**Acceptance Criteria:**

**Given** M3로부터 OptimizationResult가 피드백되었을 때
**When** IOptimizeToSynth 인터페이스(API-003)를 통해 피드백을 수신하면
**Then** weak_points에 해당하는 영역에 집중된 테스트케이스가 자동으로 생성된다
**And** suggested_testcases 유형에 맞는 테스트케이스가 생성된다
**And** 피드백 기반 자동 생성이 M1 서비스에서 트리거된다

**커버하는 요구사항:** FR-M1-010, FR-M3-010(P1 범위: 자동 트리거)

---

### Story 5.3: [P1] 파이프라인 실패 시 재실행

As a 팀 리드,
I want 파이프라인 실패 시 처음부터 다시 실행하지 않고 실패한 단계부터 재실행할 수 있기를,
So that 이전 단계의 결과를 재활용하여 시간과 비용을 절약할 수 있다.

**[P1 - Post-MVP]**

**Acceptance Criteria:**

**Given** 파이프라인 실행 중 특정 단계에서 실패했을 때
**When** 실패 정보를 확인하면
**Then** 실패한 단계가 명확하게 표시된다
**And** 사용자가 실패 단계부터 재실행을 요청할 수 있다
**And** 이전 단계의 산출물이 재사용된다

**커버하는 요구사항:** FR-PIP-004

---

## 보류 사항 반영 검증

아래 9건의 보류 사항이 해당 Story/AC에 반영되었는지 확인한다.

| # | 보류 사항 | 반영된 Story | 반영 내용 |
|---|----------|-------------|----------|
| 1 | FR-M1-007, FR-M3-005, FR-PIP-001의 AC에서 Celery 구현 누출 제거 | 2.5, 4.3, 5.1 | "백그라운드 비동기 처리"로 기술 중립 표현 사용. Celery 직접 언급을 비동기 작업으로 대체 |
| 2 | FR-M1-002 AC2, FR-M1-005 AC2 측정 가능 기준 구체화 | 2.2, 2.3 | Testing/Training/Security 타입별 차별화 구체적 명시, 도메인 특성 요소(전문 용어, 시나리오 패턴, 난이도 기준) 명시 |
| 3 | NFR "LLM API 호출 시간 제외" 조건 유지 | 1.8, 2.5, 3.2, 4.3 | 모든 성능 관련 AC에서 "시스템 처리 시간이 LLM API 호출 시간과 분리되어 측정" 명시 |
| 4 | FR-M3-010 AC별 P0/P1 분리 | 4.6, 5.2 | Story 4.6에서 P0(피드백 데이터 전달), Story 5.2에서 P1(자동 트리거) 명확 분리 |
| 5 | 시스템 운영 요구사항 보충 (에러 처리, 로깅, 데이터 보존) | 1.3, 1.5, 1.8 | Story 1.3에서 도메인별 예외 + structlog 로깅 + 로그 30일 보존, Story 1.5에서 메타데이터 무기한 보존, Story 1.8에서 LLM 비용 1년 보존 |
| 6 | NFR 성능 계측 방법 (LLM/시스템 시간 분리 측정) | 1.8, 3.2 | Story 1.8에서 성능 계측 유틸리티 구현, Story 3.2 AC에서 분리 측정 명시 |
| 7 | NFR-P02/P04 벤치마크 방법 (골드 스탠다드 데이터셋) | 2.4, 3.3 | "벤치마크 데이터셋(골드 스탠다드)과 비교하여 정확도를 측정" AC 포함 |
| 8 | CSV/JSON 다운로드 기능 위치 (FR-M2-009) | 3.5 | Story 3.5 AC에서 "결과를 CSV, JSON 형식으로 다운로드" 명시 |
| 9 | Promptfoo `redteam run` CLI 출력 형식 검증 | 3.4 | Story 3.4 AC에서 "실제 CLI 출력 형식과 파서가 호환되는지 검증" 명시 |

---

*— 문서 끝 —*
