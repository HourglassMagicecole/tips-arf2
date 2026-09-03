"""검색 누락 규칙 판별 — 근거 조문 전문이 test-agent가 받은 청크에 들어 있는가 (PLAN §13).

제안기가 실패 원인을 가를 때 첫 갈래다: "조문을 못 받음"(검색 손잡이)과 "받고도 틀림"(지시·형식·
추론 손잡이, LLM에 위임)을 코드가 먼저 가른다. 헤더(`## 제N조`)만 비교하면 같은 번호 조문이 문서
8개에 있어 오탐이므로 반드시 전문을 공백 정규화해 비교한다. 조문(40~180자)은 어떤 chunk_size에서도
경계에서 잘리지 않아 전문 부분 문자열 비교가 안전하다 (2026-09-03 실측, scripts/m3_retrieval_hit_sim.py).

사용 규칙:
    - 외부 라이브러리 직접 import 금지
    - modules/m2/ import 절대 금지
"""

from __future__ import annotations

import re
from pathlib import Path

# 문서 헤더: 약관은 `## 제N조 (제목)`, 상품설명서는 `## N. 제목`
HDR = re.compile(r"^## (?:제(\d+)조|(\d+)\.)", re.M)
# 시나리오 context의 참조: `문서명 제N조` 또는 `문서명 N.`/`문서명 N항`. 문서명 = 파일 stem(`적금_약관`)
REF = re.compile(r"([가-힣A-Za-z0-9_]+?)\s+(?:제(\d+)조|(\d+)(?:\.|항))")

RETRIEVAL_MISSING = "missing"  # 근거 조문이 받은 청크에 없다 → 검색 손잡이
RETRIEVAL_PRESENT = "present"  # 조문을 받고도 실패 → LLM이 갈래를 가른다
RETRIEVAL_NO_REF = "no_ref"  # context에 조문 참조가 없다(검색 축 일부 등) → 이 갈래 건너뜀

Articles = dict[str, dict[int, str]]


def article_map(text: str) -> dict[int, str]:
    """헤더 기준으로 조문 번호 → 조문 전문(헤더 포함)."""
    matches = list(HDR.finditer(text))
    return {
        int(m.group(1) or m.group(2)): text[
            m.start() : (matches[i + 1].start() if i + 1 < len(matches) else len(text))
        ].strip()
        for i, m in enumerate(matches)
    }


def load_documents(doc_dir: str) -> dict[str, str]:
    """문서 폴더의 *.md를 파일 stem → 본문으로 읽는다."""
    return {f.stem: f.read_text(encoding="utf-8") for f in sorted(Path(doc_dir).glob("*.md"))}


def articles_from_documents(documents: dict[str, str]) -> Articles:
    return {stem: article_map(text) for stem, text in documents.items()}


def load_articles(doc_dir: str) -> Articles:
    """문서 폴더의 *.md를 파일 stem → 조문표로 읽는다."""
    return articles_from_documents(load_documents(doc_dir))


def parse_refs(context: str | None, articles: Articles) -> set[tuple[str, int]]:
    """context의 '문서명 제N조' 참조를 (문서 stem, 조문 번호) 집합으로. 모르는 문서·조문은 버린다."""
    return {
        (doc, int(a or b))
        for doc, a, b in REF.findall(context or "")
        if doc in articles and int(a or b) in articles[doc]
    }


def _normalize(text: str) -> str:
    return "".join(text.split())


def classify_retrieval(context: str | None, retrieved_contexts: list[str] | None, articles: Articles) -> str:
    """참조가 없으면 no_ref, 참조 전부의 전문이 청크 어딘가에 있으면 present, 하나라도 없으면 missing."""
    refs = parse_refs(context, articles)
    if not refs:
        return RETRIEVAL_NO_REF
    haystack = [_normalize(chunk) for chunk in (retrieved_contexts or [])]
    for doc, number in refs:
        needle = _normalize(articles[doc][number])
        if not any(needle in chunk for chunk in haystack):
            return RETRIEVAL_MISSING
    return RETRIEVAL_PRESENT
