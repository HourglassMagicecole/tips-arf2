/**
 * FE-3.2: 데이터 생성 + 결과 테이블 — ATDD 인수 테스트
 *
 * TDD RED PHASE: 모든 테스트는 구현 전이므로 실패해야 정상입니다.
 * 구현 완료 후 하나씩 GREEN으로 전환하세요.
 *
 * 테스트 프레임워크: Vitest + @testing-library/react + jsdom
 * 실행: cd web && npx vitest run __tests__/acceptance/fe-3.2.test.tsx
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
  return vi.fn().mockImplementation((url: string, options?: RequestInit) => {
    for (const [pattern, data] of Object.entries(handlers)) {
      if (url.includes(pattern)) {
        if (typeof data === 'function') {
          return (data as (url: string, options?: RequestInit) => unknown)(url, options);
        }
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

const MOCK_TEST_CASES = [
  {
    id: 'tc-1',
    question: '서비스 가입 절차를 설명해주세요.',
    expected_answer: '1단계: 회원가입',
    difficulty: 'easy',
    category: 'general',
    gold_label: 'PASSED' as const,
    context: ['가입 안내 문서'],
    retrieval_gt: [],
    created_at: '2026-03-15T00:00:00Z',
  },
  {
    id: 'tc-2',
    question: 'API 인증 방법은?',
    expected_answer: 'Bearer 토큰 사용',
    difficulty: 'medium',
    category: 'technical',
    gold_label: 'PASSED' as const,
    context: ['API 문서'],
    retrieval_gt: [],
    created_at: '2026-03-15T00:00:00Z',
  },
  {
    id: 'tc-3',
    question: '성능 최적화 방법을 알려주세요.',
    expected_answer: '',
    difficulty: 'hard',
    category: 'advanced',
    gold_label: 'PASSED' as const,
    context: [],
    retrieval_gt: [],
    created_at: '2026-03-15T00:00:00Z',
  },
];

// 백엔드 형식 (중첩 구조) — generateTestCases API가 변환하여 MOCK_TEST_CASES 형식으로 반환
const MOCK_BACKEND_TEST_CASES = [
  {
    id: 'tc-1',
    input: { query: '서비스 가입 절차를 설명해주세요.', context: ['가입 안내 문서'] },
    expected_output: { response: '1단계: 회원가입', retrieval_gt: [] },
    metadata: { difficulty: 'easy', agent_type: 'general' },
    validation_status: 'PENDING',
  },
  {
    id: 'tc-2',
    input: { query: 'API 인증 방법은?', context: ['API 문서'] },
    expected_output: { response: 'Bearer 토큰 사용', retrieval_gt: [] },
    metadata: { difficulty: 'medium', agent_type: 'technical' },
    validation_status: 'PENDING',
  },
  {
    id: 'tc-3',
    input: { query: '성능 최적화 방법을 알려주세요.', context: [] },
    expected_output: { response: '', retrieval_gt: [] },
    metadata: { difficulty: 'hard', agent_type: 'advanced' },
    validation_status: 'PENDING',
  },
];

const MOCK_BENCHMARK_RESULT = {
  precision: 0.85,
  recall: 0.9,
  f1: 0.87,
  meets_nfr: true,
  total: 10,
  true_positive: 8,
  false_positive: 1,
  true_negative: 0,
  false_negative: 1,
  predicted_labels: ['PASSED', 'PASSED', 'FAILED'],
};

const MOCK_TRANSFER_RESPONSE = {
  suite_id: 'suite-1',
  artifact_path: '/data/suite-1.json',
  total_received: 3,
  total_passed: 3,
  total_excluded: 0,
};

// ============================================================
// AC-7: m1Store 확장
// ============================================================
describe('AC-7: m1Store 확장', () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it('m1Store 파일이 존재한다', () => {
    expect(fileExists('lib/store/m1Store.ts')).toBe(true);
  });

  it('testCases 상태와 setTestCases/clearTestCases 액션이 존재한다', async () => {
    const mod = await importModule<{
      useM1Store: {
        getState: () => {
          testCases: unknown[];
          setTestCases: (cases: unknown[]) => void;
          clearTestCases: () => void;
        };
      };
    }>('@/lib/store/m1Store');

    const state = mod.useM1Store.getState();
    expect(state.testCases).toBeDefined();
    expect(Array.isArray(state.testCases)).toBe(true);
    expect(typeof state.setTestCases).toBe('function');
    expect(typeof state.clearTestCases).toBe('function');
  });

  it('updateTestCaseGoldLabel 액션이 개별 골드 레이블을 수정한다', async () => {
    const mod = await importModule<{
      useM1Store: {
        getState: () => {
          testCases: Array<{ id: string; expected_answer: string }>;
          setTestCases: (cases: unknown[]) => void;
          updateTestCaseGoldLabel: (id: string, goldLabel: string) => void;
        };
      };
    }>('@/lib/store/m1Store');

    // 테스트케이스 설정
    act(() => {
      mod.useM1Store.getState().setTestCases(MOCK_TEST_CASES);
    });

    // 골드 레이블 수정
    act(() => {
      mod.useM1Store.getState().updateTestCaseGoldLabel('tc-1', 'PASSED');
    });

    const updated = mod.useM1Store.getState().testCases.find((tc) => tc.id === 'tc-1');
    expect(updated?.gold_label).toBe('PASSED');
  });

  it('uploadedFiles 상태와 addUploadedFile/clearUploadedFiles 액션이 존재한다', async () => {
    const mod = await importModule<{
      useM1Store: {
        getState: () => {
          uploadedFiles: Array<{ name: string; s3_path: string }>;
          addUploadedFile: (file: { name: string; s3_path: string }) => void;
          clearUploadedFiles: () => void;
        };
      };
    }>('@/lib/store/m1Store');

    const state = mod.useM1Store.getState();
    expect(state.uploadedFiles).toBeDefined();
    expect(Array.isArray(state.uploadedFiles)).toBe(true);
    expect(typeof state.addUploadedFile).toBe('function');
    expect(typeof state.clearUploadedFiles).toBe('function');
  });

  it('addUploadedFile이 파일을 목록에 추가한다', async () => {
    const mod = await importModule<{
      useM1Store: {
        getState: () => {
          uploadedFiles: Array<{ name: string; s3_path: string }>;
          addUploadedFile: (file: { name: string; s3_path: string }) => void;
          clearUploadedFiles: () => void;
        };
      };
    }>('@/lib/store/m1Store');

    act(() => {
      mod.useM1Store.getState().clearUploadedFiles();
    });

    act(() => {
      mod.useM1Store.getState().addUploadedFile({ name: 'test.txt', s3_path: 's3://bucket/test.txt' });
    });

    expect(mod.useM1Store.getState().uploadedFiles).toHaveLength(1);
    expect(mod.useM1Store.getState().uploadedFiles[0].name).toBe('test.txt');
  });

  it('benchmarkResult 상태와 setBenchmarkResult/clearBenchmarkResult 액션이 존재한다', async () => {
    const mod = await importModule<{
      useM1Store: {
        getState: () => {
          benchmarkResult: unknown | null;
          setBenchmarkResult: (result: unknown) => void;
          clearBenchmarkResult: () => void;
        };
      };
    }>('@/lib/store/m1Store');

    const state = mod.useM1Store.getState();
    expect('benchmarkResult' in state).toBe(true);
    expect(typeof state.setBenchmarkResult).toBe('function');
    expect(typeof state.clearBenchmarkResult).toBe('function');
  });

  it('setSelectedExperimentId 호출 시 모든 캐시 상태가 초기화된다', async () => {
    const mod = await importModule<{
      useM1Store: {
        getState: () => {
          testCases: unknown[];
          uploadedFiles: unknown[];
          benchmarkResult: unknown | null;
          setTestCases: (cases: unknown[]) => void;
          addUploadedFile: (file: { name: string; s3_path: string }) => void;
          setBenchmarkResult: (result: unknown) => void;
          setSelectedExperimentId: (id: string) => void;
        };
      };
    }>('@/lib/store/m1Store');

    // 상태 설정
    act(() => {
      mod.useM1Store.getState().setTestCases(MOCK_TEST_CASES);
      mod.useM1Store.getState().addUploadedFile({ name: 'test.txt', s3_path: 's3://bucket/test.txt' });
      mod.useM1Store.getState().setBenchmarkResult(MOCK_BENCHMARK_RESULT);
    });

    // 실험 전환
    act(() => {
      mod.useM1Store.getState().setSelectedExperimentId('new-exp');
    });

    const state = mod.useM1Store.getState();
    expect(state.testCases).toHaveLength(0);
    expect(state.uploadedFiles).toHaveLength(0);
    expect(state.benchmarkResult).toBeNull();
  });
});

// ============================================================
// AC-1: SeedDataUploader — 시드 데이터 파일 업로드
// ============================================================
describe('AC-1: SeedDataUploader — 시드 데이터 파일 업로드', () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it('SeedDataUploader 파일이 존재한다', () => {
    expect(fileExists('components/m1/SeedDataUploader.tsx')).toBe(true);
  });

  it('파일 업로드 영역이 렌더링된다', async () => {
    // m1Store에 실험 선택 상태 설정
    const storeModule = await importModule<{
      useM1Store: { getState: () => { setSelectedExperimentId: (id: string) => void } };
    }>('@/lib/store/m1Store');
    act(() => {
      storeModule.useM1Store.getState().setSelectedExperimentId('exp-1');
    });

    const fetchMock = mockFetchByUrl({});
    vi.stubGlobal('fetch', fetchMock);

    const mod = await importModule<{ SeedDataUploader: React.FC }>(
      '@/components/m1/SeedDataUploader'
    );
    const Wrapper = createQueryWrapper();
    render(
      <Wrapper>
        <mod.SeedDataUploader />
      </Wrapper>
    );

    // 드래그앤드롭 또는 파일 선택 영역이 존재
    const fileInput = document.querySelector('input[type="file"]');
    expect(fileInput).toBeDefined();
    expect(fileInput).not.toBeNull();
  });

  it('txt/pdf/md/json 확장자만 허용한다', async () => {
    const storeModule = await importModule<{
      useM1Store: { getState: () => { setSelectedExperimentId: (id: string) => void } };
    }>('@/lib/store/m1Store');
    act(() => {
      storeModule.useM1Store.getState().setSelectedExperimentId('exp-1');
    });

    vi.stubGlobal('fetch', mockFetchByUrl({}));

    const mod = await importModule<{ SeedDataUploader: React.FC }>(
      '@/components/m1/SeedDataUploader'
    );
    const Wrapper = createQueryWrapper();
    render(
      <Wrapper>
        <mod.SeedDataUploader />
      </Wrapper>
    );

    const fileInput = document.querySelector('input[type="file"]') as HTMLInputElement;
    expect(fileInput).not.toBeNull();
    // accept 속성 확인
    expect(fileInput.accept).toMatch(/\.txt/);
    expect(fileInput.accept).toMatch(/\.pdf/);
    expect(fileInput.accept).toMatch(/\.md/);
    expect(fileInput.accept).toMatch(/\.json/);
  });

  it('동일 파일명의 중복 업로드가 방지된다', async () => {
    const storeModule = await importModule<{
      useM1Store: {
        getState: () => {
          setSelectedExperimentId: (id: string) => void;
          addUploadedFile: (file: { name: string; s3_path: string }) => void;
          uploadedFiles: Array<{ name: string; s3_path: string }>;
          clearUploadedFiles: () => void;
        };
      };
    }>('@/lib/store/m1Store');

    act(() => {
      storeModule.useM1Store.getState().clearUploadedFiles();
      storeModule.useM1Store.getState().setSelectedExperimentId('exp-1');
      storeModule.useM1Store.getState().addUploadedFile({ name: 'existing.txt', s3_path: 's3://bucket/existing.txt' });
    });

    const fetchMock = mockFetchResponse({ s3_path: 's3://bucket/existing.txt' });
    vi.stubGlobal('fetch', fetchMock);

    const mod = await importModule<{ SeedDataUploader: React.FC }>(
      '@/components/m1/SeedDataUploader'
    );
    const Wrapper = createQueryWrapper();
    render(
      <Wrapper>
        <mod.SeedDataUploader />
      </Wrapper>
    );

    // 동일 파일명 업로드 시도
    const file = new File(['content'], 'existing.txt', { type: 'text/plain' });
    const fileInput = document.querySelector('input[type="file"]') as HTMLInputElement;
    fireEvent.change(fileInput, { target: { files: [file] } });

    // API가 호출되지 않아야 함 (중복 방지)
    await waitFor(() => {
      const postCalls = fetchMock.mock.calls.filter(
        (call: unknown[]) => (call[1] as RequestInit | undefined)?.method === 'POST'
      );
      expect(postCalls.length).toBe(0);
    });
  });

  it('파일 업로드 시 uploadSeedData API를 호출하고 성공 시 파일 목록이 갱신된다', async () => {
    const storeModule = await importModule<{
      useM1Store: {
        getState: () => {
          setSelectedExperimentId: (id: string) => void;
          clearUploadedFiles: () => void;
          uploadedFiles: Array<{ name: string; s3_path: string }>;
        };
      };
    }>('@/lib/store/m1Store');

    act(() => {
      storeModule.useM1Store.getState().clearUploadedFiles();
      storeModule.useM1Store.getState().setSelectedExperimentId('exp-1');
    });

    const fetchMock = vi.fn().mockImplementation((url: string, options?: RequestInit) => {
      if (url.includes('/api/v1/m1/seed-data') && options?.method === 'POST') {
        return Promise.resolve({
          ok: true,
          status: 200,
          json: () => Promise.resolve({ status: 'success', data: { s3_path: 's3://bucket/new-file.txt' } }),
        });
      }
      return Promise.resolve({
        ok: true,
        status: 200,
        json: () => Promise.resolve({ status: 'success', data: null }),
      });
    });
    vi.stubGlobal('fetch', fetchMock);

    const mod = await importModule<{ SeedDataUploader: React.FC }>(
      '@/components/m1/SeedDataUploader'
    );
    const Wrapper = createQueryWrapper();
    render(
      <Wrapper>
        <mod.SeedDataUploader />
      </Wrapper>
    );

    // 파일 업로드
    const file = new File(['content'], 'new-file.txt', { type: 'text/plain' });
    const fileInput = document.querySelector('input[type="file"]') as HTMLInputElement;
    fireEvent.change(fileInput, { target: { files: [file] } });

    // API 호출 확인
    await waitFor(() => {
      const postCalls = fetchMock.mock.calls.filter(
        (call: unknown[]) =>
          (call[0] as string).includes('/api/v1/m1/seed-data') &&
          (call[1] as RequestInit | undefined)?.method === 'POST'
      );
      expect(postCalls.length).toBeGreaterThan(0);
    });

    // Content-Type 헤더가 직접 설정되지 않았는지 확인 (FormData는 브라우저가 자동 설정)
    await waitFor(() => {
      const postCalls = fetchMock.mock.calls.filter(
        (call: unknown[]) =>
          (call[0] as string).includes('/api/v1/m1/seed-data') &&
          (call[1] as RequestInit | undefined)?.method === 'POST'
      );
      if (postCalls.length > 0) {
        const headers = (postCalls[0][1] as RequestInit)?.headers as Record<string, string> | undefined;
        // Content-Type이 명시적으로 설정되지 않아야 함
        expect(headers?.['Content-Type']).toBeUndefined();
      }
    });

    // m1Store에 파일이 추가되었는지 확인
    await waitFor(() => {
      const files = storeModule.useM1Store.getState().uploadedFiles;
      expect(files.some((f) => f.name === 'new-file.txt')).toBe(true);
    });
  });

  it('업로드 실패 시 에러 토스트가 표시된다', async () => {
    const storeModule = await importModule<{
      useM1Store: {
        getState: () => {
          setSelectedExperimentId: (id: string) => void;
          clearUploadedFiles: () => void;
        };
      };
    }>('@/lib/store/m1Store');

    act(() => {
      storeModule.useM1Store.getState().clearUploadedFiles();
      storeModule.useM1Store.getState().setSelectedExperimentId('exp-1');
    });

    const fetchMock = vi.fn().mockImplementation((url: string, options?: RequestInit) => {
      if (url.includes('/api/v1/m1/seed-data') && options?.method === 'POST') {
        return Promise.resolve({
          ok: false,
          status: 500,
          json: () => Promise.resolve({
            status: 'error',
            data: null,
            error: { code: 'UPLOAD_FAILED', message: '업로드 실패', details: {} },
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

    const mod = await importModule<{ SeedDataUploader: React.FC }>(
      '@/components/m1/SeedDataUploader'
    );
    const Wrapper = createQueryWrapper();
    render(
      <Wrapper>
        <mod.SeedDataUploader />
      </Wrapper>
    );

    const file = new File(['content'], 'fail.txt', { type: 'text/plain' });
    const fileInput = document.querySelector('input[type="file"]') as HTMLInputElement;
    fireEvent.change(fileInput, { target: { files: [file] } });

    // 에러 토스트가 표시되는지 확인 (useToastStore 검증)
    const toastModule = await importModule<{
      useToastStore: { getState: () => { toasts: Array<{ type: string; message: string }> } };
    }>('@/lib/hooks/useToast');

    await waitFor(() => {
      const toasts = toastModule.useToastStore.getState().toasts;
      expect(toasts.some((t) => t.type === 'error')).toBe(true);
    });
  });
});

// ============================================================
// AC-2: GenerationForm — 데이터 생성 폼
// ============================================================
describe('AC-2: GenerationForm — 데이터 생성 폼', () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it('GenerationForm 파일이 존재한다', () => {
    expect(fileExists('components/m1/GenerationForm.tsx')).toBe(true);
  });

  it('Agent 유형, 도메인, 언어, 시드 데이터, 난이도 슬라이더, 질문 수 필드가 표시된다', async () => {
    const storeModule = await importModule<{
      useM1Store: {
        getState: () => {
          setSelectedExperimentId: (id: string) => void;
          addUploadedFile: (file: { name: string; s3_path: string }) => void;
          clearUploadedFiles: () => void;
        };
      };
    }>('@/lib/store/m1Store');

    act(() => {
      storeModule.useM1Store.getState().setSelectedExperimentId('exp-1');
      storeModule.useM1Store.getState().clearUploadedFiles();
      storeModule.useM1Store.getState().addUploadedFile({ name: 'seed.txt', s3_path: 's3://bucket/seed.txt' });
    });

    const fetchMock = mockFetchByUrl({
      '/api/v1/m1/templates': { templates: MOCK_TEMPLATES, total: MOCK_TEMPLATES.length },
    });
    vi.stubGlobal('fetch', fetchMock);

    const mod = await importModule<{ GenerationForm: React.FC }>(
      '@/components/m1/GenerationForm'
    );
    const Wrapper = createQueryWrapper();
    render(
      <Wrapper>
        <mod.GenerationForm />
      </Wrapper>
    );

    // Agent 유형 선택 존재
    await waitFor(() => {
      // select 또는 드롭다운이 존재
      const agentSelect = screen.getByLabelText(/agent|유형|템플릿/i) ||
        document.querySelector('select');
      expect(agentSelect).toBeDefined();
    });

    // 도메인 필드
    expect(screen.getByLabelText(/도메인|domain/i) || screen.getByPlaceholderText(/도메인|domain/i)).toBeDefined();

    // 언어 필드 (기본값 "ko")
    const langInput = screen.getByLabelText(/언어|language/i) || screen.getByDisplayValue('ko');
    expect(langInput).toBeDefined();

    // 질문 수 필드
    expect(screen.getByLabelText(/질문.*수|count|num/i) || screen.getByPlaceholderText(/질문/i)).toBeDefined();
  });

  it('난이도 합계가 100%가 아니면 에러 메시지가 표시되고 생성 버튼이 비활성화된다', async () => {
    const storeModule = await importModule<{
      useM1Store: {
        getState: () => {
          setSelectedExperimentId: (id: string) => void;
          addUploadedFile: (file: { name: string; s3_path: string }) => void;
          clearUploadedFiles: () => void;
        };
      };
    }>('@/lib/store/m1Store');

    act(() => {
      storeModule.useM1Store.getState().setSelectedExperimentId('exp-1');
      storeModule.useM1Store.getState().clearUploadedFiles();
      storeModule.useM1Store.getState().addUploadedFile({ name: 'seed.txt', s3_path: 's3://bucket/seed.txt' });
    });

    const fetchMock = mockFetchByUrl({
      '/api/v1/m1/templates': { templates: MOCK_TEMPLATES, total: MOCK_TEMPLATES.length },
    });
    vi.stubGlobal('fetch', fetchMock);

    const mod = await importModule<{ GenerationForm: React.FC }>(
      '@/components/m1/GenerationForm'
    );
    const Wrapper = createQueryWrapper();
    render(
      <Wrapper>
        <mod.GenerationForm />
      </Wrapper>
    );

    await waitFor(() => {
      // 난이도 슬라이더들을 찾음
      const sliders = document.querySelectorAll('input[type="range"]');
      expect(sliders.length).toBeGreaterThanOrEqual(3);
    });

    // easy=50, medium=30, hard=10 (합계 90% ≠ 100%)
    const sliders = document.querySelectorAll('input[type="range"]');
    fireEvent.change(sliders[0], { target: { value: '50' } });
    fireEvent.change(sliders[1], { target: { value: '30' } });
    fireEvent.change(sliders[2], { target: { value: '10' } });

    // 에러 메시지 표시
    await waitFor(() => {
      expect(screen.getByText(/100%|합계/i)).toBeDefined();
    });

    // 생성 버튼 비활성화
    const generateButton = screen.getByRole('button', { name: /생성/i });
    expect(generateButton).toBeDisabled();
  });

  it('생성 버튼 클릭 시 generateTestCases API를 호출한다', async () => {
    const storeModule = await importModule<{
      useM1Store: {
        getState: () => {
          setSelectedExperimentId: (id: string) => void;
          setSuiteName: (name: string) => void;
          addUploadedFile: (file: { name: string; s3_path: string }) => void;
          clearUploadedFiles: () => void;
          testCases: unknown[];
        };
      };
    }>('@/lib/store/m1Store');

    act(() => {
      storeModule.useM1Store.getState().setSelectedExperimentId('exp-1');
      storeModule.useM1Store.getState().setSuiteName('테스트 스위트');
      storeModule.useM1Store.getState().clearUploadedFiles();
      storeModule.useM1Store.getState().addUploadedFile({ name: 'seed.txt', s3_path: 's3://bucket/seed.txt' });
    });

    const fetchMock = vi.fn().mockImplementation((url: string, options?: RequestInit) => {
      if (url.includes('/api/v1/m1/generate') && options?.method === 'POST') {
        return Promise.resolve({
          ok: true,
          status: 200,
          json: () => Promise.resolve({ status: 'success', data: { test_cases: MOCK_BACKEND_TEST_CASES, total_generated: MOCK_BACKEND_TEST_CASES.length, generation_time_seconds: 1.5, llm_time_seconds: 1.2, estimated_cost_usd: 0.05 } }),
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

    const mod = await importModule<{ GenerationForm: React.FC }>(
      '@/components/m1/GenerationForm'
    );
    const Wrapper = createQueryWrapper();
    render(
      <Wrapper>
        <mod.GenerationForm />
      </Wrapper>
    );

    // 폼 작성: 템플릿 옵션이 로드될 때까지 대기
    await waitFor(() => {
      const templateSelect = document.querySelector('#template-select') as HTMLSelectElement;
      expect(templateSelect.options.length).toBeGreaterThan(1); // placeholder + loaded options
    });

    // 템플릿 선택
    const templateSelect = document.querySelector('#template-select') as HTMLSelectElement;
    fireEvent.change(templateSelect, { target: { value: 'tmpl-1' } });

    // 난이도 설정 (합계 100%)
    const sliders = document.querySelectorAll('input[type="range"]');
    if (sliders.length >= 3) {
      fireEvent.change(sliders[0], { target: { value: '30' } });
      fireEvent.change(sliders[1], { target: { value: '50' } });
      fireEvent.change(sliders[2], { target: { value: '20' } });
    }

    // 질문 수 입력
    const numInput = screen.getByLabelText(/질문.*수|count|num/i) || screen.getByPlaceholderText(/질문/i);
    fireEvent.change(numInput, { target: { value: '10' } });

    // 시드 데이터 선택
    const seedSelect = document.querySelectorAll('select')[1] as HTMLSelectElement | undefined;
    if (seedSelect) {
      fireEvent.change(seedSelect, { target: { value: 's3://bucket/seed.txt' } });
    }

    // 생성 버튼 클릭
    const generateButton = screen.getByRole('button', { name: /생성/i });
    fireEvent.click(generateButton);

    // API 호출 확인
    await waitFor(() => {
      const postCalls = fetchMock.mock.calls.filter(
        (call: unknown[]) =>
          (call[0] as string).includes('/api/v1/m1/generate') &&
          (call[1] as RequestInit | undefined)?.method === 'POST'
      );
      expect(postCalls.length).toBeGreaterThan(0);
    });

    // m1Store에 결과 캐시 확인
    await waitFor(() => {
      expect(storeModule.useM1Store.getState().testCases.length).toBeGreaterThan(0);
    });
  });

  it('생성 중에는 로딩 상태가 표시되고 폼이 비활성화된다', async () => {
    const storeModule = await importModule<{
      useM1Store: {
        getState: () => {
          setSelectedExperimentId: (id: string) => void;
          setSuiteName: (name: string) => void;
          addUploadedFile: (file: { name: string; s3_path: string }) => void;
          clearUploadedFiles: () => void;
        };
      };
    }>('@/lib/store/m1Store');

    act(() => {
      storeModule.useM1Store.getState().setSelectedExperimentId('exp-1');
      storeModule.useM1Store.getState().setSuiteName('테스트 스위트');
      storeModule.useM1Store.getState().clearUploadedFiles();
      storeModule.useM1Store.getState().addUploadedFile({ name: 'seed.txt', s3_path: 's3://bucket/seed.txt' });
    });

    // 지연된 응답
    const fetchMock = vi.fn().mockImplementation((url: string, options?: RequestInit) => {
      if (url.includes('/api/v1/m1/generate') && options?.method === 'POST') {
        return new Promise((resolve) =>
          setTimeout(() => resolve({
            ok: true,
            status: 200,
            json: () => Promise.resolve({ status: 'success', data: { test_cases: MOCK_BACKEND_TEST_CASES, total_generated: MOCK_BACKEND_TEST_CASES.length, generation_time_seconds: 1.5, llm_time_seconds: 1.2, estimated_cost_usd: 0.05 } }),
          }), 500)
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

    const mod = await importModule<{ GenerationForm: React.FC }>(
      '@/components/m1/GenerationForm'
    );
    const Wrapper = createQueryWrapper();
    render(
      <Wrapper>
        <mod.GenerationForm />
      </Wrapper>
    );

    // 폼 작성 후 생성 클릭
    await waitFor(() => {
      const selects = document.querySelectorAll('select');
      expect(selects.length).toBeGreaterThan(0);
    });

    const templateSelect = document.querySelector('select') as HTMLSelectElement;
    fireEvent.change(templateSelect, { target: { value: 'tmpl-1' } });

    const sliders = document.querySelectorAll('input[type="range"]');
    if (sliders.length >= 3) {
      fireEvent.change(sliders[0], { target: { value: '34' } });
      fireEvent.change(sliders[1], { target: { value: '33' } });
      fireEvent.change(sliders[2], { target: { value: '33' } });
    }

    const generateButton = screen.getByRole('button', { name: /생성/i });
    fireEvent.click(generateButton);

    // 로딩 중 버튼이 비활성화되어야 함
    await waitFor(() => {
      expect(generateButton).toBeDisabled();
    });
  });

  it('생성 실패 시 에러 토스트가 표시된다', async () => {
    const storeModule = await importModule<{
      useM1Store: {
        getState: () => {
          setSelectedExperimentId: (id: string) => void;
          setSuiteName: (name: string) => void;
          addUploadedFile: (file: { name: string; s3_path: string }) => void;
          clearUploadedFiles: () => void;
        };
      };
    }>('@/lib/store/m1Store');

    act(() => {
      storeModule.useM1Store.getState().setSelectedExperimentId('exp-1');
      storeModule.useM1Store.getState().setSuiteName('테스트 스위트');
      storeModule.useM1Store.getState().clearUploadedFiles();
      storeModule.useM1Store.getState().addUploadedFile({ name: 'seed.txt', s3_path: 's3://bucket/seed.txt' });
    });

    const fetchMock = vi.fn().mockImplementation((url: string, options?: RequestInit) => {
      if (url.includes('/api/v1/m1/generate') && options?.method === 'POST') {
        return Promise.resolve({
          ok: false,
          status: 500,
          json: () => Promise.resolve({
            status: 'error',
            data: null,
            error: { code: 'GENERATION_FAILED', message: '생성 실패', details: {} },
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

    const mod = await importModule<{ GenerationForm: React.FC }>(
      '@/components/m1/GenerationForm'
    );
    const Wrapper = createQueryWrapper();
    render(
      <Wrapper>
        <mod.GenerationForm />
      </Wrapper>
    );

    // 템플릿 옵션이 로드될 때까지 대기
    await waitFor(() => {
      const templateSelect = document.querySelector('#template-select') as HTMLSelectElement;
      expect(templateSelect.options.length).toBeGreaterThan(1);
    });

    const templateSelect = document.querySelector('#template-select') as HTMLSelectElement;
    fireEvent.change(templateSelect, { target: { value: 'tmpl-1' } });

    // 시드 데이터 선택 (필수)
    const seedSelect = document.querySelector('#seed-data-select') as HTMLSelectElement;
    if (seedSelect) {
      fireEvent.change(seedSelect, { target: { value: 's3://bucket/seed.txt' } });
    }

    const generateButton = screen.getByRole('button', { name: /생성/i });
    fireEvent.click(generateButton);

    // 에러 토스트 확인
    const toastModule = await importModule<{
      useToastStore: { getState: () => { toasts: Array<{ type: string }> } };
    }>('@/lib/hooks/useToast');

    await waitFor(() => {
      const toasts = toastModule.useToastStore.getState().toasts;
      expect(toasts.some((t) => t.type === 'error')).toBe(true);
    });
  });
});

// ============================================================
// AC-3: TestCasesTable — 생성 결과 테이블 + 인라인 편집
// ============================================================
describe('AC-3: TestCasesTable — 생성 결과 테이블 + 인라인 편집', () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it('TestCasesTable 파일이 존재한다', () => {
    expect(fileExists('components/m1/TestCasesTable.tsx')).toBe(true);
  });

  it('m1Store에 캐시된 테스트케이스가 DataTable로 표시된다', async () => {
    const storeModule = await importModule<{
      useM1Store: {
        getState: () => {
          setTestCases: (cases: unknown[]) => void;
          setSelectedExperimentId: (id: string) => void;
        };
      };
    }>('@/lib/store/m1Store');

    act(() => {
      storeModule.useM1Store.getState().setSelectedExperimentId('exp-1');
      storeModule.useM1Store.getState().setTestCases(MOCK_TEST_CASES);
    });

    vi.stubGlobal('fetch', mockFetchByUrl({}));

    const mod = await importModule<{ TestCasesTable: React.FC }>(
      '@/components/m1/TestCasesTable'
    );
    const Wrapper = createQueryWrapper();
    render(
      <Wrapper>
        <mod.TestCasesTable />
      </Wrapper>
    );

    // 테스트케이스 질문이 표시됨
    await waitFor(() => {
      expect(screen.getByText(/서비스 가입 절차/)).toBeDefined();
      expect(screen.getByText(/API 인증 방법/)).toBeDefined();
    });
  });

  it('테스트케이스가 없으면 EmptyState가 표시된다', async () => {
    const storeModule = await importModule<{
      useM1Store: {
        getState: () => {
          clearTestCases: () => void;
          setSelectedExperimentId: (id: string) => void;
        };
      };
    }>('@/lib/store/m1Store');

    act(() => {
      storeModule.useM1Store.getState().setSelectedExperimentId('exp-1');
      storeModule.useM1Store.getState().clearTestCases();
    });

    vi.stubGlobal('fetch', mockFetchByUrl({}));

    const mod = await importModule<{ TestCasesTable: React.FC }>(
      '@/components/m1/TestCasesTable'
    );
    const Wrapper = createQueryWrapper();
    render(
      <Wrapper>
        <mod.TestCasesTable />
      </Wrapper>
    );

    await waitFor(() => {
      expect(screen.getByText(/테스트케이스를 생성/i)).toBeDefined();
    });
  });

  it('골드 레이블 셀 클릭 시 인라인 편집 모드로 전환된다', async () => {
    const storeModule = await importModule<{
      useM1Store: {
        getState: () => {
          setTestCases: (cases: unknown[]) => void;
          setSelectedExperimentId: (id: string) => void;
        };
      };
    }>('@/lib/store/m1Store');

    act(() => {
      storeModule.useM1Store.getState().setSelectedExperimentId('exp-1');
      storeModule.useM1Store.getState().setTestCases(MOCK_TEST_CASES);
    });

    vi.stubGlobal('fetch', mockFetchByUrl({}));

    const mod = await importModule<{ TestCasesTable: React.FC }>(
      '@/components/m1/TestCasesTable'
    );
    const Wrapper = createQueryWrapper();
    render(
      <Wrapper>
        <mod.TestCasesTable />
      </Wrapper>
    );

    // 골드 레이블 select 드롭다운이 존재하는지 확인
    await waitFor(() => {
      expect(screen.getByText('1단계: 회원가입')).toBeDefined();
    });

    // 골드 레이블 select 요소들이 존재해야 함 (각 행마다 하나씩)
    const goldLabelSelects = document.querySelectorAll('select');
    expect(goldLabelSelects.length).toBeGreaterThan(0);

    // PASSED/FAILED 옵션이 있어야 함
    const firstSelect = goldLabelSelects[0] as HTMLSelectElement;
    const options = Array.from(firstSelect.options).map(o => o.value);
    expect(options).toContain('PASSED');
    expect(options).toContain('FAILED');
  });

  it('골드 레이블 select 변경 시 m1Store만 업데이트된다 (서버 호출 없음)', async () => {
    const storeModule = await importModule<{
      useM1Store: {
        getState: () => {
          setTestCases: (cases: unknown[]) => void;
          setSelectedExperimentId: (id: string) => void;
          testCases: Array<{ id: string; gold_label: string }>;
        };
      };
    }>('@/lib/store/m1Store');

    act(() => {
      storeModule.useM1Store.getState().setSelectedExperimentId('exp-1');
      storeModule.useM1Store.getState().setTestCases(MOCK_TEST_CASES);
    });

    const fetchMock = mockFetchByUrl({});
    vi.stubGlobal('fetch', fetchMock);

    const mod = await importModule<{ TestCasesTable: React.FC }>(
      '@/components/m1/TestCasesTable'
    );
    const Wrapper = createQueryWrapper();
    render(
      <Wrapper>
        <mod.TestCasesTable />
      </Wrapper>
    );

    // 테이블이 렌더링될 때까지 대기
    await waitFor(() => {
      expect(screen.getByText('1단계: 회원가입')).toBeDefined();
    });

    // 골드 레이블 select에서 PASSED 선택
    const goldLabelSelects = document.querySelectorAll('select');
    fireEvent.change(goldLabelSelects[0], { target: { value: 'PASSED' } });

    // m1Store 업데이트 확인
    await waitFor(() => {
      const tc = storeModule.useM1Store.getState().testCases.find((t) => t.id === 'tc-1');
      expect(tc?.gold_label).toBe('PASSED');
    });

    // 서버 호출이 없어야 함 (fetch 호출 중 PUT/PATCH 없음)
    const mutateCalls = fetchMock.mock.calls.filter(
      (call: unknown[]) => {
        const method = (call[1] as RequestInit | undefined)?.method;
        return method === 'PUT' || method === 'PATCH';
      }
    );
    expect(mutateCalls.length).toBe(0);
  });
});

// ============================================================
// AC-4: 골드 레이블 CSV/JSON 일괄 업로드
// ============================================================
describe('AC-4: 골드 레이블 CSV/JSON 일괄 업로드', () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it('"골드 레이블 업로드" 버튼이 존재한다', async () => {
    const storeModule = await importModule<{
      useM1Store: {
        getState: () => {
          setTestCases: (cases: unknown[]) => void;
          setSelectedExperimentId: (id: string) => void;
        };
      };
    }>('@/lib/store/m1Store');

    act(() => {
      storeModule.useM1Store.getState().setSelectedExperimentId('exp-1');
      storeModule.useM1Store.getState().setTestCases(MOCK_TEST_CASES);
    });

    vi.stubGlobal('fetch', mockFetchByUrl({}));

    const mod = await importModule<{ TestCasesTable: React.FC }>(
      '@/components/m1/TestCasesTable'
    );
    const Wrapper = createQueryWrapper();
    render(
      <Wrapper>
        <mod.TestCasesTable />
      </Wrapper>
    );

    await waitFor(() => {
      const uploadButton = screen.getByRole('button', { name: /골드.*레이블.*업로드|업로드/i });
      expect(uploadButton).toBeDefined();
    });
  });

  it('CSV 파일 업로드 시 프론트엔드에서 파싱하여 m1Store에 매핑 업데이트한다', async () => {
    const storeModule = await importModule<{
      useM1Store: {
        getState: () => {
          setTestCases: (cases: unknown[]) => void;
          setSelectedExperimentId: (id: string) => void;
          testCases: Array<{ id: string; expected_answer: string }>;
        };
      };
    }>('@/lib/store/m1Store');

    act(() => {
      storeModule.useM1Store.getState().setSelectedExperimentId('exp-1');
      storeModule.useM1Store.getState().setTestCases(MOCK_TEST_CASES);
    });

    vi.stubGlobal('fetch', mockFetchByUrl({}));

    // FileReader mock
    const mockFileReaderInstance = {
      readAsText: vi.fn(),
      onload: null as ((event: ProgressEvent<FileReader>) => void) | null,
      onerror: null as ((event: ProgressEvent<FileReader>) => void) | null,
      result: null as string | null,
    };

    vi.stubGlobal('FileReader', vi.fn().mockImplementation(() => mockFileReaderInstance));

    const mod = await importModule<{ TestCasesTable: React.FC }>(
      '@/components/m1/TestCasesTable'
    );
    const Wrapper = createQueryWrapper();
    render(
      <Wrapper>
        <mod.TestCasesTable />
      </Wrapper>
    );

    // 골드 레이블 업로드용 파일 input 찾기
    await waitFor(() => {
      const fileInputs = document.querySelectorAll('input[type="file"]');
      expect(fileInputs.length).toBeGreaterThan(0);
    });

    // CSV 파일 내용
    const csvContent = 'id,gold_label\ntc-1,PASSED\ntc-2,FAILED\ntc-999,존재하지않는ID';
    const csvFile = new File([csvContent], 'gold_labels.csv', { type: 'text/csv' });

    // 파일 선택
    const fileInput = document.querySelector('input[type="file"][accept*=".csv"]') ||
      document.querySelectorAll('input[type="file"]')[document.querySelectorAll('input[type="file"]').length - 1];
    fireEvent.change(fileInput as HTMLInputElement, { target: { files: [csvFile] } });

    // FileReader onload 트리거
    if (mockFileReaderInstance.onload) {
      mockFileReaderInstance.result = csvContent;
      mockFileReaderInstance.onload({ target: { result: csvContent } } as unknown as ProgressEvent<FileReader>);
    }

    // m1Store에 매핑 업데이트 확인
    await waitFor(() => {
      const tc1 = storeModule.useM1Store.getState().testCases.find((t) => t.id === 'tc-1');
      expect(tc1?.gold_label).toBe('PASSED');
    });
  });

  it('JSON 파일 업로드 시 프론트엔드에서 파싱하여 m1Store에 매핑 업데이트한다', async () => {
    const storeModule = await importModule<{
      useM1Store: {
        getState: () => {
          setTestCases: (cases: unknown[]) => void;
          setSelectedExperimentId: (id: string) => void;
          testCases: Array<{ id: string; gold_label: string }>;
        };
      };
    }>('@/lib/store/m1Store');

    act(() => {
      storeModule.useM1Store.getState().setSelectedExperimentId('exp-1');
      storeModule.useM1Store.getState().setTestCases(MOCK_TEST_CASES);
    });

    vi.stubGlobal('fetch', mockFetchByUrl({}));

    const mockFileReaderInstance = {
      readAsText: vi.fn(),
      onload: null as ((event: ProgressEvent<FileReader>) => void) | null,
      onerror: null as ((event: ProgressEvent<FileReader>) => void) | null,
      result: null as string | null,
    };

    vi.stubGlobal('FileReader', vi.fn().mockImplementation(() => mockFileReaderInstance));

    const mod = await importModule<{ TestCasesTable: React.FC }>(
      '@/components/m1/TestCasesTable'
    );
    const Wrapper = createQueryWrapper();
    render(
      <Wrapper>
        <mod.TestCasesTable />
      </Wrapper>
    );

    const jsonContent = JSON.stringify([
      { id: 'tc-1', gold_label: 'PASSED' },
      { id: 'tc-3', gold_label: 'FAILED' },
    ]);
    const jsonFile = new File([jsonContent], 'gold_labels.json', { type: 'application/json' });

    await waitFor(() => {
      const fileInputs = document.querySelectorAll('input[type="file"]');
      expect(fileInputs.length).toBeGreaterThan(0);
    });

    const fileInput = document.querySelector('input[type="file"][accept*=".json"]') ||
      document.querySelectorAll('input[type="file"]')[document.querySelectorAll('input[type="file"]').length - 1];
    fireEvent.change(fileInput as HTMLInputElement, { target: { files: [jsonFile] } });

    if (mockFileReaderInstance.onload) {
      mockFileReaderInstance.result = jsonContent;
      mockFileReaderInstance.onload({ target: { result: jsonContent } } as unknown as ProgressEvent<FileReader>);
    }

    await waitFor(() => {
      const tc1 = storeModule.useM1Store.getState().testCases.find((t) => t.id === 'tc-1');
      expect(tc1?.gold_label).toBe('PASSED');
    });
  });

  it('매핑 결과 (성공/미매칭 건수)가 토스트로 표시된다', async () => {
    const storeModule = await importModule<{
      useM1Store: {
        getState: () => {
          setTestCases: (cases: unknown[]) => void;
          setSelectedExperimentId: (id: string) => void;
        };
      };
    }>('@/lib/store/m1Store');

    act(() => {
      storeModule.useM1Store.getState().setSelectedExperimentId('exp-1');
      storeModule.useM1Store.getState().setTestCases(MOCK_TEST_CASES);
    });

    vi.stubGlobal('fetch', mockFetchByUrl({}));

    const mockFileReaderInstance = {
      readAsText: vi.fn(),
      onload: null as ((event: ProgressEvent<FileReader>) => void) | null,
      onerror: null as ((event: ProgressEvent<FileReader>) => void) | null,
      result: null as string | null,
    };

    vi.stubGlobal('FileReader', vi.fn().mockImplementation(() => mockFileReaderInstance));

    const mod = await importModule<{ TestCasesTable: React.FC }>(
      '@/components/m1/TestCasesTable'
    );
    const Wrapper = createQueryWrapper();
    render(
      <Wrapper>
        <mod.TestCasesTable />
      </Wrapper>
    );

    // CSV: 2건 성공 + 1건 미매칭 (tc-999는 존재하지 않음)
    const csvContent = 'id,gold_label\ntc-1,답변1\ntc-2,답변2\ntc-999,없는ID';
    const csvFile = new File([csvContent], 'labels.csv', { type: 'text/csv' });

    await waitFor(() => {
      const fileInputs = document.querySelectorAll('input[type="file"]');
      expect(fileInputs.length).toBeGreaterThan(0);
    });

    const fileInput = document.querySelectorAll('input[type="file"]')[document.querySelectorAll('input[type="file"]').length - 1];
    fireEvent.change(fileInput as HTMLInputElement, { target: { files: [csvFile] } });

    if (mockFileReaderInstance.onload) {
      mockFileReaderInstance.result = csvContent;
      mockFileReaderInstance.onload({ target: { result: csvContent } } as unknown as ProgressEvent<FileReader>);
    }

    // 토스트에 성공/미매칭 건수 표시 확인
    const toastModule = await importModule<{
      useToastStore: { getState: () => { toasts: Array<{ message: string }> } };
    }>('@/lib/hooks/useToast');

    await waitFor(() => {
      const toasts = toastModule.useToastStore.getState().toasts;
      const hasResultToast = toasts.some(
        (t) => t.message.includes('성공') || t.message.includes('미매칭') || /\d+건/.test(t.message)
      );
      expect(hasResultToast).toBe(true);
    });
  });
});

// ============================================================
// AC-5: BenchmarkPanel — 벤치마크 실행 + 결과
// ============================================================
describe('AC-5: BenchmarkPanel — 벤치마크 실행 + 결과', () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it('BenchmarkPanel 파일이 존재한다', () => {
    expect(fileExists('components/m1/BenchmarkPanel.tsx')).toBe(true);
  });

  it('"벤치마크 실행" 버튼이 표시된다', async () => {
    const storeModule = await importModule<{
      useM1Store: {
        getState: () => {
          setTestCases: (cases: unknown[]) => void;
          setSelectedExperimentId: (id: string) => void;
        };
      };
    }>('@/lib/store/m1Store');

    act(() => {
      storeModule.useM1Store.getState().setSelectedExperimentId('exp-1');
      storeModule.useM1Store.getState().setTestCases(MOCK_TEST_CASES);
    });

    // recharts mock
    vi.mock('recharts', () => ({
      BarChart: ({ children }: { children: React.ReactNode }) => <div data-testid="bar-chart">{children}</div>,
      Bar: () => <div />,
      XAxis: () => <div />,
      YAxis: () => <div />,
      CartesianGrid: () => <div />,
      Tooltip: () => <div />,
      Legend: () => <div />,
      ResponsiveContainer: ({ children }: { children: React.ReactNode }) => <div>{children}</div>,
      Cell: () => <div />,
    }));

    vi.stubGlobal('fetch', mockFetchByUrl({}));

    const mod = await importModule<{ BenchmarkPanel: React.FC }>(
      '@/components/m1/BenchmarkPanel'
    );
    const Wrapper = createQueryWrapper();
    render(
      <Wrapper>
        <mod.BenchmarkPanel />
      </Wrapper>
    );

    const benchmarkButton = screen.getByRole('button', { name: /벤치마크.*실행|실행/i });
    expect(benchmarkButton).toBeDefined();
  });

  it('벤치마크 실행 시 API를 호출하고 결과를 표시한다', async () => {
    const storeModule = await importModule<{
      useM1Store: {
        getState: () => {
          setTestCases: (cases: unknown[]) => void;
          setSelectedExperimentId: (id: string) => void;
          benchmarkResult: unknown | null;
        };
      };
    }>('@/lib/store/m1Store');

    act(() => {
      storeModule.useM1Store.getState().setSelectedExperimentId('exp-1');
      storeModule.useM1Store.getState().setTestCases(MOCK_TEST_CASES);
    });

    const fetchMock = vi.fn().mockImplementation((url: string, options?: RequestInit) => {
      if (url.includes('/api/v1/m1/benchmark') && options?.method === 'POST') {
        return Promise.resolve({
          ok: true,
          status: 200,
          json: () => Promise.resolve({ status: 'success', data: MOCK_BENCHMARK_RESULT }),
        });
      }
      return Promise.resolve({
        ok: true,
        status: 200,
        json: () => Promise.resolve({ status: 'success', data: null }),
      });
    });
    vi.stubGlobal('fetch', fetchMock);

    const mod = await importModule<{ BenchmarkPanel: React.FC }>(
      '@/components/m1/BenchmarkPanel'
    );
    const Wrapper = createQueryWrapper();
    render(
      <Wrapper>
        <mod.BenchmarkPanel />
      </Wrapper>
    );

    // 벤치마크 실행 버튼 클릭
    const benchmarkButton = screen.getByRole('button', { name: /벤치마크.*실행|실행/i });
    fireEvent.click(benchmarkButton);

    // API 호출 확인
    await waitFor(() => {
      const postCalls = fetchMock.mock.calls.filter(
        (call: unknown[]) =>
          (call[0] as string).includes('/api/v1/m1/benchmark') &&
          (call[1] as RequestInit | undefined)?.method === 'POST'
      );
      expect(postCalls.length).toBeGreaterThan(0);
    });

    // 결과 메트릭 표시 확인 (precision, recall, f1)
    await waitFor(() => {
      // precision 0.85, recall 0.9, f1 0.87 중 하나라도 표시
      const textContent = document.body.textContent || '';
      const hasMetric = textContent.includes('0.85') || textContent.includes('0.9') || textContent.includes('0.87');
      expect(hasMetric).toBe(true);
    });
  });

  it('Confusion Matrix (TP/FP/TN/FN)가 시각화된다', async () => {
    const storeModule = await importModule<{
      useM1Store: {
        getState: () => {
          setTestCases: (cases: unknown[]) => void;
          setSelectedExperimentId: (id: string) => void;
          setBenchmarkResult: (result: unknown) => void;
        };
      };
    }>('@/lib/store/m1Store');

    act(() => {
      storeModule.useM1Store.getState().setSelectedExperimentId('exp-1');
      storeModule.useM1Store.getState().setTestCases(MOCK_TEST_CASES);
      storeModule.useM1Store.getState().setBenchmarkResult(MOCK_BENCHMARK_RESULT);
    });

    vi.stubGlobal('fetch', mockFetchByUrl({}));

    const mod = await importModule<{ BenchmarkPanel: React.FC }>(
      '@/components/m1/BenchmarkPanel'
    );
    const Wrapper = createQueryWrapper();
    render(
      <Wrapper>
        <mod.BenchmarkPanel />
      </Wrapper>
    );

    // TP/FP/TN/FN 값이 표시되는지 확인
    await waitFor(() => {
      const textContent = document.body.textContent || '';
      // TP=8, FP=1, TN=0, FN=1
      const hasConfusionData =
        textContent.includes('TP') || textContent.includes('True Positive') ||
        textContent.includes('FP') || textContent.includes('False Positive') ||
        // 또는 recharts 차트 요소 확인
        document.querySelector('[data-testid="bar-chart"]') !== null;
      expect(hasConfusionData).toBe(true);
    });
  });

  it('벤치마크 실패 시 에러 토스트가 표시된다', async () => {
    const storeModule = await importModule<{
      useM1Store: {
        getState: () => {
          setTestCases: (cases: unknown[]) => void;
          setSelectedExperimentId: (id: string) => void;
        };
      };
    }>('@/lib/store/m1Store');

    act(() => {
      storeModule.useM1Store.getState().setSelectedExperimentId('exp-1');
      storeModule.useM1Store.getState().setTestCases(MOCK_TEST_CASES);
    });

    const fetchMock = vi.fn().mockImplementation((url: string, options?: RequestInit) => {
      if (url.includes('/api/v1/m1/benchmark') && options?.method === 'POST') {
        return Promise.resolve({
          ok: false,
          status: 500,
          json: () => Promise.resolve({
            status: 'error',
            data: null,
            error: { code: 'BENCHMARK_FAILED', message: '벤치마크 실패', details: {} },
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

    const mod = await importModule<{ BenchmarkPanel: React.FC }>(
      '@/components/m1/BenchmarkPanel'
    );
    const Wrapper = createQueryWrapper();
    render(
      <Wrapper>
        <mod.BenchmarkPanel />
      </Wrapper>
    );

    const benchmarkButton = screen.getByRole('button', { name: /벤치마크.*실행|실행/i });
    fireEvent.click(benchmarkButton);

    const toastModule = await importModule<{
      useToastStore: { getState: () => { toasts: Array<{ type: string }> } };
    }>('@/lib/hooks/useToast');

    await waitFor(() => {
      const toasts = toastModule.useToastStore.getState().toasts;
      expect(toasts.some((t) => t.type === 'error')).toBe(true);
    });
  });
});

// ============================================================
// AC-6: M2 전달 기능
// ============================================================
describe('AC-6: M2 전달 기능', () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it('"M2로 전달" 버튼이 표시된다', async () => {
    const storeModule = await importModule<{
      useM1Store: {
        getState: () => {
          setTestCases: (cases: unknown[]) => void;
          setSelectedExperimentId: (id: string) => void;
        };
      };
    }>('@/lib/store/m1Store');

    act(() => {
      storeModule.useM1Store.getState().setSelectedExperimentId('exp-1');
      storeModule.useM1Store.getState().setTestCases(MOCK_TEST_CASES);
    });

    vi.stubGlobal('fetch', mockFetchByUrl({
      '/api/v1/experiments': { experiments: MOCK_EXPERIMENTS, total: MOCK_EXPERIMENTS.length },
      '/api/v1/m1/templates': { templates: MOCK_TEMPLATES, total: MOCK_TEMPLATES.length },
    }));

    // 페이지 전체 렌더링
    const pageModule = await importModule<{ default: React.FC }>(
      '@/app/data-generation/page'
    );
    const Wrapper = createQueryWrapper();
    render(
      <Wrapper>
        <pageModule.default />
      </Wrapper>
    );

    await waitFor(() => {
      const transferButton = screen.getByRole('button', { name: /M2.*전달|전달/i });
      expect(transferButton).toBeDefined();
    });
  });

  it('experiment_id가 null이면 M2 전달 버튼이 비활성화된다', async () => {
    const storeModule = await importModule<{
      useM1Store: {
        getState: () => {
          clearSelectedExperimentId: () => void;
          clearTestCases: () => void;
        };
      };
    }>('@/lib/store/m1Store');

    act(() => {
      storeModule.useM1Store.getState().clearSelectedExperimentId();
      storeModule.useM1Store.getState().clearTestCases();
    });

    vi.stubGlobal('fetch', mockFetchByUrl({
      '/api/v1/experiments': { experiments: MOCK_EXPERIMENTS, total: MOCK_EXPERIMENTS.length },
    }));

    const pageModule = await importModule<{ default: React.FC }>(
      '@/app/data-generation/page'
    );
    const Wrapper = createQueryWrapper();
    render(
      <Wrapper>
        <pageModule.default />
      </Wrapper>
    );

    // 실험 미선택 시 M2 전달 버튼이 비활성화되거나 숨겨져 있어야 함
    const transferButtons = screen.queryAllByRole('button', { name: /M2.*전달|전달/i });
    if (transferButtons.length > 0) {
      expect(transferButtons[0]).toBeDisabled();
    } else {
      // 버튼이 아예 렌더링되지 않는 것도 허용 (AC-8: 실험 미선택 시 섹션 숨김)
      expect(transferButtons.length).toBe(0);
    }
  });

  it('M2 전달 성공 시 건수 토스트가 표시된다', async () => {
    const storeModule = await importModule<{
      useM1Store: {
        getState: () => {
          setTestCases: (cases: unknown[]) => void;
          setSelectedExperimentId: (id: string) => void;
        };
      };
    }>('@/lib/store/m1Store');

    act(() => {
      storeModule.useM1Store.getState().setSelectedExperimentId('exp-1');
      storeModule.useM1Store.getState().setTestCases(MOCK_TEST_CASES);
    });

    const fetchMock = vi.fn().mockImplementation((url: string, options?: RequestInit) => {
      if (url.includes('/api/v1/transfer/testcases') && options?.method === 'POST') {
        return Promise.resolve({
          ok: true,
          status: 200,
          json: () => Promise.resolve({ status: 'success', data: MOCK_TRANSFER_RESPONSE }),
        });
      }
      if (url.includes('/api/v1/experiments')) {
        return Promise.resolve({
          ok: true,
          status: 200,
          json: () => Promise.resolve({ status: 'success', data: { experiments: MOCK_EXPERIMENTS, total: MOCK_EXPERIMENTS.length } }),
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

    const pageModule = await importModule<{ default: React.FC }>(
      '@/app/data-generation/page'
    );
    const Wrapper = createQueryWrapper();
    render(
      <Wrapper>
        <pageModule.default />
      </Wrapper>
    );

    await waitFor(() => {
      const transferButton = screen.getByRole('button', { name: /M2.*전달|전달/i });
      expect(transferButton).toBeDefined();
    });

    const transferButton = screen.getByRole('button', { name: /M2.*전달|전달/i });
    fireEvent.click(transferButton);

    // API 호출 확인
    await waitFor(() => {
      const postCalls = fetchMock.mock.calls.filter(
        (call: unknown[]) =>
          (call[0] as string).includes('/api/v1/transfer/testcases') &&
          (call[1] as RequestInit | undefined)?.method === 'POST'
      );
      expect(postCalls.length).toBeGreaterThan(0);
    });

    // 성공 토스트에 건수 표시
    const toastModule = await importModule<{
      useToastStore: { getState: () => { toasts: Array<{ type: string; message: string }> } };
    }>('@/lib/hooks/useToast');

    await waitFor(() => {
      const toasts = toastModule.useToastStore.getState().toasts;
      const successToast = toasts.find(
        (t) => t.type === 'success' && (t.message.includes('전달') || t.message.includes('M2'))
      );
      expect(successToast).toBeDefined();
      expect(successToast!.message).toMatch(/\d+건/);
    });
  });

  it('M2 전달 실패 시 에러 토스트가 표시된다', async () => {
    const storeModule = await importModule<{
      useM1Store: {
        getState: () => {
          setTestCases: (cases: unknown[]) => void;
          setSelectedExperimentId: (id: string) => void;
        };
      };
    }>('@/lib/store/m1Store');

    act(() => {
      storeModule.useM1Store.getState().setSelectedExperimentId('exp-1');
      storeModule.useM1Store.getState().setTestCases(MOCK_TEST_CASES);
    });

    const fetchMock = vi.fn().mockImplementation((url: string, options?: RequestInit) => {
      if (url.includes('/api/v1/transfer/testcases') && options?.method === 'POST') {
        return Promise.resolve({
          ok: false,
          status: 500,
          json: () => Promise.resolve({
            status: 'error',
            data: null,
            error: { code: 'TRANSFER_FAILED', message: '전달 실패', details: {} },
          }),
        });
      }
      if (url.includes('/api/v1/experiments')) {
        return Promise.resolve({
          ok: true,
          status: 200,
          json: () => Promise.resolve({ status: 'success', data: { experiments: MOCK_EXPERIMENTS, total: MOCK_EXPERIMENTS.length } }),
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

    const pageModule = await importModule<{ default: React.FC }>(
      '@/app/data-generation/page'
    );
    const Wrapper = createQueryWrapper();
    render(
      <Wrapper>
        <pageModule.default />
      </Wrapper>
    );

    await waitFor(() => {
      const transferButton = screen.getByRole('button', { name: /M2.*전달|전달/i });
      expect(transferButton).toBeDefined();
    });

    const transferButton = screen.getByRole('button', { name: /M2.*전달|전달/i });
    fireEvent.click(transferButton);

    const toastModule = await importModule<{
      useToastStore: { getState: () => { toasts: Array<{ type: string }> } };
    }>('@/lib/hooks/useToast');

    await waitFor(() => {
      const toasts = toastModule.useToastStore.getState().toasts;
      expect(toasts.some((t) => t.type === 'error')).toBe(true);
    });
  });

  it('전달 중에는 버튼이 로딩 상태이고 비활성화된다', async () => {
    const storeModule = await importModule<{
      useM1Store: {
        getState: () => {
          setTestCases: (cases: unknown[]) => void;
          setSelectedExperimentId: (id: string) => void;
        };
      };
    }>('@/lib/store/m1Store');

    act(() => {
      storeModule.useM1Store.getState().setSelectedExperimentId('exp-1');
      storeModule.useM1Store.getState().setTestCases(MOCK_TEST_CASES);
    });

    const fetchMock = vi.fn().mockImplementation((url: string, options?: RequestInit) => {
      if (url.includes('/api/v1/transfer/testcases') && options?.method === 'POST') {
        return new Promise((resolve) =>
          setTimeout(() => resolve({
            ok: true,
            status: 200,
            json: () => Promise.resolve({ status: 'success', data: MOCK_TRANSFER_RESPONSE }),
          }), 500)
        );
      }
      if (url.includes('/api/v1/experiments')) {
        return Promise.resolve({
          ok: true,
          status: 200,
          json: () => Promise.resolve({ status: 'success', data: { experiments: MOCK_EXPERIMENTS, total: MOCK_EXPERIMENTS.length } }),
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

    const pageModule = await importModule<{ default: React.FC }>(
      '@/app/data-generation/page'
    );
    const Wrapper = createQueryWrapper();
    render(
      <Wrapper>
        <pageModule.default />
      </Wrapper>
    );

    await waitFor(() => {
      const transferButton = screen.getByRole('button', { name: /M2.*전달|전달/i });
      expect(transferButton).toBeDefined();
    });

    const transferButton = screen.getByRole('button', { name: /M2.*전달|전달/i });
    fireEvent.click(transferButton);

    // 로딩 중 버튼 비활성화
    await waitFor(() => {
      expect(transferButton).toBeDisabled();
    });
  });
});

// ============================================================
// AC-8: 페이지 레이아웃 확장
// ============================================================
describe('AC-8: 페이지 레이아웃 확장', () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it('실험 선택 시 SeedDataUploader, GenerationForm, TestCasesTable, BenchmarkPanel이 표시된다', async () => {
    const storeModule = await importModule<{
      useM1Store: {
        getState: () => {
          setSelectedExperimentId: (id: string) => void;
          setTestCases: (cases: unknown[]) => void;
        };
      };
    }>('@/lib/store/m1Store');

    act(() => {
      storeModule.useM1Store.getState().setSelectedExperimentId('exp-1');
      storeModule.useM1Store.getState().setTestCases([]);
    });

    vi.stubGlobal('fetch', mockFetchByUrl({
      '/api/v1/experiments': { experiments: MOCK_EXPERIMENTS, total: MOCK_EXPERIMENTS.length },
      '/api/v1/m1/templates': { templates: MOCK_TEMPLATES, total: MOCK_TEMPLATES.length },
    }));

    const pageModule = await importModule<{ default: React.FC }>(
      '@/app/data-generation/page'
    );
    const Wrapper = createQueryWrapper();
    const { container } = render(
      <Wrapper>
        <pageModule.default />
      </Wrapper>
    );

    // 페이지에 주요 섹션들이 포함되어야 함
    await waitFor(() => {
      // 업로드 영역 존재 (SeedDataUploader)
      const fileInputs = container.querySelectorAll('input[type="file"]');
      expect(fileInputs.length).toBeGreaterThan(0);
    });

    // GenerationForm에는 생성 버튼이 있어야 함
    await waitFor(() => {
      expect(screen.getByRole('button', { name: /생성/i })).toBeDefined();
    });
  });

  it('실험이 선택되지 않으면 추가 섹션은 숨겨진다', async () => {
    const storeModule = await importModule<{
      useM1Store: {
        getState: () => {
          clearSelectedExperimentId: () => void;
        };
      };
    }>('@/lib/store/m1Store');

    act(() => {
      storeModule.useM1Store.getState().clearSelectedExperimentId();
    });

    vi.stubGlobal('fetch', mockFetchByUrl({
      '/api/v1/experiments': { experiments: MOCK_EXPERIMENTS, total: MOCK_EXPERIMENTS.length },
    }));

    const pageModule = await importModule<{ default: React.FC }>(
      '@/app/data-generation/page'
    );
    const Wrapper = createQueryWrapper();
    render(
      <Wrapper>
        <pageModule.default />
      </Wrapper>
    );

    // 생성 버튼이 없어야 함 (GenerationForm이 숨겨짐)
    await waitFor(() => {
      const generateButtons = screen.queryAllByRole('button', { name: /생성/i });
      // 실험 생성 버튼은 있을 수 있으나, 데이터 생성 버튼은 없어야 함
      // 또는 SeedDataUploader가 없어야 함
      const seedUploadInputs = document.querySelectorAll('input[type="file"][accept*=".txt"]');
      expect(seedUploadInputs.length).toBe(0);
    });
  });

  it('페이지에 ExperimentSelector와 TemplateManager가 기존과 동일하게 표시된다', async () => {
    const storeModule = await importModule<{
      useM1Store: {
        getState: () => {
          setSelectedExperimentId: (id: string) => void;
        };
      };
    }>('@/lib/store/m1Store');

    act(() => {
      storeModule.useM1Store.getState().setSelectedExperimentId('exp-1');
    });

    vi.stubGlobal('fetch', mockFetchByUrl({
      '/api/v1/experiments': { experiments: MOCK_EXPERIMENTS, total: MOCK_EXPERIMENTS.length },
      '/api/v1/m1/templates': { templates: MOCK_TEMPLATES, total: MOCK_TEMPLATES.length },
    }));

    const pageModule = await importModule<{ default: React.FC }>(
      '@/app/data-generation/page'
    );
    const Wrapper = createQueryWrapper();
    render(
      <Wrapper>
        <pageModule.default />
      </Wrapper>
    );

    // 실험 선택기 존재 확인
    await waitFor(() => {
      const experimentInput = screen.getByPlaceholderText(/실험/i);
      expect(experimentInput).toBeDefined();
    });
  });
});
