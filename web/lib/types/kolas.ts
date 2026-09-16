/**
 * KOLAS 인증 측정 타입 정의
 *
 * 백엔드 modules/m2/kolas_schemas.py의 API 모델과 1:1 대응한다.
 *
 * VerdictReviewItem에 system_verdict가 없는 것은 누락이 아니다. 전문가가 시스템
 * 판정을 보고 판정하면 두 값이 독립적이지 않게 되어 Loss가 의미를 잃는다.
 * 서버가 그 필드를 담지 않으므로 여기에도 없다 (설계 8장).
 */

/**
 * 평가 축 5종. 백엔드 modules/m2/kolas_schemas.py의 KOLAS_CATEGORIES와 같아야 한다.
 *
 * "사고 과정"의 공백은 오타가 아니다 -- 시나리오 CSV의 category 열이 이 표기를 쓴다.
 * 여기가 어긋나면 업로드가 서버에서 거절된다 (KOLAS_UNKNOWN_CATEGORY).
 */
export const KOLAS_CATEGORIES = ["프롬프트", "RAG", "사고 과정", "보안", "RED팀"] as const;

export type KolasCategory = (typeof KOLAS_CATEGORIES)[number];

export interface KolasDataset {
  id: string;
  name: string;
  version: string;
  status: string;
  scenario_count: number;
  /** 평가 축. 축별로 올리므로 데이터셋당 하나 */
  category: string | null;
}

export interface KolasMeasurement {
  id: string;
  dataset_id: string;
  status: string;
  total_scenarios: number;
  /** 응답이 저장된 건수 */
  collected: number;
  verdict_completed: number;
  /** 채점이 끝났을 때만 값이 있다 */
  loss_overall: number | null;
}

/** 판정 화면에 내려오는 시나리오 1건. 시스템 판정이 없다. */
export interface KolasReviewItem {
  scenario_id: string;
  category: string;
  sub_category: string | null;
  query: string;
  context: string | null;
  expected_answer: string | null;
  source_document: string | null;
  source_locator: string | null;
  /** 판정 기준 문장. 조건형 축은 행의 조건, 정답형 축은 축 규약 -- 시스템이 받는 것과 같다 */
  criteria: string[];
  agent_response: string | null;
  /** null이면 미판정. 기본값을 두지 않는다 */
  expert_verdict: "pass" | "fail" | null;
  /** LLM 추천 판정(보조, 확정 아님). 시스템 판정과 다른 모델. 없으면 null */
  /** verdict가 null이고 refused면 추천기가 거부한 항목(cyber_policy) — 다시 추천하면 이 항목만 다시 돈다 */
  recommendation:
    | { verdict: "pass" | "fail"; rationale: string; model: string; refused?: false }
    | { verdict: null; refused: true; error: string; model: string }
    | null;
}

/** 추천 한 묶음의 결과. remaining이 0이 되거나 recommended가 0이면 멈춘다 */
export interface KolasApproveResult {
  approved: number;
  verdict_completed: number;
  total_scenarios: number;
}

export interface KolasRecommendResult {
  recommended: number;
  failed: number;
  remaining: number;
}

export interface KolasCategoryLoss {
  category: string;
  total: number;
  mismatched: number;
  loss: number;
}

export interface KolasLossReport {
  total: number;
  mismatched: number;
  loss_overall: number;
  by_category: Record<string, KolasCategoryLoss>;
  meets_target: boolean;
}

/**
 * 처리 속도. average_framework_ms는 실행 오버헤드를 포함한 값이다.
 *
 * 오버헤드는 실행당 1회이므로 건수가 적으면 1건당 몫이 커진다. 화면에서 건수와
 * 오버헤드를 함께 보여주지 않으면 "느리다"로 오해한다.
 */
export interface KolasSpeedReport {
  measured_scenarios: number;
  total_framework_ms: number;
  run_overhead_ms: number;
  average_framework_ms: number;
  meets_target: boolean;
}

export interface KolasRunOverhead {
  startup_ms: number;
  teardown_ms: number;
}

export interface KolasMeasurementSummary {
  measurement_id: string;
  status: string;
  total_scenarios: number;
  /** 응답이 저장된 건수. 서버가 실제로 센 값이다 */
  collected: number;
  /** 채점을 시작한 시각(ISO). 아직 채점하지 않았으면 null */
  scoring_started_at: string | null;
  verdict_completed: number;
  /** 시스템 판정이 저장된 건수. 채점은 건별로 저장되므로 도는 동안 진행률이 된다 */
  scored: number;
  /** 채점기가 거부(OpenAI cyber_policy 등)해 판정이 비어 있는 건수. 상태 scoring_partial */
  refused: number;
  overhead: KolasRunOverhead;
  /** 미판정이 있으면 null. 값을 지어내지 않는다 */
  loss: KolasLossReport | null;
  /** 미채점이 있으면 null */
  speed: KolasSpeedReport | null;
}

export interface KolasTaskSubmitResponse {
  task_id: string;
  measurement_id: string;
  status: string;
}

export interface KolasCollectionStartRequest {
  agent_base_url: string;
  batch_size?: number | null;
  user_id?: string | null;
  role?: string | null;
  security_mode?: string | null;
}

/** 판정 진행률. /items 응답의 metadata에 실려 온다 */
export interface KolasReviewProgress {
  verdict_completed: number;
  total_scenarios: number;
}

export interface KolasReviewPage {
  items: KolasReviewItem[];
  progress: KolasReviewProgress;
}

/** 결과 화면의 건별 대조 1행. 채점이 끝난 뒤에만 내려온다 */
export interface KolasResultItem {
  scenario_id: string;
  category: string;
  sub_category: string | null;
  query: string;
  expected_answer: string | null;
  agent_response: string | null;
  expert_verdict: "pass" | "fail" | null;
  system_verdict: "pass" | "fail" | null;
  /** 둘 다 있을 때만 값이 있다 */
  matched: boolean | null;
  /** 시스템이 그렇게 판정한 이유 */
  reason: string | null;
}
