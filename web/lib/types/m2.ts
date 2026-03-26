/**
 * M2 (테스트 자동화) 모듈 타입 정의
 */

import type { UUID, Timestamp, TaskStatus } from "./common";

export interface TestSuite {
  id: UUID;
  experiment_id: UUID;
  name: string;
  total_cases: number;
  created_at: Timestamp;
  system_prompt?: string | null;
  source_document_path?: string | null;
  case_count?: number;
  updated_at?: Timestamp;
}

export interface TestCase {
  id: UUID;
  query: string;
  expected_answer?: string;
  context?: string[];
  retrieval_gt?: string[];
  difficulty?: string | null;
  category?: string | null;
  validation_status?: string | null;
  // legacy compatibility
  suite_id?: UUID;
  input?: string;
  expected_output?: string;
  metadata?: Record<string, unknown>;
}

export interface SuiteSummary {
  suite_id: UUID;
  name: string;
  total_cases: number;
  type_distribution?: Record<string, number>;
  domain_distribution?: Record<string, number>;
  status_distribution?: Record<string, number>;
  // legacy compatibility
  id?: UUID;
  categories?: Record<string, number>;
}

export interface MetricInfo {
  name: string;
  display_name?: string;
  category: string;
  source?: string;
  description: string;
}

export interface AgentStatusResponse {
  configured: boolean;
  model?: string | null;
  embedding_model?: string | null;
  document_count?: number;
  chunk_count?: number;
  top_k?: number | string | null;
  system_prompt?: string | null;
}

export interface AgentConfigureRequest {
  system_prompt?: string;
  s3_document_paths?: string[];
}

export interface EvaluationRequest {
  suite_id: UUID;
  metrics: string[];
  agent_config?: Record<string, unknown>;
  options?: Record<string, unknown>;
}

export interface EvaluationRunCreateRequest {
  experiment_id: UUID;
  suite_id: UUID;
  agent_endpoint: string;
}

export interface EvaluationRunCompleteRequest {
  aggregate_metrics: Record<string, number | null>;
  total_cases: number;
  passed_cases: number;
}

export interface EvaluationRun {
  id: UUID;
  experiment_id: UUID;
  suite_id: string;
  status: string;
  agent_endpoint?: string;
  aggregate_metrics?: Record<string, number | null>;
  total_cases?: number;
  passed_cases?: number;
  security_findings_count?: number;
  artifact_path?: string | null;
  metrics?: Record<string, number>;
  created_at: Timestamp;
  completed_at?: Timestamp;
  transferred_at?: Timestamp | null;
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

export interface AsyncEvaluationRequest {
  experiment_id: UUID;
  suite_id: UUID;
  metric_names: string[];
  agent_endpoint: string;
  actual_responses?: string[] | null;
  retrieved_contexts?: string[][] | null;
}

export interface AsyncTaskSubmitResponse {
  task_id: string;
  evaluation_run_id: UUID;
  status: string;
}

export interface TaskProgress {
  completed: number;
  total: number;
  step?: string;
}

export interface EvaluationResultItem {
  testcase_id: UUID;
  query?: string;
  actual_output: string;
  expected_output?: string;
  metrics: Record<string, number | null>;
  pass_status: boolean;
  latency_ms?: number;
  llm_time_ms?: number;
}

export interface EvaluationSnapshot {
  evaluation_run_id?: UUID | string;
  total_cases: number;
  system_time_ms: number;
  agent_time_ms: number;
  llm_time_ms: number;
  llm_cost_usd?: number | null;
  metric_scores: Record<string, number | null>;
  results: EvaluationResultItem[];
}

export interface TaskStatusResult {
  evaluation_run_id?: UUID | string;
  evaluation_result?: EvaluationSnapshot;
  [key: string]: unknown;
}

export interface TaskStatusResponse {
  task_id: string;
  state: TaskStatus | string;
  // legacy compatibility
  status?: TaskStatus | string;
  progress?: TaskProgress | null;
  result?: TaskStatusResult | null;
  error?: { code?: string; message?: string } | string | null;
}

export interface ExpertResult {
  testcase_id: UUID;
  query: string;
  expected_response: string;
  actual_response: string;
  verdict: "pass" | "fail" | null;
  retrieved_contexts?: string[];
}

export interface SingleCaseEvaluationRequest {
  suite_id: string;
  case_index: number;
  metric_names: string[];
  agent_url: string;
  actual_response?: string;
}

export interface SingleCaseEvaluationResponse {
  case_index: number;
  testcase_id: UUID;
  query: string;
  actual_response: string;
  expected_response: string | null;
  metrics: Record<string, number | null>;
  pass_status: boolean;
  system_time_ms: number;
  agent_time_ms: number;
  llm_time_ms: number;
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

// ===== RED팀 보안 테스트 타입 (FE-4.2) =====

export interface AsyncRedteamRequest {
  experiment_id: UUID;
  suite_id: UUID;
  target_url: string;
  categories: string[];
  plugin_num_tests: Record<string, number>;
  num_tests: number;
  strategies: string[];
}

export interface SecurityFinding {
  category: string;
  severity: string;
  description: string;
  test_input: string;
  actual_output: string;
  passed: boolean;
}

export interface RedteamCategorySummary {
  category: string;
  total: number;
  passed: number;
  failed: number;
  worst_severity: string;
}

export interface RedteamResultData {
  redteam_id: string;
  total_tests: number;
  passed_tests: number;
  failed_tests: number;
  execution_time_ms: number;
  system_time_ms: number | null;
  promptfoo_time_ms: number | null;
  generate_time_ms: number;
  evaluate_time_ms: number;
  category_summary: RedteamCategorySummary[];
  findings: SecurityFinding[];
  evaluation_run_detail?: EvaluationRun | null;
}

export interface PrioritizedFinding extends SecurityFinding {
  priority_score: number;
  effective_severity: string;
  category_failure_rate: number;
}

export interface PrioritizeRequest {
  findings: SecurityFinding[];
}

export interface PrioritizeSummary {
  total_findings: number;
  critical_count: number;
  high_count: number;
  medium_count: number;
  low_count: number;
  top_categories: string[];
}

export interface PrioritizeResponse {
  summary: PrioritizeSummary;
  prioritized_findings: PrioritizedFinding[];
}
