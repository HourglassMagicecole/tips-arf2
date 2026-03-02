"""AutoRAGAdapter 최적화 기능 단위 테스트.

Task 1: create_optimization_yaml
Task 7: _handle_optimization_error 에러 코드 확장
Task 2: parse_optimization_result
Task 3: run_optimization + extract_best_config

Mock: StorageAdapter (외부 S3), subprocess (외부 CLI) -- autospec=True.
Internal: OptimizationYAMLConfig, OptimizationResult, OptimizationError -- 실제 객체.
"""

from __future__ import annotations

import csv
import json
import subprocess
from pathlib import Path
from unittest.mock import MagicMock, create_autospec, patch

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
from core.schemas.optimization_result import (
    OptimizationResult,
    TrialResult,
    WeakPoint,
)

# ==============================================================================
# Fixtures
# ==============================================================================


@pytest.fixture
def mock_storage() -> MagicMock:
    """Mock StorageAdapter (autospec)."""
    return create_autospec(StorageAdapter, instance=True)


@pytest.fixture
def adapter(mock_storage: MagicMock) -> AutoRAGAdapter:
    """AutoRAGAdapter with mock StorageAdapter."""
    return AutoRAGAdapter(storage_adapter=mock_storage, default_bucket="test-bucket")


@pytest.fixture
def valid_config() -> OptimizationYAMLConfig:
    """Valid OptimizationYAMLConfig fixture."""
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
                            ModuleConfig(module_type="vectordb", parameters={"vectordb": "default"}),
                            ModuleConfig(module_type="bm25", parameters={"top_k": 5}),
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
# Task 7: _handle_optimization_error 에러 코드
# ==============================================================================


class TestHandleOptimizationError:
    """Task 7: OptimizationError 에러 코드 패턴 검증."""

    def test_yaml_failed_error_code(self, adapter: AutoRAGAdapter) -> None:
        """AUTORAG_OPTIMIZATION_YAML_FAILED 에러 코드."""
        with pytest.raises(OptimizationError) as exc_info:
            adapter._handle_optimization_error(
                "YAML_FAILED", RuntimeError("test error")
            )
        assert exc_info.value.error_code == "AUTORAG_OPTIMIZATION_YAML_FAILED"

    def test_run_failed_error_code(self, adapter: AutoRAGAdapter) -> None:
        """AUTORAG_OPTIMIZATION_RUN_FAILED 에러 코드."""
        with pytest.raises(OptimizationError) as exc_info:
            adapter._handle_optimization_error(
                "RUN_FAILED", RuntimeError("test error")
            )
        assert exc_info.value.error_code == "AUTORAG_OPTIMIZATION_RUN_FAILED"

    def test_parse_failed_error_code(self, adapter: AutoRAGAdapter) -> None:
        """AUTORAG_OPTIMIZATION_PARSE_FAILED 에러 코드."""
        with pytest.raises(OptimizationError) as exc_info:
            adapter._handle_optimization_error(
                "PARSE_FAILED", RuntimeError("test error")
            )
        assert exc_info.value.error_code == "AUTORAG_OPTIMIZATION_PARSE_FAILED"

    def test_timeout_error_code(self, adapter: AutoRAGAdapter) -> None:
        """AUTORAG_OPTIMIZATION_TIMEOUT 에러 코드."""
        with pytest.raises(OptimizationError) as exc_info:
            adapter._handle_optimization_error(
                "TIMEOUT", subprocess.TimeoutExpired(cmd="autorag", timeout=100)
            )
        assert exc_info.value.error_code == "AUTORAG_OPTIMIZATION_TIMEOUT"

    def test_not_installed_error_code(self, adapter: AutoRAGAdapter) -> None:
        """AUTORAG_OPTIMIZATION_NOT_INSTALLED 에러 코드."""
        with pytest.raises(OptimizationError) as exc_info:
            adapter._handle_optimization_error(
                "NOT_INSTALLED", FileNotFoundError("autorag not found")
            )
        assert exc_info.value.error_code == "AUTORAG_OPTIMIZATION_NOT_INSTALLED"

    def test_error_contains_original_error_in_details(self, adapter: AutoRAGAdapter) -> None:
        """에러 details에 original_error가 포함된다."""
        with pytest.raises(OptimizationError) as exc_info:
            adapter._handle_optimization_error(
                "RUN_FAILED", RuntimeError("some error"), details={"extra": "info"}
            )
        assert "some error" in exc_info.value.details.get("original_error", "")
        assert exc_info.value.details.get("extra") == "info"


# ==============================================================================
# Task 1: create_optimization_yaml
# ==============================================================================


class TestCreateOptimizationYaml:
    """Task 1: create_optimization_yaml 단위 테스트."""

    def test_returns_s3_path(
        self,
        adapter: AutoRAGAdapter,
        valid_config: OptimizationYAMLConfig,
    ) -> None:
        """S3 경로 문자열을 반환한다."""
        result = adapter.create_optimization_yaml(valid_config)
        assert isinstance(result, str)
        assert "optimization/" in result
        assert "test-project" in result

    def test_uploads_valid_yaml(
        self,
        adapter: AutoRAGAdapter,
        mock_storage: MagicMock,
        valid_config: OptimizationYAMLConfig,
    ) -> None:
        """S3에 유효한 YAML을 업로드한다."""
        adapter.create_optimization_yaml(valid_config)
        mock_storage.upload.assert_called_once()
        call_args = mock_storage.upload.call_args
        yaml_bytes = call_args[0][2]
        parsed = yaml.safe_load(yaml_bytes)
        assert "node_lines" in parsed

    def test_yaml_structure_has_nodes_strategy_modules(
        self,
        adapter: AutoRAGAdapter,
        mock_storage: MagicMock,
        valid_config: OptimizationYAMLConfig,
    ) -> None:
        """YAML이 node_lines > nodes > strategy > modules 구조를 갖는다."""
        adapter.create_optimization_yaml(valid_config)
        call_args = mock_storage.upload.call_args
        parsed = yaml.safe_load(call_args[0][2])
        first_node = parsed["node_lines"][0]["nodes"][0]
        assert "strategy" in first_node
        assert "modules" in first_node

    def test_strategy_includes_metrics(
        self,
        adapter: AutoRAGAdapter,
        mock_storage: MagicMock,
        valid_config: OptimizationYAMLConfig,
    ) -> None:
        """strategy.metrics에 지표가 포함된다."""
        adapter.create_optimization_yaml(valid_config)
        call_args = mock_storage.upload.call_args
        parsed = yaml.safe_load(call_args[0][2])
        metrics = parsed["node_lines"][0]["nodes"][0]["strategy"]["metrics"]
        assert "bleu" in metrics
        assert "meteor" in metrics

    def test_empty_node_lines_raises_error(
        self,
        adapter: AutoRAGAdapter,
    ) -> None:
        """빈 node_lines이면 OptimizationError."""
        config = OptimizationYAMLConfig(
            node_lines=[], project_dir="", qa_data_path="", corpus_data_path=""
        )
        with pytest.raises(OptimizationError):
            adapter.create_optimization_yaml(config)

    def test_s3_upload_failure_raises_error(
        self,
        adapter: AutoRAGAdapter,
        mock_storage: MagicMock,
        valid_config: OptimizationYAMLConfig,
    ) -> None:
        """S3 업로드 실패 시 OptimizationError."""
        mock_storage.upload.side_effect = Exception("S3 connection refused")
        with pytest.raises(OptimizationError) as exc_info:
            adapter.create_optimization_yaml(valid_config)
        assert "S3 connection refused" in exc_info.value.details.get("original_error", "")


# ==============================================================================
# Task 2: parse_optimization_result
# ==============================================================================


@pytest.fixture
def trial_dir(tmp_path: Path) -> Path:
    """Single trial result directory."""
    trial = tmp_path / "0"
    trial.mkdir()

    # summary.csv
    with open(trial / "summary.csv", "w", newline="") as f:
        writer = csv.DictWriter(
            f,
            fieldnames=["node_type", "best_module", "best_params", "bleu", "meteor", "rouge"],
        )
        writer.writeheader()
        writer.writerow({
            "node_type": "semantic_retrieval",
            "best_module": "vectordb",
            "best_params": json.dumps({"top_k": 10}),
            "bleu": "0.85",
            "meteor": "0.90",
            "rouge": "0.80",
        })
        writer.writerow({
            "node_type": "generation",
            "best_module": "gpt-4",
            "best_params": json.dumps({"temperature": 0.7}),
            "bleu": "0.60",
            "meteor": "0.55",
            "rouge": "0.50",
        })

    # trial.json
    (trial / "trial.json").write_text(json.dumps({
        "trial_id": 0,
        "start_time": "2024-01-15T10:00:00Z",
        "end_time": "2024-01-15T10:30:00Z",
        "duration_seconds": 1800.0,
        "status": "completed",
        "config": {
            "semantic_retrieval": {"module_type": "vectordb", "top_k": 10},
            "generation": {"module_type": "gpt-4", "temperature": 0.7},
        },
        "metrics": {
            "bleu": 0.72,
            "meteor": 0.73,
            "rouge": 0.65,
            "context_precision": 0.85,
            "context_recall": 0.60,
            "answer_relevancy": 0.55,
            "faithfulness": 0.90,
        },
    }))
    (trial / "semantic_retrieval").mkdir()
    (trial / "generation").mkdir()

    return tmp_path


class TestParseOptimizationResult:
    """Task 2: parse_optimization_result 단위 테스트."""

    def test_returns_optimization_result(
        self, adapter: AutoRAGAdapter, trial_dir: Path
    ) -> None:
        """OptimizationResult 타입을 반환한다."""
        result = adapter.parse_optimization_result(str(trial_dir))
        assert isinstance(result, OptimizationResult)

    def test_best_config_populated(
        self, adapter: AutoRAGAdapter, trial_dir: Path
    ) -> None:
        """best_config이 채워진다."""
        result = adapter.parse_optimization_result(str(trial_dir))
        assert isinstance(result.best_config, dict)
        assert len(result.best_config) > 0

    def test_trials_populated(
        self, adapter: AutoRAGAdapter, trial_dir: Path
    ) -> None:
        """trials 리스트가 채워진다."""
        result = adapter.parse_optimization_result(str(trial_dir))
        assert len(result.trials) == 1
        assert isinstance(result.trials[0], TrialResult)

    def test_total_trials_matches(
        self, adapter: AutoRAGAdapter, trial_dir: Path
    ) -> None:
        """total_trials == len(trials)."""
        result = adapter.parse_optimization_result(str(trial_dir))
        assert result.total_trials == len(result.trials)

    def test_weak_points_extracted(
        self, adapter: AutoRAGAdapter, trial_dir: Path
    ) -> None:
        """임계값 미만 메트릭이 weak_points에 포함된다."""
        result = adapter.parse_optimization_result(str(trial_dir))
        assert len(result.weak_points) > 0
        for wp in result.weak_points:
            assert isinstance(wp, WeakPoint)
            assert wp.current_score < 0.7

    def test_empty_dir_raises_error(
        self, adapter: AutoRAGAdapter, tmp_path: Path
    ) -> None:
        """빈 디렉토리 -> OptimizationError."""
        empty = tmp_path / "empty"
        empty.mkdir()
        with pytest.raises(OptimizationError):
            adapter.parse_optimization_result(str(empty))

    def test_missing_summary_csv_raises_error(
        self, adapter: AutoRAGAdapter, tmp_path: Path
    ) -> None:
        """summary.csv 없으면 OptimizationError."""
        trial = tmp_path / "0"
        trial.mkdir()
        (trial / "trial.json").write_text(
            json.dumps({"trial_id": 0, "status": "completed", "metrics": {}})
        )
        with pytest.raises(OptimizationError):
            adapter.parse_optimization_result(str(tmp_path))

    def test_nonexistent_dir_raises_error(self, adapter: AutoRAGAdapter) -> None:
        """존재하지 않는 디렉토리 -> OptimizationError."""
        with pytest.raises(OptimizationError):
            adapter.parse_optimization_result("/nonexistent/path")


# ==============================================================================
# Task 3: run_optimization + extract_best_config
# ==============================================================================


class TestRunOptimization:
    """Task 3: run_optimization 단위 테스트."""

    @patch("core.adapters.autorag_adapter.subprocess.run")
    def test_calls_subprocess_correctly(
        self,
        mock_run: MagicMock,
        adapter: AutoRAGAdapter,
        valid_config: OptimizationYAMLConfig,
    ) -> None:
        """subprocess가 올바른 CLI 명령으로 호출된다."""
        mock_run.return_value = MagicMock(returncode=0, stdout="", stderr="")
        with patch.object(adapter, "parse_optimization_result") as mock_parse:
            mock_parse.return_value = MagicMock(spec=OptimizationResult)
            adapter.run_optimization(valid_config)

        mock_run.assert_called_once()
        cmd = mock_run.call_args[0][0]
        assert cmd[0] == "autorag"
        assert "evaluate" in cmd
        assert "--config" in cmd

    @patch("core.adapters.autorag_adapter.subprocess.run")
    def test_returns_optimization_result(
        self,
        mock_run: MagicMock,
        adapter: AutoRAGAdapter,
        valid_config: OptimizationYAMLConfig,
    ) -> None:
        """OptimizationResult를 반환한다."""
        mock_run.return_value = MagicMock(returncode=0, stdout="", stderr="")
        with patch.object(adapter, "parse_optimization_result") as mock_parse:
            expected = MagicMock(spec=OptimizationResult)
            mock_parse.return_value = expected
            result = adapter.run_optimization(valid_config)
        assert result is expected

    @patch("core.adapters.autorag_adapter.subprocess.run")
    def test_timeout_passed(
        self,
        mock_run: MagicMock,
        adapter: AutoRAGAdapter,
        valid_config: OptimizationYAMLConfig,
    ) -> None:
        """timeout이 subprocess에 전달된다."""
        mock_run.return_value = MagicMock(returncode=0, stdout="", stderr="")
        with patch.object(adapter, "parse_optimization_result") as mock_parse:
            mock_parse.return_value = MagicMock(spec=OptimizationResult)
            adapter.run_optimization(valid_config, timeout=3600)
        assert mock_run.call_args[1].get("timeout") == 3600

    @patch("core.adapters.autorag_adapter.subprocess.run")
    def test_nonzero_returncode_raises_error(
        self,
        mock_run: MagicMock,
        adapter: AutoRAGAdapter,
        valid_config: OptimizationYAMLConfig,
    ) -> None:
        """returncode != 0 -> OptimizationError."""
        mock_run.return_value = MagicMock(
            returncode=1, stdout="", stderr=b"Error: config validation failed"
        )
        with pytest.raises(OptimizationError):
            adapter.run_optimization(valid_config)

    @patch("core.adapters.autorag_adapter.subprocess.run")
    def test_timeout_expired_raises_error(
        self,
        mock_run: MagicMock,
        adapter: AutoRAGAdapter,
        valid_config: OptimizationYAMLConfig,
    ) -> None:
        """TimeoutExpired -> OptimizationError."""
        mock_run.side_effect = subprocess.TimeoutExpired(cmd="autorag", timeout=7200)
        with pytest.raises(OptimizationError) as exc_info:
            adapter.run_optimization(valid_config)
        assert "TIMEOUT" in exc_info.value.error_code

    @patch("core.adapters.autorag_adapter.subprocess.run")
    def test_file_not_found_raises_error(
        self,
        mock_run: MagicMock,
        adapter: AutoRAGAdapter,
        valid_config: OptimizationYAMLConfig,
    ) -> None:
        """FileNotFoundError -> OptimizationError."""
        mock_run.side_effect = FileNotFoundError("autorag not found")
        with pytest.raises(OptimizationError) as exc_info:
            adapter.run_optimization(valid_config)
        assert "NOT_INSTALLED" in exc_info.value.error_code


class TestExtractBestConfig:
    """Task 3: extract_best_config 단위 테스트."""

    @patch("core.adapters.autorag_adapter.subprocess.run")
    def test_calls_subprocess(
        self,
        mock_run: MagicMock,
        adapter: AutoRAGAdapter,
        mock_storage: MagicMock,
        tmp_path: Path,
    ) -> None:
        """subprocess로 autorag extract_best_config를 호출한다."""
        output_path = str(tmp_path / "pipeline.yaml")
        (tmp_path / "pipeline.yaml").write_text("node_lines: []")
        mock_run.return_value = MagicMock(returncode=0, stdout="", stderr="")

        adapter.extract_best_config(str(tmp_path / "0"), output_path)
        mock_run.assert_called_once()
        cmd = mock_run.call_args[0][0]
        assert "autorag" in cmd[0]
        assert "extract_best_config" in cmd

    @patch("core.adapters.autorag_adapter.subprocess.run")
    def test_uploads_to_s3(
        self,
        mock_run: MagicMock,
        adapter: AutoRAGAdapter,
        mock_storage: MagicMock,
        tmp_path: Path,
    ) -> None:
        """추출된 YAML을 S3에 업로드한다."""
        output_path = str(tmp_path / "pipeline.yaml")
        (tmp_path / "pipeline.yaml").write_text("node_lines: []")
        mock_run.return_value = MagicMock(returncode=0, stdout="", stderr="")

        result = adapter.extract_best_config(str(tmp_path / "0"), output_path)
        mock_storage.upload.assert_called_once()
        assert isinstance(result, str)

    @patch("core.adapters.autorag_adapter.subprocess.run")
    def test_failure_raises_error(
        self,
        mock_run: MagicMock,
        adapter: AutoRAGAdapter,
    ) -> None:
        """실패 시 OptimizationError."""
        mock_run.return_value = MagicMock(
            returncode=1, stdout="", stderr=b"Error"
        )
        with pytest.raises(OptimizationError):
            adapter.extract_best_config("/nonexistent", "/tmp/out.yaml")
