/**
 * PerfEvaluationTab — M1 성능 평가 탭 컴포넌트 (Story 9.1)
 */
"use client";

import { useCallback, useEffect, useLayoutEffect, useRef, useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { generateTestCasesAsync, runBenchmarkAsync, getM1TaskStatus, listTemplates } from "@/lib/api/m1";
import { uploadSuite, listSuites, deleteSuite } from "@/lib/api/m2";
import { useM1Store } from "@/lib/store/m1Store";
import { useM1PerfStore } from "@/lib/store/m1PerfStore";
import { getSeedForRound, exportPerfExcel } from "@/lib/utils/m1PerfUtils";
import { getPerfEvalState, savePerfEvalState } from "@/lib/api/perfEval";
import type { Measurement } from "@/lib/types/scoring";
import {
  Card,
  CardContent,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Input } from "@/components/ui/input";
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

/**
 * 전체 라운드를 무인으로 연속 실행하는 「자동 실행」 버튼.
 * 라운드마다 사람이 결과를 확인하도록 노출하지 않는다. 되살리려면 true로 변경.
 */
const SHOW_AUTO_RUN_UI = false;

export function PerfEvaluationTab() {
  const mountedRef = useRef(true);
  const autoRunRef = useRef(false);
  const [autoRunActive, setAutoRunActive] = useState(false);

  useEffect(() => {
    mountedRef.current = true;
    return () => {
      mountedRef.current = false;
      autoRunRef.current = false;
    };
  }, []);

  // --- generate에서 받은 system_prompt 임시 저장 ---
  const lastSystemPromptRef = useRef<string | null>(null);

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

  // --- m1Store (공통 영역에서 선택된 값 읽기 전용) ---
  const selectedExperimentId = useM1Store((s) => s.selectedExperimentId);
  const uploadedFiles = useM1Store((s) => s.uploadedFiles);

  // --- m1PerfStore ---
  const numRounds = useM1PerfStore((s) => s.numRounds);
  const numQuestions = useM1PerfStore((s) => s.numQuestions);
  const difficultyDistribution = useM1PerfStore(
    (s) => s.difficultyDistribution,
  );
  const language = useM1PerfStore((s) => s.language);
  const seedRows = useM1PerfStore((s) => s.seedRows);
  const setSeedRows = useM1PerfStore((s) => s.setSeedRows);
  const currentRound = useM1PerfStore((s) => s.currentRound);
  const roundTestCases = useM1PerfStore((s) => s.roundTestCases);
  const roundBenchmarkResult = useM1PerfStore((s) => s.roundBenchmarkResult);
  const roundHistory = useM1PerfStore((s) => s.roundHistory);
  const benchmarkDone = useM1PerfStore((s) => s.benchmarkDone);
  const isRunning = useM1PerfStore((s) => s.isRunning);
  const runTimestamp = useM1PerfStore((s) => s.runTimestamp);
  const measurements = useM1PerfStore((s) => s.measurements);

  const setConfig = useM1PerfStore((s) => s.setConfig);
  const startMeasurement = useM1PerfStore((s) => s.startMeasurement);
  const setRoundResult = useM1PerfStore((s) => s.setRoundResult);
  const updateGoldLabel = useM1PerfStore((s) => s.updateGoldLabel);
  const recordBenchmark = useM1PerfStore((s) => s.recordBenchmark);
  const retryRound = useM1PerfStore((s) => s.retryRound);
  const nextRound = useM1PerfStore((s) => s.nextRound);
  const reset = useM1PerfStore((s) => s.reset);
  const errorMessage = useM1PerfStore((s) => s.errorMessage);

  // --- 템플릿 목록 ---
  const { data: templates } = useQuery({
    queryKey: ["m1-templates"],
    queryFn: () => listTemplates(),
  });
  const DOMAIN_OPTIONS = ["", "금융", "의료", "교육", "기술", "심리", "기타"];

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

  /**
   * 문항당 생성 소요 시간 — 라운드별로 (소요 시간 ÷ 실제 생성된 문항 수)를 구한 뒤 통계를 낸다.
   * 라운드마다 생성 문항 수가 다를 수 있어 "전체 평균 ÷ 전체 문항 수"로는 정확하지 않다.
   */
  const perCaseSpeedStats = calcSimpleStats(
    roundHistory
      .filter((r) => (r.testCases?.length ?? 0) > 0)
      .map((r) => ({ round: r.round, value: r.speedMs / r.testCases.length })),
  );

  // --- 실험 변경 시 즉시 reset (paint 전 동기 실행) ---
  const storeExpId = useM1PerfStore((s) => s.experimentId);
  useLayoutEffect(() => {
    if (selectedExperimentId && storeExpId !== selectedExperimentId) {
      useM1PerfStore.getState().reset();
      useM1PerfStore.setState({ experimentId: selectedExperimentId });
    }
  }, [selectedExperimentId, storeExpId]);

  // --- 서버에서 이전 상태 복원 ---
  useEffect(() => {
    if (!selectedExperimentId) return;

    // 이미 진행 중이면 복원 건너뛰기
    if (useM1PerfStore.getState().currentRound > 0) return;

    let cancelled = false;
    (async () => {
      try {
        const saved = await getPerfEvalState(selectedExperimentId, "M1");
        if (cancelled) return;
        if (!saved?.state_json) return;
        const s = saved.state_json as Record<string, unknown>;
        if (!s.measurements || !s.currentRound) return;
        // uploadedFiles 복원
        const savedFiles = (s as Record<string, unknown>)._uploadedFiles as Array<{ name: string; s3_path: string }> | undefined;
        if (savedFiles && savedFiles.length > 0) {
          const currentFiles = useM1Store.getState().uploadedFiles;
          const merged = [...currentFiles];
          for (const f of savedFiles) {
            if (!merged.some((m) => m.s3_path === f.s3_path)) {
              merged.push(f);
            }
          }
          useM1Store.setState({ uploadedFiles: merged });
        }
        useM1PerfStore.setState({
          ...(s as Parameters<typeof useM1PerfStore.setState>[0]),
          experimentId: selectedExperimentId,
        });
      } catch {
        // 복원 실패 무시
      }
    })();
    return () => { cancelled = true; };
  }, [selectedExperimentId]);

  // --- 상태 변경 시 서버에 자동 저장 ---
  useEffect(() => {
    if (!selectedExperimentId || (measurements.speed.length === 0 && !roundTestCases)) return;
    const state = useM1PerfStore.getState();
    const { setConfig: _1, setSeedRows: _2, startMeasurement: _3, setRoundResult: _4, updateGoldLabel: _5, recordBenchmark: _6, nextRound: _7, reset: _8, ...stateToSave } = state;
    // uploadedFiles도 함께 저장 (복원 시 시드 데이터 목록 유지)
    const m1StoreUploadedFiles = useM1Store.getState().uploadedFiles;
    void savePerfEvalState(selectedExperimentId, "M1", { ...stateToSave, _uploadedFiles: m1StoreUploadedFiles }).catch(() => {});
  }, [selectedExperimentId, measurements.speed.length, roundTestCases, benchmarkDone]);

  // --- 필수 조건 확인 ---
  const validRows = seedRows.filter((r) => r.seedDataPath && r.templateId);
  const hasValidRows = validRows.length > 0;
  const hasExperiment = !!selectedExperimentId;
  const canStart = hasValidRows && hasExperiment;

  // --- 현재 시드 행 (라운드 로빈) ---
  const currentRow =
    currentRound > 0
      ? getSeedForRound(validRows, currentRound - 1)
      : null;

  // --- 총 라운드 도달 여부 ---
  const isComplete = currentRound > 0 && benchmarkDone && currentRound >= numRounds;

  // --- QA 생성 (비동기 Celery task + 폴링) ---
  const generateMutation = useMutation({
    mutationFn: async (round: number) => {
      const row = getSeedForRound(validRows, round - 1);
      if (!row || !row.templateId) throw new Error("필수 조건 미충족");

      // 1. 비동기 생성 task 제출
      const { task_id } = await generateTestCasesAsync({
        template_id: row.templateId,
        num_questions: numQuestions,
        seed_data_path: row.seedDataPath,
        difficulty_distribution: difficultyDistribution,
        domain: row.domainCategory || undefined,
        language,
      });

      // 2. 폴링으로 완료 대기
      const pollInterval = 2000; // 2초
      const maxPolls = 150; // 최대 5분
      let polls = 0;
      while (polls < maxPolls) {
        await new Promise((resolve) => setTimeout(resolve, pollInterval));
        polls++;
        if (!mountedRef.current) throw new Error("컴포넌트 언마운트됨");

        const status = await getM1TaskStatus(task_id);
        if (status.state === "SUCCESS" && status.result) {
          // 백엔드 GenerationResponse → 프론트엔드 형식 변환
          const raw = status.result as {
            test_cases: Array<{
              id: string;
              input: { query: string; context?: string[] };
              expected_output: { response: string; retrieval_gt?: string[] };
              metadata: { domain?: string; difficulty?: string; tags?: string[]; agent_type?: string };
              validation_status: string;
            }>;
            total_generated: number;
            generation_time_seconds: number;
            llm_time_seconds: number | null;
            estimated_cost_usd: number | null;
            system_prompt?: string | null;
          };
          return {
            test_cases: raw.test_cases.map((tc) => ({
              id: tc.id,
              question: tc.input.query,
              expected_answer: tc.expected_output.response,
              difficulty: tc.metadata?.difficulty ?? "",
              category: tc.metadata?.agent_type ?? tc.metadata?.domain ?? "",
              gold_label: "PASSED" as const,
              context: tc.input.context ?? [],
              retrieval_gt: tc.expected_output.retrieval_gt ?? [],
            })),
            total_generated: raw.total_generated,
            generation_time_seconds: raw.generation_time_seconds,
            llm_time_seconds: raw.llm_time_seconds ?? null,
            estimated_cost_usd: raw.estimated_cost_usd ?? null,
            system_prompt: raw.system_prompt ?? null,
          };
        }
        if (status.state === "FAILURE") {
          const errMsg = typeof status.error === "object"
            ? status.error?.message ?? "테스트케이스 생성 작업 실패"
            : "테스트케이스 생성 작업 실패";
          throw new Error(errMsg);
        }
        // PENDING, STARTED, PROGRESS — 계속 폴링
      }
      throw new Error("테스트케이스 생성 작업 타임아웃 (5분 초과)");
    },
    onSuccess: (result) => {
      if (!mountedRef.current) return;
      const speedMs = result.generation_time_seconds * 1000;
      // system_prompt를 임시 저장 (Suite 업로드 시 사용)
      lastSystemPromptRef.current = result.system_prompt ?? null;
      setRoundResult(result.test_cases, speedMs);
    },
    onError: (err) => {
      if (!mountedRef.current) return;
      autoRunRef.current = false;
      setAutoRunActive(false);
      useM1PerfStore.setState((s) => ({
        errors: s.errors + 1,
        isRunning: false,
        errorMessage: err instanceof Error ? err.message : "QA 생성에 실패했습니다.",
      }));
    },
  });

  // --- 벤치마크 실행 (비동기 Celery task + 폴링) ---
  const benchmarkMutation = useMutation({
    mutationFn: async () => {
      if (!roundTestCases) throw new Error("테스트케이스 없음");

      // 1. 비동기 벤치마크 task 제출
      const { task_id } = await runBenchmarkAsync({
        test_cases: roundTestCases,
        gold_labels: roundTestCases.map((tc) => tc.gold_label),
      });

      // 2. 폴링으로 완료 대기
      const pollInterval = 2000; // 2초
      const maxPolls = 150; // 최대 5분
      let polls = 0;
      while (polls < maxPolls) {
        await new Promise((resolve) => setTimeout(resolve, pollInterval));
        polls++;
        if (!mountedRef.current) throw new Error("컴포넌트 언마운트됨");

        const status = await getM1TaskStatus(task_id);
        if (status.state === "SUCCESS" && status.result) {
          return status.result as {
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
          };
        }
        if (status.state === "FAILURE") {
          const errMsg = typeof status.error === "object"
            ? status.error?.message ?? "벤치마크 작업 실패"
            : "벤치마크 작업 실패";
          throw new Error(errMsg);
        }
        // PENDING, STARTED, PROGRESS — 계속 폴링
      }
      throw new Error("벤치마크 작업 타임아웃 (5분 초과)");
    },
    onSuccess: async (result) => {
      if (!mountedRef.current) return;

      // TestSuite 업로드 (M2에서 사용 가능하도록)
      const ts = runTimestamp ?? Date.now();
      const suiteName = `perf-m1-${ts}-${currentRound}`;
      const testCasesPayload = roundTestCases!.map((tc, i) => ({
        input: { query: tc.question, context: tc.context ?? [] },
        expected_output: { response: tc.expected_answer, retrieval_gt: tc.retrieval_gt ?? [] },
        metadata: { domain: tc.category || null, difficulty: tc.difficulty || "medium" },
        validation_status: result.predicted_labels?.[i] ?? tc.gold_label,
      }));

      const currentRow = getSeedForRound(validRows, currentRound - 1);
      try {
        await uploadSuite({
          experiment_id: selectedExperimentId,
          suite_name: suiteName,
          test_suite: { name: suiteName, test_cases: testCasesPayload },
          system_prompt: lastSystemPromptRef.current ?? undefined,
          source_document_path: currentRow?.seedDataPath ?? undefined,
        });
      } catch (err) {
        console.warn("[PerfEval] TestSuite 업로드 실패 (벤치마크 결과는 유지):", err);
      }

      recordBenchmark(result.f1, result);
    },
    onError: (err) => {
      if (!mountedRef.current) return;
      autoRunRef.current = false;
      setAutoRunActive(false);
      useM1PerfStore.setState((s) => ({
        errors: s.errors + 1,
        errorMessage: err instanceof Error ? err.message : "벤치마크 실행에 실패했습니다.",
      }));
    },
  });

  // --- 측정 시작 핸들러 ---
  const handleStartMeasurement = useCallback(() => {
    startMeasurement();
    useM1PerfStore.setState({ isRunning: true });
    generateMutation.mutate(1);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [startMeasurement]);

  // --- 재시도 핸들러 ---
  const handleRetryRound = useCallback(async () => {
    const round = currentRound;
    const ts = runTimestamp;
    // 기존 라운드의 TestSuite 삭제
    if (selectedExperimentId && ts) {
      const suiteName = `perf-m1-${ts}-${round}`;
      try {
        const allSuites = await listSuites();
        const target = allSuites.filter(
          (s) => s.experiment_id === selectedExperimentId && s.name === suiteName,
        );
        await Promise.allSettled(target.map((s) => deleteSuite(s.id)));
      } catch {
        // 삭제 실패 무시
      }
    }
    retryRound();
    useM1PerfStore.setState({ isRunning: true });
    generateMutation.mutate(round);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [retryRound, currentRound, runTimestamp, selectedExperimentId]);

  // --- 다음 라운드 핸들러 ---
  const handleNextRound = useCallback(() => {
    const nextRoundNum = currentRound + 1;
    nextRound();
    useM1PerfStore.setState({ isRunning: true });
    generateMutation.mutate(nextRoundNum);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [nextRound, currentRound]);

  // --- 자동 실행 시작 ---
  const handleAutoRunAll = useCallback(() => {
    autoRunRef.current = true;
    setAutoRunActive(true);
    const state = useM1PerfStore.getState();
    if (state.currentRound === 0) {
      // 처음부터 시작
      handleStartMeasurement();
    } else if (state.benchmarkDone && !state.isRunning) {
      // 중간에서 재개 — 이미 benchmark 완료된 상태이므로 다음 라운드로
      if (state.currentRound < state.numRounds) {
        handleNextRound();
      }
    }
    // generate가 진행 중이거나 benchmark 대기 중이면 useEffect가 처리
  }, [handleStartMeasurement, handleNextRound]);

  // --- 자동 실행 중지 ---
  const handleStopAutoRun = useCallback(() => {
    autoRunRef.current = false;
    setAutoRunActive(false);
  }, []);

  // --- 자동 실행 useEffect: generate 완료 → benchmark 자동 트리거 ---
  useEffect(() => {
    if (!autoRunRef.current) return;
    if (!mountedRef.current) return;
    // generate가 끝나면 isRunning=false, roundTestCases가 있고, benchmarkDone=false
    const state = useM1PerfStore.getState();
    if (
      !state.isRunning &&
      state.roundTestCases &&
      state.roundTestCases.length > 0 &&
      !state.benchmarkDone &&
      !benchmarkMutation.isPending
    ) {
      benchmarkMutation.mutate();
    }
  }, [isRunning, roundTestCases, benchmarkDone]);

  // --- 자동 실행 useEffect: benchmark 완료 → 다음 라운드 자동 트리거 ---
  useEffect(() => {
    if (!autoRunRef.current) return;
    if (!mountedRef.current) return;
    const state = useM1PerfStore.getState();
    if (state.benchmarkDone) {
      if (state.currentRound >= state.numRounds) {
        // 완료
        autoRunRef.current = false;
        setAutoRunActive(false);
      } else {
        // 다음 라운드로
        handleNextRound();
      }
    }
  }, [benchmarkDone, handleNextRound]);

  // --- Excel 다운로드 ---
  const handleExcelDownload = useCallback(() => {
    exportPerfExcel({
      numRounds,
      numQuestions,
      difficultyDistribution,
      language,
      seedRows,
      roundHistory,
      measurements,
    });
  }, [numRounds, numQuestions, difficultyDistribution, language, seedRows, roundHistory, measurements]);

  // --- JSON 설정 업로드 ---
  const jsonInputRef = useRef<HTMLInputElement>(null);
  const handleJsonUpload = useCallback((e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    const reader = new FileReader();
    reader.onload = (ev) => {
      try {
        const json = JSON.parse(ev.target?.result as string);
        // 기본 설정 적용
        if (json.numRounds) setConfig("numRounds", json.numRounds);
        if (json.numQuestions) setConfig("numQuestions", json.numQuestions);
        if (json.language) setConfig("language", json.language);
        if (json.difficultyDistribution) setConfig("difficultyDistribution", json.difficultyDistribution);
        // seedRows 매칭
        if (Array.isArray(json.seedRows)) {
          const mapped = json.seedRows.map((row: { seedDataName?: string; agentType?: string; domainCategory?: string }) => {
            const seedName = (row.seedDataName ?? "").normalize("NFC");
            const file = uploadedFiles.find((f) =>
              f.name.normalize("NFC") === seedName ||
              f.s3_path.normalize("NFC").endsWith(`/${seedName}`)
            );
            const tmpl = templates?.find((t) => t.agent_type === row.agentType);
            return {
              seedDataPath: file?.s3_path ?? "",
              seedDataName: row.seedDataName ?? "",
              templateId: tmpl?.id ?? "",
              templateName: row.agentType ?? "",
              domainCategory: row.domainCategory ?? "",
            };
          });
          setSeedRows(mapped);
          // 매칭 실패 항목 경고
          const unmatched: string[] = [];
          mapped.forEach((r: { seedDataPath: string; seedDataName: string; templateId: string; templateName: string }) => {
            if (!r.seedDataPath) unmatched.push(`시드: ${r.seedDataName}`);
            if (!r.templateId) unmatched.push(`Agent 유형: ${r.templateName}`);
          });
          console.log("[PerfConfig] uploadedFiles:", uploadedFiles.map((f) => ({ name: f.name, s3_path: f.s3_path })));
          console.log("[PerfConfig] templates:", templates?.map((t) => ({ id: t.id, agent_type: t.agent_type })));
          console.log("[PerfConfig] mapped:", mapped);
          if (unmatched.length > 0) {
            console.warn("[PerfConfig] 매칭 실패:", unmatched);
            alert(`매칭 실패 항목:\n${unmatched.join("\n")}\n\n해당 파일을 먼저 업로드하거나 Agent 유형을 확인하세요.`);
          }
        }
      } catch {
        alert("JSON 파일 파싱에 실패했습니다.");
      }
    };
    reader.readAsText(file);
    // 같은 파일 재선택 허용
    e.target.value = "";
  }, [uploadedFiles, templates, setConfig, setSeedRows]);

  const hasMeasurements = measurements.speed.length > 0;

  return (
    <div className="space-y-6" data-testid="perf-evaluation-tab">
      {/* --- 설정 섹션 --- */}
      <Card>
        <CardHeader>
          <CardTitle className="text-lg">성능 평가 설정</CardTitle>
        </CardHeader>
        <CardContent className="space-y-4">
          {/* 시드 데이터 테이블 (행별 시드 + Agent 유형 + 도메인) */}
          <div>
            <p className="mb-2 text-sm font-medium">
              시드 데이터 테이블 (라운드 로빈 순환)
            </p>
            <div className="space-y-2">
              {seedRows.map((row, index) => (
                <div key={index} className="flex items-center gap-2">
                  <select
                    aria-label="시드 데이터"
                    className="flex-1 rounded border px-2 py-1 text-sm"
                    value={row.seedDataPath}
                    onChange={(e) => {
                      const file = uploadedFiles.find((f) => f.s3_path === e.target.value);
                      const newRows = [...seedRows];
                      newRows[index] = {
                        ...newRows[index],
                        seedDataPath: e.target.value,
                        seedDataName: file?.name ?? "",
                      };
                      setSeedRows(newRows);
                    }}
                    disabled={currentRound > 0}
                  >
                    <option value="">-- 시드 데이터 --</option>
                    {uploadedFiles.map((f) => (
                      <option key={f.s3_path} value={f.s3_path}>
                        {f.name}
                      </option>
                    ))}
                    {row.seedDataPath && !uploadedFiles.some((f) => f.s3_path === row.seedDataPath) && (
                      <option key={row.seedDataPath} value={row.seedDataPath}>
                        {row.seedDataName || row.seedDataPath}
                      </option>
                    )}
                  </select>

                  <select
                    aria-label="Agent 유형"
                    className="flex-1 rounded border px-2 py-1 text-sm"
                    value={row.templateId}
                    onChange={(e) => {
                      const tmpl = templates?.find((t) => t.id === e.target.value);
                      const newRows = [...seedRows];
                      newRows[index] = {
                        ...newRows[index],
                        templateId: e.target.value,
                        templateName: tmpl?.agent_type ?? "",
                      };
                      setSeedRows(newRows);
                    }}
                    disabled={currentRound > 0}
                  >
                    <option value="">-- Agent 유형 --</option>
                    {templates?.map((t) => (
                      <option key={t.id} value={t.id}>
                        {t.agent_type}
                      </option>
                    ))}
                    {row.templateId && !templates?.some((t) => t.id === row.templateId) && (
                      <option key={row.templateId} value={row.templateId}>
                        {row.templateName || row.templateId}
                      </option>
                    )}
                  </select>

                  <select
                    aria-label="도메인"
                    className="flex-1 rounded border px-2 py-1 text-sm"
                    value={row.domainCategory}
                    onChange={(e) => {
                      const newRows = [...seedRows];
                      newRows[index] = { ...newRows[index], domainCategory: e.target.value };
                      setSeedRows(newRows);
                    }}
                    disabled={currentRound > 0}
                  >
                    {DOMAIN_OPTIONS.map((d) => (
                      <option key={d || "empty"} value={d}>
                        {d || "-- 도메인 --"}
                      </option>
                    ))}
                  </select>

                  {seedRows.length > 1 && (
                    <Button
                      variant="outline"
                      size="sm"
                      onClick={() => setSeedRows(seedRows.filter((_, i) => i !== index))}
                      disabled={currentRound > 0}
                    >
                      삭제
                    </Button>
                  )}
                </div>
              ))}
              <div className="flex gap-2">
                <Button
                  variant="outline"
                  size="sm"
                  onClick={() =>
                    setSeedRows([
                      ...seedRows,
                      { seedDataPath: "", seedDataName: "", templateId: "", templateName: "", domainCategory: "" },
                    ])
                  }
                  disabled={currentRound > 0}
                >
                  행 추가
                </Button>
                <Button
                  variant="outline"
                  size="sm"
                  onClick={() => jsonInputRef.current?.click()}
                  disabled={currentRound > 0}
                >
                  JSON 설정 업로드
                </Button>
                <input
                  ref={jsonInputRef}
                  type="file"
                  accept=".json"
                  className="hidden"
                  onChange={handleJsonUpload}
                />
              </div>
              <p className="text-xs text-gray-500">
                유효한 행 {validRows.length}개가 라운드마다 순환됩니다.
              </p>
            </div>
          </div>

          <div className="grid grid-cols-2 gap-4">
            <div>
              <label htmlFor="perf-num-rounds" className="text-sm font-medium">
                반복 횟수
              </label>
              <Input
                id="perf-num-rounds"
                type="number"
                min={1}
                max={100}
                value={numRounds || ""}
                onChange={(e) => {
                  const v = e.target.value;
                  setConfig("numRounds", v === "" ? 0 : Number(v));
                }}
                onBlur={() => {
                  if (!numRounds || numRounds < 1) setConfig("numRounds", 1);
                }}
                disabled={currentRound > 0}
              />
            </div>
            <div>
              <label
                htmlFor="perf-num-questions"
                className="text-sm font-medium"
              >
                질문 수
              </label>
              <Input
                id="perf-num-questions"
                type="number"
                min={1}
                max={50}
                value={numQuestions || ""}
                onChange={(e) => {
                  const v = e.target.value;
                  setConfig("numQuestions", v === "" ? 0 : Number(v));
                }}
                onBlur={() => {
                  if (!numQuestions || numQuestions < 1) setConfig("numQuestions", 1);
                }}
                disabled={currentRound > 0}
              />
            </div>
          </div>

          {/* 난이도 분포 슬라이더 */}
          <div>
            <p className="mb-2 text-sm font-medium">난이도 분포</p>
            <div className="space-y-2">
              <div className="flex items-center gap-3">
                <span className="w-16 text-sm">Easy</span>
                <input
                  id="perf-easy"
                  aria-label="Easy"
                  type="range"
                  min={0}
                  max={100}
                  value={Math.round(difficultyDistribution.easy * 100)}
                  onChange={(e) =>
                    setConfig("difficultyDistribution", {
                      ...difficultyDistribution,
                      easy: Number(e.target.value) / 100,
                    })
                  }
                  className="flex-1"
                  disabled={currentRound > 0}
                />
                <span className="w-12 text-right text-sm">
                  {Math.round(difficultyDistribution.easy * 100)}%
                </span>
              </div>
              <div className="flex items-center gap-3">
                <span className="w-16 text-sm">Medium</span>
                <input
                  id="perf-medium"
                  aria-label="Medium"
                  type="range"
                  min={0}
                  max={100}
                  value={Math.round(difficultyDistribution.medium * 100)}
                  onChange={(e) =>
                    setConfig("difficultyDistribution", {
                      ...difficultyDistribution,
                      medium: Number(e.target.value) / 100,
                    })
                  }
                  className="flex-1"
                  disabled={currentRound > 0}
                />
                <span className="w-12 text-right text-sm">
                  {Math.round(difficultyDistribution.medium * 100)}%
                </span>
              </div>
              <div className="flex items-center gap-3">
                <span className="w-16 text-sm">Hard</span>
                <input
                  id="perf-hard"
                  aria-label="Hard"
                  type="range"
                  min={0}
                  max={100}
                  value={Math.round(difficultyDistribution.hard * 100)}
                  onChange={(e) =>
                    setConfig("difficultyDistribution", {
                      ...difficultyDistribution,
                      hard: Number(e.target.value) / 100,
                    })
                  }
                  className="flex-1"
                  disabled={currentRound > 0}
                />
                <span className="w-12 text-right text-sm">
                  {Math.round(difficultyDistribution.hard * 100)}%
                </span>
              </div>
            </div>
            {(() => {
              const sum = Math.round(
                (difficultyDistribution.easy +
                  difficultyDistribution.medium +
                  difficultyDistribution.hard) *
                  100,
              );
              const isValid = Math.abs(sum - 100) < 2;
              return (
                <p
                  className={`mt-1 text-sm ${isValid ? "text-green-600" : "text-red-600"}`}
                >
                  합계: {sum}%
                  {!isValid && " - 난이도 합계가 100%여야 합니다"}
                </p>
              );
            })()}
          </div>

          <div className="grid grid-cols-2 gap-4">
            <div>
              <label htmlFor="perf-language" className="text-sm font-medium">
                언어
              </label>
              <select
                id="perf-language"
                className="w-full rounded border px-3 py-2 text-sm"
                value={language}
                onChange={(e) => setConfig("language", e.target.value)}
                disabled={currentRound > 0}
              >
                <option value="ko">ko</option>
                <option value="en">en</option>
              </select>
            </div>
          </div>

          {/* 필수 조건 안내 */}
          {!canStart && (
            <p className="text-sm text-red-500">
              실험, 시드 데이터 + Agent 유형이 설정된 행이 1개 이상 필요합니다.
            </p>
          )}

          {/* 라운드 정보 Badge */}
          <div className="flex items-center gap-2">
            <Badge variant="outline">
              라운드 {currentRound}/{numRounds}
              {currentRow ? ` -- 시드: ${currentRow.seedDataName}` : ""}
            </Badge>
            {isComplete && (
              <Badge className="bg-green-600 text-white">측정 완료</Badge>
            )}
          </div>

          {/* 측정 시작 / 자동 실행 / 중지 버튼 */}
          <div className="flex justify-start gap-2 border-t pt-4">
            <Button
              onClick={handleStartMeasurement}
              disabled={!canStart || isRunning || currentRound > 0 || autoRunActive}
            >
              측정 시작
            </Button>
            {SHOW_AUTO_RUN_UI &&
              (!autoRunActive ? (
                <Button
                  onClick={handleAutoRunAll}
                  disabled={
                    !canStart ||
                    isRunning ||
                    isComplete ||
                    (currentRound > 0 && !benchmarkDone)
                  }
                  variant="outline"
                >
                  자동 실행
                </Button>
              ) : (
                <Button
                  onClick={handleStopAutoRun}
                  variant="destructive"
                >
                  중지
                </Button>
              ))}
          </div>
        </CardContent>
      </Card>

      {/* --- QA 생성 중 로딩 --- */}
      {isRunning && (
        <div className="flex items-center justify-center py-4">
          <LoadingSpinner size="sm" />
          <span className="ml-2 text-sm">QA 생성 중...</span>
        </div>
      )}

      {/* --- 에러 메시지 + 재시도 버튼 --- */}
      {errorMessage && (
        <div className="space-y-2" data-testid="m1-error-section">
          <div className="rounded-md border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-800" data-testid="m1-error-message">
            {errorMessage}
          </div>
          <Button
            onClick={handleRetryRound}
            variant="outline"
            data-testid="m1-retry-round-btn"
          >
            재시도
          </Button>
        </div>
      )}

      {/* --- 테스트케이스 섹션 --- */}
      {roundTestCases && roundTestCases.length > 0 && (
        <Card>
          <CardHeader>
            <CardTitle className="text-lg">
              테스트케이스 (라운드 {currentRound})
            </CardTitle>
          </CardHeader>
          <CardContent>
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>질문</TableHead>
                  <TableHead>예상 답변</TableHead>
                  <TableHead>난이도</TableHead>
                  <TableHead>골드 레이블</TableHead>
                  {roundBenchmarkResult && (
                    <>
                      <TableHead>시스템 판정</TableHead>
                      <TableHead>일치</TableHead>
                    </>
                  )}
                </TableRow>
              </TableHeader>
              <TableBody>
                {roundTestCases.map((tc, idx) => {
                  const predicted = roundBenchmarkResult?.predicted_labels?.[idx];
                  const isMatch = predicted != null && predicted === tc.gold_label;
                  return (
                    <TableRow key={tc.id}>
                      <TableCell>
                        <span
                          className={`block max-w-[300px] cursor-pointer ${expandedCells.has(`q-${tc.id}`) ? "whitespace-pre-wrap" : "truncate"}`}
                          title={expandedCells.has(`q-${tc.id}`) ? undefined : tc.question}
                          onClick={() => toggleCell(`q-${tc.id}`)}
                        >
                          {tc.question || "-"}
                        </span>
                      </TableCell>
                      <TableCell>
                        <span
                          className={`block max-w-[300px] cursor-pointer ${expandedCells.has(`a-${tc.id}`) ? "whitespace-pre-wrap" : "truncate"}`}
                          title={expandedCells.has(`a-${tc.id}`) ? undefined : tc.expected_answer}
                          onClick={() => toggleCell(`a-${tc.id}`)}
                        >
                          {tc.expected_answer || "-"}
                        </span>
                      </TableCell>
                      <TableCell>{tc.difficulty}</TableCell>
                      <TableCell>
                        <select
                          value={tc.gold_label}
                          onChange={(e) =>
                            updateGoldLabel(tc.id, e.target.value)
                          }
                          className={`rounded border px-2 py-1 text-sm font-medium ${
                            tc.gold_label === "PASSED"
                              ? "text-green-700 bg-green-50"
                              : "text-red-700 bg-red-50"
                          }`}
                          disabled={benchmarkDone}
                        >
                          <option value="PASSED">PASSED</option>
                          <option value="FAILED">FAILED</option>
                        </select>
                      </TableCell>
                      {roundBenchmarkResult && (
                        <>
                          <TableCell>
                            <span
                              className={
                                predicted === "PASSED"
                                  ? "text-green-600"
                                  : "text-red-600"
                              }
                            >
                              {predicted ?? "-"}
                            </span>
                          </TableCell>
                          <TableCell>
                            {predicted != null && (
                              <span
                                className={
                                  isMatch
                                    ? "font-medium text-green-600"
                                    : "font-medium text-red-600"
                                }
                              >
                                {isMatch ? "O" : "X"}
                              </span>
                            )}
                          </TableCell>
                        </>
                      )}
                    </TableRow>
                  );
                })}
              </TableBody>
            </Table>

            {/* 벤치마크 / 다음 라운드 / 자동 실행 중지 버튼 */}
            <div className="mt-4 flex justify-between border-t pt-4">
              <div className="flex gap-2">
                {!benchmarkDone && !autoRunActive && (
                  <Button
                    onClick={() => benchmarkMutation.mutate()}
                    disabled={benchmarkMutation.isPending}
                  >
                    {benchmarkMutation.isPending ? (
                      <>
                        <LoadingSpinner size="sm" />
                        <span className="ml-2">벤치마크 실행 중...</span>
                      </>
                    ) : (
                      "벤치마크 실행"
                    )}
                  </Button>
                )}
                {benchmarkDone && !autoRunActive && (
                  <Button
                    onClick={handleNextRound}
                    disabled={isComplete}
                    variant="outline"
                  >
                    다음 라운드
                  </Button>
                )}
                {autoRunActive && (
                  <>
                    <Button
                      onClick={handleStopAutoRun}
                      variant="destructive"
                    >
                      중지
                    </Button>
                    <span className="flex items-center text-sm text-gray-500">
                      자동 실행 중...
                    </span>
                  </>
                )}
              </div>
              {benchmarkDone && !autoRunActive && (
                <Button
                  onClick={handleRetryRound}
                  variant="outline"
                  data-testid="m1-retry-round-btn"
                >
                  재시도
                </Button>
              )}
            </div>
          </CardContent>
        </Card>
      )}

      {/* --- 결과 시각화 섹션 --- */}
      {hasMeasurements && (
        <div className="space-y-6">
          {/* 통계 테이블 */}
          {speedStats && accuracyStats && (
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
                      <TableCell>생성 소요 시간(ms)</TableCell>
                      <TableCell>{speedStats.mean.toFixed(1)} ms</TableCell>
                      <TableCell>{speedStats.min.toFixed(1)} ms</TableCell>
                      <TableCell>{speedStats.max.toFixed(1)} ms</TableCell>
                      <TableCell>{speedStats.std.toFixed(1)}</TableCell>
                      <TableCell>{speedStats.count}</TableCell>
                      <TableCell>
                        {perCaseSpeedStats ? `${perCaseSpeedStats.mean.toFixed(1)} ms` : "-"}
                      </TableCell>
                    </TableRow>
                    <TableRow>
                      <TableCell>검증 정확도 (F1)</TableCell>
                      <TableCell>{accuracyStats.mean.toFixed(4)}</TableCell>
                      <TableCell>{accuracyStats.min.toFixed(4)}</TableCell>
                      <TableCell>{accuracyStats.max.toFixed(4)}</TableCell>
                      <TableCell>{accuracyStats.std.toFixed(4)}</TableCell>
                      <TableCell>{accuracyStats.count}</TableCell>
                      <TableCell>-</TableCell>
                    </TableRow>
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
                          <TableHead>생성 소요 시간(ms)</TableHead>
                          <TableHead>F1 Score</TableHead>
                        </TableRow>
                      </TableHeader>
                      <TableBody>
                        {measurements.speed.map((m, i) => (
                          <TableRow key={m.round}>
                            <TableCell>{m.round}</TableCell>
                            <TableCell>{m.value.toFixed(1)}</TableCell>
                            <TableCell>
                              {measurements.accuracy[i]?.value.toFixed(4) ?? "-"}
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

          {/* 초기화 / Excel 다운로드 */}
          <div className="flex justify-between">
            <Button variant="outline" onClick={handleExcelDownload}>
              Excel 다운로드
            </Button>
            <Button variant="outline" onClick={async () => {
              // perf-m1-* TestSuite 삭제
              if (selectedExperimentId) {
                try {
                  const allSuites = await listSuites();
                  const perfSuites = allSuites.filter(
                    (s) => s.experiment_id === selectedExperimentId && s.name.startsWith("perf-m1-"),
                  );
                  await Promise.allSettled(perfSuites.map((s) => deleteSuite(s.id)));
                } catch {
                  // 삭제 실패 무시
                }
                void savePerfEvalState(selectedExperimentId, "M1", {}).catch(() => {});
              }
              autoRunRef.current = false;
              setAutoRunActive(false);
              reset();
            }}>
              측정 초기화
            </Button>
          </div>
        </div>
      )}
    </div>
  );
}
