/**
 * m2PerfUtils -- M2 성능 평가 유틸 함수 (Story 9.2)
 */
import * as XLSX from "xlsx";
import type { Measurement } from "@/lib/types/scoring";
import type { TestSuite } from "@/lib/types/m2";
import type { M2RoundRecord } from "@/lib/store/m2PerfStore";

/**
 * 전문가 판정 vs 자동 평가 F1 Score 계산
 * pass = positive, fail = negative
 */
export function calcF1Score(
  expertVerdicts: Array<"pass" | "fail">,
  autoPassStatuses: boolean[],
): {
  f1: number;
  loss: number;
  tp: number;
  fp: number;
  fn: number;
  tn: number;
  precision: number;
  recall: number;
} {
  let tp = 0, fp = 0, fn = 0, tn = 0;
  for (let i = 0; i < expertVerdicts.length; i++) {
    const expertPass = expertVerdicts[i] === "pass";
    const autoPass = autoPassStatuses[i] ?? false;
    if (expertPass && autoPass) tp++;
    else if (!expertPass && autoPass) fp++;
    else if (expertPass && !autoPass) fn++;
    else tn++;
  }
  const total = tp + fp + fn + tn;
  const precision = tp + fp > 0 ? tp / (tp + fp) : 0;
  const recall = tp + fn > 0 ? tp / (tp + fn) : 0;
  const f1 = precision + recall > 0 ? (2 * precision * recall) / (precision + recall) : 0;
  const loss = total > 0 ? (fp + fn) / total : 0;
  return { f1, loss, tp, fp, fn, tn, precision, recall };
}

/**
 * perf-m1- 접두사로 필터링 + 생성일 순 정렬
 */
export function filterPerfSuites(suites: TestSuite[]): TestSuite[] {
  return suites
    .filter((s) => s.name.startsWith("perf-m1-"))
    .sort((a, b) => new Date(a.created_at).getTime() - new Date(b.created_at).getTime());
}

/**
 * M2 성능 평가 Excel 다운로드 (3시트)
 */
export function exportM2PerfExcel(params: {
  selectedMetricKeys: string[];
  perfSuites: TestSuite[];
  roundHistory: M2RoundRecord[];
  measurements: { speed: Measurement[]; accuracy: Measurement[] };
}): void {
  const wb = XLSX.utils.book_new();

  // --- 시트 1: 성능 평가 설정 ---
  const settingsData = [
    ["항목", "값"],
    ["선택된 메트릭", params.selectedMetricKeys.join(", ")],
    [],
    ["TestSuite 목록"],
    ["#", "Suite 이름", "생성일", "케이스 수"],
    ...(params.perfSuites.length > 0
      ? params.perfSuites.map((s, i) => [
          i + 1,
          s.name,
          new Date(s.created_at).toLocaleString(),
          s.total_cases,
        ])
      : params.roundHistory.map((r, i) => [
          i + 1,
          r.suite?.name ?? `라운드 ${r.round}`,
          r.suite?.created_at ? new Date(r.suite.created_at).toLocaleString() : "-",
          r.expertResults?.length ?? "-",
        ])
    ),
  ];
  const wsSettings = XLSX.utils.aoa_to_sheet(settingsData);
  wsSettings["!cols"] = [{ wch: 10 }, { wch: 40 }, { wch: 25 }, { wch: 12 }];
  XLSX.utils.book_append_sheet(wb, wsSettings, "성능 평가 설정");

  // --- 시트 2: 전문가 판정 상세 (+ 메트릭별 점수) ---
  const metricKeys = params.selectedMetricKeys ?? [];
  const detailHeader = [
    "회차", "케이스ID", "쿼리", "예상 답변", "Agent 응답",
    "전문가 판정", "자동 판정", "일치",
    ...metricKeys,
  ];
  const detailRows: (string | number | boolean)[][] = [];
  for (const record of params.roundHistory) {
    for (let i = 0; i < record.expertResults.length; i++) {
      const er = record.expertResults[i];
      const autoResult = record.autoResults[i];
      const autoPass = autoResult?.pass_status ?? false;
      const expertPass = er.verdict === "pass";
      const match = expertPass === autoPass ? "O" : "X";
      const metricScores = metricKeys.map((key) => {
        const score = autoResult?.metrics?.[key];
        return score != null ? Number(score.toFixed(4)) : "-";
      });
      detailRows.push([
        record.round,
        er.testcase_id,
        er.query,
        er.expected_response,
        er.actual_response,
        er.verdict ?? "",
        autoPass ? "PASS" : "FAIL",
        match,
        ...metricScores,
      ]);
    }
  }
  const wsDetail = XLSX.utils.aoa_to_sheet([detailHeader, ...detailRows]);
  wsDetail["!cols"] = [
    { wch: 6 }, { wch: 15 }, { wch: 40 }, { wch: 40 },
    { wch: 40 }, { wch: 12 }, { wch: 12 }, { wch: 6 },
    ...metricKeys.map(() => ({ wch: 15 })),
  ];
  XLSX.utils.book_append_sheet(wb, wsDetail, "전문가 판정 상세");

  // --- 시트 3: 처리 시간 및 검증 정확도 ---
  const metricsHeader = [
    "회차", "Suite 이름", "처리 시간(ms)", "F1 Score", "Loss",
    "Precision", "Recall", "TP", "FP", "FN", "TN",
  ];
  const metricsRows = params.roundHistory.map((r) => [
    r.round,
    r.suite.name,
    Number(r.speedMs.toFixed(2)),
    Number(r.f1.toFixed(4)),
    Number((r.loss ?? 0).toFixed(4)),
    Number(r.f1Detail.precision.toFixed(4)),
    Number(r.f1Detail.recall.toFixed(4)),
    r.f1Detail.tp,
    r.f1Detail.fp,
    r.f1Detail.fn,
    r.f1Detail.tn,
  ]);

  // 통계 계산
  const calcSummary = (arr: number[]) => {
    if (arr.length === 0) return { mean: 0, min: 0, max: 0, std: 0, count: 0 };
    const count = arr.length;
    const mean = arr.reduce((a, b) => a + b, 0) / count;
    const min = Math.min(...arr);
    const max = Math.max(...arr);
    const std = count > 1
      ? Math.sqrt(arr.reduce((sum, v) => sum + (v - mean) ** 2, 0) / (count - 1))
      : 0;
    return { mean, min, max, std, count };
  };

  const speeds = params.roundHistory.map((r) => r.speedMs);
  const f1s = params.roundHistory.map((r) => r.f1);
  const losses = params.roundHistory.map((r) => r.loss ?? 0);
  const speedSummary = calcSummary(speeds);
  const f1Summary = calcSummary(f1s);
  const lossSummary = calcSummary(losses);

  const summaryRows = [
    [],
    ["통계 요약", "", "처리 시간(ms)", "F1 Score", "Loss"],
    ["평균", "", Number(speedSummary.mean.toFixed(2)), Number(f1Summary.mean.toFixed(4)), Number(lossSummary.mean.toFixed(4))],
    ["최솟값", "", Number(speedSummary.min.toFixed(2)), Number(f1Summary.min.toFixed(4)), Number(lossSummary.min.toFixed(4))],
    ["최댓값", "", Number(speedSummary.max.toFixed(2)), Number(f1Summary.max.toFixed(4)), Number(lossSummary.max.toFixed(4))],
    ["표준편차", "", Number(speedSummary.std.toFixed(2)), Number(f1Summary.std.toFixed(4)), Number(lossSummary.std.toFixed(4))],
    ["측정 횟수", "", speedSummary.count, f1Summary.count, lossSummary.count],
  ];

  const wsMetrics = XLSX.utils.aoa_to_sheet([metricsHeader, ...metricsRows, ...summaryRows]);
  wsMetrics["!cols"] = [
    { wch: 6 }, { wch: 25 }, { wch: 15 }, { wch: 10 }, { wch: 10 },
    { wch: 10 }, { wch: 10 }, { wch: 6 }, { wch: 6 }, { wch: 6 }, { wch: 6 },
  ];
  XLSX.utils.book_append_sheet(wb, wsMetrics, "처리 시간 및 검증 정확도");

  // --- 다운로드 ---
  const timestamp = new Date().toISOString().slice(0, 10);
  XLSX.writeFile(wb, `M2_성능평가_${timestamp}.xlsx`);
}
