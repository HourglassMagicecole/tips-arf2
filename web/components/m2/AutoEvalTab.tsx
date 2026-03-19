"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { useToast } from "@/lib/hooks/useToast";
import { useM1Store } from "@/lib/store/m1Store";
import { useM2Store } from "@/lib/store/m2Store";
import {
  completeEvaluationRun,
  createEvaluationRun,
  evaluateSingleCase,
  getAvailableMetrics,
} from "@/lib/api/m2";
import { LoadingSpinner } from "@/components/common/LoadingSpinner";
import { ProgressBar } from "@/components/common/ProgressBar";
import { ErrorAlert } from "@/components/common/ErrorAlert";
import type { MetricInfo, EvaluationSnapshot, SingleCaseEvaluationResponse } from "@/lib/types/m2";

const HIDDEN_METRIC_KEYS = new Set(["security_redteam", "context_f1", "ndcg"]);

type RunCompletionState = {
  status: "idle" | "pending" | "completed" | "failed";
  message: string | null;
};

type AutoEvalTabProps = {
  agentEndpoint?: string;
  onRunCompletionChange?: (state: RunCompletionState) => void;
};

export function AutoEvalTab({
  agentEndpoint = "http://test-agent:8100/chat",
  onRunCompletionChange,
}: AutoEvalTabProps) {
  const toast = useToast();
  const selectedExperimentId = useM1Store((s) => s.selectedExperimentId);

  const selectedSuiteId = useM2Store((s) => s.selectedSuiteId);
  const selectedMetricKeys = useM2Store((s) => s.selectedMetricKeys);
  const setSelectedMetricKeys = useM2Store((s) => s.setSelectedMetricKeys);
  const setCurrentRunId = useM2Store((s) => s.setCurrentRunId);
  const setEvaluationSnapshot = useM2Store((s) => s.setEvaluationSnapshot);
  const expertResults = useM2Store((s) => s.expertResults);

  const [isRunning, setIsRunning] = useState(false);
  const [progress, setProgress] = useState<{ completed: number; total: number } | null>(null);
  const [runStatus, setRunStatus] = useState<
    | {
        tone: "success" | "partial" | "error";
        message: string;
      }
    | null
  >(null);
  const [failedCaseNumbers, setFailedCaseNumbers] = useState<number[]>([]);
  const cancelledRef = useRef(false);
  const userTouchedMetrics = useRef(false);

  const {
    data: metrics,
    isLoading,
    error,
    refetch,
  } = useQuery({
    queryKey: ["m2", "metrics"],
    queryFn: () => getAvailableMetrics(),
  });

  const groupedMetrics = useMemo(() => {
    const retrieval: MetricInfo[] = [];
    const generation: MetricInfo[] = [];
    (metrics ?? []).forEach((metric) => {
      if (HIDDEN_METRIC_KEYS.has(metric.name)) return;
      if (metric.category === "retrieval") retrieval.push(metric);
      if (metric.category === "generation") generation.push(metric);
    });
    return { retrieval, generation };
  }, [metrics]);

  // suite 변경 시 userTouchedMetrics 리셋 (기본 체크 다시 적용)
  // 주의: 이 effect가 기본 체크 effect보다 먼저 선언되어야 같은 렌더 사이클에서 올바른 순서로 실행됨
  useEffect(() => {
    userTouchedMetrics.current = false;
  }, [selectedSuiteId]);

  // 메트릭 로드 시 또는 suite 변경 시 visible 메트릭 전부 선택 (사용자가 아직 수동 조작 안 한 경우)
  useEffect(() => {
    if (!metrics || metrics.length === 0) return;
    if (userTouchedMetrics.current) return;
    if (selectedMetricKeys.length > 0) return;
    const visibleKeys = metrics
      .filter((m) => !HIDDEN_METRIC_KEYS.has(m.name))
      .map((m) => m.name);
    if (visibleKeys.length > 0) {
      setSelectedMetricKeys(visibleKeys);
    }
  }, [metrics, selectedMetricKeys.length, setSelectedMetricKeys]);

  const toggleMetric = (metricName: string) => {
    userTouchedMetrics.current = true;
    if (selectedMetricKeys.includes(metricName)) {
      setSelectedMetricKeys(selectedMetricKeys.filter((m) => m !== metricName));
      return;
    }
    setSelectedMetricKeys([...selectedMetricKeys, metricName]);
  };

  const runAutoEvaluation = useCallback(async () => {
    if (!selectedSuiteId || !selectedExperimentId || selectedMetricKeys.length === 0) return;

    if (!expertResults || expertResults.length === 0) {
      toast.error("전문가 평가를 먼저 실행해주세요");
      return;
    }

    cancelledRef.current = false;
    setIsRunning(true);
    setProgress({ completed: 0, total: expertResults.length });
    setRunStatus(null);
    setFailedCaseNumbers([]);
    setCurrentRunId(null);
    onRunCompletionChange?.({
      status: "pending",
      message: "자동 평가를 실행 중입니다. 완료 후 서버 반영을 진행합니다.",
    });

    let evaluationRunId: string | null = null;
    const results: SingleCaseEvaluationResponse[] = [];
    const failedCaseNumbersLocal: number[] = [];
    const evalStartTime = performance.now();

    const buildFallbackResult = (
      expert: (typeof expertResults)[number],
      caseIndex: number
    ): SingleCaseEvaluationResponse => ({
      case_index: caseIndex,
      testcase_id: expert.testcase_id,
      query: expert.query,
      actual_response: expert.actual_response,
      expected_response: expert.expected_response,
      metrics: selectedMetricKeys.reduce<Record<string, number | null>>((acc, key) => {
        acc[key] = null;
        return acc;
      }, {}),
      pass_status: false,
      system_time_ms: 0,
      agent_time_ms: 0,
      llm_time_ms: 0,
    });

    try {
      const evaluationRun = await createEvaluationRun({
        experiment_id: selectedExperimentId,
        suite_id: selectedSuiteId,
        agent_endpoint: agentEndpoint,
      });
      evaluationRunId = evaluationRun.id;
      setCurrentRunId(evaluationRunId);

      let completedCount = 0;

      // 안정성 우선: 백엔드 내부 RAGAS 병렬성과 겹치지 않도록 케이스를 순차 실행한다.
      for (let index = 0; index < expertResults.length; index += 1) {
        if (cancelledRef.current) break;

        const expert = expertResults[index];

        try {
          const result = await evaluateSingleCase({
            suite_id: selectedSuiteId,
            case_index: index,
            metric_names: selectedMetricKeys,
            agent_url: agentEndpoint,
            actual_response: expert.actual_response,
          });
          results.push(result);
        } catch (err) {
          const caseNumber = index + 1;
          failedCaseNumbersLocal.push(caseNumber);
          results.push(buildFallbackResult(expert, index));
          const errorMessage = err instanceof Error ? err.message : "알 수 없는 오류";
          toast.info(`${caseNumber}번 케이스 평가에 실패했습니다. 결과는 보존했습니다. (${errorMessage})`);
        }

        completedCount += 1;
        setProgress({ completed: completedCount, total: expertResults.length });
      }

      if (cancelledRef.current) return;

      // 결과 집계 → EvaluationSnapshot 변환
      const metricKeys = new Set<string>();
      for (const r of results) {
        for (const key of Object.keys(r.metrics)) {
          metricKeys.add(key);
        }
      }

      const metricScores: Record<string, number | null> = {};
      for (const key of metricKeys) {
        const values = results
          .map((r) => r.metrics[key])
          .filter((v): v is number => v !== null && v !== undefined);
        metricScores[key] = values.length > 0 ? values.reduce((a, b) => a + b, 0) / values.length : null;
      }

      const evalElapsedMs = performance.now() - evalStartTime;

      const snapshot: EvaluationSnapshot = {
        evaluation_run_id: evaluationRunId ?? undefined,
        total_cases: results.length,
        system_time_ms: results.reduce((sum, r) => sum + r.system_time_ms, 0),
        agent_time_ms: 0,
        llm_time_ms: evalElapsedMs,
        metric_scores: metricScores,
        results: results.map((r) => ({
          testcase_id: r.testcase_id,
          actual_output: r.actual_response,
          expected_output: r.expected_response ?? undefined,
          metrics: r.metrics,
          pass_status: r.pass_status,
          llm_time_ms: r.llm_time_ms,
        })),
      };

      setEvaluationSnapshot(snapshot, evaluationRunId ?? undefined);
      setFailedCaseNumbers(failedCaseNumbersLocal);
      if (failedCaseNumbersLocal.length > 0) {
        const failedLabel = failedCaseNumbersLocal.map((n) => `${n}번`).join(", ");
        const message = `자동 평가가 완료되었습니다. 실패한 케이스: ${failedLabel}`;
        setRunStatus({ tone: "partial", message });
        toast.info(message);
      } else {
        const message = "자동 평가가 완료되었습니다.";
        setRunStatus({ tone: "success", message });
        toast.success(message);
      }

      if (!evaluationRunId) {
        throw new Error("평가 실행 ID를 생성하지 못했습니다.");
      }

      onRunCompletionChange?.({
        status: "pending",
        message: "자동 평가 결과를 서버에 반영하는 중입니다. 완료 전에는 M3로 전달할 수 없습니다.",
      });

      try {
        await completeEvaluationRun(evaluationRunId, {
          aggregate_metrics: metricScores,
          total_cases: results.length,
          passed_cases: results.filter((r) => r.pass_status).length,
        });
        onRunCompletionChange?.({
          status: "completed",
          message: "평가 완료 상태가 서버에 반영되었습니다. 이제 M3로 전달할 수 있습니다.",
        });
      } catch (completeErr) {
        const completeMessage =
          completeErr instanceof Error
            ? completeErr.message
            : "평가 완료 상태를 서버에 반영하지 못했습니다.";
        onRunCompletionChange?.({
          status: "failed",
          message: `평가 결과는 화면에 표시되지만 전달용 완료 상태 저장에 실패했습니다. ${completeMessage}`,
        });
        toast.error("평가 결과는 확인할 수 있지만, 완료 상태 저장 실패로 M3로 전달할 수 없습니다.");
      }
    } catch (err) {
      const message = err instanceof Error ? err.message : "자동 평가 실행에 실패했습니다.";
      setRunStatus({ tone: "error", message });
      toast.error(message);
      onRunCompletionChange?.({
        status: "failed",
        message: `자동 평가 실행 실패: ${message}`,
      });
    } finally {
      setIsRunning(false);
      setProgress(null);
    }
  }, [
    selectedSuiteId,
    selectedExperimentId,
    selectedMetricKeys,
      expertResults,
      agentEndpoint,
      setCurrentRunId,
      setEvaluationSnapshot,
      onRunCompletionChange,
      toast,
    ]);

  const canRun =
    !!selectedExperimentId &&
    !!selectedSuiteId &&
    selectedMetricKeys.length > 0 &&
    !isRunning;

  const completed = progress?.completed ?? 0;
  const total = progress?.total ?? 0;
  const progressPercent = total > 0 ? Math.round((completed / total) * 100) : 0;

  return (
    <section className="space-y-4 rounded-lg border border-gray-200 p-4">
      <h2 className="text-lg font-semibold">자동 평가</h2>

      <div className="grid gap-4 md:grid-cols-2">
        <div className="space-y-2">
          <h3 className="font-medium">Retrieval</h3>
          {isLoading && <LoadingSpinner size="sm" label="메트릭 로딩 중..." />}
          {!isLoading &&
            groupedMetrics.retrieval.map((metric) => (
              <label key={metric.name} className="flex items-start gap-2 text-sm">
                <input
                  type="checkbox"
                  className="mt-1"
                  aria-label={metric.display_name ?? metric.name}
                  checked={selectedMetricKeys.includes(metric.name)}
                  onChange={() => toggleMetric(metric.name)}
                />
                <span>
                  <span>{metric.display_name ?? metric.name}</span>
                  {metric.description ? (
                    <span className="block text-xs text-gray-500">{metric.description}</span>
                  ) : null}
                </span>
              </label>
            ))}
        </div>

        <div className="space-y-2">
          <h3 className="font-medium">Generation</h3>
          {!isLoading &&
            groupedMetrics.generation.map((metric) => (
              <label key={metric.name} className="flex items-start gap-2 text-sm">
                <input
                  type="checkbox"
                  className="mt-1"
                  aria-label={metric.display_name ?? metric.name}
                  checked={selectedMetricKeys.includes(metric.name)}
                  onChange={() => toggleMetric(metric.name)}
                />
                <span>
                  <span>{metric.display_name ?? metric.name}</span>
                  {metric.description ? (
                    <span className="block text-xs text-gray-500">{metric.description}</span>
                  ) : null}
                </span>
              </label>
            ))}
        </div>
      </div>

      {error ? (
        <ErrorAlert
          message={error instanceof Error ? error.message : "메트릭 조회 실패"}
          onRetry={() => refetch()}
        />
      ) : null}

      <button
        type="button"
        className="rounded-md bg-blue-600 px-4 py-2 text-sm font-medium text-white disabled:cursor-not-allowed disabled:bg-gray-400"
        onClick={() => void runAutoEvaluation()}
        disabled={!canRun}
      >
        {isRunning ? "자동 평가 실행 중..." : "자동 평가 실행"}
      </button>

      {isRunning && progress && (
        <div className="space-y-1">
          <div className="text-sm text-gray-600">
            자동 평가 진행 중... ({completed}/{total})
          </div>
          <ProgressBar value={progressPercent} />
        </div>
      )}

      {runStatus ? (
        <div
          className={`rounded-md border px-3 py-2 text-sm ${
            runStatus.tone === "success"
              ? "border-green-200 bg-green-50 text-green-800"
              : runStatus.tone === "partial"
                ? "border-amber-200 bg-amber-50 text-amber-800"
                : "border-red-200 bg-red-50 text-red-800"
          }`}
        >
          {runStatus.message}
          {failedCaseNumbers.length > 0 ? (
            <div className="mt-1 text-xs">
              실패한 케이스는 응답을 보존한 채 평가 실패로 표시했습니다.
            </div>
          ) : null}
        </div>
      ) : null}
    </section>
  );
}
