"use client";

import { useQuery } from "@tanstack/react-query";
import { getFixedPlan } from "@/lib/api/m3";
import type { FixedPlanResponse } from "@/lib/types/m3";

export type FixedPlanState = "applied" | "diverged" | null;

/**
 * 고정 계획 상자 (SPEC_m3-fixed-plans §3) — 저장소 파일로 고정된 축별 계획을 불러와 폼을 채운다. 저장·이름·삭제는 없다(사용자 결정).
 * state는 부모가 "지금 폼 == 불러온 계획"인지 비교해 넘긴다: applied(적용 중) / diverged(벗어남) / null(안 불러옴).
 */
export function FixedPlanBox<T>({
  track,
  category,
  state,
  sha256,
  comboCount,
  disabledReason,
  onApply,
}: {
  track: "llm" | "rag";
  category: string;
  state: FixedPlanState;
  sha256: string | null;
  comboCount: number | null;
  /** 아직 불러올 수 없는 이유(예: 페르소나 로딩 중). 있으면 버튼이 꺼진다 */
  disabledReason?: string | null;
  onApply: (plan: T, sha256: string) => void;
}) {
  const query = useQuery<FixedPlanResponse<T>>({
    queryKey: ["fixed-plan", track, category],
    queryFn: () => getFixedPlan<T>(track, category),
    enabled: !!category,
    retry: false,
    staleTime: 60_000,
  });
  if (!category) return null;
  return (
    <div className="rounded border border-blue-200 bg-blue-50 p-3 text-sm" data-testid="fixed-plan-box">
      <div className="flex flex-wrap items-center gap-3">
        <span className="font-semibold text-blue-900">고정 계획 ({category})</span>
        {query.isLoading && <span className="text-xs text-gray-500">확인 중…</span>}
        {query.isError && <span className="text-xs text-gray-600">이 축의 고정 계획이 없습니다.</span>}
        {query.data && (
          <>
            <button
              type="button"
              className="rounded border border-blue-600 bg-white px-3 py-1 text-sm font-medium text-blue-700 hover:bg-blue-100 disabled:opacity-50"
              disabled={!!disabledReason}
              title={disabledReason ?? "저장소 파일의 계획으로 아래 폼을 채웁니다. 그대로 시작하면 판 기록에 계획 해시가 남습니다"}
              onClick={() => onApply(query.data.plan, query.data.sha256)}
            >
              고정 계획 불러오기
            </button>
            <span className="text-xs text-gray-500">판본 {query.data.sha256.slice(0, 8)}</span>
          </>
        )}
        {state === "applied" && (
          <span role="status" className="rounded-full bg-green-100 px-2 py-0.5 text-xs font-medium text-green-800">
            고정 계획 적용 중{sha256 ? ` · ${sha256.slice(0, 8)}` : ""}
            {comboCount != null ? ` · ${comboCount}조합` : ""}
          </span>
        )}
        {state === "diverged" && (
          <span role="status" className="rounded-full bg-amber-100 px-2 py-0.5 text-xs font-medium text-amber-800">
            고정 계획에서 벗어남 — 폼이 바뀌었습니다. 다시 불러오면 원래대로 돌아갑니다
          </span>
        )}
      </div>
    </div>
  );
}
