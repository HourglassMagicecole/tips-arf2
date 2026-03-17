"use client";

import { useQuery } from "@tanstack/react-query";
import { listPipelineRuns } from "@/lib/api/pipeline";
import { useDashboardStore } from "@/lib/store/dashboardStore";
import { StatusBadge } from "@/components/common/StatusBadge";
import { LoadingSpinner } from "@/components/common/LoadingSpinner";
import { EmptyState } from "@/components/common/EmptyState";
import { ErrorAlert } from "@/components/common/ErrorAlert";
import {
  Card,
  CardHeader,
  CardTitle,
  CardContent,
} from "@/components/ui/card";

function formatDate(iso: string): string {
  return new Date(iso).toLocaleString("ko-KR", {
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
  });
}

export function RecentRunsList() {
  const setCurrentRunId = useDashboardStore((s) => s.setCurrentRunId);

  const {
    data: runs,
    isLoading,
    error,
    refetch,
  } = useQuery({
    queryKey: ["pipeline-runs"],
    queryFn: () => listPipelineRuns(10),
  });

  return (
    <Card>
      <CardHeader>
        <CardTitle>최근 실행 목록</CardTitle>
      </CardHeader>
      <CardContent>
        {error ? (
          <ErrorAlert
            message={
              error instanceof Error
                ? error.message
                : "실행 목록을 불러오지 못했습니다."
            }
            onRetry={() => refetch()}
          />
        ) : isLoading ? (
          <LoadingSpinner size="sm" label="실행 목록 로딩 중..." />
        ) : !runs || runs.length === 0 ? (
          <EmptyState title="아직 실행 내역이 없습니다" />
        ) : (
          <div className="space-y-3">
            {runs.map((run) => (
              <div
                key={run.id}
                onClick={() => setCurrentRunId(run.id)}
                className="cursor-pointer rounded-lg border p-3 transition-colors hover:bg-gray-50"
                role="button"
                tabIndex={0}
                onKeyDown={(e) => {
                  if (e.key === "Enter" || e.key === " ") {
                    setCurrentRunId(run.id);
                  }
                }}
              >
                <div className="flex items-center justify-between">
                  <span className="font-mono text-sm font-medium">
                    {run.id.substring(0, 8)}
                  </span>
                  <StatusBadge status={run.status} size="sm" />
                </div>
                <div className="mt-1 flex gap-4 text-xs text-gray-500">
                  <span>생성: {formatDate(run.created_at)}</span>
                  <span>
                    완료: {run.completed_at ? formatDate(run.completed_at) : "-"}
                  </span>
                </div>
              </div>
            ))}
          </div>
        )}
      </CardContent>
    </Card>
  );
}
