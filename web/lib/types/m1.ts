/**
 * M1 (합성데이터 생성) 모듈 타입 정의
 */

import type { UUID, Timestamp } from "./common";

export interface Template {
  id: UUID;
  name: string;
  agent_type: string;
  description?: string;
  is_default?: boolean;
  content: Record<string, unknown>;
  created_at: Timestamp;
  updated_at: Timestamp;
}

export interface CreateTemplateRequest {
  name: string;
  agent_type?: string;
  description?: string;
  content?: Record<string, unknown>;
}

export interface UpdateTemplateRequest {
  name?: string;
  agent_type?: string;
  description?: string;
  content?: Record<string, unknown>;
}

export interface GenerateRequest {
  template_id: UUID;
  count: number;
  experiment_id?: UUID;
  options?: Record<string, unknown>;
}

export interface BatchRequest {
  template_id: UUID;
  count: number;
  experiment_id?: UUID;
  options?: Record<string, unknown>;
}

export interface BatchProgress {
  task_id: string;
  status: string;
  progress: number;
  total: number;
  completed: number;
  errors: number;
}

export interface BenchmarkRequest {
  experiment_id: UUID;
  options?: Record<string, unknown>;
}

export interface BenchmarkResult {
  experiment_id: UUID;
  metrics: Record<string, number>;
  details: Record<string, unknown>;
}

export interface ValidateRequest {
  test_case_ids: UUID[];
  options?: Record<string, unknown>;
}
