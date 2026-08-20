"use client";

import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  createMeasurement,
  getMeasurement,
  listDatasets,
  listMeasurements,
} from "@/lib/api/kolas";
import { useToast } from "@/lib/hooks/useToast";
import { ErrorAlert } from "@/components/common/ErrorAlert";
import { EmptyState } from "@/components/common/EmptyState";
import { LoadingSpinner } from "@/components/common/LoadingSpinner";
import { KolasCollectPanel } from "./KolasCollectPanel";
import { KolasVerdictPanel } from "./KolasVerdictPanel";
import { KolasScoringPanel } from "./KolasScoringPanel";
import { KolasResultPanel } from "./KolasResultPanel";

type StepKey = "collect" | "verdict" | "scoring" | "result";

const STEPS: Array<{ key: StepKey; label: string }> = [
  { key: "collect", label: "4. 응답 수집" },
  { key: "verdict", label: "5. 전문가 판정" },
  { key: "scoring", label: "6. 채점" },
  { key: "result", label: "7. 결과" },
];

/** 작업이 서버에서 도는 동안의 폴링 간격 */
const POLL_INTERVAL_MS = 3000;
const RUNNING_STATUSES = new Set(["collecting", "scoring"]);

/**
 * KOLAS 인증 측정 탭 (설계 8장).
 *
 * 4~7단계를 순서대로 진행한다. 단계를 건너뛸 수 있게 두지 않는 이유는, 순서 자체가
 * 지표의 전제이기 때문이다 -- 전문가가 시스템 판정을 보기 전에 판정해야 Loss가
 * 두 판정의 독립적인 비교가 된다.
 */
export function KolasTab() {
  const toast = useToast();
  const queryClient = useQueryClient();
  const [step, setStep] = useState<StepKey>("collect");
  const [measurementId, setMeasurementId] = useState<string | null>(null);
  const [datasetId, setDatasetId] = useState<string>("");

  const datasetsQuery = useQuery({ queryKey: ["kolas", "datasets"], queryFn: listDatasets });
  const measurementsQuery = useQuery({
    queryKey: ["kolas", "measurements"],
    queryFn: listMeasurements,
  });

  const summaryQuery = useQuery({
    queryKey: ["kolas", "summary", measurementId],
    queryFn: () => getMeasurement(measurementId as string),
    enabled: measurementId !== null,
    // 서버에서 도는 동안만 폴링한다. 끝난 측정을 계속 부르면 summarize가 매번 500건을 훑는다
    refetchInterval: (query) =>
      RUNNING_STATUSES.has(query.state.data?.status ?? "") ? POLL_INTERVAL_MS : false,
  });

  const createMutation = useMutation({
    mutationFn: () => createMeasurement(datasetId),
    onSuccess: (measurement) => {
      setMeasurementId(measurement.id);
      setStep("collect");
      queryClient.invalidateQueries({ queryKey: ["kolas", "measurements"] });
      toast.success("측정을 생성했습니다");
    },
    onError: (err: Error) => toast.error(`측정 생성 실패: ${err.message}`),
  });

  const refreshSummary = () => {
    queryClient.invalidateQueries({ queryKey: ["kolas", "summary", measurementId] });
  };

  const summary = summaryQuery.data;
  const confirmedDatasets = (datasetsQuery.data ?? []).filter((d) => d.status === "confirmed");

  return (
    <div className="space-y-4">
      <section className="space-y-3 rounded-lg border border-gray-200 p-4">
        <h3 className="text-sm font-semibold text-gray-900">측정 선택</h3>

        {datasetsQuery.isLoading && <LoadingSpinner label="데이터셋을 불러오는 중" />}
        {datasetsQuery.isError && (
          <ErrorAlert
            message={(datasetsQuery.error as Error).message}
            onRetry={() => datasetsQuery.refetch()}
          />
        )}

        <div className="flex flex-wrap items-end gap-3">
          <label className="text-sm">
            <span className="block text-gray-700">데이터셋 (확정된 것만)</span>
            <select
              className="mt-1 min-w-[16rem] rounded border border-gray-300 px-2 py-1 text-sm"
              value={datasetId}
              onChange={(e) => setDatasetId(e.target.value)}
              aria-label="데이터셋"
            >
              <option value="">선택하세요</option>
              {confirmedDatasets.map((dataset) => (
                <option key={dataset.id} value={dataset.id}>
                  {dataset.name} {dataset.version} ({dataset.scenario_count}건)
                </option>
              ))}
            </select>
          </label>

          <button
            type="button"
            className="rounded bg-blue-600 px-4 py-2 text-sm font-medium text-white disabled:bg-gray-300"
            disabled={!datasetId || createMutation.isPending}
            onClick={() => createMutation.mutate()}
          >
            새 측정 시작
          </button>

          <label className="text-sm">
            <span className="block text-gray-700">기존 측정 이어하기</span>
            <select
              className="mt-1 min-w-[20rem] rounded border border-gray-300 px-2 py-1 text-sm"
              value={measurementId ?? ""}
              onChange={(e) => setMeasurementId(e.target.value || null)}
              aria-label="기존 측정"
            >
              <option value="">선택하세요</option>
              {(measurementsQuery.data ?? []).map((m) => (
                <option key={m.id} value={m.id}>
                  {m.id.slice(0, 8)} · {m.status} · 판정 {m.verdict_completed}/
                  {m.total_scenarios}
                </option>
              ))}
            </select>
          </label>
        </div>

        {confirmedDatasets.length === 0 && !datasetsQuery.isLoading && (
          <p className="text-sm text-gray-500">
            확정된 데이터셋이 없습니다. 측정은 확정된 데이터셋으로만 열 수 있습니다 — 확정
            전에 측정하면 증적의 기준이 흔들립니다.
          </p>
        )}
      </section>

      {measurementId === null ? (
        <EmptyState
          title="측정을 선택하세요"
          description="새 측정을 시작하거나 진행 중인 측정을 이어서 하세요."
        />
      ) : (
        <div className="rounded-lg border border-gray-200">
          <div className="flex border-b border-gray-200" role="tablist">
            {STEPS.map((item) => (
              <button
                key={item.key}
                role="tab"
                aria-selected={step === item.key}
                className={`px-4 py-2 text-sm font-medium ${
                  step === item.key
                    ? "border-b-2 border-blue-600 text-blue-600"
                    : "text-gray-500 hover:text-gray-700"
                }`}
                onClick={() => setStep(item.key)}
              >
                {item.label}
              </button>
            ))}
          </div>

          <div className="p-4">
            {summaryQuery.isLoading && <LoadingSpinner label="측정 상태를 불러오는 중" />}
            {summaryQuery.isError && (
              <ErrorAlert
                message={(summaryQuery.error as Error).message}
                onRetry={() => summaryQuery.refetch()}
              />
            )}

            {summary && step === "collect" && (
              <KolasCollectPanel
                summary={summary}
                collectedCount={collectedCountOf(summary)}
                onSubmitted={refreshSummary}
              />
            )}
            {summary && step === "verdict" && (
              <KolasVerdictPanel summary={summary} onVerdictRecorded={refreshSummary} />
            )}
            {summary && step === "scoring" && (
              <KolasScoringPanel summary={summary} onSubmitted={refreshSummary} />
            )}
            {summary && step === "result" && <KolasResultPanel summary={summary} />}
          </div>
        </div>
      )}
    </div>
  );
}

/**
 * 수집 완료 건수를 상태에서 유추한다.
 *
 * 요약에는 수집 건수 필드가 없다. awaiting_verdict 이후 상태는 수집이 끝났다는 뜻이므로
 * 전체 건수로 본다. 그 전에는 진행 중이라 0으로 둔다 -- 실제 건수를 추정해 보여주면
 * 지어낸 숫자가 된다.
 */
function collectedCountOf(summary: { status: string; total_scenarios: number }): number {
  const collected = new Set(["awaiting_verdict", "scoring", "completed"]);
  return collected.has(summary.status) ? summary.total_scenarios : 0;
}
