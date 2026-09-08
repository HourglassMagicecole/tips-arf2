"""AutoRAG 버그 땜질 — 우리 진입점(core.autorag_cli)에서 evaluate 전에 바꿔 끼운다.

similarity_percentile_cutoff(passage_filter)가 행마다 결과를 `zip(ids, contents, scores, sim)`으로
묶어 놓고 `contents, ids, scores, _ = zip(*…)`로 풀어 **retrieved_ids에 본문, retrieved_contents에 ID**가
들어간다. 뒤에 오는 window_replacement는 ID로 corpus를 다시 찾다 "doc_id: <본문> not found"로 죽고,
fstring 같은 노드는 ID만 든 프롬프트로 조용히 끝까지 돈다(점수 무의미). 2026-09-07 판 fb095e45 실측.
설치된 0.3.21과 최신 0.3.25 모두 같은 줄이라 업그레이드로는 안 풀린다. 버전을 올리면 이 파일이 아직 필요한지 본다.
"""

from __future__ import annotations


def _row_pure_fixed(
    query_embedding,
    content_embeddings: list[list[float]],
    content_list: list[str],
    ids_list: list[str],
    scores_list: list[float],
    percentile: float,
) -> tuple[list[str], list[str], list[float]]:
    """원본 __row_pure와 같되 zip 순서대로 (id, content, score)로 푼다."""
    from autorag.nodes.passagefilter import similarity_percentile_cutoff as mod

    num_top_k = int(len(content_embeddings) * percentile) or 1
    similarities = [mod.calculate_cosine_similarity(query_embedding, x) for x in content_embeddings]
    ranked = sorted(
        zip(ids_list, content_list, scores_list, similarities, strict=True), key=lambda x: x[3], reverse=True
    )
    id_result, content_result, score_result, _ = zip(*ranked[:num_top_k], strict=True)
    return list(content_result), list(id_result), list(score_result)


def apply() -> None:
    from autorag.nodes.passagefilter.similarity_percentile_cutoff import SimilarityPercentileCutoff

    # 이름 맹글링된 private staticmethod를 통째로 바꾼다 — 호출부(_pure)가 self.__row_pure로 부른다
    SimilarityPercentileCutoff._SimilarityPercentileCutoff__row_pure = staticmethod(_row_pure_fixed)
