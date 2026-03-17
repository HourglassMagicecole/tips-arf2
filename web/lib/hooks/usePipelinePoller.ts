"use client";

import { useQuery } from "@tanstack/react-query";
import { getPipelineStatus } from "@/lib/api/pipeline";
import type { PipelineStatus } from "@/lib/types/pipeline";

export function usePipelinePoller(runId: string | null | undefined) {
  return useQuery<PipelineStatus>({
    queryKey: ["pipeline-status", runId],
    queryFn: () => getPipelineStatus(runId!),
    enabled: !!runId,
    refetchInterval: (query) => {
      const status = query.state.data?.status;
      if (status === "completed" || status === "failed") return false;
      return 5000;
    },
  });
}
