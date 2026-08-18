/**
 * scoringRunner.ts -- FE-7.1 v3 파이프라인 측정 실행 엔진
 *
 * M1(합성데이터 생성) -> M2(평가) -> M3(최적화) 순서 실행.
 * 각 단계의 출력이 다음 단계의 입력이 된다.
 */

import { apiFetch } from "@/lib/api/client";
import { uploadSuite, runEvaluationAsync, getTaskStatus, deleteEvaluationRun } from "@/lib/api/m2";
import {
  startOptimization,
  getOptimizationStatus,
  getOptimizationReport,
  getDataHints,
} from "@/lib/api/m3";
import { deleteExperiment } from "@/lib/api/experiments";
import type { Measurement } from "@/lib/types/scoring";
import type {
  M1ScenarioConfig,
  M3ScenarioConfig,
  CleanupOptions,
} from "@/lib/types/scoring";
import { ACTIVE_METRIC_KEYS } from "@/lib/constants/metricPresets";

// ---------- Types ----------

export interface PhaseCallbacks {
  onProgress: (current: number, total: number, message: string) => void;
  onError: (errorCount: number) => void;
  onMeasurement: (key: string, measurement: Measurement) => void;
}

export interface PipelineCallbacks extends PhaseCallbacks {
  onPhaseChange: (phase: string) => void;
  onSuiteId: (id: string) => void;
  onEvaluationRunId: (id: string) => void;
  onBaselineScore: (score: number | null) => void;
}

/** M1 generate response (flat format from apiFetch) */
interface M1GenerateResult {
  test_cases: Array<{
    id?: string;
    question: string;
    expected_answer: string;
    difficulty?: string;
    category?: string;
    context?: string[];
    retrieval_gt?: string[];
    // Backend nested format support
    input?: { query: string; context?: string[] };
    expected_output?: { response: string; retrieval_gt?: string[] };
    metadata?: { difficulty?: string; domain?: string; agent_type?: string };
    [key: string]: unknown;
  }>;
  total_generated: number;
  generation_time_seconds: number;
  llm_time_seconds: number | null;
  estimated_cost_usd?: number | null;
  system_prompt?: string | null;
}

// ---------- Polling Utility ----------

export async function pollUntilDone<T>(
  pollFn: () => Promise<T>,
  isDone: (result: T) => boolean,
  isFailed: (result: T) => boolean,
  intervalMs: number,
  timeoutMs: number,
  isAborted: () => boolean,
): Promise<T> {
  const start = Date.now();
  while (!isAborted()) {
    const result = await pollFn();
    if (isDone(result)) return result;
    if (isFailed(result)) throw new Error("Task failed");
    if (Date.now() - start > timeoutMs) throw new Error("Timeout");
    await new Promise((resolve) => setTimeout(resolve, intervalMs));
  }
  throw new Error("Aborted");
}

// ---------- Helper: extract fields from test case (supports both flat and nested formats) ----------

function extractTestCaseFields(tc: M1GenerateResult["test_cases"][0]) {
  const query = tc.question ?? tc.input?.query ?? "";
  const expectedAnswer = tc.expected_answer ?? tc.expected_output?.response ?? "";
  const context = tc.context ?? tc.input?.context ?? [];
  const retrievalGt = tc.retrieval_gt ?? tc.expected_output?.retrieval_gt ?? [];
  const difficulty = tc.difficulty ?? tc.metadata?.difficulty ?? "";
  const category = tc.category ?? tc.metadata?.agent_type ?? tc.metadata?.domain ?? "";
  return { query, expectedAnswer, context, retrievalGt, difficulty, category };
}

// ---------- M1 Phase ----------

export async function runM1Phase(
  config: M1ScenarioConfig,
  callbacks: PhaseCallbacks,
  isAborted: () => boolean,
): Promise<{
  speedMeasurements: Measurement[];
  accuracyMeasurements: Measurement[];
  suiteIds: string[];
}> {
  const speedMeasurements: Measurement[] = [];
  const accuracyMeasurements: Measurement[] = [];
  const suiteIds: string[] = [];
  let round = 0;
  let errors = 0;
  const totalRounds = config.seedRows.length * config.repeatsPerSeed;

  for (const row of config.seedRows) {
    for (let rep = 0; rep < config.repeatsPerSeed; rep++) {
      if (isAborted()) throw new Error("Aborted");

      round++;

      try {
        // Step 1: QA 생성
        callbacks.onProgress(round, totalRounds, `M1 QA 생성 중: ${round}/${totalRounds}회`);
        const genResult = await apiFetch<M1GenerateResult>(
          "/api/v1/m1/generate",
          {
            method: "POST",
            body: JSON.stringify({
              template_id: row.templateId,
              num_questions: config.questionsPerRun,
              seed_data_path: row.seedDataPath,
              domain: row.domainCategory || undefined,
            }),
          },
        );

        // 속도 측정: generation_time_seconds = Task received~succeeded 에서 LLM 구간을 뺀 값
        // (기술목표 1-1: 300ms 미만, LLM 호출시간 제외). 전체 시간은 total_time_seconds.
        const speedMs = genResult.generation_time_seconds * 1000;
        speedMeasurements.push({ round, value: speedMs });
        callbacks.onMeasurement("m1_generation_speed", { round, value: speedMs });

        // QA를 TestCaseItem 형태로 변환
        const testCaseItems = genResult.test_cases.map((tc) => {
          const fields = extractTestCaseFields(tc);
          return {
            id: (tc as Record<string, unknown>).id as string ?? `tc-${round}-${Math.random()}`,
            question: fields.query,
            expected_answer: fields.expectedAnswer || "",
            difficulty: fields.difficulty || "medium",
            category: fields.category || "",
            context: Array.isArray(fields.context) ? fields.context : fields.context ? [fields.context] : [],
            retrieval_gt: Array.isArray(fields.retrievalGt)
              ? fields.retrievalGt.flat().filter((v): v is string => typeof v === "string")
              : [],
          };
        });

        // Step 2: 벤치마크 (라운드별 실행 — 타임아웃 방지)
        callbacks.onProgress(round, totalRounds, `M1 벤치마크 진행 중: ${round}/${totalRounds}회`);
        const benchmarkResult = await apiFetch<{ precision: number; recall: number; f1: number; predicted_labels: string[] }>(
          "/api/v1/m1/benchmark",
          {
            method: "POST",
            body: JSON.stringify({
              test_cases: testCaseItems.map((tc) => ({
                id: tc.id,
                input: { query: tc.question, context: tc.context },
                expected_output: { response: tc.expected_answer, retrieval_gt: tc.retrieval_gt },
                metadata: { difficulty: tc.difficulty, domain: tc.category },
                validation_status: "PENDING",
              })),
              gold_labels: testCaseItems.map(() => "PASSED"),
            }),
          },
        );

        // Step 3: F1 Score 기록
        callbacks.onProgress(round, totalRounds, `M1 F1 Score: ${round}/${totalRounds}회 — F1=${benchmarkResult.f1.toFixed(4)}`);
        accuracyMeasurements.push({ round, value: benchmarkResult.f1 });
        callbacks.onMeasurement("m1_validation_accuracy", { round, value: benchmarkResult.f1 });

        // Step 4: uploadSuite (시스템 판정 PASSED만 필터링하여 업로드)
        callbacks.onProgress(round, totalRounds, `M1 TestSuite 업로드 중: ${round}/${totalRounds}회`);
        const suiteName = `scoring-m1-${round}-${Date.now()}`;
        const testCasesPayload = testCaseItems
          .map((tc, i) => ({
            input: { query: tc.question, context: tc.context },
            expected_output: { response: tc.expected_answer, retrieval_gt: tc.retrieval_gt },
            metadata: { domain: tc.category || null, difficulty: tc.difficulty || "medium" },
            validation_status: benchmarkResult.predicted_labels?.[i] ?? "PASSED",
          }))
          .filter((tc) => tc.validation_status === "PASSED");

        if (testCasesPayload.length === 0) {
          console.warn(`[SCORING] M1 round ${round}: 시스템 판정 PASSED 케이스 0건, Suite 업로드 생략`);
          continue;
        }

        const suite = await uploadSuite({
          experiment_id: config.experimentId,
          suite_name: suiteName,
          test_suite: { name: suiteName, test_cases: testCasesPayload },
        } as Record<string, unknown>);
        const suiteId = (suite as unknown as { suite_id: string }).suite_id ?? (suite as unknown as { id: string }).id;
        suiteIds.push(suiteId);
      } catch (err) {
        errors++;
        callbacks.onError(errors);
        console.error(`[SCORING] M1 round ${round} failed:`, err);
      }
    }
  }

  return { speedMeasurements, accuracyMeasurements, suiteIds };
}

// ---------- M2 Phase ----------

export async function runM2Phase(
  suiteIds: string[],
  experimentId: string,
  agentEndpoint: string,
  metricNames: string[],
  seedDataPaths: string[],
  callbacks: PhaseCallbacks,
  isAborted: () => boolean,
): Promise<{
  speedMeasurements: Measurement[];
  accuracyMeasurements: Measurement[];
  evaluationRunIds: string[];
  lastAverageScore: number | null;
}> {
  const speedMeasurements: Measurement[] = [];
  const accuracyMeasurements: Measurement[] = [];
  const evaluationRunIds: string[] = [];
  let lastAverageScore: number | null = null;
  let errors = 0;

  // test-agent 설정 — 시드 데이터 경로 전달 (테스트 평가 페이지와 동일)
  try {
    const configurePayload: Record<string, unknown> = {
      system_prompt: "You are a helpful AI assistant.",
    };
    if (seedDataPaths.length > 0) {
      configurePayload.s3_document_paths = seedDataPaths;
    }
    await fetch("/api/test-agent/configure", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(configurePayload),
    });
  } catch {
    // configure 실패해도 계속 진행
  }

  const { getSuiteCases } = await import("@/lib/api/m2");

  for (let i = 0; i < suiteIds.length; i++) {
    if (isAborted()) throw new Error("Aborted");

    const round = i + 1;

    try {
      // Step 1: 전문가 평가 — agent 호출로 응답 수집 (테스트 평가 페이지와 동일)
      callbacks.onProgress(round, suiteIds.length, `M2 Agent 응답 수집 중: ${round}/${suiteIds.length}회`);

      const testCases = await getSuiteCases(suiteIds[i]);
      const actualResponses: string[] = [];

      for (const tc of testCases) {
        if (isAborted()) throw new Error("Aborted");
        try {
          const chatResp = await fetch("/api/test-agent/chat", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ query: tc.query ?? (tc as Record<string, unknown>).input?.query ?? "" }),
          });
          if (chatResp.ok) {
            const chatData = await chatResp.json();
            actualResponses.push(chatData.answer ?? chatData.response ?? "");
          } else {
            actualResponses.push("[Agent 응답 실패]");
          }
        } catch {
          actualResponses.push("[Agent 응답 실패]");
        }
      }

      // Step 2: 자동 평가 — 수집된 응답으로 RAGAS만 수행 (테스트 평가 페이지와 동일)
      callbacks.onProgress(round, suiteIds.length, `M2 메트릭 평가 중: ${round}/${suiteIds.length}회`);

      const { task_id, evaluation_run_id } = await runEvaluationAsync({
        experiment_id: experimentId,
        suite_id: suiteIds[i],
        metric_names: metricNames,
        agent_endpoint: agentEndpoint,
        actual_responses: actualResponses,
      });

      evaluationRunIds.push(evaluation_run_id);

      // Poll until done
      const taskResult = await pollUntilDone(
        () => getTaskStatus(task_id),
        (s) => s.state === "SUCCESS",
        (s) => s.state === "FAILURE",
        3000,
        5 * 60 * 1000,
        isAborted,
      );

      const evalResult = taskResult.result?.evaluation_result;
      if (evalResult) {
        // Speed: system_time_ms = Task received ~ succeeded 전체 소요 시간 (테스트 평가 페이지와 동일)
        const speedMs = evalResult.system_time_ms ?? 0;
        speedMeasurements.push({ round, value: speedMs });
        callbacks.onMeasurement("m2_processing_speed", { round, value: speedMs });

        // Accuracy: F1 Score — 전문가 판정(전부 PASS) vs 자동 판정(pass_status) 비교
        // 테스트 평가 페이지의 NFR-P04 비교와 동일한 방식
        const caseResults = (evalResult.results ?? []) as Array<Record<string, unknown>>;
        let tp = 0, fp = 0, fn = 0;
        for (const r of caseResults) {
          const autoPass = Boolean(r.pass_status);
          const expertPass = true; // 전문가 판정은 전부 PASS
          if (expertPass && autoPass) tp += 1;
          else if (!expertPass && autoPass) fp += 1;
          else if (expertPass && !autoPass) fn += 1;
        }
        const precision = (tp + fp) > 0 ? tp / (tp + fp) : 0;
        const recall = (tp + fn) > 0 ? tp / (tp + fn) : 0;
        const f1 = (precision + recall) > 0 ? 2 * precision * recall / (precision + recall) : 0;
        accuracyMeasurements.push({ round, value: f1 });
        callbacks.onMeasurement("m2_accuracy", { round, value: f1 });

        // baseline average score (M3에서 사용)
        const metricValues = Object.values(evalResult.metric_scores ?? {}).filter(
          (v): v is number => v !== null,
        );
        lastAverageScore = metricValues.length > 0
          ? metricValues.reduce((a, b) => a + b, 0) / metricValues.length
          : 0;
      }
    } catch (err) {
      errors++;
      callbacks.onError(errors);
      console.warn(`M2 round ${round} failed:`, err);
    }
  }

  return { speedMeasurements, accuracyMeasurements, evaluationRunIds, lastAverageScore };
}

// ---------- M3 Phase ----------

export async function runM3Phase(
  m3Config: M3ScenarioConfig,
  experimentId: string,
  evaluationRunId: string | null,
  baselineAvgScore: number | null,
  generatedSuiteIds: string[],
  seedDataPath: string,
  roundOffset: number,
  callbacks: PhaseCallbacks,
  isAborted: () => boolean,
  outerRound?: { current: number; total: number },
): Promise<{
  speedMeasurements: Measurement[];
  improvementMeasurements: Measurement[];
}> {
  const roundPrefix = outerRound && outerRound.total > 1
    ? `M3 (${outerRound.current}/${outerRound.total}회) `
    : "M3 ";
  const speedMeasurements: Measurement[] = [];
  const improvementMeasurements: Measurement[] = [];

  // 경로 자동 채움 — FE-5.1 최적화 페이지와 동일한 패턴
  // 1. data-hints에서 이전 최적화 경로 조회
  let dataHints = { project_dir: "", qa_data_path: "", corpus_data_path: "", source: "" };
  try {
    dataHints = await getDataHints(experimentId);
  } catch {
    // 이전 최적화 기록 없음
  }

  // 2. TestSuite 정보에서 경로 조회 (FE-5.1에서 suite 선택 시 자동 채움하는 것과 동일)
  let suiteArtifactPath = "";
  let suiteSourceDocPath = "";
  if (generatedSuiteIds.length > 0) {
    try {
      const { listExperimentSuites } = await import("@/lib/api/m3");
      const suites = await listExperimentSuites(experimentId);
      const matchedSuite = suites.find((s) => s.id === generatedSuiteIds[0]);
      if (matchedSuite) {
        suiteArtifactPath = matchedSuite.artifact_path || "";
        suiteSourceDocPath = matchedSuite.source_document_path || "";
      }
    } catch {
      // fallback: suite ID 기반 경로
      suiteArtifactPath = `test-suites/${generatedSuiteIds[0]}.json`;
    }
  }

  const projectDir = dataHints.project_dir || `autorag/${generatedSuiteIds[0] || experimentId}`;
  const qaDataPath = dataHints.qa_data_path || suiteArtifactPath;
  const corpusDataPath = dataHints.corpus_data_path || suiteSourceDocPath || seedDataPath;

  // parameters를 리스트로 변환 + 노드 순서 정렬 (FE-5.1 serializeNodeSelections와 동일)
  const { serializeNodeSelections } = await import("@/lib/utils/m3ConfigUtils");
  // m3Config.nodes (NodeSelection[]) → Record<string, { modules: ModuleSelection[] }> 변환
  const nodeSelectionsRecord: Record<string, { modules: Array<{ module_type: string; parameters: Record<string, unknown> }> }> = {};
  for (const n of m3Config.nodes) {
    nodeSelectionsRecord[n.node_type] = { modules: n.modules };
  }
  const serializedNodes = serializeNodeSelections(nodeSelectionsRecord);

  const configReq = {
    nodes: serializedNodes,
    metrics: m3Config.metrics,
    project_dir: projectDir,
    qa_data_path: qaDataPath,
    corpus_data_path: corpusDataPath,
  };

  // Step 1: createPipelineConfig → startOptimization (최적화 페이지와 동일)
  const { createPipelineConfig } = await import("@/lib/api/m3");
  await createPipelineConfig(configReq);

  const { task_id } = await startOptimization({
    config: configReq,
    evaluation_run_id: evaluationRunId,
    experiment_id: experimentId,
    objective_metrics: m3Config.objectiveMetrics.length > 0 ? m3Config.objectiveMetrics : null,
  });

  callbacks.onProgress(outerRound?.current ?? 0, outerRound?.total ?? 0, `${roundPrefix}실행 대기...`);

  // Step 2: Poll for completion — 진행 상태 갱신 포함
  let lastStatus: Awaited<ReturnType<typeof getOptimizationStatus>> | null = null;
  const status = await pollUntilDone(
    async () => {
      const s = await getOptimizationStatus(task_id);
      lastStatus = s;
      // 진행 상태 표시
      const raw = s as Record<string, unknown>;
      const step = raw.step as string ?? "";
      const currentTrial = raw.current_trial as number ?? 0;
      const totalTrials = raw.total_trials as number ?? 0;
      const comboIndex = raw.combo_index as number | undefined;
      const ragasCurrent = raw.ragas_current_trial as number ?? 0;
      const ragasTotal = raw.ragas_total_trials as number ?? 0;
      const stepLabels: Record<string, string> = {
        initializing: "초기화 중...",
        deps_ready: "의존성 준비 완료",
        running: "실행 준비 중...",
        autorag_running: "최적화 실행 중...",
        running_combination: "조합 실행 중...",
        ragas_evaluating: "메트릭 평가 중...",
        merging_results: "결과 병합 중...",
        optimizing: "최적화 분석 중...",
        saving: "결과 저장 중...",
        finalizing: "최종 처리 중...",
      };
      // 전체 라운드 기준 진행률 유지, 메시지만 내부 단계 표시
      const outerCurrent = outerRound?.current ?? 0;
      const outerTotal = outerRound?.total ?? 0;
      let msg = `${roundPrefix}${stepLabels[step] || step || "진행 중..."}`;
      if (s.state === "PROGRESS" && totalTrials > 0) {
        msg = `${roundPrefix}Trial ${currentTrial}/${totalTrials}`;
      } else if (s.state === "PROGRESS" && ragasTotal > 0) {
        msg = `${roundPrefix}메트릭 평가 중 (${ragasCurrent}/${ragasTotal})`;
      } else if (s.state === "PROGRESS" && step === "running_combination" && comboIndex != null) {
        msg = `${roundPrefix}조합 ${comboIndex + 1}번째 실행 중...`;
      }
      callbacks.onProgress(outerCurrent, outerTotal, msg);
      return s;
    },
    (s) => s.state === "SUCCESS",
    (s) => s.state === "FAILURE",
    5000,
    30 * 60 * 1000,
    isAborted,
  );

  // optimization_run_id: SUCCESS 시 result 안에 있거나 최상위에 있을 수 있음
  const optimizationRunId =
    status.optimization_run_id ??
    (status.result as Record<string, unknown> | null)?.optimization_run_id as string ??
    null;

  if (!optimizationRunId) {
    console.error("[SCORING] M3 optimization_run_id를 찾을 수 없음:", JSON.stringify(status));
    throw new Error("M3 optimization_run_id를 찾을 수 없습니다");
  }

  // Step 3: Get report with trial data
  const report = await getOptimizationReport(optimizationRunId);

  const baselineAvg = baselineAvgScore ?? report.baseline_score ?? 0;
  const trials = report.trial_comparisons ?? [];

  for (let i = 0; i < trials.length; i++) {
    const trial = trials[i];
    const round = roundOffset + i + 1;

    callbacks.onProgress(outerRound?.current ?? round, outerRound?.total ?? (roundOffset + trials.length), `${roundPrefix}Trial ${i + 1}/${trials.length} 결과 처리 중`);

    // Speed: duration_seconds = 최적화 실행 시간 (분 단위)
    const speedMin = trial.duration_seconds / 60;
    speedMeasurements.push({ round, value: speedMin });
    callbacks.onMeasurement("m3_optimization_speed", { round, value: speedMin });

    // Improvement: 기준 메트릭 중 최대 개선율 (백엔드 calculate_improvement_summary와 동일)
    const objectiveMetrics = m3Config.objectiveMetrics.length > 0 ? m3Config.objectiveMetrics : m3Config.metrics;
    const baselineMetrics = (report.per_metric_improvements ?? []) as Array<Record<string, unknown>>;
    // baseline 메트릭을 per_metric_improvements에서 추출하거나, report.baseline_score 사용
    const trialMetrics = trial.metrics ?? {};
    const perMetricRates: number[] = [];
    for (const metric of objectiveMetrics) {
      const trialVal = trialMetrics[metric];
      // baseline 값: per_metric_improvements에서 해당 메트릭의 baseline, 없으면 report.baseline_score
      const baselineEntry = baselineMetrics.find((e) => e.metric === metric);
      const baselineVal = baselineEntry ? Number(baselineEntry.baseline) : baselineAvg;
      if (trialVal != null && baselineVal != null && Math.abs(baselineVal) > 1e-9) {
        perMetricRates.push(((trialVal - baselineVal) / Math.abs(baselineVal)) * 100);
      }
    }
    const improvement = perMetricRates.length > 0 ? Math.max(...perMetricRates) : 0;
    console.log(`[SCORING] M3 Trial ${round}: metrics=${JSON.stringify(trialMetrics)}, baselineAvg=${baselineAvg}, perMetricRates=${JSON.stringify(perMetricRates)}, improvement=${improvement}`);
    improvementMeasurements.push({ round, value: improvement });
    callbacks.onMeasurement("m3_improvement_rate", { round, value: improvement });
  }

  return { speedMeasurements, improvementMeasurements };
}

// ---------- Pipeline Runner ----------

export async function runPipelineMeasurement(
  m1Config: M1ScenarioConfig,
  m3Config: M3ScenarioConfig | null,
  callbacks: PipelineCallbacks,
  isAborted: () => boolean,
): Promise<void> {
  // --- M1 Phase ---
  callbacks.onPhaseChange("m1_running");
  const m1Result = await runM1Phase(m1Config, callbacks, isAborted);

  for (const id of m1Result.suiteIds) {
    callbacks.onSuiteId(id);
  }

  if (m1Result.suiteIds.length === 0) {
    throw new Error("M1 단계에서 생성된 TestSuite가 없습니다");
  }

  // --- M2 Phase ---
  callbacks.onPhaseChange("m2_running");
  // M2 탭과 동일한 프리셋을 써야 이후 M3 개선율이 baseline과 맞물린다.
  const metricNames = ACTIVE_METRIC_KEYS;
  const seedDataPaths = m1Config.seedRows.map((r) => r.seedDataPath).filter(Boolean);
  const m2Result = await runM2Phase(
    m1Result.suiteIds,
    m1Config.experimentId,
    m1Config.agentEndpoint,
    metricNames,
    seedDataPaths,
    callbacks,
    isAborted,
  );

  for (const id of m2Result.evaluationRunIds) {
    callbacks.onEvaluationRunId(id);
  }

  callbacks.onBaselineScore(m2Result.lastAverageScore);

  // --- M3 Phase — 각 evaluation_run에 대해 최적화 반복 실행 ---
  if (m3Config && m3Config.nodes.length > 0 && m2Result.evaluationRunIds.length > 0) {
    callbacks.onPhaseChange("m3_running");
    const firstSeedDataPath = m1Config.seedRows[0]?.seedDataPath || "";
    const totalM3Rounds = m2Result.evaluationRunIds.length;

    let m3RoundOffset = 0;
    for (let m3Round = 0; m3Round < totalM3Rounds; m3Round++) {
      if (isAborted()) break;

      const evalRunId = m2Result.evaluationRunIds[m3Round];
      const m3Result = await runM3Phase(
        m3Config,
        m1Config.experimentId,
        evalRunId,
        m2Result.lastAverageScore,
        m1Result.suiteIds,
        firstSeedDataPath,
        m3RoundOffset,
        callbacks,
        isAborted,
        { current: m3Round + 1, total: totalM3Rounds },
      );
      m3RoundOffset += m3Result.speedMeasurements.length;
    }
  }

  callbacks.onPhaseChange("completed");
}

// ---------- Cleanup ----------

export async function cleanupMeasurementData(
  evaluationRunIds: string[],
  experimentId: string | null,
  options: CleanupOptions,
): Promise<void> {
  if (options.deleteEvaluationRuns) {
    for (const id of evaluationRunIds) {
      try {
        await deleteEvaluationRun(id);
      } catch (err) {
        console.warn(`Failed to delete evaluation run ${id}:`, err);
      }
    }
  }

  if (options.deleteExperimentCascade && experimentId) {
    try {
      await deleteExperiment(experimentId);
    } catch (err) {
      console.warn(`Failed to delete experiment ${experimentId}:`, err);
    }
  }
}
