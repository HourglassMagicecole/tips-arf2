"use client";

import PageHeader from "@/components/layout/PageHeader";
import { ExperimentSelector } from "@/components/m1/ExperimentSelector";
import { TemplateManager } from "@/components/m1/TemplateManager";
import { useM1Store } from "@/lib/store/m1Store";

export default function DataGenerationPage() {
  const selectedExperimentId = useM1Store((s) => s.selectedExperimentId);

  return (
    <div className="space-y-6">
      <PageHeader
        title="데이터 생성 (M1)"
        description="합성 테스트 데이터를 생성하고 관리합니다."
      />
      <ExperimentSelector />
      {selectedExperimentId ? (
        <TemplateManager />
      ) : (
        <div className="rounded-lg border border-gray-200 bg-gray-50 p-8 text-center text-sm text-gray-500">
          실험을 선택하면 템플릿 관리 영역이 표시됩니다.
        </div>
      )}
    </div>
  );
}
