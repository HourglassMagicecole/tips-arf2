/**
 * m1PerfUtils — M1 성능 평가 유틸 함수 (Story 9.1)
 */
import * as XLSX from "xlsx";
import type { Measurement } from "@/lib/types/scoring";
import type { RoundRecord, SeedRow } from "@/lib/store/m1PerfStore";

/** 라운드 로빈으로 배열 요소 선택 (AC-3) */
export function getSeedForRound<T>(
  items: T[],
  roundIndex: number,
): T | null {
  if (items.length === 0) return null;
  return items[roundIndex % items.length];
}

/**
 * 속도 측정값의 표기 라벨 — CSV / Excel / 화면이 공유하는 단일 출처.
 *
 * change_20260818_llm_excluded: generation_time_seconds가 Celery 런타임 전체에서
 * 순수 LLM 구간을 뺀 값이 되었다(기술목표 1-1: 300ms 미만, LLM 호출시간 제외).
 * 측정값의 정의가 라벨만 보고 드러나야 시험 증적으로 쓸 수 있어 명시한다.
 *
 * 쉼표가 들어 있으므로 CSV에 넣을 때는 반드시 따옴표로 감쌀 것.
 */
export const M1_SPEED_LABEL = "생성 소요 시간(ms, LLM 제외)";

/** 측정 데이터 CSV 변환 (하위 호환) */
export function measurementsToCsv(
  speed: Measurement[],
  accuracy: Measurement[],
): string {
  const BOM = "\uFEFF";
  const header = `회차,"${M1_SPEED_LABEL}",F1 Score\n`;
  const rows = speed
    .map(
      (s, i) =>
        `${s.round},${s.value.toFixed(2)},${accuracy[i]?.value.toFixed(4) ?? ""}`,
    )
    .join("\n");
  return BOM + header + rows;
}

/** Excel 파일 생성 (3개 시트) */
export function exportPerfExcel(params: {
  numRounds: number;
  numQuestions: number;
  difficultyDistribution: { easy: number; medium: number; hard: number };
  language: string;
  seedRows: SeedRow[];
  roundHistory: RoundRecord[];
  measurements: { speed: Measurement[]; accuracy: Measurement[] };
}): void {
  const wb = XLSX.utils.book_new();

  // --- 시트 1: 성능 평가 설정 ---
  const settingsData = [
    ["항목", "값"],
    ["반복 횟수", params.numRounds],
    ["질문 수", params.numQuestions],
    ["난이도 (Easy)", `${Math.round(params.difficultyDistribution.easy * 100)}%`],
    ["난이도 (Medium)", `${Math.round(params.difficultyDistribution.medium * 100)}%`],
    ["난이도 (Hard)", `${Math.round(params.difficultyDistribution.hard * 100)}%`],
    ["언어", params.language],
    [],
    ["시드 데이터 테이블"],
    ["#", "시드 데이터", "Agent 유형", "도메인"],
    ...params.seedRows
      .filter((r) => r.seedDataPath)
      .map((r, i) => [i + 1, r.seedDataName, r.templateName || r.templateId, r.domainCategory || "-"]),
  ];
  const wsSettings = XLSX.utils.aoa_to_sheet(settingsData);
  wsSettings["!cols"] = [{ wch: 25 }, { wch: 40 }];
  XLSX.utils.book_append_sheet(wb, wsSettings, "성능 평가 설정");

  // --- 시트 2: 테스트케이스 상세 ---
  const tcHeader = [
    "회차", "시드 데이터", "Agent 유형", "도메인",
    "질문", "예상 답변", "난이도", "골드 레이블", "시스템 판정", "일치",
  ];
  const tcRows: (string | number)[][] = [];
  for (const record of params.roundHistory) {
    for (let i = 0; i < record.testCases.length; i++) {
      const tc = record.testCases[i];
      const predicted = record.benchmarkResult?.predicted_labels?.[i] ?? "";
      const match = predicted ? (predicted === tc.gold_label ? "O" : "X") : "";
      tcRows.push([
        record.round,
        record.seedRow.seedDataName,
        record.seedRow.templateName || record.seedRow.templateId,
        record.seedRow.domainCategory || "-",
        tc.question,
        tc.expected_answer,
        tc.difficulty,
        tc.gold_label,
        predicted,
        match,
      ]);
    }
  }
  const wsTestCases = XLSX.utils.aoa_to_sheet([tcHeader, ...tcRows]);
  wsTestCases["!cols"] = [
    { wch: 6 }, { wch: 15 }, { wch: 20 }, { wch: 10 },
    { wch: 50 }, { wch: 50 }, { wch: 8 }, { wch: 12 }, { wch: 12 }, { wch: 6 },
  ];
  XLSX.utils.book_append_sheet(wb, wsTestCases, "테스트케이스 상세");

  // --- 시트 3: 소요시간 및 검증 정확도 ---
  const metricsHeader = [
    "회차", "시드 데이터", "Agent 유형", "도메인",
    M1_SPEED_LABEL, "F1 Score",
    "Precision", "Recall",
    "TP", "FP", "TN", "FN",
  ];
  const metricsRows = params.roundHistory.map((r) => [
    r.round,
    r.seedRow.seedDataName,
    r.seedRow.templateName || r.seedRow.templateId,
    r.seedRow.domainCategory || "-",
    Number(r.speedMs.toFixed(2)),
    Number(r.f1.toFixed(4)),
    Number((r.benchmarkResult?.precision ?? 0).toFixed(4)),
    Number((r.benchmarkResult?.recall ?? 0).toFixed(4)),
    r.benchmarkResult?.true_positive ?? 0,
    r.benchmarkResult?.false_positive ?? 0,
    r.benchmarkResult?.true_negative ?? 0,
    r.benchmarkResult?.false_negative ?? 0,
  ]);
  // 통계 계산
  const speeds = params.roundHistory.map((r) => r.speedMs);
  const f1s = params.roundHistory.map((r) => r.f1);
  const precisions = params.roundHistory.map((r) => r.benchmarkResult?.precision ?? 0);
  const recalls = params.roundHistory.map((r) => r.benchmarkResult?.recall ?? 0);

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

  const speedSummary = calcSummary(speeds);
  const f1Summary = calcSummary(f1s);
  const precisionSummary = calcSummary(precisions);
  const recallSummary = calcSummary(recalls);

  const summaryRows = [
    [],
    ["통계 요약", "", "", "", M1_SPEED_LABEL, "F1 Score", "Precision", "Recall"],
    ["평균", "", "", "", Number(speedSummary.mean.toFixed(2)), Number(f1Summary.mean.toFixed(4)), Number(precisionSummary.mean.toFixed(4)), Number(recallSummary.mean.toFixed(4))],
    ["최솟값", "", "", "", Number(speedSummary.min.toFixed(2)), Number(f1Summary.min.toFixed(4)), Number(precisionSummary.min.toFixed(4)), Number(recallSummary.min.toFixed(4))],
    ["최댓값", "", "", "", Number(speedSummary.max.toFixed(2)), Number(f1Summary.max.toFixed(4)), Number(precisionSummary.max.toFixed(4)), Number(recallSummary.max.toFixed(4))],
    ["표준편차", "", "", "", Number(speedSummary.std.toFixed(2)), Number(f1Summary.std.toFixed(4)), Number(precisionSummary.std.toFixed(4)), Number(recallSummary.std.toFixed(4))],
    ["측정 횟수", "", "", "", speedSummary.count, f1Summary.count, precisionSummary.count, recallSummary.count],
  ];

  const wsMetrics = XLSX.utils.aoa_to_sheet([metricsHeader, ...metricsRows, ...summaryRows]);
  wsMetrics["!cols"] = [
    { wch: 10 }, { wch: 15 }, { wch: 20 }, { wch: 10 },
    { wch: 22 }, { wch: 10 },
    { wch: 10 }, { wch: 10 },
    { wch: 6 }, { wch: 6 }, { wch: 6 }, { wch: 6 },
  ];
  XLSX.utils.book_append_sheet(wb, wsMetrics, "소요시간 및 검증 정확도");

  // --- 다운로드 ---
  const timestamp = new Date().toISOString().slice(0, 10);
  XLSX.writeFile(wb, `M1_성능평가_${timestamp}.xlsx`);
}
