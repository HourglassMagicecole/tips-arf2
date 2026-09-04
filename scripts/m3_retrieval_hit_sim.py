"""검색 축(top_k × chunk_size) 적중률 실측 — PLAN_m3-kolas-redesign §13 확정 근거.

운영 test-agent와 같은 임베딩(text-embedding-3-small)·같은 분할기로 seed 문서를 잘라,
시나리오 query로 검색했을 때 "context의 근거 조문 전문이 top-k 청크 안에 있는가"를 센다.
2026-09-03 실측에서 053·079의 상위 5개가 M2(c28bc02b) retrieved_contexts와 순서까지 일치했다.

실행(호스트엔 openai·splitter 없음):
    docker compose exec -T api python scripts/m3_retrieval_hit_sim.py
`targets()`·`article_map()`은 제안기의 '검색 누락' 판별 규칙과 같은 해석이다(§13 확정 — 원인 판별 분담).
"""

import csv
import sys
from pathlib import Path

import numpy as np
from langchain_text_splitters import RecursiveCharacterTextSplitter
from openai import OpenAI

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from modules.m3.retrieval_miss import article_map, parse_refs  # noqa: E402

targets = parse_refs

MODEL = "text-embedding-3-small"
DOC_DIR = "seed-data/kolas/documents"
KS = (3, 5, 8, 10, 15)
CHUNK_SIZES = (200, 300, 500, 800, 1000, 2000)
FOCUS = ("S-CT-019", "S-CT-033", "S-CT-034", "S-CT-053", "S-CT-054", "S-CT-056", "S-CT-058", "S-CT-066", "S-CT-079")


def main() -> None:
    client = OpenAI()
    docs = {f.stem: f.read_text(encoding="utf-8") for f in sorted(Path(DOC_DIR).glob("*.md"))}
    articles = {k: article_map(v) for k, v in docs.items()}
    cache: dict[str, np.ndarray] = {}

    def embed(texts: list[str]) -> np.ndarray:
        todo = [t for t in texts if t not in cache]
        for i in range(0, len(todo), 100):
            batch = todo[i : i + 100]
            for t, item in zip(batch, client.embeddings.create(input=batch, model=MODEL).data, strict=True):
                cache[t] = np.array(item.embedding, dtype=np.float32)
        m = np.stack([cache[t] for t in texts])
        return m / np.linalg.norm(m, axis=1, keepdims=True)

    axes = {}
    for axis in ("ct", "rag"):
        with open(f"seed-data/kolas/scenarios_{axis}100.csv", encoding="utf-8-sig") as fh:
            rows = list(csv.DictReader(fh))
        axes[axis] = [(r["scenario_id"], r["query"], t) for r in rows if (t := targets(r["context"], articles))]
        print(f"{axis}: 조문 참조 해석됨 {len(axes[axis])}/{len(rows)}")
    queries = {axis: embed([q for _, q, _ in scen]) for axis, scen in axes.items()}

    print(f"\n{'chunk':>6}{'청크수':>5} | " + " | ".join(f"{a} k={k:<2}" for a in axes for k in KS))
    ranks_by_cs = {}
    for cs in CHUNK_SIZES:
        splitter = RecursiveCharacterTextSplitter(chunk_size=cs, chunk_overlap=50)
        chunks = [c for t in docs.values() for c in splitter.split_text(t)]
        sims = {axis: queries[axis] @ embed(chunks).T for axis in axes}
        cells = []
        for axis, scen in axes.items():
            order = np.argsort(-sims[axis], axis=1)
            ranks = {}
            for i, (sid, _, tg) in enumerate(scen):
                ranks[sid] = next(
                    (
                        r
                        for r in range(1, len(chunks) + 1)
                        if all(any(articles[d][n] in chunks[j] for j in order[i][:r]) for d, n in tg)
                    ),
                    0,
                )
            if axis == "ct":
                ranks_by_cs[cs] = ranks
            cells += [f"{sum(1 for v in ranks.values() if 0 < v <= k) / len(ranks) * 100:7.0f}" for k in KS]
        print(f"{cs:>6}{len(chunks):>5} | " + " | ".join(cells))

    print("\nM2 검색 누락 건: 정답 조문이 몇 등에서 잡히나 (0=없음)")
    print(f"{'시나리오':<10}" + "".join(f"{'c' + str(cs):>7}" for cs in CHUNK_SIZES))
    for sid in FOCUS:
        print(f"{sid:<10}" + "".join(f"{ranks_by_cs[cs].get(sid, '-'):>7}" for cs in CHUNK_SIZES))


if __name__ == "__main__":
    main()
