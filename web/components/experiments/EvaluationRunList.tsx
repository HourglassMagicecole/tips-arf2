"use client";

import { useState } from "react";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { listEvaluationRuns, deleteEvaluationRun } from "@/lib/api/m2";
import { ConfirmDialog } from "@/components/common/ConfirmDialog";
import { EmptyState } from "@/components/common/EmptyState";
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

  const { data: allRuns, isLoading } = useQuery({
    queryKey: ["evaluation-runs", experimentId],
    queryFn: () => listEvaluationRuns(experimentId),
    enabled: !!experimentId,
  });

  // 클라이언트 필터링: suite_id 기준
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

  return (
    <section>
      <Table>
        <TableHeader>
          <TableRow>
            <TableHead>상태</TableHead>
            <TableHead>Agent 엔드포인트</TableHead>
            <TableHead>총 케이스</TableHead>
            <TableHead>통과 케이스</TableHead>
            <TableHead>생성일</TableHead>
            <TableHead>액션</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          {runs.map((run) => (
            <TableRow key={run.id}>
              <TableCell>
                <span className="sr-only">{run.id}</span>
                <StatusBadge status={run.status} />
                {run.status === "completed" && (
                  <span className="sr-only">completed</span>
                )}
              </TableCell>
              <TableCell title={run.agent_endpoint ?? ""}>
                {run.agent_endpoint
                  ? (() => {
                      try {
                        return new URL(run.agent_endpoint).host;
                      } catch {
                        return run.agent_endpoint;
                      }
                    })()
                  : "-"}
              </TableCell>
              <TableCell>{run.total_cases ?? 0}</TableCell>
              <TableCell>{run.passed_cases ?? 0}</TableCell>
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
