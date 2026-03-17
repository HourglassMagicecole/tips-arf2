/**
 * Pipeline 모듈 타입 정의
 */

import type { UUID, Timestamp } from "./common";

export interface PipelineTriggerRequest {
  experiment_id: UUID;
  modules?: string[];
  options?: Record<string, unknown>;
}

export interface PipelineRun {
  id: UUID;
  experiment_id: UUID;
  status: string;
  modules: string[];
  created_at: Timestamp;
  completed_at?: Timestamp;
}

export interface PipelineStatus {
  run_id: UUID;
  status: string;
  current_module?: string;
  progress: number;
  errors?: Record<string, unknown>[];
}

export interface RetryRequest {
  config_override?: Record<string, unknown>;
}
