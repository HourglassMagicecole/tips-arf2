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
    verdict_completed: 0,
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
  agent_response: "작업 전 반드시 안전모를 착용하십시오.",
  expert_verdict: null,
};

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

  it("채점 중에는 다시 누를 수 없다", () => {
    render(
      <KolasScoringPanel
        summary={summaryOf({ verdict_completed: 500, status: "scoring" })}
        onSubmitted={() => {}}
      />,
      { wrapper: wrapper() }
    );

    const button = screen.getByRole("button", { name: "채점 중..." }) as HTMLButtonElement;
    expect(button.disabled).toBe(true);
  });
});

describe("결과 화면 -- 지표를 지어내지 않는다", () => {
  it("Loss가 null이면 0이 아니라 산출 불가로 보여준다", () => {
    render(<KolasResultPanel summary={summaryOf({ verdict_completed: 312 })} />);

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
      />
    );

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
      />
    );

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
      />
    );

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
