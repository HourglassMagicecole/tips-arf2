"use client";

import { Fragment, useState } from "react";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { listEvaluationRuns, deleteEvaluationRun } from "@/lib/api/m2";
import { ConfirmDialog } from "@/components/common/ConfirmDialog";
import { EmptyState } from "@/components/common/EmptyState";
import { StatusBadge } from "@/components/common/StatusBadge";
import { OptimizationRunList } from "@/components/experiments/OptimizationRunList";
import { useToast } from "@/lib/hooks/useToast";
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
import type { EvaluationRun } from "@/lib/types/m2";

function formatDate(dateStr: string): string {
  const d = new Date(dateStr);
  const year = d.getUTCFullYear();
  const month = String(d.getUTCMonth() + 1).padStart(2, "0");
  const day = String(d.getUTCDate()).padStart(2, "0");
  const hours = String(d.getUTCHours()).padStart(2, "0");
  const minutes = String(d.getUTCMinutes()).padStart(2, "0");
  return `${year}-${month}-${day} ${hours}:${minutes}`;
}

interface EvaluationRunListProps {
  experimentId: string;
  suiteId: string;
}

export function EvaluationRunList({ experimentId, suiteId }: EvaluationRunListProps) {
  const queryClient = useQueryClient();
  const toast = useToast();
  const [deleteTarget, setDeleteTarget] = useState<EvaluationRun | null>(null);
  const [expandedRunId, setExpandedRunId] = useState<string | null>(null);

  const { data: allRuns, isLoading } = useQuery({
    queryKey: ["evaluation-runs", experimentId],
    queryFn: () => listEvaluationRuns(experimentId),
    enabled: !!experimentId,
  });

  const runs = allRuns?.filter((r) => r.suite_id === suiteId) ?? [];

  const deleteMutation = useMutation({
    mutationFn: (id: string) => deleteEvaluationRun(id),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["evaluation-runs", experimentId] });
      toast.success("평가 기록이 삭제되었습니다");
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

  if (runs.length === 0) {
    return <EmptyState title="이 TestSuite에 대한 평가 기록이 없습니다" />;
  }

  const toggleExpand = (runId: string) => {
    setExpandedRunId(expandedRunId === runId ? null : runId);
  };

  return (
    <section>
      <Table>
        <TableHeader>
          <TableRow>
            <TableHead className="w-8"></TableHead>
            <TableHead>종류</TableHead>
            <TableHead>상태</TableHead>
            <TableHead>총 케이스</TableHead>
            <TableHead>통과 케이스</TableHead>
            <TableHead>생성일</TableHead>
            <TableHead>액션</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          {runs.map((run) => {
            const isAutoEval = run.aggregate_metrics != null;
            const isExpanded = expandedRunId === run.id;

            return (
              <Fragment key={run.id}>
                <TableRow
                  className={isAutoEval ? "cursor-pointer" : ""}
                  onClick={() => isAutoEval && toggleExpand(run.id)}
                >
                  <TableCell className="w-8">
                    {isAutoEval ? (
                      isExpanded ? <ChevronDown className="h-4 w-4" /> : <ChevronRight className="h-4 w-4" />
                    ) : null}
                  </TableCell>
                  <TableCell>
                    {isAutoEval ? (
                      <span className="inline-block rounded-full bg-blue-100 px-2 py-0.5 text-xs font-medium text-blue-700">자동 평가</span>
                    ) : (
                      <span className="inline-block rounded-full bg-red-100 px-2 py-0.5 text-xs font-medium text-red-700">보안 테스트</span>
                    )}
                  </TableCell>
                  <TableCell>
                    <span className="sr-only">{run.id}</span>
                    <StatusBadge status={run.status} />
                    {run.status === "completed" && (
                      <span className="sr-only">completed</span>
                    )}
                  </TableCell>
                  <TableCell>{run.total_cases ?? 0}</TableCell>
                  <TableCell>{run.passed_cases ?? 0}</TableCell>
                  <TableCell>{formatDate(run.created_at)}</TableCell>
                  <TableCell>
                    <Button
                      variant="ghost"
                      size="sm"
                      onClick={(e) => {
                        e.stopPropagation();
                        setDeleteTarget(run);
                      }}
                      aria-label="삭제"
                    >
                      <Trash2 className="h-4 w-4 text-red-500" />
                    </Button>
                  </TableCell>
                </TableRow>
                {isAutoEval && isExpanded && (
                  <TableRow>
                    <TableCell colSpan={7} className="p-0">
                      <div className="ml-10 border-l-2 border-purple-200 pl-4 py-2">
                        <h4 className="text-xs font-semibold mb-1 text-muted-foreground">M3 최적화</h4>
                        <OptimizationRunList
                          experimentId={experimentId}
                          evaluationRunId={run.id}
                        />
                      </div>
                    </TableCell>
                  </TableRow>
                )}
              </Fragment>
            );
          })}
        </TableBody>
      </Table>

      <ConfirmDialog
        open={!!deleteTarget}
        title="평가 기록 삭제"
        description="이 평가 실행 기록을 삭제합니다. DB 기록만 삭제됩니다. S3 파일은 유지됩니다. 이 작업은 되돌릴 수 없습니다."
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
