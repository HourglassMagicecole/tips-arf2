"use client";

import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import type { EvaluationSnapshot, ExpertResult } from "@/lib/types/m2";

type MetricChartsProps = {
  snapshot: EvaluationSnapshot | null;
  expertResults?: ExpertResult[] | null;
};

function formatMs(value: number): string {
  if (value < 1) return `${value.toFixed(3)}ms`;
  if (value < 10) return `${value.toFixed(2)}ms`;
  return `${Math.round(value)}ms`;
}

const HIDDEN_METRIC_KEYS = new Set(["security_redteam", "context_f1", "ndcg"]);

function truncate(text: string | undefined | null, maxLen: number): string {
  if (!text) return "-";
  if (text.length <= maxLen) return text;
  return text.slice(0, maxLen) + "...";
}

export function MetricCharts({ snapshot, expertResults }: MetricChartsProps) {
  const totalCases = snapshot?.total_cases ?? 0;
  const systemTime = snapshot?.system_time_ms ?? 0;
  const llmTime = snapshot?.llm_time_ms ?? 0;
  const perCaseLlmValues = (snapshot?.results ?? [])
    .map((r) => r.llm_time_ms)
    .filter((v): v is number => v !== undefined && v !== null);
  const perCaseLlmMs = perCaseLlmValues.length > 0
    ? perCaseLlmValues.reduce((a, b) => a + b, 0) / perCaseLlmValues.length
    : totalCases > 0 ? llmTime / totalCases : 0;
  const chartData = Object.entries(snapshot?.metric_scores ?? {})
    .filter(([metricKey]) => !HIDDEN_METRIC_KEYS.has(metricKey))
    .map(([metricKey, score]) => ({
      metric: metricKey,
      score: typeof score === "number" ? Number(score.toFixed(4)) : 0,
    }));
  const results = snapshot?.results ?? [];

  // 전문가 판정 매핑: testcase_id → boolean (pass=true, fail=false)
  const expertMap = new Map<string, boolean>();
  if (expertResults && expertResults.length > 0) {
    for (const er of expertResults) {
      if (er.verdict === "pass" || er.verdict === "fail") {
        expertMap.set(er.testcase_id, er.verdict === "pass");
      }
    }
  }
  const hasExpertData = expertMap.size > 0;

  // NFR-P04 Loss + F1 Score 계산
  let tp = 0, fp = 0, fn = 0, tn = 0;
  let totalCompared = 0;
  if (hasExpertData && results.length > 0) {
    for (const r of results) {
      const tcId = r.testcase_id;
      if (expertMap.has(tcId)) {
        totalCompared += 1;
        const autoPass = r.pass_status;
        const expertPass = expertMap.get(tcId)!;
        if (expertPass && autoPass) tp += 1;
        else if (!expertPass && autoPass) fp += 1;
        else if (expertPass && !autoPass) fn += 1;
        else tn += 1;
      }
    }
  }
  const mismatchCount = fp + fn;
  const matchCount = totalCompared - mismatchCount;
  const lossValue = totalCompared > 0 ? mismatchCount / totalCompared : 0;
  const precision = (tp + fp) > 0 ? tp / (tp + fp) : 0;
  const recall = (tp + fn) > 0 ? tp / (tp + fn) : 0;
  const f1Score = (precision + recall) > 0 ? 2 * precision * recall / (precision + recall) : 0;

  // 동적 메트릭 컬럼 키 수집 (HIDDEN 제외)
  const visibleMetricKeys: string[] = [];
  if (results.length > 0) {
    const metricKeySet = new Set<string>();
    for (const result of results) {
      for (const key of Object.keys(result.metrics ?? {})) {
        if (!HIDDEN_METRIC_KEYS.has(key)) {
          metricKeySet.add(key);
        }
      }
    }
    visibleMetricKeys.push(...metricKeySet);
  }

  return (
    <section className="space-y-3 rounded-lg border border-gray-200 p-4">
      <h2 className="text-lg font-semibold">결과 요약</h2>

      <div className="grid grid-cols-2 gap-3 text-sm md:grid-cols-3">
        <div className="rounded border p-3">
          <div className="text-gray-600">총 평가 케이스</div>
          <div className="text-base font-semibold">{totalCases}</div>
        </div>
        <div className="rounded border p-3">
          <div className="text-gray-600">시스템 처리 시간</div>
          <div className="text-base font-semibold">{formatMs(systemTime)}</div>
        </div>
        <div className="rounded border p-3">
          <div className="text-gray-600">LLM 평가 시간</div>
          <div className="text-base font-semibold">{formatMs(llmTime)}</div>
        </div>
      </div>

      {hasExpertData && totalCompared > 0 ? (
        <div className="rounded border border-blue-200 bg-blue-50 p-4" data-testid="nfr-p04-dashboard">
          <h3 className="mb-2 text-sm font-semibold text-blue-800">전문가 평가 비교</h3>
          <div className="grid grid-cols-4 gap-3 text-sm">
            <div className="rounded border bg-white p-3">
              <div className="text-gray-600">F1 Score</div>
              <div className="text-base font-semibold">{f1Score.toFixed(4)}</div>
              <div className="text-xs text-gray-400">P={precision.toFixed(2)} R={recall.toFixed(2)}</div>
            </div>
            <div className="rounded border bg-white p-3">
              <div className="text-gray-600">Loss (불일치율)</div>
              <div className="text-base font-semibold">{lossValue.toFixed(4)}</div>
            </div>
            <div className="rounded border bg-white p-3">
              <div className="text-gray-600">일치 건수</div>
              <div className="text-base font-semibold">{matchCount}</div>
            </div>
            <div className="rounded border bg-white p-3">
              <div className="text-gray-600">불일치 건수</div>
              <div className="text-base font-semibold">{mismatchCount}</div>
            </div>
          </div>
        </div>
      ) : null}

      {chartData.length > 0 ? (
        <div className="rounded border p-3">
          <h3 className="mb-2 text-sm font-medium text-gray-700">메트릭 Bar 차트</h3>
          <div className="h-64 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={chartData}>
                <CartesianGrid strokeDasharray="3 3" />
                <XAxis dataKey="metric" />
                <YAxis domain={[0, 1]} />
                <Tooltip />
                <Bar dataKey="score" fill="#2563eb" />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>
      ) : null}

      {results.length > 0 ? (
        <div className="rounded border">
          <div className="border-b px-4 py-3">
            <h3 className="text-sm font-medium text-gray-700">케이스별 결과</h3>
          </div>
          <div className="max-h-80 overflow-auto">
            <table className="w-full text-sm">
              <thead className="sticky top-0 bg-gray-50">
                <tr className="border-b text-left">
                  <th className="px-3 py-2">테스트케이스 ID</th>
                  <th className="px-3 py-2">질문</th>
                  <th className="px-3 py-2">실제 응답</th>
                  <th className="px-3 py-2">기대 응답</th>
                  {visibleMetricKeys.map((key) => (
                    <th key={key} className="px-3 py-2">{key}</th>
                  ))}
                  <th className="px-3 py-2" title="모든 메트릭 점수가 0.5 이상이면 PASS, 하나라도 0.5 미만이면 FAIL">
                    자동 판정
                    <span className="ml-1 inline-flex h-4 w-4 cursor-help items-center justify-center rounded-full bg-gray-200 text-xs text-gray-500">?</span>
                  </th>
                  {hasExpertData ? (
                    <>
                      <th className="px-3 py-2">전문가 판정</th>
                      <th className="px-3 py-2">일치</th>
                    </>
                  ) : null}
                </tr>
              </thead>
              <tbody>
                {results.map((result) => (
                  <tr key={result.testcase_id} className="border-b align-top">
                    <td className="px-3 py-2 font-medium">{result.testcase_id.slice(0, 8)}</td>
                    <td className="px-3 py-2">{truncate(result.query, 100)}</td>
                    <td className="px-3 py-2">{truncate(result.actual_output, 100)}</td>
                    <td className="px-3 py-2">{truncate(result.expected_output, 100)}</td>
                    {visibleMetricKeys.map((key) => {
                      const value = result.metrics?.[key];
                      return (
                        <td key={key} className="px-3 py-2">
                          {value !== null && value !== undefined ? value.toFixed(3) : "-"}
                        </td>
                      );
                    })}
                    <td className="px-3 py-2">{result.pass_status ? "PASS" : "FAIL"}</td>
                    {hasExpertData ? (() => {
                      const hasExpert = expertMap.has(result.testcase_id);
                      const expertPass = hasExpert ? expertMap.get(result.testcase_id) : undefined;
                      const expertLabel = hasExpert ? (expertPass ? "PASS" : "FAIL") : "-";
                      const matchLabel = hasExpert
                        ? (result.pass_status === expertPass ? "O" : "X")
                        : "-";
                      return (
                        <>
                          <td className="px-3 py-2">{expertLabel}</td>
                          <td className="px-3 py-2">{matchLabel}</td>
                        </>
                      );
                    })() : null}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      ) : null}
    </section>
  );
}
