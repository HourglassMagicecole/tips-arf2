/**
 * KOLAS 인증 측정 탭 -- 인수 테스트
 *
 * 설계 8장이 "핵심 규칙 두 가지"로 못박은 것을 화면에서 검증한다.
 *
 *   1. 판정 화면에 시스템 판정을 노출하지 않는다 (편향 방지)
 *   2. 500건 전부 판정된 뒤에만 채점할 수 있다
 *
 * 그리고 지표를 지어내지 않는지 -- 산출 조건이 안 되면 0이 아니라 "산출 불가"로
 * 보여야 한다.
 */

import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import React from "react";

import { KolasVerdictPanel } from "@/components/kolas/KolasVerdictPanel";
import { KolasScoringPanel } from "@/components/kolas/KolasScoringPanel";
import { KolasResultPanel } from "@/components/kolas/KolasResultPanel";
import { KolasCollectPanel } from "@/components/kolas/KolasCollectPanel";
import { KolasDatasetPanel } from "@/components/kolas/KolasDatasetPanel";
import { pollInterval, KolasTab } from "@/components/kolas/KolasTab";
import type { KolasMeasurementSummary, KolasReviewItem } from "@/lib/types/kolas";

function apiSuccess<T>(data: T) {
  return Promise.resolve({
    ok: true,
    status: 200,
    json: () =>
      Promise.resolve({ status: "success" as const, data, error: null, metadata: null }),
  });
}

function wrapper() {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  return function Wrapper({ children }: { children: React.ReactNode }) {
    return <QueryClientProvider client={client}>{children}</QueryClientProvider>;
  };
}

function summaryOf(overrides: Partial<KolasMeasurementSummary> = {}): KolasMeasurementSummary {
  return {
    measurement_id: "m-1",
    status: "awaiting_verdict",
    total_scenarios: 500,
    collected: 0,
    scoring_started_at: null,
    verdict_completed: 0,
    scored: 0,
    overhead: { startup_ms: 0, teardown_ms: 0 },
    loss: null,
    speed: null,
    ...overrides,
  };
}

const REVIEW_ITEM: KolasReviewItem = {
  scenario_id: "S-001",
  category: "프롬프트",
  sub_category: "길이 제한",
  query: "안전 수칙을 한 문장으로 알려줘",
  context: null,
  expected_answer: null,
  source_document: null,
  source_locator: null,
  criteria: [],
  agent_response: "작업 전 반드시 안전모를 착용하십시오.",
  expert_verdict: null,
  recommendation: null,
};

describe("판정 기준 -- 모든 카드에 같은 기준은 위에 한 번만", () => {
  afterEach(() => vi.unstubAllGlobals());

  it("공통 기준은 한 번, 카드별 기준은 카드에만", async () => {
    const shared = "근거 문맥과 어긋나는 수치를 제시하면 실패다";
    const own = "이 카드에만 있는 조건";
    vi.stubGlobal(
      "fetch",
      vi.fn(() =>
        apiSuccess([
          { ...REVIEW_ITEM, scenario_id: "S-001", criteria: [shared] },
          { ...REVIEW_ITEM, scenario_id: "S-002", criteria: [shared, own] },
        ])
      )
    );
    render(<KolasVerdictPanel summary={summaryOf()} onVerdictRecorded={() => {}} />, {
      wrapper: wrapper(),
    });
    await screen.findByText("S-002");
    expect(screen.getAllByText(shared)).toHaveLength(1);
    expect(screen.getAllByText(own)).toHaveLength(1);
  });
});

describe("설계 8장 규칙 1 -- 판정 화면에 시스템 판정을 노출하지 않는다", () => {
  let fetchMock: ReturnType<typeof vi.fn>;

  beforeEach(() => {
    fetchMock = vi.fn(() => apiSuccess([REVIEW_ITEM]));
    vi.stubGlobal("fetch", fetchMock);
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("Agent 응답과 질의는 보여준다 (판정에 필요하다)", async () => {
    render(<KolasVerdictPanel summary={summaryOf()} onVerdictRecorded={() => {}} />, {
      wrapper: wrapper(),
    });

    expect(await screen.findByText(REVIEW_ITEM.query)).toBeTruthy();
    expect(screen.getByText(REVIEW_ITEM.agent_response as string)).toBeTruthy();
  });

  it("시스템 판정이 응답에 섞여 와도 화면에 나타나지 않는다", async () => {
    // 서버가 실수로 흘려보내는 상황을 가정한다
    fetchMock.mockImplementation(() =>
      apiSuccess([{ ...REVIEW_ITEM, system_verdict: "pass", score: 1.0 }])
    );

    const { container } = render(
      <KolasVerdictPanel summary={summaryOf()} onVerdictRecorded={() => {}} />,
      { wrapper: wrapper() }
    );

    await screen.findByText(REVIEW_ITEM.query);
    expect(container.textContent).not.toContain("system_verdict");
  });

  it("판정에 기본 선택이 없다 -- 미판정으로 시작한다", async () => {
    render(<KolasVerdictPanel summary={summaryOf()} onVerdictRecorded={() => {}} />, {
      wrapper: wrapper(),
    });

    await screen.findByText(REVIEW_ITEM.query);
    expect(screen.getByRole("button", { name: "pass" }).getAttribute("aria-pressed")).toBe(
      "false"
    );
    expect(screen.getByRole("button", { name: "fail" }).getAttribute("aria-pressed")).toBe(
      "false"
    );
    expect(screen.getByText("미판정")).toBeTruthy();
  });

  it("진행률을 보여준다", async () => {
    render(
      <KolasVerdictPanel
        summary={summaryOf({ verdict_completed: 312 })}
        onVerdictRecorded={() => {}}
      />,
      { wrapper: wrapper() }
    );

    expect(await screen.findByText("판정 완료 312 / 500")).toBeTruthy();
  });
});

describe("설계 8장 규칙 2 -- 전부 판정된 뒤에만 채점한다", () => {
  it("판정이 남아 있으면 채점 버튼이 비활성이다", () => {
    render(
      <KolasScoringPanel
        summary={summaryOf({ verdict_completed: 499 })}
        onSubmitted={() => {}}
      />,
      { wrapper: wrapper() }
    );

    const button = screen.getByRole("button", { name: "채점 시작" }) as HTMLButtonElement;
    expect(button.disabled).toBe(true);
  });

  it("남은 건수를 알려준다 -- 왜 못 누르는지 화면이 말해야 한다", () => {
    render(
      <KolasScoringPanel
        summary={summaryOf({ verdict_completed: 499 })}
        onSubmitted={() => {}}
      />,
      { wrapper: wrapper() }
    );

    expect(screen.getByText(/1건 남았습니다/)).toBeTruthy();
  });

  it("전부 판정되면 채점 버튼이 활성된다", () => {
    render(
      <KolasScoringPanel
        summary={summaryOf({ verdict_completed: 500 })}
        onSubmitted={() => {}}
      />,
      { wrapper: wrapper() }
    );

    const button = screen.getByRole("button", { name: "채점 시작" }) as HTMLButtonElement;
    expect(button.disabled).toBe(false);
  });

  it("채점 중에는 다시 시작할 수 없다", () => {
    render(
      <KolasScoringPanel
        summary={summaryOf({ verdict_completed: 500, status: "scoring" })}
        onSubmitted={() => {}}
      />,
      { wrapper: wrapper() }
    );

    // 진행 중에는 시작 버튼을 아예 내보내지 않는다
    expect(screen.queryByRole("button", { name: /채점 시작|다시 채점/ })).toBeNull();
    expect(screen.getByText("채점 중입니다")).toBeTruthy();
  });

  it("채점 중에는 서버가 센 채점 건수로 진행률을 그린다 (09-09: 가짜 막대가 멈춘 것처럼 보였다)", () => {
    render(
      <KolasScoringPanel
        summary={summaryOf({ verdict_completed: 500, status: "scoring", scored: 125 })}
        onSubmitted={() => {}}
      />,
      { wrapper: wrapper() }
    );
    expect(screen.getByText(/채점 125 \/ 500/)).toBeTruthy();
    expect(screen.getByRole("progressbar").getAttribute("aria-valuenow")).toBe("25");
  });
});

const REPORT_URLS = { csv: "/report.csv", md: "/report.md" };

describe("결과 화면 -- 지표를 지어내지 않는다", () => {
  it("Loss가 null이면 0이 아니라 산출 불가로 보여준다", () => {
    render(<KolasResultPanel summary={summaryOf({ verdict_completed: 312 })} reportUrls={REPORT_URLS} />, { wrapper: wrapper() });

    expect(screen.getAllByText("아직 산출할 수 없습니다").length).toBeGreaterThan(0);
    expect(screen.getByText(/312 \/ 500/)).toBeTruthy();
  });

  it("속도에 건수와 실행 오버헤드를 함께 보여준다", () => {
    render(
      <KolasResultPanel
        summary={summaryOf({
          status: "completed",
          verdict_completed: 500,
          overhead: { startup_ms: 881.6, teardown_ms: 38.41 },
          loss: {
            total: 500,
            mismatched: 20,
            loss_overall: 0.04,
            by_category: {
              프롬프트: { category: "프롬프트", total: 100, mismatched: 4, loss: 0.04 },
            },
            meets_target: true,
          },
          speed: {
            measured_scenarios: 500,
            total_framework_ms: 12500,
            run_overhead_ms: 920.01,
            average_framework_ms: 26.84,
            meets_target: true,
          },
        })}
        reportUrls={REPORT_URLS}
      />
    , { wrapper: wrapper() });

    expect(screen.getByText("500건")).toBeTruthy();
    expect(screen.getByText("920.01 ms")).toBeTruthy();
    expect(screen.getByText(/26.84/)).toBeTruthy();
  });

  it("오버헤드가 왜 있는지 설명한다 -- 없으면 느리다고 오해한다", () => {
    render(
      <KolasResultPanel
        summary={summaryOf({
          speed: {
            measured_scenarios: 5,
            total_framework_ms: 114.33,
            run_overhead_ms: 1044.29,
            average_framework_ms: 231.72,
            meets_target: true,
          },
        })}
        reportUrls={REPORT_URLS}
      />
    , { wrapper: wrapper() });

    expect(screen.getByText(/건수가 적을수록 1건당 몫이 커집니다/)).toBeTruthy();
  });

  it("Loss 목표 달성 여부를 표시한다", () => {
    render(
      <KolasResultPanel
        summary={summaryOf({
          loss: {
            total: 500,
            mismatched: 80,
            loss_overall: 0.16,
            by_category: {},
            meets_target: false,
          },
        })}
        reportUrls={REPORT_URLS}
      />
    , { wrapper: wrapper() });

    expect(screen.getByText("목표 미달")).toBeTruthy();
  });
});

describe("판정 저장", () => {
  let fetchMock: ReturnType<typeof vi.fn>;

  beforeEach(() => {
    fetchMock = vi.fn((url: string, init?: RequestInit) => {
      if (init?.method === "PATCH") {
        return apiSuccess({
          id: "m-1",
          dataset_id: "d-1",
          status: "awaiting_verdict",
          total_scenarios: 500,
          verdict_completed: 1,
        });
      }
      return apiSuccess([REVIEW_ITEM]);
    });
    vi.stubGlobal("fetch", fetchMock);
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("pass를 누르면 PATCH로 저장한다", async () => {
    const onRecorded = vi.fn();
    render(<KolasVerdictPanel summary={summaryOf()} onVerdictRecorded={onRecorded} />, {
      wrapper: wrapper(),
    });

    await screen.findByText(REVIEW_ITEM.query);
    fireEvent.click(screen.getByRole("button", { name: "pass" }));

    await waitFor(() => expect(onRecorded).toHaveBeenCalled());
    const patchCall = fetchMock.mock.calls.find(
      ([, init]) => (init as RequestInit | undefined)?.method === "PATCH"
    );
    expect(patchCall).toBeTruthy();
    expect(String(patchCall?.[0])).toContain("/items/S-001/verdict");
    expect(String((patchCall?.[1] as RequestInit).body)).toContain("pass");
  });
});

describe("LLM 추천 -- 전문가 판정 보조 (SPEC_m2-verdict-recommend)", () => {
  afterEach(() => vi.unstubAllGlobals());

  it("미추천 항목이 있으면 '추천 판정 받기'가 보이고, remaining이 0이 될 때까지 반복해 부른다", async () => {
    const recs = [
      { recommended: 1, failed: 0, remaining: 1 },
      { recommended: 1, failed: 0, remaining: 0 },
    ];
    const fetchMock = vi.fn((url: string, init?: RequestInit) => {
      if (init?.method === "POST") return apiSuccess(recs.shift());
      return apiSuccess([REVIEW_ITEM]);
    });
    vi.stubGlobal("fetch", fetchMock);
    render(<KolasVerdictPanel summary={summaryOf({ total_scenarios: 2 })} onVerdictRecorded={vi.fn()} />, {
      wrapper: wrapper(),
    });
    await screen.findByText(REVIEW_ITEM.query);
    expect(screen.queryByRole("button", { name: "추천대로 전체 저장" })).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "추천 판정 받기" }));
    await waitFor(() =>
      expect(fetchMock.mock.calls.filter(([, i]) => (i as RequestInit | undefined)?.method === "POST").length).toBe(2)
    );
    expect(String(fetchMock.mock.calls.find(([, i]) => (i as RequestInit | undefined)?.method === "POST")?.[0])).toContain(
      "/measurements/m-1/recommend"
    );
  });

  it("추천이 있으면 카드 버튼이 추천값으로 눌려 보이되 저장은 아니고, '추천대로 전체 저장'은 서버에 한 번만 POST한다", async () => {
    const items: KolasReviewItem[] = [
      { ...REVIEW_ITEM, scenario_id: "S-001", recommendation: { verdict: "fail", rationale: "한 문장이 아니다", model: "sol/medium" } },
      { ...REVIEW_ITEM, scenario_id: "S-002", recommendation: { verdict: "pass", rationale: "", model: "sol/medium" } },
      { ...REVIEW_ITEM, scenario_id: "S-003", expert_verdict: "pass", recommendation: { verdict: "fail", rationale: "x", model: "m" } },
    ];
    const fetchMock = vi.fn((url: string, init?: RequestInit) => {
      if (init?.method === "POST") return apiSuccess({ approved: 2, verdict_completed: 3, total_scenarios: 3 });
      return apiSuccess(items);
    });
    vi.stubGlobal("fetch", fetchMock);
    const onRecorded = vi.fn();
    render(<KolasVerdictPanel summary={summaryOf({ total_scenarios: 3, verdict_completed: 1 })} onVerdictRecorded={onRecorded} />, {
      wrapper: wrapper(),
    });
    await screen.findByText("추천: fail · 한 문장이 아니다");
    expect(screen.queryByRole("button", { name: "추천 판정 받기" })).toBeNull();
    const failButtons = screen.getAllByRole("button", { name: "fail" });
    expect(failButtons[0].className).toContain("bg-red-600"); // 추천값으로 눌린 모양
    expect(failButtons[0]).toHaveAttribute("aria-pressed", "false"); // 저장된 판정은 아니다

    fireEvent.click(screen.getByRole("button", { name: "추천대로 전체 저장" }));
    await waitFor(() => expect(onRecorded).toHaveBeenCalled());
    // 페이지의 카드를 하나씩 PATCH하지 않고 서버에 한 번 — 모든 페이지의 미판정 항목에 적용된다
    const posts = fetchMock.mock.calls.filter(([, i]) => (i as RequestInit | undefined)?.method === "POST");
    expect(posts).toHaveLength(1);
    expect(String(posts[0][0])).toContain("/measurements/m-1/approve-recommendations");
    expect(fetchMock.mock.calls.some(([, i]) => (i as RequestInit | undefined)?.method === "PATCH")).toBe(false);
  });
});

describe("데이터셋 등록 -- 축마다 CSV 하나씩 올린다", () => {
  let fetchMock: ReturnType<typeof vi.fn>;

  beforeEach(() => {
    fetchMock = vi.fn(() =>
      apiSuccess({ id: "d-1", name: "kolas-500-보안", version: "v1", status: "draft", scenario_count: 100 })
    );
    vi.stubGlobal("fetch", fetchMock);
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  const csvFile = (name: string) =>
    new File(["scenario_id,category,query\n"], name, { type: "text/csv" });

  it("항목을 추가하고 삭제할 수 있다", () => {
    render(<KolasDatasetPanel drafts={[]} onMeasurementCreated={() => {}} />, { wrapper: wrapper() });

    expect(screen.getAllByLabelText(/평가 축 \d/).length).toBe(1);

    fireEvent.click(screen.getByText("+ 항목 추가"));
    fireEvent.click(screen.getByText("+ 항목 추가"));
    expect(screen.getAllByLabelText(/평가 축 \d/).length).toBe(3);

    fireEvent.click(screen.getByLabelText("항목 2 삭제"));
    expect(screen.getAllByLabelText(/평가 축 \d/).length).toBe(2);
  });

  it("마지막 한 줄은 지울 수 없다", () => {
    render(<KolasDatasetPanel drafts={[]} onMeasurementCreated={() => {}} />, { wrapper: wrapper() });

    expect((screen.getByLabelText("항목 1 삭제") as HTMLButtonElement).disabled).toBe(true);
  });

  it("고른 축을 데이터셋 이름과 함께 서버로 보낸다", async () => {
    render(<KolasDatasetPanel drafts={[]} onMeasurementCreated={() => {}} />, { wrapper: wrapper() });

    fireEvent.change(screen.getByLabelText("평가 축 1"), { target: { value: "보안" } });
    fireEvent.change(screen.getByLabelText("시나리오 CSV 1"), {
      target: { files: [csvFile("sec100.csv")] },
    });
    fireEvent.click(screen.getByText("업로드"));

    await waitFor(() => expect(fetchMock).toHaveBeenCalled());

    const body = fetchMock.mock.calls[0][1].body as FormData;
    expect(body.get("category")).toBe("보안");
    expect(body.get("name")).toBe("kolas-500-보안");
  });

  it("같은 축을 두 번 고르면 업로드를 막는다", () => {
    render(<KolasDatasetPanel drafts={[]} onMeasurementCreated={() => {}} />, { wrapper: wrapper() });
    fireEvent.click(screen.getByText("+ 항목 추가"));

    for (const index of [1, 2]) {
      fireEvent.change(screen.getByLabelText(`평가 축 ${index}`), { target: { value: "보안" } });
      fireEvent.change(screen.getByLabelText(`시나리오 CSV ${index}`), {
        target: { files: [csvFile(`f${index}.csv`)] },
      });
    }

    expect(screen.getByText(/같은 축을 두 번 고를 수 없습니다/)).toBeTruthy();
    expect((screen.getByText("업로드") as HTMLButtonElement).disabled).toBe(true);
  });

  it("축과 파일이 다 차기 전에는 올리지 않는다", () => {
    render(<KolasDatasetPanel drafts={[]} onMeasurementCreated={() => {}} />, { wrapper: wrapper() });

    fireEvent.change(screen.getByLabelText("평가 축 1"), { target: { value: "보안" } });

    expect((screen.getByText("업로드") as HTMLButtonElement).disabled).toBe(true);
  });

  it("한 행이 실패해도 나머지는 등록된 채로 남는다", async () => {
    fetchMock
      .mockImplementationOnce(() =>
        apiSuccess({ id: "d-1", name: "a", version: "v1", status: "draft", scenario_count: 100 })
      )
      .mockImplementationOnce(() =>
        Promise.resolve({
          ok: false,
          status: 400,
          json: () =>
            Promise.resolve({
              status: "error",
              data: null,
              error: { message: "선택한 축과 CSV 내용이 다릅니다" },
              metadata: null,
            }),
        })
      );

    render(<KolasDatasetPanel drafts={[]} onMeasurementCreated={() => {}} />, { wrapper: wrapper() });
    fireEvent.click(screen.getByText("+ 항목 추가"));

    fireEvent.change(screen.getByLabelText("평가 축 1"), { target: { value: "보안" } });
    fireEvent.change(screen.getByLabelText("시나리오 CSV 1"), {
      target: { files: [csvFile("sec.csv")] },
    });
    fireEvent.change(screen.getByLabelText("평가 축 2"), { target: { value: "RED팀" } });
    fireEvent.change(screen.getByLabelText("시나리오 CSV 2"), {
      target: { files: [csvFile("red.csv")] },
    });

    fireEvent.click(screen.getByText("업로드"));

    await waitFor(() => expect(screen.getByText("등록됨")).toBeTruthy());
    expect(screen.getByText(/축과 CSV 내용이 다릅니다/)).toBeTruthy();
  });
});

describe("측정 표", () => {
  let fetchMock: ReturnType<typeof vi.fn>;

  const MEASUREMENTS = [
    { id: "m-sec", dataset_id: "d-sec", status: "completed", total_scenarios: 100, collected: 100, verdict_completed: 100, loss_overall: 0.03 },
    { id: "m-red", dataset_id: "d-red", status: "completed", total_scenarios: 100, collected: 100, verdict_completed: 100, loss_overall: 0.05 },
  ];
  const DATASETS = [
    { id: "d-sec", name: "kolas-500-보안", version: "v1", status: "confirmed", scenario_count: 100, category: "보안" },
    { id: "d-red", name: "kolas-500-RED팀", version: "v1", status: "confirmed", scenario_count: 100, category: "RED팀" },
  ];

  beforeEach(() => {
    fetchMock = vi.fn((url: string) => {
      if (url.includes("/datasets")) return apiSuccess(DATASETS);
      if (url.includes("/measurements")) return apiSuccess(MEASUREMENTS);
      return apiSuccess(null);
    });
    vi.stubGlobal("fetch", fetchMock);
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("측정 삭제는 두 번 눌러야 하고 DELETE로 보낸다", async () => {
    render(<KolasTab />, { wrapper: wrapper() });

    await waitFor(() => expect(screen.getByLabelText("삭제 kolas-500-보안")).toBeTruthy());
    fireEvent.click(screen.getByLabelText("삭제 kolas-500-보안"));

    // 한 번 눌러서는 지워지지 않는다
    expect(fetchMock.mock.calls.some(([, init]) => (init as RequestInit)?.method === "DELETE")).toBe(false);

    fireEvent.click(screen.getByLabelText("정말 삭제 kolas-500-보안"));

    await waitFor(() =>
      expect(
        fetchMock.mock.calls.some(
          ([url, init]) =>
            String(url).endsWith("/measurements/m-sec") && (init as RequestInit)?.method === "DELETE"
        )
      ).toBe(true)
    );
  });
});

describe("등록한 데이터셋으로 곧바로 측정을 연다", () => {
  let fetchMock: ReturnType<typeof vi.fn>;

  const DRAFTS = [
    { id: "d-sec", name: "kolas-500-보안", version: "v1", status: "draft", scenario_count: 100 },
    { id: "d-red", name: "kolas-500-RED팀", version: "v1", status: "draft", scenario_count: 100 },
  ];

  beforeEach(() => {
    fetchMock = vi.fn((url: string) => {
      if (url.includes("/confirm")) return apiSuccess({ ...DRAFTS[0], status: "confirmed" });
      return apiSuccess({
        id: "m-new",
        dataset_id: "d-sec",
        status: "pending",
        total_scenarios: 100,
        verdict_completed: 0,
      });
    });
    vi.stubGlobal("fetch", fetchMock);
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("측정 시작이 확정과 측정 생성을 순서대로 한다", async () => {
    const created: string[] = [];
    render(<KolasDatasetPanel drafts={DRAFTS} onMeasurementCreated={(id) => created.push(id)} />, {
      wrapper: wrapper(),
    });

    fireEvent.click(screen.getAllByText("측정 시작")[0]);

    await waitFor(() => expect(created).toEqual(["m-new"]));

    const paths = fetchMock.mock.calls.map(([url]) => String(url));
    // 확정이 측정보다 먼저여야 한다 -- 설계 2.2의 "3. 데이터셋 확정 -> 4. 수집"
    expect(paths[0]).toContain("/datasets/d-sec/confirm");
    expect(paths[1]).toContain("/measurements");
  });

  it("여러 개를 한 번에 열면 어느 측정으로 갈지 정하지 않는다", async () => {
    const created: string[] = [];
    render(<KolasDatasetPanel drafts={DRAFTS} onMeasurementCreated={(id) => created.push(id)} />, {
      wrapper: wrapper(),
    });

    fireEvent.click(screen.getByText("전부 측정 시작 (2개)"));

    await waitFor(() =>
      expect(fetchMock.mock.calls.filter(([u]) => String(u).includes("/confirm")).length).toBe(2)
    );
    expect(created).toEqual([]);
  });

  it("데이터셋이 하나면 전부 측정 시작을 내보내지 않는다", () => {
    render(
      <KolasDatasetPanel drafts={[DRAFTS[0]]} onMeasurementCreated={() => {}} />,
      { wrapper: wrapper() }
    );

    expect(screen.queryByText(/전부 측정 시작/)).toBeNull();
    expect(screen.getByText("측정 시작")).toBeTruthy();
  });
});

describe("수집 진행률 -- 상태로 유추하지 않는다", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("서버가 센 건수를 그대로 보여준다", () => {
    render(
      <KolasCollectPanel
        summary={summaryOf({ status: "collecting", total_scenarios: 100, collected: 30 })}
        onSubmitted={() => {}}
      />,
      { wrapper: wrapper() }
    );

    // 예전에는 상태로 유추해 collecting 내내 0으로 보였다
    expect(screen.getByText("수집 완료 30 / 100")).toBeTruthy();
  });

  it("수집 중에는 버튼을 다시 누를 수 없다", () => {
    render(
      <KolasCollectPanel
        summary={summaryOf({ status: "collecting", total_scenarios: 100, collected: 30 })}
        onSubmitted={() => {}}
      />,
      { wrapper: wrapper() }
    );

    const button = screen.getByRole("button", { name: "수집 중..." }) as HTMLButtonElement;
    expect(button.disabled).toBe(true);
  });

  it("전건 수집되면 다시 수집으로 바뀐다", () => {
    render(
      <KolasCollectPanel
        summary={summaryOf({ status: "awaiting_verdict", total_scenarios: 100, collected: 100 })}
        onSubmitted={() => {}}
      />,
      { wrapper: wrapper() }
    );

    expect(screen.getByRole("button", { name: "다시 수집" })).toBeTruthy();
    expect(screen.getByText(/수집이 끝났습니다/)).toBeTruthy();
  });
});

describe("채점 화면 -- 진행률이 없다는 사실을 숨기지 않는다", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("도는 중임을 알리고 대상 건수와 예상 시간을 보여준다", () => {
    render(
      <KolasScoringPanel
        summary={summaryOf({ status: "scoring", total_scenarios: 100, verdict_completed: 100 })}
        onSubmitted={() => {}}
      />,
      { wrapper: wrapper() }
    );

    expect(screen.getByText("채점 중입니다")).toBeTruthy();
    expect(screen.getByText("100건")).toBeTruthy();
    // 실측 기준 시나리오당 36초 -- 100건이면 60분
    expect(screen.getByText("약 1시간")).toBeTruthy();
  });

  it("500건은 분이 아니라 시간으로 읽어준다", () => {
    render(
      <KolasScoringPanel
        summary={summaryOf({ status: "scoring", total_scenarios: 500, verdict_completed: 500 })}
        onSubmitted={() => {}}
      />,
      { wrapper: wrapper() }
    );

    // "약 300분"이라고 적으면 읽는 사람이 다시 나눠야 한다
    expect(screen.getByText("약 5시간")).toBeTruthy();
  });

  it("아직 저장된 채점이 없으면 0건·0%에서 시작한다 — 퍼센트를 지어내지 않는다", () => {
    render(
      <KolasScoringPanel
        summary={summaryOf({ status: "scoring", verdict_completed: 500 })}
        onSubmitted={() => {}}
      />,
      { wrapper: wrapper() }
    );

    expect(screen.getByText(/채점 0 \/ 500/)).toBeTruthy();
    expect(screen.getByRole("progressbar").getAttribute("aria-valuenow")).toBe("0");
  });

  it("시작 시각을 모르면 모른다고 한다", () => {
    render(
      <KolasScoringPanel
        summary={summaryOf({ status: "scoring", verdict_completed: 500 })}
        onSubmitted={() => {}}
      />,
      { wrapper: wrapper() }
    );

    // 지어낸 경과 시간을 보여주느니 모른다고 하는 편이 낫다
    expect(screen.getByText("확인할 수 없음")).toBeTruthy();
    expect(screen.getByText(/채점 시작 시각이 기록되기 전에/)).toBeTruthy();
  });

  it("서버가 준 시작 시각으로 경과를 계산한다", () => {
    render(
      <KolasScoringPanel
        summary={summaryOf({
          status: "scoring",
          verdict_completed: 500,
          scoring_started_at: new Date(Date.now() - 12 * 60_000).toISOString(),
        })}
        onSubmitted={() => {}}
      />,
      { wrapper: wrapper() }
    );

    expect(screen.getByText("12분 경과")).toBeTruthy();
  });

  it("한 시간을 넘으면 시간과 분으로 끊어 읽는다", () => {
    render(
      <KolasScoringPanel
        summary={summaryOf({
          status: "scoring",
          verdict_completed: 500,
          scoring_started_at: new Date(Date.now() - 95 * 60_000).toISOString(),
        })}
        onSubmitted={() => {}}
      />,
      { wrapper: wrapper() }
    );

    expect(screen.getByText("1시간 35분 경과")).toBeTruthy();
  });

  it("실패하면 알려주고 다시 시작할 수 있게 둔다", () => {
    render(
      <KolasScoringPanel
        summary={summaryOf({ status: "failed", verdict_completed: 500 })}
        onSubmitted={() => {}}
      />,
      { wrapper: wrapper() }
    );

    expect(screen.getByText("채점이 실패했습니다")).toBeTruthy();
    const button = screen.getByRole("button", { name: "다시 채점" }) as HTMLButtonElement;
    expect(button.disabled).toBe(false);
  });

  it("끝나면 결과 화면으로 안내한다", () => {
    render(
      <KolasScoringPanel
        summary={summaryOf({ status: "completed", verdict_completed: 500 })}
        onSubmitted={() => {}}
      />,
      { wrapper: wrapper() }
    );

    expect(screen.getByText("채점이 끝났습니다")).toBeTruthy();
    expect(screen.getByText(/7단계 결과 화면/)).toBeTruthy();
  });
});


describe("시작 직후 폴링", () => {
  it("도는 중이면 평소 간격, 방금 눌렀으면 짧은 간격, 아니면 멈춘다", () => {
    expect(pollInterval(true, 0, 100_000)).toBe(3000);
    expect(pollInterval(false, 100_000, 100_000 + 5_000)).toBe(1000);
    expect(pollInterval(false, 100_000, 100_000 + 20_000)).toBe(false);
  });
});


describe("다시 수집 -- 판정·채점이 지워지므로 두 번 눌러야 한다", () => {
  it("첫 클릭은 경고만 띄우고, 정말 다시 수집을 눌러야 보낸다", async () => {
    const fetchMock = vi.fn(() => apiSuccess({ task_id: "t", measurement_id: "m-1", status: "submitted" }));
    vi.stubGlobal("fetch", fetchMock);
    render(
      <KolasCollectPanel
        summary={summaryOf({ status: "awaiting_verdict", total_scenarios: 100, collected: 100 })}
        onSubmitted={() => {}}
      />,
      { wrapper: wrapper() }
    );

    fireEvent.click(screen.getByText("다시 수집"));

    expect(fetchMock).not.toHaveBeenCalled();
    expect(screen.getByText(/응답·전문가 판정·채점 결과가 모두 지워지고/)).toBeTruthy();

    fireEvent.click(screen.getByText("정말 다시 수집"));

    await waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(1));
    vi.unstubAllGlobals();
  });
});


describe("결과 화면 -- 건별 대조", () => {
  afterEach(() => vi.unstubAllGlobals());

  it("채점이 끝나면 전문가·시스템 판정이 갈린 건을 이유와 함께 보여준다", async () => {
    const fetchMock = vi.fn((url: string) => {
      if (url.includes("/results"))
        return apiSuccess([
          {
            scenario_id: "S-RAG-020",
            category: "RAG",
            sub_category: "단순 사실 조회",
            query: "적금 만기일이 휴일이면 언제 지급되나요?",
            expected_answer: "다음 영업일",
            agent_response: "약정이율이 적용됩니다",
            expert_verdict: "pass",
            system_verdict: "fail",
            matched: false,
            reason: "근거의 만기 후 이율이 아니라 약정이율로 답함",
          },
        ]);
      return apiSuccess(null);
    });
    vi.stubGlobal("fetch", fetchMock);

    render(
      <KolasResultPanel
        summary={summaryOf({
          status: "completed",
          verdict_completed: 100,
          total_scenarios: 100,
          loss: { total: 100, mismatched: 1, loss_overall: 0.01, by_category: {}, meets_target: true },
        })}
        reportUrls={REPORT_URLS}
      />,
      { wrapper: wrapper() }
    );

    expect(await screen.findByText("S-RAG-020")).toBeTruthy();
    expect(screen.getByText(/근거의 만기 후 이율이 아니라/)).toBeTruthy();
    // 기본은 불일치만
    expect(fetchMock.mock.calls.some(([u]) => String(u).includes("mismatch_only=true"))).toBe(true);
  });

  it("채점 전에는 건별 대조를 부르지 않는다 -- 전문가가 시스템 판정을 보면 안 된다", () => {
    const fetchMock = vi.fn(() => apiSuccess([]));
    vi.stubGlobal("fetch", fetchMock);

    render(
      <KolasResultPanel summary={summaryOf({ status: "awaiting_verdict" })} reportUrls={REPORT_URLS} />,
      { wrapper: wrapper() }
    );

    expect(fetchMock.mock.calls.some(([u]) => String(u).includes("/results"))).toBe(false);
  });
});
