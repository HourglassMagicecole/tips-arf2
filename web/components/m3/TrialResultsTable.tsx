"use client";

/** 판의 조합별 결과 테이블 — LLM·RAG 트랙 공용 (PLAN §12 수행 결과 출력) */

import { useQuery } from "@tanstack/react-query";

import { getOptimizationTrials } from "@/lib/api/m3";
import { Hint } from "@/components/m3/Hint";
import { buildRagComboColumns } from "@/lib/utils/m3ConfigUtils";

const CONFIG_COLUMNS: { key: string; label: string }[] = [
  { key: "variant_name", label: "변형" },
  { key: "model", label: "모델" },
  { key: "reasoning_effort", label: "effort" },
  { key: "verbosity", label: "verbosity" },
  { key: "top_k", label: "top_k" },
  { key: "chunk_size", label: "chunk" },
];

/** 같은 날 기준선 (PLAN §13): 기본 조합(combo_config.baseline)들의 실패 수와 폭(최대−최소) */
function baselineRepeatSummary(trials: { combo_config: Record<string, unknown>; fail_count: number | null; status: string }[]) {
  const fails = trials
    .filter((t) => t.combo_config.baseline === true && t.status === "completed" && t.fail_count != null)
    .map((t) => t.fail_count as number);
  if (fails.length === 0) return null;
  return { fails, min: Math.min(...fails), max: Math.max(...fails), spread: Math.max(...fails) - Math.min(...fails) };
}

/** CSV 한 칸 — 쉼표·따옴표·줄바꿈이 있으면 따옴표로 감싼다 */
function csvCell(value: unknown): string {
  const text = value == null ? "" : String(value);
  return /[",\n\r]/.test(text) ? `"${text.replace(/"/g, '""')}"` : text;
}

/** Excel이 한글을 깨지 않게 BOM을 붙여 내려받는다 (CSV 규칙) */
function downloadCsv(rows: unknown[][], filename: string) {
  const content = "\ufeff" + rows.map((r) => r.map(csvCell).join(",")).join("\r\n");
  const url = URL.createObjectURL(new Blob([content], { type: "text/csv;charset=utf-8" }));
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  a.click();
  URL.revokeObjectURL(url);
}

export function TrialResultsTable({
  optimizationRunId,
  bestComboIndex,
  live = false,
}: {
  optimizationRunId: string;
  bestComboIndex: number | null;
  /** 판 진행 중 — 완료된 조합이 쌓이는 대로 5초마다 갱신 */
  live?: boolean;
}) {
  const trialsQuery = useQuery({
    queryKey: ["m3-trials", optimizationRunId],
    queryFn: () => getOptimizationTrials(optimizationRunId),
    refetchInterval: live ? 5000 : false,
  });

  if (trialsQuery.isLoading) return <p className="text-sm text-gray-500">결과 로딩 중…</p>;
  if (!trialsQuery.data?.length)
    return <p className="text-sm text-gray-500">{live ? "첫 조합 완료 대기 중…" : "조합 결과가 없습니다."}</p>;

  // RAG 판의 파이프라인 조합엔 이 key들이 아예 없다 — key가 있는 칸만 보여준다.
  // 값이 null이어도 key가 있으면 축은 켜진 것 (verbosity 기본(미지정) = null)
  // 값이 하나뿐인 effort 열은 뺀다 — 도구 장착 판은 전부 none이라 정보가 없다. 옛 판(5.2 등)처럼 갈리면 보인다
  const distinct = (key: string) => new Set(trialsQuery.data.map((t) => String(t.combo_config[key]))).size;
  // RAG 판: 파이프라인 노드 JSON에서 조합끼리 갈리는 노드만 열로 (PLAN §14). 이때 평평한 열은 쓰지 않는다 —
  // PipelineConfigRequest의 top_k(null) 같은 스키마 필드가 LLM 판용 열 규칙에 걸려 빈 열이 생긴다
  const rag = buildRagComboColumns(trialsQuery.data.map((t) => t.combo_config));
  const columns = rag.columns.length
    ? []
    : CONFIG_COLUMNS.filter(
        (c) => trialsQuery.data.some((t) => c.key in t.combo_config) && (c.key !== "reasoning_effort" || distinct(c.key) > 1)
      );
  const allColumns = [...columns, ...rag.columns];
  const cellText = (config: Record<string, unknown>, i: number, key: string) => {
    if (key.startsWith("node:")) return rag.cells[i]?.[key.slice(5)] ?? "—";
    if (config[key] == null) return key === "verbosity" ? "기본" : "—";
    return String(config[key]);
  };
  const baselineFail = trialsQuery.data.find((t) => t.baseline_fail_count != null)?.baseline_fail_count ?? null;
  const hasDelta = baselineFail != null;
  const repeats = baselineRepeatSummary(trialsQuery.data);
  const m2OutsideSpread = repeats != null && baselineFail != null && (baselineFail < repeats.min || baselineFail > repeats.max);
  const bestNet = bestComboIndex != null ? trialsQuery.data.find((t) => t.combo_index === bestComboIndex)?.net ?? null : null;
  const agent = trialsQuery.data[0]?.baseline_agent ?? null;
  const agentSource = trialsQuery.data[0]?.baseline_source ?? null;

  // 표와 같은 열을 같은 순서로 CSV에 담는다. 화면에서 표시(★·회색 행·툴팁)로만 보이던 best·기본·오류는 열로 적는다
  const exportCsv = () => {
    const header = [
      "#",
      "best",
      "기본",
      ...allColumns.map((c) => c.label),
      "통과",
      "실패",
      ...(hasDelta ? ["실패→통과", "통과→실패", "실패 감소(순)"] : []),
      "소요(초)",
      "상태",
      "오류",
    ];
    const rows = trialsQuery.data.map((t, i) => [
      t.combo_index,
      t.combo_index === bestComboIndex ? "★" : "",
      t.combo_config.baseline === true ? "기본" : "",
      ...allColumns.map((c) => cellText(t.combo_config, i, c.key)),
      t.pass_count,
      t.fail_count,
      ...(hasDelta ? [t.improved, t.regressed, t.net] : []),
      t.duration_seconds?.toFixed(1),
      t.status,
      t.error_message,
    ]);
    downloadCsv([header, ...rows], `m3_${optimizationRunId.slice(0, 8)}_trials.csv`);
  };

  return (
    <div className="overflow-x-auto">
      <div className="mb-1 flex justify-end">
        <button type="button" className="rounded border px-2 py-0.5 text-xs hover:bg-gray-50" onClick={exportCsv}>
          CSV 내려받기{live ? " (지금까지)" : ""}
        </button>
      </div>
      {hasDelta && (
        <p className="mb-1 text-xs text-gray-500">
          M2 전문가 판정: 실패 {baselineFail}건
          {repeats && (
            <>
              {" │ "}같은 날 기본 {repeats.fails.length}회: {repeats.fails.join("·")} (폭 {repeats.spread})
              {m2OutsideSpread && <span className="ml-1 text-amber-700" title="M2 판정이 같은 날 기본 반복의 범위 밖 — 운 좋은/나쁜 한 판이었을 수 있다">⚠ M2가 오늘 폭 밖</span>}
              {bestNet != null && (
                <>
                  {" │ "}best 실패 감소 {bestNet > 0 ? `+${bestNet}` : bestNet}
                  {" → "}
                  {bestNet <= repeats.spread ? <span className="text-amber-700">잡음 폭 안</span> : <span className="text-green-700">폭 밖</span>}
                </>
              )}
            </>
          )}
          <Hint text="실패→통과는 잠정치 — 재검토에서 전문가가 가짜 개선을 기각할 수 있다(내리기만). 통과→실패는 시스템 판정대로 실패로 확정된다. 기본 반복의 폭(최대−최소)이 오늘 이 축의 잡음 폭이고, best의 실패 감소가 폭 안이면 흔들림일 수 있다." />
        </p>
      )}
      {agent && agent.top_k != null && (
        <p className="mb-1 text-xs text-gray-500">
          검색 설정: top_k {agent.top_k} · chunk {agent.chunk_size ?? "?"}
          {agent.chunk_count != null ? ` (청크 ${agent.chunk_count}개)` : ""}
          {agentSource === "m2_measurement" ? " — M2 측정 당시 값, 판에는 미기록" : " — 판 시작 시 박제"}
        </p>
      )}
      <table className="w-full text-sm">
        <thead>
          <tr className="border-b text-left text-gray-600">
            <th className="py-1 pr-3">#</th>
            {allColumns.map((c) => (
              <th key={c.key} className="py-1 pr-3">{c.label}</th>
            ))}
            <th className="py-1 pr-3">통과</th>
            <th className="py-1 pr-3">실패</th>
            {hasDelta && (
              <>
                <th className="py-1 pr-3 text-green-700" title="개선 후보 — 재검토에서 확정">실패→통과</th>
                <th className="py-1 pr-3 text-red-700" title="퇴행 — 시스템 판정대로 실패 확정 (재검토 없음)">통과→실패</th>
                <th className="py-1 pr-3" title="= 이전 실패 − 이후 실패 (개선도 공식의 분자)">실패 감소(순)</th>
              </>
            )}
            <th className="py-1 pr-3">소요(초)</th>
            <th className="py-1">상태</th>
          </tr>
        </thead>
        <tbody>
          {trialsQuery.data.map((t, i) => {
            const best = t.combo_index === bestComboIndex;
            const isBaseline = t.combo_config.baseline === true;
            return (
              <tr
                key={t.combo_index}
                className={`border-b ${best ? "bg-blue-50 font-medium" : isBaseline ? "bg-gray-100 text-gray-600" : ""}`}
                title={isBaseline ? "기본 조합 — 운영 구성 그대로 (같은 날 기준선, best 선발 제외)" : undefined}
              >
                <td className="py-1 pr-3">{t.combo_index}{best ? " ★" : ""}</td>
                {allColumns.map((c) => (
                  <td key={c.key} className="py-1 pr-3">
                    {cellText(t.combo_config, i, c.key)}
                  </td>
                ))}
                <td className="py-1 pr-3">{t.pass_count ?? "—"}</td>
                <td className="py-1 pr-3">{t.fail_count ?? "—"}</td>
                {hasDelta && (
                  <>
                    <td className="py-1 pr-3 text-green-700">{t.improved != null ? `+${t.improved}` : "—"}</td>
                    <td className="py-1 pr-3 text-red-700">{t.regressed != null ? `−${t.regressed}` : "—"}</td>
                    <td className="py-1 pr-3 font-medium">
                      {t.net != null ? (t.net > 0 ? `+${t.net}` : String(t.net)) : "—"}
                    </td>
                  </>
                )}
                <td className="py-1 pr-3">{t.duration_seconds?.toFixed(1) ?? "—"}</td>
                <td className="py-1">
                  {t.status === "failed" ? (
                    <span className="text-red-600" title={t.error_message ?? undefined}>실패</span>
                  ) : (
                    t.status
                  )}
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}
