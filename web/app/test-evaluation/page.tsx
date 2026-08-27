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
import { M2PerfEvaluationTab } from "@/components/m2/M2PerfEvaluationTab";
import { KolasTab } from "@/components/kolas/KolasTab";
import { useM1Store } from "@/lib/store/m1Store";
import { useM2Store as m2Store } from "@/lib/store/m2Store";
import { listSuites, listEvaluationRuns, getEvaluationRunResults } from "@/lib/api/m2";
import { transferResults } from "@/lib/api/transfer";
import { useToast } from "@/lib/hooks/useToast";
import type { EvaluationResultItem, EvaluationRun } from "@/lib/types/m2";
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
  const prefix = mimeType === "text/csv" ? "\uFEFF" : "";
  const blob = new Blob([prefix + text], { type: mimeType });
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

  const setEvaluationSnapshot = m2Store((s) => s.setEvaluationSnapshot);
  const setCurrentRunId = m2Store((s) => s.setCurrentRunId);
  const setExpertResults = m2Store((s) => s.setExpertResults);
  const setExpertCollectionStatus = m2Store((s) => s.setExpertCollectionStatus);

  const [pageTab, setPageTab] = useState<"evaluation" | "performance" | "kolas">("evaluation");
  const [activeTab, setActiveTab] = useState<EvalTabKey>("expert");
  const [runCompletion, setRunCompletion] = useState<RunCompletionState>({
    status: "idle",
    message: null,
  });
  const [isLoadingPrevious, setIsLoadingPrevious] = useState(false);

  const { data: suites } = useQuery({
    queryKey: ["m2", "suites"],
    queryFn: listSuites,
  });

  const { data: evaluationRuns } = useQuery({
    queryKey: ["m2", "evaluation-runs", selectedExperimentId],
    queryFn: () => listEvaluationRuns(selectedExperimentId!),
    enabled: !!selectedExperimentId,
  });

  const completedRuns = useMemo(() => {
    if (!evaluationRuns || !selectedSuiteId) return [];
    return evaluationRuns.filter(
      (r: EvaluationRun) =>
        r.suite_id === selectedSuiteId &&
        r.status === "completed" &&
        r.artifact_path != null &&
        r.aggregate_metrics != null
    );
  }, [evaluationRuns, selectedSuiteId]);

  const loadPreviousRun = async (runId: string) => {
    setIsLoadingPrevious(true);
    try {
      const data = await getEvaluationRunResults(runId);
      const results = (data.results ?? []) as Array<Record<string, unknown>>;
      const metricScores = (data.metric_scores ?? data.aggregate_metrics ?? {}) as Record<string, number | null>;
      const snapshot = {
        evaluation_run_id: runId,
        total_cases: (data.total_cases ?? results.length) as number,
        system_time_ms: (data.system_time_ms ?? 0) as number,
        agent_time_ms: (data.agent_time_ms ?? 0) as number,
        llm_time_ms: (data.llm_time_ms ?? 0) as number,
        metric_scores: metricScores,
        results: results.map((r) => ({
          testcase_id: String(r.testcase_id ?? ""),
          query: r.query ? String(r.query) : undefined,
          actual_output: String(r.actual_output ?? r.actual_response ?? ""),
          expected_output: r.expected_output ? String(r.expected_output) : r.expected_response ? String(r.expected_response) : undefined,
          metrics: (r.metrics ?? {}) as Record<string, number | null>,
          pass_status: Boolean(r.pass_status),
          llm_time_ms: Number(r.llm_time_ms ?? 0),
        })),
      };
      setEvaluationSnapshot(snapshot, runId);
      setCurrentRunId(runId);

      // 전문가 판정 복원
      const savedVerdicts = data.expert_verdicts as Array<Record<string, unknown>> | undefined;
      if (savedVerdicts && savedVerdicts.length > 0) {
        setExpertResults(
          savedVerdicts.map((v) => ({
            testcase_id: String(v.testcase_id ?? ""),
            query: String(v.query ?? ""),
            expected_response: String(v.expected_response ?? ""),
            actual_response: String(v.actual_response ?? ""),
            verdict: (v.verdict as "pass" | "fail" | null) ?? null,
          }))
        );
        setExpertCollectionStatus("done");
      }

      setRunCompletion({ status: "completed", message: "이전 평가 결과를 불러왔습니다." });
      setActiveTab("auto");
      toast.success("이전 평가 결과를 불러왔습니다.");
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "평가 결과를 불러올 수 없습니다.");
    } finally {
      setIsLoadingPrevious(false);
    }
  };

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

    const HIDDEN = new Set(["security_redteam", "context_f1", "ndcg"]);
    const metricKeys: string[] = [];
    const keySet = new Set<string>();
    for (const row of rows) {
      for (const key of Object.keys(row.metrics ?? {})) {
        if (!HIDDEN.has(key) && !keySet.has(key)) {
          keySet.add(key);
          metricKeys.push(key);
        }
      }
    }

    const expertMap = new Map<string, boolean>();
    if (expertResults && expertResults.length > 0) {
      for (const er of expertResults) {
        if (er.verdict === "pass" || er.verdict === "fail") {
          expertMap.set(er.testcase_id, er.verdict === "pass");
        }
      }
    }
    const hasExpert = expertMap.size > 0;

    const headers = [
      "testcase_id",
      "query",
      "actual_output",
      "expected_output",
      ...metricKeys,
      "pass_status",
      ...(hasExpert ? ["expert_verdict", "match"] : []),
    ];

    const esc = (v: string) => `"${v.replaceAll("\"", "\"\"")}"`;

    const body = rows
      .map((row) => {
        const cells: string[] = [
          String(row.testcase_id ?? ""),
          esc(String(row.query ?? "")),
          esc(String(row.actual_output ?? "")),
          esc(String(row.expected_output ?? "")),
          ...metricKeys.map((k) => {
            const v = row.metrics?.[k];
            return v !== null && v !== undefined ? String(v) : "";
          }),
          row.pass_status ? "PASS" : "FAIL",
        ];
        if (hasExpert) {
          const ep = expertMap.get(String(row.testcase_id));
          cells.push(ep !== undefined ? (ep ? "PASS" : "FAIL") : "");
          cells.push(ep !== undefined ? (row.pass_status === ep ? "O" : "X") : "");
        }
        return cells.join(",");
      })
      .join("\n");
    return `${headers.join(",")}\n${body}`;
  }, [evaluationSnapshot, expertResults]);

  const tabs: Array<{ key: EvalTabKey; label: string }> = [
    { key: "expert", label: "Agent 응답 수집" },
    { key: "auto", label: "자동 평가" },
    { key: "redteam", label: "보안 테스트 (RED팀)" },
  ];

  return (
    <div className="space-y-6">
      <PageHeader
        title="테스트 자동화 프레임워크 (M2)"
        description="테스트 실행 결과를 평가하고 분석합니다."
      />

      {/* 상위 탭 버튼 */}
      <div className="flex border-b border-gray-200">
        <button
          className={`px-4 py-2 text-sm font-medium ${
            pageTab === "evaluation"
              ? "border-b-2 border-blue-600 text-blue-600"
              : "text-gray-500 hover:text-gray-700"
          }`}
          onClick={() => setPageTab("evaluation")}
        >
          Agent 테스트
        </button>
        <button
          className={`px-4 py-2 text-sm font-medium ${
            pageTab === "performance"
              ? "border-b-2 border-blue-600 text-blue-600"
              : "text-gray-500 hover:text-gray-700"
          }`}
          onClick={() => setPageTab("performance")}
        >
          성능 평가
        </button>
        <button
          className={`px-4 py-2 text-sm font-medium ${
            pageTab === "kolas"
              ? "border-b-2 border-blue-600 text-blue-600"
              : "text-gray-500 hover:text-gray-700"
          }`}
          onClick={() => setPageTab("kolas")}
        >
          KOLAS 인증 측정
        </button>
      </div>

      {pageTab === "evaluation" ? (
      <>
      {/* 실험 선택은 실험에 묶인 탭 안에 둔다. KOLAS 인증 측정은 데이터셋·측정이 단위라 없다 */}
      <section className="space-y-2 rounded-lg border border-gray-200 p-4">
        <ExperimentSelector allowCreate={false} title="실험 선택" />
      </section>

      <SuiteSelector />

      {completedRuns.length > 0 && (
        <section className="space-y-2 rounded-lg border border-gray-200 p-4">
          <h2 className="text-lg font-semibold">이전 평가 기록</h2>
          <p className="text-sm text-gray-500">이전에 완료된 평가 결과를 불러올 수 있습니다.</p>
          <div className="flex items-center gap-2">
            <select
              aria-label="이전 평가 선택"
              className="w-full rounded border px-3 py-2 text-sm"
              value={currentRunId ?? ""}
              onChange={(e) => {
                if (e.target.value) void loadPreviousRun(e.target.value);
              }}
              disabled={isLoadingPrevious}
            >
              <option value="">평가 기록을 선택하세요</option>
              {completedRuns.map((r) => (
                <option key={r.id} value={r.id}>
                  {new Date(r.created_at).toLocaleString()} — {r.total_cases}건
                  {r.transferred_at ? " (M3 전달됨)" : ""}
                </option>
              ))}
            </select>
            {isLoadingPrevious && (
              <span className="text-sm text-blue-600">불러오는 중...</span>
            )}
          </div>
        </section>
      )}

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
          {activeTab === "expert" && (
            <div>
              <ExpertEvalTab selectedSuite={selectedSuite} />
            </div>
          )}

          {activeTab === "auto" && (
            <div>
              <AutoEvalTab
                agentEndpoint={TEST_AGENT_CHAT_URL}
                onRunCompletionChange={setRunCompletion}
              />

              {/*
                전문가 판정과의 비교(F1/Loss, 케이스별 전문가 판정·일치 컬럼)는
                M2 성능 평가 탭 전용이다. expertResults를 넘기지 않으면
                MetricCharts의 hasExpertData가 false가 되어 해당 UI가 노출되지 않는다.
                되살리려면 expertResults={expertResults} 를 다시 전달한다.
              */}
              <MetricCharts snapshot={evaluationSnapshot} />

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
          )}

          {activeTab === "redteam" && (
            <div>
              <RedTeamTab targetUrl={TEST_AGENT_CHAT_URL} />
            </div>
          )}
        </div>
      </div>
      </>
      ) : pageTab === "performance" ? (
        <>
          <section className="space-y-2 rounded-lg border border-gray-200 p-4">
            <ExperimentSelector allowCreate={false} title="실험 선택" />
          </section>
          <M2PerfEvaluationTab />
        </>
      ) : (
        <KolasTab />
      )}
    </div>
  );
}
