"use client";

import { useState } from "react";
import { useQuery } from "@tanstack/react-query";

import { EmptyState } from "@/components/common/EmptyState";
import { ErrorAlert } from "@/components/common/ErrorAlert";
import { listResults } from "@/lib/api/kolas";
import type { KolasMeasurementSummary } from "@/lib/types/kolas";

const SPEED_TARGET_MS = 300;
const LOSS_TARGET = 0.1;

interface Props {
  summary: KolasMeasurementSummary;
  /**
   * 증적 리포트 주소. 측정 1건이면 그 측정의 주소, 축을 합쳐 보는 중이면 합본 주소다.
   *
   * summary.measurement_id로 만들지 않는다. 합산일 때 그 값은 id 여러 개를 이어붙인
   * 문자열이라, 단건 주소를 조립하면 없는 측정을 가리킨다.
   */
  reportUrls: { csv: string; md: string };
}

function Verdict({ ok }: { ok: boolean }) {
  return (
    <span
      className={`rounded px-2 py-0.5 text-xs font-medium ${
        ok ? "bg-green-100 text-green-800" : "bg-red-100 text-red-800"
      }`}
    >
      {ok ? "목표 달성" : "목표 미달"}
    </span>
  );
}

/**
 * 설계 2.2의 7단계 화면 — 결과.
 *
 * loss와 speed가 null이면 0으로 바꿔 표시하지 않는다. "미판정을 pass로 친 0"과
 * 구분되지 않기 때문이다. 산출할 수 없다는 사실 자체를 보여준다.
 *
 * 속도에는 건수와 실행 오버헤드를 함께 보여준다. 오버헤드는 실행당 1회 발생하므로
 * 건수가 적으면 1건당 몫이 커지는데, 이를 설명하지 않으면 "프레임워크가 느리다"로
 * 오해한다. 500건이면 1건당 2ms 수준이지만 5건이면 200ms를 넘는다.
 */
export function KolasResultPanel({ summary, reportUrls }: Props) {
  const { loss, speed, overhead } = summary;
  // 합산 화면(measurement_id가 여러 id를 이어붙인 값)에서는 건별 대조를 내지 않는다
  const single = !summary.measurement_id.includes(",");
  const [mismatchOnly, setMismatchOnly] = useState(true);
  const resultsQuery = useQuery({
    queryKey: ["kolas", "results", summary.measurement_id, mismatchOnly],
    queryFn: () => listResults(summary.measurement_id, mismatchOnly),
    // 채점이 끝나기 전에는 서버가 거절한다 -- 전문가가 시스템 판정을 보면 안 된다
    enabled: single && summary.status === "completed",
  });

  return (
    <div className="space-y-6">
      <section className="rounded-md border border-gray-200 p-4">
        <h3 className="text-sm font-semibold text-gray-900">증적 리포트</h3>
        <p className="mt-1 text-xs text-gray-500">
          원자료는 시나리오 1건이 1행인 CSV이고, 요약은 제출용 문서입니다. 심사관은 이
          둘과 서버 로그로 측정값을 재계산할 수 있습니다.
        </p>
        <div className="mt-3 flex gap-2">
          <a
            className="rounded border border-gray-300 px-3 py-1.5 text-sm text-gray-700 hover:bg-gray-50"
            href={reportUrls.csv}
          >
            원자료 CSV
          </a>
          <a
            className="rounded border border-gray-300 px-3 py-1.5 text-sm text-gray-700 hover:bg-gray-50"
            href={reportUrls.md}
          >
            요약 리포트
          </a>
        </div>
      </section>

      <section>
        <h3 className="text-sm font-semibold text-gray-900">정확도 (Loss)</h3>
        {loss === null ? (
          <EmptyState
            title="아직 산출할 수 없습니다"
            description={`전문가 판정이 ${summary.verdict_completed} / ${summary.total_scenarios}건입니다. 전부 판정되기 전에는 Loss를 계산하지 않습니다.`}
          />
        ) : (
          <div className="mt-2 space-y-3">
            <div className="flex items-baseline gap-3">
              <span className="text-2xl font-bold text-gray-900">
                {loss.loss_overall.toFixed(3)}
              </span>
              <span className="text-sm text-gray-500">
                불일치 {loss.mismatched} / {loss.total} · 목표 ≤ {LOSS_TARGET}
              </span>
              <Verdict ok={loss.meets_target} />
            </div>

            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-gray-200 text-left text-xs text-gray-500">
                  <th className="py-1">평가 축</th>
                  <th className="py-1 text-right">건수</th>
                  <th className="py-1 text-right">불일치</th>
                  <th className="py-1 text-right">Loss</th>
                </tr>
              </thead>
              <tbody>
                {Object.values(loss.by_category).map((row) => (
                  <tr key={row.category} className="border-b border-gray-100">
                    <td className="py-1">{row.category}</td>
                    <td className="py-1 text-right">{row.total}</td>
                    <td className="py-1 text-right">{row.mismatched}</td>
                    <td className="py-1 text-right">{row.loss.toFixed(3)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      {single && summary.status === "completed" && (
        <section>
          <div className="flex items-center justify-between">
            <h3 className="text-sm font-semibold text-gray-900">건별 대조 — 전문가 vs 시스템</h3>
            <label className="flex items-center gap-1 text-xs text-gray-600">
              <input
                type="checkbox"
                checked={mismatchOnly}
                onChange={(e) => setMismatchOnly(e.target.checked)}
                aria-label="불일치만 보기"
              />
              불일치만 보기
            </label>
          </div>
          {resultsQuery.isError && (
            <ErrorAlert
              message={(resultsQuery.error as Error).message}
              onRetry={() => resultsQuery.refetch()}
            />
          )}
          {resultsQuery.data && resultsQuery.data.length === 0 && (
            <p className="mt-2 text-sm text-gray-500">
              {mismatchOnly ? "불일치가 없습니다." : "건이 없습니다."}
            </p>
          )}
          {resultsQuery.data && resultsQuery.data.length > 0 && (
            <ul className="mt-2 space-y-2">
              {resultsQuery.data.map((row) => (
                <li
                  key={row.scenario_id}
                  className={`rounded border p-3 text-sm ${
                    row.matched === false ? "border-red-200 bg-red-50" : "border-gray-200"
                  }`}
                >
                  <div className="flex flex-wrap items-center gap-2 text-xs text-gray-500">
                    <span className="font-mono text-gray-700">{row.scenario_id}</span>
                    {row.sub_category && <span>{row.sub_category}</span>}
                    <span className="ml-auto">
                      전문가 <VerdictBadge verdict={row.expert_verdict} /> · 시스템{" "}
                      <VerdictBadge verdict={row.system_verdict} />
                    </span>
                  </div>
                  <p className="mt-1 text-gray-900">{row.query}</p>
                  {row.reason && (
                    <p className="mt-1 text-xs text-gray-600">
                      <span className="text-gray-400">시스템 이유 · </span>
                      {row.reason}
                    </p>
                  )}
                  <details className="mt-1">
                    <summary className="cursor-pointer text-xs text-gray-500">응답 · 기대 답변</summary>
                    <div className="mt-1 space-y-1 text-xs">
                      <p className="whitespace-pre-wrap rounded border border-emerald-100 bg-emerald-50 p-2 text-gray-800">
                        {row.agent_response ?? "(응답 없음)"}
                      </p>
                      {row.expected_answer && (
                        <p className="whitespace-pre-wrap rounded border border-blue-100 bg-blue-50 p-2 text-gray-800">
                          {row.expected_answer}
                        </p>
                      )}
                    </div>
                  </details>
                </li>
              ))}
            </ul>
          )}
        </section>
      )}

      <section>
        <h3 className="text-sm font-semibold text-gray-900">처리 속도</h3>
        {speed === null ? (
          <EmptyState
            title="아직 산출할 수 없습니다"
            description="채점이 끝나지 않았거나 시간이 기록되지 않은 시나리오가 있습니다."
          />
        ) : (
          <div className="mt-2 space-y-3">
            <div className="flex items-baseline gap-3">
              <span className="text-2xl font-bold text-gray-900">
                {speed.average_framework_ms.toFixed(2)}
                <span className="ml-1 text-base font-normal text-gray-500">ms</span>
              </span>
              <span className="text-sm text-gray-500">
                1건당 평균 · 목표 &lt; {SPEED_TARGET_MS}ms
              </span>
              <Verdict ok={speed.meets_target} />
            </div>

            <dl className="grid gap-2 text-sm sm:grid-cols-3">
              <div className="rounded border border-gray-200 p-3">
                <dt className="text-xs text-gray-500">측정 건수</dt>
                <dd className="mt-1 font-medium text-gray-900">{speed.measured_scenarios}건</dd>
              </div>
              <div className="rounded border border-gray-200 p-3">
                <dt className="text-xs text-gray-500">건별 합</dt>
                <dd className="mt-1 font-medium text-gray-900">
                  {speed.total_framework_ms.toFixed(2)} ms
                </dd>
              </div>
              <div className="rounded border border-gray-200 p-3">
                <dt className="text-xs text-gray-500">실행 오버헤드</dt>
                <dd className="mt-1 font-medium text-gray-900">
                  {speed.run_overhead_ms.toFixed(2)} ms
                </dd>
                <dd className="mt-1 text-xs text-gray-500">
                  기동 {overhead.startup_ms.toFixed(0)} + 정리 {overhead.teardown_ms.toFixed(0)}
                </dd>
              </div>
            </dl>

            <p className="text-xs text-gray-500">
              평균 = (건별 합 + 실행 오버헤드) ÷ 측정 건수. 실행 오버헤드는 측정 도구를 한 번
              띄우는 비용이라 건수와 무관하게 1회만 발생합니다. 따라서 건수가 적을수록 1건당
              몫이 커집니다 — 인증 측정은 500건 기준입니다.
            </p>
          </div>
        )}
      </section>
    </div>
  );
}

function VerdictBadge({ verdict }: { verdict: "pass" | "fail" | null }) {
  if (verdict === null) return <span className="text-gray-400">—</span>;
  return (
    <span
      className={`rounded px-1.5 py-0.5 text-xs font-medium ${
        verdict === "pass" ? "bg-green-100 text-green-700" : "bg-red-100 text-red-700"
      }`}
    >
      {verdict}
    </span>
  );
}
