"use client";

import { create } from "zustand";
import type { TestCaseItem, BenchmarkResult, GenerationResponse } from "@/lib/types/m1";

/** 생성 성능 지표 */
export interface GenerationMetrics {
  total_generated: number;
  generation_time_seconds: number;
  llm_time_seconds: number | null;
  estimated_cost_usd: number | null;
}

interface M1Store {
  // 기존
  selectedExperimentId: string | null;
  setSelectedExperimentId: (id: string) => void;
  clearSelectedExperimentId: () => void;
  // TestSuite 이름
  suiteName: string;
  setSuiteName: (name: string) => void;
  // 신규 — 테스트케이스 캐시
  testCases: TestCaseItem[];
  setTestCases: (cases: TestCaseItem[]) => void;
  clearTestCases: () => void;
  updateTestCaseGoldLabel: (id: string, goldLabel: string) => void;
  /** 선택한 테스트케이스를 일괄 삭제한다. 실행취소는 setTestCases로 이전 목록을 되돌린다. */
  removeTestCases: (ids: string[]) => void;
  // 생성 성능 지표
  generationMetrics: GenerationMetrics | null;
  generationSystemPrompt: string | null;
  sourceDocumentPath: string | null;
  setGenerationResult: (result: GenerationResponse, sourceDocumentPath?: string | null) => void;
  // 신규 — 업로드 파일 목록
  uploadedFiles: { name: string; s3_path: string }[];
  addUploadedFile: (file: { name: string; s3_path: string }) => void;
  removeUploadedFile: (index: number) => void;
  clearUploadedFiles: () => void;
  // 신규 — 벤치마크
  benchmarkResult: BenchmarkResult | null;
  setBenchmarkResult: (result: BenchmarkResult | null) => void;
  clearBenchmarkResult: () => void;
  resetOnEntry: () => void;
}

export const useM1Store = create<M1Store>((set) => ({
  selectedExperimentId: null,
  setSelectedExperimentId: (id: string) =>
    set({
      selectedExperimentId: id,
      testCases: [],
      uploadedFiles: [],
      benchmarkResult: null,
      generationMetrics: null,
      generationSystemPrompt: null,
      sourceDocumentPath: null,
    }),
  clearSelectedExperimentId: () =>
    set({
      selectedExperimentId: null,
      generationMetrics: null,
      generationSystemPrompt: null,
      sourceDocumentPath: null,
      testCases: [],
      uploadedFiles: [],
      benchmarkResult: null,
    }),

  suiteName: "",
  setSuiteName: (name: string) => set({ suiteName: name }),

  testCases: [],
  setTestCases: (cases: TestCaseItem[]) => set({ testCases: cases }),
  clearTestCases: () => set({ testCases: [] }),

  generationMetrics: null,
  generationSystemPrompt: null,
  sourceDocumentPath: null,
  setGenerationResult: (result: GenerationResponse, sourceDocumentPath?: string | null) =>
    set({
      testCases: result.test_cases,
      benchmarkResult: null,
      generationMetrics: {
        total_generated: result.total_generated,
        generation_time_seconds: result.generation_time_seconds,
        llm_time_seconds: result.llm_time_seconds,
        estimated_cost_usd: result.estimated_cost_usd,
      },
      generationSystemPrompt: result.system_prompt ?? null,
      sourceDocumentPath: sourceDocumentPath ?? null,
    }),
  updateTestCaseGoldLabel: (id: string, goldLabel: string) =>
    set((state) => ({
      testCases: state.testCases.map((tc) =>
        tc.id === id ? { ...tc, gold_label: goldLabel as "PASSED" | "FAILED" } : tc
      ),
    })),
  removeTestCases: (ids: string[]) =>
    set((state) => {
      const targets = new Set(ids);
      return { testCases: state.testCases.filter((tc) => !targets.has(tc.id)) };
    }),

  uploadedFiles: [],
  addUploadedFile: (file: { name: string; s3_path: string }) =>
    set((state) => ({
      uploadedFiles: [...state.uploadedFiles, file],
    })),
  removeUploadedFile: (index: number) =>
    set((state) => ({
      uploadedFiles: state.uploadedFiles.filter((_, i) => i !== index),
    })),
  clearUploadedFiles: () => set({ uploadedFiles: [] }),

  benchmarkResult: null,
  setBenchmarkResult: (result: BenchmarkResult | null) =>
    set({ benchmarkResult: result }),
  clearBenchmarkResult: () => set({ benchmarkResult: null }),

  resetOnEntry: () =>
    set({
      selectedExperimentId: null,
      testCases: [],
      uploadedFiles: [],
      benchmarkResult: null,
      generationMetrics: null,
      generationSystemPrompt: null,
      sourceDocumentPath: null,
      suiteName: "",
    }),
}));
