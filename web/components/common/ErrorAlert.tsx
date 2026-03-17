"use client";

import { cn } from "@/lib/utils";
import { AlertCircle, X } from "lucide-react";
import { Button } from "@/components/ui/button";

interface ErrorAlertProps {
  message: string;
  title?: string;
  details?: string;
  onRetry?: () => void;
  onDismiss?: () => void;
  className?: string;
}

export function ErrorAlert({
  message,
  title,
  details,
  onRetry,
  onDismiss,
  className,
}: ErrorAlertProps) {
  return (
    <div
      className={cn(
        "relative rounded-lg border border-red-200 bg-red-50 p-4",
        className
      )}
      role="alert"
    >
      <div className="flex items-start gap-3">
        <AlertCircle className="mt-0.5 h-5 w-5 shrink-0 text-red-600" />
        <div className="flex-1">
          {title && (
            <h5 className="mb-1 font-medium text-red-800">{title}</h5>
          )}
          <p className="text-sm text-red-700">{message}</p>
          {details && (
            <details className="mt-2">
              <summary className="cursor-pointer text-sm font-medium text-red-600">
                상세 보기
              </summary>
              <pre className="mt-1 whitespace-pre-wrap text-xs text-red-600">
                {details}
              </pre>
            </details>
          )}
          {onRetry && (
            <Button
              variant="outline"
              size="sm"
              onClick={onRetry}
              className="mt-2"
            >
              재시도
            </Button>
          )}
        </div>
        {onDismiss && (
          <button
            onClick={onDismiss}
            className="shrink-0 text-red-500 hover:text-red-700"
            aria-label="닫기"
          >
            <X className="h-4 w-4" />
          </button>
        )}
      </div>
    </div>
  );
}
