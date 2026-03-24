"use client";

import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import type { MetricDefinition, MetricStats } from "@/lib/types/scoring";
import { formatValue } from "@/lib/utils/scoringUtils";

interface MetricCardProps {
  definition: MetricDefinition;
  stats: MetricStats | null;
  measurements?: Array<{ round: number; value: number }>;
}

export function MetricCard({ definition, stats }: MetricCardProps) {
  const hasData = stats !== null && stats.count > 0;

  return (
    <Card data-testid={`metric-card-${definition.key}`}>
      <CardHeader>
        <CardTitle className="text-sm font-medium">
          {definition.label}
        </CardTitle>
      </CardHeader>
      <CardContent>
        {hasData ? (
          <div className="space-y-1">
            <span className="text-2xl font-bold">
              {`${formatValue(stats.mean, definition.key)} ${definition.unit}`}
            </span>
            <div className="text-xs text-gray-500">
              {stats.count}건 측정
            </div>
          </div>
        ) : (
          <div className="text-lg text-gray-400">측정 데이터 없음</div>
        )}
      </CardContent>
    </Card>
  );
}
