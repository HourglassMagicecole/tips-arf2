import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import React from "react";

const listTemplates = vi.fn();
const getProfile = vi.fn();
const uploadProfileFiles = vi.fn();
vi.mock("@/lib/api/m1", () => ({
  listTemplates: (...a: unknown[]) => listTemplates(...a),
  getProfile: (...a: unknown[]) => getProfile(...a),
  uploadProfileFiles: (...a: unknown[]) => uploadProfileFiles(...a),
}));

import { AgentProfilePanel } from "@/components/m1/AgentProfilePanel";

const template = { id: "t1", agent_type: "KOLAS 은행 상담원", parameters: null, created_at: "", updated_at: "" };
const empty = {
  template_id: "t1",
  complete: false,
  kinds: { documents: null, persona: null, guideline: null, instruction: null },
};
const withPersona = {
  ...empty,
  kinds: {
    ...empty.kinds,
    persona: {
      kind: "persona",
      files: [{ filename: "agent_persona.md", sha256: "7b21e9d4".padEnd(64, "0"), size: 2300 }],
      summary: { rules: 25, sections: { 언어: 5 } },
      uploaded_at: "2026-09-04T05:02:00Z",
    },
  },
};

function renderPanel() {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={qc}>
      <AgentProfilePanel />
    </QueryClientProvider>
  );
}

beforeEach(() => {
  vi.clearAllMocks();
  listTemplates.mockResolvedValue([template]);
});

describe("AgentProfilePanel", () => {
  it("템플릿을 고르면 4종 줄이 보이고 안 올린 종류는 '없음'이다", async () => {
    getProfile.mockResolvedValue(empty);
    renderPanel();
    expect(await screen.findByText("문서")).toBeInTheDocument();
    expect(screen.getByText("페르소나")).toBeInTheDocument();
    expect(screen.getByText("채점 가이드라인")).toBeInTheDocument();
    expect(screen.getByText("시나리오 생성 지시문")).toBeInTheDocument();
    await waitFor(() => expect(screen.getAllByText("없음")).toHaveLength(4));
  });

  it("올린 종류는 파일명·sha256 앞 8자·요약을 보여 준다", async () => {
    getProfile.mockResolvedValue(withPersona);
    renderPanel();
    expect(await screen.findByText("agent_persona.md")).toBeInTheDocument();
    expect(screen.getByText(/7b21e9d4/)).toBeInTheDocument();
    expect(screen.getByText(/규칙 25개/)).toBeInTheDocument();
  });

  it("거부되면 그 줄 아래에 서버 메시지와 두 문장을 보여 준다", async () => {
    getProfile.mockResolvedValue(withPersona);
    const err = Object.assign(new Error("페르소나 규칙 '언어 3'의 원문이 가이드라인에 없다"), {
      details: { persona_text: "모든 문장을 존댓말로 씁니다", closest_description: "모든 문장을 높임말로 씁니다" },
    });
    uploadProfileFiles.mockRejectedValue(err);
    renderPanel();
    await screen.findByText("agent_persona.md");
    const input = screen.getByLabelText("채점 가이드라인 파일") as HTMLInputElement;
    fireEvent.change(input, { target: { files: [new File(["x"], "grading_guideline.csv")] } });
    fireEvent.click(screen.getAllByRole("button", { name: "올리기" })[2]);
    await waitFor(() => expect(screen.getByRole("alert")).toHaveTextContent("언어 3"));
    expect(screen.getByRole("alert")).toHaveTextContent("모든 문장을 존댓말로 씁니다");
  });

  it("올리기가 성공하면 파일 선택 칸이 비고, 템플릿이 바뀌면 골라 둔 파일이 초기화된다", async () => {
    // 템플릿을 지우고 다시 만든 뒤에도 옛 파일명이 칸에 남고 올리기는 꺼지는 어긋남을 막는다
    const t2 = { ...template, id: "t2", agent_type: "은행 Agent" };
    listTemplates.mockResolvedValue([template, t2]);
    getProfile.mockImplementation((id: string) => Promise.resolve({ ...empty, template_id: id }));
    uploadProfileFiles.mockResolvedValue({ ...withPersona, template_id: "t1" });
    renderPanel();
    // "없음"은 템플릿 목록이 오기 전에도 보인다 — 템플릿이 골라진 뒤에 파일을 고른다
    await waitFor(() => expect((screen.getByRole("combobox") as HTMLSelectElement).value).toBe("t1"));
    const input = screen.getByLabelText("페르소나 파일") as HTMLInputElement;
    fireEvent.change(input, { target: { files: [new File(["x"], "agent_persona.md")] } });
    const btn = screen.getAllByRole("button", { name: "올리기" })[1];
    expect(btn).not.toBeDisabled();
    fireEvent.click(btn);
    await screen.findByText("agent_persona.md");
    expect((screen.getByLabelText("페르소나 파일") as HTMLInputElement).files).toHaveLength(0);
    expect(screen.getAllByRole("button", { name: "올리기" })[1]).toBeDisabled();
    // 다른 종류를 골라 둔 채 템플릿을 바꾸면 그 선택도 사라진다
    fireEvent.change(screen.getByLabelText("시나리오 생성 지시문 파일"), { target: { files: [new File(["x"], "generation_instruction.md")] } });
    expect(screen.getAllByRole("button", { name: "올리기" })[3]).not.toBeDisabled();
    fireEvent.change(screen.getByRole("combobox"), { target: { value: "t2" } });
    await waitFor(() => expect(screen.getAllByRole("button", { name: "올리기" })[3]).toBeDisabled());
    expect((screen.getByLabelText("시나리오 생성 지시문 파일") as HTMLInputElement).files).toHaveLength(0);
  });
});
