"use client";

import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import PageHeader from "@/components/layout/PageHeader";
import { LoadingSpinner } from "@/components/common/LoadingSpinner";
import { PipelineConfigForm } from "@/components/m3/PipelineConfigForm";
import { OptimizationRunner } from "@/components/m3/OptimizationRunner";
import { ResultsDashboard } from "@/components/m3/ResultsDashboard";
import { listExperiments } from "@/lib/api/experiments";
import {
  getPipelineRegistry,
  listExperimentSuites,
  getDataHints,
  listOptimizationRuns,
  getOptimizationReport,
} from "@/lib/api/m3";
import { listEvaluationRuns } from "@/lib/api/m2";
import { useM3Store } from "@/lib/store/m3Store";
import type { ModuleSelection, PipelineModule } from "@/lib/types/m3";
import {
  buildAutoRecommendationRows,
  buildCandidateSummaryRows,
} from "@/lib/utils/m3ConfigUtils";
import { ACTIVE_METRIC_KEYS } from "@/lib/constants/metricPresets";

// ---------- Constants ----------

/** M2 성능 평가와 동일한 프리셋을 쓴다 (lib/constants/metricPresets.ts). */
const ALL_METRICS = ACTIVE_METRIC_KEYS;

const DEFAULT_CHECKED_NODES = new Set(["retrieval", "prompt_maker", "generator"]);

const NODE_LABELS: Record<string, string> = {
  retrieval: "검색",
  prompt_maker: "프롬프트",
  generator: "생성",
  passage_reranker: "재순위",
  passage_augmenter: "증강",
  passage_filter: "필터",
  passage_compressor: "압축",
};

// ---------- Page Component ----------

export default function OptimizationPage() {
  const store = useM3Store();

  // ---------- Data Queries ----------

  const { data: experiments } = useQuery({
    queryKey: ["experiments"],
    queryFn: listExperiments,
  });

  const { data: registry, isLoading: registryLoading } = useQuery({
    queryKey: ["pipeline-registry"],
    queryFn: getPipelineRegistry,
  });

  const { data: suites } = useQuery({
    queryKey: ["experiment-suites", store.selectedExperimentId],
    queryFn: () => listExperimentSuites(store.selectedExperimentId!),
    enabled: !!store.selectedExperimentId,
  });

  const { data: dataHints } = useQuery({
    queryKey: ["data-hints", store.selectedExperimentId],
    queryFn: () => getDataHints(store.selectedExperimentId!),
    enabled: !!store.selectedExperimentId,
  });

  const { data: evaluationRuns } = useQuery({
    queryKey: ["evaluation-runs", store.selectedExperimentId],
    queryFn: () => listEvaluationRuns(store.selectedExperimentId!),
    enabled: !!store.selectedExperimentId,
  });

  const { data: optimizationRuns } = useQuery({
    queryKey: ["optimization-runs", store.selectedExperimentId],
    queryFn: () => listOptimizationRuns(store.selectedExperimentId!),
    enabled: !!store.selectedExperimentId,
  });

  const [isLoadingPreviousOpt, setIsLoadingPreviousOpt] = useState(false);

  const loadPreviousOptRun = async (runId: string) => {
    setIsLoadingPreviousOpt(true);
    try {
      store.setOptimizationComplete(runId);
    } finally {
      setIsLoadingPreviousOpt(false);
    }
  };

  // ---------- Derived State ----------

  // 선택된 suite에 대한 완료된 평가만 필터링
  const filteredEvaluationRuns = useMemo(() => {
    if (!evaluationRuns || !store.selectedSuiteId) return [];
    return evaluationRuns.filter(
      (r) =>
        r.suite_id === store.selectedSuiteId &&
        r.status === "completed" &&
        r.aggregate_metrics != null &&
        r.transferred_at != null
    );
  }, [evaluationRuns, store.selectedSuiteId]);

  // 선택된 suite의 평가에 연결된 완료된 최적화만 필터링
  const completedOptRuns = useMemo(() => {
    if (!optimizationRuns || filteredEvaluationRuns.length === 0) return [];
    const evalRunIds = new Set(filteredEvaluationRuns.map((r) => r.id));
    return optimizationRuns.filter(
      (r) => r.status === "completed" && r.evaluation_run_id != null && evalRunIds.has(r.evaluation_run_id)
    );
  }, [optimizationRuns, filteredEvaluationRuns]);

  // 선택된 평가의 aggregate_metrics
  const selectedEvalMetrics = useMemo(() => {
    if (!filteredEvaluationRuns || !store.selectedEvaluationRunId) return null;
    const run = filteredEvaluationRuns.find(
      (r) => r.id === store.selectedEvaluationRunId
    );
    return (run?.aggregate_metrics as Record<string, number> | null) ?? null;
  }, [filteredEvaluationRuns, store.selectedEvaluationRunId]);

  // 자동 추천 행
  const autoRecommendations = useMemo(
    () => buildAutoRecommendationRows(selectedEvalMetrics),
    [selectedEvalMetrics]
  );

  // 후보 요약
  const candidateSummary = useMemo(
    () => buildCandidateSummaryRows(store.nodeSelections),
    [store.nodeSelections]
  );

  // ---------- Effects ----------

  // data-hints로 Project Directory 자동 채움
  useEffect(() => {
    if (dataHints) {
      store.setPaths(
        dataHints.project_dir || store.projectDir,
        store.qaDataPath || dataHints.qa_data_path || "",
        store.corpusDataPath || dataHints.corpus_data_path || ""
      );
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [dataHints]);

  // TestSuite 선택 시 경로 자동 채움
  useEffect(() => {
    if (!store.selectedSuiteId || !suites) return;
    const suite = suites.find((s) => s.id === store.selectedSuiteId);
    if (suite) {
      const projectDir =
        dataHints?.project_dir ||
        store.projectDir ||
        `autorag/${store.selectedSuiteId}`;
      store.setPaths(
        projectDir,
        suite.artifact_path || "",
        suite.source_document_path || ""
      );
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [store.selectedSuiteId, suites, dataHints]);

  // registry 로드 시 또는 nodeSelections가 비었을 때 기본 노드 선택
  const nodeCount = Object.keys(store.nodeSelections).length;
  useEffect(() => {
    if (!registry || nodeCount > 0) return;
    const initial: Record<string, { modules: ModuleSelection[] }> = {};
    for (const [nodeType, modules] of Object.entries(registry.nodes)) {
      if (DEFAULT_CHECKED_NODES.has(nodeType)) {
        const available = modules.filter((m: PipelineModule) => m.is_available);
        const defaultModules = available.slice(0, 1);
        initial[nodeType] = {
          modules: defaultModules.map((m: PipelineModule) => ({
            module_type: m.module_type,
            parameters: Object.fromEntries(
              Object.entries(m.default_parameters).map(([k, v]) => [
                k,
                Array.isArray(v) ? v.join(", ") : String(v),
              ])
            ),
          })),
        };
      }
    }
    store.setNodeSelections(initial);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [registry, nodeCount]);

  // 평가 메트릭은 활성 프리셋 고정 — 화면의 체크박스가 disabled이므로
  // 스토어 값이 프리셋과 어긋나면(예: 예전 JSON 설정 업로드) 조용히 잘못된 값이
  // API로 나간다. 프리셋 밖 메트릭은 되돌리고, 기준 메트릭도 프리셋으로 좁힌다.
  const selectedMetrics = store.selectedMetrics;
  const objectiveMetrics = store.objectiveMetrics;
  const setSelectedMetrics = store.setSelectedMetrics;
  const setObjectiveMetrics = store.setObjectiveMetrics;
  useEffect(() => {
    const matchesPreset =
      selectedMetrics.length === ALL_METRICS.length &&
      ALL_METRICS.every((m) => selectedMetrics.includes(m));
    if (!matchesPreset) {
      setSelectedMetrics([...ALL_METRICS]);
    }
    if (objectiveMetrics) {
      const kept = objectiveMetrics.filter((m) => ALL_METRICS.includes(m));
      if (kept.length !== objectiveMetrics.length) {
        setObjectiveMetrics(kept.length > 0 ? kept : null);
      }
    }
  }, [selectedMetrics, objectiveMetrics, setSelectedMetrics, setObjectiveMetrics]);

  // ---------- Handlers ----------

  const handleExperimentChange = useCallback(
    (e: React.ChangeEvent<HTMLSelectElement>) => {
      store.setSelectedExperimentId(e.target.value || null);
    },
    [store]
  );

  const handleSuiteChange = useCallback(
    (e: React.ChangeEvent<HTMLSelectElement>) => {
      store.setSelectedSuiteId(e.target.value || null);
    },
    [store]
  );

  const handleEvalChange = useCallback(
    (e: React.ChangeEvent<HTMLSelectElement>) => {
      store.setSelectedEvaluationRunId(e.target.value || null);
    },
    [store]
  );

  const handleMetricToggle = useCallback(
    (metric: string, checked: boolean) => {
      if (checked) {
        store.setSelectedMetrics([...store.selectedMetrics, metric]);
      } else {
        store.setSelectedMetrics(
          store.selectedMetrics.filter((m) => m !== metric)
        );
        // 기준 메트릭에서도 체크 해제
        if (store.objectiveMetrics) {
          store.setObjectiveMetrics(
            store.objectiveMetrics.filter((m) => m !== metric)
          );
        }
      }
    },
    [store]
  );

  const handleObjectiveMetricToggle = useCallback(
    (metric: string, checked: boolean) => {
      const current = store.objectiveMetrics ?? [...store.selectedMetrics];
      if (checked) {
        store.setObjectiveMetrics([...current, metric]);
      } else {
        const next = current.filter((m) => m !== metric);
        store.setObjectiveMetrics(next.length > 0 ? next : null);
      }
    },
    [store]
  );

  // ---------- JSON 설정 업로드 ----------

  const jsonInputRef = useRef<HTMLInputElement>(null);
  const handleJsonUpload = useCallback(
    (e: React.ChangeEvent<HTMLInputElement>) => {
      const file = e.target.files?.[0];
      if (!file) return;
      const reader = new FileReader();
      reader.onload = (ev) => {
        try {
          // JSONC: 주석 제거 + trailing comma 정리
          const raw = (ev.target?.result as string)
            .replace(/\/\/.*$/gm, "")
            .replace(/\/\*[\s\S]*?\*\//g, "")
            .replace(/,\s*([}\]])/g, "$1");
          const json = JSON.parse(raw);

          // nodes 반영
          if (json.nodes && typeof json.nodes === "object") {
            const selections: Record<string, { modules: ModuleSelection[] }> = {};
            for (const [nodeType, nodeVal] of Object.entries(json.nodes)) {
              const node = nodeVal as { modules?: ModuleSelection[] };
              if (!registry?.nodes[nodeType]) {
                console.warn(`[M3 JSON] 알 수 없는 node_type: ${nodeType}`);
              }
              if (Array.isArray(node.modules)) {
                const validModules = node.modules.map((mod) => {
                  if (
                    registry?.nodes[nodeType] &&
                    !registry.nodes[nodeType].some(
                      (rm: PipelineModule) => rm.module_type === mod.module_type
                    )
                  ) {
                    console.warn(
                      `[M3 JSON] 알 수 없는 module_type: ${nodeType}/${mod.module_type}`
                    );
                  }
                  return {
                    module_type: mod.module_type,
                    parameters: mod.parameters ?? {},
                  };
                });
                selections[nodeType] = { modules: validModules };
              }
            }
            store.setNodeSelections(selections);
          }

          // metrics는 프리셋 고정이므로 JSON 값을 반영하지 않는다.
          // (화면의 평가 메트릭 체크박스가 disabled인데 JSON만 스토어를 덮어써서
          //  옛 메트릭으로 최적화가 돌아가던 문제)
          if (Array.isArray(json.metrics)) {
            const ignored = json.metrics.filter((m: string) => !ALL_METRICS.includes(m));
            if (ignored.length > 0) {
              console.warn(
                `[M3 JSON] 평가 메트릭은 프리셋(${ALL_METRICS.join(", ")}) 고정입니다. ` +
                  `무시된 메트릭: ${ignored.join(", ")}`
              );
            }
          }

          // objectiveMetrics 반영 (optional) — 프리셋에 있는 것만 남긴다
          if (json.objectiveMetrics !== undefined) {
            if (Array.isArray(json.objectiveMetrics)) {
              const kept = json.objectiveMetrics.filter((m: string) =>
                ALL_METRICS.includes(m)
              );
              store.setObjectiveMetrics(kept.length > 0 ? kept : null);
            } else {
              store.setObjectiveMetrics(null);
            }
          }
        } catch {
          alert("JSON 파일 파싱에 실패했습니다.");
        }
      };
      reader.readAsText(file);
      // 같은 파일 재선택 허용
      e.target.value = "";
    },
    [store, registry]
  );

  // ---------- Render ----------

  return (
    <div className="space-y-6">
      <PageHeader
        title="LLM/RAG 최적화 (M3)"
        description="RAG 파이프라인을 자동으로 최적화합니다."
      />

      <div className="px-1">
        <a
          href="/optimization/llm"
          className="inline-block rounded border border-blue-600 px-3 py-1.5 text-sm text-blue-700 hover:bg-blue-50"
        >
          LLM 트랙 최적화 (프롬프트·모델·effort 탐색) →
        </a>
      </div>

      <div className="space-y-6 px-1">
        {/* ===== 실험 선택 ===== */}
        <section className="space-y-3">
          <h3 className="text-lg font-semibold">실험 및 데이터 선택</h3>

          {/* 실험 드롭다운 */}
          <div>
            <label
              htmlFor="experiment-select"
              className="block text-sm font-medium text-gray-700 mb-1"
            >
              실험 선택
            </label>
            {experiments ? (
              <select
                id="experiment-select"
                aria-label="실험 선택"
                role="combobox"
                value={store.selectedExperimentId ?? ""}
                onChange={handleExperimentChange}
                className="w-full rounded border px-3 py-2 text-sm"
              >
                <option value="">실험을 선택하세요</option>
                {experiments.map((exp) => (
                  <option key={exp.id} value={exp.id}>
                    {exp.name}
                  </option>
                ))}
              </select>
            ) : (
              <div className="text-sm text-gray-400">로딩 중...</div>
            )}
          </div>

          {/* TestSuite 드롭다운 */}
          {store.selectedExperimentId && suites && (
            <div>
              <label
                htmlFor="suite-select"
                className="block text-sm font-medium text-gray-700 mb-1"
              >
                TestSuite 선택
              </label>
              {suites.length === 0 ? (
                <p className="text-sm text-gray-500">
                  등록된 TestSuite가 없습니다.
                </p>
              ) : (
                <select
                  id="suite-select"
                  aria-label="TestSuite 선택"
                  role="combobox"
                  value={store.selectedSuiteId ?? ""}
                  onChange={handleSuiteChange}
                  className="w-full rounded border px-3 py-2 text-sm"
                >
                  <option value="">TestSuite를 선택하세요</option>
                  {suites.map((s) => (
                    <option key={s.id} value={s.id}>
                      {s.name} ({s.total_cases}건)
                    </option>
                  ))}
                </select>
              )}
            </div>
          )}

          {/* 이전 최적화 기록 */}
          {store.selectedExperimentId && completedOptRuns.length > 0 && (
            <div>
              <label className="block text-sm font-medium text-gray-700 mb-1">
                이전 최적화 기록
              </label>
              <div className="flex items-center gap-2">
                <select
                  aria-label="이전 최적화 기록 선택"
                  className="w-full rounded border px-3 py-2 text-sm"
                  value={store.optimizationRunId ?? ""}
                  onChange={(e) => {
                    if (e.target.value) void loadPreviousOptRun(e.target.value);
                  }}
                  disabled={isLoadingPreviousOpt || store.isOptimizing}
                >
                  <option value="">이전 기록을 선택하세요</option>
                  {completedOptRuns.map((r) => (
                    <option key={r.id} value={r.id}>
                      {new Date(r.created_at).toLocaleString()}
                      {r.improvement_rate != null ? ` — 개선율 ${r.improvement_rate.toFixed(1)}%` : ""}
                    </option>
                  ))}
                </select>
                {isLoadingPreviousOpt && (
                  <span className="text-sm text-blue-600">불러오는 중...</span>
                )}
              </div>
            </div>
          )}

          {/* M2 baseline 평가 선택 */}
          {store.selectedSuiteId && evaluationRuns && (
            <div>
              <label
                htmlFor="eval-select"
                className="block text-sm font-medium text-gray-700 mb-1"
              >
                M2 baseline 평가 선택
              </label>
              {filteredEvaluationRuns.length === 0 ? (
                <p className="text-sm text-orange-600">
                  M2 평가 실행 후 &quot;M3로 전달&quot; 버튼을 눌러야 baseline 비교가 가능합니다
                </p>
              ) : (
                <select
                  id="eval-select"
                  aria-label="M2 baseline 평가 선택"
                  role="combobox"
                  value={store.selectedEvaluationRunId ?? ""}
                  onChange={handleEvalChange}
                  className="w-full rounded border px-3 py-2 text-sm"
                >
                  <option value="">비교 기준을 선택하세요</option>
                  {filteredEvaluationRuns.map((r) => {
                    let metricStr = "";
                    try {
                      const metrics = r.aggregate_metrics;
                      if (metrics && typeof metrics === "object" && !Array.isArray(metrics)) {
                        metricStr = Object.entries(metrics as Record<string, unknown>)
                          .filter(([k, v]) => k !== "security_redteam" && typeof v === "number")
                          .map(([k, v]) => `${k}: ${(v as number).toFixed(2)}`)
                          .join(" / ");
                      }
                    } catch { /* ignore */ }
                    return (
                      <option key={r.id} value={r.id}>
                        {new Date(r.created_at).toLocaleString()}{metricStr ? ` — ${metricStr}` : ""}
                      </option>
                    );
                  })}
                </select>
              )}
            </div>
          )}
        </section>

        {/* ===== 설정 섹션 ===== */}
        <>

            {/* ===== 파이프라인 노드 설정 (AC-2) ===== */}
            {registryLoading ? (
              <LoadingSpinner label="레지스트리 로딩 중..." />
            ) : (
              registry && (
                <PipelineConfigForm
                  registry={registry}
                  nodeSelections={store.nodeSelections}
                  onNodeSelectionsChange={store.setNodeSelections}
                  headerExtra={
                    <>
                      <button
                        type="button"
                        onClick={() => jsonInputRef.current?.click()}
                        disabled={store.isOptimizing}
                        className="rounded border border-gray-300 bg-white px-3 py-1 text-sm font-medium text-gray-700 hover:bg-gray-50 disabled:opacity-50 disabled:cursor-not-allowed"
                      >
                        JSON 설정 업로드
                      </button>
                      <input
                        ref={jsonInputRef}
                        type="file"
                        accept=".json,.jsonc"
                        className="hidden"
                        onChange={handleJsonUpload}
                      />
                    </>
                  }
                />
              )
            )}

            {/* ===== 평가 메트릭 + 기준 메트릭 (AC-3) ===== */}
            <section className="space-y-3">
              <h3 className="text-lg font-semibold">평가 메트릭</h3>
              <p className="text-sm text-gray-500">
                {ALL_METRICS.length}개 메트릭 고정 (평균 ≥ 0.7이면 Pass
                {ALL_METRICS.includes("semantic_similarity")
                  ? ", 단 Semantic Similarity ≥ 0.80"
                  : ""}
                )
              </p>
              <div className="flex flex-wrap gap-3">
                {ALL_METRICS.map((metric) => (
                  <label key={metric} className="flex items-center gap-1.5 text-sm opacity-80">
                    <input
                      type="checkbox"
                      role="checkbox"
                      aria-label={metric}
                      checked
                      disabled
                      className="h-4 w-4 rounded border-gray-300"
                    />
                    {metric}
                  </label>
                ))}
              </div>

              <div className="mt-3">
                <h4 className="text-sm font-medium text-gray-700 mb-1">
                  기준 메트릭 (objective metrics)
                </h4>
                <div className="flex flex-wrap gap-3">
                  {ALL_METRICS.map((metric) => {
                    const isEvalSelected = store.selectedMetrics.includes(metric);
                    const objMetrics = store.objectiveMetrics ?? store.selectedMetrics;
                    const isObjChecked = objMetrics.includes(metric);
                    return (
                      <label
                        key={`obj-${metric}`}
                        className={`flex items-center gap-1.5 text-xs ${!isEvalSelected ? "opacity-40" : ""}`}
                      >
                        <input
                          type="checkbox"
                          checked={isObjChecked}
                          disabled={!isEvalSelected}
                          onChange={(e) =>
                            handleObjectiveMetricToggle(metric, e.target.checked)
                          }
                          className="h-3.5 w-3.5 rounded border-gray-300"
                        />
                        <span>{metric}</span>
                      </label>
                    );
                  })}
                </div>
                <p className="text-xs text-gray-500 mt-1">
                  {store.objectiveMetrics === null
                    ? "현재 선택된 메트릭 전체가 기준으로 사용됩니다."
                    : store.objectiveMetrics.length === 0
                      ? "기준 메트릭 미선택 시 전체 평가 메트릭의 평균이 사용됩니다."
                      : null}
                </p>
              </div>
            </section>

            {/* ===== 필수 경로 (AC-5) ===== */}
            <section className="space-y-3">
              <h3 className="text-lg font-semibold">데이터 경로 설정</h3>
              <div>
                <label
                  htmlFor="project-dir"
                  className="block text-sm font-medium text-gray-700 mb-1"
                >
                  Project Directory
                </label>
                <input
                  id="project-dir"
                  aria-label="Project Directory"
                  type="text"
                  value={store.projectDir}
                  onChange={(e) =>
                    store.setPaths(e.target.value, store.qaDataPath, store.corpusDataPath)
                  }
                  className="w-full rounded border px-3 py-2 text-sm"
                  placeholder="/opt/autorag/projects/..."
                />
              </div>
              <div>
                <label
                  htmlFor="qa-data-path"
                  className="block text-sm font-medium text-gray-700 mb-1"
                >
                  QA Data Path
                </label>
                <input
                  id="qa-data-path"
                  aria-label="QA Data Path"
                  type="text"
                  value={store.qaDataPath}
                  onChange={(e) =>
                    store.setPaths(store.projectDir, e.target.value, store.corpusDataPath)
                  }
                  className="w-full rounded border px-3 py-2 text-sm"
                  placeholder="/s3/datasets/.../qa.parquet"
                />
              </div>
              <div>
                <label
                  htmlFor="corpus-data-path"
                  className="block text-sm font-medium text-gray-700 mb-1"
                >
                  Corpus Data Path
                </label>
                <input
                  id="corpus-data-path"
                  aria-label="Corpus Data Path"
                  type="text"
                  value={store.corpusDataPath}
                  onChange={(e) =>
                    store.setPaths(store.projectDir, store.qaDataPath, e.target.value)
                  }
                  className="w-full rounded border px-3 py-2 text-sm"
                  placeholder="/s3/datasets/.../corpus.parquet"
                />
              </div>
            </section>

            {/* ===== 비교 대상 요약 (AC-4 하단) ===== */}
            {store.selectedEvaluationRunId && candidateSummary.length > 0 && (
              <section className="space-y-3">
                <h3 className="text-lg font-semibold">비교 대상 요약</h3>
                <div className="flex gap-4">
                  <MetricCard
                    label="비교 노드"
                    value={String(candidateSummary.length)}
                  />
                  <MetricCard
                    label="평가 메트릭 수"
                    value={String(store.selectedMetrics.length)}
                  />
                  <MetricCard
                    label="기준 메트릭"
                    value={
                      store.objectiveMetrics
                        ? String(store.objectiveMetrics.length)
                        : String(store.selectedMetrics.length)
                    }
                  />
                </div>
                <table className="w-full text-sm border">
                  <thead>
                    <tr className="bg-gray-50">
                      <th className="px-3 py-2 text-left">노드</th>
                      <th className="px-3 py-2 text-left">후보 수</th>
                      <th className="px-3 py-2 text-left">모듈</th>
                    </tr>
                  </thead>
                  <tbody>
                    {candidateSummary.map((row) => (
                      <tr key={row.node_type} className="border-t">
                        <td className="px-3 py-2" data-node={row.node_type}>{row.node_type}</td>
                        <td className="px-3 py-2">{row.candidate_count}</td>
                        <td className="px-3 py-2 text-xs">{row.module_types}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </section>
            )}
        </>

        {/* ===== 최적화 실행 (AC-6, AC-7) ===== */}
        <section>
          <OptimizationRunner
            nodeSelections={store.nodeSelections}
            selectedMetrics={store.selectedMetrics}
            objectiveMetrics={store.objectiveMetrics}
            evaluationRunId={store.selectedEvaluationRunId}
            experimentId={store.selectedExperimentId}
            projectDir={store.projectDir}
            qaDataPath={store.qaDataPath}
            corpusDataPath={store.corpusDataPath}
          />
        </section>

        {/* ===== 최적화 결과 (FE-5.2) ===== */}
        {store.optimizationRunId && (
          <section className="space-y-4">
            <hr className="border-gray-200" />
            <h3 className="text-lg font-semibold">최적화 결과</h3>
            <ResultsDashboard optimizationRunId={store.optimizationRunId} />
          </section>
        )}
      </div>
    </div>
  );
}

// ---------- MetricCard ----------

export function MetricCard({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded border bg-white px-4 py-3 text-center min-w-[120px]">
      <div className="text-2xl font-bold text-blue-600">{value}</div>
      <div className="text-xs text-gray-500 mt-1">{label}</div>
    </div>
  );
}
