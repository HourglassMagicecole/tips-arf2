"use client";

import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import type { ScoringResult } from "@/lib/types/scoring";
import { formatValue } from "@/lib/utils/scoringUtils";

interface ScoringOverviewProps {
  result: ScoringResult | null;
  allHaveData: boolean;
}

export function ScoringOverview({
  result,
  allHaveData,
}: ScoringOverviewProps) {
  if (!allHaveData) {
    return (
      <Card>
        <CardHeader>
          <CardTitle>종합 점수</CardTitle>
        </CardHeader>
        <CardContent>
          <p className="text-sm text-gray-500">
            모든 지표를 측정해야 종합 점수를 산출할 수 있습니다
          </p>
        </CardContent>
      </Card>
    );
  }

  if (!result) return null;

  return (
    <Card>
      <CardHeader>
        <CardTitle>종합 점수</CardTitle>
      </CardHeader>
      <CardContent className="space-y-4">
        {/* 종합 점수 크게 표시 */}
        <div className="flex items-center gap-4">
          <span className="text-4xl font-bold">
            {result.totalScore.toFixed(1)}점
          </span>
          {result.passed ? (
            <Badge className="bg-green-100 text-green-700 text-base px-3 py-1">
              평가 통과
            </Badge>
          ) : (
            <Badge className="bg-red-100 text-red-700 text-base px-3 py-1">
              평가 미달
            </Badge>
          )}
        </div>

        {/* 개별 지표 점수 내역 테이블 */}
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>평가 항목</TableHead>
              <TableHead>측정 평균</TableHead>
              <TableHead>개별 점수</TableHead>
              <TableHead>가중 점수</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {result.details.map((d) => (
              <TableRow key={d.key}>
                <TableCell>{d.key}</TableCell>
                <TableCell>
                  {formatValue(d.measuredAvg, d.key)}
                </TableCell>
                <TableCell>{d.individualScore.toFixed(1)}</TableCell>
                <TableCell>{d.weightedScore.toFixed(1)}</TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </CardContent>
    </Card>
  );
}
