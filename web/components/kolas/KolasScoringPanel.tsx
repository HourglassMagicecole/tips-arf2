"use client";

import { useMutation } from "@tanstack/react-query";
import { startScoring } from "@/lib/api/kolas";
import { useToast } from "@/lib/hooks/useToast";
import { ErrorAlert } from "@/components/common/ErrorAlert";
import type { KolasMeasurementSummary } from "@/lib/types/kolas";

interface Props {
  summary: KolasMeasurementSummary;
  onSubmitted: () => void;
}

/**
 * 설계 2.2의 6단계 화면 — 채점.
 *
 * 전부 판정되기 전에는 시작할 수 없다. 서버도 막지만(KOLAS_VERDICT_INCOMPLETE) 화면이
 * 먼저 알려주지 않으면 사용자는 왜 안 되는지 모른 채 버튼만 누른다.
 *
 * 채점은 Agent를 다시 부르지 않는다. 수집된 응답만 채점하므로 몇 번을 다시 돌려도
 * 전문가 판정과의 순서가 유지된다.
 */
export function KolasScoringPanel({ summary, onSubmitted }: Props) {
  const toast = useToast();
  const remaining = summary.total_scenarios - summary.verdict_completed;
  const ready = remaining <= 0 && summary.total_scenarios > 0;
  const running = summary.status === "scoring";

  const mutation = useMutation({
    mutationFn: () => startScoring(summary.measurement_id),
    onSuccess: (data) => {
      toast.success(`채점을 시작했습니다 (task ${data.task_id.slice(0, 8)})`);
      onSubmitted();
    },
    onError: (err: Error) => toast.error(`채점 시작 실패: ${err.message}`),
  });

  return (
    <div className="space-y-4">
      <div className="rounded-md border border-gray-200 p-4 text-sm text-gray-700">
        <p className="font-medium text-gray-900">채점 전 확인</p>
        <ul className="mt-2 list-disc space-y-1 pl-5 text-gray-600">
          <li>
            전문가 판정 {summary.verdict_completed} / {summary.total_scenarios}
            {remaining > 0 && (
              <span className="ml-1 font-medium text-red-600">— {remaining}건 남음</span>
            )}
          </li>
          <li>채점은 저장된 응답만 본다. Agent를 다시 부르지 않는다</li>
          <li>500건이면 1~2시간이 걸린다. 창을 닫아도 서버에서 계속 진행된다</li>
        </ul>
      </div>

      {!ready && summary.total_scenarios > 0 && (
        <ErrorAlert
          title="아직 채점할 수 없습니다"
          message={`전문가 판정이 ${remaining}건 남았습니다. 전부 판정된 뒤에만 채점할 수 있습니다.`}
        />
      )}

      <button
        type="button"
        className="rounded bg-blue-600 px-4 py-2 text-sm font-medium text-white disabled:bg-gray-300"
        disabled={!ready || running || mutation.isPending}
        onClick={() => mutation.mutate()}
      >
        {running ? "채점 중..." : "채점 시작"}
      </button>
    </div>
  );
}
