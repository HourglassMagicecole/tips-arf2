# Story 2.1: AutoRAG 어댑터 구현 (데이터 생성 파이프라인)

Status: done

## Story

As a 개발자,
I want AutoRAG의 Data Creation 파이프라인을 내부 스키마와 연결하는 어댑터가 있기를,
So that AutoRAG의 데이터 생성 기능을 내부 스키마 기반으로 활용할 수 있다.

## Acceptance Criteria (BDD)

### AC-1: AutoRAGAdapter 클래스 기본 구조

**Given** AutoRAG 어댑터가 없을 때
**When** `core/adapters/autorag_adapter.py`를 구현하면
**Then** `AutoRAGAdapter` 클래스가 AutoRAG v0.3.21을 래퍼로 감싸서 호출한다

### AC-2: testcases_to_parquet 메서드 (내부 → 외부 변환 + S3 업로드)

**Given** AutoRAGAdapter 인스턴스가 존재할 때
**When** `testcases_to_parquet(cases: list[TestCase], path: str)` 메서드를 호출하면
**Then** TestCase 리스트를 AutoRAG qa.parquet 형식으로 변환하고 S3에 업로드한다

### AC-3: parquet_to_testcases 메서드 (외부 → 내부 변환)

**Given** AutoRAGAdapter 인스턴스가 존재할 때
**When** `parquet_to_testcases(path: str)` 메서드를 호출하면
**Then** AutoRAG qa.parquet를 TestCase 리스트로 변환한다

### AC-4: create_qa_data 메서드 (Data Creation 파이프라인 실행)

**Given** AutoRAGAdapter 인스턴스가 존재할 때
**When** `create_qa_data(config)` 메서드를 호출하면
**Then** AutoRAG Data Creation 파이프라인(파싱→청킹→QA 생성→매핑)을 실행한다

### AC-5: 예외 처리 (DataGenerationError 변환)

**Given** AutoRAG 호출 중 에러가 발생할 때
**When** AutoRAG 관련 예외가 발생하면
**Then** `DataGenerationError` 예외로 변환된다

### AC-6: CLI 출력 형식 호환성 검증

**Given** AutoRAG가 데이터를 생성할 때
**When** 실제 CLI 출력 형식과 파서가 호환되는지 검증하면
**Then** qa.parquet 컬럼 스키마(`qid`, `query`, `retrieval_gt`, `generation_gt`)가 올바르게 파싱된다

**커버하는 요구사항:** AR-002, FR-M1-004(부분), FR-M1-006(Parquet 변환 시 스키마 준수)

---

## Tasks / Subtasks

### Task 1: AutoRAGAdapter 클래스 기본 구조 구현 (AC: #1, #5)

AutoRAGAdapter 클래스의 기본 구조와 의존성 주입, 예외 처리 패턴을 구현한다.

- [x] Task 1.1: `core/adapters/autorag_adapter.py` 파일 생성
  - `AutoRAGAdapter` 클래스 정의
  - 생성자: `__init__(self, storage_adapter: StorageAdapter, default_bucket: str = "tips-arf2")`
    - `StorageAdapter` 인스턴스를 DI로 주입받음 (S3 파일 업로드/다운로드용)
    - structlog logger 초기화
    - `default_bucket` 파라미터로 기본 S3 버킷 설정
  - `_handle_error(self, operation: str, error: Exception, details: dict | None = None) -> None` 내부 메서드
    - 모든 AutoRAG 관련 예외를 `DataGenerationError`로 변환
    - `error_code` 형식: `AUTORAG_{OPERATION}_FAILED`
    - `details`에 `original_error` 및 추가 컨텍스트 포함

- [x] Task 1.2: `core/adapters/__init__.py` 업데이트
  - `from core.adapters.autorag_adapter import AutoRAGAdapter` 추가
  - `__all__`에 `"AutoRAGAdapter"` 추가

- [x] Task 1.3: 단위 테스트 — `tests/unit/core/test_autorag_adapter.py` (기본 구조)
  - AutoRAGAdapter 인스턴스 생성 검증 (StorageAdapter mock 주입)
  - `_handle_error`가 일반 예외를 `DataGenerationError`로 변환하는지 검증
  - `DataGenerationError`에 `message`, `error_code`, `details` 필드가 올바르게 설정되는지 검증

---

### Task 2: testcases_to_parquet 메서드 구현 (AC: #2, #6)

TestCase 리스트를 AutoRAG qa.parquet 형식으로 변환하고 S3에 업로드하는 기능을 구현한다.

- [x] Task 2.1: `testcases_to_parquet(self, cases: list[TestCase], path: str) -> str` 메서드 구현
  - `TestCase` 리스트를 pandas DataFrame으로 변환
    - 컬럼 매핑:
      - `TestCase.id` → `qid` (str 변환)
      - `TestCase.input.query` → `query`
      - `TestCase.expected_output.retrieval_gt` → `retrieval_gt` (2D 리스트: `[retrieval_gt]`)
      - `TestCase.expected_output.response` → `generation_gt` (리스트: `[response]`)
  - DataFrame을 Parquet 바이트로 변환 (`df.to_parquet()` → `io.BytesIO`)
  - `StorageAdapter.upload(self.default_bucket, path, parquet_bytes)` 호출로 S3 업로드
    - **bucket 규칙**: 항상 생성자에서 주입된 `self.default_bucket`을 사용한다. 메서드 인자로 bucket을 받지 않는다
  - 성공 시 S3 경로(`path`) 반환
  - 실패 시 `_handle_error("PARQUET_EXPORT", error)` 호출

- [x] Task 2.2: 단위 테스트 — testcases_to_parquet 메서드
  - 정상 변환: TestCase 리스트가 올바른 컬럼 구조의 DataFrame으로 변환되는지 검증
  - 컬럼명 매핑: `qid`, `query`, `retrieval_gt`, `generation_gt` 컬럼이 존재하는지 검증
  - `retrieval_gt` 형식: 2D 리스트 형식으로 변환되는지 검증 (예: `[["doc_1", "doc_2"]]`)
  - `generation_gt` 형식: 리스트 형식으로 변환되는지 검증 (예: `["응답 텍스트"]`)
  - S3 업로드 호출 검증 (StorageAdapter.upload mock)
  - 반환값이 S3 경로인지 검증
  - 빈 리스트 입력 시 빈 DataFrame이 생성되는지 검증
  - S3 업로드 실패 시 DataGenerationError 발생 검증

---

### Task 3: parquet_to_testcases 메서드 구현 (AC: #3, #6)

AutoRAG qa.parquet를 S3에서 다운로드하고 TestCase 리스트로 변환하는 기능을 구현한다.

- [x] Task 3.1: `parquet_to_testcases(self, path: str) -> list[TestCase]` 메서드 구현
  - `StorageAdapter.download(self.default_bucket, path)` 호출로 S3에서 Parquet 바이트 다운로드
    - **bucket 규칙**: `testcases_to_parquet`과 동일하게 `self.default_bucket` 사용
  - 바이트를 pandas DataFrame으로 변환 (`pd.read_parquet(io.BytesIO(data))`)
  - DataFrame의 각 행을 `TestCase` 인스턴스로 변환
    - 컬럼 매핑 (역방향):
      - `qid` → `TestCase.id` (UUID 변환)
      - `query` → `TestCase.input.query`
      - `retrieval_gt` → `TestCase.expected_output.retrieval_gt` (2D 리스트에서 1D 리스트로 평탄화: `retrieval_gt[0]` 또는 빈 리스트)
      - `generation_gt` → `TestCase.expected_output.response` (리스트에서 첫 번째 요소 추출: `generation_gt[0]`)
    - 기본값 설정: `test_type=TestType.TESTING`, `validation_status=ValidationStatus.PENDING`
  - 변환된 `TestCase` 리스트 반환
  - 실패 시 `_handle_error("PARQUET_IMPORT", error)` 호출

- [x] Task 3.2: 단위 테스트 — parquet_to_testcases 메서드
  - 정상 변환: Parquet 바이트가 올바른 TestCase 리스트로 변환되는지 검증
  - 필드 매핑: `qid` → `id`, `query` → `input.query` 등이 올바르게 매핑되는지 검증
  - `retrieval_gt` 평탄화: 2D → 1D 리스트 변환 검증
  - `generation_gt` 추출: 리스트에서 첫 번째 요소 추출 검증 (다중값 시 첫 번째 사용 + 경고 로그)
  - 기본 TestType, ValidationStatus 설정 검증
  - S3 다운로드 실패 시 DataGenerationError 발생 검증
  - 잘못된 Parquet 형식(필수 컬럼 누락) 시 DataGenerationError 발생 검증
  - 라운드트립 검증: `testcases_to_parquet` → `parquet_to_testcases` 결과가 원본과 일치하는지 검증
  - **AC-6 fixture 검증**: 실제 AutoRAG qa.parquet 형식을 모방한 fixture DataFrame(qid/query/retrieval_gt/generation_gt 컬럼 포함)을 생성하고, parquet_to_testcases로 파싱하여 컬럼 스키마 호환성 검증

---

### Task 4: create_qa_data 메서드 구현 (AC: #4, #5)

AutoRAG Data Creation 파이프라인(파싱→청킹→QA 생성→매핑)을 실행하는 기능을 구현한다.

- [x] Task 4.1: `QACreationConfig` Pydantic 모델 정의
  - `core/adapters/autorag_adapter.py` 내부에 정의 (어댑터 전용 설정)
  - 필드:
    - `data_path_glob: str` — 원본 문서 경로 패턴 (예: `"./data/*"`)
    - `project_dir: str` — AutoRAG 프로젝트 디렉토리
    - `qa_size: int = 100` — 생성할 QA 쌍 개수
    - `llm_config: dict` — LLM 설정 (provider, model, temperature 등)
    - `lang: str = "ko"` — 생성 언어
    - `parse_config_path: str | None = None` — 파싱 설정 YAML 경로 (None이면 기본 설정)
    - `chunk_config_path: str | None = None` — 청킹 설정 YAML 경로 (None이면 기본 설정)

- [x] Task 4.2: `create_qa_data(self, config: QACreationConfig) -> str` 메서드 구현
  - AutoRAG Data Creation 파이프라인 실행:
    1. **파싱**: `autorag.parser.Parser(data_path_glob, project_dir)` → `start_parsing(config.parse_config_path)` (YAML 파일 경로 전달)
    2. **청킹**: `autorag.chunker.Chunker.from_parquet(parsed_path, project_dir)` → `start_chunking(config.chunk_config_path)` (YAML 파일 경로 전달)
    3. **QA 생성**: `Corpus.sample()` → `.batch_apply(factoid_query_gen)` → `.batch_apply(make_basic_gen_gt)` → `.filter()` → `.to_parquet()`
  - **주의**: `start_parsing()`, `start_chunking()`은 YAML 설정 파일 경로(str)를 인자로 받는다. QACreationConfig의 `parse_config_path`, `chunk_config_path` 필드를 직접 전달한다
  - 생성된 qa.parquet 파일 경로를 S3에 업로드
  - S3 경로 반환
  - 모든 AutoRAG 예외를 `DataGenerationError`로 변환
  - structlog으로 파이프라인 각 단계의 진행 상황 로깅

- [x] Task 4.3: 단위 테스트 — create_qa_data 메서드
  - AutoRAG Parser, Chunker, Corpus 클래스를 mock하여 파이프라인 흐름 검증
  - 파싱 → 청킹 → QA 생성 → 업로드 순서로 호출되는지 검증
  - 각 단계에서 예외 발생 시 DataGenerationError로 변환되는지 검증
  - 반환값이 S3 경로인지 검증
  - config 파라미터가 올바르게 전달되는지 검증
  - structlog 로그 이벤트 출력 검증

---

### Task 5: DI 배선 구현 (AC: #1)

FastAPI 의존성 주입에 AutoRAGAdapter를 등록한다.

- [x] Task 5.1: `app/dependencies.py`에 `get_autorag_adapter()` 함수 추가
  - `get_storage_adapter()`를 통해 StorageAdapter 인스턴스를 가져옴
  - `Settings`에서 기본 버킷 이름을 가져옴
  - `AutoRAGAdapter(storage_adapter, default_bucket)` 인스턴스 생성 또는 싱글톤 반환
  - `@lru_cache` 적용 여부는 StorageAdapter 패턴 참조

- [x] Task 5.2: DI 배선 검증 테스트 — `tests/unit/app/test_dependencies.py` (기존 파일에 추가)
  - `get_autorag_adapter()`가 AutoRAGAdapter 인스턴스를 반환하는지 검증
  - AutoRAGAdapter가 StorageAdapter를 올바르게 주입받는지 검증

---

### Task 6: 전체 품질 검사 (AC: #1~#6)

- [x] Task 6.1: 린트 + 포매팅 검사
  ```bash
  black .
  ruff check .
  ```

- [x] Task 6.2: 전체 테스트 + 커버리지 실행
  ```bash
  pytest --cov=app --cov=core --cov=modules --cov-report=term-missing
  ```
  - 기존 Story 1.1~1.8 테스트 리그레션 없음 확인
  - 커버리지 80% 이상 유지 확인

---

## Dev Notes

### 아키텍처 준수 사항

#### ADR-005: 외부 라이브러리 격리 전략

이 Story는 ADR-005의 핵심 구현 중 하나인 AutoRAGAdapter를 구현한다. architecture.md에서 정의된 어댑터 구조:

```
core/adapters/
├── autorag_adapter.py      # AutoRAG ↔ 내부 스키마 (이 Story)
├── ragas_adapter.py         # RAGAS ↔ 내부 스키마 (Story 2.4)
├── promptfoo_adapter.py     # Promptfoo ↔ 내부 스키마 (Story 3.4)
└── storage_adapter.py       # S3/MinIO 스토리지 (Story 1.6, 구현 완료)
```

AutoRAGAdapter는 StorageAdapter와 달리 **내부 스키마(TestCase) ↔ 외부 형식(Parquet) 변환** 기능을 핵심으로 한다.

#### ADR-001: 모듈러 모놀리스 — 의존성 방향

이 Story의 의존성:
```
core/adapters/autorag_adapter.py  ← autorag (외부 라이브러리, core 내부에서만 import)
                                   ← pandas (외부 라이브러리, Parquet I/O)
                                   ← core/schemas/test_case.py (TestCase, TestType, ValidationStatus)
                                   ← core/exceptions.py (DataGenerationError)
                                   ← core/adapters/storage_adapter.py (S3 파일 I/O)
app/dependencies.py                ← core/adapters/autorag_adapter.py (app → core 방향)
```

의존성 방향: `app` → `core` (정방향). `modules/m1/`에서는 AutoRAGAdapter를 DI로 주입받아 사용하며, `autorag` 패키지를 직접 import하지 않는다.

### Library/Framework Requirements — AutoRAG v0.3.21

#### AutoRAG Data Creation 파이프라인 API

AutoRAG의 Data Creation은 3단계 파이프라인으로 구성된다:

**1단계: 파싱 (Parse)**
```python
from autorag.parser import Parser

parser = Parser(data_path_glob="path/to/docs/*", project_dir="./project_dir")
parser.start_parsing("parse_config.yaml")
# 결과: project_dir/0/parsed_raw.parquet
```

**2단계: 청킹 (Chunk)**
```python
from autorag.chunker import Chunker

chunker = Chunker.from_parquet(
    parsed_data_path="./project_dir/0/parsed_raw.parquet",
    project_dir="./chunk_project_dir"
)
chunker.start_chunking("chunk_config.yaml")
# 결과: project_dir/0/corpus.parquet
```

**3단계: QA 생성 (Generate)**
```python
from autorag.data.qa.schema import Raw, Corpus, QA
from autorag.data.qa.sample import random_single_hop
from autorag.data.qa.query.llama_gen_query import factoid_query_gen
from autorag.data.qa.generation_gt.llama_index_gen_gt import make_basic_gen_gt, make_concise_gen_gt
from autorag.data.qa.filter.dontknow import dontknow_filter_rule_based

# Corpus 객체 생성
raw = Raw(raw_df)
corpus = Corpus(corpus_df, raw)

# 메서드 체이닝으로 QA 생성
qa = (
    corpus.sample(random_single_hop, n=qa_size)
    .make_retrieval_gt_contents()
    .batch_apply(factoid_query_gen, llm=llm)
    .batch_apply(make_basic_gen_gt, llm=llm)
    .batch_apply(make_concise_gen_gt, llm=llm)
    .filter(dontknow_filter_rule_based, lang="ko")
)

# Parquet 파일로 저장
qa.to_parquet("./qa.parquet", "./corpus.parquet")
```

#### qa.parquet 스키마 (AutoRAG 형식)

| 컬럼명 | 타입 | 설명 |
|--------|------|------|
| `qid` | string | 질문 고유 식별자 |
| `query` | string | 사용자 질문 |
| `retrieval_gt` | list[list[str]] | 검색 정답 문서 ID의 2D 리스트 |
| `generation_gt` | list[str] | 기대 응답 (Ground Truth) 리스트 |

**주의사항:**
- `retrieval_gt`는 2D 리스트이다 (다중 정답 세트 지원). 내부 스키마의 `retrieval_gt` (1D 리스트)와 변환 시 차원 처리가 필요하다
- `generation_gt`는 리스트이다 (복수 정답 지원). 내부 스키마의 `response` (단일 문자열)와 변환 시 리스트/문자열 변환이 필요하다
- AutoRAG는 Parquet 파일의 컬럼 순서에 민감하지 않지만, 컬럼명은 정확히 일치해야 한다

#### corpus.parquet 스키마 (참고)

| 컬럼명 | 타입 | 설명 |
|--------|------|------|
| `doc_id` | string | 문서 청크 고유 식별자 |
| `contents` | string | 청크 텍스트 내용 |
| `metadata` | dict | 메타데이터 (원본 문서 정보 등) |

**참고 사항:**
- 이 Story에서는 qa.parquet 변환만 구현한다. corpus.parquet 처리는 `create_qa_data` 파이프라인 내부에서 AutoRAG가 자동 생성한다
- `retrieval_gt`의 doc_id는 corpus.parquet의 `doc_id`와 일치해야 한다

#### 리서치 출처

- [AutoRAG GitHub](https://github.com/Marker-Inc-Korea/AutoRAG)
- [AutoRAG Data Creation Tutorial](https://marker-inc-korea.github.io/AutoRAG/data_creation/tutorial.html)
- [AutoRAG QA Schema](https://docs.auto-rag.com/_modules/autorag/data/qa/schema.html)
- [AutoRAG Dataset Format](https://docs.auto-rag.com/data_creation/data_format.html)
- [AutoRAG Tutorial (Korean)](https://github.com/Marker-Inc-Korea/AutoRAG-tutorial-ko/blob/main/make_qa.py)

### Technical Requirements

#### 데이터 형식 변환 흐름

```
내부 스키마 (TestCase)                    AutoRAG qa.parquet
──────────────────                        ──────────────────
TestCase.id (UUID)                  ←→    qid (string)
TestCase.input.query (str)          ←→    query (string)
TestCase.expected_output            ←→    retrieval_gt (list[list[str]])
  .retrieval_gt (list[str])
TestCase.expected_output            ←→    generation_gt (list[str])
  .response (str)
```

**변환 시 주의사항:**
1. `UUID ↔ string` 변환: `str(uuid)` / `UUID(qid_str)`
2. `retrieval_gt` 차원 변환: `[gt_list]` (내부→외부) / `gt[0]` (외부→내부)
3. `generation_gt` 타입 변환: `[response]` (내부→외부) / `gt[0]` (외부→내부)
4. `qid`가 UUID 형식이 아닌 경우 (AutoRAG 자체 생성 데이터): 새 UUID를 생성하여 매핑

#### Parquet I/O 패턴

```python
import io
import pandas as pd

# DataFrame → Parquet bytes
buffer = io.BytesIO()
df.to_parquet(buffer, index=False, engine="pyarrow")
parquet_bytes = buffer.getvalue()

# Parquet bytes → DataFrame
df = pd.read_parquet(io.BytesIO(parquet_bytes))
```

**의존성 라이브러리:**
- `pandas` — DataFrame 조작 및 Parquet I/O
- `pyarrow` — Parquet 엔진 (pandas의 기본 엔진)
- 두 라이브러리 모두 `core/adapters/autorag_adapter.py`에서만 import한다

### Previous Story Intelligence — Story 1.6 (StorageAdapter)

Story 1.6에서 확립된 어댑터 패턴을 AutoRAGAdapter에 적용한다:

| StorageAdapter 패턴 | AutoRAGAdapter 적용 |
|---------------------|---------------------|
| `_handle_error()` 내부 메서드로 예외 통합 변환 | 동일 패턴: 모든 AutoRAG/pandas 예외를 `DataGenerationError`로 변환 |
| 생성자에서 외부 클라이언트 초기화 | 생성자에서 StorageAdapter를 DI로 주입 |
| structlog 기반 작업 로깅 | 동일: 각 메서드에서 성공/실패 이벤트 로깅 |
| `core/adapters/__init__.py`에 re-export | 동일: AutoRAGAdapter를 `__all__`에 추가 |
| `app/dependencies.py`에 DI 등록 | 동일: `get_autorag_adapter()` 함수 추가 |
| 동기 메서드 API | `testcases_to_parquet`, `parquet_to_testcases`는 동기. `create_qa_data`는 내부적으로 LLM 호출이 있어 시간이 오래 걸릴 수 있으나, 이 단계에서는 동기로 구현 (Celery Worker에서 호출되므로) |

**StorageAdapter와의 차이점:**
- StorageAdapter는 파일 I/O 추상화 (형식 무관). AutoRAGAdapter는 내부 스키마 ↔ 외부 형식 변환이 핵심
- StorageAdapter는 boto3만 의존. AutoRAGAdapter는 autorag + pandas + StorageAdapter에 의존
- AutoRAGAdapter는 StorageAdapter를 **컴포지션**으로 사용 (S3 업로드/다운로드 위임)

### LLM 비용 추적 고려사항

AutoRAG의 `create_qa_data` 파이프라인은 내부적으로 LLM API를 호출한다 (QA 생성, 필터링 시). 그러나 AutoRAG v0.3.21은 LLM 호출을 라이브러리 내부에서 직접 수행하므로, 개별 호출 단위의 토큰 추적이 불가하다.

**대응 방안:**
1. `create_qa_data` 실행 전후의 비용을 **파이프라인 단위**로 추정 기록한다
2. AutoRAG에 전달하는 LLM 설정(provider, model)을 기반으로 추정 비용을 계산한다
3. 정확한 토큰 추적은 AutoRAG가 LLM 호출 콜백을 지원할 때 추가 구현한다 (향후)
4. 이 Story에서는 `create_qa_data` 메서드에 비용 추적 로직을 포함하지 않되, 호출하는 상위 레이어(M1Service, Story 2.3)에서 `LLMCostTracker`를 통해 파이프라인 단위 추정 비용을 기록하도록 설계한다

### File Structure

#### 신규 생성 파일

| 파일 | 설명 |
|------|------|
| `core/adapters/autorag_adapter.py` | AutoRAGAdapter 클래스 (TestCase ↔ Parquet 변환 + Data Creation 파이프라인) |
| `tests/unit/core/test_autorag_adapter.py` | AutoRAGAdapter 단위 테스트 |

#### 수정 파일

| 파일 | 변경 내용 |
|------|----------|
| `core/adapters/__init__.py` | AutoRAGAdapter re-export 추가 |
| `app/dependencies.py` | `get_autorag_adapter()` 함수 추가 |
| `tests/unit/app/test_dependencies.py` | AutoRAGAdapter DI 테스트 추가 |

#### 이 Story에서의 디렉토리 구조 변경

```
core/
└── adapters/
    ├── __init__.py              <- 업데이트 (AutoRAGAdapter export)
    ├── autorag_adapter.py       <- 신규 생성
    └── storage_adapter.py       (기존, 변경 없음)

app/
└── dependencies.py              <- 업데이트 (get_autorag_adapter 추가)

tests/unit/core/
└── test_autorag_adapter.py      <- 신규 생성

tests/unit/app/
└── test_dependencies.py         <- 업데이트 (AutoRAGAdapter DI 테스트 추가)
```

### Testing Requirements

#### TDD 순서 (red → green → refactor)

**Phase 1: 기본 구조 (Task 1.3 → Task 1.1)**
1. RED: AutoRAGAdapter 인스턴스 생성 테스트, _handle_error 테스트 → 실패
2. GREEN: autorag_adapter.py 기본 구조 구현 → 통과
3. REFACTOR: 에러 코드 상수 정리

**Phase 2: testcases_to_parquet (Task 2.2 → Task 2.1)**
1. RED: testcases_to_parquet 변환 테스트, S3 업로드 테스트 → 실패
2. GREEN: testcases_to_parquet 구현 → 통과
3. REFACTOR: 컬럼 매핑 로직 정리

**Phase 3: parquet_to_testcases (Task 3.2 → Task 3.1)**
1. RED: parquet_to_testcases 변환 테스트, 라운드트립 테스트 → 실패
2. GREEN: parquet_to_testcases 구현 → 통과
3. REFACTOR: 역방향 매핑 로직 정리

**Phase 4: create_qa_data (Task 4.3 → Task 4.1, 4.2)**
1. RED: create_qa_data 파이프라인 흐름 테스트 → 실패
2. GREEN: QACreationConfig + create_qa_data 구현 → 통과
3. REFACTOR: 파이프라인 단계별 로깅 정리

**Phase 5: DI (Task 5.2 → Task 5.1)**
1. RED: get_autorag_adapter DI 테스트 → 실패
2. GREEN: dependencies.py 업데이트 → 통과
3. REFACTOR: 정리

#### Mock 사용 범위

| 대상 | Mock 허용 여부 | 이유 |
|------|-------------|------|
| `autorag` 패키지 (Parser, Chunker, Corpus 등) | **허용** | 외부 라이브러리. 실제 파싱/청킹/QA 생성은 LLM API + 파일 시스템 의존 |
| `pandas` (DataFrame, to_parquet, read_parquet) | **부분 허용** | Parquet I/O는 실제 동작으로 테스트. 단, 대규모 데이터 생성 테스트에서는 mock 가능 |
| `StorageAdapter` (upload, download) | **허용** | 외부 서비스 (S3). Story 1.6에서 이미 테스트 완료 |
| `TestCase`, `TestType`, `ValidationStatus` | **금지** | 내부 모듈. 실제 인스턴스로 테스트 |
| `DataGenerationError` | **금지** | 내부 모듈. 실제 예외 클래스 사용 |
| `LlamaIndex LLM` (OpenAI 등) | **허용** | 외부 서비스. create_qa_data 테스트에서 mock |

#### 테스트 픽스처 구조

```python
import pytest
import io
import pandas as pd
from unittest.mock import MagicMock, patch
from uuid import uuid4

from core.adapters.autorag_adapter import AutoRAGAdapter
from core.adapters.storage_adapter import StorageAdapter
from core.exceptions import DataGenerationError
from core.schemas.test_case import (
    TestCase,
    TestCaseInput,
    TestCaseExpectedOutput,
    TestCaseMetadata,
    TestType,
    ValidationStatus,
)


@pytest.fixture
def mock_storage_adapter():
    """StorageAdapter mock."""
    adapter = MagicMock(spec=StorageAdapter)
    adapter.upload.return_value = "datasets/test/qa.parquet"
    return adapter


@pytest.fixture
def autorag_adapter(mock_storage_adapter):
    """AutoRAGAdapter with mocked StorageAdapter."""
    return AutoRAGAdapter(
        storage_adapter=mock_storage_adapter,
        default_bucket="test-bucket",
    )


@pytest.fixture
def sample_test_cases():
    """테스트용 TestCase 리스트."""
    return [
        TestCase(
            input=TestCaseInput(
                query="테스트 질문 1",
                context=["문서 1 내용"],
            ),
            expected_output=TestCaseExpectedOutput(
                response="기대 응답 1",
                retrieval_gt=["doc_1", "doc_2"],
            ),
            test_type=TestType.TESTING,
        ),
        TestCase(
            input=TestCaseInput(
                query="테스트 질문 2",
                context=["문서 2 내용"],
            ),
            expected_output=TestCaseExpectedOutput(
                response="기대 응답 2",
                retrieval_gt=["doc_3"],
            ),
            test_type=TestType.TRAINING,
        ),
    ]
```

### fatal_implications Compliance

| # | 규칙 | 이 Story에서의 적용 | 위반 위험 |
|---|------|-------------------|----------|
| 1 | `modules/`에서 외부 라이브러리 직접 import 금지 | AutoRAG, pandas import는 `core/adapters/autorag_adapter.py`에서만 수행. **`modules/m1/`에서 autorag import 금지** | **핵심 — 반드시 준수** |
| 2 | 모듈 간 직접 import 금지 | 이 Story는 core/ 내부만 변경. 모듈 간 참조 없음 | 없음 |
| 3 | 내부 스키마 없이 외부 데이터 형식 전달 금지 | **Parquet ↔ TestCase 변환이 이 Story의 핵심**. Parquet 형식은 어댑터 내부에서만 다루고, 외부로는 TestCase만 노출 | **핵심 — 반드시 준수** |
| 4 | Celery 작업에 대용량 데이터 직접 전달 금지 | 이 Story에서는 Celery 미사용. 단, `create_qa_data` 반환값은 S3 경로(string)이므로 향후 Celery 작업에서 안전하게 전달 가능 | 없음 |
| 5 | ARFBaseError 계층 사용하지 않는 예외 처리 금지 | `DataGenerationError(ARFBaseError)` 하위 예외만 사용 | **핵심 — 반드시 준수** |
| 6 | LLMCostTracker 없이 LLM API 호출 금지 | `create_qa_data`는 AutoRAG 내부에서 LLM을 호출하므로 직접 추적 불가. **상위 레이어(M1Service)에서 파이프라인 단위로 비용 추정 기록** — 이 Story의 범위 외, 호출하는 측에서 처리 | 낮음 (이 Story 범위 아님) |
| 7 | Mock으로 내부 모듈 테스트 금지 | **autorag(외부 라이브러리)와 StorageAdapter(외부 서비스 래퍼) mock만 사용**. TestCase, DataGenerationError 등 내부 모듈은 실제 객체 사용 | **주의 — 준수 필수** |
| 8 | MinIO Python SDK 사용 금지 | StorageAdapter를 통해 S3 접근. autorag_adapter에서 minio 패키지 직접 import 없음 | 없음 |
| 9 | Streamlit에서 DB/S3 직접 접근 금지 | 프론트엔드 미관련 | 없음 |
| 10 | 테스트 없이 코드 커밋 금지 | TDD (red → green → refactor) 필수 | **필수 준수** |

### 설계 결정 사항

1. **StorageAdapter 컴포지션**: AutoRAGAdapter는 StorageAdapter를 생성자에서 DI로 주입받아 S3 파일 I/O를 위임한다. 직접 boto3를 import하지 않음으로써 의존성을 최소화한다.

2. **동기 API**: `testcases_to_parquet`과 `parquet_to_testcases`는 동기 메서드이다. 이유: Parquet 변환은 CPU 바운드 작업이고, Celery Worker에서 호출되므로 async 불필요. `create_qa_data`도 내부적으로 동기 AutoRAG API를 호출하므로 동기로 구현한다.

3. **QACreationConfig 어댑터 내부 정의**: `create_qa_data`의 설정 모델은 AutoRAG 의존적이므로 `core/schemas/`가 아닌 `core/adapters/autorag_adapter.py` 내부에 정의한다. 외부 라이브러리 설정을 내부 스키마와 분리하기 위함이다.

4. **qid-UUID 변환**: AutoRAG의 `qid`는 문자열이지만, 내부 TestCase의 `id`는 UUID이다. `testcases_to_parquet`에서는 `str(uuid)`로 변환하고, `parquet_to_testcases`에서는 UUID 형식이면 `UUID(qid)`, 아니면 새 UUID를 생성하되 structlog 경고 로그를 출력한다 (`"non-UUID qid found, generating new UUID"`, extra: `{"original_qid": qid}`). 동일 파일을 재파싱하면 다른 UUID가 생성될 수 있으나, AutoRAG 자체 생성 데이터의 qid는 비결정적이므로 허용한다.

5. **retrieval_gt 차원 처리**: AutoRAG qa.parquet의 `retrieval_gt`는 2D 리스트 (`[[doc_1, doc_2], [doc_3]]`)이지만, 내부 TestCase의 `retrieval_gt`는 1D 리스트 (`[doc_1, doc_2]`)이다. 변환 시:
   - 내부→외부: `[tc.expected_output.retrieval_gt]` (1D → 2D 래핑)
   - 외부→내부: `retrieval_gt[0]` 또는 빈 리스트 (2D → 1D 언래핑)

6. **generation_gt 타입 처리 (다중값 정책)**: AutoRAG qa.parquet의 `generation_gt`는 리스트 (`[답변1, 답변2]`)이지만, 내부 TestCase의 `response`는 단일 문자열이다. 변환 시:
   - 내부→외부: `[tc.expected_output.response]` (문자열 → 리스트)
   - 외부→내부: `generation_gt[0]` (리스트 → 첫 번째 요소)
   - **다중값 정책**: `generation_gt`에 2개 이상의 값이 있으면 첫 번째 요소만 사용하고, structlog 경고 로그를 출력한다 (`"generation_gt has multiple values, using first"`, extra: `{"qid": qid, "count": len(generation_gt)}`). 현재 TestCase 스키마는 단일 response만 지원하므로 나머지 값은 버린다. 향후 스키마 확장 시 재검토

7. **Parquet 엔진**: `pyarrow` 사용 (pandas 기본 엔진). `fastparquet` 대비 AutoRAG 호환성이 확인됨.

8. **create_qa_data의 범위**: 이 Story에서는 `create_qa_data`의 **인터페이스와 기본 구조**를 구현한다. 실제 AutoRAG 파이프라인 실행은 AutoRAG 라이브러리 설치와 LLM API 키가 필요하므로, 단위 테스트에서는 AutoRAG 클래스를 mock한다. 실환경 연동 검증은 Epic 2 완료 시 Step A-2에서 수행한다.

### 이 Story의 범위와 후속 Story 관계

| 이 Story에서 하는 것 | 하지 않는 것 (후속 Story) |
|---------------------|-------------------------|
| AutoRAGAdapter 클래스 (Parquet 변환 + Data Creation 파이프라인) | RAGAS 어댑터 — Story 2.4 |
| TestCase ↔ qa.parquet 양방향 변환 | corpus.parquet 독립 관리 — create_qa_data 내부 자동 처리 |
| DataGenerationError 예외 변환 | M1Service에서의 AutoRAGAdapter 활용 — Story 2.3 |
| DI 배선 (get_autorag_adapter) | Celery 작업에서의 호출 — Story 2.5 |
| create_qa_data 메서드 (AutoRAG 파이프라인 래핑) | LLMCostTracker 연동 — Story 2.3 (M1Service 레벨) |
| 단위 테스트 (AutoRAG mock) | 실환경 연동 검증 — Epic 2 완료 시 |

### References

| 문서 | 경로 | 참조 섹션 |
|------|------|----------|
| architecture.md | `_bmad-output/planning-artifacts/architecture.md` | ADR-005 (line 607-688): 어댑터 격리 전략, AutoRAGAdapter 핵심 메서드 (line 640-656), External Libraries (line 165-171): AutoRAG 통합 패턴, 데이터 형식 변환 흐름 (line 621-638), M1Service 코드 패턴 (line 1238-1254) |
| project-context.md | `_bmad-output/project-context.md` | Section 2.1 (어댑터 패턴 필수), Section 2.5 (에러 처리: DataGenerationError), Section 3.2 (어댑터 클래스 패턴), Section 4 (테스트 규칙: Mock 범위), Section 7.1 (TestCase 스키마), Section 7.4 (데이터 형식 변환 흐름), Section 8 (AutoRAGAdapter 통합 방식) |
| epics.md | `_bmad-output/planning-artifacts/epics.md` | Story 2.1 AC (line 367-384), Epic 2 목표 (line 361-365), Story 2.3 (M1Service 활용 — line 418-447) |
| prd.md | `_bmad-output/planning-artifacts/prd.md` | FR-M1-004 (LLM 기반 합성 생성 — line 403-410), FR-M1-006 (TestCase 스키마 준수 — line 419-424), Implementation Considerations #1 (데이터 형식 어댑터 — line 287) |
| CLAUDE.md | `CLAUDE.md` (프로젝트 루트) | critical_rules (어댑터 패턴 필수), fatal_implications (#1 외부 라이브러리 격리, #3 내부 스키마 필수), patterns (어댑터 패턴, 에러 핸들링) |
| Story 1.6 | `_bmad-output/implementation-artifacts/1-6-s3-storage-adapter.md` | StorageAdapter 패턴 전체 (어댑터 기본 구조, DI 배선, 테스트 전략, _handle_error 패턴) |
| Story 1.8 | `_bmad-output/implementation-artifacts/1-8-llm-cost-tracking-middleware.md` | LLMCostTracker 사용법 (향후 M1Service에서 연동), 비용 추정 패턴 |
| core/adapters/storage_adapter.py | `core/adapters/storage_adapter.py` | 실제 StorageAdapter 코드 — upload/download 메서드 시그니처, _handle_error 패턴 |
| core/schemas/test_case.py | `core/schemas/test_case.py` | TestCase, TestCaseInput, TestCaseExpectedOutput, TestType, ValidationStatus 스키마 정의 |
| core/exceptions.py | `core/exceptions.py` | DataGenerationError 정의 (line 48-49) |

---

## Dev Agent Record

### Agent Model Used

Claude Opus 4.6 (Amelia, Dev Agent)

### Completion Notes List

1. AutoRAGAdapter 클래스: StorageAdapter 컴포지션, _handle_error 패턴, structlog 로깅
2. testcases_to_parquet: TestCase → DataFrame → Parquet bytes → S3 upload
3. parquet_to_testcases: S3 download → Parquet bytes → DataFrame → TestCase list
4. create_qa_data: Parser → Chunker → QA generation → S3 upload (AutoRAG lazy import + module-level fallback)
5. DI 배선: get_autorag_adapter() with @lru_cache
6. numpy array 처리: _to_python_list 헬퍼로 Parquet 읽기 후 numpy → Python list 변환
7. 인수 테스트 4건 수정: pandas 2.x + pyarrow 호환성 (numpy array isinstance, StringDtype)

### File List

**신규 생성:**
- `core/adapters/autorag_adapter.py` — AutoRAGAdapter, QACreationConfig, _to_python_list
- `tests/unit/core/test_autorag_adapter.py` — 46개 단위 테스트

**수정:**
- `core/adapters/__init__.py` — AutoRAGAdapter re-export 추가
- `app/dependencies.py` — get_autorag_adapter() 함수 추가
- `tests/acceptance/test_story_2_1_parquet_conversion.py` — pandas 2.x 호환성 수정 (4건)

### Change Log

| 날짜 | 변경 내용 |
|------|----------|
| 2026-02-28 | Story 2.1 스토리 파일 초기 생성 (SM 작성) |
| 2026-02-28 | 외부 리뷰 v1 CR(5건: H2,M3) → 수용 3건 + 부분수용 1건 + 거부 1건 수정: (1) Task 4.2 API 호출 규약 통일, (2) AC-6 fixture 검증 테스트 추가, (3) bucket 규칙 명시, (4) generation_gt 다중값 정책 + non-UUID qid 경고 로그 명시 |
| 2026-02-28 | Dev 구현 완료: Task 1-6 전체 [x], 인수 85/85 PASS, 단위 46 PASS, 커버리지 95.85%, 인수 테스트 4건 pandas 2.x 호환성 수정 |
