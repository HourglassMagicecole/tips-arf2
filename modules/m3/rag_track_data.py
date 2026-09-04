"""RAG 판 데이터 준비 — KOLAS 시나리오·약관 문서를 AutoRAG qa/corpus 행으로 변환.

docs/plans/PLAN_m3-kolas-stage4.md Task A. parquet 직렬화·S3 업로드는
AutoRAGAdapter가 맡는다 (pandas는 어댑터에서만, fatal_implications #1).

규칙:
    - qid = KolasScenario의 DB UUID(row_id) — AutoRAG가 비UUID qid를 무작위로 바꾼다
    - qa 행 순서 = scenario_id 정렬 — 생성 답변과 시나리오의 대응은 순서로 잇는다
    - retrieval_gt = source_document 청크 중 context 최유사 1개 (근사 — 조합 랭킹은
      terra 통과율이 기준이라 검색 지표는 참고용)
    - 청킹은 어댑터 `_chunk_texts`와 같은 규칙(문자 슬라이스 500/50)

사용 규칙: 외부 라이브러리 직접 import 금지 / 예외는 OptimizationError / modules/m2 금지.
"""

from __future__ import annotations

from difflib import SequenceMatcher

from core.exceptions import OptimizationError


def _chunk_text(text: str, chunk_size: int, chunk_overlap: int) -> list[str]:
    """어댑터 `_chunk_texts`(autorag_adapter.py:1467-1482)와 같은 문자 슬라이스 규칙."""
    if len(text) <= chunk_size:
        return [text]
    chunks: list[str] = []
    start = 0
    while start < len(text):
        end = start + chunk_size
        chunks.append(text[start:end])
        if end >= len(text):
            break
        start = end - chunk_overlap
    return chunks


def build_corpus_rows(
    documents: dict[str, str],
    chunk_size: int = 500,
    chunk_overlap: int = 50,
) -> list[dict]:
    """문서들을 청크 행으로 편다. doc_id = '파일명#순번'."""
    rows: list[dict] = []
    for name in sorted(documents):
        for index, chunk in enumerate(_chunk_text(documents[name], chunk_size, chunk_overlap)):
            rows.append({"doc_id": f"{name}#{index}", "contents": chunk})
    return rows


def _best_chunk_id(context: str, source_document: str | None, corpus_rows: list[dict]) -> str:
    """context와 가장 닮은 청크. 우선 해당 문서 안에서, 문서를 모르면 전체에서."""
    candidates = [r for r in corpus_rows if source_document and r["doc_id"].startswith(f"{source_document}#")]
    if not candidates:
        candidates = corpus_rows
    return max(candidates, key=lambda r: SequenceMatcher(None, context or "", r["contents"]).ratio())["doc_id"]


def build_qa_rows(scenarios: list[dict], corpus_rows: list[dict]) -> list[dict]:
    """시나리오를 qa 행으로 변환한다. 필요 필드: row_id·scenario_id·query·context·
    expected_answer·source_document (load_kolas_scenarios_flat이 제공)."""
    if not scenarios:
        raise OptimizationError(
            message="qa를 만들 시나리오가 없습니다",
            error_code="KOLAS_RAG_NO_SCENARIOS",
            details={},
        )
    if not corpus_rows:
        raise OptimizationError(
            message="corpus 청크가 없습니다",
            error_code="KOLAS_RAG_NO_CORPUS",
            details={},
        )
    return [
        {
            "qid": s["row_id"],
            "query": s["query"],
            "retrieval_gt": [[_best_chunk_id(s.get("context") or "", s.get("source_document"), corpus_rows)]],
            "generation_gt": [s.get("expected_answer") or ""],
        }
        for s in sorted(scenarios, key=lambda s: s["scenario_id"])
    ]
