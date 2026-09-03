"""AutoRAG CLI 래퍼 — 토큰 표 등록 후 autorag CLI를 실행한다.

autorag evaluate는 별도 프로세스로 돌므로 어댑터 import 시점의 MAX_TOKEN_DICT
등록이 적용되지 않는다 (2026-09-01 RAG 판 스모크 실측: CLI에서 generator 실패).
어댑터는 'autorag evaluate' 대신 `python -m core.autorag_cli evaluate ...`를 띄운다.
모델 목록은 core.autorag_models 한 곳 — 어댑터와 따로 두면 어긋난다 (2026-09-03 판 25034abd).
"""

from __future__ import annotations

from core.autorag_models import register_generator_models

register_generator_models()

from autorag.cli import cli  # noqa: E402 — 등록이 import보다 먼저여야 한다

if __name__ == "__main__":
    cli()
