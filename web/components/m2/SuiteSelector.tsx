"use client";

import { useQuery } from "@tanstack/react-query";
import { configureTestAgent, listSuites } from "@/lib/api/m2";
import { useM1Store } from "@/lib/store/m1Store";
import { useM2Store } from "@/lib/store/m2Store";
import { useToast } from "@/lib/hooks/useToast";
import { ErrorAlert } from "@/components/common/ErrorAlert";
import { EmptyState } from "@/components/common/EmptyState";
import { LoadingSpinner } from "@/components/common/LoadingSpinner";

export function SuiteSelector() {
  const selectedExperimentId = useM1Store((s) => s.selectedExperimentId);
  const selectedSuiteId = useM2Store((s) => s.selectedSuiteId);
  const setSelectedSuiteId = useM2Store((s) => s.setSelectedSuiteId);
  const resetForSuiteChange = useM2Store((s) => s.resetForSuiteChange);
  const toast = useToast();

  const {
    data: allSuites,
    isLoading,
    error,
    refetch,
  } = useQuery({
    queryKey: ["m2", "suites", selectedExperimentId],
    queryFn: listSuites,
    enabled: !!selectedExperimentId,
  });

  const suites = allSuites?.filter(
    (s) => s.experiment_id === selectedExperimentId,
  );

  const onSelectSuite = (suiteId: string) => {
    if (suiteId !== selectedSuiteId) {
      resetForSuiteChange();
    }
    setSelectedSuiteId(suiteId || null);

    const selectedSuite = suites?.find((suite) => suite.id === suiteId);
    if (!selectedSuite) return;

    const configurePayload: Parameters<typeof configureTestAgent>[0] = {};
    if (selectedSuite.system_prompt) {
      configurePayload.system_prompt = selectedSuite.system_prompt;
    }
    if (selectedSuite.source_document_path) {
      configurePayload.s3_document_paths = [selectedSuite.source_document_path];
    }

    if (Object.keys(configurePayload).length === 0) return;

    void configureTestAgent(configurePayload).catch(() => {
      toast.info("Agent 설정 적용 실패. 테스트는 계속 진행 가능합니다");
    });
  };

  return (
    <section className="space-y-3 rounded-lg border border-gray-200 p-4">
      <h2 className="text-lg font-semibold">TestSuite 선택</h2>

      {!selectedExperimentId ? (
        <EmptyState title="실험을 먼저 선택하세요." description="실험을 선택하면 TestSuite 목록이 표시됩니다." />
      ) : error ? (
        <ErrorAlert
          title="TestSuite 목록 조회 실패"
          message={error instanceof Error ? error.message : "목록을 불러오지 못했습니다."}
          onRetry={() => refetch()}
        />
      ) : isLoading ? (
        <div className="flex items-center gap-2">
          <LoadingSpinner size="sm" label="TestSuite 로딩 중..." />
          <select disabled className="w-full rounded-md border px-3 py-2 text-sm">
            <option>로딩 중...</option>
          </select>
        </div>
      ) : suites && suites.length > 0 ? (
        <div className="space-y-2">
          <label htmlFor="m2-suite-select" className="text-sm font-medium text-gray-700">
            TestSuite 선택
          </label>
          <select
            id="m2-suite-select"
            className="w-full rounded-md border px-3 py-2 text-sm"
            value={selectedSuiteId ?? ""}
            onChange={(e) => onSelectSuite(e.target.value)}
          >
            <option value="">TestSuite를 선택하세요</option>
            {suites.map((suite) => (
              <option key={suite.id} value={suite.id}>
                {suite.name} ({suite.total_cases}건)
              </option>
            ))}
          </select>
        </div>
      ) : (
        <EmptyState title="TestSuite가 없습니다." description="M1에서 전달되면 목록에 표시됩니다." />
      )}
    </section>
  );
}
