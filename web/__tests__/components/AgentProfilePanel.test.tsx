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
    expect(screen.getByText("생성 지시문")).toBeInTheDocument();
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
});
