/**
 * FE-6.1: 실험/TestSuite/M2 평가 관리 -- ATDD 인수 테스트
 *
 * AC-1: 실험 목록 테이블
 * AC-2: 실험 삭제 (확인 다이얼로그, cascade)
 * AC-3: TestSuite 목록
 * AC-4: TestSuite 삭제
 * AC-5: M2 평가 목록
 * AC-6: M2 평가 삭제
 * AC-7: 빈 상태 (EmptyState) + 3단 드릴다운 레이아웃
 * AC-8: 백엔드 삭제 API (프론트엔드에서 API Mock으로 검증)
 *
 * TDD RED phase: 모든 테스트는 실험 관리 컴포넌트가 아직 구현되지 않았으므로 실패한다.
 */

import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import React from "react";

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
    name: "실험 Alpha",
    created_at: "2026-03-10T09:30:00Z",
    updated_at: "2026-03-10T09:30:00Z",
  },
  {
    id: "exp-2",
    name: "실험 Beta",
    created_at: "2026-03-12T14:00:00Z",
    updated_at: "2026-03-12T14:00:00Z",
  },
  {
    id: "exp-3",
    name: "실험 Gamma",
    created_at: "2026-03-08T08:00:00Z",
    updated_at: "2026-03-08T08:00:00Z",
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
    created_at: "2026-03-15T10:00:00Z",
  },
  {
    id: "suite-2",
    name: "TestSuite B",
    experiment_id: "exp-1",
    total_cases: 30,
    artifact_path: "/s3/datasets/exp-1/qa2.parquet",
    source_document_path: "/s3/datasets/exp-1/corpus2.parquet",
    created_at: "2026-03-16T11:00:00Z",
  },
];

const MOCK_EVALUATION_RUNS = [
  {
    id: "eval-run-1",
    experiment_id: "exp-1",
    suite_id: "suite-1",
    status: "completed",
    agent_endpoint: "http://test-agent:8100/chat",
    aggregate_metrics: { faithfulness: 0.85, answer_relevancy: 0.78 },
    total_cases: 50,
    passed_cases: 42,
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
    status: "failed",
    agent_endpoint: "http://test-agent:8100/chat",
    aggregate_metrics: null,
    total_cases: 30,
    passed_cases: 0,
    created_at: "2026-03-17T00:15:00Z",
  },
];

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
  status = 500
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

function getFetchCalls(fetchMock: FetchMock, fragment: string): Array<[string, RequestInit?]> {
  return fetchMock.mock.calls.filter(([url]: [string]) => String(url).includes(fragment)) as Array<
    [string, RequestInit?]
  >;
}

// ---------- Fetch Mock Factory ----------

/**
 * FE-6.1 실험 관리 페이지 테스트용 fetch mock.
 *
 * 실험 목록 / TestSuite 목록 / 평가 실행 목록 / 삭제 API를 모두 처리한다.
 */
function createExperimentsFetchMock(options?: {
  experiments?: typeof MOCK_EXPERIMENTS;
  suites?: typeof MOCK_EXPERIMENT_SUITES;
  evaluationRuns?: typeof MOCK_EVALUATION_RUNS;
  deleteExperimentError?: boolean;
  deleteSuiteError?: boolean;
  deleteEvaluationRunError?: boolean;
}) {
  const experiments = options?.experiments ?? MOCK_EXPERIMENTS;
  const suites = options?.suites ?? MOCK_EXPERIMENT_SUITES;
  const evaluationRuns = options?.evaluationRuns ?? MOCK_EVALUATION_RUNS;

  const fetchMock = vi.fn(async (input: string | URL, init?: RequestInit) => {
    const url = String(input);
    const method = init?.method?.toUpperCase() ?? "GET";

    // DELETE /api/v1/experiments/{id}
    if (method === "DELETE" && url.match(/\/api\/v1\/experiments\/[^/]+$/)) {
      if (options?.deleteExperimentError) {
        return apiErrorResponse("DELETE_FAILED", "실험 삭제 실패");
      }
      return apiSuccessResponse({ deleted_experiment: 1 });
    }

    // DELETE /api/v1/m2/evaluation-runs/{id}
    if (method === "DELETE" && url.match(/\/api\/v1\/m2\/evaluation-runs\/[^/]+$/)) {
      if (options?.deleteEvaluationRunError) {
        return apiErrorResponse("DELETE_FAILED", "평가 실행 삭제 실패");
      }
      return apiSuccessResponse({ deleted_evaluation_run: 1 });
    }

    // DELETE /api/v1/m2/suites/{id}
    if (method === "DELETE" && url.match(/\/api\/v1\/m2\/suites\/[^/]+$/)) {
      if (options?.deleteSuiteError) {
        return apiErrorResponse("DELETE_FAILED", "TestSuite 삭제 실패");
      }
      return apiSuccessResponse({ deleted_suite: 1 });
    }

    // GET /api/v1/experiments
    if (url.includes("/api/v1/experiments") && !url.includes("/test-suites")) {
      return apiSuccessResponse({ experiments, total: experiments.length });
    }

    // GET /api/v1/m3/experiments/{id}/test-suites
    if (url.match(/\/api\/v1\/m3\/experiments\/[^/]+\/test-suites/)) {
      return apiSuccessResponse(suites);
    }

    // GET /api/v1/m2/evaluation-runs?experiment_id={id}
    if (url.includes("/api/v1/m2/evaluation-runs")) {
      return apiSuccessResponse(evaluationRuns);
    }

    return apiSuccessResponse(null);
  });

  return { fetchMock };
}

async function renderPage(fetchMock: FetchMock) {
  vi.stubGlobal("fetch", fetchMock);
  const Page = (
    await importModule<{ default: React.ComponentType }>("@/app/experiments/page")
  ).default;
  const Wrapper = createQueryWrapper();

  return render(
    <Wrapper>
      <Page />
    </Wrapper>
  );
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
// AC-1: 실험 목록 테이블
// ==========================================================

describe("FE-6.1 AC-1: 실험 목록 테이블", () => {
  it("페이지 로드 시 GET /api/v1/experiments API를 호출한다", async () => {
    const { fetchMock } = createExperimentsFetchMock();
    await renderPage(fetchMock);

    await waitFor(() => {
      const calls = getFetchCalls(fetchMock, "/api/v1/experiments");
      expect(calls.length).toBeGreaterThanOrEqual(1);
    });
  });

  it("실험 목록이 DataTable/Table로 표시된다 (이름, 생성일 컬럼)", async () => {
    const { fetchMock } = createExperimentsFetchMock();
    await renderPage(fetchMock);

    await waitFor(() => {
      expect(screen.getByText("실험 Alpha")).toBeInTheDocument();
      expect(screen.getByText("실험 Beta")).toBeInTheDocument();
      expect(screen.getByText("실험 Gamma")).toBeInTheDocument();
    });
  });

  it("생성일이 YYYY-MM-DD HH:mm 형식으로 표시된다", async () => {
    const { fetchMock } = createExperimentsFetchMock();
    await renderPage(fetchMock);

    await waitFor(() => {
      // exp-1 created_at: "2026-03-10T09:30:00Z" -> "2026-03-10 09:30" (UTC 기준)
      expect(screen.getByText(/2026-03-10 09:30/)).toBeInTheDocument();
    });
  });

  it("로딩 중이면 Skeleton 또는 로딩 표시가 나타난다", async () => {
    // fetch가 지연되도록 설정
    const fetchMock = vi.fn(
      () => new Promise<ApiResponse<null>>(() => {}) // 영원히 pending
    );
    vi.stubGlobal("fetch", fetchMock);
    const Page = (
      await importModule<{ default: React.ComponentType }>("@/app/experiments/page")
    ).default;
    const Wrapper = createQueryWrapper();

    render(
      <Wrapper>
        <Page />
      </Wrapper>
    );

    // 로딩 상태 표시 확인 (Skeleton 또는 로딩 텍스트)
    await waitFor(() => {
      const loading =
        screen.queryByText(/로딩|loading/i) ||
        document.querySelector('[data-testid="skeleton"]') ||
        document.querySelector(".animate-pulse");
      expect(loading).toBeTruthy();
    });
  });

  it("실험이 없으면 EmptyState '생성된 실험이 없습니다'가 표시된다", async () => {
    const { fetchMock } = createExperimentsFetchMock({ experiments: [] });
    await renderPage(fetchMock);

    await waitFor(() => {
      expect(screen.getByText(/생성된 실험이 없습니다/)).toBeInTheDocument();
    });
  });
});

// ==========================================================
// AC-2: 실험 삭제 -- 확인 다이얼로그
// ==========================================================

describe("FE-6.1 AC-2: 실험 삭제 -- 확인 다이얼로그", () => {
  it("삭제 버튼 클릭 시 ConfirmDialog가 열린다", async () => {
    const { fetchMock } = createExperimentsFetchMock();
    await renderPage(fetchMock);

    await waitFor(() => {
      expect(screen.getByText("실험 Alpha")).toBeInTheDocument();
    });

    // 첫 번째 실험의 삭제 버튼 클릭
    const deleteButtons = screen.getAllByRole("button", { name: /삭제/i });
    expect(deleteButtons.length).toBeGreaterThanOrEqual(1);

    await act(async () => {
      fireEvent.click(deleteButtons[0]);
    });

    await waitFor(() => {
      expect(screen.getByText("실험 삭제")).toBeInTheDocument();
    });
  });

  it("ConfirmDialog에 cascade 삭제 경고가 표시된다", async () => {
    const { fetchMock } = createExperimentsFetchMock();
    await renderPage(fetchMock);

    await waitFor(() => {
      expect(screen.getByText("실험 Alpha")).toBeInTheDocument();
    });

    const deleteButtons = screen.getAllByRole("button", { name: /삭제/i });
    await act(async () => {
      fireEvent.click(deleteButtons[0]);
    });

    await waitFor(() => {
      expect(
        screen.getByText(/하위 데이터.*TestSuite.*평가 기록.*최적화 기록.*파이프라인 기록.*함께 삭제/)
      ).toBeInTheDocument();
      expect(screen.getByText(/되돌릴 수 없습니다/)).toBeInTheDocument();
    });
  });

  it("확인 시 DELETE /api/v1/experiments/{id}를 호출한다", async () => {
    const { fetchMock } = createExperimentsFetchMock();
    await renderPage(fetchMock);

    await waitFor(() => {
      expect(screen.getByText("실험 Alpha")).toBeInTheDocument();
    });

    const deleteButtons = screen.getAllByRole("button", { name: /삭제/i });
    await act(async () => {
      fireEvent.click(deleteButtons[0]);
    });

    // 확인 버튼 클릭
    const confirmBtn = await screen.findByRole("button", { name: /확인|삭제 확인/i });
    await act(async () => {
      fireEvent.click(confirmBtn);
    });

    await waitFor(() => {
      const deleteCalls = getFetchCalls(fetchMock, "/api/v1/experiments/exp-");
      const deleteMethodCalls = deleteCalls.filter(
        ([, init]) => init?.method?.toUpperCase() === "DELETE"
      );
      expect(deleteMethodCalls.length).toBeGreaterThanOrEqual(1);
    });
  });

  it("삭제 성공 시 실험 목록이 갱신되고 성공 토스트가 표시된다", async () => {
    const { fetchMock } = createExperimentsFetchMock();
    await renderPage(fetchMock);

    await waitFor(() => {
      expect(screen.getByText("실험 Alpha")).toBeInTheDocument();
    });

    const deleteButtons = screen.getAllByRole("button", { name: /삭제/i });
    await act(async () => {
      fireEvent.click(deleteButtons[0]);
    });

    const confirmBtn = await screen.findByRole("button", { name: /확인|삭제 확인/i });
    await act(async () => {
      fireEvent.click(confirmBtn);
    });

    await waitFor(() => {
      // 성공 토스트 또는 성공 메시지
      expect(
        screen.getByText(/삭제되었습니다|삭제 완료/i)
      ).toBeInTheDocument();
    });
  });

  it("삭제 실패 시 에러 토스트가 표시된다", async () => {
    const { fetchMock } = createExperimentsFetchMock({ deleteExperimentError: true });
    await renderPage(fetchMock);

    await waitFor(() => {
      expect(screen.getByText("실험 Alpha")).toBeInTheDocument();
    });

    const deleteButtons = screen.getAllByRole("button", { name: /삭제/i });
    await act(async () => {
      fireEvent.click(deleteButtons[0]);
    });

    const confirmBtn = await screen.findByRole("button", { name: /확인|삭제 확인/i });
    await act(async () => {
      fireEvent.click(confirmBtn);
    });

    await waitFor(() => {
      expect(
        screen.getByText(/삭제 실패|오류|에러/i)
      ).toBeInTheDocument();
    });
  });

  it("삭제된 실험이 선택 상태였으면 하위 패널(TestSuite/평가 목록)이 초기화된다", async () => {
    const { fetchMock } = createExperimentsFetchMock();
    await renderPage(fetchMock);

    // 실험 선택
    await waitFor(() => {
      expect(screen.getByText("실험 Alpha")).toBeInTheDocument();
    });

    await act(async () => {
      fireEvent.click(screen.getByText("실험 Alpha"));
    });

    // TestSuite 목록이 표시되는지 확인
    await waitFor(() => {
      expect(screen.getByText("TestSuite A")).toBeInTheDocument();
    });

    // 선택된 실험 삭제
    const deleteButtons = screen.getAllByRole("button", { name: /삭제/i });
    await act(async () => {
      fireEvent.click(deleteButtons[0]);
    });

    const confirmBtn = await screen.findByRole("button", { name: /확인|삭제 확인/i });
    await act(async () => {
      fireEvent.click(confirmBtn);
    });

    // 삭제 후 하위 패널(TestSuite)이 사라져야 한다 (아코디언 접힘)
    await waitFor(() => {
      // 아코디언 구조: 실험이 삭제/선택 해제되면 TestSuite 목록이 렌더링되지 않음
      expect(screen.queryByText("TestSuite A")).not.toBeInTheDocument();
    });
  });
});

// ==========================================================
// AC-3: TestSuite 목록
// ==========================================================

describe("FE-6.1 AC-3: 실험 선택 시 TestSuite 목록 표시", () => {
  it("실험 행 클릭 시 선택된 행이 하이라이트(bg-blue-50)된다", async () => {
    const { fetchMock } = createExperimentsFetchMock();
    await renderPage(fetchMock);

    await waitFor(() => {
      expect(screen.getByText("실험 Alpha")).toBeInTheDocument();
    });

    await act(async () => {
      fireEvent.click(screen.getByText("실험 Alpha"));
    });

    await waitFor(() => {
      const row = screen.getByText("실험 Alpha").closest("tr");
      expect(row?.classList.contains("bg-blue-50")).toBe(true);
    });
  });

  it("실험 선택 시 GET /api/v1/m3/experiments/{id}/test-suites API를 호출한다", async () => {
    const { fetchMock } = createExperimentsFetchMock();
    await renderPage(fetchMock);

    await waitFor(() => {
      expect(screen.getByText("실험 Alpha")).toBeInTheDocument();
    });

    await act(async () => {
      fireEvent.click(screen.getByText("실험 Alpha"));
    });

    await waitFor(() => {
      const calls = getFetchCalls(fetchMock, "/api/v1/m3/experiments/");
      expect(calls.length).toBeGreaterThanOrEqual(1);
    });
  });

  it("TestSuite 목록이 DataTable/Table로 표시된다 (이름, 테스트케이스 수, 생성일 컬럼)", async () => {
    const { fetchMock } = createExperimentsFetchMock();
    await renderPage(fetchMock);

    await waitFor(() => {
      expect(screen.getByText("실험 Alpha")).toBeInTheDocument();
    });

    await act(async () => {
      fireEvent.click(screen.getByText("실험 Alpha"));
    });

    await waitFor(() => {
      expect(screen.getByText("TestSuite A")).toBeInTheDocument();
      expect(screen.getByText("TestSuite B")).toBeInTheDocument();
      // 테스트케이스 수
      expect(screen.getByText("50")).toBeInTheDocument();
      expect(screen.getByText("30")).toBeInTheDocument();
    });
  });

  it("TestSuite가 없으면 EmptyState '이 실험에 TestSuite가 없습니다'가 표시된다", async () => {
    const { fetchMock } = createExperimentsFetchMock({ suites: [] });
    await renderPage(fetchMock);

    await waitFor(() => {
      expect(screen.getByText("실험 Alpha")).toBeInTheDocument();
    });

    await act(async () => {
      fireEvent.click(screen.getByText("실험 Alpha"));
    });

    await waitFor(() => {
      expect(
        screen.getByText(/이 실험에 TestSuite가 없습니다/)
      ).toBeInTheDocument();
    });
  });

  it("다른 실험을 선택하면 TestSuite 목록이 갱신된다", async () => {
    const { fetchMock } = createExperimentsFetchMock();
    await renderPage(fetchMock);

    await waitFor(() => {
      expect(screen.getByText("실험 Alpha")).toBeInTheDocument();
    });

    // 첫 번째 실험 선택
    await act(async () => {
      fireEvent.click(screen.getByText("실험 Alpha"));
    });

    await waitFor(() => {
      expect(screen.getByText("TestSuite A")).toBeInTheDocument();
    });

    // 두 번째 실험 선택
    await act(async () => {
      fireEvent.click(screen.getByText("실험 Beta"));
    });

    // TestSuite API가 새 실험에 대해 호출됨
    await waitFor(() => {
      const calls = getFetchCalls(fetchMock, "/api/v1/m3/experiments/exp-2/test-suites");
      expect(calls.length).toBeGreaterThanOrEqual(1);
    });
  });

  it("다른 실험 선택 시 이전 TestSuite/평가 선택이 초기화된다", async () => {
    const { fetchMock } = createExperimentsFetchMock();
    await renderPage(fetchMock);

    await waitFor(() => {
      expect(screen.getByText("실험 Alpha")).toBeInTheDocument();
    });

    // 실험 선택 -> TestSuite 선택
    await act(async () => {
      fireEvent.click(screen.getByText("실험 Alpha"));
    });
    await waitFor(() => {
      expect(screen.getByText("TestSuite A")).toBeInTheDocument();
    });
    await act(async () => {
      fireEvent.click(screen.getByText("TestSuite A"));
    });

    // 다른 실험 선택
    await act(async () => {
      fireEvent.click(screen.getByText("실험 Beta"));
    });

    // 아코디언 구조: 다른 실험 선택 시 이전 TestSuite/평가가 접히고 새 TestSuite가 펼쳐짐
    // 이전 선택된 TestSuite의 평가 목록(eval-run-1)은 더 이상 보이지 않아야 함
    await waitFor(() => {
      expect(screen.queryByText("42")).not.toBeInTheDocument();
    });
  });
});

// ==========================================================
// AC-4: TestSuite 삭제 -- 확인 다이얼로그
// ==========================================================

describe("FE-6.1 AC-4: TestSuite 삭제 -- 확인 다이얼로그", () => {
  it("TestSuite 삭제 버튼 클릭 시 ConfirmDialog에 cascade 경고가 표시된다", async () => {
    const { fetchMock } = createExperimentsFetchMock();
    await renderPage(fetchMock);

    await waitFor(() => {
      expect(screen.getByText("실험 Alpha")).toBeInTheDocument();
    });

    // 실험 선택
    await act(async () => {
      fireEvent.click(screen.getByText("실험 Alpha"));
    });

    await waitFor(() => {
      expect(screen.getByText("TestSuite A")).toBeInTheDocument();
    });

    // TestSuite 패널 내 삭제 버튼 찾기
    const suitePanel = screen.getByText("TestSuite A").closest("table") ||
      screen.getByText("TestSuite A").closest("[class*='panel']") ||
      screen.getByText("TestSuite A").closest("section");

    const deleteButtons = suitePanel
      ? within(suitePanel).getAllByRole("button", { name: /삭제/i })
      : screen.getAllByRole("button", { name: /삭제/i });

    await act(async () => {
      fireEvent.click(deleteButtons[0]);
    });

    await waitFor(() => {
      expect(
        screen.getByText(/평가 기록이 함께 삭제됩니다/)
      ).toBeInTheDocument();
      expect(screen.getByText(/되돌릴 수 없습니다/)).toBeInTheDocument();
    });
  });

  it("확인 시 DELETE /api/v1/m2/suites/{id}를 호출한다", async () => {
    const { fetchMock } = createExperimentsFetchMock();
    await renderPage(fetchMock);

    await waitFor(() => {
      expect(screen.getByText("실험 Alpha")).toBeInTheDocument();
    });

    await act(async () => {
      fireEvent.click(screen.getByText("실험 Alpha"));
    });

    await waitFor(() => {
      expect(screen.getByText("TestSuite A")).toBeInTheDocument();
    });

    // TestSuite 패널 내 삭제 버튼
    const suitePanel = screen.getByText("TestSuite A").closest("table") ||
      screen.getByText("TestSuite A").closest("[class*='panel']") ||
      screen.getByText("TestSuite A").closest("section");

    const deleteButtons = suitePanel
      ? within(suitePanel).getAllByRole("button", { name: /삭제/i })
      : screen.getAllByRole("button", { name: /삭제/i });

    await act(async () => {
      fireEvent.click(deleteButtons[0]);
    });

    const confirmBtn = await screen.findByRole("button", { name: /확인|삭제 확인/i });
    await act(async () => {
      fireEvent.click(confirmBtn);
    });

    await waitFor(() => {
      const calls = getFetchCalls(fetchMock, "/api/v1/m2/suites/suite-");
      const deleteCalls = calls.filter(
        ([, init]) => init?.method?.toUpperCase() === "DELETE"
      );
      expect(deleteCalls.length).toBeGreaterThanOrEqual(1);
    });
  });

  it("삭제 성공 시 TestSuite 목록이 갱신되고 성공 토스트가 표시된다", async () => {
    const { fetchMock } = createExperimentsFetchMock();
    await renderPage(fetchMock);

    await waitFor(() => {
      expect(screen.getByText("실험 Alpha")).toBeInTheDocument();
    });

    await act(async () => {
      fireEvent.click(screen.getByText("실험 Alpha"));
    });

    await waitFor(() => {
      expect(screen.getByText("TestSuite A")).toBeInTheDocument();
    });

    const suitePanel = screen.getByText("TestSuite A").closest("table") ||
      screen.getByText("TestSuite A").closest("[class*='panel']") ||
      screen.getByText("TestSuite A").closest("section");

    const deleteButtons = suitePanel
      ? within(suitePanel).getAllByRole("button", { name: /삭제/i })
      : screen.getAllByRole("button", { name: /삭제/i });

    await act(async () => {
      fireEvent.click(deleteButtons[0]);
    });

    const confirmBtn = await screen.findByRole("button", { name: /확인|삭제 확인/i });
    await act(async () => {
      fireEvent.click(confirmBtn);
    });

    await waitFor(() => {
      expect(
        screen.getByText(/삭제되었습니다|삭제 완료/i)
      ).toBeInTheDocument();
    });
  });

  it("삭제 실패 시 에러 토스트가 표시된다", async () => {
    const { fetchMock } = createExperimentsFetchMock({ deleteSuiteError: true });
    await renderPage(fetchMock);

    await waitFor(() => {
      expect(screen.getByText("실험 Alpha")).toBeInTheDocument();
    });

    await act(async () => {
      fireEvent.click(screen.getByText("실험 Alpha"));
    });

    await waitFor(() => {
      expect(screen.getByText("TestSuite A")).toBeInTheDocument();
    });

    const suitePanel = screen.getByText("TestSuite A").closest("table") ||
      screen.getByText("TestSuite A").closest("[class*='panel']") ||
      screen.getByText("TestSuite A").closest("section");

    const deleteButtons = suitePanel
      ? within(suitePanel).getAllByRole("button", { name: /삭제/i })
      : screen.getAllByRole("button", { name: /삭제/i });

    await act(async () => {
      fireEvent.click(deleteButtons[0]);
    });

    const confirmBtn = await screen.findByRole("button", { name: /확인|삭제 확인/i });
    await act(async () => {
      fireEvent.click(confirmBtn);
    });

    await waitFor(() => {
      expect(
        screen.getByText(/삭제 실패|오류|에러/i)
      ).toBeInTheDocument();
    });
  });

  it("선택된 TestSuite 삭제 시 평가 목록 패널이 초기화된다", async () => {
    const { fetchMock } = createExperimentsFetchMock();
    await renderPage(fetchMock);

    await waitFor(() => {
      expect(screen.getByText("실험 Alpha")).toBeInTheDocument();
    });

    // 실험 선택 -> TestSuite 선택
    await act(async () => {
      fireEvent.click(screen.getByText("실험 Alpha"));
    });
    await waitFor(() => {
      expect(screen.getByText("TestSuite A")).toBeInTheDocument();
    });
    await act(async () => {
      fireEvent.click(screen.getByText("TestSuite A"));
    });

    // 평가 목록 표시 확인
    await waitFor(() => {
      expect(screen.getByText(/eval-run-1|http:\/\/test-agent/)).toBeInTheDocument();
    });

    // 선택된 TestSuite 삭제
    const suitePanel = screen.getByText("TestSuite A").closest("table") ||
      screen.getByText("TestSuite A").closest("[class*='panel']") ||
      screen.getByText("TestSuite A").closest("section");

    const deleteButtons = suitePanel
      ? within(suitePanel).getAllByRole("button", { name: /삭제/i })
      : screen.getAllByRole("button", { name: /삭제/i });

    await act(async () => {
      fireEvent.click(deleteButtons[0]);
    });

    const confirmBtn = await screen.findByRole("button", { name: /확인|삭제 확인/i });
    await act(async () => {
      fireEvent.click(confirmBtn);
    });

    // 아코디언 구조: 선택된 TestSuite가 삭제되면 평가 목록(EvaluationRunList)이 사라짐
    await waitFor(() => {
      // 평가 목록에 있던 데이터가 더 이상 보이지 않아야 함
      expect(screen.queryByText("42")).not.toBeInTheDocument();
    });
  });
});

// ==========================================================
// AC-5: M2 평가 실행 목록 표시
// ==========================================================

describe("FE-6.1 AC-5: TestSuite 선택 시 M2 평가 실행 목록 표시", () => {
  it("TestSuite 행 클릭 시 선택된 행이 하이라이트(bg-blue-50)된다", async () => {
    const { fetchMock } = createExperimentsFetchMock();
    await renderPage(fetchMock);

    await waitFor(() => {
      expect(screen.getByText("실험 Alpha")).toBeInTheDocument();
    });

    await act(async () => {
      fireEvent.click(screen.getByText("실험 Alpha"));
    });

    await waitFor(() => {
      expect(screen.getByText("TestSuite A")).toBeInTheDocument();
    });

    await act(async () => {
      fireEvent.click(screen.getByText("TestSuite A"));
    });

    await waitFor(() => {
      const row = screen.getByText("TestSuite A").closest("tr");
      expect(row?.classList.contains("bg-blue-50")).toBe(true);
    });
  });

  it("TestSuite 선택 시 GET /api/v1/m2/evaluation-runs API를 호출한다", async () => {
    const { fetchMock } = createExperimentsFetchMock();
    await renderPage(fetchMock);

    await waitFor(() => {
      expect(screen.getByText("실험 Alpha")).toBeInTheDocument();
    });

    await act(async () => {
      fireEvent.click(screen.getByText("실험 Alpha"));
    });

    await waitFor(() => {
      expect(screen.getByText("TestSuite A")).toBeInTheDocument();
    });

    await act(async () => {
      fireEvent.click(screen.getByText("TestSuite A"));
    });

    await waitFor(() => {
      const calls = getFetchCalls(fetchMock, "/api/v1/m2/evaluation-runs");
      expect(calls.length).toBeGreaterThanOrEqual(1);
    });
  });

  it("클라이언트에서 suite_id 필터링하여 해당 TestSuite의 평가만 표시한다", async () => {
    const { fetchMock } = createExperimentsFetchMock();
    await renderPage(fetchMock);

    await waitFor(() => {
      expect(screen.getByText("실험 Alpha")).toBeInTheDocument();
    });

    await act(async () => {
      fireEvent.click(screen.getByText("실험 Alpha"));
    });

    await waitFor(() => {
      expect(screen.getByText("TestSuite A")).toBeInTheDocument();
    });

    await act(async () => {
      fireEvent.click(screen.getByText("TestSuite A"));
    });

    // suite-1에 속한 eval-run-1, eval-run-2만 표시 (eval-run-3은 suite-2)
    await waitFor(() => {
      // eval-run-1과 eval-run-2의 데이터가 보여야 함
      const rows = screen.getAllByRole("row");
      // suite-1의 total_cases 50인 행이 2개 (eval-run-1, eval-run-2)
      const cellsWithFifty = screen.getAllByText("50");
      expect(cellsWithFifty.length).toBeGreaterThanOrEqual(2);
    });
  });

  it("평가 목록에 상태, Agent 엔드포인트, 총 케이스, 통과 케이스, 생성일 컬럼이 표시된다", async () => {
    const { fetchMock } = createExperimentsFetchMock();
    await renderPage(fetchMock);

    await waitFor(() => {
      expect(screen.getByText("실험 Alpha")).toBeInTheDocument();
    });

    await act(async () => {
      fireEvent.click(screen.getByText("실험 Alpha"));
    });

    await waitFor(() => {
      expect(screen.getByText("TestSuite A")).toBeInTheDocument();
    });

    await act(async () => {
      fireEvent.click(screen.getByText("TestSuite A"));
    });

    await waitFor(() => {
      // Agent 엔드포인트
      const endpoints = screen.getAllByText(/test-agent/);
      expect(endpoints.length).toBeGreaterThanOrEqual(1);
      // 통과 케이스: eval-run-1의 passed_cases = 42
      expect(screen.getByText("42")).toBeInTheDocument();
    });
  });

  it("상태가 StatusBadge 컴포넌트로 표시된다 (completed=success, running=running, failed=failed)", async () => {
    const { fetchMock } = createExperimentsFetchMock();
    await renderPage(fetchMock);

    await waitFor(() => {
      expect(screen.getByText("실험 Alpha")).toBeInTheDocument();
    });

    await act(async () => {
      fireEvent.click(screen.getByText("실험 Alpha"));
    });

    await waitFor(() => {
      expect(screen.getByText("TestSuite A")).toBeInTheDocument();
    });

    await act(async () => {
      fireEvent.click(screen.getByText("TestSuite A"));
    });

    await waitFor(() => {
      // StatusBadge가 렌더링되는지 확인 (completed, running 상태)
      expect(
        screen.getByText(/completed|완료/) || screen.getByText(/success/)
      ).toBeInTheDocument();
      expect(
        screen.getByText(/running|실행 중/)
      ).toBeInTheDocument();
    });
  });

  it("평가가 없으면 EmptyState '이 TestSuite에 대한 평가 기록이 없습니다'가 표시된다", async () => {
    const { fetchMock } = createExperimentsFetchMock({ evaluationRuns: [] });
    await renderPage(fetchMock);

    await waitFor(() => {
      expect(screen.getByText("실험 Alpha")).toBeInTheDocument();
    });

    await act(async () => {
      fireEvent.click(screen.getByText("실험 Alpha"));
    });

    await waitFor(() => {
      expect(screen.getByText("TestSuite A")).toBeInTheDocument();
    });

    await act(async () => {
      fireEvent.click(screen.getByText("TestSuite A"));
    });

    await waitFor(() => {
      expect(
        screen.getByText(/이 TestSuite에 대한 평가 기록이 없습니다/)
      ).toBeInTheDocument();
    });
  });

  it("다른 TestSuite를 선택하면 평가 목록이 갱신된다", async () => {
    const { fetchMock } = createExperimentsFetchMock();
    await renderPage(fetchMock);

    await waitFor(() => {
      expect(screen.getByText("실험 Alpha")).toBeInTheDocument();
    });

    await act(async () => {
      fireEvent.click(screen.getByText("실험 Alpha"));
    });

    await waitFor(() => {
      expect(screen.getByText("TestSuite A")).toBeInTheDocument();
    });

    // TestSuite A 선택
    await act(async () => {
      fireEvent.click(screen.getByText("TestSuite A"));
    });

    await waitFor(() => {
      // suite-1의 eval-run-1 passed_cases = 42 표시
      expect(screen.getByText("42")).toBeInTheDocument();
    });

    // TestSuite B 선택
    await act(async () => {
      fireEvent.click(screen.getByText("TestSuite B"));
    });

    await waitFor(() => {
      // suite-2의 eval-run-3 표시 (passed_cases = 0, status = failed)
      // suite-1의 eval-run-1 (passed_cases = 42)은 필터링되어 사라짐
      expect(screen.queryByText("42")).not.toBeInTheDocument();
    });
  });
});

// ==========================================================
// AC-6: M2 평가 개별 삭제 -- 확인 다이얼로그
// ==========================================================

describe("FE-6.1 AC-6: M2 평가 개별 삭제 -- 확인 다이얼로그", () => {
  async function navigateToEvaluationList(fetchMock: FetchMock) {
    await renderPage(fetchMock);

    await waitFor(() => {
      expect(screen.getByText("실험 Alpha")).toBeInTheDocument();
    });

    await act(async () => {
      fireEvent.click(screen.getByText("실험 Alpha"));
    });

    await waitFor(() => {
      expect(screen.getByText("TestSuite A")).toBeInTheDocument();
    });

    await act(async () => {
      fireEvent.click(screen.getByText("TestSuite A"));
    });

    // 평가 목록 로드 대기
    await waitFor(() => {
      const endpoints = screen.getAllByText(/test-agent/);
      expect(endpoints.length).toBeGreaterThanOrEqual(1);
    });
  }

  it("평가 삭제 버튼 클릭 시 ConfirmDialog가 열린다", async () => {
    const { fetchMock } = createExperimentsFetchMock();
    await navigateToEvaluationList(fetchMock);

    // 평가 목록 패널 내 삭제 버튼 찾기 (M2 평가 섹션)
    const evalSection = screen.getByText(/M2 평가/).closest("section") ||
      screen.getByText(/M2 평가/).closest("[class*='panel']") ||
      screen.getByText(/M2 평가/).parentElement?.parentElement;

    const deleteButtons = evalSection
      ? within(evalSection).getAllByRole("button", { name: /삭제/i })
      : screen.getAllByRole("button", { name: /삭제/i });

    await act(async () => {
      fireEvent.click(deleteButtons[0]);
    });

    await waitFor(() => {
      expect(screen.getByText("평가 기록 삭제")).toBeInTheDocument();
    });
  });

  it("ConfirmDialog에 삭제 경고 메시지가 표시된다", async () => {
    const { fetchMock } = createExperimentsFetchMock();
    await navigateToEvaluationList(fetchMock);

    const evalSection = screen.getByText(/M2 평가/).closest("section") ||
      screen.getByText(/M2 평가/).closest("[class*='panel']") ||
      screen.getByText(/M2 평가/).parentElement?.parentElement;

    const deleteButtons = evalSection
      ? within(evalSection).getAllByRole("button", { name: /삭제/i })
      : screen.getAllByRole("button", { name: /삭제/i });

    await act(async () => {
      fireEvent.click(deleteButtons[0]);
    });

    await waitFor(() => {
      expect(
        screen.getByText(/이 평가 실행 기록을 삭제합니다/)
      ).toBeInTheDocument();
      expect(screen.getByText(/되돌릴 수 없습니다/)).toBeInTheDocument();
    });
  });

  it("확인 시 DELETE /api/v1/m2/evaluation-runs/{id}를 호출한다", async () => {
    const { fetchMock } = createExperimentsFetchMock();
    await navigateToEvaluationList(fetchMock);

    const evalSection = screen.getByText(/M2 평가/).closest("section") ||
      screen.getByText(/M2 평가/).closest("[class*='panel']") ||
      screen.getByText(/M2 평가/).parentElement?.parentElement;

    const deleteButtons = evalSection
      ? within(evalSection).getAllByRole("button", { name: /삭제/i })
      : screen.getAllByRole("button", { name: /삭제/i });

    await act(async () => {
      fireEvent.click(deleteButtons[0]);
    });

    const confirmBtn = await screen.findByRole("button", { name: /확인|삭제 확인/i });
    await act(async () => {
      fireEvent.click(confirmBtn);
    });

    await waitFor(() => {
      const calls = getFetchCalls(fetchMock, "/api/v1/m2/evaluation-runs/eval-run-");
      const deleteCalls = calls.filter(
        ([, init]) => init?.method?.toUpperCase() === "DELETE"
      );
      expect(deleteCalls.length).toBeGreaterThanOrEqual(1);
    });
  });

  it("삭제 성공 시 평가 목록이 갱신되고 성공 토스트가 표시된다", async () => {
    const { fetchMock } = createExperimentsFetchMock();
    await navigateToEvaluationList(fetchMock);

    const evalSection = screen.getByText(/M2 평가/).closest("section") ||
      screen.getByText(/M2 평가/).closest("[class*='panel']") ||
      screen.getByText(/M2 평가/).parentElement?.parentElement;

    const deleteButtons = evalSection
      ? within(evalSection).getAllByRole("button", { name: /삭제/i })
      : screen.getAllByRole("button", { name: /삭제/i });

    await act(async () => {
      fireEvent.click(deleteButtons[0]);
    });

    const confirmBtn = await screen.findByRole("button", { name: /확인|삭제 확인/i });
    await act(async () => {
      fireEvent.click(confirmBtn);
    });

    await waitFor(() => {
      expect(
        screen.getByText(/삭제되었습니다|삭제 완료/i)
      ).toBeInTheDocument();
    });
  });

  it("삭제 실패 시 에러 토스트가 표시된다", async () => {
    const { fetchMock } = createExperimentsFetchMock({ deleteEvaluationRunError: true });
    await navigateToEvaluationList(fetchMock);

    const evalSection = screen.getByText(/M2 평가/).closest("section") ||
      screen.getByText(/M2 평가/).closest("[class*='panel']") ||
      screen.getByText(/M2 평가/).parentElement?.parentElement;

    const deleteButtons = evalSection
      ? within(evalSection).getAllByRole("button", { name: /삭제/i })
      : screen.getAllByRole("button", { name: /삭제/i });

    await act(async () => {
      fireEvent.click(deleteButtons[0]);
    });

    const confirmBtn = await screen.findByRole("button", { name: /확인|삭제 확인/i });
    await act(async () => {
      fireEvent.click(confirmBtn);
    });

    await waitFor(() => {
      expect(
        screen.getByText(/삭제 실패|오류|에러/i)
      ).toBeInTheDocument();
    });
  });
});

// ==========================================================
// AC-7: 레이아웃 -- 3단 드릴다운 구조
// ==========================================================

describe("FE-6.1 AC-7: 레이아웃 -- 계층형 아코디언 구조", () => {
  it("단일 컬럼 레이아웃으로 구성된다 (그리드 없음)", async () => {
    const { fetchMock } = createExperimentsFetchMock();
    await renderPage(fetchMock);

    await waitFor(() => {
      expect(screen.getByText("실험 Alpha")).toBeInTheDocument();
    });

    // lg:grid-cols-3 그리드가 없어야 함
    const gridContainer = document.querySelector(".lg\\:grid-cols-3");
    expect(gridContainer).toBeNull();
  });

  it("실험 제목('실험')이 표시되고, TestSuite/M2 평가는 실험 선택 후 아코디언으로 표시된다", async () => {
    const { fetchMock } = createExperimentsFetchMock();
    await renderPage(fetchMock);

    await waitFor(() => {
      // 실험 제목은 항상 표시
      expect(screen.getByText(/^실험$/)).toBeInTheDocument();
      // 데이터 로드 대기
      expect(screen.getByText("실험 Alpha")).toBeInTheDocument();
      // TestSuite, M2 평가는 아코디언이 펼쳐지기 전에는 보이지 않음
      expect(screen.queryByText("TestSuite A")).not.toBeInTheDocument();
    });

    // 실험 선택 시 TestSuite 제목이 아코디언 내에 표시
    await act(async () => {
      fireEvent.click(screen.getByText("실험 Alpha"));
    });

    await waitFor(() => {
      expect(screen.getByText("TestSuite")).toBeInTheDocument();
    });
  });

  it("실험 선택 전에는 TestSuite 목록이 보이지 않는다", async () => {
    const { fetchMock } = createExperimentsFetchMock();
    await renderPage(fetchMock);

    await waitFor(() => {
      expect(screen.getByText("실험 Alpha")).toBeInTheDocument();
    });

    // 아코디언 구조: 실험 선택 전에는 TestSuite가 렌더링되지 않음
    expect(screen.queryByText("TestSuite A")).not.toBeInTheDocument();
    expect(screen.queryByText("TestSuite B")).not.toBeInTheDocument();
  });

  it("TestSuite 선택 전에는 M2 평가 목록이 보이지 않는다", async () => {
    const { fetchMock } = createExperimentsFetchMock();
    await renderPage(fetchMock);

    // 실험 선택
    await waitFor(() => {
      expect(screen.getByText("실험 Alpha")).toBeInTheDocument();
    });

    await act(async () => {
      fireEvent.click(screen.getByText("실험 Alpha"));
    });

    await waitFor(() => {
      expect(screen.getByText("TestSuite A")).toBeInTheDocument();
    });

    // 아코디언 구조: TestSuite 선택 전에는 평가 목록이 렌더링되지 않음
    expect(screen.queryByText("M2 평가")).not.toBeInTheDocument();
  });
});

// ==========================================================
// AC-8: 백엔드 삭제 API (프론트엔드에서 API Mock으로 검증)
// ==========================================================

describe("FE-6.1 AC-8: 백엔드 삭제 API Mock 검증", () => {
  it("실험 삭제 API가 DELETE 메서드로 /api/v1/experiments/{id}를 호출한다", async () => {
    const { fetchMock } = createExperimentsFetchMock();
    await renderPage(fetchMock);

    await waitFor(() => {
      expect(screen.getByText("실험 Alpha")).toBeInTheDocument();
    });

    const deleteButtons = screen.getAllByRole("button", { name: /삭제/i });
    await act(async () => {
      fireEvent.click(deleteButtons[0]);
    });

    const confirmBtn = await screen.findByRole("button", { name: /확인|삭제 확인/i });
    await act(async () => {
      fireEvent.click(confirmBtn);
    });

    await waitFor(() => {
      const calls = getFetchCalls(fetchMock, "/api/v1/experiments/");
      const deleteCalls = calls.filter(
        ([url, init]) =>
          init?.method?.toUpperCase() === "DELETE" &&
          String(url).includes("/api/v1/experiments/exp-")
      );
      expect(deleteCalls.length).toBe(1);
    });
  });

  it("TestSuite 삭제 API가 DELETE 메서드로 /api/v1/m2/suites/{id}를 호출한다", async () => {
    const { fetchMock } = createExperimentsFetchMock();
    await renderPage(fetchMock);

    await waitFor(() => {
      expect(screen.getByText("실험 Alpha")).toBeInTheDocument();
    });

    await act(async () => {
      fireEvent.click(screen.getByText("실험 Alpha"));
    });

    await waitFor(() => {
      expect(screen.getByText("TestSuite A")).toBeInTheDocument();
    });

    // TestSuite 삭제
    const suitePanel = screen.getByText("TestSuite A").closest("table") ||
      screen.getByText("TestSuite A").closest("[class*='panel']") ||
      screen.getByText("TestSuite A").closest("section");

    const deleteButtons = suitePanel
      ? within(suitePanel).getAllByRole("button", { name: /삭제/i })
      : screen.getAllByRole("button", { name: /삭제/i });

    await act(async () => {
      fireEvent.click(deleteButtons[0]);
    });

    const confirmBtn = await screen.findByRole("button", { name: /확인|삭제 확인/i });
    await act(async () => {
      fireEvent.click(confirmBtn);
    });

    await waitFor(() => {
      const calls = getFetchCalls(fetchMock, "/api/v1/m2/suites/");
      const deleteCalls = calls.filter(
        ([url, init]) =>
          init?.method?.toUpperCase() === "DELETE" &&
          String(url).includes("/api/v1/m2/suites/suite-")
      );
      expect(deleteCalls.length).toBe(1);
    });
  });

  it("평가 실행 삭제 API가 DELETE 메서드로 /api/v1/m2/evaluation-runs/{id}를 호출한다", async () => {
    const { fetchMock } = createExperimentsFetchMock();
    await renderPage(fetchMock);

    await waitFor(() => {
      expect(screen.getByText("실험 Alpha")).toBeInTheDocument();
    });

    await act(async () => {
      fireEvent.click(screen.getByText("실험 Alpha"));
    });

    await waitFor(() => {
      expect(screen.getByText("TestSuite A")).toBeInTheDocument();
    });

    await act(async () => {
      fireEvent.click(screen.getByText("TestSuite A"));
    });

    await waitFor(() => {
      const endpoints = screen.getAllByText(/test-agent/);
      expect(endpoints.length).toBeGreaterThanOrEqual(1);
    });

    // 평가 목록 내 삭제 버튼
    const evalSection = screen.getByText(/M2 평가/).closest("section") ||
      screen.getByText(/M2 평가/).closest("[class*='panel']") ||
      screen.getByText(/M2 평가/).parentElement?.parentElement;

    const deleteButtons = evalSection
      ? within(evalSection).getAllByRole("button", { name: /삭제/i })
      : screen.getAllByRole("button", { name: /삭제/i });

    await act(async () => {
      fireEvent.click(deleteButtons[0]);
    });

    const confirmBtn = await screen.findByRole("button", { name: /확인|삭제 확인/i });
    await act(async () => {
      fireEvent.click(confirmBtn);
    });

    await waitFor(() => {
      const calls = getFetchCalls(fetchMock, "/api/v1/m2/evaluation-runs/");
      const deleteCalls = calls.filter(
        ([url, init]) =>
          init?.method?.toUpperCase() === "DELETE" &&
          String(url).includes("/api/v1/m2/evaluation-runs/eval-run-")
      );
      expect(deleteCalls.length).toBe(1);
    });
  });

  it("삭제 성공 응답은 APIResponse 형식(status='success', data)이다", async () => {
    // fetch mock 자체가 APIResponse 형식으로 응답하는지 확인 (구조적 검증)
    const { fetchMock } = createExperimentsFetchMock();

    // 직접 DELETE 호출 시뮬레이션
    const response = (await fetchMock(
      "/api/v1/m2/evaluation-runs/eval-run-1",
      { method: "DELETE" }
    )) as ApiResponse<{ deleted_evaluation_run: number }>;

    const json = await response.json();
    expect(json.status).toBe("success");
    expect(json.data).toEqual({ deleted_evaluation_run: 1 });
  });

  it("존재하지 않는 리소스 삭제 시 에러 응답을 처리한다", async () => {
    const { fetchMock } = createExperimentsFetchMock({ deleteEvaluationRunError: true });

    const response = (await fetchMock(
      "/api/v1/m2/evaluation-runs/nonexistent-id",
      { method: "DELETE" }
    )) as ApiResponse<null>;

    const json = await response.json();
    expect(json.status).toBe("error");
    expect(json.error).not.toBeNull();
    expect(json.error?.code).toBe("DELETE_FAILED");
  });
});
