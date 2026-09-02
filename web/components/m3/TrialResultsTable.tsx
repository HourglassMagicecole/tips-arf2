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

  // RAG 판의 파이프라인 조합엔 이 key들이 아예 없다 — key가 있는 칸만 보여준다.
  // 값이 null이어도 key가 있으면 축은 켜진 것 (verbosity 기본(미지정) = null)
  const columns = CONFIG_COLUMNS.filter((c) => trialsQuery.data.some((t) => c.key in t.combo_config));
  const baselineFail = trialsQuery.data.find((t) => t.baseline_fail_count != null)?.baseline_fail_count ?? null;
  const hasDelta = baselineFail != null;

  return (
    <div className="overflow-x-auto">
      {hasDelta && (
        <p className="mb-1 text-xs text-gray-500">
          기준: M2 전문가 판정 실패 {baselineFail}건 · 뒤집힘은 재검토에서 전문가가 확정 (아래는 잠정치)
        </p>
      )}
      <table className="w-full text-sm">
        <thead>
          <tr className="border-b text-left text-gray-600">
            <th className="py-1 pr-3">#</th>
            {columns.map((c) => (
              <th key={c.key} className="py-1 pr-3">{c.label}</th>
            ))}
            <th className="py-1 pr-3">통과</th>
            <th className="py-1 pr-3">실패</th>
            {hasDelta && (
              <>
                <th className="py-1 pr-3 text-green-700" title="개선 후보 — 재검토에서 확정">실패→통과</th>
                <th className="py-1 pr-3 text-red-700" title="퇴행 후보 — 재검토에서 확정">통과→실패</th>
                <th className="py-1 pr-3" title="= 이전 실패 − 이후 실패 (개선도 공식의 분자)">실패 감소(순)</th>
              </>
            )}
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
                  <td key={c.key} className="py-1 pr-3">
                    {t.combo_config[c.key] == null
                      ? c.key === "verbosity" ? "기본" : "—"
                      : String(t.combo_config[c.key])}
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
