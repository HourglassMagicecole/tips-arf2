"use client";

import { useQuery } from "@tanstack/react-query";
import { getOptimizationStatus } from "@/lib/api/m3";

export function useOptimizationPoller(taskId: string | null | undefined) {
  return useQuery<Record<string, unknown>>({
    queryKey: ["optimization-status", taskId],
    queryFn: () => getOptimizationStatus(taskId!),
    enabled: !!taskId,
    refetchInterval: (query) => {
      const status = (query.state.data as Record<string, unknown> | undefined)?.status;
      if (status === "SUCCESS" || status === "FAILURE") return false;
      return 3000;
    },
  });
}
