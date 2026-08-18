"use client";

import { create } from "zustand";
import type { ModuleSelection, OptimizationReportResponse } from "@/lib/types/m3";
import { ACTIVE_METRIC_KEYS, DEFAULT_OBJECTIVE_METRIC_KEYS } from "@/lib/constants/metricPresets";

interface M3Store {
  selectedExperimentId: string | null;
  selectedSuiteId: string | null;
  selectedEvaluationRunId: string | null;
  nodeSelections: Record<string, { modules: ModuleSelection[] }>;
  selectedMetrics: string[];
  objectiveMetrics: string[] | null;
  projectDir: string;
  qaDataPath: string;
  corpusDataPath: string;
  taskId: string | null;
  optimizationRunId: string | null;
  isOptimizing: boolean;
  /** FE-5.2에서 사용 — 사전 선언 */
  reportData: OptimizationReportResponse | null;
  /** FE-5.2에서 사용 — 사전 선언 */
  lastRunNodeSelections: Record<string, { modules: ModuleSelection[] }> | null;

  setReportData: (data: OptimizationReportResponse | null) => void;
  setSelectedExperimentId: (id: string | null) => void;
  setSelectedSuiteId: (id: string | null) => void;
  setSelectedEvaluationRunId: (id: string | null) => void;
  setNodeSelections: (selections: Record<string, { modules: ModuleSelection[] }>) => void;
  setSelectedMetrics: (metrics: string[]) => void;
  setObjectiveMetrics: (metrics: string[] | null) => void;
  setPaths: (projectDir: string, qaDataPath: string, corpusDataPath: string) => void;
  startOptimization: (taskId: string) => void;
  setOptimizationComplete: (runId: string) => void;
  stopOptimization: () => void;
  resetResults: () => void;
  resetAll: () => void;
}

/** M2 성능 평가와 동일한 메트릭을 써야 baseline 대비 개선율이 계산된다. */
const DEFAULT_METRICS = ACTIVE_METRIC_KEYS;

const initialState = {
  selectedExperimentId: null,
  selectedSuiteId: null,
  selectedEvaluationRunId: null,
  nodeSelections: {} as Record<string, { modules: ModuleSelection[] }>,
  selectedMetrics: [...DEFAULT_METRICS],
  objectiveMetrics: [...DEFAULT_OBJECTIVE_METRIC_KEYS],
  projectDir: "",
  qaDataPath: "",
  corpusDataPath: "",
  taskId: null,
  optimizationRunId: null,
  isOptimizing: false,
  reportData: null,
  lastRunNodeSelections: null,
};

export const useM3Store = create<M3Store>((set) => ({
  ...initialState,

  setReportData: (data: OptimizationReportResponse | null) =>
    set({ reportData: data }),

  setSelectedExperimentId: (id: string | null) =>
    set({
      selectedExperimentId: id,
      selectedSuiteId: null,
      selectedEvaluationRunId: null,
      optimizationRunId: null,
      reportData: null,
    }),

  setSelectedSuiteId: (id: string | null) =>
    set({
      selectedSuiteId: id,
      selectedEvaluationRunId: null,
    }),

  setSelectedEvaluationRunId: (id: string | null) =>
    set({ selectedEvaluationRunId: id }),

  setNodeSelections: (selections) =>
    set({ nodeSelections: selections }),

  setSelectedMetrics: (metrics) =>
    set({ selectedMetrics: metrics }),

  setObjectiveMetrics: (metrics) =>
    set({ objectiveMetrics: metrics }),

  setPaths: (projectDir, qaDataPath, corpusDataPath) =>
    set({ projectDir, qaDataPath, corpusDataPath }),

  startOptimization: (taskId: string) =>
    set((state) => ({
      taskId,
      isOptimizing: true,
      optimizationRunId: null,
      reportData: null,
      lastRunNodeSelections: { ...state.nodeSelections },
    })),

  setOptimizationComplete: (runId: string) =>
    set({
      optimizationRunId: runId,
      isOptimizing: false,
      // taskId를 유지하여 폴링 결과(pollData)가 남아있도록 함
    }),

  stopOptimization: () =>
    set({
      isOptimizing: false,
      // taskId를 유지하여 폴링 결과(pollData)가 남아있도록 함
    }),

  resetResults: () =>
    set({
      selectedExperimentId: null,
      selectedSuiteId: null,
      selectedEvaluationRunId: null,
      nodeSelections: {},
      selectedMetrics: [...DEFAULT_METRICS],
      objectiveMetrics: [...DEFAULT_OBJECTIVE_METRIC_KEYS],
      taskId: null,
      optimizationRunId: null,
      isOptimizing: false,
      reportData: null,
      lastRunNodeSelections: null,
      projectDir: "",
      qaDataPath: "",
      corpusDataPath: "",
    }),

  resetAll: () => set(initialState),
}));
