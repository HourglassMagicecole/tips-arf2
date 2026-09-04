"""8개 RAG 파이프라인 노드/모듈 레지스트리 및 평가 지표 레지스트리.

PipelineNodeRegistry: AutoRAG v0.3.21이 지원하는 8개 노드별 사용 가능 모듈 관리.
MetricRegistry: 2개 카테고리(ragas, custom) 평가 지표 관리.

사용 규칙:
    - 외부 라이브러리 의존 없음 — 순수 Python 레지스트리
    - 유효하지 않은 노드/모듈/지표 접근 시 OptimizationError 발생
"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field

from core.exceptions import OptimizationError


class ModuleInfo(BaseModel):
    """AutoRAG 모듈 상세 정보."""

    module_type: str
    description: str
    default_parameters: dict[str, Any] = Field(default_factory=dict)
    required_env_vars: list[str] = Field(default_factory=list)
    missing_env_vars: list[str] = Field(default_factory=list)
    is_available: bool = True


class PipelineNodeRegistry:
    """8개 RAG 파이프라인 노드별 모듈 레지스트리.

    AutoRAG v0.3.21이 지원하는 전체 노드/모듈 정보를 관리한다.
    외부 라이브러리에 의존하지 않는 순수 Python 레지스트리이다.
    """

    _REGISTRY: dict[str, list[ModuleInfo]] = {
        # 1. Query Expansion (질의 확장) — 4종
        "query_expansion": [
            ModuleInfo(
                module_type="query_decompose",
                description="LLM으로 복잡한 질의를 단순 질의로 분해",
                default_parameters={"llm": "openai", "model": "gpt-5.6-luna", "temperature": 0.7},
            ),
            ModuleInfo(
                module_type="hyde",
                description="가상 문서 생성으로 검색 품질 향상",
                default_parameters={"llm": "openai", "model": "gpt-5.6-luna", "max_token": 512},
            ),
            ModuleInfo(
                module_type="multi_query_expansion",
                description="여러 변형 질의 생성",
                default_parameters={"llm": "openai", "model": "gpt-5.6-luna", "temperature": 0.7},
            ),
            ModuleInfo(
                module_type="pass_query_expansion",
                description="질의 확장 없이 원본 사용 (베이스라인)",
                default_parameters={},
            ),
        ],
        # 2. Retrieval (검색) — 4종
        "retrieval": [
            ModuleInfo(
                module_type="bm25",
                description="전통 TF-IDF 기반 키워드 검색 (Lexical)",
                default_parameters={"top_k": 5},
            ),
            ModuleInfo(
                module_type="vectordb",
                description="임베딩 기반 의미 검색 (Semantic)",
                default_parameters={"top_k": 5, "embedding_model": "openai"},
            ),
            ModuleInfo(
                module_type="hybrid_rrf",
                description="RRF 알고리즘으로 Sparse+Dense 융합",
                default_parameters={"top_k": 5, "rrf_k": 60},
            ),
            ModuleInfo(
                module_type="hybrid_cc",
                description="Convex Combination으로 Sparse+Dense 융합",
                default_parameters={"top_k": 5},
            ),
        ],
        # 3. Passage Augmenter (패시지 증강) — 2종
        "passage_augmenter": [
            ModuleInfo(
                module_type="prev_next_augmenter",
                description="인접 패시지를 함께 반환",
                default_parameters={"num_prev": 1, "num_next": 1, "top_k": 5},
            ),
            ModuleInfo(
                module_type="pass_passage_augmenter",
                description="패시지 증강 없이 그대로 통과",
                default_parameters={},
            ),
        ],
        # 4. Passage Reranker (패시지 재정렬) — 17종
        "passage_reranker": [
            ModuleInfo(
                module_type="upr",
                description="Unsupervised Passage Re-ranking",
                default_parameters={},
            ),
            ModuleInfo(
                module_type="tart",
                description="Task-aware Retrieval with Instructions",
                default_parameters={},
            ),
            ModuleInfo(
                module_type="monot5",
                description="T5 기반 Pointwise Reranker",
                default_parameters={},
            ),
            ModuleInfo(
                module_type="koreranker",
                description="한국어 특화 Reranker",
                default_parameters={},
            ),
            ModuleInfo(
                module_type="pass_reranker",
                description="재정렬 없이 그대로 통과",
                default_parameters={},
            ),
            ModuleInfo(
                module_type="cohere_reranker",
                description="Cohere Rerank API",
                default_parameters={},
            ),
            ModuleInfo(
                module_type="rankgpt",
                description="GPT 기반 Listwise Reranker",
                default_parameters={"llm": "openai", "model": "gpt-5.6-luna"},
            ),
            ModuleInfo(
                module_type="jina_reranker",
                description="Jina Rerank API",
                default_parameters={},
            ),
            ModuleInfo(
                module_type="colbert_reranker",
                description="ColBERT Late Interaction",
                default_parameters={},
            ),
            ModuleInfo(
                module_type="sentence_transformer_reranker",
                description="Sentence Transformer 기반",
                default_parameters={},
            ),
            ModuleInfo(
                module_type="flag_embedding_reranker",
                description="BAAI Flag Embedding Reranker",
                default_parameters={},
            ),
            ModuleInfo(
                module_type="flag_embedding_llm_reranker",
                description="Flag Embedding + LLM",
                default_parameters={},
            ),
            ModuleInfo(
                module_type="flashrank_reranker",
                description="경량 FlashRank",
                default_parameters={},
            ),
            ModuleInfo(
                module_type="time_reranker",
                description="시간 기반 Reranking",
                default_parameters={},
            ),
            ModuleInfo(
                module_type="openvino_reranker",
                description="OpenVINO 최적화 Reranker",
                default_parameters={},
            ),
            ModuleInfo(
                module_type="voyageai_reranker",
                description="Voyage AI Rerank API",
                default_parameters={},
            ),
            ModuleInfo(
                module_type="mixedbreadai_reranker",
                description="Mixedbread AI Reranker",
                default_parameters={},
            ),
        ],
        # 5. Passage Filter (패시지 필터링) — 6종
        "passage_filter": [
            ModuleInfo(
                module_type="pass_passage_filter",
                description="패시지 필터링 없이 그대로 통과",
                default_parameters={},
            ),
            ModuleInfo(
                module_type="similarity_threshold_cutoff",
                description="유사도 임계값 미만 패시지 제거",
                default_parameters={"threshold": 0.5},
            ),
            ModuleInfo(
                module_type="similarity_percentile_cutoff",
                description="유사도 백분위 기준 필터링",
                default_parameters={"percentile": 0.5},
            ),
            ModuleInfo(
                module_type="recency_filter",
                description="최신 문서 우선 필터링 (corpus에 last_modified_datetime 메타데이터 필요)",
                default_parameters={},
            ),
            ModuleInfo(
                module_type="threshold_cutoff",
                description="점수 임계값 기반 필터링",
                default_parameters={"threshold": 0.5},
            ),
            ModuleInfo(
                module_type="percentile_cutoff",
                description="점수 백분위 기준 필터링",
                default_parameters={"percentile": 0.5},
            ),
        ],
        # 6. Passage Compressor (패시지 압축) — 4종
        "passage_compressor": [
            ModuleInfo(
                module_type="tree_summarize",
                description="LlamaIndex 기반 재귀 요약",
                default_parameters={"llm": "openai", "chat_model": "gpt-5.6-luna"},
            ),
            ModuleInfo(
                module_type="pass_compressor",
                description="패시지 압축 없이 그대로 통과",
                default_parameters={},
            ),
            ModuleInfo(
                module_type="refine",
                description="반복 정제 기반 압축",
                default_parameters={"llm": "openai", "model": "gpt-5.6-luna"},
            ),
            ModuleInfo(
                module_type="longllmlingua",
                description="LLMLingua 기반 프롬프트 압축",
                default_parameters={"model_name": "NousResearch/Llama-2-7b-hf", "target_token": 300},
            ),
        ],
        # 7. Prompt Maker (프롬프트) — 4종
        "prompt_maker": [
            ModuleInfo(
                module_type="fstring",
                description="Python f-string 템플릿",
                default_parameters={
                    "prompt": "Read the passages and answer the query.\n\nQuery: {query}\n\nPassage: {retrieved_contents}\n\nAnswer: "
                },
            ),
            ModuleInfo(
                module_type="chat_fstring",
                description="대화형 f-string 템플릿",
                default_parameters={
                    "prompt": "Read the passages and answer the query.\n\nQuery: {query}\n\nPassage: {retrieved_contents}\n\nAnswer: "
                },
            ),
            ModuleInfo(
                module_type="long_context_reorder",
                description="긴 컨텍스트 재정렬 (Lost in the Middle 방지)",
                default_parameters={
                    "prompt": "Read the passages and answer the query.\n\nQuery: {query}\n\nPassage: {retrieved_contents}\n\nAnswer: "
                },
            ),
            ModuleInfo(
                module_type="window_replacement",
                description="윈도우 기반 컨텍스트 교체",
                default_parameters={
                    "prompt": "Read the passages and answer the query.\n\nQuery: {query}\n\nPassage: {retrieved_contents}\n\nAnswer: ",
                    "window_size": 3,
                },
            ),
        ],
        # 8. Generator (생성기) — 4종
        "generator": [
            ModuleInfo(
                module_type="llama_index_llm",
                description="LlamaIndex 기반 LLM",
                default_parameters={"llm": "openai", "model": "gpt-5.6-luna"},
            ),
            ModuleInfo(
                module_type="vllm",
                description="vLLM 로컬 추론 엔진",
                default_parameters={"model": "meta-llama/Llama-2-7b-hf", "max_tokens": 512},
            ),
            ModuleInfo(
                module_type="openai_llm",
                description="OpenAI API",
                default_parameters={"llm": "gpt-5.6-luna", "batch": 4},
            ),
            ModuleInfo(
                module_type="vllm_api",
                description="vLLM API 서버 연결",
                default_parameters={
                    "model": "meta-llama/Llama-2-7b-hf",
                    "api_base": "http://localhost:8000",
                    "max_tokens": 512,
                },
            ),
        ],
    }

    _MODULE_ALIASES: dict[str, dict[str, str]] = {
        "passage_reranker": {
            "ko_reranker": "koreranker",
            "mixedbread_reranker": "mixedbreadai_reranker",
        },
    }
    _HYBRID_RETRIEVAL_MODULES = {"hybrid_rrf", "hybrid_cc"}
    _HYBRID_RETRIEVAL_PREREQUISITES = {"bm25", "vectordb"}
    _MODULE_ENV_REQUIREMENTS: dict[tuple[str, str], tuple[tuple[str, ...], ...]] = {
        ("passage_reranker", "cohere_reranker"): (("COHERE_API_KEY", "CO_API_KEY"),),
        ("passage_reranker", "jina_reranker"): (("JINAAI_API_KEY",),),
        ("passage_reranker", "voyageai_reranker"): (("VOYAGE_API_KEY",),),
        ("passage_reranker", "mixedbreadai_reranker"): (("MXBAI_API_KEY",),),
    }
    _GPU_REQUIRED_MODULES: set[tuple[str, str]] = {
        ("passage_reranker", "monot5"),
        ("passage_reranker", "koreranker"),
        ("passage_reranker", "colbert_reranker"),
        ("passage_reranker", "sentence_transformer_reranker"),
        ("passage_reranker", "flag_embedding_reranker"),
        ("passage_reranker", "flag_embedding_llm_reranker"),
        ("passage_reranker", "upr"),
        ("passage_reranker", "tart"),
        ("passage_reranker", "openvino_reranker"),
        ("passage_compressor", "longllmlingua"),
        ("generator", "vllm"),
        ("generator", "vllm_api"),
    }
    # corpus 메타데이터 등 특수 데이터 요구사항이 있는 모듈
    _SPECIAL_DATA_REQUIRED_MODULES: dict[tuple[str, str], str] = {
        ("passage_filter", "recency_filter"): "corpus metadata (last_modified_datetime) required",
    }

    _availability_applied: bool = False

    @classmethod
    def _apply_availability_checks(cls) -> None:
        """GPU 요구사항에 따라 모듈 가용성을 갱신한다.

        클래스 최초 접근 시 1회만 실행된다.
        환경변수 검사는 서비스 계층에서 처리한다.
        """
        if cls._availability_applied:
            return

        for node_type, modules in cls._REGISTRY.items():
            for module_info in modules:
                key = (node_type, module_info.module_type)
                if key in cls._GPU_REQUIRED_MODULES:
                    module_info.is_available = False
                    module_info.missing_env_vars = ["GPU/CUDA required"]
                elif key in cls._SPECIAL_DATA_REQUIRED_MODULES:
                    module_info.is_available = False
                    module_info.missing_env_vars = [cls._SPECIAL_DATA_REQUIRED_MODULES[key]]

        # generator 노드의 OpenAI 계열 모듈 기본 모델을 Settings에서 로드
        cls._apply_generator_model_defaults()

        cls._availability_applied = True

    @classmethod
    def _apply_generator_model_defaults(cls) -> None:
        """M3_GENERATOR_LLM_MODEL 설정을 generator 모듈 기본 파라미터에 반영한다."""
        try:
            from core.config import get_settings

            _s = get_settings()
            model = _s.m3_generator_llm_model or _s.default_llm_model
        except Exception:
            return

        generator_modules = cls._REGISTRY.get("generator", [])
        for module_info in generator_modules:
            if module_info.module_type == "llama_index_llm":
                module_info.default_parameters["model"] = model
            elif module_info.module_type == "openai_llm":
                module_info.default_parameters["llm"] = model

    @classmethod
    def get_all_node_types(cls) -> list[str]:
        """등록된 모든 노드 타입을 반환한다."""
        cls._apply_availability_checks()
        return list(cls._REGISTRY.keys())

    @classmethod
    def get_available_modules(cls, node_type: str) -> list[str]:
        """지정한 노드 타입의 사용 가능한 모듈 타입 목록을 반환한다.

        Args:
            node_type: 노드 타입

        Returns:
            모듈 타입 문자열 리스트

        Raises:
            OptimizationError: 유효하지 않은 노드 타입
        """
        cls.validate_node_type(node_type)
        return [m.module_type for m in cls._REGISTRY[node_type]]

    @classmethod
    def expand_node_modules(cls, node_type: str, module_types: list[str]) -> list[str]:
        """모듈 선택을 실행 가능한 조합으로 확장/정렬한다.

        retrieval에서 hybrid 모듈은 bm25 + vectordb를 선행 결과로 사용하므로
        사용자가 hybrid만 선택해도 내부적으로 prerequisite 모듈을 함께 포함한다.
        """
        cls.validate_node_type(node_type)

        normalized_modules = {
            cls.normalize_module_type(node_type, module_type) for module_type in module_types if module_type
        }
        if node_type == "retrieval" and normalized_modules & cls._HYBRID_RETRIEVAL_MODULES:
            normalized_modules.update(cls._HYBRID_RETRIEVAL_PREREQUISITES)

        return [
            module_type for module_type in cls.get_available_modules(node_type) if module_type in normalized_modules
        ]

    @classmethod
    def normalize_module_type(cls, node_type: str, module_type: str) -> str:
        """호환용 별칭을 실제 AutoRAG 모듈 이름으로 정규화한다."""
        cls.validate_node_type(node_type)
        return cls._MODULE_ALIASES.get(node_type, {}).get(module_type, module_type)

    @classmethod
    def get_module_info(cls, node_type: str, module_type: str) -> ModuleInfo:
        """지정한 노드/모듈의 상세 정보를 반환한다.

        Args:
            node_type: 노드 타입
            module_type: 모듈 타입

        Returns:
            ModuleInfo 인스턴스

        Raises:
            OptimizationError: 유효하지 않은 노드 타입 또는 모듈 타입
        """
        cls.validate_node_type(node_type)
        module_type = cls.normalize_module_type(node_type, module_type)
        for module_info in cls._REGISTRY[node_type]:
            if module_info.module_type == module_type:
                return module_info
        raise OptimizationError(
            message=f"유효하지 않은 모듈 타입: {module_type} (노드: {node_type})",
            error_code="INVALID_MODULE_TYPE",
            details={"node_type": node_type, "module_type": module_type},
        )

    @classmethod
    def validate_node_type(cls, node_type: str) -> None:
        """노드 타입 유효성을 검증한다.

        Args:
            node_type: 검증할 노드 타입

        Raises:
            OptimizationError: 유효하지 않은 노드 타입
        """
        cls._apply_availability_checks()
        if node_type not in cls._REGISTRY:
            raise OptimizationError(
                message=f"유효하지 않은 노드 타입: {node_type}",
                error_code="INVALID_NODE_TYPE",
                details={
                    "node_type": node_type,
                    "valid_types": list(cls._REGISTRY.keys()),
                },
            )

    @classmethod
    def validate_module_type(cls, node_type: str, module_type: str) -> None:
        """모듈 타입 유효성을 검증한다.

        Args:
            node_type: 노드 타입
            module_type: 검증할 모듈 타입

        Raises:
            OptimizationError: 유효하지 않은 노드 타입 또는 모듈 타입
        """
        cls.validate_node_type(node_type)
        normalized_module_type = cls.normalize_module_type(node_type, module_type)
        valid_modules = [m.module_type for m in cls._REGISTRY[node_type]]
        if normalized_module_type not in valid_modules:
            raise OptimizationError(
                message=f"유효하지 않은 모듈 타입: {module_type} (노드: {node_type})",
                error_code="INVALID_MODULE_TYPE",
                details={
                    "node_type": node_type,
                    "module_type": module_type,
                    "normalized_module_type": normalized_module_type,
                    "valid_modules": valid_modules,
                },
            )

    @classmethod
    def validate_pipeline_compatibility(cls, node_modules: dict[str, list[str]]) -> None:
        """노드 간 조합 제약을 검증한다.

        hybrid prerequisite(bm25, vectordb)는 expand_node_modules에서
        자동 포함되므로 별도 검증하지 않는다.
        """

    @classmethod
    def get_module_env_requirements(cls, node_type: str, module_type: str) -> tuple[tuple[str, ...], ...]:
        """모듈 실행에 필요한 환경변수 대안을 반환한다."""
        cls.validate_node_type(node_type)
        normalized_module_type = cls.normalize_module_type(node_type, module_type)
        return cls._MODULE_ENV_REQUIREMENTS.get((node_type, normalized_module_type), ())


class MetricRegistry:
    """RAGAS + 커스텀 평가 지표 레지스트리.

    2개 카테고리(ragas, custom)의 지표를 관리한다.
    RAGAS 5개 메트릭과 M2 커스텀 메트릭(context_f1, ndcg)을 포함하며,
    모든 메트릭이 M2와 직접 비교 가능하다.

    NOTE: 여기 목록은 "허용 목록"이지 "기본 선택"이 아니다. 실제로 어떤 조합을
    쓰는지는 프론트의 메트릭 프리셋(web/lib/constants/metricPresets.ts)이 정하며,
    프리셋을 baseline/semsim3/semsim2 중 무엇으로 바꿔도 백엔드가 받아들이도록
    구 메트릭도 남겨둔다.
    """

    _METRICS: dict[str, list[str]] = {
        "ragas": [
            "faithfulness",
            "answer_relevancy",
            "context_precision",
            "context_recall",
            "semantic_similarity",
        ],
        "custom": [
            "context_f1",
            "ndcg",
        ],
    }

    @classmethod
    def get_all_categories(cls) -> list[str]:
        """등록된 모든 지표 카테고리를 반환한다."""
        return list(cls._METRICS.keys())

    @classmethod
    def get_metrics_by_category(cls, category: str) -> list[str]:
        """지정한 카테고리의 지표 목록을 반환한다.

        Args:
            category: 지표 카테고리

        Returns:
            지표 이름 문자열 리스트

        Raises:
            OptimizationError: 유효하지 않은 카테고리
        """
        if category not in cls._METRICS:
            raise OptimizationError(
                message=f"유효하지 않은 지표 카테고리: {category}",
                error_code="INVALID_METRIC_CATEGORY",
                details={
                    "category": category,
                    "valid_categories": list(cls._METRICS.keys()),
                },
            )
        return list(cls._METRICS[category])

    @classmethod
    def get_all_metrics(cls) -> list[str]:
        """등록된 모든 지표를 반환한다."""
        all_metrics: list[str] = []
        for metrics in cls._METRICS.values():
            all_metrics.extend(metrics)
        return all_metrics

    @classmethod
    def get_baseline_comparable_metrics(cls, metrics: list[str] | None = None) -> list[str]:
        """M2 baseline과 직접 비교 가능한 M3 지표 목록을 반환한다.

        모든 메트릭이 RAGAS/커스텀이므로 전체가 M2와 직접 비교 가능하다.
        """
        all_metrics = cls.get_all_metrics()
        if metrics is None:
            return all_metrics
        requested = set(metrics)
        return [metric for metric in all_metrics if metric in requested]

    @classmethod
    def validate_metrics(cls, metrics: list[str]) -> None:
        """지표 목록의 유효성을 검증한다.

        Args:
            metrics: 검증할 지표 목록

        Raises:
            OptimizationError: 빈 목록이거나 유효하지 않은 지표가 포함된 경우
        """
        if not metrics:
            raise OptimizationError(
                message="최소 1개의 지표를 선택해야 합니다",
                error_code="NO_METRICS_SELECTED",
                details={},
            )
        all_valid = set(cls.get_all_metrics())
        invalid = [m for m in metrics if m not in all_valid]
        if invalid:
            raise OptimizationError(
                message=f"유효하지 않은 지표: {invalid}",
                error_code="INVALID_METRIC",
                details={
                    "invalid_metrics": invalid,
                    "valid_metrics": sorted(all_valid),
                },
            )
