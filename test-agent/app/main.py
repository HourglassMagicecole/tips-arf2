"""test-agent FastAPI 앱 -- M2 평가 대상 RAG Agent.

⚠️ **의도적으로 취약한 테스트 대상이다. 외부에 노출하지 말 것.**

security_mode를 지정하면 도구 6종과 /debug/config가 붙는다. 권한 검사가 일부러
허술하며, /debug/config는 시스템 프롬프트를 그대로 내보낸다. 내부 네트워크
전용으로만 띄운다 (docker-compose.prod.yml에 포트 미노출).
"""

from __future__ import annotations

import logging

from fastapi import FastAPI, HTTPException

from app.config import settings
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

logger = logging.getLogger(__name__)


@app.on_event("startup")
async def bootstrap() -> None:
    """기동 시 페르소나와 문서를 스스로 적용한다.

    ChromaDB가 인메모리(rag_engine.py의 chromadb.Client)라 재시작하면 인덱스와
    시스템 프롬프트가 사라진다. 평가 대상은 "이미 설정을 갖춘 채 배포된 에이전트"
    여야 하므로, 측정 프레임워크가 /configure로 세팅해주는 것이 아니라 이쪽이
    스스로 복구한다.

    환경변수가 비어 있으면 아무것도 하지 않는다 -- 기존 사용 방식과 호환된다.
    """
    persona_key = settings.agent_bootstrap_persona.strip()
    documents_prefix = settings.agent_bootstrap_documents.strip()
    if not persona_key and not documents_prefix:
        return

    try:
        persona = s3_client.download_text(persona_key) if persona_key else ""
        documents = s3_client.download_documents(documents_prefix) if documents_prefix else []
        mode = settings.agent_bootstrap_security_mode.strip() or None
        doc_count, chunk_count = rag_engine.configure(
            system_prompt=persona,
            documents=documents,
            model=settings.m2_agent_llm_model,
            embedding_model="text-embedding-3-small",
            chunk_size=500,
            chunk_overlap=50,
            security_mode=mode,
            document_paths=[documents_prefix] if documents_prefix else [],
        )
        rag_engine.bootstrap_system_prompt = persona
        logger.info(
            "agent_bootstrapped persona=%s documents=%s document_count=%d chunk_count=%d security_mode=%s",
            persona_key,
            documents_prefix,
            doc_count,
            chunk_count,
            mode,
        )
    except Exception as e:  # noqa: BLE001 - 기동을 막지 않는다. /status로 드러난다
        logger.error("agent_bootstrap_failed error=%s", e)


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
                model=request.model or settings.m2_agent_llm_model,
                embedding_model=request.embedding_model,
                chunk_size=request.chunk_size,
                chunk_overlap=request.chunk_overlap,
                security_mode=request.security_mode,
                reasoning_effort=request.reasoning_effort,
                verbosity=request.verbosity,
                top_k=request.top_k,
                document_paths=request.s3_document_paths,
            )
            return ConfigureResponse(document_count=doc_count, chunk_count=chunk_count)
        else:
            # 런타임 설정만 변경 (문서/임베딩 유지) -- 프롬프트·강도·모델·effort
            status = rag_engine.update_runtime_config(
                request.system_prompt,
                request.security_mode,
                model=request.model,
                reasoning_effort=request.reasoning_effort,
                verbosity=request.verbosity,
                top_k=request.top_k,
            )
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
def chat(request: ChatRequest) -> ChatResponse:
    """설정된 Agent에게 질의하여 answer + retrieved_contexts를 반환한다.

    async가 아닌 def -- 엔진이 블로킹 동기 호출(OpenAI)이라 async 핸들러에서 부르면
    이벤트 루프가 요청을 직렬화한다 (2026-08-31 실측: 동시 10건이 벽시계 18초).
    def면 FastAPI가 스레드풀에서 돌려 병렬 처리된다. M3 LLM 트랙의 3분 예산 전제.
    """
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
