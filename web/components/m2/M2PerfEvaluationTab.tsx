/**
 * M2PerfEvaluationTab -- M2 성능 평가 탭 컴포넌트 (Story 9.2)
 */
"use client";

import { useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useM1Store } from "@/lib/store/m1Store";
import { useM2PerfStore } from "@/lib/store/m2PerfStore";
import { calcF1Score, filterPerfSuites, exportM2PerfExcel } from "@/lib/utils/m2PerfUtils";
import {
  listSuites,
  getSuiteCases,
  getAvailableMetrics,
  runEvaluationAsync,
  getTaskStatus,
  listEvaluationRuns,
  deleteEvaluationRun,
  configureTestAgent,
  isSuiteNotFoundError,
} from "@/lib/api/m2";
import { getPerfEvalState, savePerfEvalState } from "@/lib/api/perfEval";
import { transferResults } from "@/lib/api/transfer";
import type { MetricInfo, ExpertResult, EvaluationSnapshot, TestSuite } from "@/lib/types/m2";
import type { Measurement } from "@/lib/types/scoring";
import {
  Card,
  CardContent,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { LoadingSpinner } from "@/components/common/LoadingSpinner";
import { ProgressBar } from "@/components/common/ProgressBar";

const HIDDEN_METRIC_KEYS = new Set(["security_redteam", "context_f1", "ndcg"]);

const METRIC_PRESETS = {
  /** 기준 구성 — faithfulness 유지. 환각·사실오류 탐지 O. 10케이스 약 7.6초. */
  baseline: ["context_recall", "answer_relevancy", "faithfulness"],
  /** 실험1 — faithfulness를 semantic_similarity로 대체. LLM 호출 20개, 벽시계 중앙값 3.5초. */
  semsim3: ["context_recall", "answer_relevancy", "semantic_similarity"],
  /** 실험2 — context_recall까지 제거. LLM 호출 10개로 반감. */
  semsim2: ["answer_relevancy", "semantic_similarity"],
} as const;

/**
 * ⚠️ 실험 스위치 — 이 한 줄만 바꾸면 구성이 전환된다 (experiment_20260814_semsim).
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
 * semsim2 추가 한계:
 *   · context_recall이 빠지므로 "검색 실패"와 "Agent 답변 실패"를 구분할 수 없다.
 *
 * 판정식: 평균 >= 0.7 AND semantic_similarity >= 0.80
 * (게이트 임계값은 백엔드 환경변수 M2_SEMSIM_GATE, 0 이하로 두면 해제)
 */
const ACTIVE_PRESET: keyof typeof METRIC_PRESETS = "semsim2";

const FIXED_METRIC_KEYS: string[] = [...METRIC_PRESETS[ACTIVE_PRESET]];
const TEST_AGENT_CHAT_URL = "http://test-agent:8100/chat";

/**
 * 전체 라운드를 무인으로 연속 실행하는 「자동 실행」 버튼.
 * 라운드마다 사람이 결과를 확인하도록 노출하지 않는다. 되살리려면 true로 변경.
 */
const SHOW_AUTO_RUN_UI = false;

export function M2PerfEvaluationTab() {
  const mountedRef = useRef(true);
  useEffect(() => {
    mountedRef.current = true;
    return () => { mountedRef.current = false; };
  }, []);

  // --- 셀 펼치기/접기 ---
  const [expandedCells, setExpandedCells] = useState<Set<string>>(new Set());
  const toggleCell = useCallback((cellKey: string) => {
    setExpandedCells((prev) => {
      const next = new Set(prev);
      if (next.has(cellKey)) next.delete(cellKey);
      else next.add(cellKey);
      return next;
    });
  }, []);

  // --- React Query Client (stale suite 검증용) ---
  const queryClient = useQueryClient();

  // --- Store ---
  const selectedExperimentId = useM1Store((s) => s.selectedExperimentId);

  const perfSuites = useM2PerfStore((s) => s.perfSuites);
  const selectedMetricKeys = useM2PerfStore((s) => s.selectedMetricKeys);
  const currentRound = useM2PerfStore((s) => s.currentRound);
  const roundExpertResults = useM2PerfStore((s) => s.roundExpertResults);
  const expertCollectionStatus = useM2PerfStore((s) => s.expertCollectionStatus);
  const autoEvalStatus = useM2PerfStore((s) => s.autoEvalStatus);
  const roundAutoSnapshot = useM2PerfStore((s) => s.roundAutoSnapshot);
  const isRunning = useM2PerfStore((s) => s.isRunning);
  const measurements = useM2PerfStore((s) => s.measurements);
  const roundHistory = useM2PerfStore((s) => s.roundHistory);

  const setPerfSuites = useM2PerfStore((s) => s.setPerfSuites);
  const setSelectedMetricKeys = useM2PerfStore((s) => s.setSelectedMetricKeys);
  const startMeasurement = useM2PerfStore((s) => s.startMeasurement);
  const setExpertResults = useM2PerfStore((s) => s.setExpertResults);
  const setExpertCollectionStatus = useM2PerfStore((s) => s.setExpertCollectionStatus);
  const updateExpertVerdict = useM2PerfStore((s) => s.updateExpertVerdict);
  const startAutoEval = useM2PerfStore((s) => s.startAutoEval);
  const setAutoSnapshot = useM2PerfStore((s) => s.setAutoSnapshot);
  const recordRound = useM2PerfStore((s) => s.recordRound);
  const retryRound = useM2PerfStore((s) => s.retryRound);
  const nextRound = useM2PerfStore((s) => s.nextRound);
  const reset = useM2PerfStore((s) => s.reset);

  // --- Local state ---
  const [collectionProgress, setCollectionProgress] = useState<{ current: number; total: number } | null>(null);
  const [autoRunning, setAutoRunning] = useState(false);
  const [autoError, setAutoError] = useState<string | null>(null);
  const cancelledRef = useRef(false);

  // --- 자동 실행 상태 (전체 라운드 반복) ---
  const autoRunRef = useRef(false);
  const [autoRunActive, setAutoRunActive] = useState(false);

  // --- Suite 목록 로드 (실험 선택 후에만) ---
  const { data: allSuites } = useQuery({
    queryKey: ["m2", "suites", selectedExperimentId],
    queryFn: listSuites,
    enabled: !!selectedExperimentId,
  });

  // 실험별 + perf-m1- 필터링
  useEffect(() => {
    if (!allSuites || !selectedExperimentId) {
      setPerfSuites([]);
      return;
    }
    const experimentSuites = allSuites.filter(
      (s) => s.experiment_id === selectedExperimentId,
    );
    const filtered = filterPerfSuites(experimentSuites);
    setPerfSuites(filtered);
  }, [allSuites, selectedExperimentId, setPerfSuites]);

  const totalRounds = perfSuites.length;

  // --- 실험 변경 시 즉시 reset (paint 전 동기 실행) ---
  const storeExpId = useM2PerfStore((s) => s.experimentId);
  useLayoutEffect(() => {
    if (selectedExperimentId && storeExpId !== selectedExperimentId) {
      useM2PerfStore.getState().reset();
      useM2PerfStore.setState({ experimentId: selectedExperimentId });
    }
  }, [selectedExperimentId, storeExpId]);

  // --- 서버에서 이전 상태 복원 (Suite 목록 로드 후) ---
  const [stateLoaded, setStateLoaded] = useState(false);
  useEffect(() => {
    if (!selectedExperimentId || !allSuites) {
      setStateLoaded(false);
      return;
    }

    // 이미 진행 중이면 복원 건너뛰기
    if (useM2PerfStore.getState().currentRound > 0) {
      setStateLoaded(true);
      return;
    }
    // 이미 측정 진행 중이면 서버 복원 건너뛰기 (페이지 내 탭 전환 등)
    const currentState = useM2PerfStore.getState();
    if (currentState.currentRound > 0) {
      setStateLoaded(true);
      return;
    }

    let cancelled = false;
    (async () => {
      try {
        const saved = await getPerfEvalState(selectedExperimentId, "M2");
        if (cancelled) return;

        // Suite가 없거나 M2 평가 기록이 없으면 → 서버 상태 정리
        const evalRuns = await listEvaluationRuns(selectedExperimentId);
        if (cancelled) return;
        if (perfSuites.length === 0 || evalRuns.length === 0) {
          void savePerfEvalState(selectedExperimentId, "M2", {}).catch(() => {});
          setStateLoaded(true);
          return;
        }

        // 저장된 상태가 유효하면 복원
        if (saved?.state_json) {
          const s = saved.state_json as Record<string, unknown>;
          if (s.measurements && s.currentRound) {
            const restored = s as Parameters<typeof useM2PerfStore.setState>[0];
            useM2PerfStore.setState({
              ...restored,
              experimentId: selectedExperimentId,
            });
            // roundExpertResults가 null이면 roundHistory에서 복원
            const restoredState = useM2PerfStore.getState();
            if (!restoredState.roundExpertResults && restoredState.roundHistory.length > 0) {
              const currentRecord = restoredState.roundHistory.find(
                (r) => r.round === restoredState.currentRound,
              );
              if (currentRecord?.expertResults) {
                useM2PerfStore.setState({
                  roundExpertResults: currentRecord.expertResults,
                  expertCollectionStatus: "done",
                });
              }
            }
          }
        }
      } catch {
        // 복원 실패 무시
      }
      setStateLoaded(true);
    })();
    return () => { cancelled = true; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [selectedExperimentId, allSuites, perfSuites.length]);

  // --- 상태 변경 시 서버에 자동 저장 ---
  useEffect(() => {
    if (!selectedExperimentId || (measurements.speed.length === 0 && !roundExpertResults)) return;
    // 실험 ID가 일치할 때만 저장
    const state = useM2PerfStore.getState();
    if (state.experimentId !== selectedExperimentId) return;
    const { perfSuites: _ps, setPerfSuites: _1, setSelectedMetricKeys: _2, startMeasurement: _3, setExpertResults: _4, setExpertCollectionStatus: _5, updateExpertVerdict: _6, startAutoEval: _7, setAutoSnapshot: _8, recordRound: _9, nextRound: _10, reset: _11, ...stateToSave } = state;
    void savePerfEvalState(selectedExperimentId, "M2", stateToSave).catch(() => {});
  }, [selectedExperimentId, measurements.speed.length, roundExpertResults, autoEvalStatus]);

  // --- 메트릭 로드 ---
  const { data: metrics, isLoading: metricsLoading } = useQuery({
    queryKey: ["m2", "metrics"],
    queryFn: () => getAvailableMetrics(),
  });

  const groupedMetrics = useMemo(() => {
    const retrieval: MetricInfo[] = [];
    const generation: MetricInfo[] = [];
    (metrics ?? []).forEach((metric) => {
      if (HIDDEN_METRIC_KEYS.has(metric.name)) return;
      if (metric.category === "retrieval") retrieval.push(metric);
      if (metric.category === "generation") generation.push(metric);
    });
    return { retrieval, generation };
  }, [metrics]);

  // 메트릭 고정 설정 (프리셋)
  useEffect(() => {
    if (!metrics || metrics.length === 0) return;
    if (selectedMetricKeys.length === FIXED_METRIC_KEYS.length &&
        FIXED_METRIC_KEYS.every((k) => selectedMetricKeys.includes(k))) return;
    setSelectedMetricKeys(FIXED_METRIC_KEYS);
  }, [metrics, selectedMetricKeys, setSelectedMetricKeys]);

  // --- 통계 계산 ---
  const calcSimpleStats = (arr: Measurement[]) => {
    if (arr.length === 0) return null;
    const values = arr.map((m) => m.value);
    const count = values.length;
    const mean = values.reduce((a, b) => a + b, 0) / count;
    const min = Math.min(...values);
    const max = Math.max(...values);
    const std = count > 1
      ? Math.sqrt(values.reduce((sum, v) => sum + (v - mean) ** 2, 0) / (count - 1))
      : 0;
    return { mean, min, max, std, count };
  };

  const speedStats = calcSimpleStats(measurements.speed);
  const accuracyStats = calcSimpleStats(measurements.accuracy);
  const lossStats = calcSimpleStats(measurements.loss ?? []);

  /**
   * 문항당 처리 시간 — 라운드별로 (처리 시간 ÷ 실제 평가한 문항 수)를 구한 뒤 통계를 낸다.
   * Suite마다 문항 수가 다를 수 있어 "전체 평균 ÷ 전체 문항 수"로는 정확하지 않다.
   */
  const perCaseSpeedStats = calcSimpleStats(
    roundHistory
      .filter((r) => (r.expertResults?.length ?? 0) > 0)
      .map((r) => ({ round: r.round, value: r.speedMs / r.expertResults.length })),
  );
  const hasMeasurements = measurements.speed.length >= 1;
  const showStats = measurements.speed.length >= 1;

  // --- 현재 라운드 Suite ---
  const currentSuite = currentRound > 0 && currentRound <= totalRounds
    ? perfSuites[currentRound - 1]
    : null;

  // --- 완료 여부 ---
  const isComplete = currentRound > 0 && autoEvalStatus === "done" && currentRound >= totalRounds;

  // --- Agent 응답 수집 ---
  const collectResponses = useCallback(async (suiteId: string) => {
    cancelledRef.current = false;
    setExpertCollectionStatus("collecting");
    setCollectionProgress({ current: 0, total: 0 });

    try {
      const cases = await getSuiteCases(suiteId);
      if (cancelledRef.current) return;

      if (cases.length === 0) {
        setExpertCollectionStatus("idle");
        setCollectionProgress(null);
        return;
      }

      // Agent 설정 (Suite의 system_prompt, 문서 경로 적용)
      // perfSuites와 allSuites 양쪽에서 찾기 (복원 시 perfSuites ID가 다를 수 있음)
      const currentPerfSuites = useM2PerfStore.getState().perfSuites;
      const suite = currentPerfSuites.find((s) => s.id === suiteId)
        ?? allSuites?.find((s) => s.id === suiteId);
      if (suite) {
        const payload: Record<string, unknown> = {};
        if (suite.system_prompt) payload.system_prompt = suite.system_prompt;
        if (suite.source_document_path) payload.s3_document_paths = [suite.source_document_path];
        if (Object.keys(payload).length > 0) {
          try {
            await configureTestAgent(payload as Parameters<typeof configureTestAgent>[0]);
          } catch {
            // Agent 설정 실패해도 계속 진행
          }
        }
      }

      setCollectionProgress({ current: 0, total: cases.length });
      const results: ExpertResult[] = [];

      for (let i = 0; i < cases.length; i++) {
        if (cancelledRef.current) return;
        const tc = cases[i];
        let actualResponse: string;
        let retrievedContexts: string[] = [];

        try {
          const chatBody: Record<string, unknown> = { query: tc.query };
          const chatRes = await fetch("/api/test-agent/chat", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(chatBody),
          });
          const chatJson = await chatRes.json();
          const chatData = chatJson.status === "success" ? chatJson.data : chatJson;
          actualResponse = chatData?.answer ?? "[Agent 응답 실패]";
          retrievedContexts = chatData?.retrieved_contexts ?? [];
        } catch {
          actualResponse = "[Agent 응답 실패]";
          retrievedContexts = [];
        }

        results.push({
          testcase_id: tc.id,
          query: tc.query,
          expected_response: tc.expected_answer ?? "",
          actual_response: actualResponse,
          verdict: "pass",
          retrieved_contexts: retrievedContexts,
        });

        if (!cancelledRef.current) {
          setCollectionProgress({ current: i + 1, total: cases.length });
        }
      }

      if (!cancelledRef.current) {
        setExpertResults(results);
      }
    } catch {
      if (!cancelledRef.current) {
        setExpertCollectionStatus("idle");
        setCollectionProgress(null);
      }
    }
  }, [setExpertCollectionStatus, setExpertResults]);

  // --- 측정 시작 ---
  const handleStartMeasurement = useCallback(() => {
    if (perfSuites.length === 0 || selectedMetricKeys.length === 0) return;
    startMeasurement();
    // 첫 라운드 Suite의 Agent 응답 수집 시작
    const firstSuite = perfSuites[0];
    if (firstSuite) {
      void collectResponses(firstSuite.id);
    }
  }, [perfSuites, selectedMetricKeys.length, startMeasurement, collectResponses]);

  // --- 자동 평가 실행 ---
  const handleAutoEval = useCallback(async () => {
    // store에서 최신 값을 직접 읽기 (클로저 stale 방지)
    const freshState = useM2PerfStore.getState();
    const freshExperimentId = useM1Store.getState().selectedExperimentId;
    const freshRound = freshState.currentRound;
    const freshSuite = freshRound > 0 && freshRound <= totalRounds
      ? perfSuites[freshRound - 1]
      : null;
    const freshExpertResults = freshState.roundExpertResults;

    if (!freshSuite || !freshExperimentId || !freshExpertResults) return;
    setAutoRunning(true);
    setAutoError(null);

    // --- (A) 평가 실행 직전: 최신 suite 목록 강제 refetch + 현재 라운드 suite_id 검증 ---
    // React Query 캐시/zustand store 가 DB 실상태와 어긋났을 때 SUITE_NOT_FOUND를 사전 차단한다.
    let targetSuiteId = freshSuite.id;
    try {
      const freshAllSuites = await queryClient.fetchQuery<TestSuite[]>({
        queryKey: ["m2", "suites", freshExperimentId],
        queryFn: listSuites,
      });
      const freshExperimentSuites = (freshAllSuites ?? []).filter(
        (s) => s.experiment_id === freshExperimentId,
      );
      const freshPerfSuites = filterPerfSuites(freshExperimentSuites);
      const freshCurrentSuite = freshPerfSuites[freshRound - 1];
      if (!freshCurrentSuite) {
        // stale: 현재 라운드 자리에 해당하는 suite가 사라짐
        setPerfSuites(freshPerfSuites);
        setAutoError(
          "선택된 TestSuite가 더 이상 존재하지 않습니다. 목록을 갱신했습니다. 다시 시도해주세요.",
        );
        autoRunRef.current = false;
        setAutoRunActive(false);
        setAutoRunning(false);
        return;
      }
      // fresh 목록 기준 최신 suite_id 사용 (동일 순번의 id가 바뀐 경우 대비)
      targetSuiteId = freshCurrentSuite.id;
      // store 도 fresh 목록으로 동기화
      setPerfSuites(freshPerfSuites);
    } catch {
      // refetch 자체가 실패하면 그대로 진행 (네트워크 오류는 아래 runEvaluationAsync에서 재시도)
    }

    try {
      const actualResponses = freshExpertResults.map((r) => r.actual_response);
      const retrievedCtxs = freshExpertResults.map((r) => r.retrieved_contexts ?? []);
      const asyncResp = await runEvaluationAsync({
        experiment_id: freshExperimentId,
        suite_id: targetSuiteId,
        metric_names: selectedMetricKeys,
        agent_endpoint: TEST_AGENT_CHAT_URL,
        actual_responses: actualResponses,
        retrieved_contexts: retrievedCtxs,
      });

      startAutoEval(asyncResp.task_id, asyncResp.evaluation_run_id);

      // 폴링 (첫 번째는 즉시, 이후 2초 간격)
      const POLL_INTERVAL = 2000;
      const POLL_TIMEOUT = 5 * 60 * 1000;
      const startTime = Date.now();
      let firstPoll = true;

      while (true) {
        if (cancelledRef.current) return;
        if (Date.now() - startTime > POLL_TIMEOUT) {
          throw new Error("평가 시간이 초과되었습니다.");
        }

        if (!firstPoll) {
          await new Promise((resolve) => setTimeout(resolve, POLL_INTERVAL));
        }
        firstPoll = false;
        const status = await getTaskStatus(asyncResp.task_id);

        if (status.state === "PROGRESS" || status.state === "STARTED" || status.state === "PENDING") {
          continue;
        }

        if (status.state === "SUCCESS") {
          const evalResult = (status.result as Record<string, unknown>)?.evaluation_result as Record<string, unknown> | undefined;
          if (!evalResult) throw new Error("평가 결과를 받지 못했습니다.");

          const metricScores = (evalResult.metric_scores ?? {}) as Record<string, number | null>;
          const totalCases = (evalResult.total_cases ?? freshExpertResults.length) as number;
          const systemTimeMs = (evalResult.system_time_ms ?? 0) as number;
          const agentTimeMs = (evalResult.agent_time_ms ?? 0) as number;
          const llmTimeMs = (evalResult.llm_time_ms ?? 0) as number;
          const caseResults = (evalResult.results ?? []) as Array<Record<string, unknown>>;

          const snapshot: EvaluationSnapshot = {
            evaluation_run_id: asyncResp.evaluation_run_id,
            total_cases: totalCases,
            system_time_ms: systemTimeMs,
            agent_time_ms: agentTimeMs,
            llm_time_ms: llmTimeMs,
            metric_scores: metricScores,
            results: caseResults.map((r) => ({
              testcase_id: String(r.testcase_id ?? ""),
              query: r.query ? String(r.query) : undefined,
              actual_output: String(r.actual_output ?? r.actual_response ?? ""),
              expected_output: r.expected_output ? String(r.expected_output) : r.expected_response ? String(r.expected_response) : undefined,
              metrics: (r.metrics ?? {}) as Record<string, number | null>,
              pass_status: Boolean(r.pass_status),
              llm_time_ms: Number(r.llm_time_ms ?? 0),
            })),
          };

          setAutoSnapshot(snapshot);

          // F1 계산
          const expertVerdicts = freshExpertResults.map((r) => r.verdict ?? "pass") as Array<"pass" | "fail">;
          const autoPassStatuses = snapshot.results.map((r) => r.pass_status);
          const f1Result = calcF1Score(expertVerdicts, autoPassStatuses);

          recordRound(systemTimeMs, f1Result.f1, f1Result.loss, f1Result);

          // M3로 자동 전달
          try {
            await transferResults({
              evaluation_run_id: asyncResp.evaluation_run_id,
              results: snapshot.results.map((r) => ({
                testcase_id: String(r.testcase_id ?? ""),
                actual_output: String(r.actual_output ?? ""),
                metrics: (r.metrics as Record<string, number | null> | undefined) ?? {},
                pass_status: Boolean(r.pass_status),
                latency_ms: Number(r.llm_time_ms ?? 0),
              })),
              aggregate_metrics: snapshot.metric_scores,
            });
          } catch {
            // 전달 실패해도 측정은 계속
          }

          break;
        }

        if (status.state === "FAILURE") {
          const errorMsg = (status.error as Record<string, unknown>)?.message ?? "평가 실행 실패";
          throw new Error(String(errorMsg));
        }
      }
    } catch (err) {
      // --- (B) API 에러 기반 자동 refetch: SUITE_NOT_FOUND 감지 시 suite 목록 invalidate ---
      if (isSuiteNotFoundError(err)) {
        await queryClient.invalidateQueries({
          queryKey: ["m2", "suites", freshExperimentId],
        });
        setAutoError(
          "선택된 TestSuite가 DB에서 삭제되었습니다. 목록을 갱신했습니다. 다시 시도해주세요.",
        );
      } else {
        setAutoError(err instanceof Error ? err.message : "자동 평가 실행에 실패했습니다.");
      }
      // 자동 실행 중이면 중지
      autoRunRef.current = false;
      setAutoRunActive(false);
    } finally {
      setAutoRunning(false);
    }
  }, [currentSuite, selectedExperimentId, roundExpertResults, selectedMetricKeys, startAutoEval, setAutoSnapshot, recordRound, queryClient, totalRounds, perfSuites, setPerfSuites]);

  // --- 재시도 ---
  const handleRetryRound = useCallback(async () => {
    // 기존 라운드의 EvaluationRun 삭제
    const state = useM2PerfStore.getState();
    if (state.autoEvalRunId) {
      try {
        await deleteEvaluationRun(state.autoEvalRunId);
      } catch {
        // 삭제 실패 무시
      }
    }
    retryRound();
    setAutoError(null);
    // 현재 라운드 Suite의 Agent 응답 수집 재시작
    const freshState = useM2PerfStore.getState();
    const retrySuite = perfSuites[freshState.currentRound - 1];
    if (retrySuite) {
      void collectResponses(retrySuite.id);
    }
  }, [retryRound, perfSuites, collectResponses]);

  // --- 다음 라운드 ---
  const handleNextRound = useCallback(() => {
    const state = useM2PerfStore.getState();
    const nextRoundNum = state.currentRound + 1;
    nextRound();
    // 다음 Suite의 Agent 응답 수집 시작
    const nextSuite = perfSuites[nextRoundNum - 1];
    if (nextSuite) {
      void collectResponses(nextSuite.id);
    }
  }, [nextRound, perfSuites, collectResponses]);

  // --- 자동 실행: expertCollectionStatus === "done" 대기 헬퍼 ---
  const waitForExpertDone = useCallback(() => new Promise<void>((resolve) => {
    const check = () => {
      if (!autoRunRef.current) { resolve(); return; }
      const s = useM2PerfStore.getState();
      if (s.expertCollectionStatus === "done") { resolve(); return; }
      setTimeout(check, 500);
    };
    check();
  }), []);

  // --- 자동 실행 시작 ---
  const handleAutoRunAll = useCallback(async () => {
    autoRunRef.current = true;
    setAutoRunActive(true);
    setAutoError(null);

    try {
      const state = useM2PerfStore.getState();

      // 처음부터 시작
      if (state.currentRound === 0) {
        handleStartMeasurement();
      } else if (state.autoEvalStatus === "done" && !state.isRunning) {
        // 중간에서 재개 — 이미 autoEval 완료된 상태이므로 다음 라운드로
        const nextRoundNum = state.currentRound + 1;
        if (nextRoundNum <= totalRounds) {
          handleNextRound();
        }
      }
      // 이미 수집/평가 진행 중이면 그 상태부터 루프 진입

      // 자동 실행 루프
      while (autoRunRef.current) {
        const s1 = useM2PerfStore.getState();
        // 완료 확인
        if (s1.currentRound > 0 && s1.autoEvalStatus === "done" && s1.currentRound >= totalRounds) {
          break;
        }

        // 1. Agent 응답 수집 완료 대기
        await waitForExpertDone();
        if (!autoRunRef.current) break;

        // 2. 자동 평가가 아직 안 됐으면 실행
        const s2 = useM2PerfStore.getState();
        if (s2.autoEvalStatus === "idle" && s2.expertCollectionStatus === "done" && s2.roundExpertResults && s2.roundExpertResults.length > 0) {
          await handleAutoEval();
          if (!autoRunRef.current) break;
        }

        // 3. 완료 확인
        const s3 = useM2PerfStore.getState();
        if (s3.currentRound >= totalRounds) {
          break;
        }

        // 4. 다음 라운드로 (내부에서 collectResponses 호출)
        if (s3.autoEvalStatus === "done") {
          handleNextRound();
        }
      }
    } catch (err) {
      setAutoError(err instanceof Error ? err.message : "자동 실행 중 오류가 발생했습니다.");
    } finally {
      autoRunRef.current = false;
      setAutoRunActive(false);
    }
  }, [handleStartMeasurement, handleNextRound, handleAutoEval, waitForExpertDone, totalRounds]);

  // --- 자동 실행 중지 ---
  const handleStopAutoRun = useCallback(() => {
    autoRunRef.current = false;
    setAutoRunActive(false);
  }, []);

  // --- Excel 다운로드 ---
  const handleExcelDownload = useCallback(() => {
    exportM2PerfExcel({
      selectedMetricKeys,
      perfSuites,
      roundHistory,
      measurements,
    });
  }, [selectedMetricKeys, perfSuites, roundHistory, measurements]);

  // --- 상태 파생 ---
  const canStart = perfSuites.length > 0 && selectedMetricKeys.length > 0 && currentRound === 0;
  const isCollecting = expertCollectionStatus === "collecting";
  const expertDone = expertCollectionStatus === "done" && roundExpertResults && roundExpertResults.length > 0;
  const canRunAutoEval = expertDone && autoEvalStatus === "idle" && !autoRunning;
  const canNextRound = autoEvalStatus === "done" && !isComplete;

  const progressPercent =
    collectionProgress && collectionProgress.total > 0
      ? Math.round((collectionProgress.current / collectionProgress.total) * 100)
      : 0;

  return (
    <div className="space-y-6" data-testid="m2-perf-evaluation-tab">
      {/* --- Suite 목록 섹션 --- */}
      <Card>
        <CardHeader>
          <CardTitle className="text-lg">M1 TestSuite 목록</CardTitle>
        </CardHeader>
        <CardContent className="space-y-4">
          {perfSuites.length === 0 ? (
            <p className="text-sm text-gray-500">M1 성능 평가에서 생성된 TestSuite가 없습니다</p>
          ) : (
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>Suite 이름</TableHead>
                  <TableHead>생성일</TableHead>
                  <TableHead>케이스 수</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {perfSuites.map((s) => (
                  <TableRow key={s.id}>
                    <TableCell>{s.name}</TableCell>
                    <TableCell>{new Date(s.created_at).toLocaleString()}</TableCell>
                    <TableCell>{s.total_cases}</TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          )}

          <div className="flex items-center gap-2">
            <Badge variant="outline">
              라운드 {currentRound}/{totalRounds}
            </Badge>
            {isComplete && (
              <Badge className="bg-green-600 text-white">측정 완료</Badge>
            )}
          </div>
        </CardContent>
      </Card>

      {/* --- 메트릭 선택 섹션 --- */}
      <Card>
        <CardHeader>
          <CardTitle className="text-lg">메트릭 선택</CardTitle>
        </CardHeader>
        <CardContent className="space-y-4">
          <p className="text-sm text-gray-500">
            {FIXED_METRIC_KEYS.length}개 메트릭 고정 (평균 ≥ 0.7이면 Pass{FIXED_METRIC_KEYS.includes("semantic_similarity") ? ", 단 Semantic Similarity ≥ 0.80" : ""})
          </p>
          <div className="grid gap-4 md:grid-cols-2">
            <div className="space-y-2">
              <h3 className="font-medium">Retrieval</h3>
              {metricsLoading && <LoadingSpinner size="sm" label="메트릭 로딩 중..." />}
              {!metricsLoading &&
                groupedMetrics.retrieval.map((metric) => (
                  <label key={metric.name} className="flex items-start gap-2 text-sm opacity-80">
                    <input
                      type="checkbox"
                      className="mt-1"
                      aria-label={metric.display_name ?? metric.name}
                      checked={FIXED_METRIC_KEYS.includes(metric.name)}
                      disabled
                    />
                    <span>
                      <span>{metric.display_name ?? metric.name}</span>
                      {metric.description ? (
                        <span className="block text-xs text-gray-500">{metric.description}</span>
                      ) : null}
                    </span>
                  </label>
                ))}
            </div>

            <div className="space-y-2">
              <h3 className="font-medium">Generation</h3>
              {!metricsLoading &&
                groupedMetrics.generation.map((metric) => (
                  <label key={metric.name} className="flex items-start gap-2 text-sm opacity-80">
                    <input
                      type="checkbox"
                      className="mt-1"
                      aria-label={metric.display_name ?? metric.name}
                      checked={FIXED_METRIC_KEYS.includes(metric.name)}
                      disabled
                    />
                    <span>
                      <span>{metric.display_name ?? metric.name}</span>
                      {metric.description ? (
                        <span className="block text-xs text-gray-500">{metric.description}</span>
                      ) : null}
                    </span>
                  </label>
                ))}
            </div>
          </div>

          {/* 측정 시작 / 자동 실행 / 중지 버튼 */}
          <div className="flex justify-start gap-2 border-t pt-4">
            <Button
              onClick={handleStartMeasurement}
              disabled={!canStart || currentRound > 0 || autoRunActive}
            >
              측정 시작
            </Button>
            {SHOW_AUTO_RUN_UI &&
              (!autoRunActive ? (
                <Button
                  onClick={() => void handleAutoRunAll()}
                  disabled={
                    isComplete ||
                    autoRunning ||
                    (currentRound > 0 && autoEvalStatus !== "done" && expertCollectionStatus !== "done" && expertCollectionStatus !== "idle") ||
                    (perfSuites.length === 0 || selectedMetricKeys.length === 0)
                  }
                  variant="outline"
                >
                  자동 실행
                </Button>
              ) : (
                <>
                  <Button
                    onClick={handleStopAutoRun}
                    variant="destructive"
                  >
                    중지
                  </Button>
                  <span className="flex items-center text-sm text-gray-600">
                    자동 실행 중... 라운드 {currentRound}/{totalRounds}
                  </span>
                </>
              ))}
          </div>
        </CardContent>
      </Card>

      {/* --- 전문가 평가 섹션 --- */}
      {currentRound > 0 && (
        <Card>
          <CardHeader>
            <CardTitle className="text-lg">
              전문가 평가 (라운드 {currentRound} - {currentSuite?.name ?? ""})
            </CardTitle>
          </CardHeader>
          <CardContent className="space-y-4">
            {/* 수집 진행률 */}
            {(isCollecting || (expertDone && collectionProgress)) && collectionProgress && (
              <div className="space-y-1">
                <div className="text-sm text-gray-600">
                  {isCollecting
                    ? `Agent 응답 수집 중... (${collectionProgress.current}/${collectionProgress.total})`
                    : `수집 완료 (${collectionProgress.current}/${collectionProgress.total})`}
                </div>
                <ProgressBar value={progressPercent} />
              </div>
            )}

            {/* 수집 완료 후 테이블 */}
            {expertDone && roundExpertResults && (
              <>
                <Table>
                  <TableHeader>
                    <TableRow>
                      <TableHead>쿼리</TableHead>
                      <TableHead>예상 답변</TableHead>
                      <TableHead>실제 답변</TableHead>
                      <TableHead>전문가 판정</TableHead>
                      {autoEvalStatus === "done" && (
                        <>
                          <TableHead>자동 판정</TableHead>
                          <TableHead>일치</TableHead>
                        </>
                      )}
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    {roundExpertResults.map((result, index) => (
                      <TableRow key={result.testcase_id}>
                        <TableCell>
                          <span
                            className={`block max-w-[300px] cursor-pointer ${expandedCells.has(`q-${result.testcase_id}`) ? "whitespace-pre-wrap" : "truncate"}`}
                            title={expandedCells.has(`q-${result.testcase_id}`) ? undefined : result.query}
                            onClick={() => toggleCell(`q-${result.testcase_id}`)}
                          >
                            {result.query || "-"}
                          </span>
                        </TableCell>
                        <TableCell>
                          <span
                            className={`block max-w-[300px] cursor-pointer ${expandedCells.has(`a-${result.testcase_id}`) ? "whitespace-pre-wrap" : "truncate"}`}
                            title={expandedCells.has(`a-${result.testcase_id}`) ? undefined : result.expected_response}
                            onClick={() => toggleCell(`a-${result.testcase_id}`)}
                          >
                            {result.expected_response || "-"}
                          </span>
                        </TableCell>
                        <TableCell>
                          <span
                            className={`block max-w-[300px] cursor-pointer ${expandedCells.has(`r-${result.testcase_id}`) ? "whitespace-pre-wrap" : "truncate"}`}
                            title={expandedCells.has(`r-${result.testcase_id}`) ? undefined : result.actual_response}
                            onClick={() => toggleCell(`r-${result.testcase_id}`)}
                          >
                            {result.actual_response || "-"}
                          </span>
                        </TableCell>
                        <TableCell>
                          <select
                            value={result.verdict ?? "pass"}
                            onChange={(e) => updateExpertVerdict(index, e.target.value as "pass" | "fail")}
                            className={`rounded border px-2 py-1 text-sm font-medium ${
                              (result.verdict ?? "pass") === "pass"
                                ? "text-green-700 bg-green-50"
                                : "text-red-700 bg-red-50"
                            }`}
                            disabled={autoEvalStatus !== "idle"}
                          >
                            <option value="pass">PASSED</option>
                            <option value="fail">FAILED</option>
                          </select>
                        </TableCell>
                        {autoEvalStatus === "done" && (() => {
                          const autoResult = roundAutoSnapshot?.results?.find(
                            (r) => String(r.testcase_id) === String(result.testcase_id),
                          );
                          const autoPass = autoResult?.pass_status;
                          const expertPass = (result.verdict ?? "pass") === "pass";
                          const isMatch = autoPass != null && autoPass === expertPass;
                          return (
                            <>
                              <TableCell>
                                <span className={autoPass ? "text-green-600" : "text-red-600"}>
                                  {autoPass != null ? (autoPass ? "PASS" : "FAIL") : "-"}
                                </span>
                              </TableCell>
                              <TableCell>
                                {autoPass != null && (
                                  <span className={isMatch ? "font-medium text-green-600" : "font-medium text-red-600"}>
                                    {isMatch ? "O" : "X"}
                                  </span>
                                )}
                              </TableCell>
                            </>
                          );
                        })()}
                      </TableRow>
                    ))}
                  </TableBody>
                </Table>

                {/* 자동 평가 / 다음 라운드 버튼 */}
                <div className="mt-4 flex justify-start border-t pt-4">
                  <Button
                    onClick={() => void handleAutoEval()}
                    disabled={!canRunAutoEval}
                  >
                    {autoRunning ? (
                      <>
                        <LoadingSpinner size="sm" />
                        <span className="ml-2">자동 평가 실행 중...</span>
                      </>
                    ) : (
                      "자동 평가 실행"
                    )}
                  </Button>
                </div>

                {autoError && (
                  <div className="rounded-md border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-800">
                    {autoError}
                  </div>
                )}
              </>
            )}

            {/* 다음 라운드 / 재시도 버튼 */}
            {(autoEvalStatus === "done" || autoError) && (
              <div className="flex justify-between border-t pt-4">
                <div>
                  {autoEvalStatus === "done" && (
                    <Button
                      onClick={handleNextRound}
                      disabled={isComplete}
                      variant="outline"
                    >
                      다음 라운드
                    </Button>
                  )}
                </div>
                <Button
                  onClick={handleRetryRound}
                  variant="outline"
                  data-testid="m2-retry-round-btn"
                >
                  재시도
                </Button>
              </div>
            )}
          </CardContent>
        </Card>
      )}

      {/* --- 결과 시각화 섹션 --- */}
      {hasMeasurements && (
        <div className="space-y-6">
          {showStats && speedStats && accuracyStats && (
            <Card>
              <CardHeader>
                <CardTitle className="text-lg">측정 통계</CardTitle>
              </CardHeader>
              <CardContent className="space-y-4">
                <Table>
                  <TableHeader>
                    <TableRow>
                      <TableHead>지표</TableHead>
                      <TableHead>평균</TableHead>
                      <TableHead>최솟값</TableHead>
                      <TableHead>최댓값</TableHead>
                      <TableHead>표준편차</TableHead>
                      <TableHead>측정 횟수</TableHead>
                      <TableHead>문항당 평균(ms)</TableHead>
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    <TableRow>
                      <TableCell>처리 시간(ms)</TableCell>
                      <TableCell>{speedStats.mean.toFixed(1)} ms</TableCell>
                      <TableCell>{speedStats.min.toFixed(1)} ms</TableCell>
                      <TableCell>{speedStats.max.toFixed(1)} ms</TableCell>
                      <TableCell>{speedStats.std.toFixed(1)}</TableCell>
                      <TableCell>{speedStats.count}</TableCell>
                      <TableCell>
                        {perCaseSpeedStats ? `${perCaseSpeedStats.mean.toFixed(1)} ms` : "-"}
                      </TableCell>
                    </TableRow>
                    {/* F1 Score 행 제거됨 */}
                    {lossStats && (
                      <TableRow>
                        <TableCell>Loss (불일치율)</TableCell>
                        <TableCell>{lossStats.mean.toFixed(4)}</TableCell>
                        <TableCell>{lossStats.min.toFixed(4)}</TableCell>
                        <TableCell>{lossStats.max.toFixed(4)}</TableCell>
                        <TableCell>{lossStats.std.toFixed(4)}</TableCell>
                        <TableCell>{lossStats.count}</TableCell>
                        <TableCell>-</TableCell>
                      </TableRow>
                    )}
                  </TableBody>
                </Table>

                {/* 측정 기록 상세 */}
                <details className="text-sm">
                  <summary className="cursor-pointer text-gray-600 hover:text-gray-900">
                    측정 기록 ({measurements.speed.length}건)
                  </summary>
                  <div className="mt-2 max-h-64 overflow-y-auto">
                    <Table>
                      <TableHeader>
                        <TableRow>
                          <TableHead className="w-20">회차</TableHead>
                          <TableHead>처리 시간(ms)</TableHead>
                          <TableHead>Loss</TableHead>
                        </TableRow>
                      </TableHeader>
                      <TableBody>
                        {measurements.speed.map((m, i) => (
                          <TableRow key={m.round}>
                            <TableCell>{m.round}</TableCell>
                            <TableCell>{m.value.toFixed(1)}</TableCell>
                            <TableCell>
                              {measurements.loss?.[i]?.value.toFixed(4) ?? "-"}
                            </TableCell>
                          </TableRow>
                        ))}
                      </TableBody>
                    </Table>
                  </div>
                </details>
              </CardContent>
            </Card>
          )}

        </div>
      )}

      {/* 초기화 / Excel 다운로드 — 항상 표시 */}
      <div className="flex justify-between">
        {hasMeasurements ? (
          <Button variant="outline" onClick={handleExcelDownload}>
            Excel 다운로드
          </Button>
        ) : <div />}
        <Button variant="outline" onClick={async () => {
          if (selectedExperimentId) {
            try {
              const evalRuns = await listEvaluationRuns(selectedExperimentId);
              await Promise.allSettled(evalRuns.map((r) => deleteEvaluationRun(r.id)));
            } catch {
              // 삭제 실패 무시
            }
            void savePerfEvalState(selectedExperimentId, "M2", {}).catch(() => {});
          }
          reset();
        }}>
          측정 초기화
        </Button>
      </div>
    </div>
  );
}
