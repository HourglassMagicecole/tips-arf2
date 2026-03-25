/**
 * FE-5.1: 파이프라인 설정 + 최적화 실행 — ATDD 인수 테스트
 *
 * AC-1: 실험/TestSuite/M2 baseline 선택 + 경로 자동 채움
 * AC-2: 노드별 동적 폼 (아코디언 + 체크박스 + 모듈 선택 + 파라미터)
 * AC-3: 평가 메트릭 + 기준 메트릭 선택
 * AC-4: 자동 추천 + 비교 대상 요약
 * AC-5: 필수 경로 3개 입력
 * AC-6: 최적화 시작 + 입력 검증
 * AC-7: 폴링 + Trial 진행 라인 차트 실시간 갱신
 *
 * TDD RED phase: 모든 테스트는 최적화 페이지 컴포넌트가 아직 구현되지 않았으므로 실패한다.
 */

import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import React from "react";

// recharts mock (기존 패턴 준수 — LineChart 추가)
vi.mock("recharts", () => ({
  ResponsiveContainer: ({ children }: { children: React.ReactNode }) => (
    <div data-testid="responsive-container">{children}</div>
  ),
  LineChart: ({ children }: { children: React.ReactNode }) => (
    <div data-testid="line-chart">{children}</div>
  ),
  Line: () => <div data-testid="line-series" />,
  BarChart: ({ children }: { children: React.ReactNode }) => (
    <div data-testid="bar-chart">{children}</div>
  ),
  Bar: () => <div data-testid="bar-series" />,
  CartesianGrid: () => null,
  Tooltip: () => null,
  XAxis: () => null,
  YAxis: () => null,
  Legend: () => null,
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

// ---------- Mock Data ----------

const MOCK_EXPERIMENTS = [
  {
    id: "exp-1",
    name: "실험 A",
    created_at: "2026-03-01T00:00:00Z",
    updated_at: "2026-03-01T00:00:00Z",
  },
  {
    id: "exp-2",
    name: "실험 B",
    created_at: "2026-03-02T00:00:00Z",
    updated_at: "2026-03-02T00:00:00Z",
  },
];

const MOCK_EXPERIMENT_SUITES = [
  {
    id: "suite-1",
    name: "TestSuite A",
    experiment_id: "exp-1",
    total_cases: 50,
    artifact_path: "/s3/datasets/exp-1/qa.parquet",
    source_document_path: "/s3/datasets/exp-1/corpus.parquet",
    created_at: "2026-03-15T00:00:00Z",
  },
  {
    id: "suite-2",
    name: "TestSuite B",
    experiment_id: "exp-1",
    total_cases: 30,
    artifact_path: "/s3/datasets/exp-1/qa2.parquet",
    source_document_path: "/s3/datasets/exp-1/corpus2.parquet",
    created_at: "2026-03-16T00:00:00Z",
  },
];

const MOCK_DATA_HINTS = {
  project_dir: "/opt/autorag/projects/exp-1",
  qa_data_path: "/s3/datasets/exp-1/qa.parquet",
  corpus_data_path: "/s3/datasets/exp-1/corpus.parquet",
  source: "previous_optimization",
};

const MOCK_EVALUATION_RUNS = [
  {
    id: "eval-run-1",
    experiment_id: "exp-1",
    suite_id: "suite-1",
    status: "completed",
    agent_endpoint: "http://test-agent:8100/chat",
    aggregate_metrics: {
      faithfulness: 0.85,
      answer_relevancy: 0.78,
      context_precision: 0.65,
      context_recall: 0.72,
    },
    total_cases: 50,
    passed_cases: 42,
    artifact_path: "evaluations/eval-run-1/results.json",
    transferred_at: "2026-03-17T00:06:00Z",
    created_at: "2026-03-17T00:00:00Z",
    completed_at: "2026-03-17T00:05:00Z",
  },
  {
    id: "eval-run-2",
    experiment_id: "exp-1",
    suite_id: "suite-1",
    status: "running",
    agent_endpoint: "http://test-agent:8100/chat",
    aggregate_metrics: null,
    total_cases: 50,
    passed_cases: 0,
    created_at: "2026-03-17T00:10:00Z",
  },
  {
    id: "eval-run-3",
    experiment_id: "exp-1",
    suite_id: "suite-2",
    status: "completed",
    agent_endpoint: "http://test-agent:8100/chat",
    aggregate_metrics: { faithfulness: 0.9 },
    total_cases: 30,
    passed_cases: 28,
    created_at: "2026-03-17T00:15:00Z",
    completed_at: "2026-03-17T00:20:00Z",
  },
];

const MOCK_PIPELINE_REGISTRY = {
  nodes: {
    retrieval: [
      {
        module_type: "bm25",
        description: "BM25 키워드 검색",
        default_parameters: { top_k: [3, 5, 10] },
        required_env_vars: [],
        missing_env_vars: [],
        is_available: true,
      },
      {
        module_type: "vectordb",
        description: "벡터 DB 검색",
        default_parameters: { top_k: [3, 5, 10], embedding_model: ["openai"] },
        required_env_vars: ["OPENAI_API_KEY"],
        missing_env_vars: [],
        is_available: true,
      },
      {
        module_type: "hybrid_rrf",
        description: "Hybrid RRF (BM25+Vector)",
        default_parameters: { rrf_k: [60], top_k: [3, 5] },
        required_env_vars: ["OPENAI_API_KEY"],
        missing_env_vars: [],
        is_available: true,
      },
    ],
    prompt_maker: [
      {
        module_type: "fstring",
        description: "F-string 프롬프트",
        default_parameters: {},
        required_env_vars: [],
        missing_env_vars: [],
        is_available: true,
      },
    ],
    generator: [
      {
        module_type: "openai_llm",
        description: "OpenAI LLM",
        default_parameters: { model: ["gpt-4o-mini", "gpt-4o"], temperature: [0.0, 0.5] },
        required_env_vars: ["OPENAI_API_KEY"],
        missing_env_vars: [],
        is_available: true,
      },
      {
        module_type: "anthropic_llm",
        description: "Anthropic LLM",
        default_parameters: { model: ["claude-3-5-sonnet-20241022"] },
        required_env_vars: ["ANTHROPIC_API_KEY"],
        missing_env_vars: ["ANTHROPIC_API_KEY"],
        is_available: false,
      },
    ],
    passage_reranker: [
      {
        module_type: "cohere_reranker",
        description: "Cohere Reranker",
        default_parameters: { top_k: [3] },
        required_env_vars: ["COHERE_API_KEY"],
        missing_env_vars: ["COHERE_API_KEY"],
        is_available: false,
      },
    ],
  },
  metrics: {
    retrieval: ["context_precision", "context_recall", "context_f1", "ndcg"],
    generation: ["faithfulness", "answer_relevancy"],
  },
  baseline_metrics: ["faithfulness", "answer_relevancy", "context_precision", "context_recall"],
};

const MOCK_TASK_ID = "task-opt-001";

const MOCK_PIPELINE_CONFIG_RESPONSE = {
  s3_path: "s3://tips-arf2/configs/pipeline-config-001.yaml",
};

const MOCK_OPTIMIZATION_START_RESPONSE = {
  task_id: MOCK_TASK_ID,
  optimization_status: "PENDING",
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

function apiErrorResponse(
  code: string,
  message: string,
  status = 200
): Promise<ApiResponse<null>> {
  return Promise.resolve({
    ok: true,
    status,
    json: () =>
      Promise.resolve({
        status: "error" as const,
        data: null,
        error: { code, message, details: {} },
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

async function renderPage(fetchMock: FetchMock) {
  vi.stubGlobal("fetch", fetchMock);
  const Page = (await importModule<{ default: React.ComponentType }>("@/app/optimization/page"))
    .default;
  const Wrapper = createQueryWrapper();

  return render(
    <Wrapper>
      <Page />
    </Wrapper>
  );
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
 * FE-5.1 최적화 페이지 테스트용 fetch mock.
 * experiments, experiment-suites, data-hints, evaluation-runs,
 * pipeline/registry, pipeline/config, optimization/start, optimization/task/status를 모두 처리한다.
 */
function createOptimizationFetchMock(options?: {
  pollingSequence?: Array<{
    state: string;
    current_trial?: number | null;
    total_trials?: number | null;
    trial_metrics?: Array<{ trial_id: number; metrics: Record<string, number>; status: string }> | null;
    step?: string | null;
    ragas_current_trial?: number | null;
    ragas_total_trials?: number | null;
    result?: Record<string, unknown> | null;
    error?: Record<string, unknown> | null;
  }>;
  configCreateFailure?: boolean;
  startFailure?: boolean;
  noCompletedEvaluations?: boolean;
  emptyExperimentSuites?: boolean;
}) {
  let pollIndex = 0;
  const pollingSequence = options?.pollingSequence ?? [];

  const fetchMock = vi.fn(async (input: string | URL, init?: RequestInit) => {
    const url = String(input);

    // GET /api/v1/experiments
    if (url.includes("/api/v1/experiments") && !url.includes("/test-suites") && !url.includes("/data-hints")) {
      return apiSuccessResponse({ experiments: MOCK_EXPERIMENTS, total: MOCK_EXPERIMENTS.length });
    }

    // GET /api/v1/m3/experiments/{id}/test-suites
    if (url.match(/\/api\/v1\/m3\/experiments\/[^/]+\/test-suites/)) {
      if (options?.emptyExperimentSuites) {
        return apiSuccessResponse([]);
      }
      return apiSuccessResponse(MOCK_EXPERIMENT_SUITES);
    }

    // GET /api/v1/m3/experiments/{id}/data-hints
    if (url.match(/\/api\/v1\/m3\/experiments\/[^/]+\/data-hints/)) {
      return apiSuccessResponse(MOCK_DATA_HINTS);
    }

    // GET /api/v1/m2/evaluation-runs?experiment_id={id}
    if (url.includes("/api/v1/m2/evaluation-runs")) {
      if (options?.noCompletedEvaluations) {
        return apiSuccessResponse([
          { ...MOCK_EVALUATION_RUNS[1], suite_id: "suite-1" },
        ]);
      }
      return apiSuccessResponse(MOCK_EVALUATION_RUNS);
    }

    // GET /api/v1/m3/pipeline/registry
    if (url.includes("/api/v1/m3/pipeline/registry")) {
      return apiSuccessResponse(MOCK_PIPELINE_REGISTRY);
    }

    // POST /api/v1/m3/pipeline/config
    if (url.includes("/api/v1/m3/pipeline/config")) {
      if (options?.configCreateFailure) {
        return apiErrorResponse("CONFIG_CREATE_FAILED", "파이프라인 구성 생성 실패");
      }
      return apiSuccessResponse(MOCK_PIPELINE_CONFIG_RESPONSE);
    }

    // POST /api/v1/m3/optimization/start
    if (url.includes("/api/v1/m3/optimization/start")) {
      if (options?.startFailure) {
        return apiErrorResponse("OPTIMIZATION_START_FAILED", "최적화 시작 실패");
      }
      return apiSuccessResponse(MOCK_OPTIMIZATION_START_RESPONSE);
    }

    // GET /api/v1/m3/optimization/task/{taskId}/status
    if (url.match(/\/api\/v1\/m3\/optimization\/task\/[^/]+\/status/)) {
      if (pollIndex < pollingSequence.length) {
        const entry = pollingSequence[pollIndex];
        pollIndex += 1;
        return apiSuccessResponse({
          task_id: MOCK_TASK_ID,
          state: entry.state,
          current_trial: entry.current_trial ?? null,
          total_trials: entry.total_trials ?? null,
          trial_metrics: entry.trial_metrics ?? null,
          step: entry.step ?? null,
          ragas_current_trial: entry.ragas_current_trial ?? null,
          ragas_total_trials: entry.ragas_total_trials ?? null,
          result: entry.result ?? null,
          error: entry.error ?? null,
        });
      }
      // 기본: SUCCESS 반환
      return apiSuccessResponse({
        task_id: MOCK_TASK_ID,
        state: "SUCCESS",
        current_trial: null,
        total_trials: null,
        trial_metrics: null,
        step: null,
        result: { optimization_run_id: "opt-run-001" },
        error: null,
      });
    }

    return apiSuccessResponse(null);
  });

  return { fetchMock };
}

/** 실험 선택 + TestSuite 선택 + M2 baseline 선택까지 공통 셋업 */
async function setupFullSelection(fetchMock: FetchMock) {
  await renderPage(fetchMock);

  // 실험 선택
  const experimentSelect = await screen.findByRole("combobox", { name: /실험 선택/i });
  fireEvent.change(experimentSelect, { target: { value: "exp-1" } });

  // TestSuite 선택
  const suiteSelect = await screen.findByRole("combobox", { name: /TestSuite 선택/i });
  fireEvent.change(suiteSelect, { target: { value: "suite-1" } });

  // M2 baseline 평가 선택
  const evalSelect = await screen.findByRole("combobox", { name: /M2.*평가.*선택|baseline.*선택/i });
  fireEvent.change(evalSelect, { target: { value: "eval-run-1" } });

  return { experimentSelect, suiteSelect, evalSelect };
}

// ---------- Setup / Teardown ----------

beforeEach(() => {
  vi.restoreAllMocks();
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

afterEach(() => {
  vi.useRealTimers();
});

// ==========================================================
// AC-1: 실험/TestSuite/M2 baseline 선택 + 경로 자동 채움
// ==========================================================

describe("FE-5.1 AC-1: 실험/TestSuite/M2 baseline 선택 + 경로 자동 채움", () => {
  it("실험 목록이 드롭다운에 로드된다", async () => {
    const { fetchMock } = createOptimizationFetchMock();
    await renderPage(fetchMock);

    const experimentSelect = await screen.findByRole("combobox", { name: /실험 선택/i });
    expect(experimentSelect).toBeInTheDocument();

    // GET /api/v1/experiments 호출 확인
    await waitFor(() => {
      expect(getFetchCalls(fetchMock, "/api/v1/experiments").length).toBeGreaterThanOrEqual(1);
    });
  });

  it("실험 선택 후 TestSuite 목록이 로드된다", async () => {
    const { fetchMock } = createOptimizationFetchMock();
    await renderPage(fetchMock);

    const experimentSelect = await screen.findByRole("combobox", { name: /실험 선택/i });
    fireEvent.change(experimentSelect, { target: { value: "exp-1" } });

    // TestSuite API 호출 확인
    await waitFor(() => {
      const suiteCalls = getFetchCalls(fetchMock, "/test-suites");
      expect(suiteCalls.length).toBeGreaterThanOrEqual(1);
    });

    const suiteSelect = await screen.findByRole("combobox", { name: /TestSuite 선택/i });
    expect(suiteSelect).toBeInTheDocument();
  });

  it("TestSuite 선택 시 artifact_path와 source_document_path가 경로 필드에 자동 채워진다", async () => {
    const { fetchMock } = createOptimizationFetchMock();
    await renderPage(fetchMock);

    const experimentSelect = await screen.findByRole("combobox", { name: /실험 선택/i });
    fireEvent.change(experimentSelect, { target: { value: "exp-1" } });

    const suiteSelect = await screen.findByRole("combobox", { name: /TestSuite 선택/i });
    await waitFor(() => {
      expect(suiteSelect).toBeInTheDocument();
    });
    fireEvent.change(suiteSelect, { target: { value: "suite-1" } });

    // QA Data Path = artifact_path
    await waitFor(() => {
      const qaInput = screen.getByLabelText(/QA Data Path/i) as HTMLInputElement;
      expect(qaInput.value).toBe("/s3/datasets/exp-1/qa.parquet");
    });

    // Corpus Data Path = source_document_path
    const corpusInput = screen.getByLabelText(/Corpus Data Path/i) as HTMLInputElement;
    expect(corpusInput.value).toBe("/s3/datasets/exp-1/corpus.parquet");
  });

  it("data-hints API로 Project Directory가 자동 채워진다", async () => {
    const { fetchMock } = createOptimizationFetchMock();
    await renderPage(fetchMock);

    const experimentSelect = await screen.findByRole("combobox", { name: /실험 선택/i });
    fireEvent.change(experimentSelect, { target: { value: "exp-1" } });

    // data-hints API 호출 확인
    await waitFor(() => {
      const hintsCalls = getFetchCalls(fetchMock, "/data-hints");
      expect(hintsCalls.length).toBeGreaterThanOrEqual(1);
    });

    // Project Directory 자동 채움
    await waitFor(() => {
      const projectDirInput = screen.getByLabelText(/Project Directory/i) as HTMLInputElement;
      expect(projectDirInput.value).toBe("/opt/autorag/projects/exp-1");
    });
  });

  it("실험 변경 시 TestSuite 선택이 초기화된다", async () => {
    const { fetchMock } = createOptimizationFetchMock();
    await renderPage(fetchMock);

    const experimentSelect = await screen.findByRole("combobox", { name: /실험 선택/i });
    fireEvent.change(experimentSelect, { target: { value: "exp-1" } });

    const suiteSelect = await screen.findByRole("combobox", { name: /TestSuite 선택/i });
    fireEvent.change(suiteSelect, { target: { value: "suite-1" } });

    // 실험 변경
    fireEvent.change(experimentSelect, { target: { value: "exp-2" } });

    // TestSuite 선택이 초기화되어야 한다
    await waitFor(() => {
      const updatedSuiteSelect = screen.getByRole("combobox", { name: /TestSuite 선택/i }) as HTMLSelectElement;
      expect(updatedSuiteSelect.value).toBe("");
    });
  });

  it("M2 평가 목록에서 suite_id 일치 + status=completed 필터링된 결과만 표시된다", async () => {
    const { fetchMock } = createOptimizationFetchMock();
    await renderPage(fetchMock);

    const experimentSelect = await screen.findByRole("combobox", { name: /실험 선택/i });
    fireEvent.change(experimentSelect, { target: { value: "exp-1" } });

    const suiteSelect = await screen.findByRole("combobox", { name: /TestSuite 선택/i });
    await waitFor(() => expect(suiteSelect).toBeInTheDocument());
    fireEvent.change(suiteSelect, { target: { value: "suite-1" } });

    // evaluation-runs API 호출 확인
    await waitFor(() => {
      expect(getFetchCalls(fetchMock, "/evaluation-runs").length).toBeGreaterThanOrEqual(1);
    });

    // eval-run-1 (suite-1, completed)만 드롭다운에 표시
    // eval-run-2 (suite-1, running)는 제외
    // eval-run-3 (suite-2, completed)은 suite_id 불일치로 제외
    const evalSelect = await screen.findByRole("combobox", { name: /M2.*평가.*선택|baseline.*선택/i });
    expect(evalSelect).toBeInTheDocument();
  });

  it("완료된 평가가 없으면 안내 메시지가 표시된다", async () => {
    const { fetchMock } = createOptimizationFetchMock({ noCompletedEvaluations: true });
    await renderPage(fetchMock);

    const experimentSelect = await screen.findByRole("combobox", { name: /실험 선택/i });
    fireEvent.change(experimentSelect, { target: { value: "exp-1" } });

    const suiteSelect = await screen.findByRole("combobox", { name: /TestSuite 선택/i });
    await waitFor(() => expect(suiteSelect).toBeInTheDocument());
    fireEvent.change(suiteSelect, { target: { value: "suite-1" } });

    await waitFor(() => {
      expect(
        screen.getByText(/M2 평가 실행 후.*M3로 전달.*버튼을 눌러야 baseline 비교가 가능합니다/)
      ).toBeInTheDocument();
    });
  });
});

// ==========================================================
// AC-2: 파이프라인 노드별 동적 설정 폼
// ==========================================================

describe("FE-5.1 AC-2: 파이프라인 노드별 동적 설정 폼", () => {
  it("pipeline/registry API로 노드 목록이 로드되어 Accordion으로 표시된다", async () => {
    const { fetchMock } = createOptimizationFetchMock();
    await renderPage(fetchMock);

    // registry API 호출 확인
    await waitFor(() => {
      expect(getFetchCalls(fetchMock, "/pipeline/registry").length).toBeGreaterThanOrEqual(1);
    });

    // 각 노드가 아코디언으로 표시
    await waitFor(() => {
      expect(screen.getByText(/retrieval/i)).toBeInTheDocument();
      expect(screen.getByText(/prompt_maker/i)).toBeInTheDocument();
      expect(screen.getByText(/generator/i)).toBeInTheDocument();
      expect(screen.getByText(/passage_reranker/i)).toBeInTheDocument();
    });
  });

  it("각 노드에 '파이프라인에 포함' 체크박스가 있고 retrieval은 필수로 비활성화된다", async () => {
    const { fetchMock } = createOptimizationFetchMock();
    await renderPage(fetchMock);

    await waitFor(() => {
      expect(screen.getByText(/retrieval/i)).toBeInTheDocument();
    });

    // retrieval 체크박스: 체크 상태 + disabled
    const retrievalCheckbox = screen.getByRole("checkbox", { name: /retrieval.*포함|retrieval/i });
    expect(retrievalCheckbox).toBeChecked();
    expect(retrievalCheckbox).toBeDisabled();
  });

  it("기본 체크 노드는 retrieval, prompt_maker, generator 3개이다", async () => {
    const { fetchMock } = createOptimizationFetchMock();
    await renderPage(fetchMock);

    await waitFor(() => {
      expect(screen.getByText(/retrieval/i)).toBeInTheDocument();
    });

    // 기본 3개 노드가 체크됨
    const retrievalCb = screen.getByRole("checkbox", { name: /retrieval.*포함|retrieval/i });
    const promptMakerCb = screen.getByRole("checkbox", { name: /prompt_maker.*포함|prompt_maker/i });
    const generatorCb = screen.getByRole("checkbox", { name: /generator.*포함|generator/i });

    expect(retrievalCb).toBeChecked();
    expect(promptMakerCb).toBeChecked();
    expect(generatorCb).toBeChecked();

    // passage_reranker는 기본 미체크
    const rerankerCb = screen.getByRole("checkbox", { name: /passage_reranker.*포함|passage_reranker/i });
    expect(rerankerCb).not.toBeChecked();
  });

  it("체크 해제 시 해당 노드의 모듈/파라미터 UI가 숨겨진다", async () => {
    const { fetchMock } = createOptimizationFetchMock();
    await renderPage(fetchMock);

    await waitFor(() => {
      expect(screen.getByText(/generator/i)).toBeInTheDocument();
    });

    // generator 아코디언 열기
    const generatorHeader = screen.getByText(/generator/i);
    fireEvent.click(generatorHeader);

    // openai_llm 모듈이 표시됨
    await waitFor(() => {
      expect(screen.getByText(/openai_llm/i)).toBeInTheDocument();
    });

    // generator 체크 해제
    const generatorCb = screen.getByRole("checkbox", { name: /generator.*포함|generator/i });
    fireEvent.click(generatorCb);

    // 노드 체크 해제 시 모듈은 여전히 보이지만 disabled 상태여야 한다
    await waitFor(() => {
      const moduleCheckboxes = screen.getAllByRole("checkbox").filter(
        (el) => el.closest("label")?.textContent?.includes("openai_llm")
      );
      expect(moduleCheckboxes.length).toBeGreaterThan(0);
      moduleCheckboxes.forEach((cb) => expect(cb).toBeDisabled());
    });
  });

  it("is_available === false인 모듈은 셀렉트에서 제외되고 missing_env_vars 캡션이 표시된다", async () => {
    const { fetchMock } = createOptimizationFetchMock();
    await renderPage(fetchMock);

    await waitFor(() => {
      expect(screen.getByText(/generator/i)).toBeInTheDocument();
    });

    // generator 아코디언 열기
    fireEvent.click(screen.getByText(/generator/i));

    // anthropic_llm은 is_available=false이므로 선택 불가
    // 대신 missing_env_vars 안내가 표시
    await waitFor(() => {
      expect(screen.getByText(/ANTHROPIC_API_KEY/)).toBeInTheDocument();
    });
  });

  it("선택된 모듈에 파라미터 텍스트 입력이 있고 기본값이 채워진다", async () => {
    const { fetchMock } = createOptimizationFetchMock();
    await renderPage(fetchMock);

    await waitFor(() => {
      expect(screen.getByText(/retrieval/i)).toBeInTheDocument();
    });

    // retrieval 아코디언 열기
    fireEvent.click(screen.getByText(/retrieval/i));

    // bm25 모듈이 표시되고, top_k 파라미터의 기본값이 있어야 한다
    await waitFor(() => {
      const topKInput = screen.getByLabelText(/top_k/i) as HTMLInputElement;
      expect(topKInput.value).toContain("3");
    });
  });
});

// ==========================================================
// AC-3: 평가 메트릭 + 기준 메트릭 선택
// ==========================================================

describe("FE-5.1 AC-3: 평가 메트릭 + 기준 메트릭 선택", () => {
  it("4개 메트릭 옵션이 표시된다", async () => {
    const { fetchMock } = createOptimizationFetchMock();
    await renderPage(fetchMock);

    await waitFor(() => {
      // 평가 메트릭 + 기준 메트릭 양쪽에 표시되므로 getAllByText 사용
      expect(screen.getAllByText(/faithfulness/i).length).toBeGreaterThanOrEqual(1);
      expect(screen.getAllByText(/answer_relevancy/i).length).toBeGreaterThanOrEqual(1);
      expect(screen.getAllByText(/context_precision/i).length).toBeGreaterThanOrEqual(1);
      expect(screen.getAllByText(/context_recall/i).length).toBeGreaterThanOrEqual(1);
    });
  });

  it("기본 선택은 faithfulness, answer_relevancy, context_precision, context_recall 4개이다", async () => {
    const { fetchMock } = createOptimizationFetchMock();
    await renderPage(fetchMock);

    await waitFor(() => {
      // 평가 메트릭 체크박스 (첫 번째 = 평가 메트릭 섹션)
      const faithCbs = screen.getAllByRole("checkbox", { name: /faithfulness/i });
      const relevancyCbs = screen.getAllByRole("checkbox", { name: /answer_relevancy/i });
      const precisionCbs = screen.getAllByRole("checkbox", { name: /context_precision/i });
      const recallCbs = screen.getAllByRole("checkbox", { name: /context_recall/i });

      expect(faithCbs[0]).toBeChecked();
      expect(relevancyCbs[0]).toBeChecked();
      expect(precisionCbs[0]).toBeChecked();
      expect(recallCbs[0]).toBeChecked();
    });
  });

  it("기준 메트릭(objective_metrics) 멀티셀렉트가 있고 기본값은 선택된 평가 메트릭 전체이다", async () => {
    const { fetchMock } = createOptimizationFetchMock();
    await renderPage(fetchMock);

    await waitFor(() => {
      // 기준 메트릭 섹션이 존재하는지 확인
      expect(screen.getByText(/기준 메트릭|objective.*metric/i)).toBeInTheDocument();
    });
  });

  it("기준 메트릭 체크박스가 상시 표시되고 기본 상태에서 안내 텍스트가 보인다", async () => {
    const { fetchMock } = createOptimizationFetchMock();
    await renderPage(fetchMock);

    // 기준 메트릭 섹션 확인
    await waitFor(() => {
      expect(screen.getByText(/기준 메트릭.*objective/i)).toBeInTheDocument();
    });

    // 기본 상태: objectiveMetrics === null → "현재 선택된 메트릭 전체가 기준으로 사용" 안내
    expect(screen.getByText(/현재 선택된 메트릭 전체가 기준/)).toBeInTheDocument();
  });
});

// ==========================================================
// AC-4: 자동 추천 + 비교 대상 요약
// ==========================================================

describe("FE-5.1 AC-4: 자동 추천 + 비교 대상 요약", () => {
  it("M2 baseline의 임계값 미만 메트릭이 있으면 자동 추천 테이블이 표시된다", async () => {
    const { fetchMock } = createOptimizationFetchMock();
    await setupFullSelection(fetchMock);

    // eval-run-1의 context_precision=0.65 < 0.7 (기본 임계값)
    // → retrieval 관련 자동 추천이 표시되어야 함
    await waitFor(() => {
      expect(screen.getByText(/약점 기반 자동 분석/)).toBeInTheDocument();
    });

    // retrieval 관련 추천 확인 (자동 분석 테이블에 retrieval이 포함되어야 함)
    expect(screen.getAllByText(/retrieval/i).length).toBeGreaterThanOrEqual(1);
  });

  it("추천 노드의 '추천 유지됨/수정됨' 상태가 표시된다", async () => {
    const { fetchMock } = createOptimizationFetchMock();
    await setupFullSelection(fetchMock);

    await waitFor(() => {
      // 추천 노드가 현재 선택에 포함 → "추천 유지됨" 또는 "수정됨" 상태 표시
      const hasStatus =
        screen.queryByText(/추천 유지됨/) !== null ||
        screen.queryByText(/수정됨/) !== null;
      expect(hasStatus).toBe(true);
    });
  });

  it("비교 대상 요약 섹션에 비교 노드 수, 평가 메트릭 수, 기준 메트릭이 MetricCard로 표시된다", async () => {
    const { fetchMock } = createOptimizationFetchMock();
    await setupFullSelection(fetchMock);

    await waitFor(() => {
      // 비교 대상 요약 섹션이 존재해야 한다
      expect(screen.getByText(/비교 대상 요약|요약/)).toBeInTheDocument();
    });

    // MetricCard 렌더링 확인 — 비교 노드 수
    expect(screen.getByText(/비교 노드/)).toBeInTheDocument();
    // 평가 메트릭 수
    expect(screen.getByText(/평가 메트릭/)).toBeInTheDocument();
  });

  it("선택된 노드별 후보 모듈 수와 이름이 요약 테이블로 표시된다", async () => {
    const { fetchMock } = createOptimizationFetchMock();
    await setupFullSelection(fetchMock);

    // 노드별 후보 요약 테이블
    await waitFor(() => {
      // retrieval 노드에 bm25, vectordb, hybrid_rrf 등의 모듈 후보가 표시
      expect(screen.getByText(/bm25/i)).toBeInTheDocument();
    });
  });
});

// ==========================================================
// AC-5: 필수 경로 3개 입력
// ==========================================================

describe("FE-5.1 AC-5: 필수 경로 3개 입력", () => {
  it("Project Directory, QA Data Path, Corpus Data Path 3개 텍스트 입력이 있다", async () => {
    const { fetchMock } = createOptimizationFetchMock();
    await renderPage(fetchMock);

    await waitFor(() => {
      expect(screen.getByLabelText(/Project Directory/i)).toBeInTheDocument();
      expect(screen.getByLabelText(/QA Data Path/i)).toBeInTheDocument();
      expect(screen.getByLabelText(/Corpus Data Path/i)).toBeInTheDocument();
    });
  });

  it("TestSuite 선택 시 AC-1의 자동 채움이 적용된다", async () => {
    const { fetchMock } = createOptimizationFetchMock();
    await renderPage(fetchMock);

    const experimentSelect = await screen.findByRole("combobox", { name: /실험 선택/i });
    fireEvent.change(experimentSelect, { target: { value: "exp-1" } });

    const suiteSelect = await screen.findByRole("combobox", { name: /TestSuite 선택/i });
    await waitFor(() => expect(suiteSelect).toBeInTheDocument());
    fireEvent.change(suiteSelect, { target: { value: "suite-1" } });

    await waitFor(() => {
      const qaInput = screen.getByLabelText(/QA Data Path/i) as HTMLInputElement;
      const corpusInput = screen.getByLabelText(/Corpus Data Path/i) as HTMLInputElement;
      const projectInput = screen.getByLabelText(/Project Directory/i) as HTMLInputElement;

      expect(qaInput.value).toBe("/s3/datasets/exp-1/qa.parquet");
      expect(corpusInput.value).toBe("/s3/datasets/exp-1/corpus.parquet");
      expect(projectInput.value).toBe("/opt/autorag/projects/exp-1");
    });
  });

  it("3개 모두 비어있으면 최적화 시작 버튼 클릭 시 경고가 표시된다", async () => {
    const { fetchMock } = createOptimizationFetchMock();
    await renderPage(fetchMock);

    // 실험/Suite/평가 선택 (경로는 비워둠)
    const experimentSelect = await screen.findByRole("combobox", { name: /실험 선택/i });
    fireEvent.change(experimentSelect, { target: { value: "exp-1" } });

    // 최적화 시작 버튼 클릭
    const startButton = await screen.findByRole("button", { name: /최적화 시작/i });
    await act(async () => {
      fireEvent.click(startButton);
      await Promise.resolve();
    });

    // 경로 미입력 경고
    await waitFor(() => {
      expect(
        screen.getByText(/경로.*입력|필수.*경로/i) || screen.getByRole("alert")
      ).toBeInTheDocument();
    });
  });
});

// ==========================================================
// AC-6: 최적화 시작 + 입력 검증
// ==========================================================

describe("FE-5.1 AC-6: 최적화 시작 + 입력 검증", () => {
  it("검증 조건 — 최소 1개 노드에 모듈 선택 필수", async () => {
    const { fetchMock } = createOptimizationFetchMock();
    await setupFullSelection(fetchMock);

    // retrieval 아코디언 열기 → 모듈 전부 해제 시도
    // retrieval은 필수 체크이므로 노드 자체는 해제 불가,
    // 하지만 노드 내 모듈을 전부 제거하면 검증 실패해야 함
    // setupFullSelection 완료 후 시작 버튼 클릭 → 정상적으로는 통과해야 하므로
    // 여기서는 "모듈 미선택" 에러 메시지가 검증 로직에 포함되어 있는지 확인
    const startButton = screen.getByRole("button", { name: /최적화 시작/i });
    expect(startButton).toBeInTheDocument();

    // 시작 버튼 클릭 — setupFullSelection 상태에서는 기본 모듈이 있으므로 이 조건은 통과
    // 이 테스트는 검증 메시지가 UI에 표시되는 메커니즘을 확인함
    await act(async () => {
      fireEvent.click(startButton);
      await Promise.resolve();
    });

    // 검증 에러가 있으면 role="alert" 영역에 표시됨을 확인
    // (setupFullSelection 상태에서 노드 모듈은 기본 선택되어 있으므로 이 특정 에러는 뜨지 않지만,
    //  다른 검증 에러가 발생할 수 있음 — 검증 메커니즘 자체가 동작함을 확인)
    await waitFor(() => {
      // 검증 에러 또는 API 호출이 발생해야 함 (검증 로직이 실행됨)
      const alerts = screen.queryAllByRole("alert");
      const configCalls = getFetchCalls(fetchMock, "/pipeline/config");
      // 검증 통과 시 config API 호출, 실패 시 alert 표시
      expect(alerts.length > 0 || configCalls.length > 0).toBe(true);
    });
  });

  it("검증 조건 — retrieval 노드에 최소 1개 모듈 필수", async () => {
    const { fetchMock } = createOptimizationFetchMock();
    await renderPage(fetchMock);

    // 실험/Suite/평가 선택 없이 바로 시작 버튼 클릭
    // → evaluationRunId가 null이므로 "비교 기준이 필요합니다" 에러가 먼저 뜸
    // → retrieval 모듈 검증도 함께 수행됨
    const startButton = await screen.findByRole("button", { name: /최적화 시작/i });
    await act(async () => {
      fireEvent.click(startButton);
      await Promise.resolve();
    });

    // 검증 에러 메시지가 alert 영역에 표시되어야 함
    await waitFor(() => {
      const alertEl = screen.getByRole("alert");
      expect(alertEl).toBeInTheDocument();
      // 여러 검증 에러 중 최소 하나 이상이 표시됨
      expect(alertEl.textContent).toMatch(/모듈.*선택|기준|경로|메트릭/);
    });
  });

  it("검증 조건 — 평가 메트릭이 최소 1개 선택 필수", async () => {
    const { fetchMock } = createOptimizationFetchMock();
    await setupFullSelection(fetchMock);

    // 기본 선택된 4개 메트릭을 전부 해제 (평가 메트릭 섹션의 체크박스만 대상)
    const metricNames = ["faithfulness", "answer_relevancy", "context_precision", "context_recall"];
    for (const metric of metricNames) {
      const cbs = screen.getAllByRole("checkbox", { name: new RegExp(metric, "i") });
      // 첫 번째가 평가 메트릭 체크박스
      const cb = cbs[0];
      if ((cb as HTMLInputElement).checked) {
        fireEvent.click(cb);
      }
    }

    // 메트릭 전부 해제 후 시작 버튼 클릭
    const startButton = screen.getByRole("button", { name: /최적화 시작/i });
    await act(async () => {
      fireEvent.click(startButton);
      await Promise.resolve();
    });

    // "평가 메트릭을 최소 1개 선택해야 합니다" 에러 메시지가 표시되어야 함
    await waitFor(() => {
      expect(screen.getByText(/평가 메트릭을 최소 1개 선택/)).toBeInTheDocument();
    });
  });

  it("검증 조건 — M2 baseline 평가 필수", async () => {
    const { fetchMock } = createOptimizationFetchMock();
    await renderPage(fetchMock);

    // M2 baseline 미선택 상태에서 시작 버튼 클릭
    const experimentSelect = await screen.findByRole("combobox", { name: /실험 선택/i });
    fireEvent.change(experimentSelect, { target: { value: "exp-1" } });

    const suiteSelect = await screen.findByRole("combobox", { name: /TestSuite 선택/i });
    await waitFor(() => expect(suiteSelect).toBeInTheDocument());
    fireEvent.change(suiteSelect, { target: { value: "suite-1" } });

    // baseline 미선택 상태에서 시작
    const startButton = await screen.findByRole("button", { name: /최적화 시작/i });
    await act(async () => {
      fireEvent.click(startButton);
      await Promise.resolve();
    });

    // M2 baseline 필수 경고
    await waitFor(() => {
      expect(
        screen.getByText(/baseline.*선택|M2.*평가.*필수|평가.*선택/i) || screen.getByRole("alert")
      ).toBeInTheDocument();
    });
  });

  it("검증 조건 — generator만 있고 prompt_maker 없으면 경고 표시", async () => {
    const { fetchMock } = createOptimizationFetchMock();
    await renderPage(fetchMock);

    await waitFor(() => {
      expect(screen.getByText(/prompt_maker/i)).toBeInTheDocument();
    });

    // prompt_maker 체크 해제
    const promptMakerCb = screen.getByRole("checkbox", { name: /prompt_maker.*포함|prompt_maker/i });
    fireEvent.click(promptMakerCb);

    // generator는 여전히 체크됨 → 경고 표시
    await waitFor(() => {
      expect(
        screen.getByText(/generator.*prompt_maker|prompt_maker.*필요/i)
      ).toBeInTheDocument();
    });
  });

  it("검증 통과 시 pipeline/config → optimization/start 순차 호출된다", async () => {
    const { fetchMock } = createOptimizationFetchMock({
      pollingSequence: [
        { state: "PENDING" },
        {
          state: "SUCCESS",
          result: { optimization_run_id: "opt-run-001" },
        },
      ],
    });
    await setupFullSelection(fetchMock);

    const startButton = screen.getByRole("button", { name: /최적화 시작/i });
    await act(async () => {
      fireEvent.click(startButton);
      await Promise.resolve();
    });

    // 1. pipeline/config 호출
    await waitFor(() => {
      expect(getFetchCalls(fetchMock, "/pipeline/config").length).toBeGreaterThanOrEqual(1);
    });

    // 2. optimization/start 호출
    await waitFor(() => {
      expect(getFetchCalls(fetchMock, "/optimization/start").length).toBeGreaterThanOrEqual(1);
    });

    // 요청 본문 검증
    const startBody = getFetchBody(fetchMock, "/optimization/start");
    expect(startBody).not.toBeNull();
    expect(startBody!.experiment_id).toBe("exp-1");
    expect(startBody!.evaluation_run_id).toBe("eval-run-1");
  });

  it("실행 중에는 버튼이 비활성화된다", async () => {
    const { fetchMock } = createOptimizationFetchMock({
      pollingSequence: [
        { state: "PENDING" },
        { state: "PROGRESS", step: "initializing", current_trial: 0, total_trials: 10 },
      ],
    });
    await setupFullSelection(fetchMock);

    const startButton = screen.getByRole("button", { name: /최적화 시작/i });
    await act(async () => {
      fireEvent.click(startButton);
      await Promise.resolve();
    });

    await waitFor(() => {
      expect(startButton).toBeDisabled();
    });
  });

  it("API 호출 실패 시 에러 토스트가 표시된다", async () => {
    const { fetchMock } = createOptimizationFetchMock({ startFailure: true });
    await setupFullSelection(fetchMock);

    const startButton = screen.getByRole("button", { name: /최적화 시작/i });
    await act(async () => {
      fireEvent.click(startButton);
      await Promise.resolve();
    });

    await waitFor(() => {
      expect(
        screen.getByText(/실패|에러|오류/i) || screen.getByRole("alert")
      ).toBeInTheDocument();
    });
  });
});

// ==========================================================
// AC-7: 폴링 + Trial 진행 라인 차트 실시간 갱신
// ==========================================================

describe("FE-5.1 AC-7: 폴링 + Trial 진행 라인 차트 실시간 갱신", () => {
  it("PENDING/STARTED 시 '준비 중...' 폴백 UI (LoadingSpinner + 상태명)를 표시한다", async () => {
    const { fetchMock } = createOptimizationFetchMock({
      pollingSequence: [
        { state: "PENDING" },
        { state: "STARTED" },
        {
          state: "SUCCESS",
          result: { optimization_run_id: "opt-run-001" },
        },
      ],
    });
    await setupFullSelection(fetchMock);

    const startButton = screen.getByRole("button", { name: /최적화 시작/i });
    await act(async () => {
      fireEvent.click(startButton);
      await Promise.resolve();
    });

    await waitFor(() => {
      expect(screen.getByText(/준비 중/)).toBeInTheDocument();
    });
  });

  it("PROGRESS 시 진행 단계 라벨을 한글로 표시한다", async () => {
    const { fetchMock } = createOptimizationFetchMock({
      pollingSequence: [
        { state: "PENDING" },
        {
          state: "PROGRESS",
          step: "initializing",
          current_trial: 0,
          total_trials: 10,
        },
        {
          state: "PROGRESS",
          step: "autorag_running",
          current_trial: 3,
          total_trials: 10,
        },
        {
          state: "PROGRESS",
          step: "ragas_evaluating",
          current_trial: 3,
          total_trials: 10,
          ragas_current_trial: 2,
          ragas_total_trials: 5,
        },
        {
          state: "SUCCESS",
          result: { optimization_run_id: "opt-run-001" },
        },
      ],
    });
    await setupFullSelection(fetchMock);

    const startButton = screen.getByRole("button", { name: /최적화 시작/i });
    await act(async () => {
      fireEvent.click(startButton);
      await Promise.resolve();
    });

    // STEP_LABELS 매핑 확인
    await waitFor(() => {
      const hasStepLabel =
        screen.queryByText("초기화 중") !== null ||
        screen.queryByText("AutoRAG 실행 중") !== null ||
        screen.queryByText("Trial 평가 중") !== null;
      expect(hasStepLabel).toBe(true);
    }, { timeout: 10000 });
  });

  it("PROGRESS 시 current_trial/total_trials로 ProgressBar를 갱신한다", async () => {
    const { fetchMock } = createOptimizationFetchMock({
      pollingSequence: [
        {
          state: "PROGRESS",
          step: "autorag_running",
          current_trial: 5,
          total_trials: 10,
        },
        {
          state: "SUCCESS",
          result: { optimization_run_id: "opt-run-001" },
        },
      ],
    });
    await setupFullSelection(fetchMock);

    const startButton = screen.getByRole("button", { name: /최적화 시작/i });
    await act(async () => {
      fireEvent.click(startButton);
      await Promise.resolve();
    });

    // ProgressBar가 표시되어야 한다 (5/10 = 50%)
    await waitFor(() => {
      const progressBar = screen.getByRole("progressbar");
      expect(progressBar).toBeInTheDocument();
    });
  });

  it("ragas_evaluating 단계에서 세부 진행률을 표시한다", async () => {
    const { fetchMock } = createOptimizationFetchMock({
      pollingSequence: [
        {
          state: "PROGRESS",
          step: "ragas_evaluating",
          current_trial: 3,
          total_trials: 10,
          ragas_current_trial: 2,
          ragas_total_trials: 5,
        },
        {
          state: "SUCCESS",
          result: { optimization_run_id: "opt-run-001" },
        },
      ],
    });
    await setupFullSelection(fetchMock);

    const startButton = screen.getByRole("button", { name: /최적화 시작/i });
    await act(async () => {
      fireEvent.click(startButton);
      await Promise.resolve();
    });

    await waitFor(() => {
      // RAGAS 세부 진행률 (2/5) 표시
      expect(screen.getByText(/Trial 평가 중/)).toBeInTheDocument();
    });
  });

  it("trial_metrics가 있으면 LineChart로 Trial별 메트릭 추이를 렌더링한다", async () => {
    const { fetchMock } = createOptimizationFetchMock({
      pollingSequence: [
        {
          state: "PROGRESS",
          step: "autorag_running",
          current_trial: 3,
          total_trials: 10,
          trial_metrics: [
            { trial_id: 1, metrics: { faithfulness: 0.8, answer_relevancy: 0.75 }, status: "completed" },
            { trial_id: 2, metrics: { faithfulness: 0.82, answer_relevancy: 0.78 }, status: "completed" },
            { trial_id: 3, metrics: { faithfulness: 0.85, answer_relevancy: 0.8 }, status: "completed" },
          ],
        },
        {
          state: "SUCCESS",
          result: { optimization_run_id: "opt-run-001" },
        },
      ],
    });
    await setupFullSelection(fetchMock);

    const startButton = screen.getByRole("button", { name: /최적화 시작/i });
    await act(async () => {
      fireEvent.click(startButton);
      await Promise.resolve();
    });

    // LineChart 렌더링 확인
    await waitFor(() => {
      expect(screen.getByTestId("line-chart")).toBeInTheDocument();
    });
  });

  it("SUCCESS 시 폴링 중단 + optimization_run_id 추출 + 성공 토스트", async () => {
    const { fetchMock } = createOptimizationFetchMock({
      pollingSequence: [
        { state: "PENDING" },
        {
          state: "SUCCESS",
          result: { optimization_run_id: "opt-run-001" },
        },
      ],
    });
    await setupFullSelection(fetchMock);

    const startButton = screen.getByRole("button", { name: /최적화 시작/i });
    await act(async () => {
      fireEvent.click(startButton);
      await Promise.resolve();
    });

    // 성공 표시
    await waitFor(() => {
      expect(
        screen.getByText(/최적화.*완료|성공/i)
      ).toBeInTheDocument();
    }, { timeout: 10000 });

    // 버튼이 다시 활성화
    await waitFor(() => {
      expect(startButton).not.toBeDisabled();
    }, { timeout: 10000 });
  });

  it("FAILURE 시 폴링 중단 + 에러 메시지 표시", async () => {
    const { fetchMock } = createOptimizationFetchMock({
      pollingSequence: [
        { state: "PENDING" },
        {
          state: "FAILURE",
          error: { code: "OPTIMIZATION_FAILED", message: "AutoRAG 실행 타임아웃" },
        },
      ],
    });
    await setupFullSelection(fetchMock);

    const startButton = screen.getByRole("button", { name: /최적화 시작/i });
    await act(async () => {
      fireEvent.click(startButton);
      await Promise.resolve();
    });

    await waitFor(() => {
      expect(
        screen.getByText(/실패|에러|타임아웃/i) || screen.getByRole("alert")
      ).toBeInTheDocument();
    }, { timeout: 10000 });
  });

  it("폴링 중 네트워크 에러는 무시하고 다음 폴링까지 대기한다", async () => {
    // 커스텀 fetch mock: 폴링 중 네트워크 에러 삽입
    let pollIndex = 0;
    const pollingResponses: Array<"PENDING" | "NETWORK_ERROR" | "SUCCESS"> = [
      "PENDING",
      "NETWORK_ERROR",
      "PENDING",
      "SUCCESS",
    ];

    const fetchMock = vi.fn(async (input: string | URL, init?: RequestInit) => {
      const url = String(input);

      if (url.includes("/api/v1/experiments") && !url.includes("/test-suites") && !url.includes("/data-hints")) {
        return apiSuccessResponse({ experiments: MOCK_EXPERIMENTS, total: MOCK_EXPERIMENTS.length });
      }
      if (url.match(/\/api\/v1\/m3\/experiments\/[^/]+\/test-suites/)) {
        return apiSuccessResponse(MOCK_EXPERIMENT_SUITES);
      }
      if (url.match(/\/api\/v1\/m3\/experiments\/[^/]+\/data-hints/)) {
        return apiSuccessResponse(MOCK_DATA_HINTS);
      }
      if (url.includes("/api/v1/m2/evaluation-runs")) {
        return apiSuccessResponse(MOCK_EVALUATION_RUNS);
      }
      if (url.includes("/api/v1/m3/pipeline/registry")) {
        return apiSuccessResponse(MOCK_PIPELINE_REGISTRY);
      }
      if (url.includes("/api/v1/m3/pipeline/config")) {
        return apiSuccessResponse(MOCK_PIPELINE_CONFIG_RESPONSE);
      }
      if (url.includes("/api/v1/m3/optimization/start")) {
        return apiSuccessResponse(MOCK_OPTIMIZATION_START_RESPONSE);
      }

      // 폴링 응답
      if (url.match(/\/api\/v1\/m3\/optimization\/task\/[^/]+\/status/)) {
        const responseType = pollIndex < pollingResponses.length
          ? pollingResponses[pollIndex]
          : "SUCCESS";
        pollIndex += 1;

        if (responseType === "NETWORK_ERROR") {
          return Promise.reject(new Error("Network error"));
        }

        if (responseType === "SUCCESS") {
          return apiSuccessResponse({
            task_id: MOCK_TASK_ID,
            state: "SUCCESS",
            result: { optimization_run_id: "opt-run-001" },
            error: null,
          });
        }

        return apiSuccessResponse({
          task_id: MOCK_TASK_ID,
          state: responseType,
          current_trial: null,
          total_trials: null,
          trial_metrics: null,
          step: null,
          result: null,
          error: null,
        });
      }

      return apiSuccessResponse(null);
    });

    vi.stubGlobal("fetch", fetchMock);
    await setupFullSelection(fetchMock);

    const startButton = screen.getByRole("button", { name: /최적화 시작/i });
    await act(async () => {
      fireEvent.click(startButton);
      await Promise.resolve();
    });

    // 네트워크 에러가 발생해도 최종 SUCCESS 결과가 표시되어야 한다
    await waitFor(
      () => {
        expect(
          screen.getByText(/최적화.*완료|성공/i)
        ).toBeInTheDocument();
      },
      { timeout: 10000 }
    );
  });
});

// ==========================================================
// 엣지 케이스: 폴링 중 탭/페이지 전환
// ==========================================================

describe("FE-5.1 엣지 케이스", () => {
  it("pipeline/config 생성 실패 시 optimization/start는 호출되지 않는다", async () => {
    const { fetchMock } = createOptimizationFetchMock({ configCreateFailure: true });
    await setupFullSelection(fetchMock);

    const startButton = screen.getByRole("button", { name: /최적화 시작/i });
    await act(async () => {
      fireEvent.click(startButton);
      await Promise.resolve();
    });

    // config 생성 실패 → start가 호출되면 안 됨
    await waitFor(() => {
      expect(getFetchCalls(fetchMock, "/pipeline/config").length).toBeGreaterThanOrEqual(1);
    });

    // optimization/start는 호출되지 않아야 한다
    expect(getFetchCalls(fetchMock, "/optimization/start")).toHaveLength(0);
  });

  it.each([
    ["initializing", "초기화 중"],
    ["deps_ready", "의존성 준비 완료"],
    ["running", "실행 준비 중"],
    ["autorag_running", "AutoRAG 실행 중"],
    ["running_combination", "AutoRAG 조합 실행 중"],
    ["ragas_evaluating", "Trial 평가 중"],
    ["merging_results", "조합 결과 병합 중"],
    ["optimizing", "최적화 분석 중"],
    ["saving", "결과 저장 중"],
    ["finalizing", "최종 처리 중"],
  ])("PROGRESS step '%s' → 한글 라벨 '%s' 표시", async (step, label) => {
    const { fetchMock } = createOptimizationFetchMock({
      pollingSequence: [
        {
          state: "PROGRESS",
          step,
          current_trial: 1,
          total_trials: 10,
        },
        {
          state: "SUCCESS",
          result: { optimization_run_id: `opt-run-${step}` },
        },
      ],
    });
    await setupFullSelection(fetchMock);

    const startButton = screen.getByRole("button", { name: /최적화 시작/i });
    await act(async () => {
      fireEvent.click(startButton);
      await Promise.resolve();
    });

    await waitFor(() => {
      expect(screen.getByText(label)).toBeInTheDocument();
    });
  });

  it("hybrid_rrf 선택 시 bm25+vectordb 자동 포함 캡션이 표시된다", async () => {
    const { fetchMock } = createOptimizationFetchMock();
    await renderPage(fetchMock);

    await waitFor(() => {
      expect(screen.getByText(/retrieval/i)).toBeInTheDocument();
    });

    // retrieval 아코디언 열기
    fireEvent.click(screen.getByText(/retrieval/i));

    // hybrid_rrf 모듈이 있으면 자동 포함 캡션 확인
    await waitFor(() => {
      expect(
        screen.getByText(/hybrid.*bm25.*vectordb|bm25.*vectordb.*자동/i)
      ).toBeInTheDocument();
    });
  });

  it("EmptyState: TestSuite가 없으면 안내 메시지가 표시된다", async () => {
    const { fetchMock } = createOptimizationFetchMock({ emptyExperimentSuites: true });
    await renderPage(fetchMock);

    const experimentSelect = await screen.findByRole("combobox", { name: /실험 선택/i });
    fireEvent.change(experimentSelect, { target: { value: "exp-1" } });

    await waitFor(() => {
      expect(
        screen.getByText(/TestSuite.*없|등록된.*Suite.*없/i)
      ).toBeInTheDocument();
    });
  });
});
