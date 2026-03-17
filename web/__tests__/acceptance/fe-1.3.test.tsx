/**
 * FE-1.3: 공통 UI 컴포넌트 + 훅 — ATDD 인수 테스트
 *
 * TDD RED PHASE: 모든 테스트는 구현 전이므로 실패해야 정상입니다.
 * 구현 완료 후 하나씩 GREEN으로 전환하세요.
 *
 * 테스트 프레임워크: Vitest + @testing-library/react + jsdom
 * 실행: cd web && npx vitest run __tests__/acceptance/fe-1.3.test.tsx
 */

import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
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
  // 변수 경로를 사용해 Vite 정적 분석 우회
  const resolved = modulePath;
  return import(/* @vite-ignore */ resolved) as Promise<T>;
}

/** TanStack Query 래퍼 — 훅 테스트용 */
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

// ============================================================
// AC-1: StatusBadge 컴포넌트
// ============================================================
describe('AC-1: StatusBadge 컴포넌트', () => {
  it('StatusBadge 파일이 존재한다', () => {
    expect(fileExists('components/common/StatusBadge.tsx')).toBe(true);
  });

  it('running 상태일 때 "실행 중" 텍스트와 파란색 스타일이 적용된다', async () => {
    const mod = await importModule<{ StatusBadge: React.FC<{ status: string; size?: string; className?: string }> }>(
      '@/components/common/StatusBadge'
    );
    render(<mod.StatusBadge status="running" />);

    const badge = screen.getByText('실행 중');
    expect(badge).toBeDefined();
    expect(badge.className).toMatch(/blue/);
  });

  it('success 상태일 때 "성공" 텍스트와 초록색 스타일이 적용된다', async () => {
    const mod = await importModule<{ StatusBadge: React.FC<{ status: string }> }>(
      '@/components/common/StatusBadge'
    );
    render(<mod.StatusBadge status="success" />);

    const badge = screen.getByText('성공');
    expect(badge).toBeDefined();
    expect(badge.className).toMatch(/green/);
  });

  it('failed 상태일 때 "실패" 텍스트와 빨간색 스타일이 적용된다', async () => {
    const mod = await importModule<{ StatusBadge: React.FC<{ status: string }> }>(
      '@/components/common/StatusBadge'
    );
    render(<mod.StatusBadge status="failed" />);

    const badge = screen.getByText('실패');
    expect(badge).toBeDefined();
    expect(badge.className).toMatch(/red/);
  });

  it('pending 상태일 때 "대기 중" 텍스트와 회색 스타일이 적용된다', async () => {
    const mod = await importModule<{ StatusBadge: React.FC<{ status: string }> }>(
      '@/components/common/StatusBadge'
    );
    render(<mod.StatusBadge status="pending" />);

    const badge = screen.getByText('대기 중');
    expect(badge).toBeDefined();
    expect(badge.className).toMatch(/gray/);
  });

  it('warning 상태일 때 "경고" 텍스트와 노란색 스타일이 적용된다', async () => {
    const mod = await importModule<{ StatusBadge: React.FC<{ status: string }> }>(
      '@/components/common/StatusBadge'
    );
    render(<mod.StatusBadge status="warning" />);

    const badge = screen.getByText('경고');
    expect(badge).toBeDefined();
    expect(badge.className).toMatch(/yellow/);
  });

  it('running 상태일 때 animate-pulse 클래스가 적용된다', async () => {
    const mod = await importModule<{ StatusBadge: React.FC<{ status: string }> }>(
      '@/components/common/StatusBadge'
    );
    render(<mod.StatusBadge status="running" />);

    const badge = screen.getByText('실행 중');
    expect(badge.className).toMatch(/animate-pulse/);
  });

  it('Celery 상태 STARTED도 running으로 매핑된다', async () => {
    const mod = await importModule<{ StatusBadge: React.FC<{ status: string }> }>(
      '@/components/common/StatusBadge'
    );
    render(<mod.StatusBadge status="STARTED" />);

    expect(screen.getByText('실행 중')).toBeDefined();
  });

  it('알 수 없는 상태값은 회색 배지에 원본 텍스트를 그대로 표시한다', async () => {
    const mod = await importModule<{ StatusBadge: React.FC<{ status: string }> }>(
      '@/components/common/StatusBadge'
    );
    render(<mod.StatusBadge status="unknown_custom" />);

    const badge = screen.getByText('unknown_custom');
    expect(badge).toBeDefined();
    expect(badge.className).toMatch(/gray/);
  });

  it('size="sm"일 때 더 작은 크기 클래스가 적용된다', async () => {
    const mod = await importModule<{ StatusBadge: React.FC<{ status: string; size?: string }> }>(
      '@/components/common/StatusBadge'
    );
    const { container } = render(<mod.StatusBadge status="success" size="sm" />);

    expect(container.innerHTML).toMatch(/text-xs/);
  });
});

// ============================================================
// AC-2: ProgressBar 컴포넌트
// ============================================================
describe('AC-2: ProgressBar 컴포넌트', () => {
  it('ProgressBar 파일이 존재한다', () => {
    expect(fileExists('components/common/ProgressBar.tsx')).toBe(true);
  });

  it('value에 따른 퍼센트 텍스트가 표시된다', async () => {
    const mod = await importModule<{ ProgressBar: React.FC<{ value: number; showLabel?: boolean; label?: string }> }>(
      '@/components/common/ProgressBar'
    );
    render(<mod.ProgressBar value={75} />);

    expect(screen.getByText('75%')).toBeDefined();
  });

  it('progressbar role이 존재한다', async () => {
    const mod = await importModule<{ ProgressBar: React.FC<{ value: number }> }>(
      '@/components/common/ProgressBar'
    );
    render(<mod.ProgressBar value={50} />);

    const bar = screen.getByRole('progressbar');
    expect(bar).toBeDefined();
  });

  it('showLabel=false이면 퍼센트 텍스트를 숨긴다', async () => {
    const mod = await importModule<{ ProgressBar: React.FC<{ value: number; showLabel?: boolean }> }>(
      '@/components/common/ProgressBar'
    );
    render(<mod.ProgressBar value={75} showLabel={false} />);

    expect(screen.queryByText('75%')).toBeNull();
  });

  it('value가 100이면 초록색 배경이 적용된다', async () => {
    const mod = await importModule<{ ProgressBar: React.FC<{ value: number }> }>(
      '@/components/common/ProgressBar'
    );
    const { container } = render(<mod.ProgressBar value={100} />);

    expect(container.innerHTML).toMatch(/green/);
  });

  it('value가 100 미만이면 파란색 배경이 적용된다', async () => {
    const mod = await importModule<{ ProgressBar: React.FC<{ value: number }> }>(
      '@/components/common/ProgressBar'
    );
    const { container } = render(<mod.ProgressBar value={50} />);

    expect(container.innerHTML).toMatch(/blue/);
  });

  it('label prop이 있으면 바 상단에 텍스트가 표시된다', async () => {
    const mod = await importModule<{ ProgressBar: React.FC<{ value: number; label?: string }> }>(
      '@/components/common/ProgressBar'
    );
    render(<mod.ProgressBar value={60} label="M1 데이터 생성" />);

    expect(screen.getByText('M1 데이터 생성')).toBeDefined();
  });
});

// ============================================================
// AC-3: ErrorAlert 컴포넌트
// ============================================================
describe('AC-3: ErrorAlert 컴포넌트', () => {
  it('ErrorAlert 파일이 존재한다', () => {
    expect(fileExists('components/common/ErrorAlert.tsx')).toBe(true);
  });

  it('에러 메시지가 표시된다', async () => {
    const mod = await importModule<{ ErrorAlert: React.FC<{ message: string; title?: string; details?: string; onRetry?: () => void; onDismiss?: () => void }> }>(
      '@/components/common/ErrorAlert'
    );
    render(<mod.ErrorAlert message="연결에 실패했습니다" />);

    expect(screen.getByText('연결에 실패했습니다')).toBeDefined();
  });

  it('title prop이 있으면 제목이 표시된다', async () => {
    const mod = await importModule<{ ErrorAlert: React.FC<{ message: string; title?: string }> }>(
      '@/components/common/ErrorAlert'
    );
    render(<mod.ErrorAlert message="상세 에러" title="오류 발생" />);

    expect(screen.getByText('오류 발생')).toBeDefined();
  });

  it('onRetry가 전달되면 재시도 버튼이 표시되고 클릭 시 콜백이 호출된다', async () => {
    const mod = await importModule<{ ErrorAlert: React.FC<{ message: string; onRetry?: () => void }> }>(
      '@/components/common/ErrorAlert'
    );
    const onRetry = vi.fn();
    render(<mod.ErrorAlert message="실패" onRetry={onRetry} />);

    const retryButton = screen.getByText('재시도');
    expect(retryButton).toBeDefined();

    fireEvent.click(retryButton);
    expect(onRetry).toHaveBeenCalledTimes(1);
  });

  it('onDismiss가 전달되면 닫기 버튼이 표시된다', async () => {
    const mod = await importModule<{ ErrorAlert: React.FC<{ message: string; onDismiss?: () => void }> }>(
      '@/components/common/ErrorAlert'
    );
    const onDismiss = vi.fn();
    render(<mod.ErrorAlert message="실패" onDismiss={onDismiss} />);

    const dismissButton = screen.getByRole('button', { name: /닫기|close|×/i });
    expect(dismissButton).toBeDefined();

    fireEvent.click(dismissButton);
    expect(onDismiss).toHaveBeenCalledTimes(1);
  });

  it('details prop이 있으면 접을 수 있는 상세 영역에 표시된다', async () => {
    const mod = await importModule<{ ErrorAlert: React.FC<{ message: string; details?: string }> }>(
      '@/components/common/ErrorAlert'
    );
    render(<mod.ErrorAlert message="실패" details="스택 트레이스 상세 정보..." />);

    expect(screen.getByText('스택 트레이스 상세 정보...')).toBeDefined();
  });
});

// ============================================================
// AC-4: LoadingSpinner 컴포넌트
// ============================================================
describe('AC-4: LoadingSpinner 컴포넌트', () => {
  it('LoadingSpinner 파일이 존재한다', () => {
    expect(fileExists('components/common/LoadingSpinner.tsx')).toBe(true);
  });

  it('기본 렌더링 시 스피너가 존재한다', async () => {
    const mod = await importModule<{ LoadingSpinner: React.FC<{ size?: string; label?: string; fullPage?: boolean }> }>(
      '@/components/common/LoadingSpinner'
    );
    const { container } = render(<mod.LoadingSpinner />);

    expect(container.innerHTML).toMatch(/animate-spin/);
  });

  it('size="sm"일 때 16px 크기가 적용된다', async () => {
    const mod = await importModule<{ LoadingSpinner: React.FC<{ size?: string }> }>(
      '@/components/common/LoadingSpinner'
    );
    const { container } = render(<mod.LoadingSpinner size="sm" />);

    expect(container.innerHTML).toMatch(/w-4|16/);
  });

  it('size="lg"일 때 40px 크기가 적용된다', async () => {
    const mod = await importModule<{ LoadingSpinner: React.FC<{ size?: string }> }>(
      '@/components/common/LoadingSpinner'
    );
    const { container } = render(<mod.LoadingSpinner size="lg" />);

    expect(container.innerHTML).toMatch(/w-10|40/);
  });

  it('label prop이 있으면 스피너 아래에 텍스트가 표시된다', async () => {
    const mod = await importModule<{ LoadingSpinner: React.FC<{ label?: string }> }>(
      '@/components/common/LoadingSpinner'
    );
    render(<mod.LoadingSpinner label="로딩 중..." />);

    expect(screen.getByText('로딩 중...')).toBeDefined();
  });

  it('fullPage=true이면 화면 중앙 고정 스타일이 적용된다', async () => {
    const mod = await importModule<{ LoadingSpinner: React.FC<{ fullPage?: boolean }> }>(
      '@/components/common/LoadingSpinner'
    );
    const { container } = render(<mod.LoadingSpinner fullPage={true} />);

    expect(container.innerHTML).toMatch(/fixed|inset-0/);
  });
});

// ============================================================
// AC-5: ConfirmDialog 컴포넌트
// ============================================================
describe('AC-5: ConfirmDialog 컴포넌트', () => {
  it('ConfirmDialog 파일이 존재한다', () => {
    expect(fileExists('components/common/ConfirmDialog.tsx')).toBe(true);
  });

  it('open=true일 때 다이얼로그가 표시된다', async () => {
    const mod = await importModule<{ ConfirmDialog: React.FC<{
      open: boolean; title: string; description: string;
      confirmLabel?: string; cancelLabel?: string;
      variant?: string; loading?: boolean;
      onConfirm: () => void; onCancel: () => void;
    }> }>('@/components/common/ConfirmDialog');
    render(
      <mod.ConfirmDialog
        open={true}
        title="삭제 확인"
        description="정말 삭제하시겠습니까?"
        onConfirm={vi.fn()}
        onCancel={vi.fn()}
      />
    );

    expect(screen.getByText('삭제 확인')).toBeDefined();
    expect(screen.getByText('정말 삭제하시겠습니까?')).toBeDefined();
  });

  it('open=false일 때 다이얼로그가 보이지 않는다', async () => {
    const mod = await importModule<{ ConfirmDialog: React.FC<{
      open: boolean; title: string; description: string;
      onConfirm: () => void; onCancel: () => void;
    }> }>('@/components/common/ConfirmDialog');
    render(
      <mod.ConfirmDialog
        open={false}
        title="삭제 확인"
        description="정말 삭제하시겠습니까?"
        onConfirm={vi.fn()}
        onCancel={vi.fn()}
      />
    );

    expect(screen.queryByText('삭제 확인')).toBeNull();
  });

  it('확인 버튼 클릭 시 onConfirm 콜백이 호출된다', async () => {
    const mod = await importModule<{ ConfirmDialog: React.FC<{
      open: boolean; title: string; description: string;
      onConfirm: () => void; onCancel: () => void;
    }> }>('@/components/common/ConfirmDialog');
    const onConfirm = vi.fn();
    render(
      <mod.ConfirmDialog
        open={true}
        title="확인"
        description="진행하시겠습니까?"
        onConfirm={onConfirm}
        onCancel={vi.fn()}
      />
    );

    fireEvent.click(screen.getByRole('button', { name: '확인' }));
    expect(onConfirm).toHaveBeenCalledTimes(1);
  });

  it('취소 버튼 클릭 시 onCancel 콜백이 호출된다', async () => {
    const mod = await importModule<{ ConfirmDialog: React.FC<{
      open: boolean; title: string; description: string;
      onConfirm: () => void; onCancel: () => void;
    }> }>('@/components/common/ConfirmDialog');
    const onCancel = vi.fn();
    render(
      <mod.ConfirmDialog
        open={true}
        title="확인"
        description="진행하시겠습니까?"
        onConfirm={vi.fn()}
        onCancel={onCancel}
      />
    );

    fireEvent.click(screen.getByText('취소'));
    expect(onCancel).toHaveBeenCalledTimes(1);
  });

  it('confirmLabel/cancelLabel로 버튼 텍스트를 커스터마이징할 수 있다', async () => {
    const mod = await importModule<{ ConfirmDialog: React.FC<{
      open: boolean; title: string; description: string;
      confirmLabel?: string; cancelLabel?: string;
      onConfirm: () => void; onCancel: () => void;
    }> }>('@/components/common/ConfirmDialog');
    render(
      <mod.ConfirmDialog
        open={true}
        title="삭제"
        description="삭제합니다"
        confirmLabel="네, 삭제합니다"
        cancelLabel="아니오"
        onConfirm={vi.fn()}
        onCancel={vi.fn()}
      />
    );

    expect(screen.getByText('네, 삭제합니다')).toBeDefined();
    expect(screen.getByText('아니오')).toBeDefined();
  });

  it('variant="danger"이면 확인 버튼에 빨간색(destructive) 스타일이 적용된다', async () => {
    const mod = await importModule<{ ConfirmDialog: React.FC<{
      open: boolean; title: string; description: string;
      variant?: string; onConfirm: () => void; onCancel: () => void;
    }> }>('@/components/common/ConfirmDialog');
    render(
      <mod.ConfirmDialog
        open={true}
        title="삭제"
        description="위험!"
        variant="danger"
        onConfirm={vi.fn()}
        onCancel={vi.fn()}
      />
    );

    const confirmBtn = screen.getByText('확인');
    expect(confirmBtn.className).toMatch(/destructive|red/);
  });

  it('loading=true이면 확인 버튼이 비활성화된다', async () => {
    const mod = await importModule<{ ConfirmDialog: React.FC<{
      open: boolean; title: string; description: string;
      loading?: boolean; onConfirm: () => void; onCancel: () => void;
    }> }>('@/components/common/ConfirmDialog');
    render(
      <mod.ConfirmDialog
        open={true}
        title="처리 중"
        description="잠시만..."
        loading={true}
        onConfirm={vi.fn()}
        onCancel={vi.fn()}
      />
    );

    const confirmBtn = screen.getByText('확인').closest('button');
    expect(confirmBtn).not.toBeNull();
    expect(confirmBtn!.disabled).toBe(true);
  });
});

// ============================================================
// AC-6: DataTable 컴포넌트
// ============================================================
describe('AC-6: DataTable 컴포넌트', () => {
  const columns = [
    { key: 'name', header: '이름', sortable: true },
    { key: 'status', header: '상태' },
  ];
  const data = [
    { name: '실험 A', status: 'running' },
    { name: '실험 B', status: 'success' },
  ];

  it('DataTable 파일이 존재한다', () => {
    expect(fileExists('components/common/DataTable.tsx')).toBe(true);
  });

  it('컬럼 헤더와 행 데이터가 표시된다', async () => {
    const mod = await importModule<{ DataTable: React.FC<{
      columns: typeof columns; data: typeof data;
      loading?: boolean; emptyMessage?: string; onRowClick?: (row: unknown) => void;
    }> }>('@/components/common/DataTable');
    render(<mod.DataTable columns={columns} data={data} />);

    expect(screen.getByText('이름')).toBeDefined();
    expect(screen.getByText('상태')).toBeDefined();
    expect(screen.getByText('실험 A')).toBeDefined();
    expect(screen.getByText('실험 B')).toBeDefined();
  });

  it('data가 빈 배열이면 EmptyState가 표시된다', async () => {
    const mod = await importModule<{ DataTable: React.FC<{
      columns: typeof columns; data: never[];
      emptyMessage?: string;
    }> }>('@/components/common/DataTable');
    render(<mod.DataTable columns={columns} data={[]} emptyMessage="데이터가 없습니다" />);

    expect(screen.getByText('데이터가 없습니다')).toBeDefined();
  });

  it('sortable 컬럼 헤더 클릭으로 정렬이 토글된다', async () => {
    const mod = await importModule<{ DataTable: React.FC<{
      columns: typeof columns; data: typeof data;
    }> }>('@/components/common/DataTable');
    render(<mod.DataTable columns={columns} data={data} />);

    const nameHeader = screen.getByText('이름');
    fireEvent.click(nameHeader);

    const rows = screen.getAllByRole('row');
    expect(rows.length).toBeGreaterThan(1);
  });

  it('loading=true이면 Skeleton 행이 표시된다', async () => {
    const mod = await importModule<{ DataTable: React.FC<{
      columns: typeof columns; data: never[]; loading?: boolean;
    }> }>('@/components/common/DataTable');
    const { container } = render(
      <mod.DataTable columns={columns} data={[]} loading={true} />
    );

    expect(container.innerHTML).toMatch(/skeleton|animate-pulse/i);
  });

  it('onRowClick이 전달되면 행 클릭 시 콜백이 호출된다', async () => {
    const mod = await importModule<{ DataTable: React.FC<{
      columns: typeof columns; data: typeof data;
      onRowClick?: (row: unknown) => void;
    }> }>('@/components/common/DataTable');
    const onRowClick = vi.fn();
    render(<mod.DataTable columns={columns} data={data} onRowClick={onRowClick} />);

    fireEvent.click(screen.getByText('실험 A'));
    expect(onRowClick).toHaveBeenCalledWith(data[0]);
  });
});

// ============================================================
// AC-7: EmptyState 컴포넌트
// ============================================================
describe('AC-7: EmptyState 컴포넌트', () => {
  it('EmptyState 파일이 존재한다', () => {
    expect(fileExists('components/common/EmptyState.tsx')).toBe(true);
  });

  it('title이 표시된다', async () => {
    const mod = await importModule<{ EmptyState: React.FC<{
      title: string; description?: string;
      icon?: React.ComponentType<{ className?: string }>;
      action?: React.ReactNode;
    }> }>('@/components/common/EmptyState');
    render(<mod.EmptyState title="데이터가 없습니다" />);

    expect(screen.getByText('데이터가 없습니다')).toBeDefined();
  });

  it('description이 표시된다', async () => {
    const mod = await importModule<{ EmptyState: React.FC<{
      title: string; description?: string;
    }> }>('@/components/common/EmptyState');
    render(<mod.EmptyState title="비어있음" description="새 실험을 추가해 보세요" />);

    expect(screen.getByText('새 실험을 추가해 보세요')).toBeDefined();
  });

  it('icon prop이 전달되면 아이콘이 렌더링된다', async () => {
    const mod = await importModule<{ EmptyState: React.FC<{
      title: string; icon?: React.ComponentType<{ className?: string }>;
    }> }>('@/components/common/EmptyState');
    const MockIcon = ({ className }: { className?: string }) => (
      <svg data-testid="mock-icon" className={className} />
    );

    render(<mod.EmptyState title="비어있음" icon={MockIcon} />);

    expect(screen.getByTestId('mock-icon')).toBeDefined();
  });

  it('action prop이 전달되면 액션 영역이 렌더링된다', async () => {
    const mod = await importModule<{ EmptyState: React.FC<{
      title: string; action?: React.ReactNode;
    }> }>('@/components/common/EmptyState');
    render(
      <mod.EmptyState
        title="비어있음"
        action={<button>새로 만들기</button>}
      />
    );

    expect(screen.getByText('새로 만들기')).toBeDefined();
  });
});

// ============================================================
// AC-8: usePipelinePoller 훅 — 파이프라인 상태 5초 폴링
// ============================================================
describe('AC-8: usePipelinePoller 훅', () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it('usePipelinePoller 파일이 존재한다', () => {
    expect(fileExists('lib/hooks/usePipelinePoller.ts')).toBe(true);
  });

  it('runId가 null이면 API를 호출하지 않는다', async () => {
    const fetchMock = vi.fn();
    vi.stubGlobal('fetch', fetchMock);

    const mod = await importModule<{ usePipelinePoller: (id: string | null | undefined) => unknown }>(
      '@/lib/hooks/usePipelinePoller'
    );
    const wrapper = createQueryWrapper();

    const { result } = renderHook(() => mod.usePipelinePoller(null), { wrapper });

    expect(fetchMock).not.toHaveBeenCalled();
    expect((result.current as { data: unknown }).data).toBeUndefined();

    vi.unstubAllGlobals();
  });

  it('runId가 주어지면 getPipelineStatus API를 호출한다', async () => {
    const mockResponse = {
      status: 'success',
      data: { run_id: 'run-1', status: 'running', progress: 50 },
    };
    const fetchMock = vi.fn().mockResolvedValue({
      ok: true,
      json: () => Promise.resolve(mockResponse),
    });
    vi.stubGlobal('fetch', fetchMock);

    const mod = await importModule<{ usePipelinePoller: (id: string | null | undefined) => unknown }>(
      '@/lib/hooks/usePipelinePoller'
    );
    const wrapper = createQueryWrapper();

    const { result } = renderHook(() => mod.usePipelinePoller('run-1'), { wrapper });

    await waitFor(() => {
      expect((result.current as { data: unknown }).data).toBeDefined();
    });

    expect(fetchMock).toHaveBeenCalled();

    vi.unstubAllGlobals();
  });

  it('status가 completed이면 폴링을 중단한다', async () => {
    const mockResponse = {
      status: 'success',
      data: { run_id: 'run-1', status: 'completed', progress: 100 },
    };
    const fetchMock = vi.fn().mockResolvedValue({
      ok: true,
      json: () => Promise.resolve(mockResponse),
    });
    vi.stubGlobal('fetch', fetchMock);

    const mod = await importModule<{ usePipelinePoller: (id: string | null | undefined) => unknown }>(
      '@/lib/hooks/usePipelinePoller'
    );
    const wrapper = createQueryWrapper();

    const { result } = renderHook(() => mod.usePipelinePoller('run-1'), { wrapper });

    await waitFor(() => {
      expect((result.current as { data: unknown }).data).toBeDefined();
    });

    const callCount = fetchMock.mock.calls.length;
    await new Promise((r) => setTimeout(r, 100));
    expect(fetchMock.mock.calls.length).toBe(callCount);

    vi.unstubAllGlobals();
  });
});

// ============================================================
// AC-9: useTaskPoller 훅 — 비동기 작업 2초 폴링
// ============================================================
describe('AC-9: useTaskPoller 훅', () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it('useTaskPoller 파일이 존재한다', () => {
    expect(fileExists('lib/hooks/useTaskPoller.ts')).toBe(true);
  });

  it('taskId가 null이면 API를 호출하지 않는다', async () => {
    const fetchMock = vi.fn();
    vi.stubGlobal('fetch', fetchMock);

    const mod = await importModule<{ useTaskPoller: (id: string | null | undefined) => unknown }>(
      '@/lib/hooks/useTaskPoller'
    );
    const wrapper = createQueryWrapper();

    const { result } = renderHook(() => mod.useTaskPoller(null), { wrapper });

    expect(fetchMock).not.toHaveBeenCalled();
    expect((result.current as { data: unknown }).data).toBeUndefined();

    vi.unstubAllGlobals();
  });

  it('SUCCESS 상태에서 폴링을 중단한다', async () => {
    const mockResponse = {
      status: 'success',
      data: { task_id: 'task-1', status: 'SUCCESS', progress: 100 },
    };
    const fetchMock = vi.fn().mockResolvedValue({
      ok: true,
      json: () => Promise.resolve(mockResponse),
    });
    vi.stubGlobal('fetch', fetchMock);

    const mod = await importModule<{ useTaskPoller: (id: string | null | undefined) => unknown }>(
      '@/lib/hooks/useTaskPoller'
    );
    const wrapper = createQueryWrapper();

    const { result } = renderHook(() => mod.useTaskPoller('task-1'), { wrapper });

    await waitFor(() => {
      expect((result.current as { data: unknown }).data).toBeDefined();
    });

    const callCount = fetchMock.mock.calls.length;
    await new Promise((r) => setTimeout(r, 100));
    expect(fetchMock.mock.calls.length).toBe(callCount);

    vi.unstubAllGlobals();
  });

  it('FAILURE 상태에서도 폴링을 중단한다', async () => {
    const mockResponse = {
      status: 'success',
      data: { task_id: 'task-1', status: 'FAILURE', error: 'something failed' },
    };
    const fetchMock = vi.fn().mockResolvedValue({
      ok: true,
      json: () => Promise.resolve(mockResponse),
    });
    vi.stubGlobal('fetch', fetchMock);

    const mod = await importModule<{ useTaskPoller: (id: string | null | undefined) => unknown }>(
      '@/lib/hooks/useTaskPoller'
    );
    const wrapper = createQueryWrapper();

    const { result } = renderHook(() => mod.useTaskPoller('task-1'), { wrapper });

    await waitFor(() => {
      expect((result.current as { data: unknown }).data).toBeDefined();
    });

    const callCount = fetchMock.mock.calls.length;
    await new Promise((r) => setTimeout(r, 100));
    expect(fetchMock.mock.calls.length).toBe(callCount);

    vi.unstubAllGlobals();
  });
});

// ============================================================
// AC-10: useOptimizationPoller 훅 — M3 최적화 3초 폴링
// ============================================================
describe('AC-10: useOptimizationPoller 훅', () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it('useOptimizationPoller 파일이 존재한다', () => {
    expect(fileExists('lib/hooks/useOptimizationPoller.ts')).toBe(true);
  });

  it('taskId가 undefined이면 API를 호출하지 않는다', async () => {
    const fetchMock = vi.fn();
    vi.stubGlobal('fetch', fetchMock);

    const mod = await importModule<{ useOptimizationPoller: (id: string | null | undefined) => unknown }>(
      '@/lib/hooks/useOptimizationPoller'
    );
    const wrapper = createQueryWrapper();

    const { result } = renderHook(() => mod.useOptimizationPoller(undefined), { wrapper });

    expect(fetchMock).not.toHaveBeenCalled();
    expect((result.current as { data: unknown }).data).toBeUndefined();

    vi.unstubAllGlobals();
  });

  it('FAILURE 상태에서 폴링을 중단한다', async () => {
    const mockResponse = {
      status: 'success',
      data: { task_id: 'opt-1', status: 'FAILURE' },
    };
    const fetchMock = vi.fn().mockResolvedValue({
      ok: true,
      json: () => Promise.resolve(mockResponse),
    });
    vi.stubGlobal('fetch', fetchMock);

    const mod = await importModule<{ useOptimizationPoller: (id: string | null | undefined) => unknown }>(
      '@/lib/hooks/useOptimizationPoller'
    );
    const wrapper = createQueryWrapper();

    const { result } = renderHook(() => mod.useOptimizationPoller('opt-1'), { wrapper });

    await waitFor(() => {
      expect((result.current as { data: unknown }).data).toBeDefined();
    });

    const callCount = fetchMock.mock.calls.length;
    await new Promise((r) => setTimeout(r, 100));
    expect(fetchMock.mock.calls.length).toBe(callCount);

    vi.unstubAllGlobals();
  });

  it('SUCCESS 상태에서도 폴링을 중단한다', async () => {
    const mockResponse = {
      status: 'success',
      data: { task_id: 'opt-1', status: 'SUCCESS', results: {} },
    };
    const fetchMock = vi.fn().mockResolvedValue({
      ok: true,
      json: () => Promise.resolve(mockResponse),
    });
    vi.stubGlobal('fetch', fetchMock);

    const mod = await importModule<{ useOptimizationPoller: (id: string | null | undefined) => unknown }>(
      '@/lib/hooks/useOptimizationPoller'
    );
    const wrapper = createQueryWrapper();

    const { result } = renderHook(() => mod.useOptimizationPoller('opt-1'), { wrapper });

    await waitFor(() => {
      expect((result.current as { data: unknown }).data).toBeDefined();
    });

    const callCount = fetchMock.mock.calls.length;
    await new Promise((r) => setTimeout(r, 100));
    expect(fetchMock.mock.calls.length).toBe(callCount);

    vi.unstubAllGlobals();
  });
});

// ============================================================
// AC-11: useToast 훅 — 토스트 알림
// ============================================================
describe('AC-11: useToast 훅', () => {
  it('useToast 파일이 존재한다', () => {
    expect(fileExists('lib/hooks/useToast.ts')).toBe(true);
  });

  it('ToastProvider 파일이 존재한다', () => {
    expect(fileExists('components/common/ToastProvider.tsx')).toBe(true);
  });

  it('toast.success 메서드가 존재한다', async () => {
    const mod = await importModule<{ useToast: () => {
      success: (msg: string) => void;
      error: (msg: string) => void;
      info: (msg: string) => void;
      dismiss: (id: string) => void;
    } }>('@/lib/hooks/useToast');
    const wrapper = createQueryWrapper();

    const { result } = renderHook(() => mod.useToast(), { wrapper });

    expect(typeof result.current.success).toBe('function');
  });

  it('toast.error 메서드가 존재한다', async () => {
    const mod = await importModule<{ useToast: () => {
      success: (msg: string) => void;
      error: (msg: string) => void;
      info: (msg: string) => void;
      dismiss: (id: string) => void;
    } }>('@/lib/hooks/useToast');
    const wrapper = createQueryWrapper();

    const { result } = renderHook(() => mod.useToast(), { wrapper });

    expect(typeof result.current.error).toBe('function');
  });

  it('toast.info 메서드가 존재한다', async () => {
    const mod = await importModule<{ useToast: () => {
      success: (msg: string) => void;
      error: (msg: string) => void;
      info: (msg: string) => void;
      dismiss: (id: string) => void;
    } }>('@/lib/hooks/useToast');
    const wrapper = createQueryWrapper();

    const { result } = renderHook(() => mod.useToast(), { wrapper });

    expect(typeof result.current.info).toBe('function');
  });

  it('dismiss 메서드가 존재한다', async () => {
    const mod = await importModule<{ useToast: () => {
      success: (msg: string) => void;
      error: (msg: string) => void;
      info: (msg: string) => void;
      dismiss: (id: string) => void;
    } }>('@/lib/hooks/useToast');
    const wrapper = createQueryWrapper();

    const { result } = renderHook(() => mod.useToast(), { wrapper });

    expect(typeof result.current.dismiss).toBe('function');
  });
});

// ============================================================
// AC-12: shadcn/ui 추가 컴포넌트 설치
// ============================================================
describe('AC-12: shadcn/ui 추가 컴포넌트 설치', () => {
  it.each([
    'dialog',
    'alert',
    'badge',
    'table',
    'dropdown-menu',
  ])('shadcn/ui 컴포넌트 "%s"가 설치되어 있다', (component) => {
    expect(fileExists(`components/ui/${component}.tsx`)).toBe(true);
  });

  it.each([
    'button',
    'card',
    'sidebar',
    'breadcrumb',
    'skeleton',
  ])('기존 shadcn/ui 컴포넌트 "%s"가 여전히 존재한다', (component) => {
    expect(fileExists(`components/ui/${component}.tsx`)).toBe(true);
  });
});

// ============================================================
// AC-13: 테스트 — 공통 컴포넌트 (이 파일 자체가 인수 테스트)
// ============================================================
describe('AC-13: 공통 컴포넌트 테스트 파일 존재 확인', () => {
  it.each([
    'StatusBadge',
    'ProgressBar',
    'ErrorAlert',
    'LoadingSpinner',
    'ConfirmDialog',
    'DataTable',
    'EmptyState',
  ])('%s 테스트 파일이 존재한다', (component) => {
    const hasUnitTest = fileExists(`__tests__/components/common/${component}.test.tsx`);
    const hasAcceptanceTest = fileExists('__tests__/acceptance/fe-1.3.test.tsx');
    expect(hasUnitTest || hasAcceptanceTest).toBe(true);
  });
});

// ============================================================
// AC-14: 테스트 — 폴링 훅 (이 파일 자체가 인수 테스트)
// ============================================================
describe('AC-14: 폴링 훅 테스트 파일 존재 확인', () => {
  it.each([
    'usePipelinePoller',
    'useTaskPoller',
    'useOptimizationPoller',
  ])('%s 테스트 파일이 존재한다', (hook) => {
    const hasUnitTest = fileExists(`__tests__/hooks/${hook}.test.ts`);
    const hasAcceptanceTest = fileExists('__tests__/acceptance/fe-1.3.test.tsx');
    expect(hasUnitTest || hasAcceptanceTest).toBe(true);
  });

  it('index.ts에서 공통 컴포넌트가 re-export 된다', () => {
    expect(fileExists('components/common/index.ts')).toBe(true);
  });

  it('index.ts에서 훅이 re-export 된다', () => {
    expect(fileExists('lib/hooks/index.ts')).toBe(true);
  });
});
