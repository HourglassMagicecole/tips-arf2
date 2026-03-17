/**
 * Experiments API 함수 (3개 엔드포인트)
 */

import { apiFetch } from "./client";
import type { Experiment, ExperimentListResponse } from "../types/experiments";

/** GET /api/v1/experiments */
export async function listExperiments(): Promise<Experiment[]> {
  const res = await apiFetch<ExperimentListResponse>("/api/v1/experiments", { method: "GET" });
  return res.experiments;
}

/** POST /api/v1/experiments */
export async function createExperiment(name: string): Promise<Experiment> {
  return apiFetch<Experiment>("/api/v1/experiments", {
    method: "POST",
    body: JSON.stringify({ name }),
  });
}

/** DELETE /api/v1/experiments/{id} */
export async function deleteExperiment(id: string): Promise<void> {
  return apiFetch<void>(`/api/v1/experiments/${id}`, { method: "DELETE" });
}
