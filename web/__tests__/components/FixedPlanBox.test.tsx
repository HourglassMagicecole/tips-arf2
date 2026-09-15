import { fireEvent, render, screen } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { describe, expect, it, vi } from "vitest";

import { FixedPlanBox } from "@/components/m3/FixedPlanBox";

const getFixedPlan = vi.fn();
vi.mock("@/lib/api/m3", () => ({ getFixedPlan: (...a: unknown[]) => getFixedPlan(...a) }));

function renderBox(props: Partial<React.ComponentProps<typeof FixedPlanBox<{ x: number }>>> = {}) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={qc}>
      <FixedPlanBox<{ x: number }>
        track="llm"
        category="보안"
        state={null}
        sha256={null}
        comboCount={null}
        onApply={() => {}}
        {...props}
      />
    </QueryClientProvider>
  );
}

describe("FixedPlanBox", () => {
  it("계획이 있으면 불러오기 버튼이 뜨고, 누르면 계획과 해시를 넘긴다", async () => {
    getFixedPlan.mockResolvedValue({ track: "llm", category: "보안", sha256: "abcdef0123456789", plan: { x: 1 } });
    const onApply = vi.fn();
    renderBox({ onApply });
    fireEvent.click(await screen.findByRole("button", { name: "고정 계획 불러오기" }));
    expect(onApply).toHaveBeenCalledWith({ x: 1 }, "abcdef0123456789");
    expect(screen.getByText(/판본 abcdef01/)).toBeInTheDocument();
  });

  it("계획이 없는 축이면 안내만 보인다", async () => {
    getFixedPlan.mockRejectedValue(new Error("404"));
    renderBox();
    expect(await screen.findByText("이 축의 고정 계획이 없습니다.")).toBeInTheDocument();
    expect(screen.queryByRole("button")).toBeNull();
  });

  it("적용 중·벗어남 배지", async () => {
    getFixedPlan.mockResolvedValue({ track: "llm", category: "보안", sha256: "abcdef0123456789", plan: { x: 1 } });
    const { rerender } = renderBox({ state: "applied", sha256: "abcdef0123456789", comboCount: 99 });
    expect(await screen.findByRole("status")).toHaveTextContent("고정 계획 적용 중 · abcdef01 · 99조합");
    const qc = new QueryClient();
    rerender(
      <QueryClientProvider client={qc}>
        <FixedPlanBox<{ x: number }> track="llm" category="보안" state="diverged" sha256="abc" comboCount={null} onApply={() => {}} />
      </QueryClientProvider>
    );
    expect(screen.getByRole("status")).toHaveTextContent("고정 계획에서 벗어남");
  });
});
