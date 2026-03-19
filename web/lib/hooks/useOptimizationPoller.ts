"use client";

import { useQuery } from "@tanstack/react-query";
import { getOptimizationStatus } from "@/lib/api/m3";
import type { OptimizationProgressResponse } from "@/lib/types/m3";

/** 폴링 간격 (ms) */
const POLL_INTERVAL_MS = 3000;

export function useOptimizationPoller(taskId: string | null | undefined) {
  return useQuery<OptimizationProgressResponse>({
    queryKey: ["optimization-status", taskId],
    queryFn: () => getOptimizationStatus(taskId!),
    enabled: !!taskId,
    refetchInterval: (query) => {
      const state = query.state.data?.state;
      if (state === "SUCCESS" || state === "FAILURE") return false;
      return POLL_INTERVAL_MS;
    },
    retry: false,
  });
}
