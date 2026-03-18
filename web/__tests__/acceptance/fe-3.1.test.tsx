/**
 * FE-3.1: 실험 + 템플릿 관리 — ATDD 인수 테스트
 *
 * TDD RED PHASE: 모든 테스트는 구현 전이므로 실패해야 정상입니다.
 * 구현 완료 후 하나씩 GREEN으로 전환하세요.
 *
 * 테스트 프레임워크: Vitest + @testing-library/react + jsdom
 * 실행: cd web && npx vitest run __tests__/acceptance/fe-3.1.test.tsx
 */

import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import { renderHook, act } from '@testing-library/react';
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

/** URL 기반 fetch mock — 여러 API를 분기 처리 */
function mockFetchByUrl(handlers: Record<string, unknown>) {
  return vi.fn().mockImplementation((url: string) => {
    for (const [pattern, data] of Object.entries(handlers)) {
      if (url.includes(pattern)) {
        return Promise.resolve({
          ok: true,
          status: 200,
          json: () => Promise.resolve({ status: 'success', data }),
        });
      }
    }
    return Promise.resolve({
      ok: true,
      status: 200,
      json: () => Promise.resolve({ status: 'success', data: null }),
    });
  });
}

// ── Mock 데이터 ─────────────────────────────────────────────────

const MOCK_EXPERIMENTS = [
  { id: 'exp-1', name: '실험 A', created_at: '2026-03-01T00:00:00Z', updated_at: '2026-03-01T00:00:00Z' },
  { id: 'exp-2', name: '실험 B', created_at: '2026-03-02T00:00:00Z', updated_at: '2026-03-02T00:00:00Z' },
];

const MOCK_NEW_EXPERIMENT = {
  id: 'exp-3',
  name: '새 실험',
  created_at: '2026-03-15T00:00:00Z',
  updated_at: '2026-03-15T00:00:00Z',
};

const MOCK_TEMPLATES = [
  {
    id: 'tmpl-1',
    agent_type: 'qa',
    parameters: null,
    is_default: false,
    created_at: '2026-03-01T00:00:00Z',
    updated_at: '2026-03-01T00:00:00Z',
  },
  {
    id: 'tmpl-2',
    agent_type: 'rag',
    parameters: null,
    is_default: false,
    created_at: '2026-03-02T00:00:00Z',
    updated_at: '2026-03-02T00:00:00Z',
  },
];

const MOCK_NEW_TEMPLATE = {
  id: 'tmpl-3',
  agent_type: 'chat',
  parameters: null,
  is_default: false,
  created_at: '2026-03-15T00:00:00Z',
  updated_at: '2026-03-15T00:00:00Z',
};

// ============================================================
// AC-1: ExperimentSelector — 실험 생성
// ============================================================
describe('AC-1: ExperimentSelector — 실험 생성', () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it('ExperimentSelector 파일이 존재한다', () => {
    expect(fileExists('components/m1/ExperimentSelector.tsx')).toBe(true);
  });

  it('실험 이름 입력 필드와 "생성" 버튼이 표시된다', async () => {
    const fetchMock = mockFetchByUrl({
      '/api/v1/experiments': { experiments: MOCK_EXPERIMENTS, total: MOCK_EXPERIMENTS.length },
    });
    vi.stubGlobal('fetch', fetchMock);

    const mod = await importModule<{ ExperimentSelector: React.FC }>(
      '@/components/m1/ExperimentSelector'
    );
    const Wrapper = createQueryWrapper();
    render(
      <Wrapper>
        <mod.ExperimentSelector />
      </Wrapper>
    );

    // 입력 필드 확인
    const input = screen.getByPlaceholderText(/실험/i);
    expect(input).toBeDefined();

    // 생성 버튼 확인
    const button = screen.getByRole('button', { name: /생성/i });
    expect(button).toBeDefined();
  });

  it('이름을 입력하지 않으면 생성 버튼이 비활성화된다', async () => {
    const fetchMock = mockFetchByUrl({
      '/api/v1/experiments': { experiments: MOCK_EXPERIMENTS, total: MOCK_EXPERIMENTS.length },
    });
    vi.stubGlobal('fetch', fetchMock);

    const mod = await importModule<{ ExperimentSelector: React.FC }>(
      '@/components/m1/ExperimentSelector'
    );
    const Wrapper = createQueryWrapper();
    render(
      <Wrapper>
        <mod.ExperimentSelector />
      </Wrapper>
    );

    const button = screen.getByRole('button', { name: /생성/i });
    expect(button).toBeDisabled();
  });

  it('이름 입력 후 생성 버튼 클릭 시 createExperiment API를 호출한다', async () => {
    const fetchMock = vi.fn().mockImplementation((url: string, options?: RequestInit) => {
      if (url.includes('/api/v1/experiments') && options?.method === 'POST') {
        return Promise.resolve({
          ok: true,
          status: 201,
          json: () => Promise.resolve({ status: 'success', data: MOCK_NEW_EXPERIMENT }),
        });
      }
      if (url.includes('/api/v1/experiments')) {
        return Promise.resolve({
          ok: true,
          status: 200,
          json: () =>
            Promise.resolve({
              status: 'success',
              data: { experiments: MOCK_EXPERIMENTS, total: MOCK_EXPERIMENTS.length },
            }),
        });
      }
      return Promise.resolve({
        ok: true,
        status: 200,
        json: () => Promise.resolve({ status: 'success', data: null }),
      });
    });
    vi.stubGlobal('fetch', fetchMock);

    const mod = await importModule<{ ExperimentSelector: React.FC }>(
      '@/components/m1/ExperimentSelector'
    );
    const Wrapper = createQueryWrapper();
    render(
      <Wrapper>
        <mod.ExperimentSelector />
      </Wrapper>
    );

    // 이름 입력
    const input = screen.getByPlaceholderText(/실험/i);
    fireEvent.change(input, { target: { value: '새 실험' } });

    // 생성 버튼 클릭
    const button = screen.getByRole('button', { name: /생성/i });
    fireEvent.click(button);

    await waitFor(() => {
      // POST 호출이 있었는지 확인
      const postCalls = fetchMock.mock.calls.filter(
        (call: any[]) =>
          (call[0] as string).includes('/api/v1/experiments') && (call[1] as RequestInit | undefined)?.method === 'POST'
      );
      expect(postCalls.length).toBeGreaterThan(0);
    });
  });

  it('API 호출 중에는 생성 버튼에 로딩 상태가 표시되고 비활성화된다', async () => {
    // API를 의도적으로 지연시켜 로딩 상태를 관찰
    const fetchMock = vi.fn().mockImplementation((url: string, options?: RequestInit) => {
      if (url.includes('/api/v1/experiments') && options?.method === 'POST') {
        return new Promise((resolve) =>
          setTimeout(
            () =>
              resolve({
                ok: true,
                status: 201,
                json: () => Promise.resolve({ status: 'success', data: MOCK_NEW_EXPERIMENT }),
              }),
            500
          )
        );
      }
      return Promise.resolve({
        ok: true,
        status: 200,
        json: () =>
          Promise.resolve({
            status: 'success',
            data: { experiments: MOCK_EXPERIMENTS, total: MOCK_EXPERIMENTS.length },
          }),
      });
    });
    vi.stubGlobal('fetch', fetchMock);

    const mod = await importModule<{ ExperimentSelector: React.FC }>(
      '@/components/m1/ExperimentSelector'
    );
    const Wrapper = createQueryWrapper();
    render(
      <Wrapper>
        <mod.ExperimentSelector />
      </Wrapper>
    );

    const input = screen.getByPlaceholderText(/실험/i);
    fireEvent.change(input, { target: { value: '새 실험' } });

    const button = screen.getByRole('button', { name: /생성/i });
    fireEvent.click(button);

    // 로딩 중 버튼이 비활성화되어야 함
    await waitFor(() => {
      expect(button).toBeDisabled();
    });
  });

  it('성공 시 실험 목록이 갱신되고 새 실험이 자동 선택된다', async () => {
    const updatedExperiments = [...MOCK_EXPERIMENTS, MOCK_NEW_EXPERIMENT];
    let callCount = 0;

    const fetchMock = vi.fn().mockImplementation((url: string, options?: RequestInit) => {
      if (url.includes('/api/v1/experiments') && options?.method === 'POST') {
        return Promise.resolve({
          ok: true,
          status: 201,
          json: () => Promise.resolve({ status: 'success', data: MOCK_NEW_EXPERIMENT }),
        });
      }
      if (url.includes('/api/v1/experiments')) {
        callCount++;
        const data = callCount > 1 ? updatedExperiments : MOCK_EXPERIMENTS;
        return Promise.resolve({
          ok: true,
          status: 200,
          json: () =>
            Promise.resolve({
              status: 'success',
              data: { experiments: data, total: data.length },
            }),
        });
      }
      return Promise.resolve({
        ok: true,
        status: 200,
        json: () => Promise.resolve({ status: 'success', data: null }),
      });
    });
    vi.stubGlobal('fetch', fetchMock);

    const mod = await importModule<{ ExperimentSelector: React.FC }>(
      '@/components/m1/ExperimentSelector'
    );
    const Wrapper = createQueryWrapper();
    render(
      <Wrapper>
        <mod.ExperimentSelector />
      </Wrapper>
    );

    // 이름 입력 후 생성
    const input = screen.getByPlaceholderText(/실험/i);
    fireEvent.change(input, { target: { value: '새 실험' } });
    const button = screen.getByRole('button', { name: /생성/i });
    fireEvent.click(button);

    // 새 실험이 목록에 나타나야 함
    await waitFor(() => {
      expect(screen.getByText(/새 실험/)).toBeDefined();
    });

    // m1Store에 새 실험 ID가 설정되었는지 확인
    const storeModule = await importModule<{
      useM1Store: { getState: () => { selectedExperimentId: string | null } };
    }>('@/lib/store/m1Store');
    expect(storeModule.useM1Store.getState().selectedExperimentId).toBe(MOCK_NEW_EXPERIMENT.id);
  });

  it('성공 시 성공 토스트("실험이 생성되었습니다")가 표시된다', async () => {
    const fetchMock = vi.fn().mockImplementation((url: string, options?: RequestInit) => {
      if (url.includes('/api/v1/experiments') && options?.method === 'POST') {
        return Promise.resolve({
          ok: true,
          status: 201,
          json: () => Promise.resolve({ status: 'success', data: MOCK_NEW_EXPERIMENT }),
        });
      }
      if (url.includes('/api/v1/experiments')) {
        return Promise.resolve({
          ok: true,
          status: 200,
          json: () =>
            Promise.resolve({
              status: 'success',
              data: { experiments: MOCK_EXPERIMENTS, total: MOCK_EXPERIMENTS.length },
            }),
        });
      }
      return Promise.resolve({
        ok: true,
        status: 200,
        json: () => Promise.resolve({ status: 'success', data: null }),
      });
    });
    vi.stubGlobal('fetch', fetchMock);

    const mod = await importModule<{ ExperimentSelector: React.FC }>(
      '@/components/m1/ExperimentSelector'
    );
    const Wrapper = createQueryWrapper();
    render(
      <Wrapper>
        <mod.ExperimentSelector />
      </Wrapper>
    );

    const input = screen.getByPlaceholderText(/실험/i);
    fireEvent.change(input, { target: { value: '새 실험' } });
    const button = screen.getByRole('button', { name: /생성/i });
    fireEvent.click(button);

    // 토스트 스토어에서 성공 메시지 확인
    const { useToastStore } = await importModule<{
      useToastStore: { getState: () => { toasts: Array<{ type: string; message: string }> } };
    }>('@/lib/hooks/useToast');

    await waitFor(() => {
      const { toasts } = useToastStore.getState();
      const successToast = toasts.find(
        (t) => t.type === 'success' && t.message.includes('실험이 생성되었습니다')
      );
      expect(successToast).toBeDefined();
    });
  });

  it('실패 시 에러 토스트가 표시된다', async () => {
    const fetchMock = vi.fn().mockImplementation((url: string, options?: RequestInit) => {
      if (url.includes('/api/v1/experiments') && options?.method === 'POST') {
        return Promise.resolve({
          ok: false,
          status: 500,
          json: () =>
            Promise.resolve({
              status: 'error',
              data: null,
              error: { code: 'CREATE_FAILED', message: '생성 실패', details: {} },
            }),
        });
      }
      if (url.includes('/api/v1/experiments')) {
        return Promise.resolve({
          ok: true,
          status: 200,
          json: () =>
            Promise.resolve({
              status: 'success',
              data: { experiments: MOCK_EXPERIMENTS, total: MOCK_EXPERIMENTS.length },
            }),
        });
      }
      return Promise.resolve({
        ok: true,
        status: 200,
        json: () => Promise.resolve({ status: 'success', data: null }),
      });
    });
    vi.stubGlobal('fetch', fetchMock);

    const mod = await importModule<{ ExperimentSelector: React.FC }>(
      '@/components/m1/ExperimentSelector'
    );
    const Wrapper = createQueryWrapper();
    render(
      <Wrapper>
        <mod.ExperimentSelector />
      </Wrapper>
    );

    const input = screen.getByPlaceholderText(/실험/i);
    fireEvent.change(input, { target: { value: '새 실험' } });
    const button = screen.getByRole('button', { name: /생성/i });
    fireEvent.click(button);

    const { useToastStore } = await importModule<{
      useToastStore: { getState: () => { toasts: Array<{ type: string; message: string }> } };
    }>('@/lib/hooks/useToast');

    await waitFor(() => {
      const { toasts } = useToastStore.getState();
      const errorToast = toasts.find((t) => t.type === 'error');
      expect(errorToast).toBeDefined();
    });
  });
});

// ============================================================
// AC-2: ExperimentSelector — 실험 선택
// ============================================================
describe('AC-2: ExperimentSelector — 실험 선택', () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it('listExperiments() API로 실험 목록을 로드하여 드롭다운에 표시한다', async () => {
    const fetchMock = mockFetchByUrl({
      '/api/v1/experiments': { experiments: MOCK_EXPERIMENTS, total: MOCK_EXPERIMENTS.length },
    });
    vi.stubGlobal('fetch', fetchMock);

    const mod = await importModule<{ ExperimentSelector: React.FC }>(
      '@/components/m1/ExperimentSelector'
    );
    const Wrapper = createQueryWrapper();
    render(
      <Wrapper>
        <mod.ExperimentSelector />
      </Wrapper>
    );

    await waitFor(() => {
      expect(screen.getByText(/실험 A/)).toBeDefined();
      expect(screen.getByText(/실험 B/)).toBeDefined();
    });
  });

  it('각 옵션은 "실험명 (ID 앞 8자)" 형태로 표시된다', async () => {
    const fetchMock = mockFetchByUrl({
      '/api/v1/experiments': { experiments: MOCK_EXPERIMENTS, total: MOCK_EXPERIMENTS.length },
    });
    vi.stubGlobal('fetch', fetchMock);

    const mod = await importModule<{ ExperimentSelector: React.FC }>(
      '@/components/m1/ExperimentSelector'
    );
    const Wrapper = createQueryWrapper();
    render(
      <Wrapper>
        <mod.ExperimentSelector />
      </Wrapper>
    );

    await waitFor(() => {
      // "실험 A (exp-1...)" 형태로 ID 앞 8자가 포함되어야 함
      const optionText = screen.getByText((content) =>
        content.includes('실험 A') && content.includes('exp-1')
      );
      expect(optionText).toBeDefined();
    });
  });

  it('드롭다운에서 실험을 선택하면 m1Store에 저장된다', async () => {
    const fetchMock = mockFetchByUrl({
      '/api/v1/experiments': { experiments: MOCK_EXPERIMENTS, total: MOCK_EXPERIMENTS.length },
    });
    vi.stubGlobal('fetch', fetchMock);

    const mod = await importModule<{ ExperimentSelector: React.FC }>(
      '@/components/m1/ExperimentSelector'
    );
    const Wrapper = createQueryWrapper();
    render(
      <Wrapper>
        <mod.ExperimentSelector />
      </Wrapper>
    );

    await waitFor(() => {
      expect(screen.getByText(/실험 A/)).toBeDefined();
    });

    // 드롭다운에서 실험 선택
    const select = screen.getByRole('combobox');
    fireEvent.change(select, { target: { value: 'exp-1' } });

    // m1Store 상태 확인
    const storeModule = await importModule<{
      useM1Store: { getState: () => { selectedExperimentId: string | null } };
    }>('@/lib/store/m1Store');
    expect(storeModule.useM1Store.getState().selectedExperimentId).toBe('exp-1');
  });

  it('로딩 중에는 드롭다운이 비활성화되고 LoadingSpinner가 표시된다', async () => {
    // 의도적으로 지연시켜 로딩 상태 관찰
    const fetchMock = vi.fn().mockImplementation((url: string) => {
      if (url.includes('/api/v1/experiments')) {
        return new Promise((resolve) =>
          setTimeout(
            () =>
              resolve({
                ok: true,
                status: 200,
                json: () =>
                  Promise.resolve({
                    status: 'success',
                    data: { experiments: MOCK_EXPERIMENTS, total: MOCK_EXPERIMENTS.length },
                  }),
              }),
            500
          )
        );
      }
      return Promise.resolve({
        ok: true,
        status: 200,
        json: () => Promise.resolve({ status: 'success', data: null }),
      });
    });
    vi.stubGlobal('fetch', fetchMock);

    const mod = await importModule<{ ExperimentSelector: React.FC }>(
      '@/components/m1/ExperimentSelector'
    );
    const Wrapper = createQueryWrapper();
    render(
      <Wrapper>
        <mod.ExperimentSelector />
      </Wrapper>
    );

    // 로딩 중 드롭다운이 비활성화되어야 함
    const select = screen.queryByRole('combobox');
    if (select) {
      expect(select).toBeDisabled();
    }

    // LoadingSpinner가 표시되어야 함
    expect(screen.getByRole('status') || screen.getByText(/로딩|loading/i)).toBeDefined();
  });

  it('실험이 없으면 EmptyState가 표시된다', async () => {
    const fetchMock = mockFetchByUrl({
      '/api/v1/experiments': { experiments: [], total: 0 },
    });
    vi.stubGlobal('fetch', fetchMock);

    const mod = await importModule<{ ExperimentSelector: React.FC }>(
      '@/components/m1/ExperimentSelector'
    );
    const Wrapper = createQueryWrapper();
    render(
      <Wrapper>
        <mod.ExperimentSelector />
      </Wrapper>
    );

    await waitFor(() => {
      expect(screen.getByText(/아직 실험이 없습니다/)).toBeDefined();
    });
  });

  it('로딩 실패 시 ErrorAlert가 표시되고 "재시도" 버튼이 동작한다', async () => {
    const fetchMock = mockFetchError('LOAD_FAILED', '실험 목록을 불러올 수 없습니다');
    vi.stubGlobal('fetch', fetchMock);

    const mod = await importModule<{ ExperimentSelector: React.FC }>(
      '@/components/m1/ExperimentSelector'
    );
    const Wrapper = createQueryWrapper();
    render(
      <Wrapper>
        <mod.ExperimentSelector />
      </Wrapper>
    );

    // ErrorAlert 표시 확인
    await waitFor(() => {
      const errorElement = screen.getByRole('alert') || screen.getByText(/오류|에러|실패/i);
      expect(errorElement).toBeDefined();
    });

    // 재시도 버튼 동작 확인
    const retryButton = screen.getByRole('button', { name: /재시도/i });
    expect(retryButton).toBeDefined();
    fireEvent.click(retryButton);

    // 재시도 시 API가 다시 호출되어야 함
    await waitFor(() => {
      expect(fetchMock.mock.calls.length).toBeGreaterThanOrEqual(2);
    });
  });
});

// ============================================================
// AC-3: TemplateManager — 템플릿 목록
// ============================================================
describe('AC-3: TemplateManager — 템플릿 목록', () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it('TemplateManager 파일이 존재한다', () => {
    expect(fileExists('components/m1/TemplateManager.tsx')).toBe(true);
  });

  it('listTemplates() API로 템플릿 목록을 DataTable로 표시한다', async () => {
    const fetchMock = mockFetchByUrl({
      '/api/v1/m1/templates': { templates: MOCK_TEMPLATES, total: MOCK_TEMPLATES.length },
    });
    vi.stubGlobal('fetch', fetchMock);

    const mod = await importModule<{ TemplateManager: React.FC }>(
      '@/components/m1/TemplateManager'
    );
    const Wrapper = createQueryWrapper();
    render(
      <Wrapper>
        <mod.TemplateManager />
      </Wrapper>
    );

    await waitFor(() => {
      expect(screen.getByText('qa')).toBeDefined();
      expect(screen.getByText('rag')).toBeDefined();
    });
  });

  it('테이블 컬럼: Agent 유형, 기본 여부, 생성일이 표시된다', async () => {
    const fetchMock = mockFetchByUrl({
      '/api/v1/m1/templates': { templates: MOCK_TEMPLATES, total: MOCK_TEMPLATES.length },
    });
    vi.stubGlobal('fetch', fetchMock);

    const mod = await importModule<{ TemplateManager: React.FC }>(
      '@/components/m1/TemplateManager'
    );
    const Wrapper = createQueryWrapper();
    render(
      <Wrapper>
        <mod.TemplateManager />
      </Wrapper>
    );

    await waitFor(() => {
      // 컬럼 헤더 확인
      expect(screen.getByText('Agent 유형')).toBeDefined();
      expect(screen.getByText('기본 여부')).toBeDefined();
      expect(screen.getByText('생성일')).toBeDefined();
    });
  });

  it('로딩 중에는 DataTable의 loading 상태(Skeleton 행)가 표시된다', async () => {
    // 지연시켜 로딩 상태 관찰
    const fetchMock = vi.fn().mockImplementation((url: string) => {
      if (url.includes('/api/v1/m1/templates')) {
        return new Promise((resolve) =>
          setTimeout(
            () =>
              resolve({
                ok: true,
                status: 200,
                json: () => Promise.resolve({ status: 'success', data: { templates: MOCK_TEMPLATES, total: MOCK_TEMPLATES.length } }),
              }),
            500
          )
        );
      }
      return Promise.resolve({
        ok: true,
        status: 200,
        json: () => Promise.resolve({ status: 'success', data: null }),
      });
    });
    vi.stubGlobal('fetch', fetchMock);

    const mod = await importModule<{ TemplateManager: React.FC }>(
      '@/components/m1/TemplateManager'
    );
    const Wrapper = createQueryWrapper();
    render(
      <Wrapper>
        <mod.TemplateManager />
      </Wrapper>
    );

    // Skeleton 또는 로딩 표시 확인
    const skeletons = document.querySelectorAll('[class*="skeleton"], [class*="animate-pulse"]');
    expect(skeletons.length).toBeGreaterThan(0);
  });

  it('템플릿이 없으면 EmptyState가 표시된다', async () => {
    const fetchMock = mockFetchByUrl({
      '/api/v1/m1/templates': { templates: [], total: 0 },
    });
    vi.stubGlobal('fetch', fetchMock);

    const mod = await importModule<{ TemplateManager: React.FC }>(
      '@/components/m1/TemplateManager'
    );
    const Wrapper = createQueryWrapper();
    render(
      <Wrapper>
        <mod.TemplateManager />
      </Wrapper>
    );

    await waitFor(() => {
      expect(screen.getByText(/템플릿이 없습니다/)).toBeDefined();
    });
  });
});

// ============================================================
// AC-4: TemplateManager — 템플릿 생성
// ============================================================
describe('AC-4: TemplateManager — 템플릿 생성', () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it('"템플릿 추가" 버튼이 표시된다', async () => {
    const fetchMock = mockFetchByUrl({
      '/api/v1/m1/templates': { templates: MOCK_TEMPLATES, total: MOCK_TEMPLATES.length },
    });
    vi.stubGlobal('fetch', fetchMock);

    const mod = await importModule<{ TemplateManager: React.FC }>(
      '@/components/m1/TemplateManager'
    );
    const Wrapper = createQueryWrapper();
    render(
      <Wrapper>
        <mod.TemplateManager />
      </Wrapper>
    );

    await waitFor(() => {
      const addButton = screen.getByRole('button', { name: /템플릿 추가/i });
      expect(addButton).toBeDefined();
    });
  });

  it('"템플릿 추가" 버튼 클릭 시 Dialog가 표시된다', async () => {
    const fetchMock = mockFetchByUrl({
      '/api/v1/m1/templates': { templates: MOCK_TEMPLATES, total: MOCK_TEMPLATES.length },
    });
    vi.stubGlobal('fetch', fetchMock);

    const mod = await importModule<{ TemplateManager: React.FC }>(
      '@/components/m1/TemplateManager'
    );
    const Wrapper = createQueryWrapper();
    render(
      <Wrapper>
        <mod.TemplateManager />
      </Wrapper>
    );

    await waitFor(() => {
      expect(screen.getByRole('button', { name: /템플릿 추가/i })).toBeDefined();
    });

    fireEvent.click(screen.getByRole('button', { name: /템플릿 추가/i }));

    await waitFor(() => {
      // Dialog가 열림 확인 (Dialog 제목 또는 role="dialog")
      expect(screen.getByRole('dialog') || screen.getByText(/새 템플릿/i)).toBeDefined();
    });
  });

  it('폼 필드: Agent 유형(필수)이 표시된다', async () => {
    const fetchMock = mockFetchByUrl({
      '/api/v1/m1/templates': { templates: MOCK_TEMPLATES, total: MOCK_TEMPLATES.length },
    });
    vi.stubGlobal('fetch', fetchMock);

    const mod = await importModule<{ TemplateManager: React.FC }>(
      '@/components/m1/TemplateManager'
    );
    const Wrapper = createQueryWrapper();
    render(
      <Wrapper>
        <mod.TemplateManager />
      </Wrapper>
    );

    await waitFor(() => {
      expect(screen.getByRole('button', { name: /템플릿 추가/i })).toBeDefined();
    });
    fireEvent.click(screen.getByRole('button', { name: /템플릿 추가/i }));

    await waitFor(() => {
      // Agent 유형 입력 필드 확인
      expect(
        screen.getByLabelText(/agent 유형/i) || document.querySelector('#template-agent-type')
      ).toBeDefined();
    });
  });

  it('이름이 비어있으면 저장 버튼이 비활성화된다', async () => {
    const fetchMock = mockFetchByUrl({
      '/api/v1/m1/templates': { templates: MOCK_TEMPLATES, total: MOCK_TEMPLATES.length },
    });
    vi.stubGlobal('fetch', fetchMock);

    const mod = await importModule<{ TemplateManager: React.FC }>(
      '@/components/m1/TemplateManager'
    );
    const Wrapper = createQueryWrapper();
    render(
      <Wrapper>
        <mod.TemplateManager />
      </Wrapper>
    );

    await waitFor(() => {
      expect(screen.getByRole('button', { name: /템플릿 추가/i })).toBeDefined();
    });
    fireEvent.click(screen.getByRole('button', { name: /템플릿 추가/i }));

    await waitFor(() => {
      const saveButton = screen.getByRole('button', { name: /저장/i });
      expect(saveButton).toBeDisabled();
    });
  });

  it('저장 클릭 시 createTemplate API를 호출하고 성공 시 Dialog가 닫히며 목록이 갱신된다', async () => {
    const fetchMock = vi.fn().mockImplementation((url: string, options?: RequestInit) => {
      if (url.includes('/api/v1/m1/templates') && options?.method === 'POST') {
        return Promise.resolve({
          ok: true,
          status: 201,
          json: () => Promise.resolve({ status: 'success', data: MOCK_NEW_TEMPLATE }),
        });
      }
      if (url.includes('/api/v1/m1/templates')) {
        return Promise.resolve({
          ok: true,
          status: 200,
          json: () => Promise.resolve({ status: 'success', data: { templates: MOCK_TEMPLATES, total: MOCK_TEMPLATES.length } }),
        });
      }
      return Promise.resolve({
        ok: true,
        status: 200,
        json: () => Promise.resolve({ status: 'success', data: null }),
      });
    });
    vi.stubGlobal('fetch', fetchMock);

    const mod = await importModule<{ TemplateManager: React.FC }>(
      '@/components/m1/TemplateManager'
    );
    const Wrapper = createQueryWrapper();
    render(
      <Wrapper>
        <mod.TemplateManager />
      </Wrapper>
    );

    await waitFor(() => {
      expect(screen.getByRole('button', { name: /템플릿 추가/i })).toBeDefined();
    });
    fireEvent.click(screen.getByRole('button', { name: /템플릿 추가/i }));

    await waitFor(() => {
      expect(screen.getByRole('dialog') || screen.getByText(/새 템플릿/i)).toBeDefined();
    });

    // Agent 유형 입력
    const agentTypeInput = screen.getByLabelText(/agent 유형/i) || document.querySelector('#template-agent-type')!;
    fireEvent.change(agentTypeInput, { target: { value: 'chat' } });

    // 저장 클릭
    const saveButton = screen.getByRole('button', { name: /저장/i });
    fireEvent.click(saveButton);

    // POST 호출 확인
    await waitFor(() => {
      const postCalls = fetchMock.mock.calls.filter(
        (call: any[]) =>
          (call[0] as string).includes('/api/v1/m1/templates') && (call[1] as RequestInit | undefined)?.method === 'POST'
      );
      expect(postCalls.length).toBeGreaterThan(0);
    });

    // Dialog가 닫힘 확인
    await waitFor(() => {
      expect(screen.queryByRole('dialog')).toBeNull();
    });
  });

  it('템플릿 생성 실패 시 에러 토스트가 표시된다', async () => {
    const fetchMock = vi.fn().mockImplementation((url: string, options?: RequestInit) => {
      if (url.includes('/api/v1/m1/templates') && options?.method === 'POST') {
        return Promise.resolve({
          ok: false,
          status: 500,
          json: () =>
            Promise.resolve({
              status: 'error',
              data: null,
              error: { code: 'CREATE_FAILED', message: '생성 실패', details: {} },
            }),
        });
      }
      if (url.includes('/api/v1/m1/templates')) {
        return Promise.resolve({
          ok: true,
          status: 200,
          json: () => Promise.resolve({ status: 'success', data: { templates: MOCK_TEMPLATES, total: MOCK_TEMPLATES.length } }),
        });
      }
      return Promise.resolve({
        ok: true,
        status: 200,
        json: () => Promise.resolve({ status: 'success', data: null }),
      });
    });
    vi.stubGlobal('fetch', fetchMock);

    const mod = await importModule<{ TemplateManager: React.FC }>(
      '@/components/m1/TemplateManager'
    );
    const Wrapper = createQueryWrapper();
    render(
      <Wrapper>
        <mod.TemplateManager />
      </Wrapper>
    );

    await waitFor(() => {
      expect(screen.getByRole('button', { name: /템플릿 추가/i })).toBeDefined();
    });
    fireEvent.click(screen.getByRole('button', { name: /템플릿 추가/i }));

    await waitFor(() => {
      expect(screen.getByRole('dialog') || screen.getByText(/새 템플릿/i)).toBeDefined();
    });

    const agentTypeInput = screen.getByLabelText(/agent 유형/i) || document.querySelector('#template-agent-type')!;
    fireEvent.change(agentTypeInput, { target: { value: 'fail-type' } });

    const saveButton = screen.getByRole('button', { name: /저장/i });
    fireEvent.click(saveButton);

    const { useToastStore } = await importModule<{
      useToastStore: { getState: () => { toasts: Array<{ type: string; message: string }> } };
    }>('@/lib/hooks/useToast');

    await waitFor(() => {
      const { toasts } = useToastStore.getState();
      const errorToast = toasts.find((t) => t.type === 'error');
      expect(errorToast).toBeDefined();
    });
  });
});

// ============================================================
// AC-5: TemplateManager — 템플릿 수정
// ============================================================
describe('AC-5: TemplateManager — 템플릿 수정', () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it('템플릿 행에 "수정" 버튼이 표시된다', async () => {
    const fetchMock = mockFetchByUrl({
      '/api/v1/m1/templates': { templates: MOCK_TEMPLATES, total: MOCK_TEMPLATES.length },
    });
    vi.stubGlobal('fetch', fetchMock);

    const mod = await importModule<{ TemplateManager: React.FC }>(
      '@/components/m1/TemplateManager'
    );
    const Wrapper = createQueryWrapper();
    render(
      <Wrapper>
        <mod.TemplateManager />
      </Wrapper>
    );

    await waitFor(() => {
      const editButtons = screen.getAllByRole('button', { name: /수정/i });
      expect(editButtons.length).toBeGreaterThan(0);
    });
  });

  it('"수정" 클릭 시 기존 데이터가 채워진 Dialog가 표시된다', async () => {
    const fetchMock = mockFetchByUrl({
      '/api/v1/m1/templates': { templates: MOCK_TEMPLATES, total: MOCK_TEMPLATES.length },
    });
    vi.stubGlobal('fetch', fetchMock);

    const mod = await importModule<{ TemplateManager: React.FC }>(
      '@/components/m1/TemplateManager'
    );
    const Wrapper = createQueryWrapper();
    render(
      <Wrapper>
        <mod.TemplateManager />
      </Wrapper>
    );

    await waitFor(() => {
      expect(screen.getAllByRole('button', { name: /수정/i }).length).toBeGreaterThan(0);
    });

    // 첫 번째 수정 버튼 클릭
    const editButtons = screen.getAllByRole('button', { name: /수정/i });
    fireEvent.click(editButtons[0]);

    await waitFor(() => {
      // Dialog에 기존 데이터가 채워져야 함
      const dialog = screen.getByRole('dialog');
      expect(dialog).toBeDefined();

      // 기존 템플릿의 agent_type이 입력 필드에 표시되어야 함
      const agentTypeInput = screen.getByDisplayValue('qa');
      expect(agentTypeInput).toBeDefined();
    });
  });

  it('수정 후 저장 시 updateTemplate API를 호출하고 성공하면 Dialog가 닫힌다', async () => {
    const updatedTemplate = { ...MOCK_TEMPLATES[0], agent_type: 'updated-qa' };

    const fetchMock = vi.fn().mockImplementation((url: string, options?: RequestInit) => {
      if (url.includes('/api/v1/m1/templates/tmpl-1') && options?.method === 'PUT') {
        return Promise.resolve({
          ok: true,
          status: 200,
          json: () => Promise.resolve({ status: 'success', data: updatedTemplate }),
        });
      }
      if (url.includes('/api/v1/m1/templates')) {
        return Promise.resolve({
          ok: true,
          status: 200,
          json: () => Promise.resolve({ status: 'success', data: { templates: MOCK_TEMPLATES, total: MOCK_TEMPLATES.length } }),
        });
      }
      return Promise.resolve({
        ok: true,
        status: 200,
        json: () => Promise.resolve({ status: 'success', data: null }),
      });
    });
    vi.stubGlobal('fetch', fetchMock);

    const mod = await importModule<{ TemplateManager: React.FC }>(
      '@/components/m1/TemplateManager'
    );
    const Wrapper = createQueryWrapper();
    render(
      <Wrapper>
        <mod.TemplateManager />
      </Wrapper>
    );

    await waitFor(() => {
      expect(screen.getAllByRole('button', { name: /수정/i }).length).toBeGreaterThan(0);
    });

    fireEvent.click(screen.getAllByRole('button', { name: /수정/i })[0]);

    await waitFor(() => {
      expect(screen.getByRole('dialog')).toBeDefined();
    });

    // agent_type 수정
    const agentTypeInput = screen.getByDisplayValue('qa');
    fireEvent.change(agentTypeInput, { target: { value: 'updated-qa' } });

    // 저장 클릭
    const saveButton = screen.getByRole('button', { name: /저장/i });
    fireEvent.click(saveButton);

    // PUT 호출 확인
    await waitFor(() => {
      const putCalls = fetchMock.mock.calls.filter(
        (call: any[]) =>
          (call[0] as string).includes('/api/v1/m1/templates') && (call[1] as RequestInit | undefined)?.method === 'PUT'
      );
      expect(putCalls.length).toBeGreaterThan(0);
    });

    // Dialog 닫힘 확인
    await waitFor(() => {
      expect(screen.queryByRole('dialog')).toBeNull();
    });
  });

  it('수정 실패 시 에러 토스트가 표시된다', async () => {
    const fetchMock = vi.fn().mockImplementation((url: string, options?: RequestInit) => {
      if (url.includes('/api/v1/m1/templates/tmpl-1') && options?.method === 'PUT') {
        return Promise.resolve({
          ok: false,
          status: 500,
          json: () =>
            Promise.resolve({
              status: 'error',
              data: null,
              error: { code: 'UPDATE_FAILED', message: '수정 실패', details: {} },
            }),
        });
      }
      if (url.includes('/api/v1/m1/templates')) {
        return Promise.resolve({
          ok: true,
          status: 200,
          json: () => Promise.resolve({ status: 'success', data: { templates: MOCK_TEMPLATES, total: MOCK_TEMPLATES.length } }),
        });
      }
      return Promise.resolve({
        ok: true,
        status: 200,
        json: () => Promise.resolve({ status: 'success', data: null }),
      });
    });
    vi.stubGlobal('fetch', fetchMock);

    const mod = await importModule<{ TemplateManager: React.FC }>(
      '@/components/m1/TemplateManager'
    );
    const Wrapper = createQueryWrapper();
    render(
      <Wrapper>
        <mod.TemplateManager />
      </Wrapper>
    );

    await waitFor(() => {
      expect(screen.getAllByRole('button', { name: /수정/i }).length).toBeGreaterThan(0);
    });

    fireEvent.click(screen.getAllByRole('button', { name: /수정/i })[0]);

    await waitFor(() => {
      expect(screen.getByRole('dialog')).toBeDefined();
    });

    const agentTypeInput = screen.getByDisplayValue('qa');
    fireEvent.change(agentTypeInput, { target: { value: '수정 시도' } });
    fireEvent.click(screen.getByRole('button', { name: /저장/i }));

    const { useToastStore } = await importModule<{
      useToastStore: { getState: () => { toasts: Array<{ type: string; message: string }> } };
    }>('@/lib/hooks/useToast');

    await waitFor(() => {
      const { toasts } = useToastStore.getState();
      const errorToast = toasts.find((t) => t.type === 'error');
      expect(errorToast).toBeDefined();
    });
  });
});

// ============================================================
// AC-6: TemplateManager — 템플릿 삭제
// ============================================================
describe('AC-6: TemplateManager — 템플릿 삭제', () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it('템플릿 행에 "삭제" 버튼이 표시된다', async () => {
    const fetchMock = mockFetchByUrl({
      '/api/v1/m1/templates': { templates: MOCK_TEMPLATES, total: MOCK_TEMPLATES.length },
    });
    vi.stubGlobal('fetch', fetchMock);

    const mod = await importModule<{ TemplateManager: React.FC }>(
      '@/components/m1/TemplateManager'
    );
    const Wrapper = createQueryWrapper();
    render(
      <Wrapper>
        <mod.TemplateManager />
      </Wrapper>
    );

    await waitFor(() => {
      const deleteButtons = screen.getAllByRole('button', { name: /삭제/i });
      expect(deleteButtons.length).toBeGreaterThan(0);
    });
  });

  it('"삭제" 클릭 시 ConfirmDialog가 표시되고 확인 메시지가 나타난다', async () => {
    const fetchMock = mockFetchByUrl({
      '/api/v1/m1/templates': { templates: MOCK_TEMPLATES, total: MOCK_TEMPLATES.length },
    });
    vi.stubGlobal('fetch', fetchMock);

    const mod = await importModule<{ TemplateManager: React.FC }>(
      '@/components/m1/TemplateManager'
    );
    const Wrapper = createQueryWrapper();
    render(
      <Wrapper>
        <mod.TemplateManager />
      </Wrapper>
    );

    await waitFor(() => {
      expect(screen.getAllByRole('button', { name: /삭제/i }).length).toBeGreaterThan(0);
    });

    fireEvent.click(screen.getAllByRole('button', { name: /삭제/i })[0]);

    await waitFor(() => {
      // ConfirmDialog 확인 메시지
      expect(screen.getByText(/이 템플릿을 삭제하시겠습니까/)).toBeDefined();
    });
  });

  it('확인 클릭 시 deleteTemplate API를 호출하고 성공 시 목록이 갱신된다', async () => {
    const fetchMock = vi.fn().mockImplementation((url: string, options?: RequestInit) => {
      if (url.includes('/api/v1/m1/templates/tmpl-1') && options?.method === 'DELETE') {
        return Promise.resolve({
          ok: true,
          status: 200,
          json: () => Promise.resolve({ status: 'success', data: null }),
        });
      }
      if (url.includes('/api/v1/m1/templates')) {
        return Promise.resolve({
          ok: true,
          status: 200,
          json: () => Promise.resolve({ status: 'success', data: { templates: MOCK_TEMPLATES, total: MOCK_TEMPLATES.length } }),
        });
      }
      return Promise.resolve({
        ok: true,
        status: 200,
        json: () => Promise.resolve({ status: 'success', data: null }),
      });
    });
    vi.stubGlobal('fetch', fetchMock);

    const mod = await importModule<{ TemplateManager: React.FC }>(
      '@/components/m1/TemplateManager'
    );
    const Wrapper = createQueryWrapper();
    render(
      <Wrapper>
        <mod.TemplateManager />
      </Wrapper>
    );

    await waitFor(() => {
      expect(screen.getAllByRole('button', { name: /삭제/i }).length).toBeGreaterThan(0);
    });

    fireEvent.click(screen.getAllByRole('button', { name: /삭제/i })[0]);

    await waitFor(() => {
      expect(screen.getByText(/이 템플릿을 삭제하시겠습니까/)).toBeDefined();
    });

    // ConfirmDialog의 확인 버튼 클릭
    const confirmButton = screen.getByRole('button', { name: /확인|삭제 확인/i });
    fireEvent.click(confirmButton);

    // DELETE 호출 확인
    await waitFor(() => {
      const deleteCalls = fetchMock.mock.calls.filter(
        (call: any[]) =>
          (call[0] as string).includes('/api/v1/m1/templates') && (call[1] as RequestInit | undefined)?.method === 'DELETE'
      );
      expect(deleteCalls.length).toBeGreaterThan(0);
    });
  });

  it('삭제 성공 시 성공 토스트("템플릿이 삭제되었습니다")가 표시된다', async () => {
    const fetchMock = vi.fn().mockImplementation((url: string, options?: RequestInit) => {
      if (url.includes('/api/v1/m1/templates/tmpl-1') && options?.method === 'DELETE') {
        return Promise.resolve({
          ok: true,
          status: 200,
          json: () => Promise.resolve({ status: 'success', data: null }),
        });
      }
      if (url.includes('/api/v1/m1/templates')) {
        return Promise.resolve({
          ok: true,
          status: 200,
          json: () => Promise.resolve({ status: 'success', data: { templates: MOCK_TEMPLATES, total: MOCK_TEMPLATES.length } }),
        });
      }
      return Promise.resolve({
        ok: true,
        status: 200,
        json: () => Promise.resolve({ status: 'success', data: null }),
      });
    });
    vi.stubGlobal('fetch', fetchMock);

    const mod = await importModule<{ TemplateManager: React.FC }>(
      '@/components/m1/TemplateManager'
    );
    const Wrapper = createQueryWrapper();
    render(
      <Wrapper>
        <mod.TemplateManager />
      </Wrapper>
    );

    await waitFor(() => {
      expect(screen.getAllByRole('button', { name: /삭제/i }).length).toBeGreaterThan(0);
    });

    fireEvent.click(screen.getAllByRole('button', { name: /삭제/i })[0]);

    await waitFor(() => {
      expect(screen.getByText(/이 템플릿을 삭제하시겠습니까/)).toBeDefined();
    });

    const confirmButton = screen.getByRole('button', { name: /확인|삭제 확인/i });
    fireEvent.click(confirmButton);

    const { useToastStore } = await importModule<{
      useToastStore: { getState: () => { toasts: Array<{ type: string; message: string }> } };
    }>('@/lib/hooks/useToast');

    await waitFor(() => {
      const { toasts } = useToastStore.getState();
      const successToast = toasts.find(
        (t) => t.type === 'success' && t.message.includes('템플릿이 삭제되었습니다')
      );
      expect(successToast).toBeDefined();
    });
  });

  it('삭제 실패 시 에러 토스트가 표시된다', async () => {
    const fetchMock = vi.fn().mockImplementation((url: string, options?: RequestInit) => {
      if (url.includes('/api/v1/m1/templates/tmpl-1') && options?.method === 'DELETE') {
        return Promise.resolve({
          ok: false,
          status: 500,
          json: () =>
            Promise.resolve({
              status: 'error',
              data: null,
              error: { code: 'DELETE_FAILED', message: '삭제 실패', details: {} },
            }),
        });
      }
      if (url.includes('/api/v1/m1/templates')) {
        return Promise.resolve({
          ok: true,
          status: 200,
          json: () => Promise.resolve({ status: 'success', data: { templates: MOCK_TEMPLATES, total: MOCK_TEMPLATES.length } }),
        });
      }
      return Promise.resolve({
        ok: true,
        status: 200,
        json: () => Promise.resolve({ status: 'success', data: null }),
      });
    });
    vi.stubGlobal('fetch', fetchMock);

    const mod = await importModule<{ TemplateManager: React.FC }>(
      '@/components/m1/TemplateManager'
    );
    const Wrapper = createQueryWrapper();
    render(
      <Wrapper>
        <mod.TemplateManager />
      </Wrapper>
    );

    await waitFor(() => {
      expect(screen.getAllByRole('button', { name: /삭제/i }).length).toBeGreaterThan(0);
    });

    fireEvent.click(screen.getAllByRole('button', { name: /삭제/i })[0]);

    await waitFor(() => {
      expect(screen.getByText(/이 템플릿을 삭제하시겠습니까/)).toBeDefined();
    });

    const confirmButton = screen.getByRole('button', { name: /확인|삭제 확인/i });
    fireEvent.click(confirmButton);

    const { useToastStore } = await importModule<{
      useToastStore: { getState: () => { toasts: Array<{ type: string; message: string }> } };
    }>('@/lib/hooks/useToast');

    await waitFor(() => {
      const { toasts } = useToastStore.getState();
      const errorToast = toasts.find((t) => t.type === 'error');
      expect(errorToast).toBeDefined();
    });
  });

  it('삭제 중에는 ConfirmDialog의 확인 버튼에 로딩 상태가 표시된다', async () => {
    // 삭제 API를 지연시켜 로딩 상태 관찰
    const fetchMock = vi.fn().mockImplementation((url: string, options?: RequestInit) => {
      if (url.includes('/api/v1/m1/templates/tmpl-1') && options?.method === 'DELETE') {
        return new Promise((resolve) =>
          setTimeout(
            () =>
              resolve({
                ok: true,
                status: 200,
                json: () => Promise.resolve({ status: 'success', data: null }),
              }),
            500
          )
        );
      }
      if (url.includes('/api/v1/m1/templates')) {
        return Promise.resolve({
          ok: true,
          status: 200,
          json: () => Promise.resolve({ status: 'success', data: { templates: MOCK_TEMPLATES, total: MOCK_TEMPLATES.length } }),
        });
      }
      return Promise.resolve({
        ok: true,
        status: 200,
        json: () => Promise.resolve({ status: 'success', data: null }),
      });
    });
    vi.stubGlobal('fetch', fetchMock);

    const mod = await importModule<{ TemplateManager: React.FC }>(
      '@/components/m1/TemplateManager'
    );
    const Wrapper = createQueryWrapper();
    render(
      <Wrapper>
        <mod.TemplateManager />
      </Wrapper>
    );

    await waitFor(() => {
      expect(screen.getAllByRole('button', { name: /삭제/i }).length).toBeGreaterThan(0);
    });

    fireEvent.click(screen.getAllByRole('button', { name: /삭제/i })[0]);

    await waitFor(() => {
      expect(screen.getByText(/이 템플릿을 삭제하시겠습니까/)).toBeDefined();
    });

    const confirmButton = screen.getByRole('button', { name: /확인|삭제 확인/i });
    fireEvent.click(confirmButton);

    // 확인 버튼이 비활성화되거나 로딩 상태여야 함
    await waitFor(() => {
      expect(confirmButton).toBeDisabled();
    });
  });
});

// ============================================================
// AC-7: m1Store — M1 상태 관리
// ============================================================
describe('AC-7: m1Store — M1 상태 관리', () => {
  it('m1Store 파일이 존재한다', () => {
    expect(fileExists('lib/store/m1Store.ts')).toBe(true);
  });

  it('selectedExperimentId 초기값은 null이다', async () => {
    const mod = await importModule<{
      useM1Store: { getState: () => { selectedExperimentId: string | null } };
    }>('@/lib/store/m1Store');

    expect(mod.useM1Store.getState().selectedExperimentId).toBeNull();
  });

  it('setSelectedExperimentId(id)로 실험 ID를 설정할 수 있다', async () => {
    const mod = await importModule<{
      useM1Store: {
        getState: () => {
          selectedExperimentId: string | null;
          setSelectedExperimentId: (id: string) => void;
        };
      };
    }>('@/lib/store/m1Store');

    act(() => {
      mod.useM1Store.getState().setSelectedExperimentId('exp-123');
    });

    expect(mod.useM1Store.getState().selectedExperimentId).toBe('exp-123');
  });

  it('clearSelectedExperimentId()로 실험 ID를 null로 초기화할 수 있다', async () => {
    const mod = await importModule<{
      useM1Store: {
        getState: () => {
          selectedExperimentId: string | null;
          setSelectedExperimentId: (id: string) => void;
          clearSelectedExperimentId: () => void;
        };
      };
    }>('@/lib/store/m1Store');

    // 먼저 ID를 설정하고
    act(() => {
      mod.useM1Store.getState().setSelectedExperimentId('exp-456');
    });
    expect(mod.useM1Store.getState().selectedExperimentId).toBe('exp-456');

    // 초기화
    act(() => {
      mod.useM1Store.getState().clearSelectedExperimentId();
    });
    expect(mod.useM1Store.getState().selectedExperimentId).toBeNull();
  });

  it('스토어를 renderHook으로 사용할 수 있다', async () => {
    const mod = await importModule<{
      useM1Store: () => {
        selectedExperimentId: string | null;
        setSelectedExperimentId: (id: string) => void;
        clearSelectedExperimentId: () => void;
      };
    }>('@/lib/store/m1Store');

    const { result } = renderHook(() => mod.useM1Store());

    expect(result.current.selectedExperimentId).toBeNull();

    act(() => {
      result.current.setSelectedExperimentId('exp-789');
    });

    expect(result.current.selectedExperimentId).toBe('exp-789');
  });
});

// ============================================================
// AC-8: 페이지 레이아웃
// ============================================================
describe('AC-8: 페이지 레이아웃', () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it('data-generation/page.tsx 파일이 존재한다', () => {
    expect(fileExists('app/data-generation/page.tsx')).toBe(true);
  });

  it('PageHeader("데이터 생성 (M1)")가 최상단에 표시된다', async () => {
    const fetchMock = mockFetchByUrl({
      '/api/v1/experiments': { experiments: MOCK_EXPERIMENTS, total: MOCK_EXPERIMENTS.length },
      '/api/v1/m1/templates': { templates: MOCK_TEMPLATES, total: MOCK_TEMPLATES.length },
    });
    vi.stubGlobal('fetch', fetchMock);

    const mod = await importModule<{ default: React.FC }>(
      '@/app/data-generation/page'
    );
    const Wrapper = createQueryWrapper();
    render(
      <Wrapper>
        <mod.default />
      </Wrapper>
    );

    await waitFor(() => {
      expect(screen.getByText('데이터 생성 (M1)')).toBeDefined();
    });
  });

  it('PageHeader의 설명 "합성 테스트 데이터를 생성하고 관리합니다."가 표시된다', async () => {
    const fetchMock = mockFetchByUrl({
      '/api/v1/experiments': { experiments: MOCK_EXPERIMENTS, total: MOCK_EXPERIMENTS.length },
      '/api/v1/m1/templates': { templates: MOCK_TEMPLATES, total: MOCK_TEMPLATES.length },
    });
    vi.stubGlobal('fetch', fetchMock);

    const mod = await importModule<{ default: React.FC }>(
      '@/app/data-generation/page'
    );
    const Wrapper = createQueryWrapper();
    render(
      <Wrapper>
        <mod.default />
      </Wrapper>
    );

    await waitFor(() => {
      expect(screen.getByText('합성 테스트 데이터를 생성하고 관리합니다.')).toBeDefined();
    });
  });

  it('ExperimentSelector가 상단에 배치된다', async () => {
    const fetchMock = mockFetchByUrl({
      '/api/v1/experiments': { experiments: MOCK_EXPERIMENTS, total: MOCK_EXPERIMENTS.length },
      '/api/v1/m1/templates': { templates: MOCK_TEMPLATES, total: MOCK_TEMPLATES.length },
    });
    vi.stubGlobal('fetch', fetchMock);

    const mod = await importModule<{ default: React.FC }>(
      '@/app/data-generation/page'
    );
    const Wrapper = createQueryWrapper();
    render(
      <Wrapper>
        <mod.default />
      </Wrapper>
    );

    // ExperimentSelector의 존재 확인 (실험 목록이 표시됨)
    await waitFor(() => {
      expect(screen.getByText(/실험 A/)).toBeDefined();
    });
  });

  it('실험이 선택되지 않으면 TemplateManager 영역에 안내 메시지가 표시된다', async () => {
    const fetchMock = mockFetchByUrl({
      '/api/v1/experiments': { experiments: MOCK_EXPERIMENTS, total: MOCK_EXPERIMENTS.length },
      '/api/v1/m1/templates': { templates: MOCK_TEMPLATES, total: MOCK_TEMPLATES.length },
    });
    vi.stubGlobal('fetch', fetchMock);

    // m1Store 초기화 (실험 선택 해제)
    try {
      const storeModule = await importModule<{
        useM1Store: { getState: () => { clearSelectedExperimentId: () => void } };
      }>('@/lib/store/m1Store');
      storeModule.useM1Store.getState().clearSelectedExperimentId();
    } catch {
      // 스토어가 없으면 무시 (RED phase)
    }

    const mod = await importModule<{ default: React.FC }>(
      '@/app/data-generation/page'
    );
    const Wrapper = createQueryWrapper();
    render(
      <Wrapper>
        <mod.default />
      </Wrapper>
    );

    await waitFor(() => {
      // 실험 미선택 시 안내 메시지가 표시되어야 함
      const message = screen.getByText(/실험을 선택/i);
      expect(message).toBeDefined();
    });
  });

  it('실험이 선택되면 TemplateManager가 아래에 표시된다', async () => {
    const fetchMock = mockFetchByUrl({
      '/api/v1/experiments': { experiments: MOCK_EXPERIMENTS, total: MOCK_EXPERIMENTS.length },
      '/api/v1/m1/templates': { templates: MOCK_TEMPLATES, total: MOCK_TEMPLATES.length },
    });
    vi.stubGlobal('fetch', fetchMock);

    // m1Store에서 실험 선택
    try {
      const storeModule = await importModule<{
        useM1Store: { getState: () => { setSelectedExperimentId: (id: string) => void } };
      }>('@/lib/store/m1Store');
      storeModule.useM1Store.getState().setSelectedExperimentId('exp-1');
    } catch {
      // 스토어가 없으면 무시 (RED phase)
    }

    const mod = await importModule<{ default: React.FC }>(
      '@/app/data-generation/page'
    );
    const Wrapper = createQueryWrapper();
    render(
      <Wrapper>
        <mod.default />
      </Wrapper>
    );

    // TemplateManager가 표시되어야 함 (템플릿 목록이 보임)
    await waitFor(() => {
      expect(screen.getAllByText('qa').length).toBeGreaterThan(0);
      expect(screen.getAllByText('rag').length).toBeGreaterThan(0);
    });
  });
});

// ============================================================
// 보조: formatters.ts 존재 확인
// ============================================================
describe('보조: formatters.ts 유틸 파일', () => {
  it('formatters.ts 파일이 존재한다', () => {
    expect(fileExists('lib/utils/formatters.ts')).toBe(true);
  });

  it('formatDate 함수가 export된다', async () => {
    const mod = await importModule<{ formatDate: (iso: string) => string }>(
      '@/lib/utils/formatters'
    );
    expect(typeof mod.formatDate).toBe('function');
  });

  it('formatDate가 ISO 문자열을 한국어 날짜 형식으로 변환한다', async () => {
    const mod = await importModule<{ formatDate: (iso: string) => string }>(
      '@/lib/utils/formatters'
    );
    const result = mod.formatDate('2026-03-15T10:30:00Z');
    // 한국어 형식이어야 함 (예: "2026. 03. 15. 19:30" 등)
    expect(result).toMatch(/2026/);
    expect(result.length).toBeGreaterThan(0);
  });
});
