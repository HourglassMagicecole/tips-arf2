/**
 * M3 API 함수 (14개 엔드포인트)
 */

import { apiFetch, ApiError, getBaseUrl } from "./client";
import type {
  FixedPlanResponse,
  PipelineRegistry,
  PipelineConfigRequest,
  PipelineConfigResponse,
  OptimizationStartRequest,
  OptimizationStartResponse,
  OptimizationProgressResponse,
  OptimizationRun,
  OptimizationReport,
  OptimizationReportResponse,
  ConfigExportRequest,
  ConfigImportRequest,
  SavedConfig,
  DataHints,
  ExperimentSuite,
  LlmTrackConfig,
  SuggestVariantsResponse,
  RagSuggestResponse,
  RagTrackStartRequest,
  M3TrialItem,
  ReviewStatus,
} from "../types/m3";

/** GET /api/v1/m3/pipeline/registry */
export async function getPipelineRegistry(): Promise<PipelineRegistry> {
  return apiFetch<PipelineRegistry>("/api/v1/m3/pipeline/registry", {
    method: "GET",
  });
}

/** POST /api/v1/m3/pipeline/config */
export async function createPipelineConfig(
  data: PipelineConfigRequest
): Promise<PipelineConfigResponse> {
  return apiFetch<PipelineConfigResponse>("/api/v1/m3/pipeline/config", {
    method: "POST",
    body: JSON.stringify(data),
  });
}

/** GET /api/v1/m3/optimization-runs */
export async function listOptimizationRuns(
  experimentId?: string
): Promise<OptimizationRun[]> {
  const params = experimentId ? `?experiment_id=${experimentId}` : "";
  return apiFetch<OptimizationRun[]>(`/api/v1/m3/optimization-runs${params}`, {
    method: "GET",
  });
}

/** DELETE /api/v1/m3/optimization-runs/{id} */
export async function deleteOptimizationRun(id: string): Promise<void> {
  return apiFetch<void>(`/api/v1/m3/optimization-runs/${id}`, { method: "DELETE" });
}

/** POST /api/v1/m3/optimization/start */
export async function startOptimization(
  data: OptimizationStartRequest
): Promise<OptimizationStartResponse> {
  return apiFetch<OptimizationStartResponse>("/api/v1/m3/optimization/start", {
    method: "POST",
    body: JSON.stringify(data),
  });
}

/** GET /api/v1/m3/optimization/{id} */
export async function getOptimizationRun(id: string): Promise<OptimizationRun> {
  return apiFetch<OptimizationRun>(`/api/v1/m3/optimization/${id}`, {
    method: "GET",
  });
}

/** GET /api/v1/m3/optimization/task/{taskId}/status */
export async function getOptimizationStatus(
  taskId: string
): Promise<OptimizationProgressResponse> {
  return apiFetch<OptimizationProgressResponse>(
    `/api/v1/m3/optimization/task/${taskId}/status`,
    { method: "GET" }
  );
}

/** GET /api/v1/m3/optimization/{id}/report */
export async function getOptimizationReport(
  id: string
): Promise<OptimizationReportResponse> {
  return apiFetch<OptimizationReportResponse>(`/api/v1/m3/optimization/${id}/report`, {
    method: "GET",
  });
}

/** GET /api/v1/m3/optimization/{id}/report/download (바이너리) */
export async function downloadOptimizationYaml(id: string): Promise<Blob> {
  const baseUrl = getBaseUrl();
  const response = await fetch(
    `${baseUrl}/api/v1/m3/optimization/${id}/report/download`
  );
  if (!response.ok) {
    throw new ApiError(
      "DOWNLOAD_ERROR",
      `다운로드 실패: HTTP ${response.status}`,
      response.status
    );
  }
  return response.blob();
}

/** POST /api/v1/m3/config/export */
export async function exportConfig(
  data: ConfigExportRequest
): Promise<Record<string, unknown>> {
  return apiFetch<Record<string, unknown>>("/api/v1/m3/config/export", {
    method: "POST",
    body: JSON.stringify(data),
  });
}

/** POST /api/v1/m3/config/import */
export async function importConfig(
  data: ConfigImportRequest
): Promise<Record<string, unknown>> {
  return apiFetch<Record<string, unknown>>("/api/v1/m3/config/import", {
    method: "POST",
    body: JSON.stringify(data),
  });
}

/** POST /api/v1/m3/config/save */
export async function saveConfig(
  data: Record<string, unknown>
): Promise<SavedConfig> {
  return apiFetch<SavedConfig>("/api/v1/m3/config/save", {
    method: "POST",
    body: JSON.stringify(data),
  });
}

/** GET /api/v1/m3/config */
export async function listConfigs(): Promise<SavedConfig[]> {
  return apiFetch<SavedConfig[]>("/api/v1/m3/config", { method: "GET" });
}

/** GET /api/v1/m3/config/{configId} */
export async function loadConfig(configId: string): Promise<SavedConfig> {
  return apiFetch<SavedConfig>(`/api/v1/m3/config/${configId}`, {
    method: "GET",
  });
}

/** GET /api/v1/m3/experiments/{id}/test-suites */
export async function listExperimentSuites(
  experimentId: string
): Promise<ExperimentSuite[]> {
  return apiFetch<ExperimentSuite[]>(
    `/api/v1/m3/experiments/${experimentId}/test-suites`,
    { method: "GET" }
  );
}

/** GET /api/v1/m3/experiments/{id}/data-hints */
export async function getDataHints(experimentId: string): Promise<DataHints> {
  return apiFetch<DataHints>(
    `/api/v1/m3/experiments/${experimentId}/data-hints`,
    { method: "GET" }
  );
}

/** POST /api/v1/m3/llm-track/suggest-variants — 실패 사례에서 지시 후보 제안 */
export async function suggestVariants(
  measurementId: string
): Promise<SuggestVariantsResponse> {
  return apiFetch<SuggestVariantsResponse>(
    "/api/v1/m3/llm-track/suggest-variants",
    {
      method: "POST",
      body: JSON.stringify({ measurement_id: measurementId }),
    }
  );
}

/** POST /api/v1/m3/optimization/llm/start — LLM 트랙 판 시작 */
export async function startLlmOptimization(
  config: LlmTrackConfig,
  experimentId: string
): Promise<OptimizationStartResponse> {
  return apiFetch<OptimizationStartResponse>(
    "/api/v1/m3/optimization/llm/start",
    {
      method: "POST",
      body: JSON.stringify({ config, experiment_id: experimentId }),
    }
  );
}

/** POST /api/v1/m3/optimization/rag/start — RAG 판 시작 */
export async function startRagOptimization(
  request: RagTrackStartRequest
): Promise<OptimizationStartResponse> {
  return apiFetch<OptimizationStartResponse>(
    "/api/v1/m3/optimization/rag/start",
    {
      method: "POST",
      body: JSON.stringify(request),
    }
  );
}

/** GET /api/v1/m3/fixed-plans/{track}/{category} — 축별 고정 계획 (SPEC_m3-fixed-plans). 없으면 404가 던져진다 */
export async function getFixedPlan<T = Record<string, unknown>>(
  track: "llm" | "rag",
  category: string
): Promise<FixedPlanResponse<T>> {
  return apiFetch<FixedPlanResponse<T>>(
    `/api/v1/m3/fixed-plans/${track}/${encodeURIComponent(category)}`
  );
}

/** POST /api/v1/m3/optimization/rag/suggest — 실패 사례에서 RAG 8노드 탐색 계획 제안 (PLAN §14) */
export async function suggestRagPlan(measurementId: string): Promise<RagSuggestResponse> {
  return apiFetch<RagSuggestResponse>("/api/v1/m3/optimization/rag/suggest", {
    method: "POST",
    body: JSON.stringify({ measurement_id: measurementId }),
  });
}

/** GET /api/v1/m3/optimization/{id}/trials — 조합별 결과 목록 */
export async function getOptimizationTrials(
  optimizationRunId: string
): Promise<M3TrialItem[]> {
  return apiFetch<M3TrialItem[]>(
    `/api/v1/m3/optimization/${optimizationRunId}/trials`,
    { method: "GET" }
  );
}

/** POST /optimization/{id}/rerun-failed — 실패 조합(채점기 거부 등)만 같은 구성으로 다시 실행 */
export async function rerunFailedCombinations(
  runId: string
): Promise<{ optimization_run_id: string; rerun: number; task_id: string }> {
  return apiFetch(`/api/v1/m3/optimization/${runId}/rerun-failed`, { method: "POST" });
}

/** POST /optimization/{id}/review/start — 뒤집힘 감지·재검토 열기 */
export async function startFlipReview(runId: string): Promise<ReviewStatus> {
  return apiFetch<ReviewStatus>(`/api/v1/m3/optimization/${runId}/review/start`, { method: "POST" });
}

/** GET /optimization/{id}/review — 재검토 상태·항목(화면 재료 포함) */
export async function getFlipReview(runId: string): Promise<ReviewStatus> {
  return apiFetch<ReviewStatus>(`/api/v1/m3/optimization/${runId}/review`, { method: "GET" });
}

/** POST /optimization/{id}/review/verdict — 뒤집힌 건 하나의 전문가 판정 (건별 즉시 저장) */
export async function postFlipVerdict(
  runId: string,
  scenarioId: string,
  verdict: "pass" | "fail"
): Promise<ReviewStatus> {
  return apiFetch<ReviewStatus>(`/api/v1/m3/optimization/${runId}/review/verdict`, {
    method: "POST",
    body: JSON.stringify({ scenario_id: scenarioId, expert_verdict: verdict }),
  });
}

/** POST /optimization/{id}/review/complete — 개선도 확정 */
export async function completeFlipReview(runId: string): Promise<ReviewStatus> {
  return apiFetch<ReviewStatus>(`/api/v1/m3/optimization/${runId}/review/complete`, { method: "POST" });
}

/** POST /optimization/{id}/review/recommend — 미판정 뒤집힘에 LLM 추천 판정 채우기 (수십 초) */
export async function recommendFlipVerdicts(runId: string): Promise<ReviewStatus> {
  return apiFetch<ReviewStatus>(`/api/v1/m3/optimization/${runId}/review/recommend`, { method: "POST" });
}

/** GET /optimization/llm/agent-persona — test-agent 운영 구성(페르소나 원문 등) */
export async function getAgentPersona(): Promise<{
  system_prompt: string;
  persona_sha256: string | null;
  model: string | null;
  reasoning_effort: string | null;
  verbosity: string | null;
  security_mode: string | null;
  configured: boolean | null;
}> {
  return apiFetch("/api/v1/m3/optimization/llm/agent-persona", { method: "GET" });
}

/** 뒤집힌 건 CSV(양방향 + 재검토 결과) — 브라우저가 직접 받도록 URL만 준다 */
export function flipsDownloadUrl(optimizationRunId: string): string {
  return `${getBaseUrl()}/api/v1/m3/optimization/${optimizationRunId}/review/flips.csv`;
}
