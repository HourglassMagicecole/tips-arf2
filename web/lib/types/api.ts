/**
 * FastAPI APIResponse<T> 대응 타입 정의
 */

export interface ErrorDetail {
  code: string;
  message: string;
  details: Record<string, unknown>;
}

export interface APIResponse<T> {
  status: string;
  data: T | null;
  error: ErrorDetail | null;
  metadata: Record<string, unknown> | null;
}
