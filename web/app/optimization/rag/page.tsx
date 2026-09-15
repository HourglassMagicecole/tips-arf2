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

import { FixedPlanBox, type FixedPlanState } from "@/components/m3/FixedPlanBox";
import { Hint } from "@/components/m3/Hint";
import { PipelineConfigForm } from "@/components/m3/PipelineConfigForm";
import { RunHistoryPanel } from "@/components/m3/RunHistoryPanel";
import { DeleteRunButton } from "@/components/m3/DeleteRunButton";
import { FlipReviewPanel } from "@/components/m3/FlipReviewPanel";
import { TrialResultsTable } from "@/components/m3/TrialResultsTable";
import { createExperiment, listExperiments } from "@/lib/api/experiments";
import { listDatasets, listMeasurements } from "@/lib/api/kolas";
import {
  getOptimizationRun,
  getOptimizationStatus,
  getOptimizationTrials,
  getPipelineRegistry,
  startRagOptimization,
  suggestRagPlan,
} from "@/lib/api/m3";
import {
  SECONDS_PER_COMBO,
  countPipelineCombos,
  estimatePipelineSeconds,
  serializeNodeSelections,
  fixedPlanNodesToSelections,
  ragPlanSnapshot,
} from "@/lib/utils/m3ConfigUtils";
import type { ModuleSelection, PipelineModule, RagFixedPlan, RagSearchPlan } from "@/lib/types/m3";

/** 구 화면과 같은 기본 체크 노드 */
const DEFAULT_CHECKED_NODES = new Set(["retrieval", "prompt_maker", "generator"]);
/** 자리표시 메트릭 — 실판정은 KOLAS 채점기라 서버가 쓰지 않는다 */
const PLACEHOLDER_METRICS = ["faithfulness"];
/** 상대 이름이어야 한다 — S3 키 `optimization/{project_dir}` (절대경로는 MinIO 거부) */
const PROJECT_DIR = "m3_rag";
const RECOMMENDED_COMBINATIONS = 100;

const CAUSE_LABEL: Record<string, string> = {
  retrieval_miss: "검색 누락 (근거 조문을 못 받음)",
  instruction: "지시 부족 (조문을 받고도 잘못 적용·유보)",
  format: "분량·형식",
  reasoning: "추론 깊이",
};
const KNOB_LABEL: Record<string, string> = { retrieval: "retrieval 노드", prompt_maker: "prompt_maker 노드", generator: "generator 노드" };
const STRENGTH_LABEL: Record<string, string> = { strong: "강함", medium: "중간", weak: "약함 — 탐색 권장", baseline: "기준 구성" };

export default function RagOptimizationPage() {
  const [measurementId, setMeasurementId] = useState("");
  const [nodeSelections, setNodeSelections] = useState<
    Record<string, { modules: ModuleSelection[] }>
  >({});
  const [taskId, setTaskId] = useState<string | null>(null);
  const [starting, setStarting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [plan, setPlan] = useState<RagSearchPlan | null>(null);
  const [suggestLoading, setSuggestLoading] = useState(false);
  // 제안 오류는 버튼 바로 아래에 보인다 — 아래쪽 error(시작 실패)와 자리가 멀어 놓치기 쉬웠다
  const [suggestError, setSuggestError] = useState<string | null>(null);
  // 검색 손잡이(SPEC_m3-fixed-plans §1) — 청크 크기마다 corpus를 따로 만들어 조합에 곱한다. 기본 반복은 같은 날 기준선
  const [chunkSizes, setChunkSizes] = useState<number[]>([500]);
  const [baselineRepeats, setBaselineRepeats] = useState<number>(0);
  const [fixedPlan, setFixedPlan] = useState<{ sha256: string; plan: RagFixedPlan } | null>(null);

  // 실험은 run의 FK용일 뿐(재설계 §4) — 없으면 기본 실험을 만들어 쓴다. '실험 관리' 메뉴는 숨겼다(09-05)
  const experimentsQuery = useQuery({
    queryKey: ["experiments"],
    queryFn: async () => {
      const list = await listExperiments();
      return list.length ? list : [await createExperiment("KOLAS")];
    },
  });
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

  /** 계획대로 8노드 폼을 채운다 — 값 목록은 쉼표 문자열(폼 규칙). prompt 글은 폼에 있던 값을 지킨다 */
  const applyPlan = (p: RagSearchPlan) => {
    const next: Record<string, { modules: ModuleSelection[] }> = {};
    for (const node of p.nodes) {
      next[node.node_type] = {
        modules: node.candidates.map((c) => {
          const existing = nodeSelections[node.node_type]?.modules.find((m) => m.module_type === c.module_type);
          const parameters: Record<string, unknown> = Object.fromEntries(
            Object.entries(c.parameters).map(([k, v]) => [k, v.join(", ")])
          );
          if (existing && typeof existing.parameters.prompt === "string") parameters.prompt = existing.parameters.prompt;
          return { module_type: c.module_type, parameters };
        }),
      };
    }
    setNodeSelections(next);
  };

  const handleSuggest = async () => {
    if (!measurementId) return;
    setSuggestLoading(true);
    setSuggestError(null);
    try {
      const res = await suggestRagPlan(measurementId);
      setPlan(res.plan);
      applyPlan(res.plan);
    } catch (e) {
      setSuggestError(e instanceof Error ? e.message : "제안 요청 실패");
    } finally {
      setSuggestLoading(false);
    }
  };

  /** 고정 계획(저장소 파일)으로 폼을 채운다 — 제안기 결과는 지운다 */
  const applyFixedPlan = (plan: RagFixedPlan, sha256: string) => {
    setNodeSelections(fixedPlanNodesToSelections(plan.nodes));
    setChunkSizes([...plan.chunk_sizes]);
    setBaselineRepeats(plan.baseline_repeats);
    setPlan(null);
    setFixedPlan({ sha256, plan });
  };

  const serializedNodes = serializeNodeSelections(nodeSelections);
  const fixedState: FixedPlanState = fixedPlan
    ? ragPlanSnapshot(serializedNodes, chunkSizes, baselineRepeats) ===
      ragPlanSnapshot(fixedPlan.plan.nodes, fixedPlan.plan.chunk_sizes, fixedPlan.plan.baseline_repeats)
      ? "applied"
      : "diverged"
    : null;
  // 2번 폼 기준으로 실시간 셈 — 제안을 고치면 바로 바뀐다. 서버 전개와 같은 규칙(값마다 조합 하나)
  const combos = countPipelineCombos(serializedNodes);
  // 청크 × 조합 + 기본 반복 — 서버가 min(top_k, 청크 수)가 같은 조합을 합치므로 실제는 이보다 조금 적을 수 있다
  const totalCombos = combos.total * chunkSizes.length + baselineRepeats;
  const estimatedSeconds = estimatePipelineSeconds(serializedNodes) * chunkSizes.length + baselineRepeats * SECONDS_PER_COMBO;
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
        chunk_sizes: chunkSizes,
        chunk_overlap: fixedPlan?.plan.chunk_overlap ?? 50,
        baseline_repeats: baselineRepeats,
        fixed_plan: fixedState === "applied" && fixedPlan ? { sha256: fixedPlan.sha256 } : null,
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
              onChange={(e) => {
                setMeasurementId(e.target.value);
                setPlan(null);
              }}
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

        <p className="text-xs text-gray-500">
          선택한 측정의 전문가 판정이 개선도 기준선(이전)이 되고, 데이터셋도 그 측정의 것을
          그대로 씁니다.
        </p>
        <FixedPlanBox<RagFixedPlan>
          track="rag"
          category="RAG"
          state={fixedState}
          sha256={fixedPlan?.sha256 ?? null}
          comboCount={fixedState === "applied" ? totalCombos : null}
          onApply={applyFixedPlan}
        />
        <button
          type="button"
          className="rounded bg-blue-600 px-3 py-2 text-sm font-medium text-white hover:bg-blue-700 disabled:opacity-50"
          disabled={!measurementId || suggestLoading}
          onClick={handleSuggest}
        >
          {suggestLoading ? "제안 생성 중… (수십 초)" : "실패 사례에서 제안 받기"}
        </button>
        {suggestError && <p className="text-sm text-red-600">{suggestError}</p>}
        {plan && (
          <div className="rounded border bg-amber-50 p-3 text-sm">
            <p className="font-medium">
              탐색 계획 — 실패 원인 갈래별 노드 (검색 누락은 규칙이, 나머지는 채점기 모델이 가름)
              <Hint text="제안은 증적이 아닙니다. 아래 2번 폼이 이 계획대로 채워졌고, 고쳐서 시작하면 그 확정본이 판에 박제됩니다. 기준 구성(vectordb top_k 5·fstring·운영 모델)은 같은 날 기준선으로 항상 들어 있습니다." />
            </p>
            <table className="mt-2 text-xs">
              <thead>
                <tr className="text-left text-gray-600">
                  <th className="pr-3">원인</th><th className="pr-3">건수</th><th className="pr-3">손잡이</th><th className="pr-3">근거</th><th>시나리오</th>
                </tr>
              </thead>
              <tbody>
                {plan.branches.map((b) => (
                  <tr key={b.cause} className="align-top">
                    <td className="pr-3 py-0.5">{CAUSE_LABEL[b.cause] ?? b.cause}</td>
                    <td className="pr-3 py-0.5">{b.scenario_ids.length}</td>
                    <td className="pr-3 py-0.5">{KNOB_LABEL[b.knob] ?? b.knob}</td>
                    <td className="pr-3 py-0.5">{STRENGTH_LABEL[b.strength] ?? b.strength}</td>
                    <td className="py-0.5 text-gray-600" title={b.notes.join("\n")}>{b.scenario_ids.join(", ")}</td>
                  </tr>
                ))}
              </tbody>
            </table>
            <ul className="mt-2 space-y-1 text-xs">
              {plan.nodes.map((n) => (
                <li key={n.node_type}>
                  <span className="font-medium">{n.node_type}</span>
                  {n.candidates.map((c) => (
                    <span key={c.module_type} className="ml-2 inline-block rounded bg-white px-1.5 py-0.5">
                      {c.module_type}
                      {Object.entries(c.parameters)
                        .filter(([k, v]) => k !== "prompt" && v.length > 1)
                        .map(([k, v]) => ` ${k}=${v.join("/")}`)
                        .join("")}
                      <span className="ml-1 text-gray-500">({STRENGTH_LABEL[c.strength] ?? c.strength})</span>
                      <Hint text={`근거 ${c.based_on.join(", ") || "없음"} — ${c.rationale}`} />
                    </span>
                  ))}
                </li>
              ))}
            </ul>
            {plan.deferred.length > 0 && (
              <p className="mt-2 text-xs text-gray-600">
                보류 {plan.deferred.length}건 (조합 수를 100 근처로 맞추느라 뺌 — 폼에서 직접 켤 수 있음):{" "}
                {plan.deferred.map((d) => `${d.node_type}/${d.module_type}`).join(", ")}
              </p>
            )}
            <details className="mt-2 text-xs text-gray-700">
              <summary className="cursor-pointer text-gray-500">
                안내 {plan.notes.length}건 · 예상 조합 {plan.estimated_combo_count}개 · 약 {Math.round(plan.estimated_seconds / 60)}분
              </summary>
              <ul className="mt-1 list-disc pl-5">
                {plan.notes.map((n, i) => <li key={i}>{n}</li>)}
              </ul>
            </details>
          </div>
        )}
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
        <div className="flex flex-wrap items-center gap-4 rounded border bg-gray-50 p-3 text-sm">
          <span className="font-medium">
            청크 크기
            <Hint text="corpus를 이 크기(글자 수, overlap 50)로 잘라 청크마다 따로 만들고 위 조합에 곱합니다. test-agent 운영은 500. 2000은 문서 하나가 청크 하나라 top_k 10 이상이면 '검색 없음' 천장입니다" />
          </span>
          {[500, 1000, 2000].map((size) => (
            <label key={size} className="flex items-center gap-1">
              <input
                type="checkbox"
                aria-label={`청크 ${size}`}
                checked={chunkSizes.includes(size)}
                onChange={() =>
                  setChunkSizes((prev) => {
                    const next = prev.includes(size) ? prev.filter((x) => x !== size) : [...prev, size];
                    return next.length ? next.sort((a, b) => a - b) : prev;
                  })
                }
              />
              {size}
            </label>
          ))}
          <label className="ml-4 flex items-center gap-2">
            기본 반복
            <Hint text="기준 구성(vectordb top_k 5·청크 500·fstring·운영 모델)을 이 횟수만큼 더 돌려 같은 날 기준선과 잡음 폭을 남깁니다" />
            <input
              type="number"
              aria-label="기본 반복"
              min={0}
              max={10}
              className="w-16 rounded border px-2 py-1 text-sm"
              value={baselineRepeats}
              onChange={(e) => setBaselineRepeats(Math.max(0, Math.min(10, Number(e.target.value) || 0)))}
            />
          </label>
        </div>
      </section>

      {/* 3. 시작 */}
      <section className="space-y-3 rounded border p-4">
        <h2 className="font-semibold">3. 시작</h2>
        <p className="text-sm text-gray-600">
          조합은 하나씩 직렬로 돕니다. 조합 1개 = AutoRAG 실행 + 시나리오 전건 채점 — 조합 수에
          비례해 시간·비용이 늘어납니다.
        </p>
        <p className="text-sm">
          {combos.perNode.map((n, i) => (
            <span key={n.node_type}>
              {i > 0 && " × "}
              <span title={`2번 ${n.node_type} 노드 — 모듈마다 파라미터 값 개수의 곱을 더한 값`}>
                {n.node_type} {n.count}
              </span>
            </span>
          ))}
          {" = "}
          <span className="font-bold">조합 {combos.total}개</span>
          {" × 청크 "}
          {chunkSizes.length}
          {" + 기본 반복 "}
          {baselineRepeats}
          {" = "}
          <span className="font-bold">최대 {totalCombos}개</span>
          <span className="ml-2 text-xs text-gray-500">
            · 예상 소요 약 {Math.ceil(estimatedSeconds / 60)}분
          </span>
          <Hint text={`권장 ~${RECOMMENDED_COMBINATIONS}개 (인증 해석: 100회차 = 조합 100개). 값마다 조합 하나 — top_k "3, 5, 8"이면 3개. 중간 노드(증강·재정렬·필터·압축)가 있으면 retrieval은 hybrid만 조합이 됩니다. 예상 소요는 조합당 ~${SECONDS_PER_COMBO}초 실측에 LLM을 부르는 노드(질의 확장·rankgpt·압축, 실측)를 더한 값`} />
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
