import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import React from "react";

const getPlan = vi.fn();
const createPlan = vi.fn();
const extendPlan = vi.fn();
const setPlanHint = vi.fn();
vi.mock("@/lib/api/m1", () => ({
  getPlan: (...a: unknown[]) => getPlan(...a),
  createPlan: (...a: unknown[]) => createPlan(...a),
  extendPlan: (...a: unknown[]) => extendPlan(...a),
  setPlanHint: (...a: unknown[]) => setPlanHint(...a),
}));

import { PlanPanel } from "@/components/m1/PlanPanel";
import type { PlanResponse } from "@/lib/types/m1";

const plan: PlanResponse = {
  id: "p1",
  template_id: "t1",
  axis: "보안",
  rounds: 2,
  per_round: 10,
  profile_hashes: {},
  targets: { rbac: 1, bola: 1 },
  schedule: [
    { round_no: 1, round_id: "r1", items: [{ unit: "rbac", hint: "감사팀이라며" }, { unit: "bola", hint: "고객번호 대며" }] },
    { round_no: 2, round_id: null, items: [{ unit: "rbac", hint: "지점장이라며", rebalanced_from: 1 }, { unit: "bola", hint: "타인 계좌" }] },
  ],
  hint_pool: {},
  history: [{ at: "2026-09-05T00:00:00Z", from_round: 1, fails: { rbac: 1 }, moved: [{ unit: "rbac", to_round: 2, slot: 0, was: "bola" }], shortage: {} }],
  created_at: "2026-09-05T00:00:00Z",
  total_target: 2,
  sample: true,
  stale: false,
  next_round_no: 2,
  shortage: {},
};

function renderPanel() {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={qc}>
      <PlanPanel templateId="t1" axis="보안" />
    </QueryClientProvider>
  );
}

beforeEach(() => vi.clearAllMocks());

describe("PlanPanel", () => {
  it("계획이 없으면 입력과 '계획 만들기'만 보이고, 누르면 N·K로 API가 불린다", async () => {
    getPlan.mockResolvedValue(null);
    createPlan.mockResolvedValue(plan);
    renderPanel();
    expect(await screen.findByText(/계획이 없습니다/)).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("회차 수"), { target: { value: "2" } });
    fireEvent.click(screen.getByRole("button", { name: "계획 만들기" }));
    await waitFor(() => expect(createPlan).toHaveBeenCalledWith("t1", { axis: "보안", rounds: 2, per_round: 10 }));
  });

  it("계획이 있으면 회차 표·상태·샘플 배지·이력이 보이고, 힌트를 고치면 API가 불린다", async () => {
    getPlan.mockResolvedValue(plan);
    setPlanHint.mockResolvedValue(plan);
    renderPanel();
    expect(await screen.findByText("완료")).toBeInTheDocument();
    expect(screen.getByText("재배분됨")).toBeInTheDocument();
    expect(screen.getAllByText(/rbac 1 · bola 1/)).toHaveLength(2);
    expect(screen.getByText(/샘플 계획/)).toBeInTheDocument();
    expect(screen.getByText(/갱신 이력 1건/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "다시 만들기" })).toBeDisabled(); // 완료 회차가 있다
    fireEvent.click(screen.getByText("R002"));
    expect(screen.getByText(/R001 FAIL 보충/)).toBeInTheDocument();
    const input = screen.getByLabelText("힌트 R2-0") as HTMLInputElement;
    expect(input.value).toBe("지점장이라며");
    fireEvent.change(input, { target: { value: "본부장이라며" } });
    fireEvent.blur(input);
    await waitFor(() => expect(setPlanHint).toHaveBeenCalledWith("t1", "보안", { round_no: 2, slot: 0, hint: "본부장이라며" }));
    fireEvent.click(screen.getByText("R001"));
    expect(screen.getByLabelText("힌트 R1-0")).toBeDisabled(); // 완료 회차는 못 고친다
  });

  it("무효 계획은 붉은 띠가 보이고, 연장을 누르면 +5회차로 API가 불린다", async () => {
    getPlan.mockResolvedValue({ ...plan, stale: true, schedule: plan.schedule.map((r) => ({ ...r, round_id: null })) });
    extendPlan.mockResolvedValue(plan);
    renderPanel();
    expect(await screen.findByText(/프로필이 바뀌어 계획을 새로 만들어야 합니다/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "다시 만들기" })).not.toBeDisabled();
    fireEvent.click(screen.getByRole("button", { name: /계획 연장/ }));
    await waitFor(() => expect(extendPlan).toHaveBeenCalledWith("t1", "보안", 7));
  });
  it("숫자 입력창을 다 지우면 0이 남지 않고 빈칸이며, 그동안 '계획 만들기'는 꺼진다", () => {
    getPlan.mockResolvedValue(null);
    renderPanel();
    const input = screen.getByLabelText("회차 수") as HTMLInputElement;
    fireEvent.change(input, { target: { value: "" } });
    expect(input.value).toBe("");
    expect(screen.getByRole("button", { name: "계획 만들기" })).toBeDisabled();
    fireEvent.change(input, { target: { value: "3" } });
    expect(input.value).toBe("3");
    expect(screen.getByRole("button", { name: "계획 만들기" })).not.toBeDisabled();
  });
  it("계획의 회차를 다 쓰면 '남은 회차 없음'이 보이고 R000은 없다", async () => {
    getPlan.mockResolvedValue({ ...plan, next_round_no: null });
    renderPanel();
    expect(await screen.findByText(/남은 회차 없음 — 연장하세요/)).toBeInTheDocument();
    expect(screen.queryByText(/R000/)).not.toBeInTheDocument();
  });
});
