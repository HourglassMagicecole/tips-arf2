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
  options?: Record<string, unknown>;
}

export interface TransferResultsResponse {
  transferred_count: number;
  status: string;
}

export interface TransferFeedbackRequest {
  optimization_id: UUID;
  options?: Record<string, unknown>;
}

export interface TransferFeedbackResponse {
  transferred_count: number;
  status: string;
}
