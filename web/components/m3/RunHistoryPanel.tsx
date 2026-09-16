"use client";

/**
 * 판 기록 패널 — 트랙별 판 목록(진행 중·완료)과 선택한 판의 상세(조합 테이블·재검토).
 * task id 없이 DB 기준으로 동작하므로 새로고침·다른 브라우저에서도 같은 화면이다.
 */

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";

import { DeleteRunButton } from "@/components/m3/DeleteRunButton";
import { FlipReviewPanel } from "@/components/m3/FlipReviewPanel";
import { TrialResultsTable } from "@/components/m3/TrialResultsTable";
import { getOptimizationTrials, listOptimizationRuns, rerunFailedCombinations } from "@/lib/api/m3";
import type { OptimizationRun } from "@/lib/types/m3";

const REVIEW_LABEL: Record<string, string> = {
  not_started: "미시작",
  in_review: "진행 중",
  completed: "확정",
};

function RunningProgress({ run }: { run: OptimizationRun }) {
  const trialsQuery = useQuery({
    queryKey: ["m3-trials", run.id],
    queryFn: () => getOptimizationTrials(run.id),
    refetchInterval: 5000,
  });
  const done = trialsQuery.data?.length ?? 0;
  const total = run.total_trials ?? 0;
  return (
    <span className="inline-flex items-center gap-2">
      <span className="inline-block h-1.5 w-24 overflow-hidden rounded bg-gray-200 align-middle">
        <span className="block h-1.5 bg-blue-500" style={{ width: `${total ? Math.round((done / total) * 100) : 0}%` }} />
      </span>
      <span className="text-xs text-gray-600">{done} / {total}</span>
    </span>
  );
}

/** 실패 조합(채점기 거부 등)만 다시 실행. 실패가 없거나 재검토가 시작됐으면 안 보인다 — 자동 재시도는 없다(09-15) */
function RerunFailedButton({ run }: { run: OptimizationRun }) {
  const queryClient = useQueryClient();
  const trialsQuery = useQuery({ queryKey: ["m3-trials", run.id], queryFn: () => getOptimizationTrials(run.id) });
  const failed = trialsQuery.data?.filter((t) => t.status === "failed").length ?? 0;
  const mutation = useMutation({
    mutationFn: () => rerunFailedCombinations(run.id),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["m3-runs-active"] });
      queryClient.invalidateQueries({ queryKey: ["m3-trials", run.id] });
    },
  });
  if (failed === 0 || (run.review_status ?? "not_started") !== "not_started") return null;
  return (
    <div className="flex items-center gap-2 text-xs">
      <button
        type="button"
        className="rounded border border-amber-600 px-2 py-1 text-amber-700 hover:bg-amber-50 disabled:opacity-50"
        disabled={mutation.isPending}
        onClick={() => mutation.mutate()}
      >
        {mutation.isPending ? "시작하는 중…" : `실패 조합 ${failed}개 다시 실행`}
      </button>
      <span className="text-gray-500">같은 구성으로 그 조합만 다시 돌고, 끝나면 best·속도를 다시 냅니다</span>
      {mutation.isError && <span className="text-red-600">{(mutation.error as Error).message}</span>}
    </div>
  );
}

export function RunHistoryPanel({ track }: { track: "llm" | "rag" }) {
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const runsQuery = useQuery({
    queryKey: ["m3-runs-active", track],
    queryFn: () => listOptimizationRuns(),
    // 진행 중인 판이 있으면 status 전환(running→completed)을 감지한다
    refetchInterval: (query) =>
      query.state.data?.some((r) => r.track === track && r.status === "running") ? 10000 : false,
  });
  const runs = (runsQuery.data ?? []).filter((r) => r.track === track);
  if (runs.length === 0) return null;

  // 기본 선택: 진행 중인 판 → 없으면 최신 판
  const selected = runs.find((r) => r.id === selectedId) ?? runs.find((r) => r.status === "running") ?? runs[0];
  const running = selected.status === "running";

  return (
    <div className="space-y-3 rounded border bg-gray-50 p-3 text-sm">
      <p className="font-medium">판 기록 ({runs.length}건)</p>
      <div className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead>
            <tr className="border-b text-left text-xs text-gray-600">
              <th className="py-1 pr-3">축</th>
              <th className="py-1 pr-3">조합</th>
              <th className="py-1 pr-3">상태</th>
              <th className="py-1 pr-3">best</th>
              <th className="py-1 pr-3">개선도</th>
              <th className="py-1 pr-3">조합당 평균</th>
              <th className="py-1 pr-3">재검토</th>
              <th className="py-1 pr-3">생성</th>
              <th className="py-1" />
            </tr>
          </thead>
          <tbody>
            {runs.map((r) => {
              const isSel = r.id === selected.id;
              return (
                <tr key={r.id} className={`border-b ${isSel ? "bg-blue-50" : ""}`}>
                  <td className="py-1 pr-3">{r.category ?? "—"}</td>
                  <td className="py-1 pr-3">{r.total_trials ?? "—"}</td>
                  <td className="py-1 pr-3">
                    {r.status === "running" ? <RunningProgress run={r} /> : r.status === "completed" ? "완료" : r.status}
                  </td>
                  <td className="py-1 pr-3">{r.best_trial_id != null ? `#${r.best_trial_id}` : "—"}</td>
                  <td className="py-1 pr-3">
                    {r.improvement_rate != null ? (
                      <>
                        {r.improvement_rate > 0 ? "+" : ""}{r.improvement_rate.toFixed(1)}%
                        {r.meets_improvement_target != null && (
                          <span className={`ml-1 text-xs ${r.meets_improvement_target ? "text-green-700" : "text-red-700"}`}>
                            {r.meets_improvement_target ? "충족" : "미충족"}
                          </span>
                        )}
                      </>
                    ) : "—"}
                  </td>
                  <td className="py-1 pr-3">
                    {r.avg_trial_seconds != null ? (
                      <>
                        {r.avg_trial_seconds.toFixed(1)}초
                        {r.meets_speed_target != null && (
                          <span className={`ml-1 text-xs ${r.meets_speed_target ? "text-green-700" : "text-red-700"}`}>
                            {r.meets_speed_target ? "3분 충족" : "3분 초과"}
                          </span>
                        )}
                      </>
                    ) : "—"}
                  </td>
                  <td className="py-1 pr-3">{REVIEW_LABEL[r.review_status ?? "not_started"] ?? r.review_status}</td>
                  <td className="py-1 pr-3 text-xs text-gray-500">{new Date(r.created_at).toLocaleString("ko-KR", { month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit" })}</td>
                  <td className="py-1">
                    <div className="flex items-center gap-1">
                      <button
                        type="button"
                        className={`rounded border px-2 py-0.5 text-xs ${isSel ? "border-blue-600 text-blue-700" : "hover:bg-white"}`}
                        onClick={() => setSelectedId(r.id)}
                      >
                        {isSel ? "보는 중" : "보기"}
                      </button>
                      {r.status !== "running" && (
                        <DeleteRunButton optimizationRunId={r.id} onDeleted={() => setSelectedId(null)} />
                      )}
                    </div>
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>

      <div className="space-y-2 rounded border bg-white p-3">
        <p className="text-xs text-gray-500">
          {selected.category ?? "—"} 축 · run {selected.id.slice(0, 8)} · {running ? "진행 중" : "완료"}
        </p>
        <TrialResultsTable optimizationRunId={selected.id} bestComboIndex={selected.best_trial_id ?? null} live={running} />
        {!running && <RerunFailedButton key={`rerun-${selected.id}`} run={selected} />}
        {!running && <FlipReviewPanel key={selected.id} optimizationRunId={selected.id} />}
      </div>
    </div>
  );
}
