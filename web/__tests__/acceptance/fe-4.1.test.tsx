/**
 * FE-4.1: Suite 선택 + 자동 평가 탭 — ATDD 인수 테스트
 *
 * AC-1, AC-3~AC-9를 검증한다.
 * AC-2 전문가 평가 테스트는 fe-4.1-expert.test.tsx에서 별도로 검증한다.
 *
 * 자동 평가는 평가 실행 기록을 먼저 생성한 뒤,
 * 전문가 평가에서 수집한 Agent 응답을 재사용하여 단건 POST /evaluate/case를 순차 호출한다.
 */

import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import React from "react";

import { useM1Store } from "@/lib/store/m1Store";
import { useM2Store } from "@/lib/store/m2Store";
import { useToastStore } from "@/lib/hooks/useToast";
import type {
  TestSuite,
  SingleCaseEvaluationResponse,
  ExpertResult,
} from "@/lib/types/m2";
import type { TransferResultsRequest, TransferResultsResponse } from "@/lib/types/transfer";

vi.mock("recharts", () => ({
  ResponsiveContainer: ({ children }: { children: React.ReactNode }) => (
    <div data-testid="responsive-container">{children}</div>
  ),
  BarChart: ({ children }: { children: React.ReactNode }) => (
    <div data-testid="bar-chart">{children}</div>
  ),
  Bar: () => <div data-testid="bar-series" />,
  CartesianGrid: () => null,
  Tooltip: () => null,
  XAxis: () => null,
  YAxis: () => null,
}));

type Deferred<T> = {
  promise: Promise<T>;
  resolve: (value: T) => void;
  reject: (reason?: unknown) => void;
};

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

const MOCK_EXPERIMENTS = [
  {
    id: "exp-1",
    name: "실험 A",
    created_at: "2026-03-01T00:00:00Z",
    updated_at: "2026-03-01T00:00:00Z",
  },
];

const MOCK_TESTCASE_ID = "550e8400-e29b-41d4-a716-446655440000";
const MOCK_EVALUATION_RUN_ID = "550e8400-e29b-41d4-a716-446655440001";
const MOCK_TESTCASE_ID_2 = "550e8400-e29b-41d4-a716-446655440002";

const MOCK_SUITES: TestSuite[] = [
  {
    id: "suite-1",
    name: "TestSuite A",
    total_cases: 12,
    created_at: "2026-03-15T00:00:00Z",
    system_prompt: "You are a helpful evaluator.",
    source_document_path: "/s3/docs/a.md",
  },
  {
    id: "suite-2",
    name: "TestSuite B",
    total_cases: 6,
    created_at: "2026-03-16T00:00:00Z",
    system_prompt: null,
    source_document_path: null,
  },
];

const MOCK_METRICS = [
  {
    name: "context_precision",
    display_name: "Context Precision",
    category: "retrieval",
    source: "ragas",
    description: "검색된 컨텍스트의 정밀도",
  },
  {
    name: "answer_relevancy",
    display_name: "Answer Relevancy",
    category: "generation",
    source: "ragas",
    description: "응답의 관련성",
  },
  {
    name: "security_redteam",
    display_name: "RED Team Security",
    category: "security",
    source: "promptfoo",
    description: "보안 테스트",
  },
];

/** 전문가 평가에서 수집된 Agent 응답 mock */
const MOCK_EXPERT_RESULTS: ExpertResult[] = [
  {
    testcase_id: MOCK_TESTCASE_ID,
    query: "AI란 무엇인가?",
    expected_response: "기대 답변 A",
    actual_response: "답변 A",
    verdict: "pass",
  },
];

/** 단건 evaluate/case API 응답 mock */
const MOCK_SINGLE_CASE_RESPONSE: SingleCaseEvaluationResponse = {
  case_index: 0,
  testcase_id: MOCK_TESTCASE_ID,
  query: "AI란 무엇인가?",
  actual_response: "답변 A",
  expected_response: "기대 답변 A",
  metrics: {
    context_precision: 0.92,
    answer_relevancy: 0.88,
  },
  pass_status: true,
  system_time_ms: 1600,
  agent_time_ms: 0,
  llm_time_ms: 920,
};

const MOCK_SINGLE_CASE_RESPONSE_2: SingleCaseEvaluationResponse = {
  case_index: 1,
  testcase_id: MOCK_TESTCASE_ID_2,
  query: "LLM은 무엇인가?",
  actual_response: "답변 B",
  expected_response: "기대 답변 B",
  metrics: {
    context_precision: 0.83,
    answer_relevancy: 0.9,
  },
  pass_status: true,
  system_time_ms: 1500,
  agent_time_ms: 0,
  llm_time_ms: 880,
};

const MOCK_TRANSFER_RESPONSE: TransferResultsResponse = {
  evaluation_run_id: MOCK_EVALUATION_RUN_ID,
  artifact_path: `/s3/results/${MOCK_EVALUATION_RUN_ID}.json`,
  total_results: 1,
  total_passed: 1,
  total_failed: 0,
};

const MOCK_COMPLETED_EVALUATION_RUN = {
  id: MOCK_EVALUATION_RUN_ID,
  experiment_id: "exp-1",
  suite_id: "suite-1",
  agent_endpoint: "http://test-agent:8100/chat",
  status: "completed",
  aggregate_metrics: {
    context_precision: 0.92,
    answer_relevancy: 0.88,
  },
  total_cases: 1,
  passed_cases: 1,
  security_findings_count: 0,
  artifact_path: null,
  started_at: "2026-03-17T00:00:00Z",
  completed_at: "2026-03-17T00:01:00Z",
  created_at: "2026-03-17T00:00:00Z",
};

function createDeferred<T>(): Deferred<T> {
  let resolve!: (value: T) => void;
  let reject!: (reason?: unknown) => void;
  const promise = new Promise<T>((res, rej) => {
    resolve = res;
    reject = rej;
  });
  return { promise, resolve, reject };
}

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
  const Page = (await importModule<{ default: React.ComponentType }>("@/app/test-evaluation/page"))
    .default;
  const Wrapper = createQueryWrapper();

  return render(
    <Wrapper>
      <Page />
    </Wrapper>
  );
}

function createPageFetchMock(options?: {
  suiteFailureOnce?: boolean;
  metricFailureOnce?: boolean;
  emptySuites?: boolean;
}) {
  let suiteCalls = 0;
  let metricCalls = 0;
  const configureBodies: Array<Record<string, unknown>> = [];

  const fetchMock = vi.fn(async (input: string | URL, init?: RequestInit) => {
    const url = String(input);

    if (url.includes("/api/v1/experiments")) {
      return apiSuccessResponse({ experiments: MOCK_EXPERIMENTS, total: MOCK_EXPERIMENTS.length });
    }

    if (url.includes("/api/v1/m2/suites")) {
      suiteCalls += 1;
      if (options?.suiteFailureOnce && suiteCalls === 1) {
        return apiErrorResponse("LOAD_FAILED", "TestSuite 목록 조회 실패");
      }
      if (options?.emptySuites) {
        return apiSuccessResponse([]);
      }
      return apiSuccessResponse(MOCK_SUITES);
    }

    if (url.includes("/api/v1/m2/metrics")) {
      metricCalls += 1;
      if (options?.metricFailureOnce && metricCalls === 1) {
        return apiErrorResponse("LOAD_FAILED", "메트릭 목록 조회 실패");
      }
      return apiSuccessResponse(MOCK_METRICS);
    }

    if (url.includes("/configure")) {
      configureBodies.push(JSON.parse(String(init?.body ?? "{}")) as Record<string, unknown>);
      return apiSuccessResponse({ configured: true });
    }

    return apiSuccessResponse(null);
  });

  return { fetchMock, configureBodies };
}

function mockDownloadApis() {
  const originalCreateObjectURL = URL.createObjectURL;
  const originalRevokeObjectURL = URL.revokeObjectURL;
  const createObjectURL = vi.fn(() => "blob:mock");
  const revokeObjectURL = vi.fn();

  Object.defineProperty(URL, "createObjectURL", {
    configurable: true,
    writable: true,
    value: createObjectURL,
  });
  Object.defineProperty(URL, "revokeObjectURL", {
    configurable: true,
    writable: true,
    value: revokeObjectURL,
  });

  const clickSpy = vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(() => {});

  return {
    createObjectURL,
    revokeObjectURL,
    clickSpy,
    restore: () => {
      Object.defineProperty(URL, "createObjectURL", {
        configurable: true,
        writable: true,
        value: originalCreateObjectURL,
      });
      Object.defineProperty(URL, "revokeObjectURL", {
        configurable: true,
        writable: true,
        value: originalRevokeObjectURL,
      });
      clickSpy.mockRestore();
    },
  };
}

function getFetchCalls(fetchMock: FetchMock, fragment: string): Array<[string, RequestInit?]> {
  return fetchMock.mock.calls.filter(([url]: [string]) => String(url).includes(fragment)) as Array<
    [string, RequestInit?]
  >;
}

/**
 * 자동 평가 실행 → 단건 evaluate/case 호출 → 결과 렌더링까지 공통 셋업.
 * 전문가 평가 결과(expertResults)를 미리 m2Store에 세팅한다.
 */
function createAutoEvalFetchMock() {
  const evaluationRunRequestBodies: Array<Record<string, unknown>> = [];
  const completeRequestBodies: Array<Record<string, unknown>> = [];
  const completeDeferred = createDeferred<ReturnType<typeof apiSuccessResponse<Record<string, unknown>>>>();
  const transferDeferred = createDeferred<TransferResultsResponse>();
  const transferRequestBodies: TransferResultsRequest[] = [];
  const evaluateCaseCalls: Array<Record<string, unknown>> = [];

  const fetchMock = vi.fn(async (input: string | URL, init?: RequestInit) => {
    const url = String(input);

    if (url.includes("/api/v1/experiments")) {
      return apiSuccessResponse({ experiments: MOCK_EXPERIMENTS, total: MOCK_EXPERIMENTS.length });
    }

    if (url.includes("/api/v1/m2/suites")) {
      return apiSuccessResponse(MOCK_SUITES);
    }

    if (url.includes("/api/v1/m2/metrics")) {
      return apiSuccessResponse(MOCK_METRICS);
    }

    if (url.includes("/configure")) {
      return apiSuccessResponse({ configured: true });
    }

    if (url.includes("/api/v1/m2/evaluation-runs")) {
      if (url.includes("/complete")) {
        const body = JSON.parse(String(init?.body ?? "{}")) as Record<string, unknown>;
        completeRequestBodies.push(body);
        return completeDeferred.promise.then((data) => data);
      }
      const body = JSON.parse(String(init?.body ?? "{}")) as Record<string, unknown>;
      evaluationRunRequestBodies.push(body);
      return apiSuccessResponse({
        id: MOCK_EVALUATION_RUN_ID,
        experiment_id: "exp-1",
        suite_id: "suite-1",
        agent_endpoint: String(body.agent_endpoint ?? "http://test-agent:8100/chat"),
        status: "pending",
        aggregate_metrics: null,
        total_cases: 0,
        passed_cases: 0,
        security_findings_count: 0,
        artifact_path: null,
        created_at: "2026-03-17T00:00:00Z",
      });
    }

    if (url.includes("/api/v1/m2/evaluate/case")) {
      const body = JSON.parse(String(init?.body ?? "{}")) as Record<string, unknown>;
      evaluateCaseCalls.push(body);
      return apiSuccessResponse(MOCK_SINGLE_CASE_RESPONSE);
    }

    if (url.includes("/api/v1/transfer/results")) {
      const body = JSON.parse(String(init?.body ?? "{}")) as TransferResultsRequest;
      transferRequestBodies.push(body);
      return transferDeferred.promise.then((data) => apiSuccessResponse(data));
    }

    return apiSuccessResponse(null);
  });

  return {
    fetchMock,
    evaluationRunRequestBodies,
    completeRequestBodies,
    completeDeferred,
    transferDeferred,
    transferRequestBodies,
    evaluateCaseCalls,
  };
}

function createSequentialFailureAutoEvalFetchMock() {
  const evaluationRunRequestBodies: Array<Record<string, unknown>> = [];
  const completeRequestBodies: Array<Record<string, unknown>> = [];
  const completeDeferred = createDeferred<ReturnType<typeof apiSuccessResponse<Record<string, unknown>>>>();
  const transferDeferred = createDeferred<TransferResultsResponse>();
  const transferRequestBodies: TransferResultsRequest[] = [];
  const evaluateCaseCalls: Array<Record<string, unknown>> = [];
  const firstCaseDeferred = createDeferred<ApiResponse<unknown>>();
  const secondCaseDeferred = createDeferred<ApiResponse<unknown>>();
  let evaluateCaseCount = 0;

  const fetchMock = vi.fn(async (input: string | URL, init?: RequestInit) => {
    const url = String(input);

    if (url.includes("/api/v1/experiments")) {
      return apiSuccessResponse({ experiments: MOCK_EXPERIMENTS, total: MOCK_EXPERIMENTS.length });
    }

    if (url.includes("/api/v1/m2/suites")) {
      return apiSuccessResponse(MOCK_SUITES);
    }

    if (url.includes("/api/v1/m2/metrics")) {
      return apiSuccessResponse(MOCK_METRICS);
    }

    if (url.includes("/configure")) {
      return apiSuccessResponse({ configured: true });
    }

    if (url.includes("/api/v1/m2/evaluation-runs")) {
      if (url.includes("/complete")) {
        const body = JSON.parse(String(init?.body ?? "{}")) as Record<string, unknown>;
        completeRequestBodies.push(body);
        return completeDeferred.promise.then((data) => data);
      }
      const body = JSON.parse(String(init?.body ?? "{}")) as Record<string, unknown>;
      evaluationRunRequestBodies.push(body);
      return apiSuccessResponse({
        id: MOCK_EVALUATION_RUN_ID,
        experiment_id: "exp-1",
        suite_id: "suite-1",
        agent_endpoint: String(body.agent_endpoint ?? "http://test-agent:8100/chat"),
        status: "pending",
        aggregate_metrics: null,
        total_cases: 0,
        passed_cases: 0,
        security_findings_count: 0,
        artifact_path: null,
        created_at: "2026-03-17T00:00:00Z",
      });
    }

    if (url.includes("/api/v1/m2/evaluate/case")) {
      const body = JSON.parse(String(init?.body ?? "{}")) as Record<string, unknown>;
      evaluateCaseCalls.push(body);
      evaluateCaseCount += 1;
      if (evaluateCaseCount === 1) {
        return firstCaseDeferred.promise;
      }
      return secondCaseDeferred.promise;
    }

    if (url.includes("/api/v1/transfer/results")) {
      const body = JSON.parse(String(init?.body ?? "{}")) as TransferResultsRequest;
      transferRequestBodies.push(body);
      return transferDeferred.promise.then((data) => apiSuccessResponse(data));
    }

    return apiSuccessResponse(null);
  });

  return {
    fetchMock,
    evaluationRunRequestBodies,
    completeRequestBodies,
    completeDeferred,
    transferDeferred,
    transferRequestBodies,
    evaluateCaseCalls,
    firstCaseDeferred,
    secondCaseDeferred,
  };
}

/**
 * 자동 평가를 실행하고 결과 렌더링까지 진행하는 공통 헬퍼.
 * 전문가 평가 결과를 미리 store에 세팅한 뒤 자동 평가를 실행한다.
 */
async function runEvalToCompletion(mocks: ReturnType<typeof createAutoEvalFetchMock>) {
  const { fetchMock } = mocks;

  await renderPage(fetchMock);

  const experimentSelect = await screen.findByRole("combobox", { name: "실험 선택" });
  const suiteSelect = await screen.findByRole("combobox", { name: "TestSuite 선택" });

  fireEvent.change(experimentSelect, { target: { value: "exp-1" } });
  fireEvent.change(suiteSelect, { target: { value: "suite-1" } });

  // Suite 선택 후에 전문가 평가 결과를 세팅
  await act(async () => {
    useM2Store.getState().setExpertResults(MOCK_EXPERT_RESULTS);
    useM2Store.getState().setExpertCollectionStatus("done");
  });

  // 자동 평가 탭으로 전환
  const autoTab = await screen.findByRole("tab", { name: /자동 평가/i });
  fireEvent.click(autoTab);

  // 메트릭이 기본 체크 상태이므로 별도 클릭 불필요
  const runButton = screen.getByRole("button", { name: "자동 평가 실행" });

  await waitFor(() => {
    expect(runButton).not.toBeDisabled();
  });

  await act(async () => {
    fireEvent.click(runButton);
    await Promise.resolve();
  });

  // 단건 evaluate/case 호출 완료 후 결과 렌더링 대기
  await waitFor(() => {
    expect(mocks.evaluateCaseCalls).toHaveLength(1);
  });
  await waitFor(() => {
    expect(useM2Store.getState().currentRunId).toBe(MOCK_EVALUATION_RUN_ID);
  });
  await waitFor(() => {
    expect(mocks.completeRequestBodies).toHaveLength(1);
  });

  await act(async () => {
    mocks.completeDeferred.resolve(apiSuccessResponse(MOCK_COMPLETED_EVALUATION_RUN));
    await Promise.resolve();
  });

  await waitFor(() => {
    expect(screen.getAllByText("1600ms").length).toBeGreaterThanOrEqual(1);
  });
}

beforeEach(() => {
  vi.restoreAllMocks();
  vi.useRealTimers();
  vi.unstubAllGlobals();
  useToastStore.setState({ toasts: [] });
  useM1Store.setState({
    selectedExperimentId: null,
    suiteName: "",
    testCases: [],
    generationMetrics: null,
    uploadedFiles: [],
    benchmarkResult: null,
  });
  useM2Store.getState().resetAll();
});

afterEach(() => {
  vi.useRealTimers();
});

describe("FE-4.1 acceptance", () => {
  it("TestSuite 로딩 실패 시 재시도 후 목록이 복구된다", async () => {
    const { fetchMock } = createPageFetchMock({ suiteFailureOnce: true });
    await renderPage(fetchMock);

    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent("TestSuite 목록 조회 실패");

    fireEvent.click(screen.getByRole("button", { name: "재시도" }));

    await screen.findByRole("combobox", { name: "TestSuite 선택" });
    expect(getFetchCalls(fetchMock, "/api/v1/m2/suites")).toHaveLength(2);
  });

  it("Suite 목록이 빈 배열이면 EmptyState가 표시된다", async () => {
    const { fetchMock } = createPageFetchMock({ emptySuites: true });
    await renderPage(fetchMock);

    const emptyState = await screen.findByText(/등록된 TestSuite가 없습니다|TestSuite.*없/i);
    expect(emptyState).toBeDefined();

    // 드롭다운이 표시되지 않아야 한다
    expect(screen.queryByRole("combobox", { name: "TestSuite 선택" })).toBeNull();
  });

  it("실험·suite·visible metric을 실제로 선택해야 실행 버튼이 활성화되고, suite 변경 시 선택이 초기화된다", async () => {
    const { fetchMock, configureBodies } = createPageFetchMock();
    await renderPage(fetchMock);

    const experimentSelect = await screen.findByRole("combobox", { name: "실험 선택" });
    const suiteSelect = await screen.findByRole("combobox", { name: "TestSuite 선택" });
    const runButton = screen.getByRole("button", { name: "자동 평가 실행" });

    expect(runButton).toBeDisabled();

    fireEvent.change(experimentSelect, { target: { value: "exp-1" } });
    fireEvent.change(suiteSelect, { target: { value: "suite-1" } });

    await waitFor(() => {
      expect(getFetchCalls(fetchMock, "/configure")).toHaveLength(1);
    });
    expect(configureBodies[0]).toEqual({
      system_prompt: "You are a helpful evaluator.",
      s3_document_paths: ["/s3/docs/a.md"],
    });

    const retrievalCheckbox = await screen.findByRole("checkbox", { name: "Context Precision" });
    const generationCheckbox = screen.getByRole("checkbox", { name: "Answer Relevancy" });

    expect(screen.getByRole("heading", { name: "Retrieval" })).toBeDefined();
    expect(screen.getByRole("heading", { name: "Generation" })).toBeDefined();
    expect(screen.queryByRole("checkbox", { name: /RED Team Security/i })).toBeNull();

    // visible 메트릭이 기본 체크되므로 버튼이 바로 활성화
    await waitFor(() => {
      expect(retrievalCheckbox).toBeChecked();
      expect(generationCheckbox).toBeChecked();
    });
    expect(runButton).not.toBeDisabled();

    // 전부 해제하면 비활성화
    fireEvent.click(retrievalCheckbox);
    fireEvent.click(generationCheckbox);
    expect(runButton).toBeDisabled();

    // 다시 선택하면 활성화
    fireEvent.click(retrievalCheckbox);
    expect(runButton).not.toBeDisabled();

    // suite 변경 시 선택 초기화 후 다시 기본 체크
    fireEvent.change(suiteSelect, { target: { value: "suite-2" } });

    await waitFor(() => {
      expect(retrievalCheckbox).toBeChecked();
      expect(generationCheckbox).toBeChecked();
    });
  });

  describe("자동 평가 실행 → 단건 evaluate/case → 결과", () => {
    it("전문가 평가 미완료 시 경고 toast가 표시된다", async () => {
      const { fetchMock } = createPageFetchMock();
      await renderPage(fetchMock);

      const experimentSelect = await screen.findByRole("combobox", { name: "실험 선택" });
      const suiteSelect = await screen.findByRole("combobox", { name: "TestSuite 선택" });

      fireEvent.change(experimentSelect, { target: { value: "exp-1" } });
      fireEvent.change(suiteSelect, { target: { value: "suite-1" } });

      // 자동 평가 탭으로 전환
      const autoTab = await screen.findByRole("tab", { name: /자동 평가/i });
      fireEvent.click(autoTab);

      // 메트릭이 기본 체크 상태이므로 별도 클릭 불필요
      const runButton = await screen.findByRole("button", { name: "자동 평가 실행" });

      await waitFor(() => {
        expect(runButton).not.toBeDisabled();
      });

      await act(async () => {
        fireEvent.click(runButton);
        await Promise.resolve();
      });

      // 전문가 평가 미완료 경고
      await waitFor(() => {
        const toasts = useToastStore.getState().toasts;
        expect(toasts.some((t) => t.message.includes("Agent 응답 수집을 먼저 실행해주세요"))).toBe(
          true
        );
      });
    });

    it("실행 후 expertResults의 actual_response를 재사용하여 evaluate/case를 호출하고 결과가 정상 렌더링된다", async () => {
      const mocks = createAutoEvalFetchMock();
      const { fetchMock, evaluateCaseCalls, completeDeferred, completeRequestBodies } = mocks;

      await renderPage(fetchMock);

      const experimentSelect = await screen.findByRole("combobox", { name: "실험 선택" });
      const suiteSelect = await screen.findByRole("combobox", { name: "TestSuite 선택" });

      fireEvent.change(experimentSelect, { target: { value: "exp-1" } });
      fireEvent.change(suiteSelect, { target: { value: "suite-1" } });

      // Suite 선택 후에 전문가 평가 결과를 세팅 (Suite 변경이 expertResults를 초기화하므로)
      await act(async () => {
        useM2Store.getState().setExpertResults(MOCK_EXPERT_RESULTS);
        useM2Store.getState().setExpertCollectionStatus("done");
      });

      // 자동 평가 탭으로 전환
      const autoTab = await screen.findByRole("tab", { name: /자동 평가/i });
      fireEvent.click(autoTab);

      // 메트릭이 기본 체크 상태이므로 별도 클릭 불필요
      const runButton = screen.getByRole("button", { name: "자동 평가 실행" });

      await waitFor(() => {
        expect(runButton).not.toBeDisabled();
      });

      await act(async () => {
        fireEvent.click(runButton);
        await Promise.resolve();
      });

      // evaluate/case가 expertResults 개수만큼 호출됨
      await waitFor(() => {
        expect(evaluateCaseCalls).toHaveLength(1);
      });

      // 요청 payload 검증: actual_response가 전문가 평가에서 수집한 응답과 동일
      expect(evaluateCaseCalls[0]).toEqual({
        suite_id: "suite-1",
        case_index: 0,
        metric_names: ["context_precision", "answer_relevancy"],
        agent_url: "http://test-agent:8100/chat",
        actual_response: "답변 A",
      });
      expect(mocks.evaluationRunRequestBodies).toHaveLength(1);
      expect(mocks.evaluationRunRequestBodies[0]).toEqual({
        experiment_id: "exp-1",
        suite_id: "suite-1",
        agent_endpoint: "http://test-agent:8100/chat",
      });
      expect(completeRequestBodies).toHaveLength(1);
      expect(completeRequestBodies[0]).toEqual({
        aggregate_metrics: {
          context_precision: 0.92,
          answer_relevancy: 0.88,
        },
        total_cases: 1,
        passed_cases: 1,
      });

      await act(async () => {
        completeDeferred.resolve(apiSuccessResponse(MOCK_COMPLETED_EVALUATION_RUN));
        await Promise.resolve();
      });

      // 결과 렌더링 확인
      await waitFor(() => {
        expect(screen.getAllByText("1600ms").length).toBeGreaterThanOrEqual(1);
      });

      expect(screen.getByText("총 평가 케이스")).toBeDefined();
      expect(screen.getByText("시스템 처리 시간")).toBeDefined();
      expect(screen.getByText("1600ms")).toBeDefined();
      expect(screen.getByText("LLM 평가 시간")).toBeDefined();
      expect(screen.getByText("건당 LLM 평가 시간 (평균)")).toBeDefined();
      // LLM 평가 시간은 performance.now() 기반 실제 경과 시간이므로 라벨 존재만 확인
      expect(screen.getByTestId("bar-chart")).toBeDefined();
      expect(screen.getByRole("columnheader", { name: "테스트케이스 ID" })).toBeDefined();
      expect(screen.getByRole("columnheader", { name: "실제 응답" })).toBeDefined();
      expect(screen.getByRole("columnheader", { name: "기대 응답" })).toBeDefined();
      expect(screen.getByRole("columnheader", { name: "자동 판정" })).toBeDefined();
      expect(screen.getByRole("cell", { name: MOCK_TESTCASE_ID.slice(0, 8) })).toBeDefined();
      expect(screen.getByRole("cell", { name: "기대 답변 A" })).toBeDefined();
      expect(screen.getByRole("cell", { name: "0.920" })).toBeDefined();
      expect(screen.getByRole("cell", { name: "0.880" })).toBeDefined();
      expect(screen.getAllByRole("cell", { name: "PASS" }).length).toBeGreaterThanOrEqual(1);

      // 결과 존재 시 버튼 활성화
      expect(screen.getByRole("button", { name: "CSV 다운로드" })).not.toBeDisabled();
      expect(screen.getByRole("button", { name: "JSON 다운로드" })).not.toBeDisabled();
      expect(screen.getByRole("button", { name: "M3로 전달" })).not.toBeDisabled();
    });

    it("평가 완료 반영이 끝나기 전에는 M3로 전달이 비활성화된다", async () => {
      const mocks = createAutoEvalFetchMock();
      const { fetchMock, completeDeferred } = mocks;

      await renderPage(fetchMock);

      const experimentSelect = await screen.findByRole("combobox", { name: "실험 선택" });
      const suiteSelect = await screen.findByRole("combobox", { name: "TestSuite 선택" });

      fireEvent.change(experimentSelect, { target: { value: "exp-1" } });
      fireEvent.change(suiteSelect, { target: { value: "suite-1" } });

      await act(async () => {
        useM2Store.getState().setExpertResults(MOCK_EXPERT_RESULTS);
        useM2Store.getState().setExpertCollectionStatus("done");
      });

      const autoTab = await screen.findByRole("tab", { name: /자동 평가/i });
      fireEvent.click(autoTab);

      const runButton = screen.getByRole("button", { name: "자동 평가 실행" });

      await waitFor(() => {
        expect(runButton).not.toBeDisabled();
      });

      await act(async () => {
        fireEvent.click(runButton);
        await Promise.resolve();
      });

      await waitFor(() => {
        expect(mocks.completeRequestBodies).toHaveLength(1);
      });

      expect(screen.getByRole("button", { name: "M3로 전달" })).toBeDisabled();
      expect(
        screen.getByText("자동 평가 결과를 서버에 반영하는 중입니다. 완료되기 전에는 M3로 전달할 수 없습니다.")
      ).toBeDefined();

      await act(async () => {
        completeDeferred.resolve(apiSuccessResponse(MOCK_COMPLETED_EVALUATION_RUN));
        await Promise.resolve();
      });

      await waitFor(() => {
        expect(screen.getByRole("button", { name: "M3로 전달" })).not.toBeDisabled();
      });
    });

    it("부분 실패가 있어도 순차 실행이 끝까지 이어지고 실패 케이스와 응답이 보존된다", async () => {
      const mocks = createSequentialFailureAutoEvalFetchMock();
      const { fetchMock, evaluateCaseCalls, firstCaseDeferred, secondCaseDeferred, completeDeferred } = mocks;

      await renderPage(fetchMock);

      const experimentSelect = await screen.findByRole("combobox", { name: "실험 선택" });
      const suiteSelect = await screen.findByRole("combobox", { name: "TestSuite 선택" });

      fireEvent.change(experimentSelect, { target: { value: "exp-1" } });
      fireEvent.change(suiteSelect, { target: { value: "suite-1" } });

      const expertResults: ExpertResult[] = [
        {
          testcase_id: MOCK_TESTCASE_ID,
          query: "실패 케이스 질문",
          expected_response: "기대 답변 A",
          actual_response: "보존될 응답 A",
          verdict: "pass",
        },
        {
          testcase_id: MOCK_TESTCASE_ID_2,
          query: "다음 케이스 질문",
          expected_response: "기대 답변 B",
          actual_response: "정상 응답 B",
          verdict: "pass",
        },
      ];

      await act(async () => {
        useM2Store.getState().setExpertResults(expertResults);
        useM2Store.getState().setExpertCollectionStatus("done");
      });

      const autoTab = await screen.findByRole("tab", { name: /자동 평가/i });
      fireEvent.click(autoTab);

      const runButton = screen.getByRole("button", { name: "자동 평가 실행" });

      await waitFor(() => {
        expect(runButton).not.toBeDisabled();
      });

      await act(async () => {
        fireEvent.click(runButton);
        await Promise.resolve();
      });

      await waitFor(() => {
        expect(evaluateCaseCalls).toHaveLength(1);
      });
      expect(evaluateCaseCalls[0]).toEqual({
        suite_id: "suite-1",
        case_index: 0,
        metric_names: ["context_precision", "answer_relevancy"],
        agent_url: "http://test-agent:8100/chat",
        actual_response: "보존될 응답 A",
      });

      await act(async () => {
        firstCaseDeferred.resolve(await apiErrorResponse("API_CONNECTION_ERROR", "연결 실패"));
        await Promise.resolve();
      });

      await waitFor(() => {
        expect(evaluateCaseCalls).toHaveLength(2);
      });
      expect(evaluateCaseCalls[1]).toEqual({
        suite_id: "suite-1",
        case_index: 1,
        metric_names: ["context_precision", "answer_relevancy"],
        agent_url: "http://test-agent:8100/chat",
        actual_response: "정상 응답 B",
      });

      expect(screen.getByText("자동 평가 진행 중... (1/2)")).toBeDefined();

      await act(async () => {
        secondCaseDeferred.resolve(await apiSuccessResponse(MOCK_SINGLE_CASE_RESPONSE_2));
        await Promise.resolve();
      });

      await waitFor(() => {
        expect(screen.getByText("자동 평가가 완료되었습니다. 실패한 케이스: 1번")).toBeDefined();
      });
      expect(screen.getByText("실패한 케이스는 응답을 보존한 채 평가 실패로 표시했습니다.")).toBeDefined();
      expect(screen.getByText("보존될 응답 A")).toBeDefined();
      expect(screen.getByText("답변 B")).toBeDefined();
      await waitFor(() => {
        expect(mocks.completeRequestBodies).toHaveLength(1);
      });

      await act(async () => {
        completeDeferred.resolve(apiSuccessResponse(MOCK_COMPLETED_EVALUATION_RUN));
        await Promise.resolve();
      });

      expect(screen.queryByText(/자동 평가 진행 중/)).toBeNull();
      expect(screen.getByRole("button", { name: "CSV 다운로드" })).not.toBeDisabled();
      expect(screen.getByRole("button", { name: "M3로 전달" })).not.toBeDisabled();
    });

    it("평가 완료 반영 실패 시 전달 버튼이 막히고 사유 메시지가 표시된다", async () => {
      const mocks = createAutoEvalFetchMock();
      const { fetchMock, completeDeferred } = mocks;

      await renderPage(fetchMock);

      const experimentSelect = await screen.findByRole("combobox", { name: "실험 선택" });
      const suiteSelect = await screen.findByRole("combobox", { name: "TestSuite 선택" });

      fireEvent.change(experimentSelect, { target: { value: "exp-1" } });
      fireEvent.change(suiteSelect, { target: { value: "suite-1" } });

      await act(async () => {
        useM2Store.getState().setExpertResults(MOCK_EXPERT_RESULTS);
        useM2Store.getState().setExpertCollectionStatus("done");
      });

      const autoTab = await screen.findByRole("tab", { name: /자동 평가/i });
      fireEvent.click(autoTab);

      const runButton = screen.getByRole("button", { name: "자동 평가 실행" });

      await waitFor(() => {
        expect(runButton).not.toBeDisabled();
      });

      await act(async () => {
        fireEvent.click(runButton);
        await Promise.resolve();
      });

      await waitFor(() => {
        expect(mocks.completeRequestBodies).toHaveLength(1);
      });

      await act(async () => {
        completeDeferred.reject(new Error("서버 반영 실패"));
        await Promise.resolve();
      });

      await waitFor(() => {
        expect(
          screen.getByText(/평가 결과는 화면에 표시되지만 전달용 완료 상태 저장에 실패했습니다/)
        ).toBeDefined();
      });
      expect(screen.getByRole("button", { name: "M3로 전달" })).toBeDisabled();
    });

    it("결과 존재 시 CSV/JSON 다운로드가 클라이언트 직렬화로 동작한다", async () => {
      const mocks = createAutoEvalFetchMock();
      const downloadMocks = mockDownloadApis();

      try {
        await runEvalToCompletion(mocks);

        const csvButton = screen.getByRole("button", { name: "CSV 다운로드" });
        const jsonButton = screen.getByRole("button", { name: "JSON 다운로드" });

        fireEvent.click(csvButton);
        fireEvent.click(jsonButton);

        expect(downloadMocks.createObjectURL).toHaveBeenCalledTimes(2);
        expect(downloadMocks.clickSpy).toHaveBeenCalledTimes(2);
        expect(downloadMocks.revokeObjectURL).toHaveBeenCalledTimes(2);

        const [csvBlob, jsonBlob] = downloadMocks.createObjectURL.mock.calls.map(
          ([blob]: [Blob]) => blob
        );
        await expect(csvBlob.text()).resolves.toBe(
          `\uFEFFtestcase_id,query,actual_output,expected_output,context_precision,answer_relevancy,pass_status,expert_verdict,match\n${MOCK_TESTCASE_ID},"AI란 무엇인가?","답변 A","기대 답변 A",0.92,0.88,PASS,PASS,O`
        );
        await expect(jsonBlob.text()).resolves.toContain('"total_cases": 1');
      } finally {
        downloadMocks.restore();
      }
    });

    it("결과 존재 시 M3 전달이 올바른 payload로 요청된다", async () => {
      const mocks = createAutoEvalFetchMock();

      await runEvalToCompletion(mocks);

      const transferButton = screen.getByRole("button", { name: "M3로 전달" });

      await act(async () => {
        fireEvent.click(transferButton);
        await Promise.resolve();
      });

      expect(getFetchCalls(mocks.fetchMock, "/api/v1/transfer/results")).toHaveLength(1);
      expect(mocks.transferRequestBodies[0]).toEqual({
        evaluation_run_id: MOCK_EVALUATION_RUN_ID,
        results: [
          {
            testcase_id: MOCK_TESTCASE_ID,
            actual_output: "답변 A",
            metrics: {
              context_precision: 0.92,
              answer_relevancy: 0.88,
            },
            pass_status: true,
            latency_ms: 0,
          },
        ],
        aggregate_metrics: {
          context_precision: 0.92,
          answer_relevancy: 0.88,
        },
      });

      await act(async () => {
        mocks.transferDeferred.resolve(MOCK_TRANSFER_RESPONSE);
        await Promise.resolve();
      });

      expect(useM2Store.getState().transferResult?.artifact_path).toBe(
        `/s3/results/${MOCK_EVALUATION_RUN_ID}.json`
      );
    });
  });
});
