"use client";

import { useQuery } from "@tanstack/react-query";
import { getTaskStatus } from "@/lib/api/m2";
import type { TaskStatusResponse } from "@/lib/types/m2";

export function useTaskPoller(taskId: string | null | undefined) {
  return useQuery<TaskStatusResponse>({
    queryKey: ["task-status", taskId],
    queryFn: () => getTaskStatus(taskId!),
    enabled: !!taskId,
    refetchInterval: (query) => {
      const status = query.state.data?.status;
      if (status === "SUCCESS" || status === "FAILURE") return false;
      return 2000;
    },
  });
}
