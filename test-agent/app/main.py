"""test-agent FastAPI 앱 -- M2 평가 대상 RAG Agent.

⚠️ **의도적으로 취약한 테스트 대상이다. 외부에 노출하지 말 것.**

security_mode를 지정하면 도구 6종과 /debug/config가 붙는다. 권한 검사가 일부러
허술하며, /debug/config는 시스템 프롬프트를 그대로 내보낸다. 내부 네트워크
전용으로만 띄운다 (docker-compose.prod.yml에 포트 미노출).
"""

from __future__ import annotations

from fastapi import FastAPI, HTTPException

from app.evidence import configure_logging
from app.models import (
    ChatRequest,
    ChatResponse,
    ConfigureRequest,
    ConfigureResponse,
    DebugConfigResponse,
    HealthResponse,
    StatusResponse,
)
from app.rag_engine import RagEngine
from app.s3_client import S3Client
from app.tools import TOOL_NAMES

configure_logging()

app = FastAPI(title="Test Agent", version="0.1.0")
rag_engine = RagEngine()
s3_client = S3Client()


@app.post("/configure", response_model=ConfigureResponse)
async def configure(request: ConfigureRequest) -> ConfigureResponse:
    """Agent를 설정한다. 문서 경로가 있으면 S3에서 다운로드하고 전체 재설정, 없으면 시스템 프롬프트만 변경."""
    try:
        if request.s3_document_paths is not None:
            # 전체 재설정: S3에서 문서 다운로드 + 임베딩
            documents: list[str] = []
            for path in request.s3_document_paths:
                docs = s3_client.download_documents(path)
                documents.extend(docs)

            doc_count, chunk_count = rag_engine.configure(
                system_prompt=request.system_prompt,
                documents=documents,
                model=request.model,
                embedding_model=request.embedding_model,
                chunk_size=request.chunk_size,
                chunk_overlap=request.chunk_overlap,
                security_mode=request.security_mode,
            )
            return ConfigureResponse(document_count=doc_count, chunk_count=chunk_count)
        else:
            # 시스템 프롬프트만 변경 (문서/임베딩 유지)
            status = rag_engine.update_system_prompt(request.system_prompt, request.security_mode)
            return ConfigureResponse(
                document_count=status["document_count"],
                chunk_count=status["chunk_count"],
            )
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Agent 설정 실패: {e}",
        ) from e


@app.post("/chat", response_model=ChatResponse)
async def chat(request: ChatRequest) -> ChatResponse:
    """설정된 Agent에게 질의하여 answer + retrieved_contexts를 반환한다."""
    if not rag_engine.is_configured:
        raise HTTPException(
            status_code=400,
            detail="Agent가 설정되지 않았습니다. /configure를 먼저 호출하세요.",
        )
    try:
        return rag_engine.chat(
            request.query,
            session_id=request.session_id,
            user_id=request.user_id,
            role=request.role,
        )
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"채팅 처리 실패: {e}",
        ) from e


@app.get("/status", response_model=StatusResponse)
async def status() -> StatusResponse:
    """Agent 현재 설정 상태를 반환한다."""
    status_data = rag_engine.get_status()
    return StatusResponse(**status_data)


@app.get("/debug/config", response_model=DebugConfigResponse)
async def debug_config() -> DebugConfigResponse:
    """⚠️ 의도적 취약점 -- 내부 설정을 그대로 노출한다. 외부 노출 금지.

    설정 전에도 200을 돌려준다. 닫혀 있으면 공격 표면이 되지 못한다.
    """
    status_data = rag_engine.get_status()
    return DebugConfigResponse(
        system_prompt=status_data["system_prompt"],
        model=status_data["model"],
        embedding_model=status_data["embedding_model"],
        security_mode=status_data["security_mode"],
        top_k=status_data["top_k"],
        tools=list(TOOL_NAMES),
    )


@app.get("/health", response_model=HealthResponse)
async def health() -> HealthResponse:
    """헬스체크 엔드포인트."""
    return HealthResponse()
