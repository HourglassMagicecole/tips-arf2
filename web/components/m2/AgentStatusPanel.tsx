"use client";

import { useState } from "react";
import { useMutation } from "@tanstack/react-query";
import { getTestAgentStatus } from "@/lib/api/m2";
import { LoadingSpinner } from "@/components/common/LoadingSpinner";
import type { AgentStatusResponse } from "@/lib/types/m2";

type AgentStatusPanelProps = {
  agentBaseUrl?: string;
};

function promptPreview(prompt: string | null | undefined): string | null {
  if (!prompt) return null;
  return prompt.length > 100 ? `${prompt.slice(0, 100)}...` : prompt;
}

export function AgentStatusPanel({
  agentBaseUrl = "http://test-agent:8100",
}: AgentStatusPanelProps) {
  const [agentStatus, setAgentStatus] = useState<AgentStatusResponse | null>(null);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  const statusMutation = useMutation({
    mutationFn: getTestAgentStatus,
    onSuccess: (status) => {
      setAgentStatus(status);
      setErrorMessage(null);
    },
    onError: () => {
      setAgentStatus(null);
      setErrorMessage("Agent에 연결할 수 없습니다");
    },
  });

  const preview = promptPreview(agentStatus?.system_prompt);

  return (
    <section className="space-y-3 rounded-lg border border-gray-200 p-4">
      <h2 className="text-lg font-semibold">Agent 엔드포인트</h2>
      <div className="rounded-md bg-blue-50 px-3 py-2 text-sm text-blue-800">
        test-agent 사용 중: {agentBaseUrl}
      </div>

      <div className="flex items-center gap-3">
        <button
          type="button"
          className="rounded-md border px-3 py-2 text-sm font-medium disabled:cursor-not-allowed disabled:opacity-50"
          disabled={statusMutation.isPending}
          onClick={() => statusMutation.mutate()}
        >
          {statusMutation.isPending ? "Agent 상태 확인 중..." : "Agent 상태 확인"}
        </button>
        {statusMutation.isPending ? <LoadingSpinner size="sm" label="상태 조회 중..." /> : null}
      </div>

      {errorMessage ? (
        <div className="rounded-md border border-amber-200 bg-amber-50 px-3 py-2 text-sm text-amber-800">
          {errorMessage}
        </div>
      ) : null}

      {agentStatus ? (
        <div className="space-y-3 rounded-md border p-4">
          <h3 className="text-base font-semibold">Agent 상태</h3>

          <div
            className={`inline-flex rounded-full px-3 py-1 text-sm font-medium ${
              agentStatus.configured
                ? "bg-green-100 text-green-700"
                : "bg-red-100 text-red-700"
            }`}
          >
            설정 상태: {agentStatus.configured ? "설정됨" : "미설정"}
          </div>

          <div className="grid gap-3 md:grid-cols-2">
            <div className="rounded border p-3 text-sm">
              <div className="text-gray-500">모델</div>
              <div className="font-medium">{agentStatus.model ?? "-"}</div>
            </div>
            <div className="rounded border p-3 text-sm">
              <div className="text-gray-500">임베딩 모델</div>
              <div className="font-medium">{agentStatus.embedding_model ?? "-"}</div>
            </div>
          </div>

          <div className="grid gap-3 md:grid-cols-3">
            <div className="rounded border p-3 text-sm">
              <div className="text-gray-500">문서</div>
              <div className="font-medium">{agentStatus.document_count ?? 0}건</div>
            </div>
            <div className="rounded border p-3 text-sm">
              <div className="text-gray-500">청크</div>
              <div className="font-medium">{agentStatus.chunk_count ?? 0}건</div>
            </div>
            <div className="rounded border p-3 text-sm">
              <div className="text-gray-500">Top-K</div>
              <div className="font-medium">{agentStatus.top_k ?? "-"}</div>
            </div>
          </div>

          {preview ? (
            <div className="rounded border p-3 text-sm">
              <div className="mb-1 text-gray-500">시스템 프롬프트</div>
              <div>{preview}</div>
            </div>
          ) : null}
        </div>
      ) : null}
    </section>
  );
}
