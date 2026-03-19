/**
 * FE-1.2: API 클라이언트 + 타입 정의 — ATDD 인수 테스트
 *
 * TDD RED PHASE: 모든 테스트는 구현 전이므로 실패해야 정상입니다.
 * 구현 완료 후 하나씩 GREEN으로 전환하세요.
 *
 * 테스트 프레임워크: Vitest
 * 실행: cd web && npx vitest run __tests__/acceptance/fe-1.2.test.ts
 */

import { describe, it, expect, vi, beforeEach } from 'vitest';
import fs from 'fs';
import path from 'path';

// 프로젝트 루트 (web/ 디렉토리)
const WEB_ROOT = path.resolve(__dirname, '..', '..');

/**
 * 파일 존재 여부를 확인하는 헬퍼
 */
function fileExists(relativePath: string): boolean {
  return fs.existsSync(path.join(WEB_ROOT, relativePath));
}

/**
 * 파일 내용을 읽는 헬퍼
 */
function readFile(relativePath: string): string {
  const fullPath = path.join(WEB_ROOT, relativePath);
  if (!fs.existsSync(fullPath)) {
    throw new Error(`파일이 존재하지 않습니다: ${relativePath}`);
  }
  return fs.readFileSync(fullPath, 'utf-8');
}

/**
 * 동적 모듈 import 헬퍼 — 모듈이 없으면 에러를 throw하여 RED 상태를 만든다.
 * Vite 정적 분석을 우회하기 위해 경로를 변수로 전달한다.
 */
async function importModule(modulePath: string): Promise<Record<string, unknown>> {
  // 먼저 파일 존재 확인 — 없으면 즉시 실패
  const absolutePath = path.join(WEB_ROOT, modulePath);
  if (!fs.existsSync(absolutePath + '.ts') && !fs.existsSync(absolutePath + '.tsx')) {
    throw new Error(`모듈 파일이 존재하지 않습니다: ${modulePath}`);
  }
  // 실제 import 시도
  return import(absolutePath);
}

// ============================================================
// AC-1: apiFetch<T>() 래퍼 함수
// ============================================================
describe('AC-1: apiFetch<T>() 래퍼 함수', () => {
  const mockFetch = vi.fn();

  beforeEach(() => {
    vi.stubGlobal('fetch', mockFetch);
    mockFetch.mockReset();
    vi.stubEnv('NEXT_PUBLIC_API_BASE_URL', 'http://test-api:8000');
  });

  it('client.ts 파일이 존재한다', () => {
    expect(fileExists('lib/api/client.ts')).toBe(true);
  });

  it('apiFetch 함수가 export 되어 있다', () => {
    const content = readFile('lib/api/client.ts');
    expect(content).toMatch(/export\s+(async\s+)?function\s+apiFetch/);
  });

  it('성공 응답에서 data를 반환한다', async () => {
    const mod = await importModule('lib/api/client');
    const apiFetch = mod.apiFetch as (path: string, options?: RequestInit) => Promise<unknown>;

    const mockData = { id: '123', name: 'test' };
    mockFetch.mockResolvedValueOnce({
      ok: true,
      json: async () => ({
        status: 'success',
        data: mockData,
        error: null,
        metadata: null,
      }),
    });

    const result = await apiFetch('/api/v1/test');
    expect(result).toEqual(mockData);
  });

  it('status가 "error"이면 ApiError를 throw한다', async () => {
    const mod = await importModule('lib/api/client');
    const apiFetch = mod.apiFetch as (path: string) => Promise<unknown>;
    const ApiError = mod.ApiError as new (...args: unknown[]) => Error;

    mockFetch.mockResolvedValueOnce({
      ok: true,
      json: async () => ({
        status: 'error',
        data: null,
        error: {
          code: 'VALIDATION_ERROR',
          message: '유효성 검사 실패',
          details: { field: 'name' },
        },
        metadata: null,
      }),
    });

    try {
      await apiFetch('/api/v1/test');
      expect.fail('ApiError가 throw되어야 합니다');
    } catch (e) {
      expect(e).toBeInstanceOf(ApiError);
      const err = e as { code: string; message: string };
      expect(err.code).toBe('VALIDATION_ERROR');
      expect(err.message).toBe('유효성 검사 실패');
    }
  });

  it('HTTP 에러(4xx/5xx)일 때 ApiError로 변환한다', async () => {
    const mod = await importModule('lib/api/client');
    const apiFetch = mod.apiFetch as (path: string) => Promise<unknown>;
    const ApiError = mod.ApiError as new (...args: unknown[]) => Error;

    mockFetch.mockResolvedValueOnce({
      ok: false,
      status: 422,
      json: async () => ({
        status: 'error',
        data: null,
        error: {
          code: 'UNPROCESSABLE_ENTITY',
          message: '처리할 수 없는 요청',
          details: {},
        },
        metadata: null,
      }),
    });

    try {
      await apiFetch('/api/v1/test');
      expect.fail('ApiError가 throw되어야 합니다');
    } catch (e) {
      expect(e).toBeInstanceOf(ApiError);
      const err = e as { statusCode: number; code: string };
      expect(err.statusCode).toBe(422);
      expect(err.code).toBe('UNPROCESSABLE_ENTITY');
    }
  });

  it('네트워크 오류(fetch 실패)일 때 ApiError(code: "NETWORK_ERROR")를 throw한다', async () => {
    const mod = await importModule('lib/api/client');
    const apiFetch = mod.apiFetch as (path: string) => Promise<unknown>;
    const ApiError = mod.ApiError as new (...args: unknown[]) => Error;

    mockFetch.mockRejectedValueOnce(new TypeError('Failed to fetch'));

    try {
      await apiFetch('/api/v1/test');
      expect.fail('ApiError가 throw되어야 합니다');
    } catch (e) {
      expect(e).toBeInstanceOf(ApiError);
      const err = e as { code: string; statusCode: number };
      expect(err.code).toBe('NETWORK_ERROR');
      expect(err.statusCode).toBe(0);
    }
  });

  it('요청 시 기본 Content-Type: application/json 헤더를 포함한다', async () => {
    const mod = await importModule('lib/api/client');
    const apiFetch = mod.apiFetch as (path: string) => Promise<unknown>;

    mockFetch.mockResolvedValueOnce({
      ok: true,
      json: async () => ({ status: 'success', data: null, error: null, metadata: null }),
    });

    await apiFetch('/api/v1/test');

    const callArgs = mockFetch.mock.calls[0];
    const options = callArgs[1] as RequestInit;
    const headers = options.headers as Record<string, string>;
    expect(headers['Content-Type']).toBe('application/json');
  });
});

// ============================================================
// AC-2: ApiError 클래스
// ============================================================
describe('AC-2: ApiError 클래스', () => {
  it('ApiError 클래스가 export 되어 있다', () => {
    const content = readFile('lib/api/client.ts');
    expect(content).toMatch(/export\s+class\s+ApiError/);
  });

  it('ApiError가 Error를 상속하여 instanceof Error가 true이다', async () => {
    const mod = await importModule('lib/api/client');
    const ApiError = mod.ApiError as new (code: string, message: string, statusCode: number, details?: Record<string, unknown>) => Error;

    const error = new ApiError('TEST_ERROR', '테스트 에러', 500);
    expect(error).toBeInstanceOf(Error);
  });

  it('code, message, statusCode 속성이 포함된다', async () => {
    const mod = await importModule('lib/api/client');
    const ApiError = mod.ApiError as new (code: string, message: string, statusCode: number) => Error & { code: string; statusCode: number };

    const error = new ApiError('NOT_FOUND', '리소스를 찾을 수 없습니다', 404);
    expect(error.code).toBe('NOT_FOUND');
    expect(error.message).toBe('리소스를 찾을 수 없습니다');
    expect(error.statusCode).toBe(404);
  });

  it('details 속성이 포함된다 (선택)', async () => {
    const mod = await importModule('lib/api/client');
    const ApiError = mod.ApiError as new (code: string, message: string, statusCode: number, details?: Record<string, unknown>) => Error & { details: Record<string, unknown> };

    const details = { field: 'email', reason: 'invalid format' };
    const error = new ApiError('VALIDATION_ERROR', '검증 실패', 400, details);
    expect(error.details).toEqual(details);
  });

  it('details가 없으면 빈 객체 또는 undefined이다', async () => {
    const mod = await importModule('lib/api/client');
    const ApiError = mod.ApiError as new (code: string, message: string, statusCode: number) => Error & { details?: Record<string, unknown> };

    const error = new ApiError('SERVER_ERROR', '서버 에러', 500);
    expect(
      error.details === undefined || Object.keys(error.details).length === 0
    ).toBe(true);
  });
});

// ============================================================
// AC-3: Experiments API 함수 (3개 엔드포인트)
// ============================================================
describe('AC-3: Experiments API 함수', () => {
  const mockFetch = vi.fn();

  beforeEach(() => {
    vi.stubGlobal('fetch', mockFetch);
    mockFetch.mockReset();
    vi.stubEnv('NEXT_PUBLIC_API_BASE_URL', 'http://test-api:8000');
    mockFetch.mockResolvedValue({
      ok: true,
      json: async () => ({ status: 'success', data: [], error: null, metadata: null }),
    });
  });

  it('experiments.ts 파일이 존재한다', () => {
    expect(fileExists('lib/api/experiments.ts')).toBe(true);
  });

  it('listExperiments()가 GET /api/v1/experiments를 호출한다', async () => {
    const mod = await importModule('lib/api/experiments');
    const listExperiments = mod.listExperiments as () => Promise<unknown>;

    await listExperiments();
    expect(mockFetch).toHaveBeenCalledWith(
      expect.stringContaining('/api/v1/experiments'),
      expect.objectContaining({ method: 'GET' })
    );
  });

  it('createExperiment(name)이 POST /api/v1/experiments를 호출한다', async () => {
    const mod = await importModule('lib/api/experiments');
    const createExperiment = mod.createExperiment as (name: string) => Promise<unknown>;

    await createExperiment('새 실험');

    expect(mockFetch).toHaveBeenCalledWith(
      expect.stringContaining('/api/v1/experiments'),
      expect.objectContaining({ method: 'POST' })
    );

    const callArgs = mockFetch.mock.calls[0];
    const body = JSON.parse(callArgs[1].body as string);
    expect(body.name).toBe('새 실험');
  });

  it('deleteExperiment(id)가 DELETE /api/v1/experiments/{id}를 호출한다', async () => {
    const mod = await importModule('lib/api/experiments');
    const deleteExperiment = mod.deleteExperiment as (id: string) => Promise<unknown>;

    await deleteExperiment('exp-123');
    expect(mockFetch).toHaveBeenCalledWith(
      expect.stringContaining('/api/v1/experiments/exp-123'),
      expect.objectContaining({ method: 'DELETE' })
    );
  });
});

// ============================================================
// AC-4: M1 API 함수 (11개 엔드포인트)
// ============================================================
describe('AC-4: M1 API 함수', () => {
  const mockFetch = vi.fn();

  beforeEach(() => {
    vi.stubGlobal('fetch', mockFetch);
    mockFetch.mockReset();
    vi.stubEnv('NEXT_PUBLIC_API_BASE_URL', 'http://test-api:8000');
    mockFetch.mockResolvedValue({
      ok: true,
      json: async () => ({ status: 'success', data: {}, error: null, metadata: null }),
    });
  });

  it('m1.ts 파일이 존재한다', () => {
    expect(fileExists('lib/api/m1.ts')).toBe(true);
  });

  it('listTemplates()가 GET /api/v1/m1/templates를 호출한다', async () => {
    const mod = await importModule('lib/api/m1');
    const listTemplates = mod.listTemplates as (agentType?: string) => Promise<unknown>;
    await listTemplates();
    expect(mockFetch).toHaveBeenCalledWith(
      expect.stringContaining('/api/v1/m1/templates'),
      expect.objectContaining({ method: 'GET' })
    );
  });

  it('listTemplates(agentType)이 쿼리 파라미터를 포함한다', async () => {
    const mod = await importModule('lib/api/m1');
    const listTemplates = mod.listTemplates as (agentType?: string) => Promise<unknown>;
    await listTemplates('chatbot');
    const url = mockFetch.mock.calls[0][0] as string;
    expect(url).toContain('agent_type=chatbot');
  });

  it('getTemplate(id)가 GET /api/v1/m1/templates/{id}를 호출한다', async () => {
    const mod = await importModule('lib/api/m1');
    const getTemplate = mod.getTemplate as (id: string) => Promise<unknown>;
    await getTemplate('tmpl-1');
    expect(mockFetch).toHaveBeenCalledWith(
      expect.stringContaining('/api/v1/m1/templates/tmpl-1'),
      expect.objectContaining({ method: 'GET' })
    );
  });

  it('createTemplate(data)이 POST /api/v1/m1/templates를 호출한다', async () => {
    const mod = await importModule('lib/api/m1');
    const createTemplate = mod.createTemplate as (data: Record<string, unknown>) => Promise<unknown>;
    await createTemplate({ name: '템플릿1' });
    expect(mockFetch).toHaveBeenCalledWith(
      expect.stringContaining('/api/v1/m1/templates'),
      expect.objectContaining({ method: 'POST' })
    );
  });

  it('updateTemplate(id, data)이 PUT /api/v1/m1/templates/{id}를 호출한다', async () => {
    const mod = await importModule('lib/api/m1');
    const updateTemplate = mod.updateTemplate as (id: string, data: Record<string, unknown>) => Promise<unknown>;
    await updateTemplate('tmpl-1', { name: '수정됨' });
    expect(mockFetch).toHaveBeenCalledWith(
      expect.stringContaining('/api/v1/m1/templates/tmpl-1'),
      expect.objectContaining({ method: 'PUT' })
    );
  });

  it('deleteTemplate(id)이 DELETE /api/v1/m1/templates/{id}를 호출한다', async () => {
    const mod = await importModule('lib/api/m1');
    const deleteTemplate = mod.deleteTemplate as (id: string) => Promise<unknown>;
    await deleteTemplate('tmpl-1');
    expect(mockFetch).toHaveBeenCalledWith(
      expect.stringContaining('/api/v1/m1/templates/tmpl-1'),
      expect.objectContaining({ method: 'DELETE' })
    );
  });

  it('generateTestCases(data)가 POST /api/v1/m1/generate를 호출한다', async () => {
    mockFetch.mockResolvedValueOnce({
      ok: true,
      json: async () => ({ status: 'success', data: { test_cases: [], total_generated: 0, generation_time_seconds: 0, llm_time_seconds: null, estimated_cost_usd: null }, error: null, metadata: null }),
    });
    const mod = await importModule('lib/api/m1');
    const generateTestCases = mod.generateTestCases as (data: Record<string, unknown>) => Promise<unknown>;
    await generateTestCases({ template_id: 'tmpl-1', num_questions: 10, seed_data_path: 's3://test' });
    expect(mockFetch).toHaveBeenCalledWith(
      expect.stringContaining('/api/v1/m1/generate'),
      expect.objectContaining({ method: 'POST' })
    );
  });

  it('validateTestCases(data)가 POST /api/v1/m1/validate를 호출한다', async () => {
    const mod = await importModule('lib/api/m1');
    const validateTestCases = mod.validateTestCases as (data: Record<string, unknown>) => Promise<unknown>;
    await validateTestCases({ test_case_ids: ['tc-1'] });
    expect(mockFetch).toHaveBeenCalledWith(
      expect.stringContaining('/api/v1/m1/validate'),
      expect.objectContaining({ method: 'POST' })
    );
  });

  it('runBenchmark(data)가 POST /api/v1/m1/benchmark를 호출한다', async () => {
    const mod = await importModule('lib/api/m1');
    const runBenchmark = mod.runBenchmark as (data: Record<string, unknown>) => Promise<unknown>;
    await runBenchmark({ test_cases: [{ id: '1', question: 'q', expected_answer: 'a', difficulty: 'easy', category: 'c', gold_label: 'PASSED', context: [], retrieval_gt: [] }], gold_labels: ['PASSED'] });
    expect(mockFetch).toHaveBeenCalledWith(
      expect.stringContaining('/api/v1/m1/benchmark'),
      expect.objectContaining({ method: 'POST' })
    );
  });

  it('startBatchGeneration(data)이 POST /api/v1/m1/batch를 호출한다', async () => {
    const mod = await importModule('lib/api/m1');
    const startBatchGeneration = mod.startBatchGeneration as (data: Record<string, unknown>) => Promise<unknown>;
    await startBatchGeneration({ template_id: 'tmpl-1', count: 100 });
    expect(mockFetch).toHaveBeenCalledWith(
      expect.stringContaining('/api/v1/m1/batch'),
      expect.objectContaining({ method: 'POST' })
    );
  });

  it('getBatchProgress(taskId)가 GET /api/v1/m1/batch/{taskId}/progress를 호출한다', async () => {
    const mod = await importModule('lib/api/m1');
    const getBatchProgress = mod.getBatchProgress as (taskId: string) => Promise<unknown>;
    await getBatchProgress('task-abc');
    expect(mockFetch).toHaveBeenCalledWith(
      expect.stringContaining('/api/v1/m1/batch/task-abc/progress'),
      expect.objectContaining({ method: 'GET' })
    );
  });
});

// ============================================================
// AC-5: M2 API 함수 (23개 엔드포인트)
// ============================================================
describe('AC-5: M2 API 함수', () => {
  const mockFetch = vi.fn();

  beforeEach(() => {
    vi.stubGlobal('fetch', mockFetch);
    mockFetch.mockReset();
    vi.stubEnv('NEXT_PUBLIC_API_BASE_URL', 'http://test-api:8000');
    mockFetch.mockResolvedValue({
      ok: true,
      json: async () => ({ status: 'success', data: {}, error: null, metadata: null }),
    });
  });

  it('m2.ts 파일이 존재한다', () => {
    expect(fileExists('lib/api/m2.ts')).toBe(true);
  });

  it('listSuites()가 GET /api/v1/m2/suites를 호출한다', async () => {
    const mod = await importModule('lib/api/m2');
    await (mod.listSuites as () => Promise<unknown>)();
    expect(mockFetch).toHaveBeenCalledWith(
      expect.stringContaining('/api/v1/m2/suites'),
      expect.objectContaining({ method: 'GET' })
    );
  });

  it('getSuite(id)가 GET /api/v1/m2/suites/{id}를 호출한다', async () => {
    const mod = await importModule('lib/api/m2');
    await (mod.getSuite as (id: string) => Promise<unknown>)('suite-1');
    expect(mockFetch).toHaveBeenCalledWith(
      expect.stringContaining('/api/v1/m2/suites/suite-1'),
      expect.objectContaining({ method: 'GET' })
    );
  });

  it('getSuiteCases(id)가 GET /api/v1/m2/suites/{id}/cases를 호출한다', async () => {
    const mod = await importModule('lib/api/m2');
    await (mod.getSuiteCases as (id: string) => Promise<unknown>)('suite-1');
    expect(mockFetch).toHaveBeenCalledWith(
      expect.stringContaining('/api/v1/m2/suites/suite-1/cases'),
      expect.objectContaining({ method: 'GET' })
    );
  });

  it('getSuiteSummary(id)가 GET /api/v1/m2/suites/{id}/summary를 호출한다', async () => {
    const mod = await importModule('lib/api/m2');
    await (mod.getSuiteSummary as (id: string) => Promise<unknown>)('suite-1');
    expect(mockFetch).toHaveBeenCalledWith(
      expect.stringContaining('/api/v1/m2/suites/suite-1/summary'),
      expect.objectContaining({ method: 'GET' })
    );
  });

  it('uploadSuite(data)가 POST /api/v1/m2/suites/upload를 호출한다', async () => {
    const mod = await importModule('lib/api/m2');
    await (mod.uploadSuite as (data: Record<string, unknown>) => Promise<unknown>)({ name: 'suite' });
    expect(mockFetch).toHaveBeenCalledWith(
      expect.stringContaining('/api/v1/m2/suites/upload'),
      expect.objectContaining({ method: 'POST' })
    );
  });

  it('deleteSuite(id)가 DELETE /api/v1/m2/suites/{id}를 호출한다', async () => {
    const mod = await importModule('lib/api/m2');
    await (mod.deleteSuite as (id: string) => Promise<unknown>)('suite-1');
    expect(mockFetch).toHaveBeenCalledWith(
      expect.stringContaining('/api/v1/m2/suites/suite-1'),
      expect.objectContaining({ method: 'DELETE' })
    );
  });

  it('testAgentConnection(config)이 POST /api/v1/m2/agent/test-connection을 호출한다', async () => {
    const mod = await importModule('lib/api/m2');
    await (mod.testAgentConnection as (config: Record<string, unknown>) => Promise<unknown>)({ endpoint: 'http://agent' });
    expect(mockFetch).toHaveBeenCalledWith(
      expect.stringContaining('/api/v1/m2/agent/test-connection'),
      expect.objectContaining({ method: 'POST' })
    );
  });

  it('getAvailableMetrics()가 GET /api/v1/m2/metrics를 호출한다', async () => {
    const mod = await importModule('lib/api/m2');
    await (mod.getAvailableMetrics as (category?: string) => Promise<unknown>)();
    expect(mockFetch).toHaveBeenCalledWith(
      expect.stringContaining('/api/v1/m2/metrics'),
      expect.objectContaining({ method: 'GET' })
    );
  });

  it('runEvaluation(data)이 POST /api/v1/m2/evaluate를 호출한다', async () => {
    const mod = await importModule('lib/api/m2');
    await (mod.runEvaluation as (data: Record<string, unknown>) => Promise<unknown>)({ suite_id: 'suite-1', metrics: ['accuracy'] });
    expect(mockFetch).toHaveBeenCalledWith(
      expect.stringContaining('/api/v1/m2/evaluate'),
      expect.objectContaining({ method: 'POST' })
    );
  });

  it('runEvaluationAsync(data)가 POST /api/v1/m2/evaluate/async를 호출한다', async () => {
    const mod = await importModule('lib/api/m2');
    await (mod.runEvaluationAsync as (data: Record<string, unknown>) => Promise<unknown>)({ suite_id: 'suite-1', metrics: ['accuracy'] });
    expect(mockFetch).toHaveBeenCalledWith(
      expect.stringContaining('/api/v1/m2/evaluate/async'),
      expect.objectContaining({ method: 'POST' })
    );
  });

  it('evaluateSingleCase(data)가 POST /api/v1/m2/evaluate/case를 호출한다', async () => {
    const mod = await importModule('lib/api/m2');
    await (mod.evaluateSingleCase as (data: Record<string, unknown>) => Promise<unknown>)({ case_id: 'case-1' });
    expect(mockFetch).toHaveBeenCalledWith(
      expect.stringContaining('/api/v1/m2/evaluate/case'),
      expect.objectContaining({ method: 'POST' })
    );
  });

  it('runRedteam(data)이 POST /api/v1/m2/redteam을 호출한다', async () => {
    const mod = await importModule('lib/api/m2');
    await (mod.runRedteam as (data: Record<string, unknown>) => Promise<unknown>)({ categories: ['injection'] });
    expect(mockFetch).toHaveBeenCalledWith(
      expect.stringContaining('/api/v1/m2/redteam'),
      expect.objectContaining({ method: 'POST' })
    );
  });

  it('runRedteamAsync(data)가 POST /api/v1/m2/redteam/async를 호출한다', async () => {
    const mod = await importModule('lib/api/m2');
    await (mod.runRedteamAsync as (data: Record<string, unknown>) => Promise<unknown>)({ categories: ['injection'] });
    expect(mockFetch).toHaveBeenCalledWith(
      expect.stringContaining('/api/v1/m2/redteam/async'),
      expect.objectContaining({ method: 'POST' })
    );
  });

  it('createEvaluationRun(data)이 POST /api/v1/m2/evaluation-runs를 호출한다', async () => {
    const mod = await importModule('lib/api/m2');
    await (mod.createEvaluationRun as (data: Record<string, unknown>) => Promise<unknown>)({ experiment_id: 'exp-1' });
    expect(mockFetch).toHaveBeenCalledWith(
      expect.stringContaining('/api/v1/m2/evaluation-runs'),
      expect.objectContaining({ method: 'POST' })
    );
  });

  it('completeEvaluationRun(runId, data)이 POST /api/v1/m2/evaluation-runs/{runId}/complete를 호출한다', async () => {
    const mod = await importModule('lib/api/m2');
    await (mod.completeEvaluationRun as (runId: string, data: Record<string, unknown>) => Promise<unknown>)(
      'run-1',
      { aggregate_metrics: { context_precision: 0.9 }, total_cases: 2, passed_cases: 1 }
    );
    expect(mockFetch).toHaveBeenCalledWith(
      expect.stringContaining('/api/v1/m2/evaluation-runs/run-1/complete'),
      expect.objectContaining({ method: 'POST' })
    );
  });

  it('listEvaluationRuns()가 GET /api/v1/m2/evaluation-runs를 호출한다', async () => {
    const mod = await importModule('lib/api/m2');
    await (mod.listEvaluationRuns as (experimentId?: string) => Promise<unknown>)();
    expect(mockFetch).toHaveBeenCalledWith(
      expect.stringContaining('/api/v1/m2/evaluation-runs'),
      expect.objectContaining({ method: 'GET' })
    );
  });

  it('getEvaluationRun(runId)가 GET /api/v1/m2/evaluation-runs/{runId}를 호출한다', async () => {
    const mod = await importModule('lib/api/m2');
    await (mod.getEvaluationRun as (runId: string) => Promise<unknown>)('run-1');
    expect(mockFetch).toHaveBeenCalledWith(
      expect.stringContaining('/api/v1/m2/evaluation-runs/run-1'),
      expect.objectContaining({ method: 'GET' })
    );
  });

  it('getTaskStatus(taskId)가 GET /api/v1/m2/tasks/{taskId}/status를 호출한다', async () => {
    const mod = await importModule('lib/api/m2');
    await (mod.getTaskStatus as (taskId: string) => Promise<unknown>)('task-1');
    expect(mockFetch).toHaveBeenCalledWith(
      expect.stringContaining('/api/v1/m2/tasks/task-1/status'),
      expect.objectContaining({ method: 'GET' })
    );
  });

  it('prioritizeFindings(data)가 POST /api/v1/m2/redteam/prioritize를 호출한다', async () => {
    const mod = await importModule('lib/api/m2');
    await (mod.prioritizeFindings as (data: Record<string, unknown>) => Promise<unknown>)({ findings: [] });
    expect(mockFetch).toHaveBeenCalledWith(
      expect.stringContaining('/api/v1/m2/redteam/prioritize'),
      expect.objectContaining({ method: 'POST' })
    );
  });

  it('exportConfig(data)가 POST /api/v1/m2/configs/export를 호출한다', async () => {
    const mod = await importModule('lib/api/m2');
    await (mod.exportConfig as (data: Record<string, unknown>) => Promise<unknown>)({ config_id: 'cfg-1' });
    expect(mockFetch).toHaveBeenCalledWith(
      expect.stringContaining('/api/v1/m2/configs/export'),
      expect.objectContaining({ method: 'POST' })
    );
  });

  it('importConfig(data)가 POST /api/v1/m2/configs/import를 호출한다', async () => {
    const mod = await importModule('lib/api/m2');
    await (mod.importConfig as (data: Record<string, unknown>) => Promise<unknown>)({ yaml_content: 'key: value' });
    expect(mockFetch).toHaveBeenCalledWith(
      expect.stringContaining('/api/v1/m2/configs/import'),
      expect.objectContaining({ method: 'POST' })
    );
  });

  it('saveConfig(data)가 POST /api/v1/m2/configs/save를 호출한다', async () => {
    const mod = await importModule('lib/api/m2');
    await (mod.saveConfig as (data: Record<string, unknown>) => Promise<unknown>)({ name: 'my-config' });
    expect(mockFetch).toHaveBeenCalledWith(
      expect.stringContaining('/api/v1/m2/configs/save'),
      expect.objectContaining({ method: 'POST' })
    );
  });

  it('listConfigs()가 GET /api/v1/m2/configs를 호출한다', async () => {
    const mod = await importModule('lib/api/m2');
    await (mod.listConfigs as () => Promise<unknown>)();
    expect(mockFetch).toHaveBeenCalledWith(
      expect.stringContaining('/api/v1/m2/configs'),
      expect.objectContaining({ method: 'GET' })
    );
  });

  it('loadConfig(configId)가 GET /api/v1/m2/configs/{configId}를 호출한다', async () => {
    const mod = await importModule('lib/api/m2');
    await (mod.loadConfig as (configId: string) => Promise<unknown>)('cfg-1');
    expect(mockFetch).toHaveBeenCalledWith(
      expect.stringContaining('/api/v1/m2/configs/cfg-1'),
      expect.objectContaining({ method: 'GET' })
    );
  });
});

// ============================================================
// AC-6: M3 API 함수 (14개 엔드포인트)
// ============================================================
describe('AC-6: M3 API 함수', () => {
  const mockFetch = vi.fn();

  beforeEach(() => {
    vi.stubGlobal('fetch', mockFetch);
    mockFetch.mockReset();
    vi.stubEnv('NEXT_PUBLIC_API_BASE_URL', 'http://test-api:8000');
    mockFetch.mockResolvedValue({
      ok: true,
      json: async () => ({ status: 'success', data: {}, error: null, metadata: null }),
    });
  });

  it('m3.ts 파일이 존재한다', () => {
    expect(fileExists('lib/api/m3.ts')).toBe(true);
  });

  it('getPipelineRegistry()가 GET /api/v1/m3/pipeline/registry를 호출한다', async () => {
    const mod = await importModule('lib/api/m3');
    await (mod.getPipelineRegistry as () => Promise<unknown>)();
    expect(mockFetch).toHaveBeenCalledWith(
      expect.stringContaining('/api/v1/m3/pipeline/registry'),
      expect.objectContaining({ method: 'GET' })
    );
  });

  it('createPipelineConfig(data)가 POST /api/v1/m3/pipeline/config를 호출한다', async () => {
    const mod = await importModule('lib/api/m3');
    await (mod.createPipelineConfig as (data: Record<string, unknown>) => Promise<unknown>)({ nodes: [] });
    expect(mockFetch).toHaveBeenCalledWith(
      expect.stringContaining('/api/v1/m3/pipeline/config'),
      expect.objectContaining({ method: 'POST' })
    );
  });

  it('startOptimization(data)이 POST /api/v1/m3/optimization/start를 호출한다', async () => {
    const mod = await importModule('lib/api/m3');
    await (mod.startOptimization as (data: Record<string, unknown>) => Promise<unknown>)({ config_id: 'cfg-1' });
    expect(mockFetch).toHaveBeenCalledWith(
      expect.stringContaining('/api/v1/m3/optimization/start'),
      expect.objectContaining({ method: 'POST' })
    );
  });

  it('getOptimizationRun(id)가 GET /api/v1/m3/optimization/{id}를 호출한다', async () => {
    const mod = await importModule('lib/api/m3');
    await (mod.getOptimizationRun as (id: string) => Promise<unknown>)('opt-1');
    expect(mockFetch).toHaveBeenCalledWith(
      expect.stringContaining('/api/v1/m3/optimization/opt-1'),
      expect.objectContaining({ method: 'GET' })
    );
  });

  it('getOptimizationStatus(taskId)가 GET /api/v1/m3/optimization/task/{taskId}/status를 호출한다', async () => {
    const mod = await importModule('lib/api/m3');
    await (mod.getOptimizationStatus as (taskId: string) => Promise<unknown>)('task-1');
    expect(mockFetch).toHaveBeenCalledWith(
      expect.stringContaining('/api/v1/m3/optimization/task/task-1/status'),
      expect.objectContaining({ method: 'GET' })
    );
  });

  it('getOptimizationReport(id)가 GET /api/v1/m3/optimization/{id}/report를 호출한다', async () => {
    const mod = await importModule('lib/api/m3');
    await (mod.getOptimizationReport as (id: string) => Promise<unknown>)('opt-1');
    expect(mockFetch).toHaveBeenCalledWith(
      expect.stringContaining('/api/v1/m3/optimization/opt-1/report'),
      expect.objectContaining({ method: 'GET' })
    );
  });

  it('exportConfig(data)가 POST /api/v1/m3/config/export를 호출한다', async () => {
    const mod = await importModule('lib/api/m3');
    await (mod.exportConfig as (data: Record<string, unknown>) => Promise<unknown>)({ config_id: 'cfg-1' });
    expect(mockFetch).toHaveBeenCalledWith(
      expect.stringContaining('/api/v1/m3/config/export'),
      expect.objectContaining({ method: 'POST' })
    );
  });

  it('importConfig(data)가 POST /api/v1/m3/config/import를 호출한다', async () => {
    const mod = await importModule('lib/api/m3');
    await (mod.importConfig as (data: Record<string, unknown>) => Promise<unknown>)({ yaml_content: 'key: value' });
    expect(mockFetch).toHaveBeenCalledWith(
      expect.stringContaining('/api/v1/m3/config/import'),
      expect.objectContaining({ method: 'POST' })
    );
  });

  it('saveConfig(data)가 POST /api/v1/m3/config/save를 호출한다', async () => {
    const mod = await importModule('lib/api/m3');
    await (mod.saveConfig as (data: Record<string, unknown>) => Promise<unknown>)({ name: 'my-config' });
    expect(mockFetch).toHaveBeenCalledWith(
      expect.stringContaining('/api/v1/m3/config/save'),
      expect.objectContaining({ method: 'POST' })
    );
  });

  it('listConfigs()가 GET /api/v1/m3/config를 호출한다', async () => {
    const mod = await importModule('lib/api/m3');
    await (mod.listConfigs as () => Promise<unknown>)();
    expect(mockFetch).toHaveBeenCalledWith(
      expect.stringContaining('/api/v1/m3/config'),
      expect.objectContaining({ method: 'GET' })
    );
  });

  it('loadConfig(configId)가 GET /api/v1/m3/config/{configId}를 호출한다', async () => {
    const mod = await importModule('lib/api/m3');
    await (mod.loadConfig as (configId: string) => Promise<unknown>)('cfg-1');
    expect(mockFetch).toHaveBeenCalledWith(
      expect.stringContaining('/api/v1/m3/config/cfg-1'),
      expect.objectContaining({ method: 'GET' })
    );
  });

  it('listExperimentSuites(experimentId)가 GET /api/v1/m3/experiments/{id}/test-suites를 호출한다', async () => {
    const mod = await importModule('lib/api/m3');
    await (mod.listExperimentSuites as (experimentId: string) => Promise<unknown>)('exp-1');
    expect(mockFetch).toHaveBeenCalledWith(
      expect.stringContaining('/api/v1/m3/experiments/exp-1/test-suites'),
      expect.objectContaining({ method: 'GET' })
    );
  });

  it('getDataHints(experimentId)가 GET /api/v1/m3/experiments/{id}/data-hints를 호출한다', async () => {
    const mod = await importModule('lib/api/m3');
    await (mod.getDataHints as (experimentId: string) => Promise<unknown>)('exp-1');
    expect(mockFetch).toHaveBeenCalledWith(
      expect.stringContaining('/api/v1/m3/experiments/exp-1/data-hints'),
      expect.objectContaining({ method: 'GET' })
    );
  });
});

// ============================================================
// AC-7: Pipeline API 함수 (4개 엔드포인트)
// ============================================================
describe('AC-7: Pipeline API 함수', () => {
  const mockFetch = vi.fn();

  beforeEach(() => {
    vi.stubGlobal('fetch', mockFetch);
    mockFetch.mockReset();
    vi.stubEnv('NEXT_PUBLIC_API_BASE_URL', 'http://test-api:8000');
    mockFetch.mockResolvedValue({
      ok: true,
      json: async () => ({ status: 'success', data: {}, error: null, metadata: null }),
    });
  });

  it('pipeline.ts 파일이 존재한다', () => {
    expect(fileExists('lib/api/pipeline.ts')).toBe(true);
  });

  it('triggerPipeline(data)이 POST /api/v1/pipeline/trigger를 호출한다', async () => {
    const mod = await importModule('lib/api/pipeline');
    await (mod.triggerPipeline as (data: Record<string, unknown>) => Promise<unknown>)({ experiment_id: 'exp-1' });
    expect(mockFetch).toHaveBeenCalledWith(
      expect.stringContaining('/api/v1/pipeline/trigger'),
      expect.objectContaining({ method: 'POST' })
    );
  });

  it('getPipelineStatus(runId)가 GET /api/v1/pipeline/status/{runId}를 호출한다', async () => {
    const mod = await importModule('lib/api/pipeline');
    await (mod.getPipelineStatus as (runId: string) => Promise<unknown>)('run-1');
    expect(mockFetch).toHaveBeenCalledWith(
      expect.stringContaining('/api/v1/pipeline/status/run-1'),
      expect.objectContaining({ method: 'GET' })
    );
  });

  it('listPipelineRuns()가 GET /api/v1/pipeline/runs를 호출한다', async () => {
    const mod = await importModule('lib/api/pipeline');
    await (mod.listPipelineRuns as (limit?: number) => Promise<unknown>)();
    expect(mockFetch).toHaveBeenCalledWith(
      expect.stringContaining('/api/v1/pipeline/runs'),
      expect.objectContaining({ method: 'GET' })
    );
  });

  it('listPipelineRuns(limit)가 쿼리 파라미터를 포함한다', async () => {
    const mod = await importModule('lib/api/pipeline');
    await (mod.listPipelineRuns as (limit?: number) => Promise<unknown>)(5);
    const url = mockFetch.mock.calls[0][0] as string;
    expect(url).toContain('limit=5');
  });

  it('retryPipeline(runId)이 POST /api/v1/pipeline/{runId}/retry를 호출한다', async () => {
    const mod = await importModule('lib/api/pipeline');
    await (mod.retryPipeline as (runId: string, configOverride?: Record<string, unknown>) => Promise<unknown>)('run-1');
    expect(mockFetch).toHaveBeenCalledWith(
      expect.stringContaining('/api/v1/pipeline/run-1/retry'),
      expect.objectContaining({ method: 'POST' })
    );
  });
});

// ============================================================
// AC-8: Transfer API 함수 (3개 엔드포인트)
// ============================================================
describe('AC-8: Transfer API 함수', () => {
  const mockFetch = vi.fn();

  beforeEach(() => {
    vi.stubGlobal('fetch', mockFetch);
    mockFetch.mockReset();
    vi.stubEnv('NEXT_PUBLIC_API_BASE_URL', 'http://test-api:8000');
    mockFetch.mockResolvedValue({
      ok: true,
      json: async () => ({ status: 'success', data: {}, error: null, metadata: null }),
    });
  });

  it('transfer.ts 파일이 존재한다', () => {
    expect(fileExists('lib/api/transfer.ts')).toBe(true);
  });

  it('transferTestcases(data)가 POST /api/v1/transfer/testcases를 호출한다', async () => {
    const mod = await importModule('lib/api/transfer');
    await (mod.transferTestcases as (data: Record<string, unknown>) => Promise<unknown>)({ experiment_id: 'exp-1', suite_name: 'test', test_cases: [{ id: '1', question: 'q', expected_answer: 'a', difficulty: 'easy', category: 'c', gold_label: 'PASSED', context: [], retrieval_gt: [] }] });
    expect(mockFetch).toHaveBeenCalledWith(
      expect.stringContaining('/api/v1/transfer/testcases'),
      expect.objectContaining({ method: 'POST' })
    );
  });

  it('transferResults(data)가 POST /api/v1/transfer/results를 호출한다', async () => {
    const mod = await importModule('lib/api/transfer');
    await (mod.transferResults as (data: Record<string, unknown>) => Promise<unknown>)({ evaluation_run_id: 'run-1' });
    expect(mockFetch).toHaveBeenCalledWith(
      expect.stringContaining('/api/v1/transfer/results'),
      expect.objectContaining({ method: 'POST' })
    );
  });

  it('transferFeedback(data)가 POST /api/v1/transfer/feedback를 호출한다', async () => {
    const mod = await importModule('lib/api/transfer');
    await (mod.transferFeedback as (data: Record<string, unknown>) => Promise<unknown>)({ optimization_id: 'opt-1' });
    expect(mockFetch).toHaveBeenCalledWith(
      expect.stringContaining('/api/v1/transfer/feedback'),
      expect.objectContaining({ method: 'POST' })
    );
  });
});

// ============================================================
// AC-9: Multipart 파일 업로드 처리
// ============================================================
describe('AC-9: Multipart 파일 업로드 처리', () => {
  const mockFetch = vi.fn();

  beforeEach(() => {
    vi.stubGlobal('fetch', mockFetch);
    mockFetch.mockReset();
    vi.stubEnv('NEXT_PUBLIC_API_BASE_URL', 'http://test-api:8000');
    mockFetch.mockResolvedValue({
      ok: true,
      json: async () => ({ status: 'success', data: {}, error: null, metadata: null }),
    });
  });

  it('FormData body 전송 시 Content-Type 헤더가 제거된다', async () => {
    const mod = await importModule('lib/api/client');
    const apiFetch = mod.apiFetch as (path: string, options?: RequestInit) => Promise<unknown>;

    const formData = new FormData();
    formData.append('file', new Blob(['test']), 'test.txt');

    await apiFetch('/api/v1/m1/seed-data', {
      method: 'POST',
      body: formData,
    });

    const callArgs = mockFetch.mock.calls[0];
    const options = callArgs[1] as RequestInit;
    const headers = options.headers as Record<string, string>;

    // Content-Type이 명시적으로 설정되지 않아야 함 (브라우저 자동 설정)
    expect(headers['Content-Type']).toBeUndefined();
  });

  it('uploadSeedData(file)가 FormData로 파일을 전달한다', async () => {
    const mod = await importModule('lib/api/m1');
    const uploadSeedData = mod.uploadSeedData as (file: File) => Promise<unknown>;

    const file = new File(['seed data content'], 'seed.txt', { type: 'text/plain' });
    await uploadSeedData(file);

    const callArgs = mockFetch.mock.calls[0];
    const options = callArgs[1] as RequestInit;

    // body가 FormData인지 확인
    expect(options.body).toBeInstanceOf(FormData);
  });
});

// ============================================================
// AC-10: YAML 바이너리 다운로드
// ============================================================
describe('AC-10: YAML 바이너리 다운로드', () => {
  const mockFetch = vi.fn();

  beforeEach(() => {
    vi.stubGlobal('fetch', mockFetch);
    mockFetch.mockReset();
    vi.stubEnv('NEXT_PUBLIC_API_BASE_URL', 'http://test-api:8000');
  });

  it('downloadOptimizationYaml(id)이 response.blob()을 호출하여 Blob을 반환한다', async () => {
    const mod = await importModule('lib/api/m3');
    const downloadOptimizationYaml = mod.downloadOptimizationYaml as (id: string) => Promise<Blob>;

    const mockBlob = new Blob(['yaml: content'], { type: 'application/x-yaml' });
    mockFetch.mockResolvedValueOnce({
      ok: true,
      blob: async () => mockBlob,
    });

    const result = await downloadOptimizationYaml('opt-1');
    expect(result).toBeInstanceOf(Blob);
  });

  it('downloadOptimizationYaml은 apiFetch를 사용하지 않고 직접 fetch를 호출한다', async () => {
    const mod = await importModule('lib/api/m3');
    const downloadOptimizationYaml = mod.downloadOptimizationYaml as (id: string) => Promise<Blob>;

    mockFetch.mockResolvedValueOnce({
      ok: true,
      blob: async () => new Blob(['yaml: content']),
    });

    await downloadOptimizationYaml('opt-1');

    // fetch가 직접 호출되었는지 확인 — URL에 /report/download 경로 포함
    const callArgs = mockFetch.mock.calls[0];
    const url = callArgs[0] as string;
    expect(url).toContain('/api/v1/m3/optimization/opt-1/report/download');
  });

  it('downloadOptimizationYaml은 HTTP 에러 시 에러를 throw한다', async () => {
    const mod = await importModule('lib/api/m3');
    const downloadOptimizationYaml = mod.downloadOptimizationYaml as (id: string) => Promise<Blob>;

    mockFetch.mockResolvedValueOnce({
      ok: false,
      status: 404,
      statusText: 'Not Found',
    });

    await expect(downloadOptimizationYaml('nonexistent')).rejects.toThrow();
  });
});

// ============================================================
// AC-11: 타입 정의 — FastAPI 스키마 대응
// ============================================================
describe('AC-11: 타입 정의 — FastAPI 스키마 대응', () => {
  it('lib/types/api.ts 파일이 존재한다', () => {
    expect(fileExists('lib/types/api.ts')).toBe(true);
  });

  it('lib/types/common.ts 파일이 존재한다', () => {
    expect(fileExists('lib/types/common.ts')).toBe(true);
  });

  it.each([
    'lib/types/experiments.ts',
    'lib/types/m1.ts',
    'lib/types/m2.ts',
    'lib/types/m3.ts',
    'lib/types/pipeline.ts',
    'lib/types/transfer.ts',
    'lib/types/index.ts',
  ])('모듈별 타입 파일 "%s"가 존재한다', (typePath) => {
    expect(fileExists(typePath)).toBe(true);
  });

  it('api.ts에 APIResponse 타입이 정의되어 있다', () => {
    const content = readFile('lib/types/api.ts');
    expect(content).toMatch(/export\s+(interface|type)\s+APIResponse/);
  });

  it('api.ts에 ErrorDetail 타입이 정의되어 있다', () => {
    const content = readFile('lib/types/api.ts');
    expect(content).toMatch(/export\s+(interface|type)\s+ErrorDetail/);
  });

  it('common.ts에 UUID 타입이 정의되어 있다', () => {
    const content = readFile('lib/types/common.ts');
    expect(content).toMatch(/export\s+type\s+UUID/);
  });

  it('common.ts에 Timestamp 타입이 정의되어 있다', () => {
    const content = readFile('lib/types/common.ts');
    expect(content).toMatch(/export\s+type\s+Timestamp/);
  });

  it('index.ts가 모든 타입을 re-export한다', () => {
    const content = readFile('lib/types/index.ts');
    // 최소한 주요 모듈 re-export 확인
    expect(content).toContain("from './api'");
    expect(content).toContain("from './common'");
    expect(content).toContain("from './m1'");
    expect(content).toContain("from './m2'");
    expect(content).toContain("from './m3'");
  });
});

// ============================================================
// AC-12: 환경변수 기반 API Base URL
// ============================================================
describe('AC-12: 환경변수 기반 API Base URL', () => {
  const mockFetch = vi.fn();

  beforeEach(() => {
    vi.stubGlobal('fetch', mockFetch);
    mockFetch.mockReset();
    mockFetch.mockResolvedValue({
      ok: true,
      json: async () => ({ status: 'success', data: null, error: null, metadata: null }),
    });
  });

  it('client.ts 파일에서 NEXT_PUBLIC_API_BASE_URL을 참조한다', () => {
    const content = readFile('lib/api/client.ts');
    expect(content).toContain('NEXT_PUBLIC_API_BASE_URL');
  });

  it('NEXT_PUBLIC_API_BASE_URL이 설정되면 해당 URL을 사용한다', async () => {
    vi.stubEnv('NEXT_PUBLIC_API_BASE_URL', 'http://custom-api:9000');

    const mod = await importModule('lib/api/client');
    const apiFetch = mod.apiFetch as (path: string) => Promise<unknown>;
    await apiFetch('/api/v1/test');

    const url = mockFetch.mock.calls[0][0] as string;
    expect(url).toContain('http://custom-api:9000');
  });

  it('NEXT_PUBLIC_API_BASE_URL이 없으면 http://localhost:8000을 기본값으로 사용한다', async () => {
    // env가 undefined일 때만 fallback (빈 문자열은 상대경로 프록시용으로 유효)
    delete process.env.NEXT_PUBLIC_API_BASE_URL;

    const mod = await importModule('lib/api/client');
    const apiFetch = mod.apiFetch as (path: string) => Promise<unknown>;
    await apiFetch('/api/v1/test');

    const url = mockFetch.mock.calls[0][0] as string;
    expect(url).toContain('http://localhost:8000');
  });
});
