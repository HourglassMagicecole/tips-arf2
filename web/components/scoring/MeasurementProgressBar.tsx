"use client";

import { useScoringStore } from "@/lib/store/scoringStore";
import { Progress } from "@/components/ui/progress";

export function MeasurementProgressBar() {
  const progress = useScoringStore((s) => s.progress);

  if (progress.phase === "idle") return null;

  const isIndeterminate = progress.totalRounds <= 0 && progress.phase !== "completed" && progress.phase !== "aborted" && progress.phase !== "idle";
  const pct =
    progress.totalRounds > 0
      ? Math.round((progress.currentRound / progress.totalRounds) * 100)
      : isIndeterminate ? -1 : 0;

  const phaseLabel = (() => {
    switch (progress.phase) {
      case "m1_running":
        return "M1 생성 중";
      case "m2_running":
        return "M2 평가 중";
      case "m3_setup":
        return "M3 설정 대기";
      case "m3_running":
        return "M3 최적화 중";
      case "completed":
        return "측정 완료";
      case "aborted":
        return "측정 중단";
      default:
        return "";
    }
  })();

  // Calculate total collected measurements for abort message
  const measurements = useScoringStore.getState().measurements;
  const totalCollected = Object.values(measurements).reduce(
    (sum, arr) => sum + arr.length,
    0,
  );

  return (
    <div className="space-y-2 border rounded-lg p-4 bg-gray-50">
      <div className="flex items-center justify-between text-sm">
        <span className="font-medium">
          {progress.phase === "aborted"
            ? `측정 중단 (수집된 데이터: ${totalCollected}건)`
            : progress.message || phaseLabel}
        </span>
        {progress.errors > 0 && (
          <span className="text-red-600 text-xs">에러: {progress.errors}건</span>
        )}
      </div>
      {isIndeterminate ? (
        <div className="h-2 w-full rounded-full bg-gray-200 overflow-hidden">
          <div className="h-full w-1/3 rounded-full bg-blue-600 animate-[indeterminate_1.5s_ease-in-out_infinite]" />
        </div>
      ) : (
        <Progress value={pct} className="h-2" />
      )}
      <div className="text-xs text-gray-500 text-right">
        {isIndeterminate ? "진행 중..." : `${pct}%`}
      </div>
    </div>
  );
}
