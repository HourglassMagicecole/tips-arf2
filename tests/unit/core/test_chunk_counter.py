"""chunk_counter — test-agent와 같은 분할기로 chunk_size별 청크 수를 센다 (PLAN §13 검색 축 쌍 합치기 근거)."""

from __future__ import annotations

from core.adapters.chunk_counter import count_chunks

_DOCS = ["가" * 120 + "\n\n" + "나" * 120, "다" * 50]


def test_small_chunk_splits_documents():
    assert count_chunks(_DOCS, chunk_size=100, chunk_overlap=0) >= 4


def test_chunk_larger_than_every_document_gives_one_chunk_per_document():
    assert count_chunks(_DOCS, chunk_size=2000, chunk_overlap=50) == len(_DOCS)


def test_empty_documents_count_zero():
    assert count_chunks([], chunk_size=500, chunk_overlap=50) == 0
