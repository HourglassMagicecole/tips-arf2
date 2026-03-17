/**
 * 날짜/숫자 포매터 유틸리티
 */

/**
 * ISO 날짜 문자열을 한국어 형식으로 변환한다.
 * 예: "2026-03-15T10:30:00Z" → "2026. 03. 15. 19:30"
 */
export function formatDate(iso: string): string {
  return new Date(iso).toLocaleString("ko-KR", {
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
  });
}
