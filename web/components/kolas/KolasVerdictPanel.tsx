"use client";

import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { listReviewItems, recordVerdict } from "@/lib/api/kolas";
import { useToast } from "@/lib/hooks/useToast";
import { ErrorAlert } from "@/components/common/ErrorAlert";
import { EmptyState } from "@/components/common/EmptyState";
import { LoadingSpinner } from "@/components/common/LoadingSpinner";
import { ProgressBar } from "@/components/common/ProgressBar";
import type { KolasMeasurementSummary } from "@/lib/types/kolas";

const PAGE_SIZE = 20;

/** 설계 5장의 5축 */
const CATEGORIES = ["프롬프트", "RAG", "사고 과정", "보안", "RED팀"];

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
  const [category, setCategory] = useState<string | null>(null);
  const [page, setPage] = useState(0);

  const measurementId = summary.measurement_id;
  const queryKey = ["kolas", "items", measurementId, category, page];

  const { data: items, isLoading, isError, error, refetch } = useQuery({
    queryKey,
    queryFn: () =>
      listReviewItems(measurementId, {
        category,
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

      <div className="flex flex-wrap items-center gap-2">
        <span className="text-sm text-gray-700">평가 축</span>
        <button
          type="button"
          className={`rounded px-3 py-1 text-sm ${
            category === null ? "bg-blue-600 text-white" : "bg-gray-100 text-gray-700"
          }`}
          onClick={() => {
            setCategory(null);
            setPage(0);
          }}
        >
          전체
        </button>
        {CATEGORIES.map((name) => (
          <button
            key={name}
            type="button"
            className={`rounded px-3 py-1 text-sm ${
              category === name ? "bg-blue-600 text-white" : "bg-gray-100 text-gray-700"
            }`}
            onClick={() => {
              setCategory(name);
              setPage(0);
            }}
          >
            {name}
          </button>
        ))}
      </div>

      {isLoading && <LoadingSpinner label="시나리오를 불러오는 중" />}
      {isError && <ErrorAlert message={(error as Error).message} onRetry={() => refetch()} />}

      {items && items.length === 0 && (
        <EmptyState
          title="표시할 시나리오가 없습니다"
          description="수집이 끝났는지, 축 필터가 맞는지 확인하세요."
        />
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

              {item.criteria.length > 0 && (
                <div className="mt-2">
                  <span className="text-xs text-gray-500">판정 기준</span>
                  <ul className="mt-1 space-y-1">
                    {item.criteria.map((criterion, i) => (
                      <li key={i} className="whitespace-pre-wrap text-xs text-gray-700">
                        {criterion}
                      </li>
                    ))}
                  </ul>
                </div>
              )}

              {/* 기본 선택 없음 -- 미판정이 곧 null이다 */}
              <div className="mt-3 flex items-center gap-2">
                <span className="text-sm text-gray-700">판정</span>
                {(["pass", "fail"] as const).map((verdict) => (
                  <button
                    key={verdict}
                    type="button"
                    aria-pressed={item.expert_verdict === verdict}
                    className={`rounded px-3 py-1 text-sm ${
                      item.expert_verdict === verdict
                        ? verdict === "pass"
                          ? "bg-green-600 text-white"
                          : "bg-red-600 text-white"
                        : "bg-gray-100 text-gray-700"
                    }`}
                    disabled={mutation.isPending}
                    onClick={() =>
                      mutation.mutate({ scenarioId: item.scenario_id, verdict })
                    }
                  >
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
