/** LLM을 부르는 노드(query_expansion·rankgpt·compressor)는 조합당 시간이 더 든다 — 폼 표시와 예상 시간 (PLAN §14) */
import { describe, expect, it } from "vitest";

import { SECONDS_PER_COMBO, estimatePipelineSeconds, slowModuleSeconds } from "@/lib/utils/m3ConfigUtils";

describe("slow LLM modules", () => {
  it("느린 모듈은 조합당 추가 초를 알고, 아닌 모듈은 0이다", () => {
    expect(slowModuleSeconds("query_expansion", "query_decompose")).toBeGreaterThan(0);
    expect(slowModuleSeconds("passage_reranker", "rankgpt")).toBeGreaterThan(0);
    expect(slowModuleSeconds("retrieval", "vectordb")).toBe(0);
  });

  it("예상 시간 = 조합 수 × 기준 + 느린 모듈이 든 조합 수 × 가중치", () => {
    const nodes = [
      { node_type: "retrieval", modules: [{ module_type: "vectordb", parameters: { top_k: [5, 8] } }] },
      {
        node_type: "passage_reranker",
        modules: [
          { module_type: "rankgpt", parameters: { llm: ["openai"], model: ["gpt-5-nano"] } },
          { module_type: "pass_reranker", parameters: {} },
        ],
      },
    ];
    // 중간 노드가 있어 retrieval(hybrid 없음)은 1, reranker 2 → 조합 2. rankgpt가 든 조합은 그중 절반
    const total = 2;
    const rankgptShare = total * (1 / 2);
    expect(estimatePipelineSeconds(nodes)).toBe(
      total * SECONDS_PER_COMBO + rankgptShare * slowModuleSeconds("passage_reranker", "rankgpt")
    );
  });
});
