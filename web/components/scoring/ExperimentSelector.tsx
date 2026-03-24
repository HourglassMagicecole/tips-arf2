"use client";

import { useQuery, useMutation } from "@tanstack/react-query";
import { listExperiments, createExperiment } from "@/lib/api/experiments";
import { useScoringStore } from "@/lib/store/scoringStore";
import { Button } from "@/components/ui/button";
import { useToast } from "@/lib/hooks/useToast";

interface ExperimentSelectorProps {
  disabled?: boolean;
}

export function ExperimentSelector({ disabled }: ExperimentSelectorProps) {
  const toast = useToast();
  const selectedExperimentId = useScoringStore((s) => s.selectedExperimentId);
  const setSelectedExperimentId = useScoringStore((s) => s.setSelectedExperimentId);
  const setIsAutoCreatedExperiment = useScoringStore((s) => s.setIsAutoCreatedExperiment);

  const { data: experiments = [], refetch } = useQuery({
    queryKey: ["experiments"],
    queryFn: listExperiments,
  });

  const createMutation = useMutation({
    mutationFn: () => createExperiment(`scoring-${Date.now()}`),
    onSuccess: (exp) => {
      setSelectedExperimentId(exp.id);
      setIsAutoCreatedExperiment(true);
      refetch();
      toast.success("성능 평가 전용 실험이 생성되었습니다");
    },
    onError: () => {
      toast.error("실험 생성 실패");
    },
  });

  const handleChange = (e: React.ChangeEvent<HTMLSelectElement>) => {
    const val = e.target.value;
    setSelectedExperimentId(val || null);
    setIsAutoCreatedExperiment(false);
  };

  return (
    <div className="flex items-center gap-3">
      <label htmlFor="experiment-select" className="text-sm font-medium whitespace-nowrap">
        실험 선택
      </label>
      <select
        id="experiment-select"
        aria-label="실험 선택"
        role="combobox"
        value={selectedExperimentId ?? ""}
        onChange={handleChange}
        disabled={disabled}
        className="border rounded-md px-3 py-2 text-sm flex-1 min-w-[200px]"
      >
        <option value="">-- 실험을 선택하세요 --</option>
        {experiments.map((exp) => (
          <option key={exp.id} value={exp.id}>
            {exp.name}
          </option>
        ))}
      </select>
      <Button
        variant="outline"
        size="sm"
        onClick={() => createMutation.mutate()}
        disabled={disabled || createMutation.isPending}
      >
        성능 평가 전용 실험 생성
      </Button>
    </div>
  );
}
