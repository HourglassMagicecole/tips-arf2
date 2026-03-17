"use client";

import { cn } from "@/lib/utils";

interface StatusBadgeProps {
  status: string;
  size?: "sm" | "md";
  className?: string;
}

const STATUS_GROUP: Record<string, string> = {
  running: "running",
  STARTED: "running",
  PROGRESS: "running",
  success: "success",
  SUCCESS: "success",
  completed: "success",
  failed: "failed",
  FAILURE: "failed",
  pending: "pending",
  PENDING: "pending",
  warning: "warning",
  REVOKED: "warning",
};

const STATUS_LABEL: Record<string, string> = {
  running: "실행 중",
  success: "성공",
  failed: "실패",
  pending: "대기 중",
  warning: "경고",
};

const STATUS_COLOR: Record<string, string> = {
  running: "bg-blue-100 text-blue-800",
  success: "bg-green-100 text-green-800",
  failed: "bg-red-100 text-red-800",
  pending: "bg-gray-100 text-gray-800",
  warning: "bg-yellow-100 text-yellow-800",
};

export function StatusBadge({ status, size = "md", className }: StatusBadgeProps) {
  const group = STATUS_GROUP[status] ?? null;
  const label = group ? STATUS_LABEL[group] : status;
  const colorClass = group ? STATUS_COLOR[group] : "bg-gray-100 text-gray-800";
  const isRunning = group === "running";

  return (
    <span
      className={cn(
        "inline-flex items-center rounded-full font-medium",
        size === "sm" ? "px-2 py-0.5 text-xs" : "px-2.5 py-0.5 text-sm",
        colorClass,
        isRunning && "animate-pulse",
        className
      )}
    >
      {label}
    </span>
  );
}
