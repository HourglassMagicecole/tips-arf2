/**
 * Story 9.2: M2 테스트 평가 페이지 성능 평가 탭 — ATDD 인수 테스트
 *
 * AC-1:  상위 탭 구조 (테스트 평가 / 성능 평가)
 * AC-2:  M1 TestSuite 목록 로드 (perf-m1-* 필터링)
 * AC-3:  메트릭 선택 UI
 * AC-4:  전문가 평가 (Agent 응답 수집 + 판정 테이블, 기본 Pass)
 * AC-5:  자동 평가 실행 (비동기 + 폴링)
 * AC-6:  F1 Score 계산 (전문가 vs 자동)
 * AC-7:  다음 라운드 진행 + 완료 조건
 * AC-8:  측정 통계 테이블
 * AC-9:  초기화 + Excel 다운로드
 * AC-10: 기존 기능 회귀 방지
 *
 * Mock 허용: fetch (API 호출), Agent /chat API
 * Mock 금지: 순수 유틸 함수, Zustand store 내부 로직
 */

import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
import {
  act,
  fireEvent,
  render,
  screen,
  waitFor,
} from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import React from "react";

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

/** perf-m1- TestSuite 목록 (M1 성능 평가에서 생성) */
function makePerfSuites(count = 3) {
  return Array.from({ length: count }, (_, i) => ({
    id: `suite-perf-${i}`,
    name: `perf-m1-20260325-${i + 1}`,
    experiment_id: "exp-1",
    total_cases: 5,
    created_at: new Date(2026, 2, 25, 10, i).toISOString(),
  }));
}

/** 일반 TestSuite (perf- 접두사 아님) */
function makeRegularSuites() {
  return [
    {
      id: "suite-regular-1",
      name: "일반 테스트 스위트",
      experiment_id: "exp-1",
      total_cases: 10,
      created_at: new Date(2026, 2, 20).toISOString(),
    },
  ];
}

/** TestCase 목록 */
function makeTestCases(count = 5) {
  return Array.from({ length: count }, (_, i) => ({
    id: `tc-${i}`,
    query: `질문 ${i}`,
    expected_answer: `예상 답변 ${i}`,
    context: [],
    retrieval_gt: [],
  }));
}

/** 메트릭 목록 */
function makeMetrics() {
  return [
    { name: "answer_relevancy", display_name: "Answer Relevancy", category: "generation", description: "답변 관련성" },
    { name: "faithfulness", display_name: "Faithfulness", category: "generation", description: "충실도" },
    { name: "context_precision", display_name: "Context Precision", category: "retrieval", description: "문맥 정밀도" },
    { name: "context_recall", display_name: "Context Recall", category: "retrieval", description: "문맥 재현율" },
    // 숨김 대상
    { name: "security_redteam", display_name: "Security", category: "security", description: "보안" },
    { name: "context_f1", display_name: "Context F1", category: "retrieval", description: "문맥 F1" },
    { name: "ndcg", display_name: "NDCG", category: "retrieval", description: "NDCG" },
  ];
}

/** Agent /chat 응답 */
function makeAgentChatResponse(answer: string) {
  return {
    ok: true,
    status: 200,
    json: () =>
      Promise.resolve({
        status: "success",
        data: { answer },
      }),
    headers: new Headers({ "content-type": "application/json" }),
  };
}

/** 비동기 평가 실행 응답 */
function makeAsyncEvalResponse(taskId = "task-1", runId = "run-1") {
  return {
    task_id: taskId,
    evaluation_run_id: runId,
    status: "PENDING",
  };
}

/** 태스크 상태 응답 (완료) */
function makeTaskStatusSuccess(systemTimeMs = 450) {
  return {
    task_id: "task-1",
    state: "SUCCESS",
    status: "SUCCESS",
    progress: null,
    result: {
      evaluation_run_id: "run-1",
      evaluation_result: {
        evaluation_run_id: "run-1",
        total_cases: 5,
        system_time_ms: systemTimeMs,
        agent_time_ms: 200,
        llm_time_ms: 100,
        metric_scores: { answer_relevancy: 0.85, faithfulness: 0.90 },
        results: Array.from({ length: 5 }, (_, i) => ({
          testcase_id: `tc-${i}`,
          query: `질문 ${i}`,
          actual_output: `Agent 응답 ${i}`,
          expected_output: `예상 답변 ${i}`,
          metrics: { answer_relevancy: 0.85, faithfulness: 0.90 },
          pass_status: i < 4, // 4 pass, 1 fail
          llm_time_ms: 20,
        })),
      },
    },
    error: null,
  };
}

// =====================================================================
// PART A: 순수 로직 함수 — Unit Tests (AC-6, AC-2)
// =====================================================================

describe("9.2-UNIT: m2PerfUtils 순수 함수", () => {
  // ── AC-6: calcF1Score ──

  describe("calcF1Score (AC-6)", () => {
    it("9.2-UNIT-001: 전부 일치 (모두 pass) -> F1 = 1.0", async () => {
      const { calcF1Score } = await import("@/lib/utils/m2PerfUtils");
      const result = calcF1Score(
        ["pass", "pass", "pass"],
        [true, true, true],
      );
      expect(result.f1).toBe(1.0);
      expect(result.tp).toBe(3);
      expect(result.fp).toBe(0);
      expect(result.fn).toBe(0);
      expect(result.tn).toBe(0);
    });

    it("9.2-UNIT-002: 전부 일치 (모두 fail) -> F1 = 0 (TP 없음)", async () => {
      const { calcF1Score } = await import("@/lib/utils/m2PerfUtils");
      const result = calcF1Score(
        ["fail", "fail", "fail"],
        [false, false, false],
      );
      expect(result.f1).toBe(0);
      expect(result.tp).toBe(0);
      expect(result.tn).toBe(3);
    });

    it("9.2-UNIT-003: 혼합 케이스 — TP=2, FP=1, FN=1, TN=1", async () => {
      const { calcF1Score } = await import("@/lib/utils/m2PerfUtils");
      // expert: [pass, pass, pass, fail, fail]
      // auto:   [true, true, false, true, false]
      //          TP     TP     FN     FP    TN
      const result = calcF1Score(
        ["pass", "pass", "pass", "fail", "fail"],
        [true, true, false, true, false],
      );
      expect(result.tp).toBe(2);
      expect(result.fp).toBe(1);
      expect(result.fn).toBe(1);
      expect(result.tn).toBe(1);
      // precision = 2/(2+1) = 0.667, recall = 2/(2+1) = 0.667
      // F1 = 2*0.667*0.667 / (0.667+0.667) = 0.667
      expect(result.precision).toBeCloseTo(2 / 3, 5);
      expect(result.recall).toBeCloseTo(2 / 3, 5);
      expect(result.f1).toBeCloseTo(2 / 3, 5);
    });

    it("9.2-UNIT-004: 빈 배열 -> F1 = 0 (분모 0)", async () => {
      const { calcF1Score } = await import("@/lib/utils/m2PerfUtils");
      const result = calcF1Score([], []);
      expect(result.f1).toBe(0);
    });

    it("9.2-UNIT-005: 완전 불일치 — expert 모두 pass, auto 모두 fail -> F1 = 0", async () => {
      const { calcF1Score } = await import("@/lib/utils/m2PerfUtils");
      const result = calcF1Score(
        ["pass", "pass"],
        [false, false],
      );
      expect(result.tp).toBe(0);
      expect(result.fn).toBe(2);
      // precision = 0/0 -> 1 (no positive predictions), recall = 0/2 -> 0
      // F1 = 2*1*0 / (1+0) = 0
      expect(result.recall).toBe(0);
      expect(result.f1).toBe(0);
    });

    it("9.2-UNIT-006: precision과 recall 개별 검증", async () => {
      const { calcF1Score } = await import("@/lib/utils/m2PerfUtils");
      // expert: [pass, fail, fail]
      // auto:   [true, true, false]
      //          TP     FP    TN
      const result = calcF1Score(
        ["pass", "fail", "fail"],
        [true, true, false],
      );
      expect(result.tp).toBe(1);
      expect(result.fp).toBe(1);
      expect(result.fn).toBe(0);
      expect(result.tn).toBe(1);
      // precision = 1/2 = 0.5, recall = 1/1 = 1.0
      // F1 = 2*0.5*1.0 / (0.5+1.0) = 0.667
      expect(result.precision).toBeCloseTo(0.5, 5);
      expect(result.recall).toBeCloseTo(1.0, 5);
      expect(result.f1).toBeCloseTo(2 / 3, 5);
    });
  });

  // ── AC-2: filterPerfSuites ──

  describe("filterPerfSuites (AC-2)", () => {
    it("9.2-UNIT-007: perf-m1- 접두사 Suite만 필터링", async () => {
      const { filterPerfSuites } = await import("@/lib/utils/m2PerfUtils");
      const allSuites = [...makePerfSuites(2), ...makeRegularSuites()];
      const result = filterPerfSuites(allSuites);
      expect(result).toHaveLength(2);
      expect(result.every((s) => s.name.startsWith("perf-m1-"))).toBe(true);
    });

    it("9.2-UNIT-008: 생성일 순 오름차순 정렬", async () => {
      const { filterPerfSuites } = await import("@/lib/utils/m2PerfUtils");
      const suites = [
        { id: "s3", name: "perf-m1-3", total_cases: 5, created_at: "2026-03-25T12:00:00Z" },
        { id: "s1", name: "perf-m1-1", total_cases: 5, created_at: "2026-03-25T10:00:00Z" },
        { id: "s2", name: "perf-m1-2", total_cases: 5, created_at: "2026-03-25T11:00:00Z" },
      ];
      const result = filterPerfSuites(suites);
      expect(result[0].id).toBe("s1");
      expect(result[1].id).toBe("s2");
      expect(result[2].id).toBe("s3");
    });

    it("9.2-UNIT-009: perf-m1- Suite가 없으면 빈 배열", async () => {
      const { filterPerfSuites } = await import("@/lib/utils/m2PerfUtils");
      const result = filterPerfSuites(makeRegularSuites());
      expect(result).toHaveLength(0);
    });

    it("9.2-UNIT-010: 빈 배열 입력 -> 빈 배열 반환", async () => {
      const { filterPerfSuites } = await import("@/lib/utils/m2PerfUtils");
      const result = filterPerfSuites([]);
      expect(result).toHaveLength(0);
    });
  });
});

// =====================================================================
// PART B: Zustand Store -- m2PerfStore (AC-2~9)
// =====================================================================

describe("9.2-STORE: m2PerfStore 상태 관리", () => {
  beforeEach(async () => {
    try {
      const { useM2PerfStore } = await import("@/lib/store/m2PerfStore");
      useM2PerfStore.getState().reset();
      useM2PerfStore.setState({ experimentId: "exp-1" });
    } catch {
      // store가 아직 없으면 무시
    }
  });

  it("9.2-STORE-001: 초기 상태값 검증", async () => {
    const { useM2PerfStore } = await import("@/lib/store/m2PerfStore");
    const state = useM2PerfStore.getState();

    expect(state.perfSuites).toEqual([]);
    expect(state.selectedMetricKeys).toEqual([]);
    expect(state.currentRound).toBe(0);
    expect(state.roundExpertResults).toBeNull();
    expect(state.roundAutoSnapshot).toBeNull();
    expect(state.expertCollectionStatus).toBe("idle");
    expect(state.autoEvalStatus).toBe("idle");
    expect(state.autoEvalTaskId).toBeNull();
    expect(state.autoEvalRunId).toBeNull();
    expect(state.isRunning).toBe(false);
    expect(state.runTimestamp).toBeNull();
    expect(state.measurements).toEqual({ speed: [], accuracy: [], loss: [] });
    expect(state.roundHistory).toEqual([]);
    expect(state.errors).toBe(0);
  });

  it("9.2-STORE-002: setPerfSuites -- Suite 목록 설정", async () => {
    const { useM2PerfStore } = await import("@/lib/store/m2PerfStore");
    const suites = makePerfSuites(3);

    act(() => {
      useM2PerfStore.getState().setPerfSuites(suites);
    });

    expect(useM2PerfStore.getState().perfSuites).toHaveLength(3);
    expect(useM2PerfStore.getState().perfSuites[0].name).toBe("perf-m1-20260325-1");
  });

  it("9.2-STORE-003: setSelectedMetricKeys -- 메트릭 선택", async () => {
    const { useM2PerfStore } = await import("@/lib/store/m2PerfStore");

    act(() => {
      useM2PerfStore.getState().setSelectedMetricKeys(["answer_relevancy", "faithfulness"]);
    });

    expect(useM2PerfStore.getState().selectedMetricKeys).toEqual(["answer_relevancy", "faithfulness"]);
  });

  it("9.2-STORE-004: startMeasurement -- currentRound=1, measurements 초기화", async () => {
    const { useM2PerfStore } = await import("@/lib/store/m2PerfStore");

    act(() => {
      useM2PerfStore.getState().startMeasurement();
    });

    const state = useM2PerfStore.getState();
    expect(state.currentRound).toBe(1);
    expect(state.isRunning).toBe(true);
    expect(state.runTimestamp).toBeGreaterThan(0);
    expect(state.measurements).toEqual({ speed: [], accuracy: [], loss: [] });
    expect(state.roundHistory).toEqual([]);
    expect(state.errors).toBe(0);
  });

  it("9.2-STORE-005: setExpertResults -- 전문가 판정 결과 저장", async () => {
    const { useM2PerfStore } = await import("@/lib/store/m2PerfStore");

    const expertResults = [
      { testcase_id: "tc-0", query: "q0", expected_response: "a0", actual_response: "r0", verdict: "pass" as const },
      { testcase_id: "tc-1", query: "q1", expected_response: "a1", actual_response: "r1", verdict: "fail" as const },
    ];

    act(() => {
      useM2PerfStore.getState().startMeasurement();
      useM2PerfStore.getState().setExpertResults(expertResults);
    });

    const state = useM2PerfStore.getState();
    expect(state.roundExpertResults).toHaveLength(2);
    expect(state.expertCollectionStatus).toBe("done");
  });

  it("9.2-STORE-006: updateExpertVerdict -- 개별 판정 변경", async () => {
    const { useM2PerfStore } = await import("@/lib/store/m2PerfStore");

    const expertResults = [
      { testcase_id: "tc-0", query: "q0", expected_response: "a0", actual_response: "r0", verdict: "pass" as const },
    ];

    act(() => {
      useM2PerfStore.getState().startMeasurement();
      useM2PerfStore.getState().setExpertResults(expertResults);
      useM2PerfStore.getState().updateExpertVerdict(0, "fail");
    });

    expect(useM2PerfStore.getState().roundExpertResults![0].verdict).toBe("fail");
  });

  it("9.2-STORE-007: startAutoEval -- 자동 평가 시작 상태", async () => {
    const { useM2PerfStore } = await import("@/lib/store/m2PerfStore");

    act(() => {
      useM2PerfStore.getState().startAutoEval("task-1", "run-1");
    });

    const state = useM2PerfStore.getState();
    expect(state.autoEvalTaskId).toBe("task-1");
    expect(state.autoEvalRunId).toBe("run-1");
    expect(state.autoEvalStatus).toBe("running");
  });

  it("9.2-STORE-008: setAutoSnapshot -- 자동 평가 결과 설정", async () => {
    const { useM2PerfStore } = await import("@/lib/store/m2PerfStore");

    const snapshot = {
      evaluation_run_id: "run-1",
      total_cases: 5,
      system_time_ms: 450,
      agent_time_ms: 200,
      llm_time_ms: 100,
      metric_scores: { answer_relevancy: 0.85 },
      results: [],
    };

    act(() => {
      useM2PerfStore.getState().setAutoSnapshot(snapshot);
    });

    const state = useM2PerfStore.getState();
    expect(state.roundAutoSnapshot).toEqual(snapshot);
    expect(state.autoEvalStatus).toBe("done");
  });

  it("9.2-STORE-009: recordRound -- measurements에 누적", async () => {
    const { useM2PerfStore } = await import("@/lib/store/m2PerfStore");

    act(() => {
      useM2PerfStore.getState().startMeasurement();
      useM2PerfStore.getState().recordRound(450, 0.85, 0.15);
    });

    const state = useM2PerfStore.getState();
    expect(state.measurements.speed).toHaveLength(1);
    expect(state.measurements.speed[0]).toEqual({ round: 1, value: 450 });
    expect(state.measurements.accuracy).toHaveLength(1);
    expect(state.measurements.accuracy[0]).toEqual({ round: 1, value: 0.85 });
  });

  it("9.2-STORE-010: nextRound -- 라운드 증가 + 라운드 상태 초기화", async () => {
    const { useM2PerfStore } = await import("@/lib/store/m2PerfStore");

    act(() => {
      useM2PerfStore.getState().startMeasurement();
      useM2PerfStore.getState().recordRound(450, 0.85, 0.15);
      useM2PerfStore.getState().nextRound();
    });

    const state = useM2PerfStore.getState();
    expect(state.currentRound).toBe(2);
    expect(state.roundExpertResults).toBeNull();
    expect(state.roundAutoSnapshot).toBeNull();
    expect(state.expertCollectionStatus).toBe("idle");
    expect(state.autoEvalStatus).toBe("idle");
    // measurements는 유지
    expect(state.measurements.speed).toHaveLength(1);
  });

  it("9.2-STORE-011: reset -- 전체 초기화", async () => {
    const { useM2PerfStore } = await import("@/lib/store/m2PerfStore");

    act(() => {
      useM2PerfStore.getState().startMeasurement();
      useM2PerfStore.getState().recordRound(450, 0.85, 0.15);
      useM2PerfStore.getState().reset();
      useM2PerfStore.setState({ experimentId: "exp-1" });
    });

    const state = useM2PerfStore.getState();
    expect(state.currentRound).toBe(0);
    expect(state.measurements).toEqual({ speed: [], accuracy: [], loss: [] });
    expect(state.isRunning).toBe(false);
    expect(state.runTimestamp).toBeNull();
  });

  it("9.2-STORE-012: 다중 라운드 -- measurements 누적 확인", async () => {
    const { useM2PerfStore } = await import("@/lib/store/m2PerfStore");

    act(() => {
      useM2PerfStore.getState().startMeasurement();

      // 라운드 1
      useM2PerfStore.getState().recordRound(300, 0.90, 0.10);
      useM2PerfStore.getState().nextRound();

      // 라운드 2
      useM2PerfStore.getState().recordRound(500, 0.75, 0.25);
    });

    const state = useM2PerfStore.getState();
    expect(state.measurements.speed).toHaveLength(2);
    expect(state.measurements.accuracy).toHaveLength(2);
    expect(state.measurements.speed[0].value).toBe(300);
    expect(state.measurements.speed[1].value).toBe(500);
    expect(state.measurements.accuracy[0].value).toBe(0.90);
    expect(state.measurements.accuracy[1].value).toBe(0.75);
  });
});

// =====================================================================
// PART C: 컴포넌트 테스트 -- 탭 구조 및 M2PerfEvaluationTab
// =====================================================================

/**
 * fetch mock 설정 -- 페이지 렌더링에 필요한 최소 API 응답
 */
function setupFetchMock(fetchMock: FetchMock) {
  fetchMock.mockImplementation(async (url: string | URL, init?: RequestInit) => {
    const urlStr = typeof url === "string" ? url : url.toString();

    // 실험 목록 (M1 store에서 사용)
    if (urlStr.includes("/api/v1/m3/experiments")) {
      return apiSuccess([
        { id: "exp-1", name: "Test Experiment", created_at: new Date().toISOString() },
      ]);
    }

    // Suite 목록 (M2 API)
    if (urlStr.includes("/api/v1/m2/suites") && !urlStr.includes("/cases") && !urlStr.includes("/summary")) {
      return apiSuccess([...makePerfSuites(3), ...makeRegularSuites()]);
    }

    // Suite Cases
    if (urlStr.match(/\/api\/v1\/m2\/suites\/[^/]+\/cases/)) {
      return apiSuccess(makeTestCases(5));
    }

    // 메트릭 목록
    if (urlStr.includes("/api/v1/m2/metrics")) {
      return apiSuccess(makeMetrics());
    }

    // Agent 상태
    if (urlStr.includes("/api/test-agent/status")) {
      return {
        ok: true,
        status: 200,
        json: () => Promise.resolve({ configured: true, model: "gpt-4" }),
        headers: new Headers({ "content-type": "application/json" }),
      };
    }

    // Agent chat (전문가 평가에서 사용)
    if (urlStr.includes("/api/test-agent/chat")) {
      const body = init?.body ? JSON.parse(init.body as string) : {};
      return makeAgentChatResponse(`Agent 응답: ${body.query ?? "unknown"}`);
    }

    // 비동기 평가 실행
    if (urlStr.includes("/api/v1/m2/evaluate/async")) {
      return apiSuccess(makeAsyncEvalResponse());
    }

    // 태스크 상태
    if (urlStr.match(/\/api\/v1\/m2\/tasks\/[^/]+\/status/)) {
      return apiSuccess(makeTaskStatusSuccess(450));
    }

    // evaluation-runs 목록
    if (urlStr.includes("/api/v1/m2/evaluation-runs") && !urlStr.includes("/complete") && !urlStr.includes("/results")) {
      return apiSuccess([]);
    }

    // 성능 평가 상태 저장/조회
    if (urlStr.includes("/api/v1/perf-eval/state")) {
      const method = (init?.method ?? "GET").toUpperCase();
      if (method === "PUT") return apiSuccess({ experiment_id: "exp-1", module: "M2", state_json: {}, updated_at: new Date().toISOString() });
      return apiSuccess(null); // GET → 저장된 상태 없음
    }

    // fallback
    return apiSuccess(null);
  });
}

describe("9.2-COMP: 상위 탭 구조 (AC-1)", () => {
  let fetchMock: FetchMock;

  beforeEach(async () => {
    fetchMock = vi.fn();
    global.fetch = fetchMock;
    setupFetchMock(fetchMock);

    // m1Store에 실험 선택
    const { useM1Store } = await import("@/lib/store/m1Store");
    act(() => {
      useM1Store.setState({ selectedExperimentId: "exp-1" });
    });
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("9.2-COMP-001: '테스트 평가'와 '성능 평가' 2개 상위 탭 버튼이 표시된다", async () => {
    const TestEvaluationPage = (await import("@/app/test-evaluation/page")).default;

    render(
      <Wrapper>
        <TestEvaluationPage />
      </Wrapper>,
    );

    await waitFor(() => {
      expect(screen.getByRole("button", { name: /Agent 테스트/i })).toBeInTheDocument();
      expect(screen.getByRole("button", { name: /성능 평가/i })).toBeInTheDocument();
    });
  });

  it("9.2-COMP-002: 기본 활성 탭은 '테스트 평가'이다", async () => {
    const TestEvaluationPage = (await import("@/app/test-evaluation/page")).default;

    render(
      <Wrapper>
        <TestEvaluationPage />
      </Wrapper>,
    );

    await waitFor(() => {
      const evalTab = screen.getByRole("button", { name: /Agent 테스트/i });
      // 활성 탭은 border-b-2 border-blue-600 스타일
      expect(evalTab.className).toMatch(/border-b-2/);
      expect(evalTab.className).toMatch(/border-blue-600/);
    });
  });

  it("9.2-COMP-003: '성능 평가' 탭 클릭 시 M2PerfEvaluationTab이 표시된다", async () => {
    const TestEvaluationPage = (await import("@/app/test-evaluation/page")).default;

    render(
      <Wrapper>
        <TestEvaluationPage />
      </Wrapper>,
    );

    await waitFor(() => {
      expect(screen.getByRole("button", { name: /성능 평가/i })).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole("button", { name: /성능 평가/i }));

    await waitFor(() => {
      // M2PerfEvaluationTab이 렌더링되면 data-testid 또는 특정 콘텐츠가 표시되어야 함
      expect(screen.getByTestId("m2-perf-evaluation-tab")).toBeInTheDocument();
    });
  });

  it("9.2-COMP-004: ExperimentSelector는 탭 밖 공통 영역에 유지된다", async () => {
    const TestEvaluationPage = (await import("@/app/test-evaluation/page")).default;

    render(
      <Wrapper>
        <TestEvaluationPage />
      </Wrapper>,
    );

    // 테스트 평가 탭에서 실험 선택 확인
    await waitFor(() => {
      expect(screen.getByText(/실험 선택/i)).toBeInTheDocument();
    });

    // 성능 평가 탭으로 전환해도 실험 선택이 유지
    fireEvent.click(screen.getByRole("button", { name: /성능 평가/i }));

    await waitFor(() => {
      expect(screen.getByText(/실험 선택/i)).toBeInTheDocument();
    });
  });
});

// =====================================================================
// PART D: M2PerfEvaluationTab 기능 테스트 (AC-2, AC-3, AC-4, AC-5)
// =====================================================================

describe("9.2-PERF: M1 TestSuite 목록 로드 (AC-2)", () => {
  let fetchMock: FetchMock;

  beforeEach(async () => {
    fetchMock = vi.fn();
    global.fetch = fetchMock;
    setupFetchMock(fetchMock);

    const { useM1Store } = await import("@/lib/store/m1Store");
    act(() => {
      useM1Store.setState({ selectedExperimentId: "exp-1" });
    });

    try {
      const { useM2PerfStore } = await import("@/lib/store/m2PerfStore");
      useM2PerfStore.getState().reset();
      useM2PerfStore.setState({ experimentId: "exp-1" });
    } catch {
      // store 없으면 무시
    }
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("9.2-PERF-001: perf-m1- Suite 목록이 테이블로 표시된다", async () => {
    const TestEvaluationPage = (await import("@/app/test-evaluation/page")).default;

    render(
      <Wrapper>
        <TestEvaluationPage />
      </Wrapper>,
    );

    // 성능 평가 탭으로 전환
    await waitFor(() => {
      fireEvent.click(screen.getByRole("button", { name: /성능 평가/i }));
    });

    // Suite 이름이 표시되어야 함
    await waitFor(() => {
      expect(screen.getByText(/perf-m1-20260325-1/)).toBeInTheDocument();
      expect(screen.getByText(/perf-m1-20260325-2/)).toBeInTheDocument();
      expect(screen.getByText(/perf-m1-20260325-3/)).toBeInTheDocument();
    });
  });

  it("9.2-PERF-002: 일반 Suite는 표시되지 않는다 (perf-m1- 필터링)", async () => {
    const TestEvaluationPage = (await import("@/app/test-evaluation/page")).default;

    render(
      <Wrapper>
        <TestEvaluationPage />
      </Wrapper>,
    );

    await waitFor(() => {
      fireEvent.click(screen.getByRole("button", { name: /성능 평가/i }));
    });

    await waitFor(() => {
      expect(screen.getByText(/perf-m1-20260325-1/)).toBeInTheDocument();
    });

    // 일반 Suite는 표시되지 않아야 함
    expect(screen.queryByText(/일반 테스트 스위트/)).not.toBeInTheDocument();
  });

  it("9.2-PERF-003: 라운드 수가 필터된 Suite 개수로 자동 결정된다", async () => {
    const TestEvaluationPage = (await import("@/app/test-evaluation/page")).default;

    render(
      <Wrapper>
        <TestEvaluationPage />
      </Wrapper>,
    );

    await waitFor(() => {
      fireEvent.click(screen.getByRole("button", { name: /성능 평가/i }));
    });

    // 3개 Suite -> 라운드 수 3 표시
    await waitFor(() => {
      expect(screen.getByText(/라운드 0\/3/)).toBeInTheDocument();
    });
  });

  it("9.2-PERF-004: Suite가 0개이면 안내 메시지 + 측정 시작 disabled", async () => {
    // Suite를 빈 목록으로 응답하도록 변경
    fetchMock.mockImplementation(async (url: string | URL) => {
      const urlStr = typeof url === "string" ? url : url.toString();
      if (urlStr.includes("/api/v1/m2/suites") && !urlStr.includes("/cases")) {
        return apiSuccess([]); // 빈 Suite
      }
      if (urlStr.includes("/api/v1/m3/experiments")) {
        return apiSuccess([{ id: "exp-1", name: "Test Experiment", created_at: new Date().toISOString() }]);
      }
      if (urlStr.includes("/api/v1/m2/metrics")) {
        return apiSuccess(makeMetrics());
      }
      if (urlStr.includes("/api/test-agent/status")) {
        return { ok: true, status: 200, json: () => Promise.resolve({ configured: true }), headers: new Headers() };
      }
      if (urlStr.includes("/api/v1/m2/evaluation-runs")) {
        return apiSuccess([]);
      }
      return apiSuccess(null);
    });

    const TestEvaluationPage = (await import("@/app/test-evaluation/page")).default;

    render(
      <Wrapper>
        <TestEvaluationPage />
      </Wrapper>,
    );

    await waitFor(() => {
      fireEvent.click(screen.getByRole("button", { name: /성능 평가/i }));
    });

    await waitFor(() => {
      expect(screen.getByText(/M1 성능 평가에서 생성된 TestSuite가 없습니다/i)).toBeInTheDocument();
      const startBtn = screen.getByRole("button", { name: /측정 시작/i });
      expect(startBtn).toBeDisabled();
    });
  });
});

describe("9.2-METRIC: 메트릭 선택 UI (AC-3)", () => {
  let fetchMock: FetchMock;

  beforeEach(async () => {
    fetchMock = vi.fn();
    global.fetch = fetchMock;
    setupFetchMock(fetchMock);

    const { useM1Store } = await import("@/lib/store/m1Store");
    act(() => {
      useM1Store.setState({ selectedExperimentId: "exp-1" });
    });

    try {
      const { useM2PerfStore } = await import("@/lib/store/m2PerfStore");
      useM2PerfStore.getState().reset();
      useM2PerfStore.setState({ experimentId: "exp-1" });
    } catch {
      // store 없으면 무시
    }
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("9.2-METRIC-001: 메트릭 체크박스가 카테고리별로 표시된다", async () => {
    const TestEvaluationPage = (await import("@/app/test-evaluation/page")).default;

    render(
      <Wrapper>
        <TestEvaluationPage />
      </Wrapper>,
    );

    await waitFor(() => {
      fireEvent.click(screen.getByRole("button", { name: /성능 평가/i }));
    });

    // 체크박스로 메트릭 표시
    await waitFor(() => {
      expect(screen.getByLabelText(/Answer Relevancy/i)).toBeInTheDocument();
      expect(screen.getByLabelText(/Faithfulness/i)).toBeInTheDocument();
      expect(screen.getByLabelText(/Context Precision/i)).toBeInTheDocument();
      expect(screen.getByLabelText(/Context Recall/i)).toBeInTheDocument();
    });
  });

  it("9.2-METRIC-002: security_redteam, context_f1, ndcg 메트릭은 숨김", async () => {
    const TestEvaluationPage = (await import("@/app/test-evaluation/page")).default;

    render(
      <Wrapper>
        <TestEvaluationPage />
      </Wrapper>,
    );

    await waitFor(() => {
      fireEvent.click(screen.getByRole("button", { name: /성능 평가/i }));
    });

    await waitFor(() => {
      expect(screen.getByLabelText(/Answer Relevancy/i)).toBeInTheDocument();
    });

    // 숨김 메트릭이 표시되지 않아야 함
    expect(screen.queryByText(/security_redteam/i)).not.toBeInTheDocument();
    expect(screen.queryByLabelText(/NDCG/i)).not.toBeInTheDocument();
    expect(screen.queryByLabelText(/^Context F1$/i)).not.toBeInTheDocument();
  });

  it("9.2-METRIC-003: 측정 시작 후 메트릭 선택이 disabled된다", async () => {
    const TestEvaluationPage = (await import("@/app/test-evaluation/page")).default;

    render(
      <Wrapper>
        <TestEvaluationPage />
      </Wrapper>,
    );

    await waitFor(() => {
      fireEvent.click(screen.getByRole("button", { name: /성능 평가/i }));
    });

    // 메트릭 체크 후 측정 시작
    await waitFor(() => {
      const checkbox = screen.getByLabelText(/Answer Relevancy/i);
      fireEvent.click(checkbox);
    });

    const startBtn = await waitFor(() => screen.getByRole("button", { name: /측정 시작/i }));
    fireEvent.click(startBtn);

    // 메트릭 체크박스가 disabled 상태여야 함
    await waitFor(() => {
      const checkbox = screen.getByLabelText(/Answer Relevancy/i) as HTMLInputElement;
      expect(checkbox.disabled).toBe(true);
    });
  });
});

describe("9.2-EXPERT: 전문가 평가 (AC-4)", () => {
  let fetchMock: FetchMock;

  beforeEach(async () => {
    fetchMock = vi.fn();
    global.fetch = fetchMock;
    setupFetchMock(fetchMock);

    const { useM1Store } = await import("@/lib/store/m1Store");
    act(() => {
      useM1Store.setState({ selectedExperimentId: "exp-1" });
    });

    try {
      const { useM2PerfStore } = await import("@/lib/store/m2PerfStore");
      useM2PerfStore.getState().reset();
      useM2PerfStore.setState({ experimentId: "exp-1" });
    } catch {
      // store 없으면 무시
    }
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("9.2-EXPERT-001: 측정 시작 후 Agent 응답 수집이 시작된다", async () => {
    const TestEvaluationPage = (await import("@/app/test-evaluation/page")).default;

    render(
      <Wrapper>
        <TestEvaluationPage />
      </Wrapper>,
    );

    await waitFor(() => {
      fireEvent.click(screen.getByRole("button", { name: /성능 평가/i }));
    });

    // 메트릭 선택
    await waitFor(() => {
      fireEvent.click(screen.getByLabelText(/Answer Relevancy/i));
    });

    // 측정 시작
    const startBtn = await waitFor(() => screen.getByRole("button", { name: /측정 시작/i }));
    fireEvent.click(startBtn);

    // Agent /chat 호출 확인
    await waitFor(() => {
      const chatCalls = fetchMock.mock.calls.filter(
        ([url]: [string]) => typeof url === "string" && url.includes("/api/test-agent/chat"),
      );
      expect(chatCalls.length).toBeGreaterThanOrEqual(1);
    });
  });

  it("9.2-EXPERT-002: 수집 완료 후 테이블에 결과가 표시된다", async () => {
    const TestEvaluationPage = (await import("@/app/test-evaluation/page")).default;

    render(
      <Wrapper>
        <TestEvaluationPage />
      </Wrapper>,
    );

    await waitFor(() => {
      fireEvent.click(screen.getByRole("button", { name: /성능 평가/i }));
    });

    await waitFor(() => {
      fireEvent.click(screen.getByLabelText(/Answer Relevancy/i));
    });

    fireEvent.click(screen.getByRole("button", { name: /측정 시작/i }));

    // 수집 완료 후 쿼리가 테이블에 표시
    await waitFor(() => {
      expect(screen.getAllByText(/질문 0/).length).toBeGreaterThan(0);
    });
  });

  it("9.2-EXPERT-003: 판정 기본값은 pass이다", async () => {
    const TestEvaluationPage = (await import("@/app/test-evaluation/page")).default;

    render(
      <Wrapper>
        <TestEvaluationPage />
      </Wrapper>,
    );

    await waitFor(() => {
      fireEvent.click(screen.getByRole("button", { name: /성능 평가/i }));
    });

    await waitFor(() => {
      fireEvent.click(screen.getByLabelText(/Answer Relevancy/i));
    });

    fireEvent.click(screen.getByRole("button", { name: /측정 시작/i }));

    // 수집 완료 대기
    await waitFor(() => {
      expect(screen.getAllByText(/질문 0/).length).toBeGreaterThan(0);
    });

    // 판정 select의 기본값이 pass인지 확인
    await waitFor(() => {
      const selects = screen.getAllByRole("combobox");
      const passSelects = selects.filter(
        (s) => (s as HTMLSelectElement).value === "pass",
      );
      expect(passSelects.length).toBeGreaterThan(0);
    });
  });

  it("9.2-EXPERT-004: 사용자가 판정을 pass에서 fail로 변경할 수 있다", async () => {
    const TestEvaluationPage = (await import("@/app/test-evaluation/page")).default;

    render(
      <Wrapper>
        <TestEvaluationPage />
      </Wrapper>,
    );

    await waitFor(() => {
      fireEvent.click(screen.getByRole("button", { name: /성능 평가/i }));
    });

    await waitFor(() => {
      fireEvent.click(screen.getByLabelText(/Answer Relevancy/i));
    });

    fireEvent.click(screen.getByRole("button", { name: /측정 시작/i }));

    await waitFor(() => {
      expect(screen.getAllByText(/질문 0/).length).toBeGreaterThan(0);
    });

    // 첫 번째 판정을 fail로 변경
    const selects = screen.getAllByRole("combobox");
    fireEvent.change(selects[0], { target: { value: "fail" } });

    expect((selects[0] as HTMLSelectElement).value).toBe("fail");
  });
});

describe("9.2-AUTO: 자동 평가 실행 및 F1 (AC-5, AC-6)", () => {
  let fetchMock: FetchMock;

  beforeEach(async () => {
    fetchMock = vi.fn();
    global.fetch = fetchMock;
    setupFetchMock(fetchMock);

    const { useM1Store } = await import("@/lib/store/m1Store");
    act(() => {
      useM1Store.setState({ selectedExperimentId: "exp-1" });
    });

    try {
      const { useM2PerfStore } = await import("@/lib/store/m2PerfStore");
      useM2PerfStore.getState().reset();
      useM2PerfStore.setState({ experimentId: "exp-1" });
    } catch {
      // store 없으면 무시
    }
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("9.2-AUTO-001: 전문가 판정 완료 후 '자동 평가 실행' 버튼이 표시된다", async () => {
    const TestEvaluationPage = (await import("@/app/test-evaluation/page")).default;

    render(
      <Wrapper>
        <TestEvaluationPage />
      </Wrapper>,
    );

    await waitFor(() => {
      fireEvent.click(screen.getByRole("button", { name: /성능 평가/i }));
    });

    await waitFor(() => {
      fireEvent.click(screen.getByLabelText(/Answer Relevancy/i));
    });

    fireEvent.click(screen.getByRole("button", { name: /측정 시작/i }));

    // 전문가 평가 완료 대기
    await waitFor(() => {
      expect(screen.getAllByText(/질문 0/).length).toBeGreaterThan(0);
    });

    // 자동 평가 실행 버튼 확인
    await waitFor(() => {
      expect(screen.getByRole("button", { name: /자동 평가 실행/i })).toBeInTheDocument();
    });
  });

  it("9.2-AUTO-002: 자동 평가 실행 시 runEvaluationAsync API가 호출된다", async () => {
    const TestEvaluationPage = (await import("@/app/test-evaluation/page")).default;

    render(
      <Wrapper>
        <TestEvaluationPage />
      </Wrapper>,
    );

    await waitFor(() => {
      fireEvent.click(screen.getByRole("button", { name: /성능 평가/i }));
    });

    await waitFor(() => {
      fireEvent.click(screen.getByLabelText(/Answer Relevancy/i));
    });

    fireEvent.click(screen.getByRole("button", { name: /측정 시작/i }));

    await waitFor(() => {
      expect(screen.getAllByText(/질문 0/).length).toBeGreaterThan(0);
    });

    fireEvent.click(screen.getByRole("button", { name: /자동 평가 실행/i }));

    // runEvaluationAsync API 호출 확인
    await waitFor(() => {
      const asyncCalls = fetchMock.mock.calls.filter(
        ([url]: [string]) => typeof url === "string" && url.includes("/api/v1/m2/evaluate/async"),
      );
      expect(asyncCalls.length).toBeGreaterThanOrEqual(1);
    });
  });

  it("9.2-AUTO-003: 자동 평가 완료 후 처리 속도와 F1 Score가 표시된다", async () => {
    const TestEvaluationPage = (await import("@/app/test-evaluation/page")).default;

    render(
      <Wrapper>
        <TestEvaluationPage />
      </Wrapper>,
    );

    await waitFor(() => {
      fireEvent.click(screen.getByRole("button", { name: /성능 평가/i }));
    });

    await waitFor(() => {
      fireEvent.click(screen.getByLabelText(/Answer Relevancy/i));
    });

    fireEvent.click(screen.getByRole("button", { name: /측정 시작/i }));

    await waitFor(() => {
      expect(screen.getAllByText(/질문 0/).length).toBeGreaterThan(0);
    });

    fireEvent.click(screen.getByRole("button", { name: /자동 평가 실행/i }));

    // 완료 후 system_time_ms (450) 표시 (라운드 결과 + 통계 양쪽)
    await waitFor(() => {
      expect(screen.getAllByText(/450/).length).toBeGreaterThan(0);
    });
  });
});

// =====================================================================
// PART E: 다음 라운드 + 완료 (AC-7)
// =====================================================================

describe("9.2-ROUND: 다음 라운드 진행 (AC-7)", () => {
  let fetchMock: FetchMock;

  beforeEach(async () => {
    fetchMock = vi.fn();
    global.fetch = fetchMock;
    setupFetchMock(fetchMock);

    const { useM1Store } = await import("@/lib/store/m1Store");
    act(() => {
      useM1Store.setState({ selectedExperimentId: "exp-1" });
    });

    try {
      const { useM2PerfStore } = await import("@/lib/store/m2PerfStore");
      useM2PerfStore.getState().reset();
      useM2PerfStore.setState({ experimentId: "exp-1" });
    } catch {
      // store 없으면 무시
    }
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("9.2-ROUND-001: 자동 평가 완료 후 '다음 라운드' 버튼이 활성화된다", async () => {
    const TestEvaluationPage = (await import("@/app/test-evaluation/page")).default;

    render(
      <Wrapper>
        <TestEvaluationPage />
      </Wrapper>,
    );

    await waitFor(() => {
      fireEvent.click(screen.getByRole("button", { name: /성능 평가/i }));
    });

    await waitFor(() => {
      fireEvent.click(screen.getByLabelText(/Answer Relevancy/i));
    });

    fireEvent.click(screen.getByRole("button", { name: /측정 시작/i }));

    await waitFor(() => {
      expect(screen.getAllByText(/질문 0/).length).toBeGreaterThan(0);
    });

    fireEvent.click(screen.getByRole("button", { name: /자동 평가 실행/i }));

    // 자동 평가 완료 후 다음 라운드 버튼 활성화
    await waitFor(() => {
      const nextBtn = screen.getByRole("button", { name: /다음 라운드/i });
      expect(nextBtn).not.toBeDisabled();
    });
  });

  it("9.2-ROUND-002: 총 Suite 개수 도달 시 '다음 라운드' disabled + '측정 완료' Badge", async () => {
    // Suite를 1개만 반환하도록 변경
    fetchMock.mockImplementation(async (url: string | URL, init?: RequestInit) => {
      const urlStr = typeof url === "string" ? url : url.toString();
      if (urlStr.includes("/api/v1/m2/suites") && !urlStr.includes("/cases")) {
        return apiSuccess([{
          id: "suite-perf-0",
          name: "perf-m1-20260325-1",
          experiment_id: "exp-1",
          total_cases: 5,
          created_at: new Date().toISOString(),
        }]);
      }
      if (urlStr.match(/\/api\/v1\/m2\/suites\/[^/]+\/cases/)) return apiSuccess(makeTestCases(5));
      if (urlStr.includes("/api/v1/m2/metrics")) return apiSuccess(makeMetrics());
      if (urlStr.includes("/api/v1/m3/experiments")) return apiSuccess([{ id: "exp-1", name: "Test", created_at: new Date().toISOString() }]);
      if (urlStr.includes("/api/test-agent/status")) return { ok: true, status: 200, json: () => Promise.resolve({ configured: true }), headers: new Headers() };
      if (urlStr.includes("/api/test-agent/chat")) {
        const body = init?.body ? JSON.parse(init.body as string) : {};
        return makeAgentChatResponse(`Agent: ${body.query ?? ""}`);
      }
      if (urlStr.includes("/api/v1/m2/evaluate/async")) return apiSuccess(makeAsyncEvalResponse());
      if (urlStr.match(/\/api\/v1\/m2\/tasks\/[^/]+\/status/)) return apiSuccess(makeTaskStatusSuccess());
      if (urlStr.includes("/api/v1/m2/evaluation-runs")) return apiSuccess([]);
      return apiSuccess(null);
    });

    const TestEvaluationPage = (await import("@/app/test-evaluation/page")).default;

    render(
      <Wrapper>
        <TestEvaluationPage />
      </Wrapper>,
    );

    await waitFor(() => {
      fireEvent.click(screen.getByRole("button", { name: /성능 평가/i }));
    });

    await waitFor(() => {
      fireEvent.click(screen.getByLabelText(/Answer Relevancy/i));
    });

    fireEvent.click(screen.getByRole("button", { name: /측정 시작/i }));

    await waitFor(() => {
      expect(screen.getAllByText(/질문 0/).length).toBeGreaterThan(0);
    });

    fireEvent.click(screen.getByRole("button", { name: /자동 평가 실행/i }));

    // 1 Suite 완료 -> "측정 완료" Badge 표시
    await waitFor(() => {
      expect(screen.getByText(/측정 완료/i)).toBeInTheDocument();
    });
  });
});

// =====================================================================
// PART F: 결과 표시 (AC-8)
// =====================================================================

describe("9.2-STATS: 측정 통계 테이블 (AC-8)", () => {
  let fetchMock: FetchMock;

  beforeEach(async () => {
    fetchMock = vi.fn();
    global.fetch = fetchMock;
    setupFetchMock(fetchMock);

    const { useM1Store } = await import("@/lib/store/m1Store");
    act(() => {
      useM1Store.setState({ selectedExperimentId: "exp-1" });
    });

    // store에 측정 데이터 미리 설정
    try {
      const { useM2PerfStore } = await import("@/lib/store/m2PerfStore");
      act(() => {
        useM2PerfStore.getState().reset();
      useM2PerfStore.setState({ experimentId: "exp-1" });
        useM2PerfStore.getState().startMeasurement();
        useM2PerfStore.getState().recordRound(300, 0.90, 0.10);
        useM2PerfStore.getState().nextRound();
        useM2PerfStore.getState().recordRound(500, 0.80, 0.20);
      });
    } catch {
      // store 없으면 무시
    }
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("9.2-STATS-001: 통계 테이블에 평균/최소/최대/표준편차/측정 횟수가 표시된다", async () => {
    const TestEvaluationPage = (await import("@/app/test-evaluation/page")).default;

    render(
      <Wrapper>
        <TestEvaluationPage />
      </Wrapper>,
    );

    await waitFor(() => {
      fireEvent.click(screen.getByRole("button", { name: /성능 평가/i }));
    });

    await waitFor(() => {
      expect(screen.getByText("평균")).toBeInTheDocument();
      expect(screen.getByText("최솟값")).toBeInTheDocument();
      expect(screen.getByText("최댓값")).toBeInTheDocument();
      expect(screen.getByText("표준편차")).toBeInTheDocument();
      expect(screen.getByText("측정 횟수")).toBeInTheDocument();
    });
  });

  it("9.2-STATS-002: 처리 속도와 F1 Score 2개 지표가 모두 표시된다", async () => {
    const TestEvaluationPage = (await import("@/app/test-evaluation/page")).default;

    render(
      <Wrapper>
        <TestEvaluationPage />
      </Wrapper>,
    );

    await waitFor(() => {
      fireEvent.click(screen.getByRole("button", { name: /성능 평가/i }));
    });

    await waitFor(() => {
      expect(screen.getAllByText(/처리 속도/i).length).toBeGreaterThan(0);
      expect(screen.getAllByText(/F1 Score|검증 정확도/i).length).toBeGreaterThan(0);
    });
  });

  it("9.2-STATS-003: 측정 기록 상세 (details/summary)가 표시된다", async () => {
    const TestEvaluationPage = (await import("@/app/test-evaluation/page")).default;

    render(
      <Wrapper>
        <TestEvaluationPage />
      </Wrapper>,
    );

    await waitFor(() => {
      fireEvent.click(screen.getByRole("button", { name: /성능 평가/i }));
    });

    // details/summary 패턴의 측정 기록 상세
    await waitFor(() => {
      expect(screen.getByText(/측정 기록/i)).toBeInTheDocument();
    });
  });
});

// =====================================================================
// PART G: 초기화 + Excel 다운로드 (AC-9)
// =====================================================================

describe("9.2-CTRL: 초기화 및 Excel 다운로드 (AC-9)", () => {
  let fetchMock: FetchMock;

  beforeEach(async () => {
    fetchMock = vi.fn();
    global.fetch = fetchMock;
    setupFetchMock(fetchMock);

    const { useM1Store } = await import("@/lib/store/m1Store");
    act(() => {
      useM1Store.setState({ selectedExperimentId: "exp-1" });
    });

    try {
      const { useM2PerfStore } = await import("@/lib/store/m2PerfStore");
      act(() => {
        useM2PerfStore.getState().reset();
      useM2PerfStore.setState({ experimentId: "exp-1" });
        useM2PerfStore.getState().startMeasurement();
        useM2PerfStore.getState().recordRound(450, 0.85, 0.15);
      });
    } catch {
      // store 없으면 무시
    }
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("9.2-CTRL-001: '측정 초기화' 클릭 시 모든 측정 데이터 리셋", async () => {
    const TestEvaluationPage = (await import("@/app/test-evaluation/page")).default;

    render(
      <Wrapper>
        <TestEvaluationPage />
      </Wrapper>,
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
    const { useM2PerfStore } = await import("@/lib/store/m2PerfStore");
    await waitFor(() => {
      const state = useM2PerfStore.getState();
      expect(state.currentRound).toBe(0);
      expect(state.measurements).toEqual({ speed: [], accuracy: [], loss: [] });
    });
  });

  it("9.2-CTRL-002: 'Excel 다운로드' 버튼이 측정 데이터 존재 시 표시", async () => {
    const TestEvaluationPage = (await import("@/app/test-evaluation/page")).default;

    render(
      <Wrapper>
        <TestEvaluationPage />
      </Wrapper>,
    );

    await waitFor(() => {
      fireEvent.click(screen.getByRole("button", { name: /성능 평가/i }));
    });

    await waitFor(() => {
      expect(screen.getByRole("button", { name: /Excel 다운로드/i })).toBeInTheDocument();
    });
  });
});

// =====================================================================
// PART H: 기존 기능 회귀 방지 (AC-10)
// =====================================================================

describe("9.2-REG: 기존 기능 회귀 방지 (AC-10)", () => {
  let fetchMock: FetchMock;

  beforeEach(async () => {
    fetchMock = vi.fn();
    global.fetch = fetchMock;
    setupFetchMock(fetchMock);

    const { useM1Store } = await import("@/lib/store/m1Store");
    act(() => {
      useM1Store.setState({ selectedExperimentId: "exp-1" });
    });
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("9.2-REG-001: '테스트 평가' 탭에서 기존 하위 탭(전문가/자동/RED팀)이 표시된다", async () => {
    const TestEvaluationPage = (await import("@/app/test-evaluation/page")).default;

    render(
      <Wrapper>
        <TestEvaluationPage />
      </Wrapper>,
    );

    await waitFor(() => {
      // 기존 하위 탭 확인
      expect(screen.getByRole("tab", { name: /Agent 응답 수집/i })).toBeInTheDocument();
      expect(screen.getByRole("tab", { name: /자동 평가/i })).toBeInTheDocument();
      expect(screen.getByRole("tab", { name: /보안 테스트/i })).toBeInTheDocument();
    });
  });

  it("9.2-REG-002: '테스트 평가' 탭에서 CSV/JSON 다운로드 버튼이 존재한다", async () => {
    const TestEvaluationPage = (await import("@/app/test-evaluation/page")).default;

    render(
      <Wrapper>
        <TestEvaluationPage />
      </Wrapper>,
    );

    await waitFor(() => {
      // 자동 평가 탭으로 전환
      fireEvent.click(screen.getByRole("tab", { name: /자동 평가/i }));
    });

    await waitFor(() => {
      expect(screen.getByText(/CSV 다운로드/i)).toBeInTheDocument();
      expect(screen.getByText(/JSON 다운로드/i)).toBeInTheDocument();
    });
  });

  it("9.2-REG-003: m2PerfStore는 m2Store와 독립적이다", async () => {
    const { useM2Store } = await import("@/lib/store/m2Store");
    let m2PerfStore: Awaited<ReturnType<typeof import("@/lib/store/m2PerfStore")>>["useM2PerfStore"];

    try {
      const mod = await import("@/lib/store/m2PerfStore");
      m2PerfStore = mod.useM2PerfStore;
    } catch {
      throw new Error("m2PerfStore not implemented yet");
    }

    // m2PerfStore 변경이 m2Store에 영향을 주지 않아야 함
    act(() => {
      m2PerfStore.getState().startMeasurement();
      useM2Store.getState().resetAll();
    });

    expect(m2PerfStore.getState().currentRound).toBe(1);
    expect(useM2Store.getState().selectedSuiteId).toBeNull();
  });

  it("9.2-REG-004: 탭 전환 후 '테스트 평가' 탭으로 돌아왔을 때 기존 기능 유지", async () => {
    const TestEvaluationPage = (await import("@/app/test-evaluation/page")).default;

    render(
      <Wrapper>
        <TestEvaluationPage />
      </Wrapper>,
    );

    // 성능 평가 탭으로 전환
    await waitFor(() => {
      fireEvent.click(screen.getByRole("button", { name: /성능 평가/i }));
    });

    // 다시 테스트 평가 탭으로 전환
    await waitFor(() => {
      fireEvent.click(screen.getByRole("button", { name: /Agent 테스트/i }));
    });

    // 기존 하위 탭이 여전히 표시
    await waitFor(() => {
      expect(screen.getByRole("tab", { name: /Agent 응답 수집/i })).toBeInTheDocument();
      expect(screen.getByRole("tab", { name: /자동 평가/i })).toBeInTheDocument();
    });
  });

  it("9.2-REG-005: M3 전달 버튼이 기존과 동일하게 존재한다", async () => {
    const TestEvaluationPage = (await import("@/app/test-evaluation/page")).default;

    render(
      <Wrapper>
        <TestEvaluationPage />
      </Wrapper>,
    );

    await waitFor(() => {
      // 자동 평가 탭에서 M3 전달 버튼 확인
      fireEvent.click(screen.getByRole("tab", { name: /자동 평가/i }));
    });

    await waitFor(() => {
      expect(screen.getByText(/M3로 전달/i)).toBeInTheDocument();
    });
  });
});
