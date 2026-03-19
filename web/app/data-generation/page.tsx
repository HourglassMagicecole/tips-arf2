"use client";

import { useRef, useEffect } from "react";
import { useMutation } from "@tanstack/react-query";
import PageHeader from "@/components/layout/PageHeader";
import { ExperimentSelector } from "@/components/m1/ExperimentSelector";
import { TemplateManager } from "@/components/m1/TemplateManager";
import { SeedDataUploader } from "@/components/m1/SeedDataUploader";
import { GenerationForm } from "@/components/m1/GenerationForm";
import { TestCasesTable } from "@/components/m1/TestCasesTable";
import { BenchmarkPanel } from "@/components/m1/BenchmarkPanel";
import { useM1Store } from "@/lib/store/m1Store";
import { useToast } from "@/lib/hooks/useToast";
import { transferTestcases } from "@/lib/api/transfer";
import { LoadingSpinner } from "@/components/common/LoadingSpinner";
import { Button } from "@/components/ui/button";

export default function DataGenerationPage() {
  const mountedRef = useRef(true);
  const toast = useToast();

  const selectedExperimentId = useM1Store((s) => s.selectedExperimentId);
  const testCases = useM1Store((s) => s.testCases);
  const suiteName = useM1Store((s) => s.suiteName);
  const generationSystemPrompt = useM1Store((s) => s.generationSystemPrompt);
  const sourceDocumentPath = useM1Store((s) => s.sourceDocumentPath);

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
    onSuccess: (result) => {
      if (!mountedRef.current) return;
      toast.success(`M2로 전달되었습니다 (${result.total_passed}건)`);
    },
    onError: (err: Error) => {
      if (!mountedRef.current) return;
      toast.error(err.message || "M2 전달에 실패했습니다.");
    },
  });

  return (
    <div className="space-y-6">
      <PageHeader
        title="데이터 생성 (M1)"
        description="합성 테스트 데이터를 생성하고 관리합니다."
      />
      <ExperimentSelector />
      {selectedExperimentId ? (
        <>
          <TemplateManager />
          <SeedDataUploader />
          <GenerationForm />
          <TestCasesTable />
          <BenchmarkPanel />
          <Button
            onClick={() => transferMutation.mutate()}
            disabled={
              !selectedExperimentId ||
              testCases.length === 0 ||
              transferMutation.isPending
            }
            className="w-full"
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
        </>
      ) : (
        <div className="rounded-lg border border-gray-200 bg-gray-50 p-8 text-center text-sm text-gray-500">
          실험을 선택하면 템플릿 관리 영역이 표시됩니다.
        </div>
      )}
    </div>
  );
}
