"use client";

import React, { useMemo } from "react";
import {
  ResponsiveContainer,
  LineChart,
  Line,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  Legend,
} from "recharts";
import type { TrialProgressEntry } from "@/lib/types/m3";

const LINE_COLORS = [
  "#8884d8",
  "#82ca9d",
  "#ffc658",
  "#ff7300",
  "#0088fe",
  "#00c49f",
];

export interface TrialProgressChartProps {
  trialMetrics: TrialProgressEntry[];
}

export function TrialProgressChart({ trialMetrics }: TrialProgressChartProps) {
  const { data, metricKeys } = useMemo(() => {
    if (!trialMetrics || trialMetrics.length === 0) {
      return { data: [], metricKeys: [] };
    }

    // 모든 메트릭 키 수집
    const keys = new Set<string>();
    for (const entry of trialMetrics) {
      if (entry.metrics) {
        Object.keys(entry.metrics).forEach((k) => keys.add(k));
      }
    }

    const chartData = trialMetrics.map((entry) => ({
      trial: `Trial ${entry.trial_id}`,
      ...entry.metrics,
    }));

    return { data: chartData, metricKeys: Array.from(keys) };
  }, [trialMetrics]);

  if (data.length === 0) return null;

  return (
    <div className="w-full">
      <h4 className="text-sm font-medium text-gray-700 mb-2">
        Trial별 메트릭 추이
      </h4>
      <ResponsiveContainer width="100%" height={300}>
        <LineChart data={data}>
          <CartesianGrid strokeDasharray="3 3" />
          <XAxis dataKey="trial" fontSize={12} />
          <YAxis domain={[0, 1]} fontSize={12} />
          <Tooltip />
          <Legend />
          {metricKeys.map((key, i) => (
            <Line
              key={key}
              type="monotone"
              dataKey={key}
              stroke={LINE_COLORS[i % LINE_COLORS.length]}
              strokeWidth={2}
              dot={{ r: 3 }}
            />
          ))}
        </LineChart>
      </ResponsiveContainer>
    </div>
  );
}
