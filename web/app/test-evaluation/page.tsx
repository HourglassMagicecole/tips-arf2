"use client";

import { useEffect, useMemo, useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import PageHeader from "@/components/layout/PageHeader";
import { ExperimentSelector } from "@/components/m1/ExperimentSelector";
import { AgentStatusPanel } from "@/components/m2/AgentStatusPanel";
import { SuiteSelector } from "@/components/m2/SuiteSelector";
import { ExpertEvalTab } from "@/components/m2/ExpertEvalTab";
import { AutoEvalTab } from "@/components/m2/AutoEvalTab";
import { RedTeamTab } from "@/components/m2/RedTeamTab";
import { MetricCharts } from "@/components/m2/MetricCharts";
import { useM1Store } from "@/lib/store/m1Store";
import { useM2Store as m2Store } from "@/lib/store/m2Store";
import { listSuites } from "@/lib/api/m2";
import { transferResults } from "@/lib/api/transfer";
import { useToast } from "@/lib/hooks/useToast";
import type { EvaluationResultItem } from "@/lib/types/m2";
import type { TransferResultItem } from "@/lib/types/transfer";

const TEST_AGENT_BASE_URL = "http://test-agent:8100";
const TEST_AGENT_CHAT_URL = `${TEST_AGENT_BASE_URL}/chat`;

function toTransferResults(uiResults: EvaluationResultItem[]): TransferResultItem[] {
  return uiResults.map((item) => ({
    testcase_id: String(item.testcase_id ?? ""),
    actual_output: String(item.actual_output ?? ""),
    metrics: (item.metrics as Record<string, number | null> | undefined) ?? {},
    pass_status: Boolean(item.pass_status),
    latency_ms: Number(item.latency_ms ?? 0),
  }));
}

function downloadTextFile(filename: string, text: string, mimeType: string) {
  const blob = new Blob([text], { type: mimeType });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  link.remove();
  URL.revokeObjectURL(url);
}

type EvalTabKey = "expert" | "auto" | "redteam";
type RunCompletionState = {
  status: "idle" | "pending" | "completed" | "failed";
  message: string | null;
};

export default function TestEvaluationPage() {
  const toast = useToast();
  const evaluationSnapshot = m2Store((s) => s.evaluationSnapshot);
  const currentRunId = m2Store((s) => s.currentRunId);
  const setTransferResult = m2Store((s) => s.setTransferResult);
  const selectedSuiteId = m2Store((s) => s.selectedSuiteId);
  const expertResults = m2Store((s) => s.expertResults);
  const selectedExperimentId = useM1Store((s) => s.selectedExperimentId);
  const resetRedteam = m2Store((s) => s.resetRedteam);
  const transferEvaluationRunId = evaluationSnapshot?.evaluation_run_id ?? currentRunId;

  const [activeTab, setActiveTab] = useState<EvalTabKey>("expert");
  const [runCompletion, setRunCompletion] = useState<RunCompletionState>({
    status: "idle",
    message: null,
  });

  const { data: suites } = useQuery({
    queryKey: ["m2", "suites"],
    queryFn: listSuites,
  });

  const selectedSuite = useMemo(
    () => suites?.find((s) => s.id === selectedSuiteId) ?? null,
    [suites, selectedSuiteId]
  );

  const canDownload = !!evaluationSnapshot;
  const canTransfer = !!evaluationSnapshot && !!transferEvaluationRunId && runCompletion.status === "completed";
  const transferBlockedMessage = useMemo(() => {
    if (!evaluationSnapshot) return null;
    if (!transferEvaluationRunId) return "평가 실행 ID가 없어 M3로 전달할 수 없습니다.";
    if (runCompletion.status === "pending") {
      return "자동 평가 결과를 서버에 반영하는 중입니다. 완료되기 전에는 M3로 전달할 수 없습니다.";
    }
    if (runCompletion.status === "failed") {
      return (
        runCompletion.message ??
        "평가 결과는 화면에 표시되지만 전달용 완료 상태 저장에 실패해서 M3로 전달할 수 없습니다."
      );
    }
    if (runCompletion.status !== "completed") {
      return "평가 완료 반영이 끝나지 않아 M3로 전달할 수 없습니다.";
    }
    return null;
  }, [evaluationSnapshot, transferEvaluationRunId, runCompletion.message, runCompletion.status]);

  useEffect(() => {
    setRunCompletion({ status: "idle", message: null });
  }, [selectedSuiteId]);

  // 실험 변경 시 RED팀 결과 초기화
  useEffect(() => {
    resetRedteam();
  }, [selectedExperimentId, resetRedteam]);

  // Suite 변경 시 RED팀 결과 초기화 (resetForSuiteChange에도 포함되어 있지만 명시적으로)
  useEffect(() => {
    resetRedteam();
  }, [selectedSuiteId, resetRedteam]);

  const transferMutation = useMutation({
    mutationFn: async () => {
      if (!evaluationSnapshot) {
        throw new Error("전달할 평가 결과가 없습니다.");
      }
      if (!transferEvaluationRunId) {
        throw new Error("전달할 평가 실행 기록이 없습니다.");
      }
      return transferResults({
        evaluation_run_id: transferEvaluationRunId,
        results: toTransferResults(evaluationSnapshot.results),
        aggregate_metrics: evaluationSnapshot.metric_scores,
      });
    },
    onSuccess: (result) => {
      setTransferResult(result);
      toast.success("M3 전달 완료");
    },
    onError: (err: Error) => {
      toast.error(err.message || "M3 전달 실패");
    },
  });

  const csvData = useMemo(() => {
    const rows = evaluationSnapshot?.results ?? [];
    if (rows.length === 0) return "";
    const headers = ["testcase_id", "actual_output", "pass_status", "latency_ms"];
    const body = rows
      .map((row) => {
        const testcase = String(row.testcase_id ?? "");
        const output = String(row.actual_output ?? "").replaceAll("\"", "\"\"");
        const pass = String(Boolean(row.pass_status));
        const latency = String(row.latency_ms ?? 0);
        return `${testcase},"${output}",${pass},${latency}`;
      })
      .join("\n");
    return `${headers.join(",")}\n${body}`;
  }, [evaluationSnapshot]);

  const tabs: Array<{ key: EvalTabKey; label: string }> = [
    { key: "expert", label: "전문가 평가" },
    { key: "auto", label: "자동 평가" },
    { key: "redteam", label: "보안 테스트 (RED팀)" },
  ];

  return (
    <div className="space-y-6">
      <PageHeader
        title="테스트 평가 (M2)"
        description="테스트 실행 결과를 평가하고 분석합니다."
      />

      <section className="space-y-2 rounded-lg border border-gray-200 p-4">
        <h2 className="text-lg font-semibold">실험 선택</h2>
        <ExperimentSelector allowCreate={false} title="실험 선택" />
      </section>

      <SuiteSelector />

      <AgentStatusPanel agentBaseUrl={TEST_AGENT_BASE_URL} />

      {/* 탭 UI */}
      <div className="rounded-lg border border-gray-200">
        <div className="flex border-b border-gray-200" role="tablist">
          {tabs.map((tab) => (
            <button
              key={tab.key}
              role="tab"
              aria-selected={activeTab === tab.key}
              className={`px-4 py-2 text-sm font-medium ${
                activeTab === tab.key
                  ? "border-b-2 border-blue-600 text-blue-600"
                  : "text-gray-500 hover:text-gray-700"
              }`}
              onClick={() => setActiveTab(tab.key)}
            >
              {tab.label}
            </button>
          ))}
        </div>

        <div className="p-4">
          <div className={activeTab === "expert" ? "" : "hidden"}>
            <ExpertEvalTab selectedSuite={selectedSuite} />
          </div>

          <div className={activeTab === "auto" ? "" : "hidden"} aria-hidden={activeTab === "redteam" ? true : undefined}>
            <AutoEvalTab
              agentEndpoint={TEST_AGENT_CHAT_URL}
              onRunCompletionChange={setRunCompletion}
            />

            <MetricCharts snapshot={evaluationSnapshot} expertResults={expertResults} />

            <section className="mt-4 space-y-2 rounded-lg border border-gray-200 p-4">
              <h3 className="text-base font-semibold">결과 파일</h3>
              <div className="flex flex-wrap gap-2">
                <button
                  type="button"
                  className="rounded-md border px-3 py-2 text-sm disabled:cursor-not-allowed disabled:opacity-50"
                  disabled={!canDownload}
                  onClick={() => {
                    if (!evaluationSnapshot) return;
                    downloadTextFile("evaluation_results.csv", csvData, "text/csv");
                  }}
                >
                  CSV 다운로드
                </button>
                <button
                  type="button"
                  className="rounded-md border px-3 py-2 text-sm disabled:cursor-not-allowed disabled:opacity-50"
                  disabled={!canDownload}
                  onClick={() => {
                    if (!evaluationSnapshot) return;
                    downloadTextFile(
                      "evaluation_results.json",
                      JSON.stringify(evaluationSnapshot, null, 2),
                      "application/json"
                    );
                  }}
                >
                  JSON 다운로드
                </button>
                <button
                  type="button"
                  className="rounded-md bg-blue-600 px-3 py-2 text-sm font-medium text-white disabled:cursor-not-allowed disabled:bg-gray-400"
                  disabled={!canTransfer || transferMutation.isPending}
                  onClick={() => transferMutation.mutate()}
                >
                  M3로 전달
                </button>
              </div>
              {transferBlockedMessage ? (
                <p className="text-sm text-gray-600">{transferBlockedMessage}</p>
              ) : null}
            </section>
          </div>

          <div className={activeTab === "redteam" ? "" : "hidden"}>
            <RedTeamTab targetUrl={TEST_AGENT_CHAT_URL} />
          </div>
        </div>
      </div>
    </div>
  );
}
