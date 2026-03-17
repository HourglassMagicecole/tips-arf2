/**
 * Transfer API 함수 (3개 엔드포인트)
 */

import { apiFetch } from "./client";
import type {
  TransferTestCasesRequest,
  TransferTestCasesResponse,
  TransferResultsRequest,
  TransferResultsResponse,
  TransferFeedbackRequest,
  TransferFeedbackResponse,
} from "../types/transfer";

/** POST /api/v1/transfer/testcases */
export async function transferTestcases(
  data: TransferTestCasesRequest
): Promise<TransferTestCasesResponse> {
  return apiFetch<TransferTestCasesResponse>("/api/v1/transfer/testcases", {
    method: "POST",
    body: JSON.stringify(data),
  });
}

/** POST /api/v1/transfer/results */
export async function transferResults(
  data: TransferResultsRequest
): Promise<TransferResultsResponse> {
  return apiFetch<TransferResultsResponse>("/api/v1/transfer/results", {
    method: "POST",
    body: JSON.stringify(data),
  });
}

/** POST /api/v1/transfer/feedback */
export async function transferFeedback(
  data: TransferFeedbackRequest
): Promise<TransferFeedbackResponse> {
  return apiFetch<TransferFeedbackResponse>("/api/v1/transfer/feedback", {
    method: "POST",
    body: JSON.stringify(data),
  });
}
