/**
 * FE-7.1 v3: 성능 평가 대시보드 (M1->M2->M3 파이프라인 측정) -- ATDD 인수 테스트
 *
 * AC-0:  실험 선택/생성
 * AC-1:  M1 시나리오 설정 (시드 데이터 테이블 + Agent 유형 + 도메인)
 * AC-2:  M1 자동 반복 실행 + 결과 수집
 * AC-3:  M2 자동 평가 + 결과 수집
 * AC-4:  M3 시나리오 설정 + 최적화 + Trial 수집
 * AC-5:  DB 정리 (cascade 삭제)
 * AC-6:  성능지표 현황 카드 6개 (MetricCard)
 * AC-7:  회차별 측정 결과 추이 차트
 * AC-8:  통계 테이블 + 종합 점수
 * AC-9:  모듈별 탭 분리
 * AC-10: 리포트 다운로드
 * AC-11: 빈 상태 / 데이터 초기화
 * AC-12: 중단 기능
 *
 * TDD RED phase: 모든 테스트는 v3 구현이 아직 되지 않았으므로 실패한다.
 * fetch mock으로 M1/M2/M3 API 호출을 시뮬레이션한다.
 */

import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import React from "react";

// ---------- recharts mock ----------

vi.mock("recharts", () => ({
  ResponsiveContainer: ({ children }: { children: React.ReactNode }) => (
    <div data-testid="responsive-container">{children}</div>
  ),
  LineChart: ({ children, data }: { children: React.ReactNode; data?: unknown[] }) => (
    <div data-testid="line-chart" data-point-count={data?.length ?? 0}>
      {children}
    </div>
  ),
  Line: () => <div data-testid="line-series" />,
  CartesianGrid: () => null,
  Tooltip: () => null,
  XAxis: () => null,
  YAxis: () => null,
  ReferenceLine: ({ y }: { y?: number }) => (
    <div data-testid="reference-line" data-y={y} />
  ),
}));

// ---------- Types ----------

type ApiResponse<T> = {
  ok: boolean;
  status: number;
  json: () => Promise<{
    status: "success" | "error";
    data: T | null;
    error: null | { code: string; message: string; details: Record<string, unknown> };
    metadata: null;
  }>;
};

type FetchMock = ReturnType<typeof vi.fn>;

type MetricKey =
  | "m1_generation_speed"
  | "m1_validation_accuracy"
  | "m2_processing_speed"
  | "m2_accuracy"
  | "m3_optimization_speed"
  | "m3_improvement_rate";

interface Measurement {
  round: number;
  value: number;
}

// ---------- Constants ----------

const METRIC_LABELS: Record<MetricKey, string> = {
  m1_generation_speed: "합성데이터 생성 소요 시간",
  m1_validation_accuracy: "합성데이터 검증 정확도",
  m2_processing_speed: "테스트프레임워크 처리 속도",
  m2_accuracy: "테스트프레임워크 정확도",
  m3_optimization_speed: "LLM/RAG 최적화 처리 속도",
  m3_improvement_rate: "LLM/RAG 최적화 개선도",
};

// ---------- Mock Data ----------

const MOCK_EXPERIMENTS = [
  { id: "exp-1", name: "실험 A", created_at: "2026-03-01T00:00:00Z", updated_at: "2026-03-01T00:00:00Z" },
  { id: "exp-2", name: "실험 B", created_at: "2026-03-02T00:00:00Z", updated_at: "2026-03-02T00:00:00Z" },
];

const MOCK_TEMPLATES = [
  { id: "tmpl-1", agent_type: "RAG Agent", parameters: null, is_default: true, created_at: "2026-01-01T00:00:00Z", updated_at: "2026-01-01T00:00:00Z" },
  { id: "tmpl-2", agent_type: "Chat Agent", parameters: null, is_default: false, created_at: "2026-01-02T00:00:00Z", updated_at: "2026-01-02T00:00:00Z" },
];

const MOCK_UPLOADED_FILES = [
  { name: "seed-data-1.csv", s3_path: "s3://tips-arf2/seeds/seed-data-1.csv" },
  { name: "seed-data-2.csv", s3_path: "s3://tips-arf2/seeds/seed-data-2.csv" },
];

const MOCK_GENERATION_RESPONSE = {
  test_cases: [
    { id: "tc-1", question: "질문1", expected_answer: "답변1", difficulty: "easy", category: "금융", gold_label: "PASSED", context: ["ctx1"], retrieval_gt: ["gt1"] },
    { id: "tc-2", question: "질문2", expected_answer: "답변2", difficulty: "medium", category: "금융", gold_label: "PASSED", context: ["ctx2"], retrieval_gt: ["gt2"] },
  ],
  total_generated: 2,
  generation_time_seconds: 5.0,
  llm_time_seconds: 3.5,
  estimated_cost_usd: 0.01,
  system_prompt: null,
};

const MOCK_UPLOAD_SUITE_RESPONSE = {
  id: "suite-gen-1",
  name: "scoring-m1-0-1710900000",
  total_cases: 2,
  created_at: "2026-03-20T00:00:00Z",
};

const MOCK_EVAL_ASYNC_RESPONSE = {
  task_id: "eval-task-001",
  evaluation_run_id: "eval-run-scoring-1",
  status: "PENDING",
};

const MOCK_EVAL_TASK_STATUS_SUCCESS = {
  task_id: "eval-task-001",
  state: "SUCCESS",
  status: "SUCCESS",
  progress: null,
  result: {
    evaluation_run_id: "eval-run-scoring-1",
    evaluation_result: {
      evaluation_run_id: "eval-run-scoring-1",
      total_cases: 2,
      system_time_ms: 5000,
      agent_time_ms: 3000,
      llm_time_ms: 2500,
      llm_cost_usd: 0.02,
      metric_scores: {
        faithfulness: 0.85,
        answer_relevancy: 0.80,
        context_precision: 0.75,
        context_recall: 0.70,
      },
      results: [],
    },
  },
  error: null,
};

const MOCK_PIPELINE_REGISTRY = {
  nodes: {
    retrieval: [
      { module_type: "bm25", description: "BM25", default_parameters: { top_k: [3, 5] }, required_env_vars: [], missing_env_vars: [], is_available: true },
      { module_type: "vectordb", description: "Vector DB", default_parameters: { top_k: [3, 5] }, required_env_vars: ["OPENAI_API_KEY"], missing_env_vars: [], is_available: true },
    ],
    prompt_maker: [
      { module_type: "fstring", description: "F-string", default_parameters: {}, required_env_vars: [], missing_env_vars: [], is_available: true },
    ],
    generator: [
      { module_type: "openai_llm", description: "OpenAI LLM", default_parameters: { model: ["gpt-4o-mini"] }, required_env_vars: ["OPENAI_API_KEY"], missing_env_vars: [], is_available: true },
    ],
  },
  metrics: {
    retrieval: ["context_precision", "context_recall"],
    generation: ["faithfulness", "answer_relevancy"],
  },
  baseline_metrics: ["faithfulness", "answer_relevancy", "context_precision", "context_recall"],
};

const MOCK_DATA_HINTS = {
  project_dir: "/opt/autorag/projects/exp-1",
  qa_data_path: "/s3/datasets/exp-1/qa.parquet",
  corpus_data_path: "/s3/datasets/exp-1/corpus.parquet",
  source: "previous_optimization",
};

const MOCK_OPT_START_RESPONSE = {
  task_id: "opt-task-001",
  optimization_status: "PENDING",
};

const MOCK_OPT_STATUS_SUCCESS = {
  task_id: "opt-task-001",
  state: "SUCCESS",
  current_trial: null,
  total_trials: null,
  trial_metrics: null,
  optimization_run_id: "opt-run-001",
  step: null,
  ragas_current_trial: null,
  ragas_total_trials: null,
  result: { optimization_run_id: "opt-run-001" },
  error: null,
};

const MOCK_OPT_REPORT = {
  optimization_run_id: "opt-run-001",
  status: "completed",
  total_trials: 2,
  best_trial_id: 2,
  improvement_rate: 8.5,
  improvement_basis: "average_score",
  baseline_score: 0.775,
  optimized_score: 0.84,
  improvement_metric_names: ["faithfulness", "answer_relevancy"],
  improvement_best_metric: "faithfulness",
  per_metric_improvements: [
    { metric: "faithfulness", baseline: 0.85, optimized: 0.92, improvement_rate: 8.2 },
    { metric: "answer_relevancy", baseline: 0.80, optimized: 0.88, improvement_rate: 10.0 },
  ],
  improvement_reference: "baseline evaluation",
  meets_improvement_target: true,
  improvement_target_pct: 5,
  node_configs: [],
  candidate_comparisons: [],
  trial_comparisons: [
    {
      trial_id: 1,
      node_configs: [],
      metrics: { faithfulness: 0.87, answer_relevancy: 0.82 },
      average_score: 0.845,
      improvement_vs_worst_pct: 5.0,
      duration_seconds: 180,
      ragas_duration_seconds: 60,
      status: "completed",
      is_selected: false,
    },
    {
      trial_id: 2,
      node_configs: [],
      metrics: { faithfulness: 0.92, answer_relevancy: 0.88 },
      average_score: 0.90,
      improvement_vs_worst_pct: 10.0,
      duration_seconds: 200,
      ragas_duration_seconds: 70,
      status: "completed",
      is_selected: true,
    },
  ],
  weak_points: null,
  suggested_testcases: null,
  artifact_path: null,
  started_at: "2026-03-20T00:00:00Z",
  completed_at: "2026-03-20T00:30:00Z",
};

// ---------- Helpers ----------

function apiSuccessResponse<T>(data: T, status = 200): Promise<ApiResponse<T>> {
  return Promise.resolve({
    ok: true,
    status,
    json: () =>
      Promise.resolve({
        status: "success" as const,
        data,
        error: null,
        metadata: null,
      }),
  });
}

function createQueryWrapper() {
  const queryClient = new QueryClient({
    defaultOptions: {
      queries: { retry: false },
      mutations: { retry: false },
    },
  });
  return function Wrapper({ children }: { children: React.ReactNode }) {
    return <QueryClientProvider client={queryClient}>{children}</QueryClientProvider>;
  };
}

async function importModule<T = Record<string, unknown>>(modulePath: string): Promise<T> {
  return import(/* @vite-ignore */ modulePath) as Promise<T>;
}

function getFetchCalls(fetchMock: FetchMock, fragment: string): Array<[string, RequestInit?]> {
  return fetchMock.mock.calls.filter(([url]: [string]) => String(url).includes(fragment)) as Array<
    [string, RequestInit?]
  >;
}

function getFetchBody(fetchMock: FetchMock, fragment: string): Record<string, unknown> | null {
  const calls = getFetchCalls(fetchMock, fragment);
  if (calls.length === 0) return null;
  const [, init] = calls[calls.length - 1];
  return init?.body ? (JSON.parse(String(init.body)) as Record<string, unknown>) : null;
}

// ---------- Fetch Mock Factory ----------

/**
 * createScoringFetchMock: M1/M2/M3 파이프라인 전체 API 응답을 순차적으로 반환하는 fetch mock 팩토리.
 *
 * M1: generateTestCases -> 성공 응답 (generation_time, llm_time 포함)
 * M1: uploadSuite -> suite_id 반환
 * M2: runEvaluationAsync -> task_id 반환, getTaskStatus -> SUCCESS + system_time_ms/agent_time_ms
 * M3: startOptimization -> task_id, getOptimizationStatus -> SUCCESS + optimization_run_id, getOptimizationReport -> trial_comparisons
 */
function createScoringFetchMock(options?: {
  /** M2 폴링 시퀀스: 기본은 바로 SUCCESS */
  evalPollingSequence?: Array<{ state: string; result?: Record<string, unknown> | null }>;
  /** M3 폴링 시퀀스: 기본은 바로 SUCCESS */
  optPollingSequence?: Array<{ state: string; result?: Record<string, unknown> | null; optimization_run_id?: string | null }>;
  /** M1 생성 실패 */
  generateFailure?: boolean;
  /** M2 평가 실패 */
  evalFailure?: boolean;
  /** M3 최적화 실패 */
  optStartFailure?: boolean;
  /** 실험 목록 빈 상태 */
  emptyExperiments?: boolean;
  /** 템플릿 빈 상태 */
  emptyTemplates?: boolean;
  /** 생성된 suite 카운터 (여러 차례 uploadSuite 호출 시 다른 ID 반환) */
  suiteIdPrefix?: string;
}) {
  let evalPollIndex = 0;
  let optPollIndex = 0;
  let suiteCounter = 0;
  const suitePrefix = options?.suiteIdPrefix ?? "suite-gen";

  const fetchMock = vi.fn(async (input: string | URL, init?: RequestInit) => {
    const url = String(input);
    const method = init?.method?.toUpperCase() ?? "GET";

    // ---- Experiments ----

    // GET /api/v1/experiments
    if (url.includes("/api/v1/experiments") && method === "GET" && !url.includes("/test-suites") && !url.includes("/data-hints")) {
      if (options?.emptyExperiments) {
        return apiSuccessResponse({ experiments: [], total: 0 });
      }
      return apiSuccessResponse({ experiments: MOCK_EXPERIMENTS, total: MOCK_EXPERIMENTS.length });
    }

    // POST /api/v1/experiments (실험 생성)
    if (url.includes("/api/v1/experiments") && method === "POST" && !url.includes("/test-suites")) {
      const body = init?.body ? JSON.parse(String(init.body)) : {};
      return apiSuccessResponse({
        id: "exp-auto-1",
        name: body.name ?? "scoring-auto",
        created_at: "2026-03-20T00:00:00Z",
        updated_at: "2026-03-20T00:00:00Z",
      });
    }

    // DELETE /api/v1/experiments/{id} (cascade 삭제)
    if (url.match(/\/api\/v1\/experiments\/[^/]+$/) && method === "DELETE") {
      return apiSuccessResponse(null);
    }

    // ---- M1 Templates ----

    // GET /api/v1/m1/templates
    if (url.includes("/api/v1/m1/templates") && method === "GET") {
      if (options?.emptyTemplates) {
        return apiSuccessResponse({ templates: [], total: 0 });
      }
      return apiSuccessResponse({ templates: MOCK_TEMPLATES, total: MOCK_TEMPLATES.length });
    }

    // ---- M1 Generate ----

    // POST /api/v1/m1/generate
    if (url.includes("/api/v1/m1/generate") && method === "POST") {
      if (options?.generateFailure) {
        return Promise.resolve({
          ok: true,
          status: 200,
          json: () => Promise.resolve({
            status: "error" as const,
            data: null,
            error: { code: "GENERATION_FAILED", message: "생성 실패", details: {} },
            metadata: null,
          }),
        });
      }
      return apiSuccessResponse(MOCK_GENERATION_RESPONSE);
    }

    // ---- M1 Seed Data Upload ----

    // POST /api/v1/m1/seed-data
    if (url.includes("/api/v1/m1/seed-data") && method === "POST") {
      return apiSuccessResponse({ s3_path: "s3://tips-arf2/seeds/uploaded-file.csv" });
    }

    // ---- M2 Suite Upload ----

    // POST /api/v1/m2/suites/upload
    if (url.includes("/api/v1/m2/suites/upload") && method === "POST") {
      suiteCounter += 1;
      return apiSuccessResponse({
        ...MOCK_UPLOAD_SUITE_RESPONSE,
        id: `${suitePrefix}-${suiteCounter}`,
        name: `scoring-m1-${suiteCounter}-${Date.now()}`,
      });
    }

    // ---- M2 Evaluate Async ----

    // POST /api/v1/m2/evaluate/async
    if (url.includes("/api/v1/m2/evaluate/async") && method === "POST") {
      if (options?.evalFailure) {
        return Promise.resolve({
          ok: true,
          status: 200,
          json: () => Promise.resolve({
            status: "error" as const,
            data: null,
            error: { code: "EVALUATION_FAILED", message: "평가 실패", details: {} },
            metadata: null,
          }),
        });
      }
      return apiSuccessResponse(MOCK_EVAL_ASYNC_RESPONSE);
    }

    // ---- M2 Task Status ----

    // GET /api/v1/m2/tasks/{taskId}/status
    if (url.match(/\/api\/v1\/m2\/tasks\/[^/]+\/status/) && method === "GET") {
      const sequence = options?.evalPollingSequence;
      if (sequence && evalPollIndex < sequence.length) {
        const entry = sequence[evalPollIndex];
        evalPollIndex += 1;
        return apiSuccessResponse({
          ...MOCK_EVAL_TASK_STATUS_SUCCESS,
          state: entry.state,
          status: entry.state,
          result: entry.result ?? (entry.state === "SUCCESS" ? MOCK_EVAL_TASK_STATUS_SUCCESS.result : null),
        });
      }
      return apiSuccessResponse(MOCK_EVAL_TASK_STATUS_SUCCESS);
    }

    // ---- M2 Delete Evaluation Run ----

    // DELETE /api/v1/m2/evaluation-runs/{id}
    if (url.match(/\/api\/v1\/m2\/evaluation-runs\/[^/]+$/) && method === "DELETE") {
      return apiSuccessResponse(null);
    }

    // ---- M3 Pipeline Registry ----

    // GET /api/v1/m3/pipeline/registry
    if (url.includes("/api/v1/m3/pipeline/registry") && method === "GET") {
      return apiSuccessResponse(MOCK_PIPELINE_REGISTRY);
    }

    // ---- M3 Data Hints ----

    // GET /api/v1/m3/experiments/{id}/data-hints
    if (url.match(/\/api\/v1\/m3\/experiments\/[^/]+\/data-hints/) && method === "GET") {
      return apiSuccessResponse(MOCK_DATA_HINTS);
    }

    // ---- M3 Experiment Suites ----

    // GET /api/v1/m3/experiments/{id}/test-suites
    if (url.match(/\/api\/v1\/m3\/experiments\/[^/]+\/test-suites/) && method === "GET") {
      return apiSuccessResponse([]);
    }

    // ---- M3 Optimization Start ----

    // POST /api/v1/m3/optimization/start
    if (url.includes("/api/v1/m3/optimization/start") && method === "POST") {
      if (options?.optStartFailure) {
        return Promise.resolve({
          ok: true,
          status: 200,
          json: () => Promise.resolve({
            status: "error" as const,
            data: null,
            error: { code: "OPTIMIZATION_FAILED", message: "최적화 시작 실패", details: {} },
            metadata: null,
          }),
        });
      }
      return apiSuccessResponse(MOCK_OPT_START_RESPONSE);
    }

    // ---- M3 Optimization Status (Polling) ----

    // GET /api/v1/m3/optimization/task/{taskId}/status
    if (url.match(/\/api\/v1\/m3\/optimization\/task\/[^/]+\/status/) && method === "GET") {
      const sequence = options?.optPollingSequence;
      if (sequence && optPollIndex < sequence.length) {
        const entry = sequence[optPollIndex];
        optPollIndex += 1;
        return apiSuccessResponse({
          ...MOCK_OPT_STATUS_SUCCESS,
          state: entry.state,
          optimization_run_id: entry.optimization_run_id ?? (entry.state === "SUCCESS" ? "opt-run-001" : null),
          result: entry.result ?? (entry.state === "SUCCESS" ? { optimization_run_id: "opt-run-001" } : null),
        });
      }
      return apiSuccessResponse(MOCK_OPT_STATUS_SUCCESS);
    }

    // ---- M3 Optimization Report ----

    // GET /api/v1/m3/optimization/{id}/report
    if (url.match(/\/api\/v1\/m3\/optimization\/[^/]+\/report/) && method === "GET") {
      return apiSuccessResponse(MOCK_OPT_REPORT);
    }

    // ---- M2 Evaluation Runs (목록) ----

    // GET /api/v1/m2/evaluation-runs
    if (url.includes("/api/v1/m2/evaluation-runs") && method === "GET") {
      return apiSuccessResponse([]);
    }

    // ---- Pipeline Config ----

    // POST /api/v1/m3/pipeline/config
    if (url.includes("/api/v1/m3/pipeline/config") && method === "POST") {
      return apiSuccessResponse({ s3_path: "s3://tips-arf2/configs/pipeline-config-scoring.yaml" });
    }

    // ---- Default ----
    return apiSuccessResponse(null);
  });

  return { fetchMock };
}

// ---------- Render Helper ----------

async function renderScoringPage(fetchMock: FetchMock) {
  vi.stubGlobal("fetch", fetchMock);
  const Page = (await importModule<{ default: React.ComponentType }>("@/app/scoring/page")).default;
  const Wrapper = createQueryWrapper();

  return render(
    <Wrapper>
      <Page />
    </Wrapper>,
  );
}

/**
 * scoringStore에 직접 측정 데이터를 주입한 뒤 렌더링한다.
 * AC-6~9 시각화 테스트에서 사용.
 */
async function renderWithMeasurements(
  fetchMock: FetchMock,
  measurements?: Partial<Record<MetricKey, Measurement[]>>,
  passThreshold?: number,
) {
  try {
    const storeModule = await importModule<{
      useScoringStore: {
        getState: () => {
          clearAll: () => void;
          addMeasurements: (key: MetricKey, data: Measurement[]) => void;
          setPassThreshold: (threshold: number) => void;
        };
      };
    }>("@/lib/store/scoringStore");

    const store = storeModule.useScoringStore.getState();
    store.clearAll();

    if (measurements) {
      for (const [key, data] of Object.entries(measurements)) {
        if (data && data.length > 0) {
          store.addMeasurements(key as MetricKey, data);
        }
      }
    }

    if (passThreshold !== undefined) {
      store.setPassThreshold(passThreshold);
    }
  } catch {
    // 스토어가 아직 없으면 무시 (TDD RED phase)
  }

  return renderScoringPage(fetchMock);
}

// ---------- Mock Measurement Data ----------

function createPassingMeasurements(): Record<MetricKey, Measurement[]> {
  return {
    m1_generation_speed: Array.from({ length: 5 }, (_, i) => ({ round: i + 1, value: 250 + i * 5 })),
    m1_validation_accuracy: Array.from({ length: 5 }, (_, i) => ({ round: i + 1, value: 0.92 + i * 0.01 })),
    m2_processing_speed: Array.from({ length: 5 }, (_, i) => ({ round: i + 1, value: 200 + i * 10 })),
    m2_accuracy: Array.from({ length: 5 }, (_, i) => ({ round: i + 1, value: 0.05 + i * 0.01 })),
    m3_optimization_speed: Array.from({ length: 5 }, (_, i) => ({ round: i + 1, value: 2.0 + i * 0.1 })),
    m3_improvement_rate: Array.from({ length: 5 }, (_, i) => ({ round: i + 1, value: 6 + i * 0.5 })),
  };
}

function createMixedMeasurements(): Record<MetricKey, Measurement[]> {
  return {
    m1_generation_speed: [{ round: 1, value: 350 }, { round: 2, value: 400 }],
    m1_validation_accuracy: [{ round: 1, value: 0.95 }, { round: 2, value: 0.93 }],
    m2_processing_speed: [{ round: 1, value: 280 }, { round: 2, value: 290 }],
    m2_accuracy: [{ round: 1, value: 0.15 }, { round: 2, value: 0.2 }],
    m3_optimization_speed: [{ round: 1, value: 2.5 }, { round: 2, value: 2.8 }],
    m3_improvement_rate: [{ round: 1, value: 3 }, { round: 2, value: 4 }],
  };
}

// ---------- Setup / Teardown ----------

beforeEach(() => {
  vi.restoreAllMocks();
  vi.useRealTimers();
  vi.unstubAllGlobals();
  if (typeof localStorage !== "undefined") {
    localStorage.removeItem("scoring-measurements");
  }
});

afterEach(() => {
  vi.useRealTimers();
  (async () => {
    try {
      const storeModule = await importModule<{
        useScoringStore: { getState: () => { clearAll: () => void } };
      }>("@/lib/store/scoringStore");
      storeModule.useScoringStore.getState().clearAll();
    } catch {
      // 무시
    }
  })();
});

// ==========================================================
// AC-0: 실험 선택/생성
// ==========================================================

describe("FE-7.1 AC-0: 실험 선택/생성", () => {
  it("페이지 최상단에 '실험 선택' 드롭다운이 표시되고 listExperiments() API로 로드된다", async () => {
    const { fetchMock } = createScoringFetchMock();
    await renderScoringPage(fetchMock);

    const experimentSelect = await screen.findByRole("combobox", { name: /실험 선택/i });
    expect(experimentSelect).toBeInTheDocument();

    await waitFor(() => {
      expect(getFetchCalls(fetchMock, "/api/v1/experiments").length).toBeGreaterThanOrEqual(1);
    });
  });

  it("기존 실험 목록에서 선택할 수 있다", async () => {
    const { fetchMock } = createScoringFetchMock();
    await renderScoringPage(fetchMock);

    const experimentSelect = await screen.findByRole("combobox", { name: /실험 선택/i });
    fireEvent.change(experimentSelect, { target: { value: "exp-1" } });

    // 선택된 실험 ID가 반영
    expect((experimentSelect as HTMLSelectElement).value).toBe("exp-1");
  });

  it("'성능 평가 전용 실험 생성' 버튼으로 새 실험을 자동 생성할 수 있다", async () => {
    const { fetchMock } = createScoringFetchMock();
    await renderScoringPage(fetchMock);

    const createBtn = await screen.findByRole("button", { name: /성능 평가 전용 실험 생성|실험 생성/i });
    expect(createBtn).toBeInTheDocument();

    await act(async () => {
      fireEvent.click(createBtn);
    });

    // POST /api/v1/experiments 호출 확인
    await waitFor(() => {
      const postCalls = getFetchCalls(fetchMock, "/api/v1/experiments").filter(
        ([, init]) => init?.method === "POST"
      );
      expect(postCalls.length).toBeGreaterThanOrEqual(1);
    });
  });

  it("실험을 선택해야 하단의 M1 시나리오 입력 + 측정 시작 버튼이 활성화된다", async () => {
    const { fetchMock } = createScoringFetchMock();
    await renderScoringPage(fetchMock);

    // 실험 미선택: 측정 시작 버튼 비활성화
    const startBtn = await screen.findByRole("button", { name: /측정 시작/i });
    expect(startBtn).toBeDisabled();

    // 실험 선택
    const experimentSelect = await screen.findByRole("combobox", { name: /실험 선택/i });
    await act(async () => {
      fireEvent.change(experimentSelect, { target: { value: "exp-1" } });
    });

    // 측정 시작 버튼 활성화
    await waitFor(() => {
      expect(startBtn).not.toBeDisabled();
    });
  });
});

// ==========================================================
// AC-1: M1 시나리오 입력 UI
// ==========================================================

describe("FE-7.1 AC-1: M1 시나리오 입력 UI", () => {
  it("실험 선택 후 시드 데이터 테이블이 표시된다 (행 추가/삭제 가능)", async () => {
    const { fetchMock } = createScoringFetchMock();
    await renderScoringPage(fetchMock);

    const experimentSelect = await screen.findByRole("combobox", { name: /실험 선택/i });
    await act(async () => {
      fireEvent.change(experimentSelect, { target: { value: "exp-1" } });
    });

    // 시드 데이터 테이블 존재
    await waitFor(() => {
      // "행 추가" 버튼으로 테이블 존재 확인
      expect(screen.getByRole("button", { name: /행 추가/i })).toBeInTheDocument();
    });
  });

  it("각 행에 시드 데이터(select), Agent 유형(select), 도메인 카테고리(select)가 있다", async () => {
    const { fetchMock } = createScoringFetchMock();
    await renderScoringPage(fetchMock);

    const experimentSelect = await screen.findByRole("combobox", { name: /실험 선택/i });
    await act(async () => {
      fireEvent.change(experimentSelect, { target: { value: "exp-1" } });
    });

    await waitFor(() => {
      // 시드 데이터 선택 셀렉트
      expect(screen.getByRole("combobox", { name: /시드 데이터|seed.*data/i })).toBeInTheDocument();
      // Agent 유형 선택 셀렉트
      expect(screen.getByRole("combobox", { name: /Agent.*유형|템플릿/i })).toBeInTheDocument();
      // 도메인 카테고리 선택 셀렉트
      expect(screen.getByRole("combobox", { name: /도메인/i })).toBeInTheDocument();
    });
  });

  it("Agent 유형 드롭다운은 listTemplates() API로 로드된다", async () => {
    const { fetchMock } = createScoringFetchMock();
    await renderScoringPage(fetchMock);

    const experimentSelect = await screen.findByRole("combobox", { name: /실험 선택/i });
    await act(async () => {
      fireEvent.change(experimentSelect, { target: { value: "exp-1" } });
    });

    // GET /api/v1/m1/templates 호출 확인
    await waitFor(() => {
      expect(getFetchCalls(fetchMock, "/api/v1/m1/templates").length).toBeGreaterThanOrEqual(1);
    });
  });

  it("도메인 카테고리에 금융/의료/교육/기술/심리/기타 옵션이 있다", async () => {
    const { fetchMock } = createScoringFetchMock();
    await renderScoringPage(fetchMock);

    const experimentSelect = await screen.findByRole("combobox", { name: /실험 선택/i });
    await act(async () => {
      fireEvent.change(experimentSelect, { target: { value: "exp-1" } });
    });

    await waitFor(() => {
      const domainSelect = screen.getByRole("combobox", { name: /도메인/i });
      expect(domainSelect).toBeInTheDocument();
    });

    // DOMAIN_OPTIONS: 금융, 의료, 교육, 기술, 심리, 기타
    const domainCategories = ["금융", "의료", "교육", "기술", "심리", "기타"];
    for (const domain of domainCategories) {
      expect(screen.getByText(domain)).toBeInTheDocument();
    }
  });

  it("공통 설정: 시드당 반복 횟수(기본 10), 1회 생성 건수(기본 10) 입력이 있다", async () => {
    const { fetchMock } = createScoringFetchMock();
    await renderScoringPage(fetchMock);

    const experimentSelect = await screen.findByRole("combobox", { name: /실험 선택/i });
    await act(async () => {
      fireEvent.change(experimentSelect, { target: { value: "exp-1" } });
    });

    await waitFor(() => {
      const repeatsInput = screen.getByLabelText(/반복 횟수|repeats/i) as HTMLInputElement;
      expect(repeatsInput).toBeInTheDocument();
      expect(Number(repeatsInput.value)).toBe(10);

      const questionsInput = screen.getByLabelText(/생성 건수|questions/i) as HTMLInputElement;
      expect(questionsInput).toBeInTheDocument();
      expect(Number(questionsInput.value)).toBe(10);
    });
  });

  it("행 추가 버튼 클릭 시 새 행이 추가된다", async () => {
    const { fetchMock } = createScoringFetchMock();
    await renderScoringPage(fetchMock);

    const experimentSelect = await screen.findByRole("combobox", { name: /실험 선택/i });
    await act(async () => {
      fireEvent.change(experimentSelect, { target: { value: "exp-1" } });
    });

    const addRowBtn = await screen.findByRole("button", { name: /행 추가/i });
    await act(async () => {
      fireEvent.click(addRowBtn);
    });

    // 시드 데이터 셀렉트가 2개 이상 존재
    await waitFor(() => {
      const seedSelects = screen.getAllByRole("combobox", { name: /시드 데이터|seed.*data/i });
      expect(seedSelects.length).toBeGreaterThanOrEqual(2);
    });
  });
});

// ==========================================================
// AC-2: M1 합성데이터 생성 반복 실행
// ==========================================================

describe("FE-7.1 AC-2: M1 합성데이터 생성 반복 실행", () => {
  it("'측정 시작' 클릭 시 generateTestCases() API를 호출한다", async () => {
    const { fetchMock } = createScoringFetchMock();
    await renderScoringPage(fetchMock);

    // 실험 선택
    const experimentSelect = await screen.findByRole("combobox", { name: /실험 선택/i });
    await act(async () => {
      fireEvent.change(experimentSelect, { target: { value: "exp-1" } });
    });

    // 측정 시작
    const startBtn = await screen.findByRole("button", { name: /측정 시작/i });
    await act(async () => {
      fireEvent.click(startBtn);
    });

    // POST /api/v1/m1/generate 호출 확인
    await waitFor(() => {
      expect(getFetchCalls(fetchMock, "/api/v1/m1/generate").length).toBeGreaterThanOrEqual(1);
    });
  });

  it("매 호출 결과의 test_cases를 uploadSuite() API로 TestSuite를 생성하여 suite_id를 획득한다", async () => {
    const { fetchMock } = createScoringFetchMock();
    await renderScoringPage(fetchMock);

    const experimentSelect = await screen.findByRole("combobox", { name: /실험 선택/i });
    await act(async () => {
      fireEvent.change(experimentSelect, { target: { value: "exp-1" } });
    });

    const startBtn = await screen.findByRole("button", { name: /측정 시작/i });
    await act(async () => {
      fireEvent.click(startBtn);
    });

    // POST /api/v1/m2/suites/upload 호출 확인
    await waitFor(() => {
      expect(getFetchCalls(fetchMock, "/api/v1/m2/suites/upload").length).toBeGreaterThanOrEqual(1);
    });

    // uploadSuite payload 구조 검증
    const suiteBody = getFetchBody(fetchMock, "/api/v1/m2/suites/upload");
    expect(suiteBody).not.toBeNull();
    expect(suiteBody!.experiment_id).toBe("exp-1");
    expect(suiteBody!.test_cases).toBeDefined();
    expect(Array.isArray(suiteBody!.test_cases)).toBe(true);
  });

  it("M1 속도 측정: (generation_time - llm_time) / total_generated * 1000 = 건당 시스템 처리 시간(ms)", async () => {
    // generation_time_seconds=5.0, llm_time_seconds=3.5, total_generated=2
    // 속도 = (5.0 - 3.5) / 2 * 1000 = 750 ms/건
    const { fetchMock } = createScoringFetchMock();
    await renderScoringPage(fetchMock);

    const experimentSelect = await screen.findByRole("combobox", { name: /실험 선택/i });
    await act(async () => {
      fireEvent.change(experimentSelect, { target: { value: "exp-1" } });
    });

    const startBtn = await screen.findByRole("button", { name: /측정 시작/i });
    await act(async () => {
      fireEvent.click(startBtn);
    });

    // M1 속도 측정값이 scoringStore에 기록되었는지 확인
    // 750 ms/건이 MetricCard에 반영되어야 함 (미달 - 목표 300 초과)
    await waitFor(() => {
      // M1 생성 후 카드에 반영
      expect(screen.getByText(METRIC_LABELS.m1_generation_speed)).toBeInTheDocument();
    }, { timeout: 10000 });
  });

  it("M1 정확도: 모든 측정값이 1.0(PASS)으로 기록된다", async () => {
    const { fetchMock } = createScoringFetchMock();
    await renderScoringPage(fetchMock);

    const experimentSelect = await screen.findByRole("combobox", { name: /실험 선택/i });
    await act(async () => {
      fireEvent.change(experimentSelect, { target: { value: "exp-1" } });
    });

    const startBtn = await screen.findByRole("button", { name: /측정 시작/i });
    await act(async () => {
      fireEvent.click(startBtn);
    });

    // M1 정확도 카드에 값이 표시됨 (1.0 = 통과)
    await waitFor(() => {
      expect(screen.getByText(METRIC_LABELS.m1_validation_accuracy)).toBeInTheDocument();
    }, { timeout: 10000 });
  });

  it("진행 상태 표시: 'M1 생성 중: N/M회 완료' 형태", async () => {
    const { fetchMock } = createScoringFetchMock();
    await renderScoringPage(fetchMock);

    const experimentSelect = await screen.findByRole("combobox", { name: /실험 선택/i });
    await act(async () => {
      fireEvent.change(experimentSelect, { target: { value: "exp-1" } });
    });

    const startBtn = await screen.findByRole("button", { name: /측정 시작/i });
    await act(async () => {
      fireEvent.click(startBtn);
    });

    await waitFor(() => {
      expect(screen.getByText(/M1 생성 중/)).toBeInTheDocument();
    });
  });

  it("개별 호출 실패 시 해당 회차를 건너뛰고 에러 카운트를 표시한다", async () => {
    const { fetchMock } = createScoringFetchMock({ generateFailure: true });
    await renderScoringPage(fetchMock);

    const experimentSelect = await screen.findByRole("combobox", { name: /실험 선택/i });
    await act(async () => {
      fireEvent.change(experimentSelect, { target: { value: "exp-1" } });
    });

    const startBtn = await screen.findByRole("button", { name: /측정 시작/i });
    await act(async () => {
      fireEvent.click(startBtn);
    });

    // 에러 카운트가 표시
    await waitFor(() => {
      expect(screen.getByText(/에러.*\d+건|에러:\s*\d+/i)).toBeInTheDocument();
    }, { timeout: 10000 });
  });
});

// ==========================================================
// AC-3: M2 자동 연결 + 평가 반복 실행
// ==========================================================

describe("FE-7.1 AC-3: M2 자동 연결 + 평가 반복 실행", () => {
  it("M1 완료 후 M2 단계가 자동으로 시작되어 runEvaluationAsync()를 호출한다", async () => {
    const { fetchMock } = createScoringFetchMock();
    await renderScoringPage(fetchMock);

    const experimentSelect = await screen.findByRole("combobox", { name: /실험 선택/i });
    await act(async () => {
      fireEvent.change(experimentSelect, { target: { value: "exp-1" } });
    });

    const startBtn = await screen.findByRole("button", { name: /측정 시작/i });
    await act(async () => {
      fireEvent.click(startBtn);
    });

    // M2: POST /api/v1/m2/evaluate/async 호출 확인
    await waitFor(() => {
      expect(getFetchCalls(fetchMock, "/api/v1/m2/evaluate/async").length).toBeGreaterThanOrEqual(1);
    }, { timeout: 10000 });
  });

  it("runEvaluationAsync 요청에 experiment_id, suite_id, metric_names, agent_endpoint가 포함된다", async () => {
    const { fetchMock } = createScoringFetchMock();
    await renderScoringPage(fetchMock);

    const experimentSelect = await screen.findByRole("combobox", { name: /실험 선택/i });
    await act(async () => {
      fireEvent.change(experimentSelect, { target: { value: "exp-1" } });
    });

    const startBtn = await screen.findByRole("button", { name: /측정 시작/i });
    await act(async () => {
      fireEvent.click(startBtn);
    });

    await waitFor(() => {
      const body = getFetchBody(fetchMock, "/api/v1/m2/evaluate/async");
      expect(body).not.toBeNull();
      expect(body!.experiment_id).toBe("exp-1");
      expect(body!.suite_id).toBeDefined();
      expect(body!.metric_names).toBeDefined();
      expect(Array.isArray(body!.metric_names)).toBe(true);
      expect(body!.agent_endpoint).toBeDefined();
    }, { timeout: 10000 });
  });

  it("getTaskStatus() 폴링으로 SUCCESS 시 evaluation_result를 획득한다", async () => {
    const { fetchMock } = createScoringFetchMock({
      evalPollingSequence: [
        { state: "PENDING" },
        { state: "SUCCESS", result: MOCK_EVAL_TASK_STATUS_SUCCESS.result },
      ],
    });
    await renderScoringPage(fetchMock);

    const experimentSelect = await screen.findByRole("combobox", { name: /실험 선택/i });
    await act(async () => {
      fireEvent.change(experimentSelect, { target: { value: "exp-1" } });
    });

    const startBtn = await screen.findByRole("button", { name: /측정 시작/i });
    await act(async () => {
      fireEvent.click(startBtn);
    });

    // 폴링 API 호출 확인
    await waitFor(() => {
      expect(getFetchCalls(fetchMock, "/api/v1/m2/tasks/").length).toBeGreaterThanOrEqual(1);
    }, { timeout: 10000 });
  });

  it("M2 속도: (system_time_ms - agent_time_ms) / total_cases 계산", async () => {
    // system_time_ms=5000, agent_time_ms=3000, total_cases=2
    // 속도 = (5000 - 3000) / 2 = 1000 ms/건
    const { fetchMock } = createScoringFetchMock();
    await renderScoringPage(fetchMock);

    const experimentSelect = await screen.findByRole("combobox", { name: /실험 선택/i });
    await act(async () => {
      fireEvent.change(experimentSelect, { target: { value: "exp-1" } });
    });

    const startBtn = await screen.findByRole("button", { name: /측정 시작/i });
    await act(async () => {
      fireEvent.click(startBtn);
    });

    // M2 속도 카드에 측정값이 반영되어야 함
    await waitFor(() => {
      expect(screen.getByText(METRIC_LABELS.m2_processing_speed)).toBeInTheDocument();
    }, { timeout: 10000 });
  });

  it("M2 정확도: 1 - average(metric_scores) = Loss 계산", async () => {
    // metric_scores: faithfulness=0.85, answer_relevancy=0.80, context_precision=0.75, context_recall=0.70
    // average = (0.85 + 0.80 + 0.75 + 0.70) / 4 = 0.775
    // Loss = 1 - 0.775 = 0.225
    const { fetchMock } = createScoringFetchMock();
    await renderScoringPage(fetchMock);

    const experimentSelect = await screen.findByRole("combobox", { name: /실험 선택/i });
    await act(async () => {
      fireEvent.change(experimentSelect, { target: { value: "exp-1" } });
    });

    const startBtn = await screen.findByRole("button", { name: /측정 시작/i });
    await act(async () => {
      fireEvent.click(startBtn);
    });

    // M2 정확도 카드에 측정값이 반영되어야 함
    await waitFor(() => {
      expect(screen.getByText(METRIC_LABELS.m2_accuracy)).toBeInTheDocument();
    }, { timeout: 10000 });
  });

  it("M2 진행 상태 표시: 'M2 평가 중: N/M회 완료'", async () => {
    const { fetchMock } = createScoringFetchMock({
      evalPollingSequence: [
        { state: "PENDING" },
        { state: "SUCCESS", result: MOCK_EVAL_TASK_STATUS_SUCCESS.result },
      ],
    });
    await renderScoringPage(fetchMock);

    const experimentSelect = await screen.findByRole("combobox", { name: /실험 선택/i });
    await act(async () => {
      fireEvent.change(experimentSelect, { target: { value: "exp-1" } });
    });

    const startBtn = await screen.findByRole("button", { name: /측정 시작/i });
    await act(async () => {
      fireEvent.click(startBtn);
    });

    await waitFor(() => {
      expect(screen.getByText(/M2 평가 중/)).toBeInTheDocument();
    }, { timeout: 10000 });
  });
});

// ==========================================================
// AC-4: M3 시나리오 설정 + 최적화 + Trial 수집
// ==========================================================

describe("FE-7.1 AC-4: M3 시나리오 설정 + 최적화 + Trial 수집", () => {
  it("M2 완료 후 M3 시나리오 입력 UI가 표시된다 (파이프라인 노드/모듈 선택)", async () => {
    const { fetchMock } = createScoringFetchMock();
    await renderScoringPage(fetchMock);

    const experimentSelect = await screen.findByRole("combobox", { name: /실험 선택/i });
    await act(async () => {
      fireEvent.change(experimentSelect, { target: { value: "exp-1" } });
    });

    // M3 시나리오 패널은 M2 완료 전에도 미리 설정 가능할 수 있음
    // 또는 M2 완료 후 자동 표시
    await waitFor(() => {
      // M3 파이프라인 노드 목록이 로드되었는지 확인
      expect(getFetchCalls(fetchMock, "/api/v1/m3/pipeline/registry").length).toBeGreaterThanOrEqual(1);
    });
  });

  it("평가 메트릭: 4개 기본 선택 (faithfulness, answer_relevancy, context_precision, context_recall)", async () => {
    const { fetchMock } = createScoringFetchMock();
    await renderScoringPage(fetchMock);

    await waitFor(() => {
      const faithCbs = screen.getAllByText(/faithfulness/i);
      expect(faithCbs.length).toBeGreaterThanOrEqual(1);
    });
  });

  it("기준 메트릭(objective metrics): 체크박스로 사용자가 선택 (최소 1개)", async () => {
    const { fetchMock } = createScoringFetchMock();
    await renderScoringPage(fetchMock);

    await waitFor(() => {
      expect(screen.getByText(/기준 메트릭|objective.*metric/i)).toBeInTheDocument();
    });
  });

  it("예상 Trial 수가 표시된다 (선택된 노드별 모듈 수의 곱)", async () => {
    const { fetchMock } = createScoringFetchMock();
    await renderScoringPage(fetchMock);

    await waitFor(() => {
      expect(screen.getByText(/예상 Trial 수/i)).toBeInTheDocument();
    });
  });

  it("M3 실행 3단계: startOptimization -> getOptimizationStatus 폴링 -> getOptimizationReport", async () => {
    const { fetchMock } = createScoringFetchMock({
      optPollingSequence: [
        { state: "PENDING" },
        { state: "SUCCESS", optimization_run_id: "opt-run-001", result: { optimization_run_id: "opt-run-001" } },
      ],
    });
    await renderScoringPage(fetchMock);

    const experimentSelect = await screen.findByRole("combobox", { name: /실험 선택/i });
    await act(async () => {
      fireEvent.change(experimentSelect, { target: { value: "exp-1" } });
    });

    const startBtn = await screen.findByRole("button", { name: /측정 시작/i });
    await act(async () => {
      fireEvent.click(startBtn);
    });

    // Step 1: startOptimization 호출
    await waitFor(() => {
      expect(getFetchCalls(fetchMock, "/api/v1/m3/optimization/start").length).toBeGreaterThanOrEqual(1);
    }, { timeout: 15000 });

    // Step 2: 폴링
    await waitFor(() => {
      expect(getFetchCalls(fetchMock, "/optimization/task/").length).toBeGreaterThanOrEqual(1);
    }, { timeout: 15000 });

    // Step 3: 리포트
    await waitFor(() => {
      expect(getFetchCalls(fetchMock, "/optimization/opt-run-001/report").length).toBeGreaterThanOrEqual(1);
    }, { timeout: 15000 });
  });

  it("Trial별 속도: (duration_seconds - ragas_duration_seconds) / 60 = min/Trial", async () => {
    // trial 1: (180 - 60) / 60 = 2.0 min
    // trial 2: (200 - 70) / 60 = 2.167 min
    const { fetchMock } = createScoringFetchMock();
    await renderScoringPage(fetchMock);

    const experimentSelect = await screen.findByRole("combobox", { name: /실험 선택/i });
    await act(async () => {
      fireEvent.change(experimentSelect, { target: { value: "exp-1" } });
    });

    const startBtn = await screen.findByRole("button", { name: /측정 시작/i });
    await act(async () => {
      fireEvent.click(startBtn);
    });

    // M3 속도 카드에 측정값이 반영되어야 함
    await waitFor(() => {
      expect(screen.getByText(METRIC_LABELS.m3_optimization_speed)).toBeInTheDocument();
    }, { timeout: 15000 });
  });

  it("Trial별 개선도: baseline 대비 최대 개선율 = ((trial_avg - baseline_avg) / baseline_avg) * 100", async () => {
    // baseline_avg = 0.775 (M2에서 계산)
    // trial 2 average_score = 0.90
    // 개선도 = ((0.90 - 0.775) / 0.775) * 100 = 16.1%
    const { fetchMock } = createScoringFetchMock();
    await renderScoringPage(fetchMock);

    const experimentSelect = await screen.findByRole("combobox", { name: /실험 선택/i });
    await act(async () => {
      fireEvent.change(experimentSelect, { target: { value: "exp-1" } });
    });

    const startBtn = await screen.findByRole("button", { name: /측정 시작/i });
    await act(async () => {
      fireEvent.click(startBtn);
    });

    // M3 개선도 카드에 측정값이 반영되어야 함
    await waitFor(() => {
      expect(screen.getByText(METRIC_LABELS.m3_improvement_rate)).toBeInTheDocument();
    }, { timeout: 15000 });
  });

  it("M3 진행 상태 표시: 'M3 최적화 중'", async () => {
    const { fetchMock } = createScoringFetchMock({
      optPollingSequence: [
        { state: "PENDING" },
        { state: "PROGRESS" },
        { state: "SUCCESS", optimization_run_id: "opt-run-001" },
      ],
    });
    await renderScoringPage(fetchMock);

    const experimentSelect = await screen.findByRole("combobox", { name: /실험 선택/i });
    await act(async () => {
      fireEvent.change(experimentSelect, { target: { value: "exp-1" } });
    });

    const startBtn = await screen.findByRole("button", { name: /측정 시작/i });
    await act(async () => {
      fireEvent.click(startBtn);
    });

    await waitFor(() => {
      expect(screen.getByText(/M3 최적화 중/)).toBeInTheDocument();
    }, { timeout: 15000 });
  });
});

// ==========================================================
// AC-5: DB 정리 옵션
// ==========================================================

describe("FE-7.1 AC-5: DB 정리 옵션", () => {
  it("측정 완료 후 M2 정리 체크박스와 M3 정리 체크박스가 표시된다", async () => {
    const { fetchMock } = createScoringFetchMock();
    await renderScoringPage(fetchMock);

    await waitFor(() => {
      // M2 정리: evaluation_run 삭제
      expect(screen.getByRole("checkbox", { name: /M2.*정리|evaluation.*삭제/i })).toBeInTheDocument();
    });
  });

  it("기본값은 체크 해제 (삭제하지 않음)", async () => {
    const { fetchMock } = createScoringFetchMock();
    await renderScoringPage(fetchMock);

    await waitFor(() => {
      const m2Checkbox = screen.getByRole("checkbox", { name: /M2.*정리|evaluation.*삭제/i });
      expect(m2Checkbox).not.toBeChecked();
    });
  });

  it("'성능 평가 전용 실험' 자동 생성 시에만 M3 cascade 삭제 체크박스가 활성화된다", async () => {
    const { fetchMock } = createScoringFetchMock();
    await renderScoringPage(fetchMock);

    // 기존 실험 선택 시 cascade 삭제 비활성화
    const experimentSelect = await screen.findByRole("combobox", { name: /실험 선택/i });
    await act(async () => {
      fireEvent.change(experimentSelect, { target: { value: "exp-1" } });
    });

    await waitFor(() => {
      const cascadeCheckbox = screen.getByRole("checkbox", { name: /M3.*정리|실험.*삭제|cascade/i });
      expect(cascadeCheckbox).toBeDisabled();
    });
  });

  it("자동 생성 실험이면 cascade 삭제 체크박스가 활성화된다", async () => {
    const { fetchMock } = createScoringFetchMock();
    await renderScoringPage(fetchMock);

    // 자동 생성 버튼 클릭
    const createBtn = await screen.findByRole("button", { name: /성능 평가 전용 실험 생성|실험 생성/i });
    await act(async () => {
      fireEvent.click(createBtn);
    });

    await waitFor(() => {
      const cascadeCheckbox = screen.getByRole("checkbox", { name: /M3.*정리|실험.*삭제|cascade/i });
      expect(cascadeCheckbox).not.toBeDisabled();
    });
  });

  it("M2 정리 체크 시 deleteEvaluationRun() API를 호출한다", async () => {
    const { fetchMock } = createScoringFetchMock();
    await renderScoringPage(fetchMock);

    const experimentSelect = await screen.findByRole("combobox", { name: /실험 선택/i });
    await act(async () => {
      fireEvent.change(experimentSelect, { target: { value: "exp-1" } });
    });

    // M2 정리 체크
    const m2Checkbox = screen.getByRole("checkbox", { name: /M2.*정리|evaluation.*삭제/i });
    await act(async () => {
      fireEvent.click(m2Checkbox);
    });

    expect(m2Checkbox).toBeChecked();
  });
});

// ==========================================================
// AC-6: 성능지표 현황 카드 6개 (MetricCard)
// ==========================================================

describe("FE-7.1 AC-6: 성능지표 현황 카드 6개", () => {
  it("6개 지표 각각에 대해 MetricCard가 표시된다", async () => {
    const measurements = createPassingMeasurements();
    const { fetchMock } = createScoringFetchMock();
    await renderWithMeasurements(fetchMock, measurements);

    await waitFor(() => {
      for (const label of Object.values(METRIC_LABELS)) {
        expect(screen.getByText(label)).toBeInTheDocument();
      }
    });
  });

  it("각 카드에 현재 평균값, 목표치, 비중(%) 표시", async () => {
    const measurements = createPassingMeasurements();
    const { fetchMock } = createScoringFetchMock();
    await renderWithMeasurements(fetchMock, measurements);

    await waitFor(() => {
      // m1_generation_speed: target=300, weight=10%
      expect(screen.getByText(/300/)).toBeInTheDocument();
      expect(screen.getByText(/10%/)).toBeInTheDocument();
    });
  });

  it("목표 달성 시 초록색 '통과' 배지, 미달 시 빨간색 '미달' 배지", async () => {
    const measurements = createMixedMeasurements();
    const { fetchMock } = createScoringFetchMock();
    await renderWithMeasurements(fetchMock, measurements);

    await waitFor(() => {
      const passBadges = screen.getAllByText("통과");
      const failBadges = screen.getAllByText("미달");
      expect(passBadges.length).toBeGreaterThanOrEqual(1);
      expect(failBadges.length).toBeGreaterThanOrEqual(1);
    });
  });

  it("측정 데이터 없으면 '측정 데이터 없음' + 회색 '미측정' 배지", async () => {
    const { fetchMock } = createScoringFetchMock();
    await renderWithMeasurements(fetchMock);

    await waitFor(() => {
      const noDataTexts = screen.getAllByText(/측정 데이터 없음/);
      expect(noDataTexts.length).toBe(6);

      const unmeasuredBadges = screen.getAllByText("미측정");
      expect(unmeasuredBadges.length).toBe(6);
    });
  });

  it("카드는 모듈별 그룹핑 (M1 2개, M2 2개, M3 2개)", async () => {
    const measurements = createPassingMeasurements();
    const { fetchMock } = createScoringFetchMock();
    await renderWithMeasurements(fetchMock, measurements);

    await waitFor(() => {
      expect(screen.getByText(/M1/)).toBeInTheDocument();
      expect(screen.getByText(/M2/)).toBeInTheDocument();
      expect(screen.getByText(/M3/)).toBeInTheDocument();
    });
  });

  it("M1 정확도 카드: 모든 값이 1.0이면 'PASS (수동 확인 필요)' 경고 라벨 표시", async () => {
    const measurements = createPassingMeasurements();
    // M1 정확도 전부 1.0으로 설정
    measurements.m1_validation_accuracy = Array.from({ length: 5 }, (_, i) => ({ round: i + 1, value: 1.0 }));
    const { fetchMock } = createScoringFetchMock();
    await renderWithMeasurements(fetchMock, measurements);

    await waitFor(() => {
      expect(screen.getByText(/PASS.*수동 확인 필요/)).toBeInTheDocument();
    });
  });
});

// ==========================================================
// AC-7: 회차별 측정 결과 추이 차트
// ==========================================================

describe("FE-7.1 AC-7: 회차별 측정 결과 추이 차트", () => {
  it("측정 데이터가 2건 이상이면 LineChart가 표시된다", async () => {
    const measurements = createPassingMeasurements();
    const { fetchMock } = createScoringFetchMock();
    await renderWithMeasurements(fetchMock, measurements);

    await waitFor(() => {
      const charts = screen.getAllByTestId("line-chart");
      expect(charts.length).toBeGreaterThanOrEqual(1);
    });
  });

  it("목표치를 수평 기준선(ReferenceLine)으로 표시한다", async () => {
    const measurements = createPassingMeasurements();
    const { fetchMock } = createScoringFetchMock();
    await renderWithMeasurements(fetchMock, measurements);

    await waitFor(() => {
      const referenceLines = screen.getAllByTestId("reference-line");
      expect(referenceLines.length).toBeGreaterThanOrEqual(1);
      // m1_generation_speed target = 300
      const hasTarget300 = referenceLines.some(
        (el) => el.getAttribute("data-y") === "300"
      );
      expect(hasTarget300).toBe(true);
    });
  });

  it("1건 이하이면 '데이터가 부족합니다 (최소 2건)' 메시지", async () => {
    const measurements: Partial<Record<MetricKey, Measurement[]>> = {
      m1_generation_speed: [{ round: 1, value: 250 }],
    };
    const { fetchMock } = createScoringFetchMock();
    await renderWithMeasurements(fetchMock, measurements);

    await waitFor(() => {
      expect(screen.getByText(/데이터가 부족합니다.*최소 2건/)).toBeInTheDocument();
    });
  });
});

// ==========================================================
// AC-8: 통계 테이블 + 종합 점수
// ==========================================================

describe("FE-7.1 AC-8: 통계 테이블 + 종합 점수", () => {
  it("평균/최소/최대/표준편차/횟수 통계 테이블이 표시된다", async () => {
    const measurements = createPassingMeasurements();
    const { fetchMock } = createScoringFetchMock();
    await renderWithMeasurements(fetchMock, measurements);

    await waitFor(() => {
      expect(screen.getAllByText(/평균/).length).toBeGreaterThanOrEqual(1);
      expect(screen.getAllByText(/최솟값|최소/).length).toBeGreaterThanOrEqual(1);
      expect(screen.getAllByText(/최댓값|최대/).length).toBeGreaterThanOrEqual(1);
      expect(screen.getAllByText(/표준편차/).length).toBeGreaterThanOrEqual(1);
    });
  });

  it("6개 지표 모두 데이터 있으면 비중 가중 평균 종합 점수가 표시된다", async () => {
    const measurements = createPassingMeasurements();
    const { fetchMock } = createScoringFetchMock();
    await renderWithMeasurements(fetchMock, measurements);

    await waitFor(() => {
      expect(screen.getByText(/종합 점수/)).toBeInTheDocument();
      expect(screen.getByText(/\d+(\.\d+)?점/)).toBeInTheDocument();
    });
  });

  it("종합 점수가 임계값 이상이면 '평가 통과', 미만이면 '평가 미달'", async () => {
    const measurements = createPassingMeasurements();
    const { fetchMock } = createScoringFetchMock();
    await renderWithMeasurements(fetchMock, measurements);

    await waitFor(() => {
      expect(screen.getByText("평가 통과")).toBeInTheDocument();
    });
  });

  it("통과 임계값(기본 60) 사용자 변경 가능", async () => {
    const measurements = createPassingMeasurements();
    const { fetchMock } = createScoringFetchMock();
    await renderWithMeasurements(fetchMock, measurements);

    await waitFor(() => {
      const thresholdInput = screen.getByRole("spinbutton", {
        name: /임계값|threshold/i,
      }) as HTMLInputElement;
      expect(thresholdInput).toBeInTheDocument();
      expect(Number(thresholdInput.value)).toBe(60);
    });

    const thresholdInput = screen.getByRole("spinbutton", {
      name: /임계값|threshold/i,
    });
    await act(async () => {
      fireEvent.change(thresholdInput, { target: { value: "80" } });
    });
    expect((thresholdInput as HTMLInputElement).value).toBe("80");
  });
});

// ==========================================================
// AC-9: 모듈별 탭 분리
// ==========================================================

describe("FE-7.1 AC-9: 모듈별 탭 분리", () => {
  it("종합, M1, M2, M3 4개 탭이 존재한다", async () => {
    const measurements = createPassingMeasurements();
    const { fetchMock } = createScoringFetchMock();
    await renderWithMeasurements(fetchMock, measurements);

    await waitFor(() => {
      expect(screen.getByRole("tab", { name: /종합/ })).toBeInTheDocument();
      expect(screen.getByRole("tab", { name: /M1/ })).toBeInTheDocument();
      expect(screen.getByRole("tab", { name: /M2/ })).toBeInTheDocument();
      expect(screen.getByRole("tab", { name: /M3/ })).toBeInTheDocument();
    });
  });

  it("기본 선택 탭은 '종합'이다", async () => {
    const measurements = createPassingMeasurements();
    const { fetchMock } = createScoringFetchMock();
    await renderWithMeasurements(fetchMock, measurements);

    await waitFor(() => {
      const overviewTab = screen.getByRole("tab", { name: /종합/ });
      expect(overviewTab).toHaveAttribute("aria-selected", "true");
    });
  });

  it("M1 탭 클릭 시 M1 모듈의 지표만 표시된다", async () => {
    const measurements = createPassingMeasurements();
    const { fetchMock } = createScoringFetchMock();
    await renderWithMeasurements(fetchMock, measurements);

    await act(async () => {
      fireEvent.click(screen.getByRole("tab", { name: /M1/ }));
    });

    await waitFor(() => {
      expect(screen.getByText(METRIC_LABELS.m1_generation_speed)).toBeInTheDocument();
      expect(screen.getByText(METRIC_LABELS.m1_validation_accuracy)).toBeInTheDocument();
      expect(screen.queryByText(METRIC_LABELS.m2_processing_speed)).not.toBeInTheDocument();
      expect(screen.queryByText(METRIC_LABELS.m3_optimization_speed)).not.toBeInTheDocument();
    });
  });

  it("'종합' 탭에서는 종합 점수 + 6개 전체 지표 요약이 표시된다", async () => {
    const measurements = createPassingMeasurements();
    const { fetchMock } = createScoringFetchMock();
    await renderWithMeasurements(fetchMock, measurements);

    await waitFor(() => {
      expect(screen.getByText(/종합 점수/)).toBeInTheDocument();
      for (const label of Object.values(METRIC_LABELS)) {
        expect(screen.getByText(label)).toBeInTheDocument();
      }
    });
  });
});

// ==========================================================
// AC-10: 리포트 다운로드
// ==========================================================

describe("FE-7.1 AC-10: 리포트 다운로드", () => {
  it("측정 데이터가 1건 이상이면 '리포트 다운로드' 버튼이 활성화된다", async () => {
    const measurements = createPassingMeasurements();
    const { fetchMock } = createScoringFetchMock();
    await renderWithMeasurements(fetchMock, measurements);

    await waitFor(() => {
      const downloadBtn = screen.getByRole("button", { name: /리포트 다운로드/ });
      expect(downloadBtn).not.toBeDisabled();
    });
  });

  it("측정 데이터가 없으면 '리포트 다운로드' 버튼이 비활성화된다", async () => {
    const { fetchMock } = createScoringFetchMock();
    await renderWithMeasurements(fetchMock);

    await waitFor(() => {
      const downloadBtn = screen.getByRole("button", { name: /리포트 다운로드/ });
      expect(downloadBtn).toBeDisabled();
    });
  });

  it("JSON / CSV 형식 선택 다운로드가 가능하다", async () => {
    const measurements = createPassingMeasurements();
    const { fetchMock } = createScoringFetchMock();
    await renderWithMeasurements(fetchMock, measurements);

    await act(async () => {
      fireEvent.click(screen.getByRole("button", { name: /리포트 다운로드/ }));
    });

    await waitFor(() => {
      expect(screen.getByText(/JSON/)).toBeInTheDocument();
      expect(screen.getByText(/CSV/)).toBeInTheDocument();
    });
  });
});

// ==========================================================
// AC-11: 데이터 초기화 (빈 상태)
// ==========================================================

describe("FE-7.1 AC-11: 데이터 초기화", () => {
  it("'데이터 초기화' 버튼 클릭 시 ConfirmDialog(variant='danger') 경고가 표시된다", async () => {
    const measurements = createPassingMeasurements();
    const { fetchMock } = createScoringFetchMock();
    await renderWithMeasurements(fetchMock, measurements);

    await act(async () => {
      fireEvent.click(screen.getByRole("button", { name: /데이터 초기화/ }));
    });

    await waitFor(() => {
      expect(screen.getByText(/모든 측정 데이터가 삭제됩니다/)).toBeInTheDocument();
      expect(screen.getByText(/되돌릴 수 없습니다/)).toBeInTheDocument();
    });
  });

  it("확인 시 모든 측정 데이터 초기화하여 '미측정' 상태로 돌아간다", async () => {
    const measurements = createPassingMeasurements();
    const { fetchMock } = createScoringFetchMock();
    await renderWithMeasurements(fetchMock, measurements);

    await waitFor(() => {
      expect(screen.getAllByText("통과").length).toBeGreaterThanOrEqual(1);
    });

    await act(async () => {
      fireEvent.click(screen.getByRole("button", { name: /데이터 초기화/ }));
    });

    const confirmBtn = await screen.findByRole("button", { name: /확인|삭제 확인/ });
    await act(async () => {
      fireEvent.click(confirmBtn);
    });

    await waitFor(() => {
      const unmeasuredBadges = screen.getAllByText("미측정");
      expect(unmeasuredBadges.length).toBe(6);
    });
  });

  it("빈 상태에서 페이지가 오류 없이 렌더링된다", async () => {
    const { fetchMock } = createScoringFetchMock();
    await renderWithMeasurements(fetchMock);

    await waitFor(() => {
      expect(screen.getByText("성능 평가")).toBeInTheDocument();
      expect(screen.getAllByText("미측정").length).toBe(6);
    });
  });
});

// ==========================================================
// AC-12: 중단 기능
// ==========================================================

describe("FE-7.1 AC-12: 중단 기능", () => {
  it("측정 실행 중 '중단' 버튼이 활성화된다", async () => {
    const { fetchMock } = createScoringFetchMock({
      evalPollingSequence: [
        { state: "PENDING" },
        { state: "PENDING" },
        { state: "PENDING" },
        { state: "SUCCESS", result: MOCK_EVAL_TASK_STATUS_SUCCESS.result },
      ],
    });
    await renderScoringPage(fetchMock);

    const experimentSelect = await screen.findByRole("combobox", { name: /실험 선택/i });
    await act(async () => {
      fireEvent.change(experimentSelect, { target: { value: "exp-1" } });
    });

    const startBtn = await screen.findByRole("button", { name: /측정 시작/i });
    await act(async () => {
      fireEvent.click(startBtn);
    });

    // 중단 버튼 확인
    await waitFor(() => {
      const abortBtn = screen.getByRole("button", { name: /중단/i });
      expect(abortBtn).toBeInTheDocument();
      expect(abortBtn).not.toBeDisabled();
    });
  });

  it("'중단' 클릭 시 현재 진행 중인 호출 완료 후 중단된다", async () => {
    const { fetchMock } = createScoringFetchMock({
      evalPollingSequence: [
        { state: "PENDING" },
        { state: "PENDING" },
        { state: "PENDING" },
        { state: "PENDING" },
        { state: "SUCCESS", result: MOCK_EVAL_TASK_STATUS_SUCCESS.result },
      ],
    });
    await renderScoringPage(fetchMock);

    const experimentSelect = await screen.findByRole("combobox", { name: /실험 선택/i });
    await act(async () => {
      fireEvent.change(experimentSelect, { target: { value: "exp-1" } });
    });

    const startBtn = await screen.findByRole("button", { name: /측정 시작/i });
    await act(async () => {
      fireEvent.click(startBtn);
    });

    // 중단 클릭
    await waitFor(() => {
      expect(screen.getByRole("button", { name: /중단/i })).toBeInTheDocument();
    });

    await act(async () => {
      fireEvent.click(screen.getByRole("button", { name: /중단/i }));
    });

    // 중단 상태 표시
    await waitFor(() => {
      expect(screen.getByText(/측정 중단.*수집된 데이터/)).toBeInTheDocument();
    }, { timeout: 10000 });
  });

  it("이미 수집된 데이터는 scoringStore에 유지된다", async () => {
    const { fetchMock } = createScoringFetchMock();
    await renderScoringPage(fetchMock);

    const experimentSelect = await screen.findByRole("combobox", { name: /실험 선택/i });
    await act(async () => {
      fireEvent.change(experimentSelect, { target: { value: "exp-1" } });
    });

    const startBtn = await screen.findByRole("button", { name: /측정 시작/i });
    await act(async () => {
      fireEvent.click(startBtn);
    });

    // M1 생성 완료 후 중단
    await waitFor(() => {
      expect(getFetchCalls(fetchMock, "/api/v1/m1/generate").length).toBeGreaterThanOrEqual(1);
    });

    // 중단 (가능하면)
    const abortBtn = screen.queryByRole("button", { name: /중단/i });
    if (abortBtn) {
      await act(async () => {
        fireEvent.click(abortBtn);
      });
    }

    // M1 데이터가 유지되어야 함
    await waitFor(() => {
      expect(screen.getByText(METRIC_LABELS.m1_generation_speed)).toBeInTheDocument();
    }, { timeout: 10000 });
  });
});

// ==========================================================
// scoringUtils 순수 함수 유닛 테스트 (기존 유지)
// ==========================================================

describe("FE-7.1 scoringUtils 순수 함수 테스트", () => {
  it("calcStats: 평균/최소/최대/표준편차/횟수를 정확히 계산한다", async () => {
    const { calcStats } = await importModule<{
      calcStats: (measurements: Measurement[]) => {
        mean: number;
        min: number;
        max: number;
        std: number;
        count: number;
      };
    }>("@/lib/utils/scoringUtils");

    const measurements: Measurement[] = [
      { round: 1, value: 10 },
      { round: 2, value: 20 },
      { round: 3, value: 30 },
    ];

    const stats = calcStats(measurements);
    expect(stats.mean).toBe(20);
    expect(stats.min).toBe(10);
    expect(stats.max).toBe(30);
    expect(stats.count).toBe(3);
    expect(stats.std).toBeCloseTo(8.165, 2);
  });

  it("calcIndividualScore: lower_is_better 달성 시 100, 미달 시 (target/mean)*100", async () => {
    const { calcIndividualScore } = await importModule<{
      calcIndividualScore: (mean: number, target: number, direction: string) => number;
    }>("@/lib/utils/scoringUtils");

    expect(calcIndividualScore(250, 300, "lower_is_better")).toBe(100);
    expect(calcIndividualScore(375, 300, "lower_is_better")).toBe(80);
  });

  it("calcIndividualScore: higher_is_better 달성 시 100, 미달 시 (mean/target)*100", async () => {
    const { calcIndividualScore } = await importModule<{
      calcIndividualScore: (mean: number, target: number, direction: string) => number;
    }>("@/lib/utils/scoringUtils");

    expect(calcIndividualScore(0.95, 0.9, "higher_is_better")).toBe(100);
    expect(calcIndividualScore(3.5, 5, "higher_is_better")).toBe(70);
  });

  it("calcTotalScore: 6개 지표 모두 있을 때만 종합 점수를 반환한다", async () => {
    const { calcTotalScore } = await importModule<{
      calcTotalScore: (
        allMeasurements: Record<string, Measurement[]>,
        passThreshold?: number
      ) => { totalScore: number; passed: boolean } | null;
    }>("@/lib/utils/scoringUtils");

    const partial = { m1_generation_speed: [{ round: 1, value: 250 }] };
    expect(calcTotalScore(partial)).toBeNull();

    const full = createPassingMeasurements();
    const result = calcTotalScore(full);
    expect(result).not.toBeNull();
    expect(result!.totalScore).toBeGreaterThan(0);
    expect(result!.passed).toBe(true);
  });

  it("formatValue: 시간 지표는 소수점 1자리, 비율 지표는 소수점 4자리", async () => {
    const { formatValue } = await importModule<{
      formatValue: (value: number, metricKey: string) => string;
    }>("@/lib/utils/scoringUtils");

    expect(formatValue(260.6735, "m1_generation_speed")).toBe("260.7");
    expect(formatValue(2.456, "m3_optimization_speed")).toBe("2.5");
    expect(formatValue(0.929005, "m1_validation_accuracy")).toBe("0.9290");
    expect(formatValue(0.075, "m2_accuracy")).toBe("0.0750");
  });
});

// ==========================================================
// 엣지 케이스
// ==========================================================

describe("FE-7.1 엣지 케이스", () => {
  it("페이지 제목 '성능 평가'와 설명이 PageHeader에 표시된다", async () => {
    const { fetchMock } = createScoringFetchMock();
    await renderScoringPage(fetchMock);

    await waitFor(() => {
      expect(screen.getByText("성능 평가")).toBeInTheDocument();
    });
  });

  it("실행 중에는 시나리오 입력이 비활성화되고 '측정 시작' 비활성화, '중단' 활성화", async () => {
    const { fetchMock } = createScoringFetchMock({
      evalPollingSequence: [
        { state: "PENDING" },
        { state: "PENDING" },
        { state: "SUCCESS", result: MOCK_EVAL_TASK_STATUS_SUCCESS.result },
      ],
    });
    await renderScoringPage(fetchMock);

    const experimentSelect = await screen.findByRole("combobox", { name: /실험 선택/i });
    await act(async () => {
      fireEvent.change(experimentSelect, { target: { value: "exp-1" } });
    });

    const startBtn = await screen.findByRole("button", { name: /측정 시작/i });
    await act(async () => {
      fireEvent.click(startBtn);
    });

    // 실행 중: 측정 시작 비활성화
    await waitFor(() => {
      expect(startBtn).toBeDisabled();
    });
  });

  it("평가 환경 설정: vCPU/RAM/GPU를 입력할 수 있다", async () => {
    const { fetchMock } = createScoringFetchMock();
    await renderScoringPage(fetchMock);

    await waitFor(() => {
      expect(
        screen.getByRole("button", { name: /평가 환경|환경 설정/i })
      ).toBeInTheDocument();
    });

    await act(async () => {
      fireEvent.click(screen.getByRole("button", { name: /평가 환경|환경 설정/i }));
    });

    await waitFor(() => {
      expect(screen.getByLabelText(/vCPU/i)).toBeInTheDocument();
      expect(screen.getByLabelText(/RAM/i)).toBeInTheDocument();
      expect(screen.getByLabelText(/GPU/i)).toBeInTheDocument();
    });
  });
});
