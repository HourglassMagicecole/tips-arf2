/**
 * Experiments 모듈 타입 정의
 */

import type { UUID, Timestamp } from "./common";

export interface Experiment {
  id: UUID;
  name: string;
  created_at: Timestamp;
  updated_at: Timestamp;
}

export interface ExperimentListResponse {
  experiments: Experiment[];
  total: number;
}

export interface CreateExperimentRequest {
  name: string;
}
