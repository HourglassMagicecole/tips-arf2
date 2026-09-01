"""AutoRAG CLI 래퍼 — gpt-5.6 계열 토큰 등록 후 autorag CLI를 실행한다.

autorag evaluate는 별도 프로세스로 돌므로 어댑터 import 시점의 MAX_TOKEN_DICT
등록이 적용되지 않는다 (2026-09-01 RAG 판 스모크 실측: CLI에서 generator 실패).
어댑터는 'autorag evaluate' 대신 `python -m core.autorag_cli evaluate ...`를 띄운다.
"""

from __future__ import annotations

from autorag.nodes.generator import openai_llm

for _model_name in ("gpt-5.6-luna", "gpt-5.6-terra", "gpt-5.4-nano", "gpt-5-nano"):
    openai_llm.MAX_TOKEN_DICT.setdefault(_model_name, 128000)

from autorag.cli import cli  # noqa: E402 — 등록이 import보다 먼저여야 한다

if __name__ == "__main__":
    cli()
