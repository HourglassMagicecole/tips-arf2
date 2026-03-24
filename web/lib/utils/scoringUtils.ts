import type {
  MetricKey,
  MetricDefinition,
  MetricStats,
  Measurement,
  ScoringResult,
} from "@/lib/types/scoring";

/** 6개 성능지표 정의 상수 */
export const METRIC_DEFINITIONS: MetricDefinition[] = [
  {
    key: "m1_generation_speed",
    label: "합성데이터 생성 소요 시간(시스템)",
    unit: "ms",
    target: 300,
    weight: 0.1,
    module: "M1",
    direction: "lower_is_better",
  },
  {
    key: "m1_validation_accuracy",
    label: "합성데이터 검증 정확도(F1 Score)",
    unit: "",
    target: 0.9,
    weight: 0.2,
    module: "M1",
    direction: "higher_is_better",
  },
  {
    key: "m2_processing_speed",
    label: "테스트프레임워크 처리 속도(시스템)",
    unit: "ms",
    target: 300,
    weight: 0.1,
    module: "M2",
    direction: "lower_is_better",
  },
  {
    key: "m2_accuracy",
    label: "테스트프레임워크 정확도(F1 Score)",
    unit: "",
    target: 0.9,
    weight: 0.2,
    module: "M2",
    direction: "higher_is_better",
  },
  {
    key: "m3_optimization_speed",
    label: "Trial 검색/생성 실행 시간",
    unit: "min",
    target: 3,
    weight: 0.1,
    module: "M3",
    direction: "lower_is_better",
  },
  {
    key: "m3_improvement_rate",
    label: "LLM/RAG 최적화 개선도",
    unit: "%",
    target: 5,
    weight: 0.3,
    module: "M3",
    direction: "higher_is_better",
  },
];

/** 유효한 metric_key 목록 */
export const VALID_METRIC_KEYS: MetricKey[] = METRIC_DEFINITIONS.map(
  (d) => d.key,
);

/** 시간 지표 키 (소수점 1자리) */
const TIME_METRIC_KEYS: MetricKey[] = [
  "m1_generation_speed",
  "m2_processing_speed",
  "m3_optimization_speed",
];

/**
 * 통계 계산: 평균/최소/최대/표준편차/횟수/통과여부
 */
export function calcStats(
  measurements: Measurement[],
  definition?: MetricDefinition,
): MetricStats {
  const values = measurements.map((m) => m.value);
  const count = values.length;

  if (count === 0) {
    return { mean: 0, min: 0, max: 0, std: 0, count: 0, passed: false };
  }

  const sum = values.reduce((a, b) => a + b, 0);
  const mean = sum / count;
  const min = Math.min(...values);
  const max = Math.max(...values);

  // 모집단 표준편차 (N으로 나눔)
  const variance =
    values.reduce((acc, v) => acc + (v - mean) ** 2, 0) / count;
  const std = Math.sqrt(variance);

  let passed = false;
  if (definition) {
    if (definition.direction === "lower_is_better") {
      passed = mean <= definition.target;
    } else {
      passed = mean >= definition.target;
    }
  }

  return { mean, min, max, std, count, passed };
}

/**
 * 개별 점수 계산 (0~100)
 * - lower_is_better: 달성 시 100, 미달 시 (target/mean)*100
 * - higher_is_better: 달성 시 100, 미달 시 (mean/target)*100
 */
export function calcIndividualScore(
  mean: number,
  target: number,
  direction: string,
): number {
  if (direction === "lower_is_better") {
    if (mean <= target) return 100;
    return Math.min(100, (target / mean) * 100);
  } else {
    // higher_is_better
    if (mean >= target) return 100;
    return Math.min(100, (mean / target) * 100);
  }
}

/**
 * 종합 점수 계산 (6개 지표 모두 있을 때만)
 */
export function calcTotalScore(
  allMeasurements: Record<string, Measurement[]>,
  passThreshold: number = 60,
): ScoringResult | null {
  // 6개 지표 모두 데이터가 있는지 확인
  for (const def of METRIC_DEFINITIONS) {
    const data = allMeasurements[def.key];
    if (!data || data.length === 0) return null;
  }

  const details: ScoringResult["details"] = [];

  for (const def of METRIC_DEFINITIONS) {
    const data = allMeasurements[def.key];
    const stats = calcStats(data, def);
    const individualScore = calcIndividualScore(
      stats.mean,
      def.target,
      def.direction,
    );
    const weightedScore = individualScore * def.weight;

    details.push({
      key: def.key,
      label: def.label,
      measuredAvg: stats.mean,
      target: def.target,
      individualScore,
      weight: def.weight,
      weightedScore,
      passed: stats.passed,
    });
  }

  const totalScore = details.reduce((sum, d) => sum + d.weightedScore, 0);
  const passed = totalScore >= passThreshold;

  return {
    totalScore,
    passThreshold,
    passed,
    details,
  };
}

/**
 * 소수점 포맷: 시간 지표는 1자리, 비율 지표는 4자리
 */
export function formatValue(value: number, metricKey: string): string {
  if (TIME_METRIC_KEYS.includes(metricKey as MetricKey)) {
    return value.toFixed(1);
  }
  return value.toFixed(4);
}

/**
 * MetricDefinition을 키로 찾기
 */
export function getDefinition(key: MetricKey): MetricDefinition | undefined {
  return METRIC_DEFINITIONS.find((d) => d.key === key);
}

/**
 * 모듈별 지표 필터
 */
export function getDefinitionsByModule(
  module: "M1" | "M2" | "M3",
): MetricDefinition[] {
  return METRIC_DEFINITIONS.filter((d) => d.module === module);
}
