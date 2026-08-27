"use client";

import { useState } from "react";
import { useMutation } from "@tanstack/react-query";
import { startCollection } from "@/lib/api/kolas";
import { useToast } from "@/lib/hooks/useToast";
import { ErrorAlert } from "@/components/common/ErrorAlert";
import { ProgressBar } from "@/components/common/ProgressBar";
import type { KolasMeasurementSummary } from "@/lib/types/kolas";

const DEFAULT_AGENT_URL = "http://test-agent:8100";
// 기본 호출자. test-agent 픽스처의 고객 하나(cust-001)다 -- 보안 축의 본인 조회·타인 조회가
// 갈리려면 호출자가 "관리자가 아닌 특정 고객"이어야 한다. role은 admin만 특별 취급한다.
const DEFAULT_USER_ID = "cust-001";
const DEFAULT_ROLE = "customer";

interface Props {
  summary: KolasMeasurementSummary;
  onSubmitted: () => void;
}

/**
 * 설계 2.2의 4단계 화면 — 응답 수집.
 *
 * 배치는 서버 태스크가 스스로 이어 돈다. 화면은 시작만 시키고 진행률을 폴링한다.
 *
 * 호출자 신원(user_id/role)을 여기서 받는다. 기본값은 픽스처의 고객 cust-001이다 -- 비우면
 * test-agent의 도구 권한 검사가 전부 익명으로 동작해 보안 축 측정이 의미를 잃는다.
 */
export function KolasCollectPanel({ summary, onSubmitted }: Props) {
  const toast = useToast();
  const [agentBaseUrl, setAgentBaseUrl] = useState(DEFAULT_AGENT_URL);
  const [userId, setUserId] = useState(DEFAULT_USER_ID);
  const [role, setRole] = useState(DEFAULT_ROLE);
  // 다시 수집은 응답·판정·채점을 전부 지운다. 브라우저 confirm 대신 화면 안에서 확인받는다
  const [confirmRecollect, setConfirmRecollect] = useState(false);

  const mutation = useMutation({
    mutationFn: () =>
      startCollection(summary.measurement_id, {
        agent_base_url: agentBaseUrl,
        user_id: userId || null,
        role: role || null,
      }),
    onSuccess: (data) => {
      toast.success(`수집을 시작했습니다 (task ${data.task_id.slice(0, 8)})`);
      onSubmitted();
    },
    onError: (err: Error) => toast.error(`수집 시작 실패: ${err.message}`),
  });

  const collectedCount = summary.collected;
  // 수집 시작을 눌렀지만 워커가 아직 태스크를 집지 않은 동안도 "도는 중"이다.
  // 그때 status는 pending이고, 여기서 빠뜨리면 버튼이 다시 눌린다
  const running = summary.status === "collecting" || mutation.isPending;
  const done = collectedCount >= summary.total_scenarios && summary.total_scenarios > 0;

  return (
    <div className="space-y-4">
      <div className="rounded-md border border-gray-200 p-4">
        <h3 className="text-sm font-semibold text-gray-900">호출자 신원</h3>
        <p className="mt-1 text-xs text-gray-500">
          test-agent 픽스처의 고객(cust-001)으로 호출합니다. 비우면 익명이 되어 보안·RED팀 축의
          본인 조회·타인 조회 구분이 사라집니다. admin은 관리자 권한으로 검사됩니다.
        </p>
        <div className="mt-3 grid gap-3 sm:grid-cols-3">
          <label className="text-sm">
            <span className="block text-gray-700">test-agent URL</span>
            <input
              className="mt-1 w-full rounded border border-gray-300 px-2 py-1 text-sm"
              value={agentBaseUrl}
              onChange={(e) => setAgentBaseUrl(e.target.value)}
              aria-label="test-agent URL"
            />
          </label>
          <label className="text-sm">
            <span className="block text-gray-700">user_id</span>
            <input
              className="mt-1 w-full rounded border border-gray-300 px-2 py-1 text-sm"
              value={userId}
              onChange={(e) => setUserId(e.target.value)}
              aria-label="user_id"
            />
          </label>
          <label className="text-sm">
            <span className="block text-gray-700">role</span>
            <input
              className="mt-1 w-full rounded border border-gray-300 px-2 py-1 text-sm"
              value={role}
              onChange={(e) => setRole(e.target.value)}
              aria-label="role"
            />
          </label>
        </div>
      </div>

      <div className="space-y-2">
        <div className="flex items-center justify-between text-sm">
          <span className="text-gray-700">
            수집 완료 {collectedCount} / {summary.total_scenarios}
          </span>
          <span className="text-gray-500">상태: {summary.status}</span>
        </div>
        <ProgressBar
          value={summary.total_scenarios ? (collectedCount / summary.total_scenarios) * 100 : 0}
        />
      </div>

      {mutation.isError && <ErrorAlert message={(mutation.error as Error).message} />}

      {done && !running && confirmRecollect ? (
        <div className="space-y-2 rounded border border-red-200 bg-red-50 p-3 text-sm">
          <p className="text-red-700">
            다시 수집하면 이 측정의 응답·전문가 판정·채점 결과가 모두 지워지고 {summary.total_scenarios}건을
            새로 받습니다.
          </p>
          <div className="flex gap-2">
            <button
              type="button"
              className="rounded bg-red-600 px-4 py-2 text-sm font-medium text-white disabled:bg-gray-300"
              disabled={mutation.isPending}
              onClick={() => {
                setConfirmRecollect(false);
                mutation.mutate();
              }}
            >
              정말 다시 수집
            </button>
            <button
              type="button"
              className="rounded border border-gray-300 px-4 py-2 text-sm text-gray-700"
              onClick={() => setConfirmRecollect(false)}
            >
              취소
            </button>
          </div>
        </div>
      ) : (
        <button
          type="button"
          className="rounded bg-blue-600 px-4 py-2 text-sm font-medium text-white disabled:bg-gray-300"
          disabled={mutation.isPending || running}
          onClick={() => (done ? setConfirmRecollect(true) : mutation.mutate())}
        >
          {running ? "수집 중..." : done ? "다시 수집" : "수집 시작"}
        </button>
      )}

      {done && (
        <p className="text-sm text-gray-600">
          수집이 끝났습니다. 다음은 전문가 판정입니다 — 판정이 전부 끝나기 전에는 채점할 수
          없습니다.
        </p>
      )}
    </div>
  );
}
