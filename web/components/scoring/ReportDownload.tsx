"use client";

import { useState, useCallback, useRef } from "react";
import { Button } from "@/components/ui/button";
import { useScoringStore } from "@/lib/store/scoringStore";
import {
  METRIC_DEFINITIONS,
  calcStats,
  calcTotalScore,
  formatValue,
} from "@/lib/utils/scoringUtils";
import type { MetricKey, MetricStats, ScoringReport } from "@/lib/types/scoring";

function getDateString(): string {
  const now = new Date();
  const y = now.getFullYear();
  const m = String(now.getMonth() + 1).padStart(2, "0");
  const d = String(now.getDate()).padStart(2, "0");
  return `${y}-${m}-${d}`;
}

export function ReportDownload() {
  const { measurements, passThreshold, environment } = useScoringStore();
  const [showOptions, setShowOptions] = useState(false);
  const anchorRef = useRef<HTMLAnchorElement>(null);

  const hasAnyData = Object.values(measurements).some(
    (arr) => arr && arr.length > 0,
  );

  const triggerDownload = useCallback(
    (content: string, filename: string, mimeType: string) => {
      const blob = new Blob([content], { type: mimeType });
      const url = URL.createObjectURL(blob);
      // document.createElement("a")를 사용하여 다운로드 트리거
      const a = document.createElement("a");
      a.href = url;
      a.download = filename;
      a.click();
      URL.revokeObjectURL(url);
    },
    [],
  );

  const generateJsonReport = useCallback(() => {
    const stats: Record<string, MetricStats> = {};
    for (const def of METRIC_DEFINITIONS) {
      const data = measurements[def.key] || [];
      if (data.length > 0) {
        stats[def.key] = calcStats(data, def);
      }
    }

    const scoringResult = calcTotalScore(measurements, passThreshold);

    const report: ScoringReport = {
      generatedAt: new Date().toISOString(),
      environment,
      passThreshold,
      measurements,
      stats: stats as Record<MetricKey, MetricStats>,
      scoringResult,
    };

    const content = JSON.stringify(report, null, 2);
    const filename = `performance-report-${getDateString()}.json`;
    triggerDownload(content, filename, "application/json");
    setShowOptions(false);
  }, [measurements, passThreshold, environment, triggerDownload]);

  const generateCsvReport = useCallback(() => {
    const lines: string[] = [];
    lines.push("metric_key,round,value,mean,min,max,std,count,passed");

    for (const def of METRIC_DEFINITIONS) {
      const data = measurements[def.key] || [];
      if (data.length > 0) {
        const stats = calcStats(data, def);
        for (const m of data) {
          lines.push(
            `${def.key},${m.round},${m.value},${formatValue(stats.mean, def.key)},${formatValue(stats.min, def.key)},${formatValue(stats.max, def.key)},${formatValue(stats.std, def.key)},${stats.count},${stats.passed}`,
          );
        }
      }
    }

    // 통계 요약 행
    lines.push("");
    lines.push("# Summary");
    for (const def of METRIC_DEFINITIONS) {
      const data = measurements[def.key] || [];
      if (data.length > 0) {
        const stats = calcStats(data, def);
        lines.push(
          `${def.key},summary,,${formatValue(stats.mean, def.key)},${formatValue(stats.min, def.key)},${formatValue(stats.max, def.key)},${formatValue(stats.std, def.key)},${stats.count},${stats.passed}`,
        );
      }
    }

    const content = lines.join("\n");
    const filename = `performance-report-${getDateString()}.csv`;
    triggerDownload(content, filename, "text/csv");
    setShowOptions(false);
  }, [measurements, triggerDownload]);

  return (
    <div className="relative inline-block">
      <Button
        variant="outline"
        disabled={!hasAnyData}
        onClick={() => setShowOptions(!showOptions)}
      >
        리포트 다운로드
      </Button>

      {showOptions && (
        <div className="absolute top-full mt-1 right-0 z-10 bg-white border rounded-md shadow-md py-1 min-w-[120px]">
          <button
            className="block w-full px-4 py-2 text-left text-sm hover:bg-gray-100"
            onClick={generateJsonReport}
          >
            JSON
          </button>
          <button
            className="block w-full px-4 py-2 text-left text-sm hover:bg-gray-100"
            onClick={generateCsvReport}
          >
            CSV
          </button>
        </div>
      )}
    </div>
  );
}
