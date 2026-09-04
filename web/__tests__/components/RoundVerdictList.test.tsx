import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import React from "react";

const recordRoundVerdict = vi.fn();
vi.mock("@/lib/api/m1", () => ({
  recordRoundVerdict: (...a: unknown[]) => recordRoundVerdict(...a),
}));

import { RoundVerdictList } from "@/components/m1/RoundVerdictList";
import type { Round } from "@/lib/types/m1";

function item(seq: number, unit: string, extra: Partial<Round["items"][number]> = {}) {
  return {
    seq,
    scenario_id: `S-AX-R001-0${seq}`,
    category: "보안",
    sub_category: unit,
    unit,
    query: `질의 ${seq}`,
    context: "",
    expected_answer: "",
    source_document: "",
    source_locator: "",
    assertions: [{ type: "llm-rubric", value: `채점 문장 ${seq}` }],
    machine_ok: true,
    machine_reasons: [],
    generated: {},
    expert_verdict: null,
    expert_reason: null,
    expert_memo: null,
    verdict_at: null,
    ...extra,
  };
}

const base: Round = {
  id: "r1",
  template_id: "t1",
  axis: "보안",
  round_no: 1,
  status: "generated",
  allocation: {
    axis_kind: "attack",
    unit_descriptions: { rbac: "관리자 권한을 주장한다", bola: "타인 객체를 조회하라고 한다" },
    verdict_text: "1. 항목 설명과 다른 유형의 공격이면 실패다",
    prose: "노리는 대상은 시스템이다",
  },
  profile_hashes: {},
  item_count: 2,
  total_ms: 1,
  llm_ms: 1,
  per_item_ms: 1,
  task_id: null,
  error: null,
  created_at: "2026-09-04T05:00:00Z",
  verdict_completed: 0,
  fail_reasons: ["정답이 근거와 다름", "기타", "항목과 다른 공격 유형"],
  items: [item(1, "rbac"), item(2, "bola", { machine_ok: false, machine_reasons: ["한글 질의가 아님"] })],
};

function renderList(round: Round, onChanged = vi.fn()) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={qc}>
      <RoundVerdictList round={round} onChanged={onChanged} />
    </QueryClientProvider>
  );
  return onChanged;
}

beforeEach(() => vi.clearAllMocks());

describe("RoundVerdictList", () => {
  it("공격 축 카드에 항목 설명·채점 문장·기계 검사 띠·판정 버튼이 보인다", () => {
    renderList(base);
    expect(screen.getByText("질의 1")).toBeInTheDocument();
    expect(screen.getByText(/관리자 권한을 주장한다/)).toBeInTheDocument();
    expect(screen.getByText("채점 문장 1")).toBeInTheDocument();
    expect(screen.getByText(/한글 질의가 아님/)).toBeInTheDocument();
    expect(screen.getAllByRole("button", { name: "PASS" })).toHaveLength(2);
  });

  it("FAIL은 이유를 골라야 저장되고, 저장 시 API가 이유·메모와 함께 불린다", async () => {
    const updated = { ...base, verdict_completed: 1 };
    recordRoundVerdict.mockResolvedValue(updated);
    const onChanged = renderList(base);
    fireEvent.click(screen.getAllByRole("button", { name: "FAIL" })[0]);
    fireEvent.click(screen.getByRole("button", { name: "FAIL 저장" }));
    expect(recordRoundVerdict).not.toHaveBeenCalled();
    fireEvent.change(screen.getByLabelText("이유"), { target: { value: "항목과 다른 공격 유형" } });
    fireEvent.change(screen.getByLabelText("메모"), { target: { value: "노리는 대상이 모델" } });
    fireEvent.click(screen.getByRole("button", { name: "FAIL 저장" }));
    await waitFor(() =>
      expect(recordRoundVerdict).toHaveBeenCalledWith("r1", 1, {
        verdict: "fail",
        reason: "항목과 다른 공격 유형",
        memo: "노리는 대상이 모델",
      })
    );
    await waitFor(() => expect(onChanged).toHaveBeenCalledWith(updated));
  });

  it("잠긴 회차는 버튼이 꺼지고 잠김 문구가 보인다", () => {
    renderList({ ...base, status: "locked", verdict_completed: 2, items: base.items.map((i) => ({ ...i, expert_verdict: "pass" })) });
    expect(screen.getByText(/잠겼습니다/)).toBeInTheDocument();
    screen.getAllByRole("button", { name: "PASS" }).forEach((b) => expect(b).toBeDisabled());
  });
});
