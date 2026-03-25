"use client";

import { useRef, useEffect } from "react";
import { useMutation } from "@tanstack/react-query";
import { runBenchmark } from "@/lib/api/m1";
import { useM1Store } from "@/lib/store/m1Store";
import { useToast } from "@/lib/hooks/useToast";
import { LoadingSpinner } from "@/components/common/LoadingSpinner";
import {
  Card,
  CardHeader,
  CardTitle,
  CardContent,
} from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import {
  BarChart,
  Bar,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip as RechartsTooltip,
  ResponsiveContainer,
  Cell,
} from "recharts";
import { Info } from "lucide-react";
import {
  Tooltip,
  TooltipTrigger,
  TooltipContent,
  TooltipProvider,
} from "@/components/ui/tooltip";

const CONFUSION_COLORS = ["#22c55e", "#ef4444", "#f97316", "#3b82f6"];

export function BenchmarkPanel() {
  const mountedRef = useRef(true);
  const toast = useToast();

  const testCases = useM1Store((s) => s.testCases);
  const benchmarkResult = useM1Store((s) => s.benchmarkResult);
  const setBenchmarkResult = useM1Store((s) => s.setBenchmarkResult);

  useEffect(() => {
    mountedRef.current = true;
    return () => {
      mountedRef.current = false;
    };
  }, []);

  const benchmarkMutation = useMutation({
    mutationFn: () => {
      return runBenchmark({
        test_cases: testCases,
        gold_labels: testCases.map((tc) => tc.gold_label),
      });
    },
    onSuccess: (result) => {
      if (!mountedRef.current) return;
      setBenchmarkResult(result);
      toast.success("벤치마크가 완료되었습니다.");
    },
    onError: (err: Error) => {
      if (!mountedRef.current) return;
      toast.error(err.message || "벤치마크 실행에 실패했습니다.");
    },
  });

  const confusionData = benchmarkResult
    ? [
        { name: "TP", value: benchmarkResult.true_positive },
        { name: "FP", value: benchmarkResult.false_positive },
        { name: "TN", value: benchmarkResult.true_negative },
        { name: "FN", value: benchmarkResult.false_negative },
      ]
    : [];

  return (
    <Card>
      <CardHeader>
        <CardTitle>벤치마크</CardTitle>
      </CardHeader>
      <CardContent className="space-y-4">
        {/* 실행 버튼 */}
        <Button
          onClick={() => benchmarkMutation.mutate()}
          disabled={testCases.length === 0 || benchmarkMutation.isPending}
        >
          {benchmarkMutation.isPending ? (
            <>
              <LoadingSpinner size="sm" />
              <span className="ml-2">벤치마크 실행 중...</span>
            </>
          ) : (
            "벤치마크 실행"
          )}
        </Button>

        {/* 결과 표시 */}
        {benchmarkResult && (
          <div className="space-y-6">
            {/* 비교 테이블 */}
            <div>
              <h4 className="mb-2 text-sm font-medium text-gray-700">
                메트릭 요약
              </h4>
              <table className="w-full text-sm">
                <thead>
                  <tr className="border-b">
                    <th className="px-3 py-2 text-left">메트릭</th>
                    <th className="px-3 py-2 text-right">값</th>
                  </tr>
                </thead>
                <tbody>
                  <tr className="border-b">
                    <td className="px-3 py-2">Precision</td>
                    <td className="px-3 py-2 text-right">
                      {benchmarkResult.precision.toFixed(4)}
                    </td>
                  </tr>
                  <tr className="border-b">
                    <td className="px-3 py-2">Recall</td>
                    <td className="px-3 py-2 text-right">
                      {benchmarkResult.recall.toFixed(4)}
                    </td>
                  </tr>
                  <tr className="border-b">
                    <td className="px-3 py-2">F1</td>
                    <td className="px-3 py-2 text-right">
                      {benchmarkResult.f1.toFixed(4)}
                    </td>
                  </tr>
                  <tr className="border-b">
                    <td className="px-3 py-2">Total</td>
                    <td className="px-3 py-2 text-right">
                      {benchmarkResult.total}
                    </td>
                  </tr>
                </tbody>
              </table>
            </div>

            {/* Confusion Matrix 차트 */}
            <div>
              <h4 className="mb-2 text-sm font-medium text-gray-700">
                Confusion Matrix
              </h4>
              <div className="flex items-center gap-4">
                <div className="h-64 w-full max-w-md">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={confusionData}>
                      <CartesianGrid strokeDasharray="3 3" />
                      <XAxis dataKey="name" />
                      <YAxis />
                      <RechartsTooltip />
                      <Bar dataKey="value">
                        {confusionData.map((_, index) => (
                          <Cell
                            key={`cell-${index}`}
                            fill={CONFUSION_COLORS[index % CONFUSION_COLORS.length]}
                          />
                        ))}
                      </Bar>
                    </BarChart>
                  </ResponsiveContainer>
                </div>
                {/* 수치 표시 */}
                <div className="grid grid-cols-2 gap-2 text-sm">
                  <div className="rounded bg-green-50 px-3 py-2 text-center">
                    <div className="text-xs text-gray-500">TP</div>
                    <div className="font-bold text-green-700">
                      {benchmarkResult.true_positive}
                    </div>
                  </div>
                  <div className="rounded bg-red-50 px-3 py-2 text-center">
                    <div className="text-xs text-gray-500">FP</div>
                    <div className="font-bold text-red-700">
                      {benchmarkResult.false_positive}
                    </div>
                  </div>
                  <div className="rounded bg-blue-50 px-3 py-2 text-center">
                    <div className="text-xs text-gray-500">TN</div>
                    <div className="font-bold text-blue-700">
                      {benchmarkResult.true_negative}
                    </div>
                  </div>
                  <div className="rounded bg-orange-50 px-3 py-2 text-center">
                    <div className="text-xs text-gray-500">FN</div>
                    <div className="font-bold text-orange-700">
                      {benchmarkResult.false_negative}
                    </div>
                  </div>
                </div>
              </div>
            </div>

            {/* 케이스별 비교 테이블 */}
            {benchmarkResult.predicted_labels.length > 0 && (
                <div>
                  <h4 className="mb-2 text-sm font-medium text-gray-700">
                    케이스별 비교
                  </h4>
                  <div className="max-h-80 overflow-auto rounded border">
                    <table className="w-full text-sm">
                      <thead className="sticky top-0 bg-gray-50">
                        <tr className="border-b">
                          <th className="px-3 py-2 text-left">질문</th>
                          <th className="px-3 py-2 text-center">
                            <TooltipProvider>
                              <Tooltip>
                                <TooltipTrigger className="inline-flex items-center gap-1">
                                  시스템 판정
                                  <Info className="h-3.5 w-3.5 text-gray-400" />
                                </TooltipTrigger>
                                <TooltipContent>
                                  RAGAS faithfulness + answer_relevancy 평균 0.5 이상이면 PASSED
                                </TooltipContent>
                              </Tooltip>
                            </TooltipProvider>
                          </th>
                          <th className="px-3 py-2 text-center">전문가 판정</th>
                          <th className="px-3 py-2 text-center">일치</th>
                        </tr>
                      </thead>
                      <tbody>
                        {benchmarkResult.predicted_labels.map((predicted, i) => {
                          const tc = testCases[i];
                          const gold = tc?.gold_label ?? "-";
                          const isMatch = predicted === gold;
                          return (
                            <tr key={tc?.id ?? i} className="border-b">
                              <td className="max-w-xs truncate px-3 py-2" title={tc?.question ?? ""}>
                                {tc ? tc.question.slice(0, 50) : `케이스 ${i + 1}`}
                              </td>
                              <td className="px-3 py-2 text-center">
                                <span
                                  className={`rounded px-2 py-0.5 text-xs font-medium ${
                                    predicted === "PASSED"
                                      ? "bg-green-100 text-green-700"
                                      : "bg-red-100 text-red-700"
                                  }`}
                                >
                                  {predicted}
                                </span>
                              </td>
                              <td className="px-3 py-2 text-center">
                                <span
                                  className={`rounded px-2 py-0.5 text-xs font-medium ${
                                    gold === "PASSED"
                                      ? "bg-green-100 text-green-700"
                                      : "bg-red-100 text-red-700"
                                  }`}
                                >
                                  {gold}
                                </span>
                              </td>
                              <td className="px-3 py-2 text-center">
                                <span
                                  className={`font-bold ${
                                    isMatch ? "text-green-600" : "text-red-600"
                                  }`}
                                >
                                  {isMatch ? "O" : "X"}
                                </span>
                              </td>
                            </tr>
                          );
                        })}
                      </tbody>
                    </table>
                  </div>
                </div>
              )}

            {/* 재실행 버튼 */}
            <Button
              onClick={() => benchmarkMutation.mutate()}
              disabled={testCases.length === 0 || benchmarkMutation.isPending}
              className="w-full"
              variant="outline"
            >
              {benchmarkMutation.isPending ? (
                <>
                  <LoadingSpinner size="sm" />
                  <span className="ml-2">벤치마크 실행 중...</span>
                </>
              ) : (
                "벤치마크 재실행"
              )}
            </Button>
          </div>
        )}
      </CardContent>
    </Card>
  );
}
