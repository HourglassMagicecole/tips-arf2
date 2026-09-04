"use client";

import { useEffect, useState } from "react";
import { useMutation } from "@tanstack/react-query";
import { startScoring } from "@/lib/api/kolas";
import { useToast } from "@/lib/hooks/useToast";
import { ErrorAlert } from "@/components/common/ErrorAlert";
import type { KolasMeasurementSummary } from "@/lib/types/kolas";

interface Props {
  summary: KolasMeasurementSummary;
  onSubmitted: () => void;
}

/**
 * 시나리오 1건을 채점하는 데 걸리는 시간.
 *
 * 실측 36초는 검색 청크 목록이 promptfoo 케이스를 5배로 불리던 때의 값이다(지금은
 * 문자열로 합쳐 케이스가 불지 않는다). 기준 하나가 LLM을 한 번 부르고 건당 기준이
 * 1~2개이니 실제로는 더 짧을 것이나, 재실측 전까지는 보수적으로 이 값을 둔다.
 */
const SECONDS_PER_SCENARIO = 36;

/** 분으로만 적으면 500건이 "약 300분"이 되어 읽기 어렵다 */
function durationLabel(totalMinutes: number): string {
  if (totalMinutes < 60) return `약 ${totalMinutes}분`;
  const hours = Math.floor(totalMinutes / 60);
  const minutes = totalMinutes % 60;
  return minutes === 0 ? `약 ${hours}시간` : `약 ${hours}시간 ${minutes}분`;
}

/** 분 단위로 끊어 읽는다. 20분짜리 작업에서 초는 의미가 없다 */
function elapsedLabel(fromMs: number, nowMs: number): string {
  const minutes = Math.floor((nowMs - fromMs) / 60_000);
  if (minutes < 1) return "1분 미만 경과";
  if (minutes < 60) return `${minutes}분 경과`;
  return `${Math.floor(minutes / 60)}시간 ${minutes % 60}분 경과`;
}

/**
 * 설계 2.2의 6단계 화면 — 채점.
 *
 * 전부 판정되기 전에는 시작할 수 없다. 서버도 막지만(KOLAS_VERDICT_INCOMPLETE) 화면이
 * 먼저 알려주지 않으면 사용자는 왜 안 되는지 모른 채 버튼만 누른다.
 *
 * 채점은 Agent를 다시 부르지 않는다. 수집된 응답만 채점하므로 몇 번을 다시 돌려도
 * 전문가 판정과의 순서가 유지된다.
 *
 * **진행률을 보여줄 수 없다.** 채점은 나누지 않고(설계 3장 -- 나누면 promptfoo 기동
 * 비용이 배치 수만큼 늘어 속도 지표가 왜곡된다), promptfoo를 subprocess로 돌린 뒤
 * 끝날 때까지 기다린다. 그래서 중간 건수가 DB에 없다. 퍼센트를 지어내는 대신 도는
 * 중이라는 사실과, 서버가 기록한 채점 시작 시각으로 계산한 경과 시간을 보여준다.
 */
export function KolasScoringPanel({ summary, onSubmitted }: Props) {
  const toast = useToast();
  const remaining = summary.total_scenarios - summary.verdict_completed;
  const ready = remaining <= 0 && summary.total_scenarios > 0;
  const running = summary.status === "scoring";
  const failed = summary.status === "failed";
  const scored = summary.status === "completed";

  // 서버가 내려주는 시각이다. 이 컴포넌트는 측정을 고른 뒤에만 렌더되므로 서버
  // 렌더를 타지 않아, 초기값으로 현재 시각을 읽어도 hydration이 어긋나지 않는다
  const startedAt = summary.scoring_started_at ? Date.parse(summary.scoring_started_at) : null;
  const [now, setNow] = useState(() => Date.now());

  // 경과 시간을 흐르게 한다. 폴링은 값이 바뀔 때만 리렌더하는데 채점 중에는 바뀌는
  // 값이 하나도 없어(status도 collected도 그대로) 화면이 멈춰 보인다
  useEffect(() => {
    if (!running) return;
    const id = setInterval(() => setNow(Date.now()), 30_000);
    return () => clearInterval(id);
  }, [running]);

  const mutation = useMutation({
    mutationFn: () => startScoring(summary.measurement_id),
    onSuccess: (data) => {
      toast.success(`채점을 시작했습니다 (task ${data.task_id.slice(0, 8)})`);
      onSubmitted();
    },
    onError: (err: Error) => toast.error(`채점 시작 실패: ${err.message}`),
  });

  const estimatedMinutes = Math.max(1, Math.round((summary.total_scenarios * SECONDS_PER_SCENARIO) / 60));
  const estimated = durationLabel(estimatedMinutes);

  if (running) {
    return (
      <div className="space-y-4">
        <div className="rounded-md border border-blue-200 bg-blue-50 p-4">
          <div className="flex items-center gap-2">
            <span className="inline-block h-2 w-2 animate-pulse rounded-full bg-blue-600" />
            <p className="text-sm font-medium text-blue-900">채점 중입니다</p>
          </div>

          {/* 퍼센트를 지어내지 않는다. 도는 중이라는 것만 나타낸다 */}
          <div className="mt-3 h-2 w-full overflow-hidden rounded bg-blue-100">
            <div className="h-full w-1/3 animate-pulse rounded bg-blue-500" />
          </div>

          <dl className="mt-3 grid gap-2 text-sm sm:grid-cols-3">
            <div>
              <dt className="text-xs text-blue-700">대상</dt>
              <dd className="font-medium text-blue-900">{summary.total_scenarios}건</dd>
            </div>
            <div>
              <dt className="text-xs text-blue-700">경과</dt>
              <dd className="font-medium text-blue-900">
                {startedAt !== null && !Number.isNaN(startedAt) ? elapsedLabel(startedAt, now) : "확인할 수 없음"}
              </dd>
            </div>
            <div>
              <dt className="text-xs text-blue-700">예상</dt>
              <dd className="font-medium text-blue-900">{estimated}</dd>
            </div>
          </dl>

          <p className="mt-3 text-xs text-blue-800">
            건별 진행률은 표시할 수 없습니다. 채점은 한 번에 실행되고 결과가 끝에 한꺼번에
            저장되기 때문입니다 — 나눠 돌리면 채점 도구를 그만큼 여러 번 띄우게 되어 속도
            지표가 프레임워크 성능이 아니라 배치를 몇 개로 쪼갰는지의 결과가 됩니다.
          </p>
          {startedAt === null && (
            <p className="mt-1 text-xs text-blue-700">
              채점 시작 시각이 기록되기 전에 시작된 측정입니다. 채점은 서버에서 계속
              진행되니 그대로 두셔도 됩니다.
            </p>
          )}
        </div>

        <p className="text-sm text-gray-600">
          창을 닫아도 서버에서 계속 진행됩니다. 끝나면 이 화면이 자동으로 바뀝니다.
        </p>
      </div>
    );
  }

  return (
    <div className="space-y-4">
      {scored && (
        <div className="rounded-md border border-green-200 bg-green-50 p-4 text-sm">
          <p className="font-medium text-green-900">채점이 끝났습니다</p>
          <p className="mt-1 text-green-800">
            7단계 결과 화면에서 Loss와 처리 속도를 확인하세요. 다시 채점해도 Agent를 부르지
            않으므로 전문가 판정과의 순서는 그대로 유지됩니다.
          </p>
        </div>
      )}

      {failed && (
        <ErrorAlert
          title="채점이 실패했습니다"
          message="서버에서 채점이 끝나지 못했습니다. 워커 로그를 확인한 뒤 다시 시작할 수 있습니다 — 수집된 응답과 전문가 판정은 그대로 남아 있습니다."
        />
      )}

      <div className="rounded-md border border-gray-200 p-4 text-sm text-gray-700">
        <p className="font-medium text-gray-900">채점 전 확인</p>
        <ul className="mt-2 list-disc space-y-1 pl-5 text-gray-600">
          <li>
            전문가 판정 {summary.verdict_completed} / {summary.total_scenarios}
            {remaining > 0 && (
              <span className="ml-1 font-medium text-red-600">— {remaining}건 남음</span>
            )}
          </li>
          <li>채점은 저장된 응답만 본다. Agent를 다시 부르지 않는다</li>
          <li>
            {summary.total_scenarios}건이면 {estimated}이 걸린다. 창을 닫아도 서버에서 계속
            진행된다
          </li>
        </ul>
      </div>

      {!ready && summary.total_scenarios > 0 && (
        <ErrorAlert
          title="아직 채점할 수 없습니다"
          message={`전문가 판정이 ${remaining}건 남았습니다. 전부 판정된 뒤에만 채점할 수 있습니다.`}
        />
      )}

      <button
        type="button"
        className="rounded bg-blue-600 px-4 py-2 text-sm font-medium text-white disabled:bg-gray-300"
        disabled={!ready || mutation.isPending}
        onClick={() => mutation.mutate()}
      >
        {mutation.isPending ? "시작하는 중..." : scored || failed ? "다시 채점" : "채점 시작"}
      </button>
    </div>
  );
}
