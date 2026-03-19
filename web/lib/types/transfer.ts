/**
 * Transfer 모듈 타입 정의
 */

import type { UUID } from "./common";
import type { TestCaseItem } from "./m1";

/** 백엔드 TransferTestCasesRequest와 일치 */
export interface TransferTestCasesRequest {
  experiment_id: UUID;
  suite_name: string;
  test_cases: TestCaseItem[];
  system_prompt?: string;
  source_document_path?: string;
}

/** 백엔드 TransferTestCasesResponse와 일치 */
export interface TransferTestCasesResponse {
  suite_id: string;
  artifact_path: string;
  total_received: number;
  total_passed: number;
  total_excluded: number;
}

export interface TransferResultsRequest {
  evaluation_run_id: UUID;
  results: TransferResultItem[];
  aggregate_metrics: Record<string, number | null>;
}

export interface TransferResultsResponse {
  evaluation_run_id: UUID | string;
  artifact_path: string;
  total_results: number;
  total_passed: number;
  total_failed: number;
}

export interface TransferResultItem {
  testcase_id: UUID;
  actual_output: string;
  metrics: Record<string, number | null>;
  pass_status: boolean;
  latency_ms: number;
}

export interface TransferFeedbackRequest {
  optimization_id: UUID;
  options?: Record<string, unknown>;
}

export interface TransferFeedbackResponse {
  transferred_count: number;
  status: string;
}
