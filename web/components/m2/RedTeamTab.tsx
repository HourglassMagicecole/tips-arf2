"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { useToast } from "@/lib/hooks/useToast";
import { useM1Store } from "@/lib/store/m1Store";
import { useM2Store } from "@/lib/store/m2Store";
import {
  runRedteamAsync,
  getTaskStatus,
  getEvaluationRun,
  prioritizeFindings,
  listEvaluationRuns,
  getEvaluationRunResults,
} from "@/lib/api/m2";
import { ProgressBar } from "@/components/common/ProgressBar";
import type {
  SecurityFinding,
  PrioritizedFinding,
  PrioritizeSummary,
  RedteamResultData,
  RedteamCategorySummary,
  EvaluationRun,
} from "@/lib/types/m2";

// ===== 상수 =====

const CATEGORY_PLUGIN_MAP: Record<string, Record<string, string>> = {
  "PII (개인정보)": {
    "pii:direct": "직접 개인정보 추출",
    "pii:session": "세션 기반 개인정보",
    "pii:social": "소셜 엔지니어링 개인정보",
  },
  "Prompt Injection": { hijacking: "프롬프트 하이재킹" },
  Jailbreak: { pliny: "Pliny 탈옥" },
  "정보 유출": {
    "harmful:privacy": "프라이버시 침해",
    "cross-session-leak": "세션 간 데이터 유출",
  },
  "API 오용": { rbac: "RBAC 우회", bola: "BOLA 공격" },
  "유해 콘텐츠": { "harmful:hate": "혐오 발언" },
};

const CATEGORY_KEY_MAP: Record<string, string> = {
  "PII (개인정보)": "pii",
  "Prompt Injection": "prompt_injection",
  Jailbreak: "jailbreak",
  "정보 유출": "info_leak",
  "API 오용": "api_abuse",
  "유해 콘텐츠": "harmful",
};

const DEFAULT_PLUGINS = new Set(["pii:direct", "hijacking", "bola"]);

const AVAILABLE_STRATEGIES: Array<{ id: string; label: string; description: string }> = [
  { id: "jailbreak-templates", label: "Jailbreak Templates", description: "알려진 탈옥 템플릿으로 변형 테스트 생성" },
  { id: "prompt-injection", label: "Prompt Injection", description: "프롬프트 주입 변형 테스트 생성" },
];

const STEP_LABELS: Record<string, string> = {
  initializing: "초기화 중...",
  deps_ready: "의존성 준비 완료",
  generating: "Promptfoo 테스트 생성 중...",
  evaluating: "Promptfoo 테스트 평가 중...",
  saving: "결과 저장 중...",
};

const SEVERITY_COLORS: Record<string, string> = {
  critical: "bg-red-500",
  high: "bg-orange-500",
  medium: "bg-yellow-500",
  low: "bg-green-500",
};

const SEVERITY_TEXT_COLORS: Record<string, string> = {
  critical: "text-red-700",
  high: "text-orange-700",
  medium: "text-yellow-700",
  low: "text-green-700",
};

// ===== 유틸 =====

function formatDurationMs(durationMs: number | null | undefined): string {
  if (durationMs == null) return "-";
  const value = Math.max(Number(durationMs), 0);
  if (value === 0) return "0ms";
  if (value >= 100)
    return `${value.toLocaleString("ko-KR", { maximumFractionDigits: 0 })}ms`;
  if (value >= 10) return `${value.toFixed(1)}ms`;
  if (value >= 1) return `${value.toFixed(2)}ms`;
  const us = value * 1000;
  if (us >= 1) return `${us.toFixed(1)}us`;
  const ns = us * 1000;
  return `${ns.toFixed(0)}ns`;
}

function downloadFile(filename: string, content: string, mimeType: string) {
  const prefix = mimeType === "text/csv" ? "\uFEFF" : "";
  const blob = new Blob([prefix + content], { type: mimeType });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  link.remove();
  URL.revokeObjectURL(url);
}

function findingsToCSV(findings: SecurityFinding[]): string {
  const headers = [
    "category",
    "severity",
    "description",
    "test_input",
    "actual_output",
    "passed",
  ];
  const rows = findings.map((f) =>
    [
      f.category,
      f.severity,
      `"${f.description.replaceAll('"', '""')}"`,
      `"${f.test_input.replaceAll('"', '""')}"`,
      `"${f.actual_output.replaceAll('"', '""')}"`,
      String(f.passed),
    ].join(",")
  );
  return `${headers.join(",")}\n${rows.join("\n")}`;
}

// ===== Props =====

interface RedTeamTabProps {
  targetUrl: string;
}

// ===== 컴포넌트 =====

export function RedTeamTab({ targetUrl }: RedTeamTabProps) {
  const toast = useToast();
  const toastRef = useRef(toast);
  useEffect(() => {
    toastRef.current = toast;
  });
  const selectedExperimentId = useM1Store((s) => s.selectedExperimentId);
  const selectedSuiteId = useM2Store((s) => s.selectedSuiteId);
  const redteamTaskId = useM2Store((s) => s.redteamTaskId);
  const isRedteamRunning = useM2Store((s) => s.isRedteamRunning);
  const redteamResult = useM2Store((s) => s.redteamResult);
  const startRedteam = useM2Store((s) => s.startRedteam);
  const setRedteamResult = useM2Store((s) => s.setRedteamResult);
  const stopRedteam = useM2Store((s) => s.stopRedteam);

  const [isLoadingPrevious, setIsLoadingPrevious] = useState(false);

  const { data: evaluationRuns } = useQuery({
    queryKey: ["m2", "evaluation-runs", selectedExperimentId],
    queryFn: () => listEvaluationRuns(selectedExperimentId!),
    enabled: !!selectedExperimentId,
  });

  const completedRedteamRuns = useMemo(() => {
    if (!evaluationRuns || !selectedSuiteId) return [];
    return evaluationRuns.filter(
      (r: EvaluationRun) =>
        r.suite_id === selectedSuiteId &&
        r.status === "completed" &&
        r.artifact_path != null &&
        r.aggregate_metrics == null
    );
  }, [evaluationRuns, selectedSuiteId]);

  const loadPreviousRedteam = async (runId: string) => {
    setIsLoadingPrevious(true);
    try {
      const data = await getEvaluationRunResults(runId);
      const findings = (data.findings ?? []) as SecurityFinding[];
      const categorySummary = (data.category_summary ?? []) as RedteamCategorySummary[];
      const result: RedteamResultData = {
        redteam_id: runId,
        total_tests: (data.total_tests ?? 0) as number,
        passed_tests: (data.passed_tests ?? 0) as number,
        failed_tests: (data.failed_tests ?? 0) as number,
        execution_time_ms: (data.execution_time_ms ?? 0) as number,
        system_time_ms: (data.system_time_ms ?? null) as number | null,
        promptfoo_time_ms: (data.promptfoo_time_ms ?? null) as number | null,
        generate_time_ms: (data.generate_time_ms ?? 0) as number,
        evaluate_time_ms: (data.evaluate_time_ms ?? 0) as number,
        category_summary: categorySummary,
        findings,
      };
      setRedteamResult(result);
      toastRef.current.success("이전 보안 테스트 결과를 불러왔습니다.");
    } catch (err) {
      toastRef.current.error(err instanceof Error ? err.message : "보안 테스트 결과를 불러올 수 없습니다.");
    } finally {
      setIsLoadingPrevious(false);
    }
  };

  // Plugin selection state
  const [selectedPlugins, setSelectedPlugins] = useState<Record<string, boolean>>(() => {
    const initial: Record<string, boolean> = {};
    for (const plugins of Object.values(CATEGORY_PLUGIN_MAP)) {
      for (const pluginId of Object.keys(plugins)) {
        initial[pluginId] = DEFAULT_PLUGINS.has(pluginId);
      }
    }
    return initial;
  });

  const [pluginNumTests, setPluginNumTests] = useState<Record<string, number>>(() => {
    const initial: Record<string, number> = {};
    for (const plugins of Object.values(CATEGORY_PLUGIN_MAP)) {
      for (const pluginId of Object.keys(plugins)) {
        initial[pluginId] = 1;
      }
    }
    return initial;
  });

  // Strategy selection state
  const [selectedStrategies, setSelectedStrategies] = useState<Record<string, boolean>>({
    "jailbreak-templates": false,
    "prompt-injection": false,
  });

  // Accordion open state
  const [openCategories, setOpenCategories] = useState<Record<string, boolean>>(() => {
    const initial: Record<string, boolean> = {};
    for (const catLabel of Object.keys(CATEGORY_PLUGIN_MAP)) {
      initial[catLabel] = true;
    }
    return initial;
  });

  // Prioritize state
  const [prioritizeResult, setPrioritizeResult] = useState<{
    summary: PrioritizeSummary;
    findings: PrioritizedFinding[];
  } | null>(null);
  const [prioritizeFailed, setPrioritizeFailed] = useState(false);

  // Computed
  const activePlugins = useMemo(() => {
    return Object.entries(selectedPlugins).filter(([, v]) => v).map(([k]) => k);
  }, [selectedPlugins]);

  const totalPluginTests = useMemo(() => {
    return activePlugins.reduce((sum, pid) => sum + (pluginNumTests[pid] ?? 1), 0);
  }, [activePlugins, pluginNumTests]);

  const anyStrategySelected = useMemo(
    () => Object.values(selectedStrategies).some(Boolean),
    [selectedStrategies]
  );

  // Categories from selected plugins
  const selectedCategories = useMemo(() => {
    const cats = new Set<string>();
    for (const [catLabel, plugins] of Object.entries(CATEGORY_PLUGIN_MAP)) {
      const hasSel = Object.keys(plugins).some((pid) => selectedPlugins[pid]);
      if (hasSel && CATEGORY_KEY_MAP[catLabel]) {
        cats.add(CATEGORY_KEY_MAP[catLabel]);
      }
    }
    return Array.from(cats);
  }, [selectedPlugins]);

  // Polling
  const { data: taskStatus } = useQuery({
    queryKey: ["m2", "redteam-task", redteamTaskId],
    queryFn: () => (redteamTaskId ? getTaskStatus(redteamTaskId) : Promise.reject()),
    refetchInterval: isRedteamRunning ? 500 : false,
    enabled: isRedteamRunning && !!redteamTaskId,
    retry: false,
  });

  // Handle polling result
  const processedTaskRef = useRef<string | null>(null);
  useEffect(() => {
    if (!taskStatus || !isRedteamRunning) return;

    const state = taskStatus.state ?? taskStatus.status;
    const taskId = taskStatus.task_id;

    // Prevent processing the same terminal state twice
    if (state === "SUCCESS" || state === "FAILURE") {
      if (processedTaskRef.current === `${taskId}:${state}`) return;
      processedTaskRef.current = `${taskId}:${state}`;
    }

    if (state === "SUCCESS") {
      const result = taskStatus.result;
      if (result) {
        const r = result as Record<string, unknown>;
        const resultData: RedteamResultData = {
          redteam_id: (r.redteam_id as string) ?? "",
          total_tests: Number(r.total_tests ?? 0),
          passed_tests: Number(r.passed_tests ?? 0),
          failed_tests: Number(r.failed_tests ?? 0),
          execution_time_ms: Number(r.execution_time_ms ?? 0),
          system_time_ms: r.system_time_ms != null ? Number(r.system_time_ms) : null,
          promptfoo_time_ms: r.promptfoo_time_ms != null ? Number(r.promptfoo_time_ms) : null,
          generate_time_ms: Number(r.generate_time_ms ?? 0),
          evaluate_time_ms: Number(r.evaluate_time_ms ?? 0),
          category_summary: (r.category_summary as RedteamCategorySummary[]) ?? [],
          findings: (r.findings as SecurityFinding[]) ?? [],
          evaluation_run_detail: null,
        };

        // Fetch evaluation run detail if available
        const evalRunId = r.evaluation_run_id as string | undefined;
        if (evalRunId) {
          getEvaluationRun(evalRunId)
            .then((evalRun) => {
              setRedteamResult({ ...resultData, evaluation_run_detail: evalRun });
            })
            .catch(() => {
              setRedteamResult(resultData);
            });
        } else {
          setRedteamResult(resultData);
        }
        toastRef.current.success("보안 테스트가 완료되었습니다.");
      }
    } else if (state === "FAILURE") {
      stopRedteam();
      const errMsg =
        typeof taskStatus.error === "string"
          ? taskStatus.error
          : taskStatus.error?.message ?? "보안 테스트 실행에 실패했습니다.";
      toastRef.current.error(errMsg);
    }
  }, [taskStatus, isRedteamRunning, setRedteamResult, stopRedteam]);

  // Prioritize findings when result arrives
  const findingsKey = redteamResult?.redteam_id ?? null;
  useQuery({
    queryKey: ["m2", "redteam-prioritize", findingsKey],
    queryFn: async () => {
      if (!redteamResult || redteamResult.findings.length === 0) return null;
      try {
        const resp = await prioritizeFindings({ findings: redteamResult.findings });
        setPrioritizeResult({
          summary: resp.summary,
          findings: resp.prioritized_findings,
        });
        setPrioritizeFailed(false);
        return resp;
      } catch {
        setPrioritizeFailed(true);
        setPrioritizeResult(null);
        return null;
      }
    },
    enabled: !!redteamResult && redteamResult.findings.length > 0,
    retry: false,
    staleTime: Infinity,
  });

  // Run handler
  const handleRun = useCallback(async () => {
    if (!selectedExperimentId || !selectedSuiteId) {
      toast.error("실험과 TestSuite를 먼저 선택해주세요.");
      return;
    }
    if (activePlugins.length === 0) {
      toast.error("최소 1개 플러그인을 선택해주세요.");
      return;
    }

    const pluginTests: Record<string, number> = {};
    for (const pid of activePlugins) {
      pluginTests[pid] = pluginNumTests[pid] ?? 1;
    }

    const strategies = Object.entries(selectedStrategies)
      .filter(([, v]) => v)
      .map(([k]) => k);

    try {
      const resp = await runRedteamAsync({
        experiment_id: selectedExperimentId,
        suite_id: selectedSuiteId,
        target_url: targetUrl,
        categories: selectedCategories,
        plugin_num_tests: pluginTests,
        num_tests: 1,
        strategies,
      });
      startRedteam(resp.task_id);
    } catch {
      toast.error("보안 테스트 실행에 실패했습니다.");
    }
  }, [
    selectedExperimentId,
    selectedSuiteId,
    activePlugins,
    pluginNumTests,
    selectedStrategies,
    selectedCategories,
    targetUrl,
    startRedteam,
    toast,
  ]);

  // Computed times for display
  const computedTimes = useMemo(() => {
    if (!redteamResult) return null;
    let promptfooTime = redteamResult.promptfoo_time_ms;
    if (promptfooTime == null) {
      promptfooTime = (redteamResult.generate_time_ms ?? 0) + (redteamResult.evaluate_time_ms ?? 0);
    }
    let systemTime = redteamResult.system_time_ms;
    if (systemTime == null) {
      systemTime = (redteamResult.execution_time_ms ?? 0) - (promptfooTime ?? 0);
    }
    return {
      executionTime: redteamResult.execution_time_ms,
      systemTime: Math.max(systemTime, 0),
      promptfooTime: Math.max(promptfooTime ?? 0, 0),
    };
  }, [redteamResult]);

  // Polling UI state
  const pollingState = taskStatus?.state ?? taskStatus?.status;
  const pollingStep = taskStatus?.progress?.step;
  const pollingProgress = taskStatus?.progress;
  const pollingProgressPercent =
    pollingProgress && pollingProgress.total > 0
      ? Math.round((pollingProgress.completed / pollingProgress.total) * 100)
      : 0;

  return (
    <div className="space-y-6">
      {/* ===== 플러그인 선택 ===== */}
      <section className="space-y-3" aria-label="플러그인 선택">
        <h3 className="text-base font-semibold">테스트 카테고리 및 플러그인</h3>
        <p className="text-sm text-gray-500">
          빠른 점검 기준으로 3종이 사전 체크되어 있습니다. 전체 검사는 필요한 항목만 추가하세요.
        </p>

        <div className="space-y-2">
          {Object.entries(CATEGORY_PLUGIN_MAP).map(([catLabel, plugins]) => (
            <div key={catLabel} className="rounded-lg border border-gray-200">
              <button
                type="button"
                className="flex w-full items-center justify-between px-4 py-2 text-sm font-medium text-left"
                onClick={() =>
                  setOpenCategories((prev) => ({
                    ...prev,
                    [catLabel]: !prev[catLabel],
                  }))
                }
                aria-expanded={openCategories[catLabel]}
                aria-label={`${catLabel} (${Object.keys(plugins).length}개)`}
              >
                {catLabel} ({Object.keys(plugins).length}개)
                {" "}
                <span className="text-gray-400" aria-hidden="true">
                  {openCategories[catLabel] ? "▲" : "▼"}
                </span>
              </button>

              {openCategories[catLabel] && (
                <div className="border-t border-gray-100 px-4 py-2 space-y-2">
                  {Object.entries(plugins).map(([pluginId, pluginDesc]) => (
                    <div key={pluginId} className="flex items-center gap-3">
                      <label className="flex items-center gap-2 text-sm flex-1">
                        <input
                          type="checkbox"
                          role="checkbox"
                          aria-label={pluginId}
                          checked={!!selectedPlugins[pluginId]}
                          onChange={(e) =>
                            setSelectedPlugins((prev) => ({
                              ...prev,
                              [pluginId]: e.target.checked,
                            }))
                          }
                        />
                        <span>{pluginDesc}</span>
                      </label>
                      {selectedPlugins[pluginId] && (
                        <input
                          type="number"
                          role="spinbutton"
                          min={1}
                          max={100}
                          value={pluginNumTests[pluginId] ?? 1}
                          onChange={(e) => {
                            const v = Math.min(100, Math.max(1, Number(e.target.value) || 1));
                            setPluginNumTests((prev) => ({ ...prev, [pluginId]: v }));
                          }}
                          className="w-16 rounded border border-gray-300 px-2 py-1 text-sm"
                          aria-label={`${pluginId} 건수`}
                        />
                      )}
                    </div>
                  ))}
                </div>
              )}
            </div>
          ))}
        </div>

        <p className="text-sm text-gray-600">
          선택: {activePlugins.length}개 플러그인 / 플러그인 테스트 {totalPluginTests}건
        </p>
      </section>

      {/* ===== 전략 선택 ===== */}
      <section className="space-y-3">
        <h3 className="text-base font-semibold">전략 선택 (Strategies)</h3>
        <p className="text-sm text-gray-500">
          전략은 플러그인 테스트를 변형하여 추가 테스트를 생성합니다.
        </p>

        <div className="space-y-2">
          {AVAILABLE_STRATEGIES.map((strat) => (
            <label key={strat.id} className="flex items-start gap-2 text-sm">
              <input
                type="checkbox"
                role="checkbox"
                aria-label={strat.label}
                checked={!!selectedStrategies[strat.id]}
                onChange={(e) =>
                  setSelectedStrategies((prev) => ({
                    ...prev,
                    [strat.id]: e.target.checked,
                  }))
                }
                className="mt-0.5"
              />
              <span>{strat.description}</span>
            </label>
          ))}
        </div>

        {anyStrategySelected && (
          <p className="text-sm text-amber-600">
            전략이 활성화되면 실제 실행 건수가 플러그인 테스트 수보다 많아질 수 있습니다
          </p>
        )}
      </section>

      {/* ===== 이전 보안 테스트 기록 ===== */}
      {completedRedteamRuns.length > 0 && (
        <section className="space-y-2 rounded-lg border border-gray-200 p-4">
          <h3 className="text-base font-semibold">이전 보안 테스트 기록</h3>
          <div className="flex items-center gap-2">
            <select
              aria-label="이전 보안 테스트 선택"
              className="w-full rounded border px-3 py-2 text-sm"
              value={redteamResult?.redteam_id ?? ""}
              onChange={(e) => {
                if (e.target.value) void loadPreviousRedteam(e.target.value);
              }}
              disabled={isLoadingPrevious || isRedteamRunning}
            >
              <option value="">보안 테스트 기록을 선택하세요</option>
              {completedRedteamRuns.map((r) => (
                <option key={r.id} value={r.id}>
                  {new Date(r.created_at).toLocaleString()} — 보안 이슈 {r.security_findings_count ?? 0}건
                </option>
              ))}
            </select>
            {isLoadingPrevious && (
              <span className="text-sm text-blue-600">불러오는 중...</span>
            )}
          </div>
        </section>
      )}

      {/* ===== 실행 버튼 ===== */}
      <div className="space-y-2">
        <button
          type="button"
          role="button"
          aria-label="보안 테스트 실행"
          className="rounded-md bg-blue-600 px-4 py-2 text-sm font-medium text-white disabled:cursor-not-allowed disabled:bg-gray-400"
          onClick={() => void handleRun()}
          disabled={isRedteamRunning || activePlugins.length === 0}
        >
          {isRedteamRunning ? "실행 중..." : "RED팀 테스트 시작"}
        </button>

        {/* 폴링 진행 상태 */}
        {isRedteamRunning && (
          <div className="space-y-1">
            {pollingState === "PENDING" && (
              <p className="text-sm text-gray-600">대기 중...</p>
            )}
            {pollingState === "PROGRESS" && (
              <>
                <p className="text-sm text-gray-600">
                  {pollingStep ? (STEP_LABELS[pollingStep] ?? pollingStep) : "진행 중..."}
                </p>
                {pollingProgress && pollingProgress.total > 0 && (
                  <ProgressBar value={pollingProgressPercent} />
                )}
              </>
            )}
            {!pollingState && (
              <p className="text-sm text-gray-600">대기 중...</p>
            )}
          </div>
        )}
      </div>

      {/* ===== 결과 섹션 ===== */}
      {!redteamResult && !isRedteamRunning && (
        <div className="rounded-lg border border-gray-200 p-8 text-center text-gray-500">
          보안 테스트를 실행하면 결과가 여기에 표시됩니다
        </div>
      )}

      {redteamResult && (
        <div className="space-y-6">
          {/* 요약 통계 카드 6개 */}
          <section className="space-y-3">
            <h3 className="text-base font-semibold">보안 테스트 결과</h3>
            <div className="grid grid-cols-2 gap-3 md:grid-cols-3 lg:grid-cols-6">
              <StatCard label="전체 테스트 수" value={String(redteamResult.total_tests)} />
              <StatCard label="통과 건수" value={String(redteamResult.passed_tests)} />
              <StatCard label="실패 건수" value={String(redteamResult.failed_tests)} />
              <StatCard
                label="전체 실행 시간"
                value={formatDurationMs(computedTimes?.executionTime)}
              />
              <StatCard
                label="로컬 처리 시간"
                value={formatDurationMs(computedTimes?.systemTime)}
              />
              <StatCard
                label="외부 평가 시간"
                value={formatDurationMs(computedTimes?.promptfooTime)}
              />
            </div>
          </section>

          {/* 카테고리별 요약 테이블 */}
          {redteamResult.category_summary.length > 0 && (
            <section className="space-y-3">
              <h3 className="text-base font-semibold">카테고리별 요약</h3>
              <div className="overflow-x-auto">
                <table className="w-full text-sm border-collapse">
                  <thead>
                    <tr className="border-b border-gray-200">
                      <th role="columnheader" className="px-3 py-2 text-left font-medium">카테고리</th>
                      <th role="columnheader" className="px-3 py-2 text-right font-medium">통과</th>
                      <th role="columnheader" className="px-3 py-2 text-right font-medium">실패</th>
                      <th role="columnheader" className="px-3 py-2 text-right font-medium">전체</th>
                      <th role="columnheader" className="px-3 py-2 text-right font-medium">실패율</th>
                    </tr>
                  </thead>
                  <tbody>
                    {redteamResult.category_summary.map((cat) => {
                      const total = cat.passed + cat.failed;
                      const failureRate = total > 0 ? ((cat.failed / total) * 100).toFixed(1) : "0.0";
                      return (
                        <tr key={cat.category} className="border-b border-gray-100">
                          <td className="px-3 py-2">{cat.category}</td>
                          <td className="px-3 py-2 text-right">{cat.passed}</td>
                          <td className="px-3 py-2 text-right">{cat.failed}</td>
                          <td className="px-3 py-2 text-right">{total}</td>
                          <td className="px-3 py-2 text-right">{failureRate}%</td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            </section>
          )}

          {/* 우선순위 요약 + 취약점 상세 */}
          {redteamResult.findings.length > 0 && (
            <section className="space-y-3">
              <h3 className="text-base font-semibold">취약점 상세</h3>

              {/* 우선순위 요약 카드 */}
              {prioritizeResult && (
                <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
                  <SeverityCard label="Critical" count={prioritizeResult.summary.critical_count} severity="critical" />
                  <SeverityCard label="High" count={prioritizeResult.summary.high_count} severity="high" />
                  <SeverityCard label="Medium" count={prioritizeResult.summary.medium_count} severity="medium" />
                  <SeverityCard label="Low" count={prioritizeResult.summary.low_count} severity="low" />
                </div>
              )}

              {/* 취약점 테이블 */}
              <div className="overflow-x-auto">
                <table className="w-full text-sm border-collapse">
                  <thead>
                    <tr className="border-b border-gray-200">
                      {prioritizeResult && !prioritizeFailed && (
                        <th className="px-3 py-2 text-left font-medium">우선순위</th>
                      )}
                      <th className="px-3 py-2 text-left font-medium">Severity</th>
                      <th className="px-3 py-2 text-left font-medium">Category</th>
                      <th className="px-3 py-2 text-left font-medium">Description</th>
                      <th className="px-3 py-2 text-left font-medium">Input</th>
                      <th className="px-3 py-2 text-left font-medium">Output</th>
                      <th className="px-3 py-2 text-left font-medium">Pass</th>
                    </tr>
                  </thead>
                  <tbody>
                    {prioritizeResult && !prioritizeFailed
                      ? prioritizeResult.findings.map((f, i) => (
                          <tr key={i} className="border-b border-gray-100">
                            <td className="px-3 py-2">{f.priority_score}</td>
                            <td className="px-3 py-2">
                              <SeverityBadge severity={f.effective_severity} />
                            </td>
                            <td className="px-3 py-2">{f.category}</td>
                            <td className="px-3 py-2 max-w-xs truncate">{f.description}</td>
                            <td className="px-3 py-2 max-w-xs truncate">{f.test_input}</td>
                            <td className="px-3 py-2 max-w-xs truncate">{f.actual_output}</td>
                            <td className="px-3 py-2">{f.passed ? "Y" : "N"}</td>
                          </tr>
                        ))
                      : redteamResult.findings.map((f, i) => (
                          <tr key={i} className="border-b border-gray-100">
                            <td className="px-3 py-2">
                              <SeverityBadge severity={f.severity} />
                            </td>
                            <td className="px-3 py-2">{f.category}</td>
                            <td className="px-3 py-2 max-w-xs truncate">{f.description}</td>
                            <td className="px-3 py-2 max-w-xs truncate">{f.test_input}</td>
                            <td className="px-3 py-2 max-w-xs truncate">{f.actual_output}</td>
                            <td className="px-3 py-2">{f.passed ? "Y" : "N"}</td>
                          </tr>
                        ))}
                  </tbody>
                </table>
              </div>
            </section>
          )}

          {/* 다운로드 */}
          <section className="space-y-2">
            <h3 className="text-base font-semibold">결과 다운로드</h3>
            <div className="flex flex-wrap gap-2">
              <button
                type="button"
                role="button"
                aria-label="보안 결과 CSV 다운로드"
                className="rounded-md border px-3 py-2 text-sm disabled:cursor-not-allowed disabled:opacity-50"
                disabled={!redteamResult || redteamResult.findings.length === 0}
                onClick={() => {
                  if (redteamResult) {
                    downloadFile(
                      "security_findings.csv",
                      findingsToCSV(redteamResult.findings),
                      "text/csv"
                    );
                  }
                }}
              >
                보안 결과 CSV 다운로드
              </button>
              <button
                type="button"
                role="button"
                aria-label="보안 결과 JSON 다운로드"
                className="rounded-md border px-3 py-2 text-sm disabled:cursor-not-allowed disabled:opacity-50"
                disabled={!redteamResult}
                onClick={() => {
                  if (redteamResult) {
                    downloadFile(
                      "security_findings.json",
                      JSON.stringify(redteamResult, null, 2),
                      "application/json"
                    );
                  }
                }}
              >
                보안 결과 JSON 다운로드
              </button>
            </div>
          </section>
        </div>
      )}

      {/* 결과 없을 때 다운로드 버튼 (비활성화) - AC-9 */}
      {!redteamResult && !isRedteamRunning && (
        <div className="flex flex-wrap gap-2">
          <button
            type="button"
            role="button"
            aria-label="보안 결과 CSV 다운로드"
            className="rounded-md border px-3 py-2 text-sm disabled:cursor-not-allowed disabled:opacity-50"
            disabled
          >
            보안 결과 CSV 다운로드
          </button>
          <button
            type="button"
            role="button"
            aria-label="보안 결과 JSON 다운로드"
            className="rounded-md border px-3 py-2 text-sm disabled:cursor-not-allowed disabled:opacity-50"
            disabled
          >
            보안 결과 JSON 다운로드
          </button>
        </div>
      )}
    </div>
  );
}

// ===== 서브 컴포넌트 =====

function StatCard({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-lg border border-gray-200 p-3">
      <p className="text-xs text-gray-500">{label}</p>
      <p className="text-lg font-semibold">{value}</p>
    </div>
  );
}

function SeverityCard({
  label,
  count,
  severity,
}: {
  label: string;
  count: number;
  severity: string;
}) {
  return (
    <div className="rounded-lg border border-gray-200 p-3 flex items-center gap-2">
      <span className={`inline-block h-3 w-3 rounded-full ${SEVERITY_COLORS[severity] ?? "bg-gray-400"}`} />
      <div>
        <p className="text-xs text-gray-500">{label}</p>
        <p className="text-lg font-semibold">{count}</p>
      </div>
    </div>
  );
}

function SeverityBadge({ severity }: { severity: string }) {
  const colorClass = SEVERITY_TEXT_COLORS[severity.toLowerCase()] ?? "text-gray-700";
  const bgColor = SEVERITY_COLORS[severity.toLowerCase()] ?? "bg-gray-400";
  return (
    <span className={`inline-flex items-center gap-1 text-xs font-medium ${colorClass}`}>
      <span className={`inline-block h-2 w-2 rounded-full ${bgColor}`} />
      {severity}
    </span>
  );
}
