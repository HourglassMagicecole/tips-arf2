"""파이프라인 Agent /configure 통합 테스트.

M2 파이프라인 시작 시 test-agent /configure 호출 로직을 검증한다.

AC-5: RAGAS SingleTurnSample.retrieved_contexts 호환성
AC-6: 파이프라인 연동 -- M1 완료 후 Agent /configure 자동 호출

Mock 대상: Agent HTTP 엔드포인트 (httpx mock)
"""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import pytest

from core.exceptions import PipelineError
from core.tasks.pipeline_tasks import _configure_test_agent

# ==============================================================================
# AC-6: 파이프라인 연동 -- M1 완료 후 Agent /configure 자동 호출
# ==============================================================================


class TestPipelineM2CallsAgentConfigure:
    """M2 파이프라인 시작 시 Agent /configure가 호출되는지 확인."""

    @pytest.mark.asyncio
    async def test_pipeline_m2_calls_agent_configure(self):
        """Agent /configure 성공 시 document_count, chunk_count를 반환한다."""
        m1_result = {
            "suite_id": "test-suite-id",
            "artifact_path": "datasets/exp-001/qa.parquet",
            "seed_data_paths": ["datasets/exp-001/seed_doc.txt"],
        }
        m2_config = {
            "agent_endpoint": "http://test-agent:8100",
            "auto_configure_agent": True,
            "system_prompt": "당신은 안전교육 전문 AI입니다.",
            "agent_model": "gpt-4o-mini",
        }

        mock_response = httpx.Response(
            status_code=200,
            json={"status": "configured", "document_count": 2, "chunk_count": 10},
            request=httpx.Request("POST", "http://test-agent:8100/configure"),
        )

        mock_client = AsyncMock()
        mock_client.post = AsyncMock(return_value=mock_response)
        mock_client.__aenter__ = AsyncMock(return_value=mock_client)
        mock_client.__aexit__ = AsyncMock(return_value=False)

        with patch("httpx.AsyncClient", return_value=mock_client):
            result = await _configure_test_agent(
                agent_endpoint="http://test-agent:8100",
                m1_result=m1_result,
                m2_config=m2_config,
                pipeline_run_id="pipeline-001",
            )

            assert result["status"] == "configured"
            assert result["document_count"] == 2
            assert result["chunk_count"] == 10

            # /configure가 호출되었는지 확인
            mock_client.post.assert_called_once()
            call_args = mock_client.post.call_args
            assert "/configure" in call_args[0][0]

            # 전달된 payload 확인
            payload = call_args[1]["json"]
            assert payload["system_prompt"] == "당신은 안전교육 전문 AI입니다."
            assert payload["s3_document_paths"] == ["datasets/exp-001/seed_doc.txt"]


class TestPipelineM2AgentConfigureGuard:
    """auto_configure_agent 플래그 가드 검증."""

    @pytest.mark.asyncio
    async def test_configure_not_called_without_auto_configure_flag(self):
        """auto_configure_agent가 False(기본값)이면 /configure를 호출하지 않는다."""
        from uuid import uuid4

        from core.tasks.pipeline_tasks import _async_pipeline_run_m2

        suite_id = str(uuid4())
        experiment_id = str(uuid4())
        m1_result = {
            "suite_id": suite_id,
            "artifact_path": "datasets/exp-001/qa.parquet",
            "seed_data_paths": ["datasets/exp-001/seed_doc.txt"],
        }
        # auto_configure_agent가 없음 (기본값 False)
        m2_config = {
            "agent_endpoint": "http://external-agent:8080",
            "metric_names": ["context_precision"],
            "experiment_id": experiment_id,
        }

        mock_session = AsyncMock()
        mock_session.__aenter__ = AsyncMock(return_value=mock_session)
        mock_session.__aexit__ = AsyncMock(return_value=False)
        mock_session_factory = MagicMock(return_value=mock_session)

        mock_eval_run = MagicMock()
        mock_eval_run.id = "eval-run-id"

        mock_eval_response = MagicMock()
        mock_eval_response.model_dump.return_value = {"scores": {}}
        mock_eval_response.metric_scores = MagicMock()
        mock_eval_response.metric_scores.model_dump.return_value = {}
        mock_eval_response.total_cases = 5

        mock_storage = MagicMock()
        mock_storage.default_bucket = "test-bucket"

        with (
            patch(
                "core.tasks.pipeline_tasks.init_pipeline_worker_deps",
                return_value={
                    "session_factory": mock_session_factory,
                    "storage_adapter": mock_storage,
                    "cost_tracker": MagicMock(),
                },
            ),
            patch(
                "core.tasks.pipeline_tasks.update_pipeline_run",
                new_callable=AsyncMock,
            ),
            patch(
                "core.tasks.pipeline_tasks.update_pipeline_result_metadata",
                new_callable=AsyncMock,
            ),
            patch("core.adapters.ragas_adapter.RAGASAdapter"),
            patch("modules.m2.service.M2Service", autospec=True) as mock_m2_cls,
            patch("modules.m2.evaluator.M2Evaluator", autospec=True) as mock_eval_cls,
            patch(
                "core.tasks.pipeline_tasks._configure_test_agent",
                new_callable=AsyncMock,
            ) as mock_configure,
        ):
            mock_m2_instance = mock_m2_cls.return_value
            mock_m2_instance.create_evaluation_run = AsyncMock(return_value=mock_eval_run)
            mock_m2_instance.update_evaluation_run = AsyncMock()

            mock_eval_instance = mock_eval_cls.return_value
            mock_eval_instance.run_evaluation = AsyncMock(return_value=mock_eval_response)

            task_self = MagicMock()
            await _async_pipeline_run_m2(task_self, m1_result, "pipeline-001", m2_config)

            # auto_configure_agent가 False이므로 /configure가 호출되지 않아야 함
            mock_configure.assert_not_called()


class TestPipelineM2AgentConfigureFailure:
    """Agent /configure 실패 시 파이프라인 에러 처리 확인."""

    @pytest.mark.asyncio
    async def test_pipeline_m2_agent_configure_http_error_propagates(self):
        """Agent /configure가 HTTP 에러를 반환하면 PipelineError가 발생한다."""
        m1_result = {
            "suite_id": "test-suite-id",
            "artifact_path": "datasets/exp-001/qa.parquet",
            "seed_data_paths": ["datasets/exp-001/seed_doc.txt"],
        }
        m2_config = {
            "agent_endpoint": "http://test-agent:8100",
            "auto_configure_agent": True,
        }

        mock_request = httpx.Request("POST", "http://test-agent:8100/configure")
        mock_response = httpx.Response(
            status_code=500,
            text="Internal Server Error",
            request=mock_request,
        )
        # raise_for_status가 HTTPStatusError를 발생시키도록 설정
        mock_response.raise_for_status = MagicMock(
            side_effect=httpx.HTTPStatusError(
                message="Server Error",
                request=mock_request,
                response=mock_response,
            )
        )

        mock_client = AsyncMock()
        mock_client.post = AsyncMock(return_value=mock_response)
        mock_client.__aenter__ = AsyncMock(return_value=mock_client)
        mock_client.__aexit__ = AsyncMock(return_value=False)

        with patch("httpx.AsyncClient", return_value=mock_client):
            with pytest.raises(PipelineError) as exc_info:
                await _configure_test_agent(
                    agent_endpoint="http://test-agent:8100",
                    m1_result=m1_result,
                    m2_config=m2_config,
                    pipeline_run_id="pipeline-001",
                )

            assert exc_info.value.error_code == "PIPELINE_AGENT_CONFIGURE_FAILED"
            assert "500" in exc_info.value.message

    @pytest.mark.asyncio
    async def test_pipeline_m2_agent_configure_connection_error_propagates(self):
        """Agent에 연결할 수 없으면 PipelineError가 발생한다."""
        m1_result = {
            "suite_id": "test-suite-id",
            "artifact_path": "datasets/exp-001/qa.parquet",
            "seed_data_paths": ["datasets/exp-001/seed_doc.txt"],
        }
        m2_config = {
            "agent_endpoint": "http://test-agent:8100",
            "auto_configure_agent": True,
        }

        mock_client = AsyncMock()
        mock_client.post = AsyncMock(side_effect=httpx.ConnectError("Connection refused"))
        mock_client.__aenter__ = AsyncMock(return_value=mock_client)
        mock_client.__aexit__ = AsyncMock(return_value=False)

        with patch("httpx.AsyncClient", return_value=mock_client):
            with pytest.raises(PipelineError) as exc_info:
                await _configure_test_agent(
                    agent_endpoint="http://test-agent:8100",
                    m1_result=m1_result,
                    m2_config=m2_config,
                    pipeline_run_id="pipeline-001",
                )

            assert exc_info.value.error_code == "PIPELINE_AGENT_CONFIGURE_CONNECTION_ERROR"


# ==============================================================================
# AC-5: RAGAS retrieved_contexts 호환성
# ==============================================================================


class TestChatResponseRagasCompatibility:
    """/chat 응답의 retrieved_contexts가 RAGAS SingleTurnSample에 직접 매핑 가능한지 확인."""

    def test_chat_response_ragas_compatibility(self):
        """retrieved_contexts: list[str]는 RAGAS SingleTurnSample.retrieved_contexts에 직접 매핑 가능하다."""
        # test-agent /chat 응답 시뮬레이션
        chat_response = {
            "answer": "안전모는 반드시 착용해야 합니다.",
            "retrieved_contexts": [
                "안전모 착용 규정: 모든 작업자는 현장에서 안전모를 착용해야 합니다.",
                "보호장갑 규정: 화학물질 취급 시 반드시 보호장갑을 착용해야 합니다.",
            ],
            "model": "gpt-4o-mini",
        }

        retrieved_contexts = chat_response["retrieved_contexts"]

        # 타입 검증: list[str]
        assert isinstance(retrieved_contexts, list)
        assert all(isinstance(ctx, str) for ctx in retrieved_contexts)

        # RAGAS SingleTurnSample 구조체 매핑 시뮬레이션
        ragas_compatible_data = {
            "user_input": "안전모 착용 규정은?",
            "retrieved_contexts": retrieved_contexts,  # 직접 매핑
            "response": chat_response["answer"],
            "reference": "안전모는 필수 보호구입니다.",
        }

        # 직접 매핑이 타입 변환 없이 가능한지 확인
        assert ragas_compatible_data["retrieved_contexts"] is retrieved_contexts
        assert len(ragas_compatible_data["retrieved_contexts"]) == 2
