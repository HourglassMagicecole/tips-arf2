/**
 * 공통 타입 정의
 */

/** UUID 문자열 (예: "550e8400-e29b-41d4-a716-446655440000") */
export type UUID = string;

/** ISO 8601 타임스탬프 문자열 (예: "2026-03-17T12:00:00Z") */
export type Timestamp = string;

/** 페이지네이션 메타데이터 */
export interface PaginationMeta {
  total: number;
  page: number;
  per_page: number;
  total_pages: number;
}

/** Celery 태스크 상태 */
export type TaskStatus =
  | "PENDING"
  | "STARTED"
  | "PROGRESS"
  | "SUCCESS"
  | "FAILURE"
  | "REVOKED";
