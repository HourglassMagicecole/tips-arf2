/**
 * M1 (합성데이터 생성) 모듈 타입 정의
 */

import type { UUID, Timestamp } from "./common";

export interface Template {
  id: UUID;
  agent_type: string;
  parameters: Record<string, unknown> | null;
  is_default?: boolean;
  created_at: Timestamp;
  updated_at: Timestamp;
}

export interface CreateTemplateRequest {
  agent_type: string;
  parameters?: Record<string, unknown> | null;
}

export interface UpdateTemplateRequest {
  agent_type?: string;
  parameters?: Record<string, unknown> | null;
}

/** 백엔드 GenerationRequest와 일치 */
export interface GenerateRequest {
  template_id: UUID;
  num_questions: number;
  seed_data_path: string;
  difficulty_distribution?: Record<string, number>;
  domain?: string;
  domain_description?: string;
  language?: string;
}

/** generateTestCases 응답의 개별 테스트케이스 */
export interface TestCaseItem {
  id: string;
  question: string;
  expected_answer: string;
  difficulty: string;
  category: string;
  gold_label: "PASSED" | "FAILED";
  /** RAGAS 평가에 필요한 참조 문서 (벤치마크 시 백엔드로 재전송) */
  context: string[];
  /** 검색 정답 문서 (벤치마크 시 백엔드로 재전송) */
  retrieval_gt: string[];
  created_at?: string;
  [key: string]: unknown;
}

/** generateTestCases 응답 */
export interface GenerationResponse {
  test_cases: TestCaseItem[];
  total_generated: number;
  generation_time_seconds: number;
  llm_time_seconds: number | null;
  estimated_cost_usd: number | null;
  system_prompt?: string | null;
}

export interface BatchRequest {
  template_id: UUID;
  count: number;
  experiment_id?: UUID;
  options?: Record<string, unknown>;
}

export interface BatchProgress {
  task_id: string;
  status: string;
  progress: number;
  total: number;
  completed: number;
  errors: number;
}

/** 백엔드 BenchmarkRequest와 일치 */
export interface BenchmarkRequest {
  test_cases: TestCaseItem[];
  gold_labels: string[];
}

/** 백엔드 BenchmarkResult와 일치 */
export interface BenchmarkResult {
  precision: number;
  recall: number;
  f1: number;
  meets_nfr: boolean;
  total: number;
  true_positive: number;
  false_positive: number;
  true_negative: number;
  false_negative: number;
  predicted_labels: string[];
}

export interface ValidateRequest {
  test_cases: TestCaseItem[];
}

/** Agent 프로필 파일 4종 (PLAN_m1-m2-link.md §4) */
export type ProfileKind = "documents" | "persona" | "guideline" | "instruction";

export interface ProfileFileItem {
  filename: string;
  sha256: string;
  size: number;
}

export interface ProfileKindItem {
  kind: ProfileKind;
  files: ProfileFileItem[];
  summary: Record<string, unknown>;
  uploaded_at: Timestamp;
}

export interface ProfileResponse {
  template_id: UUID;
  kinds: Record<ProfileKind, ProfileKindItem | null>;
  complete: boolean;
}

/** M1 회차 (PLAN_m1-stage3.md) */
export interface RoundItem {
  seq: number;
  scenario_id: string;
  category: string;
  sub_category: string;
  unit: string;
  query: string;
  context: string;
  expected_answer: string;
  source_document: string;
  source_locator: string;
  assertions: unknown[];
  machine_ok: boolean;
  machine_reasons: string[];
  generated: Record<string, unknown>;
  expert_verdict: "pass" | "fail" | null;
  expert_reason: string | null;
  expert_memo: string | null;
  verdict_at: Timestamp | null;
  system_verdict: "pass" | "fail" | null;
  system_reason: string | null;
  system_detail: Record<string, unknown> | null;
  judged_at: Timestamp | null;
  /** LLM 추천(전문가 판정 보조, 확정 아님). 채점기와 다른 모델 */
  /** 추천. refused=true면 채점기(LLM)가 거부해 추천을 못 받은 것 — verdict가 null이고 전문가가 직접 판정하면 된다 */
  recommendation?: {
    verdict: "pass" | "fail" | null;
    reason: string | null;
    rationale: string;
    model: string;
    refused?: boolean;
  } | null;
}

export interface RoundAgreement {
  tp: number;
  fp: number;
  tn: number;
  fn: number;
  precision: number;
  recall: number;
  f1: number;
  meets_nfr: boolean;
  fail_recall: number | null;
  reason_mismatch: Record<string, Record<string, number>>;
}

export type AxisKind = "answer_key" | "reasoning" | "persona" | "attack";

/** 축별 생성 계획(SPEC_m1-generation-plan) — 회차별 재료를 미리 짜고 잠길 때 재배분 */
export interface PlanItem {
  unit: string;
  hint?: string;
  picks?: { doc: string; locator: string }[];
  reused?: boolean;
  rebalanced_from?: number;
}
export interface PlanRound {
  round_no: number;
  round_id: string | null;
  items: PlanItem[];
}
export interface PlanResponse {
  id: UUID;
  template_id: UUID;
  axis: string;
  rounds: number;
  per_round: number;
  profile_hashes: Record<string, string[]>;
  targets: Record<string, number>;
  schedule: PlanRound[];
  hint_pool: Record<string, string[]>;
  history: { at: string; from_round: number; fails: Record<string, number>; moved: { unit: string; to_round: number; slot: number; was?: string }[]; shortage: Record<string, number> }[];
  created_at: Timestamp;
  total_target: number;
  sample: boolean;
  stale: boolean;
  next_round_no: number | null;
  shortage: Record<string, number>;
}

/** 7단계 — 축 풀 현황(지금 프로필 해시와 같은 회차의 전문가 PASS, 단위별 목표 대비) */
export interface PoolStatus {
  axis: string;
  units: { unit: string; target: number; passed: number }[];
  total_target: number;
  total_passed: number;
  complete: boolean;
  hashes: Record<string, string[]>;
}

export interface Round {
  id: UUID;
  template_id: UUID;
  axis: string;
  round_no: number;
  status: "generating" | "generated" | "locked" | "judged" | "failed" | string;
  allocation: {
    units?: Record<string, number>;
    order?: string[];
    axis_kind?: AxisKind;
    unit_descriptions?: Record<string, string>;
    verdict_text?: string;
    prose?: string;
  } & Record<string, unknown>;
  profile_hashes: Record<string, string[]>;
  item_count: number;
  total_ms: number | null;
  llm_ms: number | null;
  per_item_ms: number | null;
  task_id: string | null;
  error: string | null;
  created_at: Timestamp;
  verdict_completed: number;
  fail_reasons: string[];
  agreement: RoundAgreement | null;
  judge_ms: number | null;
  judged_at: Timestamp | null;
  items: RoundItem[];
}
