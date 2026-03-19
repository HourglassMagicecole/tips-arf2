"use client";

import { useState, useRef, useEffect } from "react";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { listExperiments, createExperiment } from "@/lib/api/experiments";
import { useM1Store } from "@/lib/store/m1Store";
import { useToast } from "@/lib/hooks/useToast";
import { ErrorAlert } from "@/components/common/ErrorAlert";
import { LoadingSpinner } from "@/components/common/LoadingSpinner";
import { EmptyState } from "@/components/common/EmptyState";
import {
  Card,
  CardHeader,
  CardTitle,
  CardContent,
} from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Button } from "@/components/ui/button";

type ExperimentSelectorProps = {
  allowCreate?: boolean;
  title?: string;
};

export function ExperimentSelector({
  allowCreate = true,
  title = "실험 관리",
}: ExperimentSelectorProps) {
  const [newExperimentName, setNewExperimentName] = useState("");
  const setSelectedExperimentId = useM1Store((s) => s.setSelectedExperimentId);
  const clearSelectedExperimentId = useM1Store((s) => s.clearSelectedExperimentId);
  const selectedExperimentId = useM1Store((s) => s.selectedExperimentId);
  const toast = useToast();
  const queryClient = useQueryClient();
  const mountedRef = useRef(true);

  useEffect(() => {
    mountedRef.current = true;
    return () => {
      mountedRef.current = false;
    };
  }, []);

  const {
    data: experiments,
    isLoading,
    error,
    refetch,
  } = useQuery({
    queryKey: ["experiments"],
    queryFn: listExperiments,
  });

  const createMutation = useMutation({
    mutationFn: (name: string) => createExperiment(name),
    onSuccess: (newExperiment) => {
      if (!mountedRef.current) return;
      queryClient.invalidateQueries({ queryKey: ["experiments"] });
      setSelectedExperimentId(newExperiment.id);
      toast.success("실험이 생성되었습니다.");
      setNewExperimentName("");
    },
    onError: (err: Error) => {
      if (!mountedRef.current) return;
      toast.error(err.message || "실험 생성에 실패했습니다.");
    },
  });

  const handleCreate = () => {
    if (!newExperimentName.trim()) return;
    createMutation.mutate(newExperimentName.trim());
  };

  const handleSelect = (e: React.ChangeEvent<HTMLSelectElement>) => {
    const id = e.target.value;
    if (id) {
      setSelectedExperimentId(id);
    } else {
      clearSelectedExperimentId();
    }
  };

  return (
    <Card>
      <CardHeader>
        <CardTitle>{title}</CardTitle>
      </CardHeader>
      <CardContent className="space-y-4">
        {allowCreate ? (
          <div className="flex gap-2">
            <Input
              placeholder="새 실험 이름을 입력하세요"
              value={newExperimentName}
              onChange={(e) => setNewExperimentName(e.target.value)}
            />
            <Button
              onClick={handleCreate}
              disabled={!newExperimentName.trim() || createMutation.isPending}
            >
              {createMutation.isPending ? (
                <>
                  <LoadingSpinner size="sm" />
                  <span className="ml-2">생성 중...</span>
                </>
              ) : selectedExperimentId ? (
                "추가"
              ) : (
                "생성"
              )}
            </Button>
          </div>
        ) : null}

        {/* 실험 선택 */}
        {error ? (
          <ErrorAlert
            message={
              error instanceof Error
                ? error.message
                : "실험 목록을 불러오지 못했습니다."
            }
            onRetry={() => refetch()}
          />
        ) : isLoading ? (
          <div className="flex items-center gap-2">
            <LoadingSpinner size="sm" label="실험 목록 로딩 중..." />
            <select
              role="combobox"
              disabled
              className="w-full rounded-md border border-gray-300 bg-white px-3 py-2 text-sm shadow-sm"
            >
              <option>로딩 중...</option>
            </select>
          </div>
        ) : experiments && experiments.length === 0 ? (
          <EmptyState
            title={
              allowCreate
                ? "아직 실험이 없습니다. 새 실험을 생성하세요"
                : "사용 가능한 실험이 없습니다"
            }
            description={
              allowCreate
                ? undefined
                : "대시보드 또는 실험 관리 페이지에서 실험을 먼저 준비해 주세요."
            }
          />
        ) : (
          <div>
            <label
              htmlFor="experiment-select"
              className="mb-1 block text-sm font-medium text-gray-700"
            >
              실험 선택
            </label>
            <select
              id="experiment-select"
              role="combobox"
              className="w-full rounded-md border border-gray-300 bg-white px-3 py-2 text-sm shadow-sm focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500"
              value={selectedExperimentId ?? ""}
              onChange={handleSelect}
            >
              <option value="">실험을 선택하세요</option>
              {experiments?.map((exp) => (
                <option key={exp.id} value={exp.id}>
                  {exp.name} ({exp.id.substring(0, 8)})
                </option>
              ))}
            </select>
          </div>
        )}
      </CardContent>
    </Card>
  );
}
