"use client";

import { cn } from "@/lib/utils";

interface ProgressBarProps {
  value: number;
  label?: string;
  showLabel?: boolean;
  className?: string;
}

export function ProgressBar({
  value,
  label,
  showLabel = true,
  className,
}: ProgressBarProps) {
  const clamped = Math.min(100, Math.max(0, value));
  const isComplete = clamped === 100;

  return (
    <div className={cn("w-full", className)}>
      {label && (
        <div className="mb-1 text-sm font-medium text-gray-700">{label}</div>
      )}
      <div className="flex items-center gap-2">
        <div
          role="progressbar"
          aria-valuenow={clamped}
          aria-valuemin={0}
          aria-valuemax={100}
          className="relative h-2.5 w-full rounded-full bg-gray-200"
        >
          <div
            className={cn(
              "h-full rounded-full transition-all",
              isComplete ? "bg-green-500" : "bg-blue-500"
            )}
            style={{ width: `${clamped}%` }}
          />
        </div>
        {showLabel && (
          <span className="min-w-[3ch] text-sm font-medium text-gray-700">
            {clamped}%
          </span>
        )}
      </div>
    </div>
  );
}
