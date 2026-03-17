---
stepsCompleted: ['step-01-preflight', 'step-03-test-strategy', 'step-04-generate-tests']
lastStep: 'step-04-generate-tests'
lastSaved: '2026-03-17'
workflowType: 'testarch-atdd'
inputDocuments: ['_bmad-output/stories/fe-1.1.md', 'docs/plans/PLAN_nextjs-frontend.md']
---

# ATDD Checklist - FE-1.1: 프로젝트 초기화 + 레이아웃

**Date:** 2026-03-17
**Author:** Murat (TEA Agent)
**Primary Test Level:** Component + File-existence (Vitest + @testing-library/react)

---

## Story Summary

Next.js 프로젝트를 `web/` 디렉토리에 초기화하고 루트 레이아웃(사이드바 + 메인 영역)을 구현한다.

**As a** 프론트엔드 개발자
**I want** Next.js 프로젝트를 web/에 초기화하고 루트 레이아웃을 구현하기를
**So that** 이후 모든 페이지 개발의 기반 구조가 확보된다

---

## Acceptance Criteria

1. **AC-1**: Next.js 프로젝트 생성 및 실행 (package.json, tsconfig.json, tailwind.config.ts, App Router)
2. **AC-2**: shadcn/ui 초기화 및 컴포넌트 설치 (components.json, button/card/sidebar/breadcrumb/separator/tooltip)
3. **AC-3**: TanStack Query Provider 설정 (@tanstack/react-query, QueryProvider.tsx)
4. **AC-4**: Zustand 설치 및 기본 설정 (zustand, lib/store/index.ts, useAppStore)
5. **AC-5**: 루트 레이아웃 — 사이드바 + 메인 영역
6. **AC-6**: 사이드바 네비게이션 — 5개 메뉴 + 활성 상태
7. **AC-7**: Breadcrumb 컴포넌트
8. **AC-8**: PageHeader 컴포넌트
9. **AC-9**: 5개 페이지 빈 껍데기
10. **AC-10**: 환경 변수 및 Next.js 설정
11. **AC-11**: ESLint + Prettier 설정

---

## Test Strategy

| AC | 테스트 수준 | 우선순위 | 접근법 |
|----|-----------|---------|--------|
| AC-1 | File-existence | P0 | fs.existsSync로 필수 파일 확인 |
| AC-2 | File-existence | P0 | components.json, components/ui/ 디렉토리 + 6개 컴포넌트 파일 |
| AC-3 | File-existence + Content | P1 | package.json 의존성 + QueryProvider.tsx "use client" |
| AC-4 | File-existence + Content | P1 | package.json 의존성 + useAppStore export |
| AC-5 | Component render | P0 | @testing-library/react — sidebar/main-content testid |
| AC-6 | Component render | P0 | @testing-library/react — 5개 메뉴 텍스트 + href |
| AC-7 | Component render | P1 | @testing-library/react — 경로 표시 + 홈 링크 |
| AC-8 | Component render | P1 | @testing-library/react — title h1, description p, children |
| AC-9 | File-existence + Content | P1 | 5개 page.tsx + redirect 로직 |
| AC-10 | File-existence + Content | P2 | .env.local.example + NEXT_PUBLIC_API_BASE_URL |
| AC-11 | File-existence + Content | P2 | .prettierrc + lint script + eslint-config-prettier |

---

## Failing Tests Created (RED Phase)

### Acceptance Tests (38 tests)

**File:** `web/__tests__/acceptance/fe-1.1.test.tsx` (~280 lines)

#### AC-1 (6 tests)
- **Test:** package.json이 존재한다 — **Status:** RED (파일 미존재)
- **Test:** tsconfig.json이 존재한다 — **Status:** RED (파일 미존재)
- **Test:** tailwind.config.ts가 존재한다 — **Status:** RED (파일 미존재)
- **Test:** App Router 루트가 web/app/ — **Status:** RED (디렉토리 미존재)
- **Test:** app/layout.tsx가 존재한다 — **Status:** RED (파일 미존재)
- **Test:** next.config.ts가 존재한다 — **Status:** RED (파일 미존재)

#### AC-2 (8 tests)
- **Test:** components.json이 존재한다 — **Status:** RED (파일 미존재)
- **Test:** components/ui/ 디렉토리 존재 — **Status:** RED (디렉토리 미존재)
- **Test:** 6개 shadcn/ui 컴포넌트 (button/card/sidebar/breadcrumb/separator/tooltip) — **Status:** RED (파일 미존재)
- **Test:** globals.css CSS 변수 테마 — **Status:** RED (파일 미존재)

#### AC-3 (4 tests)
- **Test:** @tanstack/react-query 의존성 — **Status:** RED (package.json 미존재)
- **Test:** @tanstack/react-query-devtools 의존성 — **Status:** RED
- **Test:** QueryProvider.tsx 존재 — **Status:** RED
- **Test:** QueryProvider "use client" 지시문 — **Status:** RED

#### AC-4 (4 tests)
- **Test:** zustand 의존성 — **Status:** RED
- **Test:** lib/store/ 디렉토리 — **Status:** RED
- **Test:** lib/store/index.ts 존재 — **Status:** RED
- **Test:** useAppStore export — **Status:** RED

#### AC-5 (3 tests)
- **Test:** sidebar 영역 렌더링 — **Status:** RED (import 실패)
- **Test:** main-content 영역 렌더링 — **Status:** RED (import 실패)
- **Test:** children이 메인 영역 내부 — **Status:** RED (import 실패)

#### AC-6 (3 tests)
- **Test:** 5개 메뉴 텍스트 표시 — **Status:** RED (import 실패)
- **Test:** 5개 메뉴 링크 href (parameterized) — **Status:** RED (import 실패)
- **Test:** 앱 제목 "TIPS-ARF" — **Status:** RED (import 실패)

#### AC-7 (3 tests)
- **Test:** Breadcrumb.tsx 파일 존재 — **Status:** RED
- **Test:** 현재 경로 정보 표시 — **Status:** RED (import 실패)
- **Test:** 홈 링크 /dashboard — **Status:** RED (import 실패)

#### AC-8 (4 tests)
- **Test:** PageHeader.tsx 파일 존재 — **Status:** RED
- **Test:** title이 h1 태그 — **Status:** RED (import 실패)
- **Test:** description이 p 태그 — **Status:** RED (import 실패)
- **Test:** children 액션 영역 — **Status:** RED (import 실패)

#### AC-9 (3 tests - 5 pages parameterized + page.tsx + redirect)
- **Test:** 5개 페이지 파일 존재 (parameterized) — **Status:** RED
- **Test:** app/page.tsx 존재 — **Status:** RED
- **Test:** /dashboard 리다이렉트 로직 — **Status:** RED

#### AC-10 (3 tests)
- **Test:** .env.local.example 존재 — **Status:** RED
- **Test:** NEXT_PUBLIC_API_BASE_URL 포함 — **Status:** RED
- **Test:** next.config.ts 존재 — **Status:** RED

#### AC-11 (3 tests)
- **Test:** Prettier 설정 파일 존재 — **Status:** RED
- **Test:** lint 스크립트 존재 — **Status:** RED
- **Test:** eslint-config-prettier 의존성 — **Status:** RED

---

## Required data-testid Attributes

### Layout (app/layout.tsx)
- `sidebar` — 사이드바 컨테이너 영역
- `main-content` — 메인 콘텐츠 영역

### Sidebar (components/layout/Sidebar.tsx)
- 메뉴 텍스트는 getByText로 탐색, data-testid 불필요
- 링크는 closest('a')로 탐색

### PageHeader (components/layout/PageHeader.tsx)
- heading은 getByRole('heading', { level: 1 })로 탐색
- description은 getByText + tagName 확인

---

## Implementation Checklist

### Task 1: Next.js 프로젝트 생성 (AC-1 GREEN)

**Tasks to make tests pass:**
- [ ] `npx create-next-app@latest web` (TS, Tailwind, ESLint, App Router, no src/)
- [ ] package.json, tsconfig.json, tailwind.config.ts 생성 확인
- [ ] app/layout.tsx, next.config.ts 존재 확인
- [ ] Run: `cd web && npx vitest run __tests__/acceptance/fe-1.1.test.tsx -t "AC-1"`

### Task 2: shadcn/ui 설치 (AC-2 GREEN)

**Tasks to make tests pass:**
- [ ] `cd web && npx shadcn@latest init` (New York 스타일, CSS variables)
- [ ] `npx shadcn@latest add button card sidebar breadcrumb separator tooltip`
- [ ] components.json, components/ui/ 확인
- [ ] globals.css에 --background, --foreground CSS 변수 확인
- [ ] Run: `cd web && npx vitest run __tests__/acceptance/fe-1.1.test.tsx -t "AC-2"`

### Task 3: TanStack Query + Zustand (AC-3, AC-4 GREEN)

**Tasks to make tests pass:**
- [ ] `npm install @tanstack/react-query @tanstack/react-query-devtools zustand`
- [ ] components/providers/QueryProvider.tsx 생성 ("use client" 필수)
- [ ] lib/store/index.ts 생성 (useAppStore export)
- [ ] Run: `cd web && npx vitest run __tests__/acceptance/fe-1.1.test.tsx -t "AC-3|AC-4"`

### Task 4: 루트 레이아웃 (AC-5 GREEN)

**Tasks to make tests pass:**
- [ ] app/layout.tsx에 사이드바 + 메인 영역 flex 구조 구현
- [ ] data-testid="sidebar", data-testid="main-content" 추가
- [ ] children이 main-content 내부에 렌더링되도록
- [ ] Run: `cd web && npx vitest run __tests__/acceptance/fe-1.1.test.tsx -t "AC-5"`

### Task 5: Sidebar 컴포넌트 (AC-6 GREEN)

**Tasks to make tests pass:**
- [ ] components/layout/Sidebar.tsx 생성
- [ ] 5개 메뉴: 대시보드(/dashboard), 데이터 생성(/data-generation), 테스트 평가(/test-evaluation), 최적화(/optimization), 실험 관리(/experiments)
- [ ] 각 메뉴에 next/link + lucide-react 아이콘
- [ ] 상단에 "TIPS-ARF" 텍스트
- [ ] Run: `cd web && npx vitest run __tests__/acceptance/fe-1.1.test.tsx -t "AC-6"`

### Task 6: Breadcrumb (AC-7 GREEN)

**Tasks to make tests pass:**
- [ ] components/layout/Breadcrumb.tsx 생성
- [ ] 홈 링크 (/dashboard) + 현재 경로 표시
- [ ] Run: `cd web && npx vitest run __tests__/acceptance/fe-1.1.test.tsx -t "AC-7"`

### Task 7: PageHeader (AC-8 GREEN)

**Tasks to make tests pass:**
- [ ] components/layout/PageHeader.tsx 생성
- [ ] title → h1, description → p (선택적), children → 우측 액션 영역
- [ ] Run: `cd web && npx vitest run __tests__/acceptance/fe-1.1.test.tsx -t "AC-8"`

### Task 8: 5개 페이지 + 리다이렉트 (AC-9 GREEN)

**Tasks to make tests pass:**
- [ ] app/page.tsx: redirect('/dashboard')
- [ ] app/dashboard/page.tsx, data-generation/page.tsx, test-evaluation/page.tsx, optimization/page.tsx, experiments/page.tsx
- [ ] 각 페이지에서 PageHeader 사용
- [ ] Run: `cd web && npx vitest run __tests__/acceptance/fe-1.1.test.tsx -t "AC-9"`

### Task 9: 환경 변수 (AC-10 GREEN)

**Tasks to make tests pass:**
- [ ] .env.local.example 생성: `NEXT_PUBLIC_API_BASE_URL=http://localhost:8000`
- [ ] next.config.ts 설정
- [ ] Run: `cd web && npx vitest run __tests__/acceptance/fe-1.1.test.tsx -t "AC-10"`

### Task 10: ESLint + Prettier (AC-11 GREEN)

**Tasks to make tests pass:**
- [ ] `npm install -D prettier eslint-config-prettier`
- [ ] .prettierrc 생성
- [ ] package.json scripts에 lint 확인
- [ ] Run: `cd web && npx vitest run __tests__/acceptance/fe-1.1.test.tsx -t "AC-11"`

### Task 11: Vitest 설정

**Tasks to make tests pass (테스트 실행 인프라):**
- [ ] `npm install -D vitest @testing-library/react @testing-library/jest-dom jsdom`
- [ ] vitest.config.ts 생성 (jsdom, path alias @/)
- [ ] package.json에 "test": "vitest" 추가

---

## Running Tests

```bash
# 전체 인수 테스트 실행
cd web && npx vitest run __tests__/acceptance/fe-1.1.test.tsx

# 특정 AC만 실행 (예: AC-5)
cd web && npx vitest run __tests__/acceptance/fe-1.1.test.tsx -t "AC-5"

# Watch 모드
cd web && npx vitest __tests__/acceptance/fe-1.1.test.tsx

# 커버리지
cd web && npx vitest run __tests__/acceptance/fe-1.1.test.tsx --coverage
```

---

## Red-Green-Refactor Workflow

### RED Phase (Complete)

- 38개 테스트 작성 완료 — 모두 실패 상태
- web/ 디렉토리 자체가 미생성이므로 모든 파일 존재 검사 실패
- 컴포넌트 렌더 테스트는 import 실패로 RED

### GREEN Phase (DEV Team - Next Steps)

1. Task 1부터 순서대로 구현
2. 각 Task 완료 후 해당 AC 테스트 실행
3. 테스트 통과 확인 후 다음 Task로 이동

### REFACTOR Phase

- 모든 테스트 통과 후 코드 품질 개선
- 중복 제거, 컴포넌트 구조 최적화

---

## Notes

- web/ 디렉토리가 아직 생성되지 않은 상태이므로, 모든 테스트가 RED입니다
- AC-5, AC-6, AC-7, AC-8의 컴포넌트 렌더 테스트는 Next.js의 usePathname 등 훅을 사용하는 컴포넌트를 테스트할 때 적절한 mock이 필요할 수 있습니다
- Vitest 설정(vitest.config.ts)에서 path alias(@/)를 tsconfig.json과 동일하게 설정해야 합니다
- `@testing-library/react`의 render는 jsdom 환경에서 실행되므로 실제 브라우저 동작(CSS 레이아웃, 라우팅 등)은 검증하지 않습니다

---

**Generated by BMad TEA Agent (Murat)** - 2026-03-17
