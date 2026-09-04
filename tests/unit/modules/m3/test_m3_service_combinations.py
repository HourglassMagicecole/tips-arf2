"""M3Service.build_combination_requests — 같은 모듈을 파라미터만 달리 여러 줄 넣었을 때 (PLAN §14)."""

from modules.m3.schemas import PipelineConfigRequest
from modules.m3.service import M3Service


def _request(retrieval_modules):
    return PipelineConfigRequest(
        project_dir="x",
        qa_data_path="q",
        corpus_data_path="c",
        metrics=["faithfulness"],
        nodes=[
            {"node_type": "retrieval", "modules": retrieval_modules},
            {"node_type": "prompt_maker", "modules": [{"module_type": "fstring", "parameters": {"prompt": "p"}}]},
            {
                "node_type": "generator",
                "modules": [{"module_type": "openai_llm", "parameters": {"llm": "m", "batch": 4}}],
            },
        ],
    )


def test_same_retrieval_module_with_different_params_yields_separate_combos():
    service = M3Service(None, None, None)
    combos = service.build_combination_requests(
        _request(
            [
                {"module_type": "vectordb", "parameters": {"top_k": 5, "embedding_model": "openai"}},
                {"module_type": "vectordb", "parameters": {"top_k": 10, "embedding_model": "openai"}},
            ]
        )
    )
    top_ks = sorted(
        m.parameters["top_k"] for c in combos for n in c.nodes if n.node_type == "retrieval" for m in n.modules
    )
    assert top_ks == [5, 10]
