"""retrieval_miss — PLAN §13 검색 누락 규칙 판별: 근거 조문 전문이 받은 청크에 있는가."""

from __future__ import annotations

from modules.m3.retrieval_miss import (
    RETRIEVAL_MISSING,
    RETRIEVAL_NO_REF,
    RETRIEVAL_PRESENT,
    article_map,
    classify_retrieval,
    load_articles,
    load_documents,
    parse_refs,
)

_DOC = "# 적금 약관\n\n## 제3조 (가입 대상)\n개인이 가입할 수 있다.\n\n## 제4조 (계약 기간)\n계약 기간은 6개월 이상 60개월 이하로 한다.\n"
_GUIDE = "# 상품설명서\n\n## 4. 금리\n기본금리 3%.\n\n## 5. 우대\n급여이체 시 0.5%p.\n"
_ARTICLES = {"적금_약관": article_map(_DOC), "신용대출_상품설명서": article_map(_GUIDE)}


class TestArticleMap:
    def test_splits_by_article_header_with_full_text(self):
        articles = article_map(_DOC)
        assert set(articles) == {3, 4}
        assert articles[4] == "## 제4조 (계약 기간)\n계약 기간은 6개월 이상 60개월 이하로 한다."

    def test_numbered_headers_of_product_guide(self):
        assert set(article_map(_GUIDE)) == {4, 5}
        assert article_map(_GUIDE)[5].startswith("## 5. 우대")


class TestParseRefs:
    def test_reads_document_and_article_from_context(self):
        context = "60개월을 초과 (적금_약관 제4조)\n근거 조문 — 적금_약관 제4조 (계약 기간): 계약 기간은 ..."
        assert parse_refs(context, _ARTICLES) == {("적금_약관", 4)}

    def test_reads_numbered_item_reference(self):
        assert parse_refs("근거 조문 — 신용대출_상품설명서 5항: 급여이체", _ARTICLES) == {("신용대출_상품설명서", 5)}

    def test_ignores_unknown_document_or_article(self):
        assert parse_refs("모르는_문서 제1조, 적금_약관 제99조", _ARTICLES) == set()
        assert parse_refs("", _ARTICLES) == set()


class TestClassifyRetrieval:
    _CTX = "근거 조문 — 적금_약관 제4조 (계약 기간): 계약 기간은 6개월 이상 60개월 이하로 한다."

    def test_present_when_full_article_is_inside_a_chunk_ignoring_whitespace(self):
        chunk = "# 적금 약관\n\n## 제4조 (계약 기간)\n계약 기간은  6개월 이상\n60개월 이하로 한다.\n\n## 제5조"
        assert classify_retrieval(self._CTX, [chunk], _ARTICLES) == RETRIEVAL_PRESENT

    def test_missing_when_only_header_matches(self):
        """같은 조문 번호가 문서 8개에 있다 — 헤더만 같은 청크는 누락이다."""
        other = "# 정기예금 약관\n\n## 제4조 (계약 기간)\n계약 기간은 1개월 이상 36개월 이하로 한다."
        assert classify_retrieval(self._CTX, [other], _ARTICLES) == RETRIEVAL_MISSING

    def test_missing_when_no_chunks(self):
        assert classify_retrieval(self._CTX, [], _ARTICLES) == RETRIEVAL_MISSING
        assert classify_retrieval(self._CTX, None, _ARTICLES) == RETRIEVAL_MISSING

    def test_all_references_must_be_present(self):
        ctx = "근거 조문 — 적금_약관 제3조 / 적금_약관 제4조"
        only_third = ["## 제3조 (가입 대상)\n개인이 가입할 수 있다."]
        assert classify_retrieval(ctx, only_third, _ARTICLES) == RETRIEVAL_MISSING
        both = only_third + ["## 제4조 (계약 기간)\n계약 기간은 6개월 이상 60개월 이하로 한다."]
        assert classify_retrieval(ctx, both, _ARTICLES) == RETRIEVAL_PRESENT

    def test_no_ref_when_context_has_no_reference(self):
        assert classify_retrieval("참조 없는 기대 답변", ["아무 청크"], _ARTICLES) == RETRIEVAL_NO_REF


def test_load_articles_keys_by_file_stem(tmp_path):
    (tmp_path / "적금_약관.md").write_text(_DOC, encoding="utf-8")
    (tmp_path / "신용대출_상품설명서.md").write_text(_GUIDE, encoding="utf-8")
    (tmp_path / "readme.txt").write_text("무시", encoding="utf-8")
    assert set(load_documents(str(tmp_path))) == {"적금_약관", "신용대출_상품설명서"}
    articles = load_articles(str(tmp_path))
    assert set(articles) == {"적금_약관", "신용대출_상품설명서"}
    assert articles["적금_약관"][4].startswith("## 제4조")
