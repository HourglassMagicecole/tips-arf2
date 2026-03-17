"use client";

import { useEffect, useRef } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { retryPipeline } from "@/lib/api/pipeline";
import { usePipelinePoller } from "@/lib/hooks/usePipelinePoller";
import { useDashboardStore } from "@/lib/store/dashboardStore";
import { useToast } from "@/lib/hooks/useToast";
import { StatusBadge } from "@/components/common/StatusBadge";
import { ProgressBar } from "@/components/common/ProgressBar";
import { ErrorAlert } from "@/components/common/ErrorAlert";
import { LoadingSpinner } from "@/components/common/LoadingSpinner";
import {
  Card,
  CardHeader,
  CardTitle,
  CardContent,
} from "@/components/ui/card";
import { Button } from "@/components/ui/button";

export function PipelineStatusCard() {
  const currentRunId = useDashboardStore((s) => s.currentRunId);
  const setCurrentRunId = useDashboardStore((s) => s.setCurrentRunId);
  const toast = useToast();
  const toastRef = useRef(toast);
  const queryClient = useQueryClient();

  useEffect(() => {
    toastRef.current = toast;
  });
  const prevStatusRef = useRef<string | undefined>(undefined);
  const prevRunIdRef = useRef<string | null | undefined>(undefined);

  const { data, isLoading } = usePipelinePoller(currentRunId);

  // 상태 변경 감지 -> 토스트 (하나의 effect로 통합)
  useEffect(() => {
    // currentRunId 변경 시 prevStatus 초기화
    if (prevRunIdRef.current !== currentRunId) {
      prevStatusRef.current = undefined;
      prevRunIdRef.current = currentRunId;
      // currentRunId가 방금 변경되었으면, 이번 렌더의 data는 아직 이전 run의 것일 수 있음
      // data.run_id가 새 currentRunId와 일치할 때까지 대기
      if (data?.run_id && data.run_id !== currentRunId) return;
    }

    if (!data?.status) return;
    if (prevStatusRef.current === data.status) return;

    if (data.status === "completed" && prevStatusRef.current !== undefined) {
      toastRef.current.success("파이프라인이 완료되었습니다.");
    }
    if (data.status === "failed" && prevStatusRef.current !== undefined) {
      toastRef.current.error("파이프라인 실행이 실패했습니다.");
    }

    prevStatusRef.current = data.status;
  }, [data?.status, data?.run_id, currentRunId]);

  const retryMutation = useMutation({
    mutationFn: (runId: string) => retryPipeline(runId),
    onSuccess: (result) => {
      const newRunId = result.pipeline_run_id as string;
      setCurrentRunId(newRunId);
      prevStatusRef.current = undefined;
      queryClient.invalidateQueries({ queryKey: ["pipeline-runs"] });
    },
    onError: (error: Error) => {
      toast.error(error.message || "재실행에 실패했습니다.");
    },
  });

  if (!currentRunId) {
    return (
      <Card>
        <CardHeader>
          <CardTitle>파이프라인 상태</CardTitle>
        </CardHeader>
        <CardContent>
          <p className="text-sm text-gray-500">
            파이프라인을 실행하면 여기에 상태가 표시됩니다.
          </p>
        </CardContent>
      </Card>
    );
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle>파이프라인 상태</CardTitle>
      </CardHeader>
      <CardContent className="space-y-4">
        {isLoading && !data ? (
          <LoadingSpinner size="sm" label="상태 로딩 중..." />
        ) : data ? (
          <>
            <div className="flex items-center gap-3">
              <StatusBadge status={data.status} />
              {data.current_module && (
                <span className="text-sm text-gray-600">
                  현재 모듈: {data.current_module}
                </span>
              )}
            </div>

            <ProgressBar value={data.progress} label="전체 진행률" />

            {data.errors && data.errors.length > 0 && (
              <ErrorAlert
                message={data.errors
                  .map((e) => (e as Record<string, unknown>).message || JSON.stringify(e))
                  .join(", ")}
                title="파이프라인 오류"
              />
            )}

            {data.status === "failed" && (
              <Button
                variant="outline"
                onClick={() => retryMutation.mutate(currentRunId)}
                disabled={retryMutation.isPending}
              >
                {retryMutation.isPending ? "재실행 중..." : "재실행"}
              </Button>
            )}
          </>
        ) : null}
      </CardContent>
    </Card>
  );
}
