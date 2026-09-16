/**
 * M3 최적화 설정 유틸리티
 *
 * Streamlit frontend/components/m3_config_utils.py에서 이식.
 */

import type { ModuleSelection } from "@/lib/types/m3";

// ---------- 추천 기준 메트릭 그룹 ----------
//
// 이 목록은 "선택 대상"이 아니라 "영역 분류표"다. M2 aggregate_metrics에 실제로
// 들어있는 메트릭만 매칭되므로, 활성 프리셋에 없는 메트릭이 남아 있어도 무해하며
// 프리셋을 baseline/semsim3으로 되돌릴 때 그대로 동작한다.
// modules/m3/analyzer.py의 RETRIEVAL_METRICS/GENERATION_METRICS와 동기화할 것.

const RETRIEVAL_RECOMMENDATION_METRICS = [
  "context_precision",
  "context_recall",
  "context_f1",
  "ndcg",
];

const GENERATION_RECOMMENDATION_METRICS = [
  "answer_relevancy",
  "faithfulness",
  "semantic_similarity",
];

// ---------- Public API ----------

/**
 * 다양한 형태의 node selection 데이터를 표준 구조로 정규화한다.
 */
export function normalizeNodeSelections(
  raw: unknown
): Record<string, { modules: ModuleSelection[] }> {
  const normalized: Record<string, { modules: ModuleSelection[] }> = {};

  if (!raw || typeof raw !== "object") return normalized;

  const entries: Array<[string, unknown]> = Array.isArray(raw)
    ? raw
        .filter((item): item is Record<string, unknown> => typeof item === "object" && item !== null)
        .map((item) => [String(item.node_type ?? ""), item])
    : Object.entries(raw as Record<string, unknown>);

  for (const [nodeType, value] of entries) {
    if (!nodeType) continue;

    const modules: ModuleSelection[] = [];

    if (typeof value === "object" && value !== null) {
      const val = value as Record<string, unknown>;
      if (Array.isArray(val.modules)) {
        for (const mod of val.modules) {
          if (typeof mod !== "object" || mod === null) continue;
          const m = mod as Record<string, unknown>;
          const moduleType = String(m.module_type ?? "").trim();
          if (!moduleType) continue;
          modules.push({
            module_type: moduleType,
            parameters:
              typeof m.parameters === "object" && m.parameters !== null
                ? { ...(m.parameters as Record<string, unknown>) }
                : {},
          });
        }
      } else {
        const moduleType = String(val.module_type ?? "").trim();
        if (moduleType) {
          modules.push({
            module_type: moduleType,
            parameters:
              typeof val.parameters === "object" && val.parameters !== null
                ? { ...(val.parameters as Record<string, unknown>) }
                : {},
          });
        }
      }
    }

    if (modules.length > 0) {
      normalized[nodeType] = { modules };
    }
  }

  return normalized;
}

/**
 * AutoRAG 파이프라인 노드 실행 순서.
 * query_expansion → retrieval → passage_* → prompt_maker → generator
 */
const PIPELINE_NODE_ORDER = [
  "query_expansion",
  "retrieval",
  "passage_augmenter",
  "passage_reranker",
  "passage_filter",
  "passage_compressor",
  "prompt_maker",
  "generator",
];

/**
 * UI 구조 → API 요청용 list 변환. 파이프라인 순서대로 정렬한다.
 */
export function serializeNodeSelections(
  selections: Record<string, { modules: ModuleSelection[] }>
): Array<{ node_type: string; modules: ModuleSelection[] }> {
  const normalized = normalizeNodeSelections(selections);
  const entries = Object.entries(normalized).filter(
    ([, sel]) => sel.modules.length > 0
  );

  // 파이프라인 순서대로 정렬 (목록에 없는 노드는 끝에)
  entries.sort(([a], [b]) => {
    const ia = PIPELINE_NODE_ORDER.indexOf(a);
    const ib = PIPELINE_NODE_ORDER.indexOf(b);
    return (ia === -1 ? 999 : ia) - (ib === -1 ? 999 : ib);
  });

  return entries.map(([nodeType, sel]) => ({
    node_type: nodeType,
    modules: sel.modules.map((m) => ({
      module_type: m.module_type,
      parameters: Object.fromEntries(
        Object.entries(m.parameters).map(([k, v]) => [
          k,
          typeof v === "string" ? parseSearchCandidates(v) : v,
        ])
      ),
    })),
  }));
}

/**
 * 선택된 노드별 후보 수와 모듈 목록을 요약 테이블용 데이터로 변환한다.
 */
export function buildCandidateSummaryRows(
  selections: Record<string, { modules: ModuleSelection[] }>
): Array<{ node_type: string; candidate_count: number; module_types: string }> {
  const normalized = normalizeNodeSelections(selections);
  return Object.entries(normalized)
    .filter(([, sel]) => sel.modules.length > 0)
    .map(([nodeType, sel]) => {
      const moduleTypes = sel.modules.map((m) => m.module_type);
      return {
        node_type: nodeType,
        candidate_count: moduleTypes.length,
        module_types: moduleTypes.join(", "),
      };
    });
}

export interface AutoRecommendationRow {
  focus_area: string;
  recommended_nodes: string[];
  trigger_metrics: string;
  source: string;
}

/**
 * M2 aggregate_metrics를 바탕으로 자동 추천 대상을 만든다.
 */
export function buildAutoRecommendationRows(
  aggregateMetrics: Record<string, number> | null | undefined,
  threshold = 0.7
): AutoRecommendationRow[] {
  if (!aggregateMetrics || typeof aggregateMetrics !== "object") return [];

  const rows: AutoRecommendationRow[] = [];

  const retrievalHits = RETRIEVAL_RECOMMENDATION_METRICS
    .filter((m) => {
      const score = aggregateMetrics[m];
      return typeof score === "number" && score < threshold;
    })
    .map((m) => `${m}=${aggregateMetrics[m].toFixed(2)}`);

  if (retrievalHits.length > 0) {
    rows.push({
      focus_area: "retrieval",
      recommended_nodes: ["retrieval"],
      trigger_metrics: retrievalHits.join(", "),
      source: `M2 aggregate_metrics (< ${threshold.toFixed(2)})`,
    });
  }

  const generationHits = GENERATION_RECOMMENDATION_METRICS
    .filter((m) => {
      const score = aggregateMetrics[m];
      return typeof score === "number" && score < threshold;
    })
    .map((m) => `${m}=${aggregateMetrics[m].toFixed(2)}`);

  if (generationHits.length > 0) {
    rows.push({
      focus_area: "generation",
      recommended_nodes: ["prompt_maker", "generator"],
      trigger_metrics: generationHits.join(", "),
      source: `M2 aggregate_metrics (< ${threshold.toFixed(2)})`,
    });
  }

  return rows;
}

/**
 * 쉼표 구분 문자열을 타입 추론된 리스트로 파싱한다.
 */
export function parseSearchCandidates(raw: string): unknown[] {
  const tokens = String(raw)
    .split(",")
    .map((t) => t.trim())
    .filter(Boolean);
  if (tokens.length === 0) return [];

  return tokens.map((token) => {
    const num = Number(token);
    if (!isNaN(num)) {
      return token.includes(".") ? num : Math.trunc(num);
    }
    const lower = token.toLowerCase();
    if (lower === "true" || lower === "yes") return true;
    if (lower === "false" || lower === "no") return false;
    return token;
  });
}

/**
 * generator만 있고 prompt_maker 없으면 경고 문자열을 반환한다.
 */
export function getPipelineContractWarning(
  selections: Record<string, { modules: ModuleSelection[] }>
): string | null {
  const normalized = normalizeNodeSelections(selections);
  const activeNodes = new Set(Object.keys(normalized));

  if (activeNodes.has("generator") && !activeNodes.has("prompt_maker")) {
    return "generator를 사용하려면 prompt_maker 노드를 함께 선택해주세요.";
  }

  return null;
}

// ---------- FE-5.2: Report Utility Functions ----------

/**
 * 초 단위를 "N분 N초" 또는 "N.1초" 형식으로 변환한다.
 * 60초 이상이면 "N분 N초" (정수, 소수점 버림), 미만이면 "N.1초" (소수점 1자리).
 */
export function formatDuration(seconds: number): string {
  if (seconds >= 60) {
    const min = Math.floor(seconds / 60);
    const sec = Math.floor(seconds % 60);
    return `${min}분 ${sec}초`;
  }
  return `${seconds.toFixed(1)}초`;
}

/**
 * 초 단위를 "N분 N.1초" 형식으로 변환한다 (소수점 유지).
 * Trial 비교 테이블의 상세 시간 표시에 사용.
 */
export function formatDurationDetail(seconds: number): string {
  if (seconds >= 60) {
    const min = Math.floor(seconds / 60);
    const sec = seconds % 60;
    return `${min}분 ${sec.toFixed(1)}초`;
  }
  return `${seconds.toFixed(1)}초`;
}

/**
 * ISO 문자열 2개로 경과 시간 문자열을 계산한다.
 * null 입력 시 "-" 반환.
 */
export function calculateElapsedTime(
  startedAt: string | null,
  completedAt: string | null
): string {
  if (!startedAt || !completedAt) return "-";
  const start = new Date(startedAt).getTime();
  const end = new Date(completedAt).getTime();
  const diffSeconds = (end - start) / 1000;
  if (isNaN(diffSeconds) || diffSeconds < 0) return "-";
  return formatDuration(diffSeconds);
}

/**
 * 메트릭을 최종 평가용(objective)과 참고용(reference)으로 분리한다.
 * Streamlit split_metric_scores 이식.
 */
export function splitMetricScores(
  metrics: Record<string, number>,
  objectiveMetricNames: string[]
): { objective: Record<string, number>; reference: Record<string, number> } {
  const objective: Record<string, number> = {};
  const reference: Record<string, number> = {};
  const objSet = new Set(objectiveMetricNames);

  for (const [key, value] of Object.entries(metrics)) {
    if (objSet.has(key)) {
      objective[key] = value;
    } else {
      reference[key] = value;
    }
  }

  return { objective, reference };
}

/**
 * Record<string, number>를 "metric=score, ..." 형식 문자열로 변환한다.
 * 빈 객체면 "-" 반환.
 */
export function formatMetricScores(metrics: Record<string, number>): string {
  const entries = Object.entries(metrics);
  if (entries.length === 0) return "-";
  return entries.map(([k, v]) => `${k}=${v.toFixed(4)}`).join(", ");
}

/**
 * 개선율을 "N.1% (metric)" 형식으로 변환한다.
 * null이면 "-" 반환.
 */
export function formatImprovementRate(
  rate: number | null,
  bestMetric: string | null
): string {
  if (rate === null || rate === undefined) return "-";
  const formatted = `${rate.toFixed(1)}%`;
  if (bestMetric) return `${formatted} (${bestMetric})`;
  return formatted;
}

/**
 * hybrid 자동 보정 안내 문자열을 반환한다.
 */
export function getPipelineAutoAdjustInfo(
  selections: Record<string, { modules: ModuleSelection[] }>
): string | null {
  const normalized = normalizeNodeSelections(selections);
  const activeNodes = new Set(Object.keys(normalized));
  const adjustments: string[] = [];

  const retrievalModules = new Set(
    (normalized.retrieval?.modules ?? []).map((m) => m.module_type)
  );
  const hybridModules = new Set(
    [...retrievalModules].filter((m) => m === "hybrid_rrf" || m === "hybrid_cc")
  );

  // hybrid 선택 시 bm25/vectordb 자동 추가 안내
  if (hybridModules.size > 0) {
    const required = new Set(["bm25", "vectordb"]);
    const missing = [...required].filter((m) => !retrievalModules.has(m));
    if (missing.length > 0) {
      adjustments.push(
        `hybrid retrieval에 필요한 ${missing.sort().join(", ")}이(가) 자동 추가됩니다.`
      );
    }
  }

  // middle node 또는 특수 prompt_maker 선택 시
  const middleNodeTypes = new Set([
    "passage_augmenter",
    "passage_reranker",
    "passage_filter",
    "passage_compressor",
  ]);
  const specialPmModules = new Set([
    "long_context_reorder",
    "window_replacement",
  ]);

  const pmModules = new Set(
    (normalized.prompt_maker?.modules ?? []).map((m) => m.module_type)
  );

  const hasMiddle = [...activeNodes].some((n) => middleNodeTypes.has(n));
  const hasSpecialPm = [...pmModules].some((m) => specialPmModules.has(m));

  if ((hasMiddle || hasSpecialPm) && hybridModules.size === 0) {
    const reasons: string[] = [];
    const activeMiddle = [...activeNodes]
      .filter((n) => middleNodeTypes.has(n))
      .sort();
    if (activeMiddle.length > 0) reasons.push(activeMiddle.join(", "));
    const activeSpecialPm = [...pmModules]
      .filter((m) => specialPmModules.has(m))
      .sort();
    if (activeSpecialPm.length > 0) reasons.push(activeSpecialPm.join(", "));
    adjustments.push(
      `${reasons.join(", ")} 사용을 위해 hybrid_rrf + bm25 + vectordb가 자동 추가됩니다.`
    );
  }

  if (adjustments.length === 0) return null;
  return adjustments.join(" / ");
}

const MIDDLE_NODE_TYPES = new Set(["passage_augmenter", "passage_reranker", "passage_filter", "passage_compressor"]);
const HYBRID_RETRIEVAL = new Set(["hybrid_rrf", "hybrid_cc"]);

/**
 * RAG 판 조합 수 — 서버 전개(rag_optimize의 expand_parameter_grid + build_combination_requests)와 같은 셈 (PLAN §14).
 * 값마다 조합 하나: 노드 안은 (모듈마다 파라미터 값 개수의 곱)을 더하고, 노드끼리 곱한다.
 * 중간 노드가 있으면 retrieval은 hybrid 모듈만 조합이 되고, hybrid가 없으면 1(빌더가 hybrid를 주입).
 * 입력은 serializeNodeSelections 결과(파라미터가 배열).
 */
export function countPipelineCombos(
  nodes: Array<{ node_type: string; modules: ModuleSelection[] }>
): { total: number; perNode: Array<{ node_type: string; count: number }> } {
  const hasMiddle = nodes.some((n) => MIDDLE_NODE_TYPES.has(n.node_type) && n.modules.length > 0);
  const perNode: Array<{ node_type: string; count: number }> = [];
  let total = 1;
  for (const node of nodes) {
    let modules = node.modules;
    if (node.node_type === "retrieval" && hasMiddle) {
      modules = modules.filter((m) => HYBRID_RETRIEVAL.has(m.module_type));
      if (modules.length === 0) {
        perNode.push({ node_type: node.node_type, count: 1 });
        continue;
      }
    }
    if (modules.length === 0) continue;
    const count = modules.reduce(
      (sum, m) =>
        sum +
        Object.values(m.parameters).reduce<number>(
          (prod, v) => prod * Math.max(Array.isArray(v) ? v.length : 1, 1),
          1
        ),
      0
    );
    perNode.push({ node_type: node.node_type, count });
    total *= count;
  }
  return { total, perNode };
}

type RagComboNode = { node_type: string; modules: { module_type: string; parameters: Record<string, unknown> }[] };

/** 노드를 대표하는 모듈 — retrieval은 hybrid가 있으면 hybrid(bm25·vectordb는 선행 모듈), 아니면 첫 모듈 */
function representativeModule(node: RagComboNode) {
  return node.modules.find((m) => m.module_type.startsWith("hybrid")) ?? node.modules[0];
}

/**
 * RAG 판 조합 표의 열 — combo_config가 파이프라인 노드 JSON이라 LLM 판의 평평한 키(top_k·model)가 없다 (PLAN §14).
 * 조합끼리 갈리는 노드만 열로 만들고(조합이 하나면 전부), 값에는 대표 모듈 + 갈리는 파라미터만 붙인다. prompt는 뺀다.
 */
export function buildRagComboColumns(configs: Record<string, unknown>[]): {
  columns: { key: string; label: string }[];
  cells: Record<string, string>[];
} {
  const nodeLists = configs.map((c) => (Array.isArray(c.nodes) ? (c.nodes as RagComboNode[]) : null));
  if (nodeLists.some((n) => n == null) || configs.length === 0) return { columns: [], cells: [] };

  const nodeTypes: string[] = [];
  for (const nodes of nodeLists as RagComboNode[][])
    for (const n of nodes) if (!nodeTypes.includes(n.node_type)) nodeTypes.push(n.node_type);

  const columns: { key: string; label: string }[] = [];
  const cells: Record<string, string>[] = configs.map(() => ({}));
  // 청크 크기(SPEC_m3-fixed-plans §1): 노드가 아니라 조합의 corpus 표식 — 갈릴 때만 열 (TrialResultsTable이 combo_config.chunk_size를 읽는다)
  const chunks = configs.map((c) => (c.chunk_size == null ? "" : String(c.chunk_size)));
  if (chunks.some(Boolean) && (configs.length === 1 || new Set(chunks).size > 1)) {
    columns.push({ key: "chunk_size", label: "청크" });
  }
  for (const nodeType of nodeTypes) {
    const reps = (nodeLists as RagComboNode[][]).map((nodes) => {
      const node = nodes.find((n) => n.node_type === nodeType);
      return node ? representativeModule(node) : undefined;
    });
    const paramKeys = new Set<string>();
    for (const r of reps) for (const k of Object.keys(r?.parameters ?? {})) if (k !== "prompt") paramKeys.add(k);
    const varying = [...paramKeys].filter(
      (k) => new Set(reps.map((r) => JSON.stringify(r?.parameters?.[k] ?? null))).size > 1
    );
    const texts = reps.map((r) =>
      r ? [r.module_type, ...varying.map((k) => `${k}=${String(r.parameters?.[k] ?? "")}`)].join(" ") : "—"
    );
    if (configs.length > 1 && new Set(texts).size === 1) continue;
    columns.push({ key: `node:${nodeType}`, label: nodeType });
    texts.forEach((t, i) => (cells[i][nodeType] = t));
  }
  return { columns, cells };
}

/** 조합당 실측 (PLAN §12, 100건 기준) — 예상 소요 시간 표시용 */
export const SECONDS_PER_COMBO = 74.3;
/**
 * generator 밖에서 LLM을 부르는 모듈 — 조합당 더 드는 시간(초). 서버 rag_plan_suggester.SLOW_MODULE_SECONDS와 같은 값.
 * 2026-09-03 실측(100건, 기준 138초 대비): query_decompose +4, rankgpt +40, refine +38. 나머지는 같은 호출 패턴으로 추정.
 */
const SLOW_MODULE_SECONDS: Record<string, number> = {
  "query_expansion/query_decompose": 10,
  "query_expansion/hyde": 10,
  "query_expansion/multi_query_expansion": 10,
  "passage_reranker/rankgpt": 40,
  "passage_compressor/refine": 40,
  "passage_compressor/tree_summarize": 40,
};

export function slowModuleSeconds(nodeType: string, moduleType: string): number {
  return SLOW_MODULE_SECONDS[`${nodeType}/${moduleType}`] ?? 0;
}

/** 예상 소요(초) = 조합 수 × 기준 + 느린 모듈이 든 조합 수(전체 × 모듈 크기/노드 합) × 가중치 */
export function estimatePipelineSeconds(nodes: Array<{ node_type: string; modules: ModuleSelection[] }>): number {
  const { total, perNode } = countPipelineCombos(nodes);
  let seconds = total * SECONDS_PER_COMBO;
  const size = (m: ModuleSelection) =>
    Object.values(m.parameters).reduce<number>((p, v) => p * Math.max(Array.isArray(v) ? v.length : 1, 1), 1);
  for (const node of nodes) {
    const counted = perNode.find((n) => n.node_type === node.node_type);
    if (!counted) continue;
    const nodeTotal = node.modules.reduce((s, m) => s + size(m), 0) || 1;
    for (const m of node.modules) {
      const extra = slowModuleSeconds(node.node_type, m.module_type);
      if (extra) seconds += (total * size(m)) / nodeTotal * extra;
    }
  }
  return seconds;
}

/** 파라미터 값 정규화 — "3, 5" 문자열·[3,5] 배열·"openai"·["openai"]를 같은 모양으로 (고정 계획 적용 여부 비교용) */
function normalizeParamValue(v: unknown): unknown {
  if (Array.isArray(v)) return v.length === 1 ? normalizeParamValue(v[0]) : v.map(normalizeParamValue);
  if (typeof v === "string") {
    if (v.includes(",")) return normalizeParamValue(parseSearchCandidates(v));
    const t = v.trim();
    return t !== "" && !Number.isNaN(Number(t)) ? Number(t) : t;
  }
  return v;
}

/**
 * RAG 고정 계획과 폼의 비교 키 (SPEC_m3-fixed-plans §3). prompt·batch는 손잡이가 아니라 뺀다.
 * 같은 문자열이면 "고정 계획 적용 중", 다르면 "벗어남".
 */
export function ragPlanSnapshot(
  nodes: Array<{ node_type: string; modules: ModuleSelection[] }>,
  chunkSizes: number[],
  baselineRepeats: number
): string {
  const normNodes = nodes
    .filter((n) => n.modules.length > 0)
    .map((n) => ({
      node_type: n.node_type,
      modules: n.modules
        .map((m) => ({
          module_type: m.module_type,
          parameters: Object.fromEntries(
            Object.entries(m.parameters)
              .filter(([k]) => k !== "prompt" && k !== "batch")
              .map(([k, v]) => [k, normalizeParamValue(v)])
              .sort(([a], [b]) => String(a).localeCompare(String(b)))
          ),
        }))
        .sort((a, b) => a.module_type.localeCompare(b.module_type)),
    }))
    .sort((a, b) => a.node_type.localeCompare(b.node_type));
  return JSON.stringify({ nodes: normNodes, chunk_sizes: [...chunkSizes].sort((a, b) => a - b), baseline_repeats: baselineRepeats });
}

/** 고정 계획의 노드를 폼 값(쉼표 문자열)으로 — 폼 규칙과 같다 */
export function fixedPlanNodesToSelections(
  nodes: Array<{ node_type: string; modules: ModuleSelection[] }>
): Record<string, { modules: ModuleSelection[] }> {
  const out: Record<string, { modules: ModuleSelection[] }> = {};
  for (const n of nodes) {
    out[n.node_type] = {
      modules: n.modules.map((m) => ({
        module_type: m.module_type,
        parameters: Object.fromEntries(
          Object.entries(m.parameters).map(([k, v]) => [k, Array.isArray(v) ? v.join(", ") : String(v)])
        ),
      })),
    };
  }
  return out;
}
