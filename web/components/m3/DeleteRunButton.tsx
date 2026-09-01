"use client";

/** 판 기록 삭제 버튼 — 2단계 확인 (다른 곳 클릭하면 취소). trials·재검토 기록도 함께 지워진다. */

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";

import { deleteOptimizationRun } from "@/lib/api/m3";

export function DeleteRunButton({
  optimizationRunId,
  onDeleted,
}: {
  optimizationRunId: string;
  onDeleted?: () => void;
}) {
  const queryClient = useQueryClient();
  const [confirming, setConfirming] = useState(false);
  const deleteMutation = useMutation({
    mutationFn: () => deleteOptimizationRun(optimizationRunId),
    onSuccess: () => {
      setConfirming(false);
      queryClient.invalidateQueries({ queryKey: ["m3-runs-active"] });
      onDeleted?.();
    },
  });

  return (
    <button
      type="button"
      className={`rounded border px-2 py-1 text-xs ${
        confirming ? "border-red-600 bg-red-600 text-white" : "text-red-600 hover:bg-red-50"
      }`}
      disabled={deleteMutation.isPending}
      onClick={() => (confirming ? deleteMutation.mutate() : setConfirming(true))}
      onBlur={() => setConfirming(false)}
    >
      {deleteMutation.isPending
        ? "삭제 중…"
        : confirming
          ? "정말 삭제? (조합 결과·재검토 기록 포함)"
          : "기록 삭제"}
    </button>
  );
}
