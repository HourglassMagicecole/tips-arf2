# Story 4.2: 8개 노드 파이프라인 구성 및 평가 지표 선택

Status: done

## Story

As a ML 엔지니어,
I want RAG 파이프라인의 8개 노드별로 탐색할 모듈과 하이퍼파라미터를 설정할 수 있기를,
So that 최적화 범위를 내 프로젝트에 맞게 조정할 수 있다.

## Acceptance Criteria (BDD)

### AC-1: 8개 노드 파이프라인 구성 기능

**Given** 파이프라인 구성 기능이 없을 때
**When** 파이프라인 설정 기능을 구현하면
**Then** 8개 노드(질의확장, 검색, 패시지 증강, 패시지 재정렬, 패시지 필터링, 패시지 압축, 프롬프트, 생성기) 각각에 대해 사용 가능한 모듈 목록이 제공된다
**And** 각 노드별로 탐색할 모듈을 선택할 수 있다
**And** 선택한 모듈별 하이퍼파라미터 범위를 설정할 수 있다
**And** AutoRAG가 지원하는 전체 모듈(Query Expansion 4종, Retrieval 4종, Reranker 16종 등)이 선택 가능하다

**시나리오 1: 노드별 모듈 목록 조회**
- `PipelineNodeRegistry.get_available_modules("query_expansion")` 호출 시
- `["query_decompose", "hyde", "multi_query_expansion", "pass_query_expansion"]` 반환

**시나리오 2: 파이프라인 구성 생성**
- 사용자가 노드별로 모듈을 선택하고 하이퍼파라미터 범위를 설정
- `PipelineConfigBuilder.build()` 호출 시 `OptimizationYAMLConfig` 객체 반환
- 반환된 config에 선택한 노드, 모듈, 파라미터가 모두 포함

**시나리오 3: 하이퍼파라미터 범위 설정**
- `ModuleConfig(module_type="bm25", parameters={"top_k": [3, 5, 10]})` 설정 시
- 파라미터 리스트가 Grid Search 조합으로 해석됨 (AutoRAG YAML 규칙)

**시나리오 4: 잘못된 노드/모듈 선택 시 에러**
- 존재하지 않는 노드 타입 또는 모듈 타입 선택 시
- `OptimizationError` 발생 (error_code: `INVALID_NODE_TYPE` 또는 `INVALID_MODULE_TYPE`)

### AC-2: 평가 지표 선택 기능

**Given** 평가 지표를 선택해야 할 때
**When** 최적화 목표 지표 선택 기능에 접근하면
**Then** 3개 카테고리(검색 측정, 토큰 측정, 생성 측정)의 지표 목록이 제공된다
**And** 사용자가 최적화 목표 지표를 선택할 수 있다
**And** AutoRAG의 strategy 섹션에 선택한 지표가 반영된다

**시나리오 1: 카테고리별 지표 목록 조회**
- `MetricRegistry.get_metrics_by_category("retrieval")` 호출 시
- `["retrieval_f1", "retrieval_recall", "retrieval_precision", "retrieval_ndcg", "retrieval_mrr"]` 반환

**시나리오 2: 지표 선택 → strategy 반영**
- 사용자가 `["retrieval_f1", "meteor"]` 를 선택
- `PipelineConfigBuilder.set_metrics(["retrieval_f1", "meteor"])` 호출 시
- 생성되는 YAML의 모든 노드 strategy.metrics에 선택 지표가 포함

**시나리오 3: 빈 지표 선택 시 에러**
- 지표를 하나도 선택하지 않고 build() 시
- `OptimizationError` 발생 (error_code: `NO_METRICS_SELECTED`)

**커버하는 요구사항:** FR-M3-001, FR-M3-003

---

## Tasks / Subtasks

### Task 1: PipelineNodeRegistry — 노드/모듈 레지스트리 (AC: #1)

8개 노드별 사용 가능한 모듈 정보를 관리하는 레지스트리를 `modules/m3/pipeline_registry.py`에 생성한다.

- [ ] Task 1.1: 테스트 먼저 작성 (RED) — `tests/unit/modules/test_m3_pipeline_registry.py`
  - **get_all_node_types:**
    - 8개 노드 타입이 모두 반환되는지 검증
    - 순서와 무관하게 집합으로 비교
  - **get_available_modules(node_type):**
    - `"query_expansion"` → 4종 모듈 반환 검증
    - `"retrieval"` → 4종 모듈 반환 검증
    - `"passage_augmenter"` → 1종 모듈 반환 검증
    - `"passage_reranker"` → 16종 모듈 반환 검증
    - `"passage_filter"` → 4종 모듈 반환 검증
    - `"passage_compressor"` → 3종 모듈 반환 검증
    - `"prompt_maker"` → 4종 모듈 반환 검증
    - `"generator"` → 4종 모듈 반환 검증
  - **get_module_info(node_type, module_type):**
    - 존재하는 모듈에 대해 description, default_parameters 반환 검증
    - 존재하지 않는 node_type → `OptimizationError` 발생 검증
    - 존재하지 않는 module_type → `OptimizationError` 발생 검증
  - **validate_node_type/validate_module_type:**
    - 유효한 조합 → True/정상 반환
    - 무효한 조합 → `OptimizationError` 발생 검증

- [ ] Task 1.2: 구현 — `modules/m3/pipeline_registry.py`
  ```python
  class PipelineNodeRegistry:
      """8개 RAG 파이프라인 노드별 모듈 레지스트리.

      AutoRAG v0.3.21이 지원하는 전체 노드/모듈 정보를 관리한다.
      외부 라이브러리에 의존하지 않는 순수 Python 레지스트리이다.
      """

      # 노드별 모듈 정의 (아래 "AutoRAG 8개 노드/모듈 참조표" 참조)
      _REGISTRY: dict[str, list[ModuleInfo]] = { ... }

      @classmethod
      def get_all_node_types(cls) -> list[str]: ...

      @classmethod
      def get_available_modules(cls, node_type: str) -> list[str]: ...

      @classmethod
      def get_module_info(cls, node_type: str, module_type: str) -> ModuleInfo: ...

      @classmethod
      def validate_node_type(cls, node_type: str) -> None: ...

      @classmethod
      def validate_module_type(cls, node_type: str, module_type: str) -> None: ...
  ```

  **ModuleInfo Pydantic 모델** — 같은 파일에 정의:
  ```python
  class ModuleInfo(BaseModel):
      module_type: str
      description: str
      default_parameters: dict[str, Any] = Field(default_factory=dict)
  ```

### Task 2: MetricRegistry — 평가 지표 레지스트리 (AC: #2)

3개 카테고리별 평가 지표 목록을 관리하는 레지스트리를 `modules/m3/pipeline_registry.py`에 함께 생성한다.

- [ ] Task 2.1: 테스트 먼저 작성 (RED) — `tests/unit/modules/test_m3_pipeline_registry.py` (같은 파일에 추가)
  - **get_all_categories:**
    - 3개 카테고리 `["retrieval", "token", "generation"]` 반환 검증
  - **get_metrics_by_category(category):**
    - `"retrieval"` → `["retrieval_f1", "retrieval_recall", "retrieval_precision", "retrieval_ndcg", "retrieval_mrr"]` 검증
    - `"token"` → `["token_f1", "token_recall", "token_precision"]` 검증
    - `"generation"` → `["bleu", "meteor", "rouge", "sem_score", "g_eval", "bert_score"]` 검증
  - **get_all_metrics:**
    - 전체 14종 지표가 반환되는지 검증
  - **validate_metrics(metrics_list):**
    - 유효한 지표 목록 → 정상 통과
    - 존재하지 않는 지표 포함 → `OptimizationError` 발생 검증
    - 빈 목록 → `OptimizationError` 발생 검증

- [ ] Task 2.2: 구현 — `modules/m3/pipeline_registry.py`
  ```python
  class MetricRegistry:
      """AutoRAG 평가 지표 레지스트리.

      3개 카테고리(Retrieval, Token, Generation)의 지표를 관리한다.
      """

      _METRICS: dict[str, list[str]] = {
          "retrieval": ["retrieval_f1", "retrieval_recall", "retrieval_precision",
                        "retrieval_ndcg", "retrieval_mrr"],
          "token": ["token_f1", "token_recall", "token_precision"],
          "generation": ["bleu", "meteor", "rouge", "sem_score",
                         "g_eval", "bert_score"],
      }

      @classmethod
      def get_all_categories(cls) -> list[str]: ...

      @classmethod
      def get_metrics_by_category(cls, category: str) -> list[str]: ...

      @classmethod
      def get_all_metrics(cls) -> list[str]: ...

      @classmethod
      def validate_metrics(cls, metrics: list[str]) -> None: ...
  ```

### Task 3: PipelineConfigBuilder — 파이프라인 구성 빌더 (AC: #1, #2)

사용자의 노드/모듈/파라미터/지표 선택을 받아 `OptimizationYAMLConfig`를 빌드하는 빌더를 `modules/m3/pipeline_config.py`에 생성한다.

- [ ] Task 3.1: 테스트 먼저 작성 (RED) — `tests/unit/modules/test_m3_pipeline_config.py`
  - **기본 빌드 흐름:**
    - 노드 추가 → 모듈 추가 → 지표 설정 → project_dir/qa_path/corpus_path 설정 → `build()` 호출
    - 반환값이 `OptimizationYAMLConfig` 타입인지 검증
    - 설정된 노드, 모듈, strategy.metrics가 올바르게 포함되는지 검증
  - **add_node(node_type, modules):**
    - 유효한 노드 타입 추가 → 내부 상태에 반영
    - 무효한 노드 타입 → `OptimizationError` 발생 검증 (PipelineNodeRegistry.validate_node_type 위임)
  - **add_module(node_type, module_config):**
    - 유효한 모듈 추가 → 해당 노드에 모듈 포함
    - 무효한 모듈 → `OptimizationError` 발생 검증
  - **set_metrics(metrics_list):**
    - 유효한 지표 → 내부 상태에 반영
    - 무효한 지표 → `OptimizationError` 발생 검증
    - 빈 목록 → `OptimizationError` 발생 검증
  - **set_project_config(project_dir, qa_data_path, corpus_data_path):**
    - 설정값이 build() 결과에 반영되는지 검증
  - **set_strategy_options(speed_threshold, top_k):**
    - speed_threshold, top_k가 해당 노드 config에 반영되는지 검증
  - **build() 검증:**
    - 최소 1개 노드 + 최소 1개 지표가 필수. 미달 시 `OptimizationError`
    - project_dir, qa_data_path, corpus_data_path 미설정 시 `OptimizationError`
    - 정상 build 시 `OptimizationYAMLConfig` 반환
    - 반환된 config의 `node_lines` 구조가 AutoRAG YAML 계층과 일치하는지 검증:
      - `config.node_lines[i].node_line_name`이 `"{node_type}_line"` 형식인지
      - `config.node_lines[i].nodes[0].node_type`이 설정한 노드 타입과 일치하는지
      - `config.node_lines[i].nodes[0].strategy.metrics`가 설정한 지표를 포함하는지
      - `config.node_lines[i].nodes[0].modules`에 추가한 모듈이 포함되는지
  - **하이퍼파라미터 리스트 조합:**
    - `parameters={"top_k": [3, 5, 10]}` 설정 시 ModuleConfig.parameters에 그대로 포함되는지 검증
    - (AutoRAG에서 리스트 값은 자동으로 Grid Search 조합으로 처리됨)

- [ ] Task 3.2: 구현 — `modules/m3/pipeline_config.py`
  ```python
  class PipelineConfigBuilder:
      """파이프라인 구성 빌더.

      사용자의 노드/모듈/파라미터/지표 선택을 받아
      AutoRAGAdapter의 OptimizationYAMLConfig를 빌드한다.

      사용 규칙:
          - modules/m3/ 내부이므로 core/schemas/ 또는 core/adapters/의 스키마만 참조
          - AutoRAG 직접 import 금지 — OptimizationYAMLConfig 등 어댑터 내 모델만 사용
          - 유효성 검증은 PipelineNodeRegistry, MetricRegistry에 위임
      """

      def __init__(self) -> None:
          self._node_configs: dict[str, list[ModuleConfig]] = {}
          self._metrics: list[str] = []
          self._project_dir: str | None = None
          self._qa_data_path: str | None = None
          self._corpus_data_path: str | None = None
          self._speed_threshold: float | None = None
          self._top_k: int | None = None

      def add_node(self, node_type: str, modules: list[ModuleConfig] | None = None) -> "PipelineConfigBuilder": ...
      def add_module(self, node_type: str, module_config: ModuleConfig) -> "PipelineConfigBuilder": ...
      def set_metrics(self, metrics: list[str]) -> "PipelineConfigBuilder": ...
      def set_project_config(self, project_dir: str, qa_data_path: str, corpus_data_path: str) -> "PipelineConfigBuilder": ...
      def set_strategy_options(self, speed_threshold: float | None = None, top_k: int | None = None) -> "PipelineConfigBuilder": ...
      def build(self) -> OptimizationYAMLConfig: ...
  ```

  **핵심 규칙:**
  - `ModuleConfig`, `NodeConfig`, `NodeLineConfig`, `StrategyConfig`, `OptimizationYAMLConfig`는 `core/adapters/autorag_adapter.py`에 이미 정의된 것을 import하여 사용
  - `PipelineNodeRegistry`와 `MetricRegistry`를 통해 유효성 검증
  - 빌더 패턴: 메서드 체이닝 지원 (`return self`)
  - build() 시 AutoRAG YAML 계층 구조에 맞게 `node_lines → nodes → strategy + modules` 조립
  - **Node line 구조**: 노드 타입마다 별도의 node_line을 생성한다 (예: `"query_expansion_line"`, `"retrieval_line"` 등). AutoRAG YAML에서 `node_lines`는 파이프라인의 상위 그룹이며, 각 node_line에 하나의 노드를 배치하는 것이 AutoRAG의 표준 구조이다

### Task 4: M3Service 확장 — 파이프라인 구성 메서드 (AC: #1, #2)

기존 M3Service에 파이프라인 구성 관련 메서드를 추가한다.

- [ ] Task 4.1: 테스트 먼저 작성 (RED) — `tests/unit/modules/test_m3_service.py` (기존 파일에 추가)
  - **get_pipeline_registry():**
    - PipelineNodeRegistry, MetricRegistry 정보를 반환하는 메서드 검증
    - 반환값에 8개 노드별 모듈 목록 + 3개 카테고리 지표 목록 포함
  - **create_pipeline_config(config_request):**
    - PipelineConfigRequest 입력 시 PipelineConfigBuilder를 통해 OptimizationYAMLConfig 생성 검증
    - AutoRAGAdapter.create_optimization_yaml() 호출하여 S3 업로드 검증
    - 반환값: S3 경로 문자열
  - **에러 처리:**
    - 잘못된 노드/모듈/지표 입력 시 OptimizationError 변환 검증

- [ ] Task 4.2: 구현 — `modules/m3/service.py` (기존 파일 수정)
  ```python
  # M3Service에 메서드 추가
  def get_pipeline_registry(self) -> PipelineRegistryResponse:
      """8개 노드별 모듈 목록과 3개 카테고리 지표 목록을 반환한다."""
      ...

  def create_pipeline_config(
      self,
      config_request: PipelineConfigRequest,
  ) -> str:
      """파이프라인 구성을 생성하고 YAML을 S3에 업로드한다.

      Returns:
          업로드된 S3 경로
      """
      ...
  ```

### Task 5: Pydantic 요청/응답 스키마 (AC: #1, #2)

M3Service 메서드의 입출력 스키마를 `modules/m3/schemas.py`에 생성한다.

- [ ] Task 5.1: 테스트 먼저 작성 (RED) — `tests/unit/modules/test_m3_schemas.py`
  - **PipelineConfigRequest:**
    - 필수 필드(nodes, metrics, project_dir, qa_data_path, corpus_data_path) 존재 검증
    - nodes 필드: `list[NodeSelection]` 타입 검증
    - NodeSelection: `node_type: str`, `modules: list[ModuleSelection]` 검증
    - ModuleSelection: `module_type: str`, `parameters: dict[str, Any]` 검증
    - metrics 필드: `list[str]` 타입, 비어 있으면 ValidationError
    - 유효한 데이터로 모델 생성 성공 검증
    - 필수 필드 누락 시 ValidationError 검증
  - **PipelineRegistryResponse:**
    - nodes: `dict[str, list[ModuleInfo]]` 타입 검증
    - metrics: `dict[str, list[str]]` 카테고리별 지표 검증
  - **NodeSelection, ModuleSelection:**
    - Pydantic v2 모델 필드 검증

- [ ] Task 5.2: 구현 — `modules/m3/schemas.py` (신규 파일)
  ```python
  class ModuleSelection(BaseModel):
      """모듈 선택 정보."""
      module_type: str
      parameters: dict[str, Any] = Field(default_factory=dict)

  class NodeSelection(BaseModel):
      """노드 선택 정보."""
      node_type: str
      modules: list[ModuleSelection]

  class PipelineConfigRequest(BaseModel):
      """파이프라인 구성 요청."""
      nodes: list[NodeSelection] = Field(..., min_length=1)
      metrics: list[str] = Field(..., min_length=1)
      project_dir: str
      qa_data_path: str
      corpus_data_path: str
      speed_threshold: float | None = None
      top_k: int | None = None

  class PipelineRegistryResponse(BaseModel):
      """파이프라인 레지스트리 응답."""
      nodes: dict[str, list[ModuleInfo]]
      metrics: dict[str, list[str]]
  ```

### Task 6: M3 API 엔드포인트 확장 (AC: #1, #2)

기존 M3 라우터에 파이프라인 구성 관련 엔드포인트를 추가한다.

- [ ] Task 6.1: 테스트 먼저 작성 (RED) — `tests/unit/app/test_m3_routes.py`
  - **GET /api/v1/m3/pipeline/registry:**
    - 200 OK + 8개 노드별 모듈 목록 + 3개 카테고리 지표 포함 검증
    - APIResponse 형식 검증
  - **POST /api/v1/m3/pipeline/config:**
    - 유효한 PipelineConfigRequest → 201 Created + S3 경로 반환 검증
    - 잘못된 노드/모듈/지표 → 400/422 에러 응답 검증
    - APIResponse 형식 검증

- [ ] Task 6.2: 구현 — `app/api/v1/m3.py` (기존 빈 파일을 구현)
  - **주의**: 현재 `app/api/v1/m3.py`는 docstring만 있는 빈 파일. `router = APIRouter()` 생성부터 시작
  - **동기/비동기 패턴**: M3Service 메서드가 동기(`def`)이므로, 엔드포인트도 `def`로 선언하여 FastAPI가 threadpool에서 자동 실행하게 한다. (`get_pipeline_registry`는 순수 계산이므로 `async def`도 가능하나, 일관성을 위해 `def` 통일)
  ```python
  router = APIRouter()

  @router.get("/pipeline/registry")
  def get_pipeline_registry() -> APIResponse[PipelineRegistryResponse]:
      service = get_m3_service()
      result = service.get_pipeline_registry()
      return APIResponse(status="success", data=result)

  @router.post("/pipeline/config", status_code=201)
  def create_pipeline_config(
      request: PipelineConfigRequest,
  ) -> APIResponse[dict]:
      service = get_m3_service()
      s3_path = service.create_pipeline_config(request)
      return APIResponse(
          status="success",
          data={"s3_path": s3_path},
          metadata={"requested_at": datetime.utcnow().isoformat()},
      )
  ```

- [ ] Task 6.3: `app/api/router.py` — m3 라우터 등록
  - 36행의 `from app.api.v1.m3 import router as m3_router` 주석 해제
  - 40행의 `v1_router.include_router(m3_router, prefix="/m3", tags=["m3"])` 주석 해제
  - 테스트: m3 라우터가 v1에 정상 포함되어 엔드포인트가 응답하는지 확인

### Task 7: DI 배선 갱신 + exports (AC: #1, #2)

- [ ] Task 7.1: 테스트 먼저 작성 (RED) — `tests/unit/core/test_dependencies_m3.py` (기존 파일에 추가)
  - `get_m3_service()` 반환 인스턴스가 새 메서드(`get_pipeline_registry`, `create_pipeline_config`)를 갖는지 검증

- [ ] Task 7.2: 구현
  - `modules/m3/__init__.py` — PipelineNodeRegistry, MetricRegistry, PipelineConfigBuilder export 추가
  - `app/dependencies.py` — 기존 `get_m3_service()`가 반환하는 M3Service에 새 메서드가 포함되므로 변경 불필요 (M3Service 클래스 자체를 수정하는 것이므로)

---

## AutoRAG 8개 노드/모듈 참조표

> 기술 리서치 보고서(`technical-research-report.md`) 및 공식 문서 기반.
> Dev는 이 표를 PipelineNodeRegistry._REGISTRY에 반영한다.

### 1. Query Expansion (질의 확장) — 4종

| 모듈 | module_type | 설명 | 주요 파라미터 |
|------|-------------|------|--------------|
| Query Decompose | `query_decompose` | LLM으로 복잡한 질의를 단순 질의로 분해 | `llm`, `temperature` |
| HyDE | `hyde` | 가상 문서 생성으로 검색 품질 향상 | `llm`, `max_token` |
| Multi Query Expansion | `multi_query_expansion` | 여러 변형 질의 생성 | `llm`, `temperature` |
| Pass (Bypass) | `pass_query_expansion` | 질의 확장 없이 원본 사용 (베이스라인) | — |

### 2. Retrieval (검색) — 4종

| 모듈 | module_type | 설명 | 주요 파라미터 |
|------|-------------|------|--------------|
| BM25 | `bm25` | 전통 TF-IDF 기반 키워드 검색 (Lexical) | `top_k` |
| VectorDB | `vectordb` | 임베딩 기반 의미 검색 (Semantic) | `top_k`, `embedding_model` |
| Hybrid RRF | `hybrid_rrf` | RRF 알고리즘으로 Sparse+Dense 융합 | `top_k`, `rrf_k` |
| Hybrid CC | `hybrid_cc` | Convex Combination으로 Sparse+Dense 융합 | `top_k`, `weight` |

### 3. Passage Augmenter (패시지 증강) — 1종

| 모듈 | module_type | 설명 | 주요 파라미터 |
|------|-------------|------|--------------|
| Prev Next Augmenter | `prev_next_augmenter` | 인접 패시지를 함께 반환 | `num_prev`, `num_next` |

### 4. Passage Reranker (패시지 재정렬) — 16종

| 모듈 | module_type | 설명 |
|------|-------------|------|
| UPR | `upr` | Unsupervised Passage Re-ranking |
| TART | `tart` | Task-aware Retrieval with Instructions |
| MonoT5 | `monot5` | T5 기반 Pointwise Reranker |
| Ko-reranker | `ko_reranker` | 한국어 특화 Reranker |
| Cohere | `cohere_reranker` | Cohere Rerank API |
| RankGPT | `rankgpt` | GPT 기반 Listwise Reranker |
| Jina | `jina_reranker` | Jina Rerank API |
| Colbert | `colbert_reranker` | ColBERT Late Interaction |
| Sentence Transformer | `sentence_transformer_reranker` | Sentence Transformer 기반 |
| Flag Embedding | `flag_embedding_reranker` | BAAI Flag Embedding Reranker |
| Flag Embedding LLM | `flag_embedding_llm_reranker` | Flag Embedding + LLM |
| FlashRank | `flashrank_reranker` | 경량 FlashRank |
| Time Reranker | `time_reranker` | 시간 기반 Reranking |
| OpenVINO Reranker | `openvino_reranker` | OpenVINO 최적화 Reranker |
| Voyage AI | `voyageai_reranker` | Voyage AI Rerank API |
| Mixedbread | `mixedbread_reranker` | Mixedbread AI Reranker |

### 5. Passage Filter (패시지 필터링) — 4종

| 모듈 | module_type | 설명 | 주요 파라미터 |
|------|-------------|------|--------------|
| Similarity Threshold Cutoff | `similarity_threshold_cutoff` | 유사도 임계값 미만 패시지 제거 | `threshold` |
| Similarity Percentile Cutoff | `similarity_percentile_cutoff` | 유사도 백분위 기준 필터링 | `percentile` |
| Recency Filter | `recency_filter` | 최신 문서 우선 필터링 | `threshold` |
| Threshold Cutoff | `threshold_cutoff` | 점수 임계값 기반 필터링 | `threshold` |

### 6. Passage Compressor (패시지 압축) — 3종

| 모듈 | module_type | 설명 | 주요 파라미터 |
|------|-------------|------|--------------|
| Tree Summarize | `tree_summarize` | LlamaIndex 기반 재귀 요약 | `llm`, `chat_model` |
| Refine | `refine` | 반복 정제 기반 압축 | `llm` |
| Long LLM Lingua | `longllmlingua` | LLMLingua 기반 프롬프트 압축 | `model_name`, `target_token`, `instructions` |

### 7. Prompt Maker (프롬프트) — 4종

| 모듈 | module_type | 설명 | 주요 파라미터 |
|------|-------------|------|--------------|
| F-String | `fstring` | Python f-string 템플릿 | `prompt_template` |
| Chat F-String | `chat_fstring` | 대화형 f-string 템플릿 | `prompt_template` |
| Long Context Reorder | `long_context_reorder` | 긴 컨텍스트 재정렬 (Lost in the Middle 방지) | `prompt_template` |
| Window Replacement | `window_replacement` | 윈도우 기반 컨텍스트 교체 | `prompt_template`, `window_size` |

### 8. Generator (생성기) — 4종

| 모듈 | module_type | 설명 | 주요 파라미터 |
|------|-------------|------|--------------|
| LlamaIndex LLM | `llama_index_llm` | LlamaIndex 기반 LLM | `llm`, `model`, `api_base` |
| vLLM | `vllm` | vLLM 로컬 추론 엔진 | `model`, `max_tokens` |
| OpenAI LLM | `openai_llm` | OpenAI API | `model`, `temperature`, `max_tokens` |
| vLLM API | `vllm_api` | vLLM API 서버 연결 | `model`, `api_base`, `max_tokens` |

---

## 평가 지표 참조표

> AutoRAG strategy 섹션에서 사용할 수 있는 메트릭. MetricRegistry에 반영.

### Retrieval Metrics (검색 측정) — 5종

| 지표 | metric_name | 설명 |
|------|-------------|------|
| Retrieval F1 | `retrieval_f1` | 검색 Precision과 Recall의 조화평균 |
| Retrieval Recall | `retrieval_recall` | 관련 문서 대비 검색된 관련 문서 비율 |
| Retrieval Precision | `retrieval_precision` | 검색 결과 대비 관련 문서 비율 |
| Retrieval NDCG | `retrieval_ndcg` | 순위 가중 정규화 할인 누적 이득 |
| Retrieval MRR | `retrieval_mrr` | 첫 관련 문서의 역순위 평균 |

### Token Metrics (토큰 측정) — 3종

| 지표 | metric_name | 설명 |
|------|-------------|------|
| Token F1 | `token_f1` | 토큰 수준 F1 점수 |
| Token Recall | `token_recall` | 토큰 수준 재현율 |
| Token Precision | `token_precision` | 토큰 수준 정밀도 |

### Generation Metrics (생성 측정) — 6종

| 지표 | metric_name | 설명 |
|------|-------------|------|
| BLEU | `bleu` | N-gram 정밀도 기반 생성 품질 |
| METEOR | `meteor` | 동의어/어근/어순 고려한 생성 품질 |
| ROUGE | `rouge` | N-gram 재현율 기반 생성 품질 |
| Semantic Score | `sem_score` | 의미적 유사도 기반 평가 |
| G-Eval | `g_eval` | LLM-as-a-Judge 기반 평가 |
| BERTScore | `bert_score` | BERT 임베딩 기반 의미 유사도 |

---

## Dev Notes

### 기존 코드 활용 — 핵심 (반드시 읽을 것)

**Story 4.1에서 이미 구현된 Pydantic 모델** (`core/adapters/autorag_adapter.py`):
- `ModuleConfig(module_type, parameters)` — 모듈 설정
- `StrategyConfig(metrics, speed_threshold)` — 전략 설정
- `NodeConfig(node_type, strategy, modules, top_k)` — 노드 설정
- `NodeLineConfig(node_line_name, nodes)` — 노드 라인 설정
- `OptimizationYAMLConfig(node_lines, project_dir, qa_data_path, corpus_data_path)` — 최적화 YAML 설정

**Story 4.1에서 이미 구현된 메서드** (`core/adapters/autorag_adapter.py`):
- `AutoRAGAdapter.create_optimization_yaml(config)` — YAML 생성 + S3 업로드, S3 경로 반환
- `AutoRAGAdapter._node_config_to_dict(node)` — NodeConfig → AutoRAG 호환 dict 변환

**기존 M3Service** (`modules/m3/service.py`):
- `analyze_targets(results, threshold)` — 이미 구현 (Story 4.1)
- 이 Story에서 `get_pipeline_registry()`와 `create_pipeline_config()` 메서드를 추가

**기존 DI 팩토리** (`app/dependencies.py`):
- `get_m3_service()` — M3Service(autorag_adapter, storage_adapter, analyzer) 반환
- `get_m3_analyzer()` — M3Analyzer() 반환
- M3Service가 이미 autorag_adapter를 DI로 갖고 있으므로, `create_pipeline_config()`에서 `self._autorag_adapter.create_optimization_yaml(config)`를 직접 호출 가능

### 아키텍처 규칙 준수 사항

- **어댑터 패턴 (ADR-005)**: PipelineNodeRegistry와 MetricRegistry는 외부 라이브러리를 import하지 않는 순수 Python 레지스트리. AutoRAG 직접 호출은 `create_optimization_yaml()`에서만 이루어지며, 이는 이미 `core/adapters/autorag_adapter.py`에 구현됨
- **의존성 방향 (ADR-001)**: `app/api/v1/m3.py` → `modules/m3/service.py` → `core/adapters/autorag_adapter.py` (app → modules → core 단방향)
- **모듈 격리**: `modules/m3/`에서 `modules/m1/`, `modules/m2/` import 절대 금지
- **내부 스키마 (ADR-002)**: `PipelineConfigRequest`, `PipelineRegistryResponse`는 `modules/m3/schemas.py`에 정의. `OptimizationYAMLConfig` 등 어댑터 내부 모델은 `core/adapters/`에서 import
- **에러 처리 (fatal #5)**: 모든 도메인 예외는 `OptimizationError(ARFBaseError)`로 변환
- **APIResponse 패턴**: 모든 API 엔드포인트에 `APIResponse[T]` 사용

### M3 라우터 현황 확인

현재 `app/api/v1/m3.py`에 이미 M3 라우터가 존재하는지 확인 필요. 존재하지 않으면 신규 생성하고 `app/main.py`에 등록.

### Node Line 구조에 대한 설계 결정

AutoRAG YAML에서 `node_lines`는 파이프라인의 상위 그룹이다. 각 노드 타입마다 별도의 node_line을 생성한다 (예: `"query_expansion_line"`, `"retrieval_line"` 등). 이것이 AutoRAG의 표준 구조이다. 빌더에서 `add_node(node_type, modules)` 호출 시 자동으로 해당 node_type에 대한 node_line이 생성된다.

### 동기/비동기 패턴 결정

M3Service의 메서드는 동기(`def`)이다. API 엔드포인트도 `def`로 선언하여 FastAPI가 threadpool에서 자동 실행하게 한다. `create_pipeline_config()`에서 호출하는 `AutoRAGAdapter.create_optimization_yaml()`이 파일 I/O와 S3 업로드를 포함하므로 이벤트 루프 블로킹을 방지하기 위해 `def` 엔드포인트가 적합하다.

### Project Structure Notes

**신규 파일:**
- `modules/m3/pipeline_registry.py` — PipelineNodeRegistry, MetricRegistry, ModuleInfo
- `modules/m3/pipeline_config.py` — PipelineConfigBuilder
- `modules/m3/schemas.py` — PipelineConfigRequest, PipelineRegistryResponse, NodeSelection, ModuleSelection
- `tests/unit/modules/test_m3_pipeline_registry.py` — 레지스트리 테스트
- `tests/unit/modules/test_m3_pipeline_config.py` — 빌더 테스트
- `tests/unit/modules/test_m3_schemas.py` — 스키마 유효성 테스트
- `tests/unit/app/test_m3_routes.py` — API 엔드포인트 테스트

**수정 파일:**
- `modules/m3/service.py` — get_pipeline_registry(), create_pipeline_config() 추가
- `modules/m3/__init__.py` — 새 export 추가
- `app/api/v1/m3.py` — API 엔드포인트 추가 (파일 존재 시 수정, 없으면 신규)
- `app/main.py` — m3 라우터 등록 (미등록 시)
- `tests/unit/modules/test_m3_service.py` — 새 메서드 테스트 추가

### Testing Standards

- TDD: Red → Green → Refactor
- Mock 대상: AutoRAGAdapter (StorageAdapter Mock 포함), M3Analyzer
- Mock autospec=True 필수 (Epic 2 회고 AI-P2, Epic 3 계승)
- 커버리지: 80% 이상 유지 (현재 90.87%)
- PipelineNodeRegistry, MetricRegistry는 순수 Python이므로 Mock 불필요 — 실제 객체 사용
- PipelineConfigBuilder는 순수 빌더이므로 Mock 불필요 — 실제 객체 사용

### References

- [Source: core/adapters/autorag_adapter.py] — OptimizationYAMLConfig, ModuleConfig, NodeConfig, NodeLineConfig, StrategyConfig, create_optimization_yaml()
- [Source: modules/m3/service.py] — 기존 M3Service (analyze_targets)
- [Source: modules/m3/analyzer.py] — M3Analyzer (identify_optimization_targets)
- [Source: core/schemas/optimization_result.py] — OptimizationResult, WeakPoint, SuggestedTestCase
- [Source: app/dependencies.py] — get_m3_service(), get_m3_analyzer()
- [Source: core/exceptions.py] — OptimizationError
- [Source: core/schemas/response.py] — APIResponse
- [Source: _bmad-output/planning-artifacts/research/technical-research-report.md] — AutoRAG 8개 노드/모듈 참조
- [Source: _bmad-output/planning-artifacts/epics.md#Story-4.2] — AC 원문
- [Source: _bmad-output/planning-artifacts/prd.md#FR-M3-001, FR-M3-003] — 요구사항 원문
- [Source: _bmad-output/project-context.md] — 구현 규칙, 코드 패턴

---

## Dev Agent Record

### Agent Model Used

(To be filled by Dev agent)

### Debug Log References

(To be filled by Dev agent)

### Completion Notes List

(To be filled by Dev agent)

### File List

(To be filled by Dev agent)
