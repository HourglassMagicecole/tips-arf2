"use client";

import { useEffect, useState } from "react";

import type { KolasMeasurement } from "@/lib/types/kolas";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  combinedReportUrl,
  createMeasurement,
  deleteDataset,
  deleteMeasurement,
  getCombinedSummary,
  getMeasurement,
  listDatasets,
  listMeasurements,
  reportUrl,
} from "@/lib/api/kolas";
import { useToast } from "@/lib/hooks/useToast";
import { ErrorAlert } from "@/components/common/ErrorAlert";
import { EmptyState } from "@/components/common/EmptyState";
import { LoadingSpinner } from "@/components/common/LoadingSpinner";
import { KolasDatasetPanel } from "./KolasDatasetPanel";
import { KolasCollectPanel } from "./KolasCollectPanel";
import { KolasVerdictPanel } from "./KolasVerdictPanel";
import { KolasScoringPanel } from "./KolasScoringPanel";
import { KolasResultPanel } from "./KolasResultPanel";

type StepKey = "collect" | "verdict" | "scoring" | "result";

const STEPS: Array<{ key: StepKey; label: string }> = [
  { key: "collect", label: "응답 수집" },
  { key: "verdict", label: "전문가 판정" },
  { key: "scoring", label: "채점" },
  { key: "result", label: "결과" },
];

/** 작업이 서버에서 도는 동안의 폴링 간격 */
const POLL_INTERVAL_MS = 3000;

/**
 * 폴링해야 하는 상태.
 *
 * pending이 들어 있는 것이 중요하다. 서버는 워커가 태스크를 집어 첫 배치에 들어가서야
 * collecting으로 바꾸므로, 수집 시작 직후에는 아직 pending이다. collecting일 때만
 * 폴링하면 "collecting이 된 것을 알려면 폴링해야 하는데 폴링은 collecting이어야 켜진다"가
 * 되어 화면이 영영 갱신되지 않는다. 실제로 버튼이 창 포커스가 바뀔 때까지 그대로였다.
 *
 * awaiting_verdict는 넣지 않는다. 사람이 판정하는 단계라 서버 쪽에서 저절로 바뀌지 않는다.
 */
const RUNNING_STATUSES = new Set(["pending", "collecting", "scoring"]);
// 시작을 누른 직후에는 서버 상태가 아직 안 바뀌었을 수 있다(워커가 받아서 scoring으로 바꾸기까지
// 수십 ms~수 초). 그때 한 번 읽고 "안 도네"로 폴링을 멈추면 화면이 끝난 상태에 머문다
const KICK_WINDOW_MS = 15_000;
const KICK_POLL_MS = 1000;

/** 도는 중이면 평소 간격, 방금 시작을 눌렀으면 짧은 간격, 아니면 폴링하지 않는다 */
export function pollInterval(running: boolean, kickedAt: number, now: number): number | false {
  if (running) return POLL_INTERVAL_MS;
  if (now - kickedAt < KICK_WINDOW_MS) return KICK_POLL_MS;
  return false;
}

/** 고른 측정을 기억해 두는 자리. 수집이 30분씩 걸려 그 사이 새로고침이 잦다 */
const SELECTION_KEY = "kolas.selectedMeasurements";

// 상태 코드는 화면에 그대로 내보내지 않는다. 표의 채점 열에 쓴다
const SCORING_LABEL: Record<string, string> = {
  scoring: "진행 중",
  completed: "완료",
  failed: "실패",
};

/** 측정이 지금 어느 단계에 있는지 -- 열었을 때 바로 그 탭을 보여준다 */
function stepOf(status: string): StepKey {
  if (status === "awaiting_verdict") return "verdict";
  if (status === "scoring") return "scoring";
  if (status === "completed") return "result";
  return "collect";
}

/**
 * KOLAS 인증 측정 탭 (설계 8장).
 *
 * 4~7단계를 순서대로 진행한다. 단계를 건너뛸 수 있게 두지 않는 이유는, 순서 자체가
 * 지표의 전제이기 때문이다 -- 전문가가 시스템 판정을 보기 전에 판정해야 Loss가
 * 두 판정의 독립적인 비교가 된다.
 *
 * 측정은 평가 축마다 하나씩 연다. 축을 나누면 축 하나만 먼저 돌려볼 수 있고,
 * 500건 전부 판정되기를 기다리지 않아도 채점이 시작된다. 대신 규격이 요구하는
 * 500건 전체 지표가 축별로 흩어지므로, 측정을 여러 개 고르면 합산해서 보여준다.
 */
export function KolasTab() {
  const toast = useToast();
  const queryClient = useQueryClient();
  const [step, setStep] = useState<StepKey>("collect");
  // 열기(진행할 측정 하나)와 합산(지표를 합칠 측정들)은 다른 선택이다. 한 체크박스에
  // 두 뜻을 실으면 하나를 고르면 진행, 둘을 고르면 합산이 되어 진행하려다 탭이 사라진다
  const [openId, setOpenId] = useState<string | null>(null);
  const [combineIds, setCombineIds] = useState<string[]>([]);
  // 삭제는 두 번 눌러야 한다. 브라우저 confirm 대신 화면 안에서 확인받는다
  const [pendingDelete, setPendingDelete] = useState<string | null>(null);
  const [kickedAt, setKickedAt] = useState(0);
  const [datasetId, setDatasetId] = useState<string>("");

  const datasetsQuery = useQuery({ queryKey: ["kolas", "datasets"], queryFn: listDatasets });
  const measurementsQuery = useQuery({
    queryKey: ["kolas", "measurements"],
    queryFn: listMeasurements,
    // 표의 수집·채점 열이 살아 움직이려면 도는 측정이 있는 동안 목록도 폴링해야 한다.
    // 판정 수는 판정을 저장할 때 refreshSummary가 목록을 무효화해 갱신한다
    // pending(만들어만 둔 측정)은 돌지 않으므로 폴링 이유가 아니다
    refetchInterval: (query) =>
      pollInterval(
        query.state.data?.some((item) => item.status === "collecting" || item.status === "scoring") ?? false,
        kickedAt,
        Date.now()
      ),
  });

  const measurements = measurementsQuery.data ?? [];

  // 지워진 측정이 저장돼 있으면 조회하지 않는다. 없는 id로 부르면 404가 화면에 뜬다.
  // "목록이 안 왔다"는 data가 없는 것이지 목록이 빈 것이 아니다 -- 측정을 전부 지우면
  // 목록은 비어 있고, 그때 거르지 않으면 저장된 옛 id가 그대로 조회돼 404가 뜬다
  const loaded = measurementsQuery.data !== undefined;
  const exists = (id: string) => measurements.some((item) => item.id === id);
  const singleId = openId !== null && (!loaded || exists(openId)) ? openId : null;
  const activeIds = loaded ? combineIds.filter(exists) : combineIds;
  const combining = activeIds.length >= 2;

  const summaryQuery = useQuery({
    queryKey: ["kolas", "summary", singleId],
    queryFn: () => getMeasurement(singleId as string),
    enabled: singleId !== null,
    // 서버에서 도는 동안만 폴링한다. 끝난 측정을 계속 부르면 summarize가 매번 훑는다
    refetchInterval: (query) =>
      pollInterval(RUNNING_STATUSES.has(query.state.data?.status ?? ""), kickedAt, Date.now()),
  });

  const combinedQuery = useQuery({
    queryKey: ["kolas", "combined", ...activeIds],
    queryFn: () => getCombinedSummary(activeIds),
    enabled: combining,
  });

  const createMutation = useMutation({
    mutationFn: () => createMeasurement(datasetId),
    onSuccess: (measurement) => {
      setOpenId(measurement.id);
      setStep("collect");
      queryClient.invalidateQueries({ queryKey: ["kolas", "measurements"] });
      toast.success("측정을 생성했습니다");
    },
    onError: (err: Error) => toast.error(`측정 생성 실패: ${err.message}`),
  });

  /**
   * 새로고침해도 보던 측정으로 돌아온다.
   *
   * 마운트 후에 읽는다. useState의 초기값으로 읽으면 서버 렌더(선택 없음)와
   * 클라이언트가 달라져 hydration이 어긋난다 -- 서버에는 localStorage가 없다.
   */
  useEffect(() => {
    let saved: unknown = null;
    try {
      saved = JSON.parse(window.localStorage.getItem(SELECTION_KEY) ?? "null");
    } catch {
      return; // 저장값이 깨졌으면 빈 선택으로 시작한다
    }
    // 옛 저장 형식은 id 배열이었다 -- 하나면 열기, 둘 이상이면 합산으로 읽는다
    const ids = (value: unknown) =>
      Array.isArray(value) ? value.filter((id): id is string => typeof id === "string") : [];
    let open: string | null = null;
    let combine: string[] = [];
    if (Array.isArray(saved)) {
      const usable = ids(saved);
      if (usable.length === 1) open = usable[0];
      else combine = usable;
    } else if (saved && typeof saved === "object") {
      const record = saved as { open?: unknown; combine?: unknown };
      open = typeof record.open === "string" ? record.open : null;
      combine = ids(record.combine);
    }
    if (open === null && combine.length === 0) return;
    // 저장된 선택은 마운트 후에만 알 수 있다. 서버에는 localStorage가 없어 렌더 중에는
    // 읽을 수 없고, 마운트 직후 1회뿐이라 규칙이 막으려는 연쇄 렌더가 되지 않는다
    // eslint-disable-next-line react-hooks/set-state-in-effect
    setOpenId(open);
    setCombineIds(combine);
  }, []);

  useEffect(() => {
    try {
      window.localStorage.setItem(SELECTION_KEY, JSON.stringify({ open: openId, combine: combineIds }));
    } catch {
      // 저장에 실패해도 화면은 그대로 돌아간다. 다음 새로고침에 선택이 사라질 뿐이다
    }
  }, [openId, combineIds]);

  const deleteMeasurementMutation = useMutation({
    mutationFn: (id: string) => deleteMeasurement(id),
    onSuccess: (_, id) => {
      if (openId === id) setOpenId(null);
      setCombineIds((current) => current.filter((value) => value !== id));
      queryClient.invalidateQueries({ queryKey: ["kolas", "measurements"] });
      toast.success("측정을 지웠습니다");
    },
    onError: (err: Error) => toast.error(`측정 삭제 실패: ${err.message}`),
    onSettled: () => setPendingDelete(null),
  });

  const deleteDatasetMutation = useMutation({
    mutationFn: (id: string) => deleteDataset(id),
    onSuccess: () => {
      setDatasetId("");
      queryClient.invalidateQueries({ queryKey: ["kolas", "datasets"] });
      toast.success("데이터셋을 지웠습니다");
    },
    onError: (err: Error) => toast.error(`데이터셋 삭제 실패: ${err.message}`),
    onSettled: () => setPendingDelete(null),
  });

  const refreshSummary = () => {
    setKickedAt(Date.now());
    queryClient.invalidateQueries({ queryKey: ["kolas", "summary", singleId] });
    queryClient.invalidateQueries({ queryKey: ["kolas", "measurements"] });
  };

  const toggleCombine = (id: string) =>
    setCombineIds((current) =>
      current.includes(id) ? current.filter((value) => value !== id) : [...current, id]
    );
  const openMeasurement = (measurement: KolasMeasurement) => {
    setOpenId(measurement.id);
    setStep(stepOf(measurement.status));
  };
  const completedIds = measurements.filter((m) => m.status === "completed").map((m) => m.id);

  const allDatasets = datasetsQuery.data ?? [];
  const confirmedDatasets = allDatasets.filter((d) => d.status === "confirmed");
  const draftDatasets = allDatasets.filter((d) => d.status !== "confirmed");
  const datasetOf = (id: string) => allDatasets.find((dataset) => dataset.id === id);
  const datasetNameOf = (id: string) => datasetOf(id)?.name ?? id.slice(0, 8);
  const axisOf = (id: string) => datasetOf(id)?.category ?? datasetNameOf(id);

  const summary = summaryQuery.data;

  return (
    <div className="space-y-4">
      <KolasDatasetPanel
        drafts={draftDatasets}
        onMeasurementCreated={(id) => {
          setOpenId(id);
          setStep("collect");
        }}
      />

      <section className="space-y-3 rounded-lg border border-gray-200 p-4">
        <h3 className="text-sm font-semibold text-gray-900">측정</h3>

        {datasetsQuery.isLoading && <LoadingSpinner label="데이터셋을 불러오는 중" />}
        {datasetsQuery.isError && (
          <ErrorAlert
            message={(datasetsQuery.error as Error).message}
            onRetry={() => datasetsQuery.refetch()}
          />
        )}

        {/*
          평소 경로는 위의 데이터셋 등록이다 -- 올리고 측정 시작을 누르면 끝난다.
          여기는 이미 올린 데이터셋으로 한 번 더 측정할 때만 쓴다. 매뉴얼 1.1이
          "비율을 확인하고 필요 시 재실행"을 전제하므로 없앨 수는 없다.
        */}
        {confirmedDatasets.length > 0 && (
          <details className="text-sm">
            <summary className="cursor-pointer text-xs text-gray-500">
              이미 올린 데이터셋으로 다시 측정
            </summary>
            <div className="mt-2 flex flex-wrap items-end gap-3">
              <label className="text-sm">
                <span className="block text-gray-700">데이터셋</span>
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
                className="rounded border border-gray-300 px-3 py-1.5 text-sm text-gray-700 disabled:opacity-40"
                disabled={!datasetId || createMutation.isPending}
                onClick={() => createMutation.mutate()}
              >
                다시 측정
              </button>
              {datasetId &&
                (pendingDelete === `dataset:${datasetId}` ? (
                  <span className="flex items-center gap-1 text-xs">
                    <button
                      type="button"
                      className="rounded border border-red-600 px-2 py-1 text-red-600"
                      disabled={deleteDatasetMutation.isPending}
                      onClick={() => deleteDatasetMutation.mutate(datasetId)}
                    >
                      정말 삭제
                    </button>
                    <button
                      type="button"
                      className="rounded border border-gray-300 px-2 py-1 text-gray-500"
                      onClick={() => setPendingDelete(null)}
                    >
                      취소
                    </button>
                  </span>
                ) : (
                  <button
                    type="button"
                    className="rounded border border-gray-300 px-3 py-1.5 text-sm text-gray-500 hover:text-red-600"
                    aria-label="데이터셋 삭제"
                    onClick={() => setPendingDelete(`dataset:${datasetId}`)}
                  >
                    데이터셋 삭제
                  </button>
                ))}
            </div>
          </details>
        )}

        {measurements.length === 0 && !measurementsQuery.isLoading && (
          <p className="text-sm text-gray-500">
            아직 측정이 없습니다. 위에서 CSV를 올리고 측정을 시작하세요.
          </p>
        )}

        {measurements.length > 0 && (
          <div className="space-y-2">
            <p className="text-xs text-gray-500">
              측정은 축(데이터셋)마다 하나씩이고, 수집 → 전문가 판정 → 채점 → 결과를 따로 밟습니다.
              <strong>열기</strong>는 그 측정을 진행하고, <strong>합산</strong>은 끝난 측정들을 합쳐 500건
              전체 지표를 냅니다.
            </p>
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead>
                  <tr className="border-b border-gray-200 text-left text-xs text-gray-500">
                    <th className="py-1 pr-3 font-medium">축</th>
                    <th className="py-1 pr-3 font-medium">수집</th>
                    <th className="py-1 pr-3 font-medium">전문가 판정</th>
                    <th className="py-1 pr-3 font-medium">채점</th>
                    <th className="py-1 pr-3 font-medium">Loss</th>
                    <th className="py-1 pr-3 font-medium" />
                    <th className="py-1 pr-3 font-medium">합산</th>
                    <th className="py-1 font-medium" />
                  </tr>
                </thead>
                <tbody>
                  {measurements.map((measurement) => {
                    const name = datasetNameOf(measurement.dataset_id);
                    const total = measurement.total_scenarios;
                    const done = measurement.status === "completed";
                    const isOpen = singleId === measurement.id;
                    return (
                      <tr
                        key={measurement.id}
                        className={`border-b border-gray-100 ${isOpen ? "bg-blue-50" : ""}`}
                      >
                        <td className="py-1.5 pr-3 text-gray-900">
                          {axisOf(measurement.dataset_id)}
                          <span className="ml-1 text-xs text-gray-400">{name}</span>
                        </td>
                        <td className="py-1.5 pr-3 tabular-nums text-gray-700">
                          {measurement.collected}/{total}
                          {measurement.collected >= total && total > 0 ? " ✓" : ""}
                        </td>
                        <td className="py-1.5 pr-3 tabular-nums text-gray-700">
                          {measurement.verdict_completed}/{total}
                          {measurement.verdict_completed >= total && total > 0 ? " ✓" : ""}
                        </td>
                        <td className="py-1.5 pr-3 text-gray-700">
                          {SCORING_LABEL[measurement.status] ?? "대기"}
                          {done ? " ✓" : ""}
                        </td>
                        <td className="py-1.5 pr-3 tabular-nums text-gray-700">
                          {measurement.loss_overall === null ? "–" : measurement.loss_overall.toFixed(3)}
                        </td>
                        <td className="py-1.5 pr-3">
                          <button
                            type="button"
                            className={`rounded border px-2 py-0.5 text-xs ${
                              isOpen
                                ? "border-blue-600 text-blue-600"
                                : "border-gray-300 text-gray-700 hover:bg-gray-50"
                            }`}
                            aria-label={`열기 ${name}`}
                            onClick={() => openMeasurement(measurement)}
                          >
                            {isOpen ? "열림" : "열기"}
                          </button>
                        </td>
                        <td className="py-1.5 pr-3">
                          {/* 끝나지 않은 측정은 합산에 넣을 수 없다 -- Loss가 아직 없다 */}
                          <input
                            type="checkbox"
                            checked={activeIds.includes(measurement.id)}
                            disabled={!done}
                            onChange={() => toggleCombine(measurement.id)}
                            aria-label={`합산 ${name}`}
                          />
                        </td>
                        <td className="py-1.5 text-xs">
                          {/* 수집·채점이 도는 중에는 서버도 거절한다. 버튼부터 막는다 */}
                          {pendingDelete === measurement.id ? (
                            <span className="flex items-center gap-1">
                              <button
                                type="button"
                                className="rounded border border-red-600 px-2 py-0.5 text-red-600"
                                aria-label={`정말 삭제 ${name}`}
                                disabled={deleteMeasurementMutation.isPending}
                                onClick={() => deleteMeasurementMutation.mutate(measurement.id)}
                              >
                                정말 삭제
                              </button>
                              <button
                                type="button"
                                className="rounded border border-gray-300 px-2 py-0.5 text-gray-500"
                                onClick={() => setPendingDelete(null)}
                              >
                                취소
                              </button>
                            </span>
                          ) : (
                            <button
                              type="button"
                              className="text-gray-400 hover:text-red-600 disabled:opacity-40"
                              aria-label={`삭제 ${name}`}
                              disabled={measurement.status === "collecting" || measurement.status === "scoring"}
                              onClick={() => setPendingDelete(measurement.id)}
                            >
                              삭제
                            </button>
                          )}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
            <div className="flex flex-wrap gap-2">
              <button
                type="button"
                className="rounded border border-gray-300 px-3 py-1 text-xs text-gray-700 disabled:opacity-40"
                disabled={completedIds.length < 2}
                onClick={() => setCombineIds(completedIds)}
              >
                완료된 측정 전부 합산 ({completedIds.length}개)
              </button>
              {activeIds.length > 0 && (
                <button
                  type="button"
                  className="rounded border border-gray-300 px-3 py-1 text-xs text-gray-500"
                  onClick={() => setCombineIds([])}
                >
                  합산 해제
                </button>
              )}
            </div>
          </div>
        )}
      </section>

      {singleId === null && !combining && (
        <EmptyState
          title="측정을 열어 주세요"
          description="CSV를 올려 측정을 시작하거나, 표에서 측정을 열어 이어서 하세요. 끝난 측정을 둘 이상 합산하면 전체 지표가 나옵니다."
        />
      )}

      {combining && (
        <section className="space-y-3 rounded-lg border border-gray-200 p-4">
          <h3 className="text-sm font-semibold text-gray-900">
            전체 합산 결과 ({activeIds.length}개 측정)
          </h3>
          <p className="text-xs text-gray-500">
            축별 측정을 이어붙여 낸 값입니다. 축별 화면과 같은 산출 함수를 씁니다. 실행
            오버헤드는 채점 도구를 띄운 횟수만큼 그대로 더합니다 — 축을 나눠 돌리면 실제로
            여러 번 발생했기 때문입니다.
          </p>

          {combinedQuery.isLoading && <LoadingSpinner label="합산하는 중" />}
          {combinedQuery.isError && (
            <ErrorAlert
              message={(combinedQuery.error as Error).message}
              onRetry={() => combinedQuery.refetch()}
            />
          )}
          {combinedQuery.data && (
            <KolasResultPanel
              summary={combinedQuery.data}
              reportUrls={{
                csv: combinedReportUrl(activeIds, "csv"),
                md: combinedReportUrl(activeIds, "md"),
              }}
            />
          )}
        </section>
      )}

      {singleId !== null && (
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
              <KolasCollectPanel summary={summary} onSubmitted={refreshSummary} />
            )}
            {summary && step === "verdict" && (
              <KolasVerdictPanel summary={summary} onVerdictRecorded={refreshSummary} />
            )}
            {summary && step === "scoring" && (
              <KolasScoringPanel summary={summary} onSubmitted={refreshSummary} />
            )}
            {summary && step === "result" && (
              <KolasResultPanel
                summary={summary}
                reportUrls={{
                  csv: reportUrl(singleId, "csv"),
                  md: reportUrl(singleId, "md"),
                }}
              />
            )}
          </div>
        </div>
      )}
    </div>
  );
}
