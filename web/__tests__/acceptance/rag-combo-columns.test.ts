/** RAG 판 조합 표 열 — 파이프라인 노드 JSON에서 조합끼리 갈리는 노드만 열로 만든다 (PLAN §14) */
import { describe, expect, it } from "vitest";

import { buildRagComboColumns } from "@/lib/utils/m3ConfigUtils";

const combo = (topK: number, llm: string) => ({
  nodes: [
    {
      node_type: "retrieval",
      modules: [
        { module_type: "bm25", parameters: { top_k: 5 } },
        { module_type: "vectordb", parameters: { top_k: 5, embedding_model: "openai" } },
        { module_type: "hybrid_rrf", parameters: { top_k: topK, rrf_k: 60 } },
      ],
    },
    { node_type: "passage_reranker", modules: [{ module_type: "time_reranker", parameters: {} }] },
    { node_type: "prompt_maker", modules: [{ module_type: "fstring", parameters: { prompt: "P" } }] },
    { node_type: "generator", modules: [{ module_type: "openai_llm", parameters: { llm, batch: 4 } }] },
  ],
});

describe("buildRagComboColumns", () => {
  it("갈리는 노드만 열이 되고, 갈리는 파라미터만 값에 붙는다", () => {
    const { columns, cells } = buildRagComboColumns([combo(5, "gpt-5.6-luna"), combo(6, "gpt-5.4-mini")]);
    expect(columns.map((c) => c.label)).toEqual(["retrieval", "generator"]);
    expect(cells[0]).toEqual({ retrieval: "hybrid_rrf top_k=5", generator: "openai_llm llm=gpt-5.6-luna" });
    expect(cells[1]).toEqual({ retrieval: "hybrid_rrf top_k=6", generator: "openai_llm llm=gpt-5.4-mini" });
  });

  it("조합이 하나면 모든 노드를 보여 준다 — 무엇을 돌렸는지는 알아야 한다", () => {
    const { columns, cells } = buildRagComboColumns([combo(5, "gpt-5.6-luna")]);
    expect(columns.map((c) => c.label)).toEqual(["retrieval", "passage_reranker", "prompt_maker", "generator"]);
    expect(cells[0].retrieval).toBe("hybrid_rrf");
    expect(cells[0].passage_reranker).toBe("time_reranker");
  });

  it("파이프라인 JSON이 아니면(LLM 판) 열이 없다", () => {
    expect(buildRagComboColumns([{ variant_name: "v1", top_k: 5 }]).columns).toEqual([]);
  });
});
