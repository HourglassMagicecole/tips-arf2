"use client";

import { create } from "zustand";

interface DashboardStore {
  currentRunId: string | null;
  setCurrentRunId: (id: string) => void;
  clearCurrentRunId: () => void;
}

export const useDashboardStore = create<DashboardStore>((set) => ({
  currentRunId: null,
  setCurrentRunId: (id: string) => set({ currentRunId: id }),
  clearCurrentRunId: () => set({ currentRunId: null }),
}));
