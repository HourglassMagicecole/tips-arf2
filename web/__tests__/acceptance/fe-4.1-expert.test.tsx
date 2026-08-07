/**
 * FE-4.1: AC-2 전문가 평가 — ATDD 인수 테스트
 *
 * AC-2 전문가 평가(ExpertEvalTab) 테스트를 별도 파일로 분리한다.
 * AC-1, AC-3~AC-9는 fe-4.1.test.tsx에서 검증한다.
 */

import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import React from "react";

import { useM1Store } from "@/lib/store/m1Store";
import { useM2Store } from "@/lib/store/m2Store";
import { useToastStore } from "@/lib/hooks/useToast";
import type { TestSuite } from "@/lib/types/m2";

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

const MOCK_TEST_CASES = [
  {
    id: MOCK_TESTCASE_ID,
    query: "AI란 무엇인가?",
    expected_answer: "인공지능은 인간의 학습 능력을 컴퓨터로 구현한 기술입니다.",
  },
  {
    id: "tc-2",
    query: "머신러닝과 딥러닝의 차이는?",
    expected_answer: "딥러닝은 머신러닝의 하위 분야로, 신경망을 사용합니다.",
  },
  {
    id: "tc-3",
    query: "RAG란?",
    expected_answer: "Retrieval-Augmented Generation의 약자로, 검색 기반 생성 기법입니다.",
  },
];

const MOCK_AGENT_RESPONSES = [
  { answer: "AI는 인간의 지능을 모방하는 기술입니다." },
  { answer: "딥러닝은 심층 신경망 기반의 머신러닝 기법입니다." },
  { answer: "RAG는 외부 지식을 검색해 LLM 응답을 보강하는 방법입니다." },
];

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

function createExpertEvalFetchMock(options?: {
  agentFailIndex?: number;
  emptyCases?: boolean;
}) {
  let chatCallIndex = 0;

  const fetchMock = vi.fn(async (input: string | URL) => {
    const url = String(input);

    if (url.includes("/api/v1/experiments")) {
      return apiSuccessResponse({
        experiments: MOCK_EXPERIMENTS,
        total: MOCK_EXPERIMENTS.length,
      });
    }

    if (url.match(/\/api\/v1\/m2\/suites\/[^/]+\/cases/)) {
      if (options?.emptyCases) {
        return apiSuccessResponse([]);
      }
      return apiSuccessResponse(MOCK_TEST_CASES);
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

    if (url.includes("/api/test-agent/chat")) {
      const currentIndex = chatCallIndex;
      chatCallIndex += 1;
      if (options?.agentFailIndex !== undefined && currentIndex === options.agentFailIndex) {
        return Promise.reject(new Error("Agent connection failed"));
      }
      return apiSuccessResponse(MOCK_AGENT_RESPONSES[currentIndex] ?? { answer: "fallback" });
    }

    return apiSuccessResponse(null);
  });

  return { fetchMock };
}

async function renderAndSelectSuite(fetchMock: FetchMock) {
  await renderPage(fetchMock);
  const experimentSelect = await screen.findByRole("combobox", { name: "실험 선택" });
  const suiteSelect = await screen.findByRole("combobox", { name: "TestSuite 선택" });

  fireEvent.change(experimentSelect, { target: { value: "exp-1" } });
  fireEvent.change(suiteSelect, { target: { value: "suite-1" } });

  // 전문가 평가 탭으로 전환
  const expertTab = await screen.findByRole("tab", { name: /전문가 평가/i });
  fireEvent.click(expertTab);
}

function getFetchCalls(fetchMock: FetchMock, fragment: string): Array<[string, RequestInit?]> {
  return fetchMock.mock.calls.filter(([url]: [string]) => String(url).includes(fragment)) as Array<
    [string, RequestInit?]
  >;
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

describe("FE-4.1 AC-2: ExpertEvalTab - 전문가 평가", () => {
  it("Agent 응답 수집 시작 클릭 → Agent 순차 호출 → 진행률 갱신 → 수집 완료", async () => {
    const { fetchMock } = createExpertEvalFetchMock();
    await renderAndSelectSuite(fetchMock);

    const startButton = await screen.findByRole("button", { name: /Agent 응답 수집 시작/i });
    expect(startButton).toBeDefined();

    await act(async () => {
      fireEvent.click(startButton);
      await Promise.resolve();
    });

    // 진행률 표시가 나타나야 한다
    await waitFor(() => {
      expect(screen.getByRole("progressbar")).toBeDefined();
    });

    // 수집 완료 후 Agent 호출이 테스트케이스 수만큼 발생
    await waitFor(() => {
      expect(getFetchCalls(fetchMock, "/api/test-agent/chat")).toHaveLength(3);
    });

    // 수집 완료 후 결과가 m2Store에 저장되어야 한다
    await waitFor(() => {
      const expertResults = useM2Store.getState().expertResults;
      expect(expertResults).toBeDefined();
      expect(expertResults!.length).toBe(3);
    });
  });

  it("Agent 호출 실패 시 '[Agent 응답 실패]'로 표시되고 다음 케이스로 진행된다", async () => {
    const { fetchMock } = createExpertEvalFetchMock({ agentFailIndex: 1 });
    await renderAndSelectSuite(fetchMock);

    const startButton = await screen.findByRole("button", { name: /Agent 응답 수집 시작/i });

    await act(async () => {
      fireEvent.click(startButton);
      await Promise.resolve();
    });

    // 3개 케이스 모두 처리될 때까지 대기 (2번째는 실패)
    await waitFor(() => {
      expect(getFetchCalls(fetchMock, "/api/test-agent/chat")).toHaveLength(3);
    });

    // 실패한 케이스(tc-2)의 actual_response가 "[Agent 응답 실패]"
    await waitFor(() => {
      const expertResults = useM2Store.getState().expertResults!;
      expect(expertResults[1].actual_response).toBe("[Agent 응답 실패]");
    });

    // 나머지 케이스는 정상 응답
    const expertResults = useM2Store.getState().expertResults!;
    expect(expertResults[0].actual_response).not.toBe("[Agent 응답 실패]");
    expect(expertResults[2].actual_response).not.toBe("[Agent 응답 실패]");
  });

  it("수집 완료 후 Expander에 Query, Expected, Actual이 표시된다", async () => {
    const { fetchMock } = createExpertEvalFetchMock();
    await renderAndSelectSuite(fetchMock);

    const startButton = await screen.findByRole("button", { name: /Agent 응답 수집 시작/i });

    await act(async () => {
      fireEvent.click(startButton);
      await Promise.resolve();
    });

    // 수집 완료 대기
    await waitFor(() => {
      expect(getFetchCalls(fetchMock, "/api/test-agent/chat")).toHaveLength(3);
    });

    // 기본 verdict가 "pass"이므로 모든 케이스가 접힌 상태(collapsed)로 시작한다.
    // Expander 헤더에는 Query가 표시된다.
    await waitFor(() => {
      expect(screen.getByText(/AI란 무엇인가\?/)).toBeDefined();
      expect(screen.getByText(/머신러닝과 딥러닝의 차이는\?/)).toBeDefined();
      expect(screen.getByText(/RAG란\?/)).toBeDefined();
    });

    // 첫 번째 케이스 Expander를 클릭하여 펼친다
    const expanderButtons = screen.getAllByText(/케이스 \d+:/);
    await act(async () => {
      fireEvent.click(expanderButtons[0]);
    });

    // Expected Response 표시
    expect(
      screen.getByText("인공지능은 인간의 학습 능력을 컴퓨터로 구현한 기술입니다.")
    ).toBeDefined();

    // Actual Response 표시 (Agent 응답)
    expect(screen.getByText("AI는 인간의 지능을 모방하는 기술입니다.")).toBeDefined();
  });

  it("기본 Pass 상태에서 Fail 클릭 → m2Store에 반영", async () => {
    const { fetchMock } = createExpertEvalFetchMock();
    await renderAndSelectSuite(fetchMock);

    const startButton = await screen.findByRole("button", { name: /Agent 응답 수집 시작/i });

    await act(async () => {
      fireEvent.click(startButton);
      await Promise.resolve();
    });

    // 수집 완료 대기
    await waitFor(() => {
      expect(getFetchCalls(fetchMock, "/api/test-agent/chat")).toHaveLength(3);
    });

    // 기본 verdict가 "pass"이므로 모든 케이스가 이미 판정된 상태
    await waitFor(() => {
      const expertResults = useM2Store.getState().expertResults!;
      expect(expertResults[0].verdict).toBe("pass");
      expect(expertResults[1].verdict).toBe("pass");
      expect(expertResults[2].verdict).toBe("pass");
    });

    // 케이스가 접혀 있으므로 첫 번째 Expander를 클릭하여 펼친다
    const expanderButtons = screen.getAllByText(/케이스 \d+:/);
    await act(async () => {
      fireEvent.click(expanderButtons[0]);
    });

    // 펼쳐진 케이스에서 "Fail" 버튼 클릭
    const failButtons1 = screen.getAllByRole("button", { name: /^Fail$/i });
    await act(async () => {
      fireEvent.click(failButtons1[0]);
    });

    // m2Store에 판정 결과 반영
    await waitFor(() => {
      const expertResults = useM2Store.getState().expertResults!;
      expect(expertResults[0].verdict).toBe("fail");
    });

    // 두 번째 Expander를 열고 Fail 버튼 클릭
    await act(async () => {
      fireEvent.click(expanderButtons[1]);
    });

    const failButtons = screen.getAllByRole("button", { name: /^Fail$/i });
    await act(async () => {
      fireEvent.click(failButtons[failButtons.length - 1]);
    });

    await waitFor(() => {
      const expertResults = useM2Store.getState().expertResults!;
      expect(expertResults[1].verdict).toBe("fail");
    });
  });

  it("판정 완료 케이스에서 Pass↔Fail 전환이 가능하다", async () => {
    const { fetchMock } = createExpertEvalFetchMock();
    await renderAndSelectSuite(fetchMock);

    const startButton = await screen.findByRole("button", { name: /Agent 응답 수집 시작/i });

    await act(async () => {
      fireEvent.click(startButton);
      await Promise.resolve();
    });

    await waitFor(() => {
      expect(getFetchCalls(fetchMock, "/api/test-agent/chat")).toHaveLength(3);
    });

    // 기본 verdict가 "pass"이므로 이미 판정된 상태
    await waitFor(() => {
      const expertResults = useM2Store.getState().expertResults!;
      expect(expertResults[0].verdict).toBe("pass");
    });

    // 첫 번째 Expander를 클릭하여 펼친다
    const expanderButtons = screen.getAllByText(/케이스 \d+:/);
    await act(async () => {
      fireEvent.click(expanderButtons[0]);
    });

    // Pass→Fail: "Fail" 버튼 클릭
    const failButtons = screen.getAllByRole("button", { name: /^Fail$/i });
    await act(async () => {
      fireEvent.click(failButtons[0]);
    });

    await waitFor(() => {
      const expertResults = useM2Store.getState().expertResults!;
      expect(expertResults[0].verdict).toBe("fail");
    });

    // Fail→Pass: "Pass" 버튼 클릭
    const passButtons = screen.getAllByRole("button", { name: /^Pass$/i });
    await act(async () => {
      fireEvent.click(passButtons[0]);
    });

    await waitFor(() => {
      const expertResults = useM2Store.getState().expertResults!;
      expect(expertResults[0].verdict).toBe("pass");
    });
  });

  it("진행률 요약: 기본 Pass 상태에서 시작, Fail 변경 시 카운트 갱신", async () => {
    const { fetchMock } = createExpertEvalFetchMock();
    await renderAndSelectSuite(fetchMock);

    const startButton = await screen.findByRole("button", { name: /Agent 응답 수집 시작/i });

    await act(async () => {
      fireEvent.click(startButton);
      await Promise.resolve();
    });

    await waitFor(() => {
      expect(getFetchCalls(fetchMock, "/api/test-agent/chat")).toHaveLength(3);
    });

    // 초기 상태: 모든 케이스가 기본 Pass → 3/3 판정 완료
    await waitFor(() => {
      expect(screen.getByText(/3\/3 판정 완료/)).toBeDefined();
      expect(screen.getByText(/Pass: 3/)).toBeDefined();
      expect(screen.getByText(/Fail: 0/)).toBeDefined();
    });

    // "모든 케이스의 판정이 완료되었습니다" 메시지도 표시
    expect(screen.getByText(/모든 케이스의 판정이 완료되었습니다/)).toBeDefined();

    // 첫 번째 Expander를 열고 Fail로 변경
    const expanderButtons = screen.getAllByText(/케이스 \d+:/);
    await act(async () => {
      fireEvent.click(expanderButtons[0]);
    });

    const failButtons1 = screen.getAllByRole("button", { name: /^Fail$/i });
    await act(async () => {
      fireEvent.click(failButtons1[0]);
    });

    // Pass: 2, Fail: 1로 갱신
    await waitFor(() => {
      expect(screen.getByText(/3\/3 판정 완료/)).toBeDefined();
      expect(screen.getByText(/Pass: 2/)).toBeDefined();
      expect(screen.getByText(/Fail: 1/)).toBeDefined();
    });

    // 두 번째 Expander를 열고 Fail로 변경
    await act(async () => {
      fireEvent.click(expanderButtons[1]);
    });

    const failButtons = screen.getAllByRole("button", { name: /^Fail$/i });
    await act(async () => {
      fireEvent.click(failButtons[failButtons.length - 1]);
    });

    await waitFor(() => {
      expect(screen.getByText(/3\/3 판정 완료/)).toBeDefined();
      expect(screen.getByText(/Pass: 1/)).toBeDefined();
      expect(screen.getByText(/Fail: 2/)).toBeDefined();
    });
  });

  it("Suite를 변경하면 전문가 판정 결과가 초기화된다", async () => {
    const { fetchMock } = createExpertEvalFetchMock();
    await renderAndSelectSuite(fetchMock);

    const startButton = await screen.findByRole("button", { name: /Agent 응답 수집 시작/i });

    await act(async () => {
      fireEvent.click(startButton);
      await Promise.resolve();
    });

    // 수집 완료 대기
    await waitFor(() => {
      expect(getFetchCalls(fetchMock, "/api/test-agent/chat")).toHaveLength(3);
    });

    // 결과가 존재하는지 확인
    await waitFor(() => {
      const expertResults = useM2Store.getState().expertResults;
      expect(expertResults!.length).toBe(3);
    });

    // 기본 verdict가 Pass인 것 확인
    await waitFor(() => {
      const expertResults = useM2Store.getState().expertResults!;
      expect(expertResults[0].verdict).toBe("pass");
    });

    // Suite 변경
    const suiteSelect = screen.getByRole("combobox", { name: "TestSuite 선택" });
    await act(async () => {
      fireEvent.change(suiteSelect, { target: { value: "suite-2" } });
    });

    // 전문가 판정 결과 초기화 확인
    await waitFor(() => {
      const expertResults = useM2Store.getState().expertResults;
      expect(expertResults == null || (Array.isArray(expertResults) && expertResults.length === 0)).toBe(true);
    });

    // 전문가 평가 탭에서 수집된 결과 UI도 초기화되어야 한다
    expect(screen.queryByText("AI란 무엇인가?")).toBeNull();
  });
});
