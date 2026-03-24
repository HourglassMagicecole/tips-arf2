/** 6개 지표 키 */
export type MetricKey =
  | "m1_generation_speed"
  | "m1_validation_accuracy"
  | "m2_processing_speed"
  | "m2_accuracy"
  | "m3_optimization_speed"
  | "m3_improvement_rate";

/** 개별 측정 */
export interface Measurement {
  round: number; // 1~100
  value: number;
}

/** 지표 정의 (불변) */
export interface MetricDefinition {
  key: MetricKey;
  label: string;
  unit: string;
  target: number;
  weight: number; // 0.0~1.0 (비중)
  module: "M1" | "M2" | "M3";
  direction: "lower_is_better" | "higher_is_better";
}

/** 지표별 통계 */
export interface MetricStats {
  mean: number;
  min: number;
  max: number;
  std: number;
  count: number;
  passed: boolean;
}

/** 종합 점수 결과 */
export interface ScoringResult {
  totalScore: number;
  passThreshold: number; // 통과 임계값 (기본 60)
  passed: boolean;
  details: Array<{
    key: MetricKey;
    label: string;
    measuredAvg: number;
    target: number;
    individualScore: number;
    weight: number;
    weightedScore: number;
    passed: boolean;
  }>;
}

/** JSON 업로드 스키마 */
export interface MeasurementUpload {
  metric_key: MetricKey;
  measurements: Measurement[];
}

/** JSON 리포트 스키마 (다운로드/import 겸용) */
export interface ScoringReport {
  generatedAt: string;
  environment: { vcpu: string; ram: string; gpu: string };
  passThreshold: number;
  measurements: Record<MetricKey, Measurement[]>;
  stats: Record<MetricKey, MetricStats>;
  scoringResult: ScoringResult | null;
}

// ===== FE-7.1 v3: M1->M2->M3 파이프라인 측정 타입 =====

/** M1 시드 데이터 행 */
export interface SeedDataRow {
  seedDataPath: string;
  templateId: string;
  domainCategory: string;
}

/** M1 시나리오 설정 */
export interface M1ScenarioConfig {
  experimentId: string;
  seedRows: SeedDataRow[];
  repeatsPerSeed: number;
  questionsPerRun: number;
  agentEndpoint: string;
}

/** M3 시나리오 설정 */
export interface M3ScenarioConfig {
  nodes: import("@/lib/types/m3").NodeSelection[];
  metrics: string[];
  objectiveMetrics: string[];
  targetTrials: number;
}

/** 측정 실행 상태 */
export type MeasurementPhase = "idle" | "m1_running" | "m2_running" | "m3_setup" | "m3_running" | "completed" | "aborted";

export interface MeasurementProgress {
  phase: MeasurementPhase;
  currentRound: number;
  totalRounds: number;
  errors: number;
  message: string;
}

/** DB 정리 옵션 */
export interface CleanupOptions {
  deleteEvaluationRuns: boolean;
  deleteExperimentCascade: boolean;
}

/** uploadSuite payload 타입 */
export interface UploadSuitePayload {
  experiment_id: string;
  name: string;
  test_cases: Array<{
    query: string;
    expected_answer: string;
    context?: string[];
    retrieval_gt?: string[];
    difficulty?: string;
    category?: string;
  }>;
}
