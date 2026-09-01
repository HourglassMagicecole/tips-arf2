"use client";

/**
 * 새로고침 복원 패널 — 이 트랙의 진행 중(또는 방금 끝난) 판을 DB 기준으로 보여준다.
 * task id가 없어도 run id만으로 진척(trials 폴링)과 결과를 표시할 수 있다.
 */

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";

import { FlipReviewPanel } from "@/components/m3/FlipReviewPanel";
import { TrialResultsTable } from "@/components/m3/TrialResultsTable";
import { deleteOptimizationRun, getOptimizationTrials, listOptimizationRuns } from "@/lib/api/m3";

export function ActiveRunPanel({ track }: { track: "llm" | "rag" }) {
  const queryClient = useQueryClient();
  // 삭제는 2단계 확인 — 한 번 누르면 확인 문구로 바뀌고, 다시 눌러야 지운다
  const [confirmingDelete, setConfirmingDelete] = useState(false);
  const deleteMutation = useMutation({
    mutationFn: (runId: string) => deleteOptimizationRun(runId),
    onSuccess: () => {
      setConfirmingDelete(false);
      queryClient.invalidateQueries({ queryKey: ["m3-runs-active", track] });
    },
  });
  const runsQuery = useQuery({
    queryKey: ["m3-runs-active", track],
    queryFn: () => listOptimizationRuns(),
    // 진행 중 run의 status 전환(running→completed)을 이 쿼리가 감지한다
    refetchInterval: (query) =>
      query.state.data?.some((r) => r.track === track && r.status === "running") ? 10000 : false,
  });
  const run = (runsQuery.data ?? []).find((r) => r.track === track && r.status === "running")
    ?? (runsQuery.data ?? []).find((r) => r.track === track && r.status === "completed");

  const running = run?.status === "running";
  const trialsQuery = useQuery({
    queryKey: ["m3-trials", run?.id],
    queryFn: () => getOptimizationTrials(run!.id),
    enabled: !!run && running,
    refetchInterval: 5000,
  });

  if (!run) return null;
  const done = trialsQuery.data?.length ?? 0;
  const total = run.total_trials ?? 0;

  return (
    <div className="rounded border bg-gray-50 p-3 text-sm">
      <div className="flex items-center gap-2">
        <p className="font-medium">
          {running ? "진행 중인 판" : "최근 완료된 판"}
          <span className="ml-2 text-xs font-normal text-gray-500">run: {run.id.slice(0, 8)}</span>
        </p>
        {!running && (
          <button
            type="button"
            className={`ml-auto rounded border px-2 py-1 text-xs ${
              confirmingDelete ? "border-red-600 bg-red-600 text-white" : "text-red-600 hover:bg-red-50"
            }`}
            disabled={deleteMutation.isPending}
            onClick={() =>
              confirmingDelete ? deleteMutation.mutate(run.id) : setConfirmingDelete(true)
            }
            onBlur={() => setConfirmingDelete(false)}
          >
            {deleteMutation.isPending
              ? "삭제 중…"
              : confirmingDelete
                ? "정말 삭제? (조합 결과·재검토 기록 포함)"
                : "기록 삭제"}
          </button>
        )}
      </div>
      {running ? (
        <div className="mt-2 space-y-2">
          <p>
            조합 {done} / {total} 완료
            {done > 0 && done < total && (
              <span className="ml-2 text-xs text-gray-500">
                (남은 예상 ~{Math.ceil(((total - done) * 50) / 60)}분 · 조합당 ~50초 기준)
              </span>
            )}
          </p>
          <div className="h-2 w-full overflow-hidden rounded bg-gray-200">
            <div
              className="h-2 rounded bg-blue-500 transition-all"
              style={{ width: `${total ? Math.round((done / total) * 100) : 0}%` }}
            />
          </div>
          <TrialResultsTable optimizationRunId={run.id} bestComboIndex={null} live />
        </div>
      ) : (
        <div className="mt-2 space-y-2">
          {run.best_trial_id != null && <p>best 조합 #{run.best_trial_id}</p>}
          <TrialResultsTable optimizationRunId={run.id} bestComboIndex={run.best_trial_id ?? null} />
          <FlipReviewPanel optimizationRunId={run.id} />
        </div>
      )}
    </div>
  );
}
