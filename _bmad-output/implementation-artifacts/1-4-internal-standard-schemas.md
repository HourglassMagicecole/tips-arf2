# Story 1.4: 내부 표준 스키마 정의 (TestCase, EvaluationResult, OptimizationResult)

Status: done

## Story

As a 개발자,
I want 모든 모듈이 공유하는 내부 표준 데이터 스키마가 정의되어 있기를,
So that 모듈 간 데이터 교환이 일관된 구조로 이루어진다.

## Acceptance Criteria (AC)

### AC-1: TestCase 관련 스키마 정의

**Given** 내부 스키마가 정의되어 있지 않을 때
**When** core/schemas/test_case.py를 구현하면
**Then** 다음 모델들이 정의된다:

- `TestType` — `str, Enum`: `TESTING = "testing"`, `TRAINING = "training"`, `SECURITY = "security"`
- `ValidationStatus` — `str, Enum`: `PENDING = "PENDING"`, `PASSED = "PASSED"`, `FAILED = "FAILED"`
- `TestCaseInput` — BaseModel:
  - `query: str` — 필수, min_length=1, 사용자 질문
  - `context: list[str]` — 기본값 빈 리스트, RAG 컨텍스트 문서 목록
- `TestCaseExpectedOutput` — BaseModel:
  - `response: str` — 필수, 기대 응답 (Ground Truth)
  - `retrieval_gt: list[str]` — 기본값 빈 리스트, 검색 정답 문서 ID 목록
- `TestCaseMetadata` — BaseModel:
  - `domain: str | None` — 기본값 None
  - `difficulty: str | None` — 기본값 None
  - `tags: list[str]` — 기본값 빈 리스트
  - `agent_type: str | None` — 기본값 None
  - `created_at: datetime` — 기본값 `datetime.utcnow`
- `TestCase` — BaseModel:
  - `id: UUID` — 기본값 `uuid4()`
  - `input: TestCaseInput` — 필수
  - `expected_output: TestCaseExpectedOutput` — 필수
  - `test_type: TestType` — 필수
  - `metadata: TestCaseMetadata` — 기본값 `TestCaseMetadata()`
  - `validation_status: ValidationStatus` — 기본값 `ValidationStatus.PENDING`
- `TestSuite` — BaseModel:
  - `id: UUID` — 기본값 `uuid4()`
  - `name: str` — 필수
  - `test_cases: list[TestCase]` — 필수
  - `created_at: datetime` — 기본값 `datetime.utcnow`
  - `@field_validator("test_cases")` — 최소 1개 TestCase 필수 (빈 리스트 시 ValueError)

**And** FR-M1-006의 TestCase 스키마(id, input.query, input.context, expected_output, test_type, metadata, validation_status)를 준수한다

### AC-2: EvaluationResult 관련 스키마 정의

**Given** 평가 결과 스키마가 없을 때
**When** core/schemas/evaluation_result.py를 구현하면
**Then** 다음 모델들이 정의된다:

- `MetricScores` — BaseModel:
  - `context_precision: float | None` — 기본값 None, ge=0.0, le=1.0
  - `context_recall: float | None` — 기본값 None, ge=0.0, le=1.0
  - `context_f1: float | None` — 기본값 None, ge=0.0, le=1.0
  - `ndcg: float | None` — 기본값 None, ge=0.0, le=1.0
  - `answer_relevancy: float | None` — 기본값 None, ge=0.0, le=1.0
  - `faithfulness: float | None` — 기본값 None, ge=0.0, le=1.0
- `SecurityFinding` — BaseModel:
  - `category: str` — 필수 (pii, prompt_injection, jailbreak, info_leak, api_abuse, harmful)
  - `severity: str` — 필수 (critical, high, medium, low)
  - `description: str` — 필수
  - `test_input: str` — 필수
  - `actual_output: str` — 필수
  - `passed: bool` — 필수
- `EvaluationResult` — BaseModel:
  - `evaluation_id: UUID` — 기본값 `uuid4()`
  - `testcase_id: UUID` — 필수
  - `actual_output: str` — 필수
  - `metrics: MetricScores` — 기본값 `MetricScores()`
  - `security_findings: list[SecurityFinding]` — 기본값 빈 리스트
  - `pass_status: bool` — 필수
  - `failure_reason: str | None` — 기본값 None
  - `latency_ms: float` — 필수
  - `evaluated_at: datetime` — 기본값 `datetime.utcnow`
- `EvaluationSummary` — BaseModel:
  - `id: UUID` — 기본값 `uuid4()`
  - `suite_id: UUID` — 필수
  - `results: list[EvaluationResult]` — 필수
  - `aggregate_metrics: MetricScores` — 필수
  - `total_cases: int` — 필수
  - `passed_cases: int` — 필수
  - `failed_cases: int` — 필수
  - `total_security_findings: int` — 필수
  - `evaluated_at: datetime` — 기본값 `datetime.utcnow`

### AC-3: OptimizationResult 관련 스키마 정의

**Given** 최적화 결과 스키마가 없을 때
**When** core/schemas/optimization_result.py를 구현하면
**Then** 다음 모델들이 정의된다:

- `TrialResult` — BaseModel:
  - `trial_id: int` — 필수
  - `config: dict[str, Any]` — 필수, 노드별 모듈 + 하이퍼파라미터
  - `metrics: dict[str, float]` — 필수, 평가 지표별 점수
  - `duration_seconds: float` — 필수
  - `status: str` — 필수 (completed, failed, timeout)
- `WeakPoint` — BaseModel:
  - `area: str` — 필수 (retrieval, generation, security)
  - `metric_name: str` — 필수
  - `current_score: float` — 필수
  - `target_score: float` — 필수
  - `description: str` — 필수
- `SuggestedTestCase` — BaseModel:
  - `test_type: str` — 필수
  - `focus_area: str` — 필수
  - `description: str` — 필수
  - `priority: str` — 필수 (high, medium, low)
- `OptimizationResult` — BaseModel:
  - `optimization_id: UUID` — 기본값 `uuid4()`
  - `evaluation_id: UUID` — 필수, 최적화 기반이 된 평가 결과 ID
  - `best_config: dict[str, Any]` — 필수, 최적 파이프라인 설정 (YAML 직렬화 가능)
  - `improvement_rate: float` — 필수, 성능 개선율 (%)
  - `trials: list[TrialResult]` — 기본값 빈 리스트
  - `weak_points: list[WeakPoint]` — 기본값 빈 리스트
  - `suggested_testcases: list[SuggestedTestCase]` — 기본값 빈 리스트
  - `total_trials: int` — 필수
  - `best_trial_id: int` — 필수
  - `optimized_at: datetime` — 기본값 `datetime.utcnow`

### AC-4: Pipeline 관련 스키마 정의

**Given** 파이프라인 스키마가 없을 때
**When** core/schemas/pipeline.py를 구현하면
**Then** 다음 모델들이 정의된다:

- `PipelineStage` — `str, Enum`:
  - `IDLE = "idle"`
  - `M1_RUNNING = "m1_running"`
  - `M1_COMPLETED = "m1_completed"`
  - `M2_RUNNING = "m2_running"`
  - `M2_COMPLETED = "m2_completed"`
  - `M3_RUNNING = "m3_running"`
  - `M3_COMPLETED = "m3_completed"`
  - `COMPLETED = "completed"`
  - `FAILED = "failed"`
- `PipelineConfig` — BaseModel:
  - `experiment_id: UUID` — 필수
  - `m1_config: dict[str, Any]` — 기본값 빈 dict, M1 모듈 설정
  - `m2_config: dict[str, Any]` — 기본값 빈 dict, M2 모듈 설정
  - `m3_config: dict[str, Any]` — 기본값 빈 dict, M3 모듈 설정
  - `run_m1: bool` — 기본값 True
  - `run_m2: bool` — 기본값 True
  - `run_m3: bool` — 기본값 True
- `PipelineStatus` — BaseModel:
  - `pipeline_run_id: UUID` — 필수
  - `experiment_id: UUID` — 필수
  - `stage: PipelineStage` — 기본값 `PipelineStage.IDLE`
  - `m1_progress: int` — 기본값 0, 0~100 범위 (ge=0, le=100)
  - `m2_progress: int` — 기본값 0, 0~100 범위 (ge=0, le=100)
  - `m3_progress: int` — 기본값 0, 0~100 범위 (ge=0, le=100)
  - `error_message: str | None` — 기본값 None
  - `started_at: datetime | None` — 기본값 None
  - `completed_at: datetime | None` — 기본값 None

### AC-5: Pydantic 유효성 검증 동작

**Given** 각 스키마 모델이 정의되어 있을 때
**When** 잘못된 데이터로 모델을 생성하려고 하면
**Then** 다음 유효성 검증이 동작한다:
- `TestSuite`에 빈 `test_cases` 리스트 전달 시 `ValidationError` 발생
- `TestCaseInput`에 빈 문자열 `query` 전달 시 `ValidationError` 발생
- `MetricScores`의 각 메트릭에 0.0 미만 또는 1.0 초과 값 전달 시 `ValidationError` 발생
- `PipelineStatus`의 progress 필드에 0 미만 또는 100 초과 값 전달 시 `ValidationError` 발생
- 필수 필드 누락 시 `ValidationError` 발생

### AC-6: core/schemas/__init__.py에서 모든 스키마 export

**Given** 스키마 모듈들이 구현되어 있을 때
**When** core/schemas/__init__.py를 업데이트하면
**Then** 기존 `APIResponse`, `ErrorDetail`과 함께 모든 신규 스키마가 `__all__`에 포함되어 export된다
**And** `from core.schemas import TestCase, MetricScores, OptimizationResult, PipelineStage` 등으로 임포트 가능하다

**커버하는 요구사항:** AR-001, FR-M1-006

---

## Tasks / Subtasks

### Task 1: core/schemas/test_case.py 구현 (AC: #1)

TestCase 관련 스키마를 정의한다. architecture.md ADR-002의 코드 정의를 따른다.

- [ ] Task 1.1: Enum 정의 — `TestType`, `ValidationStatus`
  - `TestType(str, Enum)`: TESTING, TRAINING, SECURITY
  - `ValidationStatus(str, Enum)`: PENDING, PASSED, FAILED
  - `str` 상속으로 JSON 직렬화 시 문자열 값 출력

- [ ] Task 1.2: 입출력 모델 정의 — `TestCaseInput`, `TestCaseExpectedOutput`
  - `TestCaseInput.query`: `Field(..., min_length=1)` — 빈 문자열 방지
  - `TestCaseInput.context`: `Field(default_factory=list)` — RAG 컨텍스트
  - `TestCaseExpectedOutput.response`: `Field(...)` — Ground Truth
  - `TestCaseExpectedOutput.retrieval_gt`: `Field(default_factory=list)` — 검색 정답 문서 ID

- [ ] Task 1.3: 메타데이터 모델 정의 — `TestCaseMetadata`
  - domain, difficulty, agent_type는 Optional. tags는 list[str] = Field(default_factory=list)
  - `created_at`: `Field(default_factory=datetime.utcnow)` — 생성 시점 자동 기록

- [ ] Task 1.4: 핵심 모델 정의 — `TestCase`, `TestSuite`
  - `TestCase`: FR-M1-006 필수 필드 (id, input, expected_output, test_type, metadata, validation_status) 포함
  - `TestSuite`: `@field_validator("test_cases")` — 최소 1개 TestCase 필수 검증
  - `TestSuite.test_cases`: `list[TestCase]` 타입

- [ ] Task 1.5: 단위 테스트 — `tests/unit/core/test_schemas_test_case.py`
  - TestType, ValidationStatus Enum 값 검증 (문자열 비교)
  - TestCaseInput 생성 — 정상 케이스, query 빈 문자열 실패 케이스
  - TestCaseExpectedOutput 생성 — 정상 케이스, response 누락 실패 케이스
  - TestCaseMetadata 생성 — 기본값(모두 None/빈 리스트), created_at 자동 생성 검증
  - TestCase 생성 — 모든 필수 필드 포함, id/validation_status 기본값 검증
  - TestCase FR-M1-006 준수 — id, input.query, input.context, expected_output, test_type, metadata, validation_status 필드 존재 확인
  - TestSuite 생성 — 정상 케이스 (1개 이상 TestCase)
  - TestSuite 빈 test_cases 실패 검증 — `ValidationError` 발생
  - TestSuite id, created_at 기본값 검증

---

### Task 2: core/schemas/evaluation_result.py 구현 (AC: #2)

평가 결과 관련 스키마를 정의한다. architecture.md ADR-002의 코드 정의를 따른다.

- [ ] Task 2.1: MetricScores 모델 정의
  - 6개 메트릭 필드: context_precision, context_recall, context_f1, ndcg, answer_relevancy, faithfulness
  - 모든 필드: `float | None = Field(None, ge=0.0, le=1.0)` — 0.0~1.0 범위 제한
  - 모든 메트릭이 None일 수 있음 (아직 평가되지 않은 상태)

- [ ] Task 2.2: SecurityFinding 모델 정의
  - `category: str` — 보안 카테고리 (pii, prompt_injection, jailbreak, info_leak, api_abuse, harmful)
  - `severity: str` — 심각도 (critical, high, medium, low)
  - `description`, `test_input`, `actual_output`: 필수 문자열
  - `passed: bool` — 통과 여부

- [ ] Task 2.3: EvaluationResult 모델 정의
  - `evaluation_id: UUID = Field(default_factory=uuid4)` — 자동 생성
  - `testcase_id: UUID` — 필수, 어떤 TestCase에 대한 평가인지
  - `actual_output: str` — 실제 LLM 응답
  - `metrics: MetricScores = Field(default_factory=MetricScores)` — 기본값 빈 MetricScores
  - `security_findings: list[SecurityFinding] = Field(default_factory=list)`
  - `pass_status: bool` — 통과 여부
  - `failure_reason: str | None = None`
  - `latency_ms: float` — 응답 지연 시간 (ms)
  - `evaluated_at: datetime = Field(default_factory=datetime.utcnow)`

- [ ] Task 2.4: EvaluationSummary 모델 정의
  - `id: UUID = Field(default_factory=uuid4)` — 자동 생성
  - `suite_id: UUID` — 필수, 어떤 TestSuite에 대한 평가 요약인지
  - `results: list[EvaluationResult]` — 개별 평가 결과 목록
  - `aggregate_metrics: MetricScores` — 집계된 메트릭
  - `total_cases`, `passed_cases`, `failed_cases`, `total_security_findings`: int — 통계
  - `evaluated_at: datetime = Field(default_factory=datetime.utcnow)`

- [ ] Task 2.5: 단위 테스트 — `tests/unit/core/test_schemas_evaluation_result.py`
  - MetricScores 기본 생성 — 모든 필드 None 확인
  - MetricScores 정상 값 (0.0, 0.5, 1.0) 생성 확인
  - MetricScores 범위 초과 (1.1) 시 ValidationError
  - MetricScores 범위 미만 (-0.1) 시 ValidationError
  - SecurityFinding 정상 생성 — 모든 필수 필드 포함
  - SecurityFinding 필수 필드 누락 시 ValidationError
  - EvaluationResult 정상 생성 — 기본값(metrics, security_findings, evaluated_at) 검증
  - EvaluationResult 필수 필드(testcase_id, actual_output, pass_status, latency_ms) 누락 시 ValidationError
  - EvaluationSummary 정상 생성 — 통계 필드 + 집계 메트릭 검증

---

### Task 3: core/schemas/optimization_result.py 구현 (AC: #3)

최적화 결과 관련 스키마를 정의한다. architecture.md ADR-002의 코드 정의를 따른다.

- [ ] Task 3.1: TrialResult 모델 정의
  - `trial_id: int` — Trial 고유 번호
  - `config: dict[str, Any]` — 노드별 모듈 + 하이퍼파라미터
  - `metrics: dict[str, float]` — 평가 지표별 점수
  - `duration_seconds: float` — 실행 시간 (초)
  - `status: str` — completed, failed, timeout

- [ ] Task 3.2: WeakPoint 모델 정의
  - `area: str` — 약점 영역 (retrieval, generation, security)
  - `metric_name: str` — 관련 메트릭명
  - `current_score: float` — 현재 점수
  - `target_score: float` — 목표 점수
  - `description: str` — 약점 설명

- [ ] Task 3.3: SuggestedTestCase 모델 정의
  - `test_type: str` — 제안 테스트 유형
  - `focus_area: str` — 집중 영역
  - `description: str` — 제안 설명
  - `priority: str` — 우선순위 (high, medium, low)

- [ ] Task 3.4: OptimizationResult 모델 정의
  - `optimization_id: UUID = Field(default_factory=uuid4)` — 자동 생성
  - `evaluation_id: UUID` — 필수, 최적화 기반 평가 결과 ID
  - `best_config: dict[str, Any]` — 최적 파이프라인 설정
  - `improvement_rate: float` — 성능 개선율 (%)
  - `trials: list[TrialResult] = Field(default_factory=list)`
  - `weak_points: list[WeakPoint] = Field(default_factory=list)`
  - `suggested_testcases: list[SuggestedTestCase] = Field(default_factory=list)`
  - `total_trials: int` — 총 Trial 수
  - `best_trial_id: int` — 최적 Trial 번호
  - `optimized_at: datetime = Field(default_factory=datetime.utcnow)`

- [ ] Task 3.5: 단위 테스트 — `tests/unit/core/test_schemas_optimization_result.py`
  - TrialResult 정상 생성 — 모든 필수 필드 검증
  - TrialResult 필수 필드 누락 시 ValidationError
  - WeakPoint 정상 생성 — 모든 필수 필드 검증
  - WeakPoint 필수 필드 누락 시 ValidationError
  - SuggestedTestCase 정상 생성 — 모든 필수 필드 검증
  - SuggestedTestCase 필수 필드 누락 시 ValidationError
  - OptimizationResult 정상 생성 — 기본값(trials, weak_points, suggested_testcases) 빈 리스트 검증
  - OptimizationResult 필수 필드(evaluation_id, best_config, improvement_rate, total_trials, best_trial_id) 누락 시 ValidationError
  - OptimizationResult에 trials, weak_points, suggested_testcases 포함 시 정상 동작

---

### Task 4: core/schemas/pipeline.py 구현 (AC: #4)

파이프라인 관련 스키마를 정의한다. architecture.md ADR-004의 상태 머신 준비 코드와 pipeline_runs 테이블 구조를 참조한다.

- [ ] Task 4.1: PipelineStage Enum 정의
  - `PipelineStage(str, Enum)`: IDLE, M1_RUNNING, M1_COMPLETED, M2_RUNNING, M2_COMPLETED, M3_RUNNING, M3_COMPLETED, COMPLETED, FAILED
  - 9개 상태로 파이프라인 진행 상태를 표현

- [ ] Task 4.2: PipelineConfig 모델 정의
  - `experiment_id: UUID` — 필수, 연결된 실험 ID
  - `m1_config`, `m2_config`, `m3_config`: `dict[str, Any]` — 각 모듈 설정 (기본값 빈 dict)
  - `run_m1`, `run_m2`, `run_m3`: `bool` — 각 모듈 실행 여부 (기본값 True)

- [ ] Task 4.3: PipelineStatus 모델 정의
  - `pipeline_run_id: UUID` — 필수
  - `experiment_id: UUID` — 필수
  - `stage: PipelineStage = PipelineStage.IDLE` — 현재 단계
  - `m1_progress`, `m2_progress`, `m3_progress`: `int` — 진행률 (ge=0, le=100, 기본값 0)
  - `error_message: str | None = None` — 에러 메시지
  - `started_at`, `completed_at`: `datetime | None = None` — 시작/완료 시각

- [ ] Task 4.4: 단위 테스트 — `tests/unit/core/test_schemas_pipeline.py`
  - PipelineStage 9개 값 존재 확인
  - PipelineStage 문자열 값 일치 검증 (IDLE == "idle" 등)
  - PipelineConfig 정상 생성 — 기본값(빈 dict, True) 검증
  - PipelineConfig 필수 필드(experiment_id) 누락 시 ValidationError
  - PipelineStatus 정상 생성 — 기본값(IDLE, 0, None) 검증
  - PipelineStatus progress 범위 초과(101) 시 ValidationError
  - PipelineStatus progress 범위 미만(-1) 시 ValidationError
  - PipelineStatus 필수 필드(pipeline_run_id, experiment_id) 누락 시 ValidationError

---

### Task 5: core/schemas/__init__.py 업데이트 (AC: #6)

기존 `APIResponse`, `ErrorDetail` export에 모든 신규 스키마를 추가한다.

- [ ] Task 5.1: import 추가 및 `__all__` 업데이트
  - test_case.py: TestType, ValidationStatus, TestCaseInput, TestCaseExpectedOutput, TestCaseMetadata, TestCase, TestSuite
  - evaluation_result.py: MetricScores, SecurityFinding, EvaluationResult, EvaluationSummary
  - optimization_result.py: TrialResult, WeakPoint, SuggestedTestCase, OptimizationResult
  - pipeline.py: PipelineStage, PipelineConfig, PipelineStatus
  - 기존: APIResponse, ErrorDetail

- [ ] Task 5.2: export 검증 테스트 — `tests/unit/core/test_schemas_init.py`
  - `from core.schemas import TestCase` 등 모든 모델이 import 가능한지 검증
  - `core.schemas.__all__` 리스트에 모든 스키마명이 포함되어 있는지 검증
  - 총 20개 이름이 `__all__`에 존재 (APIResponse, ErrorDetail + 18개 신규)

---

### Task 6: 전체 품질 검사 (AC: #1~#6)

- [ ] Task 6.1: 린트 + 포매팅 검사
  ```bash
  black .
  ruff check .
  ```

- [ ] Task 6.2: 전체 테스트 + 커버리지 실행
  ```bash
  pytest --cov=app --cov=core --cov=modules --cov-report=term-missing
  ```
  - 기존 Story 1.1/1.2/1.3 테스트 리그레션 없음 확인
  - 커버리지 80% 이상 유지 확인

---

## Dev Notes

### 아키텍처 준수 사항

#### ADR-002: 데이터 아키텍처

이 Story는 ADR-002의 핵심 구현체이다. architecture.md에 정의된 내부 표준 스키마(Pydantic v2 모델)를 그대로 구현한다. 이 스키마들은 모든 모듈 간 데이터 교환의 기본 단위이다.

#### ADR-001: 모듈러 모놀리스 — 의존성 방향

이 Story의 의존성:
```
core/schemas/test_case.py            (core 내부: 외부 의존 없음)
core/schemas/evaluation_result.py    (core 내부: 외부 의존 없음)
core/schemas/optimization_result.py  (core 내부: 외부 의존 없음)
core/schemas/pipeline.py             (core 내부: 외부 의존 없음)
core/schemas/__init__.py → 위 4개 모듈 import  (core 내부)
```

모든 코드가 `core/schemas/` 내에서만 동작하며 외부 의존이 없다.

#### ADR-005: 어댑터 패턴

이 Story에서 정의하는 스키마들이 어댑터 패턴의 "내부" 측이다. 추후 `core/adapters/`의 각 어댑터가 외부 형식(Parquet, RAGAS Dataset, Promptfoo YAML)을 이 스키마들로/에서 변환한다.

### Pydantic v2 코딩 규칙

- `model_config` 사용 (v1 스타일 `class Config` 금지)
- `Field()` 함수로 기본값, 유효성 검증 범위 지정
- `field_validator` 데코레이터 사용 (`validator` 금지 — v1 스타일)
- `@classmethod` 데코레이터를 `@field_validator` 아래에 추가
- Python 3.10+ union type: `X | Y` 사용 (`Optional[X]` 대신)
  - 단, `from __future__ import annotations` 없이도 사용 가능 (Pydantic v2는 런타임 타입 체크이므로 PEP 604 union 지원)

### 기존 코드 상태

| 파일 | 현재 상태 | 이 Story에서의 변경 |
|------|----------|-------------------|
| `core/schemas/__init__.py` | APIResponse, ErrorDetail export | 18개 신규 스키마 추가 |
| `core/schemas/response.py` | APIResponse, ErrorDetail 정의 | 변경 없음 |

### 신규 생성 파일

| 파일 | 설명 |
|------|------|
| `core/schemas/test_case.py` | TestType, ValidationStatus, TestCaseInput, TestCaseExpectedOutput, TestCaseMetadata, TestCase, TestSuite |
| `core/schemas/evaluation_result.py` | MetricScores, SecurityFinding, EvaluationResult, EvaluationSummary |
| `core/schemas/optimization_result.py` | TrialResult, WeakPoint, SuggestedTestCase, OptimizationResult |
| `core/schemas/pipeline.py` | PipelineStage, PipelineConfig, PipelineStatus |
| `tests/unit/core/test_schemas_test_case.py` | TestCase 관련 단위 테스트 |
| `tests/unit/core/test_schemas_evaluation_result.py` | EvaluationResult 관련 단위 테스트 |
| `tests/unit/core/test_schemas_optimization_result.py` | OptimizationResult 관련 단위 테스트 |
| `tests/unit/core/test_schemas_pipeline.py` | Pipeline 관련 단위 테스트 |
| `tests/unit/core/test_schemas_init.py` | __init__.py export 검증 테스트 |

### 스키마 간 관계 다이어그램

```
TestCaseInput ──┐
TestCaseExpectedOutput ──┤
TestCaseMetadata ──┤
TestType (Enum) ──┤
ValidationStatus (Enum) ──┤
                    ├── TestCase ──── TestSuite
                    │
MetricScores ──┤
SecurityFinding ──┤
                   ├── EvaluationResult ──── EvaluationSummary
                   │
TrialResult ──┤
WeakPoint ──┤
SuggestedTestCase ──┤
                     ├── OptimizationResult
                     │
PipelineStage (Enum) ──┤
                        ├── PipelineConfig
                        ├── PipelineStatus
```

### DI 배선 관련

이 Story는 순수 Pydantic 스키마 정의이다. DI(의존성 주입) 배선은 해당 없음. 단, `core/schemas/__init__.py`에서의 export가 올바르게 동작하는지 (Task 5.2) 검증한다.

### fatal_implications 체크리스트

| # | 규칙 | 이 Story에서의 적용 | 위반 위험 |
|---|------|-------------------|----------|
| 1 | modules/에서 외부 라이브러리 직접 import 금지 | modules/ 수정 없음 | 없음 |
| 2 | 모듈 간 직접 import 금지 | 모듈 간 통신 없음 | 없음 |
| 3 | 내부 스키마 없이 외부 데이터 형식 전달 금지 | **이 Story가 내부 스키마를 정의** | 핵심 구현 대상 |
| 4 | Celery 작업에 대용량 데이터 직접 전달 금지 | Celery 수정 없음 | 없음 |
| 5 | ARFBaseError 계층 사용하지 않는 예외 처리 금지 | 예외 처리 변경 없음 | 없음 |
| 6 | LLMCostTracker 없이 LLM API 호출 금지 | LLM API 호출 없음 | 없음 |
| 7 | Mock으로 내부 모듈 테스트 금지 | 모든 테스트에서 실제 Pydantic 모델 사용. Mock 불필요 | **주의**: 테스트에서 Mock 금지 |
| 8 | MinIO Python SDK 사용 금지 | 스토리지 접근 없음 | 없음 |
| 9 | Streamlit에서 DB/S3 직접 접근 금지 | Streamlit 수정 없음 | 없음 |
| 10 | 테스트 없이 코드 커밋 금지 | TDD 필수. 모든 Task에 테스트 포함 | **필수 준수** |

### 테스트 전략

#### TDD 순서 (red -> green -> refactor)

**Task 1 (test_case):**
1. RED: TestType, TestCaseInput, TestCase, TestSuite 테스트 작성 -> 실패 (모듈 미존재)
2. GREEN: 스키마 구현 -> 통과
3. REFACTOR: import 정리, docstring 보강

**Task 2 (evaluation_result):**
1. RED: MetricScores 범위 검증, SecurityFinding, EvaluationResult 테스트 작성 -> 실패
2. GREEN: 스키마 구현 -> 통과
3. REFACTOR: 정리

**Task 3 (optimization_result):**
1. RED: TrialResult, WeakPoint, OptimizationResult 테스트 작성 -> 실패
2. GREEN: 스키마 구현 -> 통과
3. REFACTOR: 정리

**Task 4 (pipeline):**
1. RED: PipelineStage, PipelineConfig, PipelineStatus 테스트 작성 -> 실패
2. GREEN: 스키마 구현 -> 통과
3. REFACTOR: 정리

#### Mock 사용 범위

이 Story에서는 외부 서비스를 호출하지 않으므로 Mock이 필요하지 않다. 모든 테스트에서 실제 Pydantic 모델 인스턴스를 생성하여 검증한다.

### Project Structure Notes

#### 이 Story에서의 디렉토리 구조 변경

```
core/schemas/
├── __init__.py               <- 업데이트 (18개 신규 export 추가)
├── response.py               <- 변경 없음
├── test_case.py              <- 신규 생성
├── evaluation_result.py      <- 신규 생성
├── optimization_result.py    <- 신규 생성
└── pipeline.py               <- 신규 생성

tests/unit/core/
├── test_schemas_test_case.py           <- 신규 생성
├── test_schemas_evaluation_result.py   <- 신규 생성
├── test_schemas_optimization_result.py <- 신규 생성
├── test_schemas_pipeline.py            <- 신규 생성
└── test_schemas_init.py                <- 신규 생성
```

#### 기존 프로젝트 구조와의 정합성

- architecture.md의 디렉토리 구조에서 `core/schemas/` 하위에 `test_case.py`, `evaluation_result.py`, `optimization_result.py`, `pipeline.py`를 명시하고 있으며, 이 Story는 정확히 해당 구조를 따른다
- `response.py`는 이미 Story 1.2에서 구현되었으며 변경하지 않는다

### Story 1.3과의 연관

- **ARFBaseError 계층**: Story 1.3에서 구현된 예외 계층과는 독립적이다. 이 Story의 스키마는 예외 처리와 관련이 없다.
- **structlog**: 이 Story에서는 로깅이 필요하지 않다 (순수 스키마 정의).

### 이 Story의 범위와 후속 Story 관계

| 이 Story에서 하는 것 | 하지 않는 것 (후속 Story) |
|---------------------|-------------------------|
| Pydantic v2 스키마 17개 모델 정의 | SQLAlchemy ORM 모델 (Story 1.5) |
| Enum 타입 (TestType, ValidationStatus, PipelineStage) | DB 마이그레이션 (Story 1.5) |
| Pydantic 유효성 검증 (범위, 필수 필드, 최소 길이) | S3 어댑터 (Story 1.6) |
| __init__.py export 구성 | Celery 작업 정의 (Story 1.7) |
| 단위 테스트 | 어댑터 변환 테스트 (Epic 2~4) |

### References

| 문서 | 경로 | 참조 섹션 |
|------|------|----------|
| architecture.md | `_bmad-output/planning-artifacts/architecture.md` | ADR-002 (데이터 아키텍처): 내부 표준 스키마 코드 정의 (lines 231-396), ADR-004 (파이프라인): PipelineStage Enum (lines 588-598), ADR-005: 어댑터 패턴과 내부 스키마 관계 (lines 607-682), pipeline_runs 테이블 구조 (lines 447-473) |
| project-context.md | `_bmad-output/project-context.md` | Section 2.2 (내부 스키마 필수 사용), Section 3.4 (Pydantic v2 모델 패턴) |
| prd.md | `_bmad-output/planning-artifacts/prd.md` | FR-M1-006 (TestCase 스키마 준수, lines 419-424) |
| epics.md | `_bmad-output/planning-artifacts/epics.md` | Story 1.4 AC (lines 233-251) |
| CLAUDE.md | `CLAUDE.md` (프로젝트 루트) | critical_rules (내부 Pydantic v2 스키마 필수), fatal_implications (#3 내부 스키마 필수), patterns (Pydantic v2 규칙) |
| Story 1.2 | `_bmad-output/implementation-artifacts/1-2-settings-and-fastapi-init.md` | APIResponse 모델 (core/schemas/response.py), __init__.py 초기 구성 |

---

## Dev Agent Record

### Agent Model Used

{{agent_model_name_version}}

### Debug Log References

### Completion Notes List

### File List
