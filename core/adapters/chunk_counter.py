"""chunk_size별 청크 수 — test-agent와 같은 분할기(RecursiveCharacterTextSplitter)로 센다.

PLAN §13 검색 축: `min(top_k, 청크 수)`가 같은 (top_k, chunk_size) 쌍은 하나로 합친다(chunk 2000은
청크 10개라 top_k 10과 15가 같다). 그 근거를 제안기에 주입하기 위한 어댑터 — modules/는 외부
라이브러리를 직접 import하지 않는다.
"""

from __future__ import annotations

from langchain_text_splitters import RecursiveCharacterTextSplitter


def count_chunks(documents: list[str], *, chunk_size: int, chunk_overlap: int = 50) -> int:
    splitter = RecursiveCharacterTextSplitter(chunk_size=chunk_size, chunk_overlap=chunk_overlap)
    return sum(len(splitter.split_text(doc)) for doc in documents)
