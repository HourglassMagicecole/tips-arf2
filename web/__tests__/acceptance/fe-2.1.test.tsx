/**
 * FE-2.1: 파이프라인 대시보드 — ATDD 인수 테스트
 *
 * TDD RED PHASE: 모든 테스트는 구현 전이므로 실패해야 정상입니다.
 * 구현 완료 후 하나씩 GREEN으로 전환하세요.
 *
 * 테스트 프레임워크: Vitest + @testing-library/react + jsdom
 * 실행: cd web && npx vitest run __tests__/acceptance/fe-2.1.test.tsx
 */

import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { render, screen, fireEvent, waitFor, act } from '@testing-library/react';
import { renderHook } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import React from 'react';
import fs from 'fs';
import path from 'path';

// ── 헬퍼 ──────────────────────────────────────────────────────
const WEB_ROOT = path.resolve(__dirname, '..', '..');

function fileExists(relativePath: string): boolean {
  return fs.existsSync(path.join(WEB_ROOT, relativePath));
}

/**
 * 컴포넌트/훅 dynamic import 헬퍼.
 * Vite 정적 분석을 회피하기 위해 변수를 통한 import를 사용한다.
 * 파일이 없으면 테스트가 실패(RED)한다.
 */
async function importModule<T = Record<string, unknown>>(modulePath: string): Promise<T> {
  const resolved = modulePath;
  return import(/* @vite-ignore */ resolved) as Promise<T>;
}

/** TanStack Query 래퍼 — 훅/컴포넌트 테스트용 */
function createQueryWrapper() {
  const queryClient = new QueryClient({
    defaultOptions: {
      queries: { retry: false },
    },
  });
  return function Wrapper({ children }: { children: React.ReactNode }) {
    return (
      <QueryClientProvider client={queryClient}>
        {children}
      </QueryClientProvider>
    );
  };
}

/** fetch mock 응답 생성 헬퍼 */
function mockFetchResponse(data: unknown, ok = true, status = 200) {
  return vi.fn().mockResolvedValue({
    ok,
    status,
    json: () => Promise.resolve({ status: 'success', data }),
  });
}

/** fetch mock 에러 응답 생성 헬퍼 */
function mockFetchError(errorCode: string, message: string, status = 500) {
  return vi.fn().mockResolvedValue({
    ok: false,
    status,
    json: () =>
      Promise.resolve({
        status: 'error',
        data: null,
        error: { code: errorCode, message, details: {} },
      }),
  });
}

// ── Mock 데이터 ─────────────────────────────────────────────────

const MOCK_EXPERIMENTS = [
  { id: 'exp-1', name: '실험 A', created_at: '2026-03-01T00:00:00Z', updated_at: '2026-03-01T00:00:00Z' },
  { id: 'exp-2', name: '실험 B', created_at: '2026-03-02T00:00:00Z', updated_at: '2026-03-02T00:00:00Z' },
];

const MOCK_PIPELINE_RUNS = [
  {
    id: 'run-1',
    experiment_id: 'exp-1',
    status: 'completed',
    modules: ['m1', 'm2', 'm3'],
    created_at: '2026-03-10T10:00:00Z',
    completed_at: '2026-03-10T10:30:00Z',
  },
  {
    id: 'run-2',
    experiment_id: 'exp-2',
    status: 'failed',
    modules: ['m1', 'm2', 'm3'],
    created_at: '2026-03-11T14:00:00Z',
    completed_at: null,
  },
  {
    id: 'run-3',
    experiment_id: 'exp-1',
    status: 'running',
    modules: ['m1', 'm2', 'm3'],
    created_at: '2026-03-12T09:00:00Z',
    completed_at: null,
  },
];

const MOCK_PIPELINE_STATUS_RUNNING = {
  run_id: 'run-3',
  status: 'running',
  current_module: 'M2',
  progress: 45,
  errors: null,
};

const MOCK_PIPELINE_STATUS_COMPLETED = {
  run_id: 'run-1',
  status: 'completed',
  current_module: null,
  progress: 100,
  errors: null,
};

const MOCK_PIPELINE_STATUS_FAILED = {
  run_id: 'run-2',
  status: 'failed',
  current_module: 'M2',
  progress: 60,
  errors: [{ module: 'M2', message: '평가 실행 중 오류 발생' }],
};

// ============================================================
// AC-1: PipelineTriggerCard — 파이프라인 트리거
// ============================================================
describe('AC-1: PipelineTriggerCard — 파이프라인 트리거', () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it('PipelineTriggerCard 파일이 존재한다', () => {
    expect(fileExists('components/dashboard/PipelineTriggerCard.tsx')).toBe(true);
  });

  it('실험 목록 드롭다운이 표시된다 (listExperiments API로 로드)', async () => {
    // experiments 목록과 pipeline runs를 모두 mock
    const fetchMock = vi.fn().mockImplementation((url: string) => {
      if (url.includes('/api/v1/experiments')) {
        return Promise.resolve({
          ok: true,
          status: 200,
          json: () => Promise.resolve({ status: 'success', data: { experiments: MOCK_EXPERIMENTS, total: MOCK_EXPERIMENTS.length } }),
        });
      }
      return Promise.resolve({
        ok: true,
        status: 200,
        json: () => Promise.resolve({ status: 'success', data: [] }),
      });
    });
    vi.stubGlobal('fetch', fetchMock);

    const mod = await importModule<{ PipelineTriggerCard: React.FC }>(
      '@/components/dashboard/PipelineTriggerCard'
    );
    const Wrapper = createQueryWrapper();
    render(
      <Wrapper>
        <mod.PipelineTriggerCard />
      </Wrapper>
    );

    await waitFor(() => {
      // 실험 이름이 드롭다운 옵션으로 표시되어야 함
      expect(screen.getByText('실험 A')).toBeDefined();
    });
  });

  it('"파이프라인 실행" 버튼이 표시된다', async () => {
    const fetchMock = mockFetchResponse({ experiments: MOCK_EXPERIMENTS, total: MOCK_EXPERIMENTS.length });
    vi.stubGlobal('fetch', fetchMock);

    const mod = await importModule<{ PipelineTriggerCard: React.FC }>(
      '@/components/dashboard/PipelineTriggerCard'
    );
    const Wrapper = createQueryWrapper();
    render(
      <Wrapper>
        <mod.PipelineTriggerCard />
      </Wrapper>
    );

    await waitFor(() => {
      const button = screen.getByRole('button', { name: /파이프라인 실행/i });
      expect(button).toBeDefined();
    });
  });

  it('실험을 선택하지 않으면 실행 버튼이 비활성화된다', async () => {
    const fetchMock = mockFetchResponse({ experiments: MOCK_EXPERIMENTS, total: MOCK_EXPERIMENTS.length });
    vi.stubGlobal('fetch', fetchMock);

    const mod = await importModule<{ PipelineTriggerCard: React.FC }>(
      '@/components/dashboard/PipelineTriggerCard'
    );
    const Wrapper = createQueryWrapper();
    render(
      <Wrapper>
        <mod.PipelineTriggerCard />
      </Wrapper>
    );

    await waitFor(() => {
      const button = screen.getByRole('button', { name: /파이프라인 실행/i });
      expect(button).toBeDefined();
      expect((button as HTMLButtonElement).disabled).toBe(true);
    });
  });

  it('실행 버튼 클릭 시 triggerPipeline API를 호출한다', async () => {
    const fetchMock = vi.fn().mockImplementation((url: string) => {
      if (url.includes('/api/v1/experiments')) {
        return Promise.resolve({
          ok: true,
          status: 200,
          json: () => Promise.resolve({ status: 'success', data: { experiments: MOCK_EXPERIMENTS, total: MOCK_EXPERIMENTS.length } }),
        });
      }
      if (url.includes('/api/v1/pipeline/trigger')) {
        return Promise.resolve({
          ok: true,
          status: 200,
          json: () =>
            Promise.resolve({
              status: 'success',
              data: { pipeline_run_id: 'new-run-1' },
            }),
        });
      }
      return Promise.resolve({
        ok: true,
        status: 200,
        json: () => Promise.resolve({ status: 'success', data: [] }),
      });
    });
    vi.stubGlobal('fetch', fetchMock);

    const mod = await importModule<{ PipelineTriggerCard: React.FC }>(
      '@/components/dashboard/PipelineTriggerCard'
    );
    const Wrapper = createQueryWrapper();
    render(
      <Wrapper>
        <mod.PipelineTriggerCard />
      </Wrapper>
    );

    // 실험 목록 로드 대기
    await waitFor(() => {
      expect(screen.getByText('실험 A')).toBeDefined();
    });

    // 실험 선택 (select 또는 커스텀 드롭다운)
    const select = screen.getByRole('combobox') ?? screen.getByRole('listbox');
    fireEvent.change(select, { target: { value: 'exp-1' } });

    // 실행 버튼 클릭
    const runButton = screen.getByRole('button', { name: /파이프라인 실행/i });
    fireEvent.click(runButton);

    // triggerPipeline API 호출 확인
    await waitFor(() => {
      const triggerCall = fetchMock.mock.calls.find(
        (call: string[]) => typeof call[0] === 'string' && call[0].includes('/api/v1/pipeline/trigger')
      );
      expect(triggerCall).toBeDefined();
    });
  });

  it('API 호출 중에는 실행 버튼에 로딩 상태가 표시되고 비활성화된다', async () => {
    // triggerPipeline을 지연시켜 로딩 상태 확인
    const fetchMock = vi.fn().mockImplementation((url: string) => {
      if (url.includes('/api/v1/experiments')) {
        return Promise.resolve({
          ok: true,
          status: 200,
          json: () => Promise.resolve({ status: 'success', data: { experiments: MOCK_EXPERIMENTS, total: MOCK_EXPERIMENTS.length } }),
        });
      }
      if (url.includes('/api/v1/pipeline/trigger')) {
        return new Promise((resolve) =>
          setTimeout(
            () =>
              resolve({
                ok: true,
                status: 200,
                json: () =>
                  Promise.resolve({
                    status: 'success',
                    data: { pipeline_run_id: 'new-run-1' },
                  }),
              }),
            1000
          )
        );
      }
      return Promise.resolve({
        ok: true,
        status: 200,
        json: () => Promise.resolve({ status: 'success', data: [] }),
      });
    });
    vi.stubGlobal('fetch', fetchMock);

    const mod = await importModule<{ PipelineTriggerCard: React.FC }>(
      '@/components/dashboard/PipelineTriggerCard'
    );
    const Wrapper = createQueryWrapper();
    render(
      <Wrapper>
        <mod.PipelineTriggerCard />
      </Wrapper>
    );

    await waitFor(() => {
      expect(screen.getByText('실험 A')).toBeDefined();
    });

    // 실험 선택
    const select = screen.getByRole('combobox') ?? screen.getByRole('listbox');
    fireEvent.change(select, { target: { value: 'exp-1' } });

    // 실행 버튼 클릭
    const runButton = screen.getByRole('button', { name: /파이프라인 실행/i });
    fireEvent.click(runButton);

    // 호출 중 버튼 비활성화 확인
    await waitFor(() => {
      const button = screen.getByRole('button', { name: /파이프라인 실행|실행 중/i });
      expect((button as HTMLButtonElement).disabled).toBe(true);
    });
  });

  it('성공 시 반환된 pipeline_run_id를 dashboardStore에 저장한다', async () => {
    const fetchMock = vi.fn().mockImplementation((url: string) => {
      if (url.includes('/api/v1/experiments')) {
        return Promise.resolve({
          ok: true,
          status: 200,
          json: () => Promise.resolve({ status: 'success', data: { experiments: MOCK_EXPERIMENTS, total: MOCK_EXPERIMENTS.length } }),
        });
      }
      if (url.includes('/api/v1/pipeline/trigger')) {
        return Promise.resolve({
          ok: true,
          status: 200,
          json: () =>
            Promise.resolve({
              status: 'success',
              data: { pipeline_run_id: 'new-run-1' },
            }),
        });
      }
      return Promise.resolve({
        ok: true,
        status: 200,
        json: () => Promise.resolve({ status: 'success', data: [] }),
      });
    });
    vi.stubGlobal('fetch', fetchMock);

    // dashboardStore를 import해서 상태 변경 확인
    const storeMod = await importModule<{
      useDashboardStore: { getState: () => { currentRunId: string | null } };
    }>('@/lib/store/dashboardStore');

    const mod = await importModule<{ PipelineTriggerCard: React.FC }>(
      '@/components/dashboard/PipelineTriggerCard'
    );
    const Wrapper = createQueryWrapper();
    render(
      <Wrapper>
        <mod.PipelineTriggerCard />
      </Wrapper>
    );

    await waitFor(() => {
      expect(screen.getByText('실험 A')).toBeDefined();
    });

    const select = screen.getByRole('combobox') ?? screen.getByRole('listbox');
    fireEvent.change(select, { target: { value: 'exp-1' } });

    const runButton = screen.getByRole('button', { name: /파이프라인 실행/i });
    fireEvent.click(runButton);

    await waitFor(() => {
      const state = storeMod.useDashboardStore.getState();
      expect(state.currentRunId).toBe('new-run-1');
    });
  });

  it('실패 시 에러 토스트가 표시된다', async () => {
    const fetchMock = vi.fn().mockImplementation((url: string) => {
      if (url.includes('/api/v1/experiments')) {
        return Promise.resolve({
          ok: true,
          status: 200,
          json: () => Promise.resolve({ status: 'success', data: { experiments: MOCK_EXPERIMENTS, total: MOCK_EXPERIMENTS.length } }),
        });
      }
      if (url.includes('/api/v1/pipeline/trigger')) {
        return Promise.resolve({
          ok: false,
          status: 500,
          json: () =>
            Promise.resolve({
              status: 'error',
              data: null,
              error: { code: 'PIPELINE_ERROR', message: '파이프라인 실행 실패', details: {} },
            }),
        });
      }
      return Promise.resolve({
        ok: true,
        status: 200,
        json: () => Promise.resolve({ status: 'success', data: [] }),
      });
    });
    vi.stubGlobal('fetch', fetchMock);

    const toastMod = await importModule<{
      useToastStore: { getState: () => { toasts: Array<{ type: string; message: string }> } };
    }>('@/lib/hooks/useToast');

    const mod = await importModule<{ PipelineTriggerCard: React.FC }>(
      '@/components/dashboard/PipelineTriggerCard'
    );
    const Wrapper = createQueryWrapper();
    render(
      <Wrapper>
        <mod.PipelineTriggerCard />
      </Wrapper>
    );

    await waitFor(() => {
      expect(screen.getByText('실험 A')).toBeDefined();
    });

    const select = screen.getByRole('combobox') ?? screen.getByRole('listbox');
    fireEvent.change(select, { target: { value: 'exp-1' } });

    const runButton = screen.getByRole('button', { name: /파이프라인 실행/i });
    fireEvent.click(runButton);

    await waitFor(() => {
      const { toasts } = toastMod.useToastStore.getState();
      const errorToast = toasts.find((t) => t.type === 'error');
      expect(errorToast).toBeDefined();
    });
  });
});

// ============================================================
// AC-2: PipelineStatusCard — 실시간 상태 모니터링
// ============================================================
describe('AC-2: PipelineStatusCard — 실시간 상태 모니터링', () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it('PipelineStatusCard 파일이 존재한다', () => {
    expect(fileExists('components/dashboard/PipelineStatusCard.tsx')).toBe(true);
  });

  it('currentRunId가 null이면 안내 메시지가 표시된다', async () => {
    const mod = await importModule<{ PipelineStatusCard: React.FC }>(
      '@/components/dashboard/PipelineStatusCard'
    );

    // dashboardStore의 currentRunId를 null로 설정
    const storeMod = await importModule<{
      useDashboardStore: { getState: () => { clearCurrentRunId: () => void } };
    }>('@/lib/store/dashboardStore');
    storeMod.useDashboardStore.getState().clearCurrentRunId();

    const Wrapper = createQueryWrapper();
    render(
      <Wrapper>
        <mod.PipelineStatusCard />
      </Wrapper>
    );

    expect(
      screen.getByText(/파이프라인을 실행하면|상태가 표시됩니다/i)
    ).toBeDefined();
  });

  it('실행 중인 파이프라인의 StatusBadge가 표시된다', async () => {
    const fetchMock = vi.fn().mockImplementation((url: string) => {
      if (url.includes('/api/v1/pipeline/status/')) {
        return Promise.resolve({
          ok: true,
          status: 200,
          json: () => Promise.resolve({ status: 'success', data: MOCK_PIPELINE_STATUS_RUNNING }),
        });
      }
      return Promise.resolve({
        ok: true,
        status: 200,
        json: () => Promise.resolve({ status: 'success', data: [] }),
      });
    });
    vi.stubGlobal('fetch', fetchMock);

    // dashboardStore에 currentRunId 설정
    const storeMod = await importModule<{
      useDashboardStore: { getState: () => { setCurrentRunId: (id: string) => void } };
    }>('@/lib/store/dashboardStore');
    storeMod.useDashboardStore.getState().setCurrentRunId('run-3');

    const mod = await importModule<{ PipelineStatusCard: React.FC }>(
      '@/components/dashboard/PipelineStatusCard'
    );
    const Wrapper = createQueryWrapper();
    render(
      <Wrapper>
        <mod.PipelineStatusCard />
      </Wrapper>
    );

    await waitFor(() => {
      // StatusBadge가 "실행 중" 텍스트를 표시해야 함
      expect(screen.getByText('실행 중')).toBeDefined();
    });
  });

  it('전체 진행률이 ProgressBar로 표시된다', async () => {
    const fetchMock = vi.fn().mockImplementation((url: string) => {
      if (url.includes('/api/v1/pipeline/status/')) {
        return Promise.resolve({
          ok: true,
          status: 200,
          json: () => Promise.resolve({ status: 'success', data: MOCK_PIPELINE_STATUS_RUNNING }),
        });
      }
      return Promise.resolve({
        ok: true,
        status: 200,
        json: () => Promise.resolve({ status: 'success', data: [] }),
      });
    });
    vi.stubGlobal('fetch', fetchMock);

    const storeMod = await importModule<{
      useDashboardStore: { getState: () => { setCurrentRunId: (id: string) => void } };
    }>('@/lib/store/dashboardStore');
    storeMod.useDashboardStore.getState().setCurrentRunId('run-3');

    const mod = await importModule<{ PipelineStatusCard: React.FC }>(
      '@/components/dashboard/PipelineStatusCard'
    );
    const Wrapper = createQueryWrapper();
    render(
      <Wrapper>
        <mod.PipelineStatusCard />
      </Wrapper>
    );

    await waitFor(() => {
      const progressbar = screen.getByRole('progressbar');
      expect(progressbar).toBeDefined();
      // progress 값 45%가 표시되어야 함
      expect(screen.getByText('45%')).toBeDefined();
    });
  });

  it('현재 실행 중인 모듈명(current_module)이 텍스트로 표시된다', async () => {
    const fetchMock = vi.fn().mockImplementation((url: string) => {
      if (url.includes('/api/v1/pipeline/status/')) {
        return Promise.resolve({
          ok: true,
          status: 200,
          json: () => Promise.resolve({ status: 'success', data: MOCK_PIPELINE_STATUS_RUNNING }),
        });
      }
      return Promise.resolve({
        ok: true,
        status: 200,
        json: () => Promise.resolve({ status: 'success', data: [] }),
      });
    });
    vi.stubGlobal('fetch', fetchMock);

    const storeMod = await importModule<{
      useDashboardStore: { getState: () => { setCurrentRunId: (id: string) => void } };
    }>('@/lib/store/dashboardStore');
    storeMod.useDashboardStore.getState().setCurrentRunId('run-3');

    const mod = await importModule<{ PipelineStatusCard: React.FC }>(
      '@/components/dashboard/PipelineStatusCard'
    );
    const Wrapper = createQueryWrapper();
    render(
      <Wrapper>
        <mod.PipelineStatusCard />
      </Wrapper>
    );

    await waitFor(() => {
      expect(screen.getByText(/M2/)).toBeDefined();
    });
  });

  it('에러가 있으면 ErrorAlert로 표시된다', async () => {
    const fetchMock = vi.fn().mockImplementation((url: string) => {
      if (url.includes('/api/v1/pipeline/status/')) {
        return Promise.resolve({
          ok: true,
          status: 200,
          json: () => Promise.resolve({ status: 'success', data: MOCK_PIPELINE_STATUS_FAILED }),
        });
      }
      return Promise.resolve({
        ok: true,
        status: 200,
        json: () => Promise.resolve({ status: 'success', data: [] }),
      });
    });
    vi.stubGlobal('fetch', fetchMock);

    const storeMod = await importModule<{
      useDashboardStore: { getState: () => { setCurrentRunId: (id: string) => void } };
    }>('@/lib/store/dashboardStore');
    storeMod.useDashboardStore.getState().setCurrentRunId('run-2');

    const mod = await importModule<{ PipelineStatusCard: React.FC }>(
      '@/components/dashboard/PipelineStatusCard'
    );
    const Wrapper = createQueryWrapper();
    render(
      <Wrapper>
        <mod.PipelineStatusCard />
      </Wrapper>
    );

    await waitFor(() => {
      // ErrorAlert의 role="alert"가 존재해야 함
      expect(screen.getByRole('alert')).toBeDefined();
    });
  });

  it('완료 시 성공 토스트("파이프라인 완료" 또는 "파이프라인이 완료되었습니다")가 표시된다', async () => {
    // 처음에는 running 상태, 이후 completed로 변경되는 시나리오
    let callCount = 0;
    const fetchMock = vi.fn().mockImplementation((url: string) => {
      if (url.includes('/api/v1/pipeline/status/')) {
        callCount++;
        const statusData =
          callCount === 1 ? MOCK_PIPELINE_STATUS_RUNNING : MOCK_PIPELINE_STATUS_COMPLETED;
        return Promise.resolve({
          ok: true,
          status: 200,
          json: () => Promise.resolve({ status: 'success', data: statusData }),
        });
      }
      return Promise.resolve({
        ok: true,
        status: 200,
        json: () => Promise.resolve({ status: 'success', data: [] }),
      });
    });
    vi.stubGlobal('fetch', fetchMock);

    const toastMod = await importModule<{
      useToastStore: { getState: () => { toasts: Array<{ type: string; message: string }> } };
    }>('@/lib/hooks/useToast');

    // 기존 토스트 클리어
    const initialToasts = toastMod.useToastStore.getState().toasts;

    const storeMod = await importModule<{
      useDashboardStore: { getState: () => { setCurrentRunId: (id: string) => void } };
    }>('@/lib/store/dashboardStore');
    storeMod.useDashboardStore.getState().setCurrentRunId('run-1');

    const mod = await importModule<{ PipelineStatusCard: React.FC }>(
      '@/components/dashboard/PipelineStatusCard'
    );
    const Wrapper = createQueryWrapper();
    render(
      <Wrapper>
        <mod.PipelineStatusCard />
      </Wrapper>
    );

    // completed 상태 후 성공 토스트가 추가되어야 함
    await waitFor(
      () => {
        const { toasts } = toastMod.useToastStore.getState();
        const successToast = toasts.find(
          (t) => t.type === 'success' && /완료/.test(t.message)
        );
        expect(successToast).toBeDefined();
      },
      { timeout: 10000 }
    );
  });

  it('실패 시 에러 토스트("파이프라인 실패" 또는 "파이프라인 실행이 실패했습니다")가 표시된다', async () => {
    let callCount = 0;
    const fetchMock = vi.fn().mockImplementation((url: string) => {
      if (url.includes('/api/v1/pipeline/status/')) {
        callCount++;
        const statusData =
          callCount === 1 ? MOCK_PIPELINE_STATUS_RUNNING : MOCK_PIPELINE_STATUS_FAILED;
        return Promise.resolve({
          ok: true,
          status: 200,
          json: () => Promise.resolve({ status: 'success', data: statusData }),
        });
      }
      return Promise.resolve({
        ok: true,
        status: 200,
        json: () => Promise.resolve({ status: 'success', data: [] }),
      });
    });
    vi.stubGlobal('fetch', fetchMock);

    const toastMod = await importModule<{
      useToastStore: { getState: () => { toasts: Array<{ type: string; message: string }> } };
    }>('@/lib/hooks/useToast');

    const storeMod = await importModule<{
      useDashboardStore: { getState: () => { setCurrentRunId: (id: string) => void } };
    }>('@/lib/store/dashboardStore');
    storeMod.useDashboardStore.getState().setCurrentRunId('run-2');

    const mod = await importModule<{ PipelineStatusCard: React.FC }>(
      '@/components/dashboard/PipelineStatusCard'
    );
    const Wrapper = createQueryWrapper();
    render(
      <Wrapper>
        <mod.PipelineStatusCard />
      </Wrapper>
    );

    await waitFor(
      () => {
        const { toasts } = toastMod.useToastStore.getState();
        const errorToast = toasts.find(
          (t) => t.type === 'error' && /실패/.test(t.message)
        );
        expect(errorToast).toBeDefined();
      },
      { timeout: 10000 }
    );
  });
});

// ============================================================
// AC-3: 재실행 기능
// ============================================================
describe('AC-3: 재실행 기능', () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it('실패 상태에서 "재실행" 버튼이 표시된다', async () => {
    const fetchMock = vi.fn().mockImplementation((url: string) => {
      if (url.includes('/api/v1/pipeline/status/')) {
        return Promise.resolve({
          ok: true,
          status: 200,
          json: () => Promise.resolve({ status: 'success', data: MOCK_PIPELINE_STATUS_FAILED }),
        });
      }
      return Promise.resolve({
        ok: true,
        status: 200,
        json: () => Promise.resolve({ status: 'success', data: [] }),
      });
    });
    vi.stubGlobal('fetch', fetchMock);

    const storeMod = await importModule<{
      useDashboardStore: { getState: () => { setCurrentRunId: (id: string) => void } };
    }>('@/lib/store/dashboardStore');
    storeMod.useDashboardStore.getState().setCurrentRunId('run-2');

    const mod = await importModule<{ PipelineStatusCard: React.FC }>(
      '@/components/dashboard/PipelineStatusCard'
    );
    const Wrapper = createQueryWrapper();
    render(
      <Wrapper>
        <mod.PipelineStatusCard />
      </Wrapper>
    );

    await waitFor(() => {
      const retryButton = screen.getByRole('button', { name: /재실행/i });
      expect(retryButton).toBeDefined();
    });
  });

  it('재실행 버튼 클릭 시 retryPipeline API를 호출한다', async () => {
    const fetchMock = vi.fn().mockImplementation((url: string) => {
      if (url.includes('/api/v1/pipeline/status/')) {
        return Promise.resolve({
          ok: true,
          status: 200,
          json: () => Promise.resolve({ status: 'success', data: MOCK_PIPELINE_STATUS_FAILED }),
        });
      }
      if (url.includes('/retry')) {
        return Promise.resolve({
          ok: true,
          status: 200,
          json: () =>
            Promise.resolve({
              status: 'success',
              data: { pipeline_run_id: 'new-run-retry' },
            }),
        });
      }
      return Promise.resolve({
        ok: true,
        status: 200,
        json: () => Promise.resolve({ status: 'success', data: [] }),
      });
    });
    vi.stubGlobal('fetch', fetchMock);

    const storeMod = await importModule<{
      useDashboardStore: { getState: () => { setCurrentRunId: (id: string) => void } };
    }>('@/lib/store/dashboardStore');
    storeMod.useDashboardStore.getState().setCurrentRunId('run-2');

    const mod = await importModule<{ PipelineStatusCard: React.FC }>(
      '@/components/dashboard/PipelineStatusCard'
    );
    const Wrapper = createQueryWrapper();
    render(
      <Wrapper>
        <mod.PipelineStatusCard />
      </Wrapper>
    );

    await waitFor(() => {
      expect(screen.getByRole('button', { name: /재실행/i })).toBeDefined();
    });

    fireEvent.click(screen.getByRole('button', { name: /재실행/i }));

    await waitFor(() => {
      const retryCall = fetchMock.mock.calls.find(
        (call: string[]) => typeof call[0] === 'string' && call[0].includes('/retry')
      );
      expect(retryCall).toBeDefined();
    });
  });

  it('재실행 성공 시 새로운 run_id로 dashboardStore가 업데이트된다', async () => {
    const fetchMock = vi.fn().mockImplementation((url: string) => {
      if (url.includes('/retry')) {
        return Promise.resolve({
          ok: true,
          status: 200,
          json: () =>
            Promise.resolve({
              status: 'success',
              data: { pipeline_run_id: 'new-run-retry' },
            }),
        });
      }
      if (url.includes('/api/v1/pipeline/status/')) {
        return Promise.resolve({
          ok: true,
          status: 200,
          json: () => Promise.resolve({ status: 'success', data: MOCK_PIPELINE_STATUS_FAILED }),
        });
      }
      return Promise.resolve({
        ok: true,
        status: 200,
        json: () => Promise.resolve({ status: 'success', data: [] }),
      });
    });
    vi.stubGlobal('fetch', fetchMock);

    const storeMod = await importModule<{
      useDashboardStore: {
        getState: () => {
          currentRunId: string | null;
          setCurrentRunId: (id: string) => void;
        };
      };
    }>('@/lib/store/dashboardStore');
    storeMod.useDashboardStore.getState().setCurrentRunId('run-2');

    const mod = await importModule<{ PipelineStatusCard: React.FC }>(
      '@/components/dashboard/PipelineStatusCard'
    );
    const Wrapper = createQueryWrapper();
    render(
      <Wrapper>
        <mod.PipelineStatusCard />
      </Wrapper>
    );

    await waitFor(() => {
      expect(screen.getByRole('button', { name: /재실행/i })).toBeDefined();
    });

    fireEvent.click(screen.getByRole('button', { name: /재실행/i }));

    await waitFor(() => {
      const state = storeMod.useDashboardStore.getState();
      expect(state.currentRunId).toBe('new-run-retry');
    });
  });

  it('재실행 실패 시 에러 토스트가 표시된다', async () => {
    const fetchMock = vi.fn().mockImplementation((url: string) => {
      if (url.includes('/retry')) {
        return Promise.resolve({
          ok: false,
          status: 500,
          json: () =>
            Promise.resolve({
              status: 'error',
              data: null,
              error: { code: 'RETRY_FAILED', message: '재실행 실패', details: {} },
            }),
        });
      }
      if (url.includes('/api/v1/pipeline/status/')) {
        return Promise.resolve({
          ok: true,
          status: 200,
          json: () => Promise.resolve({ status: 'success', data: MOCK_PIPELINE_STATUS_FAILED }),
        });
      }
      return Promise.resolve({
        ok: true,
        status: 200,
        json: () => Promise.resolve({ status: 'success', data: [] }),
      });
    });
    vi.stubGlobal('fetch', fetchMock);

    const toastMod = await importModule<{
      useToastStore: { getState: () => { toasts: Array<{ type: string; message: string }> } };
    }>('@/lib/hooks/useToast');

    const storeMod = await importModule<{
      useDashboardStore: { getState: () => { setCurrentRunId: (id: string) => void } };
    }>('@/lib/store/dashboardStore');
    storeMod.useDashboardStore.getState().setCurrentRunId('run-2');

    const mod = await importModule<{ PipelineStatusCard: React.FC }>(
      '@/components/dashboard/PipelineStatusCard'
    );
    const Wrapper = createQueryWrapper();
    render(
      <Wrapper>
        <mod.PipelineStatusCard />
      </Wrapper>
    );

    await waitFor(() => {
      expect(screen.getByRole('button', { name: /재실행/i })).toBeDefined();
    });

    fireEvent.click(screen.getByRole('button', { name: /재실행/i }));

    await waitFor(() => {
      const { toasts } = toastMod.useToastStore.getState();
      const errorToast = toasts.find((t) => t.type === 'error');
      expect(errorToast).toBeDefined();
    });
  });
});

// ============================================================
// AC-4: RecentRunsList — 최근 실행 목록
// ============================================================
describe('AC-4: RecentRunsList — 최근 실행 목록', () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it('RecentRunsList 파일이 존재한다', () => {
    expect(fileExists('components/dashboard/RecentRunsList.tsx')).toBe(true);
  });

  it('최근 실행 목록을 카드 형태로 표시한다 (run ID, 상태 배지, 생성일)', async () => {
    const fetchMock = vi.fn().mockImplementation((url: string) => {
      if (url.includes('/api/v1/pipeline/runs')) {
        return Promise.resolve({
          ok: true,
          status: 200,
          json: () => Promise.resolve({ status: 'success', data: MOCK_PIPELINE_RUNS }),
        });
      }
      return Promise.resolve({
        ok: true,
        status: 200,
        json: () => Promise.resolve({ status: 'success', data: [] }),
      });
    });
    vi.stubGlobal('fetch', fetchMock);

    const mod = await importModule<{ RecentRunsList: React.FC }>(
      '@/components/dashboard/RecentRunsList'
    );
    const Wrapper = createQueryWrapper();
    render(
      <Wrapper>
        <mod.RecentRunsList />
      </Wrapper>
    );

    await waitFor(() => {
      // run ID의 앞 8자가 표시되어야 함
      expect(screen.getByText(/run-1/)).toBeDefined();
      expect(screen.getByText(/run-2/)).toBeDefined();
    });
  });

  it('실행 목록이 없으면 EmptyState가 표시된다', async () => {
    const fetchMock = mockFetchResponse([]);
    vi.stubGlobal('fetch', fetchMock);

    const mod = await importModule<{ RecentRunsList: React.FC }>(
      '@/components/dashboard/RecentRunsList'
    );
    const Wrapper = createQueryWrapper();
    render(
      <Wrapper>
        <mod.RecentRunsList />
      </Wrapper>
    );

    await waitFor(() => {
      expect(
        screen.getByText(/아직 실행 내역이 없습니다|실행 내역|없습니다/i)
      ).toBeDefined();
    });
  });

  it('로딩 중에는 LoadingSpinner가 표시된다', async () => {
    // fetch를 지연시켜 로딩 상태 확인
    const fetchMock = vi.fn().mockImplementation(
      () =>
        new Promise((resolve) =>
          setTimeout(
            () =>
              resolve({
                ok: true,
                status: 200,
                json: () => Promise.resolve({ status: 'success', data: MOCK_PIPELINE_RUNS }),
              }),
            5000
          )
        )
    );
    vi.stubGlobal('fetch', fetchMock);

    const mod = await importModule<{ RecentRunsList: React.FC }>(
      '@/components/dashboard/RecentRunsList'
    );
    const Wrapper = createQueryWrapper();
    const { container } = render(
      <Wrapper>
        <mod.RecentRunsList />
      </Wrapper>
    );

    // 로딩 중 스피너가 표시되어야 함
    expect(container.innerHTML).toMatch(/animate-spin/);
  });

  it('카드 클릭 시 해당 run의 ID를 dashboardStore에 설정한다', async () => {
    const fetchMock = vi.fn().mockImplementation((url: string) => {
      if (url.includes('/api/v1/pipeline/runs')) {
        return Promise.resolve({
          ok: true,
          status: 200,
          json: () => Promise.resolve({ status: 'success', data: MOCK_PIPELINE_RUNS }),
        });
      }
      return Promise.resolve({
        ok: true,
        status: 200,
        json: () => Promise.resolve({ status: 'success', data: [] }),
      });
    });
    vi.stubGlobal('fetch', fetchMock);

    const storeMod = await importModule<{
      useDashboardStore: {
        getState: () => {
          currentRunId: string | null;
          clearCurrentRunId: () => void;
        };
      };
    }>('@/lib/store/dashboardStore');
    storeMod.useDashboardStore.getState().clearCurrentRunId();

    const mod = await importModule<{ RecentRunsList: React.FC }>(
      '@/components/dashboard/RecentRunsList'
    );
    const Wrapper = createQueryWrapper();
    render(
      <Wrapper>
        <mod.RecentRunsList />
      </Wrapper>
    );

    await waitFor(() => {
      expect(screen.getByText(/run-1/)).toBeDefined();
    });

    // 첫 번째 run 카드 클릭
    fireEvent.click(screen.getByText(/run-1/));

    await waitFor(() => {
      const state = storeMod.useDashboardStore.getState();
      expect(state.currentRunId).toBe('run-1');
    });
  });

  it('listPipelineRuns(10)으로 최대 10건 요청한다', async () => {
    const fetchMock = vi.fn().mockImplementation((url: string) => {
      if (url.includes('/api/v1/pipeline/runs')) {
        return Promise.resolve({
          ok: true,
          status: 200,
          json: () => Promise.resolve({ status: 'success', data: MOCK_PIPELINE_RUNS }),
        });
      }
      return Promise.resolve({
        ok: true,
        status: 200,
        json: () => Promise.resolve({ status: 'success', data: [] }),
      });
    });
    vi.stubGlobal('fetch', fetchMock);

    const mod = await importModule<{ RecentRunsList: React.FC }>(
      '@/components/dashboard/RecentRunsList'
    );
    const Wrapper = createQueryWrapper();
    render(
      <Wrapper>
        <mod.RecentRunsList />
      </Wrapper>
    );

    await waitFor(() => {
      const runsCall = fetchMock.mock.calls.find(
        (call: string[]) => typeof call[0] === 'string' && call[0].includes('/api/v1/pipeline/runs')
      );
      expect(runsCall).toBeDefined();
      // limit=10 파라미터가 포함되어야 함
      expect(runsCall![0]).toMatch(/limit=10/);
    });
  });
});

// ============================================================
// AC-5: dashboardStore — 대시보드 상태 관리
// ============================================================
describe('AC-5: dashboardStore — 대시보드 상태 관리', () => {
  it('dashboardStore 파일이 존재한다', () => {
    expect(fileExists('lib/store/dashboardStore.ts')).toBe(true);
  });

  it('currentRunId를 저장/조회할 수 있다', async () => {
    const mod = await importModule<{
      useDashboardStore: {
        getState: () => {
          currentRunId: string | null;
          setCurrentRunId: (id: string) => void;
          clearCurrentRunId: () => void;
        };
      };
    }>('@/lib/store/dashboardStore');

    const store = mod.useDashboardStore;

    // 초기값 null
    expect(store.getState().currentRunId).toBeNull();
  });

  it('setCurrentRunId(id)로 run ID를 설정할 수 있다', async () => {
    const mod = await importModule<{
      useDashboardStore: {
        getState: () => {
          currentRunId: string | null;
          setCurrentRunId: (id: string) => void;
          clearCurrentRunId: () => void;
        };
      };
    }>('@/lib/store/dashboardStore');

    const store = mod.useDashboardStore;
    store.getState().setCurrentRunId('test-run-123');

    expect(store.getState().currentRunId).toBe('test-run-123');
  });

  it('clearCurrentRunId()로 run ID를 null로 초기화할 수 있다', async () => {
    const mod = await importModule<{
      useDashboardStore: {
        getState: () => {
          currentRunId: string | null;
          setCurrentRunId: (id: string) => void;
          clearCurrentRunId: () => void;
        };
      };
    }>('@/lib/store/dashboardStore');

    const store = mod.useDashboardStore;
    store.getState().setCurrentRunId('some-run');
    store.getState().clearCurrentRunId();

    expect(store.getState().currentRunId).toBeNull();
  });
});

// ============================================================
// AC-6: UI 반응성 + 에러 처리
// ============================================================
describe('AC-6: UI 반응성 + 에러 처리', () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it('대시보드 페이지 파일이 존재한다', () => {
    expect(fileExists('app/dashboard/page.tsx')).toBe(true);
  });

  it('실험 목록 로딩 실패 시 ErrorAlert가 표시되고 "재시도" 버튼이 동작한다', async () => {
    let callCount = 0;
    const fetchMock = vi.fn().mockImplementation((url: string) => {
      if (url.includes('/api/v1/experiments')) {
        callCount++;
        if (callCount <= 1) {
          return Promise.resolve({
            ok: false,
            status: 500,
            json: () =>
              Promise.resolve({
                status: 'error',
                data: null,
                error: { code: 'SERVER_ERROR', message: '서버 오류', details: {} },
              }),
          });
        }
        // 재시도 시 성공
        return Promise.resolve({
          ok: true,
          status: 200,
          json: () => Promise.resolve({ status: 'success', data: { experiments: MOCK_EXPERIMENTS, total: MOCK_EXPERIMENTS.length } }),
        });
      }
      return Promise.resolve({
        ok: true,
        status: 200,
        json: () => Promise.resolve({ status: 'success', data: [] }),
      });
    });
    vi.stubGlobal('fetch', fetchMock);

    const mod = await importModule<{ PipelineTriggerCard: React.FC }>(
      '@/components/dashboard/PipelineTriggerCard'
    );
    const Wrapper = createQueryWrapper();
    render(
      <Wrapper>
        <mod.PipelineTriggerCard />
      </Wrapper>
    );

    // 에러 표시 확인
    await waitFor(() => {
      expect(screen.getByRole('alert')).toBeDefined();
    });

    // 재시도 버튼 클릭
    const retryButton = screen.getByText('재시도');
    fireEvent.click(retryButton);

    // 재시도 후 실험 목록 표시
    await waitFor(() => {
      expect(screen.getByText('실험 A')).toBeDefined();
    });
  });

  it('파이프라인 실행 목록 로딩 실패 시 에러 메시지가 표시된다', async () => {
    const fetchMock = vi.fn().mockImplementation((url: string) => {
      if (url.includes('/api/v1/pipeline/runs')) {
        return Promise.resolve({
          ok: false,
          status: 500,
          json: () =>
            Promise.resolve({
              status: 'error',
              data: null,
              error: { code: 'SERVER_ERROR', message: '실행 목록 로딩 실패', details: {} },
            }),
        });
      }
      return Promise.resolve({
        ok: true,
        status: 200,
        json: () => Promise.resolve({ status: 'success', data: [] }),
      });
    });
    vi.stubGlobal('fetch', fetchMock);

    const mod = await importModule<{ RecentRunsList: React.FC }>(
      '@/components/dashboard/RecentRunsList'
    );
    const Wrapper = createQueryWrapper();
    render(
      <Wrapper>
        <mod.RecentRunsList />
      </Wrapper>
    );

    await waitFor(() => {
      // ErrorAlert 또는 에러 메시지가 표시되어야 함
      expect(screen.getByRole('alert')).toBeDefined();
    });
  });

  it('대시보드 페이지에 PipelineTriggerCard, PipelineStatusCard, RecentRunsList 3개 영역이 포함된다', async () => {
    const fetchMock = vi.fn().mockImplementation((url: string) => {
      if (url.includes('/api/v1/experiments')) {
        return Promise.resolve({
          ok: true,
          status: 200,
          json: () => Promise.resolve({ status: 'success', data: { experiments: MOCK_EXPERIMENTS, total: MOCK_EXPERIMENTS.length } }),
        });
      }
      if (url.includes('/api/v1/pipeline/runs')) {
        return Promise.resolve({
          ok: true,
          status: 200,
          json: () => Promise.resolve({ status: 'success', data: MOCK_PIPELINE_RUNS }),
        });
      }
      return Promise.resolve({
        ok: true,
        status: 200,
        json: () => Promise.resolve({ status: 'success', data: [] }),
      });
    });
    vi.stubGlobal('fetch', fetchMock);

    const mod = await importModule<{ default: React.FC }>(
      '@/app/dashboard/page'
    );
    const Wrapper = createQueryWrapper();
    render(
      <Wrapper>
        <mod.default />
      </Wrapper>
    );

    await waitFor(() => {
      // 파이프라인 실행 버튼 (PipelineTriggerCard)
      expect(screen.getByRole('button', { name: /파이프라인 실행/i })).toBeDefined();
      // 파이프라인 상태 안내 메시지 (PipelineStatusCard — currentRunId=null)
      expect(
        screen.getByText(/파이프라인을 실행하면|상태가 표시됩니다/i)
      ).toBeDefined();
      // 최근 실행 목록 (RecentRunsList)
      expect(screen.getByText(/run-1/)).toBeDefined();
    });
  });

  it('PageHeader에 "파이프라인 대시보드" 제목이 표시된다', async () => {
    const fetchMock = vi.fn().mockResolvedValue({
      ok: true,
      status: 200,
      json: () => Promise.resolve({ status: 'success', data: [] }),
    });
    vi.stubGlobal('fetch', fetchMock);

    const mod = await importModule<{ default: React.FC }>(
      '@/app/dashboard/page'
    );
    const Wrapper = createQueryWrapper();
    render(
      <Wrapper>
        <mod.default />
      </Wrapper>
    );

    await waitFor(() => {
      expect(screen.getByText('파이프라인 대시보드')).toBeDefined();
    });
  });
});

// ============================================================
// 파일 존재 종합 확인
// ============================================================
describe('파일 존재 종합 확인', () => {
  it.each([
    'lib/store/dashboardStore.ts',
    'components/dashboard/PipelineTriggerCard.tsx',
    'components/dashboard/PipelineStatusCard.tsx',
    'components/dashboard/RecentRunsList.tsx',
    'app/dashboard/page.tsx',
  ])('%s 파일이 존재한다', (filePath) => {
    expect(fileExists(filePath)).toBe(true);
  });
});
