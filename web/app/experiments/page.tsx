"use client";

import { useState } from "react";
import PageHeader from "@/components/layout/PageHeader";
import { ExperimentList } from "@/components/experiments/ExperimentList";
import { ToastProvider } from "@/components/common/ToastProvider";

export default function ExperimentsPage() {
  const [selectedExperimentId, setSelectedExperimentId] = useState<string | null>(null);
  const [selectedSuiteId, setSelectedSuiteId] = useState<string | null>(null);

  const handleExperimentSelect = (id: string) => {
    if (selectedExperimentId === id) {
      // 같은 실험 클릭 시 토글(접기)
      setSelectedExperimentId(null);
      setSelectedSuiteId(null);
    } else {
      setSelectedExperimentId(id);
      setSelectedSuiteId(null);
    }
  };

  const handleExperimentDeleted = (id: string) => {
    if (selectedExperimentId === id) {
      setSelectedExperimentId(null);
      setSelectedSuiteId(null);
    }
  };

  const handleSuiteSelect = (id: string) => {
    if (selectedSuiteId === id) {
      setSelectedSuiteId(null);
    } else {
      setSelectedSuiteId(id);
    }
  };

  const handleSuiteDeleted = (id: string) => {
    if (selectedSuiteId === id) {
      setSelectedSuiteId(null);
    }
  };

  return (
    <div>
      <PageHeader
        title="실험 관리"
        description="실험과 테스트 스위트를 조회하고 관리합니다."
      />
      <div className="mt-6">
        <section>
          <h2 className="text-lg font-semibold mb-3">실험</h2>
          <ExperimentList
            selectedId={selectedExperimentId}
            onSelect={handleExperimentSelect}
            onDeleted={handleExperimentDeleted}
            selectedSuiteId={selectedSuiteId}
            onSuiteSelect={handleSuiteSelect}
            onSuiteDeleted={handleSuiteDeleted}
          />
        </section>
      </div>
      <ToastProvider />
    </div>
  );
}
