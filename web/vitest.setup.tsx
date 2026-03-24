import '@testing-library/jest-dom';
import { cleanup } from '@testing-library/react';
import { afterEach, vi } from 'vitest';

// document.createElement 재귀 방지 패치 — noop (제거됨)

// 각 테스트 후 cleanup 보장
afterEach(async () => {
  cleanup();
  // Zustand 스토어 상태 초기화 (테스트 간 상태 오염 방지)
  try {
    const { useDashboardStore } = await import('@/lib/store/dashboardStore');
    useDashboardStore.getState().clearCurrentRunId();
  } catch {
    // 스토어가 아직 없으면 무시
  }
  // m1Store 상태 초기화 (테스트 간 상태 오염 방지)
  try {
    const { useM1Store } = await import('@/lib/store/m1Store');
    useM1Store.getState().clearSelectedExperimentId();
  } catch {
    // 스토어가 아직 없으면 무시
  }
  // m3Store 상태 초기화 (테스트 간 상태 오염 방지)
  try {
    const { useM3Store } = await import('@/lib/store/m3Store');
    useM3Store.getState().resetAll();
  } catch {
    // 스토어가 아직 없으면 무시
  }
  // scoringStore 상태 초기화 (테스트 간 상태 오염 방지)
  try {
    const { useScoringStore } = await import('@/lib/store/scoringStore');
    useScoringStore.getState().clearAll();
  } catch {
    // 스토어가 아직 없으면 무시
  }
  // useToast 스토어 토스트 클리어 (테스트 간 토스트 오염 방지)
  try {
    const { useToastStore } = await import('@/lib/hooks/useToast');
    const { toasts, removeToast } = useToastStore.getState();
    toasts.forEach((t) => removeToast(t.id));
  } catch {
    // 스토어가 아직 없으면 무시
  }
});

// Mock next/navigation
vi.mock('next/navigation', () => ({
  usePathname: () => '/dashboard',
  useRouter: () => ({
    push: vi.fn(),
    replace: vi.fn(),
    back: vi.fn(),
  }),
  redirect: vi.fn(),
}));

// Mock next/link
vi.mock('next/link', () => ({
  default: ({
    children,
    href,
    ...props
  }: {
    children: React.ReactNode;
    href: string;
    [key: string]: unknown;
  }) => {
    return (
      <a href={href} {...props}>
        {children}
      </a>
    );
  },
}));

// Mock next/font/google
vi.mock('next/font/google', () => ({
  Geist: () => ({ variable: '--font-geist-sans' }),
  Geist_Mono: () => ({ variable: '--font-geist-mono' }),
}));
