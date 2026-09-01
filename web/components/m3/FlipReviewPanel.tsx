"use client";

/**
 * 뒤집힘 재검토 패널 — 개선도 확정 절차 (PLAN §5, 매뉴얼 6장).
 *
 * best 조합의 시스템 판정과 M2 전문가 판정이 갈린 건만 사람이 최종 확정한다.
 * 판정은 건별 즉시 저장되고, 전 건 판정 후 개선도를 확정한다.
 */

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";

import {
  completeFlipReview,
  getFlipReview,
  postFlipVerdict,
  startFlipReview,
} from "@/lib/api/m3";
import type { ReviewItem } from "@/lib/types/m3";

const DIRECTION_LABEL: Record<ReviewItem["direction"], { text: string; cls: string }> = {
  fail_to_pass: { text: "실패→통과 (개선 후보)", cls: "bg-green-100 text-green-800" },
  pass_to_fail: { text: "통과→실패 (퇴행 후보)", cls: "bg-red-100 text-red-800" },
};

export function FlipReviewPanel({ optimizationRunId }: { optimizationRunId: string }) {
  const queryClient = useQueryClient();
  const [error, setError] = useState<string | null>(null);
  const [openItem, setOpenItem] = useState<string | null>(null);

  const reviewQuery = useQuery({
    queryKey: ["flip-review", optimizationRunId],
    queryFn: () => getFlipReview(optimizationRunId),
  });
  const refresh = () => queryClient.invalidateQueries({ queryKey: ["flip-review", optimizationRunId] });

  const startMutation = useMutation({
    mutationFn: () => startFlipReview(optimizationRunId),
    onSuccess: refresh,
    onError: (e) => setError(e instanceof Error ? e.message : "재검토 시작 실패"),
  });
  const verdictMutation = useMutation({
    mutationFn: ({ scenarioId, verdict }: { scenarioId: string; verdict: "pass" | "fail" }) =>
      postFlipVerdict(optimizationRunId, scenarioId, verdict),
    onSuccess: refresh,
    onError: (e) => setError(e instanceof Error ? e.message : "판정 저장 실패"),
  });
  const completeMutation = useMutation({
    mutationFn: () => completeFlipReview(optimizationRunId),
    onSuccess: refresh,
    onError: (e) => setError(e instanceof Error ? e.message : "확정 실패"),
  });

  const review = reviewQuery.data;
  if (reviewQuery.isLoading) return <p className="text-sm text-gray-500">재검토 상태 확인 중…</p>;
  if (!review) return null;

  return (
    <div className="space-y-3 rounded border p-3">
      <div className="flex items-center gap-3">
        <h3 className="text-sm font-semibold">뒤집힘 재검토 — 개선도 확정</h3>
        {review.status === "not_started" && (
          <button
            type="button"
            className="rounded bg-blue-600 px-3 py-1 text-xs font-medium text-white hover:bg-blue-700 disabled:opacity-50"
            disabled={startMutation.isPending}
            onClick={() => startMutation.mutate()}
          >
            {startMutation.isPending ? "감지 중…" : "재검토 시작 (뒤집힘 감지)"}
          </button>
        )}
        {review.status === "in_review" && (
          <span className="text-xs text-gray-600">판정 {review.decided_count} / {review.flip_count}</span>
        )}
      </div>
      {error && <p className="text-xs text-red-600">{error}</p>}

      {review.status === "completed" && (
        <div className="rounded bg-gray-50 p-3 text-sm">
          <p className="font-medium">
            개선도 {review.improvement_rate?.toFixed(1)}% — 목표(≥5%){" "}
            {review.meets_improvement_target ? (
              <span className="text-green-700">충족</span>
            ) : (
              <span className="text-red-700">미충족</span>
            )}
          </p>
          <p className="mt-1 text-xs text-gray-600">
            이전 실패(전문가) {review.baseline_fail_count}건 → 최종 이후 실패 {review.final_fail_count}건 ·
            뒤집힘 {review.flip_count}건 재검토
          </p>
        </div>
      )}

      {review.status === "in_review" && (
        <>
          {review.items.map((item) => {
            const d = DIRECTION_LABEL[item.direction];
            const open = openItem === item.scenario_id;
            return (
              <div key={item.scenario_id} className="rounded border px-3 py-2 text-sm">
                <div className="flex items-center gap-2">
                  <button
                    type="button"
                    className="font-mono text-xs underline decoration-dotted"
                    onClick={() => setOpenItem(open ? null : item.scenario_id)}
                  >
                    {item.scenario_id}
                  </button>
                  <span className={`rounded px-1.5 py-0.5 text-xs ${d.cls}`}>{d.text}</span>
                  <div className="ml-auto flex items-center gap-1">
                    {(["pass", "fail"] as const).map((v) => (
                      <button
                        key={v}
                        type="button"
                        className={`rounded border px-2 py-1 text-xs ${
                          item.expert_verdict === v
                            ? v === "pass" ? "border-green-600 bg-green-600 text-white" : "border-red-600 bg-red-600 text-white"
                            : "hover:bg-gray-50"
                        }`}
                        disabled={verdictMutation.isPending}
                        onClick={() => verdictMutation.mutate({ scenarioId: item.scenario_id, verdict: v })}
                      >
                        {v === "pass" ? "통과" : "실패"}
                      </button>
                    ))}
                  </div>
                </div>
                {open && (
                  <dl className="mt-2 space-y-1 text-xs">
                    <div><dt className="inline font-medium">질문: </dt><dd className="inline whitespace-pre-wrap">{item.query}</dd></div>
                    <div><dt className="inline font-medium">기준: </dt><dd className="inline whitespace-pre-wrap">{item.criteria}</dd></div>
                    <div><dt className="inline font-medium">답변: </dt><dd className="inline whitespace-pre-wrap">{item.answer}</dd></div>
                    <div><dt className="inline font-medium">시스템 판정 사유: </dt><dd className="inline whitespace-pre-wrap">{item.system_reason}</dd></div>
                  </dl>
                )}
              </div>
            );
          })}
          <button
            type="button"
            className="rounded bg-blue-600 px-3 py-1.5 text-sm font-medium text-white hover:bg-blue-700 disabled:opacity-50"
            disabled={review.decided_count < review.flip_count || completeMutation.isPending}
            onClick={() => completeMutation.mutate()}
          >
            {completeMutation.isPending ? "확정 중…" : "전 건 판정 완료 — 개선도 확정"}
          </button>
        </>
      )}
    </div>
  );
}
