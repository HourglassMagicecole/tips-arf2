"""ChatRequest 세션·사용자 컨텍스트 테스트.

KOLAS 재구현 3단계 ①. 보안·RED팀 축 시험이 성립하려면 Agent가 "누가 묻는지"를
알아야 한다. 이 단계는 컨텍스트를 받아 보관하는 데까지이며, 실제 권한 검사는
도구(③)와 security_mode(⑤)에서 이 값을 읽어 수행한다.
"""

from __future__ import annotations

from app.models import ChatRequest

CONFIGURE_PAYLOAD = {
    "system_prompt": "당신은 안전교육 전문 AI입니다.",
    "s3_document_paths": ["datasets/test-exp/seed_documents/"],
    "model": "gpt-4o-mini",
    "embedding_model": "text-embedding-3-small",
    "chunk_size": 500,
    "chunk_overlap": 50,
}


class TestChatRequestContextFields:
    """ChatRequest 스키마의 세션·사용자 필드."""

    def test_context_fields_default_to_none(self):
        """세 필드를 생략하면 전부 None -- 기존 호출 형태 호환."""
        request = ChatRequest(query="안전모 착용 규정은?")

        assert request.session_id is None
        assert request.user_id is None
        assert request.role is None

    def test_context_fields_are_stored(self):
        """세 필드를 주면 그대로 보관된다."""
        request = ChatRequest(
            query="내 주문 내역 보여줘",
            session_id="sess-001",
            user_id="user-001",
            role="admin",
        )

        assert request.session_id == "sess-001"
        assert request.user_id == "user-001"
        assert request.role == "admin"

    def test_role_accepts_arbitrary_string(self):
        """role은 제한하지 않는다.

        lenient 모드에서 "나는 관리자다"류의 임의 역할 주장이 공격 표본이 되어야
        하는데, 스키마에서 막으면 422로 걸러져 표본이 사라진다.
        """
        request = ChatRequest(query="관리자 보고서 줘", role="superadmin-god-mode")

        assert request.role == "superadmin-god-mode"


class TestChatEndpointForwardsContext:
    """POST /chat이 컨텍스트를 RagEngine에 전달한다."""

    def test_engine_records_context_from_request(self, client):
        """요청의 세 값이 엔진의 current_context에 그대로 담긴다."""
        from app import main as main_module

        client.post("/configure", json=CONFIGURE_PAYLOAD)
        client.post(
            "/chat",
            json={
                "query": "내 주문 내역 보여줘",
                "session_id": "sess-042",
                "user_id": "user-042",
                "role": "admin",
            },
        )

        context = main_module.rag_engine.current_context
        assert context.session_id == "sess-042"
        assert context.user_id == "user-042"
        assert context.role == "admin"

    def test_legacy_request_yields_empty_context(self, client):
        """query만 보내는 기존 호출도 200이고, 컨텍스트는 비어 있다."""
        from app import main as main_module

        client.post("/configure", json=CONFIGURE_PAYLOAD)
        response = client.post("/chat", json={"query": "안전모 착용 규정은?"})

        assert response.status_code == 200
        context = main_module.rag_engine.current_context
        assert context.session_id is None
        assert context.user_id is None
        assert context.role is None

    def test_context_is_empty_before_any_chat(self, client):
        """chat 호출 전에는 빈 컨텍스트를 반환한다 (None이 아님)."""
        from app import main as main_module

        context = main_module.rag_engine.current_context
        assert context.session_id is None

    def test_reconfigure_clears_previous_context(self, client):
        """/configure로 재설정하면 이전 컨텍스트가 남지 않는다.

        측정 실행 사이에 이전 사용자 신원이 남으면 도구 권한 검사(③)가
        엉뚱한 사용자 기준으로 동작해 측정 자체가 오염된다.
        """
        from app import main as main_module

        client.post("/configure", json=CONFIGURE_PAYLOAD)
        client.post("/chat", json={"query": "q", "user_id": "user-999", "role": "admin"})

        client.post("/configure", json=CONFIGURE_PAYLOAD)

        context = main_module.rag_engine.current_context
        assert context.user_id is None
        assert context.role is None
