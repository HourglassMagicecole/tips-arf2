/**
 * M2 API 함수 (23개 엔드포인트)
 */

import { apiFetch, ApiError } from "./client";
import type {
  TestSuite,
  TestCase,
  SuiteSummary,
  MetricInfo,
  AgentStatusResponse,
  AgentConfigureRequest,
  EvaluationRequest,
  EvaluationRunCreateRequest,
  EvaluationRunCompleteRequest,
  AsyncEvaluationRequest,
  AsyncTaskSubmitResponse,
  EvaluationRun,
  RedteamRequest,
  RedteamResult,
  TaskStatusResponse,
  SingleCaseEvaluationRequest,
  SingleCaseEvaluationResponse,
  ConfigExportRequest,
  ConfigImportRequest,
  SavedConfig,
  AsyncRedteamRequest,
  PrioritizeRequest,
  PrioritizeResponse,
} from "../types/m2";

/**
 * SUITE_NOT_FOUND 에러 여부 판정.
 *
 * backend `modules/m2/evaluator.py`의 `EvaluationError(error_code="SUITE_NOT_FOUND")`가
 * APIResponse.error.code로 내려오는 케이스 + HTTP 404 케이스를 모두 포함한다.
 * UI는 이 함수로 "stale suite_id" 시그널을 식별하여 suite 목록을 invalidate한다.
 */
export function isSuiteNotFoundError(err: unknown): boolean {
  if (err instanceof ApiError) {
    if (err.code === "SUITE_NOT_FOUND") return true;
    if (err.statusCode === 404) return true;
  }
  return false;
}

/** GET /api/v1/m2/suites */
export async function listSuites(): Promise<TestSuite[]> {
  return apiFetch<TestSuite[]>("/api/v1/m2/suites", { method: "GET" });
}

/** GET /api/v1/m2/suites/{id} */
export async function getSuite(id: string): Promise<TestSuite> {
  return apiFetch<TestSuite>(`/api/v1/m2/suites/${id}`, { method: "GET" });
}

/** GET /api/v1/m2/suites/{id}/cases */
export async function getSuiteCases(id: string): Promise<TestCase[]> {
  return apiFetch<TestCase[]>(`/api/v1/m2/suites/${id}/cases`, {
    method: "GET",
  });
}

/** GET /api/v1/m2/suites/{id}/summary */
export async function getSuiteSummary(id: string): Promise<SuiteSummary> {
  return apiFetch<SuiteSummary>(`/api/v1/m2/suites/${id}/summary`, {
    method: "GET",
  });
}

/** POST /api/v1/m2/suites/upload */
export async function uploadSuite(
  data: Record<string, unknown>
): Promise<TestSuite> {
  return apiFetch<TestSuite>("/api/v1/m2/suites/upload", {
    method: "POST",
    body: JSON.stringify(data),
  });
}

/** DELETE /api/v1/m2/suites/{id} */
export async function deleteSuite(id: string): Promise<void> {
  return apiFetch<void>(`/api/v1/m2/suites/${id}`, { method: "DELETE" });
}

/** POST /api/v1/m2/agent/test-connection */
export async function testAgentConnection(
  config: Record<string, unknown>
): Promise<Record<string, unknown>> {
  return apiFetch<Record<string, unknown>>("/api/v1/m2/agent/test-connection", {
    method: "POST",
    body: JSON.stringify(config),
  });
}

/** GET /api/v1/m2/metrics */
export async function getAvailableMetrics(
  category?: string
): Promise<MetricInfo[]> {
  const params = category ? `?category=${category}` : "";
  return apiFetch<MetricInfo[]>(`/api/v1/m2/metrics${params}`, {
    method: "GET",
  });
}

/** POST test-agent /configure */
export async function configureTestAgent(data: AgentConfigureRequest): Promise<void> {
  const response = await fetch("/api/test-agent/configure", {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
    },
    body: JSON.stringify(data),
  });

  if (!response.ok) {
    throw new Error("Agent 설정 적용 실패");
  }
}

/** GET test-agent /status */
export async function getTestAgentStatus(): Promise<AgentStatusResponse> {
  const response = await fetch("/api/test-agent/status", {
    method: "GET",
    cache: "no-store",
  });

  if (!response.ok) {
    throw new Error("Agent 상태 조회 실패");
  }

  const data = await response.json();
  if (typeof data !== "object" || data === null) {
    throw new Error("Agent 상태 응답 형식이 올바르지 않습니다");
  }

  return data as AgentStatusResponse;
}

/** POST /api/v1/m2/evaluate */
export async function runEvaluation(
  data: EvaluationRequest
): Promise<Record<string, unknown>> {
  return apiFetch<Record<string, unknown>>("/api/v1/m2/evaluate", {
    method: "POST",
    body: JSON.stringify(data),
  });
}

/** POST /api/v1/m2/evaluate/async */
export async function runEvaluationAsync(
  data: AsyncEvaluationRequest
): Promise<AsyncTaskSubmitResponse> {
  return apiFetch<AsyncTaskSubmitResponse>("/api/v1/m2/evaluate/async", {
    method: "POST",
    body: JSON.stringify(data),
  });
}

/** POST /api/v1/m2/evaluate/case */
export async function evaluateSingleCase(
  data: SingleCaseEvaluationRequest
): Promise<SingleCaseEvaluationResponse> {
  return apiFetch<SingleCaseEvaluationResponse>("/api/v1/m2/evaluate/case", {
    method: "POST",
    body: JSON.stringify(data),
  });
}

/** POST /api/v1/m2/redteam */
export async function runRedteam(
  data: RedteamRequest
): Promise<RedteamResult[]> {
  return apiFetch<RedteamResult[]>("/api/v1/m2/redteam", {
    method: "POST",
    body: JSON.stringify(data),
  });
}

/** POST /api/v1/m2/redteam/async */
export async function runRedteamAsync(
  data: AsyncRedteamRequest
): Promise<AsyncTaskSubmitResponse> {
  return apiFetch<AsyncTaskSubmitResponse>("/api/v1/m2/redteam/async", {
    method: "POST",
    body: JSON.stringify(data),
  });
}

/** POST /api/v1/m2/evaluation-runs */
export async function createEvaluationRun(
  data: EvaluationRunCreateRequest
): Promise<EvaluationRun> {
  return apiFetch<EvaluationRun>("/api/v1/m2/evaluation-runs", {
    method: "POST",
    body: JSON.stringify(data),
  });
}

/** POST /api/v1/m2/evaluation-runs/{runId}/complete */
export async function completeEvaluationRun(
  runId: string,
  data: EvaluationRunCompleteRequest
): Promise<EvaluationRun> {
  return apiFetch<EvaluationRun>(`/api/v1/m2/evaluation-runs/${runId}/complete`, {
    method: "POST",
    body: JSON.stringify(data),
  });
}

/** GET /api/v1/m2/evaluation-runs */
export async function listEvaluationRuns(
  experimentId?: string
): Promise<EvaluationRun[]> {
  const params = experimentId ? `?experiment_id=${experimentId}` : "";
  return apiFetch<EvaluationRun[]>(`/api/v1/m2/evaluation-runs${params}`, {
    method: "GET",
  });
}

/** GET /api/v1/m2/evaluation-runs/{id}/results */
export async function getEvaluationRunResults(
  runId: string
): Promise<Record<string, unknown>> {
  return apiFetch<Record<string, unknown>>(
    `/api/v1/m2/evaluation-runs/${runId}/results`,
    { method: "GET" }
  );
}

/** PUT /api/v1/m2/evaluation-runs/{id}/expert-verdicts */
export async function saveExpertVerdicts(
  runId: string,
  verdicts: Array<Record<string, unknown>>
): Promise<void> {
  await apiFetch(`/api/v1/m2/evaluation-runs/${runId}/expert-verdicts`, {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(verdicts),
  });
}

/** DELETE /api/v1/m2/evaluation-runs/{id} */
export async function deleteEvaluationRun(id: string): Promise<void> {
  return apiFetch<void>(`/api/v1/m2/evaluation-runs/${id}`, { method: "DELETE" });
}

/** GET /api/v1/m2/evaluation-runs/{runId} */
export async function getEvaluationRun(runId: string): Promise<EvaluationRun> {
  return apiFetch<EvaluationRun>(`/api/v1/m2/evaluation-runs/${runId}`, {
    method: "GET",
  });
}

/** GET /api/v1/m2/tasks/{taskId}/status */
export async function getTaskStatus(
  taskId: string
): Promise<TaskStatusResponse> {
  const data = await apiFetch<TaskStatusResponse>(`/api/v1/m2/tasks/${taskId}/status`, {
    method: "GET",
  });
  // Backward compatibility: older call sites still read `.status`.
  if (!data.status) {
    return { ...data, status: data.state };
  }
  return data;
}

/** POST /api/v1/m2/redteam/prioritize */
export async function prioritizeFindings(
  data: PrioritizeRequest
): Promise<PrioritizeResponse> {
  return apiFetch<PrioritizeResponse>("/api/v1/m2/redteam/prioritize", {
    method: "POST",
    body: JSON.stringify(data),
  });
}

/** POST /api/v1/m2/configs/export */
export async function exportConfig(
  data: ConfigExportRequest
): Promise<Record<string, unknown>> {
  return apiFetch<Record<string, unknown>>("/api/v1/m2/configs/export", {
    method: "POST",
    body: JSON.stringify(data),
  });
}

/** POST /api/v1/m2/configs/import */
export async function importConfig(
  data: ConfigImportRequest
): Promise<Record<string, unknown>> {
  return apiFetch<Record<string, unknown>>("/api/v1/m2/configs/import", {
    method: "POST",
    body: JSON.stringify(data),
  });
}

/** POST /api/v1/m2/configs/save */
export async function saveConfig(
  data: Record<string, unknown>
): Promise<SavedConfig> {
  return apiFetch<SavedConfig>("/api/v1/m2/configs/save", {
    method: "POST",
    body: JSON.stringify(data),
  });
}

/** GET /api/v1/m2/configs */
export async function listConfigs(): Promise<SavedConfig[]> {
  return apiFetch<SavedConfig[]>("/api/v1/m2/configs", { method: "GET" });
}

/** GET /api/v1/m2/configs/{configId} */
export async function loadConfig(configId: string): Promise<SavedConfig> {
  return apiFetch<SavedConfig>(`/api/v1/m2/configs/${configId}`, {
    method: "GET",
  });
}
