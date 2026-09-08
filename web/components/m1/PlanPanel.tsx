"use client";

import { Fragment, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { createPlan, extendPlan, getPlan, setPlanHint } from "@/lib/api/m1";
import type { PlanItem, PlanRound } from "@/lib/types/m1";
import { Button } from "@/components/ui/button";

export const planQueryKey = (templateId: string, axis: string) => ["m1-plan", templateId, axis] as const;

function summary(items: PlanItem[]): string {
  const counts = new Map<string, number>();
  for (const i of items) counts.set(i.unit, (counts.get(i.unit) ?? 0) + 1);
  return [...counts.entries()].map(([u, n]) => `${u} ${n}`).join(" · ");
}

function status(r: PlanRound): string {
  if (r.round_id) return "완료";
  return r.items.some((i) => i.rebalanced_from != null) ? "재배분됨" : "예정";
}

/** 생성 계획 카드(SPEC_m1-generation-plan) — N·K 입력, 회차별 표, 힌트 편집, 무효 띠, 갱신 이력. */
export function PlanPanel({ templateId, axis }: { templateId: string; axis: string }) {
  const qc = useQueryClient();
  const [rounds, setRounds] = useState(20);
  const [perRound, setPerRound] = useState(10);
  const [openRound, setOpenRound] = useState<number | null>(null);
  const [error, setError] = useState<string | null>(null);
  const { data: plan } = useQuery({
    queryKey: planQueryKey(templateId, axis),
    queryFn: () => getPlan(templateId, axis),
    enabled: !!templateId && !!axis,
  });
  const refresh = () => {
    setError(null);
    qc.invalidateQueries({ queryKey: planQueryKey(templateId, axis) });
  };
  const create = useMutation({
    mutationFn: () => createPlan(templateId, { axis, rounds, per_round: perRound }),
    onSuccess: refresh,
    onError: (e: Error) => setError(e.message),
  });
  const extend = useMutation({
    mutationFn: () => extendPlan(templateId, axis, (plan?.rounds ?? 0) + 5),
    onSuccess: refresh,
    onError: (e: Error) => setError(e.message),
  });
  const hint = useMutation({
    mutationFn: (b: { round_no: number; slot: number; hint: string }) => setPlanHint(templateId, axis, b),
    onSuccess: refresh,
    onError: (e: Error) => setError(e.message),
  });
  const hasRounds = !!plan?.schedule.some((r) => r.round_id);
  const shortage = plan ? Object.values(plan.shortage).reduce((a, b) => a + b, 0) : 0;

  return (
    <div className="space-y-2 rounded border p-3">
      <div className="flex flex-wrap items-center gap-3 text-sm">
        <span className="font-medium">생성 계획 ({axis})</span>
        <label className="flex items-center gap-1 text-xs text-gray-500">
          회차 수
          <input
            aria-label="회차 수"
            type="number"
            min={1}
            className="w-16 rounded border px-2 py-1 text-xs text-gray-900"
            value={rounds || ""}
            onChange={(e) => setRounds(Number(e.target.value))}
          />
        </label>
        <label className="flex items-center gap-1 text-xs text-gray-500">
          회차당 건수
          <input
            aria-label="회차당 건수"
            type="number"
            min={10}
            className="w-16 rounded border px-2 py-1 text-xs text-gray-900"
            value={perRound || ""}
            onChange={(e) => setPerRound(Number(e.target.value))}
          />
        </label>
        <Button
          className="bg-blue-600 font-semibold text-white shadow hover:bg-blue-700 disabled:bg-gray-300 disabled:text-gray-600"
          disabled={create.isPending || hasRounds || !rounds || !perRound}
          onClick={() => {
            if (plan && !window.confirm("계획을 다시 만듭니다. 힌트·조문 배정이 새로 됩니다.")) return;
            create.mutate();
          }}
        >
          {create.isPending ? "계획 만드는 중… (수십 초)" : plan ? "다시 만들기" : "계획 만들기"}
        </Button>
        {plan && (
          <>
            <Button size="sm" variant="outline" disabled={extend.isPending} onClick={() => extend.mutate()}>
              계획 연장 (+5회차)
            </Button>
            {plan.sample && (
              <span className="rounded-full bg-amber-100 px-2 py-0.5 text-xs text-amber-800">
                샘플 계획 (목표 {plan.total_target}건)
              </span>
            )}
            <span className="text-xs text-gray-500">
              {plan.rounds}회차 × {plan.per_round}건 ·{" "}
              {plan.next_round_no != null
                ? `다음 R${String(plan.next_round_no).padStart(3, "0")}`
                : "남은 회차 없음 — 연장하세요"}
            </span>
          </>
        )}
      </div>
      {plan?.stale && (
        <div className="rounded bg-red-50 p-2 text-xs text-red-700">프로필이 바뀌어 계획을 새로 만들어야 합니다</div>
      )}
      {hasRounds && !plan?.stale && (
        <p className="text-xs text-gray-500">
          계획은 회차를 만든 뒤에는 다시 만들 수 없습니다(힌트·조문 배정이 바뀌어 기존 회차와 어긋남). 회차가 더
          필요하면 연장만 됩니다.
        </p>
      )}
      {shortage > 0 && (
        <div className="rounded bg-amber-50 p-2 text-xs text-amber-800">
          부족 {shortage}건 — FAIL을 메울 여유 자리가 뒤 회차에 없습니다. 계획을 연장하세요.
        </div>
      )}
      {error && (
        <div role="alert" className="rounded bg-red-50 p-2 text-xs text-red-700">
          {error}
        </div>
      )}
      {!plan && <p className="text-xs text-gray-500">계획이 없습니다. 회차 수·건수를 정하고 계획을 만들어야 회차를 만들 수 있습니다.</p>}
      {plan && (
        <div className="max-h-80 overflow-y-auto">
          <table className="w-full text-xs">
            <thead className="sticky top-0 bg-white">
              <tr className="text-left text-gray-500">
                <th className="py-1">회차</th>
                <th className="py-1">상태</th>
                <th className="py-1">단위별 건수</th>
              </tr>
            </thead>
            <tbody>
              {plan.schedule.map((r) => (
                <Fragment key={r.round_no}>
                  <tr
                    className="cursor-pointer border-t"
                    onClick={() => setOpenRound(openRound === r.round_no ? null : r.round_no)}
                  >
                    <td className="py-1">R{String(r.round_no).padStart(3, "0")}</td>
                    <td className="py-1">{status(r)}</td>
                    <td className="py-1">{summary(r.items)}</td>
                  </tr>
                  {openRound === r.round_no && (
                    <tr>
                      <td colSpan={3} className="bg-gray-50 p-2">
                        <ol className="space-y-1">
                          {r.items.map((i, slot) => (
                            <li key={slot} className="flex flex-wrap items-center gap-2">
                              <span className="w-6 text-gray-400">{slot + 1}</span>
                              <span className="font-medium">{i.unit}</span>
                              {i.rebalanced_from != null && (
                                <span className="text-purple-700">(R{String(i.rebalanced_from).padStart(3, "0")} FAIL 보충)</span>
                              )}
                              {i.reused && <span className="text-amber-700">(조문 재사용)</span>}
                              {i.picks?.map((p) => (
                                <code key={`${p.doc}|${p.locator}`} className="text-gray-600">
                                  {p.doc} {p.locator}
                                </code>
                              ))}
                              {!i.picks && (
                                <input
                                  aria-label={`힌트 R${r.round_no}-${slot}`}
                                  type="text"
                                  className="min-w-64 flex-1 rounded border px-2 py-0.5 text-xs disabled:bg-gray-100"
                                  defaultValue={i.hint ?? ""}
                                  disabled={!!r.round_id}
                                  onBlur={(e) => {
                                    if (e.target.value !== (i.hint ?? ""))
                                      hint.mutate({ round_no: r.round_no, slot, hint: e.target.value });
                                  }}
                                />
                              )}
                            </li>
                          ))}
                        </ol>
                      </td>
                    </tr>
                  )}
                </Fragment>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {plan && plan.history.length > 0 && (
        <details>
          <summary className="cursor-pointer text-xs text-gray-500">갱신 이력 {plan.history.length}건</summary>
          <ul className="mt-1 space-y-1 text-xs text-gray-600">
            {plan.history.map((h, k) => (
              <li key={k}>
                R{String(h.from_round).padStart(3, "0")} 잠김 → FAIL{" "}
                {Object.entries(h.fails)
                  .map(([u, n]) => `${u} ${n}`)
                  .join(", ")}{" "}
                → 바꿈 {h.moved.map((m) => `R${String(m.to_round).padStart(3, "0")} ${m.was ?? "?"}→${m.unit}`).join(", ") || "없음"}
                {Object.keys(h.shortage).length ? ` · 부족 ${JSON.stringify(h.shortage)}` : ""}
              </li>
            ))}
          </ul>
        </details>
      )}
    </div>
  );
}
