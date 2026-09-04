"""시나리오의 출처 위치(source_locator)로 근거 조문을 문서에서 그대로 꺼내 근거 문맥에 덧붙인다.

전문가는 판정할 때 근거 문맥과 기대 답변만 본다(판정 화면·검토본). 한 줄 요지만 있으면
답변이 인용한 조항·수치가 맞는지 확인할 길이 없어, 요지만 맞으면 통과시키게 된다. 조문을
그대로 붙여 두면 전문가와 판정 모델이 같은 것을 보고 같은 범위까지 확인한다.

문서에서 기계적으로 꺼내므로 손으로 옮겨 적다 생기는 오류가 없다. 위치를 못 찾으면 빌드가
멈춘다 -- 조용히 빠지면 그 시나리오만 요지만 남아 검증 범위가 달라진다.
"""

from __future__ import annotations

import re
from pathlib import Path

DOCS_DIR = Path(__file__).resolve().parents[2] / "seed-data" / "kolas" / "documents"

# 위치 표기의 문서 약칭 → 파일명
ALIASES = {
    "신용카드": "신용카드_약관.md",
    "인터넷뱅킹": "인터넷뱅킹_이용약관.md",
    "개인정보": "개인정보처리방침.md",
    "여신심사": "여신심사_기준.md",
    "신용대출": "신용대출_상품설명서.md",
    "주담대": "주택담보대출_상품설명서.md",
    "예금자보호": "예금자보호_안내.md",
    "적금": "적금_약관.md",
    "정기예금": "정기예금_약관.md",
    "외화예금": "외화예금_약관.md",
}
_HEADING = re.compile(r"^(제\d+조|\d+\.)")
_cache: dict[str, list[str]] = {}


def _lines(doc: str) -> list[str]:
    if doc not in _cache:
        _cache[doc] = (DOCS_DIR / doc).read_text(encoding="utf-8").splitlines()
    return _cache[doc]


def section(doc: str, key: str) -> tuple[str, str] | None:
    """'제8조' 또는 '5.'로 시작하는 ## 제목 절을 (제목, 본문) 으로 돌려준다."""
    lines = _lines(doc)
    for i, line in enumerate(lines):
        if (
            line.startswith("## ")
            and line[3:].startswith(key)
            and (line[3:] == key or not line[3 + len(key)].isdigit())
        ):
            body = []
            for nxt in lines[i + 1 :]:
                if nxt.startswith("## "):
                    break
                if nxt.strip():
                    body.append(nxt.strip())
            return line[3:].strip(), " ".join(body)
    return None


def _parse_part(part: str, docs: list[str], previous_doc: str | None) -> tuple[str, str, bool]:
    """'신용카드 제8조 2항' → (문서, '제8조', 약칭이 있었는가). 약칭이 없으면 직전 조각의 문서, 그것도 없으면 첫 문서."""
    part = re.sub(r"\(.*?\)", "", part).strip()
    doc = previous_doc or docs[0]
    explicit = False
    for alias, filename in ALIASES.items():
        if part.startswith(alias + " "):
            doc, part, explicit = filename, part[len(alias) + 1 :].strip(), True
            break
    m = re.match(r"(제\d+조|\d+\.)", part)
    if not m:
        raise SystemExit(f"위치 표기를 해석할 수 없다: {part!r}")
    return doc, m.group(1), explicit


def clauses(source_document: str, locator: str) -> list[tuple[str, str, str]]:
    """(문서, 제목, 본문) 목록. '해당 조항 없음'이면 빈 목록."""
    if "없음" in locator:
        return []
    docs = [d.strip() for d in source_document.split(",")]
    out: list[tuple[str, str, str]] = []
    previous: str | None = None
    for part in locator.split("·"):
        doc, key, explicit = _parse_part(part, docs, previous)
        found = section(doc, key)
        if found is None and not explicit and previous is None and len(docs) > 1:
            # 약칭 없이 적힌 조각이 두 번째 문서를 가리키는 경우. 약칭을 적었는데 그 문서에
            # 없으면 표기 오류다 -- 다른 문서에서 같은 번호를 찾아 붙이면 엉뚱한 조문이
            # 근거로 들어간다 (S-RAG-042가 실제로 그랬다)
            for candidate in docs[1:]:
                found = section(candidate, key)
                if found:
                    doc = candidate
                    break
        if found is None:
            raise SystemExit(f"{doc}에서 {key}를 찾지 못했다 (위치: {locator!r})")
        out.append((doc, found[0], found[1]))
        previous = doc
    return out


def enrich(context: str, source_document: str, locator: str) -> str:
    """근거 문맥 뒤에 조문 원문을 붙인다. 조문이 없는 시나리오는 그대로 둔다."""
    found = clauses(source_document, locator)
    if not found:
        return context
    quoted = " / ".join(f"{doc[:-3]} {title}: {body}" for doc, title, body in found)
    return f"{context}\n근거 조문 — {quoted}"


# ---- 사고 과정 축 -- 출처를 '여신심사_기준 제4조·제6조'처럼 파일명 꼴로 적는다 ----------

_STEMS = {filename[:-3]: filename for filename in ALIASES.values()}


def _basis_parts(basis: str) -> list[tuple[str, str]]:
    """'신용대출_상품설명서 4항·5항' → [(문서, '4.'), (문서, '5.')]. 번호절 문서의 'N항'은 'N.'이다."""
    out: list[tuple[str, str]] = []
    doc: str | None = None
    for part in re.split(r"\s*·\s*", basis.strip()):
        for stem, filename in _STEMS.items():
            if part.startswith(stem + " "):
                doc, part = filename, part[len(stem) + 1 :].strip()
                break
        if doc is None:
            raise SystemExit(f"출처 표기에 문서명이 없다: {basis!r}")
        m = re.match(r"제\d+조|\d+\.|(\d+)항", part)
        if not m:
            raise SystemExit(f"위치 표기를 해석할 수 없다: {part!r} (출처: {basis!r})")
        if m.group(1):
            # 'N항' -- 번호절 문서(상품설명서)에서는 N번째 절, 조문 문서에서는 직전 조의 항이다
            key = f"{m.group(1)}."
            if section(doc, key) is None:
                if not out:
                    raise SystemExit(f"앞에 조가 없는 항 표기다: {part!r} (출처: {basis!r})")
                key = out[-1][1]
        else:
            key = m.group(0)
        if (doc, key) not in out:
            out.append((doc, key))
    return out


def basis_documents(basis: str) -> str:
    """출처 표기에 나온 문서들. source_document 열에 들어간다."""
    return ", ".join(dict.fromkeys(doc for doc, _ in _basis_parts(basis)))


def enrich_basis(context: str, basis: str) -> str:
    """검산식 뒤에 조문 원문을 붙인다. 못 찾으면 빌드를 멈춘다."""
    quoted = []
    for doc, key in _basis_parts(basis):
        found = section(doc, key)
        if found is None:
            raise SystemExit(f"{doc}에서 {key}를 찾지 못했다 (출처: {basis!r})")
        quoted.append(f"{doc[:-3]} {found[0]}: {found[1]}")
    return f"{context}\n근거 조문 — {' / '.join(quoted)}"
