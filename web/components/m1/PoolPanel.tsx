"use client";

import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { getPool, poolDownloadUrl } from "@/lib/api/m1";

/** 7단계 — 축별 100건 확정·내려받기. 풀 = 지금 프로필 해시와 같은 회차의 전문가 PASS (PLAN_m1-stage7). */
export function PoolPanel({
  templateId,
  axes,
  initialAxis,
}: {
  templateId: string;
  axes: string[];
  /** 회차 카드에서 고른 축 — 부모가 key로 다시 마운트해 따라오게 한다. 여기서 바꾸는 것은 그때까지의 덮어쓰기 */
  initialAxis?: string;
}) {
  const [axis, setAxis] = useState(initialAxis ?? "");
  const effectiveAxis = axis || axes[0] || "";
  const { data: pool } = useQuery({
    queryKey: ["m1-pool", templateId, effectiveAxis],
    queryFn: () => getPool(templateId, effectiveAxis),
    enabled: !!templateId && !!effectiveAxis,
  });

  return (
    <div className="space-y-2 rounded border p-3">
      <div className="flex flex-wrap items-center gap-3 text-sm">
        <span className="font-medium">축별 확정 (풀 → 100건)</span>
        <label className="text-xs text-gray-500" htmlFor="pool-axis">
          확정 축
        </label>
        <select
          id="pool-axis"
          aria-label="확정 축"
          className="rounded border px-2 py-1 text-xs"
          value={effectiveAxis}
          onChange={(e) => setAxis(e.target.value)}
        >
          {axes.map((a) => (
            <option key={a} value={a}>
              {a}
            </option>
          ))}
        </select>
        {pool && (
          <>
            <span className="text-xs">
              PASS 합계 <b>{`${pool.total_passed} / ${pool.total_target}`}</b>
            </span>
            {pool.complete && (
              <span className="rounded-full bg-green-100 px-2 py-0.5 text-xs font-medium text-green-800">확정 가능</span>
            )}
            <span className="ml-auto text-xs">
              <a className="text-blue-600 underline" href={poolDownloadUrl(templateId, effectiveAxis, "csv")} download>
                CSV
              </a>
              {" · "}
              <a className="text-blue-600 underline" href={poolDownloadUrl(templateId, effectiveAxis, "md")} download>
                MD
              </a>
            </span>
          </>
        )}
      </div>
      <p className="text-xs text-gray-500">
        지금 올린 프로필(해시 4종)과 같은 회차에서 전문가 PASS만 센다. 파일을 고쳐 다시 올리면 풀은 비고 처음부터 쌓인다. 부족해도
        내려받을 수 있다(M2에 미리 올려 경로 확인용).
      </p>
      {pool && (
        <>
          {(() => {
            const short = pool.units.filter((u) => u.passed < u.target);
            const missing = short.reduce((a, u) => a + (u.target - u.passed), 0);
            return short.length > 0 ? (
              <div className="text-xs text-red-700">
                부족 단위 {short.length}개 · 부족 {missing}건
              </div>
            ) : (
              <div className="text-xs text-green-700">모든 단위가 목표를 채웠다</div>
            );
          })()}
          {/* 단위마다 칩 하나 — 표 25줄 대신 두세 줄. 부족은 빨강, 채우면 초록 */}
          <div className="flex flex-wrap gap-1.5">
            {pool.units.map((u) => {
              const done = u.passed >= u.target;
              return (
                <span
                  key={u.unit}
                  data-testid={`pool-unit-${u.unit}`}
                  title={`${u.unit}: PASS ${u.passed} / 목표 ${u.target}`}
                  className={`inline-flex flex-col gap-0.5 rounded border px-2 py-1 text-xs ${
                    done ? "border-green-300 bg-green-50 text-green-800" : "border-red-300 bg-red-50 text-red-800"
                  }`}
                >
                  <span>
                    {u.unit} <b>{u.passed}</b>/{u.target}
                  </span>
                  <span className="block h-1 w-full overflow-hidden rounded bg-white/70">
                    <span
                      className={`block h-full ${done ? "bg-green-600" : "bg-red-500"}`}
                      style={{ width: `${Math.min(100, (100 * u.passed) / Math.max(u.target, 1))}%` }}
                    />
                  </span>
                </span>
              );
            })}
          </div>
        </>
      )}
    </div>
  );
}
