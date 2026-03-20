"use client";

import React, { useCallback, useEffect, useRef, useState } from "react";
import { useToast } from "@/lib/hooks/useToast";
import { createPipelineConfig, startOptimization } from "@/lib/api/m3";
import { useOptimizationPoller } from "@/lib/hooks/useOptimizationPoller";
import { useM3Store } from "@/lib/store/m3Store";
import { ProgressBar } from "@/components/common/ProgressBar";
import { LoadingSpinner } from "@/components/common/LoadingSpinner";
import { TrialProgressChart } from "./TrialProgressChart";
import type { ModuleSelection } from "@/lib/types/m3";
import {
  serializeNodeSelections,
  getPipelineContractWarning,
  getPipelineAutoAdjustInfo,
} from "@/lib/utils/m3ConfigUtils";

// ---------- Step Labels ----------

const STEP_LABELS: Record<string, string> = {
  initializing: "초기화 중",
  deps_ready: "의존성 준비 완료",
  running: "실행 준비 중",
  autorag_running: "AutoRAG 실행 중",
  running_combination: "AutoRAG 조합 실행 중",
  ragas_evaluating: "Trial 평가 중",
  merging_results: "조합 결과 병합 중",
  optimizing: "최적화 분석 중",
  saving: "결과 저장 중",
  finalizing: "최종 처리 중",
};

// ---------- Props ----------

export interface OptimizationRunnerProps {
  nodeSelections: Record<string, { modules: ModuleSelection[] }>;
  selectedMetrics: string[];
  objectiveMetrics: string[] | null;
  evaluationRunId: string | null;
  experimentId: string | null;
  projectDir: string;
  qaDataPath: string;
  corpusDataPath: string;
}

// ---------- Component ----------

export function OptimizationRunner({
  nodeSelections,
  selectedMetrics,
  objectiveMetrics,
  evaluationRunId,
  experimentId,
  projectDir,
  qaDataPath,
  corpusDataPath,
}: OptimizationRunnerProps) {
  const { taskId, isOptimizing, startOptimization: storeStart, setOptimizationComplete, stopOptimization } =
    useM3Store();
  const toast = useToast();

  const [validationErrors, setValidationErrors] = useState<string[]>([]);
  const [apiError, setApiError] = useState<string | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const completedRef = useRef(false);

  // 폴링
  const { data: pollData } = useOptimizationPoller(taskId);

  // 경고/안내
  const contractWarning = getPipelineContractWarning(nodeSelections);
  const autoAdjustInfo = getPipelineAutoAdjustInfo(nodeSelections);

  // SUCCESS/FAILURE 처리
  useEffect(() => {
    if (!pollData) return;

    if (pollData.state === "SUCCESS" && !completedRef.current) {
      completedRef.current = true;
      const runId =
        (pollData.result as Record<string, unknown> | null)?.optimization_run_id as string | undefined;
      if (runId) {
        setOptimizationComplete(runId);
      } else {
        stopOptimization();
      }
      toast.success("최적화 완료");
    }

    if (pollData.state === "FAILURE" && !completedRef.current) {
      completedRef.current = true;
      stopOptimization();
      const errorMsg =
        (pollData.error as Record<string, unknown> | null)?.message as string | undefined;
      toast.error(errorMsg ?? "최적화 실패");
    }
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [pollData, setOptimizationComplete, stopOptimization]);

  // 입력 검증
  const validate = useCallback((): string[] => {
    const errors: string[] = [];

    // 최소 1개 노드에 모듈 선택
    const nodesWithModules = Object.values(nodeSelections).filter(
      (n) => n.modules.length > 0
    );
    if (nodesWithModules.length === 0) {
      errors.push("최소 1개 노드에 모듈을 선택해야 합니다.");
    }

    // retrieval 필수
    const retrievalModules = nodeSelections.retrieval?.modules ?? [];
    if (retrievalModules.length === 0) {
      errors.push("retrieval 노드에 최소 1개 모듈을 선택해야 합니다.");
    }

    // 평가 메트릭 필수
    if (selectedMetrics.length === 0) {
      errors.push("평가 메트릭을 최소 1개 선택해야 합니다.");
    }

    // M2 baseline 필수
    if (!evaluationRunId) {
      errors.push("비교 기준이 필요합니다. 위에서 평가 항목을 지정하세요.");
    }

    // experimentId 필수
    if (!experimentId) {
      errors.push("실험을 선택해야 합니다.");
    }

    // 필수 경로
    if (!projectDir || !qaDataPath || !corpusDataPath) {
      errors.push("필수 경로 3개(Project Directory, QA Data Path, Corpus Data Path)를 모두 입력해야 합니다.");
    }

    return errors;
  }, [nodeSelections, selectedMetrics, evaluationRunId, projectDir, qaDataPath, corpusDataPath]);

  // 최적화 시작
  const handleStart = useCallback(async () => {
    const errors = validate();
    if (errors.length > 0) {
      setValidationErrors(errors);
      return;
    }
    setValidationErrors([]);
    setApiError(null);
    setIsSubmitting(true);
    completedRef.current = false;

    try {
      // 1. 파이프라인 구성 생성
      const serializedNodes = serializeNodeSelections(nodeSelections);
      const configReq = {
        nodes: serializedNodes,
        metrics: selectedMetrics,
        project_dir: projectDir,
        qa_data_path: qaDataPath,
        corpus_data_path: corpusDataPath,
      };

      await createPipelineConfig(configReq);

      // 2. 최적화 시작
      const startReq = {
        config: configReq,
        evaluation_run_id: evaluationRunId,
        experiment_id: experimentId ?? "",
        objective_metrics: objectiveMetrics,
      };

      const startRes = await startOptimization(startReq);
      storeStart(startRes.task_id);
    } catch (err) {
      const msg = err instanceof Error ? err.message : "최적화 시작 실패";
      setApiError(msg);
      toast.error(msg);
    } finally {
      setIsSubmitting(false);
    }
  }, [
    validate,
    nodeSelections,
    selectedMetrics,
    projectDir,
    qaDataPath,
    corpusDataPath,
    evaluationRunId,
    experimentId,
    objectiveMetrics,
    storeStart,
    toast,
  ]);

  // 진행 상태 UI
  const renderProgress = () => {
    if (!pollData || !isOptimizing) return null;

    const { state, step, current_trial, total_trials, trial_metrics, ragas_current_trial, ragas_total_trials } =
      pollData;

    if (state === "PENDING" || state === "STARTED") {
      return (
        <div className="mt-4 flex items-center gap-2">
          <LoadingSpinner size="sm" />
          <span className="text-sm text-gray-600">준비 중...</span>
        </div>
      );
    }

    if (state === "PROGRESS") {
      const stepLabel = step ? STEP_LABELS[step] ?? step : "";
      const progress =
        total_trials && total_trials > 0
          ? Math.round(((current_trial ?? 0) / total_trials) * 100)
          : 0;

      return (
        <div className="mt-4 space-y-3">
          <div className="flex items-center gap-2">
            <LoadingSpinner size="sm" />
            <span className="text-sm font-medium">{stepLabel}</span>
            {current_trial != null && total_trials != null && (
              <span className="text-xs text-gray-500">
                ({current_trial}/{total_trials})
              </span>
            )}
          </div>

          <ProgressBar value={progress} />

          {/* RAGAS 세부 진행률 */}
          {step === "ragas_evaluating" &&
            ragas_current_trial != null &&
            ragas_total_trials != null && (
              <div className="text-xs text-gray-500 ml-2">
                Trial 평가: {ragas_current_trial}/{ragas_total_trials}
              </div>
            )}

          {/* Trial 메트릭 차트 */}
          {trial_metrics && trial_metrics.length > 0 && (
            <TrialProgressChart trialMetrics={trial_metrics} />
          )}
        </div>
      );
    }

    return null;
  };

  return (
    <div className="space-y-3">
      {/* 경고/안내 */}
      {contractWarning && (
        <div className="rounded border border-orange-300 bg-orange-50 px-3 py-2 text-sm text-orange-700">
          {contractWarning}
        </div>
      )}
      {autoAdjustInfo && (
        <div className="rounded border border-blue-300 bg-blue-50 px-3 py-2 text-sm text-blue-700">
          {autoAdjustInfo}
        </div>
      )}

      {/* API 에러 */}
      {apiError && (
        <div role="alert" className="rounded border border-red-300 bg-red-50 px-3 py-2 text-sm text-red-700">
          {apiError}
        </div>
      )}

      {/* 검증 에러 */}
      {validationErrors.length > 0 && (
        <div role="alert" className="rounded border border-red-300 bg-red-50 px-3 py-2 text-sm text-red-700">
          <ul className="list-disc ml-4">
            {validationErrors.map((err, i) => (
              <li key={i}>{err}</li>
            ))}
          </ul>
        </div>
      )}

      {/* 시작 버튼 */}
      <button
        type="button"
        role="button"
        aria-label="최적화 시작"
        disabled={isOptimizing || isSubmitting}
        onClick={handleStart}
        className="rounded bg-blue-600 px-4 py-2 text-sm font-medium text-white hover:bg-blue-700 disabled:opacity-50 disabled:cursor-not-allowed"
      >
        {isSubmitting ? "시작 중..." : isOptimizing ? "최적화 실행 중..." : "최적화 시작"}
      </button>

      {/* 성공 메시지 */}
      {pollData?.state === "SUCCESS" && (
        <div className="text-sm text-green-600 font-medium">
          최적화 완료
        </div>
      )}

      {/* 실패 메시지 */}
      {pollData?.state === "FAILURE" && (
        <div role="alert" className="text-sm text-red-600 font-medium">
          최적화 실패: {(pollData.error as Record<string, unknown> | null)?.message as string ?? "알 수 없는 에러"}
        </div>
      )}

      {/* 진행 상태 */}
      {renderProgress()}
    </div>
  );
}
