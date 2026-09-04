/** 줄 단위 프롬프트 diff (변형 vs 기본) */
import { describe, expect, it } from "vitest";

import { compactDiff, diffLines } from "@/lib/utils/promptDiff";

describe("diffLines", () => {
  it("뒤에 붙은 지시를 added로 표시한다 (전개기의 표준 꼴)", () => {
    const out = diffLines("줄1\n줄2", "줄1\n줄2\n\n지시A");
    expect(out).toEqual([
      { type: "same", text: "줄1" },
      { type: "same", text: "줄2" },
      { type: "added", text: "" },
      { type: "added", text: "지시A" },
    ]);
  });

  it("중간 수정은 removed+added 쌍으로 나온다 (손 편집)", () => {
    const out = diffLines("줄1\n옛줄\n줄3", "줄1\n새줄\n줄3");
    expect(out.map((l) => l.type)).toEqual(["same", "removed", "added", "same"]);
    expect(out[1].text).toBe("옛줄");
    expect(out[2].text).toBe("새줄");
  });

  it("동일하면 전부 same", () => {
    expect(diffLines("a\nb", "a\nb").every((l) => l.type === "same")).toBe(true);
  });

  it("compactDiff는 동일 구간을 'N줄' 마커로 접고 변경 줄만 남긴다", () => {
    const out = compactDiff("줄1\n줄2\n줄3", "줄1\n줄2\n줄3\n\n지시A");
    expect(out).toEqual([
      { type: "skip", text: "3" },
      { type: "added", text: "" },
      { type: "added", text: "지시A" },
    ]);
  });
});
