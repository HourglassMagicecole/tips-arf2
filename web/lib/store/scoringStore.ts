import { create } from "zustand";
import { persist } from "zustand/middleware";
import type {
  MetricKey,
  Measurement,
  M1ScenarioConfig,
  M3ScenarioConfig,
  MeasurementProgress,
  CleanupOptions,
} from "@/lib/types/scoring";
import {
  ACTIVE_METRIC_KEYS,
  DEFAULT_OBJECTIVE_METRIC_KEYS,
} from "@/lib/constants/metricPresets";

interface ScoringState {
  measurements: Record<MetricKey, Measurement[]>;
  passThreshold: number;
  environment: { vcpu: string; ram: string; gpu: string };

  // v3: 실험 선택
  selectedExperimentId: string | null;
  isAutoCreatedExperiment: boolean;

  // v3: 시나리오 설정
  m1Config: M1ScenarioConfig;
  m3Config: M3ScenarioConfig | null;

  // v3: 진행 상태
  progress: MeasurementProgress;
  abortRequested: boolean;

  // v3: DB 정리 옵션
  cleanupOptions: CleanupOptions;

  // v3: M1->M2 연결용
  generatedSuiteIds: string[];

  // v3: M2->M3 연결용
  baselineEvaluationRunId: string | null;
  baselineAverageScore: number | null;

  // v3: M2/M3 정리용
  createdEvaluationRunIds: string[];

  // actions
  addMeasurements: (key: MetricKey, data: Measurement[]) => void;
  setMeasurement: (key: MetricKey, round: number, value: number) => void;
  setPassThreshold: (threshold: number) => void;
  setEnvironment: (env: { vcpu: string; ram: string; gpu: string }) => void;
  clearAll: () => void;
  importFromJson: (key: MetricKey, data: Measurement[]) => void;

  // v3 actions
  setSelectedExperimentId: (id: string | null) => void;
  setIsAutoCreatedExperiment: (val: boolean) => void;
  setM1Config: (config: M1ScenarioConfig) => void;
  setM3Config: (config: M3ScenarioConfig | null) => void;
  setProgress: (progress: Partial<MeasurementProgress>) => void;
  resetProgress: () => void;
  setAbortRequested: (val: boolean) => void;
  setCleanupOptions: (opts: Partial<CleanupOptions>) => void;
  addGeneratedSuiteId: (id: string) => void;
  setBaselineEvaluationRunId: (id: string | null) => void;
  setBaselineAverageScore: (score: number | null) => void;
  addCreatedEvaluationRunId: (id: string) => void;
  resetOnEntry: () => void;
}

const INITIAL_MEASUREMENTS: Record<MetricKey, Measurement[]> = {
  m1_generation_speed: [],
  m1_validation_accuracy: [],
  m2_processing_speed: [],
  m2_accuracy: [],
  m3_optimization_speed: [],
  m3_improvement_rate: [],
};

const INITIAL_M1_CONFIG: M1ScenarioConfig = {
  experimentId: "",
  seedRows: [{ seedDataPath: "", templateId: "", domainCategory: "" }],
  repeatsPerSeed: 10,
  questionsPerRun: 10,
  agentEndpoint: "http://test-agent:8100/chat",
};

const INITIAL_PROGRESS: MeasurementProgress = {
  phase: "idle",
  currentRound: 0,
  totalRounds: 0,
  errors: 0,
  message: "",
};

export const useScoringStore = create<ScoringState>()(
  persist(
    (set) => ({
      measurements: { ...INITIAL_MEASUREMENTS },
      passThreshold: 60,
      environment: { vcpu: "", ram: "", gpu: "" },

      // v3 state
      selectedExperimentId: null,
      isAutoCreatedExperiment: false,
      m1Config: { ...INITIAL_M1_CONFIG },
      m3Config: null,
      progress: { ...INITIAL_PROGRESS },
      abortRequested: false,
      cleanupOptions: { deleteEvaluationRuns: false, deleteExperimentCascade: false },
      generatedSuiteIds: [],
      baselineEvaluationRunId: null,
      baselineAverageScore: null,
      createdEvaluationRunIds: [],

      addMeasurements: (key, data) =>
        set((state) => {
          const existing = state.measurements[key] || [];
          const merged = [...existing];
          for (const item of data) {
            const idx = merged.findIndex((m) => m.round === item.round);
            if (idx >= 0) {
              merged[idx] = item;
            } else {
              merged.push(item);
            }
          }
          merged.sort((a, b) => a.round - b.round);
          return {
            measurements: { ...state.measurements, [key]: merged },
          };
        }),

      setMeasurement: (key, round, value) =>
        set((state) => {
          const existing = state.measurements[key] || [];
          const merged = [...existing];
          const idx = merged.findIndex((m) => m.round === round);
          if (idx >= 0) {
            merged[idx] = { round, value };
          } else {
            merged.push({ round, value });
          }
          merged.sort((a, b) => a.round - b.round);
          return {
            measurements: { ...state.measurements, [key]: merged },
          };
        }),

      setPassThreshold: (threshold) =>
        set({ passThreshold: threshold }),

      setEnvironment: (env) =>
        set({ environment: env }),

      clearAll: () =>
        set({
          measurements: {
            m1_generation_speed: [],
            m1_validation_accuracy: [],
            m2_processing_speed: [],
            m2_accuracy: [],
            m3_optimization_speed: [],
            m3_improvement_rate: [],
          },
          passThreshold: 60,
          environment: { vcpu: "", ram: "", gpu: "" },
          selectedExperimentId: null,
          isAutoCreatedExperiment: false,
          m1Config: { ...INITIAL_M1_CONFIG },
          m3Config: null,
          progress: { ...INITIAL_PROGRESS },
          abortRequested: false,
          cleanupOptions: { deleteEvaluationRuns: false, deleteExperimentCascade: false },
          generatedSuiteIds: [],
          baselineEvaluationRunId: null,
          baselineAverageScore: null,
          createdEvaluationRunIds: [],
        }),

      importFromJson: (key, data) =>
        set((state) => {
          const existing = state.measurements[key] || [];
          const merged = [...existing];
          for (const item of data) {
            const idx = merged.findIndex((m) => m.round === item.round);
            if (idx >= 0) {
              merged[idx] = item;
            } else {
              merged.push(item);
            }
          }
          merged.sort((a, b) => a.round - b.round);
          return {
            measurements: { ...state.measurements, [key]: merged },
          };
        }),

      // v3 actions
      setSelectedExperimentId: (id) =>
        set((state) => ({
          selectedExperimentId: id,
          m1Config: { ...state.m1Config, experimentId: id || "" },
        })),

      setIsAutoCreatedExperiment: (val) =>
        set({ isAutoCreatedExperiment: val }),

      setM1Config: (config) =>
        set({ m1Config: config }),

      setM3Config: (config) =>
        set({ m3Config: config }),

      setProgress: (progress) =>
        set((state) => ({
          progress: { ...state.progress, ...progress },
        })),

      resetProgress: () =>
        set({
          progress: { ...INITIAL_PROGRESS },
          abortRequested: false,
          generatedSuiteIds: [],
          baselineEvaluationRunId: null,
          baselineAverageScore: null,
          createdEvaluationRunIds: [],
        }),

      setAbortRequested: (val) =>
        set({ abortRequested: val }),

      setCleanupOptions: (opts) =>
        set((state) => ({
          cleanupOptions: { ...state.cleanupOptions, ...opts },
        })),

      addGeneratedSuiteId: (id) =>
        set((state) => ({
          generatedSuiteIds: [...state.generatedSuiteIds, id],
        })),

      setBaselineEvaluationRunId: (id) =>
        set({ baselineEvaluationRunId: id }),

      setBaselineAverageScore: (score) =>
        set({ baselineAverageScore: score }),

      addCreatedEvaluationRunId: (id) =>
        set((state) => ({
          createdEvaluationRunIds: [...state.createdEvaluationRunIds, id],
        })),

      resetOnEntry: () =>
        set({
          selectedExperimentId: null,
          isAutoCreatedExperiment: false,
          measurements: { ...INITIAL_MEASUREMENTS },
          progress: { ...INITIAL_PROGRESS },
          abortRequested: false,
          generatedSuiteIds: [],
          baselineEvaluationRunId: null,
          baselineAverageScore: null,
          createdEvaluationRunIds: [],
        }),
    }),
    {
      name: "scoring-measurements",
      partialize: (state) => ({
        measurements: state.measurements,
        passThreshold: state.passThreshold,
        environment: state.environment,
        selectedExperimentId: state.selectedExperimentId,
        isAutoCreatedExperiment: state.isAutoCreatedExperiment,
        m1Config: state.m1Config,
        m3Config: state.m3Config,
        cleanupOptions: state.cleanupOptions,
      }),
      // localStorage에 남은 m3Config는 예전 메트릭(faithfulness 등)을 그대로 들고
      // 있을 수 있다. 평가 메트릭은 프리셋 고정이므로 rehydrate 때마다 정규화한다.
      merge: (persisted, current) => {
        const merged = { ...current, ...(persisted as Partial<ScoringState>) };
        if (merged.m3Config) {
          const objective = merged.m3Config.objectiveMetrics.filter((m) =>
            ACTIVE_METRIC_KEYS.includes(m),
          );
          merged.m3Config = {
            ...merged.m3Config,
            metrics: [...ACTIVE_METRIC_KEYS],
            objectiveMetrics:
              objective.length > 0 ? objective : [...DEFAULT_OBJECTIVE_METRIC_KEYS],
          };
        }
        return merged;
      },
    },
  ),
);
