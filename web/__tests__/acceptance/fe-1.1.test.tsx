/**
 * FE-1.1: Next.js 프로젝트 초기화 + 레이아웃 — ATDD 인수 테스트
 *
 * TDD RED PHASE: 모든 테스트는 구현 전이므로 실패해야 정상입니다.
 * 구현 완료 후 하나씩 GREEN으로 전환하세요.
 *
 * 테스트 프레임워크: Vitest + @testing-library/react + jsdom
 * 실행: cd web && npx vitest run __tests__/acceptance/fe-1.1.test.tsx
 */

import { describe, it, expect } from 'vitest';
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
 * 디렉토리 존재 여부를 확인하는 헬퍼
 */
function dirExists(relativePath: string): boolean {
  const fullPath = path.join(WEB_ROOT, relativePath);
  return fs.existsSync(fullPath) && fs.statSync(fullPath).isDirectory();
}

/**
 * package.json을 읽어서 파싱하는 헬퍼
 */
function readPackageJson(): Record<string, unknown> {
  const pkgPath = path.join(WEB_ROOT, 'package.json');
  if (!fs.existsSync(pkgPath)) {
    throw new Error('package.json이 존재하지 않습니다');
  }
  return JSON.parse(fs.readFileSync(pkgPath, 'utf-8'));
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

// ============================================================
// AC-1: Next.js 프로젝트 생성 및 실행
// ============================================================
describe('AC-1: Next.js 프로젝트 생성 및 실행', () => {
  it('package.json이 존재한다', () => {
    expect(fileExists('package.json')).toBe(true);
  });

  it('tsconfig.json이 존재한다 (TypeScript 활성화)', () => {
    expect(fileExists('tsconfig.json')).toBe(true);
  });

  it('tailwind.config.ts가 존재한다 (Tailwind CSS 설정)', () => {
    expect(fileExists('tailwind.config.ts')).toBe(true);
  });

  it('App Router 루트가 web/app/ 디렉토리이다 (src/ 미사용)', () => {
    expect(dirExists('app')).toBe(true);
    // src/ 디렉토리는 사용하지 않아야 함
    expect(dirExists('src')).toBe(false);
  });

  it('app/layout.tsx가 존재한다', () => {
    expect(fileExists('app/layout.tsx')).toBe(true);
  });

  it('next.config.ts가 존재한다', () => {
    expect(fileExists('next.config.ts')).toBe(true);
  });
});

// ============================================================
// AC-2: shadcn/ui 초기화 및 컴포넌트 설치
// ============================================================
describe('AC-2: shadcn/ui 초기화 및 컴포넌트 설치', () => {
  it('components.json이 web/ 루트에 존재한다', () => {
    expect(fileExists('components.json')).toBe(true);
  });

  it('components/ui/ 디렉토리가 존재한다', () => {
    expect(dirExists('components/ui')).toBe(true);
  });

  it.each([
    'button',
    'card',
    'sidebar',
    'breadcrumb',
    'separator',
    'tooltip',
  ])('shadcn/ui 컴포넌트 "%s"가 설치되어 있다', (component) => {
    // shadcn/ui 컴포넌트는 components/ui/{name}.tsx 파일로 설치됨
    expect(fileExists(`components/ui/${component}.tsx`)).toBe(true);
  });

  it('globals.css에 CSS 변수 기반 테마가 설정되어 있다', () => {
    const css = readFile('app/globals.css');
    // shadcn/ui는 CSS 변수를 :root 또는 @layer base에서 정의
    expect(css).toContain('--background');
    expect(css).toContain('--foreground');
  });
});

// ============================================================
// AC-3: TanStack Query Provider 설정
// ============================================================
describe('AC-3: TanStack Query Provider 설정', () => {
  it('@tanstack/react-query가 package.json 의존성에 포함된다', () => {
    const pkg = readPackageJson();
    const deps = pkg.dependencies as Record<string, string> | undefined;
    expect(deps).toBeDefined();
    expect(deps!['@tanstack/react-query']).toBeDefined();
  });

  it('@tanstack/react-query-devtools가 package.json에 포함된다', () => {
    const pkg = readPackageJson();
    const deps = pkg.dependencies as Record<string, string> | undefined;
    const devDeps = pkg.devDependencies as Record<string, string> | undefined;
    const hasInDeps = deps?.['@tanstack/react-query-devtools'] !== undefined;
    const hasInDevDeps =
      devDeps?.['@tanstack/react-query-devtools'] !== undefined;
    expect(hasInDeps || hasInDevDeps).toBe(true);
  });

  it('QueryProvider 컴포넌트 파일이 존재한다', () => {
    expect(fileExists('components/providers/QueryProvider.tsx')).toBe(true);
  });

  it('QueryProvider가 "use client" 지시문을 포함한다', () => {
    const content = readFile('components/providers/QueryProvider.tsx');
    expect(content).toContain("'use client'");
  });
});

// ============================================================
// AC-4: Zustand 설치 및 기본 설정
// ============================================================
describe('AC-4: Zustand 설치 및 기본 설정', () => {
  it('zustand 패키지가 package.json 의존성에 포함된다', () => {
    const pkg = readPackageJson();
    const deps = pkg.dependencies as Record<string, string> | undefined;
    expect(deps).toBeDefined();
    expect(deps!['zustand']).toBeDefined();
  });

  it('lib/store/ 디렉토리가 존재한다', () => {
    expect(dirExists('lib/store')).toBe(true);
  });

  it('lib/store/index.ts가 존재한다', () => {
    expect(fileExists('lib/store/index.ts')).toBe(true);
  });

  it('lib/store/index.ts가 useAppStore를 export 한다', () => {
    const content = readFile('lib/store/index.ts');
    expect(content).toMatch(/export\s+.*(useAppStore)/);
  });
});

// ============================================================
// AC-5: 루트 레이아웃 — 사이드바 + 메인 영역
// ============================================================
describe('AC-5: 루트 레이아웃 — 사이드바 + 메인 영역', () => {
  // 컴포넌트 렌더 테스트는 jsdom 환경에서 @testing-library/react 사용
  // 구현 전이므로 import 자체가 실패하여 RED 상태

  it('layout.tsx에서 사이드바 영역이 렌더링된다', async () => {
    // Dynamic import — 파일이 없으면 실패 (RED)
    const { render, screen } = await import('@testing-library/react');
    const LayoutModule = await import('@/app/layout');
    const RootLayout = LayoutModule.default;

    render(
      <RootLayout>
        <div>테스트 콘텐츠</div>
      </RootLayout>
    );

    // 사이드바 영역 존재 확인 (data-testid 또는 role)
    expect(screen.getByTestId('sidebar')).toBeDefined();
  });

  it('layout.tsx에서 메인 콘텐츠 영역이 렌더링된다', async () => {
    const { render, screen } = await import('@testing-library/react');
    const LayoutModule = await import('@/app/layout');
    const RootLayout = LayoutModule.default;

    render(
      <RootLayout>
        <div>테스트 콘텐츠</div>
      </RootLayout>
    );

    // 메인 콘텐츠 영역 존재 확인
    expect(screen.getByTestId('main-content')).toBeDefined();
  });

  it('children이 메인 영역 안에 렌더링된다', async () => {
    const { render, screen } = await import('@testing-library/react');
    const LayoutModule = await import('@/app/layout');
    const RootLayout = LayoutModule.default;

    render(
      <RootLayout>
        <div data-testid="child-content">자식 콘텐츠</div>
      </RootLayout>
    );

    const mainArea = screen.getByTestId('main-content');
    const child = screen.getByTestId('child-content');
    expect(mainArea.contains(child)).toBe(true);
  });
});

// ============================================================
// AC-6: 사이드바 네비게이션 — 5개 메뉴 + 활성 상태
// ============================================================
describe('AC-6: 사이드바 네비게이션 — 5개 메뉴 + 활성 상태', () => {
  const MENU_ITEMS = [
    { label: '대시보드', href: '/dashboard' },
    { label: '데이터 생성', href: '/data-generation' },
    { label: '테스트 평가', href: '/test-evaluation' },
    { label: '최적화', href: '/optimization' },
    { label: '실험 관리', href: '/experiments' },
  ];

  it('사이드바에 5개 메뉴 텍스트가 모두 표시된다', async () => {
    const { render, screen } = await import('@testing-library/react');
    const SidebarModule = await import('@/components/layout/Sidebar');
    const Sidebar = SidebarModule.default;

    render(<Sidebar />);

    for (const item of MENU_ITEMS) {
      expect(screen.getByText(item.label)).toBeDefined();
    }
  });

  it.each(MENU_ITEMS)(
    '메뉴 "$label"의 링크 href가 "$href"이다',
    async ({ label, href }) => {
      const { render, screen } = await import('@testing-library/react');
      const SidebarModule = await import('@/components/layout/Sidebar');
      const Sidebar = SidebarModule.default;

      render(<Sidebar />);

      const link = screen.getByText(label).closest('a');
      expect(link).not.toBeNull();
      expect(link!.getAttribute('href')).toBe(href);
    }
  );

  it('사이드바 상단에 앱 제목 "TIPS-ARF"가 표시된다', async () => {
    const { render, screen } = await import('@testing-library/react');
    const SidebarModule = await import('@/components/layout/Sidebar');
    const Sidebar = SidebarModule.default;

    render(<Sidebar />);

    expect(screen.getByText('TIPS-ARF')).toBeDefined();
  });
});

// ============================================================
// AC-7: Breadcrumb 컴포넌트
// ============================================================
describe('AC-7: Breadcrumb 컴포넌트', () => {
  it('Breadcrumb 컴포넌트 파일이 존재한다', () => {
    expect(fileExists('components/layout/Breadcrumb.tsx')).toBe(true);
  });

  it('현재 경로 정보가 표시된다', async () => {
    const { render, screen } = await import('@testing-library/react');
    const BreadcrumbModule = await import('@/components/layout/Breadcrumb');
    const Breadcrumb = BreadcrumbModule.default;

    // pathname을 주입할 수 있어야 함 (usePathname mock 또는 prop)
    render(<Breadcrumb />);

    // 최소한 "홈" 텍스트가 존재해야 함
    expect(screen.getByText(/홈|대시보드/)).toBeDefined();
  });

  it('홈 링크가 /dashboard로 이동한다', async () => {
    const { render, screen } = await import('@testing-library/react');
    const BreadcrumbModule = await import('@/components/layout/Breadcrumb');
    const Breadcrumb = BreadcrumbModule.default;

    render(<Breadcrumb />);

    const homeLink = screen.getByText(/홈/).closest('a');
    expect(homeLink).not.toBeNull();
    expect(homeLink!.getAttribute('href')).toBe('/dashboard');
  });
});

// ============================================================
// AC-8: PageHeader 컴포넌트
// ============================================================
describe('AC-8: PageHeader 컴포넌트', () => {
  it('PageHeader 컴포넌트 파일이 존재한다', () => {
    expect(fileExists('components/layout/PageHeader.tsx')).toBe(true);
  });

  it('title props가 h1 태그로 렌더링된다', async () => {
    const { render, screen } = await import('@testing-library/react');
    const PageHeaderModule = await import('@/components/layout/PageHeader');
    const PageHeader = PageHeaderModule.default;

    render(<PageHeader title="테스트 제목" />);

    const heading = screen.getByRole('heading', { level: 1 });
    expect(heading).toBeDefined();
    expect(heading.textContent).toBe('테스트 제목');
  });

  it('description props가 p 태그로 렌더링된다', async () => {
    const { render, screen } = await import('@testing-library/react');
    const PageHeaderModule = await import('@/components/layout/PageHeader');
    const PageHeader = PageHeaderModule.default;

    render(
      <PageHeader title="제목" description="테스트 설명입니다" />
    );

    const desc = screen.getByText('테스트 설명입니다');
    expect(desc).toBeDefined();
    expect(desc.tagName.toLowerCase()).toBe('p');
  });

  it('description이 없으면 p 태그가 렌더링되지 않는다', async () => {
    const { render } = await import('@testing-library/react');
    const PageHeaderModule = await import('@/components/layout/PageHeader');
    const PageHeader = PageHeaderModule.default;

    const { container: rendered } = render(
      <PageHeader title="제목만" />
    );

    // description용 p 태그가 없어야 함 (h1 내부 텍스트 제외)
    const paragraphs = rendered.querySelectorAll('p');
    expect(paragraphs.length).toBe(0);
  });

  it('children이 우측 액션 영역에 배치된다', async () => {
    const { render, screen } = await import('@testing-library/react');
    const PageHeaderModule = await import('@/components/layout/PageHeader');
    const PageHeader = PageHeaderModule.default;

    render(
      <PageHeader title="제목">
        <button>액션 버튼</button>
      </PageHeader>
    );

    expect(screen.getByText('액션 버튼')).toBeDefined();
  });
});

// ============================================================
// AC-9: 5개 페이지 빈 껍데기
// ============================================================
describe('AC-9: 5개 페이지 빈 껍데기', () => {
  const PAGES = [
    'app/dashboard/page.tsx',
    'app/data-generation/page.tsx',
    'app/test-evaluation/page.tsx',
    'app/optimization/page.tsx',
    'app/experiments/page.tsx',
  ];

  it.each(PAGES)('페이지 파일 "%s"가 존재한다', (pagePath) => {
    expect(fileExists(pagePath)).toBe(true);
  });

  it('app/page.tsx가 존재한다 (홈 리다이렉트용)', () => {
    expect(fileExists('app/page.tsx')).toBe(true);
  });

  it('app/page.tsx에 /dashboard 리다이렉트 로직이 있다', () => {
    const content = readFile('app/page.tsx');
    // redirect('/dashboard') 또는 router.push('/dashboard') 패턴 확인
    expect(content).toMatch(/redirect\s*\(\s*['"]\/dashboard['"]\s*\)|router\.push\s*\(\s*['"]\/dashboard['"]\s*\)/);
  });
});

// ============================================================
// AC-10: 환경 변수 및 Next.js 설정
// ============================================================
describe('AC-10: 환경 변수 및 Next.js 설정', () => {
  it('.env.local.example 파일이 존재한다', () => {
    expect(fileExists('.env.local.example')).toBe(true);
  });

  it('.env.local.example에 NEXT_PUBLIC_API_BASE_URL이 포함된다', () => {
    const content = readFile('.env.local.example');
    expect(content).toContain('NEXT_PUBLIC_API_BASE_URL=http://localhost:8000');
  });

  it('next.config.ts가 존재한다', () => {
    expect(fileExists('next.config.ts')).toBe(true);
  });
});

// ============================================================
// AC-11: ESLint + Prettier 설정
// ============================================================
describe('AC-11: ESLint + Prettier 설정', () => {
  it('Prettier 설정 파일이 존재한다', () => {
    // .prettierrc 또는 prettier.config.js 또는 .prettierrc.json 등
    const hasPrettierrc = fileExists('.prettierrc');
    const hasPrettierrcJson = fileExists('.prettierrc.json');
    const hasPrettierConfig = fileExists('prettier.config.js');
    const hasPrettierConfigMjs = fileExists('prettier.config.mjs');
    expect(
      hasPrettierrc || hasPrettierrcJson || hasPrettierConfig || hasPrettierConfigMjs
    ).toBe(true);
  });

  it('package.json에 lint 스크립트가 존재한다', () => {
    const pkg = readPackageJson();
    const scripts = pkg.scripts as Record<string, string> | undefined;
    expect(scripts).toBeDefined();
    expect(scripts!['lint']).toBeDefined();
  });

  it('eslint-config-prettier가 의존성에 포함된다 (규칙 충돌 방지)', () => {
    const pkg = readPackageJson();
    const devDeps = pkg.devDependencies as Record<string, string> | undefined;
    const deps = pkg.dependencies as Record<string, string> | undefined;
    const hasInDev = devDeps?.['eslint-config-prettier'] !== undefined;
    const hasInDeps = deps?.['eslint-config-prettier'] !== undefined;
    expect(hasInDev || hasInDeps).toBe(true);
  });
});
