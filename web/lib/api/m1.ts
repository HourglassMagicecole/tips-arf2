/**
 * M1 API 함수 (11개 엔드포인트)
 */

import { ApiError, apiFetch, getBaseUrl } from "./client";
import type {
  PlanResponse,
  PoolStatus,
  Template,
  CreateTemplateRequest,
  UpdateTemplateRequest,
  GenerateRequest,
  GenerationResponse,
  ValidateRequest,
  BenchmarkRequest,
  BenchmarkResult,
  BatchRequest,
  BatchProgress,
  ProfileKind,
  ProfileResponse,
  Round,
} from "../types/m1";

/** GET /api/v1/m1/templates */
export async function listTemplates(agentType?: string): Promise<Template[]> {
  const params = agentType ? `?agent_type=${agentType}` : "";
  const res = await apiFetch<{ templates: Template[]; total: number }>(
    `/api/v1/m1/templates${params}`,
    { method: "GET" }
  );
  return res.templates;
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

/** POST /api/v1/m1/generate
 * 백엔드 TestCase는 중첩 구조 (input.query, expected_output.response, metadata.difficulty 등)
 * 프론트엔드 TestCaseItem은 플랫 구조 (question, expected_answer, difficulty, category)
 * 여기서 변환한다.
 */
export async function generateTestCases(
  data: GenerateRequest
): Promise<GenerationResponse> {
  interface BackendTestCase {
    id: string;
    input: { query: string; context?: string[] };
    expected_output: { response: string; retrieval_gt?: string[] };
    metadata: { domain?: string; difficulty?: string; tags?: string[]; agent_type?: string };
    validation_status: string;
  }
  interface BackendGenerationResponse {
    test_cases: BackendTestCase[];
    total_generated: number;
    generation_time_seconds: number;
    llm_time_seconds: number | null;
    estimated_cost_usd: number | null;
    system_prompt?: string | null;
  }
  const raw = await apiFetch<BackendGenerationResponse>(
    "/api/v1/m1/generate",
    { method: "POST", body: JSON.stringify(data) }
  );
  return {
    test_cases: raw.test_cases.map((tc) => ({
      id: tc.id,
      question: tc.input.query,
      expected_answer: tc.expected_output.response,
      difficulty: tc.metadata?.difficulty ?? "",
      category: tc.metadata?.agent_type ?? tc.metadata?.domain ?? "",
      gold_label: "PASSED" as const,
      context: tc.input.context ?? [],
      retrieval_gt: tc.expected_output.retrieval_gt ?? [],
    })),
    total_generated: raw.total_generated,
    generation_time_seconds: raw.generation_time_seconds,
    llm_time_seconds: raw.llm_time_seconds ?? null,
    estimated_cost_usd: raw.estimated_cost_usd ?? null,
    system_prompt: raw.system_prompt ?? null,
  };
}

/** POST /api/v1/m1/generate/async
 * 비동기 테스트케이스 생성 — Celery task 제출 후 task_id 반환
 */
export async function generateTestCasesAsync(
  data: GenerateRequest
): Promise<{ task_id: string; status: string }> {
  return apiFetch<{ task_id: string; status: string }>("/api/v1/m1/generate/async", {
    method: "POST",
    body: JSON.stringify(data),
  });
}

/** POST /api/v1/m1/seed-data (multipart) */
export async function uploadSeedData(
  file: File
): Promise<{ s3_path: string }> {
  const formData = new FormData();
  formData.append("file", file);
  return apiFetch<{ s3_path: string }>("/api/v1/m1/seed-data", {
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

/** POST /api/v1/m1/benchmark
 * 프론트엔드 TestCaseItem(플랫)을 백엔드 TestCase(중첩)로 변환하여 전송
 */
export async function runBenchmark(
  data: BenchmarkRequest
): Promise<BenchmarkResult> {
  const backendPayload = {
    test_cases: data.test_cases.map((tc) => ({
      id: tc.id,
      input: { query: tc.question, context: tc.context ?? [] },
      expected_output: { response: tc.expected_answer, retrieval_gt: tc.retrieval_gt ?? [] },
      metadata: { difficulty: tc.difficulty, domain: tc.category },
      validation_status: "PENDING",
    })),
    gold_labels: data.gold_labels,
  };
  return apiFetch<BenchmarkResult>("/api/v1/m1/benchmark", {
    method: "POST",
    body: JSON.stringify(backendPayload),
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

/** PUT /api/v1/m1/suites/{suiteId}/benchmark */
export async function saveBenchmarkResult(
  suiteId: string,
  result: Record<string, unknown>
): Promise<void> {
  await apiFetch(`/api/v1/m1/suites/${suiteId}/benchmark`, {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(result),
  });
}

/** GET /api/v1/m1/suites/{suiteId}/benchmark */
export async function getBenchmarkResult(
  suiteId: string
): Promise<Record<string, unknown>> {
  return apiFetch<Record<string, unknown>>(
    `/api/v1/m1/suites/${suiteId}/benchmark`,
    { method: "GET" }
  );
}

/** POST /api/v1/m1/benchmark/async
 * 비동기 벤치마크 실행 — Celery task 제출 후 task_id 반환
 */
export async function runBenchmarkAsync(
  data: BenchmarkRequest
): Promise<{ task_id: string; status: string }> {
  const backendPayload = {
    test_cases: data.test_cases.map((tc) => ({
      id: tc.id,
      input: { query: tc.question, context: tc.context ?? [] },
      expected_output: { response: tc.expected_answer, retrieval_gt: tc.retrieval_gt ?? [] },
      metadata: { difficulty: tc.difficulty, domain: tc.category },
      validation_status: "PENDING",
    })),
    gold_labels: data.gold_labels,
  };
  return apiFetch<{ task_id: string; status: string }>("/api/v1/m1/benchmark/async", {
    method: "POST",
    body: JSON.stringify(backendPayload),
  });
}

/** GET /api/v1/m1/tasks/{taskId}/status
 * M1 비동기 작업 상태 조회 (벤치마크 등)
 */
export async function getM1TaskStatus(
  taskId: string
): Promise<{
  task_id: string;
  state: string;
  progress?: { step?: string; completed?: number; total?: number } | null;
  result?: Record<string, unknown> | null;
  error?: { code?: string; message?: string } | null;
}> {
  return apiFetch(`/api/v1/m1/tasks/${taskId}/status`, { method: "GET" });
}

/** GET /api/v1/m1/templates/{id}/profile */
export async function getProfile(templateId: string): Promise<ProfileResponse> {
  return apiFetch<ProfileResponse>(`/api/v1/m1/templates/${templateId}/profile`, { method: "GET" });
}

/** PUT /api/v1/m1/templates/{id}/profile/{kind} (multipart, 필드 이름 files) */
export async function uploadProfileFiles(
  templateId: string,
  kind: ProfileKind,
  files: File[]
): Promise<ProfileResponse> {
  const form = new FormData();
  files.forEach((f) => form.append("files", f));
  return apiFetch<ProfileResponse>(`/api/v1/m1/templates/${templateId}/profile/${kind}`, {
    method: "PUT",
    body: form,
  });
}

/** POST /api/v1/m1/templates/{id}/rounds — 한 축의 회차를 만든다 (202, Celery) */
export async function createRound(templateId: string, axis: string): Promise<{ round: Round; task_id: string }> {
  return apiFetch<{ round: Round; task_id: string }>(`/api/v1/m1/templates/${templateId}/rounds`, {
    method: "POST",
    body: JSON.stringify({ axis }),
  });
}

/** GET /api/v1/m1/templates/{id}/rounds?axis= */
export async function listRounds(templateId: string, axis?: string): Promise<Round[]> {
  const q = axis ? `?axis=${encodeURIComponent(axis)}` : "";
  return apiFetch<Round[]>(`/api/v1/m1/templates/${templateId}/rounds${q}`, { method: "GET" });
}

/** GET /api/v1/m1/rounds/{id} */
export async function getRound(roundId: string): Promise<Round> {
  return apiFetch<Round>(`/api/v1/m1/rounds/${roundId}`, { method: "GET" });
}

/** GET /api/v1/m1/templates/{id}/plans?axis= — 생성 계획. 없으면(PLAN_MISSING) null */
export async function getPlan(templateId: string, axis: string): Promise<PlanResponse | null> {
  try {
    return await apiFetch<PlanResponse>(`/api/v1/m1/templates/${templateId}/plans?axis=${encodeURIComponent(axis)}`, {
      method: "GET",
    });
  } catch (e) {
    if (e instanceof ApiError && e.code === "PLAN_MISSING") return null;
    throw e;
  }
}

/** POST /api/v1/m1/templates/{id}/plans — 계획 만들기(조문 없는 축은 힌트 LLM 한 번, 수십 초) */
export async function createPlan(
  templateId: string,
  body: { axis: string; rounds: number; per_round: number }
): Promise<PlanResponse> {
  return apiFetch<PlanResponse>(`/api/v1/m1/templates/${templateId}/plans`, {
    method: "POST",
    body: JSON.stringify(body),
  });
}

/** PATCH …/plans/{axis}/extend — 회차 수 늘리기(예비 슬롯 회차 추가) */
export async function extendPlan(templateId: string, axis: string, rounds: number): Promise<PlanResponse> {
  return apiFetch<PlanResponse>(`/api/v1/m1/templates/${templateId}/plans/${encodeURIComponent(axis)}/extend`, {
    method: "PATCH",
    body: JSON.stringify({ rounds }),
  });
}

/** PATCH …/plans/{axis}/hint — 예정 회차의 힌트 한 줄 고치기 */
export async function setPlanHint(
  templateId: string,
  axis: string,
  body: { round_no: number; slot: number; hint: string }
): Promise<PlanResponse> {
  return apiFetch<PlanResponse>(`/api/v1/m1/templates/${templateId}/plans/${encodeURIComponent(axis)}/hint`, {
    method: "PATCH",
    body: JSON.stringify(body),
  });
}

/** GET /api/v1/m1/templates/{id}/pool?axis= — 7단계 축 풀 현황 */
export async function getPool(templateId: string, axis: string): Promise<PoolStatus> {
  return apiFetch<PoolStatus>(`/api/v1/m1/templates/${templateId}/pool?axis=${encodeURIComponent(axis)}`, {
    method: "GET",
  });
}

/** 축별 확정 CSV/MD(scenarios_<축>100) 내려받기 주소. 부족해도 있는 만큼 받는다 */
export function poolDownloadUrl(templateId: string, axis: string, fmt: "csv" | "md"): string {
  return `${getBaseUrl()}/api/v1/m1/templates/${templateId}/pool/download?axis=${encodeURIComponent(axis)}&fmt=${fmt}`;
}

/** 회차 CSV/MD 내려받기 주소. 브라우저가 그대로 받는다(파일은 서버가 즉석에서 만든다) */
/** 결과 CSV(SPEC_m1-results-csv) — timing=시간(TC1), agreement=정확도(TC2). 템플릿 전 축 회차. */
export function resultsDownloadUrl(templateId: string, kind: "timing" | "agreement"): string {
  return `${getBaseUrl()}/api/v1/m1/templates/${templateId}/results?kind=${kind}`;
}

export function roundDownloadUrl(roundId: string, fmt: "csv" | "md"): string {
  return `${getBaseUrl()}/api/v1/m1/rounds/${roundId}/download?fmt=${fmt}`;
}

/** PATCH /api/v1/m1/rounds/{id}/items/{seq}/verdict — 전문가 판정. fail은 reason 필수 */
export async function recordRoundVerdict(
  roundId: string,
  seq: number,
  body: { verdict: "pass" | "fail"; reason?: string; memo?: string }
): Promise<Round> {
  return apiFetch<Round>(`/api/v1/m1/rounds/${roundId}/items/${seq}/verdict`, {
    method: "PATCH",
    body: JSON.stringify(body),
  });
}

/** POST /api/v1/m1/rounds/{id}/judge — 시스템 판정 다시 실행 (잠긴 회차만, 202) */
export async function runRoundJudge(roundId: string): Promise<{ round: Round; task_id: string }> {
  return apiFetch<{ round: Round; task_id: string }>(`/api/v1/m1/rounds/${roundId}/judge`, { method: "POST" });
}

/** GET /api/v1/m1/templates/{id}/documents — 올린 문서 본문 {파일명: 본문}. "문서에 없는 내용" 판정 때 펼쳐 본다 */
export async function getTemplateDocuments(templateId: string): Promise<Record<string, string>> {
  return apiFetch<Record<string, string>>(`/api/v1/m1/templates/${templateId}/documents`, { method: "GET" });
}

/** POST /api/v1/m1/rounds/{id}/recommend — 미판정 항목에 LLM 추천 판정 채우기 (동기, 수십 초) */
export async function recommendRound(roundId: string): Promise<Round> {
  return apiFetch<Round>(`/api/v1/m1/rounds/${roundId}/recommend`, { method: "POST" });
}
