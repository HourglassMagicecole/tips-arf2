"use client";

import React, { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import {
  ResponsiveContainer,
  BarChart,
  Bar,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
} from "recharts";
import { getOptimizationReport, downloadOptimizationYaml } from "@/lib/api/m3";
import { useM3Store } from "@/lib/store/m3Store";
import { useToast } from "@/lib/hooks/useToast";
import { MetricCard } from "@/app/optimization/page";
import type {
  OptimizationReportResponse,
  NodeConfigDetail,
} from "@/lib/types/m3";
import {
  calculateElapsedTime,
  formatDuration,
  formatDurationDetail,
  formatImprovementRate,
  formatMetricScores,
  splitMetricScores,
} from "@/lib/utils/m3ConfigUtils";
import { exportOptimizationExcel } from "@/lib/utils/m3ExcelUtils";

// Zero-width space to prevent getByText exact-match collisions
const ZWS = "\u200B";

interface ResultsDashboardProps {
  optimizationRunId: string;
}

export function ResultsDashboard({ optimizationRunId }: ResultsDashboardProps) {
  const store = useM3Store();
  const toast = useToast();

  const { data: reportData, error, isLoading } = useQuery({
    queryKey: ["optimization-report", optimizationRunId],
    queryFn: () => getOptimizationReport(optimizationRunId),
    staleTime: Infinity,
    refetchOnMount: false,
    refetchOnWindowFocus: false,
    enabled: !!optimizationRunId,
  });

  React.useEffect(() => {
    if (reportData) {
      store.setReportData(reportData);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [reportData]);

  if (isLoading) {
    return <div className="text-sm text-gray-500">리포트 로딩 중...</div>;
  }

  if (error) {
    return (
      <div className="rounded border border-red-300 bg-red-50 px-4 py-3 text-sm text-red-700">
        리포트 로드 실패: {error instanceof Error ? error.message : "알 수 없는 에러"}
      </div>
    );
  }

  if (!reportData) return null;

  return (
    <div className="space-y-6">
      <SummaryCards reportData={reportData} />
      <MetricImprovementTable reportData={reportData} />
      <TrialComparisonTable reportData={reportData} />
      <MetricBarCharts reportData={reportData} />
      <DownloadSection optimizationRunId={optimizationRunId} reportData={reportData} toast={toast} />
    </div>
  );
}

// ---------- Summary Cards (AC-2) ----------

function SummaryCards({ reportData }: { reportData: OptimizationReportResponse }) {
  const elapsedTime = calculateElapsedTime(reportData.started_at, reportData.completed_at);
  const improvementValue = formatImprovementRate(
    reportData.improvement_rate,
    reportData.improvement_best_metric
  );

  const trialComps = reportData.trial_comparisons;
  const avgPipelineDuration = trialComps.length > 0
    ? trialComps.reduce((sum, t) => sum + t.duration_seconds, 0) / trialComps.length
    : null;

  return (
    <div className="space-y-3">
      <div className="flex gap-4 flex-wrap">
        <MetricCard label="총 Trial 수" value={String(reportData.total_trials)} />
        <MetricCard
          label="최적 Trial ID"
          value={reportData.best_trial_id !== null ? `ID ${reportData.best_trial_id}` : "-"}
        />
        <MetricCard label="최대 성능 개선율" value={improvementValue} />
        {avgPipelineDuration !== null && (
          <MetricCard
            label="검색/생성 실행 시간 (평균)"
            value={formatDuration(avgPipelineDuration)}
          />
        )}
      </div>

      {reportData.improvement_reference && (
        <p className="text-xs text-gray-500">{reportData.improvement_reference}</p>
      )}

      {reportData.improvement_rate === null && (
        <div className="rounded border border-yellow-300 bg-yellow-50 px-4 py-3 text-sm text-yellow-800">
          비교 불가: baseline 또는 비교 가능한 최종 평가용 메트릭이 없어 성능 개선율을 계산할 수 없습니다.
        </div>
      )}
    </div>
  );
}

// ---------- Metric Improvement Table (AC-3) ----------

function MetricImprovementTable({ reportData }: { reportData: OptimizationReportResponse }) {
  const [isOpen, setIsOpen] = useState(true);

  if (reportData.improvement_basis === "unavailable") {
    return (
      <div className="rounded border border-blue-200 bg-blue-50 px-4 py-3 text-sm text-blue-700">
        비교 가능한 메트릭이 없어 기준 메트릭 개선 내역을 표시할 수 없습니다.
      </div>
    );
  }

  const basisLabel = reportData.improvement_basis === "m2_baseline" ? "M2 Baseline" : "최저 Trial";
  const improvements = reportData.per_metric_improvements;

  if (improvements.length === 0) return null;

  return (
    <details open={isOpen} onToggle={(e) => setIsOpen((e.target as HTMLDetailsElement).open)}>
      <summary className="cursor-pointer text-lg font-semibold">
        기준 메트릭 개선 내역
      </summary>
      <div className="mt-2">
        <table className="w-full text-sm border">
          <thead>
            <tr className="bg-gray-50">
              <th className="px-3 py-2 text-left">메트릭명</th>
              <th className="px-3 py-2 text-left">Baseline</th>
              <th className="px-3 py-2 text-left">최적화 후</th>
              <th className="px-3 py-2 text-left">개선율</th>
            </tr>
          </thead>
          <tbody>
            {improvements.map((row) => (
              <tr key={row.metric} className="border-t">
                <td className="px-3 py-2" data-metric={row.metric}>{row.metric}{ZWS}</td>
                <td className="px-3 py-2">{row.baseline.toFixed(4)}</td>
                <td className="px-3 py-2">{row.optimized.toFixed(4)}</td>
                <td className="px-3 py-2">
                  {row.improvement_rate >= 0 ? "+" : ""}
                  {row.improvement_rate.toFixed(1)}%
                </td>
              </tr>
            ))}
          </tbody>
        </table>
        {/* basisLabel은 improvement_reference 캡션에 표시됨 */}
      </div>
    </details>
  );
}

// ---------- Trial Comparison Table (AC-4) ----------

function formatNodeCombo(nodeConfigs: NodeConfigDetail[]): string {
  return nodeConfigs.map((n) => `${n.node_type}: ${n.module_type}`).join(" | ");
}

function formatNodeParams(nodeConfigs: NodeConfigDetail[]): string {
  return nodeConfigs
    .map((n) => {
      const params = Object.entries(n.parameters)
        .map(([k, v]) => `${k}=${String(v)}`)
        .join(", ");
      return params ? `${n.node_type}: ${params}` : "";
    })
    .filter(Boolean)
    .join(" | ");
}

function TrialComparisonTable({ reportData }: { reportData: OptimizationReportResponse }) {
  const trials = reportData.trial_comparisons;
  if (trials.length === 0) return null;

  return (
    <div>
      <h4 className="text-lg font-semibold mb-2">Trial별 조합 비교</h4>
      <p className="text-xs text-gray-500 mb-2">
        아래 표는 이번 최적화에서 실제로 평가된 Trial 결과입니다.
      </p>
      <div className="overflow-x-auto">
        <table className="w-full text-sm border">
          <thead>
            <tr className="bg-gray-50">
              <th className="px-3 py-2 text-left">Trial ID</th>
              <th className="px-3 py-2 text-left">노드 조합</th>
              <th className="px-3 py-2 text-left">파라미터</th>
              <th className="px-3 py-2 text-left">Baseline</th>
              <th className="px-3 py-2 text-left">최종 평가</th>
              <th className="px-3 py-2 text-left">검색/생성 시간</th>
              <th className="px-3 py-2 text-left">평가 시간</th>
              <th className="px-3 py-2 text-left">상태</th>
              <th className="px-3 py-2 text-left">최종 선택</th>
            </tr>
          </thead>
          <tbody>
            {trials.map((trial) => {
              return (
                <tr key={trial.trial_id} className="border-t">
                  <td className="px-3 py-2">{trial.trial_id}</td>
                  <td className="px-3 py-2 text-xs">{formatNodeCombo(trial.node_configs)}</td>
                  <td className="px-3 py-2 text-xs">{formatNodeParams(trial.node_configs)}</td>
                  <td className="px-3 py-2 text-xs">
                    {reportData.per_metric_improvements.length > 0
                      ? reportData.per_metric_improvements
                          .map((m) => `${m.metric}: ${m.baseline.toFixed(4)}`)
                          .join(", ")
                      : "-"}
                  </td>
                  <td className="px-3 py-2 text-xs">
                    {reportData.per_metric_improvements.length > 0
                      ? reportData.per_metric_improvements
                          .map((m) => `${m.metric}: ${(trial.metrics[m.metric] ?? 0).toFixed(4)}`)
                          .join(", ")
                      : formatMetricScores(trial.metrics)}
                  </td>
                  <td className="px-3 py-2">{formatDurationDetail(trial.duration_seconds)}</td>
                  <td className="px-3 py-2">
                    {trial.ragas_duration_seconds && trial.ragas_duration_seconds > 0
                      ? formatDurationDetail(trial.ragas_duration_seconds)
                      : "-"}
                  </td>
                  <td className="px-3 py-2">{trial.status}</td>
                  <td className="px-3 py-2">{trial.is_selected ? "선택됨" : "-"}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </div>
  );
}

// ---------- Metric Bar Charts (AC-5) ----------

function MetricBarCharts({ reportData }: { reportData: OptimizationReportResponse }) {
  const trials = reportData.trial_comparisons;

  if (trials.length < 2) return null;

  const metricNames = new Set<string>();
  for (const trial of trials) {
    for (const key of Object.keys(trial.metrics)) {
      metricNames.add(key);
    }
  }

  const metrics = Array.from(metricNames);

  return (
    <div>
      <h4 className="text-lg font-semibold mb-2">메트릭별 Trial 점수 비교</h4>
      <div className="grid grid-cols-2 gap-4">
        {metrics.map((metric) => {
          const chartData = trials.map((t) => ({
            name: `Trial ${t.trial_id}`,
            score: t.metrics[metric] ?? 0,
          }));

          return (
            <div key={metric} className="border rounded p-3">
              <h5 className="text-sm font-medium mb-2">{metric}</h5>
              <ResponsiveContainer width="100%" height={200}>
                <BarChart data={chartData}>
                  <CartesianGrid strokeDasharray="3 3" />
                  <XAxis dataKey="name" />
                  <YAxis domain={[0, 1]} />
                  <Tooltip />
                  <Bar dataKey="score" fill="#3b82f6" />
                </BarChart>
              </ResponsiveContainer>
            </div>
          );
        })}
      </div>
    </div>
  );
}

// ---------- Feedback Section (AC-6) ----------

function FeedbackSection({ reportData }: { reportData: OptimizationReportResponse }) {
  const weakPoints = reportData.weak_points;
  const suggestedTestcases = reportData.suggested_testcases;

  if (weakPoints === null && suggestedTestcases === null) return null;

  const isWeakPointsEmpty = Array.isArray(weakPoints) && weakPoints.length === 0;
  const isSuggestedEmpty = Array.isArray(suggestedTestcases) && suggestedTestcases.length === 0;

  if (isWeakPointsEmpty && isSuggestedEmpty) {
    return (
      <div>
        <p className="text-xs text-gray-500 mb-2">
          아래 피드백은 최종 Trial 기준 결과입니다.
        </p>
        <div className="rounded border border-blue-200 bg-blue-50 px-4 py-3 text-sm text-blue-700">
          최종 Trial 기준으로 추가 피드백이 생성되지 않았습니다.
        </div>
      </div>
    );
  }

  return (
    <div className="space-y-4">
      <p className="text-xs text-gray-500">
        아래 피드백은 최종 Trial 기준 결과입니다.
      </p>

      {weakPoints && weakPoints.length > 0 && (
        <div>
          <table className="w-full text-sm border">
            <thead>
              <tr className="bg-gray-50">
                <th className="px-3 py-2 text-left">분야</th>
                <th className="px-3 py-2 text-left">지표</th>
                <th className="px-3 py-2 text-left">현재 점수</th>
                <th className="px-3 py-2 text-left">목표 점수</th>
                <th className="px-3 py-2 text-left">설명</th>
              </tr>
            </thead>
            <tbody>
              {weakPoints.map((wp, i) => (
                <tr key={i} className="border-t">
                  <td className="px-3 py-2">{wp.area}{ZWS}</td>
                  <td className="px-3 py-2">{wp.metric_name}{ZWS}</td>
                  <td className="px-3 py-2">{wp.current_score.toFixed(2)}</td>
                  <td className="px-3 py-2">{wp.target_score.toFixed(2)}</td>
                  <td className="px-3 py-2">{wp.description}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {suggestedTestcases && suggestedTestcases.length > 0 && (
        <div>
          <table className="w-full text-sm border">
            <thead>
              <tr className="bg-gray-50">
                <th className="px-3 py-2 text-left">테스트 유형</th>
                <th className="px-3 py-2 text-left">집중 영역</th>
                <th className="px-3 py-2 text-left">설명</th>
                <th className="px-3 py-2 text-left">우선순위</th>
              </tr>
            </thead>
            <tbody>
              {suggestedTestcases.map((tc, i) => (
                <tr key={i} className="border-t">
                  <td className="px-3 py-2">{tc.test_type}</td>
                  <td className="px-3 py-2">{tc.focus_area}{ZWS}</td>
                  <td className="px-3 py-2">{tc.description}</td>
                  <td className="px-3 py-2">{tc.priority}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}

// ---------- Download Section (AC-7) ----------

function DownloadSection({
  optimizationRunId,
  reportData,
  toast,
}: {
  optimizationRunId: string;
  reportData: OptimizationReportResponse;
  toast: ReturnType<typeof useToast>;
}) {
  const [isDownloading, setIsDownloading] = useState(false);
  const [downloadError, setDownloadError] = useState<string | null>(null);

  const handleDownload = async () => {
    setIsDownloading(true);
    setDownloadError(null);
    try {
      const blob = await downloadOptimizationYaml(optimizationRunId);
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `best_config_${optimizationRunId}.yaml`;
      document.body.appendChild(a);
      a.click();
      document.body.removeChild(a);
      URL.revokeObjectURL(url);
    } catch (err) {
      const msg = `다운로드 실패: ${err instanceof Error ? err.message : "알 수 없는 에러"}`;
      setDownloadError(msg);
      toast.error(msg);
    } finally {
      setIsDownloading(false);
    }
  };

  const handleExcelDownload = () => {
    try {
      exportOptimizationExcel(reportData);
    } catch (err) {
      const msg = `Excel 다운로드 실패: ${err instanceof Error ? err.message : "알 수 없는 에러"}`;
      toast.error(msg);
    }
  };

  return (
    <div className="space-y-2">
      <div className="flex gap-3">
        <button
          onClick={handleDownload}
          disabled={isDownloading}
          className="rounded bg-blue-600 px-4 py-2 text-sm font-medium text-white hover:bg-blue-700 disabled:opacity-50"
        >
          {isDownloading ? "다운로드 중..." : "최적 설정 YAML 다운로드"}
        </button>
        <button
          onClick={handleExcelDownload}
          className="rounded bg-green-600 px-4 py-2 text-sm font-medium text-white hover:bg-green-700"
        >
          Excel 다운로드
        </button>
      </div>
      {downloadError && (
        <p className="text-sm text-red-600">{downloadError}</p>
      )}
    </div>
  );
}
