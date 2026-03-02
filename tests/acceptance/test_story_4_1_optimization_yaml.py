"""Story 4.1 인수 테스트 -- AC-1-1: create_optimization_yaml 검증.

Tests verify:
  - OptimizationYAMLConfig 입력 시 AutoRAG 호환 YAML 문자열 반환
  - YAML이 node_lines > nodes > strategy > modules 구조 보유
  - strategy.metrics에 평가 지표 포함
  - yaml.safe_load()로 파싱 가능
  - S3 업로드 연동: StorageAdapter.upload 호출 + S3 경로 반환
  - 에러: 잘못된 config → OptimizationError
  - 에러: S3 업로드 실패 → OptimizationError

Mock: StorageAdapter (외부 S3 서비스 -- Mock 허용, autospec=True).
Internal: OptimizationYAMLConfig, OptimizationError -- 실제 객체 사용.
"""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest
import yaml

from core.adapters.autorag_adapter import (
    AutoRAGAdapter,
    ModuleConfig,
    NodeConfig,
    NodeLineConfig,
    OptimizationYAMLConfig,
    StrategyConfig,
)
from core.adapters.storage_adapter import StorageAdapter
from core.exceptions import OptimizationError

# ==============================================================================
# Fixtures
# ==============================================================================


@pytest.fixture
def mock_storage_adapter() -> MagicMock:
    """Mock StorageAdapter (외부 S3 서비스 -- autospec=True)."""
    return MagicMock(spec=StorageAdapter, autospec=True)


@pytest.fixture
def adapter(mock_storage_adapter: MagicMock) -> AutoRAGAdapter:
    """AutoRAGAdapter 인스턴스 (StorageAdapter Mock 주입)."""
    return AutoRAGAdapter(
        storage_adapter=mock_storage_adapter,
        default_bucket="test-bucket",
    )


@pytest.fixture
def valid_optimization_config() -> OptimizationYAMLConfig:
    """정상적인 OptimizationYAMLConfig 픽스처."""
    return OptimizationYAMLConfig(
        node_lines=[
            NodeLineConfig(
                node_line_name="retrieval_pipeline",
                nodes=[
                    NodeConfig(
                        node_type="semantic_retrieval",
                        strategy=StrategyConfig(
                            metrics=["bleu", "meteor", "rouge"],
                            speed_threshold=10.0,
                        ),
                        modules=[
                            ModuleConfig(
                                module_type="vectordb",
                                parameters={"vectordb": "default"},
                            ),
                            ModuleConfig(
                                module_type="bm25",
                                parameters={"top_k": 5},
                            ),
                        ],
                        top_k=10,
                    ),
                ],
            ),
        ],
        project_dir="test-project",
        qa_data_path="s3://test-bucket/data/qa.parquet",
        corpus_data_path="s3://test-bucket/data/corpus.parquet",
    )


# ==============================================================================
# Tests: create_optimization_yaml 정상 동작
# ==============================================================================


class TestCreateOptimizationYaml:
    """AC-1-1: create_optimization_yaml 정상 동작 검증."""

    def test_returns_s3_path_string(
        self,
        adapter: AutoRAGAdapter,
        valid_optimization_config: OptimizationYAMLConfig,
    ) -> None:
        """create_optimization_yaml은 S3 경로 문자열을 반환한다."""
        result = adapter.create_optimization_yaml(valid_optimization_config)
        assert isinstance(result, str)
        assert "optimization/" in result
        assert result.endswith(".yaml") or result.endswith("config.yaml")

    def test_yaml_has_node_lines_structure(
        self,
        adapter: AutoRAGAdapter,
        mock_storage_adapter: MagicMock,
        valid_optimization_config: OptimizationYAMLConfig,
    ) -> None:
        """생성된 YAML이 node_lines > nodes > strategy > modules 구조를 갖는다."""
        adapter.create_optimization_yaml(valid_optimization_config)

        # upload 호출에서 실제 YAML 내용 추출
        mock_storage_adapter.upload.assert_called_once()
        call_args = mock_storage_adapter.upload.call_args
        yaml_bytes = call_args[0][2] if len(call_args[0]) > 2 else call_args[1].get("data", b"")

        parsed = yaml.safe_load(yaml_bytes)
        assert "node_lines" in parsed
        node_lines = parsed["node_lines"]
        assert isinstance(node_lines, list)
        assert len(node_lines) > 0

        first_line = node_lines[0]
        assert "nodes" in first_line
        first_node = first_line["nodes"][0]
        assert "strategy" in first_node
        assert "modules" in first_node

    def test_strategy_contains_metrics(
        self,
        adapter: AutoRAGAdapter,
        mock_storage_adapter: MagicMock,
        valid_optimization_config: OptimizationYAMLConfig,
    ) -> None:
        """strategy.metrics에 선택된 평가 지표가 포함된다."""
        adapter.create_optimization_yaml(valid_optimization_config)

        mock_storage_adapter.upload.assert_called_once()
        call_args = mock_storage_adapter.upload.call_args
        yaml_bytes = call_args[0][2] if len(call_args[0]) > 2 else call_args[1].get("data", b"")

        parsed = yaml.safe_load(yaml_bytes)
        strategy = parsed["node_lines"][0]["nodes"][0]["strategy"]
        assert "metrics" in strategy
        assert "bleu" in strategy["metrics"]
        assert "meteor" in strategy["metrics"]
        assert "rouge" in strategy["metrics"]

    def test_yaml_is_safe_loadable(
        self,
        adapter: AutoRAGAdapter,
        mock_storage_adapter: MagicMock,
        valid_optimization_config: OptimizationYAMLConfig,
    ) -> None:
        """생성된 YAML이 yaml.safe_load()로 파싱 가능하다."""
        adapter.create_optimization_yaml(valid_optimization_config)

        mock_storage_adapter.upload.assert_called_once()
        call_args = mock_storage_adapter.upload.call_args
        yaml_bytes = call_args[0][2] if len(call_args[0]) > 2 else call_args[1].get("data", b"")

        # yaml.safe_load가 예외 없이 동작해야 함
        result = yaml.safe_load(yaml_bytes)
        assert isinstance(result, dict)


# ==============================================================================
# Tests: S3 업로드 연동
# ==============================================================================


class TestCreateOptimizationYamlS3Upload:
    """AC-1-1: S3 업로드 연동 검증."""

    def test_upload_called_with_correct_bucket(
        self,
        adapter: AutoRAGAdapter,
        mock_storage_adapter: MagicMock,
        valid_optimization_config: OptimizationYAMLConfig,
    ) -> None:
        """StorageAdapter.upload가 올바른 버킷으로 호출된다."""
        adapter.create_optimization_yaml(valid_optimization_config)

        mock_storage_adapter.upload.assert_called_once()
        call_args = mock_storage_adapter.upload.call_args
        bucket = call_args[0][0] if call_args[0] else call_args[1].get("bucket")
        assert bucket == "test-bucket"

    def test_upload_called_with_correct_path(
        self,
        adapter: AutoRAGAdapter,
        mock_storage_adapter: MagicMock,
        valid_optimization_config: OptimizationYAMLConfig,
    ) -> None:
        """StorageAdapter.upload가 optimization/ 하위 경로로 호출된다."""
        adapter.create_optimization_yaml(valid_optimization_config)

        mock_storage_adapter.upload.assert_called_once()
        call_args = mock_storage_adapter.upload.call_args
        path = call_args[0][1] if len(call_args[0]) > 1 else call_args[1].get("path")
        assert path.startswith("optimization/")
        assert "test-project" in path

    def test_upload_called_with_bytes_data(
        self,
        adapter: AutoRAGAdapter,
        mock_storage_adapter: MagicMock,
        valid_optimization_config: OptimizationYAMLConfig,
    ) -> None:
        """StorageAdapter.upload에 bytes 형식 데이터가 전달된다."""
        adapter.create_optimization_yaml(valid_optimization_config)

        mock_storage_adapter.upload.assert_called_once()
        call_args = mock_storage_adapter.upload.call_args
        data = call_args[0][2] if len(call_args[0]) > 2 else call_args[1].get("data")
        assert isinstance(data, (bytes, str))


# ==============================================================================
# Tests: 에러 처리
# ==============================================================================


class TestCreateOptimizationYamlErrors:
    """AC-1-1: 에러 처리 검증."""

    def test_invalid_config_raises_optimization_error(
        self,
        adapter: AutoRAGAdapter,
    ) -> None:
        """잘못된 config 입력 시 OptimizationError가 발생한다."""
        # node_lines가 빈 리스트이거나 유효하지 않은 구조
        invalid_config = OptimizationYAMLConfig(
            node_lines=[],
            project_dir="",
            qa_data_path="",
            corpus_data_path="",
        )
        with pytest.raises(OptimizationError):
            adapter.create_optimization_yaml(invalid_config)

    def test_s3_upload_failure_raises_optimization_error(
        self,
        adapter: AutoRAGAdapter,
        mock_storage_adapter: MagicMock,
        valid_optimization_config: OptimizationYAMLConfig,
    ) -> None:
        """S3 업로드 실패 시 OptimizationError로 변환된다."""
        mock_storage_adapter.upload.side_effect = Exception("S3 connection refused")

        with pytest.raises(OptimizationError) as exc_info:
            adapter.create_optimization_yaml(valid_optimization_config)

        assert "S3 connection refused" in str(exc_info.value.details.get("original_error", ""))
