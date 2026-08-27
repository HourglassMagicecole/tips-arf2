/**
 * KOLAS 인증 측정 API (엔드포인트 8개)
 *
 * 설계 2.2의 순서를 그대로 따른다.
 *   데이터셋 선택 -> 측정 생성 -> 수집 -> 전문가 판정 -> 채점 -> 결과
 */

import { apiFetch, getBaseUrl } from "./client";
import type {
  KolasCollectionStartRequest,
  KolasDataset,
  KolasMeasurement,
  KolasMeasurementSummary,
  KolasResultItem,
  KolasReviewItem,
  KolasTaskSubmitResponse,
} from "../types/kolas";

const BASE = "/api/v1/kolas";

/** 데이터셋 목록. 측정은 확정(confirmed)된 것으로만 열 수 있다 */
export async function listDatasets(): Promise<KolasDataset[]> {
  return apiFetch<KolasDataset[]>(`${BASE}/datasets`);
}

/**
 * 시나리오 CSV로 데이터셋을 등록한다.
 *
 * category를 주면 서버가 CSV 내용과 대조한다. 축을 고르고 파일을 올리는데 둘이
 * 어긋나면 거절된다 -- 증적에 적히는 축 이름과 실제 내용이 달라지기 때문이다.
 */
export async function importDataset(
  name: string,
  version: string,
  file: File,
  category?: string
): Promise<KolasDataset> {
  const form = new FormData();
  form.append("name", name);
  form.append("version", version);
  form.append("file", file);
  if (category) form.append("category", category);
  return apiFetch<KolasDataset>(`${BASE}/datasets`, { method: "POST", body: form });
}

/** 검수를 마친 데이터셋을 확정한다. 확정 후에만 측정에 쓸 수 있다 */
export async function confirmDataset(datasetId: string): Promise<KolasDataset> {
  return apiFetch<KolasDataset>(`${BASE}/datasets/${datasetId}/confirm`, { method: "POST" });
}

/** 데이터셋 삭제. 측정이 붙어 있으면 서버가 거절한다 */
export async function deleteDataset(datasetId: string): Promise<void> {
  await apiFetch<null>(`${BASE}/datasets/${datasetId}`, { method: "DELETE" });
}

/** 측정 삭제 (응답·판정·채점 결과가 같이 지워진다). 수집·채점 중이면 서버가 거절한다 */
export async function deleteMeasurement(measurementId: string): Promise<void> {
  await apiFetch<null>(`${BASE}/measurements/${measurementId}`, { method: "DELETE" });
}

export async function listMeasurements(): Promise<KolasMeasurement[]> {
  return apiFetch<KolasMeasurement[]>(`${BASE}/measurements`);
}

export async function createMeasurement(datasetId: string): Promise<KolasMeasurement> {
  return apiFetch<KolasMeasurement>(`${BASE}/measurements`, {
    method: "POST",
    body: JSON.stringify({ dataset_id: datasetId }),
  });
}

/**
 * 측정 요약. loss와 speed는 산출 조건이 안 되면 null이다.
 *
 * null을 0으로 바꿔 표시하면 안 된다. "미판정을 pass로 친 0"과 구분되지 않는다.
 */
export async function getMeasurement(measurementId: string): Promise<KolasMeasurementSummary> {
  return apiFetch<KolasMeasurementSummary>(`${BASE}/measurements/${measurementId}`);
}

/**
 * 축별 측정을 묶은 전체 지표.
 *
 * 축을 나눠 측정하면 Loss가 축별로만 나온다. 규격이 요구하는 것은 500건 전체의
 * 값이므로 서버가 여러 측정을 이어붙여 같은 산출 함수에 넣는다.
 */
export async function getCombinedSummary(
  measurementIds: string[]
): Promise<KolasMeasurementSummary> {
  const ids = encodeURIComponent(measurementIds.join(","));
  return apiFetch<KolasMeasurementSummary>(`${BASE}/measurements/combined/summary?ids=${ids}`);
}

/** 4단계 수집 시작. 배치는 서버 태스크가 스스로 이어 돈다 */
export async function startCollection(
  measurementId: string,
  request: KolasCollectionStartRequest
): Promise<KolasTaskSubmitResponse> {
  return apiFetch<KolasTaskSubmitResponse>(`${BASE}/measurements/${measurementId}/collect`, {
    method: "POST",
    body: JSON.stringify(request),
  });
}

/**
 * 5단계 판정 목록.
 *
 * 응답에 시스템 판정이 없다 -- 서버가 담지 않는다 (설계 8장의 편향 방지).
 */
export async function listReviewItems(
  measurementId: string,
  options?: { category?: string | null; offset?: number; limit?: number }
): Promise<KolasReviewItem[]> {
  const params = new URLSearchParams();
  if (options?.category) params.set("category", options.category);
  if (options?.offset !== undefined) params.set("offset", String(options.offset));
  if (options?.limit !== undefined) params.set("limit", String(options.limit));

  const query = params.toString();
  return apiFetch<KolasReviewItem[]>(
    `${BASE}/measurements/${measurementId}/items${query ? `?${query}` : ""}`
  );
}

/** 전문가 판정 저장. 갱신된 진행률이 돌아온다 */
export async function recordVerdict(
  measurementId: string,
  scenarioId: string,
  verdict: "pass" | "fail"
): Promise<KolasMeasurement> {
  return apiFetch<KolasMeasurement>(
    `${BASE}/measurements/${measurementId}/items/${encodeURIComponent(scenarioId)}/verdict`,
    { method: "PATCH", body: JSON.stringify({ verdict }) }
  );
}

/** 6단계 채점 시작. 전부 판정되지 않았으면 서버가 400으로 거절한다 */
export async function startScoring(measurementId: string): Promise<KolasTaskSubmitResponse> {
  return apiFetch<KolasTaskSubmitResponse>(`${BASE}/measurements/${measurementId}/score`, {
    method: "POST",
  });
}

/**
 * 증적 리포트 다운로드 URL.
 *
 * apiFetch를 쓰지 않는다. APIResponse로 감싸지 않고 파일 본문을 그대로 내려주므로,
 * 브라우저가 직접 받아 저장하게 둔다.
 */
/** 건별 전문가·시스템 판정 대조. 채점이 끝난 측정만 (아니면 400) */
export async function listResults(measurementId: string, mismatchOnly: boolean): Promise<KolasResultItem[]> {
  return apiFetch<KolasResultItem[]>(
    `${BASE}/measurements/${measurementId}/results?mismatch_only=${mismatchOnly ? "true" : "false"}`
  );
}

export function reportUrl(measurementId: string, format: "csv" | "md"): string {
  return `${getBaseUrl()}${BASE}/measurements/${measurementId}/report?format=${format}`;
}

/** 축별 측정을 묶은 증적 리포트 한 벌의 주소 */
export function combinedReportUrl(measurementIds: string[], format: "csv" | "md"): string {
  const ids = encodeURIComponent(measurementIds.join(","));
  return `${getBaseUrl()}${BASE}/measurements/combined/report?ids=${ids}&format=${format}`;
}
