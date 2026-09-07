"""AutoRAG similarity_percentile_cutoff 열 뒤바뀜 땜질 (core/autorag_patches.py)."""

import pytest

autorag = pytest.importorskip("autorag")


def test_original_swaps_ids_and_contents_but_patched_does_not():
    from autorag.nodes.passagefilter.similarity_percentile_cutoff import SimilarityPercentileCutoff

    from core import autorag_patches

    q = [1.0, 0.0]
    embs = [[1.0, 0.0], [0.0, 1.0]]
    contents, ids, scores = ["본문A", "본문B"], ["doc#a", "doc#b"], [0.9, 0.8]

    original = SimilarityPercentileCutoff._SimilarityPercentileCutoff__row_pure
    c, i, s = original(q, embs, contents, ids, scores, 0.5)
    assert c == ["doc#a"] and i == ["본문A"]  # 버그 그대로면 이 검사가 통과한다 — 버전을 올려 실패하면 땜질을 뗀다

    autorag_patches.apply()
    c, i, s = SimilarityPercentileCutoff._SimilarityPercentileCutoff__row_pure(q, embs, contents, ids, scores, 0.5)
    assert c == ["본문A"] and i == ["doc#a"] and s == [0.9]


def test_cli_entry_applies_patch():
    from autorag.nodes.passagefilter.similarity_percentile_cutoff import SimilarityPercentileCutoff

    import core.autorag_cli  # noqa: F401 — import 시점에 apply()
    from core.autorag_patches import _row_pure_fixed

    assert SimilarityPercentileCutoff._SimilarityPercentileCutoff__row_pure is _row_pure_fixed
