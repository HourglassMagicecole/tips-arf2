/**
 * m3ExcelUtils — M3 최적화 결과 Excel 다운로드 유틸
 */
import * as XLSX from "xlsx";
import type { OptimizationReportResponse } from "@/lib/types/m3";
import { formatDuration, calculateElapsedTime } from "@/lib/utils/m3ConfigUtils";

/**
 * 최적화 결과를 3개 시트의 Excel 파일로 다운로드한다.
 * - 시트 1: 최적화 결과 요약
 * - 시트 2: 기준 메트릭 개선 내역
 * - 시트 3: Trial별 조합 비교
 */
export function exportOptimizationExcel(
  reportData: OptimizationReportResponse,
): void {
  const wb = XLSX.utils.book_new();

  // --- 시트 1: 최적화 결과 요약 ---
  const trials = reportData.trial_comparisons;
  const avgDuration =
    trials.length > 0
      ? trials.reduce((sum, t) => sum + t.duration_seconds, 0) / trials.length
      : null;

  const improvementRateStr =
    reportData.improvement_rate !== null
      ? `${reportData.improvement_rate.toFixed(1)}%`
      : "-";

  const basisLabel =
    reportData.improvement_basis === "m2_baseline"
      ? "M2 Baseline"
      : reportData.improvement_basis === "worst_trial"
        ? "최저 Trial"
        : reportData.improvement_basis ?? "-";

  const summaryData = [
    ["항목", "값"],
    ["총 Trial 수", reportData.total_trials],
    [
      "최적 Trial ID",
      reportData.best_trial_id !== null ? reportData.best_trial_id : "-",
    ],
    ["최대 성능 개선율", improvementRateStr],
    [
      "검색/생성 실행 시간 (평균)",
      avgDuration !== null ? formatDuration(avgDuration) : "-",
    ],
    ["개선 기준", basisLabel],
    ["시작 시각", reportData.started_at ?? "-"],
    ["완료 시각", reportData.completed_at ?? "-"],
    [
      "소요 시간",
      calculateElapsedTime(reportData.started_at, reportData.completed_at),
    ],
  ];
  const wsSummary = XLSX.utils.aoa_to_sheet(summaryData);
  wsSummary["!cols"] = [{ wch: 30 }, { wch: 40 }];
  XLSX.utils.book_append_sheet(wb, wsSummary, "최적화 결과 요약");

  // --- 시트 2: 기준 메트릭 개선 내역 ---
  const improvements = reportData.per_metric_improvements;
  const metricHeader = ["메트릭", "Baseline", "Optimized", "변화량", "변화율(%)"];
  const metricRows = improvements.map((row) => [
    row.metric,
    Number(row.baseline.toFixed(4)),
    Number(row.optimized.toFixed(4)),
    Number((row.optimized - row.baseline).toFixed(4)),
    Number(row.improvement_rate.toFixed(1)),
  ]);
  const wsMetrics = XLSX.utils.aoa_to_sheet([metricHeader, ...metricRows]);
  wsMetrics["!cols"] = [
    { wch: 25 },
    { wch: 15 },
    { wch: 15 },
    { wch: 15 },
    { wch: 12 },
  ];
  XLSX.utils.book_append_sheet(wb, wsMetrics, "기준 메트릭 개선 내역");

  // --- 시트 3: Trial별 조합 비교 ---
  // 모든 trial에서 사용된 메트릭명 수집 (순서 유지)
  const metricNames: string[] = [];
  const metricSet = new Set<string>();
  for (const trial of trials) {
    for (const key of Object.keys(trial.metrics)) {
      if (!metricSet.has(key)) {
        metricSet.add(key);
        metricNames.push(key);
      }
    }
  }

  const trialHeader = [
    "Trial ID",
    "노드 구성",
    ...metricNames,
    "평균 점수",
    "실행 시간(초)",
    "선택 여부",
  ];
  const trialRows = trials.map((trial) => {
    const nodeCombo = trial.node_configs
      .map((n) => `${n.node_type}: ${n.module_type}`)
      .join(" | ");
    const metricValues = metricNames.map((m) =>
      trial.metrics[m] !== undefined ? Number(trial.metrics[m].toFixed(4)) : "",
    );
    return [
      trial.trial_id,
      nodeCombo,
      ...metricValues,
      trial.average_score !== null
        ? Number(trial.average_score.toFixed(4))
        : "-",
      Number(trial.duration_seconds.toFixed(1)),
      trial.is_selected ? "선택됨" : "-",
    ];
  });
  const wsTrials = XLSX.utils.aoa_to_sheet([trialHeader, ...trialRows]);
  wsTrials["!cols"] = [
    { wch: 10 },
    { wch: 40 },
    ...metricNames.map(() => ({ wch: 15 })),
    { wch: 12 },
    { wch: 14 },
    { wch: 10 },
  ];
  XLSX.utils.book_append_sheet(wb, wsTrials, "Trial별 조합 비교");

  // --- 다운로드 ---
  XLSX.writeFile(
    wb,
    `optimization_result_${reportData.optimization_run_id}.xlsx`,
  );
}
