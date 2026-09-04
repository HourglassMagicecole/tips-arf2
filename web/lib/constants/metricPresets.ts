/**
 * 평가 메트릭 프리셋 — M2 성능 평가와 M3 최적화가 공유하는 단일 출처.
 *
 * M2와 M3는 반드시 같은 메트릭 집합을 써야 한다. M3는 Trial마다 M2 evaluator로
 * 재평가한 뒤(core/tasks/m3_tasks.py `_reevaluate_trials_with_m2`) M2 실행의
 * aggregate_metrics를 baseline으로 삼아 개선율을 계산하는데
 * (modules/m3/service.py `calculate_improvement_summary`), 메트릭 이름이 어긋나면
 * baseline을 찾지 못해 해당 메트릭이 개선율 계산에서 조용히 빠지기 때문이다.
 */

export const METRIC_PRESETS = {
  /** 기준 구성 — faithfulness 유지. 환각·사실오류 탐지 O. 10케이스 약 7.6초. */
  baseline: ["context_recall", "answer_relevancy", "faithfulness"],
  /** 실험1 — faithfulness를 semantic_similarity로 대체. LLM 호출 20개, 벽시계 중앙값 3.5초. */
  semsim3: ["context_recall", "answer_relevancy", "semantic_similarity"],
  /** 실험2 — context_recall까지 제거. LLM 호출 10개로 반감. */
  semsim2: ["answer_relevancy", "semantic_similarity"],
} as const;

export type MetricPresetName = keyof typeof METRIC_PRESETS;

/**
 * ⚠️ 실험 스위치 — 이 한 줄만 바꾸면 M2·M3 전체 구성이 전환된다
 * (experiment_20260814_semsim).
 *
 * 벽시계는 "동시에 나간 LLM 호출 중 가장 느린 하나"가 결정한다. 단건 지연은
 * 중앙값 2.3초지만 간헐적으로 6~9초까지 튀므로, 호출 수가 많을수록 최댓값
 * 기댓값이 올라간다. semsim3(호출 20개)의 실측 벽시계 중앙값이 3.5초였고,
 * semsim2는 호출을 10개로 줄여 그 꼬리를 낮추려는 구성이다.
 *
 * semsim2/semsim3 공통 한계 — 켜기 전에 반드시 확인할 것:
 *   · 무응답/동문서답 탐지는 개선된다 (오답 3건 중 2건 → 3건)
 *   · 그러나 환각·세부 사실 오류를 못 잡는다. 실제 답변을 변조한 실험에서
 *     4가지 유형(숫자 변조, 고유명사 교체, 의미 반전, 문서에 없는 도구 창작)을
 *     모두 PASS로 통과시켰다. faithfulness는 같은 4건을 전부 잡았다.
 *   · M3에서는 이 한계가 "환각을 일으키는 파이프라인 조합을 최적 Trial로
 *     선정할 수 있다"로 나타난다. Trial 순위가 이 메트릭 평균으로 매겨지기 때문.
 * semsim2 추가 한계:
 *   · context_recall이 빠지므로 "검색 실패"와 "Agent 답변 실패"를 구분할 수 없다.
 *
 * M2 판정식: 평균 >= 0.7 AND semantic_similarity >= 0.80
 * (게이트 임계값은 백엔드 환경변수 M2_SEMSIM_GATE, 0 이하로 두면 해제)
 *
 * 백엔드는 세 구성을 모두 지원하므로 프리셋 전환 시 web 재빌드만 하면 된다.
 */
export const ACTIVE_PRESET: MetricPresetName = "semsim2";

/** 현재 활성 프리셋의 메트릭 키 목록. */
export const ACTIVE_METRIC_KEYS: string[] = [...METRIC_PRESETS[ACTIVE_PRESET]];

/** 메트릭 선택 UI에서 감출 키 (아직 구현되지 않았거나 M2/M3 대상이 아닌 것). */
export const HIDDEN_METRIC_KEYS = new Set(["security_redteam", "context_f1", "ndcg"]);

/**
 * M3 기준 메트릭(objective metrics)의 기본 선택.
 *
 * 기준 메트릭은 "어떤 메트릭으로 Trial 순위를 매기고 개선율을 계산할지"를 정한다
 * (modules/m3/service.py `_resolve_objective_metric_names`). 평가 자체는
 * ACTIVE_METRIC_KEYS 전체로 수행되고, 그중 여기 있는 것만 순위 기준이 된다.
 *
 * answer_relevancy 하나만 기본으로 켠다. 세 프리셋 모두에 있어 프리셋을 바꿔도
 * 유효하다. 화면에서 추가로 체크하거나, /optimization의 JSON 설정 업로드로
 * objectiveMetrics 값을 지정하면 그쪽이 우선한다.
 */
export const DEFAULT_OBJECTIVE_METRIC_KEYS: string[] = ["answer_relevancy"];
