/**
 * m2PerfStore -- M2 성능 평가 Zustand store (Story 9.2)
 */
"use client";

import { create } from "zustand";
import type { Measurement } from "@/lib/types/scoring";
import type { TestSuite, ExpertResult, EvaluationSnapshot } from "@/lib/types/m2";

export interface M2RoundRecord {
  round: number;
  suite: TestSuite;
  speedMs: number;
  f1: number;
  loss: number;
  f1Detail: { tp: number; fp: number; fn: number; tn: number; precision: number; recall: number };
  expertResults: ExpertResult[];
  autoResults: Array<{ testcase_id: string; pass_status: boolean; metrics?: Record<string, number | null> }>;
}

interface M2PerfStore {
  experimentId: string | null;
  perfSuites: TestSuite[];
  selectedMetricKeys: string[];
  currentRound: number;
  roundExpertResults: ExpertResult[] | null;
  roundAutoSnapshot: EvaluationSnapshot | null;
  expertCollectionStatus: "idle" | "collecting" | "done";
  autoEvalStatus: "idle" | "running" | "done";
  autoEvalTaskId: string | null;
  autoEvalRunId: string | null;
  isRunning: boolean;
  runTimestamp: number | null;
  measurements: { speed: Measurement[]; accuracy: Measurement[]; loss: Measurement[] };
  roundHistory: M2RoundRecord[];
  errors: number;

  setPerfSuites: (suites: TestSuite[]) => void;
  setSelectedMetricKeys: (keys: string[]) => void;
  startMeasurement: () => void;
  setExpertResults: (results: ExpertResult[]) => void;
  setExpertCollectionStatus: (status: "idle" | "collecting" | "done") => void;
  updateExpertVerdict: (index: number, verdict: "pass" | "fail") => void;
  startAutoEval: (taskId: string, runId: string) => void;
  setAutoSnapshot: (snapshot: EvaluationSnapshot) => void;
  recordRound: (speedMs: number, f1: number, loss: number, f1Detail?: { tp: number; fp: number; fn: number; tn: number; precision: number; recall: number }) => void;
  retryRound: () => void;
  nextRound: () => void;
  reset: () => void;
}

export const useM2PerfStore = create<M2PerfStore>((set, get) => ({
  experimentId: null,
  perfSuites: [],
  selectedMetricKeys: [],
  currentRound: 0,
  roundExpertResults: null,
  roundAutoSnapshot: null,
  expertCollectionStatus: "idle",
  autoEvalStatus: "idle",
  autoEvalTaskId: null,
  autoEvalRunId: null,
  isRunning: false,
  runTimestamp: null,
  measurements: { speed: [], accuracy: [], loss: [] },
  roundHistory: [],
  errors: 0,

  setPerfSuites: (suites) => set({ perfSuites: suites }),
  setSelectedMetricKeys: (keys) => set({ selectedMetricKeys: keys }),

  startMeasurement: () =>
    set({
      currentRound: 1,
      roundExpertResults: null,
      roundAutoSnapshot: null,
      expertCollectionStatus: "idle",
      autoEvalStatus: "idle",
      autoEvalTaskId: null,
      autoEvalRunId: null,
      isRunning: true,
      runTimestamp: Date.now(),
      measurements: { speed: [], accuracy: [], loss: [] },
      roundHistory: [],
      errors: 0,
    }),

  setExpertResults: (results) =>
    set({ roundExpertResults: results, expertCollectionStatus: "done" }),

  setExpertCollectionStatus: (status) => set({ expertCollectionStatus: status }),

  updateExpertVerdict: (index, verdict) =>
    set((state) => {
      if (!state.roundExpertResults) return state;
      const updated = [...state.roundExpertResults];
      updated[index] = { ...updated[index], verdict };
      return { roundExpertResults: updated };
    }),

  startAutoEval: (taskId, runId) =>
    set({ autoEvalTaskId: taskId, autoEvalRunId: runId, autoEvalStatus: "running" }),

  setAutoSnapshot: (snapshot) =>
    set({ roundAutoSnapshot: snapshot, autoEvalStatus: "done" }),

  recordRound: (speedMs, f1, loss, f1Detail) => {
    const state = get();
    const currentSuite = state.perfSuites[state.currentRound - 1] ?? null;
    const expertResults = state.roundExpertResults ?? [];
    const autoResults = state.roundAutoSnapshot?.results?.map((r) => ({
      testcase_id: String(r.testcase_id),
      pass_status: Boolean(r.pass_status),
      metrics: (r.metrics as Record<string, number | null> | undefined) ?? {},
    })) ?? [];

    set({
      measurements: {
        speed: [...state.measurements.speed.filter((m) => m.round !== state.currentRound), { round: state.currentRound, value: speedMs }],
        accuracy: [...state.measurements.accuracy.filter((m) => m.round !== state.currentRound), { round: state.currentRound, value: f1 }],
        loss: [...state.measurements.loss.filter((m) => m.round !== state.currentRound), { round: state.currentRound, value: loss }],
      },
      roundHistory: [
        ...state.roundHistory.filter((r) => r.round !== state.currentRound),
        {
          round: state.currentRound,
          suite: currentSuite as TestSuite,
          speedMs,
          f1,
          loss,
          f1Detail: f1Detail ?? { tp: 0, fp: 0, fn: 0, tn: 0, precision: 0, recall: 0 },
          expertResults,
          autoResults,
        },
      ],
    });
  },

  retryRound: () =>
    set((state) => ({
      roundExpertResults: null,
      roundAutoSnapshot: null,
      expertCollectionStatus: "idle",
      autoEvalStatus: "idle",
      autoEvalTaskId: null,
      autoEvalRunId: null,
      roundHistory: state.roundHistory.filter((r) => r.round !== state.currentRound),
      measurements: {
        speed: state.measurements.speed.filter((m) => m.round !== state.currentRound),
        accuracy: state.measurements.accuracy.filter((m) => m.round !== state.currentRound),
        loss: state.measurements.loss.filter((m) => m.round !== state.currentRound),
      },
    })),

  nextRound: () =>
    set((state) => ({
      currentRound: state.currentRound + 1,
      roundExpertResults: null,
      roundAutoSnapshot: null,
      expertCollectionStatus: "idle",
      autoEvalStatus: "idle",
      autoEvalTaskId: null,
      autoEvalRunId: null,
    })),

  reset: () =>
    set({
      experimentId: null,
      perfSuites: [],
      selectedMetricKeys: [],
      currentRound: 0,
      roundExpertResults: null,
      roundAutoSnapshot: null,
      expertCollectionStatus: "idle",
      autoEvalStatus: "idle",
      autoEvalTaskId: null,
      autoEvalRunId: null,
      isRunning: false,
      runTimestamp: null,
      measurements: { speed: [], accuracy: [], loss: [] },
      roundHistory: [],
      errors: 0,
    }),
}));
