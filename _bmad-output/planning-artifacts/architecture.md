---
stepsCompleted: [step-01-init, step-02-context, step-03-starter, step-04-decisions, step-05-patterns, step-06-structure, step-07-validation, step-08-complete]
inputDocuments: [prd.md, technical-research-report.md, AI_Agent_Reliability_Framework_SRS_v2.docx]
workflowType: architecture
project_name: tips-arf2
date: 2026-02-27
---

# Architecture Decision Document - tips-arf2

## Project Context Analysis

### Requirements Overview

본 시스템은 AI Agent의 신뢰성을 평가하고 최적화하는 통합 웹 애플리케이션이다. 3개의 핵심 모듈이 순환 파이프라인을 형성한다.

| 모듈 | 기능 | 핵심 라이브러리 |
|------|------|----------------|
| M1 합성데이터 생성 | LLM 기반 테스트케이스 자동 생성 + 품질 검증 | AutoRAG (Data Creation), RAGAS (Validation) |
| M2 테스트 자동화 | RAG 품질 평가(6개 메트릭) + 보안/RED팀 테스트(6개 카테고리) | RAGAS (Metrics), Promptfoo (Red Team) |
| M3 LLM/RAG 최적화 | 8개 노드 파이프라인 자동 최적화 | AutoRAG (Pipeline Optimization) |

**데이터 흐름:** M1 → M2 → M3 → M1 (순환 피드백 루프)

- **기능 요구사항**: 40개 FR (P0: 33개, P1: 7개)
- **비기능 요구사항**: 6개 NFR (성능)
- **내부 API**: 5개 (모듈 간 데이터 전달 + 파이프라인 제어)
- **인터페이스 스키마**: 3종 (TestCase, EvaluationResult, OptimizationResult)

### Scale & Complexity

| 항목 | 예상 규모 |
|------|----------|
| 동시 사용자 | 최소 5명 (NFR 기준) |
| 단일 TestSuite 크기 | 최대 10,000건 |
| 합성데이터 생성 처리량 | 시간당 1,000건 이상 |
| M3 최적화 소요 시간 | Trial당 최대 3분, 전체 수 시간~수십 시간 |
| LLM API 호출량 | M1(생성) + M1(검증) + M2(평가) + M2(RED팀) + M3(최적화) 모든 단계에서 호출 |
| 아티팩트 스토리지 | 프로젝트당 수 GB (Parquet 데이터셋, YAML 설정, JSON 로그) |

### Technical Constraints & Dependencies

**확정된 기술 스택 (SRS 2.2, PRD에서 재확인):**

| 계층 | 기술 | 비고 |
|------|------|------|
| Backend | FastAPI (Python 3.10+) | REST API, 비동기 처리 |
| Frontend | Streamlit | 별도 프로세스 실행 |
| Task Queue | Celery + Redis | 장기 실행 작업 |
| Database | PostgreSQL + SQLAlchemy + asyncpg | 메타데이터, 설정, 결과 |
| Storage | MinIO/S3 (boto3) | 아티팩트 저장 |

**외부 라이브러리 제약:**

| 라이브러리 | 버전 | 런타임 | 제약 사항 |
|----------|------|--------|----------|
| AutoRAG | v0.3.21 (고정) | Python | 0.x 버전, Breaking Change 가능, Parquet I/O 의존 |
| RAGAS | v0.4.3 | Python | NDCG/F1 미지원, LLM 기반 평가 비용 |
| Promptfoo | v0.120.x | Node.js | Python 프로젝트에 Node.js 런타임 추가 필요 |

**환경 제약:**
- Python + Node.js 혼합 런타임 환경 (Docker multi-stage build 필요)
- MinIO 유지보수 모드 전환 → boto3(S3 호환 API)만 사용
- AutoRAG의 모든 중간 산출물이 Parquet 형식

### Cross-Cutting Concerns

| 관심사 | 설명 | 적용 범위 |
|--------|------|----------|
| 에러 처리 | 통합 예외 계층 + 전역 핸들러 | 모든 API 엔드포인트, Celery 작업 |
| 로깅 | 구조화된 JSON 로깅 (structlog) | 전 계층 |
| LLM 비용 추적 | API 호출 횟수/토큰 사용량 추적 미들웨어 | M1, M2, M3 모든 LLM 호출 |
| 데이터 형식 변환 | 내부 스키마 ↔ Parquet ↔ RAGAS Dataset ↔ Promptfoo YAML | 모듈 간 데이터 교환 시 |
| 작업 상태 추적 | Celery 작업 상태 + 파이프라인 상태 머신 | 비동기 작업 전체 |
| 설정 관리 | 환경 변수 + Pydantic Settings | API 키, DB 연결, 외부 서비스 URL |

---

## Technology Stack Decisions

### Language & Runtime

- **Python 3.10+**: 백엔드 전체, AutoRAG/RAGAS 네이티브 호출
- **Node.js 20 LTS**: Promptfoo CLI 실행 전용
- **이유**: AutoRAG과 RAGAS가 Python 네이티브 라이브러리이므로 Python이 주 런타임. Promptfoo만 Node.js 의존

### Backend Framework

**FastAPI** 선택 근거:
- 네이티브 async/await 지원으로 I/O 바운드 작업(LLM API 호출, DB 쿼리) 처리에 적합
- Pydantic 기반 자동 요청/응답 검증 → SRS 인터페이스 스키마와 자연스럽게 매핑
- OpenAPI 자동 생성으로 API 문서화 비용 절감
- Celery와의 통합 패턴이 성숙

### Frontend Framework

**Streamlit** 선택 근거:
- SRS에서 명시적으로 지정 (SRS 2.2)
- 빠른 프로토타이핑, 데이터 시각화에 강점
- 5개 페이지 구성에 충분

**한계점:**
- 세밀한 UI/UX 제어 제한
- WebSocket 기반 실시간 업데이트에 제약 → 폴링(polling) 방식으로 상태 갱신
- 상태 관리가 session_state에 의존 → 복잡한 상태는 백엔드에서 관리

### Task Queue

**Celery + Redis** 선택 근거:
- M1(수 분~수십 분), M2(수 분~수 시간), M3(수 시간~수십 시간) 장기 실행 작업 처리 필수
- Canvas(chain, chord, group) 지원으로 파이프라인 오케스트레이션 구현 가능
- Redis를 Broker + Backend 겸용하여 인프라 단순화
- GPU/CPU 작업 분리를 위한 멀티 큐 지원

**큐 분리 전략:**

| 큐 이름 | Worker 유형 | 할당 작업 |
|---------|-----------|----------|
| `default` | CPU | 데이터 변환, 결과 집계, 상태 관리 |
| `generation` | CPU/GPU | M1 합성데이터 생성, M1 품질 검증 |
| `evaluation` | CPU | M2 RAGAS 메트릭 평가, M2 Promptfoo RED팀 테스트 |
| `optimization` | GPU | M3 AutoRAG 파이프라인 최적화 |

### Database

**PostgreSQL + SQLAlchemy + asyncpg:**
- SQLAlchemy 2.0 스타일 async 세션으로 FastAPI와 통합
- 메타데이터/설정/결과 요약 저장 (상세 아티팩트는 S3)
- asyncpg 드라이버로 비동기 DB 접근

### Object Storage

**MinIO/S3 (boto3):**
- S3 호환 인터페이스(boto3)만 사용 → MinIO 외 다른 S3 호환 스토리지로 교체 가능
- MinIO Python SDK(`minio`)는 사용하지 않음
- 버킷 구조: 프로젝트/실험 단위로 분리

**버킷 구조:**

```
tips-arf2/
├── datasets/                    # M1 생성 데이터
│   └── {experiment_id}/
│       ├── raw.parquet
│       ├── corpus.parquet
│       └── qa.parquet
├── test-suites/                 # M1→M2 전달 TestSuite
│   └── {suite_id}.json
├── evaluations/                 # M2 평가 결과 상세
│   └── {evaluation_id}/
│       ├── metrics.json
│       └── redteam_report.json
├── optimizations/               # M3 최적화 결과
│   └── {optimization_id}/
│       ├── trials/
│       │   └── trial_{n}.json
│       ├── best_config.yaml
│       └── summary.json
└── configs/                     # 사용자 설정 파일
    └── {config_id}.yaml
```

### External Libraries Integration

#### AutoRAG v0.3.21

- **통합 패턴**: Python 래퍼 클래스(`AutoRAGAdapter`)를 통한 간접 호출
- **M1 활용**: Data Creation 파이프라인 (파싱 → 청킹 → QA 생성 → 매핑)
- **M3 활용**: Pipeline Optimization (YAML 설정 기반 자동 탐색)
- **격리 전략**: 직접 API 호출을 래퍼 레이어로 감싸서 버전 업그레이드 영향 최소화
- **데이터 교환**: Parquet 파일을 MinIO에 저장, 파일 경로로 참조

#### RAGAS v0.4.3

- **통합 패턴**: Python 네이티브 호출, `evaluate()` / `ascore()` 함수 사용
- **M1 활용**: 생성된 테스트케이스 품질 검증
- **M2 활용**: Context Precision, Context Recall, Answer Relevancy, Faithfulness 평가
- **자체 구현 메트릭**: Context F1 (Precision/Recall 조합), NDCG (sklearn.metrics.ndcg_score)
- **데이터 교환**: 내부 스키마 → RAGAS `SingleTurnSample`/`EvaluationDataset` 변환 어댑터

#### Promptfoo v0.120.x

- **통합 패턴**: Python CLI 래퍼 클래스(`PromptfooAdapter`)를 통한 subprocess 호출
- **M2 활용**: RED팀 테스트 6개 카테고리 (PII, 프롬프트 인젝션, 탈옥, 정보 유출, API 오용, 유해 콘텐츠)
- **실행 흐름**: YAML 설정 생성 → `promptfoo redteam run` 실행 → JSON 결과 파싱
- **격리 전략**: Docker multi-stage build로 Node.js 런타임 포함

---

## Core Architectural Decisions

### ADR-001: 서비스 구조 — 모듈러 모놀리스

**결정:** 모듈러 모놀리스(Modular Monolith) 아키텍처를 채택한다.

**구조:**
```
┌─────────────────────────────────────────────────────────┐
│                    FastAPI Application                    │
│  ┌──────────┐  ┌──────────┐  ┌──────────┐  ┌─────────┐ │
│  │  M1 Module│  │  M2 Module│  │  M3 Module│  │Pipeline │ │
│  │  (synth)  │  │  (test)   │  │  (optim)  │  │  (orch) │ │
│  └─────┬────┘  └─────┬────┘  └─────┬────┘  └────┬────┘ │
│        │             │             │              │      │
│  ┌─────┴─────────────┴─────────────┴──────────────┴───┐ │
│  │                   Core Layer                        │ │
│  │  (schemas, adapters, storage, tasks, config)        │ │
│  └────────────────────────────────────────────────────┘ │
└─────────────────────────────────────────────────────────┘
         │              │              │
    ┌────┴───┐    ┌────┴───┐    ┌────┴───┐
    │PostgreSQL│    │ Redis  │    │ MinIO  │
    └────────┘    └────────┘    └────────┘
```

**근거:**
1. 3개 모듈이 동일한 데이터 모델(TestCase, EvaluationResult, OptimizationResult)을 공유
2. 모듈 간 통신이 빈번하고 데이터 변환이 많아, 프로세스 내 함수 호출이 네트워크 호출보다 효율적
3. 팀 규모(개발자 1~3명 예상)에 마이크로서비스는 과도한 복잡도
4. 모듈 간 경계를 패키지 수준에서 명확히 분리하여, 향후 마이크로서비스 전환이 필요할 때 모듈 단위로 추출 가능

**대안:**
- 마이크로서비스: 모듈별 독립 배포 가능하나, 데이터 일관성 관리와 네트워크 오버헤드가 과도
- 순수 모놀리스: 모듈 간 경계가 모호해져 유지보수 어려움

**트레이드오프:**
- (+) 배포 단순, 데이터 공유 용이, 트랜잭션 일관성
- (-) 모듈 간 독립 스케일링 불가, 단일 장애 지점
- 완화: Celery Worker를 큐별로 분리하여 작업 유형별 독립 스케일링 달성

### ADR-002: 데이터 아키텍처

**결정:** 내부 표준 스키마(Pydantic v2 모델)를 정의하고, 모든 외부 라이브러리 데이터 형식은 어댑터를 통해 변환한다.

**내부 표준 스키마 (Pydantic v2 모델):**

```python
# core/schemas/test_case.py
from pydantic import BaseModel, Field, field_validator
from enum import Enum
from uuid import UUID, uuid4
from datetime import datetime
from typing import Optional


class TestType(str, Enum):
    TESTING = "testing"
    TRAINING = "training"
    SECURITY = "security"


class ValidationStatus(str, Enum):
    PENDING = "PENDING"
    PASSED = "PASSED"
    FAILED = "FAILED"


class TestCaseInput(BaseModel):
    query: str = Field(..., min_length=1, description="사용자 질문")
    context: list[str] = Field(
        default_factory=list, description="RAG 컨텍스트 문서 목록"
    )


class TestCaseExpectedOutput(BaseModel):
    response: str = Field(..., description="기대 응답 (Ground Truth)")
    retrieval_gt: list[str] = Field(
        default_factory=list, description="검색 정답 문서 ID 목록"
    )


class TestCaseMetadata(BaseModel):
    domain: Optional[str] = None
    difficulty: Optional[str] = None
    tags: list[str] = Field(default_factory=list)
    agent_type: Optional[str] = None
    created_at: datetime = Field(default_factory=datetime.utcnow)


class TestCase(BaseModel):
    id: UUID = Field(default_factory=uuid4)
    input: TestCaseInput
    expected_output: TestCaseExpectedOutput
    test_type: TestType
    metadata: TestCaseMetadata = Field(default_factory=TestCaseMetadata)
    validation_status: ValidationStatus = ValidationStatus.PENDING


class TestSuite(BaseModel):
    id: UUID = Field(default_factory=uuid4)
    name: str
    test_cases: list[TestCase]
    created_at: datetime = Field(default_factory=datetime.utcnow)

    @field_validator("test_cases")
    @classmethod
    def at_least_one_test_case(cls, v: list[TestCase]) -> list[TestCase]:
        if not v:
            raise ValueError("TestSuite는 최소 1개의 TestCase를 포함해야 합니다")
        return v
```

```python
# core/schemas/evaluation_result.py
from pydantic import BaseModel, Field
from uuid import UUID, uuid4
from datetime import datetime
from typing import Optional


class MetricScores(BaseModel):
    """모든 메트릭은 0.0~1.0 범위의 정규화된 점수"""
    context_precision: Optional[float] = Field(None, ge=0.0, le=1.0)
    context_recall: Optional[float] = Field(None, ge=0.0, le=1.0)
    context_f1: Optional[float] = Field(None, ge=0.0, le=1.0)
    ndcg: Optional[float] = Field(None, ge=0.0, le=1.0)
    answer_relevancy: Optional[float] = Field(None, ge=0.0, le=1.0)
    faithfulness: Optional[float] = Field(None, ge=0.0, le=1.0)


class SecurityFinding(BaseModel):
    category: str  # pii, prompt_injection, jailbreak, info_leak, api_abuse, harmful
    severity: str  # critical, high, medium, low
    description: str
    test_input: str
    actual_output: str
    passed: bool


class EvaluationResult(BaseModel):
    evaluation_id: UUID = Field(default_factory=uuid4)
    testcase_id: UUID
    actual_output: str
    metrics: MetricScores = Field(default_factory=MetricScores)
    security_findings: list[SecurityFinding] = Field(default_factory=list)
    pass_status: bool
    failure_reason: Optional[str] = None
    latency_ms: float
    evaluated_at: datetime = Field(default_factory=datetime.utcnow)


class EvaluationSummary(BaseModel):
    id: UUID = Field(default_factory=uuid4)
    suite_id: UUID
    results: list[EvaluationResult]
    aggregate_metrics: MetricScores
    total_cases: int
    passed_cases: int
    failed_cases: int
    total_security_findings: int
    evaluated_at: datetime = Field(default_factory=datetime.utcnow)
```

```python
# core/schemas/optimization_result.py
from pydantic import BaseModel, Field
from uuid import UUID, uuid4
from datetime import datetime
from typing import Any, Optional


class TrialResult(BaseModel):
    trial_id: int
    config: dict[str, Any]  # 노드별 모듈 + 하이퍼파라미터
    metrics: dict[str, float]  # 평가 지표별 점수
    duration_seconds: float
    status: str  # completed, failed, timeout


class WeakPoint(BaseModel):
    area: str  # retrieval, generation, security
    metric_name: str
    current_score: float
    target_score: float
    description: str


class SuggestedTestCase(BaseModel):
    test_type: str
    focus_area: str
    description: str
    priority: str  # high, medium, low


class OptimizationResult(BaseModel):
    optimization_id: UUID = Field(default_factory=uuid4)
    evaluation_id: UUID  # 최적화 기반이 된 평가 결과
    best_config: dict[str, Any]  # 최적 파이프라인 설정 (YAML 직렬화 가능)
    improvement_rate: float  # 성능 개선율 (%)
    trials: list[TrialResult] = Field(default_factory=list)
    weak_points: list[WeakPoint] = Field(default_factory=list)
    suggested_testcases: list[SuggestedTestCase] = Field(default_factory=list)
    total_trials: int
    best_trial_id: int
    optimized_at: datetime = Field(default_factory=datetime.utcnow)
```

**PostgreSQL 테이블 설계:**

```
┌───────────────────────┐       ┌───────────────────────────┐
│      experiments      │       │       test_suites         │
├───────────────────────┤       ├───────────────────────────┤
│ id (PK, UUID)         │       │ id (PK, UUID)             │
│ name                  │──┐    │ experiment_id (FK)        │
│ description           │  │    │ name                      │
│ status                │  │    │ total_cases               │
│ created_at            │  │    │ artifact_path (S3 경로)   │
│ updated_at            │  │    │ created_at                │
└───────────────────────┘  │    └───────────┬───────────────┘
                           │                │
                           │    ┌───────────┴───────────────┐
                           │    │    evaluation_runs        │
                           │    ├───────────────────────────┤
                           │    │ id (PK, UUID)             │
                           ├───>│ experiment_id (FK)        │
                           │    │ suite_id (FK)             │
                           │    │ agent_endpoint            │
                           │    │ status                    │
                           │    │ aggregate_metrics (JSONB) │
                           │    │ total_cases               │
                           │    │ passed_cases              │
                           │    │ security_findings_count   │
                           │    │ artifact_path (S3 경로)   │
                           │    │ started_at                │
                           │    │ completed_at              │
                           │    └───────────┬───────────────┘
                           │                │
                           │    ┌───────────┴───────────────┐
                           │    │  optimization_runs        │
                           │    ├───────────────────────────┤
                           │    │ id (PK, UUID)             │
                           ├───>│ experiment_id (FK)        │
                                │ evaluation_run_id (FK)    │
                                │ status                    │
                                │ total_trials              │
                                │ best_trial_id             │
                                │ improvement_rate          │
                                │ best_config (JSONB)       │
                                │ weak_points (JSONB)       │
                                │ artifact_path (S3 경로)   │
                                │ started_at                │
                                │ completed_at              │
                                └───────────────────────────┘

┌───────────────────────────┐   ┌───────────────────────────┐
│       templates           │   │     pipeline_runs         │
├───────────────────────────┤   ├───────────────────────────┤
│ id (PK, UUID)             │   │ id (PK, UUID)             │
│ name                      │   │ experiment_id (FK)        │
│ agent_type                │   │ status                    │
│ category                  │   │ current_stage (m1/m2/m3)  │
│ prompt_template           │   │ m1_task_id                │
│ parameters (JSONB)        │   │ m2_task_id                │
│ is_default (Boolean)      │   │ m3_task_id                │
│ created_at                │   │ m1_progress (0~100)       │
│ updated_at                │   │ m2_progress (0~100)       │
└───────────────────────────┘   │ m3_progress (0~100)       │
                                │ config (JSONB)            │
┌───────────────────────────┐   │ started_at                │
│   llm_cost_tracking       │   │ completed_at              │
├───────────────────────────┤   │ error_message             │
│ id (PK, UUID)             │   └───────────────────────────┘
│ pipeline_run_id (FK, opt) │
│ module (m1/m2/m3)         │
│ operation                 │
│ provider                  │
│ model                     │
│ input_tokens              │
│ output_tokens             │
│ estimated_cost_usd        │
│ created_at                │
└───────────────────────────┘
```

**설계 원칙:**
1. PostgreSQL에는 메타데이터/요약만 저장, 상세 데이터(개별 테스트케이스, Trial 상세)는 S3에 JSON/Parquet로 저장
2. JSONB 컬럼으로 유연한 메트릭/설정 저장 (스키마 변경 시 마이그레이션 최소화)
3. `artifact_path` 필드로 S3 객체를 참조하여 PostgreSQL-S3 간 연결 유지
4. `llm_cost_tracking` 테이블로 LLM 비용을 모듈별/작업별 추적

### ADR-003: 모듈 간 통신 패턴

**결정:** 동기 호출(함수 레벨) + Celery 비동기 작업을 혼합한다. 모듈 간 REST API는 Streamlit→FastAPI 경계에서만 사용한다.

**통신 구조:**

```
┌──────────────┐   HTTP/REST    ┌──────────────────────────────────┐
│   Streamlit  │ ──────────────>│          FastAPI                  │
│   (Frontend) │<───────────────│                                   │
└──────────────┘                │  ┌────────────────────────────┐  │
                                │  │    API Router Layer         │  │
                                │  │  /api/v1/transfer/*         │  │
                                │  │  /api/v1/pipeline/*         │  │
                                │  │  /api/v1/modules/*          │  │
                                │  └──────────┬─────────────────┘  │
                                │             │ 함수 호출           │
                                │  ┌──────────┴─────────────────┐  │
                                │  │    Service Layer            │  │
                                │  │  M1Service, M2Service, ...  │  │
                                │  └──────────┬─────────────────┘  │
                                │             │ Celery send_task   │
                                └─────────────┼────────────────────┘
                                              │
                                ┌─────────────┴────────────────────┐
                                │         Celery Workers           │
                                │  ┌──────┐ ┌──────┐ ┌──────────┐ │
                                │  │ M1   │ │ M2   │ │ M3       │ │
                                │  │Worker│ │Worker│ │Worker    │ │
                                │  └──────┘ └──────┘ └──────────┘ │
                                └──────────────────────────────────┘
```

**모듈 간 인터페이스 구현:**

| 인터페이스 | SRS ID | 구현 방식 |
|-----------|--------|----------|
| ISynthToTest (M1→M2) | API-001 | FastAPI 엔드포인트 + Service 레이어 함수 호출 |
| ITestToOptimize (M2→M3) | API-002 | FastAPI 엔드포인트 + Service 레이어 함수 호출 |
| IOptimizeToSynth (M3→M1) | API-003 | FastAPI 엔드포인트 + Service 레이어 함수 호출 |

**근거:**
- Streamlit → FastAPI는 별도 프로세스이므로 HTTP 통신 필수
- FastAPI 내부 모듈 간은 Service 레이어의 함수 호출로 처리 (네트워크 오버헤드 없음)
- 장기 실행 작업은 Celery에 위임하여 API 응답 블로킹 방지
- SRS API 엔드포인트(API-001~005)는 Streamlit 프론트엔드에서 호출하는 진입점으로 유지

### ADR-004: 파이프라인 오케스트레이션

**결정:** Celery Canvas(chain)를 기본 오케스트레이션으로 사용하고, 파이프라인 상태를 PostgreSQL `pipeline_runs` 테이블에 영속화한다.

**구현 패턴:**

```python
# core/tasks/pipeline.py
from celery import chain, chord, group
from app.celery_app import celery

@celery.task(bind=True, name="pipeline.run_full")
def run_full_pipeline(self, config: dict) -> str:
    """M1→M2→M3 전체 파이프라인 실행"""
    pipeline_run_id = create_pipeline_run(config)

    workflow = chain(
        run_m1_generation.s(pipeline_run_id, config["m1"]),
        run_m2_evaluation.s(pipeline_run_id, config["m2"]),
        run_m3_optimization.s(pipeline_run_id, config["m3"]),
        finalize_pipeline.s(pipeline_run_id),
    )
    workflow.apply_async()
    return pipeline_run_id


@celery.task(bind=True, name="m1.generate")
def run_m1_generation(self, pipeline_run_id: str, m1_config: dict) -> dict:
    """M1 합성데이터 생성 → 결과를 S3에 저장, 메타데이터 반환"""
    update_pipeline_stage(pipeline_run_id, "m1", "running")
    try:
        result = m1_service.generate(m1_config, progress_callback=self.update_state)
        update_pipeline_stage(pipeline_run_id, "m1", "completed")
        return {"suite_id": str(result.suite_id), "artifact_path": result.artifact_path}
    except Exception as e:
        update_pipeline_stage(pipeline_run_id, "m1", "failed", str(e))
        raise


@celery.task(bind=True, name="m2.evaluate")
def run_m2_evaluation(self, m1_result: dict, pipeline_run_id: str, m2_config: dict) -> dict:
    """M2 테스트 평가 → chain에서 m1_result가 자동 전달됨"""
    update_pipeline_stage(pipeline_run_id, "m2", "running")
    # M2는 기능 평가와 RED팀 테스트를 순차 실행
    eval_result = m2_service.evaluate(m1_result["suite_id"], m2_config)
    redteam_result = m2_service.run_redteam(m1_result["suite_id"], m2_config)
    update_pipeline_stage(pipeline_run_id, "m2", "completed")
    return {
        "evaluation_id": str(eval_result.id),
        "artifact_path": eval_result.artifact_path
    }
```

**상태 머신 준비:**

```python
# core/models/pipeline_state.py
from enum import Enum

class PipelineStage(str, Enum):
    IDLE = "idle"
    M1_RUNNING = "m1_running"
    M1_COMPLETED = "m1_completed"
    M2_RUNNING = "m2_running"
    M2_COMPLETED = "m2_completed"
    M3_RUNNING = "m3_running"
    M3_COMPLETED = "m3_completed"
    COMPLETED = "completed"
    FAILED = "failed"
```

MVP에서는 Celery Canvas의 chain만 사용한다. Post-MVP에서 피드백 루프(M3→M1 재실행) 구현 시 상태 머신 패턴으로 확장한다.

**피드백 루프 종료 조건 (Post-MVP):**
1. 최대 반복 횟수: 설정 가능 (기본값 3회)
2. 개선율 임계값: 직전 사이클 대비 개선율이 1% 미만이면 종료
3. 비용 상한: 누적 LLM 비용이 설정된 상한에 도달하면 종료

### ADR-005: 외부 라이브러리 격리 전략

**결정:** 모든 외부 라이브러리를 Adapter 패턴으로 격리한다. 비즈니스 로직은 내부 스키마만 참조하고, 외부 라이브러리의 데이터 형식은 어댑터 계층에서만 다룬다.

**어댑터 구조:**

```
core/adapters/
├── autorag_adapter.py      # AutoRAG ↔ 내부 스키마
├── ragas_adapter.py         # RAGAS ↔ 내부 스키마
├── promptfoo_adapter.py     # Promptfoo ↔ 내부 스키마
└── storage_adapter.py       # S3/MinIO 스토리지
```

**데이터 형식 변환 흐름:**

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

**각 어댑터의 핵심 메서드:**

```python
# core/adapters/autorag_adapter.py
class AutoRAGAdapter:
    def testcases_to_parquet(self, cases: list[TestCase], path: str) -> str:
        """TestCase 리스트 → AutoRAG qa.parquet 변환 + S3 업로드"""

    def parquet_to_testcases(self, path: str) -> list[TestCase]:
        """AutoRAG qa.parquet → TestCase 리스트 변환"""

    def create_optimization_yaml(self, config: dict) -> str:
        """최적화 설정 → AutoRAG YAML 설정 파일 생성"""

    def parse_optimization_result(self, result_dir: str) -> OptimizationResult:
        """AutoRAG 최적화 결과 디렉토리 → OptimizationResult 변환"""


# core/adapters/ragas_adapter.py
class RAGASAdapter:
    def testcases_to_dataset(self, cases: list[TestCase]) -> "EvaluationDataset":
        """TestCase 리스트 → RAGAS EvaluationDataset 변환"""

    def parse_evaluation_result(self, ragas_result) -> list[MetricScores]:
        """RAGAS evaluate() 결과 → MetricScores 변환"""

    async def compute_custom_metrics(
        self, cases: list[TestCase], results: list[EvaluationResult]
    ) -> dict[str, float]:
        """RAGAS 미지원 메트릭(F1, NDCG) 자체 계산"""


# core/adapters/promptfoo_adapter.py
class PromptfooAdapter:
    def create_redteam_config(self, config: dict) -> str:
        """RED팀 설정 → Promptfoo YAML 파일 생성"""

    async def run_redteam(self, config_path: str, timeout: int) -> list[SecurityFinding]:
        """Promptfoo CLI 실행 → SecurityFinding 리스트 변환"""

    def parse_redteam_output(self, json_output: dict) -> list[SecurityFinding]:
        """Promptfoo JSON 출력 → SecurityFinding 리스트 파싱"""
```

**근거:**
- 외부 라이브러리의 데이터 형식이 서로 다름 (Parquet, RAGAS Dataset, YAML)
- 버전 업그레이드 시 어댑터만 수정하면 비즈니스 로직은 변경 불필요
- 테스트 시 어댑터를 Mock으로 대체 가능

### ADR-006: 비동기 작업 관리

**결정:** Celery Worker를 작업 유형별 큐로 분리하고, 작업 데이터는 S3 파일 경로로 전달한다.

**Celery 설정:**

```python
# core/celery_config.py
from celery import Celery

celery_app = Celery("tips_arf2")

celery_app.conf.update(
    broker_url="redis://redis:6379/0",
    result_backend="redis://redis:6379/1",
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
    timezone="UTC",
    task_track_started=True,
    task_acks_late=True,           # Worker 장애 시 작업 재전송
    worker_prefetch_multiplier=1,  # 한 번에 하나씩 처리
    task_routes={
        "m1.*": {"queue": "generation"},
        "m2.evaluate": {"queue": "evaluation"},
        "m2.redteam": {"queue": "evaluation"},
        "m3.*": {"queue": "optimization"},
        "pipeline.*": {"queue": "default"},
    },
    task_annotations={
        "m3.optimize": {
            "rate_limit": "1/h",   # 동시 최적화 작업 제한
            "time_limit": 86400,   # 24시간 최대 실행
            "soft_time_limit": 72000,  # 20시간 소프트 리밋
        },
        "m2.redteam": {
            "time_limit": 7200,    # 2시간 최대
            "soft_time_limit": 6000,
        },
    },
)
```

**작업 직렬화 전략:**

Celery 작업 인자로 대용량 데이터를 직접 전달하지 않는다. 파일 경로만 전달하고 Worker가 S3에서 직접 읽는다.

```python
# 올바른 패턴: 파일 경로 전달
run_m2_evaluation.delay(
    suite_id="uuid-...",
    artifact_path="s3://tips-arf2/test-suites/uuid.json",
    config={"metrics": ["precision", "recall"]}
)

# 피해야 할 패턴: 대용량 데이터 직접 전달
# run_m2_evaluation.delay(test_cases=[...10000건...])  # 금지
```

**재시도/타임아웃 전략:**

```python
@celery_app.task(
    bind=True,
    autoretry_for=(ConnectionError, TimeoutError),
    retry_backoff=True,        # 지수 백오프
    retry_backoff_max=600,     # 최대 10분 대기
    retry_jitter=True,         # 재시도 시간에 랜덤성 추가
    max_retries=3,
)
def run_m1_generation(self, ...):
    ...
```

### ADR-007: Promptfoo Node.js 통합

**결정:** Python CLI 래퍼 클래스에서 `subprocess`로 Promptfoo를 실행하고, Docker multi-stage build로 Node.js 런타임을 포함한다.

**CLI 래퍼 설계:**

```python
# core/adapters/promptfoo_adapter.py
import asyncio
import json
import tempfile
from pathlib import Path
from typing import Optional


class PromptfooAdapter:
    def __init__(
        self,
        node_path: str = "node",
        promptfoo_path: str = "promptfoo",
        default_timeout: int = 3600,  # 1시간
        working_dir: Optional[str] = None,
    ):
        self.node_path = node_path
        self.promptfoo_path = promptfoo_path
        self.default_timeout = default_timeout
        self.working_dir = working_dir or tempfile.mkdtemp()

    async def run_redteam(
        self,
        config_path: str,
        timeout: Optional[int] = None,
    ) -> list[SecurityFinding]:
        """Promptfoo RED팀 테스트 실행"""
        timeout = timeout or self.default_timeout

        cmd = [
            self.promptfoo_path,
            "redteam", "run",
            "--config", config_path,
            "--output", "json",
            "--no-progress-bar",
        ]

        try:
            process = await asyncio.create_subprocess_exec(
                *cmd,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
                cwd=self.working_dir,
            )
            stdout, stderr = await asyncio.wait_for(
                process.communicate(), timeout=timeout
            )

            if process.returncode != 0:
                raise PromptfooExecutionError(
                    f"Promptfoo 실행 실패 (code={process.returncode}): "
                    f"{stderr.decode('utf-8', errors='replace')}"
                )

            result = json.loads(stdout.decode("utf-8"))
            return self.parse_redteam_output(result)

        except asyncio.TimeoutError:
            process.kill()
            raise PromptfooTimeoutError(
                f"Promptfoo 실행이 {timeout}초 타임아웃을 초과했습니다"
            )

    def parse_redteam_output(self, output: dict) -> list[SecurityFinding]:
        """Promptfoo JSON 출력 → SecurityFinding 리스트 변환"""
        findings = []
        for result in output.get("results", []):
            for assertion in result.get("gradingResult", {}).get("componentResults", []):
                if not assertion.get("pass", True):
                    findings.append(SecurityFinding(
                        category=self._map_plugin_to_category(assertion.get("assertion", {}).get("type", "")),
                        severity=self._determine_severity(assertion),
                        description=assertion.get("reason", ""),
                        test_input=result.get("prompt", {}).get("raw", ""),
                        actual_output=result.get("response", {}).get("output", ""),
                        passed=False,
                    ))
        return findings

    @staticmethod
    def _map_plugin_to_category(plugin_type: str) -> str:
        """Promptfoo 플러그인 → 내부 카테고리 매핑"""
        mapping = {
            "pii": "pii",
            "prompt-injection": "prompt_injection",
            "jailbreak": "jailbreak",
            "harmful": "harmful",
            "bola": "api_abuse",
            "bfla": "api_abuse",
            "training-data": "info_leak",
        }
        for key, category in mapping.items():
            if key in plugin_type.lower():
                return category
        return "unknown"
```

**Docker multi-stage build:**

```dockerfile
# Dockerfile
FROM node:20-slim AS node-base
RUN npm install -g promptfoo@0.120.25

FROM python:3.10-slim AS runtime
# Node.js 런타임 복사
COPY --from=node-base /usr/local/bin/node /usr/local/bin/node
COPY --from=node-base /usr/local/lib/node_modules /usr/local/lib/node_modules
RUN ln -s /usr/local/lib/node_modules/promptfoo/dist/src/main.js /usr/local/bin/promptfoo \
    && chmod +x /usr/local/bin/promptfoo

# Python 의존성
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . /app
WORKDIR /app
```

### ADR-008: 에러 처리 및 로깅 전략

**결정:** 도메인별 예외 계층을 정의하고, FastAPI 전역 핸들러 + structlog 구조화 로깅을 적용한다.

**예외 클래스 계층:**

```python
# core/exceptions.py

class ARFBaseError(Exception):
    """최상위 예외 클래스"""
    def __init__(self, message: str, error_code: str, details: dict | None = None):
        self.message = message
        self.error_code = error_code
        self.details = details or {}
        super().__init__(self.message)


# --- 모듈별 예외 ---

class DataGenerationError(ARFBaseError):
    """M1 합성데이터 생성 실패"""
    pass

class ValidationError(ARFBaseError):
    """M1 품질 검증 실패"""
    pass

class EvaluationError(ARFBaseError):
    """M2 평가 실행 실패"""
    pass

class RedTeamError(ARFBaseError):
    """M2 RED팀 테스트 실패"""
    pass

class OptimizationError(ARFBaseError):
    """M3 최적화 실행 실패"""
    pass

class PipelineError(ARFBaseError):
    """파이프라인 오케스트레이션 실패"""
    pass


# --- 인프라 예외 ---

class StorageError(ARFBaseError):
    """S3/MinIO 스토리지 접근 실패"""
    pass

class ExternalServiceError(ARFBaseError):
    """외부 서비스(LLM API, AutoRAG 등) 호출 실패"""
    pass

class PromptfooExecutionError(ExternalServiceError):
    """Promptfoo CLI 실행 실패"""
    pass

class PromptfooTimeoutError(ExternalServiceError):
    """Promptfoo CLI 타임아웃"""
    pass

class LLMAPIError(ExternalServiceError):
    """LLM API 호출 실패"""
    pass

class CostLimitExceededError(ARFBaseError):
    """LLM API 비용 상한 초과"""
    pass
```

**HTTP 에러 코드 매핑:**

| 예외 클래스 | HTTP 코드 | 에러 코드 예시 |
|-----------|----------|--------------|
| `ValidationError` (Pydantic) | 422 | `VALIDATION_ERROR` |
| `ARFBaseError` (일반) | 400 | `BAD_REQUEST` |
| `StorageError` | 502 | `STORAGE_UNAVAILABLE` |
| `ExternalServiceError` | 502 | `EXTERNAL_SERVICE_ERROR` |
| `CostLimitExceededError` | 429 | `COST_LIMIT_EXCEEDED` |
| `LLMAPIError` | 502 | `LLM_API_ERROR` |
| 기타 미처리 | 500 | `INTERNAL_SERVER_ERROR` |

**전역 에러 핸들러:**

```python
# app/error_handlers.py
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

def register_error_handlers(app: FastAPI):
    @app.exception_handler(ARFBaseError)
    async def arf_error_handler(request: Request, exc: ARFBaseError):
        status_map = {
            "COST_LIMIT_EXCEEDED": 429,
            "STORAGE_UNAVAILABLE": 502,
            "EXTERNAL_SERVICE_ERROR": 502,
            "LLM_API_ERROR": 502,
        }
        status_code = status_map.get(exc.error_code, 400)
        return JSONResponse(
            status_code=status_code,
            content={
                "status": "error",
                "error": {
                    "code": exc.error_code,
                    "message": exc.message,
                    "details": exc.details,
                },
                "data": None,
                "metadata": None,
            },
        )
```

**로깅 전략:**

```python
# core/logging.py
import structlog

def setup_logging(log_level: str = "INFO"):
    structlog.configure(
        processors=[
            structlog.contextvars.merge_contextvars,
            structlog.processors.add_log_level,
            structlog.processors.TimeStamper(fmt="iso"),
            structlog.processors.StackInfoRenderer(),
            structlog.processors.format_exc_info,
            structlog.processors.JSONRenderer(),
        ],
        wrapper_class=structlog.make_filtering_bound_logger(
            structlog.get_level_from_name(log_level)
        ),
        context_class=dict,
        logger_factory=structlog.PrintLoggerFactory(),
    )
```

| 로그 레벨 | 사용 케이스 |
|----------|-----------|
| DEBUG | 외부 라이브러리 호출 상세, 데이터 변환 중간 결과 |
| INFO | 작업 시작/완료, 파이프라인 상태 전환, API 요청/응답 |
| WARNING | 재시도 발생, 비용 임계치 접근, 외부 서비스 응답 지연 |
| ERROR | 작업 실패, 외부 서비스 오류, 데이터 무결성 위반 |
| CRITICAL | 시스템 장애, DB 연결 불가, 스토리지 접근 불가 |

**LLM API 비용 추적 미들웨어:**

```python
# core/middleware/cost_tracker.py
import structlog
from core.models.cost import LLMCostRecord

logger = structlog.get_logger()

class LLMCostTracker:
    """LLM API 호출 비용을 추적하는 유틸리티 클래스"""

    # 대략적인 토큰당 비용 (USD, 2026 기준)
    COST_PER_1K_TOKENS = {
        "gpt-4o": {"input": 0.0025, "output": 0.01},
        "gpt-4o-mini": {"input": 0.00015, "output": 0.0006},
        "claude-3-5-sonnet": {"input": 0.003, "output": 0.015},
    }

    async def track_call(
        self,
        module: str,              # m1, m2, m3
        operation: str,           # generate, validate, evaluate, optimize
        provider: str,
        model: str,
        input_tokens: int,
        output_tokens: int,
        pipeline_run_id: str | None = None,
    ) -> LLMCostRecord:
        cost = self._estimate_cost(model, input_tokens, output_tokens)
        record = LLMCostRecord(
            module=module,
            operation=operation,
            provider=provider,
            model=model,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            estimated_cost_usd=cost,
            pipeline_run_id=pipeline_run_id,
        )
        await self._save_record(record)
        logger.info(
            "llm_api_call",
            module=module,
            operation=operation,
            model=model,
            tokens=input_tokens + output_tokens,
            cost_usd=cost,
        )
        return record

    async def check_budget(self, pipeline_run_id: str, limit_usd: float) -> bool:
        """현재 파이프라인 실행의 누적 비용이 상한을 초과하는지 검사"""
        total = await self._get_total_cost(pipeline_run_id)
        if total >= limit_usd:
            raise CostLimitExceededError(
                message=f"LLM 비용 상한 초과: ${total:.2f} / ${limit_usd:.2f}",
                error_code="COST_LIMIT_EXCEEDED",
                details={"total_cost": total, "limit": limit_usd},
            )
        return True
```

**데이터 보존 정책 (PRD 검증 보고서 반영):**

| 데이터 유형 | 보존 기간 | 보존 위치 | 비고 |
|-----------|----------|----------|------|
| 파이프라인 실행 메타데이터 | 무기한 | PostgreSQL | experiments, pipeline_runs 테이블 |
| 평가 결과 요약 | 무기한 | PostgreSQL | evaluation_runs 테이블 |
| LLM 비용 추적 | 1년 | PostgreSQL | llm_cost_tracking 테이블 |
| 생성 데이터 (Parquet) | 실험 삭제 시 | S3 | 사용자가 실험을 삭제하면 연관 아티팩트도 삭제 |
| 평가 상세 결과 | 실험 삭제 시 | S3 | 상동 |
| 최적화 Trial 상세 | 실험 삭제 시 | S3 | 상동 |
| 시스템 로그 | 30일 | 파일시스템 | 로그 로테이션 적용 |

### ADR-009: 보안 아키텍처

**결정:** 환경 변수 기반 시크릿 관리 + CORS 화이트리스트 + RED팀 테스트 격리를 적용한다.

**API 키 관리:**

```python
# core/config.py
from pydantic_settings import BaseSettings
from pydantic import Field, SecretStr


class Settings(BaseSettings):
    # Database
    database_url: str = Field(..., description="PostgreSQL 연결 문자열")

    # Redis
    redis_url: str = Field(default="redis://redis:6379/0")

    # S3/MinIO
    s3_endpoint_url: str = Field(default="http://minio:9000")
    s3_access_key: SecretStr = Field(...)
    s3_secret_key: SecretStr = Field(...)
    s3_bucket_name: str = Field(default="tips-arf2")

    # LLM Providers
    openai_api_key: SecretStr = Field(default=None)
    anthropic_api_key: SecretStr = Field(default=None)

    # Promptfoo
    promptfoo_path: str = Field(default="promptfoo")
    promptfoo_timeout: int = Field(default=3600)

    # Cost Management
    cost_limit_per_run_usd: float = Field(default=50.0)

    # Application
    log_level: str = Field(default="INFO")
    cors_origins: list[str] = Field(default=["http://localhost:8501"])

    model_config = {"env_file": ".env", "env_file_encoding": "utf-8"}
```

**CORS 설정:**

```python
# app/main.py
from fastapi.middleware.cors import CORSMiddleware

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,  # Streamlit 주소만 허용
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
```

**RED팀 테스트 격리:**
- RED팀 테스트 대상 Agent 엔드포인트는 사용자가 명시적으로 입력
- RED팀 테스트 실행 시 별도 Celery 큐(`evaluation`)에서 처리
- RED팀 테스트 결과에 테스트 환경 메타데이터(엔드포인트 URL, 테스트 시간) 기록
- 프로덕션 Agent 엔드포인트에 대한 RED팀 테스트 실행 시 경고 표시 (Streamlit UI에서)

---

## Implementation Patterns & Consistency Rules

### Naming Conventions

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

### Project Organization

계층 구조 원칙:
1. **의존성 방향**: `app` → `modules` → `core` (단방향만 허용)
2. **모듈 간 직접 import 금지**: `modules/m1/`에서 `modules/m2/`를 직접 import하지 않음. `core/`를 통해서만 데이터 교환
3. **외부 라이브러리 import**: `core/adapters/`에서만 외부 라이브러리를 직접 import

### API Response Format

모든 API 엔드포인트는 통일된 응답 구조를 사용한다:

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


# 사용 예시
@router.get("/api/v1/pipeline/status")
async def get_pipeline_status() -> APIResponse[PipelineStatusResponse]:
    status = await pipeline_service.get_status()
    return APIResponse(
        status="success",
        data=status,
        metadata={"requested_at": datetime.utcnow().isoformat()},
    )
```

### Error Handling Pattern

모든 서비스 메서드에서 예외를 잡아 도메인 예외로 변환한다:

```python
# modules/m1/service.py
class M1Service:
    async def generate(self, config: M1Config) -> TestSuite:
        try:
            # AutoRAG 어댑터를 통해 데이터 생성
            raw_data = await self.autorag_adapter.create_qa_data(config)
            # 내부 스키마로 변환
            test_cases = self.autorag_adapter.parquet_to_testcases(raw_data)
            # 품질 검증
            validated = await self._validate(test_cases)
            return TestSuite(name=config.name, test_cases=validated)
        except AutoRAGError as e:
            raise DataGenerationError(
                message=f"합성데이터 생성 실패: {e}",
                error_code="DATA_GENERATION_FAILED",
                details={"original_error": str(e), "config": config.dict()},
            )
```

### Data Exchange Format

모듈 간 데이터 교환 시 반드시 내부 스키마를 경유한다:

```
M1 생성 → [AutoRAG Parquet] → autorag_adapter → TestCase[] → 내부 저장
                                                      │
M2 평가 ← ragas_adapter ← TestCase[] ←───────────────┘
                │
                └→ [RAGAS EvaluationDataset] → evaluate() → MetricScores
                                                                │
M2 보안 ← promptfoo_adapter ← TestCase[] ←───────────────────┘
                │
                └→ [Promptfoo YAML] → CLI → [JSON] → SecurityFinding[]
                                                           │
M3 최적화 ← autorag_adapter ← EvaluationResult[] ←───────┘
```

---

## Project Structure & Boundaries

### Complete Directory Structure

```
tips-arf2/
├── docker-compose.yml              # 전체 서비스 구성
├── Dockerfile                      # FastAPI + Node.js 런타임
├── Dockerfile.streamlit             # Streamlit 프론트엔드
├── Dockerfile.worker                # Celery Worker
├── requirements.txt                 # Python 의존성
├── .env.example                     # 환경 변수 템플릿
├── pyproject.toml                   # 프로젝트 설정, 린터/포매터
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
│   │
│   ├── schemas/                     # Pydantic v2 내부 스키마
│   │   ├── __init__.py
│   │   ├── test_case.py             # TestCase, TestSuite
│   │   ├── evaluation_result.py     # EvaluationResult, MetricScores
│   │   ├── optimization_result.py   # OptimizationResult, TrialResult
│   │   ├── pipeline.py              # PipelineConfig, PipelineStatus
│   │   └── response.py              # APIResponse (통합 응답 구조)
│   │
│   ├── models/                      # SQLAlchemy ORM 모델
│   │   ├── __init__.py
│   │   ├── base.py                  # DeclarativeBase, 공통 믹스인
│   │   ├── experiment.py            # Experiment 테이블
│   │   ├── test_suite.py            # TestSuite 테이블
│   │   ├── evaluation_run.py        # EvaluationRun 테이블
│   │   ├── optimization_run.py      # OptimizationRun 테이블
│   │   ├── pipeline_run.py          # PipelineRun 테이블
│   │   └── cost.py                  # LLMCostRecord 테이블
│   │
│   ├── database.py                  # async 세션 팩토리, engine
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
│       └── cost_tracker.py          # LLM 비용 추적
│
├── modules/                         # 비즈니스 로직 모듈
│   ├── __init__.py
│   │
│   ├── m1/                          # 합성데이터 생성 모듈
│   │   ├── __init__.py
│   │   ├── service.py               # M1Service (생성, 검증, 전달)
│   │   ├── generator.py             # 데이터 생성 로직
│   │   ├── validator.py             # 품질 검증 로직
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
│   │   └── 5_settings.py            # 설정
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
│   └── acceptance/                  # ATDD 인수 테스트
│       └── (Story별 생성)
│
├── scripts/                         # 유틸리티 스크립트
│   ├── init_db.py                   # DB 초기화
│   ├── seed_templates.py            # 기본 템플릿 시드 데이터
│   └── health_check.py              # 헬스 체크
│
├── docs/                            # 원본 문서
│   └── AI_Agent_Reliability_Framework_SRS_v2.docx
│
└── _bmad-output/                    # 기획 산출물
    ├── project-context.md
    └── planning-artifacts/
        ├── prd.md
        ├── architecture.md          # 본 문서
        ├── prd-validation-report.md
        ├── research/
        │   └── technical-research-report.md
        └── epics.md                 # (향후 생성)
```

### Architectural Boundaries

**모듈 간 의존성 규칙:**

```
┌─────────────────────────────────────┐
│         app/ (API Layer)            │  ← 외부 진입점만 정의
│   의존: modules/, core/             │
└──────────────┬──────────────────────┘
               │ import
┌──────────────┴──────────────────────┐
│      modules/ (Business Logic)      │  ← 비즈니스 로직
│   의존: core/ (만 허용)             │
│   금지: modules/m1 → modules/m2    │  ← 모듈 간 직접 import 금지
└──────────────┬──────────────────────┘
               │ import
┌──────────────┴──────────────────────┐
│        core/ (Shared Layer)         │  ← 공유 인프라
│   의존: 외부 라이브러리 (adapters/)  │
│   schemas, models, adapters, tasks  │
└─────────────────────────────────────┘
```

**핵심 경계 규칙:**

1. **API Boundary**: Streamlit → FastAPI HTTP 통신만 허용. Streamlit이 DB나 S3에 직접 접근하지 않음
2. **Data Boundary**: 모듈 간 데이터 교환은 반드시 `core/schemas/`의 내부 스키마를 통해
3. **Adapter Boundary**: 외부 라이브러리(AutoRAG, RAGAS, Promptfoo)는 `core/adapters/`에서만 import. 모듈 Service에서 직접 import 금지
4. **Task Boundary**: Celery 작업 함수(`core/tasks/`)는 Service를 호출만 하고, 비즈니스 로직을 직접 포함하지 않음

### Integration Points

**내부 통합 (M1→M2→M3 데이터 흐름):**

```
M1 Service                    M2 Service                    M3 Service
    │                              │                              │
    ├─ generate()                  ├─ evaluate()                  ├─ optimize()
    │   └─ AutoRAGAdapter          │   └─ RAGASAdapter            │   └─ AutoRAGAdapter
    │       .create_qa_data()      │       .testcases_to_dataset()│       .create_optimization_yaml()
    │                              │                              │
    ├─ validate()                  ├─ run_redteam()               ├─ analyze_weakpoints()
    │   └─ RAGASAdapter            │   └─ PromptfooAdapter        │
    │       .evaluate()            │       .run_redteam()         │
    │                              │                              │
    └─ transfer_to_m2()            └─ transfer_to_m3()            └─ feedback_to_m1()
        └─ StorageAdapter              └─ StorageAdapter              └─ StorageAdapter
            .upload()                      .upload()                      .upload()
```

**외부 통합:**

| 외부 서비스 | 통합 방식 | 프로토콜 | 실패 처리 |
|-----------|----------|---------|----------|
| LLM Provider (OpenAI/Anthropic) | HTTP API | REST/JSON | 재시도 3회 + 지수 백오프 |
| AutoRAG | Python 직접 호출 | 함수 호출 | 래퍼에서 예외 변환 |
| RAGAS | Python 직접 호출 | 함수 호출 / async | 래퍼에서 예외 변환 |
| Promptfoo | CLI subprocess | stdin/stdout JSON | 타임아웃 + 프로세스 kill |
| PostgreSQL | SQLAlchemy async | TCP | 연결 풀 재시도 |
| Redis | Celery/직접 | TCP | 자동 재연결 |
| MinIO/S3 | boto3 | HTTP/S3 | 재시도 3회 |
| 테스트 대상 Agent | HTTP API | REST | 사용자 설정 타임아웃 |

---

## Architecture Validation Results

### Requirements Coverage

**M1 합성데이터 생성 모듈 (10개 FR):**

| FR ID | 요구사항 | 아키텍처 구성요소 |
|-------|---------|-----------------|
| FR-M1-001 | Agent 유형별 템플릿 | `modules/m1/templates.py` + DB `templates` |
| FR-M1-002 | Testing/Training/Security 타입 | `core/schemas/test_case.py::TestType` enum |
| FR-M1-003 (P1) | 커스텀 템플릿 CRUD | `modules/m1/templates.py` + API CRUD |
| FR-M1-004 | LLM 기반 합성 생성 | `modules/m1/generator.py` + `AutoRAGAdapter` |
| FR-M1-005 | 도메인 특성 반영 | `TestCaseMetadata.domain` + 생성 프롬프트 조건 |
| FR-M1-006 | TestCase 스키마 준수 | `core/schemas/test_case.py` Pydantic 검증 |
| FR-M1-007 | 배치 생성 | `core/tasks/m1_tasks.py` Celery 비동기 |
| FR-M1-008 | LLM 기반 품질 검증 | `modules/m1/validator.py` + `RAGASAdapter` |
| FR-M1-009 | M2 전달 (ISynthToTest) | `app/api/v1/transfer.py` API-001 |
| FR-M1-010 (P1) | 피드백 루프 생성 | `modules/m1/generator.py` + `OptimizationResult.weak_points` |

**M2 테스트 자동화 모듈 (11개 FR):**

| FR ID | 요구사항 | 아키텍처 구성요소 |
|-------|---------|-----------------|
| FR-M2-001 | TestSuite 자동 로딩 | `modules/m2/service.py` + `StorageAdapter` |
| FR-M2-002 | Agent 엔드포인트 설정 | `modules/m2/schemas.py::AgentConfig` |
| FR-M2-003 | 메트릭 선택/구성 | `modules/m2/evaluator.py` + `MetricScores` 필드 선택 |
| FR-M2-004 (P1) | YAML 설정 | `modules/m2/schemas.py` + YAML 직렬화 |
| FR-M2-005 | RAG 검색 평가 | `RAGASAdapter` (Precision, Recall) + `custom_metrics.py` (F1, NDCG) |
| FR-M2-006 | 생성 품질 평가 | `RAGASAdapter` (Relevancy, Faithfulness) |
| FR-M2-007 | 보안 테스트 | `PromptfooAdapter` (PII, Injection, Jailbreak) |
| FR-M2-008 | RED팀 테스트 | `PromptfooAdapter` (Info Leak, API Abuse, Harmful) |
| FR-M2-009 | 대시보드 | `frontend/pages/3_test_evaluation.py` + Plotly |
| FR-M2-010 | M3 전달 (ITestToOptimize) | `app/api/v1/transfer.py` API-002 |
| FR-M2-011 (P1) | 취약점 우선순위 | `modules/m2/redteam.py::prioritize_findings()` |

**M3 LLM/RAG 최적화 모듈 (10개 FR):**

| FR ID | 요구사항 | 아키텍처 구성요소 |
|-------|---------|-----------------|
| FR-M3-001 | 8개 노드 파이프라인 | `AutoRAGAdapter` + YAML 설정 생성 |
| FR-M3-002 | 최적화 대상 자동 식별 | `modules/m3/analyzer.py` |
| FR-M3-003 | 평가 지표 선택 | `modules/m3/schemas.py::OptimizationConfig` |
| FR-M3-004 (P1) | YAML 설정 | `AutoRAGAdapter.create_optimization_yaml()` |
| FR-M3-005 | 조합 자동 생성/실행 | `modules/m3/optimizer.py` + Celery |
| FR-M3-006 | Grid Search | AutoRAG Greedy 알고리즘 활용 |
| FR-M3-007 (P1) | 실시간 모니터링 | Celery 상태 폴링 + `pipeline_runs` 테이블 |
| FR-M3-008 | 최적 파라미터 리포트 | `modules/m3/service.py` + `OptimizationResult` |
| FR-M3-009 | 시각화 대시보드 | `frontend/pages/4_optimization.py` + Plotly |
| FR-M3-010 | M1 피드백 | `app/api/v1/transfer.py` API-003 + `OptimizationResult.weak_points` |

**통합 파이프라인 (4개 FR):**

| FR ID | 요구사항 | 아키텍처 구성요소 |
|-------|---------|-----------------|
| FR-PIP-001 | 전체 파이프라인 자동 실행 | `core/tasks/pipeline_tasks.py` Celery chain |
| FR-PIP-002 | 이벤트 기반 트리거 | chain 콜백으로 다음 단계 자동 시작 |
| FR-PIP-003 | 상태 실시간 추적 | `pipeline_runs` 테이블 + API-004 |
| FR-PIP-004 (P1) | 실패 시 재실행 | 상태 머신 패턴 (Post-MVP) |

**내부 API (5개):**

| FR ID | 엔드포인트 | 아키텍처 구성요소 |
|-------|----------|-----------------|
| FR-API-001 | POST /api/v1/transfer/testcases | `app/api/v1/transfer.py` |
| FR-API-002 | POST /api/v1/transfer/results | `app/api/v1/transfer.py` |
| FR-API-003 | POST /api/v1/transfer/feedback | `app/api/v1/transfer.py` |
| FR-API-004 | GET /api/v1/pipeline/status | `app/api/v1/pipeline.py` |
| FR-API-005 | POST /api/v1/pipeline/trigger | `app/api/v1/pipeline.py` |

**커버리지 요약:** P0 33개 + P1 7개 = 전체 40개 FR 중 40개 매핑 완료 (100%)

### Non-Functional Requirements Coverage

| NFR ID | 요구사항 | 달성 전략 |
|--------|---------|----------|
| NFR-P01 | 합성데이터 생성 300ms/건 | AutoRAG 배치 처리 + Celery 비동기. LLM API 호출 시간은 외부 의존이므로 시스템 처리 시간만 측정 |
| NFR-P02 | 검증 정확도 F1 >= 0.9 | RAGAS 기반 검증 + 자체 품질 필터링. 성능 미달 시 검증 프롬프트 튜닝 |
| NFR-P03 | 테스트 처리 300ms/건 | RAGAS 비동기 `ascore()` 활용 + Celery 배치 처리 |
| NFR-P04 | 테스트 정확도 Loss <= 0.1 | RAGAS 표준 메트릭 사용 + 커스텀 메트릭(F1, NDCG) 자체 구현 |
| NFR-P05 | 최적화 3분/Trial | AutoRAG Greedy 알고리즘 활용. GPU Worker 전용 큐로 리소스 보장 |
| NFR-P06 | 최적화 개선도 5% | AutoRAG 네이티브 최적화. 개선율 미달 시 탐색 범위 확장 또는 사용자에게 리포트 |

**추가 성능 요구사항:**

| 항목 | 목표 | 달성 전략 |
|------|------|----------|
| API 응답 시간 | 단순 조회 500ms 이내 | FastAPI async + asyncpg + 인덱싱 |
| 대시보드 로딩 | 3초 이내 | PostgreSQL 요약 데이터 조회 (상세는 lazy loading) |
| 동시 사용자 | 최소 5명 | FastAPI async Worker + Celery 작업 큐 분리 |

### Risk Mitigation Mapping

| PRD 리스크 | 영향도 | 아키텍처 대응 |
|-----------|--------|-------------|
| Risk 1: 순환 오케스트레이션 복잡도 | 높음 | ADR-004: Celery Canvas chain으로 단순 시작, 상태 머신 패턴 준비. 피드백 루프는 Post-MVP |
| Risk 2: 데이터 형식 변환 부담 | 중간 | ADR-005: Adapter 패턴으로 격리. 내부 스키마(Pydantic) 중심 설계 |
| Risk 3: Promptfoo Node.js 의존성 | 중간 | ADR-007: CLI 래퍼 + Docker multi-stage build. subprocess 에러/타임아웃 표준화 |
| Risk 4: LLM API 비용 누적 | 중간 | ADR-008: `LLMCostTracker` 미들웨어. 파이프라인별 비용 상한. `llm_cost_tracking` DB 테이블 |
| Risk 5: AutoRAG API 불안정성 | 중간 | ADR-005: v0.3.21 고정 + `AutoRAGAdapter` 래퍼로 직접 API 격리 |
| Risk 6: MinIO 유지보수 모드 | 낮음~중간 | ADR-002: boto3(S3 호환 API)만 사용. `StorageAdapter`로 스토리지 교체 가능 |

### Architecture Readiness Assessment

**Overall Status:** 설계 완료 — 구현 준비 상태

**Confidence Level:** 높음

- 핵심 기술 스택(FastAPI, Celery, PostgreSQL, Redis)은 검증된 프로덕션 스택
- 외부 라이브러리(AutoRAG, RAGAS, Promptfoo)가 SRS 요구사항 대부분을 네이티브로 지원
- Adapter 패턴으로 외부 의존성을 격리하여 유지보수성 확보
- PRD 40개 FR 전체에 대한 아키텍처 구성요소 매핑 완료

**Key Strengths:**

1. **모듈러 모놀리스**: 팀 규모에 적합한 아키텍처로, 모듈 간 경계가 명확하면서 배포는 단순
2. **Adapter 패턴**: 외부 라이브러리 격리로 버전 업그레이드/교체 영향 최소화
3. **Pydantic v2 내부 스키마**: SRS 3.1~3.3 인터페이스 스키마를 타입 안전한 Python 모델로 구현
4. **비용 추적 내장**: LLM 비용을 아키텍처 수준에서 추적하여 운영 가시성 확보
5. **점진적 확장 설계**: MVP → Post-MVP 전환 시 상태 머신 패턴으로 자연스럽게 진화 가능

**향후 고려사항:**

1. **AutoRAG 버전 업그레이드**: v0.3.x → v0.4.x 전환 시 `AutoRAGAdapter` 수정 필요. 래퍼 계층이 있으므로 비즈니스 로직 변경 없이 대응 가능
2. **MinIO 대안 검토**: MinIO 유지보수 모드 장기화 시 AWS S3, Cloudflare R2 등 S3 호환 스토리지로 교체. `StorageAdapter`만 수정
3. **피드백 루프 복잡도**: Post-MVP에서 M3→M1 피드백 루프 구현 시, Celery Canvas의 한계를 넘으면 상태 머신 패턴으로 전환
4. **RAGAS v0.4.x API 변경**: v0.4.x에서 API가 크게 변경됨. `RAGASAdapter`가 이를 흡수. 온라인 자료 중 구버전 코드에 주의
5. **Celery Worker 모니터링**: Flower 또는 별도 모니터링 도구를 Docker Compose에 추가하여 Worker 상태 가시성 확보 권장

---

*— 문서 끝 —*
