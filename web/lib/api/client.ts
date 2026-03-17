/**
 * API 클라이언트 래퍼
 *
 * FastAPI 백엔드의 APIResponse<T> 형식 응답을 처리하는 공통 fetch 래퍼.
 * 모든 API 모듈 함수가 이 apiFetch<T>()를 통해 호출한다.
 */

import type { APIResponse } from "../types/api";

export function getBaseUrl(): string {
  const env = process.env.NEXT_PUBLIC_API_BASE_URL;
  if (env !== undefined) return env;
  return "http://localhost:8000";
}

/**
 * API 에러 클래스
 *
 * 비즈니스 에러(code), HTTP 상태(statusCode), 상세 정보(details)를 포함한다.
 * 네트워크 오류는 statusCode: 0, code: "NETWORK_ERROR"로 표현한다.
 */
export class ApiError extends Error {
  public code: string;
  public statusCode: number;
  public details: Record<string, unknown>;

  constructor(
    code: string,
    message: string,
    statusCode: number,
    details: Record<string, unknown> = {}
  ) {
    super(message);
    this.name = "ApiError";
    this.code = code;
    this.statusCode = statusCode;
    this.details = details;
  }
}

/**
 * 공통 API fetch 래퍼
 *
 * 1. FormData body일 때 Content-Type 헤더 제거 (브라우저 자동 설정)
 * 2. fetch 호출 (네트워크 오류 -> ApiError 변환)
 * 3. HTTP 에러(4xx/5xx) -> body에서 에러 추출 -> ApiError throw
 * 4. APIResponse<T> 파싱 + status 검사
 * 5. data 반환
 */
export async function apiFetch<T>(
  path: string,
  options?: RequestInit
): Promise<T> {
  const headers: Record<string, string> = {
    "Content-Type": "application/json",
    ...(options?.headers as Record<string, string>),
  };

  // FormData 전송 시 Content-Type 제거 (브라우저가 multipart boundary를 자동 설정)
  if (options?.body instanceof FormData) {
    delete headers["Content-Type"];
  }

  let response: Response;
  try {
    response = await fetch(`${getBaseUrl()}${path}`, { ...options, headers });
  } catch (err) {
    throw new ApiError(
      "NETWORK_ERROR",
      `네트워크 오류: ${err instanceof Error ? err.message : String(err)}`,
      0
    );
  }

  if (!response.ok) {
    // HTTP 에러: body에서 APIResponse 에러 정보 추출 시도
    try {
      const body: APIResponse<unknown> = await response.json();
      if (body.error) {
        throw new ApiError(
          body.error.code ?? "UNKNOWN",
          body.error.message ?? "알 수 없는 에러",
          response.status,
          body.error.details ?? {}
        );
      }
    } catch (e) {
      if (e instanceof ApiError) throw e;
    }
    throw new ApiError(
      "HTTP_ERROR",
      `HTTP ${response.status} 에러`,
      response.status
    );
  }

  const body: APIResponse<T> = await response.json();

  if (body.status === "error") {
    throw new ApiError(
      body.error?.code ?? "UNKNOWN",
      body.error?.message ?? "알 수 없는 에러",
      response.status,
      body.error?.details ?? {}
    );
  }

  return body.data as T;
}
