/** 줄 단위 LCS diff — 변형 프롬프트가 기본에서 어디가 달라졌는지 (외부 의존성 없음) */

export interface DiffLine {
  type: "same" | "added" | "removed" | "skip";
  /** skip이면 접힌 동일 줄 수를 담는다 */
  text: string;
}

export function diffLines(base: string, variant: string): DiffLine[] {
  const a = base.split("\n");
  const b = variant.split("\n");
  // LCS 테이블 — 페르소나 수십 줄 규모라 O(n·m)으로 충분하다
  const n = a.length;
  const m = b.length;
  const lcs: number[][] = Array.from({ length: n + 1 }, () => new Array(m + 1).fill(0));
  for (let i = n - 1; i >= 0; i--) {
    for (let j = m - 1; j >= 0; j--) {
      lcs[i][j] = a[i] === b[j] ? lcs[i + 1][j + 1] + 1 : Math.max(lcs[i + 1][j], lcs[i][j + 1]);
    }
  }
  const out: DiffLine[] = [];
  let i = 0;
  let j = 0;
  while (i < n && j < m) {
    if (a[i] === b[j]) {
      out.push({ type: "same", text: a[i] });
      i++;
      j++;
    } else if (lcs[i + 1][j] >= lcs[i][j + 1]) {
      out.push({ type: "removed", text: a[i] });
      i++;
    } else {
      out.push({ type: "added", text: b[j] });
      j++;
    }
  }
  while (i < n) out.push({ type: "removed", text: a[i++] });
  while (j < m) out.push({ type: "added", text: b[j++] });
  return out;
}

/** 변경된 줄만 남기고, 연속된 동일 줄 구간은 "N줄 동일" 한 줄로 접는다. */
export function compactDiff(base: string, variant: string): DiffLine[] {
  const out: DiffLine[] = [];
  let sameRun = 0;
  const flush = () => {
    if (sameRun > 0) out.push({ type: "skip", text: String(sameRun) });
    sameRun = 0;
  };
  for (const line of diffLines(base, variant)) {
    if (line.type === "same") sameRun++;
    else {
      flush();
      out.push(line);
    }
  }
  flush();
  return out;
}
