/**
 * M2 (테스트 자동화) 모듈 타입 정의
 */

import type { UUID, Timestamp } from "./common";

export interface TestSuite {
  id: UUID;
  name: string;
  experiment_id: UUID;
  case_count: number;
  created_at: Timestamp;
  updated_at: Timestamp;
}

export interface TestCase {
  id: UUID;
  suite_id: UUID;
  input: string;
  expected_output?: string;
  metadata?: Record<string, unknown>;
}

export interface SuiteSummary {
  id: UUID;
  name: string;
  total_cases: number;
  categories: Record<string, number>;
}

export interface MetricInfo {
  name: string;
  category: string;
  description: string;
}

export interface EvaluationRequest {
  suite_id: UUID;
  metrics: string[];
  agent_config?: Record<string, unknown>;
  options?: Record<string, unknown>;
}

export interface EvaluationRun {
  id: UUID;
  experiment_id: UUID;
  status: string;
  metrics: Record<string, number>;
  created_at: Timestamp;
  completed_at?: Timestamp;
}

export interface RedteamRequest {
  categories: string[];
  agent_config?: Record<string, unknown>;
  options?: Record<string, unknown>;
}

export interface RedteamResult {
  id: UUID;
  category: string;
  findings: Record<string, unknown>[];
  severity: string;
}

export interface TaskStatusResponse {
  task_id: string;
  status: string;
  progress?: number;
  result?: Record<string, unknown>;
  error?: string;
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
