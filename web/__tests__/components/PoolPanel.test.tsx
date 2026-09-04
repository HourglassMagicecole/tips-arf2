import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import React from "react";

const getPool = vi.fn();
vi.mock("@/lib/api/m1", () => ({
  getPool: (...a: unknown[]) => getPool(...a),
  poolDownloadUrl: (id: string, axis: string, fmt: string) => `http://api/templates/${id}/pool/download?axis=${axis}&fmt=${fmt}`,
}));

import { PoolPanel } from "@/components/m1/PoolPanel";

function renderPanel() {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={qc}>
      <PoolPanel templateId="t1" axes={["보안", "RAG"]} />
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
});
