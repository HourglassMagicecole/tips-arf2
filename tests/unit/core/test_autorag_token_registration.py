"""AutoRAG 토큰 표 등록 — 어댑터 import만으로 gpt-5.6 계열이 등록된다 (stage4 Task D)."""


def test_gpt56_family_registered_in_max_token_dict():
    from autorag.nodes.generator.openai_llm import MAX_TOKEN_DICT

    import core.adapters.autorag_adapter  # noqa: F401 — import 부수효과가 등록이다

    for model in ("gpt-5.6-luna", "gpt-5.6-terra", "gpt-5.4-nano"):
        assert MAX_TOKEN_DICT.get(model), model
