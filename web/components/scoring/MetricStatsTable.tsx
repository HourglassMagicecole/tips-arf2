"use client";

import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import type { MetricDefinition, MetricStats, Measurement } from "@/lib/types/scoring";
import { formatValue } from "@/lib/utils/scoringUtils";

interface MetricStatsTableProps {
  definition: MetricDefinition;
  stats: MetricStats;
  measurements?: Measurement[];
}

export function MetricStatsTable({
  definition,
  stats,
  measurements,
}: MetricStatsTableProps) {
  const fmt = (v: number) => formatValue(v, definition.key);
  const sorted = measurements ? [...measurements].sort((a, b) => a.round - b.round) : [];

  return (
    <div className="space-y-3">
      {/* 통계 요약 */}
      <Table>
        <TableHeader>
          <TableRow>
            <TableHead>평균</TableHead>
            <TableHead>최솟값</TableHead>
            <TableHead>최댓값</TableHead>
            <TableHead>표준편차</TableHead>
            <TableHead>측정 횟수</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          <TableRow>
            <TableCell>{fmt(stats.mean)}</TableCell>
            <TableCell>{fmt(stats.min)}</TableCell>
            <TableCell>{fmt(stats.max)}</TableCell>
            <TableCell>{fmt(stats.std)}</TableCell>
            <TableCell>{stats.count}</TableCell>
          </TableRow>
        </TableBody>
      </Table>

      {/* 측정 기록 상세 */}
      {sorted.length > 0 && (
        <details className="text-sm">
          <summary className="cursor-pointer text-gray-600 hover:text-gray-900">
            측정 기록 ({sorted.length}건)
          </summary>
          <div className="mt-2 max-h-64 overflow-y-auto">
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead className="w-20">회차</TableHead>
                  <TableHead>측정값 ({definition.unit})</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {sorted.map((m) => (
                  <TableRow key={m.round}>
                    <TableCell>{m.round}</TableCell>
                    <TableCell>{fmt(m.value)}</TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </div>
        </details>
      )}
    </div>
  );
}
