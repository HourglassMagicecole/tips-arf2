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
import sys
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
            adapter._handle_optimization_error("YAML_FAILED", RuntimeError("test error"))
        assert exc_info.value.error_code == "AUTORAG_OPTIMIZATION_YAML_FAILED"

    def test_run_failed_error_code(self, adapter: AutoRAGAdapter) -> None:
        """AUTORAG_OPTIMIZATION_RUN_FAILED 에러 코드."""
        with pytest.raises(OptimizationError) as exc_info:
            adapter._handle_optimization_error("RUN_FAILED", RuntimeError("test error"))
        assert exc_info.value.error_code == "AUTORAG_OPTIMIZATION_RUN_FAILED"

    def test_parse_failed_error_code(self, adapter: AutoRAGAdapter) -> None:
        """AUTORAG_OPTIMIZATION_PARSE_FAILED 에러 코드."""
        with pytest.raises(OptimizationError) as exc_info:
            adapter._handle_optimization_error("PARSE_FAILED", RuntimeError("test error"))
        assert exc_info.value.error_code == "AUTORAG_OPTIMIZATION_PARSE_FAILED"

    def test_timeout_error_code(self, adapter: AutoRAGAdapter) -> None:
        """AUTORAG_OPTIMIZATION_TIMEOUT 에러 코드."""
        with pytest.raises(OptimizationError) as exc_info:
            adapter._handle_optimization_error("TIMEOUT", subprocess.TimeoutExpired(cmd="autorag", timeout=100))
        assert exc_info.value.error_code == "AUTORAG_OPTIMIZATION_TIMEOUT"

    def test_not_installed_error_code(self, adapter: AutoRAGAdapter) -> None:
        """AUTORAG_OPTIMIZATION_NOT_INSTALLED 에러 코드."""
        with pytest.raises(OptimizationError) as exc_info:
            adapter._handle_optimization_error("NOT_INSTALLED", FileNotFoundError("autorag not found"))
        assert exc_info.value.error_code == "AUTORAG_OPTIMIZATION_NOT_INSTALLED"

    def test_error_contains_original_error_in_details(self, adapter: AutoRAGAdapter) -> None:
        """에러 details에 original_error가 포함된다."""
        with pytest.raises(OptimizationError) as exc_info:
            adapter._handle_optimization_error("RUN_FAILED", RuntimeError("some error"), details={"extra": "info"})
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
        config = OptimizationYAMLConfig(node_lines=[], project_dir="", qa_data_path="", corpus_data_path="")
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
    """실제 AutoRAG 출력 구조를 닮은 단일 trial result directory."""
    trial = tmp_path / "0"
    trial.mkdir()

    # trial summary.csv (실제 AutoRAG 컬럼명)
    with open(trial / "summary.csv", "w", newline="") as f:
        writer = csv.DictWriter(
            f,
            fieldnames=[
                "node_line_name",
                "node_type",
                "best_module_filename",
                "best_module_name",
                "best_module_params",
                "best_execution_time",
            ],
        )
        writer.writeheader()
        writer.writerow(
            {
                "node_line_name": "retrieve_node_line",
                "node_type": "lexical_retrieval",
                "best_module_filename": "0.parquet",
                "best_module_name": "BM25",
                "best_module_params": "{'top_k': 10}",
                "best_execution_time": "0.001",
            }
        )
        writer.writerow(
            {
                "node_line_name": "post_retrieve_node_line",
                "node_type": "generator",
                "best_module_filename": "0.parquet",
                "best_module_name": "LlamaIndexLLM",
                "best_module_params": "{'llm': 'openai', 'model': 'gpt-4o-mini'}",
                "best_execution_time": "0.75",
            }
        )

    retrieve_dir = trial / "retrieve_node_line" / "lexical_retrieval"
    retrieve_dir.mkdir(parents=True)
    with open(retrieve_dir / "summary.csv", "w", newline="") as f:
        writer = csv.DictWriter(
            f,
            fieldnames=["filename", "module_name", "module_params", "execution_time", "retrieval_f1", "is_best"],
        )
        writer.writeheader()
        writer.writerow(
            {
                "filename": "0.parquet",
                "module_name": "BM25",
                "module_params": "{'top_k': 10}",
                "execution_time": "0.001",
                "retrieval_f1": "0.82",
                "is_best": "True",
            }
        )

    generator_dir = trial / "post_retrieve_node_line" / "generator"
    generator_dir.mkdir(parents=True)
    with open(generator_dir / "summary.csv", "w", newline="") as f:
        writer = csv.DictWriter(
            f,
            fieldnames=[
                "filename",
                "module_name",
                "module_params",
                "execution_time",
                "average_output_token",
                "bleu",
                "is_best",
            ],
        )
        writer.writeheader()
        writer.writerow(
            {
                "filename": "0.parquet",
                "module_name": "LlamaIndexLLM",
                "module_params": "{'llm': 'openai', 'model': 'gpt-4o-mini'}",
                "execution_time": "0.75",
                "average_output_token": "128",
                "bleu": "33.8",
                "is_best": "True",
            }
        )

    return tmp_path


@pytest.fixture
def trial_dir_with_root_registry(trial_dir: Path) -> Path:
    """루트 trial.json이 실제 총 trial 수를 알려주는 결과 디렉토리."""
    (trial_dir / "trial.json").write_text(
        json.dumps(
            [
                {"trial_name": "0", "start_time": "2026-03-11 02:59:33"},
                {"trial_name": "1", "start_time": "2026-03-11 03:03:37"},
                {"trial_name": "2", "start_time": "2026-03-11 03:05:29"},
            ]
        )
    )
    return trial_dir


@pytest.fixture
def single_trial_with_candidate_ranges(tmp_path: Path) -> Path:
    """단일 실행이지만 node summary 안에 여러 후보가 있는 결과 디렉토리."""
    trial = tmp_path / "9"
    trial.mkdir()

    with open(trial / "summary.csv", "w", newline="") as f:
        writer = csv.DictWriter(
            f,
            fieldnames=[
                "node_line_name",
                "node_type",
                "best_module_filename",
                "best_module_name",
                "best_module_params",
                "best_execution_time",
            ],
        )
        writer.writeheader()
        writer.writerow(
            {
                "node_line_name": "retrieve_node_line",
                "node_type": "lexical_retrieval",
                "best_module_filename": "0.parquet",
                "best_module_name": "BM25",
                "best_module_params": "{'top_k': 10}",
                "best_execution_time": "0.001",
            }
        )
        writer.writerow(
            {
                "node_line_name": "retrieve_node_line",
                "node_type": "semantic_retrieval",
                "best_module_filename": "0.parquet",
                "best_module_name": "VectorDB",
                "best_module_params": "{'top_k': 10, 'embedding_model': 'openai'}",
                "best_execution_time": "0.058",
            }
        )
        writer.writerow(
            {
                "node_line_name": "retrieve_node_line",
                "node_type": "hybrid_retrieval",
                "best_module_filename": "0.parquet",
                "best_module_name": "HybridRRF",
                "best_module_params": "{'top_k': 10, 'rrf_k': 60, 'weight': 4.0}",
                "best_execution_time": "0.118",
            }
        )

    (trial / "trial.json").write_text(
        json.dumps(
            {
                "trial_id": 9,
                "status": "completed",
                "duration_seconds": 10.0,
                "config": {},
                "metrics": {},
            }
        )
    )

    lexical_dir = trial / "retrieve_node_line" / "lexical_retrieval"
    lexical_dir.mkdir(parents=True)
    with open(lexical_dir / "summary.csv", "w", newline="") as f:
        writer = csv.DictWriter(
            f,
            fieldnames=["filename", "module_name", "module_params", "execution_time", "retrieval_f1", "is_best"],
        )
        writer.writeheader()
        writer.writerow(
            {
                "filename": "0.parquet",
                "module_name": "BM25",
                "module_params": "{'top_k': 10}",
                "execution_time": "0.001",
                "retrieval_f1": "0.18",
                "is_best": "True",
            }
        )

    semantic_dir = trial / "retrieve_node_line" / "semantic_retrieval"
    semantic_dir.mkdir(parents=True)
    with open(semantic_dir / "summary.csv", "w", newline="") as f:
        writer = csv.DictWriter(
            f,
            fieldnames=["filename", "module_name", "module_params", "execution_time", "retrieval_f1", "is_best"],
        )
        writer.writeheader()
        writer.writerow(
            {
                "filename": "0.parquet",
                "module_name": "VectorDB",
                "module_params": "{'top_k': 10, 'embedding_model': 'openai'}",
                "execution_time": "0.058",
                "retrieval_f1": "0.15",
                "is_best": "True",
            }
        )

    hybrid_dir = trial / "retrieve_node_line" / "hybrid_retrieval"
    hybrid_dir.mkdir(parents=True)
    with open(hybrid_dir / "summary.csv", "w", newline="") as f:
        writer = csv.DictWriter(
            f,
            fieldnames=["filename", "module_name", "module_params", "execution_time", "retrieval_f1", "is_best"],
        )
        writer.writeheader()
        writer.writerow(
            {
                "filename": "0.parquet",
                "module_name": "HybridRRF",
                "module_params": "{'top_k': 10, 'rrf_k': 60, 'weight': 4.0}",
                "execution_time": "0.118",
                "retrieval_f1": "0.18",
                "is_best": "True",
            }
        )

    reranker_dir = trial / "post_retrieve_node_line" / "passage_reranker"
    reranker_dir.mkdir(parents=True)
    with open(reranker_dir / "summary.csv", "w", newline="") as f:
        writer = csv.DictWriter(
            f,
            fieldnames=[
                "filename",
                "module_name",
                "module_params",
                "execution_time",
                "passage_reranker_retrieval_f1",
                "is_best",
            ],
        )
        writer.writeheader()
        writer.writerow(
            {
                "filename": "0.parquet",
                "module_name": "KoReranker",
                "module_params": "{'top_k': 10}",
                "execution_time": "1.2",
                "passage_reranker_retrieval_f1": "0.18",
                "is_best": "True",
            }
        )
        writer.writerow(
            {
                "filename": "1.parquet",
                "module_name": "PassReranker",
                "module_params": "{'top_k': 10}",
                "execution_time": "0.001",
                "passage_reranker_retrieval_f1": "0.18",
                "is_best": "False",
            }
        )

    return tmp_path


class TestParseOptimizationResult:
    """Task 2: parse_optimization_result 단위 테스트."""

    def test_returns_optimization_result(self, adapter: AutoRAGAdapter, trial_dir: Path) -> None:
        """OptimizationResult 타입을 반환한다."""
        result = adapter.parse_optimization_result(str(trial_dir))
        assert isinstance(result, OptimizationResult)

    def test_best_config_populated(self, adapter: AutoRAGAdapter, trial_dir: Path) -> None:
        """best_config이 채워진다."""
        result = adapter.parse_optimization_result(str(trial_dir))
        assert isinstance(result.best_config, dict)
        assert len(result.best_config) > 0
        assert "node_lines" in result.best_config

    def test_best_config_normalizes_autorag_names(self, adapter: AutoRAGAdapter, trial_dir: Path) -> None:
        """AutoRAG class/node 이름이 내부 표준 이름으로 정규화된다."""
        result = adapter.parse_optimization_result(str(trial_dir))
        node_lines = result.best_config["node_lines"]
        retrieval_node = next(node for line in node_lines for node in line["nodes"] if node["node_type"] == "retrieval")
        assert retrieval_node["modules"][0]["module_type"] == "bm25"

    def test_trials_populated(self, adapter: AutoRAGAdapter, trial_dir: Path) -> None:
        """trials 리스트가 채워진다."""
        result = adapter.parse_optimization_result(str(trial_dir))
        assert len(result.trials) == 1
        assert isinstance(result.trials[0], TrialResult)

    def test_metrics_extracted_from_node_summaries(self, adapter: AutoRAGAdapter, trial_dir: Path) -> None:
        """노드별 summary.csv에서 메트릭이 추출된다."""
        result = adapter.parse_optimization_result(str(trial_dir))
        assert result.trials[0].metrics["retrieval_f1"] == pytest.approx(0.82)
        assert result.trials[0].metrics["bleu"] == pytest.approx(33.8)

    def test_candidate_comparisons_extracted_from_node_summaries(
        self, adapter: AutoRAGAdapter, trial_dir: Path
    ) -> None:
        """후보 비교 결과가 node summary.csv에서 생성된다."""
        result = adapter.parse_optimization_result(str(trial_dir))
        assert len(result.candidate_comparisons) == 2
        retrieval_candidate = next(
            candidate for candidate in result.candidate_comparisons if candidate.node_type == "retrieval"
        )
        assert retrieval_candidate.module_type == "bm25"
        assert retrieval_candidate.metric_scores["retrieval_f1"] == pytest.approx(0.82)

    def test_total_trials_matches(self, adapter: AutoRAGAdapter, trial_dir: Path) -> None:
        """total_trials == len(trials)."""
        result = adapter.parse_optimization_result(str(trial_dir))
        assert result.total_trials == len(result.trials)

    def test_total_trials_matches_displayable_trials_when_root_registry_is_larger(
        self,
        adapter: AutoRAGAdapter,
        trial_dir_with_root_registry: Path,
    ) -> None:
        """루트 trial.json이 더 크더라도 total_trials는 실제 표시 가능한 trial 수와 맞춘다."""
        result = adapter.parse_optimization_result(str(trial_dir_with_root_registry))
        assert len(result.trials) == 1
        assert result.total_trials == 1

    def test_single_trial_improvement_uses_candidate_ranges(
        self,
        adapter: AutoRAGAdapter,
        single_trial_with_candidate_ranges: Path,
    ) -> None:
        """숫자 폴더가 하나여도 node summary 후보 비교가 있으면 개선율이 계산된다."""
        result = adapter.parse_optimization_result(str(single_trial_with_candidate_ranges))
        assert result.total_trials == 1
        assert result.improvement_rate == pytest.approx(10.0)
        reranker_candidates = [c for c in result.candidate_comparisons if c.node_type == "passage_reranker"]
        assert len(reranker_candidates) == 2
        assert any(candidate.is_selected for candidate in reranker_candidates)

    def test_weak_points_extracted(self, adapter: AutoRAGAdapter, trial_dir: Path) -> None:
        """임계값 미만 메트릭이 weak_points에 포함된다.

        Note: bleu=33.8은 임계값(0.7) 이상이므로 WeakPoint가 아님.
              retrieval_f1=0.82도 0.7 이상. 기존 정규화 로직 제거 후 WeakPoint 0건이 정상.
              임계값 미만 메트릭으로 테스트하려면 fixture 별도 구성 필요.
        """
        # 기본 fixture의 메트릭(bleu=33.8, retrieval_f1=0.82)은 모두 임계값(0.7) 이상
        result = adapter.parse_optimization_result(str(trial_dir))
        for wp in result.weak_points:
            assert isinstance(wp, WeakPoint)
            assert wp.current_score < 0.7

    def test_weak_points_extracted_with_low_scores(self, adapter: AutoRAGAdapter, tmp_path: Path) -> None:
        """임계값 미만 메트릭이 있으면 WeakPoint에 포함된다."""
        trial = tmp_path / "0"
        trial.mkdir()

        with open(trial / "summary.csv", "w", newline="") as f:
            writer = csv.DictWriter(
                f,
                fieldnames=[
                    "node_line_name",
                    "node_type",
                    "best_module_filename",
                    "best_module_name",
                    "best_module_params",
                    "best_execution_time",
                ],
            )
            writer.writeheader()
            writer.writerow(
                {
                    "node_line_name": "post_retrieve_node_line",
                    "node_type": "generator",
                    "best_module_filename": "0.parquet",
                    "best_module_name": "LlamaIndexLLM",
                    "best_module_params": "{'llm': 'openai'}",
                    "best_execution_time": "0.5",
                }
            )

        generator_dir = trial / "post_retrieve_node_line" / "generator"
        generator_dir.mkdir(parents=True)
        with open(generator_dir / "summary.csv", "w", newline="") as f:
            writer = csv.DictWriter(
                f,
                fieldnames=["filename", "module_name", "module_params", "execution_time", "bleu", "is_best"],
            )
            writer.writeheader()
            writer.writerow(
                {
                    "filename": "0.parquet",
                    "module_name": "LlamaIndexLLM",
                    "module_params": "{'llm': 'openai'}",
                    "execution_time": "0.5",
                    "bleu": "0.35",
                    "is_best": "True",
                }
            )

        result = adapter.parse_optimization_result(str(tmp_path))
        assert len(result.weak_points) > 0
        for wp in result.weak_points:
            assert isinstance(wp, WeakPoint)
            assert wp.current_score < 0.7
            assert wp.area == wp.metric_name  # area는 메트릭 이름 자체

    def test_empty_dir_raises_error(self, adapter: AutoRAGAdapter, tmp_path: Path) -> None:
        """빈 디렉토리 -> OptimizationError."""
        empty = tmp_path / "empty"
        empty.mkdir()
        with pytest.raises(OptimizationError):
            adapter.parse_optimization_result(str(empty))

    def test_missing_summary_csv_raises_error(self, adapter: AutoRAGAdapter, tmp_path: Path) -> None:
        """summary.csv 없으면 OptimizationError."""
        trial = tmp_path / "0"
        trial.mkdir()
        (trial / "trial.json").write_text(json.dumps({"trial_id": 0, "status": "completed", "metrics": {}}))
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
        with (
            patch.object(
                adapter,
                "_download_and_prepare_data",
                return_value=("/tmp/qa.parquet", "/tmp/corpus.parquet"),
            ),
            patch.object(adapter, "parse_optimization_result") as mock_parse,
        ):
            mock_parse.return_value = MagicMock(spec=OptimizationResult)
            adapter.run_optimization(valid_config)

        mock_run.assert_called_once()
        cmd = mock_run.call_args[0][0]
        # 'autorag' 스크립트가 아니라 토큰 등록 래퍼를 같은 인터프리터로 실행한다
        # (core/autorag_cli.py — CLI 프로세스에도 gpt-5.6 등록이 적용되어야 한다)
        assert cmd[0] == sys.executable
        assert cmd[1:3] == ["-m", "core.autorag_cli"]
        assert "evaluate" in cmd
        assert "--config" in cmd
        # 래퍼 모듈을 찾도록 PYTHONPATH에 리포 루트가 실린다
        env = mock_run.call_args.kwargs.get("env") or {}
        assert "PYTHONPATH" in env

    @patch("core.adapters.autorag_adapter.subprocess.run")
    def test_returns_optimization_result(
        self,
        mock_run: MagicMock,
        adapter: AutoRAGAdapter,
        valid_config: OptimizationYAMLConfig,
    ) -> None:
        """OptimizationResult를 반환한다."""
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
        with (
            patch.object(
                adapter,
                "_download_and_prepare_data",
                return_value=("/tmp/qa.parquet", "/tmp/corpus.parquet"),
            ),
            patch.object(adapter, "parse_optimization_result") as mock_parse,
        ):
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
        mock_run.return_value = MagicMock(returncode=1, stdout="", stderr=b"Error: config validation failed")
        with (
            patch.object(
                adapter,
                "_download_and_prepare_data",
                return_value=("/tmp/qa.parquet", "/tmp/corpus.parquet"),
            ),
            pytest.raises(OptimizationError),
        ):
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
        with (
            patch.object(
                adapter,
                "_download_and_prepare_data",
                return_value=("/tmp/qa.parquet", "/tmp/corpus.parquet"),
            ),
            pytest.raises(OptimizationError) as exc_info,
        ):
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
        with (
            patch.object(
                adapter,
                "_download_and_prepare_data",
                return_value=("/tmp/qa.parquet", "/tmp/corpus.parquet"),
            ),
            pytest.raises(OptimizationError) as exc_info,
        ):
            adapter.run_optimization(valid_config)
        assert "NOT_INSTALLED" in exc_info.value.error_code


# ==============================================================================
# Hotfix: OOM Kill regression — capture_output=True 사용 금지 검증
# ==============================================================================


class TestSubprocessNoCapture:
    """Hotfix regression: subprocess.run에서 capture_output=True를 사용하지 않는지 검증."""

    @patch("core.adapters.autorag_adapter.subprocess.run")
    def test_no_capture_output_in_subprocess_call(
        self,
        mock_run: MagicMock,
        adapter: AutoRAGAdapter,
        valid_config: OptimizationYAMLConfig,
    ) -> None:
        """subprocess.run 호출 시 capture_output 키워드가 사용되지 않아야 한다."""
        mock_run.return_value = MagicMock(returncode=0)
        with (
            patch.object(
                adapter,
                "_download_and_prepare_data",
                return_value=("/tmp/qa.parquet", "/tmp/corpus.parquet"),
            ),
            patch.object(adapter, "parse_optimization_result") as mock_parse,
        ):
            mock_parse.return_value = MagicMock(spec=OptimizationResult)
            adapter.run_optimization(valid_config)

        call_kwargs = mock_run.call_args[1]
        assert "capture_output" not in call_kwargs, "capture_output=True는 OOM을 유발하므로 사용 금지"

    @patch("core.adapters.autorag_adapter.subprocess.run")
    def test_stdout_is_not_held_in_memory(
        self,
        mock_run: MagicMock,
        adapter: AutoRAGAdapter,
        valid_config: OptimizationYAMLConfig,
    ) -> None:
        """stdout은 메모리(PIPE)가 아니라 파일로 받는다 — 실패 원인(AutoRAG 로거)이 stdout에 찍히므로 버리지는 않는다."""
        mock_run.return_value = MagicMock(returncode=0)
        with (
            patch.object(
                adapter,
                "_download_and_prepare_data",
                return_value=("/tmp/qa.parquet", "/tmp/corpus.parquet"),
            ),
            patch.object(adapter, "parse_optimization_result") as mock_parse,
        ):
            mock_parse.return_value = MagicMock(spec=OptimizationResult)
            adapter.run_optimization(valid_config)

        call_kwargs = mock_run.call_args[1]
        assert call_kwargs.get("stdout") != subprocess.PIPE
        assert hasattr(call_kwargs.get("stdout"), "write"), "stdout은 임시 파일로 받는다"

    @patch("core.adapters.autorag_adapter.subprocess.run")
    def test_stderr_redirected_to_file(
        self,
        mock_run: MagicMock,
        adapter: AutoRAGAdapter,
        valid_config: OptimizationYAMLConfig,
    ) -> None:
        """stderr가 파일 객체로 리다이렉트되어야 한다."""
        mock_run.return_value = MagicMock(returncode=0)
        with (
            patch.object(
                adapter,
                "_download_and_prepare_data",
                return_value=("/tmp/qa.parquet", "/tmp/corpus.parquet"),
            ),
            patch.object(adapter, "parse_optimization_result") as mock_parse,
        ):
            mock_parse.return_value = MagicMock(spec=OptimizationResult)
            adapter.run_optimization(valid_config)

        call_kwargs = mock_run.call_args[1]
        stderr_val = call_kwargs.get("stderr")
        # stderr는 파일 객체여야 함 (DEVNULL이나 PIPE가 아님)
        assert stderr_val is not None
        assert stderr_val != subprocess.DEVNULL
        assert stderr_val != subprocess.PIPE

    @patch("core.adapters.autorag_adapter.subprocess.run")
    def test_nonzero_returncode_reads_stderr_from_file(
        self,
        mock_run: MagicMock,
        adapter: AutoRAGAdapter,
        valid_config: OptimizationYAMLConfig,
    ) -> None:
        """returncode != 0일 때 stderr 내용이 에러 메시지에 포함되어야 한다."""

        def write_stderr_and_fail(*args, **kwargs):
            """Mock이 stderr 파일에 에러를 쓰고 실패 코드를 반환."""
            stderr_f = kwargs.get("stderr")
            if stderr_f and hasattr(stderr_f, "write"):
                stderr_f.write("CUDA OOM error details here")
            return MagicMock(returncode=1)

        mock_run.side_effect = write_stderr_and_fail
        with (
            patch.object(
                adapter,
                "_download_and_prepare_data",
                return_value=("/tmp/qa.parquet", "/tmp/corpus.parquet"),
            ),
            pytest.raises(OptimizationError) as exc_info,
        ):
            adapter.run_optimization(valid_config)

        # 에러 메시지에 stderr 내용이 포함되어야 함
        assert "CUDA OOM error details here" in str(exc_info.value)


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
        mock_run.return_value = MagicMock(returncode=1, stdout="", stderr=b"Error")
        with pytest.raises(OptimizationError):
            adapter.extract_best_config("/nonexistent", "/tmp/out.yaml")
