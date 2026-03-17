/**
 * M3 (최적화) 모듈 타입 정의
 */

import type { UUID, Timestamp } from "./common";

export interface PipelineRegistry {
  nodes: Record<string, unknown>[];
  modules: Record<string, unknown>;
}

export interface PipelineConfigRequest {
  nodes: Record<string, unknown>[];
  options?: Record<string, unknown>;
}

export interface OptimizationStartRequest {
  config_id: UUID;
  experiment_id?: UUID;
  options?: Record<string, unknown>;
}

export interface OptimizationRun {
  id: UUID;
  status: string;
  config: Record<string, unknown>;
  results?: Record<string, unknown>;
  created_at: Timestamp;
  completed_at?: Timestamp;
}

export interface OptimizationReport {
  id: UUID;
  optimization_run_id: UUID;
  summary: Record<string, unknown>;
  trials: TrialResult[];
  best_config: Record<string, unknown>;
}

export interface TrialResult {
  trial_id: number;
  config: Record<string, unknown>;
  metrics: Record<string, number>;
  status: string;
}

export interface ConfigExportRequest {
  config_id?: UUID;
  format?: string;
}

export interface ConfigImportRequest {
  yaml_content?: string;
  config_data?: Record<string, unknown>;
}

export interface SavedConfig {
  id: UUID;
  name: string;
  config_data: Record<string, unknown>;
  created_at: Timestamp;
  updated_at: Timestamp;
}

export interface DataHints {
  experiment_id: UUID;
  available_data: Record<string, unknown>;
  suggestions: string[];
}

export interface ExperimentSuite {
  id: UUID;
  name: string;
  experiment_id: UUID;
  case_count: number;
}
