"""파이프라인 구성 빌더.

사용자의 노드/모듈/파라미터/지표 선택을 받아
AutoRAGAdapter의 OptimizationYAMLConfig를 빌드한다.

사용 규칙:
    - modules/m3/ 내부이므로 core/schemas/ 또는 core/adapters/의 스키마만 참조
    - AutoRAG 직접 import 금지 — OptimizationYAMLConfig 등 어댑터 내 모델만 사용
    - 유효성 검증은 PipelineNodeRegistry, MetricRegistry에 위임
"""

from __future__ import annotations

from core.adapters.autorag_adapter import (
    ModuleConfig,
    NodeConfig,
    NodeLineConfig,
    OptimizationYAMLConfig,
    StrategyConfig,
)
from core.exceptions import OptimizationError
from modules.m3.pipeline_registry import MetricRegistry, PipelineNodeRegistry


class PipelineConfigBuilder:
    """파이프라인 구성 빌더.

    사용자의 노드/모듈/파라미터/지표 선택을 받아
    AutoRAGAdapter의 OptimizationYAMLConfig를 빌드한다.

    빌더 패턴: 메서드 체이닝 지원 (return self).
    """

    def __init__(self) -> None:
        self._node_configs: dict[str, list[ModuleConfig]] = {}
        self._metrics: list[str] = []
        self._project_dir: str | None = None
        self._qa_data_path: str | None = None
        self._corpus_data_path: str | None = None
        self._speed_threshold: float | None = None
        self._top_k: int | None = None

    def add_node(self, node_type: str, modules: list[ModuleConfig] | None = None) -> PipelineConfigBuilder:
        """노드를 추가한다.

        Args:
            node_type: 노드 타입 (PipelineNodeRegistry에서 검증)
            modules: 초기 모듈 목록 (None이면 빈 리스트)

        Returns:
            self (빌더 패턴)

        Raises:
            OptimizationError: 유효하지 않은 노드 타입
        """
        PipelineNodeRegistry.validate_node_type(node_type)
        if node_type not in self._node_configs:
            self._node_configs[node_type] = []
        if modules:
            for mc in modules:
                PipelineNodeRegistry.validate_module_type(node_type, mc.module_type)
                normalized_module_type = PipelineNodeRegistry.normalize_module_type(node_type, mc.module_type)
                self._node_configs[node_type].append(
                    ModuleConfig(
                        module_type=normalized_module_type,
                        parameters=dict(mc.parameters),
                    )
                )
        return self

    def add_module(self, node_type: str, module_config: ModuleConfig) -> PipelineConfigBuilder:
        """기존 노드에 모듈을 추가한다.

        Args:
            node_type: 대상 노드 타입 (이미 add_node로 추가된 상태여야 함)
            module_config: 추가할 모듈 설정

        Returns:
            self (빌더 패턴)

        Raises:
            OptimizationError: 노드가 추가되지 않았거나 유효하지 않은 모듈 타입
        """
        if node_type not in self._node_configs:
            raise OptimizationError(
                message=f"노드 '{node_type}'이 아직 추가되지 않았습니다. add_node를 먼저 호출하세요.",
                error_code="NODE_NOT_CONFIGURED",
                details={"node_type": node_type},
            )
        PipelineNodeRegistry.validate_module_type(node_type, module_config.module_type)
        normalized_module_type = PipelineNodeRegistry.normalize_module_type(node_type, module_config.module_type)
        self._node_configs[node_type].append(
            ModuleConfig(
                module_type=normalized_module_type,
                parameters=dict(module_config.parameters),
            )
        )
        return self

    def set_metrics(self, metrics: list[str]) -> PipelineConfigBuilder:
        """평가 지표를 설정한다.

        Args:
            metrics: 지표 목록 (MetricRegistry에서 검증)

        Returns:
            self (빌더 패턴)

        Raises:
            OptimizationError: 빈 목록이거나 유효하지 않은 지표
        """
        MetricRegistry.validate_metrics(metrics)
        self._metrics = list(metrics)
        return self

    def set_project_config(
        self,
        project_dir: str,
        qa_data_path: str,
        corpus_data_path: str,
    ) -> PipelineConfigBuilder:
        """프로젝트 설정을 지정한다.

        Args:
            project_dir: AutoRAG 프로젝트 디렉토리
            qa_data_path: QA 데이터 경로 (S3)
            corpus_data_path: Corpus 데이터 경로 (S3)

        Returns:
            self (빌더 패턴)
        """
        self._project_dir = project_dir.strip()
        self._qa_data_path = qa_data_path.strip()
        self._corpus_data_path = corpus_data_path.strip()
        return self

    def set_strategy_options(
        self,
        speed_threshold: float | None = None,
        top_k: int | None = None,
    ) -> PipelineConfigBuilder:
        """전략 옵션을 설정한다.

        Args:
            speed_threshold: 속도 임계값 (초)
            top_k: Top-K 결과 개수

        Returns:
            self (빌더 패턴)
        """
        self._speed_threshold = speed_threshold
        self._top_k = top_k
        return self

    def _expand_module_configs(
        self,
        node_type: str,
        modules: list[ModuleConfig],
    ) -> list[ModuleConfig]:
        """노드별 모듈 목록을 실행 가능한 조합으로 확장한다."""
        expanded_module_types = PipelineNodeRegistry.expand_node_modules(
            node_type,
            [module.module_type for module in modules],
        )
        existing_modules = {module.module_type: module for module in modules}

        expanded_modules: list[ModuleConfig] = []
        for module_type in expanded_module_types:
            existing = existing_modules.get(module_type)
            if existing is not None:
                expanded_modules.append(existing)
                continue

            default_parameters = dict(PipelineNodeRegistry.get_module_info(node_type, module_type).default_parameters)
            expanded_modules.append(
                ModuleConfig(
                    module_type=module_type,
                    parameters=default_parameters,
                )
            )
        return expanded_modules

    def build(self) -> OptimizationYAMLConfig:
        """설정된 노드/모듈/지표/프로젝트 정보로 OptimizationYAMLConfig를 생성한다.

        Returns:
            OptimizationYAMLConfig 인스턴스

        Raises:
            OptimizationError: 필수 설정이 누락된 경우
        """
        # 전제 조건 검증
        if not self._node_configs:
            raise OptimizationError(
                message="최소 1개의 노드가 필요합니다",
                error_code="NO_NODES_CONFIGURED",
                details={},
            )
        if not self._metrics:
            raise OptimizationError(
                message="최소 1개의 지표가 필요합니다",
                error_code="NO_METRICS_SELECTED",
                details={},
            )
        if not self._project_dir:
            raise OptimizationError(
                message="project_dir 설정이 필요합니다",
                error_code="NO_PROJECT_CONFIG",
                details={},
            )
        if not self._qa_data_path:
            raise OptimizationError(
                message="qa_data_path 설정이 필요합니다",
                error_code="NO_QA_DATA_PATH",
                details={},
            )
        if not self._corpus_data_path:
            raise OptimizationError(
                message="corpus_data_path 설정이 필요합니다",
                error_code="NO_CORPUS_DATA_PATH",
                details={},
            )

        expanded_node_configs = {
            node_type: self._expand_module_configs(node_type, modules)
            for node_type, modules in self._node_configs.items()
        }

        PipelineNodeRegistry.validate_pipeline_compatibility(
            {
                node_type: [module.module_type for module in modules]
                for node_type, modules in expanded_node_configs.items()
            }
        )

        # AutoRAG v0.3.21 표준 구조: 2개 node_line
        #   retrieve_node_line: query_expansion + retrieval (검색 계열만)
        #   post_retrieve_node_line: passage_augmenter → reranker → filter →
        #                            compressor → prompt_maker → generator
        # 노드 순서가 중요: AutoRAG는 node_line 내에서 순서대로 실행
        retrieve_node_types = {"query_expansion", "retrieval"}
        # post_retrieve 노드 순서 (AutoRAG 실행 순서)
        post_retrieve_order = [
            "passage_augmenter",
            "passage_reranker",
            "passage_filter",
            "passage_compressor",
            "prompt_maker",
            "generator",
        ]
        generation_node_types = {"prompt_maker", "generator"}
        retrieval_metric_prefixes = ("retrieval_",)
        generation_metric_names = {"bleu", "meteor", "rouge", "sem_score", "g_eval", "bert_score"}

        all_metrics = list(self._metrics)
        retrieval_metrics = [m for m in all_metrics if m.startswith(retrieval_metric_prefixes)]
        generation_metrics = [m for m in all_metrics if m in generation_metric_names]
        token_metrics = [m for m in all_metrics if m.startswith("token_")]

        retrieve_nodes: list[NodeConfig] = []
        post_retrieve_nodes_map: dict[str, NodeConfig] = {}

        for node_type, modules in expanded_node_configs.items():
            if node_type in generation_node_types:
                node_metrics = generation_metrics + token_metrics
            else:
                node_metrics = list(retrieval_metrics)

            strategy = StrategyConfig(
                metrics=node_metrics,
                speed_threshold=self._speed_threshold,
            )
            node = NodeConfig(
                node_type=node_type,
                strategy=strategy,
                modules=list(modules),
                top_k=self._top_k,
            )
            if node_type in retrieve_node_types:
                retrieve_nodes.append(node)
            else:
                post_retrieve_nodes_map[node_type] = node

        # post_retrieve 노드를 AutoRAG 실행 순서로 정렬
        post_retrieve_nodes = [
            post_retrieve_nodes_map[nt] for nt in post_retrieve_order if nt in post_retrieve_nodes_map
        ]

        node_lines: list[NodeLineConfig] = []
        if retrieve_nodes:
            node_lines.append(NodeLineConfig(node_line_name="retrieve_node_line", nodes=retrieve_nodes))
        if post_retrieve_nodes:
            node_lines.append(NodeLineConfig(node_line_name="post_retrieve_node_line", nodes=post_retrieve_nodes))

        return OptimizationYAMLConfig(
            node_lines=node_lines,
            project_dir=self._project_dir,
            qa_data_path=self._qa_data_path,
            corpus_data_path=self._corpus_data_path,
        )
