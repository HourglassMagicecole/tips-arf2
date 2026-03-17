"use client";

import { useState, useRef, useEffect } from "react";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { listExperiments } from "@/lib/api/experiments";
import { triggerPipeline } from "@/lib/api/pipeline";
import { useDashboardStore } from "@/lib/store/dashboardStore";
import { useToast } from "@/lib/hooks/useToast";
import { ErrorAlert } from "@/components/common/ErrorAlert";
import { LoadingSpinner } from "@/components/common/LoadingSpinner";
import {
  Card,
  CardHeader,
  CardTitle,
  CardContent,
} from "@/components/ui/card";
import { Button } from "@/components/ui/button";

export function PipelineTriggerCard() {
  const [selectedExperimentId, setSelectedExperimentId] = useState<string>("");
  const setCurrentRunId = useDashboardStore((s) => s.setCurrentRunId);
  const toast = useToast();
  const queryClient = useQueryClient();
  const mountedRef = useRef(true);

  useEffect(() => {
    mountedRef.current = true;
    return () => {
      mountedRef.current = false;
    };
  }, []);

  const {
    data: experiments,
    isLoading: experimentsLoading,
    error: experimentsError,
    refetch: refetchExperiments,
  } = useQuery({
    queryKey: ["experiments"],
    queryFn: listExperiments,
  });

  const triggerMutation = useMutation({
    mutationFn: (experimentId: string) =>
      triggerPipeline({ experiment_id: experimentId }),
    onSuccess: (result) => {
      if (!mountedRef.current) return;
      const runId = result.pipeline_run_id as string;
      setCurrentRunId(runId);
      queryClient.invalidateQueries({ queryKey: ["pipeline-runs"] });
    },
    onError: (error: Error) => {
      if (!mountedRef.current) return;
      toast.error(error.message || "파이프라인 실행 실패");
    },
  });

  const handleTrigger = () => {
    if (!selectedExperimentId) return;
    triggerMutation.mutate(selectedExperimentId);
  };

  return (
    <Card>
      <CardHeader>
        <CardTitle>파이프라인 실행</CardTitle>
      </CardHeader>
      <CardContent className="space-y-4">
        {experimentsError ? (
          <ErrorAlert
            message={
              experimentsError instanceof Error
                ? experimentsError.message
                : "실험 목록을 불러오지 못했습니다."
            }
            onRetry={() => refetchExperiments()}
          />
        ) : experimentsLoading ? (
          <LoadingSpinner size="sm" label="실험 목록 로딩 중..." />
        ) : (
          <>
            <div>
              <label
                htmlFor="experiment-select"
                className="mb-1 block text-sm font-medium text-gray-700"
              >
                실험 선택
              </label>
              <select
                id="experiment-select"
                role="combobox"
                className="w-full rounded-md border border-gray-300 bg-white px-3 py-2 text-sm shadow-sm focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500"
                value={selectedExperimentId}
                onChange={(e) => setSelectedExperimentId(e.target.value)}
              >
                <option value="">실험을 선택하세요</option>
                {experiments?.map((exp) => (
                  <option key={exp.id} value={exp.id}>
                    {exp.name}
                  </option>
                ))}
              </select>
            </div>

            <Button
              onClick={handleTrigger}
              disabled={!selectedExperimentId || triggerMutation.isPending}
              className="w-full"
            >
              {triggerMutation.isPending ? (
                <>
                  <LoadingSpinner size="sm" />
                  <span className="ml-2">실행 중...</span>
                </>
              ) : (
                "파이프라인 실행"
              )}
            </Button>
          </>
        )}
      </CardContent>
    </Card>
  );
}
