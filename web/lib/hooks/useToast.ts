"use client";

import { create } from "zustand";

/** 토스트에 표시할 액션 버튼 (예: 실행취소) */
export interface ToastAction {
  label: string;
  onClick: () => void;
}

interface Toast {
  id: string;
  type: "success" | "error" | "info";
  message: string;
  duration: number;
  action?: ToastAction;
}

interface ToastOptions {
  duration?: number;
  action?: ToastAction;
}

interface ToastStore {
  toasts: Toast[];
  addToast: (toast: Toast) => void;
  removeToast: (id: string) => void;
}

export const useToastStore = create<ToastStore>((set) => ({
  toasts: [],
  addToast: (toast) =>
    set((state) => ({ toasts: [...state.toasts, toast] })),
  removeToast: (id) =>
    set((state) => ({ toasts: state.toasts.filter((t) => t.id !== id) })),
}));

let counter = 0;

function createId(): string {
  counter += 1;
  return `toast-${Date.now()}-${counter}`;
}

// 타이머 ID를 저장하는 Map — removeToast 시 clearTimeout으로 정리
const timerMap = new Map<string, ReturnType<typeof setTimeout>>();

interface UseToastReturn {
  success: (message: string, options?: ToastOptions) => void;
  error: (message: string, options?: ToastOptions) => void;
  info: (message: string, options?: ToastOptions) => void;
  dismiss: (id: string) => void;
}

export function useToast(): UseToastReturn {
  const { addToast, removeToast } = useToastStore();

  const clearTimer = (id: string) => {
    const timerId = timerMap.get(id);
    if (timerId !== undefined) {
      clearTimeout(timerId);
      timerMap.delete(id);
    }
  };

  const safeRemoveToast = (id: string) => {
    clearTimer(id);
    // 이미 제거된 토스트에 대한 불필요한 호출 방지
    const { toasts } = useToastStore.getState();
    if (toasts.some((t) => t.id === id)) {
      removeToast(id);
    }
  };

  const show = (
    type: "success" | "error" | "info",
    message: string,
    options?: ToastOptions
  ) => {
    const id = createId();
    const duration = options?.duration ?? 3000;
    addToast({ id, type, message, duration, action: options?.action });

    if (typeof window !== "undefined") {
      const timerId = setTimeout(() => {
        timerMap.delete(id);
        removeToast(id);
      }, duration);
      timerMap.set(id, timerId);
    }
  };

  return {
    success: (message: string, options?: ToastOptions) =>
      show("success", message, options),
    error: (message: string, options?: ToastOptions) =>
      show("error", message, options),
    info: (message: string, options?: ToastOptions) =>
      show("info", message, options),
    dismiss: (id: string) => safeRemoveToast(id),
  };
}
