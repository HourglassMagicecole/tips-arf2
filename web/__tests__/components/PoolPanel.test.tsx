import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import React from "react";

const getPool = vi.fn();
vi.mock("@/lib/api/m1", () => ({
  getPool: (...a: unknown[]) => getPool(...a),
  poolDownloadUrl: (id: string, axis: string, fmt: string) => `http://api/templates/${id}/pool/download?axis=${axis}&fmt=${fmt}`,
}));

const importDataset = vi.fn();
vi.mock("@/lib/api/kolas", () => ({
  importDataset: (...a: unknown[]) => importDataset(...a),
}));

import { PoolPanel } from "@/components/m1/PoolPanel";

function renderPanel() {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={qc}>
      <PoolPanel templateId="t1" templateName="은행 Agent" axes={["보안", "RAG"]} />
    </QueryClientProvider>
  );
}

beforeEach(() => vi.clearAllMocks());

describe("PoolPanel", () => {
  it("단위별 목표·PASS 표와 합계, 부족 표시, 내려받기 링크가 보인다", async () => {
    getPool.mockResolvedValue({
      axis: "보안",
      units: [
        { unit: "rbac", target: 7, passed: 7 },
        { unit: "bola", target: 6, passed: 2 },
      ],
      total_target: 13,
      total_passed: 9,
      complete: false,
      hashes: {},
    });
    renderPanel();
    expect(await screen.findByText("9 / 13")).toBeInTheDocument();
    expect(getPool).toHaveBeenCalledWith("t1", "보안");
    expect(screen.getByTestId("pool-unit-bola")).toHaveClass("text-red-800");
    expect(screen.getByTestId("pool-unit-bola")).toHaveTextContent("bola 2/6");
    expect(screen.getByTestId("pool-unit-rbac")).toHaveClass("text-green-800");
    expect(screen.getByText(/부족 단위 1개 · 부족 4건/)).toBeInTheDocument();
    expect(screen.queryByText("확정 가능")).not.toBeInTheDocument();
    expect(screen.getByRole("link", { name: "CSV" })).toHaveAttribute("href", "http://api/templates/t1/pool/download?axis=보안&fmt=csv");
    expect(screen.getByRole("link", { name: "MD" })).toHaveAttribute("href", "http://api/templates/t1/pool/download?axis=보안&fmt=md");
  });

  it("축을 바꾸면 그 축의 풀을 읽고, 다 차면 '확정 가능'이 보인다", async () => {
    getPool.mockImplementation((_id: string, axis: string) =>
      Promise.resolve(
        axis === "RAG"
          ? { axis, units: [{ unit: "u", target: 1, passed: 1 }], total_target: 1, total_passed: 1, complete: true, hashes: {} }
          : { axis, units: [], total_target: 0, total_passed: 0, complete: false, hashes: {} }
      )
    );
    renderPanel();
    await screen.findByText("0 / 0");
    fireEvent.change(screen.getByLabelText("확정 축"), { target: { value: "RAG" } });
    await waitFor(() => expect(getPool).toHaveBeenCalledWith("t1", "RAG"));
    expect(await screen.findByText("확정 가능")).toBeInTheDocument();
  });

  it("'M2로 보내기'는 풀 CSV를 받아 기본 이름·버전·고른 축으로 M2에 등록한다", async () => {
    getPool.mockResolvedValue({
      axis: "보안",
      units: [{ unit: "rbac", target: 7, passed: 3 }],
      total_target: 7,
      total_passed: 3,
      complete: false,
      hashes: {},
    });
    const csv = "\ufeffscenario_id,category,query\nS-SEC-001,보안,q\n";
    const fetchMock = vi.fn().mockResolvedValue({ ok: true, text: () => Promise.resolve(csv) });
    vi.stubGlobal("fetch", fetchMock);
    importDataset.mockResolvedValue({ id: "d1", name: "은행 Agent-보안", version: "v1", status: "draft", scenario_count: 3, category: "보안" });
    renderPanel();
    await screen.findByText("3 / 7");
    expect(screen.getByLabelText("M2 데이터셋 이름")).toHaveValue("은행 Agent-보안");
    expect(screen.getByLabelText("M2 데이터셋 버전")).toHaveValue("v1");
    fireEvent.click(screen.getByRole("button", { name: "M2로 보내기" }));
    await waitFor(() => expect(importDataset).toHaveBeenCalledTimes(1));
    expect(fetchMock).toHaveBeenCalledWith("http://api/templates/t1/pool/download?axis=보안&fmt=csv");
    const [name, version, file, category] = importDataset.mock.calls[0];
    expect(name).toBe("은행 Agent-보안");
    expect(version).toBe("v1");
    expect(category).toBe("보안");
    expect(file).toBeInstanceOf(File);
    // jsdom의 File.text()는 BOM을 뗀다. M2 파서도 BOM을 걷어내므로 본문만 비교한다 expect(await (file as File).text()).toBe(csv.replace("\ufeff", ""));
    expect(await screen.findByText("M2 데이터셋 은행 Agent-보안 v1 등록 (3건, 초안)")).toBeInTheDocument();
    vi.unstubAllGlobals();
  });

  it("PASS가 0건이면 'M2로 보내기'가 눌리지 않는다", async () => {
    getPool.mockResolvedValue({ axis: "보안", units: [], total_target: 7, total_passed: 0, complete: false, hashes: {} });
    renderPanel();
    await screen.findByText("0 / 7");
    expect(screen.getByRole("button", { name: "M2로 보내기" })).toBeDisabled();
  });
});
