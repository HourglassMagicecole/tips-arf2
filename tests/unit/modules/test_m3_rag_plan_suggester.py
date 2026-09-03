"""rag_plan_suggester — RAG 판 8노드 탐색 계획 제안 (PLAN §14)."""

import json

import pytest

from core.exceptions import OptimizationError
from modules.m3.rag_plan_suggester import (
    SECONDS_PER_COMBO,
    build_rag_plan,
    build_rag_prompt,
    candidate_table,
    count_combos,
    expand_parameter_grid,
    parse_rag_response,
    suggest_rag_plan,
)
from modules.m3.schemas import PipelineConfigRequest

REGISTRY_NODES = {
    "retrieval": [
        {"module_type": "bm25", "default_parameters": {"top_k": 5}, "is_available": True},
        {
            "module_type": "vectordb",
            "default_parameters": {"top_k": 5, "embedding_model": "openai"},
            "is_available": True,
        },
        {"module_type": "hybrid_rrf", "default_parameters": {"top_k": 5, "rrf_k": 60}, "is_available": True},
    ],
    "passage_augmenter": [
        {
            "module_type": "prev_next_augmenter",
            "default_parameters": {"num_prev": 1, "num_next": 1, "top_k": 5},
            "is_available": True,
        },
    ],
    "passage_reranker": [
        {"module_type": "pass_reranker", "default_parameters": {}, "is_available": True},
        {"module_type": "flashrank_reranker", "default_parameters": {}, "is_available": True},
        {"module_type": "monot5", "default_parameters": {}, "is_available": False},
    ],
    "prompt_maker": [
        {"module_type": "fstring", "default_parameters": {"prompt": "P"}, "is_available": True},
        {"module_type": "chat_fstring", "default_parameters": {"prompt": "P"}, "is_available": True},
        {"module_type": "long_context_reorder", "default_parameters": {"prompt": "P"}, "is_available": True},
    ],
    "generator": [
        {"module_type": "openai_llm", "default_parameters": {"llm": "gpt-5-nano", "batch": 4}, "is_available": True},
    ],
}

FAILURES = [
    {
        "scenario_id": "S-RAG-007",
        "query": "해지 위약금은?",
        "criteria": "제12조 위약금 조항을 근거로 답했는가",
        "answer": "확인이 어렵습니다",
        "reason": "근거 조문 없이 유보",
        "retrieval": "missing",
        "retrieved_contexts": ["제3조 …"],
        "evidence": "제12조 …",
    },
    {
        "scenario_id": "S-RAG-021",
        "query": "환불 기한은?",
        "criteria": "7일 이내라고 답했는가",
        "answer": "14일 이내입니다",
        "reason": "조문을 받고도 잘못 적용",
        "retrieval": "hit",
        "retrieved_contexts": ["제8조 환불은 7일 이내 …"],
        "evidence": "제8조 …",
    },
]


def _llm(nodes, causes=None):
    return json.dumps({"causes": causes or [], "nodes": nodes}, ensure_ascii=False)


class TestCandidateTable:
    def test_drops_unavailable_and_heavy_modules(self):
        table = candidate_table(REGISTRY_NODES)
        # pass_*는 노드 없음과 같은 파이프라인이라 표에 없다(후보로 내면 hybrid 강제 규칙만 건드린다), flashrank는 로컬 모델
        assert "passage_reranker" not in table
        assert table["retrieval"]["vectordb"] == {"top_k": 5, "embedding_model": "openai"}
        # chat_fstring은 [{role, content}] 목록 프롬프트가 필요해 문자열 기본값이면 자리표시가 안 채워진다 (판 a4c78710 0/100)
        assert "chat_fstring" not in table["prompt_maker"]


class TestBuildPrompt:
    def test_prompt_lists_failures_and_table(self):
        prompt = build_rag_prompt("RAG", FAILURES[1:], candidate_table(REGISTRY_NODES))
        assert "S-RAG-021" in prompt and "조문을 받고도 잘못 적용" in prompt
        assert "hybrid_rrf" in prompt and "top_k" in prompt
        assert "JSON" in prompt


class TestParse:
    def test_scalar_parameter_becomes_list(self):
        text = _llm(
            [
                {
                    "node_type": "retrieval",
                    "candidates": [
                        {
                            "module_type": "bm25",
                            "parameters": {"top_k": 8},
                            "strength": "strong",
                            "based_on": ["S-RAG-007"],
                            "rationale": "r",
                        }
                    ],
                }
            ]
        )
        parsed = parse_rag_response(text)
        assert parsed["nodes"][0]["candidates"][0]["parameters"] == {"top_k": [8]}

    def test_rejects_missing_strength(self):
        text = _llm(
            [
                {
                    "node_type": "retrieval",
                    "candidates": [{"module_type": "bm25", "parameters": {}, "based_on": [], "rationale": "r"}],
                }
            ]
        )
        with pytest.raises(OptimizationError):
            parse_rag_response(text)


class TestCountCombos:
    def test_sums_per_node_and_multiplies_across_nodes(self):
        nodes = [
            {
                "node_type": "retrieval",
                "candidates": [
                    {"module_type": "vectordb", "parameters": {"top_k": [5, 8, 10], "embedding_model": ["openai"]}},
                    {"module_type": "bm25", "parameters": {"top_k": [5, 8]}},
                ],
            },
            {
                "node_type": "generator",
                "candidates": [
                    {"module_type": "openai_llm", "parameters": {"llm": ["a", "b"], "batch": [4]}},
                ],
            },
        ]
        assert count_combos(nodes) == 5 * 2

    def test_middle_node_counts_only_hybrid_retrieval(self):
        nodes = [
            {
                "node_type": "retrieval",
                "candidates": [
                    {"module_type": "vectordb", "parameters": {"top_k": [5, 8]}},
                    {"module_type": "hybrid_rrf", "parameters": {"top_k": [5, 8, 10]}},
                ],
            },
            {"node_type": "passage_reranker", "candidates": [{"module_type": "pass_reranker", "parameters": {}}]},
        ]
        assert count_combos(nodes) == 3


class TestBuildPlan:
    def _plan(self, nodes, **kw):
        return build_rag_plan(
            missing=["S-RAG-007"],
            causes=[{"scenario_id": "S-RAG-021", "cause": "instruction", "note": "n"}],
            nodes=nodes,
            table=candidate_table(REGISTRY_NODES),
            baseline_model="gpt-5.6-luna",
            **kw,
        )

    def test_unknown_module_dropped_and_defaults_filled(self):
        plan = self._plan(
            [
                {
                    "node_type": "retrieval",
                    "candidates": [
                        {
                            "module_type": "bm25",
                            "parameters": {"top_k": [8], "bogus": [1]},
                            "strength": "strong",
                            "based_on": ["S-RAG-007"],
                            "rationale": "r",
                        },
                        {
                            "module_type": "elastic",
                            "parameters": {},
                            "strength": "strong",
                            "based_on": [],
                            "rationale": "r",
                        },
                    ],
                }
            ]
        )
        retrieval = next(n for n in plan["nodes"] if n["node_type"] == "retrieval")
        bm25 = next(c for c in retrieval["candidates"] if c["module_type"] == "bm25")
        assert bm25["parameters"] == {"top_k": [8]}
        assert not any(c["module_type"] == "elastic" for c in retrieval["candidates"])

    def test_baseline_values_always_present(self):
        plan = self._plan(
            [
                {
                    "node_type": "retrieval",
                    "candidates": [
                        {
                            "module_type": "bm25",
                            "parameters": {"top_k": [8]},
                            "strength": "strong",
                            "based_on": [],
                            "rationale": "r",
                        },
                    ],
                }
            ]
        )
        by_node = {n["node_type"]: {c["module_type"]: c for c in n["candidates"]} for n in plan["nodes"]}
        assert 5 in by_node["retrieval"]["vectordb"]["parameters"]["top_k"]
        assert "fstring" in by_node["prompt_maker"]
        assert by_node["generator"]["openai_llm"]["parameters"]["llm"] == ["gpt-5.6-luna"]
        assert plan["estimated_combo_count"] == 2  # bm25 8 + vectordb 5
        assert plan["estimated_seconds"] == pytest.approx(2 * SECONDS_PER_COMBO)

    def test_same_module_candidates_are_merged(self):
        plan = self._plan(
            [
                {
                    "node_type": "retrieval",
                    "candidates": [
                        {
                            "module_type": "vectordb",
                            "parameters": {"top_k": [8]},
                            "strength": "strong",
                            "based_on": ["S-RAG-007"],
                            "rationale": "r",
                        },
                        {
                            "module_type": "vectordb",
                            "parameters": {"top_k": [10]},
                            "strength": "weak",
                            "based_on": [],
                            "rationale": "r",
                        },
                    ],
                }
            ]
        )
        retrieval = next(n for n in plan["nodes"] if n["node_type"] == "retrieval")
        vectordb = [c for c in retrieval["candidates"] if c["module_type"] == "vectordb"]
        assert len(vectordb) == 1
        assert vectordb[0]["parameters"]["top_k"] == [5, 8, 10]
        assert vectordb[0]["strength"] == "strong"

    def test_branches_map_causes_to_rag_nodes(self):
        plan = self._plan([])
        knobs = {b["cause"]: b["knob"] for b in plan["branches"]}
        assert knobs == {"retrieval_miss": "retrieval", "instruction": "prompt_maker"}

    def test_over_target_drops_weak_candidates_first(self):
        nodes = [
            {
                "node_type": "retrieval",
                "candidates": [
                    {
                        "module_type": "vectordb",
                        "parameters": {"top_k": list(range(1, 41))},
                        "strength": "strong",
                        "based_on": ["S-RAG-007"],
                        "rationale": "r",
                    },
                ],
            },
            {
                "node_type": "prompt_maker",
                "candidates": [
                    {
                        "module_type": "long_context_reorder",
                        "parameters": {},
                        "strength": "weak",
                        "based_on": [],
                        "rationale": "r",
                    },
                ],
            },
            {
                "node_type": "generator",
                "candidates": [
                    {
                        "module_type": "openai_llm",
                        "parameters": {"llm": ["gpt-5.4-mini"]},
                        "strength": "medium",
                        "based_on": ["S-RAG-021"],
                        "rationale": "r",
                    },
                ],
            },
        ]
        # 40 × (fstring + lcr = 2) × (luna + mini = 2) = 160 → weak(lcr) 제거 → 80
        plan = self._plan(nodes)
        assert plan["estimated_combo_count"] == 80
        assert [d["module_type"] for d in plan["deferred"]] == ["long_context_reorder"]
        assert any("보류" in n for n in plan["notes"])

    def test_over_target_trims_values_when_nothing_left_to_drop(self):
        nodes = [
            {
                "node_type": "retrieval",
                "candidates": [
                    {
                        "module_type": "vectordb",
                        "parameters": {"top_k": list(range(1, 121))},
                        "strength": "strong",
                        "based_on": ["S-RAG-007"],
                        "rationale": "r",
                    },
                ],
            },
        ]
        plan = self._plan(nodes)
        assert plan["estimated_combo_count"] <= 100
        retrieval = next(n for n in plan["nodes"] if n["node_type"] == "retrieval")
        assert 5 in retrieval["candidates"][0]["parameters"]["top_k"]  # 기준값은 잘리지 않는다


class TestSuggest:
    def test_retrieval_missing_failures_skip_llm(self):
        seen = {}

        def llm(system, user):
            seen["user"] = user
            return _llm([], causes=[{"scenario_id": "S-RAG-021", "cause": "instruction", "note": "n"}])

        plan = suggest_rag_plan(
            "RAG", FAILURES, table=candidate_table(REGISTRY_NODES), llm_call=llm, baseline_model="gpt-5.6-luna"
        )
        assert "S-RAG-007" not in seen["user"] and "S-RAG-021" in seen["user"]
        assert [b["cause"] for b in plan["branches"]] == ["retrieval_miss", "instruction"]

    def test_no_failures_raises(self):
        with pytest.raises(OptimizationError):
            suggest_rag_plan("RAG", [], table={}, llm_call=lambda s, u: "", baseline_model="m")


class TestExpandParameterGrid:
    def test_value_lists_become_separate_module_entries(self):
        req = PipelineConfigRequest(
            project_dir="x",
            qa_data_path="q",
            corpus_data_path="c",
            metrics=["faithfulness"],
            nodes=[
                {
                    "node_type": "retrieval",
                    "modules": [
                        {"module_type": "vectordb", "parameters": {"top_k": [5, 8], "embedding_model": ["openai"]}},
                    ],
                },
                {
                    "node_type": "generator",
                    "modules": [
                        {"module_type": "openai_llm", "parameters": {"llm": ["a", "b"], "batch": 4}},
                    ],
                },
            ],
        )
        out = expand_parameter_grid(req)
        retrieval = next(n for n in out.nodes if n.node_type == "retrieval")
        assert [m.parameters for m in retrieval.modules] == [
            {"top_k": 5, "embedding_model": "openai"},
            {"top_k": 8, "embedding_model": "openai"},
        ]
        generator = next(n for n in out.nodes if n.node_type == "generator")
        assert [m.parameters["llm"] for m in generator.modules] == ["a", "b"]
        assert generator.modules[0].parameters["batch"] == 4


class TestPlanCleanup:
    """실물 첫 호출(2026-09-03)에서 본 LLM 버릇 2가지를 규칙이 잡는다."""

    def _plan(self, nodes):
        return build_rag_plan(
            missing=[], causes=[], nodes=nodes, table=candidate_table(REGISTRY_NODES), baseline_model="gpt-5.6-luna"
        )

    def test_pass_modules_are_dropped_so_retrieval_is_not_forced_to_hybrid(self):
        plan = self._plan(
            [
                {
                    "node_type": "passage_reranker",
                    "candidates": [
                        {
                            "module_type": "pass_reranker",
                            "parameters": {},
                            "strength": "weak",
                            "based_on": [],
                            "rationale": "r",
                        },
                    ],
                },
                {
                    "node_type": "retrieval",
                    "candidates": [
                        {
                            "module_type": "bm25",
                            "parameters": {"top_k": [5, 8]},
                            "strength": "strong",
                            "based_on": [],
                            "rationale": "r",
                        },
                    ],
                },
            ]
        )
        assert not any(n["node_type"] == "passage_reranker" for n in plan["nodes"])
        assert plan["estimated_combo_count"] == 3  # bm25 2 + vectordb 5

    def test_generator_models_limited_to_allowed_list(self):
        plan = self._plan(
            [
                {
                    "node_type": "generator",
                    "candidates": [
                        {
                            "module_type": "openai_llm",
                            "parameters": {"llm": ["gpt-5-nano", "gpt-5.4-mini"]},
                            "strength": "weak",
                            "based_on": [],
                            "rationale": "r",
                        },
                    ],
                },
            ]
        )
        generator = next(n for n in plan["nodes"] if n["node_type"] == "generator")
        assert generator["candidates"][0]["parameters"]["llm"] == ["gpt-5.4-mini", "gpt-5.6-luna"]

    def test_prompt_text_is_not_a_knob(self):
        plan = self._plan(
            [
                {
                    "node_type": "prompt_maker",
                    "candidates": [
                        {
                            "module_type": "fstring",
                            "parameters": {"prompt": ["A", "B"]},
                            "strength": "strong",
                            "based_on": [],
                            "rationale": "r",
                        },
                    ],
                },
            ]
        )
        pm = next(n for n in plan["nodes"] if n["node_type"] == "prompt_maker")
        assert pm["candidates"][0]["parameters"]["prompt"] == ["P"]  # 표의 기본값 하나 — 화면이 자기 글로 바꾼다

    def test_generator_candidate_with_no_allowed_model_is_dropped(self):
        plan = self._plan(
            [
                {
                    "node_type": "generator",
                    "candidates": [
                        {
                            "module_type": "openai_llm",
                            "parameters": {"llm": ["gpt-5-nano"]},
                            "strength": "weak",
                            "based_on": [],
                            "rationale": "r",
                        },
                    ],
                },
            ]
        )
        generator = next(n for n in plan["nodes"] if n["node_type"] == "generator")
        assert generator["candidates"][0]["parameters"]["llm"] == ["gpt-5.6-luna"]

    def test_retrieval_candidates_inherit_missing_ids_as_evidence(self):
        plan = build_rag_plan(
            missing=["S-RAG-007", "S-RAG-009"],
            causes=[],
            table=candidate_table(REGISTRY_NODES),
            baseline_model="m",
            nodes=[
                {
                    "node_type": "retrieval",
                    "candidates": [
                        {
                            "module_type": "bm25",
                            "parameters": {"top_k": [8]},
                            "strength": "strong",
                            "based_on": [],
                            "rationale": "r",
                        },
                    ],
                }
            ],
        )
        retrieval = next(n for n in plan["nodes"] if n["node_type"] == "retrieval")
        bm25 = next(c for c in retrieval["candidates"] if c["module_type"] == "bm25")
        assert bm25["based_on"] == ["S-RAG-007", "S-RAG-009"]

    def test_middle_node_note_warns_baseline_retrieval_is_excluded(self):
        plan = self._plan(
            [
                {
                    "node_type": "passage_augmenter",
                    "candidates": [
                        {
                            "module_type": "prev_next_augmenter",
                            "parameters": {},
                            "strength": "medium",
                            "based_on": [],
                            "rationale": "r",
                        },
                    ],
                },
            ]
        )
        assert any("기준 구성" in n and "중간 노드" in n for n in plan["notes"])

    def test_node_emptied_by_deferral_is_removed(self):
        nodes = [
            {
                "node_type": "retrieval",
                "candidates": [
                    {
                        "module_type": "vectordb",
                        "parameters": {"top_k": list(range(1, 61))},
                        "strength": "strong",
                        "based_on": [],
                        "rationale": "r",
                    },
                ],
            },
            {
                "node_type": "prompt_maker",
                "candidates": [
                    {
                        "module_type": "long_context_reorder",
                        "parameters": {},
                        "strength": "weak",
                        "based_on": [],
                        "rationale": "r",
                    },
                ],
            },
        ]
        plan = self._plan(nodes)  # 60 × 2 = 120 → lcr 보류 → prompt_maker에는 fstring(기준)만 남는다
        assert all(n["candidates"] for n in plan["nodes"])

    def test_batch_is_not_a_knob(self):
        plan = self._plan(
            [
                {
                    "node_type": "generator",
                    "candidates": [
                        {
                            "module_type": "openai_llm",
                            "parameters": {"llm": ["gpt-5.4-mini"], "batch": [2, 4]},
                            "strength": "strong",
                            "based_on": [],
                            "rationale": "r",
                        },
                    ],
                },
            ]
        )
        generator = next(n for n in plan["nodes"] if n["node_type"] == "generator")
        assert generator["candidates"][0]["parameters"]["batch"] == [4]

    def test_table_excludes_modules_that_push_combo_near_3_minutes(self):
        """rankgpt·refine·tree_summarize는 +40초로 3분(조합당 속도 목표)에 걸린다 — 표에서 뺀다 (2026-09-03 실측)."""
        table = candidate_table(
            {
                "passage_reranker": [{"module_type": "rankgpt", "default_parameters": {}, "is_available": True}],
                "passage_compressor": [
                    {"module_type": "refine", "default_parameters": {}, "is_available": True},
                    {"module_type": "tree_summarize", "default_parameters": {}, "is_available": True},
                ],
                "query_expansion": [{"module_type": "query_decompose", "default_parameters": {}, "is_available": True}],
            }
        )
        assert "passage_reranker" not in table and "passage_compressor" not in table
        assert "query_decompose" in table["query_expansion"]  # +4초라 남긴다

    def test_table_excludes_non_openai_generators(self):
        table = candidate_table(
            {
                "generator": [
                    {"module_type": "llama_index_llm", "default_parameters": {}, "is_available": True},
                    {
                        "module_type": "openai_llm",
                        "default_parameters": {"llm": "gpt-5-nano", "batch": 4},
                        "is_available": True,
                    },
                ]
            }
        )
        assert list(table["generator"]) == ["openai_llm"]


class TestSlowLlmModules:
    """generator 밖에서 LLM을 부르는 모듈은 조합당 시간이 더 든다 (2026-09-03) — 표시·시간 가중치·weak면 제외."""

    TABLE = {
        "query_expansion": [
            {
                "module_type": "query_decompose",
                "default_parameters": {"llm": "openai", "model": "gpt-5-nano", "temperature": 0.7},
                "is_available": True,
            },
        ],
        "passage_compressor": [
            {
                "module_type": "refine",
                "default_parameters": {"llm": "openai", "model": "gpt-5-nano"},
                "is_available": True,
            },
        ],
        **REGISTRY_NODES,
    }

    def test_prompt_marks_slow_modules(self):
        prompt = build_rag_prompt("RAG", [], candidate_table(self.TABLE))
        assert "query_decompose" in prompt and "느림" in prompt
        line = next(text for text in prompt.splitlines() if "query_decompose" in text)
        assert "LLM 호출" in line

    def test_estimated_seconds_adds_weight_for_combos_containing_slow_module(self):
        plan = build_rag_plan(
            missing=[],
            causes=[],
            table=candidate_table(self.TABLE),
            baseline_model="m",
            nodes=[
                {
                    "node_type": "query_expansion",
                    "candidates": [
                        {
                            "module_type": "query_decompose",
                            "parameters": {"temperature": [0.5, 0.7]},
                            "strength": "strong",
                            "based_on": ["a"],
                            "rationale": "r",
                        },
                    ],
                }
            ],
        )
        from modules.m3.rag_plan_suggester import SLOW_MODULE_SECONDS

        # 조합 = query_decompose 2 × (retrieval 1 · prompt_maker 1 · generator 1) = 2, 전부 query_decompose 포함
        assert plan["estimated_combo_count"] == 2
        assert plan["estimated_seconds"] == pytest.approx(
            2 * SECONDS_PER_COMBO + 2 * SLOW_MODULE_SECONDS[("query_expansion", "query_decompose")]
        )
        assert any("느림" in n for n in plan["notes"])

    def test_weak_slow_candidate_is_dropped_even_under_target(self):
        plan = build_rag_plan(
            missing=[],
            causes=[],
            table=candidate_table(self.TABLE),
            baseline_model="m",
            nodes=[
                {
                    "node_type": "query_expansion",
                    "candidates": [
                        {
                            "module_type": "query_decompose",
                            "parameters": {},
                            "strength": "weak",
                            "based_on": [],
                            "rationale": "r",
                        },
                    ],
                }
            ],
        )
        assert not any(n["node_type"] == "query_expansion" for n in plan["nodes"])
        assert [d["module_type"] for d in plan["deferred"]] == ["query_decompose"]
