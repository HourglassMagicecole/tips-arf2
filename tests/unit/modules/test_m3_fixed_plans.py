"""고정 계획(SPEC_m3-fixed-plans) — RAG 조합×청크 전개, 기준 구성 조합, 계획 파일 로더·조회 API."""

from pathlib import Path

from fastapi.testclient import TestClient

from app.main import app
from modules.m3.fixed_plans import load_fixed_plan
from modules.m3.rag_plan_suggester import baseline_combo, expand_parameter_grid
from modules.m3.rag_track_data import assign_chunk_combos, build_corpus_rows
from modules.m3.schemas import ModuleSelection, NodeSelection, PipelineConfigRequest
from modules.m3.service import M3Service

DOCS = Path(__file__).resolve().parents[3] / "seed-data/kolas/documents"


def _pipeline(nodes) -> PipelineConfigRequest:
    return PipelineConfigRequest(
        nodes=nodes, metrics=["retrieval_f1"], project_dir="/tmp/p", qa_data_path="qa", corpus_data_path="corpus"
    )


def _combo(top_k: int) -> PipelineConfigRequest:
    return _pipeline(
        [
            NodeSelection(
                node_type="retrieval", modules=[ModuleSelection(module_type="vectordb", parameters={"top_k": top_k})]
            ),
            NodeSelection(
                node_type="generator", modules=[ModuleSelection(module_type="openai_llm", parameters={"llm": "x"})]
            ),
        ]
    )


class TestAssignChunkCombos:
    def test_paths_chunk_size_and_dedupe(self):
        # 청크 2000은 청크가 10개라 top_k 10과 15가 같은 검색 → 하나만 남는다. 500·1000에서는 둘 다 남는다
        chunk_data = {500: ("qa500", "c500", 35), 2000: ("qa2000", "c2000", 10)}
        out = assign_chunk_combos([_combo(10), _combo(15)], chunk_data)
        assert [(c.chunk_size, c.qa_data_path, c.corpus_data_path) for c in out] == [
            (500, "qa500", "c500"),
            (500, "qa500", "c500"),
            (2000, "qa2000", "c2000"),
        ]
        assert all(c.baseline is None for c in out)

    def test_baseline_repeats_use_500_and_flag(self):
        chunk_data = {1000: ("qa1000", "c1000", 21), 500: ("qa500", "c500", 35)}
        out = assign_chunk_combos([_combo(5)], chunk_data, baseline_repeats=3, baseline=_combo(5))
        tail = out[-3:]
        assert len(out) == 5 and all(
            c.baseline is True and c.chunk_size == 500 and c.qa_data_path == "qa500" for c in tail
        )
        assert out[0].baseline is None


def test_baseline_combo_is_vectordb_k5_fstring_openai_with_model():
    base = baseline_combo(_combo(3), "gpt-5.6-luna")
    by = {n.node_type: n.modules[0] for n in base.nodes}
    assert by["retrieval"].module_type == "vectordb" and by["retrieval"].parameters["top_k"] == 5
    assert by["prompt_maker"].module_type == "fstring"
    assert by["generator"].parameters["llm"] == "gpt-5.6-luna"


class TestFixedPlanFiles:
    def test_all_five_axes_load_with_sha(self):
        for track, axis in (
            ("rag", "RAG"),
            ("llm", "사고 과정"),
            ("llm", "프롬프트"),
            ("llm", "보안"),
            ("llm", "RED팀"),
        ):
            got = load_fixed_plan(track, axis)
            assert got and len(got["sha256"]) == 64 and got["category"] == axis, (track, axis)
        assert load_fixed_plan("llm", "없는축") is None

    def test_llm_plans_have_five_instructions_and_three_verbosities(self):
        for axis in ("사고 과정", "프롬프트", "보안", "RED팀"):
            plan = load_fixed_plan("llm", axis)["plan"]
            assert len(plan["instructions"]) == 5 and plan["verbosities"] == ["", "low", "high"]
            assert plan["baseline_repeats"] == 4 and plan["models"] == ["gpt-5.6-luna"]

    def test_rag_plan_expands_to_about_100_combos(self):
        """RAG 계획: 4모듈 × top_k 5 × 청크 3 × 모델 2 → 합치기 후 100 초과, 필터·LLM 보조 모듈 없음."""
        plan = load_fixed_plan("rag", "RAG")["plan"]
        pipeline = expand_parameter_grid(_pipeline(plan["nodes"]))
        docs = {p.name: p.read_text(encoding="utf-8") for p in sorted(DOCS.glob("*.md"))}
        chunk_data = {
            size: (
                f"qa{size}",
                f"c{size}",
                len(build_corpus_rows(docs, chunk_size=size, chunk_overlap=plan["chunk_overlap"])),
            )
            for size in plan["chunk_sizes"]
        }
        combos = M3Service(None, None, None).build_combination_requests(pipeline)
        out = assign_chunk_combos(
            combos, chunk_data, plan["baseline_repeats"], baseline_combo(pipeline, "gpt-5.6-luna")
        )
        node_types = {n.node_type for c in out for n in c.nodes}
        assert node_types == {"retrieval", "prompt_maker", "generator"}
        assert 100 <= len(out) <= 130, len(out)
        assert sum(1 for c in out if c.baseline) == 3

    def test_route_returns_plan_and_404(self):
        client = TestClient(app)
        ok = client.get("/api/v1/m3/fixed-plans/llm/보안")
        assert ok.status_code == 200 and ok.json()["data"]["plan"]["instructions"]
        assert client.get("/api/v1/m3/fixed-plans/llm/없는축").status_code == 404
        assert client.get("/api/v1/m3/fixed-plans/xxx/보안").status_code == 400
