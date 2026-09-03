"""AutoRAG openai_llm 토큰 한도 표에 등록할 모델 — 어댑터(워커 프로세스)와 CLI 래퍼(별도 프로세스)가 같은 목록을 쓴다.

AutoRAG 0.3.21의 openai_llm은 MAX_TOKEN_DICT에 없는 모델이면 생성 단계에서 실패한다 (2026-08-31 전제 7 실측).
목록이 두 곳에 따로 있던 2026-09-03에는 어댑터에만 5.4-mini를 더해 CLI 프로세스에서 여전히 실패했다 (판 25034abd).
RAG 판 제안기의 generator 후보(modules/m3/rag_plan_suggester.GENERATOR_MODELS)는 이 목록 안에 있어야 한다.
"""

from __future__ import annotations

GENERATOR_TOKEN_LIMIT_MODELS = ("gpt-5.6-luna", "gpt-5.6-terra", "gpt-5.4-mini", "gpt-5.4-nano", "gpt-5-nano")
TOKEN_LIMIT = 128000


def register_generator_models() -> None:
    """autorag를 늦게 import한다 — 미설치 환경(경량 단위 테스트)에서는 조용히 건너뛴다."""
    try:
        from autorag.nodes.generator import openai_llm
    except Exception:  # pragma: no cover
        return
    for model_name in GENERATOR_TOKEN_LIMIT_MODELS:
        openai_llm.MAX_TOKEN_DICT.setdefault(model_name, TOKEN_LIMIT)
