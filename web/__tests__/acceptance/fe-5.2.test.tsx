/**
 * FE-5.2: 최적화 결과 대시보드 -- ATDD 인수 테스트
 *
 * AC-1: 최적화 완료 시 리포트 자동 로드
 * AC-2: 요약 MetricCard 4개
 * AC-3: 메트릭별 개선 내역 테이블
 * AC-4: Trial 비교 테이블
 * AC-5: 메트릭별 바 차트 (2열 그리드)
 * AC-6: 약점 영역 + 제안 테스트케이스 테이블
 * AC-7: YAML 다운로드
 *
 * TDD RED phase: 모든 테스트는 ResultsDashboard 컴포넌트가 아직 구현되지 않았으므로 실패한다.
 */

import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import React from "react";

// recharts mock (FE-5.1 패턴 확장 — BarChart, Bar, XAxis, YAxis, Tooltip, CartesianGrid 포함)
vi.mock("recharts", () => ({
  ResponsiveContainer: ({ children }: { children: React.ReactNode }) => (
    <div data-testid="responsive-container">{children}</div>
  ),
  LineChart: ({ children }: { children: React.ReactNode }) => (
    <div data-testid="line-chart">{children}</div>
  ),
  Line: () => <div data-testid="line-series" />,
  BarChart: ({ children, ...props }: { children: React.ReactNode; [key: string]: unknown }) => (
    <div data-testid="bar-chart" data-props={JSON.stringify(props)}>
      {children}
    </div>
  ),
  Bar: (props: { dataKey?: string; [key: string]: unknown }) => (
    <div data-testid="bar-series" data-datakey={props.dataKey} />
  ),
  CartesianGrid: () => null,
  Tooltip: () => null,
  XAxis: (props: { dataKey?: string }) => (
    <div data-testid="x-axis" data-datakey={props.dataKey} />
  ),
  YAxis: () => <div data-testid="y-axis" />,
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

type BlobResponse = {
  ok: boolean;
  status: number;
  blob: () => Promise<Blob>;
};

type FetchMock = ReturnType<typeof vi.fn>;

// ---------- Mock Data: 리포트 응답 ----------

/**
 * 백엔드 OptimizationReportResponse 플랫 구조와 1:1 대응하는 mock 데이터.
 * apiFetch<OptimizationReportResponse>가 data 필드를 직접 반환하므로
 * 이 객체가 getOptimizationReport()의 반환값이 된다.
 */
const MOCK_REPORT_DATA = {
  optimization_run_id: "opt-run-001",
  status: "completed",
  total_trials: 5,
  best_trial_id: 3,
  improvement_rate: 12.5,
  improvement_basis: "m2_baseline" as const,
  baseline_score: 0.7234,
  optimized_score: 0.8138,
  improvement_metric_names: ["faithfulness", "answer_relevancy"],
  improvement_best_metric: "faithfulness",
  per_metric_improvements: [
    { metric: "faithfulness", baseline: 0.7234, optimized: 0.8138, improvement_rate: 12.5 },
    { metric: "answer_relevancy", baseline: 0.6800, optimized: 0.7500, improvement_rate: 10.3 },
    { metric: "context_precision", baseline: 0.6500, optimized: 0.7000, improvement_rate: 7.7 },
  ],
  improvement_reference: "M2 Baseline 평균 점수 0.7234 대비",
  meets_improvement_target: true,
  improvement_target_pct: 5.0,
  node_configs: [
    { node_type: "retrieval", module_type: "bm25", parameters: { top_k: 5 } },
    { node_type: "generator", module_type: "openai_llm", parameters: { model: "gpt-4o-mini", temperature: 0.0 } },
  ],
  candidate_comparisons: [
    {
      node_type: "retrieval",
      module_type: "bm25",
      parameters: { top_k: 5 },
      metric_scores: { faithfulness: 0.81, answer_relevancy: 0.75 },
      primary_metric_name: "faithfulness",
      improvement_vs_worst_pct: 12.5,
      is_selected: true,
    },
  ],
  trial_comparisons: [
    {
      trial_id: 1,
      node_configs: [
        { node_type: "retrieval", module_type: "vectordb", parameters: { top_k: 3, embedding_model: "openai" } },
        { node_type: "generator", module_type: "openai_llm", parameters: { model: "gpt-4o-mini" } },
      ],
      metrics: { faithfulness: 0.65, answer_relevancy: 0.60, context_precision: 0.55 },
      average_score: 0.6000,
      improvement_vs_worst_pct: null,
      duration_seconds: 125.3,
      ragas_duration_seconds: 45.2,
      status: "completed",
      is_selected: false,
    },
    {
      trial_id: 2,
      node_configs: [
        { node_type: "retrieval", module_type: "hybrid_rrf", parameters: { rrf_k: 60, top_k: 5 } },
        { node_type: "generator", module_type: "openai_llm", parameters: { model: "gpt-4o" } },
      ],
      metrics: { faithfulness: 0.78, answer_relevancy: 0.72, context_precision: 0.68 },
      average_score: 0.7500,
      improvement_vs_worst_pct: 25.0,
      duration_seconds: 180.7,
      ragas_duration_seconds: 60.1,
      status: "completed",
      is_selected: false,
    },
    {
      trial_id: 3,
      node_configs: [
        { node_type: "retrieval", module_type: "bm25", parameters: { top_k: 5 } },
        { node_type: "generator", module_type: "openai_llm", parameters: { model: "gpt-4o-mini", temperature: 0.0 } },
      ],
      metrics: { faithfulness: 0.8138, answer_relevancy: 0.75, context_precision: 0.70 },
      average_score: 0.7546,
      improvement_vs_worst_pct: 25.8,
      duration_seconds: 95.0,
      ragas_duration_seconds: 38.5,
      status: "completed",
      is_selected: true,
    },
  ],
  weak_points: [
    {
      area: "context_precision",
      metric_name: "context_precision",
      current_score: 0.70,
      target_score: 0.85,
      description: "검색 정밀도가 목표 대비 낮음",
    },
  ],
  suggested_testcases: [
    {
      test_type: "retrieval_accuracy",
      focus_area: "context_precision",
      description: "검색 결과의 정밀도를 높이는 테스트",
      priority: "high",
    },
  ],
  artifact_path: "s3://tips-arf2/optimizations/opt-run-001/",
  started_at: "2026-03-19T10:00:00Z",
  completed_at: "2026-03-19T10:05:30Z",
};

/** improvement_rate이 null인 리포트 (비교 불가 케이스) */
const MOCK_REPORT_UNAVAILABLE_IMPROVEMENT = {
  ...MOCK_REPORT_DATA,
  improvement_rate: null,
  improvement_basis: "unavailable" as const,
  improvement_best_metric: null,
  improvement_reference: null,
  baseline_score: null,
  optimized_score: null,
  per_metric_improvements: [],
};

/** weak_points/suggested_testcases가 null인 리포트 */
const MOCK_REPORT_NO_FEEDBACK = {
  ...MOCK_REPORT_DATA,
  weak_points: null,
  suggested_testcases: null,
};

/** weak_points/suggested_testcases가 빈 배열인 리포트 */
const MOCK_REPORT_EMPTY_FEEDBACK = {
  ...MOCK_REPORT_DATA,
  weak_points: [],
  suggested_testcases: [],
};

/** Trial이 1개인 리포트 (차트 미렌더링) */
const MOCK_REPORT_SINGLE_TRIAL = {
  ...MOCK_REPORT_DATA,
  total_trials: 1,
  trial_comparisons: [MOCK_REPORT_DATA.trial_comparisons[2]],
};

/** worst_trial 기반 개선 리포트 */
const MOCK_REPORT_WORST_TRIAL_BASIS = {
  ...MOCK_REPORT_DATA,
  improvement_basis: "worst_trial" as const,
  improvement_reference: "최저 Trial (Trial 1) 평균 점수 0.5123 대비",
};

// ---------- Mock Experiments (FE-5.1과 동일) ----------

const MOCK_EXPERIMENTS = [
  {
    id: "exp-1",
    name: "실험 A",
    created_at: "2026-03-01T00:00:00Z",
    updated_at: "2026-03-01T00:00:00Z",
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

function blobSuccessResponse(): Promise<BlobResponse> {
  return Promise.resolve({
    ok: true,
    status: 200,
    blob: () => Promise.resolve(new Blob(["yaml_content"], { type: "application/x-yaml" })),
  });
}

function blobErrorResponse(status = 500): Promise<BlobResponse> {
  return Promise.resolve({
    ok: false,
    status,
    blob: () => Promise.resolve(new Blob()),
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
 * FE-5.2 리포트 대시보드 테스트용 fetch mock.
 *
 * 최적화 페이지 전체를 렌더링하므로, FE-5.1에서 필요한 API도 함께 처리한다.
 * m3Store.optimizationRunId가 설정된 상태에서 렌더링하면
 * ResultsDashboard 컴포넌트가 리포트 API를 호출한다.
 */
function createReportFetchMock(options?: {
  reportData?: typeof MOCK_REPORT_DATA;
  reportError?: boolean;
  downloadError?: boolean;
}) {
  const reportData = options?.reportData ?? MOCK_REPORT_DATA;

  const fetchMock = vi.fn(async (input: string | URL, _init?: RequestInit) => {
    const url = String(input);

    // GET /api/v1/experiments
    if (url.includes("/api/v1/experiments") && !url.includes("/test-suites") && !url.includes("/data-hints")) {
      return apiSuccessResponse({ experiments: MOCK_EXPERIMENTS, total: MOCK_EXPERIMENTS.length });
    }

    // GET /api/v1/m3/pipeline/registry
    if (url.includes("/api/v1/m3/pipeline/registry")) {
      return apiSuccessResponse({ nodes: {}, metrics: {}, baseline_metrics: [] });
    }

    // GET /api/v1/m3/optimization/{id}/report/download (바이너리 — fetch 직접 호출)
    if (url.match(/\/api\/v1\/m3\/optimization\/[^/]+\/report\/download/)) {
      if (options?.downloadError) {
        return blobErrorResponse();
      }
      return blobSuccessResponse();
    }

    // GET /api/v1/m3/optimization/{id}/report
    if (url.match(/\/api\/v1\/m3\/optimization\/[^/]+\/report/)) {
      if (options?.reportError) {
        return apiErrorResponse("REPORT_LOAD_FAILED", "리포트 로드 실패: 서버 오류");
      }
      return apiSuccessResponse(reportData);
    }

    return apiSuccessResponse(null);
  });

  return { fetchMock };
}

/**
 * m3Store에 optimizationRunId를 설정한 뒤 페이지를 렌더링한다.
 * 최적화가 완료된 상태를 시뮬레이션한다.
 */
async function renderWithReport(fetchMock: FetchMock, runId = "opt-run-001") {
  // m3Store에 optimizationRunId를 미리 설정
  const { useM3Store } = await import("@/lib/store/m3Store");
  useM3Store.setState({
    optimizationRunId: runId,
    isOptimizing: false,
    selectedExperimentId: "exp-1",
  });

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
// AC-1: 최적화 완료 시 리포트 자동 로드
// ==========================================================

describe("FE-5.2 AC-1: 최적화 완료 시 리포트 자동 로드", () => {
  it("optimizationRunId가 존재하면 GET /optimization/{id}/report API를 호출한다", async () => {
    const { fetchMock } = createReportFetchMock();
    await renderWithReport(fetchMock);

    await waitFor(() => {
      const reportCalls = getFetchCalls(fetchMock, "/report");
      // /report/download이 아닌 /report만 필터링
      const onlyReportCalls = reportCalls.filter(
        ([url]) => !String(url).includes("/download")
      );
      expect(onlyReportCalls.length).toBeGreaterThanOrEqual(1);
    });
  });

  it("리포트 로드 성공 시 m3Store.reportData에 캐시된다", async () => {
    const { fetchMock } = createReportFetchMock();
    await renderWithReport(fetchMock);

    const { useM3Store } = await import("@/lib/store/m3Store");

    await waitFor(() => {
      const { reportData } = useM3Store.getState();
      expect(reportData).not.toBeNull();
      expect(reportData?.optimization_run_id).toBe("opt-run-001");
    });
  });

  it("API 호출 실패 시 에러 메시지를 표시한다", async () => {
    const { fetchMock } = createReportFetchMock({ reportError: true });
    await renderWithReport(fetchMock);

    await waitFor(() => {
      expect(screen.getByText(/리포트 로드 실패/)).toBeInTheDocument();
    });
  });

  it("optimizationRunId가 없으면 리포트 API를 호출하지 않는다", async () => {
    const { fetchMock } = createReportFetchMock();

    // optimizationRunId를 null로 설정
    const { useM3Store } = await import("@/lib/store/m3Store");
    useM3Store.setState({ optimizationRunId: null });

    vi.stubGlobal("fetch", fetchMock);
    const Page = (await importModule<{ default: React.ComponentType }>("@/app/optimization/page"))
      .default;
    const Wrapper = createQueryWrapper();

    render(
      <Wrapper>
        <Page />
      </Wrapper>
    );

    // 약간의 대기 후에도 /report 호출이 없어야 한다
    await new Promise((r) => setTimeout(r, 500));
    const reportCalls = getFetchCalls(fetchMock, "/report").filter(
      ([url]) => !String(url).includes("/download")
    );
    expect(reportCalls).toHaveLength(0);
  });
});

// ==========================================================
// AC-2: 요약 MetricCard 4개
// ==========================================================

describe("FE-5.2 AC-2: 요약 MetricCard 4개", () => {
  it("총 Trial 수 MetricCard가 표시된다", async () => {
    const { fetchMock } = createReportFetchMock();
    await renderWithReport(fetchMock);

    await waitFor(() => {
      expect(screen.getByText(/총 Trial/i)).toBeInTheDocument();
      expect(screen.getByText("5")).toBeInTheDocument();
    });
  });

  it("최적 Trial ID MetricCard가 'ID 3' 형식으로 표시된다", async () => {
    const { fetchMock } = createReportFetchMock();
    await renderWithReport(fetchMock);

    await waitFor(() => {
      expect(screen.getByText(/최적 Trial/i)).toBeInTheDocument();
      expect(screen.getByText(/ID 3/)).toBeInTheDocument();
    });
  });

  it("best_trial_id가 null이면 '-'로 표시된다", async () => {
    const reportWithNullBest = { ...MOCK_REPORT_DATA, best_trial_id: null };
    const { fetchMock } = createReportFetchMock({ reportData: reportWithNullBest });
    await renderWithReport(fetchMock);

    await waitFor(() => {
      expect(screen.getByText(/최적 Trial/i)).toBeInTheDocument();
    });

    // 최적 Trial ID가 "-"로 표시
    const trialCard = screen.getByText(/최적 Trial/i).closest("div")?.parentElement;
    expect(trialCard).toBeTruthy();
    expect(within(trialCard!).getByText("-")).toBeInTheDocument();
  });

  it("최대 성능 개선율이 '12.5% (faithfulness)' 형식으로 표시된다", async () => {
    const { fetchMock } = createReportFetchMock();
    await renderWithReport(fetchMock);

    await waitFor(() => {
      expect(screen.getByText(/최대 성능 개선율|성능 개선/i)).toBeInTheDocument();
      expect(screen.getByText(/12\.5%.*faithfulness/)).toBeInTheDocument();
    });
  });

  it("improvement_rate이 null이면 '-'과 경고 메시지를 표시한다", async () => {
    const { fetchMock } = createReportFetchMock({ reportData: MOCK_REPORT_UNAVAILABLE_IMPROVEMENT });
    await renderWithReport(fetchMock);

    await waitFor(() => {
      expect(
        screen.getByText(/비교 불가.*baseline.*비교 가능한.*메트릭이 없어.*성능 개선율을 계산할 수 없습니다/i)
      ).toBeInTheDocument();
    });
  });

  it("총 소요 시간이 'N분 N초' 형식으로 표시된다", async () => {
    // started_at ~ completed_at = 5분 30초
    const { fetchMock } = createReportFetchMock();
    await renderWithReport(fetchMock);

    await waitFor(() => {
      expect(screen.getByText(/총 소요 시간|소요 시간/i)).toBeInTheDocument();
      expect(screen.getByText(/5분 30초/)).toBeInTheDocument();
    });
  });

  it("started_at/completed_at이 null이면 소요 시간이 '-'로 표시된다", async () => {
    const reportNoTime = { ...MOCK_REPORT_DATA, started_at: null, completed_at: null };
    const { fetchMock } = createReportFetchMock({ reportData: reportNoTime });
    await renderWithReport(fetchMock);

    await waitFor(() => {
      expect(screen.getByText(/총 소요 시간|소요 시간/i)).toBeInTheDocument();
    });

    const timeCard = screen.getByText(/총 소요 시간|소요 시간/i).closest("div")?.parentElement;
    expect(timeCard).toBeTruthy();
    expect(within(timeCard!).getByText("-")).toBeInTheDocument();
  });

  it("improvement_reference 캡션이 MetricCard 하단에 표시된다", async () => {
    const { fetchMock } = createReportFetchMock();
    await renderWithReport(fetchMock);

    await waitFor(() => {
      expect(screen.getByText(/M2 Baseline 평균 점수 0\.7234 대비/)).toBeInTheDocument();
    });
  });

  it("trial_comparisons가 있으면 파이프라인/RAG 평가 시간 추가 MetricCard가 표시된다", async () => {
    const { fetchMock } = createReportFetchMock();
    await renderWithReport(fetchMock);

    await waitFor(() => {
      // 파이프라인 실행 시간 (최대) — max(125.3, 180.7, 95.0) = 180.7초 ≈ 3분 0초
      expect(screen.getByText(/파이프라인 실행 시간/i)).toBeInTheDocument();
      // RAG 평가 시간 (최대) — max(45.2, 60.1, 38.5) = 60.1초 ≈ 1분 0초
      expect(screen.getByText(/RAG 평가 시간/i)).toBeInTheDocument();
    });
  });
});

// ==========================================================
// AC-3: 메트릭별 개선 내역 테이블
// ==========================================================

describe("FE-5.2 AC-3: 메트릭별 개선 내역 테이블", () => {
  it("접을 수 있는(expandable) 테이블이 기본 열린 상태로 표시된다", async () => {
    const { fetchMock } = createReportFetchMock();
    await renderWithReport(fetchMock);

    await waitFor(() => {
      // details/summary 또는 커스텀 확장 UI
      expect(screen.getByText(/메트릭별 개선 내역/i)).toBeInTheDocument();
    });

    // 기본 열린 상태: per_metric_improvements 데이터가 보여야 함
    expect(screen.getAllByText("faithfulness").length).toBeGreaterThanOrEqual(1);
    expect(screen.getAllByText("answer_relevancy").length).toBeGreaterThanOrEqual(1);
    expect(screen.getAllByText("context_precision").length).toBeGreaterThanOrEqual(1);
  });

  it("improvement_basis가 m2_baseline일 때 basis_label이 'M2 Baseline'으로 표시된다", async () => {
    const { fetchMock } = createReportFetchMock();
    await renderWithReport(fetchMock);

    await waitFor(() => {
      expect(screen.getByText(/M2 Baseline/)).toBeInTheDocument();
    });
  });

  it("improvement_basis가 worst_trial일 때 basis_label이 '최저 Trial'로 표시된다", async () => {
    const { fetchMock } = createReportFetchMock({ reportData: MOCK_REPORT_WORST_TRIAL_BASIS });
    await renderWithReport(fetchMock);

    await waitFor(() => {
      expect(screen.getByText(/최저 Trial/)).toBeInTheDocument();
    });
  });

  it("baseline/optimized 값이 소수점 4자리(.4f)로 표시된다", async () => {
    const { fetchMock } = createReportFetchMock();
    await renderWithReport(fetchMock);

    await waitFor(() => {
      // faithfulness baseline: 0.7234 → "0.7234"
      expect(screen.getByText("0.7234")).toBeInTheDocument();
      // faithfulness optimized: 0.8138 → "0.8138"
      expect(screen.getByText("0.8138")).toBeInTheDocument();
    });
  });

  it("개선율이 '+/-N.1%' 형식으로 표시된다", async () => {
    const { fetchMock } = createReportFetchMock();
    await renderWithReport(fetchMock);

    await waitFor(() => {
      // faithfulness improvement_rate: 12.5 → "+12.5%"
      expect(screen.getByText(/\+12\.5%/)).toBeInTheDocument();
      // answer_relevancy improvement_rate: 10.3 → "+10.3%"
      expect(screen.getByText(/\+10\.3%/)).toBeInTheDocument();
    });
  });

  it("improvement_basis가 unavailable이면 안내 메시지를 표시한다", async () => {
    const { fetchMock } = createReportFetchMock({ reportData: MOCK_REPORT_UNAVAILABLE_IMPROVEMENT });
    await renderWithReport(fetchMock);

    await waitFor(() => {
      expect(
        screen.getByText(/비교 가능한 메트릭이 없어 메트릭별 개선 내역을 표시할 수 없습니다/)
      ).toBeInTheDocument();
    });
  });

  it("컬럼 헤더: 메트릭명, Baseline, 최적 Trial, 개선율이 있다", async () => {
    const { fetchMock } = createReportFetchMock();
    await renderWithReport(fetchMock);

    await waitFor(() => {
      expect(screen.getByRole("columnheader", { name: /메트릭명/ })).toBeInTheDocument();
      expect(screen.getByRole("columnheader", { name: /Baseline/i })).toBeInTheDocument();
      expect(screen.getByRole("columnheader", { name: /최적화 후/i })).toBeInTheDocument();
      expect(screen.getByRole("columnheader", { name: /개선율/i })).toBeInTheDocument();
    });
  });
});

// ==========================================================
// AC-4: Trial 비교 테이블
// ==========================================================

describe("FE-5.2 AC-4: Trial 비교 테이블", () => {
  it("'Trial별 조합 비교' 테이블 제목이 표시된다", async () => {
    const { fetchMock } = createReportFetchMock();
    await renderWithReport(fetchMock);

    await waitFor(() => {
      expect(screen.getByText(/Trial별 조합 비교/)).toBeInTheDocument();
    });
  });

  it("테이블 상단에 안내 캡션이 표시된다", async () => {
    const { fetchMock } = createReportFetchMock();
    await renderWithReport(fetchMock);

    await waitFor(() => {
      expect(
        screen.getByText(/아래 표는 이번 최적화에서 실제로 평가된 Trial 결과입니다/)
      ).toBeInTheDocument();
    });
  });

  it("3개 Trial의 ID가 모두 표시된다", async () => {
    const { fetchMock } = createReportFetchMock();
    await renderWithReport(fetchMock);

    await waitFor(() => {
      // Trial ID 1, 2, 3
      const allCells = screen.getAllByRole("cell");
      const trialIds = allCells.filter(
        (cell) => cell.textContent === "1" || cell.textContent === "2" || cell.textContent === "3"
      );
      expect(trialIds.length).toBeGreaterThanOrEqual(3);
    });
  });

  it("노드 조합이 영문 그대로 파이프(|) 구분으로 표시된다", async () => {
    const { fetchMock } = createReportFetchMock();
    await renderWithReport(fetchMock);

    await waitFor(() => {
      // Trial 1: retrieval: vectordb | generator: openai_llm
      expect(screen.getByText(/retrieval.*vectordb/)).toBeInTheDocument();
      // Trial 2: retrieval: hybrid_rrf | generator: openai_llm
      expect(screen.getByText(/retrieval.*hybrid_rrf/)).toBeInTheDocument();
    });
  });

  it("최종 평가용 메트릭과 참고용 메트릭이 분리되어 표시된다", async () => {
    const { fetchMock } = createReportFetchMock();
    await renderWithReport(fetchMock);

    await waitFor(() => {
      // improvement_metric_names = ["faithfulness", "answer_relevancy"]
      // 이 메트릭들이 "최종 평가용 메트릭" 컬럼에 표시
      // context_precision은 "참고용 메트릭" 컬럼에 표시
      expect(screen.getByText(/최종 평가용|선택 기준/i)).toBeInTheDocument();
      expect(screen.getByText(/참고용/i)).toBeInTheDocument();
    });
  });

  it("average_score가 소수점 4자리로 표시된다", async () => {
    const { fetchMock } = createReportFetchMock();
    await renderWithReport(fetchMock);

    await waitFor(() => {
      // Trial 3 average_score: 0.7546
      expect(screen.getByText("0.7546")).toBeInTheDocument();
      // Trial 1 average_score: 0.6000
      expect(screen.getByText("0.6000")).toBeInTheDocument();
    });
  });

  it("improvement_vs_worst_pct가 null이면 '-'로 표시된다", async () => {
    const { fetchMock } = createReportFetchMock();
    await renderWithReport(fetchMock);

    // Trial 1의 improvement_vs_worst_pct가 null
    // 해당 셀에 "-"가 표시되어야 한다
    await waitFor(() => {
      const allCells = screen.getAllByRole("cell");
      const dashCells = allCells.filter((cell) => cell.textContent === "-");
      expect(dashCells.length).toBeGreaterThanOrEqual(1);
    });
  });

  it("duration_seconds가 분/초 형식으로 변환되어 표시된다", async () => {
    const { fetchMock } = createReportFetchMock();
    await renderWithReport(fetchMock);

    await waitFor(() => {
      // Trial 2 duration_seconds: 180.7 → "3분 0초"
      expect(screen.getByText(/3분 0초/)).toBeInTheDocument();
    });
  });

  it("ragas_duration_seconds가 0이면 '-'로 표시된다", async () => {
    const reportWithZeroRagas = {
      ...MOCK_REPORT_DATA,
      trial_comparisons: [
        {
          ...MOCK_REPORT_DATA.trial_comparisons[0],
          ragas_duration_seconds: 0,
        },
      ],
    };
    const { fetchMock } = createReportFetchMock({ reportData: reportWithZeroRagas });
    await renderWithReport(fetchMock);

    await waitFor(() => {
      // ragas_duration_seconds === 0 → "-"
      const allCells = screen.getAllByRole("cell");
      const dashCells = allCells.filter((cell) => cell.textContent === "-");
      expect(dashCells.length).toBeGreaterThanOrEqual(1);
    });
  });

  it("is_selected === true인 Trial은 '선택됨'으로 표시된다", async () => {
    const { fetchMock } = createReportFetchMock();
    await renderWithReport(fetchMock);

    await waitFor(() => {
      expect(screen.getByText("선택됨")).toBeInTheDocument();
    });
  });

  it("is_selected === false인 Trial은 '-'로 표시된다", async () => {
    const { fetchMock } = createReportFetchMock();
    await renderWithReport(fetchMock);

    // is_selected가 false인 Trial이 2개 있으므로 "-"가 최소 2개 이상
    await waitFor(() => {
      const allCells = screen.getAllByRole("cell");
      const dashCells = allCells.filter((cell) => cell.textContent === "-");
      expect(dashCells.length).toBeGreaterThanOrEqual(2);
    });
  });
});

// ==========================================================
// AC-5: 메트릭별 바 차트 (2열 그리드)
// ==========================================================

describe("FE-5.2 AC-5: 메트릭별 바 차트 (2열 그리드)", () => {
  it("'메트릭별 Trial 점수 비교' 서브헤더가 표시된다", async () => {
    const { fetchMock } = createReportFetchMock();
    await renderWithReport(fetchMock);

    await waitFor(() => {
      expect(screen.getByText(/메트릭별 Trial 점수 비교/)).toBeInTheDocument();
    });
  });

  it("각 메트릭에 대해 BarChart가 생성된다", async () => {
    const { fetchMock } = createReportFetchMock();
    await renderWithReport(fetchMock);

    await waitFor(() => {
      // 3개 메트릭(faithfulness, answer_relevancy, context_precision) → 3개 BarChart
      const barCharts = screen.getAllByTestId("bar-chart");
      expect(barCharts.length).toBe(3);
    });
  });

  it("차트들이 2열 그리드로 배치된다", async () => {
    const { fetchMock } = createReportFetchMock();
    await renderWithReport(fetchMock);

    await waitFor(() => {
      const barCharts = screen.getAllByTestId("bar-chart");
      expect(barCharts.length).toBeGreaterThanOrEqual(2);

      // 2열 그리드 컨테이너 확인
      const gridContainer = barCharts[0].closest(".grid");
      expect(gridContainer).toBeTruthy();
      expect(gridContainer?.classList.contains("grid-cols-2")).toBe(true);
    });
  });

  it("차트 제목에 메트릭명이 표시된다", async () => {
    const { fetchMock } = createReportFetchMock();
    await renderWithReport(fetchMock);

    await waitFor(() => {
      // 각 차트 영역에 메트릭명이 제목으로 표시
      const chartSection = screen.getByText(/메트릭별 Trial 점수 비교/).parentElement;
      expect(chartSection).toBeTruthy();
      expect(within(chartSection!).getByText("faithfulness")).toBeInTheDocument();
      expect(within(chartSection!).getByText("answer_relevancy")).toBeInTheDocument();
      expect(within(chartSection!).getByText("context_precision")).toBeInTheDocument();
    });
  });

  it("Trial이 1개일 때는 차트 섹션 자체를 렌더링하지 않는다", async () => {
    const { fetchMock } = createReportFetchMock({ reportData: MOCK_REPORT_SINGLE_TRIAL });
    await renderWithReport(fetchMock);

    // 리포트 데이터가 로드될 때까지 대기
    await waitFor(() => {
      expect(screen.getByText(/총 Trial/i)).toBeInTheDocument();
    });

    // BarChart가 없어야 한다
    expect(screen.queryAllByTestId("bar-chart")).toHaveLength(0);
    // "메트릭별 Trial 점수 비교" 서브헤더도 없어야 한다
    expect(screen.queryByText(/메트릭별 Trial 점수 비교/)).not.toBeInTheDocument();
  });
});

// ==========================================================
// AC-6: 약점 영역 + 제안 테스트케이스 테이블
// ==========================================================

describe("FE-5.2 AC-6: 약점 영역 + 제안 테스트케이스 테이블", () => {
  it("피드백 캡션이 표시된다", async () => {
    const { fetchMock } = createReportFetchMock();
    await renderWithReport(fetchMock);

    await waitFor(() => {
      expect(
        screen.getByText(/아래 피드백은 최종 Trial 기준 결과입니다/)
      ).toBeInTheDocument();
    });
  });

  it("약점 테이블에 영역/메트릭/현재 점수/목표 점수/설명 컬럼이 있다", async () => {
    const { fetchMock } = createReportFetchMock();
    await renderWithReport(fetchMock);

    await waitFor(() => {
      expect(screen.getByText(/영역/)).toBeInTheDocument();
      // "현재 점수", "목표 점수" — getAllByText 사용 (여러 곳에서 나올 수 있으므로)
      expect(screen.getAllByText(/현재 점수/).length).toBeGreaterThanOrEqual(1);
      expect(screen.getAllByText(/목표 점수/).length).toBeGreaterThanOrEqual(1);
    });
  });

  it("약점 데이터가 테이블에 렌더링된다", async () => {
    const { fetchMock } = createReportFetchMock();
    await renderWithReport(fetchMock);

    await waitFor(() => {
      expect(screen.getAllByText("context_precision").length).toBeGreaterThanOrEqual(1);
      expect(screen.getByText(/검색 정밀도가 목표 대비 낮음/)).toBeInTheDocument();
      expect(screen.getByText("0.70")).toBeInTheDocument();
      expect(screen.getByText("0.85")).toBeInTheDocument();
    });
  });

  it("제안 테스트케이스 테이블에 테스트 유형/집중 영역/설명/우선순위 컬럼이 있다", async () => {
    const { fetchMock } = createReportFetchMock();
    await renderWithReport(fetchMock);

    await waitFor(() => {
      expect(screen.getByText(/테스트 유형/)).toBeInTheDocument();
      expect(screen.getByText(/집중 영역/)).toBeInTheDocument();
      expect(screen.getByText(/우선순위/)).toBeInTheDocument();
    });
  });

  it("제안 테스트케이스 데이터가 테이블에 렌더링된다", async () => {
    const { fetchMock } = createReportFetchMock();
    await renderWithReport(fetchMock);

    await waitFor(() => {
      expect(screen.getByText("retrieval_accuracy")).toBeInTheDocument();
      expect(screen.getByText(/검색 결과의 정밀도를 높이는 테스트/)).toBeInTheDocument();
      expect(screen.getByText("high")).toBeInTheDocument();
    });
  });

  it("weak_points/suggested_testcases가 null이면 섹션 전체를 숨긴다", async () => {
    const { fetchMock } = createReportFetchMock({ reportData: MOCK_REPORT_NO_FEEDBACK });
    await renderWithReport(fetchMock);

    // 리포트 데이터가 로드될 때까지 대기
    await waitFor(() => {
      expect(screen.getByText(/총 Trial/i)).toBeInTheDocument();
    });

    // 피드백 캡션이 없어야 한다
    expect(
      screen.queryByText(/아래 피드백은 최종 Trial 기준 결과입니다/)
    ).not.toBeInTheDocument();
  });

  it("빈 배열이면 '추가 피드백이 생성되지 않았습니다' 안내를 표시한다", async () => {
    const { fetchMock } = createReportFetchMock({ reportData: MOCK_REPORT_EMPTY_FEEDBACK });
    await renderWithReport(fetchMock);

    await waitFor(() => {
      expect(
        screen.getByText(/최종 Trial 기준으로 추가 피드백이 생성되지 않았습니다/)
      ).toBeInTheDocument();
    });
  });
});

// ==========================================================
// AC-7: 최적 설정 YAML 다운로드
// ==========================================================

describe("FE-5.2 AC-7: 최적 설정 YAML 다운로드", () => {
  it("'최적 설정 YAML 다운로드' 버튼이 표시된다", async () => {
    const { fetchMock } = createReportFetchMock();
    await renderWithReport(fetchMock);

    await waitFor(() => {
      expect(
        screen.getByRole("button", { name: /최적 설정 YAML 다운로드|YAML 다운로드/i })
      ).toBeInTheDocument();
    });
  });

  it("버튼 클릭 시 download API를 호출한다", async () => {
    const { fetchMock } = createReportFetchMock();
    await renderWithReport(fetchMock);

    const downloadBtn = await screen.findByRole("button", {
      name: /최적 설정 YAML 다운로드|YAML 다운로드/i,
    });

    // URL.createObjectURL + <a> click을 위한 mock
    const createObjectURLMock = vi.fn(() => "blob:http://localhost/fake-url");
    const revokeObjectURLMock = vi.fn();
    vi.stubGlobal("URL", {
      ...URL,
      createObjectURL: createObjectURLMock,
      revokeObjectURL: revokeObjectURLMock,
    });

    await act(async () => {
      fireEvent.click(downloadBtn);
      await Promise.resolve();
    });

    await waitFor(() => {
      const downloadCalls = getFetchCalls(fetchMock, "/report/download");
      expect(downloadCalls.length).toBeGreaterThanOrEqual(1);
    });
  });

  it("다운로드 실패 시 에러 토스트를 표시한다", async () => {
    const { fetchMock } = createReportFetchMock({ downloadError: true });
    await renderWithReport(fetchMock);

    const downloadBtn = await screen.findByRole("button", {
      name: /최적 설정 YAML 다운로드|YAML 다운로드/i,
    });

    await act(async () => {
      fireEvent.click(downloadBtn);
      await Promise.resolve();
    });

    await waitFor(() => {
      // 에러 토스트 또는 에러 메시지
      expect(
        screen.getByText(/다운로드 실패|에러|오류/i)
      ).toBeInTheDocument();
    });
  });

  it("다운로드 파일명이 'best_config_{id}.yaml' 형식이다", async () => {
    const { fetchMock } = createReportFetchMock();
    await renderWithReport(fetchMock);

    const downloadBtn = await screen.findByRole("button", {
      name: /최적 설정 YAML 다운로드|YAML 다운로드/i,
    });

    // <a> 요소의 download 속성을 캡처하기 위한 mock
    const anchorClickMock = vi.fn();
    const createElementSpy = vi.spyOn(document, "createElement");

    const createObjectURLMock = vi.fn(() => "blob:http://localhost/fake-url");
    const revokeObjectURLMock = vi.fn();
    vi.stubGlobal("URL", {
      ...URL,
      createObjectURL: createObjectURLMock,
      revokeObjectURL: revokeObjectURLMock,
    });

    await act(async () => {
      fireEvent.click(downloadBtn);
      await Promise.resolve();
    });

    await waitFor(() => {
      // <a> 요소가 생성되었는지 확인
      const anchorCalls = createElementSpy.mock.calls.filter(
        ([tag]) => tag === "a"
      );
      expect(anchorCalls.length).toBeGreaterThanOrEqual(1);
    });

    // 생성된 <a> 태그의 download 속성이 올바른 파일명인지 확인
    const anchorCalls = createElementSpy.mock.results.filter(
      (_result, idx) => createElementSpy.mock.calls[idx][0] === "a"
    );
    if (anchorCalls.length > 0) {
      const anchor = anchorCalls[anchorCalls.length - 1].value as HTMLAnchorElement;
      expect(anchor.download).toBe("best_config_opt-run-001.yaml");
    }
  });
});
