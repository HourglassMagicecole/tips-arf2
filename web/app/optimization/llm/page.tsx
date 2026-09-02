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
import { TrialResultsTable } from "@/components/m3/TrialResultsTable";
import { listExperiments } from "@/lib/api/experiments";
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
import type { LlmPromptVariant, VariantSuggestion } from "@/lib/types/m3";

/** 채점기 모델 — 자기 채점 금지라 후보로 고를 수 없다 (서버도 거부한다) */
const GRADER_MODEL = "gpt-5.6-terra";
/**
 * 도구 장착 판(LLM 트랙 전부)에서 모델별 유효 reasoning_effort — 백엔드
 * modules/m3/llm_track.py _TOOL_EFFORTS_BY_MODEL과 같은 표 (2026-09-02 실측).
 * sol은 운영 교체 후보가 아니라 기본 목록에서 뺐다 (백엔드는 허용).
 */
const MODEL_EFFORTS: Record<string, string[]> = {
  "gpt-5.6-luna": ["none"],
  "gpt-5.5": ["none"],
  "gpt-5.4": ["none"],
  "gpt-5.4-mini": ["none"],
  "gpt-5.4-nano": ["none"],
  "gpt-5.2": ["none", "low", "medium", "high"],
  "gpt-5-nano": ["minimal", "low", "medium", "high"],
};
/** 행렬 옆 한 줄 설명 — 왜 후보인지 */
const MODEL_NOTE: Record<string, string> = {
  "gpt-5.6-luna": "운영 모델 (기준)",
  "gpt-5.5": "같은 급 최신 대안",
  "gpt-5.4": "같은 급 대안",
  "gpt-5.4-mini": "저가 대안",
  "gpt-5.4-nano": "저가 대안",
  "gpt-5.2": "구세대 — 도구 장착에서 effort 축이 살아 있음",
  "gpt-5-nano": "저가 대안 — effort 축 있음",
};
const EFFORT_COLUMNS = ["none", "minimal", "low", "medium", "high"];
/** value "" = 기본(미지정) — verbosity를 요청에 싣지 않아 운영과 같은 모델 기본 동작 */
const VERBOSITIES = [
  { value: "", label: "기본(미지정)" },
  { value: "low", label: "low" },
  { value: "medium", label: "medium" },
  { value: "high", label: "high" },
];
/** 기준 구성 = test-agent 운영 그 자체 (재설계 §4) — 화면 초기값이자 초기화 대상 */
const BASELINE_PAIRS = ["gpt-5.6-luna|none"];
const MAX_COMBINATIONS = 200;
const RECOMMENDED_COMBINATIONS = 100;

export default function LlmOptimizationPage() {
  const [measurementId, setMeasurementId] = useState("");
  const [basePrompt, setBasePrompt] = useState("");
  const [category, setCategory] = useState("");
  const [suggestions, setSuggestions] = useState<VariantSuggestion[]>([]);
  const [suggestLoading, setSuggestLoading] = useState(false);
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
  const [taskId, setTaskId] = useState<string | null>(null);
  const [starting, setStarting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const experimentsQuery = useQuery({ queryKey: ["experiments"], queryFn: listExperiments });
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
  const comboCount = pairCount * verbosities.length * variants.length;
  const isCellChecked = (m: string, e: string) => pairs.includes(`${m}|${e}`);
  const toggleCell = (m: string, e: string) => {
    const key = `${m}|${e}`;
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
    setError(null);
    try {
      const res = await suggestVariants(measurementId);
      setSuggestions(res.suggestions);
      setCategory(res.category);
    } catch (e) {
      setError(e instanceof Error ? e.message : "제안 요청 실패");
    } finally {
      setSuggestLoading(false);
    }
  };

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
    efforts.length > 0 && comboCount <= MAX_COMBINATIONS && !taskId;

  return (
    <div className="mx-auto max-w-4xl space-y-6 p-6">
      <div>
        <h1 className="text-2xl font-bold">LLM 트랙 최적화</h1>
        <p className="mt-1 text-sm text-gray-600">
          모델 × reasoning effort × 시스템 프롬프트 변형을 탐색해 축 통과율을 올립니다. 채점은 전
          과정 KOLAS 채점기({GRADER_MODEL})가 맡습니다.
        </p>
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
        {experimentsQuery.data && experimentsQuery.data.length === 0 && (
          <p className="text-sm text-red-600">실험이 없습니다 — 실험 관리에서 하나 만들어 주세요.</p>
        )}
        {effectiveCategory && (
          <p className="text-sm text-gray-600">평가 축: <span className="font-medium">{effectiveCategory}</span></p>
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
            onClick={() => personaQuery.data && setBasePrompt(personaQuery.data.system_prompt)}
            title="test-agent /status의 현재 페르소나 원문으로 되돌립니다"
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
              운영 sha256 {personaQuery.data.persona_sha256.slice(0, 12)}
              {basePrompt && basePrompt !== personaQuery.data.system_prompt && " · 현재 입력은 운영과 다름"}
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
            placeholder="test-agent 운영 페르소나를 자동으로 불러옵니다. 변형들은 이 위에 지시를 더해 만들어집니다."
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

        {suggestions.length > 0 && (
          <ul className="space-y-2">
            {suggestions.map((s) => (
              <li key={s.name} className="rounded border bg-gray-50 p-3 text-sm">
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <p className="font-medium">{s.name}</p>
                    <p className="mt-1 whitespace-pre-wrap">{s.instruction}</p>
                    <p className="mt-1 text-xs text-gray-500">
                      근거: {s.based_on.join(", ")} — {s.rationale}
                    </p>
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
            <h3 className="text-sm font-medium">채택한 지시 ({adopted.length}개 → 변형 {2 ** adopted.length - 1}개로 자동 전개 · 기본은 미포함)</h3>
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
          <h2 className="font-semibold">3. 모델 · reasoning effort · verbosity</h2>
          <span className="text-xs text-gray-500">기준 구성: gpt-5.6-luna × none × verbosity 기본 (test-agent 운영 그 자체)</span>
          <button
            type="button"
            className="rounded border px-2 py-1 text-xs hover:bg-gray-50"
            onClick={() => { setPairs(BASELINE_PAIRS); setVerbosities([""]); }}
          >
            기준 구성으로 초기화
          </button>
        </div>
        <table className="text-sm">
          <thead>
            <tr className="text-xs text-gray-600">
              <th className="pr-4 text-left font-normal">모델 ＼ reasoning effort</th>
              {EFFORT_COLUMNS.map((e) => (
                <th key={e} className="px-2 font-normal">{e}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {Object.keys(MODEL_EFFORTS).map((m) => (
              <tr key={m}>
                <td className="py-0.5 pr-4">
                  {m}
                  <span className="ml-2 text-xs text-gray-400">{MODEL_NOTE[m]}</span>
                </td>
                {EFFORT_COLUMNS.map((e) => {
                  const valid = MODEL_EFFORTS[m].includes(e);
                  return (
                    <td key={e} className="px-2 text-center">
                      {valid ? (
                        <input
                          type="checkbox"
                          aria-label={`${m} × ${e}`}
                          checked={isCellChecked(m, e)}
                          onChange={() => toggleCell(m, e)}
                        />
                      ) : (
                        <span className="text-gray-300" title={`${m}은(는) 도구 장착 판에서 ${e}를 받지 않습니다`}>·</span>
                      )}
                    </td>
                  );
                })}
              </tr>
            ))}
          </tbody>
        </table>
        <p className="text-xs text-gray-500">
          회색 · = 그 모델이 도구 장착 판에서 받지 않는 값 (실측). {GRADER_MODEL}은 채점기라 후보 불가.
        </p>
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
          <span className="text-xs text-gray-500">(기본은 항상 포함 — 운영과 같은 미지정 조건이 대조군)</span>
        </div>
      </section>

      {/* 4. 조합 미리보기 + 시작 */}
      <section className="space-y-3 rounded border p-4">
        <h2 className="font-semibold">4. 조합 미리보기</h2>
        <p className="text-sm">
          모델×effort 유효 쌍 {pairCount} × verbosity {verbosities.length} × 변형 {variants.length} ={" "}
          <span className={comboCount > MAX_COMBINATIONS ? "font-bold text-red-600" : "font-bold"}>
            조합 {comboCount}개
          </span>
          <span className="ml-2 text-xs text-gray-500">
            (권장 ~{RECOMMENDED_COMBINATIONS} — 인증 해석 &quot;100회차 = 조합 100개&quot;, 상한 {MAX_COMBINATIONS})
          </span>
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
