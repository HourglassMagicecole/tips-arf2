# Story 4.1: AutoRAG 어댑터 확장 (최적화 파이프라인) 및 최적화 대상 자동 식별

Status: done

## Story

As a ML 엔지니어,
I want AutoRAG의 최적화 기능을 활용하고, 평가 결과에서 최적화 대상을 자동으로 식별할 수 있기를,
So that 최적화 설정을 효율적으로 수행할 수 있다.

## Acceptance Criteria (BDD)

### AC-1: AutoRAG 어댑터 최적화 기능 확장

**Given** AutoRAG 어댑터에 최적화 기능이 없을 때
**When** AutoRAGAdapter를 확장하면
**Then** `create_optimization_yaml(config)` 메서드로 최적화 설정 YAML을 AutoRAG 호환 형식으로 생성한다
**And** `parse_optimization_result(result_dir)` 메서드로 AutoRAG 최적화 결과 디렉토리를 `OptimizationResult`로 변환한다
**And** 실제 AutoRAG CLI 출력 형식과 파서가 호환되는지 검증한다

### AC-2: 최적화 대상 자동 식별 (M3Analyzer)

**Given** M2에서 EvaluationResult가 전달되었을 때
**When** `modules/m3/analyzer.py`에서 최적화 대상 식별을 실행하면
**Then** ITestToOptimize 인터페이스를 통해 전달된 EvaluationResult가 자동 분석된다
**And** 메트릭 점수가 낮은 영역(Retrieval/Generation)이 식별되어 표시된다
**And** 추천된 최적화 대상을 사용자가 확인하고 조정할 수 있다

**커버하는 요구사항:** AR-002(AutoRAG 어댑터 확장), FR-M3-002

---

## Tasks / Subtasks

### Task 1: AutoRAGAdapter 최적화 YAML 생성 기능 — `create_optimization_yaml` (AC: #1)

기존 `core/adapters/autorag_adapter.py`에 최적화 YAML 생성 메서드를 추가한다.

- [x] Task 1.1: 테스트 먼저 작성 (RED) — `tests/unit/core/test_autorag_adapter_optimization.py`
  - **create_optimization_yaml 정상 동작:**
    - `OptimizationYAMLConfig` 입력 시 AutoRAG 호환 YAML 문자열 반환 검증
    - 반환된 YAML이 `node_lines` > `nodes` > `strategy` > `modules` 구조를 갖는지 검증
    - strategy.metrics에 선택된 평가 지표가 포함되는지 검증
    - 생성된 YAML이 yaml.safe_load()로 파싱 가능한지 검증
  - **S3 업로드 연동:**
    - 생성된 YAML이 S3에 업로드되고 S3 경로가 반환되는지 검증
    - StorageAdapter.upload 호출 인자 검증 (bucket, path, bytes)
  - **에러 처리:**
    - 잘못된 config 입력 시 `OptimizationError` 발생 검증
    - S3 업로드 실패 시 `OptimizationError` 변환 검증

- [x] Task 1.2: 구현
  - `OptimizationYAMLConfig` Pydantic 모델 정의 (어댑터 내부)
    ```python
    class OptimizationYAMLConfig(BaseModel):
        node_lines: list[NodeLineConfig]
        project_dir: str
        qa_data_path: str      # S3 경로
        corpus_data_path: str  # S3 경로

    class NodeLineConfig(BaseModel):
        node_line_name: str
        nodes: list[NodeConfig]

    class NodeConfig(BaseModel):
        node_type: str
        strategy: StrategyConfig
        modules: list[ModuleConfig]
        top_k: int | None = None

    class StrategyConfig(BaseModel):
        metrics: list[str]
        speed_threshold: float | None = None

    class ModuleConfig(BaseModel):
        module_type: str
        parameters: dict[str, Any] = Field(default_factory=dict)
    ```
  - `AutoRAGAdapter.create_optimization_yaml(config: OptimizationYAMLConfig) -> str` 메서드 구현
    - config를 AutoRAG 호환 YAML dict로 변환
    - yaml.dump()로 직렬화
    - S3에 업로드 (경로: `optimization/{project_dir}/config.yaml`)
    - S3 경로 반환
  - 예외: `OptimizationError`로 변환 (기존 `_handle_error` 패턴 재사용하되 에러 코드를 `AUTORAG_OPTIMIZATION_*`으로)

### Task 2: AutoRAGAdapter 결과 파싱 기능 — `parse_optimization_result` (AC: #1)

최적화 결과 디렉토리에서 trial 정보를 파싱하여 `OptimizationResult` 스키마로 변환한다.

- [x] Task 2.1: 테스트 먼저 작성 (RED) — `tests/unit/core/test_autorag_adapter_optimization.py` (같은 파일에 추가)
  - **parse_optimization_result 정상 동작:**
    - 모의 trial 디렉토리 구조(summary.csv, trial.json, 노드별 결과)가 주어졌을 때
    - 반환값이 `OptimizationResult` 타입인지 검증
    - `best_config`, `improvement_rate`, `trials` 필드가 올바르게 채워지는지 검증
    - `total_trials`, `best_trial_id` 값이 일치하는지 검증
  - **WeakPoint 추출:**
    - 메트릭 점수가 임계값(기본 0.7) 미만인 영역이 `weak_points`로 추출되는지 검증
    - area(retrieval/generation), metric_name, current_score, target_score 필드 검증
  - **빈 디렉토리/잘못된 형식:**
    - trial 결과가 없을 때 `OptimizationError` 발생 검증
    - summary.csv 누락 시 `OptimizationError` 발생 검증

- [x] Task 2.2: 구현
  - `AutoRAGAdapter.parse_optimization_result(result_dir: str) -> OptimizationResult` 메서드 구현
    - 로컬 디렉토리에서 summary.csv 읽기 (pandas)
    - trial.json 파싱하여 메타데이터 추출
    - 노드별 결과 디렉토리 순회 → TrialResult 리스트 생성
    - 최적 trial 식별 (strategy 메트릭 기준)
    - 임계값 미만 메트릭 → WeakPoint 추출
    - OptimizationResult 조립하여 반환
  - 예외: `OptimizationError`로 변환

### Task 3: AutoRAGAdapter CLI 실행 메서드 — `run_optimization` (AC: #1)

AutoRAG CLI(`autorag evaluate`)를 래핑하여 최적화를 실행하는 메서드를 추가한다.

- [x] Task 3.1: 테스트 먼저 작성 (RED) — 같은 파일에 추가
  - **run_optimization 정상 실행:**
    - subprocess 호출이 올바른 CLI 명령과 인자로 실행되는지 검증
      - `autorag evaluate --config {yaml_path} --qa_data_path {qa_path} --corpus_data_path {corpus_path} --project_dir {project_dir}`
    - subprocess Mock으로 returncode=0 → parse_optimization_result 호출 검증
    - 반환값이 OptimizationResult 타입인지 검증
  - **에러 처리:**
    - subprocess returncode != 0 → OptimizationError 발생 검증
    - subprocess TimeoutExpired → OptimizationError 변환 검증
    - FileNotFoundError (autorag 미설치) → OptimizationError 변환 검증
  - **extract_best_config:**
    - 최적 설정 YAML 추출 CLI (`autorag extract_best_config`) 호출 검증
    - 추출된 YAML을 S3에 업로드하는지 검증

- [x] Task 3.2: 구현
  - `AutoRAGAdapter.run_optimization(config: OptimizationYAMLConfig, timeout: int = 7200) -> OptimizationResult`
    - YAML 생성 → 로컬 임시 파일에 저장
    - `subprocess.run(["autorag", "evaluate", ...], timeout=timeout)` 실행
    - 성공 시 `parse_optimization_result(project_dir)` 호출
    - `extract_best_config` CLI로 최적 설정 추출 → S3 업로드
    - **중요**: subprocess Mock 패턴은 Story 3.4 PromptfooAdapter 참조
  - `AutoRAGAdapter.extract_best_config(trial_path: str, output_path: str) -> str`
    - `subprocess.run(["autorag", "extract_best_config", ...])` 실행
    - 추출된 YAML을 S3에 업로드, S3 경로 반환

### Task 4: M3Analyzer — 최적화 대상 자동 식별 (AC: #2)

`modules/m3/analyzer.py`에 M3Analyzer 클래스를 신규 생성한다.

- [x] Task 4.1: 테스트 먼저 작성 (RED) — `tests/unit/modules/test_m3_analyzer.py`
  - **identify_optimization_targets 정상 동작:**
    - EvaluationResult 리스트 입력 시 최적화 대상 분석 결과 반환 검증
    - Retrieval 메트릭(context_precision, context_recall) 낮은 영역 식별 검증
    - Generation 메트릭(answer_relevancy, faithfulness) 낮은 영역 식별 검증
    - 임계값(기본 0.7) 커스터마이즈 가능한지 검증
  - **SuggestedTestCase 도출:**
    - 약점 영역에 기반한 SuggestedTestCase 리스트 생성 검증
    - priority 할당 로직 검증 (0.3 미만: high, 0.5 미만: medium, 나머지: low)
  - **빈 입력/전부 양호:**
    - 빈 EvaluationResult 리스트 → 빈 약점 목록 반환 (에러 아님)
    - 모든 메트릭이 임계값 이상 → 빈 약점 목록 반환

- [x] Task 4.2: 구현
  ```python
  # modules/m3/analyzer.py
  class M3Analyzer:
      """M3 최적화 대상 식별기.

      EvaluationResult에서 메트릭을 분석하여 최적화 대상 영역을 식별하고,
      WeakPoint/SuggestedTestCase를 생성한다.
      """

      RETRIEVAL_METRICS = {"context_precision", "context_recall", "context_f1"}
      GENERATION_METRICS = {"answer_relevancy", "faithfulness"}

      def __init__(self, threshold: float = 0.7):
          self._threshold = threshold
          self._logger = structlog.get_logger(__name__)

      def identify_optimization_targets(
          self,
          results: list[EvaluationResult],
          threshold: float | None = None,
      ) -> tuple[list[WeakPoint], list[SuggestedTestCase]]:
          ...
  ```
  - **핵심 규칙**:
    - `modules/m3/`에서 `core/adapters/` 직접 import 금지 — DI 주입
    - 내부 스키마만 사용: `EvaluationResult`, `WeakPoint`, `SuggestedTestCase`
    - 예외: `OptimizationError`

### Task 5: M3Service 초기 스켈레톤 (AC: #2)

`modules/m3/service.py`에 M3Service 클래스를 신규 생성한다. 이 Story에서는 analyze_targets만 구현하고, 나머지(optimize, get_result 등)는 후속 Story에서 확장한다.

- [x] Task 5.1: 테스트 먼저 작성 (RED) — `tests/unit/modules/test_m3_service.py`
  - **analyze_targets 호출 검증:**
    - M3Service.analyze_targets(results) 호출 시 M3Analyzer.identify_optimization_targets 위임 확인
    - 반환값이 (list[WeakPoint], list[SuggestedTestCase]) 타입인지 검증
  - **DI 배선 검증:**
    - M3Service 생성 시 AutoRAGAdapter, StorageAdapter, M3Analyzer 주입 확인
    - DI 없이 생성 불가 검증

- [x] Task 5.2: 구현
  ```python
  # modules/m3/service.py
  class M3Service:
      """M3 최적화 핵심 비즈니스 로직.

      사용 규칙:
          - 외부 라이브러리 직접 import 금지 — AutoRAGAdapter 경유
          - 모든 예외는 OptimizationError로 변환
      """

      def __init__(
          self,
          autorag_adapter: AutoRAGAdapter,
          storage_adapter: StorageAdapter,
          analyzer: M3Analyzer,
      ):
          ...

      def analyze_targets(
          self,
          results: list[EvaluationResult],
          threshold: float | None = None,
      ) -> tuple[list[WeakPoint], list[SuggestedTestCase]]:
          ...
  ```

### Task 6: DI 배선 등록 (AC: #1, #2)

M3Service, M3Analyzer를 FastAPI DI에 등록한다.

- [x] Task 6.1: 테스트 먼저 작성 (RED) — `tests/unit/core/test_dependencies_m3.py`
  - `get_m3_service()` 팩토리 존재 검증
  - `get_m3_analyzer()` 팩토리 존재 검증
  - 반환 타입 검증

- [x] Task 6.2: `app/dependencies.py` 수정
  - `get_m3_analyzer()` 추가
  - `get_m3_service()` 추가 (autorag_adapter, storage_adapter, analyzer 주입)

### Task 7: 어댑터 에러 코드 확장 (AC: #1)

기존 `_handle_error` 패턴을 최적화 관련 에러 코드로 확장한다.

- [x] Task 7.1: 테스트 먼저 작성 (RED) — 기존 어댑터 테스트에 추가
  - `OptimizationError` 에러 코드 패턴 검증:
    - `AUTORAG_OPTIMIZATION_YAML_FAILED`
    - `AUTORAG_OPTIMIZATION_RUN_FAILED`
    - `AUTORAG_OPTIMIZATION_PARSE_FAILED`
    - `AUTORAG_OPTIMIZATION_TIMEOUT`
    - `AUTORAG_OPTIMIZATION_NOT_INSTALLED`

- [x] Task 7.2: 기존 `_handle_error` 메서드가 DataGenerationError만 raise하므로, 최적화 관련 에러는 OptimizationError로 raise하는 `_handle_optimization_error` 메서드 추가

---

## Dev Notes

### AutoRAG 최적화 CLI 조사 결과 (AI-C1 반영)

**CLI 명령:**
- `autorag evaluate` — 최적화 실행 (config YAML + qa/corpus parquet → 결과 디렉토리)
- `autorag extract_best_config` — 최적 설정 추출 (trial_path → pipeline.yaml)
- `autorag validate` — config YAML 사전 검증

**Python API:**
```python
from autorag.evaluator import Evaluator
evaluator = Evaluator(
    qa_data_path='path/to/qa.parquet',
    corpus_data_path='path/to/corpus.parquet',
    project_dir='path/to/project'
)
evaluator.start_trial('path/to/config.yaml')
```

**결과 디렉토리 구조:**
```
project_dir/
  0/             # trial 0
    summary.csv  # 노드별 최적 모듈/파라미터
    trial.json   # 메타데이터, 타임스탬프
    node_type_1/ # 노드별 결과
    node_type_2/
```

**YAML 설정 구조:**
```yaml
node_lines:
  - node_line_name: retrieval_pipeline
    nodes:
      - node_type: semantic_retrieval
        top_k: 10
        strategy:
          metrics: [bleu, meteor, rouge]
        modules:
          - module_type: vectordb
            vectordb: default
```

**설계 결정: CLI vs Python API**
- **이 Story에서는 subprocess CLI 방식을 사용** (Story 3.4 PromptfooAdapter 패턴과 동일)
- 이유: AutoRAG는 test 환경에 설치되지 않으므로, lazy import보다 subprocess Mock이 테스트에 용이
- 단, `create_optimization_yaml`과 `parse_optimization_result`는 Python 코드로 직접 구현 (YAML/CSV 조작에 외부 라이브러리 호출 불필요)
- `run_optimization`만 subprocess로 CLI 호출

### 기존 코드 패턴 참조

**AutoRAGAdapter 기존 구조** (`core/adapters/autorag_adapter.py`, 307줄):
- `QACreationConfig` — Pydantic 설정 모델 (어댑터 내부 정의)
- `testcases_to_parquet()` — TestCase → Parquet 변환 + S3 업로드
- `parquet_to_testcases()` — Parquet → TestCase 변환
- `create_qa_data()` — Data Creation 파이프라인 실행
- `_handle_error()` — 예외를 DataGenerationError로 변환
- lazy import 패턴: try/except ImportError로 autorag 모듈 가져오기

**PromptfooAdapter subprocess 패턴** (`core/adapters/promptfoo_adapter.py`):
- `subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)` 호출
- returncode != 0 → `PromptfooExecutionError` 변환
- `subprocess.TimeoutExpired` → `PromptfooTimeoutError` 변환
- `FileNotFoundError` (CLI 미설치) → `PromptfooExecutionError` 변환
- Mock 전략: `@patch("core.adapters.promptfoo_adapter.subprocess.run")`

**기존 OptimizationResult 스키마** (`core/schemas/optimization_result.py`):
- `TrialResult`: trial_id, config(dict), metrics(dict[str, float]), duration_seconds, status
- `WeakPoint`: area, metric_name, current_score, target_score, description
- `SuggestedTestCase`: test_type, focus_area, description, priority
- `OptimizationResult`: optimization_id, evaluation_id, best_config, improvement_rate, trials, weak_points, suggested_testcases, total_trials, best_trial_id, optimized_at

**기존 예외 계층** (`core/exceptions.py`):
- `OptimizationError(ARFBaseError)` — 이미 정의되어 있음. 별도 클래스 추가 불필요

**M2→M3 전달 API** (`app/api/v1/transfer.py`):
- `POST /results` — TransferResultsRequest(evaluation_run_id, results, aggregate_metrics)
- 결과를 S3에 저장하고 경로 반환
- M3Service는 이 S3 경로에서 결과를 로드하여 analyze_targets 수행

### Project Structure Notes

**신규 파일:**
- `modules/m3/analyzer.py` — M3Analyzer 클래스
- `modules/m3/service.py` — M3Service 클래스
- `tests/unit/core/test_autorag_adapter_optimization.py` — 어댑터 최적화 테스트
- `tests/unit/modules/test_m3_analyzer.py` — M3Analyzer 테스트
- `tests/unit/modules/test_m3_service.py` — M3Service 테스트
- `tests/unit/core/test_dependencies_m3.py` — DI 배선 테스트

**수정 파일:**
- `core/adapters/autorag_adapter.py` — 최적화 메서드 3개 추가 + 설정 모델
- `core/adapters/__init__.py` — export 추가 (필요 시)
- `app/dependencies.py` — M3 DI 팩토리 추가
- `modules/m3/__init__.py` — M3Analyzer, M3Service export

**의존성 방향 검증:**
- `app/dependencies.py` → `modules/m3/service.py` → `core/adapters/autorag_adapter.py` (OK: app → modules → core)
- `modules/m3/analyzer.py` → `core/schemas/optimization_result.py`, `core/schemas/evaluation_result.py` (OK: modules → core)
- `modules/m3/` 에서 `modules/m2/` import 절대 금지 — EvaluationResult는 `core/schemas/`에서 import

### Architecture Compliance

- [x] **어댑터 패턴 (ADR-005)**: AutoRAG CLI는 `core/adapters/autorag_adapter.py`에서만 호출. modules/m3/에서 subprocess 직접 호출 금지
- [x] **내부 스키마 (ADR-002)**: OptimizationResult, WeakPoint, SuggestedTestCase는 `core/schemas/optimization_result.py`의 기존 스키마 사용. YAML/CSV 형식은 어댑터 내부에서만 처리
- [x] **예외 계층 (fatal #5)**: 모든 예외를 `OptimizationError(ARFBaseError)`로 변환
- [x] **DI (ADR-005)**: M3Service가 AutoRAGAdapter를 DI로 주입받아 사용
- [x] **의존성 방향 (ADR-001)**: app → modules → core 단방향만 허용. modules/m3에서 modules/m2 import 금지

### Testing Standards

- TDD: Red → Green → Refactor
- Mock 대상: subprocess(AutoRAG CLI), StorageAdapter(S3)
- Mock autospec=True 필수 (AI-P2 회고 액션 아이템)
- 커버리지: 80% 이상 (현재 91%, 추가 하락 방지 — AI-T1)
- subprocess Mock 패턴: Story 3.4 PromptfooAdapter 참조

### References

- [Source: core/adapters/autorag_adapter.py] — 기존 AutoRAG 어댑터 (Data Creation 전용, 307줄)
- [Source: core/adapters/promptfoo_adapter.py] — subprocess CLI 호출 패턴 참조
- [Source: core/schemas/optimization_result.py] — OptimizationResult, TrialResult, WeakPoint, SuggestedTestCase 스키마
- [Source: core/schemas/evaluation_result.py] — EvaluationResult 스키마 (M2→M3 전달 데이터)
- [Source: core/exceptions.py] — OptimizationError 이미 정의
- [Source: app/api/v1/transfer.py] — POST /results M2→M3 전달 API
- [Source: modules/m2/schemas.py] — TransferResultsRequest/Response
- [Source: _bmad-output/planning-artifacts/architecture.md#ADR-005] — 어댑터 격리 전략
- [Source: _bmad-output/planning-artifacts/epics.md#Story-4.1] — AC 원문
- [Source: _bmad-output/project-context.md] — 구현 규칙, 코드 패턴

---

## Dev Agent Record

### Agent Model Used

Claude Opus 4.6 (Dev Agent)

### Debug Log References

- ruff 자동 수정 4건 (unused imports, isort)

### Completion Notes List

- TDD Red->Green->Refactor 사이클 준수: 모든 Task에서 테스트 먼저 작성 후 구현
- Task 순서: Task 1 -> Task 7 -> Task 2 -> Task 3 -> Task 4 -> Task 5 -> Task 6
- Mock autospec=True 필수 규칙(AI-P2) 준수: 모든 StorageAdapter/subprocess Mock에 autospec=True
- subprocess CLI 패턴: PromptfooAdapter 참조하여 동일 패턴 적용
- 에러 코드 형식: `AUTORAG_OPTIMIZATION_{operation}` (YAML_FAILED, RUN_FAILED, PARSE_FAILED, TIMEOUT, NOT_INSTALLED)
- WeakPoint 추출 로직이 어댑터(parse_optimization_result)와 M3Analyzer(identify_optimization_targets) 양쪽에 존재. 어댑터는 trial 결과에서 추출, Analyzer는 EvaluationResult에서 추출 (역할 분리)
- 기존 테스트 회귀 없음 (2893 -> 2993 passed, 기존 2 failed/22 errors 동일)
- 커버리지: 90.87% (기준 80% 이상)

### File List

**신규 생성:**
- `modules/m3/analyzer.py` — M3Analyzer (identify_optimization_targets, _compute_average_metrics, _identify_weak_metrics, _generate_suggestions, _assign_priority)
- `modules/m3/service.py` — M3Service (analyze_targets, DI: autorag_adapter, storage_adapter, analyzer)
- `tests/unit/core/test_autorag_adapter_optimization.py` — 29개 단위 테스트 (Task 1, 2, 3, 7)
- `tests/unit/modules/test_m3_analyzer.py` — 9개 단위 테스트 (Task 4)
- `tests/unit/modules/test_m3_service.py` — 5개 단위 테스트 (Task 5)
- `tests/unit/core/test_dependencies_m3.py` — 4개 단위 테스트 (Task 6)

**수정:**
- `core/adapters/autorag_adapter.py` — OptimizationYAMLConfig/ModuleConfig/NodeConfig/NodeLineConfig/StrategyConfig Pydantic 모델 추가, _handle_optimization_error/create_optimization_yaml/parse_optimization_result/run_optimization/extract_best_config 메서드 추가
- `app/dependencies.py` — get_m3_analyzer(), get_m3_service() 팩토리 추가
- `modules/m3/__init__.py` — M3Analyzer, M3Service export 추가
