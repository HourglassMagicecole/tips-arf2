"use client";

import { Fragment, useState } from "react";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { listExperimentSuites } from "@/lib/api/m3";
import { deleteSuite } from "@/lib/api/m2";
import { ConfirmDialog } from "@/components/common/ConfirmDialog";
import { EmptyState } from "@/components/common/EmptyState";
import { EvaluationRunList } from "@/components/experiments/EvaluationRunList";
import { useToast } from "@/lib/hooks/useToast";
import { useM2Store } from "@/lib/store/m2Store";
import { useM3Store } from "@/lib/store/m3Store";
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
import type { ExperimentSuite } from "@/lib/types/m3";

function formatDate(dateStr: string): string {
  const d = new Date(dateStr);
  const year = d.getUTCFullYear();
  const month = String(d.getUTCMonth() + 1).padStart(2, "0");
  const day = String(d.getUTCDate()).padStart(2, "0");
  const hours = String(d.getUTCHours()).padStart(2, "0");
  const minutes = String(d.getUTCMinutes()).padStart(2, "0");
  return `${year}-${month}-${day} ${hours}:${minutes}`;
}

interface TestSuiteListProps {
  experimentId: string;
  selectedSuiteId: string | null;
  onSelect: (id: string) => void;
  onDeleted: (id: string) => void;
}

export function TestSuiteList({
  experimentId,
  selectedSuiteId,
  onSelect,
  onDeleted,
}: TestSuiteListProps) {
  const queryClient = useQueryClient();
  const toast = useToast();
  const [deleteTarget, setDeleteTarget] = useState<ExperimentSuite | null>(null);

  const { data: suites, isLoading } = useQuery({
    queryKey: ["experiment-suites", experimentId],
    queryFn: () => listExperimentSuites(experimentId),
    enabled: !!experimentId,
  });

  const m2SuiteId = useM2Store((s) => s.selectedSuiteId);
  const resetM2ForSuiteChange = useM2Store((s) => s.resetForSuiteChange);
  const m3SuiteId = useM3Store((s) => s.selectedSuiteId);
  const resetM3 = useM3Store((s) => s.resetAll);

  const deleteMutation = useMutation({
    mutationFn: (id: string) => deleteSuite(id),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["experiment-suites", experimentId] });
      toast.success("TestSuite가 삭제되었습니다");
      if (deleteTarget) {
        const deletedId = deleteTarget.id;
        if (m2SuiteId === deletedId) { resetM2ForSuiteChange(); }
        if (m3SuiteId === deletedId) { resetM3(); }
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

  if (!suites || suites.length === 0) {
    return <EmptyState title="이 실험에 TestSuite가 없습니다" />;
  }

  return (
    <section>
      <Table>
        <TableHeader>
          <TableRow>
            <TableHead className="w-8"></TableHead>
            <TableHead>이름</TableHead>
            <TableHead>테스트케이스 수</TableHead>
            <TableHead>생성일</TableHead>
            <TableHead>액션</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          {suites.map((suite) => (
            <Fragment key={suite.id}>
              <TableRow
                key={suite.id}
                className={`cursor-pointer ${selectedSuiteId === suite.id ? "bg-blue-50" : ""}`}
                onClick={() => onSelect(suite.id)}
              >
                <TableCell className="w-8">
                  {selectedSuiteId === suite.id ? (
                    <ChevronDown className="h-4 w-4" />
                  ) : (
                    <ChevronRight className="h-4 w-4" />
                  )}
                </TableCell>
                <TableCell>{suite.name}</TableCell>
                <TableCell>{suite.total_cases}</TableCell>
                <TableCell>{formatDate(suite.created_at)}</TableCell>
                <TableCell>
                  <Button
                    variant="ghost"
                    size="sm"
                    onClick={(e) => {
                      e.stopPropagation();
                      setDeleteTarget(suite);
                    }}
                    aria-label="삭제"
                  >
                    <Trash2 className="h-4 w-4 text-red-500" />
                  </Button>
                </TableCell>
              </TableRow>
              {selectedSuiteId === suite.id && (
                <TableRow key={`${suite.id}-evals`}>
                  <TableCell colSpan={5} className="p-0">
                    <div className="ml-8 border-l-2 border-green-200 pl-4 py-2">
                      <section>
                        <h3 className="text-sm font-semibold mb-2 text-muted-foreground">M2 평가</h3>
                        <EvaluationRunList
                          experimentId={experimentId}
                          suiteId={suite.id}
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
        title="TestSuite 삭제"
        description="이 TestSuite와 관련된 모든 평가 기록이 함께 삭제됩니다. DB 기록만 삭제됩니다. S3 파일은 유지됩니다. 이 작업은 되돌릴 수 없습니다."
        variant="danger"
        loading={deleteMutation.isPending}
        onConfirm={() => {
          if (deleteTarget) {
            deleteMutation.mutate(deleteTarget.id);
          }
        }}
        onCancel={() => setDeleteTarget(null)}
      />

    </section>
  );
}
