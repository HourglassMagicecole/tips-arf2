import { create } from 'zustand';

interface AppState {
  /** 현재 선택된 실험 ID */
  currentExperimentId: string | null;
  setCurrentExperimentId: (id: string | null) => void;
}

export const useAppStore = create<AppState>((set) => ({
  currentExperimentId: null,
  setCurrentExperimentId: (id) => set({ currentExperimentId: id }),
}));

export { useM3Store } from './m3Store';
