"use client";

import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { getPool, poolDownloadUrl } from "@/lib/api/m1";

/** 7단계 — 축별 100건 확정·내려받기. 풀 = 지금 프로필 해시와 같은 회차의 전문가 PASS (PLAN_m1-stage7). */
export function PoolPanel({ templateId, axes }: { templateId: string; axes: string[] }) {
  const [axis, setAxis] = useState("");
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
        <table className="w-full text-xs">
          <thead>
            <tr className="text-left text-gray-500">
              <th className="py-1">단위</th>
              <th className="py-1">목표</th>
              <th className="py-1">PASS</th>
            </tr>
          </thead>
          <tbody>
            {pool.units.map((u) => (
              <tr key={u.unit} className={`border-t ${u.passed < u.target ? "text-red-700" : ""}`}>
                <td className="py-1">{u.unit}</td>
                <td className="py-1">{u.target}</td>
                <td className="py-1">{u.passed}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  );
}
