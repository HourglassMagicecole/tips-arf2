"""test-agent 테스트 공통 fixture."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient


def _make_mock_openai():
    """OpenAI 인스턴스 Mock을 생성한다."""
    mock_openai = MagicMock()

    # embeddings.create Mock: 768차원 더미 벡터 반환
    def _embeddings_create(**kwargs):
        texts = kwargs.get("input", [])
        resp = MagicMock()
        resp.data = [MagicMock(embedding=[0.1] * 768) for _ in range(len(texts))]
        return resp

    mock_openai.embeddings.create = _embeddings_create

    # chat.completions.create Mock
    def _chat_create(**kwargs):
        resp = MagicMock()
        choice = MagicMock()
        choice.message.content = "이것은 테스트 답변입니다."
        # 명시하지 않으면 MagicMock(참)이 되어 도구 호출로 오인된다
        choice.message.tool_calls = None
        resp.choices = [choice]
        return resp

    mock_openai.chat.completions.create = _chat_create

    return mock_openai


def _make_mock_s3():
    """S3Client Mock을 생성한다."""
    mock_s3 = MagicMock()

    def _download(prefix: str) -> list[str]:
        return [
            "안전모 착용 규정: 모든 작업자는 현장에서 안전모를 착용해야 합니다.",
            "보호장갑 규정: 화학물질 취급 시 반드시 보호장갑을 착용해야 합니다.",
        ]

    mock_s3.download_documents = _download
    return mock_s3


@pytest.fixture(autouse=True)
def client():
    """OpenAI와 S3가 Mock된 TestClient를 반환한다.

    autouse=True로 모든 테스트에서 자동 사용.
    app.main 모듈의 싱글턴 객체를 직접 패치한다.
    """
    from app import main as main_module
    from app import rag_engine as rag_engine_module
    from app.main import app as fastapi_app

    # 새 Mock 생성
    mock_openai = _make_mock_openai()
    mock_s3 = _make_mock_s3()

    # RagEngine의 내부 OpenAI 클라이언트와 S3Client를 패치
    # 매 테스트마다 RagEngine을 새로 생성하여 상태 격리
    from app.rag_engine import RagEngine

    with patch.object(rag_engine_module, "OpenAI", return_value=mock_openai):
        new_engine = RagEngine()
    # main 모듈의 싱글턴 교체
    original_engine = main_module.rag_engine
    original_s3 = main_module.s3_client
    main_module.rag_engine = new_engine
    main_module.s3_client = mock_s3

    test_client = TestClient(fastapi_app)
    yield test_client

    # 원본 복원
    main_module.rag_engine = original_engine
    main_module.s3_client = original_s3
