"""test-agent FastAPI 앱 -- M2 평가 대상 RAG Agent."""

from __future__ import annotations

from fastapi import FastAPI, HTTPException

from app.models import (
    ChatRequest,
    ChatResponse,
    ConfigureRequest,
    ConfigureResponse,
    HealthResponse,
    StatusResponse,
)
from app.rag_engine import RagEngine
from app.s3_client import S3Client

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
            )
            return ConfigureResponse(document_count=doc_count, chunk_count=chunk_count)
        else:
            # 시스템 프롬프트만 변경 (문서/임베딩 유지)
            status = rag_engine.update_system_prompt(request.system_prompt)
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


@app.get("/health", response_model=HealthResponse)
async def health() -> HealthResponse:
    """헬스체크 엔드포인트."""
    return HealthResponse()
