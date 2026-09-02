import type { LlmPromptVariant } from "@/lib/types/m3";

/** 2^n 폭발 가드 — 지시 10개면 조합 1,024로 충분하다 */
export const MAX_INSTRUCTIONS = 10;

function popcount(n: number): number {
  let c = 0;
  for (; n; n >>= 1) c += n & 1;
  return c;
}

/**
 * 지시 목록의 부분집합을 프롬프트 변형으로 전개한다 (PLAN §12 — 100조합 공식).
 *
 * 공집합(기본 프롬프트 그대로)은 넣지 않는다 — 기준 대비 변화는 M2 전문가 판정으로
 * 재는 것이라 대조군 조합이 필요 없다 (원하면 "기본 프롬프트를 변형으로 추가"로
 * 수동 포함 — 채점 노이즈 바닥 확인용). 크기 오름차순·안정 순서, cap에 닿으면 멈춘다.
 */
export function expandInstructionCombos(
  basePrompt: string,
  instructions: { name: string; instruction: string }[],
  cap = 200
): LlmPromptVariant[] {
  if (instructions.length > MAX_INSTRUCTIONS) {
    throw new Error(`지시는 최대 ${MAX_INSTRUCTIONS}개까지 조합할 수 있습니다`);
  }
  const out: LlmPromptVariant[] = [];
  const n = instructions.length;
  const masks: number[] = [];
  for (let m = 1; m < 1 << n; m++) masks.push(m);
  masks.sort((a, b) => popcount(a) - popcount(b) || a - b);
  for (const mask of masks) {
    if (out.length >= cap) break;
    const chosen = instructions.filter((_, i) => mask & (1 << i));
    out.push({
      name: chosen.map((c) => c.name).join("+"),
      system_prompt: `${basePrompt}\n\n${chosen.map((c) => c.instruction).join("\n\n")}`,
    });
  }
  return out;
}
