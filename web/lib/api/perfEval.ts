/**
 * 성능 평가 상태 저장/조회 API
 */
import { apiFetch } from "./client";

export interface PerfEvalStateResponse {
  experiment_id: string;
  module: string;
  state_json: Record<string, unknown>;
  updated_at: string;
}

/** GET /api/v1/perf-eval/state/{experimentId}/{module} */
export async function getPerfEvalState(
  experimentId: string,
  module: string,
): Promise<PerfEvalStateResponse | null> {
  return apiFetch<PerfEvalStateResponse | null>(
    `/api/v1/perf-eval/state/${experimentId}/${module}`,
    { method: "GET" },
  );
}

/** PUT /api/v1/perf-eval/state */
export async function savePerfEvalState(
  experimentId: string,
  module: string,
  stateJson: Record<string, unknown>,
): Promise<PerfEvalStateResponse> {
  return apiFetch<PerfEvalStateResponse>("/api/v1/perf-eval/state", {
    method: "PUT",
    body: JSON.stringify({
      experiment_id: experimentId,
      module,
      state_json: stateJson,
    }),
  });
}

/** DELETE /api/v1/perf-eval/state/{experimentId}/{module} */
export async function deletePerfEvalState(
  experimentId: string,
  module: string,
): Promise<void> {
  await apiFetch<null>(`/api/v1/perf-eval/state/${experimentId}/${module}`, {
    method: "DELETE",
  });
}
