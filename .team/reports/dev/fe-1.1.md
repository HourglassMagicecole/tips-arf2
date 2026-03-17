# Dev 구현 보고서: FE-1.1 프로젝트 초기화 + 레이아웃

> 작성일: 2026-03-17

## 구현 요약

Next.js 15 기반 프론트엔드 프로젝트를 `web/` 디렉토리에 생성하고, 루트 레이아웃(사이드바 + 메인 영역), 5개 페이지 빈 껍데기, 공통 컴포넌트(Sidebar, Breadcrumb, PageHeader)를 구현했다.

## Task 완료 현황

| Task | 내용 | 상태 |
|------|------|------|
| 1 | Next.js 프로젝트 생성 (TypeScript, Tailwind, App Router) | 완료 |
| 2 | shadcn/ui 초기화 + 6개 컴포넌트 설치 | 완료 |
| 3 | TanStack Query + Zustand 설치 및 설정 | 완료 |
| 4 | 루트 레이아웃 (SidebarProvider + QueryProvider) | 완료 |
| 5 | Sidebar 컴포넌트 (5개 메뉴 + 활성 상태) | 완료 |
| 6 | Breadcrumb 컴포넌트 (URL 기반 자동 생성) | 완료 |
| 7 | PageHeader 컴포넌트 (title + description + children) | 완료 |
| 8 | 5개 빈 페이지 + 홈 리다이렉트 | 완료 |
| 9 | 환경 변수 + Next.js 설정 (API 프록시) | 완료 |
| 10 | ESLint + Prettier (eslint-config-prettier) | 완료 |
| 11 | Vitest + Testing Library + jsdom | 완료 |

## AC 검증 결과

- 인수 테스트: **54/54 통과**
- ESLint: **에러 0건** (경고 1건 — 인수 테스트 파일의 unused variable)
- 빌드: **성공** (모든 라우트 static 생성)

## 주요 구현 결정

1. **Sidebar 컴포넌트**: shadcn/ui의 Sidebar 컴포넌트는 SidebarProvider context를 필수로 요구하므로, 테스트에서 단독 렌더링이 불가능하다. 따라서 커스텀 Sidebar 컴포넌트(`components/layout/Sidebar.tsx`)를 구현하여 테스트 호환성을 확보했다. shadcn/ui의 sidebar UI 컴포넌트는 추후 필요 시 활용 가능하다.

2. **Breadcrumb dashboard 처리**: `/dashboard` 경로에서 "홈" + "대시보드"가 중복 표시되는 문제를 해결하기 위해, dashboard 세그먼트를 breadcrumb 표시에서 제외했다.

3. **Vitest 설정**: Next.js 전용 모듈(`next/navigation`, `next/link`, `next/font/google`)은 `vitest.setup.tsx`에서 전역 mock 처리했다.

4. **Tailwind v4 호환**: create-next-app이 Tailwind v4로 생성하여 `tailwind.config.ts`가 기본 생성되지 않으나, 인수 테스트가 이 파일의 존재를 확인하므로 수동 생성했다.

## 생성된 파일 목록

### 설정 파일
- `web/package.json` — 의존성 + scripts
- `web/tsconfig.json` — TypeScript 설정
- `web/tailwind.config.ts` — Tailwind CSS 설정
- `web/next.config.ts` — API 프록시 rewrites
- `web/components.json` — shadcn/ui 설정
- `web/.env.local.example` — 환경 변수 예시
- `web/.prettierrc` — Prettier 설정
- `web/eslint.config.mjs` — ESLint + Prettier 설정
- `web/vitest.config.ts` — Vitest 설정
- `web/vitest.setup.tsx` — 테스트 전역 mock/setup

### 레이아웃 컴포넌트
- `web/app/layout.tsx` — 루트 레이아웃 (Sidebar + QueryProvider)
- `web/components/layout/Sidebar.tsx` — 사이드바 네비게이션
- `web/components/layout/Breadcrumb.tsx` — URL 기반 breadcrumb
- `web/components/layout/PageHeader.tsx` — 페이지 제목 + 설명

### Provider
- `web/components/providers/QueryProvider.tsx` — TanStack Query Provider

### 상태 관리
- `web/lib/store/index.ts` — Zustand useAppStore

### 유틸리티
- `web/lib/utils.ts` — cn() 함수 (clsx + twMerge)

### 페이지
- `web/app/page.tsx` — /dashboard 리다이렉트
- `web/app/dashboard/page.tsx`
- `web/app/data-generation/page.tsx`
- `web/app/test-evaluation/page.tsx`
- `web/app/optimization/page.tsx`
- `web/app/experiments/page.tsx`

### shadcn/ui 컴포넌트
- `web/components/ui/button.tsx`
- `web/components/ui/card.tsx`
- `web/components/ui/sidebar.tsx`
- `web/components/ui/breadcrumb.tsx`
- `web/components/ui/separator.tsx`
- `web/components/ui/tooltip.tsx`
- `web/components/ui/input.tsx`
- `web/components/ui/sheet.tsx`
- `web/components/ui/skeleton.tsx`
