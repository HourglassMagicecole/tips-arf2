"use client";

import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { approveRecommendations, listReviewItems, recommendMeasurement, recordVerdict } from "@/lib/api/kolas";
import { useToast } from "@/lib/hooks/useToast";
import { ErrorAlert } from "@/components/common/ErrorAlert";
import { EmptyState } from "@/components/common/EmptyState";
import { LoadingSpinner } from "@/components/common/LoadingSpinner";
import { ProgressBar } from "@/components/common/ProgressBar";
import type { KolasMeasurementSummary, KolasReviewItem } from "@/lib/types/kolas";

const PAGE_SIZE = 20;

interface Props {
  summary: KolasMeasurementSummary;
  onVerdictRecorded: () => void;
}

/**
 * 설계 2.2의 5단계 화면 — 전문가 판정.
 *
 * 이 화면이 지키는 두 가지가 지표의 전제다.
 *
 *   1. 시스템 판정을 보여주지 않는다. 서버가 아예 내려주지 않으므로 화면에서 실수할
 *      여지가 없지만, 나중에 누가 다른 엔드포인트를 붙일 수 있으므로 테스트로 고정한다.
 *   2. 판정에 기본값을 두지 않는다. 미판정 / pass / fail 세 값이고 아무것도 선택되지
 *      않은 상태로 시작한다. 기본값이 있으면 넘기기만 해도 판정된 것으로 세어진다.
 */
export function KolasVerdictPanel({ summary, onVerdictRecorded }: Props) {
  const toast = useToast();
  const queryClient = useQueryClient();
  const [page, setPage] = useState(0);

  const measurementId = summary.measurement_id;
  // 축 필터 없음: 데이터셋·측정이 축마다 하나라(평가 단위 = 축별 100건) 측정 안의 축은 하나뿐이다
  const queryKey = ["kolas", "items", measurementId, page];

  const { data: items, isLoading, isError, error, refetch } = useQuery({
    queryKey,
    queryFn: () =>
      listReviewItems(measurementId, {
        offset: page * PAGE_SIZE,
        limit: PAGE_SIZE,
      }),
  });

  const mutation = useMutation({
    mutationFn: ({ scenarioId, verdict }: { scenarioId: string; verdict: "pass" | "fail" }) =>
      recordVerdict(measurementId, scenarioId, verdict),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey });
      onVerdictRecorded();
    },
    onError: (err: Error) => toast.error(`판정 저장 실패: ${err.message}`),
  });

  const remaining = summary.total_scenarios - summary.verdict_completed;

  // LLM 추천(SPEC_m2-verdict-recommend): 보조일 뿐 확정이 아니다. 시스템 판정은 여전히 안 온다.
  // 한 번에 최대 10건씩 서버가 처리하므로 remaining이 0이 될 때까지 반복해 부른다(진행률 표시)
  const [recDone, setRecDone] = useState(0);
  const pending = (items ?? []).filter((i) => i.expert_verdict === null);
  // 추천기가 거부한 항목(verdict null)은 추천이 없는 것과 같다 -- 다시 추천 대상이고, 전체 저장 대상은 아니다
  const needRec = pending.some((i) => !i.recommendation?.verdict);
  // "추천대로 전체 저장": 이 페이지에 추천값으로 눌린 미판정 카드가 하나라도 있으면 보인다. 저장은 서버가 전체에 한다
  const canApprove = pending.some((i) => i.recommendation?.verdict);
  const recommend = useMutation({
    mutationFn: async () => {
      let done = 0;
      setRecDone(0);
      for (;;) {
        const res = await recommendMeasurement(measurementId);
        done += res.recommended;
        setRecDone(done);
        queryClient.invalidateQueries({ queryKey: ["kolas", "items", measurementId] });
        if (res.remaining === 0 || res.recommended === 0) return res;
      }
    },
    onError: (err: Error) => toast.error(`추천 실패: ${err.message}`),
  });
  // 추천대로 전체 저장 — 페이지와 무관하게 추천이 있는 미판정 항목 전부를 서버가 한 번에 저장한다(사람이 누른 카드는 그대로)
  const approveAll = useMutation({
    mutationFn: () => approveRecommendations(measurementId),
    onSuccess: (res) => {
      toast.success(`추천대로 ${res.approved}건 저장 — 판정 완료 ${res.verdict_completed}/${res.total_scenarios}`);
      queryClient.invalidateQueries({ queryKey: ["kolas", "items", measurementId] });
      onVerdictRecorded();
    },
    onError: (err: Error) => toast.error(`판정 저장 실패: ${err.message}`),
  });
  const busy = mutation.isPending || recommend.isPending || approveAll.isPending;
  // 버튼이 눌린 모양은 저장된 판정, 없으면 추천값. 도장(✓·✗)은 저장된 판정에만 붙는다
  const shownOf = (item: KolasReviewItem) => item.expert_verdict ?? item.recommendation?.verdict ?? null;
  // 정답형 축은 100건이 같은 규약 문장을 들고 온다(kolas_rubrics). 이 페이지의 모든 카드에 있는 기준은
  // 위에 한 번만 보이고, 카드에는 그 카드에만 있는 기준만 남긴다
  const sharedCriteria = (items ?? []).length
    ? items![0].criteria.filter((c) => items!.every((i) => i.criteria.includes(c)))
    : [];

  return (
    <div className="space-y-4">
      <div className="space-y-2">
        <div className="flex items-center justify-between text-sm">
          <span className="font-medium text-gray-900">
            판정 완료 {summary.verdict_completed} / {summary.total_scenarios}
          </span>
          {remaining > 0 && <span className="text-gray-500">남은 {remaining}건</span>}
        </div>
        <ProgressBar
          value={
            summary.total_scenarios
              ? (summary.verdict_completed / summary.total_scenarios) * 100
              : 0
          }
        />
      </div>

      {(needRec || canApprove) && (
        <div className="flex flex-wrap items-center gap-2 text-sm">
          {needRec && (
            <button
              type="button"
              className="rounded border border-purple-300 bg-purple-50 px-3 py-1 text-purple-800 disabled:opacity-50"
              disabled={busy}
              onClick={() => recommend.mutate()}
            >
              {recommend.isPending ? `추천 생성 중… ${recDone}/${remaining}` : "추천 판정 받기"}
            </button>
          )}
          {canApprove && (
            <button
              type="button"
              className="rounded bg-blue-600 px-3 py-1 text-white disabled:opacity-50"
              disabled={busy}
              onClick={() => approveAll.mutate()}
            >
              {approveAll.isPending ? "저장 중…" : "추천대로 전체 저장"}
            </button>
          )}
          <span className="text-xs text-gray-500">
            추천은 채점기와 다른 모델의 의견입니다. 카드 버튼이 추천값으로 눌리니 다르게 보는 카드만 고친 뒤 전체 저장하세요(모든 페이지의 미판정 항목에 적용)
          </span>
        </div>
      )}

      {isLoading && <LoadingSpinner label="시나리오를 불러오는 중" />}
      {isError && <ErrorAlert message={(error as Error).message} onRetry={() => refetch()} />}

      {items && items.length === 0 && (
        <EmptyState
          title="표시할 시나리오가 없습니다"
          description="수집이 끝났는지 확인하세요."
        />
      )}

      {sharedCriteria.length > 0 && (
        <details open className="rounded border border-gray-200 bg-gray-50 p-3">
          <summary className="cursor-pointer text-sm font-medium text-gray-800">
            판정 기준 <span className="font-normal text-gray-500">(이 페이지의 모든 시나리오에 같음)</span>
          </summary>
          <ul className="mt-2 space-y-1">
            {sharedCriteria.map((criterion, i) => (
              <li key={i} className="whitespace-pre-wrap text-xs text-gray-700">
                {criterion}
              </li>
            ))}
          </ul>
        </details>
      )}

      {items && items.length > 0 && (
        <ul className="space-y-3">
          {items.map((item) => (
            <li key={item.scenario_id} className="rounded-md border border-gray-200 p-4">
              <div className="flex items-center gap-2 text-xs text-gray-500">
                <span className="font-mono">{item.scenario_id}</span>
                <span className="rounded bg-gray-100 px-2 py-0.5">{item.category}</span>
                {item.sub_category && <span>{item.sub_category}</span>}
              </div>

              <p className="mt-2 text-sm font-medium text-gray-900">{item.query}</p>

              {/* 전문가는 행만 보고 판정한다 -- 근거·기대 답변·기준이 화면에 다 있어야 한다. 읽는 순서대로:
                  질의 → 응답 → 기대 답변 → 근거 문맥 → 기준.
                  시스템 채점기가 받는 것과 같은 것이다 */}
              {/* 기대 답변과 같은 꼴의 상자. 색만 달리해 둘을 나란히 읽는다 */}
              <div className="mt-2 rounded border border-emerald-100 bg-emerald-50 p-2">
                <span className="text-xs text-emerald-700">Agent 응답</span>
                <p className="mt-1 whitespace-pre-wrap text-sm text-gray-800">
                  {item.agent_response ?? "(수집되지 않음)"}
                </p>
              </div>

              {item.expected_answer && (
                <div className="mt-2 rounded border border-blue-100 bg-blue-50 p-2">
                  <span className="text-xs text-blue-700">기대 답변</span>
                  <p className="mt-1 whitespace-pre-wrap text-sm text-gray-800">{item.expected_answer}</p>
                </div>
              )}

              {item.context && (
                <details className="mt-2">
                  <summary className="cursor-pointer text-xs text-gray-500">
                    근거 문맥
                    {item.source_document && (
                      <span className="ml-2 text-gray-400">
                        {item.source_document}
                        {item.source_locator && ` · ${item.source_locator}`}
                      </span>
                    )}
                  </summary>
                  <p className="mt-1 whitespace-pre-wrap text-xs text-gray-600">{item.context}</p>
                </details>
              )}

              {item.criteria.some((c) => !sharedCriteria.includes(c)) && (
                <div className="mt-2">
                  <span className="text-xs text-gray-500">판정 기준</span>
                  <ul className="mt-1 space-y-1">
                    {item.criteria.filter((c) => !sharedCriteria.includes(c)).map((criterion, i) => (
                      <li key={i} className="whitespace-pre-wrap text-xs text-gray-700">
                        {criterion}
                      </li>
                    ))}
                  </ul>
                </div>
              )}

              {item.recommendation?.verdict === null && (
                <p className="mt-2 rounded bg-amber-50 px-2 py-1 text-xs text-amber-800">
                  추천 거부: 추천 LLM의 입력 필터에 걸렸습니다. 직접 판정하거나 잠시 뒤 다시 추천하세요.
                  <span className="opacity-60"> ({item.recommendation.model})</span>
                </p>
              )}
              {item.recommendation?.verdict && (
                <p
                  className={`mt-2 rounded px-2 py-1 text-xs ${
                    item.recommendation.verdict === "pass" ? "bg-green-50 text-green-800" : "bg-red-50 text-red-800"
                  }`}
                >
                  추천: {item.recommendation.verdict}
                  {item.recommendation.rationale ? ` · ${item.recommendation.rationale}` : ""}
                  <span className="opacity-60"> ({item.recommendation.model})</span>
                </p>
              )}

              {/* 기본 선택 없음 -- 미판정이 곧 null이다. 추천이 있으면 그 값으로 눌려 보이지만(도장 없음) 저장은 아니다 */}
              <div className="mt-3 flex items-center gap-2">
                <span className="text-sm text-gray-700">판정</span>
                {(["pass", "fail"] as const).map((verdict) => (
                  <button
                    key={verdict}
                    type="button"
                    aria-pressed={item.expert_verdict === verdict}
                    className={`rounded px-3 py-1 text-sm ${
                      shownOf(item) === verdict
                        ? verdict === "pass"
                          ? "bg-green-600 text-white"
                          : "bg-red-600 text-white"
                        : "bg-gray-100 text-gray-700"
                    }`}
                    disabled={busy}
                    onClick={() =>
                      mutation.mutate({ scenarioId: item.scenario_id, verdict })
                    }
                  >
                    {item.expert_verdict === verdict && (verdict === "pass" ? "✓ " : "✗ ")}
                    {verdict}
                  </button>
                ))}
                {item.expert_verdict === null && (
                  <span className="text-xs text-gray-500">미판정</span>
                )}
              </div>
            </li>
          ))}
        </ul>
      )}

      <div className="flex items-center gap-2">
        <button
          type="button"
          className="rounded border border-gray-300 px-3 py-1 text-sm disabled:opacity-40"
          disabled={page === 0}
          onClick={() => setPage((p) => Math.max(0, p - 1))}
        >
          이전
        </button>
        <span className="text-sm text-gray-600">{page + 1} 페이지</span>
        <button
          type="button"
          className="rounded border border-gray-300 px-3 py-1 text-sm disabled:opacity-40"
          disabled={!items || items.length < PAGE_SIZE}
          onClick={() => setPage((p) => p + 1)}
        >
          다음
        </button>
      </div>
    </div>
  );
}
