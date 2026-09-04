"""test-agent 엔드포인트 단위 테스트.

OpenAI API는 Mock 처리. ChromaDB는 임베디드 모드 실제 사용.
"""

from __future__ import annotations

CONFIGURE_PAYLOAD = {
    "system_prompt": "당신은 안전교육 전문 AI입니다.",
    "s3_document_paths": ["datasets/test-exp/seed_documents/"],
    "model": "gpt-4o-mini",
    "embedding_model": "text-embedding-3-small",
    "chunk_size": 500,
    "chunk_overlap": 50,
}


class TestHealthEndpoint:
    """GET /health 엔드포인트 테스트."""

    def test_health_returns_200(self, client):
        """AC-4: /health -> 200, {"status": "healthy"}."""
        response = client.get("/health")
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "healthy"


class TestChatBeforeConfigure:
    """설정 전 /chat 호출 테스트."""

    def test_chat_before_configure_returns_400(self, client):
        """/configure 없이 /chat -> 400."""
        response = client.post("/chat", json={"query": "안전모 착용 규정은?"})
        assert response.status_code == 400
        assert "설정되지 않았습니다" in response.json()["detail"]


class TestConfigureEndpoint:
    """/configure 엔드포인트 테스트."""

    def test_configure_success(self, client):
        """AC-1: /configure -> 200, ConfigureResponse 형식."""
        response = client.post("/configure", json=CONFIGURE_PAYLOAD)
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "configured"
        assert isinstance(data["document_count"], int)
        assert isinstance(data["chunk_count"], int)
        assert data["document_count"] >= 0
        assert data["chunk_count"] >= 0


class TestChatAfterConfigure:
    """/configure 후 /chat 호출 테스트."""

    def test_chat_after_configure_returns_response(self, client):
        """AC-2: /configure 후 /chat -> 200, ChatResponse 형식."""
        # 먼저 configure
        client.post("/configure", json=CONFIGURE_PAYLOAD)

        # chat 호출
        response = client.post("/chat", json={"query": "안전모 착용 규정은?"})
        assert response.status_code == 200
        data = response.json()
        assert "answer" in data
        assert "retrieved_contexts" in data
        assert "model" in data
        assert data["model"] == "gpt-4o-mini"

    def test_retrieved_contexts_is_list_of_strings(self, client):
        """AC-5: retrieved_contexts가 list[str] 타입이며 RAGAS 매핑 가능."""
        client.post("/configure", json=CONFIGURE_PAYLOAD)

        response = client.post("/chat", json={"query": "보호장갑 규정은?"})
        assert response.status_code == 200
        data = response.json()

        contexts = data["retrieved_contexts"]
        assert isinstance(contexts, list)
        for ctx in contexts:
            assert isinstance(ctx, str)


class TestStatusEndpoint:
    """GET /status 엔드포인트 테스트."""

    def test_status_before_configure(self, client):
        """/configure 전 /status -> 200, configured=False, document_count=0, chunk_count=0."""
        response = client.get("/status")
        assert response.status_code == 200
        data = response.json()
        assert data["configured"] is False
        assert data["document_count"] == 0
        assert data["chunk_count"] == 0
        assert data["system_prompt"] == ""
        assert data["model"] == "gpt-4o-mini"
        assert data["embedding_model"] == "text-embedding-3-small"
        assert data["top_k"] == 5  # settings.top_k 기본값

    def test_status_after_configure(self, client):
        """/configure 후 /status -> 200, configured=True, document_count>0, chunk_count>0."""
        client.post("/configure", json=CONFIGURE_PAYLOAD)

        response = client.get("/status")
        assert response.status_code == 200
        data = response.json()
        assert data["configured"] is True
        assert data["document_count"] > 0
        assert data["chunk_count"] > 0
        assert data["system_prompt"] == CONFIGURE_PAYLOAD["system_prompt"]
        assert data["model"] == CONFIGURE_PAYLOAD["model"]
        assert data["embedding_model"] == CONFIGURE_PAYLOAD["embedding_model"]

    def test_status_after_reconfigure(self, client):
        """/configure -> 재 /configure 후 /status -> 새 설정 반영 확인."""
        client.post("/configure", json=CONFIGURE_PAYLOAD)

        new_payload = {
            **CONFIGURE_PAYLOAD,
            "system_prompt": "당신은 환경안전 전문 AI입니다.",
        }
        client.post("/configure", json=new_payload)

        response = client.get("/status")
        assert response.status_code == 200
        data = response.json()
        assert data["configured"] is True
        assert data["system_prompt"] == "당신은 환경안전 전문 AI입니다."
        assert data["document_count"] > 0
        assert data["chunk_count"] > 0


class TestStatusAfterResetModelDefaults:
    """reset() 후 모델 기본값 복원 검증."""

    def test_status_after_reconfigure_restores_model_defaults_during_reset(self, client):
        """이슈 4: 다른 모델로 configure 후, 재 configure 시 reset()이 모델을 기본값으로 복원하는지 확인.

        configure() 내부에서 reset()을 호출하므로, 다른 모델명으로 configure 후
        기본 모델로 재 configure 하면 올바르게 전환되는지 검증.
        """
        # 1. 다른 모델명으로 configure
        custom_payload = {
            **CONFIGURE_PAYLOAD,
            "model": "gpt-4o",
            "embedding_model": "text-embedding-ada-002",
        }
        client.post("/configure", json=custom_payload)

        status1 = client.get("/status").json()
        assert status1["model"] == "gpt-4o"
        assert status1["embedding_model"] == "text-embedding-ada-002"

        # 2. 기본 모델로 재 configure — reset()이 모델을 기본값으로 복원 후 새 값 적용
        client.post("/configure", json=CONFIGURE_PAYLOAD)

        status2 = client.get("/status").json()
        assert status2["model"] == "gpt-4o-mini"
        assert status2["embedding_model"] == "text-embedding-3-small"


class TestReconfigure:
    """/configure 재호출 시 완전 초기화 테스트."""

    def test_reconfigure_resets_state(self, client):
        """AC-3: 두 번 /configure -> 이전 데이터 삭제 확인."""
        # 첫 번째 설정
        resp1 = client.post("/configure", json=CONFIGURE_PAYLOAD)
        assert resp1.status_code == 200

        # 두 번째 설정 (다른 system_prompt)
        new_payload = {
            **CONFIGURE_PAYLOAD,
            "system_prompt": "당신은 환경안전 전문 AI입니다.",
        }
        resp2 = client.post("/configure", json=new_payload)
        assert resp2.status_code == 200
        data2 = resp2.json()
        assert data2["status"] == "configured"
        # 재설정 후에도 정상 동작 확인
        assert data2["document_count"] >= 0
        assert data2["chunk_count"] >= 0

        # chat이 새 설정으로 동작하는지 확인
        chat_resp = client.post("/chat", json={"query": "환경 안전 규정은?"})
        assert chat_resp.status_code == 200


class TestRuntimeReconfigure:
    """LLM 트랙: 문서 재적재 없이 프롬프트·모델·effort를 갈아끼운다."""

    def test_prompt_only_update_changes_model_and_effort(self, client):
        # 먼저 문서 포함 전체 설정
        assert client.post("/configure", json=CONFIGURE_PAYLOAD).status_code == 200
        before = client.get("/status").json()
        assert before["chunk_count"] > 0

        # 문서 경로 없이 프롬프트·모델·effort만 변경
        resp = client.post(
            "/configure",
            json={
                "system_prompt": "새 프롬프트",
                "model": "gpt-5.4-nano",
                "reasoning_effort": "low",
            },
        )
        assert resp.status_code == 200

        status = client.get("/status").json()
        assert status["model"] == "gpt-5.4-nano"
        assert status["reasoning_effort"] == "low"
        assert status["system_prompt"] == "새 프롬프트"
        # 문서·임베딩은 유지된다
        assert status["chunk_count"] == before["chunk_count"]


class TestChatConcurrency:
    def test_chat_handler_is_threadpooled(self, client):
        """async def 핸들러가 블로킹 엔진을 부르면 요청이 직렬화된다 — def여야 한다."""
        import inspect

        from app.main import chat

        assert not inspect.iscoroutinefunction(chat)


class TestTopK:
    """M3 §13: 판마다 검색 개수(top_k)를 갈아끼운다."""

    def test_runtime_update_changes_top_k_and_keeps_chunks(self, client):
        """문서 경로 없이 top_k만 보내면 재인덱싱 없이 검색 개수만 바뀐다."""
        assert client.post("/configure", json=CONFIGURE_PAYLOAD).status_code == 200
        before = client.get("/status").json()

        resp = client.post(
            "/configure",
            json={"system_prompt": CONFIGURE_PAYLOAD["system_prompt"], "top_k": 8},
        )
        assert resp.status_code == 200

        status = client.get("/status").json()
        assert status["top_k"] == 8
        assert status["chunk_count"] == before["chunk_count"]

    def test_runtime_update_without_top_k_keeps_previous_value(self, client):
        """프롬프트만 바꿀 때 top_k를 안 보내면 이전 값을 유지한다 (model과 같은 규약)."""
        client.post("/configure", json={**CONFIGURE_PAYLOAD, "top_k": 8})
        client.post("/configure", json={"system_prompt": "새 프롬프트"})
        assert client.get("/status").json()["top_k"] == 8

    def test_full_reconfigure_without_top_k_resets_to_default(self, client):
        """전체 재설정에 top_k가 없으면 서버 기본값으로 돌아간다."""
        client.post("/configure", json={**CONFIGURE_PAYLOAD, "top_k": 8})
        client.post("/configure", json=CONFIGURE_PAYLOAD)
        assert client.get("/status").json()["top_k"] == 5

    def test_top_k_out_of_range_is_rejected(self, client):
        """0과 21은 422 -- 실험 조건을 잘못 넣으면 바로 거부한다."""
        for bad in (0, 21):
            resp = client.post("/configure", json={**CONFIGURE_PAYLOAD, "top_k": bad})
            assert resp.status_code == 422, bad

    def test_retrieval_uses_configured_top_k(self, client):
        """검색이 설정값을 실제로 쓴다: top_k 1이면 청크 1개만 돌아온다."""
        client.post("/configure", json={**CONFIGURE_PAYLOAD, "top_k": 1})
        assert client.get("/status").json()["chunk_count"] >= 2

        resp = client.post("/chat", json={"query": "안전모 규정은?"})
        assert resp.status_code == 200
        assert len(resp.json()["retrieved_contexts"]) == 1


class TestStatusRetrievalSettings:
    """M3 §13: 워커가 조합마다 '지금 청크 설정이 뭔지·재인덱싱할 문서가 어디인지'를 /status로 읽는다."""

    def test_status_exposes_chunk_settings_and_document_paths(self, client):
        client.post("/configure", json={**CONFIGURE_PAYLOAD, "chunk_size": 300, "chunk_overlap": 30})
        data = client.get("/status").json()
        assert data["chunk_size"] == 300
        assert data["chunk_overlap"] == 30
        assert data["document_paths"] == CONFIGURE_PAYLOAD["s3_document_paths"]

    def test_runtime_update_keeps_chunk_settings(self, client):
        """프롬프트·top_k만 바꾸면 청크 설정과 문서 경로는 그대로다."""
        client.post("/configure", json={**CONFIGURE_PAYLOAD, "chunk_size": 300})
        client.post("/configure", json={"system_prompt": "새 프롬프트", "top_k": 8})
        data = client.get("/status").json()
        assert data["chunk_size"] == 300
        assert data["document_paths"] == CONFIGURE_PAYLOAD["s3_document_paths"]


class TestBootstrapPersona:
    """운영 페르소나의 출처: 기동 때 S3에서 읽은 원본. 판이 /configure로 갈아끼워도 이 값은 안 변한다."""

    def test_bootstrap_persona_survives_reconfigure(self, client):
        from app import main as main_module

        main_module.rag_engine.bootstrap_system_prompt = "운영 페르소나"
        client.post("/configure", json={**CONFIGURE_PAYLOAD, "system_prompt": "변형 프롬프트"})
        client.post("/configure", json={"system_prompt": "변형 2", "top_k": 8})
        data = client.get("/status").json()
        assert data["system_prompt"] == "변형 2"
        assert data["bootstrap_system_prompt"] == "운영 페르소나"

    def test_bootstrap_persona_empty_when_not_bootstrapped(self, client):
        assert client.get("/status").json()["bootstrap_system_prompt"] == ""

    def test_startup_bootstrap_stores_persona(self, client, monkeypatch):
        """기동 훅이 S3 원본을 bootstrap 값으로 남긴다."""
        import asyncio

        from app import main as main_module
        from app.config import settings

        monkeypatch.setattr(settings, "agent_bootstrap_persona", "datasets/kolas/agent/persona.md")
        monkeypatch.setattr(settings, "agent_bootstrap_documents", "datasets/kolas/documents/")
        main_module.s3_client.download_text = lambda key: "S3 원본 페르소나"
        asyncio.run(main_module.bootstrap())
        data = client.get("/status").json()
        assert data["configured"] is True
        assert data["system_prompt"] == "S3 원본 페르소나"
        assert data["bootstrap_system_prompt"] == "S3 원본 페르소나"
        assert data["document_paths"] == ["datasets/kolas/documents/"]
