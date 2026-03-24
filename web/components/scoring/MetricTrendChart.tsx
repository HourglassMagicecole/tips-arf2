"use client";

import {
  LineChart,
  Line,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ReferenceLine,
  ResponsiveContainer,
} from "recharts";
import type { MetricDefinition, Measurement } from "@/lib/types/scoring";
import { formatValue } from "@/lib/utils/scoringUtils";

interface MetricTrendChartProps {
  definition: MetricDefinition;
  measurements: Measurement[];
}

export function MetricTrendChart({
  definition,
  measurements,
}: MetricTrendChartProps) {
  if (measurements.length === 0) {
    return null;
  }

  if (measurements.length < 2) {
    return (
      <div className="flex items-center justify-center py-8 text-sm text-gray-500">
        데이터가 부족합니다 (최소 2건)
      </div>
    );
  }

  const data = [...measurements]
    .sort((a, b) => a.round - b.round)
    .map((m) => ({ round: m.round, value: m.value }));

  return (
    <div className="space-y-1">
    <h4 className="text-sm font-semibold">{definition.label}</h4>
    <ResponsiveContainer width="100%" height={300}>
      <LineChart data={data}>
        <CartesianGrid strokeDasharray="3 3" />
        <XAxis
          dataKey="round"
          label={{ value: "회차", position: "insideBottom", offset: -5 }}
        />
        <YAxis
          domain={["auto", "auto"]}
          label={{
            value: definition.unit,
            angle: -90,
            position: "insideLeft",
          }}
        />
        <Tooltip
          formatter={(v: number) => [
            formatValue(v, definition.key),
            definition.label,
          ]}
        />
        <ReferenceLine
          y={definition.target}
          stroke="red"
          strokeDasharray="5 5"
          label="목표"
        />
        <Line
          type="monotone"
          dataKey="value"
          stroke="#2563eb"
          dot={{ r: 2 }}
        />
      </LineChart>
    </ResponsiveContainer>
    </div>
  );
}
