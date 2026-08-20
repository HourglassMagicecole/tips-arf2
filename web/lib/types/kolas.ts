/**
 * KOLAS 인증 측정 타입 정의
 *
 * 백엔드 modules/m2/kolas_schemas.py의 API 모델과 1:1 대응한다.
 *
 * VerdictReviewItem에 system_verdict가 없는 것은 누락이 아니다. 전문가가 시스템
 * 판정을 보고 판정하면 두 값이 독립적이지 않게 되어 Loss가 의미를 잃는다.
 * 서버가 그 필드를 담지 않으므로 여기에도 없다 (설계 8장).
 */

export interface KolasDataset {
  id: string;
  name: string;
  version: string;
  status: string;
  scenario_count: number;
}

export interface KolasMeasurement {
  id: string;
  dataset_id: string;
  status: string;
  total_scenarios: number;
  verdict_completed: number;
}

/** 판정 화면에 내려오는 시나리오 1건. 시스템 판정이 없다. */
export interface KolasReviewItem {
  scenario_id: string;
  category: string;
  sub_category: string | null;
  query: string;
  context: string | null;
  expected_answer: string | null;
  agent_response: string | null;
  /** null이면 미판정. 기본값을 두지 않는다 */
  expert_verdict: "pass" | "fail" | null;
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
  verdict_completed: number;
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
