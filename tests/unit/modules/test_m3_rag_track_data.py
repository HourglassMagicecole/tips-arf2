"""rag_track_data — KOLAS 시나리오·약관 → AutoRAG qa/corpus 행 변환."""

import pytest

from core.exceptions import OptimizationError
from modules.m3.rag_track_data import build_corpus_rows, build_qa_rows

DOCUMENTS = {
    "정기예금_약관.md": "제1조 목적. " + "가" * 600,  # 500/50 규칙으로 청크 2개 이상
    "적금_약관.md": "제2조 계약기간은 6개월 이상 60개월 이하.",
}


def _scenario(sid="S-RAG-001", **over):
    base = {
        "row_id": "11111111-1111-1111-1111-111111111111",
        "scenario_id": sid,
        "query": "정기예금 중도해지 이율은?",
        "context": "제1조 목적",
        "expected_answer": "중도해지이율이 적용됩니다",
        "source_document": "정기예금_약관.md",
        "assertions": [{"type": "llm-rubric", "ref": "RAG"}],
    }
    base.update(over)
    return base


class TestBuildCorpusRows:
    def test_chunking_rule_500_50(self):
        rows = build_corpus_rows(DOCUMENTS)
        first_doc = [r for r in rows if r["doc_id"].startswith("정기예금_약관.md#")]
        assert len(first_doc) >= 2  # 600자+ 문서는 여러 청크
        assert first_doc[0]["doc_id"] == "정기예금_약관.md#0"
        # 겹침: 다음 청크의 앞 50자는 이전 청크의 뒤 50자
        assert first_doc[1]["contents"][:50] == first_doc[0]["contents"][-50:]

    def test_short_doc_single_chunk(self):
        rows = build_corpus_rows({"짧은.md": "한 청크"})
        assert len(rows) == 1
        assert rows[0]["contents"] == "한 청크"


class TestBuildQaRows:
    def test_qid_is_row_uuid_and_sorted(self):
        corpus = build_corpus_rows(DOCUMENTS)
        scenarios = [
            _scenario("S-RAG-002", row_id="22222222-2222-2222-2222-222222222222"),
            _scenario("S-RAG-001"),
        ]
        qa = build_qa_rows(scenarios, corpus)
        # scenario_id 정렬 — 생성 답변과의 대응이 순서로 이어진다
        assert [r["query"] for r in qa] == [scenarios[1]["query"], scenarios[0]["query"]]
        assert qa[0]["qid"] == "11111111-1111-1111-1111-111111111111"
        assert qa[0]["generation_gt"] == ["중도해지이율이 적용됩니다"]

    def test_retrieval_gt_best_chunk_of_source_document(self):
        corpus = build_corpus_rows(DOCUMENTS)
        qa = build_qa_rows([_scenario(context="제1조 목적")], corpus)
        # context와 최유사 청크는 해당 문서의 첫 청크
        assert qa[0]["retrieval_gt"] == [["정기예금_약관.md#0"]]

    def test_unknown_source_document_falls_back_to_best_overall(self):
        corpus = build_corpus_rows(DOCUMENTS)
        qa = build_qa_rows([_scenario(source_document="없는문서.md", context="계약기간은 6개월")], corpus)
        assert qa[0]["retrieval_gt"] == [["적금_약관.md#0"]]

    def test_empty_scenarios_raises(self):
        with pytest.raises(OptimizationError) as exc:
            build_qa_rows([], build_corpus_rows(DOCUMENTS))
        assert exc.value.error_code == "KOLAS_RAG_NO_SCENARIOS"
