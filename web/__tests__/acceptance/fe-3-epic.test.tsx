/**
 * FE-3 Epic Integration: 데이터 생성(M1) 전체 흐름 — Vitest + RTL
 *
 * 범위:
 * - 실험 생성 후 M1 페이지 downstream 섹션 노출
 * - 템플릿 생성 + 목록 갱신
 * - 시드 데이터 업로드
 * - 테스트케이스 생성
 * - 골드 레이블 수정
 * - 벤치마크 실행
 * - M2 전달
 */

import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
import { render, screen, fireEvent, waitFor, within, act } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import React from "react";
import fs from "fs";
import path from "path";

vi.mock("recharts", () => ({
  BarChart: ({ children }: { children: React.ReactNode }) => (
    <div data-testid="bar-chart">{children}</div>
  ),
  Bar: ({ children }: { children: React.ReactNode }) => <div>{children}</div>,
  XAxis: () => <div />,
  YAxis: () => <div />,
  CartesianGrid: () => <div />,
  Tooltip: () => <div />,
  ResponsiveContainer: ({ children }: { children: React.ReactNode }) => <div>{children}</div>,
  Cell: () => <div />,
}));

const WEB_ROOT = path.resolve(__dirname, "..", "..");

function fileExists(relativePath: string): boolean {
  return fs.existsSync(path.join(WEB_ROOT, relativePath));
}

async function importModule<T = Record<string, unknown>>(modulePath: string): Promise<T> {
  return import(/* @vite-ignore */ modulePath) as Promise<T>;
}

function createQueryWrapper() {
  const queryClient = new QueryClient({
    defaultOptions: {
      queries: { retry: false },
      mutations: { retry: false },
    },
  });

  return function Wrapper({ children }: { children: React.ReactNode }) {
    return (
      <QueryClientProvider client={queryClient}>
        {children}
      </QueryClientProvider>
    );
  };
}

function jsonResponse<T>(data: T, ok = true, status = 200) {
  return Promise.resolve({
    ok,
    status,
    json: () => Promise.resolve({ status: "success", data }),
  });
}

function parseJsonBody(options?: RequestInit): Record<string, unknown> | null {
  if (typeof options?.body !== "string") return null;
  try {
    return JSON.parse(options.body) as Record<string, unknown>;
  } catch {
    return null;
  }
}

type EpicMockState = {
  experiments: Array<{ id: string; name: string; created_at: string; updated_at: string }>;
  templates: Array<{
    id: string;
    agent_type: string;
    parameters: Record<string, unknown> | null;
    is_default: boolean;
    created_at: string;
    updated_at: string;
  }>;
  createdTemplateId: string | null;
  generatePayload: Record<string, unknown> | null;
  benchmarkPayload: Record<string, unknown> | null;
  transferPayload: Record<string, unknown> | null;
};

function createEpicFetchMock() {
  const state: EpicMockState = {
    experiments: [
      {
        id: "exp-1",
        name: "실험 A",
        created_at: "2026-03-01T00:00:00Z",
        updated_at: "2026-03-01T00:00:00Z",
      },
    ],
    templates: [
      {
        id: "tmpl-1",
        agent_type: "qa",
        parameters: null,
        is_default: false,
        created_at: "2026-03-01T00:00:00Z",
        updated_at: "2026-03-01T00:00:00Z",
      },
      {
        id: "tmpl-2",
        agent_type: "rag",
        parameters: null,
        is_default: false,
        created_at: "2026-03-02T00:00:00Z",
        updated_at: "2026-03-02T00:00:00Z",
      },
    ],
    createdTemplateId: null,
    generatePayload: null,
    benchmarkPayload: null,
    transferPayload: null,
  };

  const fetchMock = vi.fn().mockImplementation((url: string, options?: RequestInit) => {
    if (url.includes("/api/v1/experiments") && options?.method === "GET") {
      return jsonResponse({ experiments: state.experiments, total: state.experiments.length });
    }

    if (url.includes("/api/v1/experiments") && options?.method === "POST") {
      const body = parseJsonBody(options);
      const name = String(body?.name ?? "새 실험");
      const experiment = {
        id: `exp-${state.experiments.length + 1}`,
        name,
        created_at: "2026-03-18T00:00:00Z",
        updated_at: "2026-03-18T00:00:00Z",
      };
      state.experiments = [...state.experiments, experiment];
      return jsonResponse(experiment, true, 201);
    }

    if (url.includes("/api/v1/m1/templates") && options?.method === "GET") {
      return jsonResponse({ templates: state.templates, total: state.templates.length });
    }

    if (url.includes("/api/v1/m1/templates") && options?.method === "POST") {
      const body = parseJsonBody(options);
      const agentType = String(body?.agent_type ?? "custom");
      const template = {
        id: `tmpl-${state.templates.length + 1}`,
        agent_type: agentType,
        parameters: null,
        is_default: false,
        created_at: "2026-03-18T00:00:00Z",
        updated_at: "2026-03-18T00:00:00Z",
      };
      state.templates = [...state.templates, template];
      state.createdTemplateId = template.id;
      return jsonResponse(template, true, 201);
    }

    if (url.includes("/api/v1/m1/seed-data") && options?.method === "POST") {
      return jsonResponse({ s3_path: "/s3/seed/sample.md" });
    }

    if (url.includes("/api/v1/m1/generate") && options?.method === "POST") {
      state.generatePayload = parseJsonBody(options);
      return jsonResponse({
        test_cases: [
          {
            id: "tc-1",
            input: { query: "서비스 가입 절차를 설명해주세요.", context: ["가입 안내 문서"] },
            expected_output: { response: "1단계: 회원가입", retrieval_gt: [] },
            metadata: { difficulty: "easy", agent_type: "general" },
            validation_status: "PENDING",
          },
          {
            id: "tc-2",
            input: { query: "API 인증 방법은?", context: ["API 문서"] },
            expected_output: { response: "Bearer 토큰 사용", retrieval_gt: [] },
            metadata: { difficulty: "medium", agent_type: "technical" },
            validation_status: "PENDING",
          },
        ],
        total_generated: 2,
        generation_time_seconds: 1.2,
        llm_time_seconds: 0.9,
        estimated_cost_usd: 0.0123,
      });
    }

    if (url.includes("/api/v1/m1/benchmark") && options?.method === "POST") {
      state.benchmarkPayload = parseJsonBody(options);
      return jsonResponse({
        precision: 0.9,
        recall: 0.85,
        f1: 0.87,
        meets_nfr: true,
        total: 2,
        true_positive: 1,
        false_positive: 0,
        true_negative: 1,
        false_negative: 0,
        predicted_labels: ["FAILED", "PASSED"],
      });
    }

    if (url.includes("/api/v1/transfer/testcases") && options?.method === "POST") {
      state.transferPayload = parseJsonBody(options);
      return jsonResponse({
        suite_id: "suite-1",
        artifact_path: "/data/suite-1.json",
        total_received: 2,
        total_passed: 2,
        total_excluded: 0,
      });
    }

    return jsonResponse(null);
  });

  return { fetchMock, state };
}

describe("FE-3 Epic Integration", () => {
  beforeEach(async () => {
    vi.restoreAllMocks();

    const storeModule = await importModule<{
      useM1Store: {
        getState: () => {
          setSelectedExperimentId: (id: string) => void;
          clearSelectedExperimentId: () => void;
          setSuiteName: (name: string) => void;
          clearTestCases: () => void;
          clearUploadedFiles: () => void;
          clearBenchmarkResult: () => void;
        };
      };
    }>("@/lib/store/m1Store");

    act(() => {
      storeModule.useM1Store.getState().setSelectedExperimentId("__reset__");
      storeModule.useM1Store.getState().clearSelectedExperimentId();
      storeModule.useM1Store.getState().setSuiteName("");
      storeModule.useM1Store.getState().clearTestCases();
      storeModule.useM1Store.getState().clearUploadedFiles();
      storeModule.useM1Store.getState().clearBenchmarkResult();
    });
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("Epic FE-3 전체 흐름을 실험 생성부터 M2 전달까지 연결한다", async () => {
    expect(fileExists("app/data-generation/page.tsx")).toBe(true);
    expect(fileExists("components/m1/ExperimentSelector.tsx")).toBe(true);
    expect(fileExists("components/m1/TemplateManager.tsx")).toBe(true);
    expect(fileExists("components/m1/SeedDataUploader.tsx")).toBe(true);
    expect(fileExists("components/m1/GenerationForm.tsx")).toBe(true);
    expect(fileExists("components/m1/TestCasesTable.tsx")).toBe(true);
    expect(fileExists("components/m1/BenchmarkPanel.tsx")).toBe(true);

    const { fetchMock, state } = createEpicFetchMock();
    vi.stubGlobal("fetch", fetchMock);

    const storeModule = await importModule<{
      useM1Store: {
        getState: () => {
          setSuiteName: (name: string) => void;
        };
      };
    }>("@/lib/store/m1Store");

    act(() => {
      storeModule.useM1Store.getState().setSuiteName("FE-3 Epic Suite");
    });

    const mod = await importModule<{ default: React.FC }>("@/app/data-generation/page");
    const Wrapper = createQueryWrapper();

    render(
      <Wrapper>
        <mod.default />
      </Wrapper>
    );

    expect(screen.getByText("실험을 선택하면 템플릿 관리 영역이 표시됩니다.")).toBeVisible();

    await waitFor(() => {
      expect(screen.getByRole("option", { name: /실험 A/ })).toBeInTheDocument();
    });

    fireEvent.change(screen.getByPlaceholderText("새 실험 이름을 입력하세요"), {
      target: { value: "통합 실험" },
    });
    fireEvent.click(screen.getByRole("button", { name: "생성" }));

    await waitFor(() => {
      expect(screen.getByText("템플릿 관리")).toBeVisible();
      expect(screen.getByText("시드 데이터 업로드")).toBeVisible();
      expect(screen.getByText("데이터 생성")).toBeVisible();
    });

    fireEvent.click(screen.getByRole("button", { name: "템플릿 추가" }));

    const templateDialog = await screen.findByRole("dialog");
    fireEvent.change(within(templateDialog).getByPlaceholderText("Agent 유형 (예: 역량진단, 상담, 학습멘토)"), {
      target: { value: "seo-agent" },
    });
    fireEvent.click(within(templateDialog).getByRole("button", { name: "저장" }));

    await waitFor(() => {
      expect(state.createdTemplateId).toBeTruthy();
      expect(screen.getByText("seo-agent")).toBeInTheDocument();
    });
    const createdTemplateId = state.createdTemplateId!;

    const seedFile = new File(["seed content"], "sample.md", { type: "text/markdown" });
    const seedInput = document.querySelector(
      'input[type="file"][accept=".txt,.pdf,.md,.json"]'
    ) as HTMLInputElement | null;
    expect(seedInput).toBeTruthy();

    fireEvent.change(seedInput!, { target: { files: [seedFile] } });

    await waitFor(() => {
      expect(screen.getByText("/s3/seed/sample.md")).toBeInTheDocument();
    });

    const templateSelect = screen.getByLabelText("Agent 유형") as HTMLSelectElement;
    fireEvent.change(templateSelect, { target: { value: createdTemplateId } });

    fireEvent.change(screen.getByLabelText("시드 데이터"), {
      target: { value: "/s3/seed/sample.md" },
    });

    fireEvent.click(screen.getByRole("button", { name: "생성" }));

    await waitFor(() => {
      expect(screen.getByText("테스트케이스 (2건)")).toBeVisible();
      expect(screen.getByText("서비스 가입 절차를 설명해주세요.")).toBeVisible();
      expect(state.generatePayload).toMatchObject({
        template_id: createdTemplateId,
        num_questions: 10,
        seed_data_path: "/s3/seed/sample.md",
      });
    });

    const firstRow = screen
      .getByText("서비스 가입 절차를 설명해주세요.")
      .closest("tr") as HTMLTableRowElement;
    const goldLabelSelect = within(firstRow).getByDisplayValue("PASSED") as HTMLSelectElement;
    fireEvent.change(goldLabelSelect, { target: { value: "FAILED" } });

    fireEvent.click(screen.getByRole("button", { name: "벤치마크 실행" }));

    await waitFor(() => {
      expect(state.benchmarkPayload).toMatchObject({
        gold_labels: ["FAILED", "PASSED"],
      });
      expect(screen.getByText("메트릭 요약")).toBeVisible();
      expect(screen.getByText("0.9000")).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole("button", { name: "M2로 전달" }));

    await waitFor(() => {
      expect(state.transferPayload).toMatchObject({
        experiment_id: "exp-2",
        suite_name: "FE-3 Epic Suite",
      });

      const transferPayload = state.transferPayload as {
        test_cases: Array<{ validation_status: string; id: string }>;
      };
      expect(transferPayload.test_cases[0].validation_status).toBe("FAILED");
      expect(transferPayload.test_cases[1].validation_status).toBe("PASSED");
    });

    const { useToastStore } = await importModule<{
      useToastStore: { getState: () => { toasts: Array<{ type: string; message: string }> } };
    }>("@/lib/hooks/useToast");

    await waitFor(() => {
      const toasts = useToastStore.getState().toasts;
      expect(
        toasts.some((toast) => toast.type === "success" && toast.message.includes("M2로 전달되었습니다"))
      ).toBe(true);
    });
  });
});
