/**
 * M3 (최적화) 모듈 타입 정의
 *
 * 백엔드 스키마(modules/m3/schemas.py)와 1:1 대응.
 */

import type { UUID, Timestamp } from "./common";

// ---------- Pipeline Registry ----------

export interface PipelineModule {
  module_type: string;
  description: string;
  default_parameters: Record<string, unknown>;
  required_env_vars: string[];
  missing_env_vars: string[];
  is_available: boolean;
}

export interface PipelineRegistry {
  nodes: Record<string, PipelineModule[]>;
  metrics: Record<string, string[]>;
  baseline_metrics: string[];
}

// ---------- Module / Node Selection ----------

export interface ModuleSelection {
  module_type: string;
  parameters: Record<string, unknown>;
}

export interface NodeSelection {
  node_type: string;
  modules: ModuleSelection[];
}

// ---------- Pipeline Config ----------

export interface PipelineConfigRequest {
  nodes: NodeSelection[];
  metrics: string[];
  project_dir: string;
  qa_data_path: string;
  corpus_data_path: string;
}

export interface PipelineConfigResponse {
  s3_path: string;
}

// ---------- Optimization ----------

export interface OptimizationStartRequest {
  config: PipelineConfigRequest;
  evaluation_run_id: string | null;
  experiment_id: string;
  objective_metrics: string[] | null;
}

export interface OptimizationStartResponse {
  task_id: string;
  optimization_status: string;
}

export interface TrialProgressEntry {
  trial_id: number;
  metrics: Record<string, number>;
  status: string;
}

export interface OptimizationProgressResponse {
  task_id: string;
  state: string;
  current_trial: number | null;
  total_trials: number | null;
  trial_metrics: TrialProgressEntry[] | null;
  optimization_run_id: string | null;
  step: string | null;
  ragas_current_trial: number | null;
  ragas_total_trials: number | null;
  result: Record<string, unknown> | null;
  error: Record<string, unknown> | null;
}

// ---------- Optimization Run / Report ----------

export interface OptimizationRun {
  id: UUID;
  experiment_id?: UUID;
  evaluation_run_id?: string | null;
  status: string;
  /** "llm" | "rag" | null(구 RAGAS) */
  track?: string | null;
  /** 평가 축 (KOLAS 판) */
  category?: string | null;
  /** not_started | in_review | completed */
  review_status?: string | null;
  meets_improvement_target?: boolean | null;
  /** 3-1 처리 속도 — 조합당 평균 초. 판이 끝나기 전엔 null */
  avg_trial_seconds?: number | null;
  meets_speed_target?: boolean | null;
  total_trials?: number;
  /** best 조합의 combo_index (KOLAS 판) */
  best_trial_id?: number | null;
  improvement_rate?: number | null;
  best_config?: Record<string, unknown> | null;
  artifact_path?: string | null;
  config?: Record<string, unknown>;
  results?: Record<string, unknown>;
  created_at: Timestamp;
  completed_at?: Timestamp;
}

export interface TrialResult {
  trial_id: number;
  config: Record<string, unknown>;
  metrics: Record<string, number>;
  status: string;
}

export interface OptimizationReport {
  id: UUID;
  optimization_run_id: UUID;
  summary: Record<string, unknown>;
  trials: TrialResult[];
  best_config: Record<string, unknown>;
}

// ---------- FE-5.2: Optimization Report (백엔드 OptimizationReportResponse 1:1 대응) ----------

export interface NodeConfigDetail {
  node_type: string;
  module_type: string;
  parameters: Record<string, unknown>;
}

export interface CandidateComparisonDetail {
  node_type: string;
  module_type: string;
  parameters: Record<string, unknown>;
  metric_scores: Record<string, number>;
  primary_metric_name: string;
  improvement_vs_worst_pct: number | null;
  is_selected: boolean;
}

export interface TrialComparisonDetail {
  trial_id: number;
  node_configs: NodeConfigDetail[];
  metrics: Record<string, number>;
  average_score: number | null;
  improvement_vs_worst_pct: number | null;
  duration_seconds: number;
  ragas_duration_seconds: number | null;
  status: string;
  is_selected: boolean;
}

export interface PerMetricImprovement {
  metric: string;
  baseline: number;
  optimized: number;
  improvement_rate: number;
}

export interface WeakPointData {
  area: string;
  metric_name: string;
  current_score: number;
  target_score: number;
  description: string;
}

export interface SuggestedTestcaseData {
  test_type: string;
  focus_area: string;
  description: string;
  priority: string;
}

export interface OptimizationReportResponse {
  optimization_run_id: string;
  status: string;
  total_trials: number;
  best_trial_id: number | null;
  improvement_rate: number | null;
  improvement_basis: string | null;
  baseline_score: number | null;
  optimized_score: number | null;
  improvement_metric_names: string[];
  improvement_best_metric: string | null;
  per_metric_improvements: PerMetricImprovement[];
  improvement_reference: string | null;
  meets_improvement_target: boolean;
  improvement_target_pct: number;
  node_configs: NodeConfigDetail[];
  candidate_comparisons: CandidateComparisonDetail[];
  trial_comparisons: TrialComparisonDetail[];
  weak_points: WeakPointData[] | null;
  suggested_testcases: SuggestedTestcaseData[] | null;
  artifact_path: string | null;
  started_at: string | null;
  completed_at: string | null;
}

// ---------- Experiment Suite / Data Hints ----------

export interface ExperimentSuite {
  id: UUID;
  name: string;
  experiment_id: UUID;
  total_cases: number;
  artifact_path: string;
  source_document_path: string;
  created_at: Timestamp;
}

export interface DataHints {
  project_dir: string;
  qa_data_path: string;
  corpus_data_path: string;
  source: string;
}

// ---------- Config Export / Import / Save ----------

export interface ConfigExportRequest {
  config_id?: UUID;
  format?: string;
}

export interface ConfigImportRequest {
  yaml_content?: string;
  config_data?: Record<string, unknown>;
}

export interface SavedConfig {
  id: UUID;
  name: string;
  config_data: Record<string, unknown>;
  created_at: Timestamp;
  updated_at: Timestamp;
}

// ============================================================================
// M3 LLM 트랙 (PLAN_m3-kolas-stage3.md 3b)
// ============================================================================

export interface LlmPromptVariant {
  name: string;
  system_prompt: string;
}

/** 검색 설정 하나 = (top_k, chunk_size). overlap은 50 고정 (PLAN §13) */
export interface RetrievalSetting {
  top_k: number;
  chunk_size: number;
}

export interface LlmTrackConfig {
  dataset_id: string;
  /** 평가 축 — 판 식별용 */
  category: string;
  source_measurement_id: string | null;
  models: string[];
  efforts: string[];
  /** 모델별 effort 명시 (행렬 셀 단위) — 있으면 models×efforts 곱 대신 이 쌍만 전개 */
  model_efforts?: Record<string, string[]> | null;
  prompt_variants: LlmPromptVariant[];
  /** 생성 verbosity 축 (low/medium/high). null/생략이면 축 미사용 */
  verbosities?: string[] | null;
  security_mode?: string | null;
  /** 검색 축 (top_k, chunk_size) 쌍 목록. null/생략이면 축 미사용 — test-agent 현재 값 유지 */
  retrieval_settings?: RetrievalSetting[] | null;
  /** 고정 계획으로 시작했으면 {sha256} — 증적 (SPEC_m3-fixed-plans) */
  fixed_plan?: { sha256: string } | null;
  /** 기본 조합(운영 구성 그대로) 반복 수 — 같은 날 기준선·잡음 폭 (기본 3) */
  baseline_repeats?: number;
}

export interface VariantSuggestion {
  name: string;
  instruction: string;
  /** 근거 실패 시나리오 ID */
  based_on: string[];
  rationale: string;
  /** false면 계획이 100 근처를 맞추느라 보류한 후보 — 보이되 자동 채택하지 않는다 */
  adopted?: boolean;
}

/** 실패 원인 갈래 하나 — 어떤 실패가, 어떤 손잡이로, 얼마나 강한 근거로 (PLAN §13) */
export interface PlanBranch {
  cause: "retrieval_miss" | "instruction" | "format" | "reasoning";
  scenario_ids: string[];
  /** LLM 트랙: retrieval·prompt·verbosity·model / RAG 판: retrieval·prompt_maker·generator */
  knob: "retrieval" | "prompt" | "verbosity" | "model" | "prompt_maker" | "generator";
  strength: "strong" | "medium" | "weak";
  notes: string[];
}

/** 탐색 계획 — 판 구성을 자동으로 채우는 초기값. 사용자가 고쳐 확정한다 */
export interface SearchPlan {
  branches: PlanBranch[];
  retrieval_settings: RetrievalSetting[] | null;
  verbosities: string[] | null;
  models: string[];
  efforts: string[];
  baseline_repeats: number;
  estimated_combo_count: number;
  notes: string[];
  /** test-agent 운영 구성(/status) 요약 — 기준 표시용 */
  current: Record<string, unknown>;
}

export interface SuggestVariantsResponse {
  measurement_id: string;
  category: string;
  failure_count: number;
  suggestions: VariantSuggestion[];
  /** 탐색 계획 (PLAN §13). suggestions는 plan의 지시 후보와 같다 */
  plan: SearchPlan | null;
}

// ---------- RAG 트랙 (KOLAS 판) ----------

/** RAG 계획의 노드별 후보 — 모듈 + 파라미터별 시험할 값 목록 (값마다 조합 하나) */
export interface RagPlanCandidate {
  module_type: string;
  parameters: Record<string, unknown[]>;
  strength: "strong" | "medium" | "weak" | "baseline";
  based_on: string[];
  rationale: string;
}

export interface RagPlanNode {
  node_type: string;
  candidates: RagPlanCandidate[];
}

/** RAG 판 탐색 계획 (PLAN §14) — 8노드 폼을 자동으로 채우는 초기값 */
export interface RagSearchPlan {
  branches: PlanBranch[];
  nodes: RagPlanNode[];
  /** 조합 수를 100 근처로 맞추느라 뺀 후보 — 보이되 폼에는 넣지 않는다 */
  deferred: (RagPlanCandidate & { node_type: string })[];
  estimated_combo_count: number;
  estimated_seconds: number;
  notes: string[];
}

export interface RagSuggestResponse {
  measurement_id: string;
  category: string;
  failure_count: number;
  plan: RagSearchPlan;
}

/** POST /optimization/rag/start 요청 — qa/corpus 경로·메트릭은 자리표시(서버 setup이 덮어씀) */
export interface RagTrackStartRequest {
  dataset_id: string;
  pipeline: PipelineConfigRequest;
  experiment_id: string;
  /** 개선도 기준선이 될 M2 측정 id (뒤집힘 재검토의 이전 판정 출처) */
  source_measurement_id: string | null;
  documents_dir?: string;
  /** 검색 손잡이 (SPEC_m3-fixed-plans §1): 청크 크기마다 corpus를 따로 만들어 조합에 곱한다. 기본 [500] */
  chunk_sizes?: number[];
  chunk_overlap?: number;
  /** 기준 구성(vectordb top_k 5·청크 500·fstring·운영 모델) 반복 수 — 같은 날 기준선 */
  baseline_repeats?: number;
  /** 고정 계획으로 시작했으면 {sha256} — 판 config_json에 남는 증적 */
  fixed_plan?: { sha256: string } | null;
}

/** GET /m3/fixed-plans/{track}/{category} — 저장소 파일로 고정된 축별 계획 (SPEC_m3-fixed-plans §2) */
export interface FixedPlanResponse<T = Record<string, unknown>> {
  track: "llm" | "rag";
  category: string;
  sha256: string;
  plan: T;
}

/** RAG 고정 계획 파일 내용 */
export interface RagFixedPlan {
  nodes: Array<{ node_type: string; modules: ModuleSelection[] }>;
  chunk_sizes: number[];
  chunk_overlap: number;
  baseline_repeats: number;
}

/** LLM 고정 계획 파일 내용 — 변형은 불러올 때 지금 페르소나 + 지시 조합으로 만든다 */
export interface LlmFixedPlan {
  models: string[];
  efforts: string[];
  model_efforts?: Record<string, string[]> | null;
  verbosities: string[];
  instructions: { name: string; instruction: string }[];
  retrieval_settings: RetrievalSetting[] | null;
  baseline_repeats: number;
}

/** GET /optimization/{id}/trials 항목 — 조합별 결과 (LLM·RAG 공용, 프롬프트 원문 제외) */
export interface M3TrialItem {
  combo_index: number;
  combo_config: Record<string, unknown>;
  status: string;
  pass_count: number | null;
  fail_count: number | null;
  duration_seconds: number | null;
  error_message: string | null;
  /** 기준(M2 전문가 판정) 대비 변화 — 근거 측정이 있는 판만 */
  improved: number | null;
  regressed: number | null;
  net: number | null;
  baseline_fail_count: number | null;
  /** 기준 검색 설정 (판 공통). 새 판은 박제값(run), 옛 판은 M2 측정의 agent 박제(m2_measurement) */
  baseline_agent: { top_k: number | null; chunk_size: number | null; chunk_count: number | null; embedding_model: string | null } | null;
  baseline_source: "run" | "m2_measurement" | null;
}

// ---------- 뒤집힘 재검토 (개선도 확정) ----------

export interface ReviewItem {
  scenario_id: string;
  direction: "fail_to_pass"; // 재검토는 개선 후보만 (2026-09-10) — 퇴행은 시스템 판정대로 실패
  system_verdict: string;
  expert_verdict: string | null;
  decided_at: string | null;
  /** LLM 추천 판정 — 확정 아님, 사람이 승인해야 expert_verdict가 된다 */
  recommended_verdict: string | null;
  recommendation_reason: string | null;
  query: string | null;
  criteria: string | null;
  answer: string | null;
  system_reason: string | null;
}

export interface ReviewStatus {
  optimization_run_id: string;
  status: "not_started" | "in_review" | "completed";
  source_measurement_id: string | null;
  flip_count: number;
  decided_count: number;
  items: ReviewItem[];
  baseline_fail_count: number | null;
  final_fail_count: number | null;
  improvement_rate: number | null;
  meets_improvement_target: boolean | null;
  /** 안전판: 채점기가 새 답안에서도 유효했는지. complete 후에만. rate = overridden ÷ scenario_count (M2 Loss와 같은 꼴) */
  review_mismatch: {
    scenario_count: number;
    flip_count: number;
    overridden_count: number;
    review_mismatch_rate: number | null;
  } | null;
}
