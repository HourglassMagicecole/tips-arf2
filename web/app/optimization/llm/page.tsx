"use client";

/**
 * M3 LLM 트랙 설정 화면 (PLAN_m3-kolas-redesign.md §10-4, stage3 3b)
 *
 * 탐색 공간(모델 × effort × 프롬프트 변형)을 동적으로 구성한다.
 * - 변형은 "실패 사례에서 제안 받기"(LLM 제안) + 사람 편집·확정
 * - 확정된 config는 실행 시작 시 시험 조건(config_json)으로 박제된다
 */

import { useEffect, useMemo, useRef, useState } from "react";
import { useQuery } from "@tanstack/react-query";

import { RunHistoryPanel } from "@/components/m3/RunHistoryPanel";
import { DeleteRunButton } from "@/components/m3/DeleteRunButton";
import { FlipReviewPanel } from "@/components/m3/FlipReviewPanel";
import { FixedPlanBox, type FixedPlanState } from "@/components/m3/FixedPlanBox";
import { Hint } from "@/components/m3/Hint";
import { TrialResultsTable } from "@/components/m3/TrialResultsTable";
import { createExperiment, listExperiments } from "@/lib/api/experiments";
import { listDatasets, listMeasurements } from "@/lib/api/kolas";
import {
  getAgentPersona,
  getOptimizationRun,
  getOptimizationStatus,
  getOptimizationTrials,
  startLlmOptimization,
  suggestVariants,
} from "@/lib/api/m3";
import { compactDiff } from "@/lib/utils/promptDiff";
import { expandInstructionCombos } from "@/lib/utils/variantExpansion";
import type { LlmFixedPlan, LlmPromptVariant, RetrievalSetting, SearchPlan, VariantSuggestion } from "@/lib/types/m3";

/** 채점기 모델 — 자기 채점 금지라 후보로 고를 수 없다 (서버도 거부한다) */
const GRADER_MODEL = "gpt-5.6-terra";
/**
 * 화면에 올리는 후보 모델 — 실제로 운영에 쓸 수 있는 것만 (2026-09-03 사용자 결정: luna·5.4-mini).
 * 값은 도구 장착 판에서 실측한 유효 reasoning_effort (백엔드 modules/m3/llm_track.py _TOOL_EFFORTS_BY_MODEL과 같다;
 * 백엔드 표에는 5.5·5.4·5.4-nano·5.2·5-nano·sol도 남아 있어 필요하면 여기 한 줄로 되살린다).
 * 뺀 이유: 5.5는 보안 축 입력을 정책 거부(09-02), 5.2는 조합당 77~125초로 120초 제한에 걸림, 나머지는 겹치는 후보.
 */
const MODEL_EFFORTS: Record<string, string[]> = {
  "gpt-5.6-luna": ["none"],
  "gpt-5.4-mini": ["none"],
};
/** 모델명 툴팁 — 왜 후보인지 */
const MODEL_NOTE: Record<string, string> = {
  "gpt-5.6-luna": "운영 모델 (기준)",
  "gpt-5.4-mini": "저가 대안",
};
/** value "" = 기본(미지정) — verbosity를 요청에 싣지 않아 운영과 같은 모델 기본 동작 */
const VERBOSITIES = [
  { value: "", label: "기본(미지정)" },
  { value: "low", label: "low" },
  { value: "medium", label: "medium" },
  { value: "high", label: "high" },
];
/** 기준 구성 = test-agent 운영 그 자체 (재설계 §4) — 화면 초기값이자 초기화 대상 */
const BASELINE_PAIRS = ["gpt-5.6-luna|none"];
/** 조합 수 상한은 없다 (2026-09-03 사용자 결정) — 목표 100 안내와 예상 소요 시간으로 크기를 알린다 */
const RECOMMENDED_COMBINATIONS = 100;
/** 조합당 실측 평균 (09-03 사고 과정 판 36조합 53.6초) — 예상 소요 시간 안내용 */
const SECONDS_PER_COMBO = 53;
/** 검색 축 후보 격자 (PLAN §13 확정 1, 2026-09-03 실측). overlap 50 고정 */
const RETRIEVAL_TOP_KS = [5, 8, 10, 15];
const RETRIEVAL_CHUNKS = [500, 1000, 2000];
/** 기본값 0 (2026-09-03 사용자 결정) — 잡음 폭이 필요한 축에서만 켠다 */
const DEFAULT_BASELINE_REPEATS = 0;
const CAUSE_LABEL: Record<string, string> = {
  retrieval_miss: "검색 누락 (근거 조문을 못 받음)",
  instruction: "지시 부족 (조문을 받고도 잘못 적용·유보)",
  format: "분량·형식",
  reasoning: "추론 깊이",
};
const KNOB_LABEL: Record<string, string> = { retrieval: "검색 설정(top_k·chunk)", prompt: "프롬프트 지시", verbosity: "verbosity", model: "모델" };
const STRENGTH_LABEL: Record<string, string> = { strong: "강함", medium: "중간", weak: "약함 — 탐색 권장" };

export default function LlmOptimizationPage() {
  const [measurementId, setMeasurementId] = useState("");
  const [basePrompt, setBasePrompt] = useState("");
  const [category, setCategory] = useState("");
  const [suggestions, setSuggestions] = useState<VariantSuggestion[]>([]);
  const [suggestLoading, setSuggestLoading] = useState(false);
  // 제안 오류는 버튼 바로 아래에 보인다 — 아래쪽 error(시작 실패)와 자리가 멀어 놓치기 쉬웠다
  const [suggestError, setSuggestError] = useState<string | null>(null);
  const [variants, setVariants] = useState<LlmPromptVariant[]>([]);
  // 채택한 지시 — 이 목록이 바뀔 때마다 변형이 자동 재전개된다 (기본 포함 2^n)
  const [adopted, setAdopted] = useState<{ name: string; instruction: string }[]>([]);
  // 펼친 변형 하나만 편집 textarea·diff를 보여준다 — 전개기로 수십 개가 생겨도 목록이 짧게 유지된다
  const [openIndex, setOpenIndex] = useState<number | null>(null);
  // 행렬 셀 단위 선택 — "model|effort". 합집합 방식은 low/high를 같이 받는 모델끼리 연동되는 문제가 있었다
  const [pairs, setPairs] = useState<string[]>(BASELINE_PAIRS);
  const models = Array.from(new Set(pairs.map((p) => p.split("|")[0])));
  const efforts = Array.from(new Set(pairs.map((p) => p.split("|")[1])));
  const modelEfforts = Object.fromEntries(
    models.map((m) => [m, pairs.filter((p) => p.startsWith(`${m}|`)).map((p) => p.split("|")[1])])
  );
  // "기본(미지정)"은 항상 포함 — 운영과 같은 조건이 모든 판의 대조군이 된다
  const [verbosities, setVerbosities] = useState<string[]>([""]);
  // 탐색 계획(PLAN §13) — "제안 받기"가 채우고 사용자가 고친다. 검색 축 null = 미사용(test-agent 현재 값 유지)
  const [plan, setPlan] = useState<SearchPlan | null>(null);
  const [retrievalSettings, setRetrievalSettings] = useState<RetrievalSetting[] | null>(null);
  const [baselineRepeats, setBaselineRepeats] = useState<number>(DEFAULT_BASELINE_REPEATS);
  const [fixedPlan, setFixedPlan] = useState<{ sha256: string; plan: LlmFixedPlan } | null>(null);
  const [taskId, setTaskId] = useState<string | null>(null);
  const [starting, setStarting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // 실험은 run의 FK용일 뿐(재설계 §4) — 없으면 기본 실험을 만들어 쓴다. '실험 관리' 메뉴는 숨겼다(09-05)
  const experimentsQuery = useQuery({
    queryKey: ["experiments"],
    queryFn: async () => {
      const list = await listExperiments();
      return list.length ? list : [await createExperiment("KOLAS")];
    },
  });
  // 기본 프롬프트 = test-agent 운영 페르소나 그 자체 — 화면을 열면 자동으로 채운다
  const personaQuery = useQuery({ queryKey: ["agent-persona"], queryFn: getAgentPersona, staleTime: 60_000 });
  useEffect(() => {
    if (!basePrompt && personaQuery.data?.system_prompt) setBasePrompt(personaQuery.data.system_prompt);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [personaQuery.data]);
  // KOLAS 판에서 실험은 run의 FK 충족용일 뿐 — 첫 실험을 자동 사용한다
  const experimentId = experimentsQuery.data?.[0]?.id ?? "";
  const measurementsQuery = useQuery({ queryKey: ["kolas", "measurements"], queryFn: listMeasurements });
  const datasetsQuery = useQuery({ queryKey: ["kolas", "datasets"], queryFn: listDatasets });

  const datasetById = useMemo(() => {
    const map = new Map<string, { name: string; category: string | null }>();
    for (const d of datasetsQuery.data ?? []) map.set(d.id, { name: d.name, category: d.category });
    return map;
  }, [datasetsQuery.data]);

  // LLM 트랙 담당 4축만 — RAG 축은 RAG 판(8노드 탐색)으로 (재설계 §4 축 배정)
  const measurements = (measurementsQuery.data ?? []).filter(
    (m) => m.status === "completed" && datasetById.get(m.dataset_id)?.category !== "RAG"
  );
  const selectedMeasurement = measurements.find((m) => m.id === measurementId) ?? null;
  const selectedDataset = selectedMeasurement ? datasetById.get(selectedMeasurement.dataset_id) : null;
  const effectiveCategory = category || selectedDataset?.category || "";

  const pairCount = pairs.length; // 셀은 유효한 칸에만 있으므로 전부 유효 쌍
  const retrievalCount = retrievalSettings?.length ?? 1;
  const comboCount = pairCount * retrievalCount * verbosities.length * variants.length + baselineRepeats;
  const isRetrievalChecked = (k: number, c: number) => (retrievalSettings ?? []).some((r) => r.top_k === k && r.chunk_size === c);
  const toggleRetrieval = (k: number, c: number) => {
    const cur = retrievalSettings ?? [];
    const next = isRetrievalChecked(k, c)
      ? cur.filter((r) => !(r.top_k === k && r.chunk_size === c))
      : [...cur, { top_k: k, chunk_size: c }];
    setRetrievalSettings(next.length > 0 ? next : null);
  };
  // 화면 후보는 전부 effort none뿐이라 모델만 고른다 — 서버 규약(model_efforts)에 맞춰 "model|none" 쌍으로 보낸다.
  // effort 축이 살아 있는 모델(5.2·5-nano)을 화면에 되살리면 그때 모델×effort 표를 다시 넣는다 (git 이력 참조)
  const pairKey = (m: string) => `${m}|${MODEL_EFFORTS[m][0]}`;
  const isModelChecked = (m: string) => pairs.includes(pairKey(m));
  const toggleModel = (m: string) => {
    const key = pairKey(m);
    setPairs(pairs.includes(key) ? pairs.filter((p) => p !== key) : [...pairs, key]);
  };

  const pollQuery = useQuery({
    queryKey: ["llm-optimization-status", taskId],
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
  // 진행 중 run id — 체인 dispatch 후 PROGRESS meta로 내려온다. 완료된 조합 수는 trials로 센다
  const progressRunId = pollState === "PROGRESS" ? (pollQuery.data?.optimization_run_id ?? null) : null;
  const progressRunQuery = useQuery({
    queryKey: ["m3-run", progressRunId],
    queryFn: () => getOptimizationRun(progressRunId!),
    enabled: !!progressRunId,
    staleTime: Infinity, // total_trials는 불변
  });
  const progressTrialsQuery = useQuery({
    queryKey: ["m3-trials", progressRunId],
    queryFn: () => getOptimizationTrials(progressRunId!),
    enabled: !!progressRunId,
    refetchInterval: 5000,
  });
  const doneCount = progressTrialsQuery.data?.length ?? 0;
  const totalCount = progressRunQuery.data?.total_trials ?? null;

  const toggle = (list: string[], setList: (v: string[]) => void, value: string) => {
    setList(list.includes(value) ? list.filter((v) => v !== value) : [...list, value]);
  };

  const handleSuggest = async () => {
    if (!measurementId) return;
    setSuggestLoading(true);
    setSuggestError(null);
    try {
      const res = await suggestVariants(measurementId);
      setSuggestions(res.suggestions);
      setCategory(res.category);
      // 계획대로 판 구성을 채운다 — 사용자가 아래에서 고친다
      if (res.plan) {
        setPlan(res.plan);
        setRetrievalSettings(res.plan.retrieval_settings);
        setVerbosities(res.plan.verbosities ?? [""]);
        setBaselineRepeats(res.plan.baseline_repeats);
        // 제안받은 지시는 전부 자동 채택해 변형으로 전개한다 (09-03 결정). 원치 않는 지시는 × 로 뺀다.
        // 기본 프롬프트 변형은 자동으로 넣지 않는다 — "기본 프롬프트를 변형으로 추가"로만 (09-02 결정 ③)
        if (basePrompt.trim()) {
          const list = res.suggestions
            .filter((s) => s.adopted !== false)
            .map((s) => ({ name: s.name, instruction: s.instruction }));
          setAdopted(list);
          regenerateVariants(list);
        }
      }
    } catch (e) {
      setSuggestError(e instanceof Error ? e.message : "제안 요청 실패");
    } finally {
      setSuggestLoading(false);
    }
  };

  /** 고정 계획(저장소 파일)의 지시 조합을 지금 페르소나에 붙여 변형을 만든다 — 페르소나가 바뀌어도 계획 파일은 그대로 */
  const fixedPlanVariants = (plan: LlmFixedPlan, base: string): LlmPromptVariant[] => [
    { name: "기본", system_prompt: base },
    ...expandInstructionCombos(base, plan.instructions),
  ];
  const fixedPlanPairs = (plan: LlmFixedPlan): string[] =>
    plan.model_efforts
      ? Object.entries(plan.model_efforts).flatMap(([m, effs]) => effs.map((e) => `${m}|${e}`))
      : plan.models.flatMap((m) => plan.efforts.map((e) => `${m}|${e}`));
  const applyFixedPlan = (plan: LlmFixedPlan, sha256: string) => {
    if (!basePrompt.trim()) return;
    setPairs(fixedPlanPairs(plan));
    setVerbosities(plan.verbosities.length ? plan.verbosities : [""]);
    setRetrievalSettings(plan.retrieval_settings ?? null);
    setBaselineRepeats(plan.baseline_repeats);
    setSuggestions([]);
    setPlan(null);
    setAdopted(plan.instructions);
    setVariants(fixedPlanVariants(plan, basePrompt));
    setOpenIndex(null);
    setFixedPlan({ sha256, plan });
  };
  const llmSnapshot = (p: string[], v: string[], r: RetrievalSetting[] | null, b: number, vs: LlmPromptVariant[]) =>
    JSON.stringify({ p: [...p].sort(), v, r, b, vs: vs.map((x) => `${x.name}\u0000${x.system_prompt}`) });
  const fixedState: FixedPlanState = fixedPlan
    ? llmSnapshot(pairs, verbosities, retrievalSettings, baselineRepeats, variants) ===
      llmSnapshot(
        fixedPlanPairs(fixedPlan.plan),
        fixedPlan.plan.verbosities.length ? fixedPlan.plan.verbosities : [""],
        fixedPlan.plan.retrieval_settings ?? null,
        fixedPlan.plan.baseline_repeats,
        fixedPlanVariants(fixedPlan.plan, basePrompt)
      )
      ? "applied"
      : "diverged"
    : null;

  const addBaseVariant = () => {
    if (!basePrompt.trim()) return;
    setVariants((prev) => [...prev, { name: `기본-${prev.length}`, system_prompt: basePrompt }]);
  };

  const regenerateVariants = (list: { name: string; instruction: string }[]) => {
    try {
      setVariants(list.length > 0 ? expandInstructionCombos(basePrompt, list) : []);
      setOpenIndex(null);
    } catch (e) {
      setError(e instanceof Error ? e.message : "전개 실패");
    }
  };

  const adoptSuggestion = (s: VariantSuggestion) => {
    if (!basePrompt.trim()) {
      setError("먼저 기본 시스템 프롬프트를 입력하세요 — 변형은 기본 프롬프트에 지시를 더한 것입니다.");
      return;
    }
    if (adopted.some((a) => a.name === s.name)) return; // 중복 채택 방지
    const next = [...adopted, { name: s.name, instruction: s.instruction }];
    setAdopted(next);
    regenerateVariants(next);
  };

  const removeAdopted = (name: string) => {
    const next = adopted.filter((a) => a.name !== name);
    setAdopted(next);
    regenerateVariants(next);
  };

  /** 폼을 기준 구성으로 되돌린다. 축(측정)이 바뀌거나 새 판을 열 때 이전 판의 지시·변형이 남지 않게. */
  const resetForm = (opts: { keepMeasurement?: boolean } = {}) => {
    if (!opts.keepMeasurement) setMeasurementId("");
    setCategory("");
    setSuggestions([]);
    setAdopted([]);
    setVariants([]);
    setOpenIndex(null);
    setPairs(BASELINE_PAIRS);
    setVerbosities([""]);
    setPlan(null);
    setRetrievalSettings(null);
    setBaselineRepeats(DEFAULT_BASELINE_REPEATS);
    setFixedPlan(null);
    setError(null);
    setBasePrompt(personaQuery.data?.system_prompt ?? "");
  };

  const mdInputRef = useRef<HTMLInputElement>(null);
  const handleMdUpload = async (file: File | undefined) => {
    if (!file) return;
    setBasePrompt(await file.text());
  };

  const updateVariant = (index: number, patch: Partial<LlmPromptVariant>) => {
    setVariants((prev) => prev.map((v, i) => (i === index ? { ...v, ...patch } : v)));
  };

  const handleStart = async () => {
    if (!selectedMeasurement || !experimentId || variants.length === 0) return;
    setStarting(true);
    setError(null);
    try {
      const res = await startLlmOptimization(
        {
          dataset_id: selectedMeasurement.dataset_id,
          category: effectiveCategory,
          source_measurement_id: measurementId,
          models,
          efforts,
          model_efforts: modelEfforts,
          verbosities,
          prompt_variants: variants,
          retrieval_settings: retrievalSettings,
          baseline_repeats: baselineRepeats,
          fixed_plan: fixedState === "applied" && fixedPlan ? { sha256: fixedPlan.sha256 } : null,
        },
        experimentId
      );
      setTaskId(res.task_id);
    } catch (e) {
      setError(e instanceof Error ? e.message : "시작 실패");
    } finally {
      setStarting(false);
    }
  };

  const canStart =
    !!experimentId && !!selectedMeasurement && variants.length > 0 && models.length > 0 &&
    efforts.length > 0 && comboCount > 0 && !taskId;

  return (
    <div className="mx-auto max-w-6xl space-y-6 p-6">
      <div>
        <h1 className="text-2xl font-bold">
          LLM 트랙 최적화
          <Hint
            className="ml-2"
            text={`모델 × reasoning effort × 시스템 프롬프트 변형 × 검색 설정을 탐색해 축 통과율을 올립니다. 채점은 전 과정 KOLAS 채점기(${GRADER_MODEL})가 맡습니다.`}
          />
        </h1>
      </div>


      {/* 1. 실험·측정 선택 */}
      <section className="space-y-3 rounded border p-4">
        <h2 className="font-semibold">1. 근거 M2 측정</h2>
        <div>
          <label className="block text-sm">
            M2 측정 (LLM 트랙 4축 · 완료된 것만)
            <select
              aria-label="측정 선택"
              className="mt-1 w-full rounded border px-3 py-2 text-sm"
              value={measurementId}
              onChange={(e) => { resetForm({ keepMeasurement: true }); setMeasurementId(e.target.value); }}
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

        {effectiveCategory && (
          <p className="text-sm text-gray-600">평가 축: <span className="font-medium">{effectiveCategory}</span></p>
        )}
        {effectiveCategory && (
          <FixedPlanBox<LlmFixedPlan>
            track="llm"
            category={effectiveCategory}
            state={fixedState}
            sha256={fixedPlan?.sha256 ?? null}
            comboCount={fixedState === "applied" ? comboCount : null}
            disabledReason={basePrompt.trim() ? null : "운영 페르소나를 아직 받지 못했습니다 — 잠시 뒤 다시 누르세요"}
            onApply={applyFixedPlan}
          />
        )}
      </section>

      {/* 2. 기본 프롬프트 + 제안 */}
      <section className="space-y-3 rounded border p-4">
        <h2 className="font-semibold">2. 프롬프트 변형</h2>
        <div className="flex items-center gap-2 text-sm">
          <span>기본 시스템 프롬프트 (현재 운영 페르소나 원문)</span>
          <button
            type="button"
            className="rounded border px-2 py-1 text-xs hover:bg-gray-50 disabled:opacity-50"
            disabled={!personaQuery.data?.system_prompt}
            onClick={async () => {
              // 기억해 둔 값이 아니라 새로 받아온다 — 출처는 test-agent 기동 때 읽은 원본(bootstrap)
              const fresh = await personaQuery.refetch();
              if (fresh.data?.system_prompt) setBasePrompt(fresh.data.system_prompt);
            }}
            title="test-agent가 기동 때 읽은 운영 페르소나 원본으로 되돌립니다 (판이 도는 중에도 변형이 섞이지 않음)"
          >
            운영 페르소나 불러오기
          </button>
          <button
            type="button"
            className="rounded border px-2 py-1 text-xs hover:bg-gray-50"
            onClick={() => mdInputRef.current?.click()}
            title="운영 페르소나 대신 다른 원문으로 시험할 때만"
          >
            MD 파일 업로드
          </button>
          {personaQuery.data?.persona_sha256 && (
            <span className="text-xs text-gray-500">
              {basePrompt && basePrompt !== personaQuery.data.system_prompt ? (
                <span className="text-amber-700">현재 입력은 운영 페르소나와 다름</span>
              ) : (
                "운영 페르소나와 동일"
              )}
              <Hint text={`운영 페르소나 sha256 ${personaQuery.data.persona_sha256}`} />
            </span>
          )}
          <input
            ref={mdInputRef}
            type="file"
            accept=".md,.txt"
            className="hidden"
            onChange={(e) => { void handleMdUpload(e.target.files?.[0]); e.target.value = ""; }}
          />
        </div>
        <label className="block text-sm">
          <textarea
            aria-label="기본 시스템 프롬프트"
            className="mt-1 h-32 w-full rounded border px-3 py-2 font-mono text-xs"
            value={basePrompt}
            onChange={(e) => setBasePrompt(e.target.value)}
            placeholder="운영 페르소나를 자동으로 불러옵니다"
          />
        </label>
        <div className="flex gap-2">
          <button
            type="button"
            className="rounded bg-blue-600 px-3 py-2 text-sm font-medium text-white hover:bg-blue-700 disabled:opacity-50"
            disabled={!measurementId || suggestLoading}
            onClick={handleSuggest}
          >
            {suggestLoading ? "제안 생성 중… (수십 초)" : "실패 사례에서 제안 받기"}
          </button>
          <button
            type="button"
            className="rounded border px-3 py-2 text-sm hover:bg-gray-50 disabled:opacity-50"
            disabled={!basePrompt.trim() || variants.some((v) => v.system_prompt === basePrompt)}
            onClick={addBaseVariant}
          >
            기본 프롬프트를 변형으로 추가
          </button>
        </div>
        {suggestError && <p className="text-sm text-red-600">{suggestError}</p>}

        {plan && (
          <div className="rounded border bg-amber-50 p-3 text-sm">
            <p className="font-medium">탐색 계획 — 실패 원인 갈래별 손잡이 (검색 누락은 규칙이, 나머지는 채점기 모델이 가름)</p>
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
            <details className="mt-2 text-xs text-gray-700">
              <summary className="cursor-pointer text-gray-500">
                안내 {plan.notes.length}건 · 아래 3·4번이 이 계획대로 채워졌습니다 — 고쳐서 확정하세요
              </summary>
              <ul className="mt-1 list-disc pl-5">
                {plan.notes.map((n, i) => <li key={i}>{n}</li>)}
              </ul>
            </details>
          </div>
        )}

        {suggestions.length > 0 && (
          <ul className="space-y-2">
            {suggestions.map((s) => (
              <li key={s.name} className="rounded border bg-gray-50 p-3 text-sm">
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <p className="font-medium">
                      {s.name}
                      {s.adopted === false && (
                        <span className="ml-2 rounded bg-gray-200 px-1.5 py-0.5 text-xs font-normal text-gray-600" title="계획이 조합 수를 100 근처로 맞추느라 뺀 후보 — 채택하면 조합 수가 다시 계산됩니다">보류</span>
                      )}
                      <Hint text={`근거 ${s.based_on.join(", ")} — ${s.rationale}`} />
                    </p>
                    <p className="mt-1 whitespace-pre-wrap">{s.instruction}</p>
                  </div>
                  <button
                    type="button"
                    className="shrink-0 rounded border px-2 py-1 text-xs hover:bg-white disabled:opacity-50"
                    disabled={adopted.some((a) => a.name === s.name)}
                    onClick={() => adoptSuggestion(s)}
                  >
                    {adopted.some((a) => a.name === s.name) ? "채택됨" : "지시 채택"}
                  </button>
                </div>
              </li>
            ))}
          </ul>
        )}

        {adopted.length > 0 && (
          <div className="space-y-1">
            <h3 className="text-sm font-medium">
              채택한 지시 {adopted.length}개
              <Hint text={`지시 부분집합 ${2 ** adopted.length - 1}개로 자동 전개됩니다 (기본 프롬프트만인 변형은 미포함 — 필요하면 "기본 프롬프트를 변형으로 추가")`} />
            </h3>
            <div className="flex flex-wrap gap-1.5">
              {adopted.map((a) => (
                <span key={a.name} className="flex items-center gap-1 rounded-full border bg-gray-50 px-2 py-0.5 text-xs">
                  {a.name}
                  <button
                    type="button"
                    aria-label={`지시 ${a.name} 삭제`}
                    className="text-gray-400 hover:text-red-600"
                    onClick={() => removeAdopted(a.name)}
                  >
                    ×
                  </button>
                </span>
              ))}
            </div>
          </div>
        )}

        {variants.length > 0 && (
          <div className="space-y-2">
            <h3 className="text-sm font-medium">확정 변형 목록 ({variants.length}개)</h3>
            <div className="max-h-96 overflow-y-auto rounded border divide-y">
              {variants.map((v, i) => (
                <div key={i} className="px-3 py-1.5">
                  <div className="flex items-center gap-2">
                    <input
                      aria-label={`변형 ${i} 이름`}
                      className="w-64 rounded border px-2 py-1 text-sm"
                      value={v.name}
                      onChange={(e) => updateVariant(i, { name: e.target.value })}
                    />
                    <span className="text-xs text-gray-500">
                      {v.system_prompt.startsWith(basePrompt)
                        ? `+${v.system_prompt.slice(basePrompt.length).split("\n").filter(Boolean).length}줄`
                        : "편집됨"}
                    </span>
                    <button
                      type="button"
                      className="ml-auto rounded border px-2 py-1 text-xs hover:bg-gray-50"
                      onClick={() => setOpenIndex(openIndex === i ? null : i)}
                    >
                      {openIndex === i ? "접기" : "펼치기"}
                    </button>
                    <button
                      type="button"
                      className="rounded border px-2 py-1 text-xs text-red-600 hover:bg-red-50"
                      onClick={() => { setVariants((prev) => prev.filter((_, j) => j !== i)); setOpenIndex(null); }}
                    >
                      삭제
                    </button>
                  </div>
                  {openIndex === i && (
                    <>
                      <textarea
                        aria-label={`변형 ${i} 프롬프트`}
                        className="mt-2 h-24 w-full rounded border px-2 py-1 font-mono text-xs"
                        value={v.system_prompt}
                        onChange={(e) => updateVariant(i, { system_prompt: e.target.value })}
                      />
                      {basePrompt.trim() && (
                        <pre className="mt-2 max-h-64 overflow-auto rounded border bg-gray-50 p-2 font-mono text-xs leading-5">
                          {compactDiff(basePrompt, v.system_prompt).map((line, k) =>
                            line.type === "skip" ? (
                              <div key={k} className="text-gray-400">
                                {"  ⋯ 기본과 동일 ("}{line.text}{"줄)"}
                              </div>
                            ) : (
                              <div
                                key={k}
                                className={
                                  line.type === "added"
                                    ? "bg-green-100 text-green-900"
                                    : "bg-red-100 text-red-900 line-through"
                                }
                              >
                                {line.type === "added" ? "+ " : "− "}
                                {line.text || " "}
                              </div>
                            )
                          )}
                        </pre>
                      )}
                    </>
                  )}
                </div>
              ))}
            </div>
          </div>
        )}
      </section>

      {/* 3. 모델·effort */}
      <section className="space-y-3 rounded border p-4">
        <div className="flex items-center gap-3">
          <h2 className="font-semibold">3. 모델 · verbosity · 검색 설정</h2>
          <button
            type="button"
            className="rounded border px-2 py-1 text-xs hover:bg-gray-50"
            title="기준 구성 = test-agent 운영 그 자체: gpt-5.6-luna × verbosity 기본 × 검색 축 미사용 × 기본 반복 0"
            onClick={() => { setPairs(BASELINE_PAIRS); setVerbosities([""]); setRetrievalSettings(null); setBaselineRepeats(DEFAULT_BASELINE_REPEATS); }}
          >
            기준 구성으로 초기화
          </button>
        </div>
        <div className="flex flex-wrap items-center gap-3 text-sm">
          <span className="text-gray-600">
            모델
            <Hint text={`도구 장착 판에서 화면 후보 모델은 전부 reasoning effort none만 받으므로(실측) effort는 자동으로 none이 실린다. ${GRADER_MODEL}은 채점기라 후보 불가. 모델명에 마우스를 올리면 후보인 이유가 보인다.`} />
          </span>
          {Object.keys(MODEL_EFFORTS).map((m) => (
            <label key={m} className="flex items-center gap-1" title={MODEL_NOTE[m]}>
              <input type="checkbox" aria-label={m} checked={isModelChecked(m)} onChange={() => toggleModel(m)} />
              {m}
            </label>
          ))}
        </div>
        <div className="flex flex-wrap items-center gap-3 text-sm">
          <span className="text-gray-600">verbosity (생성 분량 축):</span>
          {VERBOSITIES.map((v) => (
            <label key={v.label} className="flex items-center gap-1">
              <input
                type="checkbox"
                checked={v.value === "" || verbosities.includes(v.value)}
                disabled={v.value === ""}
                onChange={() => toggle(verbosities, setVerbosities, v.value)}
              />
              {v.label}
            </label>
          ))}
          <Hint text="기본(미지정)은 항상 포함 — 운영과 같은 조건이 모든 판의 대조군" />
        </div>
        <div className="space-y-1 text-sm">
          <div className="flex items-center gap-3">
            <span className="text-gray-600">
              검색 설정 축 (top_k × chunk_size)
              <Hint text="overlap은 50 고정. chunk를 바꾸는 조합은 test-agent가 문서를 다시 쪼갠다(1초 미만). 판이 끝나면 운영 값으로 되돌린다." />
            </span>
            <span className="text-xs text-gray-500">
              {retrievalSettings ? `${retrievalSettings.length}개 선택` : "미사용 — test-agent 현재 값 유지"}
            </span>
          </div>
          <table className="text-xs">
            <thead>
              <tr className="text-gray-600">
                <th className="pr-3 text-left font-normal">chunk ＼ top_k</th>
                {RETRIEVAL_TOP_KS.map((k) => <th key={k} className="px-2 font-normal">{k}</th>)}
              </tr>
            </thead>
            <tbody>
              {RETRIEVAL_CHUNKS.map((c) => (
                <tr key={c}>
                  <td className="py-0.5 pr-3" title={c === 2000 ? "문서 하나가 청크 하나 — top_k ≥ 10이면 문서 전체 투입(검색 없음)" : undefined}>{c}</td>
                  {RETRIEVAL_TOP_KS.map((k) => (
                    <td key={k} className="px-2 text-center">
                      <input type="checkbox" aria-label={`top_k ${k} × chunk ${c}`} checked={isRetrievalChecked(k, c)} onChange={() => toggleRetrieval(k, c)} />
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <div className="flex items-center gap-2 text-sm">
          <span className="text-gray-600">기본 조합 반복:</span>
          <input
            type="number"
            aria-label="기본 조합 반복 수"
            className="w-16 rounded border px-2 py-1"
            min={0}
            max={10}
            value={baselineRepeats}
            onChange={(e) => setBaselineRepeats(Math.max(0, Math.min(10, Number(e.target.value) || 0)))}
          />
          <span className="text-gray-600">회</span>
          <Hint text="운영 구성 그대로를 판 맨 앞에 넣어 같은 날 기준선과 잡음 폭을 남긴다 (best 선발 제외). 개선이 1~2건 단위로 갈리는 축에서 2회 이상 권장" />
        </div>
      </section>

      {/* 4. 조합 미리보기 + 시작 */}
      <section className="space-y-3 rounded border p-4">
        <h2 className="font-semibold">4. 조합 미리보기</h2>
        <p className="text-sm">
          <span title="3번에서 체크한 모델 수 (effort는 도구 장착 판 유효값 none으로 자동)">모델 {pairCount}</span>
          {" × "}
          <span title="3번의 검색 설정 축 — 미사용이면 1(현재 값)">검색 설정 {retrievalCount}</span>
          {" × "}
          <span title="3번의 verbosity 축 — 기본(미지정) 포함">verbosity {verbosities.length}</span>
          {" × "}
          <span title="2번의 확정 변형 목록 수">프롬프트 변형 {variants.length}</span>
          {" + "}
          <span title="3번의 기본 조합 반복 수">기본 반복 {baselineRepeats}</span>
          {" = "}
          <span className="font-bold">조합 {comboCount}개</span>
          <span className="ml-2 text-xs text-gray-500">
            · 예상 소요 약 {Math.ceil((comboCount * SECONDS_PER_COMBO) / 60)}분
          </span>
          <Hint text={`권장 ~${RECOMMENDED_COMBINATIONS}개 (인증 해석: 100회차 = 조합 100개). 예상 소요는 조합당 ~${SECONDS_PER_COMBO}초 실측 기준`} />
        </p>
        <button
          type="button"
          className="rounded bg-blue-600 px-4 py-2 text-sm font-medium text-white hover:bg-blue-700 disabled:opacity-50"
          disabled={!canStart || starting}
          onClick={handleStart}
        >
          {starting ? "시작 중…" : "LLM 트랙 최적화 시작"}
        </button>
        {error && <p className="text-sm text-red-600">{error}</p>}

        {taskId && (
          <div className="rounded border bg-gray-50 p-3 text-sm">
            <p>작업: {taskId}</p>
            <p>상태: {pollState ?? "확인 중…"}</p>
            {pollState === "PROGRESS" && progressRunId && (
              <div className="mt-2 space-y-2">
                <p>
                  조합 {doneCount}
                  {totalCount != null ? ` / ${totalCount}` : ""} 완료
                  {totalCount != null && doneCount > 0 && doneCount < totalCount && (
                    <span className="ml-2 text-xs text-gray-500">
                      (남은 예상 ~{Math.ceil(((totalCount - doneCount) * 50) / 60)}분 · 조합당 ~50초 기준)
                    </span>
                  )}
                </p>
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
                    onClick={() => { setTaskId(null); resetForm(); }}
                    title="완료 화면을 닫고 폼을 기준 구성으로 초기화합니다 — 이 판은 아래 판 기록에서 계속 볼 수 있습니다"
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

      {!taskId && <RunHistoryPanel track="llm" />}
    </div>
  );
}
