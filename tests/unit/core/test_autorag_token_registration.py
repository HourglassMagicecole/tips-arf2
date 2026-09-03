"""AutoRAG 토큰 표 등록 — 어댑터·CLI 래퍼가 같은 목록(core.autorag_models)으로 등록한다 (stage4 Task D, PLAN §14).

2026-09-03 판 a4c78710·25034abd: 어댑터에만 5.4-mini를 더했더니 CLI 래퍼는 자체 목록이라 여전히 실패했다.
"""

import importlib


def _forget(models):
    from autorag.nodes.generator.openai_llm import MAX_TOKEN_DICT

    for m in models:
        MAX_TOKEN_DICT.pop(m, None)


def test_adapter_import_registers_generator_models():
    from autorag.nodes.generator.openai_llm import MAX_TOKEN_DICT

    from core.autorag_models import GENERATOR_TOKEN_LIMIT_MODELS

    _forget(GENERATOR_TOKEN_LIMIT_MODELS)
    import core.adapters.autorag_adapter as adapter

    importlib.reload(adapter)
    for model in GENERATOR_TOKEN_LIMIT_MODELS:
        assert MAX_TOKEN_DICT.get(model), model


def test_cli_wrapper_registers_same_models():
    from autorag.nodes.generator.openai_llm import MAX_TOKEN_DICT

    from core.autorag_models import GENERATOR_TOKEN_LIMIT_MODELS

    _forget(GENERATOR_TOKEN_LIMIT_MODELS)
    import core.autorag_cli as cli

    importlib.reload(cli)
    for model in GENERATOR_TOKEN_LIMIT_MODELS:
        assert MAX_TOKEN_DICT.get(model), model


def test_rag_suggester_models_are_registered():
    """제안기가 권하는 생성 모델은 전부 토큰 표에 등록돼 있어야 한다 — 아니면 그 조합은 AutoRAG에서 실패한다."""
    from core.autorag_models import GENERATOR_TOKEN_LIMIT_MODELS
    from modules.m3.rag_plan_suggester import GENERATOR_MODELS

    assert set(GENERATOR_MODELS) <= set(GENERATOR_TOKEN_LIMIT_MODELS)
    assert "gpt-5.4-mini" in GENERATOR_TOKEN_LIMIT_MODELS
