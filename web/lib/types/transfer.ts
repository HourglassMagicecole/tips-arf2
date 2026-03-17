/**
 * Transfer 모듈 타입 정의
 */

import type { UUID } from "./common";

export interface TransferTestCasesRequest {
  experiment_id: UUID;
  suite_id?: UUID;
  options?: Record<string, unknown>;
}

export interface TransferTestCasesResponse {
  transferred_count: number;
  status: string;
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
