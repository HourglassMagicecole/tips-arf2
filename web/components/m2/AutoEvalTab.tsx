"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { useToast } from "@/lib/hooks/useToast";
import { useM1Store } from "@/lib/store/m1Store";
import { useM2Store } from "@/lib/store/m2Store";
import {
  completeEvaluationRun,
  runEvaluationAsync,
  getTaskStatus,
  getAvailableMetrics,
  saveExpertVerdicts,
} from "@/lib/api/m2";
import { LoadingSpinner } from "@/components/common/LoadingSpinner";
import { ProgressBar } from "@/components/common/ProgressBar";
import { ErrorAlert } from "@/components/common/ErrorAlert";
import type { MetricInfo, EvaluationSnapshot } from "@/lib/types/m2";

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
    setProgress(null);  // indeterminate 상태로 시작
    setRunStatus(null);
    setFailedCaseNumbers([]);
    setCurrentRunId(null);
    onRunCompletionChange?.({
      status: "pending",
      message: "자동 평가를 실행 중입니다. 완료 후 서버 반영을 진행합니다.",
    });

    let evaluationRunId: string | null = null;

    try {
      // 1. 비동기 평가 실행 (전문가 응답 재사용)
      const actualResponses = expertResults.map((r) => r.actual_response);
      const asyncResp = await runEvaluationAsync({
        experiment_id: selectedExperimentId,
        suite_id: selectedSuiteId,
        metric_names: selectedMetricKeys,
        agent_endpoint: agentEndpoint,
        actual_responses: actualResponses,
      });

      const taskId = asyncResp.task_id;
      evaluationRunId = asyncResp.evaluation_run_id;
      setCurrentRunId(evaluationRunId);

      // 2. 폴링
      const POLL_INTERVAL = 2000;
      const POLL_TIMEOUT = 5 * 60 * 1000;
      const startTime = Date.now();

      while (true) {
        if (cancelledRef.current) return;
        if (Date.now() - startTime > POLL_TIMEOUT) {
          throw new Error("평가 시간이 초과되었습니다.");
        }

        await new Promise((resolve) => setTimeout(resolve, POLL_INTERVAL));
        const status = await getTaskStatus(taskId);

        if (status.state === "PROGRESS" || status.state === "STARTED" || status.state === "PENDING") {
          const prog = status.progress as Record<string, unknown> | null;
          const step = String(prog?.step ?? status.state ?? "");
          const stepLabels: Record<string, string> = {
            initializing: "초기화 중...",
            loading_suite: "TestSuite 로딩 중...",
            calling_agent: "Agent 응답 수집 중...",
            evaluating: "메트릭 평가 중...",
            saving: "결과 저장 중...",
            PENDING: "작업 대기 중...",
            STARTED: "작업 시작...",
          };
          setRunStatus({ tone: "success", message: stepLabels[step] || `평가 진행 중... (${step})` });
          continue;
        }

        if (status.state === "SUCCESS") {
          const evalResult = (status.result as Record<string, unknown>)?.evaluation_result as Record<string, unknown> | undefined;
          if (!evalResult) {
            throw new Error("평가 결과를 받지 못했습니다.");
          }

          // 결과 변환
          const metricScores = (evalResult.metric_scores ?? {}) as Record<string, number | null>;
          const totalCases = (evalResult.total_cases ?? expertResults.length) as number;
          const systemTimeMs = (evalResult.system_time_ms ?? 0) as number;
          const agentTimeMs = (evalResult.agent_time_ms ?? 0) as number;
          const llmTimeMs = (evalResult.llm_time_ms ?? 0) as number;
          const caseResults = (evalResult.results ?? []) as Array<Record<string, unknown>>;

          const snapshot: EvaluationSnapshot = {
            evaluation_run_id: evaluationRunId ?? undefined,
            total_cases: totalCases,
            system_time_ms: systemTimeMs,
            agent_time_ms: agentTimeMs,
            llm_time_ms: llmTimeMs,
            metric_scores: metricScores,
            results: caseResults.map((r) => ({
              testcase_id: String(r.testcase_id ?? ""),
              query: r.query ? String(r.query) : undefined,
              actual_output: String(r.actual_output ?? r.actual_response ?? ""),
              expected_output: r.expected_output ? String(r.expected_output) : r.expected_response ? String(r.expected_response) : undefined,
              metrics: (r.metrics ?? {}) as Record<string, number | null>,
              pass_status: Boolean(r.pass_status),
              llm_time_ms: Number(r.llm_time_ms ?? 0),
            })),
          };

          setEvaluationSnapshot(snapshot, evaluationRunId ?? undefined);
          setFailedCaseNumbers([]);

          // 전문가 판정을 S3에 저장 (best-effort)
          if (evaluationRunId && expertResults && expertResults.length > 0) {
            try {
              await saveExpertVerdicts(evaluationRunId, expertResults);
            } catch {
              // 전문가 판정 저장 실패는 무시 (평가 결과 자체는 이미 저장됨)
            }
          }

          const message = "자동 평가가 완료되었습니다.";
          setRunStatus({ tone: "success", message });
          toast.success(message);

          onRunCompletionChange?.({
            status: "completed",
            message: "평가 완료 상태가 서버에 반영되었습니다. 이제 M3로 전달할 수 있습니다.",
          });
          break;
        }

        if (status.state === "FAILURE") {
          const errorMsg = (status.error as Record<string, unknown>)?.message ?? "평가 실행 실패";
          throw new Error(String(errorMsg));
        }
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

      {isRunning && (
        <div className="flex items-center gap-2 text-sm text-blue-600">
          <LoadingSpinner size="sm" />
          <span>{runStatus?.message || "자동 평가 실행 중..."}</span>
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
