"use client";

import { create } from "zustand";

interface M1Store {
  selectedExperimentId: string | null;
  setSelectedExperimentId: (id: string) => void;
  clearSelectedExperimentId: () => void;
}

export const useM1Store = create<M1Store>((set) => ({
  selectedExperimentId: null,
  setSelectedExperimentId: (id: string) => set({ selectedExperimentId: id }),
  clearSelectedExperimentId: () => set({ selectedExperimentId: null }),
}));
