"use client";

/** 판의 조합별 결과 테이블 — LLM·RAG 트랙 공용 (PLAN §12 수행 결과 출력) */

import { useQuery } from "@tanstack/react-query";

import { getOptimizationTrials } from "@/lib/api/m3";

const CONFIG_COLUMNS: { key: string; label: string }[] = [
  { key: "variant_name", label: "변형" },
  { key: "model", label: "모델" },
  { key: "reasoning_effort", label: "effort" },
  { key: "verbosity", label: "verbosity" },
];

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

  // RAG 판은 파이프라인 조합이라 위 칸이 비어 있을 수 있다 — 값이 있는 칸만 보여준다
  const columns = CONFIG_COLUMNS.filter((c) => trialsQuery.data.some((t) => t.combo_config[c.key] != null));

  return (
    <div className="overflow-x-auto">
      <table className="w-full text-sm">
        <thead>
          <tr className="border-b text-left text-gray-600">
            <th className="py-1 pr-3">#</th>
            {columns.map((c) => (
              <th key={c.key} className="py-1 pr-3">{c.label}</th>
            ))}
            <th className="py-1 pr-3">통과</th>
            <th className="py-1 pr-3">실패</th>
            <th className="py-1 pr-3">소요(초)</th>
            <th className="py-1">상태</th>
          </tr>
        </thead>
        <tbody>
          {trialsQuery.data.map((t) => {
            const best = t.combo_index === bestComboIndex;
            return (
              <tr key={t.combo_index} className={`border-b ${best ? "bg-blue-50 font-medium" : ""}`}>
                <td className="py-1 pr-3">{t.combo_index}{best ? " ★" : ""}</td>
                {columns.map((c) => (
                  <td key={c.key} className="py-1 pr-3">{String(t.combo_config[c.key] ?? "—")}</td>
                ))}
                <td className="py-1 pr-3">{t.pass_count ?? "—"}</td>
                <td className="py-1 pr-3">{t.fail_count ?? "—"}</td>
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
