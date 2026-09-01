"""Story 4.1 인수 테스트 -- AC-1-3: run_optimization CLI 래핑 + extract_best_config.

Tests verify:
  - run_optimization 정상: subprocess 호출 + OptimizationResult 반환
  - subprocess 명령 인자 검증 (autorag evaluate --config ...)
  - 에러: returncode != 0 -> OptimizationError
  - 에러: TimeoutExpired -> OptimizationError
  - 에러: FileNotFoundError (autorag 미설치) -> OptimizationError
  - extract_best_config: CLI 호출 + S3 업로드 검증

Mock: subprocess.run (외부 CLI -- Mock 허용, autospec=True),
      StorageAdapter (외부 S3 -- Mock 허용, autospec=True).
Internal: OptimizationResult, OptimizationError -- 실제 객체 사용.
"""

from __future__ import annotations

import csv
import json
import subprocess
import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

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
from core.schemas.optimization_result import OptimizationResult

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
                        strategy=StrategyConfig(metrics=["bleu", "meteor"]),
                        modules=[
                            ModuleConfig(module_type="vectordb", parameters={"vectordb": "default"}),
                        ],
                        top_k=10,
                    ),
                ],
            ),
        ],
        project_dir="/tmp/test-project",
        qa_data_path="s3://test-bucket/data/qa.parquet",
        corpus_data_path="s3://test-bucket/data/corpus.parquet",
    )


@pytest.fixture
def mock_trial_dir(tmp_path: Path) -> Path:
    """run_optimization 후 parse_optimization_result가 참조할 모의 trial 디렉토리."""
    trial_dir = tmp_path / "0"
    trial_dir.mkdir()

    summary_path = trial_dir / "summary.csv"
    with open(summary_path, "w", newline="") as f:
        writer = csv.DictWriter(
            f,
            fieldnames=["node_type", "best_module", "best_params", "bleu", "meteor"],
        )
        writer.writeheader()
        writer.writerow(
            {
                "node_type": "semantic_retrieval",
                "best_module": "vectordb",
                "best_params": json.dumps({"top_k": 10}),
                "bleu": "0.85",
                "meteor": "0.90",
            }
        )

    trial_meta_path = trial_dir / "trial.json"
    trial_meta_path.write_text(
        json.dumps(
            {
                "trial_id": 0,
                "start_time": "2024-01-15T10:00:00Z",
                "end_time": "2024-01-15T10:30:00Z",
                "duration_seconds": 1800.0,
                "status": "completed",
                "config": {"semantic_retrieval": {"module_type": "vectordb", "top_k": 10}},
                "metrics": {"bleu": 0.85, "meteor": 0.90},
            }
        )
    )

    return tmp_path


# ==============================================================================
# Tests: run_optimization 정상 동작
# ==============================================================================


class TestRunOptimization:
    """AC-1-3: run_optimization 정상 동작 검증."""

    @patch("core.adapters.autorag_adapter.subprocess.run")
    def test_subprocess_called_with_correct_command(
        self,
        mock_run: MagicMock,
        adapter: AutoRAGAdapter,
        valid_optimization_config: OptimizationYAMLConfig,
    ) -> None:
        """subprocess가 올바른 CLI 명령과 인자로 호출된다.

        Expected: autorag evaluate --config {yaml_path} --qa_data_path ... --corpus_data_path ... --project_dir ...
        """
        mock_run.return_value = MagicMock(returncode=0, stdout="", stderr="")

        # parse_optimization_result도 Mock해야 함 (결과 디렉토리가 실제로 없으므로)
        with (
            patch.object(
                adapter,
                "_download_and_prepare_data",
                return_value=("/tmp/qa.parquet", "/tmp/corpus.parquet"),
            ),
            patch.object(adapter, "parse_optimization_result") as mock_parse,
        ):
            mock_parse.return_value = MagicMock(spec=OptimizationResult)
            adapter.run_optimization(valid_optimization_config)

        mock_run.assert_called_once()
        call_args = mock_run.call_args
        cmd = call_args[0][0] if call_args[0] else call_args[1].get("args")
        # 'autorag' 스크립트가 아니라 토큰 등록 래퍼(core/autorag_cli.py)를 실행한다
        assert cmd[0] == sys.executable
        assert cmd[1:3] == ["-m", "core.autorag_cli"]
        assert "evaluate" in cmd
        assert "--config" in cmd

    @patch("core.adapters.autorag_adapter.subprocess.run")
    def test_returns_optimization_result(
        self,
        mock_run: MagicMock,
        adapter: AutoRAGAdapter,
        valid_optimization_config: OptimizationYAMLConfig,
    ) -> None:
        """성공 시 OptimizationResult를 반환한다."""
        mock_run.return_value = MagicMock(returncode=0, stdout="", stderr="")

        with (
            patch.object(
                adapter,
                "_download_and_prepare_data",
                return_value=("/tmp/qa.parquet", "/tmp/corpus.parquet"),
            ),
            patch.object(adapter, "parse_optimization_result") as mock_parse,
        ):
            expected = MagicMock(spec=OptimizationResult)
            mock_parse.return_value = expected
            result = adapter.run_optimization(valid_optimization_config)

        assert result is expected

    @patch("core.adapters.autorag_adapter.subprocess.run")
    def test_timeout_passed_to_subprocess(
        self,
        mock_run: MagicMock,
        adapter: AutoRAGAdapter,
        valid_optimization_config: OptimizationYAMLConfig,
    ) -> None:
        """timeout 인자가 subprocess.run에 전달된다."""
        mock_run.return_value = MagicMock(returncode=0, stdout="", stderr="")

        with (
            patch.object(
                adapter,
                "_download_and_prepare_data",
                return_value=("/tmp/qa.parquet", "/tmp/corpus.parquet"),
            ),
            patch.object(adapter, "parse_optimization_result") as mock_parse,
        ):
            mock_parse.return_value = MagicMock(spec=OptimizationResult)
            adapter.run_optimization(valid_optimization_config, timeout=3600)

        call_kwargs = mock_run.call_args
        # timeout이 keyword argument로 전달됨
        timeout_value = call_kwargs[1].get("timeout") if call_kwargs[1] else None
        assert timeout_value == 3600


# ==============================================================================
# Tests: run_optimization 에러 처리
# ==============================================================================


class TestRunOptimizationErrors:
    """AC-1-3: run_optimization 에러 처리 검증."""

    @patch("core.adapters.autorag_adapter.subprocess.run")
    def test_nonzero_returncode_raises_optimization_error(
        self,
        mock_run: MagicMock,
        adapter: AutoRAGAdapter,
        valid_optimization_config: OptimizationYAMLConfig,
    ) -> None:
        """returncode != 0 시 OptimizationError가 발생한다."""
        mock_run.return_value = MagicMock(
            returncode=1,
            stdout="",
            stderr=b"Error: config validation failed",
        )

        with (
            patch.object(
                adapter,
                "_download_and_prepare_data",
                return_value=("/tmp/qa.parquet", "/tmp/corpus.parquet"),
            ),
            pytest.raises(OptimizationError) as exc_info,
        ):
            adapter.run_optimization(valid_optimization_config)

        assert exc_info.value.error_code in (
            "AUTORAG_OPTIMIZATION_RUN_FAILED",
            "AUTORAG_OPTIMIZATION_FAILED",
        )

    @patch("core.adapters.autorag_adapter.subprocess.run")
    def test_timeout_expired_raises_optimization_error(
        self,
        mock_run: MagicMock,
        adapter: AutoRAGAdapter,
        valid_optimization_config: OptimizationYAMLConfig,
    ) -> None:
        """TimeoutExpired 시 OptimizationError가 발생한다."""
        mock_run.side_effect = subprocess.TimeoutExpired(cmd="autorag", timeout=7200)

        with (
            patch.object(
                adapter,
                "_download_and_prepare_data",
                return_value=("/tmp/qa.parquet", "/tmp/corpus.parquet"),
            ),
            pytest.raises(OptimizationError) as exc_info,
        ):
            adapter.run_optimization(valid_optimization_config)

        assert "timeout" in exc_info.value.error_code.lower() or "TIMEOUT" in exc_info.value.error_code

    @patch("core.adapters.autorag_adapter.subprocess.run")
    def test_file_not_found_raises_optimization_error(
        self,
        mock_run: MagicMock,
        adapter: AutoRAGAdapter,
        valid_optimization_config: OptimizationYAMLConfig,
    ) -> None:
        """autorag CLI 미설치(FileNotFoundError) 시 OptimizationError가 발생한다."""
        mock_run.side_effect = FileNotFoundError("autorag: command not found")

        with (
            patch.object(
                adapter,
                "_download_and_prepare_data",
                return_value=("/tmp/qa.parquet", "/tmp/corpus.parquet"),
            ),
            pytest.raises(OptimizationError) as exc_info,
        ):
            adapter.run_optimization(valid_optimization_config)

        assert "NOT_INSTALLED" in exc_info.value.error_code or "NOT_FOUND" in exc_info.value.error_code


# ==============================================================================
# Tests: extract_best_config
# ==============================================================================


class TestExtractBestConfig:
    """AC-1-3: extract_best_config 검증."""

    @patch("core.adapters.autorag_adapter.subprocess.run")
    def test_extract_calls_subprocess(
        self,
        mock_run: MagicMock,
        adapter: AutoRAGAdapter,
        mock_storage_adapter: MagicMock,
        tmp_path: Path,
    ) -> None:
        """extract_best_config가 subprocess로 autorag extract_best_config를 호출한다."""
        # 추출된 YAML 파일 모의 생성
        output_path = str(tmp_path / "pipeline.yaml")
        (tmp_path / "pipeline.yaml").write_text("node_lines: []")

        mock_run.return_value = MagicMock(returncode=0, stdout="", stderr="")

        adapter.extract_best_config(
            trial_path=str(tmp_path / "0"),
            output_path=output_path,
        )

        mock_run.assert_called_once()
        call_args = mock_run.call_args
        cmd = call_args[0][0] if call_args[0] else call_args[1].get("args")
        assert "autorag" in cmd[0]
        assert "extract_best_config" in cmd

    @patch("core.adapters.autorag_adapter.subprocess.run")
    def test_extract_uploads_to_s3(
        self,
        mock_run: MagicMock,
        adapter: AutoRAGAdapter,
        mock_storage_adapter: MagicMock,
        tmp_path: Path,
    ) -> None:
        """extract_best_config가 추출된 YAML을 S3에 업로드한다."""
        output_path = str(tmp_path / "pipeline.yaml")
        (tmp_path / "pipeline.yaml").write_text("node_lines: []")

        mock_run.return_value = MagicMock(returncode=0, stdout="", stderr="")

        result = adapter.extract_best_config(
            trial_path=str(tmp_path / "0"),
            output_path=output_path,
        )

        # S3 업로드 호출 검증
        mock_storage_adapter.upload.assert_called_once()
        # 반환값이 S3 경로
        assert isinstance(result, str)

    @patch("core.adapters.autorag_adapter.subprocess.run")
    def test_extract_failure_raises_optimization_error(
        self,
        mock_run: MagicMock,
        adapter: AutoRAGAdapter,
    ) -> None:
        """extract_best_config 실패 시 OptimizationError가 발생한다."""
        mock_run.return_value = MagicMock(
            returncode=1,
            stdout="",
            stderr=b"Error: trial path not found",
        )

        with pytest.raises(OptimizationError):
            adapter.extract_best_config(
                trial_path="/nonexistent/trial",
                output_path="/tmp/output.yaml",
            )
