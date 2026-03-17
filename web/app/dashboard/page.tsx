"use client";

import PageHeader from "@/components/layout/PageHeader";
import { PipelineTriggerCard } from "@/components/dashboard/PipelineTriggerCard";
import { PipelineStatusCard } from "@/components/dashboard/PipelineStatusCard";
import { RecentRunsList } from "@/components/dashboard/RecentRunsList";

export default function DashboardPage() {
  return (
    <div className="space-y-6">
      <PageHeader
        title="파이프라인 대시보드"
        description="M1→M2→M3 파이프라인 실행 및 모니터링"
      />

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <PipelineTriggerCard />
        <PipelineStatusCard />
      </div>

      <RecentRunsList />
    </div>
  );
}
