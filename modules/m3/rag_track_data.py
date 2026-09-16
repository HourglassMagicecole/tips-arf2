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


def _dedupe_key(combo, chunk_count: int) -> str:
    """같은 조합으로 보는 기준: retrieval의 top_k를 min(top_k, 청크 수)로 바꾼 노드 JSON (LLM 트랙 §13과 같은 규칙)."""
    import json

    nodes = []
    for node in combo.nodes:
        mods = []
        for m in node.modules:
            params = dict(m.parameters)
            if node.node_type == "retrieval" and isinstance(params.get("top_k"), int):
                params["top_k"] = min(params["top_k"], chunk_count)
            mods.append({"module_type": m.module_type, "parameters": params})
        nodes.append({"node_type": node.node_type, "modules": mods})
    return json.dumps(nodes, sort_keys=True, ensure_ascii=False)


def assign_chunk_combos(
    combos: list, chunk_data: dict[int, tuple[str, str, int]], baseline_repeats: int = 0, baseline=None
) -> list:
    """조합 × 청크 크기 전개 (SPEC_m3-fixed-plans §1).

    chunk_data = {chunk_size: (qa_key, corpus_key, 청크 수)}. 조합마다 자기 청크의 데이터 경로와 chunk_size를 넣고,
    min(top_k, 청크 수)가 같아 실제로 같은 검색이 되는 (조합, 청크) 쌍은 하나만 남긴다.
    baseline이 있으면 baseline_repeats개를 뒤에 붙인다(baseline=True, 500이 있으면 500, 없으면 가장 작은 청크).
    """
    out = []
    for size in sorted(chunk_data):
        qa_key, corpus_key, count = chunk_data[size]
        seen: set[str] = set()  # 합치기는 같은 청크 안에서만 — 청크가 다르면 corpus가 달라 같은 검색이 아니다
        for combo in combos:
            key = _dedupe_key(combo, count)
            if key in seen:
                continue
            seen.add(key)
            out.append(
                combo.model_copy(update={"qa_data_path": qa_key, "corpus_data_path": corpus_key, "chunk_size": size})
            )
    if baseline is not None and baseline_repeats > 0:
        size = 500 if 500 in chunk_data else min(chunk_data)
        qa_key, corpus_key, _ = chunk_data[size]
        for _ in range(baseline_repeats):
            out.append(
                baseline.model_copy(
                    update={
                        "qa_data_path": qa_key,
                        "corpus_data_path": corpus_key,
                        "chunk_size": size,
                        "baseline": True,
                    }
                )
            )
    return out
