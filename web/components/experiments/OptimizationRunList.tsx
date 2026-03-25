"use client";

import { useState } from "react";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { listOptimizationRuns, deleteOptimizationRun } from "@/lib/api/m3";
import { ConfirmDialog } from "@/components/common/ConfirmDialog";
import { StatusBadge } from "@/components/common/StatusBadge";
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
import { Trash2 } from "lucide-react";
import type { OptimizationRun } from "@/lib/types/m3";

function formatDate(dateStr: string): string {
  const d = new Date(dateStr);
  const year = d.getUTCFullYear();
  const month = String(d.getUTCMonth() + 1).padStart(2, "0");
  const day = String(d.getUTCDate()).padStart(2, "0");
  const hours = String(d.getUTCHours()).padStart(2, "0");
  const minutes = String(d.getUTCMinutes()).padStart(2, "0");
  return `${year}-${month}-${day} ${hours}:${minutes}`;
}

interface OptimizationRunListProps {
  experimentId: string;
  evaluationRunId: string;
}

export function OptimizationRunList({ experimentId, evaluationRunId }: OptimizationRunListProps) {
  const queryClient = useQueryClient();
  const toast = useToast();
  const [deleteTarget, setDeleteTarget] = useState<OptimizationRun | null>(null);

  const { data: allRuns, isLoading } = useQuery({
    queryKey: ["optimization-runs", experimentId],
    queryFn: () => listOptimizationRuns(experimentId),
    enabled: !!experimentId,
  });

  const runs = allRuns?.filter((r) => r.evaluation_run_id === evaluationRunId) ?? [];

  const deleteMutation = useMutation({
    mutationFn: (id: string) => deleteOptimizationRun(id),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["optimization-runs", experimentId] });
      toast.success("최적화 기록이 삭제되었습니다");
      setDeleteTarget(null);
    },
    onError: (error) => {
      toast.error(`삭제 실패: ${error instanceof Error ? error.message : "알 수 없는 오류"}`);
      setDeleteTarget(null);
    },
  });

  if (isLoading) {
    return (
      <div className="animate-pulse space-y-2">
        {[1, 2].map((i) => (
          <div key={i} className="h-8 bg-gray-200 rounded" />
        ))}
      </div>
    );
  }

  if (runs.length === 0) {
    return <p className="text-xs text-gray-400">최적화 기록 없음</p>;
  }

  return (
    <>
      <Table>
        <TableHeader>
          <TableRow>
            <TableHead>상태</TableHead>
            <TableHead>Trial 수</TableHead>
            <TableHead>개선율</TableHead>
            <TableHead>생성일</TableHead>
            <TableHead>액션</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          {runs.map((run) => (
            <TableRow key={run.id}>
              <TableCell>
                <StatusBadge status={run.status} />
              </TableCell>
              <TableCell>{run.total_trials ?? 0}</TableCell>
              <TableCell>
                {run.improvement_rate != null
                  ? `${run.improvement_rate.toFixed(1)}%`
                  : "-"}
              </TableCell>
              <TableCell>{formatDate(run.created_at)}</TableCell>
              <TableCell>
                <Button
                  variant="ghost"
                  size="sm"
                  onClick={() => setDeleteTarget(run)}
                  aria-label="삭제"
                >
                  <Trash2 className="h-4 w-4 text-red-500" />
                </Button>
              </TableCell>
            </TableRow>
          ))}
        </TableBody>
      </Table>

      <ConfirmDialog
        open={!!deleteTarget}
        title="최적화 기록 삭제"
        description="이 최적화 실행 기록을 삭제합니다. DB 기록만 삭제됩니다. S3 파일은 유지됩니다. 이 작업은 되돌릴 수 없습니다."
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
