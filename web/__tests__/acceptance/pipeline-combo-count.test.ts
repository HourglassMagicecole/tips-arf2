/**
 * RAG 판 조합 수 세기 (PLAN §14) — 서버 전개와 같은 셈:
 * 노드별 (모듈마다 파라미터 값 개수의 곱을 더한 값)을 노드끼리 곱한다.
 * 중간 노드가 있으면 retrieval은 hybrid 모듈만 조합이 된다 (없으면 1 — 빌더가 hybrid를 주입).
 */
import { describe, expect, it } from "vitest";

import { countPipelineCombos } from "@/lib/utils/m3ConfigUtils";

describe("countPipelineCombos", () => {
  it("값마다 조합 하나 — 노드 안은 더하고 노드끼리 곱한다", () => {
    const result = countPipelineCombos([
      {
        node_type: "retrieval",
        modules: [
          { module_type: "bm25", parameters: { top_k: [3, 5, 8] } },
          { module_type: "vectordb", parameters: { top_k: [5], embedding_model: ["openai"] } },
        ],
      },
      { node_type: "prompt_maker", modules: [{ module_type: "fstring", parameters: { prompt: ["p"] } }] },
      {
        node_type: "generator",
        modules: [{ module_type: "openai_llm", parameters: { llm: ["a", "b"], batch: [4] } }],
      },
    ]);
    expect(result.total).toBe(4 * 1 * 2);
    expect(result.perNode).toEqual([
      { node_type: "retrieval", count: 4 },
      { node_type: "prompt_maker", count: 1 },
      { node_type: "generator", count: 2 },
    ]);
  });

  it("중간 노드가 있으면 retrieval은 hybrid만 센다", () => {
    const result = countPipelineCombos([
      {
        node_type: "retrieval",
        modules: [
          { module_type: "bm25", parameters: { top_k: [3, 5] } },
          { module_type: "hybrid_rrf", parameters: { top_k: [5, 8], rrf_k: [60] } },
        ],
      },
      { node_type: "passage_augmenter", modules: [{ module_type: "prev_next_augmenter", parameters: {} }] },
    ]);
    expect(result.total).toBe(2);
  });

  it("중간 노드가 있는데 hybrid가 없으면 retrieval은 1 (빌더가 hybrid를 주입)", () => {
    const result = countPipelineCombos([
      { node_type: "retrieval", modules: [{ module_type: "bm25", parameters: { top_k: [3, 5] } }] },
      { node_type: "passage_filter", modules: [{ module_type: "similarity_threshold_cutoff", parameters: { threshold: [0.4, 0.5] } }] },
    ]);
    expect(result.total).toBe(2);
  });
});
