/**
 * M1 API 함수 (11개 엔드포인트)
 */

import { apiFetch } from "./client";
import type {
  Template,
  CreateTemplateRequest,
  UpdateTemplateRequest,
  GenerateRequest,
  ValidateRequest,
  BenchmarkRequest,
  BenchmarkResult,
  BatchRequest,
  BatchProgress,
} from "../types/m1";

/** GET /api/v1/m1/templates */
export async function listTemplates(agentType?: string): Promise<Template[]> {
  const params = agentType ? `?agent_type=${agentType}` : "";
  return apiFetch<Template[]>(`/api/v1/m1/templates${params}`, {
    method: "GET",
  });
}

/** GET /api/v1/m1/templates/{id} */
export async function getTemplate(id: string): Promise<Template> {
  return apiFetch<Template>(`/api/v1/m1/templates/${id}`, { method: "GET" });
}

/** POST /api/v1/m1/templates */
export async function createTemplate(
  data: CreateTemplateRequest
): Promise<Template> {
  return apiFetch<Template>("/api/v1/m1/templates", {
    method: "POST",
    body: JSON.stringify(data),
  });
}

/** PUT /api/v1/m1/templates/{id} */
export async function updateTemplate(
  id: string,
  data: UpdateTemplateRequest
): Promise<Template> {
  return apiFetch<Template>(`/api/v1/m1/templates/${id}`, {
    method: "PUT",
    body: JSON.stringify(data),
  });
}

/** DELETE /api/v1/m1/templates/{id} */
export async function deleteTemplate(id: string): Promise<void> {
  return apiFetch<void>(`/api/v1/m1/templates/${id}`, { method: "DELETE" });
}

/** POST /api/v1/m1/generate */
export async function generateTestCases(
  data: GenerateRequest
): Promise<Record<string, unknown>> {
  return apiFetch<Record<string, unknown>>("/api/v1/m1/generate", {
    method: "POST",
    body: JSON.stringify(data),
  });
}

/** POST /api/v1/m1/seed-data (multipart) */
export async function uploadSeedData(
  file: File
): Promise<Record<string, unknown>> {
  const formData = new FormData();
  formData.append("file", file);
  return apiFetch<Record<string, unknown>>("/api/v1/m1/seed-data", {
    method: "POST",
    body: formData,
  });
}

/** POST /api/v1/m1/validate */
export async function validateTestCases(
  data: ValidateRequest
): Promise<Record<string, unknown>> {
  return apiFetch<Record<string, unknown>>("/api/v1/m1/validate", {
    method: "POST",
    body: JSON.stringify(data),
  });
}

/** POST /api/v1/m1/benchmark */
export async function runBenchmark(
  data: BenchmarkRequest
): Promise<BenchmarkResult> {
  return apiFetch<BenchmarkResult>("/api/v1/m1/benchmark", {
    method: "POST",
    body: JSON.stringify(data),
  });
}

/** POST /api/v1/m1/batch */
export async function startBatchGeneration(
  data: BatchRequest
): Promise<Record<string, unknown>> {
  return apiFetch<Record<string, unknown>>("/api/v1/m1/batch", {
    method: "POST",
    body: JSON.stringify(data),
  });
}

/** GET /api/v1/m1/batch/{taskId}/progress */
export async function getBatchProgress(taskId: string): Promise<BatchProgress> {
  return apiFetch<BatchProgress>(`/api/v1/m1/batch/${taskId}/progress`, {
    method: "GET",
  });
}
