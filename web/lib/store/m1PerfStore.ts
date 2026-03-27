/**
 * m1PerfStore — M1 성능 평가 Zustand store (Story 9.1)
 */
"use client";

import { create } from "zustand";
import type { Measurement } from "@/lib/types/scoring";
import type { TestCaseItem, BenchmarkResult } from "@/lib/types/m1";

export interface SeedRow {
  seedDataPath: string;
  seedDataName: string;
  templateId: string;
  templateName: string;
  domainCategory: string;
}

/** 라운드별 기록 (Excel 내보내기용) */
export interface RoundRecord {
  round: number;
  seedRow: SeedRow;
  speedMs: number;
  f1: number;
  benchmarkResult: BenchmarkResult;
  testCases: TestCaseItem[];
}

interface M1PerfStore {
  experimentId: string | null;
  numRounds: number;
  numQuestions: number;
  difficultyDistribution: { easy: number; medium: number; hard: number };
  language: string;
  seedRows: SeedRow[];
  currentRound: number;
  roundTestCases: TestCaseItem[] | null;
  roundSpeed: number | null;
  roundBenchmarkResult: BenchmarkResult | null;
  benchmarkDone: boolean;
  isRunning: boolean;
  runTimestamp: number | null;
  measurements: { speed: Measurement[]; accuracy: Measurement[] };
  roundHistory: RoundRecord[];
  errors: number;
  errorMessage: string | null;

  setConfig: (field: string, value: unknown) => void;
  setSeedRows: (rows: SeedRow[]) => void;
  startMeasurement: () => void;
  setRoundResult: (testCases: TestCaseItem[], speedMs: number) => void;
  updateGoldLabel: (id: string, label: string) => void;
  recordBenchmark: (f1: number) => void;
  retryRound: () => void;
  nextRound: () => void;
  reset: () => void;
}

const EMPTY_SEED_ROW: SeedRow = {
  seedDataPath: "",
  seedDataName: "",
  templateId: "",
  templateName: "",
  domainCategory: "",
};

export const useM1PerfStore = create<M1PerfStore>((set, get) => ({
  experimentId: null,
  numRounds: 10,
  numQuestions: 5,
  difficultyDistribution: { easy: 0.34, medium: 0.33, hard: 0.33 },
  language: "ko",
  seedRows: [{ ...EMPTY_SEED_ROW }],
  currentRound: 0,
  roundTestCases: null,
  roundSpeed: null,
  roundBenchmarkResult: null,
  benchmarkDone: false,
  isRunning: false,
  runTimestamp: null,
  measurements: { speed: [], accuracy: [] },
  roundHistory: [],
  errors: 0,
  errorMessage: null,

  setConfig: (field: string, value: unknown) => {
    set({ [field]: value } as Partial<M1PerfStore>);
  },

  setSeedRows: (rows: SeedRow[]) => {
    set({ seedRows: rows });
  },

  startMeasurement: () => {
    set({
      currentRound: 1,
      roundTestCases: null,
      roundSpeed: null,
      roundBenchmarkResult: null,
      benchmarkDone: false,
      isRunning: false,
      runTimestamp: Date.now(),
      measurements: { speed: [], accuracy: [] },
      roundHistory: [],
      errors: 0,
      errorMessage: null,
    });
  },

  setRoundResult: (testCases: TestCaseItem[], speedMs: number) => {
    set({
      roundTestCases: testCases,
      roundSpeed: speedMs,
      isRunning: false,
    });
  },

  updateGoldLabel: (id: string, label: string) => {
    const { roundTestCases } = get();
    if (!roundTestCases) return;
    set({
      roundTestCases: roundTestCases.map((tc) =>
        tc.id === id
          ? { ...tc, gold_label: label as "PASSED" | "FAILED" }
          : tc,
      ),
    });
  },

  recordBenchmark: (f1: number, result?: BenchmarkResult) => {
    const { currentRound, roundSpeed, measurements, roundHistory, seedRows, roundTestCases } = get();
    const validRows = seedRows.filter((r) => r.seedDataPath && r.templateId);
    const currentSeedRow = validRows.length > 0
      ? validRows[(currentRound - 1) % validRows.length]
      : seedRows[0];
    set({
      roundBenchmarkResult: result ?? null,
      benchmarkDone: true,
      measurements: {
        speed: [
          ...measurements.speed.filter((m) => m.round !== currentRound),
          { round: currentRound, value: roundSpeed ?? 0 },
        ],
        accuracy: [
          ...measurements.accuracy.filter((m) => m.round !== currentRound),
          { round: currentRound, value: f1 },
        ],
      },
      roundHistory: [
        ...roundHistory.filter((r) => r.round !== currentRound),
        {
          round: currentRound,
          seedRow: currentSeedRow,
          speedMs: roundSpeed ?? 0,
          f1,
          benchmarkResult: result ?? {} as BenchmarkResult,
          testCases: roundTestCases ?? [],
        },
      ],
    });
  },

  retryRound: () => {
    const { currentRound, measurements, roundHistory } = get();
    set({
      roundTestCases: null,
      roundSpeed: null,
      roundBenchmarkResult: null,
      benchmarkDone: false,
      isRunning: false,
      errorMessage: null,
      measurements: {
        speed: measurements.speed.filter((m) => m.round !== currentRound),
        accuracy: measurements.accuracy.filter((m) => m.round !== currentRound),
      },
      roundHistory: roundHistory.filter((r) => r.round !== currentRound),
    });
  },

  nextRound: () => {
    const { currentRound } = get();
    set({
      currentRound: currentRound + 1,
      roundTestCases: null,
      roundSpeed: null,
      roundBenchmarkResult: null,
      benchmarkDone: false,
    });
  },

  reset: () => {
    set({
      experimentId: null,
      numRounds: 10,
      seedRows: [{ ...EMPTY_SEED_ROW }],
      currentRound: 0,
      roundTestCases: null,
      roundSpeed: null,
      roundBenchmarkResult: null,
      benchmarkDone: false,
      isRunning: false,
      runTimestamp: null,
      measurements: { speed: [], accuracy: [] },
      roundHistory: [],
      errors: 0,
      errorMessage: null,
    });
  },
}));
