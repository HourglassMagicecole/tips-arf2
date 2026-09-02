/** 지시 조합 → 변형 전개 (PLAN_m3-kolas-redesign.md §12 — 100조합 공식) */
import { describe, expect, it } from "vitest";

import { expandInstructionCombos } from "@/lib/utils/variantExpansion";

const INS = [
  { name: "D1", instruction: "지시1" },
  { name: "D2", instruction: "지시2" },
  { name: "D3", instruction: "지시3" },
];

describe("expandInstructionCombos", () => {
  it("공집합(기본)은 빼고, 부분집합을 크기순으로 전개한다", () => {
    const out = expandInstructionCombos("베이스", INS);
    expect(out).toHaveLength(7); // 2^3 - 1
    expect(out.slice(0, 3).map((v) => v.name)).toEqual(["D1", "D2", "D3"]);
    expect(out[3].name).toBe("D1+D2");
    expect(out[6].name).toBe("D1+D2+D3");
    expect(out[6].system_prompt).toBe("베이스\n\n지시1\n\n지시2\n\n지시3");
  });

  it("cap에서 멈춘다 — 작은 조합 우선", () => {
    const out = expandInstructionCombos("베이스", INS, 3);
    expect(out.map((v) => v.name)).toEqual(["D1", "D2", "D3"]);
  });

  it("지시 11개는 거부한다", () => {
    const many = Array.from({ length: 11 }, (_, i) => ({ name: `D${i}`, instruction: "x" }));
    expect(() => expandInstructionCombos("베이스", many)).toThrow();
  });
});
