"""M3-R1 인수 테스트 -- 실행 계약/유효성 검증 재정렬.

목표:
    - 잘못된 조합이 AutoRAG 실행 전에 차단되는지 검증
    - generator/prompt_maker, hybrid, reranker 의존성 계약을 검증

검증 메모:
    이번 파일은 실행 계약 위반이 API 단계에서 400으로 차단되는지 계속 고정한다.

Mock 규칙:
    - 외부 서비스만 Mock: AutoRAGAdapter, StorageAdapter, Celery task
    - 내부 로직은 실제 M3Service 사용
"""

from __future__ import annotations

from unittest.mock import MagicMock, create_autospec, patch

import pytest
from fastapi.testclient import TestClient

from app.main import app
from core.adapters.autorag_adapter import AutoRAGAdapter
from core.adapters.storage_adapter import StorageAdapter
from modules.m3.analyzer import M3Analyzer
from modules.m3.service import M3Service


@pytest.fixture
def real_m3_service() -> M3Service:
    """외부 의존성만 Mock한 실제 M3Service."""
    mock_autorag = create_autospec(AutoRAGAdapter, instance=True)
    mock_storage = create_autospec(StorageAdapter, instance=True)
    mock_storage.default_bucket = "tips-arf2"
    analyzer = M3Analyzer(threshold=0.7)
    return M3Service(
        autorag_adapter=mock_autorag,
        storage_adapter=mock_storage,
        analyzer=analyzer,
    )


@pytest.fixture
def mock_run_optimization() -> MagicMock:
    """Celery delay 호출 mock."""
    task = MagicMock()
    task.delay.return_value = MagicMock(id="celery-task-123")
    return task


@pytest.fixture
def client(real_m3_service: M3Service, mock_run_optimization: MagicMock) -> TestClient:
    """실제 M3Service 검증 로직을 통과시키는 TestClient."""
    with (
        patch("app.api.v1.m3.get_m3_service", return_value=real_m3_service),
        patch("app.api.v1.m3.run_optimization", mock_run_optimization),
    ):
        yield TestClient(app)


def _payload(nodes: list[dict], metrics: list[str] | None = None) -> dict:
    """최적화 시작 요청 payload 헬퍼."""
    return {
        "config": {
            "nodes": nodes,
            "metrics": metrics or ["faithfulness"],
            "project_dir": "/tmp/test-project",
            "qa_data_path": "s3://bucket/qa.parquet",
            "corpus_data_path": "s3://bucket/corpus.parquet",
        },
        "evaluation_run_id": None,
        "experiment_id": "exp-123",
        "objective_metrics": [],
    }


@pytest.mark.acceptance
class TestM3R1ExecutionContractValidation:
    """M3-R1 AC-2~AC-6: 실행 전 조합 차단."""

    def test_rejects_generator_without_prompt_maker(self, client: TestClient, mock_run_optimization: MagicMock):
        """generator만 선택되면 실행 전에 차단해야 한다."""
        response = client.post(
            "/api/v1/m3/optimization/start",
            json=_payload(
                nodes=[
                    {
                        "node_type": "retrieval",
                        "modules": [{"module_type": "bm25", "parameters": {"top_k": 10}}],
                    },
                    {
                        "node_type": "generator",
                        "modules": [{"module_type": "openai_llm", "parameters": {"llm": "gpt-4o-mini"}}],
                    },
                ],
                metrics=["faithfulness"],
            ),
        )

        assert response.status_code == 400
        body = response.json()
        assert body["error"]["code"] == "MISSING_UPSTREAM_NODE"
        assert "prompt_maker" in body["error"]["message"]
        mock_run_optimization.delay.assert_not_called()

    def test_rejects_empty_prompt_maker_selection_even_if_node_exists(
        self,
        client: TestClient,
        mock_run_optimization: MagicMock,
    ):
        """prompt_maker 노드가 있어도 modules가 비어 있으면 계약을 만족한 것으로 보면 안 된다."""
        response = client.post(
            "/api/v1/m3/optimization/start",
            json=_payload(
                nodes=[
                    {
                        "node_type": "retrieval",
                        "modules": [{"module_type": "bm25", "parameters": {"top_k": 10}}],
                    },
                    {
                        "node_type": "prompt_maker",
                        "modules": [],
                    },
                    {
                        "node_type": "generator",
                        "modules": [{"module_type": "openai_llm", "parameters": {"llm": "gpt-4o-mini"}}],
                    },
                ],
                metrics=["faithfulness"],
            ),
        )

        assert response.status_code == 400
        body = response.json()
        assert body["error"]["code"] == "EMPTY_NODE_SELECTION"
        assert "prompt_maker" in body["error"]["message"]
        assert body["error"]["details"]["violations"][0]["error_code"] == "EMPTY_NODE_SELECTION"
        mock_run_optimization.delay.assert_not_called()

    def test_rejects_hybrid_without_bm25_and_vectordb(
        self,
        client: TestClient,
        mock_run_optimization: MagicMock,
    ):
        """hybrid_rrf 단독 후보는 실행 전에 차단해야 한다."""
        response = client.post(
            "/api/v1/m3/optimization/start",
            json=_payload(
                nodes=[
                    {
                        "node_type": "retrieval",
                        "modules": [{"module_type": "hybrid_rrf", "parameters": {"rrf_k": 60}}],
                    }
                ],
            ),
        )

        assert response.status_code == 400
        body = response.json()
        assert body["error"]["code"] == "INVALID_PIPELINE_COMBINATION"
        assert "bm25" in body["error"]["message"]
        assert "vectordb" in body["error"]["message"]
        mock_run_optimization.delay.assert_not_called()

    def test_rejects_reranker_with_unsupported_retrieval(
        self,
        client: TestClient,
        mock_run_optimization: MagicMock,
    ):
        """reranker가 bm25 단독 retrieval과 결합되면 실행 전에 차단해야 한다."""
        response = client.post(
            "/api/v1/m3/optimization/start",
            json=_payload(
                nodes=[
                    {
                        "node_type": "retrieval",
                        "modules": [{"module_type": "bm25", "parameters": {"top_k": 10}}],
                    },
                    {
                        "node_type": "passage_reranker",
                        "modules": [{"module_type": "koreranker", "parameters": {"top_k": 10}}],
                    },
                ],
            ),
        )

        assert response.status_code == 400
        body = response.json()
        assert body["error"]["code"] == "UNSUPPORTED_AUTORAG_COMBINATION"
        assert "passage_reranker" in body["error"]["message"]
        mock_run_optimization.delay.assert_not_called()

    def test_allows_prompt_maker_and_generator_when_contract_is_satisfied(
        self,
        client: TestClient,
        mock_run_optimization: MagicMock,
    ):
        """정상 계약 조합은 큐에 제출되어야 한다."""
        response = client.post(
            "/api/v1/m3/optimization/start",
            json=_payload(
                nodes=[
                    {
                        "node_type": "retrieval",
                        "modules": [{"module_type": "bm25", "parameters": {"top_k": 10}}],
                    },
                    {
                        "node_type": "prompt_maker",
                        "modules": [{"module_type": "fstring", "parameters": {}}],
                    },
                    {
                        "node_type": "generator",
                        "modules": [{"module_type": "openai_llm", "parameters": {"llm": "gpt-4o-mini"}}],
                    },
                ],
                metrics=["faithfulness"],
            ),
        )

        assert response.status_code == 202
        body = response.json()
        assert body["status"] == "success"
        assert body["data"]["task_id"] == "celery-task-123"
        mock_run_optimization.delay.assert_called_once()
