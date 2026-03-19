"use client";

import { create } from "zustand";
import type { EvaluationSnapshot, ExpertResult, TaskProgress } from "@/lib/types/m2";
import type { TransferResultsResponse } from "@/lib/types/transfer";

interface M2Store {
  selectedSuiteId: string | null;
  selectedMetricKeys: string[];
  currentTaskId: string | null;
  currentRunId: string | null;
  isEvaluationRunning: boolean;
  progress: TaskProgress | null;
  evaluationSnapshot: EvaluationSnapshot | null;
  transferResult: TransferResultsResponse | null;
  expertResults: ExpertResult[] | null;
  expertCollectionStatus: "idle" | "collecting" | "done";

  setSelectedSuiteId: (suiteId: string | null) => void;
  setSelectedMetricKeys: (metricKeys: string[]) => void;
  setCurrentRunId: (runId: string | null) => void;
  startEvaluation: (taskId: string, runId: string) => void;
  setProgress: (progress: TaskProgress | null) => void;
  setEvaluationSnapshot: (snapshot: EvaluationSnapshot, runId?: string) => void;
  stopEvaluation: () => void;
  setTransferResult: (result: TransferResultsResponse | null) => void;
  setExpertResults: (results: ExpertResult[] | null) => void;
  setExpertCollectionStatus: (status: "idle" | "collecting" | "done") => void;
  updateExpertVerdict: (index: number, verdict: "pass" | "fail") => void;
  resetForSuiteChange: () => void;
  resetAll: () => void;
}

const initialState = {
  selectedSuiteId: null,
  selectedMetricKeys: [],
  currentTaskId: null,
  currentRunId: null,
  isEvaluationRunning: false,
  progress: null,
  evaluationSnapshot: null,
  transferResult: null,
  expertResults: null,
  expertCollectionStatus: "idle" as const,
};

export const useM2Store = create<M2Store>((set) => ({
  ...initialState,

  setSelectedSuiteId: (suiteId: string | null) =>
    set((state) =>
      state.selectedSuiteId === suiteId
        ? state
        : {
            ...state,
            selectedSuiteId: suiteId,
            selectedMetricKeys: [],
            currentTaskId: null,
            currentRunId: null,
            isEvaluationRunning: false,
            progress: null,
            evaluationSnapshot: null,
            transferResult: null,
            expertResults: null,
            expertCollectionStatus: "idle",
          }
    ),

  setSelectedMetricKeys: (metricKeys: string[]) =>
    set({ selectedMetricKeys: metricKeys }),

  setCurrentRunId: (runId: string | null) =>
    set({ currentRunId: runId }),

  startEvaluation: (taskId: string, runId: string) =>
    set({
      currentTaskId: taskId,
      currentRunId: runId,
      isEvaluationRunning: true,
      progress: null,
      evaluationSnapshot: null,
      transferResult: null,
    }),

  setProgress: (progress: TaskProgress | null) => set({ progress }),

  setEvaluationSnapshot: (snapshot: EvaluationSnapshot, runId?: string) =>
    set({
      evaluationSnapshot: snapshot,
      currentRunId: runId ?? (snapshot.evaluation_run_id as string | undefined) ?? null,
      isEvaluationRunning: false,
      currentTaskId: null,
      progress: null,
    }),

  stopEvaluation: () =>
    set({
      isEvaluationRunning: false,
      currentTaskId: null,
      progress: null,
    }),

  setTransferResult: (result: TransferResultsResponse | null) =>
    set({ transferResult: result }),

  setExpertResults: (results: ExpertResult[] | null) =>
    set({ expertResults: results }),

  setExpertCollectionStatus: (status: "idle" | "collecting" | "done") =>
    set({ expertCollectionStatus: status }),

  updateExpertVerdict: (index: number, verdict: "pass" | "fail") =>
    set((state) => {
      if (!state.expertResults) return state;
      const updated = [...state.expertResults];
      updated[index] = { ...updated[index], verdict };
      return { expertResults: updated };
    }),

  resetForSuiteChange: () =>
    set((state) => ({
      ...state,
      selectedMetricKeys: [],
      currentTaskId: null,
      currentRunId: null,
      isEvaluationRunning: false,
      progress: null,
      evaluationSnapshot: null,
      transferResult: null,
      expertResults: null,
      expertCollectionStatus: "idle",
    })),

  resetAll: () => set(initialState),
}));
