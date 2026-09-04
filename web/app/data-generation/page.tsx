"use client";

import { useRef, useEffect, useMemo, useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import PageHeader from "@/components/layout/PageHeader";
import { ExperimentSelector } from "@/components/m1/ExperimentSelector";
import { TemplateManager } from "@/components/m1/TemplateManager";
import { SeedDataUploader } from "@/components/m1/SeedDataUploader";
import { GenerationForm } from "@/components/m1/GenerationForm";
import { TestCasesTable } from "@/components/m1/TestCasesTable";
import { BenchmarkPanel } from "@/components/m1/BenchmarkPanel";
import { PerfEvaluationTab } from "@/components/m1/PerfEvaluationTab";
import { AgentProfilePanel } from "@/components/m1/AgentProfilePanel";
import { RoundPanel } from "@/components/m1/RoundPanel";
import { useM1Store } from "@/lib/store/m1Store";
import { useToast } from "@/lib/hooks/useToast";
import { transferTestcases } from "@/lib/api/transfer";
import { listExperimentSuites } from "@/lib/api/m3";
import { getSuiteCases } from "@/lib/api/m2";
import { saveBenchmarkResult, getBenchmarkResult } from "@/lib/api/m1";
import { LoadingSpinner } from "@/components/common/LoadingSpinner";
import { Button } from "@/components/ui/button";
import type { TestCaseItem } from "@/lib/types/m1";

/**
 * 벤치마크(골드 레이블 기반 F1 측정)는 M1 성능 평가 탭에서만 수행한다.
 * 데이터 생성 화면에서는 생성 결과 검토와 삭제만 다룬다. 되살리려면 true로 변경.
 */
const SHOW_BENCHMARK_UI = false;

export default function DataGenerationPage() {
  const mountedRef = useRef(true);
  const toast = useToast();

  const selectedExperimentId = useM1Store((s) => s.selectedExperimentId);
  const testCases = useM1Store((s) => s.testCases);
  const suiteName = useM1Store((s) => s.suiteName);
  const generationSystemPrompt = useM1Store((s) => s.generationSystemPrompt);
  const sourceDocumentPath = useM1Store((s) => s.sourceDocumentPath);
  const benchmarkResult = useM1Store((s) => s.benchmarkResult);
  const setBenchmarkResult = useM1Store((s) => s.setBenchmarkResult);

  const setTestCases = useM1Store((s) => s.setTestCases);
  const setSuiteName = useM1Store((s) => s.setSuiteName);
  const [isLoadingPrevious, setIsLoadingPrevious] = useState(false);
  const [selectedPreviousSuiteId, setSelectedPreviousSuiteId] = useState<string | null>(null);
  // 옛 탭(데이터 생성·성능 평가)은 KOLAS 회차 방식으로 대체되어 화면에서 숨긴다(09-05). 코드와 인수 테스트는
  // 남겨 두므로 테스트 환경에서만 보인다 — 되살리려면 이 조건을 true로
  const LEGACY_TABS = process.env.NODE_ENV === "test";
  const [activeTab, setActiveTab] = useState<"generation" | "performance" | "rounds">(
    LEGACY_TABS ? "generation" : "rounds"
  );

  const { data: suites } = useQuery({
    queryKey: ["experiment-suites", selectedExperimentId],
    queryFn: () => listExperimentSuites(selectedExperimentId!),
    enabled: !!selectedExperimentId,
  });

  const loadPreviousSuite = async (suiteId: string) => {
    setIsLoadingPrevious(true);
    try {
      const cases = await getSuiteCases(suiteId);
      const suite = suites?.find((s) => s.id === suiteId);
      const items: TestCaseItem[] = cases.map((c) => ({
        id: c.id,
        question: c.query || c.input || "",
        expected_answer: c.expected_answer || c.expected_output || "",
        difficulty: c.difficulty ?? "medium",
        category: c.category ?? "",
        gold_label: (c.validation_status === "FAILED" ? "FAILED" : "PASSED") as "PASSED" | "FAILED",
        context: c.context ?? [],
        retrieval_gt: c.retrieval_gt ?? [],
      }));
      setTestCases(items);
      setSuiteName(suite?.name ?? "");
      setSelectedPreviousSuiteId(suiteId);

      // 벤치마크 결과 복원 (골드 레이블 포함)
      if (SHOW_BENCHMARK_UI) {
        try {
          const bmResult = await getBenchmarkResult(suiteId);
          if (bmResult && Object.keys(bmResult).length > 0) {
            // 저장된 골드 레이블로 테스트케이스 업데이트
            const savedGoldLabels = bmResult.gold_labels as string[] | undefined;
            if (savedGoldLabels && savedGoldLabels.length > 0) {
              const updatedItems = items.map((item, i) => {
                const gl = savedGoldLabels[i];
                return gl ? { ...item, gold_label: gl as "PASSED" | "FAILED" } : item;
              });
              setTestCases(updatedItems);
            }
            setBenchmarkResult(bmResult as import("@/lib/types/m1").BenchmarkResult);
          }
        } catch {
          // 벤치마크 결과 없으면 무시
        }
      }

      toast.success(`${items.length}건의 테스트케이스를 불러왔습니다.`);
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "TestSuite를 불러올 수 없습니다.");
    } finally {
      setIsLoadingPrevious(false);
    }
  };

  useEffect(() => {
    mountedRef.current = true;
    return () => {
      mountedRef.current = false;
    };
  }, []);

  const transferMutation = useMutation({
    mutationFn: () =>
      transferTestcases({
        experiment_id: selectedExperimentId!,
        suite_name: suiteName || `M1-생성-${Date.now()}`,
        test_cases: testCases,
        system_prompt: generationSystemPrompt ?? undefined,
        source_document_path: sourceDocumentPath ?? undefined,
      }),
    onSuccess: async (result) => {
      if (!mountedRef.current) return;
      toast.success(`M2로 전달되었습니다 (${result.total_passed}건)`);
      // 벤치마크 결과가 있으면 S3에 저장 (best-effort)
      if (SHOW_BENCHMARK_UI && benchmarkResult && result.suite_id) {
        try {
          const payload = {
            ...benchmarkResult,
            gold_labels: testCases.map((tc) => tc.gold_label),
            questions: testCases.map((tc) => tc.question),
          };
          await saveBenchmarkResult(result.suite_id, payload as Record<string, unknown>);
        } catch {
          // 저장 실패는 무시
        }
      }
    },
    onError: (err: Error) => {
      if (!mountedRef.current) return;
      toast.error(err.message || "M2 전달에 실패했습니다.");
    },
  });

  return (
    <div className="space-y-6">
      <PageHeader
        title="합성 데이터 생성 (M1)"
        description="합성 테스트 데이터를 생성하고 관리합니다."
      />
        {/* 탭 버튼 — 옛 탭이 숨겨진 상태에선 회차 하나뿐이라 탭 줄도 안 보인다 */}
        {LEGACY_TABS && (
        <div className="flex border-b">
          {LEGACY_TABS && (
            <>
          <button
            className={`px-4 py-2 text-sm font-medium ${
              activeTab === "generation"
                ? "border-b-2 border-blue-600 text-blue-600"
                : "text-gray-500 hover:text-gray-700"
            }`}
            onClick={() => setActiveTab("generation")}
          >
            데이터 생성
          </button>
          <button
            className={`px-4 py-2 text-sm font-medium ${
              activeTab === "performance"
                ? "border-b-2 border-blue-600 text-blue-600"
                : "text-gray-500 hover:text-gray-700"
            }`}
            onClick={() => setActiveTab("performance")}
          >
            성능 평가
          </button>
            </>
          )}
          <button
            className={`px-4 py-2 text-sm font-medium ${
              activeTab === "rounds"
                ? "border-b-2 border-blue-600 text-blue-600"
                : "text-gray-500 hover:text-gray-700"
            }`}
            onClick={() => setActiveTab("rounds")}
          >
            시나리오 회차
          </button>
        </div>
        )}

      {/* 시나리오 회차 탭은 실험이 아니라 템플릿에 붙는다 — 실험 관리 카드는 나머지 두 탭에서만, 탭 아래에 */}
      {activeTab !== "rounds" && <ExperimentSelector />}
      {activeTab === "rounds" ? (
        <>
          <TemplateManager />
          <AgentProfilePanel />
          <RoundPanel />
        </>
      ) : selectedExperimentId ? (
        <>
          <TemplateManager />
          <SeedDataUploader />

          {/* 탭 콘텐츠 */}
          {activeTab === "generation" ? (
            <>
              {suites && suites.length > 0 && (
                <section className="space-y-2 rounded-lg border border-gray-200 p-4">
                  <h2 className="text-lg font-semibold">이전 TestSuite</h2>
                  <div className="flex items-center gap-2">
                    <select
                      aria-label="이전 TestSuite 선택"
                      className="w-full rounded border px-3 py-2 text-sm"
                      value={selectedPreviousSuiteId ?? ""}
                      onChange={(e) => {
                        if (e.target.value) void loadPreviousSuite(e.target.value);
                      }}
                      disabled={isLoadingPrevious}
                    >
                      <option value="">TestSuite를 선택하세요</option>
                      {suites.map((s) => (
                        <option key={s.id} value={s.id}>
                          {s.name} — {s.total_cases}건 ({new Date(s.created_at).toLocaleString()})
                        </option>
                      ))}
                    </select>
                    {isLoadingPrevious && (
                      <span className="text-sm text-blue-600">불러오는 중...</span>
                    )}
                  </div>
                </section>
              )}
              <GenerationForm />
              <TestCasesTable />
              {SHOW_BENCHMARK_UI && <BenchmarkPanel />}
              <div className="flex justify-start border-t pt-4">
                <Button
                  onClick={() => transferMutation.mutate()}
                  disabled={
                    !selectedExperimentId ||
                    testCases.length === 0 ||
                    transferMutation.isPending
                  }
                >
                  {transferMutation.isPending ? (
                    <>
                      <LoadingSpinner size="sm" />
                      <span className="ml-2">M2로 전달 중...</span>
                    </>
                  ) : (
                    "M2로 전달"
                  )}
                </Button>
              </div>
            </>
          ) : (
            <PerfEvaluationTab />
          )}
        </>
      ) : (
        <div className="rounded-lg border border-gray-200 bg-gray-50 p-8 text-center text-sm text-gray-500">
          실험을 선택하면 템플릿 관리 영역이 표시됩니다.
        </div>
      )}
    </div>
  );
}
