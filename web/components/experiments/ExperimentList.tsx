"use client";

import { Fragment, useState } from "react";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { listExperiments, deleteExperiment } from "@/lib/api/experiments";
import { ConfirmDialog } from "@/components/common/ConfirmDialog";
import { EmptyState } from "@/components/common/EmptyState";
import { TestSuiteList } from "@/components/experiments/TestSuiteList";
import { useToast } from "@/lib/hooks/useToast";
import { useM1Store } from "@/lib/store/m1Store";
import { useM2Store } from "@/lib/store/m2Store";
import { useM3Store } from "@/lib/store/m3Store";
import { useScoringStore } from "@/lib/store/scoringStore";
import {
  Table,
  TableHeader,
  TableBody,
  TableRow,
  TableHead,
  TableCell,
} from "@/components/ui/table";
import { Button } from "@/components/ui/button";
import { Trash2, ChevronDown, ChevronRight } from "lucide-react";
import type { Experiment } from "@/lib/types/experiments";

function formatDate(dateStr: string): string {
  const d = new Date(dateStr);
  const year = d.getUTCFullYear();
  const month = String(d.getUTCMonth() + 1).padStart(2, "0");
  const day = String(d.getUTCDate()).padStart(2, "0");
  const hours = String(d.getUTCHours()).padStart(2, "0");
  const minutes = String(d.getUTCMinutes()).padStart(2, "0");
  return `${year}-${month}-${day} ${hours}:${minutes}`;
}

interface ExperimentListProps {
  selectedId: string | null;
  onSelect: (id: string) => void;
  onDeleted: (id: string) => void;
  selectedSuiteId: string | null;
  onSuiteSelect: (id: string) => void;
  onSuiteDeleted: (id: string) => void;
}

export function ExperimentList({
  selectedId,
  onSelect,
  onDeleted,
  selectedSuiteId,
  onSuiteSelect,
  onSuiteDeleted,
}: ExperimentListProps) {
  const queryClient = useQueryClient();
  const toast = useToast();
  const [deleteTarget, setDeleteTarget] = useState<Experiment | null>(null);

  const { data: experiments, isLoading } = useQuery({
    queryKey: ["experiments"],
    queryFn: listExperiments,
  });

  const clearM1 = useM1Store((s) => s.clearSelectedExperimentId);
  const resetM2 = useM2Store((s) => s.resetAll);
  const resetM3 = useM3Store((s) => s.resetAll);
  const clearScoring = useScoringStore((s) => s.clearAll);
  const m1ExperimentId = useM1Store((s) => s.selectedExperimentId);
  const m3ExperimentId = useM3Store((s) => s.selectedExperimentId);
  const scoringExperimentId = useScoringStore((s) => s.selectedExperimentId);

  const deleteMutation = useMutation({
    mutationFn: (id: string) => deleteExperiment(id),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["experiments"] });
      toast.success("실험이 삭제되었습니다");
      if (deleteTarget) {
        const deletedId = deleteTarget.id;
        if (m1ExperimentId === deletedId) { clearM1(); resetM2(); }
        if (m3ExperimentId === deletedId) { resetM3(); }
        if (scoringExperimentId === deletedId) { clearScoring(); }
        onDeleted(deletedId);
      }
      setDeleteTarget(null);
    },
    onError: (error) => {
      toast.error(`삭제 실패: ${error instanceof Error ? error.message : "알 수 없는 오류"}`);
      setDeleteTarget(null);
    },
  });

  if (isLoading) {
    return (
      <div className="animate-pulse space-y-2" data-testid="skeleton">
        {[1, 2, 3].map((i) => (
          <div key={i} className="h-10 bg-gray-200 rounded" />
        ))}
      </div>
    );
  }

  if (!experiments || experiments.length === 0) {
    return <EmptyState title="생성된 실험이 없습니다" />;
  }

  return (
    <>
      <Table>
        <TableHeader>
          <TableRow>
            <TableHead className="w-8"></TableHead>
            <TableHead>이름</TableHead>
            <TableHead>생성일</TableHead>
            <TableHead>액션</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          {experiments.map((exp) => (
            <Fragment key={exp.id}>
              <TableRow
                className={`cursor-pointer ${selectedId === exp.id ? "bg-blue-50" : ""}`}
                onClick={() => onSelect(exp.id)}
              >
                <TableCell className="w-8">
                  {selectedId === exp.id ? (
                    <ChevronDown className="h-4 w-4" />
                  ) : (
                    <ChevronRight className="h-4 w-4" />
                  )}
                </TableCell>
                <TableCell>{exp.name}</TableCell>
                <TableCell>{formatDate(exp.created_at)}</TableCell>
                <TableCell>
                  <Button
                    variant="ghost"
                    size="sm"
                    onClick={(e) => {
                      e.stopPropagation();
                      setDeleteTarget(exp);
                    }}
                    aria-label="삭제"
                  >
                    <Trash2 className="h-4 w-4 text-red-500" />
                  </Button>
                </TableCell>
              </TableRow>
              {selectedId === exp.id && (
                <TableRow key={`${exp.id}-suites`}>
                  <TableCell colSpan={4} className="p-0">
                    <div className="ml-8 border-l-2 border-blue-200 pl-4 py-2">
                      <section>
                        <h3 className="text-sm font-semibold mb-2 text-muted-foreground">TestSuite</h3>
                        <TestSuiteList
                          experimentId={exp.id}
                          selectedSuiteId={selectedSuiteId}
                          onSelect={onSuiteSelect}
                          onDeleted={onSuiteDeleted}
                        />
                      </section>
                    </div>
                  </TableCell>
                </TableRow>
              )}
            </Fragment>
          ))}
        </TableBody>
      </Table>

      <ConfirmDialog
        open={!!deleteTarget}
        title="실험 삭제"
        description="이 실험의 모든 하위 데이터(TestSuite, 평가 기록, 최적화 기록, 파이프라인 기록)가 함께 삭제됩니다. DB 기록만 삭제됩니다. S3 파일은 유지됩니다. 이 작업은 되돌릴 수 없습니다."
        variant="danger"
        loading={deleteMutation.isPending}
        onConfirm={() => {
          if (deleteTarget) {
            deleteMutation.mutate(deleteTarget.id);
          }
        }}
        onCancel={() => setDeleteTarget(null)}
      />

    </>
  );
}
