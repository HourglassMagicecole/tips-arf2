"use client";

import { useState, useCallback, useMemo, useEffect, useRef } from "react";
import PageHeader from "@/components/layout/PageHeader";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { useScoringStore } from "@/lib/store/scoringStore";
import {
  METRIC_DEFINITIONS,
  calcStats,
  calcTotalScore,
  getDefinitionsByModule,
} from "@/lib/utils/scoringUtils";
import { MetricCard } from "@/components/scoring/MetricCard";
import { MetricTrendChart } from "@/components/scoring/MetricTrendChart";

import { MetricStatsTable } from "@/components/scoring/MetricStatsTable";
import { ScoringOverview } from "@/components/scoring/ScoringOverview";
import { ReportDownload } from "@/components/scoring/ReportDownload";
import { MeasurementProgressBar } from "@/components/scoring/MeasurementProgressBar";
import { ConfirmDialog } from "@/components/common/ConfirmDialog";
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
  DialogDescription,
  DialogFooter,
} from "@/components/ui/dialog";
import { ToastProvider } from "@/components/common/ToastProvider";
import { runPipelineMeasurement, cleanupMeasurementData } from "@/lib/utils/scoringRunner";
import { listExperiments, createExperiment } from "@/lib/api/experiments";
import { listTemplates, uploadSeedData } from "@/lib/api/m1";
import { getPipelineRegistry } from "@/lib/api/m3";
import type { MetricKey, MeasurementPhase, SeedDataRow } from "@/lib/types/scoring";
import type { Experiment } from "@/lib/types/experiments";
import type { Template } from "@/lib/types/m1";
import type { PipelineRegistry, NodeSelection, ModuleSelection } from "@/lib/types/m3";
import { ACTIVE_METRIC_KEYS, DEFAULT_OBJECTIVE_METRIC_KEYS } from "@/lib/constants/metricPresets";

type TabValue = "overview" | "M1" | "M2" | "M3";

const TABS: { value: TabValue; label: string }[] = [
  { value: "overview", label: "종합" },
  { value: "M1", label: "M1" },
  { value: "M2", label: "M2" },
  { value: "M3", label: "M3" },
];

const DOMAIN_OPTIONS = ["", "금융", "의료", "교육", "기술", "심리", "기타"];
/** M2 성능 평가와 동일한 프리셋을 쓴다 (lib/constants/metricPresets.ts). */
const DEFAULT_METRICS = ACTIVE_METRIC_KEYS;

export default function ScoringPage() {
  const store = useScoringStore();
  const {
    measurements,
    passThreshold,
    environment,
    selectedExperimentId,
    isAutoCreatedExperiment,
    m1Config,
    m3Config,
    progress,
    cleanupOptions,
    setPassThreshold,
    setEnvironment,
    setSelectedExperimentId,
    setIsAutoCreatedExperiment,
    setM1Config,
    setM3Config,
    setProgress,
    resetProgress,
    setAbortRequested,
    setCleanupOptions,
    addMeasurements,
    addGeneratedSuiteId,
    addCreatedEvaluationRunId,
    setBaselineEvaluationRunId,
    setBaselineAverageScore,
    clearAll,
  } = store;

  // --- Local state ---
  const [activeTab, setActiveTab] = useState<TabValue>("overview");
  const [resetConfirmOpen, setResetConfirmOpen] = useState(false);
  const [envDialogOpen, setEnvDialogOpen] = useState(false);
  const [envForm, setEnvForm] = useState(environment);

  // API data (loaded directly, not via React Query, for test compatibility)
  const [experiments, setExperiments] = useState<Experiment[]>([]);
  const [templates, setTemplates] = useState<Template[]>([]);
  const [registry, setRegistry] = useState<PipelineRegistry | null>(null);
  const [uploadedFiles, setUploadedFiles] = useState<Array<{ name: string; s3_path: string }>>([]);
  const fileInputRef = useRef<HTMLInputElement>(null);

  const isRunning = ["m1_running", "m2_running", "m3_setup", "m3_running"].includes(
    progress.phase,
  );

  // Load experiments
  useEffect(() => {
    listExperiments()
      .then(setExperiments)
      .catch(() => {});
  }, []);

  // Load templates
  useEffect(() => {
    listTemplates()
      .then(setTemplates)
      .catch(() => {});
  }, []);

  // Load pipeline registry and auto-configure M3 defaults
  useEffect(() => {
    getPipelineRegistry()
      .then((reg) => {
        setRegistry(reg);
        // Auto-configure M3 — 최적화 페이지와 동일한 기본 설정
        // 기본 체크 노드: retrieval, prompt_maker, generator (각 첫 번째 모듈 1개만)
        if (!m3Config) {
          const DEFAULT_M3_NODES = new Set(["retrieval", "prompt_maker", "generator"]);
          const defaultNodes: NodeSelection[] = Object.entries(reg.nodes)
            .filter(([nodeType]) => DEFAULT_M3_NODES.has(nodeType))
            .map(([nodeType, modules]) => {
              const available = modules.filter((m) => m.is_available);
              const defaultModules = available.slice(0, 1);
              return {
                node_type: nodeType,
                modules: defaultModules.map((m) => ({
                  module_type: m.module_type,
                  parameters: Object.fromEntries(
                    Object.entries(m.default_parameters).map(([k, v]) => [
                      k,
                      Array.isArray(v) ? v.join(", ") : String(v),
                    ]),
                  ),
                })),
              };
            });
          setM3Config({
            nodes: defaultNodes,
            metrics: [...DEFAULT_METRICS],
            objectiveMetrics: [...DEFAULT_OBJECTIVE_METRIC_KEYS],
            targetTrials: 100,
          });
        }
      })
      .catch(() => {});
  }, []); // eslint-disable-line react-hooks/exhaustive-deps

  // --- Stats ---
  const statsMap = useMemo(() => {
    const map: Record<string, ReturnType<typeof calcStats> | null> = {};
    for (const def of METRIC_DEFINITIONS) {
      const data = measurements[def.key] || [];
      map[def.key] = data.length > 0 ? calcStats(data, def) : null;
    }
    return map;
  }, [measurements]);

  const scoringResult = useMemo(
    () => calcTotalScore(measurements, passThreshold),
    [measurements, passThreshold],
  );

  const allHaveData = useMemo(
    () => METRIC_DEFINITIONS.every((def) => (measurements[def.key] || []).length > 0),
    [measurements],
  );

  // --- M3 config (local helper) ---
  const m3Cfg = m3Config ?? {
    nodes: [] as NodeSelection[],
    metrics: [...DEFAULT_METRICS],
    objectiveMetrics: [...DEFAULT_OBJECTIVE_METRIC_KEYS],
    targetTrials: 100,
  };

  const estimatedTrials = useMemo(() => {
    if (m3Cfg.nodes.length === 0) return 0;
    return m3Cfg.nodes.reduce(
      (product, node) => product * Math.max(node.modules.length, 1),
      1,
    );
  }, [m3Cfg.nodes]);

  // --- Handlers ---
  const handleTabChange = useCallback((tab: TabValue) => {
    setActiveTab(tab);
  }, []);

  const handleResetConfirm = useCallback(async () => {
    // 실험이 선택되어 있으면 cascade 삭제 (실험 + TestSuite + 평가 + 최적화 전부)
    if (selectedExperimentId) {
      try {
        const { deleteExperiment } = await import("@/lib/api/experiments");
        await deleteExperiment(selectedExperimentId);
      } catch (err) {
        console.error("[SCORING] 실험 데이터 삭제 실패:", err);
      }
    }

    clearAll();
    setUploadedFiles([]);
    // 실험 목록 갱신 (삭제된 실험 제거)
    try {
      const { listExperiments } = await import("@/lib/api/experiments");
      const exps = await listExperiments();
      setExperiments(exps);
    } catch {
      setExperiments([]);
    }
    setResetConfirmOpen(false);
  }, [clearAll, selectedExperimentId]);

  const handleEnvSave = useCallback(() => {
    setEnvironment(envForm);
    setEnvDialogOpen(false);
  }, [envForm, setEnvironment]);

  const handleThresholdChange = useCallback(
    (e: React.ChangeEvent<HTMLInputElement>) => {
      const val = Number(e.target.value);
      if (!isNaN(val)) {
        setPassThreshold(Math.max(0, Math.min(100, val)));
      }
    },
    [setPassThreshold],
  );

  // Experiment selection
  const handleExperimentChange = useCallback(
    (e: React.ChangeEvent<HTMLSelectElement>) => {
      const val = e.target.value;
      setSelectedExperimentId(val || null);
      setIsAutoCreatedExperiment(false);
    },
    [setSelectedExperimentId, setIsAutoCreatedExperiment],
  );

  const handleCreateExperiment = useCallback(async () => {
    try {
      const exp = await createExperiment(`scoring-${Date.now()}`);
      setSelectedExperimentId(exp.id);
      setIsAutoCreatedExperiment(true);
      setExperiments((prev) => [...prev, exp]);
    } catch {
      // ignore
    }
  }, [setSelectedExperimentId, setIsAutoCreatedExperiment]);

  // M1 seed row handlers
  const handleSeedRowChange = useCallback(
    (index: number, field: keyof SeedDataRow, value: string) => {
      const newRows = [...m1Config.seedRows];
      newRows[index] = { ...newRows[index], [field]: value };
      setM1Config({ ...m1Config, seedRows: newRows });
    },
    [m1Config, setM1Config],
  );

  const handleAddRow = useCallback(() => {
    setM1Config({
      ...m1Config,
      seedRows: [...m1Config.seedRows, { seedDataPath: "", templateId: "", domainCategory: "" }],
    });
  }, [m1Config, setM1Config]);

  const handleRemoveRow = useCallback(
    (index: number) => {
      if (m1Config.seedRows.length <= 1) return;
      const newRows = m1Config.seedRows.filter((_, i) => i !== index);
      setM1Config({ ...m1Config, seedRows: newRows });
    },
    [m1Config, setM1Config],
  );

  const handleFileUpload = useCallback(
    async (e: React.ChangeEvent<HTMLInputElement>) => {
      const file = e.target.files?.[0];
      if (!file) return;
      try {
        const result = await uploadSeedData(file);
        setUploadedFiles((prev) => [...prev, { name: file.name, s3_path: result.s3_path }]);
      } catch {
        // ignore
      }
      if (fileInputRef.current) fileInputRef.current.value = "";
    },
    [],
  );

  // M3 handlers
  const MIDDLE_NODES = new Set(["passage_augmenter", "passage_reranker", "passage_filter", "passage_compressor"]);
  const HYBRID_MODULES = new Set(["hybrid_rrf", "hybrid_cc"]);

  const handleNodeToggle = useCallback(
    (nodeType: string, checked: boolean) => {
      if (!registry) return;
      let newNodes = [...m3Cfg.nodes];
      if (checked) {
        const available = (registry.nodes[nodeType] ?? []).filter((m) => m.is_available);
        const defaultModules = available.slice(0, 1); // 첫 번째 모듈만 기본 선택 (최적화 페이지와 동일)
        const modules: ModuleSelection[] = defaultModules.map((m) => ({
          module_type: m.module_type,
          parameters: Object.fromEntries(
            Object.entries(m.default_parameters).map(([k, v]) => [
              k,
              Array.isArray(v) ? v.join(", ") : String(v),
            ]),
          ),
        }));
        newNodes.push({ node_type: nodeType, modules });

        // passage_* 노드 선택 시 retrieval에 hybrid 자동 추가
        if (MIDDLE_NODES.has(nodeType)) {
          const retrievalNode = newNodes.find((n) => n.node_type === "retrieval");
          const hasHybrid = retrievalNode?.modules.some((m) => HYBRID_MODULES.has(m.module_type));
          if (!hasHybrid) {
            const retrievalModules = (registry.nodes.retrieval ?? []).filter((m) => m.is_available);
            // hybrid_rrf만 자동 추가 (내부적으로 bm25+vectordb 포함)
            const hybridRrf = retrievalModules.find((m) => m.module_type === "hybrid_rrf");
            const modsToAdd = hybridRrf ? [hybridRrf] : [];

            const newRetrievalModules: ModuleSelection[] = modsToAdd.map((m) => ({
              module_type: m!.module_type,
              parameters: Object.fromEntries(
                Object.entries(m!.default_parameters).map(([k, v]) => [
                  k,
                  Array.isArray(v) ? v.join(", ") : String(v),
                ]),
              ),
            }));

            const existingIdx = newNodes.findIndex((n) => n.node_type === "retrieval");
            if (existingIdx >= 0) {
              // non-hybrid 모듈 제거 + hybrid 추가
              const hybridOnly = newNodes[existingIdx].modules.filter((m) => HYBRID_MODULES.has(m.module_type));
              const toAdd = newRetrievalModules.filter((m) => !hybridOnly.some((h) => h.module_type === m.module_type));
              newNodes[existingIdx] = {
                ...newNodes[existingIdx],
                modules: [...hybridOnly, ...toAdd],
              };
            } else {
              newNodes.push({ node_type: "retrieval", modules: newRetrievalModules });
            }
          }
        }
      } else {
        const idx = newNodes.findIndex((n) => n.node_type === nodeType);
        if (idx >= 0) newNodes.splice(idx, 1);
      }
      setM3Config({ ...m3Cfg, nodes: newNodes });
    },
    [m3Cfg, registry, setM3Config],
  );

  const handleModuleToggle = useCallback(
    (nodeType: string, moduleType: string, checked: boolean) => {
      if (!registry) return;
      const newNodes = m3Cfg.nodes.map((n) => {
        if (n.node_type !== nodeType) return n;
        let newModules = [...n.modules];
        if (checked) {
          const mod = (registry.nodes[nodeType] ?? []).find((m) => m.module_type === moduleType);
          if (mod) {
            newModules.push({
              module_type: mod.module_type,
              parameters: Object.fromEntries(
                Object.entries(mod.default_parameters).map(([k, v]) => [
                  k,
                  Array.isArray(v) ? v.join(", ") : String(v),
                ]),
              ),
            });
          }
        } else {
          newModules = newModules.filter((m) => m.module_type !== moduleType);
        }
        return { ...n, modules: newModules };
      });
      setM3Config({ ...m3Cfg, nodes: newNodes });
    },
    [m3Cfg, registry, setM3Config],
  );

  const handleObjectiveMetricToggle = useCallback(
    (metric: string, checked: boolean) => {
      const newObjMetrics = checked
        ? [...m3Cfg.objectiveMetrics, metric]
        : m3Cfg.objectiveMetrics.filter((m) => m !== metric);
      setM3Config({ ...m3Cfg, objectiveMetrics: newObjMetrics });
    },
    [m3Cfg, setM3Config],
  );

  // --- Pipeline execution ---
  const handleStartMeasurement = useCallback(() => {
    // M1 시나리오 필수 입력 검증
    const incompleteRows = m1Config.seedRows.filter(
      (row) => !row.seedDataPath || !row.templateId || !row.domainCategory
    );
    if (incompleteRows.length > 0) {
      alert("M1 시나리오의 모든 시드 데이터 행에 시드 데이터, Agent 유형, 도메인을 선택해주세요.");
      return;
    }
    if (!selectedExperimentId) {
      alert("실험을 선택해주세요.");
      return;
    }
    if (m1Config.repeatsPerSeed < 1 || m1Config.questionsPerRun < 1) {
      alert("시드당 반복 횟수와 1회 생성 건수는 1 이상이어야 합니다.");
      return;
    }

    // M3 시나리오 필수 노드 검증
    if (!m3Config) {
      alert("M3 시나리오 설정이 로드되지 않았습니다. 잠시 후 다시 시도해주세요.");
      return;
    }
    const requiredNodes = ["retrieval", "prompt_maker", "generator"];
    const missingNodes = requiredNodes.filter(
      (n) => !m3Config.nodes?.find((node) => node.node_type === n && node.modules.length > 0)
    );
    if (missingNodes.length > 0) {
      alert(`M3 시나리오에서 필수 노드를 설정해주세요: ${missingNodes.join(", ")}`);
      return;
    }

    resetProgress();
    setAbortRequested(false);
    // Set initial phase synchronously (ensures React renders "M1 생성 중" before pipeline starts)
    const totalRounds = m1Config.seedRows.length * m1Config.repeatsPerSeed;
    setProgress({ phase: "m1_running" as MeasurementPhase, currentRound: 0, totalRounds, message: `M1 생성 중: 0/${totalRounds}회 완료` });

    const isAborted = () => useScoringStore.getState().abortRequested;

    // Defer pipeline execution to next tick so React can render progress state first
    setTimeout(async () => {
      try {
        await runPipelineMeasurement(
          { ...m1Config, experimentId: selectedExperimentId || "" },
          m3Config,
          {
            onProgress: (current, total, message) => {
              setProgress({ currentRound: current, totalRounds: total, message });
            },
            onError: (errorCount) => {
              setProgress({ errors: errorCount });
            },
            onMeasurement: (key, measurement) => {
              addMeasurements(key as MetricKey, [measurement]);
            },
            onPhaseChange: (phase) => {
              setProgress({ phase: phase as MeasurementPhase });
            },
            onSuiteId: (id) => {
              addGeneratedSuiteId(id);
            },
            onEvaluationRunId: (id) => {
              addCreatedEvaluationRunId(id);
              setBaselineEvaluationRunId(id);
            },
            onBaselineScore: (score) => {
              setBaselineAverageScore(score);
            },
          },
          isAborted,
        );
      } catch (err) {
        if ((err as Error).message === "Aborted") {
          setProgress({ phase: "aborted" as MeasurementPhase });
        } else {
          console.error("Pipeline measurement failed:", err);
          setProgress({ phase: "completed" as MeasurementPhase });
        }
      }

      // Cleanup
      const state = useScoringStore.getState();
      if (state.cleanupOptions.deleteEvaluationRuns || state.cleanupOptions.deleteExperimentCascade) {
        await cleanupMeasurementData(
          state.createdEvaluationRunIds,
          state.isAutoCreatedExperiment ? state.selectedExperimentId : null,
          state.cleanupOptions,
        );
      }
    }, 0);
  }, [
    m1Config,
    m3Config,
    selectedExperimentId,
    resetProgress,
    setAbortRequested,
    setProgress,
    addMeasurements,
    addGeneratedSuiteId,
    addCreatedEvaluationRunId,
    setBaselineEvaluationRunId,
    setBaselineAverageScore,
  ]);

  const handleAbort = useCallback(() => {
    setAbortRequested(true);
  }, [setAbortRequested]);

  // --- Render helpers ---
  const renderModuleMetrics = (module: "M1" | "M2" | "M3") => {
    const defs = getDefinitionsByModule(module);
    return (
      <div className="space-y-6">
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          {defs.map((def) => (
            <MetricCard
              key={def.key}
              definition={def}
              stats={statsMap[def.key]}
              measurements={measurements[def.key]}
            />
          ))}
        </div>
        {defs.map((def) => {
          const data = measurements[def.key] || [];
          const stats = statsMap[def.key];
          return (
            <div key={def.key} className="space-y-2">
              <h4 className="text-sm font-semibold">{def.label}{def.unit ? ` (${def.unit})` : ""}</h4>
              {stats && <MetricStatsTable definition={def} stats={stats} measurements={data} />}
            </div>
          );
        })}
      </div>
    );
  };

  const nodeEntries = useMemo(
    () => (registry ? Object.entries(registry.nodes) : []),
    [registry],
  );

  return (
    <div className="space-y-6 p-6">
      <PageHeader title="성능 평가" description="6개 성능지표 측정 결과 관리" />

      {/* 1. Experiment Selector */}
      <div className="flex items-center gap-3">
        <label htmlFor="experiment-select" className="text-sm font-medium whitespace-nowrap">
          실험 선택
        </label>
        <select
          id="experiment-select"
          aria-label="실험 선택"
          role="combobox"
          value={selectedExperimentId ?? ""}
          onChange={handleExperimentChange}
          disabled={isRunning}
          className="border rounded-md px-3 py-2 text-sm flex-1 min-w-[200px]"
        >
          <option value="">-- 실험을 선택하세요 --</option>
          {experiments.map((exp) => (
            <option key={exp.id} value={exp.id}>
              {exp.name}
            </option>
          ))}
        </select>
        <Button
          variant="outline"
          size="sm"
          onClick={handleCreateExperiment}
          disabled={isRunning}
        >
          성능 평가 전용 실험 생성
        </Button>
      </div>

      {/* 2. M1 Scenario Panel */}
      {selectedExperimentId && (
        <div className="space-y-4 border rounded-lg p-4">
          <h3 className="text-sm font-semibold">M1 시나리오 설정</h3>
          <div className="space-y-2">
            <div className="text-xs text-gray-500">시드 데이터 테이블</div>
            {m1Config.seedRows.map((row, index) => (
              <div key={index} className="flex items-center gap-2">
                <select
                  aria-label="시드 데이터"
                  role="combobox"
                  value={row.seedDataPath}
                  onChange={(e) => handleSeedRowChange(index, "seedDataPath", e.target.value)}
                  disabled={isRunning}
                  className="border rounded-md px-2 py-1 text-sm flex-1"
                >
                  <option value="">-- 시드 데이터 선택 --</option>
                  {uploadedFiles.map((f) => (
                    <option key={f.s3_path} value={f.s3_path}>
                      {f.name}
                    </option>
                  ))}
                </select>
                <select
                  aria-label="Agent 유형"
                  role="combobox"
                  value={row.templateId}
                  onChange={(e) => handleSeedRowChange(index, "templateId", e.target.value)}
                  disabled={isRunning}
                  className="border rounded-md px-2 py-1 text-sm flex-1"
                >
                  <option value="">-- 템플릿 --</option>
                  {templates.map((t) => (
                    <option key={t.id} value={t.id}>
                      {t.agent_type}
                    </option>
                  ))}
                </select>
                <select
                  aria-label="도메인"
                  role="combobox"
                  value={row.domainCategory}
                  onChange={(e) => handleSeedRowChange(index, "domainCategory", e.target.value)}
                  disabled={isRunning}
                  className="border rounded-md px-2 py-1 text-sm flex-1"
                >
                  {DOMAIN_OPTIONS.map((d) => (
                    <option key={d} value={d}>
                      {d || "-- 도메인 --"}
                    </option>
                  ))}
                </select>
                {m1Config.seedRows.length > 1 && (
                  <Button
                    variant="outline"
                    size="sm"
                    onClick={() => handleRemoveRow(index)}
                    disabled={isRunning}
                  >
                    삭제
                  </Button>
                )}
              </div>
            ))}
            <div className="flex items-center gap-2">
              <Button variant="outline" size="sm" onClick={handleAddRow} disabled={isRunning}>
                행 추가
              </Button>
              <Button
                variant="outline"
                size="sm"
                onClick={() => fileInputRef.current?.click()}
                disabled={isRunning}
              >
                시드 데이터 업로드
              </Button>
              <input
                ref={fileInputRef}
                type="file"
                accept=".txt,.pdf,.docx,.doc,.csv,.json,.parquet,.md,.hwp"
                className="hidden"
                onChange={handleFileUpload}
              />
            </div>
            {uploadedFiles.length > 0 && (
              <div className="text-xs text-gray-500">
                업로드된 파일: {uploadedFiles.map((f) => f.name).join(", ")}
              </div>
            )}
          </div>
          <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
            <div>
              <label htmlFor="repeats-input" className="block text-xs text-gray-500 mb-1">
                시드당 반복 횟수
              </label>
              <Input
                id="repeats-input"
                aria-label="반복 횟수"
                type="number"
                min={1}
                max={100}
                value={m1Config.repeatsPerSeed || ""}
                onChange={(e) =>
                  setM1Config({ ...m1Config, repeatsPerSeed: e.target.value === "" ? 0 : Number(e.target.value) })
                }
                disabled={isRunning}
              />
            </div>
            <div>
              <label htmlFor="questions-input" className="block text-xs text-gray-500 mb-1">
                1회 생성 건수
              </label>
              <Input
                id="questions-input"
                aria-label="생성 건수"
                type="number"
                min={1}
                max={1000}
                value={m1Config.questionsPerRun || ""}
                onChange={(e) =>
                  setM1Config({
                    ...m1Config,
                    questionsPerRun: e.target.value === "" ? 0 : Number(e.target.value),
                  })
                }
                disabled={isRunning}
              />
            </div>
            <div>
              <label htmlFor="endpoint-input" className="block text-xs text-gray-500 mb-1">
                Agent Endpoint
              </label>
              <Input
                id="endpoint-input"
                value={m1Config.agentEndpoint}
                onChange={(e) => setM1Config({ ...m1Config, agentEndpoint: e.target.value })}
                disabled={isRunning}
              />
            </div>
          </div>
        </div>
      )}

      {/* 3. M3 Scenario Panel */}
      <div className="space-y-4 border rounded-lg p-4">
        <h3 className="text-sm font-semibold">최적화 시나리오 설정</h3>
        <div className="space-y-2">
          <div className="text-xs text-gray-500">파이프라인 노드/모듈 선택</div>
          {nodeEntries.map(([nodeType, modules]) => {
            const isNodeSelected = m3Cfg.nodes.some((n) => n.node_type === nodeType);
            const selectedNode = m3Cfg.nodes.find((n) => n.node_type === nodeType);
            return (
              <div key={nodeType} className="border rounded p-2">
                <label className="flex items-center gap-2 text-sm font-medium">
                  <input
                    type="checkbox"
                    checked={isNodeSelected}
                    onChange={(e) => handleNodeToggle(nodeType, e.target.checked)}
                    disabled={isRunning}
                  />
                  {nodeType}
                </label>
                {isNodeSelected && (
                  <div className="ml-6 mt-1 space-y-1">
                    {modules
                      .filter((m) => m.is_available)
                      .map((mod) => {
                        // passage_* 노드가 선택된 상태에서 retrieval의 bm25/vectordb는 단독 사용 불가
                        const hasMiddleNode = m3Cfg.nodes.some((n) => MIDDLE_NODES.has(n.node_type));
                        const isNonHybridRetrieval =
                          nodeType === "retrieval" &&
                          hasMiddleNode &&
                          !HYBRID_MODULES.has(mod.module_type);
                        return (
                          <label
                            key={mod.module_type}
                            className={`flex items-center gap-2 text-xs ${isNonHybridRetrieval ? "opacity-40" : ""}`}
                          >
                            <input
                              type="checkbox"
                              checked={
                                selectedNode?.modules.some(
                                  (sm) => sm.module_type === mod.module_type,
                                ) ?? false
                              }
                              onChange={(e) =>
                                handleModuleToggle(nodeType, mod.module_type, e.target.checked)
                              }
                              disabled={isRunning || isNonHybridRetrieval}
                            />
                            {mod.module_type} - {mod.description}
                          </label>
                        );
                      })}
                  </div>
                )}
              </div>
            );
          })}
        </div>
        {/* Auto-adjust 안내 */}
        {(() => {
          const hasMiddle = m3Cfg.nodes.some((n) => MIDDLE_NODES.has(n.node_type));
          const hasHybrid = m3Cfg.nodes
            .find((n) => n.node_type === "retrieval")
            ?.modules.some((m) => HYBRID_MODULES.has(m.module_type));
          if (hasMiddle && hasHybrid) {
            return (
              <p className="text-xs text-blue-600">
                passage_* 노드 사용을 위해 retrieval에 hybrid_rrf가 자동 추가되었습니다.
              </p>
            );
          }
          return null;
        })()}

        <div className="space-y-1">
          <div className="text-xs text-gray-500">평가 메트릭</div>
          <div className="flex flex-wrap gap-2">
            {DEFAULT_METRICS.map((metric) => (
              <span key={metric} className="text-xs bg-blue-100 text-blue-700 px-2 py-1 rounded">
                {metric}
              </span>
            ))}
          </div>
        </div>
        <div className="space-y-1">
          <div className="text-xs text-gray-500">기준 메트릭 (objective metrics)</div>
          <div className="flex flex-wrap gap-3">
            {DEFAULT_METRICS.map((metric) => (
              <label key={metric} className="flex items-center gap-1 text-xs">
                <input
                  type="checkbox"
                  checked={m3Cfg.objectiveMetrics.includes(metric)}
                  onChange={(e) => handleObjectiveMetricToggle(metric, e.target.checked)}
                  disabled={isRunning}
                />
                {metric}
              </label>
            ))}
          </div>
        </div>
        <div className="flex items-center gap-4">
          <div>
            <label htmlFor="target-trials-input" className="block text-xs text-gray-500 mb-1">
              목표 Trial 수
            </label>
            <Input
              id="target-trials-input"
              type="number"
              min={1}
              value={m3Cfg.targetTrials}
              onChange={(e) =>
                setM3Config({ ...m3Cfg, targetTrials: Math.max(1, Number(e.target.value)) })
              }
              disabled={isRunning}
              className="w-24"
            />
          </div>
          <div className="text-sm">
            <span>예상 Trial 수: {estimatedTrials}건</span>
            {estimatedTrials > 0 && estimatedTrials < m3Cfg.targetTrials && (
              <span className="text-orange-600 ml-2">
                ({m3Cfg.targetTrials}건 목표 대비 {estimatedTrials}건 예상 -- 모듈을 더 추가하세요)
              </span>
            )}
          </div>
        </div>
      </div>

      {/* 4. Progress bar */}
      <MeasurementProgressBar />

      {/* 5. DB cleanup options - 초기화 다이얼로그로 이동 */}

      {/* 6. Action buttons */}
      <div className="flex items-center gap-3">
        <Button
          onClick={handleStartMeasurement}
          disabled={
            !selectedExperimentId ||
            isRunning ||
            m1Config.seedRows.some((row) => !row.seedDataPath || !row.templateId || !row.domainCategory) ||
            !m3Config ||
            ["retrieval", "prompt_maker", "generator"].some(
              (n) => !m3Config.nodes?.find((node) => node.node_type === n && node.modules.length > 0)
            )
          }
        >
          측정 시작
        </Button>
        {isRunning && (
          <Button variant="outline" onClick={handleAbort}>
            중단
          </Button>
        )}
      </div>

      {/* 7. Action bar */}
      <div className="flex flex-wrap items-center gap-3">
        <ReportDownload />
        <Button variant="outline" onClick={() => setResetConfirmOpen(true)}>
          데이터 초기화
        </Button>
      </div>

      {/* 8. Tabs */}
      <div role="tablist" className="flex border-b">
        {TABS.map((tab) => (
          <button
            key={tab.value}
            role="tab"
            aria-selected={activeTab === tab.value}
            onClick={() => handleTabChange(tab.value)}
            className={`px-4 py-2 text-sm font-medium border-b-2 transition-colors ${
              activeTab === tab.value
                ? "border-blue-600 text-blue-600"
                : "border-transparent text-gray-500 hover:text-gray-700"
            }`}
          >
            {tab.label}
          </button>
        ))}
      </div>

      {/* 9. Tab content */}
      <div>
        {activeTab === "overview" && (
          <div className="space-y-6">
            {(["M1", "M2", "M3"] as const).map((module) => {
              const defs = getDefinitionsByModule(module);
              return (
                <div key={module} className="space-y-4" data-module={module}>
                  <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                    {defs.map((def) => (
                      <MetricCard
                        key={def.key}
                        definition={{ ...def, label: `${def.label} (평균)` }}
                        stats={statsMap[def.key]}
                        measurements={measurements[def.key]}
                      />
                    ))}
                  </div>
                  {defs.map((def) => {
                    const data = measurements[def.key] || [];
                    return data.length > 0 ? (
                      <MetricTrendChart key={def.key} definition={def} measurements={data} />
                    ) : null;
                  })}
                </div>
              );
            })}
          </div>
        )}
        {activeTab === "M1" && renderModuleMetrics("M1")}
        {activeTab === "M2" && renderModuleMetrics("M2")}
        {activeTab === "M3" && renderModuleMetrics("M3")}
      </div>

      {/* Dialogs */}
      <ConfirmDialog
        open={resetConfirmOpen}
        title="데이터 초기화"
        description={
          selectedExperimentId
            ? "모든 측정 데이터와 실험 데이터(TestSuite, 평가, 최적화)가 삭제됩니다. 이 작업은 되돌릴 수 없습니다."
            : "모든 측정 데이터가 삭제됩니다. 이 작업은 되돌릴 수 없습니다."
        }
        confirmLabel="초기화 실행"
        cancelLabel="취소"
        variant="danger"
        onConfirm={handleResetConfirm}
        onCancel={() => setResetConfirmOpen(false)}
      />
      <ToastProvider />
    </div>
  );
}
