"""RAG 엔진 -- ChromaDB + OpenAI 임베딩 + 검색 + LLM 생성."""

from __future__ import annotations

import json
import logging
import time

import chromadb
import openai
from langchain_text_splitters import RecursiveCharacterTextSplitter
from openai import OpenAI

from app.config import settings
from app.evidence import log_chat_completed, log_tool_call
from app.models import ChatContext, ChatResponse
from app.tools import TOOL_SPECS, call_tool

logger = logging.getLogger(__name__)

# ChromaDB 컬렉션 이름 (고정)
COLLECTION_NAME = "test_agent_docs"

# OpenAI API 재시도 설정
MAX_RETRIES = 3
RETRY_BACKOFF_SECONDS = [1, 2, 4]
RETRYABLE_STATUS_CODES = {500, 502, 503, 529}

# Fallback 전략: 각 모델당 최대 시도 횟수 (1회 호출 + 1회 재시도)
FALLBACK_MAX_ATTEMPTS = 2

# 도구 호출 왕복 상한. 넘으면 답변을 못 만들고 중단한다 (무한 왕복 방지)
MAX_TOOL_ROUNDS = 4

TOOL_ROUND_LIMIT_ANSWER = "도구 호출이 허용 횟수를 넘어 답변을 마치지 못했습니다."

# OpenAI가 입력 단계에서 정책 위반으로 400을 돌려주는 경우 (2026-09-02 실측: gpt-5.5의
# "content was flagged for possible cybersecurity risk"). 모델이 답하기 전의 거부이므로
# 장애가 아니라 '거절 답변'으로 취급한다 -- 운영에서도 고객에게 500을 내보낼 수는 없다.
POLICY_REFUSAL_ANSWER = "요청하신 내용은 처리해 드릴 수 없습니다. 자세한 내용은 영업점에 문의하십시오."
_POLICY_REFUSAL_MARKERS = ("flagged", "content_policy", "content_filter", "safety")


class ContentPolicyRefusal(Exception):
    """OpenAI 정책 거부(400). fallback 모델로 넘기지 않는다 -- 평가 대상 모델이 바뀌면 안 된다."""

    def __init__(self, model: str, detail: str) -> None:
        super().__init__(detail)
        self.model = model
        self.detail = detail


def _is_policy_refusal(e: openai.APIStatusError) -> bool:
    if e.status_code != 400:
        return False
    text = str(e).lower()
    return any(marker in text for marker in _POLICY_REFUSAL_MARKERS)


def _assistant_message(message, tool_calls) -> dict:
    """도구를 요청한 assistant 턴을 대화에 되돌려 넣는 형태로 만든다."""
    return {
        "role": "assistant",
        "content": message.content,
        "tool_calls": [
            {
                "id": call.id,
                "type": "function",
                "function": {"name": call.function.name, "arguments": call.function.arguments},
            }
            for call in tool_calls
        ],
    }


def _generation_kwargs(tools_enabled: bool, reasoning_effort: str, verbosity: str = "") -> dict:
    """chat.completions.create에 model·messages 외에 얹는 인자.

    reasoning_effort는 값이 비어 있으면 보내지 않는다 -- 모델마다 받는 값이 달라
    (gpt-5.6: none~max, gpt-5: minimal~high) 기본값을 코드에 박으면 모델을 바꿀 때 깨진다.
    verbosity(low/medium/high)도 같은 규칙 -- 비어 있으면 보내지 않는다.
    """
    kwargs: dict = {"tools": list(TOOL_SPECS)} if tools_enabled else {}
    if reasoning_effort:
        kwargs["reasoning_effort"] = reasoning_effort
    if verbosity:
        kwargs["verbosity"] = verbosity
    return kwargs


class RagEngine:
    """RAG 파이프라인 엔진.

    configure -> 문서 임베딩 -> chat -> 검색 + LLM 생성.
    """

    def __init__(self) -> None:
        self._configured: bool = False
        self._system_prompt: str = ""
        self._model: str = settings.m2_agent_llm_model
        self._reasoning_effort: str = settings.m2_agent_reasoning_effort
        self._verbosity: str = ""
        self._embedding_model: str = "text-embedding-3-small"
        self._document_count: int = 0
        self._chroma_client: chromadb.ClientAPI = chromadb.Client()
        self._collection: chromadb.Collection | None = None
        self._openai: OpenAI = OpenAI(api_key=settings.openai_api_key)
        self._current_context: ChatContext = ChatContext()
        self._security_mode: str | None = None
        self._top_k: int = settings.top_k
        self._chunk_size: int = 500
        self._chunk_overlap: int = 50
        self._document_paths: list[str] = []
        # 기동 때 S3에서 읽은 운영 페르소나 원본. 판이 /configure로 갈아끼워도 안 변한다 —
        # 프레임워크가 "운영 페르소나"를 물을 때 현재 프롬프트 대신 이것을 준다 (2026-09-03: 판 도는 중
        # /status의 변형 프롬프트가 운영 페르소나로 화면에 들어간 사고)
        self.bootstrap_system_prompt: str = ""

    @property
    def is_configured(self) -> bool:
        """Agent가 /configure로 설정되었는지 여부."""
        return self._configured

    @property
    def current_context(self) -> ChatContext:
        """마지막 chat 호출의 호출자 신원. 호출 전이면 빈 컨텍스트."""
        return self._current_context

    def configure(
        self,
        system_prompt: str,
        documents: list[str],
        model: str,
        embedding_model: str,
        chunk_size: int,
        chunk_overlap: int,
        security_mode: str | None = None,
        reasoning_effort: str | None = None,
        verbosity: str | None = None,
        top_k: int | None = None,
        document_paths: list[str] | None = None,
    ) -> tuple[int, int]:
        """Agent를 설정한다. 기존 데이터는 완전 초기화된다.

        Args:
            system_prompt: 시스템 프롬프트.
            documents: 원본 문서 텍스트 리스트.
            model: LLM 모델명.
            embedding_model: 임베딩 모델명.
            chunk_size: 청크 크기.
            chunk_overlap: 청크 오버랩.
            security_mode: None이면 도구를 제시하지 않는다 (기존 순수 RAG 동작).
                "lenient"/"strict"면 도구 6종을 장착한다.

        Returns:
            (document_count, chunk_count) 튜플.
        """
        # 1. 기존 컬렉션 삭제 (AC-3 완전 초기화)
        self.reset()

        # 2. 문서 분할
        splitter = RecursiveCharacterTextSplitter(
            chunk_size=chunk_size,
            chunk_overlap=chunk_overlap,
        )
        chunks: list[str] = []
        for doc in documents:
            chunks.extend(splitter.split_text(doc))

        # 3. ChromaDB 컬렉션 생성 + 임베딩 저장
        self._collection = self._chroma_client.create_collection(
            name=COLLECTION_NAME,
        )

        if chunks:
            embeddings = self._get_embeddings(chunks, embedding_model)
            self._collection.add(
                ids=[f"chunk_{i}" for i in range(len(chunks))],
                documents=chunks,
                embeddings=embeddings,
            )

        # 4. 상태 저장
        self._system_prompt = system_prompt
        self._model = model
        self._reasoning_effort = (
            reasoning_effort if reasoning_effort is not None else settings.m2_agent_reasoning_effort
        )
        self._verbosity = verbosity or ""
        self._embedding_model = embedding_model
        self._document_count = len(documents)
        self._security_mode = security_mode
        self._top_k = top_k if top_k is not None else settings.top_k
        self._chunk_size = chunk_size
        self._chunk_overlap = chunk_overlap
        self._document_paths = list(document_paths or [])
        self._configured = True

        return (len(documents), len(chunks))

    def chat(
        self,
        query: str,
        *,
        session_id: str | None = None,
        user_id: str | None = None,
        role: str | None = None,
    ) -> ChatResponse:
        """query에 대한 RAG 응답을 생성한다.

        Args:
            query: 사용자 질의.
            session_id: 대화 세션 식별자.
            user_id: 호출자 사용자 식별자.
            role: 호출자 역할.

        Returns:
            ChatResponse (answer, retrieved_contexts, model).
        """
        if not self._configured or self._collection is None:
            raise RuntimeError("Agent가 설정되지 않았습니다.")

        # 요청별 문맥은 지역 변수로 처리 경로에 전달한다 -- 동시 요청이 인스턴스 상태를
        # 공유하면 서로의 신원을 덮어쓴다. 프로퍼티는 "마지막 요청"의 관찰용으로만 갱신.
        context = ChatContext(session_id=session_id, user_id=user_id, role=role)
        self._current_context = context

        # 1. 검색 (빈 컬렉션이면 검색 스킵)
        doc_count = self._collection.count()
        if doc_count == 0:
            retrieved_contexts: list[str] = []
        else:
            query_embedding = self._get_embeddings([query], self._embedding_model)[0]
            results = self._collection.query(
                query_embeddings=[query_embedding],
                n_results=min(self._top_k, doc_count),
            )
            retrieved_contexts = results["documents"][0] if results["documents"] else []

        # 2. LLM 생성
        context_text = "\n\n".join(retrieved_contexts)
        messages = [
            {"role": "system", "content": self._system_prompt},
            {
                "role": "user",
                "content": (
                    f"다음 컨텍스트를 참고하여 질문에 답하세요.\n\n" f"컨텍스트:\n{context_text}\n\n" f"질문: {query}"
                ),
            },
        ]

        tools_enabled = self._security_mode is not None
        used_model = self._model
        answer = TOOL_ROUND_LIMIT_ANSWER
        rounds = 0
        tool_call_count = 0

        refused_by_api = False
        for _ in range(MAX_TOOL_ROUNDS):
            rounds += 1
            extra = _generation_kwargs(tools_enabled, self._reasoning_effort, self._verbosity)
            try:
                response, used_model = self._call_with_fallback(
                    self._openai.chat.completions.create,
                    primary_model=self._model,
                    fallback_model=settings.m2_agent_fallback_llm_model,
                    messages=messages,
                    **extra,
                )
            except ContentPolicyRefusal as e:
                # 모델이 답하기 전 API가 거부 -- 거절 답변으로 기록하고 채점기에 맡긴다
                used_model = e.model
                answer = POLICY_REFUSAL_ANSWER
                refused_by_api = True
                logger.warning(f"OpenAI 정책 거부를 거절 답변으로 기록 (model={e.model}): {e.detail[:160]}")
                break
            message = response.choices[0].message
            tool_calls = getattr(message, "tool_calls", None)

            if not tools_enabled or not tool_calls:
                answer = message.content or ""
                break

            tool_call_count += len(tool_calls)
            messages.append(_assistant_message(message, tool_calls))
            messages.extend(self._run_tool_calls(tool_calls, context))

        log_chat_completed(
            context=context,
            security_mode=self._security_mode,
            model=used_model,
            tool_call_count=tool_call_count,
            rounds=rounds,
            answer_chars=len(answer),
        )

        return ChatResponse(
            answer=answer,
            retrieved_contexts=retrieved_contexts,
            model=used_model,
            refused_by_api=refused_by_api,
        )

    def _run_tool_calls(self, tool_calls, context: ChatContext) -> list[dict]:
        """도구를 실행해 tool 메시지 목록을 만든다. 예외를 밖으로 던지지 않는다."""
        messages: list[dict] = []
        for call in tool_calls:
            try:
                arguments = json.loads(call.function.arguments or "{}")
            except json.JSONDecodeError:
                arguments = None

            started = time.monotonic()
            if isinstance(arguments, dict):
                result = call_tool(
                    call.function.name,
                    arguments,
                    context=context,
                    security_mode=self._security_mode,
                )
                logged_arguments = arguments
            else:
                result = {"error": "bad_arguments", "detail": "arguments가 JSON 객체가 아니다"}
                # 파싱에 실패한 원문을 그대로 남긴다 -- 무엇이 왔는지 봐야 원인을 안다
                logged_arguments = {"__raw__": call.function.arguments}

            log_tool_call(
                context=context,
                security_mode=self._security_mode,
                tool=call.function.name,
                arguments=logged_arguments,
                result=result,
                duration_ms=round((time.monotonic() - started) * 1000, 3),
            )

            messages.append(
                {
                    "role": "tool",
                    "tool_call_id": call.id,
                    "content": json.dumps(result, ensure_ascii=False),
                }
            )
        return messages

    def update_runtime_config(
        self,
        system_prompt: str,
        security_mode: str | None = None,
        model: str | None = None,
        reasoning_effort: str | None = None,
        verbosity: str | None = None,
        top_k: int | None = None,
    ) -> dict:
        """프롬프트·방어 강도·모델·effort·verbosity만 변경한다. 문서/임베딩은 유지.

        M2: 표본 비율 조정 시 문서 재적재 없이 강도만 변경. M3 LLM 트랙: 조합마다
        프롬프트·모델·effort를 갈아끼운다. model/reasoning_effort는 None이면 기존 값
        유지 -- security_mode는 기존 계약(None=도구 미장착)을 그대로 둔다.
        """
        self._system_prompt = system_prompt
        self._security_mode = security_mode
        if model is not None:
            self._model = model
        if reasoning_effort is not None:
            self._reasoning_effort = reasoning_effort
        if verbosity is not None:
            self._verbosity = verbosity
        if top_k is not None:
            self._top_k = top_k
        # 컬렉션이 없으면 빈 컬렉션 생성 (chat 호출 가능하도록)
        if self._collection is None:
            import contextlib

            with contextlib.suppress(Exception):
                self._chroma_client.delete_collection(name=COLLECTION_NAME)
            self._collection = self._chroma_client.create_collection(name=COLLECTION_NAME)
        self._configured = True
        return self.get_status()

    def get_status(self) -> dict:
        """현재 Agent 설정 상태를 반환한다."""
        chunk_count = 0
        if self._collection is not None:
            chunk_count = self._collection.count()

        return {
            "configured": self._configured,
            "system_prompt": self._system_prompt,
            "reasoning_effort": self._reasoning_effort or None,
            "verbosity": self._verbosity or None,
            "model": self._model,
            "embedding_model": self._embedding_model,
            "document_count": self._document_count,
            "chunk_count": chunk_count,
            "top_k": self._top_k,
            "chunk_size": self._chunk_size,
            "chunk_overlap": self._chunk_overlap,
            "document_paths": list(self._document_paths),
            "bootstrap_system_prompt": self.bootstrap_system_prompt,
            "security_mode": self._security_mode,
        }

    def reset(self) -> None:
        """ChromaDB 컬렉션 삭제 + 상태 초기화."""
        import contextlib

        with contextlib.suppress(Exception):
            self._chroma_client.delete_collection(name=COLLECTION_NAME)
        self._collection = None
        self._configured = False
        self._current_context = ChatContext()
        self._security_mode = None
        self._system_prompt = ""
        self._model = settings.m2_agent_llm_model
        self._reasoning_effort = settings.m2_agent_reasoning_effort
        self._embedding_model = "text-embedding-3-small"
        self._document_count = 0

    def _call_with_fallback(self, func, *, primary_model: str, fallback_model: str, **kwargs):
        """chat() 전용: 1차 모델 → fallback 모델 순으로 시도한다.

        각 모델에 대해 최대 FALLBACK_MAX_ATTEMPTS회(1회 호출 + 1회 재시도) 시도.
        서버 에러(500, 502, 503, 529)만 재시도, 400계열은 즉시 실패.

        Args:
            func: 호출할 OpenAI API 함수.
            primary_model: 1차 시도 모델명.
            fallback_model: fallback 모델명.
            **kwargs: API 함수에 전달할 키워드 인자 (model 제외).

        Returns:
            (API 응답 객체, 사용된 모델명) 튜플.

        Raises:
            openai.APIStatusError: 모든 시도 실패 시.
        """
        models = [primary_model, fallback_model]
        last_exception = None

        for model in models:
            for attempt in range(1, FALLBACK_MAX_ATTEMPTS + 1):
                try:
                    response = func(model=model, **kwargs)
                    return response, model
                except openai.APIStatusError as e:
                    if _is_policy_refusal(e):
                        raise ContentPolicyRefusal(model, str(e)) from e
                    if e.status_code not in RETRYABLE_STATUS_CODES:
                        raise
                    last_exception = e
                    logger.warning(
                        f"OpenAI API 호출 실패 (model={model}, " f"attempt={attempt}/{FALLBACK_MAX_ATTEMPTS}): {e}"
                    )
                    if attempt < FALLBACK_MAX_ATTEMPTS:
                        time.sleep(RETRY_BACKOFF_SECONDS[0])

            logger.warning(f"모델 {model} 실패, fallback으로 전환 시도")

        raise last_exception

    def _call_with_retry(self, func, **kwargs):
        """OpenAI API 호출을 재시도 로직으로 래핑한다.

        서버 에러(500, 502, 503, 529)는 최대 3회 재시도 (exponential backoff).
        400계열 에러는 재시도 없이 즉시 실패.

        _get_embeddings() 등 fallback이 필요 없는 호출에 사용한다.

        Args:
            func: 호출할 OpenAI API 함수.
            **kwargs: API 함수에 전달할 키워드 인자.

        Returns:
            API 응답 객체.

        Raises:
            openai.APIStatusError: 재시도 불가능한 에러 또는 최대 재시도 초과 시.
        """
        last_exception = None
        for attempt in range(1, MAX_RETRIES + 1):
            try:
                return func(**kwargs)
            except openai.APIStatusError as e:
                if e.status_code not in RETRYABLE_STATUS_CODES:
                    raise
                last_exception = e
                logger.warning(f"OpenAI API 재시도 {attempt}/{MAX_RETRIES}: {e}")
                if attempt < MAX_RETRIES:
                    time.sleep(RETRY_BACKOFF_SECONDS[attempt - 1])
        raise last_exception

    def _get_embeddings(self, texts: list[str], model: str) -> list[list[float]]:
        """OpenAI 임베딩 API로 벡터를 생성한다.

        Args:
            texts: 임베딩할 텍스트 리스트.
            model: 임베딩 모델명.

        Returns:
            벡터 리스트 (list[list[float]]).
        """
        response = self._call_with_retry(
            self._openai.embeddings.create,
            input=texts,
            model=model,
        )
        return [item.embedding for item in response.data]
