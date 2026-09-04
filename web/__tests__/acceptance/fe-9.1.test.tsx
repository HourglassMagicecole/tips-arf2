/**
 * Story 9.1: M1 데이터 생성 페이지 성능 평가 탭 (수동 라운드 진행) — ATDD 인수 테스트
 *
 * AC-1:  탭 기반 페이지 구조 전환
 * AC-2:  성능 평가 — 설정 UI
 * AC-3:  성능 평가 — 시드 데이터 라운드 로빈
 * AC-4:  성능 평가 — QA 생성 및 테스트케이스 표시
 * AC-5:  성능 평가 — 벤치마크 실행 및 F1 측정
 * AC-6:  성능 평가 — 다음 라운드 진행
 * AC-7:  성능 평가 — MetricCard (지표 카드)
 * AC-8:  성능 평가 — MetricTrendChart (추이 차트)
 * AC-9:  성능 평가 — MetricStatsTable (통계 테이블)
 * AC-10: 측정 초기화 및 CSV 다운로드
 * AC-11: 기존 기능 회귀 방지
 *
 * Mock 허용: API 호출 (fetch mock)
 * Mock 금지: 순수 유틸 함수, Zustand store 내부 로직, scoring 컴포넌트
 */

import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
import {
  act,
  fireEvent,
  render,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import React from "react";

// ========== recharts mock (차트 라이브러리는 jsdom에서 렌더링 불가) ==========

vi.mock("recharts", () => ({
  ResponsiveContainer: ({ children }: { children: React.ReactNode }) => (
    <div data-testid="responsive-container">{children}</div>
  ),
  LineChart: ({
    children,
    data,
  }: {
    children: React.ReactNode;
    data?: unknown[];
  }) => (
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

// ========== Types ==========

type FetchMock = ReturnType<typeof vi.fn>;

// ========== Helpers ==========

function apiSuccess<T>(data: T) {
  return {
    ok: true,
    status: 200,
    json: () =>
      Promise.resolve({
        status: "success" as const,
        data,
        error: null,
        metadata: null,
      }),
    headers: new Headers({ "content-type": "application/json" }),
  };
}

function createQueryClient() {
  return new QueryClient({
    defaultOptions: {
      queries: { retry: false, gcTime: 0 },
      mutations: { retry: false },
    },
  });
}

function Wrapper({ children }: { children: React.ReactNode }) {
  const qc = createQueryClient();
  return <QueryClientProvider client={qc}>{children}</QueryClientProvider>;
}

/** generateTestCases 백엔드 응답 (중첩 구조) */
function makeBackendGenerationResponse(numCases = 3) {
  return {
    test_cases: Array.from({ length: numCases }, (_, i) => ({
      id: `tc-${i}`,
      input: { query: `질문 ${i}`, context: [] },
      expected_output: { response: `답변 ${i}`, retrieval_gt: [] },
      metadata: { difficulty: "medium", domain: "test" },
      validation_status: "PENDING",
    })),
    total_generated: numCases,
    generation_time_seconds: 1.5,
    llm_time_seconds: 1.0,
    estimated_cost_usd: 0.01,
    system_prompt: null,
  };
}

/** runBenchmark 백엔드 응답 */
function makeBenchmarkResponse(f1 = 0.92) {
  return {
    precision: 0.95,
    recall: 0.89,
    f1,
    meets_nfr: f1 >= 0.9,
    total: 3,
    true_positive: 2,
    false_positive: 0,
    true_negative: 1,
    false_negative: 0,
    predicted_labels: ["PASSED", "PASSED", "FAILED"],
  };
}

// =====================================================================
// PART A: 순수 로직 함수 — Unit Tests
// =====================================================================

describe("9.1-UNIT: m1PerfUtils 순수 함수", () => {
  // ── AC-3: getSeedForRound 라운드 로빈 ──

  describe("getSeedForRound (AC-3)", () => {
    // NOTE: 이 함수는 web/lib/utils/m1PerfUtils.ts에 구현 예정
    // import 경로: @/lib/utils/m1PerfUtils

    it("9.1-UNIT-001: 빈 배열이면 null 반환", async () => {
      const { getSeedForRound } = await import("@/lib/utils/m1PerfUtils");
      expect(getSeedForRound([], 0)).toBeNull();
      expect(getSeedForRound([], 5)).toBeNull();
    });

    it("9.1-UNIT-002: 단일 파일이면 항상 같은 파일 반환", async () => {
      const { getSeedForRound } = await import("@/lib/utils/m1PerfUtils");
      const files = [{ name: "A.csv", s3_path: "s3://a" }];
      expect(getSeedForRound(files, 0)).toEqual(files[0]);
      expect(getSeedForRound(files, 1)).toEqual(files[0]);
      expect(getSeedForRound(files, 99)).toEqual(files[0]);
    });

    it("9.1-UNIT-003: 3개 파일에서 5라운드 라운드 로빈 (A,B,C,A,B)", async () => {
      const { getSeedForRound } = await import("@/lib/utils/m1PerfUtils");
      const files = [
        { name: "A.csv", s3_path: "s3://a" },
        { name: "B.csv", s3_path: "s3://b" },
        { name: "C.csv", s3_path: "s3://c" },
      ];
      expect(getSeedForRound(files, 0)?.name).toBe("A.csv");
      expect(getSeedForRound(files, 1)?.name).toBe("B.csv");
      expect(getSeedForRound(files, 2)?.name).toBe("C.csv");
      expect(getSeedForRound(files, 3)?.name).toBe("A.csv");
      expect(getSeedForRound(files, 4)?.name).toBe("B.csv");
    });

    it("9.1-UNIT-004: roundIndex % files.length 공식 검증", async () => {
      const { getSeedForRound } = await import("@/lib/utils/m1PerfUtils");
      const files = [
        { name: "X", s3_path: "s3://x" },
        { name: "Y", s3_path: "s3://y" },
      ];
      for (let i = 0; i < 10; i++) {
        expect(getSeedForRound(files, i)).toEqual(files[i % files.length]);
      }
    });
  });

  // ── AC-7, AC-9: calcMetricStats 통계 계산 ──

  describe("calcMetricStats (AC-7, AC-9)", () => {
    it("9.1-UNIT-005: 빈 배열이면 count=0, passed=false", async () => {
      const { calcStats } = await import("@/lib/utils/scoringUtils");
      const stats = calcStats([]);
      expect(stats.count).toBe(0);
      expect(stats.passed).toBe(false);
    });

    it("9.1-UNIT-006: 단일 측정값 통계 계산", async () => {
      const { calcStats, getDefinitionsByModule } = await import(
        "@/lib/utils/scoringUtils"
      );
      const m1Defs = getDefinitionsByModule("M1");
      const speedDef = m1Defs.find((d) => d.key === "m1_generation_speed");

      const stats = calcStats([{ round: 1, value: 250 }], speedDef);
      expect(stats.mean).toBe(250);
      expect(stats.min).toBe(250);
      expect(stats.max).toBe(250);
      expect(stats.std).toBe(0);
      expect(stats.count).toBe(1);
      // 250 <= 300 -> passed
      expect(stats.passed).toBe(true);
    });

    it("9.1-UNIT-007: 다중 측정값 평균/최소/최대/표준편차 계산", async () => {
      const { calcStats } = await import("@/lib/utils/scoringUtils");
      const measurements = [
        { round: 1, value: 200 },
        { round: 2, value: 300 },
        { round: 3, value: 400 },
      ];
      const stats = calcStats(measurements);
      expect(stats.mean).toBe(300);
      expect(stats.min).toBe(200);
      expect(stats.max).toBe(400);
      expect(stats.count).toBe(3);
      // 모집단 표준편차: sqrt(((200-300)^2 + (300-300)^2 + (400-300)^2) / 3) = sqrt(20000/3) ≈ 81.65
      expect(stats.std).toBeCloseTo(81.65, 1);
    });

    it("9.1-UNIT-008: lower_is_better 방향 — 평균 <= target이면 통과", async () => {
      const { calcStats, getDefinitionsByModule } = await import(
        "@/lib/utils/scoringUtils"
      );
      const speedDef = getDefinitionsByModule("M1").find(
        (d) => d.key === "m1_generation_speed"
      )!;
      // target=300, direction=lower_is_better
      expect(
        calcStats([{ round: 1, value: 300 }], speedDef).passed
      ).toBe(true);
      expect(
        calcStats([{ round: 1, value: 301 }], speedDef).passed
      ).toBe(false);
    });

    it("9.1-UNIT-009: higher_is_better 방향 — 평균 >= target이면 통과", async () => {
      const { calcStats, getDefinitionsByModule } = await import(
        "@/lib/utils/scoringUtils"
      );
      const accDef = getDefinitionsByModule("M1").find(
        (d) => d.key === "m1_validation_accuracy"
      )!;
      // target=0.9, direction=higher_is_better
      expect(
        calcStats([{ round: 1, value: 0.9 }], accDef).passed
      ).toBe(true);
      expect(
        calcStats([{ round: 1, value: 0.89 }], accDef).passed
      ).toBe(false);
    });
  });

  // ── AC-10: measurementsToCsv CSV 변환 ──

  describe("measurementsToCsv (AC-10)", () => {
    it("9.1-UNIT-010: BOM 포함 확인", async () => {
      const { measurementsToCsv } = await import("@/lib/utils/m1PerfUtils");
      const csv = measurementsToCsv([], []);
      expect(csv.startsWith("\uFEFF")).toBe(true);
    });

    it("9.1-UNIT-011: 헤더 행 포함 (회차, 생성 소요 시간, F1 Score)", async () => {
      const { measurementsToCsv, M1_SPEED_LABEL } = await import("@/lib/utils/m1PerfUtils");
      const csv = measurementsToCsv([], []);
      const lines = csv.replace("\uFEFF", "").split("\n");
      expect(lines[0]).toContain("회차");
      expect(lines[0]).toContain(M1_SPEED_LABEL);
      expect(lines[0]).toContain("F1 Score");
    });

    it("9.1-UNIT-011b: 속도 라벨이 LLM 제외임을 명시한다", async () => {
      const { M1_SPEED_LABEL } = await import("@/lib/utils/m1PerfUtils");
      // 기술목표 1-1은 "LLM 호출시간 제외" 기준이므로 라벨만 봐도 정의가 드러나야 한다.
      expect(M1_SPEED_LABEL).toContain("LLM 제외");
    });

    it("9.1-UNIT-011c: 라벨에 쉼표가 있어도 CSV 컬럼 수가 3개로 유지된다", async () => {
      const { measurementsToCsv } = await import("@/lib/utils/m1PerfUtils");
      const csv = measurementsToCsv([{ round: 1, value: 250.12 }], [{ round: 1, value: 0.95 }]);
      const lines = csv.replace("\uFEFF", "").split("\n");
      // 따옴표로 감싼 필드 안의 쉼표는 구분자가 아니다 → 헤더도 데이터도 3컬럼
      const splitCsvRow = (row: string) =>
        row.match(/("([^"]*)"|[^,]*)(,|$)/g)!.filter((t, i, arr) => i < arr.length - 1 || t !== "");
      expect(splitCsvRow(lines[0])).toHaveLength(3);
      expect(splitCsvRow(lines[1])).toHaveLength(3);
    });

    it("9.1-UNIT-012: 데이터 행 올바른 포맷", async () => {
      const { measurementsToCsv } = await import("@/lib/utils/m1PerfUtils");
      const speed = [
        { round: 1, value: 250.12 },
        { round: 2, value: 310.56 },
      ];
      const accuracy = [
        { round: 1, value: 0.92 },
        { round: 2, value: 0.88 },
      ];
      const csv = measurementsToCsv(speed, accuracy);
      const lines = csv.replace("\uFEFF", "").split("\n");
      // 헤더 + 2 데이터 행
      expect(lines.length).toBeGreaterThanOrEqual(3);
      expect(lines[1]).toContain("1");
      expect(lines[1]).toContain("250");
      expect(lines[2]).toContain("2");
    });

    it("9.1-UNIT-013: 빈 측정 데이터 — 헤더만 출력", async () => {
      const { measurementsToCsv } = await import("@/lib/utils/m1PerfUtils");
      const csv = measurementsToCsv([], []);
      const lines = csv
        .replace("\uFEFF", "")
        .split("\n")
        .filter((l) => l.trim() !== "");
      expect(lines.length).toBe(1); // 헤더만
    });
  });
});

// =====================================================================
// PART B: Zustand Store — m1PerfStore
// =====================================================================

describe("9.1-STORE: m1PerfStore 상태 관리", () => {
  // m1PerfStore는 web/lib/store/m1PerfStore.ts에 구현 예정

  beforeEach(async () => {
    // store reset
    try {
      const { useM1PerfStore } = await import("@/lib/store/m1PerfStore");
      useM1PerfStore.getState().reset();
    } catch {
      // store가 아직 없으면 무시
    }
  });

  it("9.1-STORE-001: 초기 상태값 검증", async () => {
    const { useM1PerfStore } = await import("@/lib/store/m1PerfStore");
    const state = useM1PerfStore.getState();

    expect(state.numRounds).toBe(10);
    expect(state.numQuestions).toBe(5);
    expect(state.currentRound).toBe(0);
    expect(state.roundTestCases).toBeNull();
    expect(state.roundSpeed).toBeNull();
    expect(state.benchmarkDone).toBe(false);
    expect(state.isRunning).toBe(false);
    expect(state.measurements).toEqual({ speed: [], accuracy: [] });
    expect(state.errors).toBe(0);
  });

  it("9.1-STORE-002: startMeasurement — currentRound=1, measurements 초기화", async () => {
    const { useM1PerfStore } = await import("@/lib/store/m1PerfStore");

    act(() => {
      useM1PerfStore.getState().startMeasurement();
    });

    const state = useM1PerfStore.getState();
    expect(state.currentRound).toBe(1);
    expect(state.measurements).toEqual({ speed: [], accuracy: [] });
    expect(state.runTimestamp).toBeGreaterThan(0);
  });

  it("9.1-STORE-003: setRoundResult — 테스트케이스와 속도 저장", async () => {
    const { useM1PerfStore } = await import("@/lib/store/m1PerfStore");

    const testCases = [
      {
        id: "tc-1",
        question: "q",
        expected_answer: "a",
        difficulty: "medium",
        category: "",
        gold_label: "PASSED" as const,
        context: [],
        retrieval_gt: [],
      },
    ];

    act(() => {
      useM1PerfStore.getState().startMeasurement();
      useM1PerfStore.getState().setRoundResult(testCases, 250.5);
    });

    const state = useM1PerfStore.getState();
    expect(state.roundTestCases).toHaveLength(1);
    expect(state.roundSpeed).toBe(250.5);
  });

  it("9.1-STORE-004: updateGoldLabel — 골드 레이블 변경", async () => {
    const { useM1PerfStore } = await import("@/lib/store/m1PerfStore");

    const testCases = [
      {
        id: "tc-1",
        question: "q",
        expected_answer: "a",
        difficulty: "medium",
        category: "",
        gold_label: "PASSED" as const,
        context: [],
        retrieval_gt: [],
      },
    ];

    act(() => {
      useM1PerfStore.getState().startMeasurement();
      useM1PerfStore.getState().setRoundResult(testCases, 250);
      useM1PerfStore.getState().updateGoldLabel("tc-1", "FAILED");
    });

    const state = useM1PerfStore.getState();
    expect(state.roundTestCases![0].gold_label).toBe("FAILED");
  });

  it("9.1-STORE-005: recordBenchmark — measurements에 누적, benchmarkDone=true", async () => {
    const { useM1PerfStore } = await import("@/lib/store/m1PerfStore");

    act(() => {
      useM1PerfStore.getState().startMeasurement();
      useM1PerfStore.getState().setRoundResult([], 250);
      useM1PerfStore.getState().recordBenchmark(0.92);
    });

    const state = useM1PerfStore.getState();
    expect(state.benchmarkDone).toBe(true);
    expect(state.measurements.speed).toHaveLength(1);
    expect(state.measurements.speed[0]).toEqual({ round: 1, value: 250 });
    expect(state.measurements.accuracy).toHaveLength(1);
    expect(state.measurements.accuracy[0]).toEqual({ round: 1, value: 0.92 });
  });

  it("9.1-STORE-006: nextRound — 라운드 증가, roundTestCases/speed/benchmarkDone 초기화", async () => {
    const { useM1PerfStore } = await import("@/lib/store/m1PerfStore");

    act(() => {
      useM1PerfStore.getState().startMeasurement();
      useM1PerfStore.getState().setRoundResult([], 250);
      useM1PerfStore.getState().recordBenchmark(0.92);
      useM1PerfStore.getState().nextRound();
    });

    const state = useM1PerfStore.getState();
    expect(state.currentRound).toBe(2);
    expect(state.roundTestCases).toBeNull();
    expect(state.roundSpeed).toBeNull();
    expect(state.benchmarkDone).toBe(false);
    // measurements는 유지
    expect(state.measurements.speed).toHaveLength(1);
  });

  it("9.1-STORE-007: reset — 전체 초기화", async () => {
    const { useM1PerfStore } = await import("@/lib/store/m1PerfStore");

    act(() => {
      useM1PerfStore.getState().startMeasurement();
      useM1PerfStore.getState().setRoundResult([], 250);
      useM1PerfStore.getState().recordBenchmark(0.92);
      useM1PerfStore.getState().reset();
    });

    const state = useM1PerfStore.getState();
    expect(state.currentRound).toBe(0);
    expect(state.measurements).toEqual({ speed: [], accuracy: [] });
    expect(state.benchmarkDone).toBe(false);
    expect(state.runTimestamp).toBeNull();
  });

  it("9.1-STORE-008: setConfig — numRounds, numQuestions 변경", async () => {
    const { useM1PerfStore } = await import("@/lib/store/m1PerfStore");

    act(() => {
      useM1PerfStore.getState().setConfig("numRounds", 50);
      useM1PerfStore.getState().setConfig("numQuestions", 10);
    });

    const state = useM1PerfStore.getState();
    expect(state.numRounds).toBe(50);
    expect(state.numQuestions).toBe(10);
  });

  it("9.1-STORE-009: 다중 라운드 — measurements 누적 확인", async () => {
    const { useM1PerfStore } = await import("@/lib/store/m1PerfStore");

    act(() => {
      useM1PerfStore.getState().startMeasurement();

      // 라운드 1
      useM1PerfStore.getState().setRoundResult([], 200);
      useM1PerfStore.getState().recordBenchmark(0.95);
      useM1PerfStore.getState().nextRound();

      // 라운드 2
      useM1PerfStore.getState().setRoundResult([], 350);
      useM1PerfStore.getState().recordBenchmark(0.88);
    });

    const state = useM1PerfStore.getState();
    expect(state.measurements.speed).toHaveLength(2);
    expect(state.measurements.accuracy).toHaveLength(2);
    expect(state.measurements.speed[0].value).toBe(200);
    expect(state.measurements.speed[1].value).toBe(350);
    expect(state.measurements.accuracy[0].value).toBe(0.95);
    expect(state.measurements.accuracy[1].value).toBe(0.88);
  });
});

// =====================================================================
// PART C: 컴포넌트 테스트 — 탭 구조 및 PerfEvaluationTab
// =====================================================================

/**
 * fetch mock 설정 — 페이지 렌더링에 필요한 최소 API 응답
 */
function setupFetchMock(fetchMock: FetchMock) {
  fetchMock.mockImplementation(async (url: string | URL) => {
    const urlStr = typeof url === "string" ? url : url.toString();

    // 실험 목록
    if (urlStr.includes("/api/v1/m3/experiments")) {
      return apiSuccess([
        { id: "exp-1", name: "Test Experiment", created_at: new Date().toISOString() },
      ]);
    }

    // 실험별 suites
    if (urlStr.match(/\/api\/v1\/m3\/experiments\/[^/]+\/suites/)) {
      return apiSuccess([]);
    }

    // 템플릿 목록
    if (urlStr.includes("/api/v1/m1/templates")) {
      return apiSuccess({
        templates: [
          { id: "tpl-1", agent_type: "rag", parameters: null, is_default: true, created_at: "", updated_at: "" },
        ],
        total: 1,
      });
    }

    // generateTestCases
    if (urlStr.includes("/api/v1/m1/generate")) {
      return apiSuccess(makeBackendGenerationResponse(3));
    }

    // runBenchmark
    if (urlStr.includes("/api/v1/m1/benchmark")) {
      return apiSuccess(makeBenchmarkResponse(0.92));
    }

    // 성능 평가 상태 저장/조회
    if (urlStr.includes("/api/v1/perf-eval/state")) {
      return apiSuccess(null);
    }

    // fallback
    return apiSuccess(null);
  });
}

describe("9.1-COMP: 탭 구조 (AC-1)", () => {
  let fetchMock: FetchMock;

  beforeEach(async () => {
    fetchMock = vi.fn();
    global.fetch = fetchMock;
    setupFetchMock(fetchMock);

    // m1PerfStore 초기화 (이전 테스트 상태 격리)
    const { useM1PerfStore } = await import("@/lib/store/m1PerfStore");
    act(() => {
      useM1PerfStore.getState().reset();
    });

    // m1Store에 실험 선택
    const { useM1Store } = await import("@/lib/store/m1Store");
    act(() => {
      useM1Store.setState({
        selectedExperimentId: "exp-1",
        uploadedFiles: [{ name: "seed1.csv", s3_path: "s3://seed1" }],
      });
    });
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("9.1-COMP-001: '데이터 생성'과 '성능 평가' 2개 탭 버튼이 표시된다", async () => {
    const DataGenerationPage = (await import("@/app/data-generation/page"))
      .default;

    render(
      <Wrapper>
        <DataGenerationPage />
      </Wrapper>
    );

    await waitFor(() => {
      expect(
        screen.getByRole("button", { name: /데이터 생성/i })
      ).toBeInTheDocument();
      expect(
        screen.getByRole("button", { name: /성능 평가/i })
      ).toBeInTheDocument();
    });
  });

  it("9.1-COMP-002: 기본 활성 탭은 '데이터 생성'이다", async () => {
    const DataGenerationPage = (await import("@/app/data-generation/page"))
      .default;

    render(
      <Wrapper>
        <DataGenerationPage />
      </Wrapper>
    );

    await waitFor(() => {
      const genTab = screen.getByRole("button", { name: /데이터 생성/i });
      // 활성 탭은 border-b-2 border-blue-600 스타일
      expect(genTab.className).toMatch(/border-b-2/);
      expect(genTab.className).toMatch(/border-blue-600/);
    });
  });

  it("9.1-COMP-003: '성능 평가' 탭 클릭 시 PerfEvaluationTab이 표시된다", async () => {
    const DataGenerationPage = (await import("@/app/data-generation/page"))
      .default;

    render(
      <Wrapper>
        <DataGenerationPage />
      </Wrapper>
    );

    await waitFor(() => {
      expect(
        screen.getByRole("button", { name: /성능 평가/i })
      ).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole("button", { name: /성능 평가/i }));

    await waitFor(() => {
      // PerfEvaluationTab이 렌더링되면 반복 횟수 입력 등이 표시되어야 함
      expect(screen.getByLabelText(/반복 횟수/i)).toBeInTheDocument();
    });
  });

  it("9.1-COMP-004: '데이터 생성' 탭에서 GenerationForm이 여전히 표시된다", async () => {
    const DataGenerationPage = (await import("@/app/data-generation/page"))
      .default;

    render(
      <Wrapper>
        <DataGenerationPage />
      </Wrapper>
    );

    // 기본 탭에서 기존 기능 확인
    await waitFor(() => {
      // GenerationForm의 존재 확인 (질문 수 등의 입력)
      expect(screen.getByText(/M2로 전달/i)).toBeInTheDocument();
    });
  });
});

describe("9.1-COMP: 성능 평가 — 설정 UI (AC-2)", () => {
  let fetchMock: FetchMock;

  beforeEach(async () => {
    fetchMock = vi.fn();
    global.fetch = fetchMock;
    setupFetchMock(fetchMock);

    // m1PerfStore 초기화 (이전 테스트 상태 격리)
    const { useM1PerfStore } = await import("@/lib/store/m1PerfStore");
    act(() => {
      useM1PerfStore.getState().reset();
    });

    const { useM1Store } = await import("@/lib/store/m1Store");
    act(() => {
      useM1Store.setState({
        selectedExperimentId: "exp-1",
        uploadedFiles: [
          { name: "seed1.csv", s3_path: "s3://seed1" },
          { name: "seed2.csv", s3_path: "s3://seed2" },
        ],
      });
    });
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("9.1-COMP-005: 반복 횟수 입력 필드 (min=1, max=100, 기본 10)", async () => {
    const DataGenerationPage = (await import("@/app/data-generation/page"))
      .default;

    render(
      <Wrapper>
        <DataGenerationPage />
      </Wrapper>
    );

    await waitFor(() => {
      fireEvent.click(screen.getByRole("button", { name: /성능 평가/i }));
    });

    await waitFor(() => {
      const input = screen.getByLabelText(/반복 횟수/i) as HTMLInputElement;
      expect(input).toBeInTheDocument();
      expect(input.type).toBe("number");
      expect(input.min).toBe("1");
      expect(input.max).toBe("100");
      expect(input.value).toBe("10");
    });
  });

  it("9.1-COMP-006: 질문 수, 난이도 분포, 언어 입력 필드 존재", async () => {
    const DataGenerationPage = (await import("@/app/data-generation/page"))
      .default;

    render(
      <Wrapper>
        <DataGenerationPage />
      </Wrapper>
    );

    await waitFor(() => {
      fireEvent.click(screen.getByRole("button", { name: /성능 평가/i }));
    });

    await waitFor(() => {
      expect(screen.getByLabelText(/질문 수/i)).toBeInTheDocument();
      // 난이도 분포 필드
      expect(screen.getByLabelText(/easy/i)).toBeInTheDocument();
      expect(screen.getByLabelText(/medium/i)).toBeInTheDocument();
      expect(screen.getByLabelText(/hard/i)).toBeInTheDocument();
      // 언어 선택
      expect(screen.getByLabelText(/언어/i)).toBeInTheDocument();
    });
  });

  it("9.1-COMP-007: 필수 조건 미충족 시 '측정 시작' 버튼이 disabled", async () => {
    // 시드 데이터 없는 상태로 설정
    const { useM1Store } = await import("@/lib/store/m1Store");
    act(() => {
      useM1Store.setState({
        selectedExperimentId: "exp-1",
        uploadedFiles: [], // 비어있음
      });
    });

    const DataGenerationPage = (await import("@/app/data-generation/page"))
      .default;

    render(
      <Wrapper>
        <DataGenerationPage />
      </Wrapper>
    );

    await waitFor(() => {
      fireEvent.click(screen.getByRole("button", { name: /성능 평가/i }));
    });

    await waitFor(() => {
      const startBtn = screen.getByRole("button", { name: /측정 시작/i });
      expect(startBtn).toBeDisabled();
    });
  });

  it("9.1-COMP-008: 라운드 정보 Badge 표시 (N/total — 시드: 이름)", async () => {
    const DataGenerationPage = (await import("@/app/data-generation/page"))
      .default;

    render(
      <Wrapper>
        <DataGenerationPage />
      </Wrapper>
    );

    await waitFor(() => {
      fireEvent.click(screen.getByRole("button", { name: /성능 평가/i }));
    });

    await waitFor(() => {
      // 초기 상태: 라운드 0/10 Badge
      const badges = screen.getAllByText(/라운드/);
      expect(badges.length).toBeGreaterThanOrEqual(1);
    });
  });
});

// =====================================================================
// PART D: 통합 테스트 — 라운드 실행 흐름 (AC-4 → AC-5 → AC-6)
// =====================================================================

describe("9.1-INT: 라운드 실행 흐름 (AC-4, AC-5, AC-6)", () => {
  let fetchMock: FetchMock;

  beforeEach(async () => {
    fetchMock = vi.fn();
    global.fetch = fetchMock;
    setupFetchMock(fetchMock);

    const { useM1Store } = await import("@/lib/store/m1Store");
    act(() => {
      useM1Store.setState({
        selectedExperimentId: "exp-1",
        uploadedFiles: [
          { name: "seed1.csv", s3_path: "s3://seed1" },
          { name: "seed2.csv", s3_path: "s3://seed2" },
        ],
      });
    });

    // m1PerfStore 초기화 + 필수 설정 (seedRows: 시드+Agent유형+도메인 행)
    try {
      const { useM1PerfStore } = await import("@/lib/store/m1PerfStore");
      act(() => {
        useM1PerfStore.getState().reset();
        useM1PerfStore.setState({ experimentId: "exp-1" });
        useM1PerfStore.getState().setSeedRows([
          { seedDataPath: "s3://seed1", seedDataName: "seed1.csv", templateId: "tmpl-1", templateName: "rag", domainCategory: "" },
          { seedDataPath: "s3://seed2", seedDataName: "seed2.csv", templateId: "tmpl-1", templateName: "rag", domainCategory: "" },
        ]);
      });
    } catch {
      // store 아직 없으면 무시
    }
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("9.1-INT-001: '측정 시작' 클릭 → QA 생성 호출 → 테스트케이스 테이블 표시 (AC-4)", async () => {
    const DataGenerationPage = (await import("@/app/data-generation/page"))
      .default;

    render(
      <Wrapper>
        <DataGenerationPage />
      </Wrapper>
    );

    // 성능 평가 탭으로 전환
    await waitFor(() => {
      fireEvent.click(screen.getByRole("button", { name: /성능 평가/i }));
    });

    // 측정 시작
    await waitFor(() => {
      const startBtn = screen.getByRole("button", { name: /측정 시작/i });
      expect(startBtn).not.toBeDisabled();
      fireEvent.click(startBtn);
    });

    // QA 생성 API 호출 확인
    await waitFor(() => {
      const generateCalls = fetchMock.mock.calls.filter(
        ([url]: [string]) =>
          typeof url === "string" && url.includes("/api/v1/m1/generate")
      );
      expect(generateCalls.length).toBeGreaterThanOrEqual(1);
    });

    // 테스트케이스 테이블 표시 확인
    await waitFor(() => {
      expect(screen.getByText(/질문 0/)).toBeInTheDocument();
    });
  });

  it("9.1-INT-002: 골드 레이블 기본값은 PASSED (AC-4)", async () => {
    const DataGenerationPage = (await import("@/app/data-generation/page"))
      .default;

    render(
      <Wrapper>
        <DataGenerationPage />
      </Wrapper>
    );

    await waitFor(() => {
      fireEvent.click(screen.getByRole("button", { name: /성능 평가/i }));
    });

    await waitFor(() => {
      fireEvent.click(screen.getByRole("button", { name: /측정 시작/i }));
    });

    await waitFor(() => {
      // 골드 레이블 select 확인 — 기본값 PASSED
      const selects = screen.getAllByRole("combobox");
      const goldLabelSelects = selects.filter(
        (s) => (s as HTMLSelectElement).value === "PASSED"
      );
      expect(goldLabelSelects.length).toBeGreaterThan(0);
    });
  });

  it("9.1-INT-003: 골드 레이블 편집 후 '벤치마크 실행' → F1 기록 (AC-5)", async () => {
    const DataGenerationPage = (await import("@/app/data-generation/page"))
      .default;

    render(
      <Wrapper>
        <DataGenerationPage />
      </Wrapper>
    );

    await waitFor(() => {
      fireEvent.click(screen.getByRole("button", { name: /성능 평가/i }));
    });

    await waitFor(() => {
      fireEvent.click(screen.getByRole("button", { name: /측정 시작/i }));
    });

    // 테스트케이스 표시 대기
    await waitFor(() => {
      expect(screen.getByText(/질문 0/)).toBeInTheDocument();
    });

    // 벤치마크 실행
    const benchmarkBtn = await waitFor(() =>
      screen.getByRole("button", { name: /벤치마크 실행/i })
    );
    fireEvent.click(benchmarkBtn);

    // runBenchmark API 호출 확인
    await waitFor(() => {
      const bmCalls = fetchMock.mock.calls.filter(
        ([url]: [string]) =>
          typeof url === "string" && url.includes("/api/v1/m1/benchmark")
      );
      expect(bmCalls.length).toBeGreaterThanOrEqual(1);
    });
  });

  it("9.1-INT-004: 벤치마크 완료 후 '다음 라운드' 활성화 (AC-6)", async () => {
    const DataGenerationPage = (await import("@/app/data-generation/page"))
      .default;

    render(
      <Wrapper>
        <DataGenerationPage />
      </Wrapper>
    );

    await waitFor(() => {
      fireEvent.click(screen.getByRole("button", { name: /성능 평가/i }));
    });

    await waitFor(() => {
      fireEvent.click(screen.getByRole("button", { name: /측정 시작/i }));
    });

    await waitFor(() => {
      expect(screen.getByText(/질문 0/)).toBeInTheDocument();
    });

    // 벤치마크 실행
    fireEvent.click(screen.getByRole("button", { name: /벤치마크 실행/i }));

    // 벤치마크 완료 후 다음 라운드 버튼 활성화
    await waitFor(() => {
      const nextRoundBtn = screen.getByRole("button", {
        name: /다음 라운드/i,
      });
      expect(nextRoundBtn).not.toBeDisabled();
    });
  });

  it("9.1-INT-005: 총 반복 횟수 도달 시 '다음 라운드' disabled + '측정 완료' Badge (AC-6)", async () => {
    // numRounds를 1로 설정
    try {
      const { useM1PerfStore } = await import("@/lib/store/m1PerfStore");
      act(() => {
        useM1PerfStore.getState().setConfig("numRounds", 1);
      });
    } catch {
      // store 아직 없으면 이 테스트는 실패할 것
    }

    const DataGenerationPage = (await import("@/app/data-generation/page"))
      .default;

    render(
      <Wrapper>
        <DataGenerationPage />
      </Wrapper>
    );

    await waitFor(() => {
      fireEvent.click(screen.getByRole("button", { name: /성능 평가/i }));
    });

    await waitFor(() => {
      fireEvent.click(screen.getByRole("button", { name: /측정 시작/i }));
    });

    await waitFor(() => {
      expect(screen.getByText(/질문 0/)).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole("button", { name: /벤치마크 실행/i }));

    await waitFor(() => {
      // 1라운드 완료 -> "다음 라운드" disabled 또는 "측정 완료" Badge
      expect(screen.getByText(/측정 완료/i)).toBeInTheDocument();
    });
  });
});

// =====================================================================
// PART E: 결과 시각화 — MetricCard, MetricTrendChart, MetricStatsTable
// =====================================================================

describe("9.1-VIZ: 결과 시각화 (AC-7, AC-8, AC-9)", () => {
  let fetchMock: FetchMock;

  beforeEach(async () => {
    fetchMock = vi.fn();
    global.fetch = fetchMock;
    setupFetchMock(fetchMock);

    const { useM1Store } = await import("@/lib/store/m1Store");
    act(() => {
      useM1Store.setState({
        selectedExperimentId: "exp-1",
        uploadedFiles: [
          { name: "seed1.csv", s3_path: "s3://seed1" },
        ],
      });
    });
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("9.1-VIZ-005: MetricStatsTable — 통계 테이블 표시 (평균, 최솟값, 최댓값, 표준편차, 측정 횟수) (AC-9)", async () => {
    try {
      const { useM1PerfStore } = await import("@/lib/store/m1PerfStore");
      act(() => {
        useM1PerfStore.getState().startMeasurement();
        useM1PerfStore.getState().setRoundResult([], 250);
        useM1PerfStore.getState().recordBenchmark(0.92);
      });
    } catch {
      // store 없으면 실패
    }

    const DataGenerationPage = (await import("@/app/data-generation/page"))
      .default;

    render(
      <Wrapper>
        <DataGenerationPage />
      </Wrapper>
    );

    await waitFor(() => {
      fireEvent.click(screen.getByRole("button", { name: /성능 평가/i }));
    });

    await waitFor(() => {
      // MetricStatsTable 헤더 확인
      expect(screen.getByText("평균")).toBeInTheDocument();
      expect(screen.getByText("최솟값")).toBeInTheDocument();
      expect(screen.getByText("최댓값")).toBeInTheDocument();
      expect(screen.getByText("표준편차")).toBeInTheDocument();
      expect(screen.getByText("측정 횟수")).toBeInTheDocument();
    });
  });

});

// =====================================================================
// PART F: 초기화 및 CSV 다운로드 (AC-10)
// =====================================================================

describe("9.1-CTRL: 초기화 및 CSV 다운로드 (AC-10)", () => {
  let fetchMock: FetchMock;

  beforeEach(async () => {
    fetchMock = vi.fn();
    global.fetch = fetchMock;
    setupFetchMock(fetchMock);

    const { useM1Store } = await import("@/lib/store/m1Store");
    act(() => {
      useM1Store.setState({
        selectedExperimentId: "exp-1",
        uploadedFiles: [{ name: "seed1.csv", s3_path: "s3://seed1" }],
      });
    });
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("9.1-CTRL-001: '측정 초기화' 버튼 클릭 시 모든 측정 데이터 리셋", async () => {
    try {
      const { useM1PerfStore } = await import("@/lib/store/m1PerfStore");
      act(() => {
        useM1PerfStore.getState().startMeasurement();
        useM1PerfStore.getState().setRoundResult([], 250);
        useM1PerfStore.getState().recordBenchmark(0.92);
      });
    } catch {
      // store 없으면 실패
    }

    const DataGenerationPage = (await import("@/app/data-generation/page"))
      .default;

    render(
      <Wrapper>
        <DataGenerationPage />
      </Wrapper>
    );

    await waitFor(() => {
      fireEvent.click(screen.getByRole("button", { name: /성능 평가/i }));
    });

    // 초기화 버튼 클릭
    await waitFor(() => {
      const resetBtn = screen.getByRole("button", { name: /측정 초기화/i });
      fireEvent.click(resetBtn);
    });

    // store가 초기화되었는지 확인
    const { useM1PerfStore } = await import("@/lib/store/m1PerfStore");
    await waitFor(() => {
      const state = useM1PerfStore.getState();
      expect(state.currentRound).toBe(0);
      expect(state.measurements).toEqual({ speed: [], accuracy: [] });
    });
  });

  it("9.1-CTRL-002: 'Excel 다운로드' 버튼이 측정 데이터 존재 시 표시", async () => {
    try {
      const { useM1PerfStore } = await import("@/lib/store/m1PerfStore");
      act(() => {
        useM1PerfStore.setState({ experimentId: "exp-1" });
        useM1PerfStore.getState().startMeasurement();
        useM1PerfStore.getState().setRoundResult([], 250);
        useM1PerfStore.getState().recordBenchmark(0.92);
      });
    } catch {
      // store 없으면 실패
    }

    const DataGenerationPage = (await import("@/app/data-generation/page"))
      .default;

    render(
      <Wrapper>
        <DataGenerationPage />
      </Wrapper>
    );

    await waitFor(() => {
      fireEvent.click(screen.getByRole("button", { name: /성능 평가/i }));
    });

    await waitFor(() => {
      expect(
        screen.getByRole("button", { name: /Excel 다운로드/i })
      ).toBeInTheDocument();
    });
  });
});

// =====================================================================
// PART G: 기존 기능 회귀 방지 (AC-11)
// =====================================================================

describe("9.1-REG: 기존 기능 회귀 방지 (AC-11)", () => {
  let fetchMock: FetchMock;

  beforeEach(async () => {
    fetchMock = vi.fn();
    global.fetch = fetchMock;
    setupFetchMock(fetchMock);

    const { useM1Store } = await import("@/lib/store/m1Store");
    act(() => {
      useM1Store.setState({
        selectedExperimentId: "exp-1",
        uploadedFiles: [{ name: "seed1.csv", s3_path: "s3://seed1" }],
      });
    });
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("9.1-REG-001: '데이터 생성' 탭에서 M2 전달 버튼이 존재한다", async () => {
    const DataGenerationPage = (await import("@/app/data-generation/page"))
      .default;

    render(
      <Wrapper>
        <DataGenerationPage />
      </Wrapper>
    );

    await waitFor(() => {
      expect(screen.getByText(/M2로 전달/i)).toBeInTheDocument();
    });
  });

  it("9.1-REG-002: '데이터 생성' 탭에서 ExperimentSelector가 표시된다", async () => {
    const DataGenerationPage = (await import("@/app/data-generation/page"))
      .default;

    render(
      <Wrapper>
        <DataGenerationPage />
      </Wrapper>
    );

    await waitFor(() => {
      // PageHeader의 title 확인
      expect(screen.getByText(/데이터 생성.*M1/i)).toBeInTheDocument();
    });
  });

  it("9.1-REG-003: 성능 평가 store(m1PerfStore)는 m1Store와 독립적이다", async () => {
    const { useM1Store } = await import("@/lib/store/m1Store");
    let m1PerfStore: Awaited<ReturnType<typeof import("@/lib/store/m1PerfStore")>>["useM1PerfStore"];

    try {
      const mod = await import("@/lib/store/m1PerfStore");
      m1PerfStore = mod.useM1PerfStore;
    } catch {
      // store 아직 없으면 이 테스트는 실패 (예상됨)
      throw new Error("m1PerfStore not implemented yet");
    }

    // m1Store 변경이 m1PerfStore에 영향을 주지 않아야 함
    act(() => {
      m1PerfStore.getState().startMeasurement();
      useM1Store.getState().clearTestCases();
    });

    expect(m1PerfStore.getState().currentRound).toBe(1);
    expect(useM1Store.getState().testCases).toEqual([]);
  });

  it("9.1-REG-004: 탭 전환 후 '데이터 생성' 탭으로 돌아왔을 때 기존 기능 유지", async () => {
    const DataGenerationPage = (await import("@/app/data-generation/page"))
      .default;

    render(
      <Wrapper>
        <DataGenerationPage />
      </Wrapper>
    );

    // 성능 평가 탭으로 전환
    await waitFor(() => {
      fireEvent.click(screen.getByRole("button", { name: /성능 평가/i }));
    });

    // 다시 데이터 생성 탭으로 전환
    await waitFor(() => {
      fireEvent.click(screen.getByRole("button", { name: /데이터 생성/i }));
    });

    // M2 전달 버튼이 여전히 표시
    await waitFor(() => {
      expect(screen.getByText(/M2로 전달/i)).toBeInTheDocument();
    });
  });
});
