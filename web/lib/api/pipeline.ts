/**
 * Pipeline API 함수 (4개 엔드포인트)
 */

import { apiFetch } from "./client";
import type {
  PipelineTriggerRequest,
  PipelineRun,
  PipelineStatus,
} from "../types/pipeline";

/** POST /api/v1/pipeline/trigger */
export async function triggerPipeline(
  data: PipelineTriggerRequest
): Promise<Record<string, unknown>> {
  return apiFetch<Record<string, unknown>>("/api/v1/pipeline/trigger", {
    method: "POST",
    body: JSON.stringify(data),
  });
}

/** GET /api/v1/pipeline/status/{runId} */
export async function getPipelineStatus(
  runId: string
): Promise<PipelineStatus> {
  return apiFetch<PipelineStatus>(`/api/v1/pipeline/status/${runId}`, {
    method: "GET",
  });
}

/** GET /api/v1/pipeline/runs */
export async function listPipelineRuns(
  limit?: number
): Promise<PipelineRun[]> {
  const params = limit !== undefined ? `?limit=${limit}` : "";
  return apiFetch<PipelineRun[]>(`/api/v1/pipeline/runs${params}`, {
    method: "GET",
  });
}

/** POST /api/v1/pipeline/{runId}/retry */
export async function retryPipeline(
  runId: string,
  configOverride?: Record<string, unknown>
): Promise<Record<string, unknown>> {
  return apiFetch<Record<string, unknown>>(
    `/api/v1/pipeline/${runId}/retry`,
    {
      method: "POST",
      body: JSON.stringify(configOverride ?? {}),
    }
  );
}
