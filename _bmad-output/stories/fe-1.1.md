# Story FE-1.1: 프로젝트 초기화 + 레이아웃

Status: done

## Story

As a 프론트엔드 개발자,
I want Next.js 프로젝트를 `web/` 디렉토리에 초기화하고 루트 레이아웃(사이드바 + 메인 영역)을 구현하기를,
So that 이후 모든 페이지 개발의 기반 구조가 확보된다.

**커버하는 요구사항:** Epic FE-1 (프로젝트 기반 + 공통 컴포넌트)의 첫 번째 스토리

**컨텍스트:**
- 기존 Streamlit 프론트엔드(`frontend/`)는 수정하지 않음
- `web/` 디렉토리에 완전히 새로운 Next.js(TypeScript) 앱 생성
- 백엔드(FastAPI)는 기존 그대로 — REST API `/api/v1/*` 호출
- UI 스타일: 라이트 모드, shadcn/ui + Tailwind CSS
- 클라이언트 중심 SPA 접근 (Next.js SSR 최소화)

---

## Acceptance Criteria (BDD)

### AC-1: Next.js 프로젝트 생성 및 실행

**Given** `web/` 디렉토리가 존재하지 않을 때
**When** Next.js 15 프로젝트를 생성하면
**Then** `web/` 디렉토리에 Next.js App Router 기반 프로젝트가 생성된다
**And** TypeScript가 활성화된다 (`tsconfig.json` 존재)
**And** Tailwind CSS가 설정된다 (`tailwind.config.ts` 존재)
**And** `src/` 디렉토리를 사용하지 않는다 (App Router 루트가 `web/app/`)
**And** `cd web && npm run dev`로 개발 서버가 정상 시작된다
**And** `http://localhost:3000`에서 페이지가 렌더링된다

### AC-2: shadcn/ui 초기화 및 컴포넌트 설치

**Given** Next.js 프로젝트가 생성되었을 때
**When** shadcn/ui를 초기화하면
**Then** `components.json` 파일이 `web/` 루트에 생성된다
**And** `web/components/ui/` 디렉토리에 기본 컴포넌트가 설치된다
**And** 최소 다음 컴포넌트가 설치된다: `button`, `card`, `sidebar`, `breadcrumb`, `separator`, `tooltip`
**And** CSS 변수 기반 라이트 테마가 `web/app/globals.css`에 설정된다

### AC-3: TanStack Query Provider 설정

**Given** 프로젝트 기반이 준비되었을 때
**When** TanStack Query를 설치하고 Provider를 설정하면
**Then** `@tanstack/react-query` 패키지가 `package.json`에 포함된다
**And** `QueryClientProvider`가 루트 레이아웃에서 모든 페이지를 감싼다
**And** `QueryClient` 인스턴스가 클라이언트 컴포넌트에서 생성된다 (서버 컴포넌트에서 생성 금지)
**And** `ReactQueryDevtools`가 개발 환경에서만 표시된다

### AC-4: Zustand 설치 및 기본 설정

**Given** 프로젝트 기반이 준비되었을 때
**When** Zustand를 설치하면
**Then** `zustand` 패키지가 `package.json`에 포함된다
**And** `web/lib/store/` 디렉토리가 생성된다
**And** `web/lib/store/index.ts`가 존재하며, Zustand 설정 검증용 최소 스토어(예: `useAppStore`)를 export 한다

### AC-5: 루트 레이아웃 — 사이드바 + 메인 영역

**Given** 레이아웃 컴포넌트가 없을 때
**When** 루트 레이아웃을 구현하면
**Then** `web/app/layout.tsx`에서 왼쪽 사이드바 + 오른쪽 메인 콘텐츠 영역 구조가 렌더링된다
**And** 사이드바는 고정 너비(약 240~280px)이며 화면 높이를 차지한다
**And** 메인 영역은 남은 너비를 차지하고 스크롤 가능하다
**And** 레이아웃이 라이트 모드로 표시된다

### AC-6: 사이드바 네비게이션 — 5개 메뉴 + 활성 상태

**Given** 사이드바 컴포넌트가 없을 때
**When** Sidebar 컴포넌트를 구현하면
**Then** 다음 5개 메뉴가 표시된다:
  - 대시보드 (`/dashboard`)
  - 데이터 생성 (`/data-generation`)
  - 테스트 평가 (`/test-evaluation`)
  - 최적화 (`/optimization`)
  - 실험 관리 (`/experiments`)
**And** 각 메뉴에 적절한 아이콘이 표시된다 (lucide-react 아이콘)
**And** 현재 페이지에 해당하는 메뉴가 하이라이트된다 (배경색 또는 글자색 변경)
**And** 메뉴 클릭 시 Next.js 클라이언트 사이드 라우팅으로 페이지가 전환된다
**And** 사이드바 상단에 앱 로고/제목("TIPS-ARF")이 표시된다

### AC-7: Breadcrumb 컴포넌트

**Given** 현재 위치를 표시할 방법이 없을 때
**When** Breadcrumb 컴포넌트를 구현하면
**Then** 메인 영역 상단에 현재 경로가 "홈 > 현재 페이지" 형태로 표시된다
**And** 경로 정보는 URL pathname 기반으로 자동 생성된다
**And** 홈 링크를 클릭하면 `/dashboard`로 이동한다

### AC-8: PageHeader 컴포넌트

**Given** 페이지 제목을 표시할 공통 컴포넌트가 없을 때
**When** PageHeader 컴포넌트를 구현하면
**Then** 페이지 제목(필수)과 설명(선택)을 props로 받아 표시한다
**And** 제목은 `h1` 태그, 설명은 `p` 태그(muted 색상)로 렌더링된다
**And** 선택적으로 우측에 액션 버튼 영역(children)을 배치할 수 있다

### AC-9: 5개 페이지 빈 껍데기

**Given** 라우팅 경로에 대응하는 페이지가 없을 때
**When** 5개 라우트에 빈 페이지를 생성하면
**Then** 다음 파일이 존재한다:
  - `web/app/dashboard/page.tsx`
  - `web/app/data-generation/page.tsx`
  - `web/app/test-evaluation/page.tsx`
  - `web/app/optimization/page.tsx`
  - `web/app/experiments/page.tsx`
**And** 각 페이지는 PageHeader 컴포넌트를 사용하여 페이지 제목과 간단한 설명을 표시한다
**And** `web/app/page.tsx`는 `/dashboard`로 리다이렉트한다

### AC-10: 환경 변수 및 Next.js 설정

**Given** API 연동 설정이 없을 때
**When** 환경 변수와 Next.js 설정을 구성하면
**Then** `web/.env.local.example` 파일이 존재한다
**And** `NEXT_PUBLIC_API_BASE_URL=http://localhost:8000` 항목이 포함된다
**And** `web/next.config.ts`에 필요한 설정이 포함된다 (예: rewrites 또는 CORS 프록시)

### AC-11: ESLint + Prettier 설정

**Given** 코드 품질 도구가 설정되지 않았을 때
**When** ESLint와 Prettier를 설정하면
**Then** `npm run lint`로 ESLint 검사가 실행된다
**And** Prettier 설정 파일(`.prettierrc` 또는 `prettier.config.js`)이 존재한다
**And** ESLint와 Prettier 규칙이 충돌하지 않는다 (`eslint-config-prettier` 사용)
**And** `web/` 내 모든 `.tsx`, `.ts` 파일이 lint 에러 없이 통과한다

---

## Tasks (구현 순서)

### Task 1: Next.js 프로젝트 생성
- `npx create-next-app@latest web` 실행
  - TypeScript: Yes
  - Tailwind CSS: Yes
  - ESLint: Yes
  - App Router: Yes
  - `src/` directory: No
  - import alias: `@/*`
- 생성 후 `cd web && npm run dev`로 동작 확인

### Task 2: shadcn/ui 초기화 + 컴포넌트 설치
- `cd web && npx shadcn@latest init` (New York 스타일, CSS variables)
- 필요 컴포넌트 설치:
  ```bash
  npx shadcn@latest add button card sidebar breadcrumb separator tooltip
  ```
- 라이트 모드 테마 확인 (다크 모드 비활성화)

### Task 3: TanStack Query + Zustand 설치
- `npm install @tanstack/react-query @tanstack/react-query-devtools zustand`
- `web/components/providers/QueryProvider.tsx` 생성 (클라이언트 컴포넌트)
- `web/lib/store/` 디렉토리 생성 + 빈 인덱스 파일

### Task 4: 루트 레이아웃 구현
- `web/app/layout.tsx` 수정: SidebarProvider + QueryProvider 래핑
- 좌측 사이드바 + 우측 메인 콘텐츠 영역 flex 구조
- HTML `lang="ko"` 설정
- 라이트 모드 고정 (dark class 제거)

### Task 5: Sidebar 컴포넌트 구현
- `web/components/layout/Sidebar.tsx` 생성
- 5개 메뉴 아이템 정의 (lucide-react 아이콘 포함)
- `usePathname()` 훅으로 현재 경로 감지 + 활성 메뉴 하이라이트
- `next/link`로 클라이언트 사이드 네비게이션
- 상단에 앱 제목 "TIPS-ARF" 표시

### Task 6: Breadcrumb 컴포넌트 구현
- `web/components/layout/Breadcrumb.tsx` 생성
- URL pathname 기반 경로 자동 생성
- 경로 세그먼트를 한글 라벨로 매핑
- shadcn/ui Breadcrumb 컴포넌트 활용

### Task 7: PageHeader 컴포넌트 구현
- `web/components/layout/PageHeader.tsx` 생성
- Props: `title` (필수), `description` (선택), `children` (선택, 우측 액션 영역)
- 반응형 레이아웃: 제목+설명 좌측, 액션 우측

### Task 8: 5개 페이지 빈 껍데기 생성
- `web/app/page.tsx`: `/dashboard`로 리다이렉트 (`redirect()`)
- `web/app/dashboard/page.tsx`: "파이프라인 대시보드"
- `web/app/data-generation/page.tsx`: "데이터 생성 (M1)"
- `web/app/test-evaluation/page.tsx`: "테스트 평가 (M2)"
- `web/app/optimization/page.tsx`: "최적화 (M3)"
- `web/app/experiments/page.tsx`: "실험 관리"
- 각 페이지에서 PageHeader 사용

### Task 9: 환경 변수 + Next.js 설정
- `web/.env.local.example` 생성:
  ```
  NEXT_PUBLIC_API_BASE_URL=http://localhost:8000
  ```
- `web/next.config.ts` 설정: API 프록시 rewrites (선택적)

### Task 10: ESLint + Prettier 설정
- Prettier 설치: `npm install -D prettier eslint-config-prettier`
- `.prettierrc` 생성 (세미콜론, 작은따옴표, 탭 너비 2)
- ESLint 설정에 `prettier` 추가 (충돌 방지)
- `npm run lint`로 전체 통과 확인

### Task 11: Vitest 테스트 프레임워크 설치
- `npm install -D vitest @testing-library/react @testing-library/jest-dom jsdom`
- `web/vitest.config.ts` 생성 (jsdom 환경, path alias 설정)
- `package.json`에 `"test": "vitest"` 스크립트 추가

---

## 예상 파일 목록

| 파일 경로 | 설명 | Task |
|-----------|------|------|
| `web/package.json` | 프로젝트 메타 + 의존성 | 1 |
| `web/tsconfig.json` | TypeScript 설정 | 1 |
| `web/tailwind.config.ts` | Tailwind CSS 설정 | 1 |
| `web/next.config.ts` | Next.js 설정 (API 프록시 등) | 9 |
| `web/components.json` | shadcn/ui 설정 | 2 |
| `web/.env.local.example` | 환경 변수 예시 | 9 |
| `web/.prettierrc` | Prettier 설정 | 10 |
| `web/app/globals.css` | 글로벌 스타일 + shadcn/ui 테마 변수 | 1, 2 |
| `web/app/layout.tsx` | 루트 레이아웃 (사이드바 + 메인) | 4 |
| `web/app/page.tsx` | 홈 → /dashboard 리다이렉트 | 8 |
| `web/app/dashboard/page.tsx` | 대시보드 페이지 (빈 껍데기) | 8 |
| `web/app/data-generation/page.tsx` | M1 데이터 생성 페이지 (빈 껍데기) | 8 |
| `web/app/test-evaluation/page.tsx` | M2 테스트 평가 페이지 (빈 껍데기) | 8 |
| `web/app/optimization/page.tsx` | M3 최적화 페이지 (빈 껍데기) | 8 |
| `web/app/experiments/page.tsx` | 실험 관리 페이지 (빈 껍데기) | 8 |
| `web/components/layout/Sidebar.tsx` | 사이드바 네비게이션 | 5 |
| `web/components/layout/Breadcrumb.tsx` | 경로 표시 | 6 |
| `web/components/layout/PageHeader.tsx` | 페이지 제목 + 설명 | 7 |
| `web/components/providers/QueryProvider.tsx` | TanStack Query Provider | 3 |
| `web/components/ui/*.tsx` | shadcn/ui 컴포넌트들 | 2 |
| `web/lib/store/index.ts` | Zustand 스토어 초기화 (최소 스토어 export) | 3 |
| `web/vitest.config.ts` | Vitest 설정 | 11 |

---

## 품질 기준

### 린트 및 포맷
- `cd web && npm run lint` — ESLint 에러 0건
- Prettier로 포맷 일관성 유지

### 빌드 검증
- `cd web && npm run build` — 빌드 에러 0건
- TypeScript 컴파일 에러 0건

### 동작 검증
- `cd web && npm run dev` — 개발 서버 정상 시작
- 브라우저에서 5개 라우트 모두 접근 가능
- 사이드바 메뉴 클릭 시 페이지 전환 동작
- 현재 페이지에 맞는 메뉴 하이라이트 표시

### 테스트 프레임워크
- 이 스토리에서는 Vitest 설치까지만 수행 (테스트 코드는 후속 스토리)
- `npm install -D vitest @testing-library/react @testing-library/jest-dom jsdom`

---

## 의존성

- **선행 스토리**: 없음 (첫 번째 스토리)
- **후행 스토리**: FE-1.2 (API 클라이언트 + 타입 정의)

---

## 기술 참고

- **Next.js 15**: App Router, React Server Components 기본 — 클라이언트 컴포넌트에 `"use client"` 명시 필수
- **shadcn/ui**: 컴포넌트 코드가 `web/components/ui/`에 직접 복사됨 (npm 패키지가 아님)
- **TanStack Query Provider**: 반드시 `"use client"` 컴포넌트에서 생성해야 함 (서버 컴포넌트에서 생성 불가)
- **Zustand**: SSR 호환을 위해 `persist` 미들웨어 사용 시 `skipHydration` 옵션 고려
- **라우팅**: `next/link` + `usePathname()` 조합으로 사이드바 활성 상태 관리
- **import alias**: `@/*`로 `web/` 루트 기준 절대 경로 사용 (예: `@/components/layout/Sidebar`)
