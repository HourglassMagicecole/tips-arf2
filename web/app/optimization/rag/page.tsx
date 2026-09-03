"use client";

/**
 * M3 RAG 판 설정 화면 — LLM 트랙(llm/page.tsx)과 대칭.
 *
 * RAG 축 M2 측정을 근거로 고르면 dataset_id·source_measurement_id가 따라온다.
 * 탐색 공간(8노드 조합)은 기존 PipelineConfigForm 재사용. qa/corpus 경로와
 * 메트릭은 자리표시 — 서버 setup이 KOLAS 데이터로 덮어쓰고, 판정은 전 과정
 * KOLAS 채점기(gpt-5.6-terra)가 한다.
 */

import { useEffect, useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";

import { PipelineConfigForm } from "@/components/m3/PipelineConfigForm";
import { RunHistoryPanel } from "@/components/m3/RunHistoryPanel";
import { DeleteRunButton } from "@/components/m3/DeleteRunButton";
import { FlipReviewPanel } from "@/components/m3/FlipReviewPanel";
import { TrialResultsTable } from "@/components/m3/TrialResultsTable";
import { listExperiments } from "@/lib/api/experiments";
import { listDatasets, listMeasurements } from "@/lib/api/kolas";
import {
  getOptimizationRun,
  getOptimizationStatus,
  getOptimizationTrials,
  getPipelineRegistry,
  startRagOptimization,
} from "@/lib/api/m3";
import { serializeNodeSelections } from "@/lib/utils/m3ConfigUtils";
import type { ModuleSelection, PipelineModule } from "@/lib/types/m3";

/** 구 화면과 같은 기본 체크 노드 */
const DEFAULT_CHECKED_NODES = new Set(["retrieval", "prompt_maker", "generator"]);
/** 자리표시 메트릭 — 실판정은 KOLAS 채점기라 서버가 쓰지 않는다 */
const PLACEHOLDER_METRICS = ["faithfulness"];
/** 상대 이름이어야 한다 — S3 키 `optimization/{project_dir}` (절대경로는 MinIO 거부) */
const PROJECT_DIR = "m3_rag";

export default function RagOptimizationPage() {
  const [measurementId, setMeasurementId] = useState("");
  const [nodeSelections, setNodeSelections] = useState<
    Record<string, { modules: ModuleSelection[] }>
  >({});
  const [taskId, setTaskId] = useState<string | null>(null);
  const [starting, setStarting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const experimentsQuery = useQuery({ queryKey: ["experiments"], queryFn: listExperiments });
  // KOLAS 판에서 실험은 run의 FK 충족용일 뿐 — 첫 실험을 자동 사용한다
  const experimentId = experimentsQuery.data?.[0]?.id ?? "";
  const measurementsQuery = useQuery({ queryKey: ["kolas", "measurements"], queryFn: listMeasurements });
  const datasetsQuery = useQuery({ queryKey: ["kolas", "datasets"], queryFn: listDatasets });
  const registryQuery = useQuery({ queryKey: ["pipeline-registry"], queryFn: getPipelineRegistry });

  const datasetById = useMemo(() => {
    const map = new Map<string, { name: string; category: string | null }>();
    for (const d of datasetsQuery.data ?? []) map.set(d.id, { name: d.name, category: d.category });
    return map;
  }, [datasetsQuery.data]);

  // RAG 축의 완료 측정만 — 개선도 기준선(이전 판정)이 되므로 필수로 고른다
  const measurements = (measurementsQuery.data ?? []).filter(
    (m) => m.status === "completed" && datasetById.get(m.dataset_id)?.category === "RAG"
  );
  const selectedMeasurement = measurements.find((m) => m.id === measurementId) ?? null;

  // registry 로드 시 기본 노드 선택 (구 화면과 동일 규칙: 가용 모듈 첫 1개)
  const registry = registryQuery.data;
  const nodeCount = Object.keys(nodeSelections).length;
  useEffect(() => {
    if (!registry || nodeCount > 0) return;
    const initial: Record<string, { modules: ModuleSelection[] }> = {};
    for (const [nodeType, modules] of Object.entries(registry.nodes)) {
      if (DEFAULT_CHECKED_NODES.has(nodeType)) {
        const available = modules.filter((m: PipelineModule) => m.is_available);
        initial[nodeType] = {
          modules: available.slice(0, 1).map((m: PipelineModule) => ({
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
    setNodeSelections(initial);
  }, [registry, nodeCount]);

  const pollQuery = useQuery({
    queryKey: ["rag-optimization-status", taskId],
    queryFn: () => getOptimizationStatus(taskId!),
    enabled: !!taskId,
    refetchInterval: (query) => {
      const state = query.state.data?.state;
      if (state === "SUCCESS" || state === "FAILURE") return false;
      return 3000;
    },
    retry: false,
  });
  const pollState = pollQuery.data?.state ?? null;
  const pollResult = (pollQuery.data?.result ?? null) as Record<string, unknown> | null;
  const progressRunId = pollState === "PROGRESS" ? (pollQuery.data?.optimization_run_id ?? null) : null;
  const progressRunQuery = useQuery({
    queryKey: ["m3-run", progressRunId],
    queryFn: () => getOptimizationRun(progressRunId!),
    enabled: !!progressRunId,
    staleTime: Infinity,
  });
  const progressTrialsQuery = useQuery({
    queryKey: ["m3-trials", progressRunId],
    queryFn: () => getOptimizationTrials(progressRunId!),
    enabled: !!progressRunId,
    refetchInterval: 5000,
  });
  const doneCount = progressTrialsQuery.data?.length ?? 0;
  const totalCount = progressRunQuery.data?.total_trials ?? null;

  const serializedNodes = serializeNodeSelections(nodeSelections);
  const canStart =
    !!experimentId && !!selectedMeasurement && serializedNodes.length > 0 && !taskId;

  const handleStart = async () => {
    if (!selectedMeasurement || !experimentId) return;
    setStarting(true);
    setError(null);
    try {
      const res = await startRagOptimization({
        dataset_id: selectedMeasurement.dataset_id,
        source_measurement_id: measurementId,
        experiment_id: experimentId,
        pipeline: {
          nodes: serializedNodes,
          metrics: PLACEHOLDER_METRICS,
          project_dir: PROJECT_DIR,
          qa_data_path: "placeholder", // setup이 KOLAS qa로 덮어씀
          corpus_data_path: "placeholder", // setup이 KOLAS corpus로 덮어씀
        },
      });
      setTaskId(res.task_id);
    } catch (e) {
      setError(e instanceof Error ? e.message : "시작 실패");
    } finally {
      setStarting(false);
    }
  };

  return (
    <div className="mx-auto max-w-6xl space-y-6 p-6">
      <div>
        <h1 className="text-2xl font-bold">RAG 판 최적화</h1>
        <p className="mt-1 text-sm text-gray-600">
          RAG 파이프라인 조합(8노드)을 탐색해 RAG 축 통과율을 올립니다. 데이터는 KOLAS RAG 축
          시나리오로 만들고, 채점은 전 과정 KOLAS 채점기(gpt-5.6-terra)가 맡습니다.
        </p>
      </div>


      {/* 1. 실험·측정 선택 */}
      <section className="space-y-3 rounded border p-4">
        <h2 className="font-semibold">1. 근거 M2 측정 (RAG 축)</h2>
        <div>
          <label className="block text-sm">
            M2 측정 (RAG 축 · 완료된 것만)
            <select
              aria-label="측정 선택"
              className="mt-1 w-full rounded border px-3 py-2 text-sm"
              value={measurementId}
              onChange={(e) => setMeasurementId(e.target.value)}
            >
              <option value="">선택하세요</option>
              {measurements.map((m) => (
                <option key={m.id} value={m.id}>
                  {datasetById.get(m.dataset_id)?.name ?? m.dataset_id} · {m.id.slice(0, 8)}
                </option>
              ))}
            </select>
          </label>
        </div>
        {experimentsQuery.data && experimentsQuery.data.length === 0 && (
          <p className="text-sm text-red-600">실험이 없습니다 — 실험 관리에서 하나 만들어 주세요.</p>
        )}
        <p className="text-xs text-gray-500">
          선택한 측정의 전문가 판정이 개선도 기준선(이전)이 되고, 데이터셋도 그 측정의 것을
          그대로 씁니다.
        </p>
      </section>

      {/* 2. 탐색 공간 */}
      <section className="space-y-3 rounded border p-4">
        <h2 className="font-semibold">2. 파이프라인 탐색 공간</h2>
        {registryQuery.isLoading && <p className="text-sm text-gray-500">레지스트리 로딩 중…</p>}
        {registry && (
          <PipelineConfigForm
            registry={registry}
            nodeSelections={nodeSelections}
            onNodeSelectionsChange={setNodeSelections}
          />
        )}
      </section>

      {/* 3. 시작 */}
      <section className="space-y-3 rounded border p-4">
        <h2 className="font-semibold">3. 시작</h2>
        <p className="text-sm text-gray-600">
          조합은 하나씩 직렬로 돕니다. 조합 1개 = AutoRAG 실행 + 시나리오 전건 채점 — 조합 수에
          비례해 시간·비용이 늘어납니다.
        </p>
        <button
          type="button"
          className="rounded bg-blue-600 px-4 py-2 text-sm font-medium text-white hover:bg-blue-700 disabled:opacity-50"
          disabled={!canStart || starting}
          onClick={handleStart}
        >
          {starting ? "시작 중…" : "RAG 판 최적화 시작"}
        </button>
        {error && <p className="text-sm text-red-600">{error}</p>}

        {taskId && (
          <div className="rounded border bg-gray-50 p-3 text-sm">
            <p>작업: {taskId}</p>
            <p>상태: {pollState ?? "확인 중…"}</p>
            {pollState === "PROGRESS" && progressRunId && (
              <div className="mt-2 space-y-2">
                <p>조합 {doneCount}{totalCount != null ? ` / ${totalCount}` : ""} 완료</p>
                {totalCount != null && (
                  <div className="h-2 w-full overflow-hidden rounded bg-gray-200">
                    <div
                      className="h-2 rounded bg-blue-500 transition-all"
                      style={{ width: `${totalCount ? Math.round((doneCount / totalCount) * 100) : 0}%` }}
                    />
                  </div>
                )}
                <TrialResultsTable optimizationRunId={progressRunId} bestComboIndex={null} live />
              </div>
            )}
            {pollState === "SUCCESS" && pollResult && (
              <div className="mt-2 space-y-1">
                <p className="font-medium">완료 — best 조합 #{String(pollResult.best_combo_index)}</p>
                <p>통과: {String(pollResult.best_pass_count)}건</p>
                <p>
                  조합당 평균 {Number(pollResult.avg_trial_seconds ?? 0).toFixed(1)}초 · 3분 목표:{" "}
                  {pollResult.meets_speed_target ? "충족" : "미충족"}
                </p>
                <p className="text-xs text-gray-500">run: {String(pollResult.optimization_run_id)}</p>
                <div className="mt-3">
                  <h3 className="mb-1 text-sm font-medium">조합별 결과</h3>
                  <TrialResultsTable
                    optimizationRunId={String(pollResult.optimization_run_id)}
                    bestComboIndex={Number(pollResult.best_combo_index)}
                  />
                </div>
                <div className="mt-3">
                  <FlipReviewPanel optimizationRunId={String(pollResult.optimization_run_id)} />
                </div>
                <div className="mt-3 flex items-center gap-2">
                  <button
                    type="button"
                    className="rounded border border-blue-600 px-3 py-1 text-xs font-medium text-blue-700 hover:bg-blue-50"
                    onClick={() => setTaskId(null)}
                    title="완료 화면을 닫고 새 판을 시작합니다 — 이 판은 아래 판 기록에서 계속 볼 수 있습니다"
                  >
                    새 판 시작
                  </button>
                  <DeleteRunButton
                    optimizationRunId={String(pollResult.optimization_run_id)}
                    onDeleted={() => setTaskId(null)}
                  />
                </div>
              </div>
            )}
            {pollState === "FAILURE" && <p className="text-red-600">실행 실패 — 워커 로그를 확인하세요.</p>}
          </div>
        )}
      </section>

      {!taskId && <RunHistoryPanel track="rag" />}
    </div>
  );
}
