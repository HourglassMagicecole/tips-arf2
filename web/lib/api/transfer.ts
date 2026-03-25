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

/** POST /api/v1/transfer/testcases
 * 프론트엔드 TestCaseItem(플랫)을 백엔드 TestCase(중첩)로 변환하여 전송
 */
export async function transferTestcases(
  data: TransferTestCasesRequest
): Promise<TransferTestCasesResponse> {
  const backendPayload = {
    experiment_id: data.experiment_id,
    suite_name: data.suite_name,
    test_cases: data.test_cases.map((tc) => ({
      id: tc.id,
      input: { query: tc.question, context: tc.context ?? [] },
      expected_output: { response: tc.expected_answer, retrieval_gt: tc.retrieval_gt ?? [] },
      metadata: { difficulty: tc.difficulty, domain: tc.category },
      validation_status: tc.gold_label || "PASSED",
    })),
    gold_labels: data.test_cases.map((tc) => tc.gold_label || "PASSED"),
    system_prompt: data.system_prompt,
    source_document_path: data.source_document_path,
  };
  return apiFetch<TransferTestCasesResponse>("/api/v1/transfer/testcases", {
    method: "POST",
    body: JSON.stringify(backendPayload),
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
