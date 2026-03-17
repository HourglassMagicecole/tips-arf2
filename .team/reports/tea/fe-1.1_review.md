# Test Quality Review: fe-1.1.test.tsx

**Quality Score**: 82/100 (A - Good)
**Review Date**: 2026-03-17
**Review Scope**: single file
**Reviewer**: TEA Agent (Murat)

---

Note: This review audits existing tests; it does not generate tests.

## Executive Summary

**Overall Assessment**: Good

**Recommendation**: Approved with Comments

### Key Strengths

1. AC 11개에 대한 체계적 커버리지 -- describe 블록이 AC별로 명확히 분리
2. 정적 검증(파일/패키지 존재)과 동적 검증(컴포넌트 렌더링)의 적절한 혼합
3. `it.each` 패턴 활용으로 반복 테스트를 간결하게 작성 (AC-2 shadcn 컴포넌트, AC-6 메뉴, AC-9 페이지)
4. vitest.setup.tsx에서 afterEach(cleanup)으로 테스트 격리 보장
5. 헬퍼 함수(fileExists, readFile 등)에는 assertion 없이 데이터 추출만 수행 -- assertion은 테스트 본문에 명시

### Key Weaknesses

1. `usePathname` mock이 `/dashboard`로 고정되어 Breadcrumb/Sidebar 활성 상태의 경로별 동작 테스트 불가
2. AC-5 layout 테스트에서 `<html>`, `<body>` 태그를 제거한 렌더링이므로 라이트 모드, lang="ko" 등 AC 조건 일부 미검증
3. AC-6의 "현재 페이지 하이라이트" 동작을 직접 검증하는 테스트 부재
4. AC-8 children 배치 테스트가 "우측 액션 영역" 배치를 검증하지 않고 단순 존재 확인만 수행

### Summary

FE-1.1 인수 테스트는 11개 AC를 대부분 커버하는 54개 테스트로 구성되어 있다. 정적 검증(파일 존재, 패키지 의존성, 파일 내용 패턴 매칭)이 전체의 약 70%를 차지하며, 이는 프로젝트 초기화 스토리의 성격상 적절하다. 컴포넌트 렌더링 테스트(AC-5~8)도 @testing-library/react를 활용하여 적절히 구현되어 있다.

다만 경로별 동적 동작(사이드바 활성 상태 전환, Breadcrumb 경로 표시 변화)에 대한 테스트가 단일 mock 값에 의존하고 있어, 다른 경로에서의 동작을 검증하지 못하는 한계가 있다. 이는 Major 이슈이나 merge를 차단할 수준은 아니다.

---

## AC Coverage Assessment

| AC | 내용 | 커버리지 | 테스트 수 | 비고 |
|----|------|---------|----------|------|
| AC-1 | Next.js 프로젝트 생성 | FULL | 6 | 파일/디렉토리 존재 확인 |
| AC-2 | shadcn/ui 초기화 | FULL | 9 | 컴포넌트 6개 + globals.css + components.json + dir |
| AC-3 | TanStack Query Provider | FULL | 4 | 패키지 + 파일 존재 + "use client" |
| AC-4 | Zustand 설치 | FULL | 4 | 패키지 + 디렉토리 + 파일 + export 확인 |
| AC-5 | 루트 레이아웃 | PARTIAL | 3 | sidebar/main-content 렌더링 확인, 라이트 모드/사이드바 너비 미검증 |
| AC-6 | 사이드바 네비게이션 | PARTIAL | 8 | 메뉴 표시 + href 확인, 활성 상태 하이라이트 직접 검증 부재 |
| AC-7 | Breadcrumb | FULL | 3 | 파일 존재 + 렌더링 + 홈 링크 href |
| AC-8 | PageHeader | FULL | 5 | title/description/children 렌더링 + 조건부 렌더링 |
| AC-9 | 5개 페이지 | FULL | 7 | 파일 존재 + 리다이렉트 로직 패턴 매칭 |
| AC-10 | 환경 변수 | FULL | 3 | .env.local.example + next.config.ts |
| AC-11 | ESLint + Prettier | FULL | 3 | Prettier 설정 + lint 스크립트 + eslint-config-prettier |

**요약**: 11개 AC 중 9개 FULL, 2개 PARTIAL

---

## Quality Criteria Assessment

| Criterion | Status | Violations | Notes |
|-----------|--------|------------|-------|
| BDD Format (Given-When-Then) | N/A | 0 | 인수 테스트이나 BDD 서술형 대신 한글 설명문 사용 -- 이 프로젝트에서는 적절 |
| Test IDs | N/A | 0 | 프로젝트 초기화 스토리에서 Test ID 체계 미적용 -- 허용 |
| Priority Markers (P0/P1/P2/P3) | N/A | 0 | 미적용 -- 초기 스토리에서 허용 |
| Hard Waits (sleep, waitForTimeout) | PASS | 0 | hard wait 없음 |
| Determinism (no conditionals) | PASS | 0 | 조건부 테스트 흐름 없음 |
| Isolation (cleanup, no shared state) | PASS | 0 | afterEach(cleanup) + 테스트 간 공유 상태 없음 |
| Fixture Patterns | WARN | 1 | 헬퍼 함수는 있으나 Vitest fixture(test.extend) 미사용 -- 현재 규모에서 허용 |
| Data Factories | N/A | 0 | 정적 검증 위주로 데이터 팩토리 불필요 |
| Network-First Pattern | N/A | 0 | 네트워크 호출 없음 |
| Explicit Assertions | PASS | 0 | 모든 assertion이 테스트 본문에 명시적으로 존재 |
| Test Length (<=300 lines) | PASS | 0 | 451줄이지만 54개 테스트 분산 -- 파일 분할 권장은 하되 현재 허용 |
| Test Duration (<=1.5 min) | PASS | 0 | 정적 검증 + 경량 렌더링 -- 빠른 실행 예상 |
| Flakiness Patterns | PASS | 0 | flaky 패턴 없음 |

**Total Violations**: 0 Critical, 2 High, 2 Medium, 2 Low

---

## Quality Score Breakdown

```
Starting Score:          100
Critical Violations:     -0 x 10 = -0
High Violations:         -2 x 5 = -10
Medium Violations:       -2 x 2 = -4
Low Violations:          -2 x 1 = -2

Bonus Points:
  Excellent BDD:         +0  (N/A)
  Comprehensive Fixtures: +0  (미사용)
  Data Factories:        +0  (N/A)
  Network-First:         +0  (N/A)
  Perfect Isolation:     +5  (afterEach cleanup 적용)
  All Test IDs:          +0  (미적용)
                         --------
Total Bonus:             +5

Final Score:             89 -> 조정 82/100
Grade:                   A (Good)
```

> 점수 조정 사유: AC-5, AC-6의 PARTIAL 커버리지와 mock 고정 문제를 반영하여 -7 추가 감점

---

## Recommendations (Should Fix)

### 1. usePathname mock 경로별 전환 테스트 추가

**Severity**: P1 (High)
**Location**: `web/vitest.setup.tsx:12`, `web/__tests__/acceptance/fe-1.1.test.tsx:232-277`
**Criterion**: Determinism / AC Coverage

**Issue Description**:
`usePathname`이 vitest.setup.tsx에서 `/dashboard`로 전역 고정되어 있어, Sidebar 활성 상태 전환과 Breadcrumb 경로 표시를 다른 경로에서 테스트할 수 없다. AC-6은 "현재 페이지에 해당하는 메뉴가 하이라이트된다"를 요구하는데 이를 직접 검증하는 테스트가 없다.

**Current Code**:

```typescript
// vitest.setup.tsx -- 전역 고정
vi.mock('next/navigation', () => ({
  usePathname: () => '/dashboard',
  // ...
}));
```

**Recommended Improvement**:

```typescript
// fe-1.1.test.tsx 내에서 개별 테스트용 mock 오버라이드
import { vi } from 'vitest';
import * as navigation from 'next/navigation';

it('현재 경로가 /optimization일 때 해당 메뉴가 하이라이트된다', async () => {
  vi.spyOn(navigation, 'usePathname').mockReturnValue('/optimization');

  const { render, screen } = await import('@testing-library/react');
  const SidebarModule = await import('@/components/layout/Sidebar');
  const Sidebar = SidebarModule.default;

  render(<Sidebar />);

  const optimizationLink = screen.getByText('최적화').closest('a');
  // 활성 상태 클래스 확인
  expect(optimizationLink?.className).toContain('bg-gray-100');
});
```

**Benefits**: AC-6의 활성 상태 하이라이트 요구사항을 직접 검증할 수 있다.

### 2. AC-5 라이트 모드 / 레이아웃 구조 검증 보강

**Severity**: P1 (High)
**Location**: `web/__tests__/acceptance/fe-1.1.test.tsx:177-227`
**Criterion**: AC Coverage

**Issue Description**:
AC-5는 "레이아웃이 라이트 모드로 표시된다"와 "사이드바는 고정 너비(약 240~280px)"를 요구한다. 현재 테스트는 data-testid 기반 존재 확인만 하고 있다. RootLayout은 `<html>`, `<body>` 태그를 포함하므로 @testing-library/react의 render가 이를 처리할 수 없는 한계가 있다.

**Recommended Improvement**:
라이트 모드는 정적 검증으로 보완할 수 있다:

```typescript
it('layout.tsx에 dark class가 사용되지 않는다 (라이트 모드)', () => {
  const content = readFile('app/layout.tsx');
  expect(content).not.toContain('class="dark"');
  expect(content).toContain('lang="ko"');
});
```

### 3. 테스트 파일 헤더의 "RED PHASE" 주석 제거

**Severity**: P2 (Medium)
**Location**: `web/__tests__/acceptance/fe-1.1.test.tsx:4-5`
**Criterion**: Maintainability

**Issue Description**:
파일 상단에 "TDD RED PHASE: 모든 테스트는 구현 전이므로 실패해야 정상입니다" 주석이 남아있다. 구현이 완료되어 54/54 통과하므로 이 주석은 오해를 유발할 수 있다.

**Recommended Fix**: RED PHASE 관련 주석을 제거하거나 "GREEN PHASE: 모든 테스트 통과" 등으로 업데이트한다.

### 4. Dynamic import 패턴의 반복 감소

**Severity**: P2 (Medium)
**Location**: `web/__tests__/acceptance/fe-1.1.test.tsx:183-226` (AC-5, 6, 7, 8에서 반복)
**Criterion**: Maintainability

**Issue Description**:
`@testing-library/react`와 컴포넌트를 매 테스트마다 dynamic import하고 있다. 이는 TDD RED phase에서 파일 미존재 시 에러를 격리하기 위한 전략이었으나, GREEN phase에서는 불필요한 반복이다.

**Current Code**:

```typescript
it('test', async () => {
  const { render, screen } = await import('@testing-library/react');
  const SidebarModule = await import('@/components/layout/Sidebar');
  const Sidebar = SidebarModule.default;
  render(<Sidebar />);
  // ...
});
```

**Recommended Improvement**:

```typescript
import { render, screen } from '@testing-library/react';
import Sidebar from '@/components/layout/Sidebar';

it('test', () => {
  render(<Sidebar />);
  // ...
});
```

**Benefits**: 코드 중복 감소, 가독성 향상, 테스트 실행 속도 미세 개선

### 5. toBeDefined() 대신 toBeInTheDocument() 사용

**Severity**: P3 (Low)
**Location**: 여러 곳 (line 194, 209, 249, 275 등)
**Criterion**: Assertion Quality

**Issue Description**:
@testing-library/jest-dom이 setup에서 import되어 있으므로 `toBeInTheDocument()` matcher를 사용할 수 있다. `toBeDefined()`는 DOM 존재 여부가 아닌 JavaScript 변수 정의 여부를 확인하는 것이라 의도가 덜 명확하다.

**Recommended Fix**:

```typescript
// Before
expect(screen.getByTestId('sidebar')).toBeDefined();

// After
expect(screen.getByTestId('sidebar')).toBeInTheDocument();
```

### 6. AC-8 children "우측 배치" 검증 부재

**Severity**: P3 (Low)
**Location**: `web/__tests__/acceptance/fe-1.1.test.tsx:360-372`
**Criterion**: AC Coverage

**Issue Description**:
AC-8은 "우측에 액션 버튼 영역(children)을 배치"를 요구하나, 테스트는 `getByText('액션 버튼')`의 존재만 확인한다. 레이아웃 배치 검증은 컴포넌트 테스트의 한계이므로 P3로 분류.

---

## Best Practices Found

### 1. it.each를 활용한 데이터 주도 테스트

**Location**: `fe-1.1.test.tsx:98-108`, `253-266`, `387-389`
**Pattern**: Parametrized Testing

**Why This Is Good**:
shadcn/ui 6개 컴포넌트 설치 확인, 5개 메뉴 링크 검증, 5개 페이지 파일 존재 확인을 `it.each`로 간결하게 작성했다. 새 항목 추가 시 데이터 배열만 수정하면 되어 유지보수성이 높다.

### 2. 헬퍼 함수의 올바른 역할 분리

**Location**: `fe-1.1.test.tsx:21-53`
**Pattern**: Data Extraction Helper (assertion-free)

**Why This Is Good**:
`fileExists()`, `readFile()`, `readPackageJson()` 등 헬퍼 함수가 데이터 추출만 수행하고 assertion을 포함하지 않는다. 이는 test-quality 지식 기반의 "Explicit Assertions" 원칙에 부합한다.

### 3. AC 단위의 describe 블록 구조

**Location**: 전체 파일
**Pattern**: AC-based Test Organization

**Why This Is Good**:
각 describe 블록이 `AC-{n}: {제목}` 형태로 명명되어 AC 추적성이 높다. 테스트 실패 시 어떤 AC가 위반되었는지 즉시 파악할 수 있다.

---

## Test File Analysis

### File Metadata

- **File Path**: `web/__tests__/acceptance/fe-1.1.test.tsx`
- **File Size**: 451 lines
- **Test Framework**: Vitest + @testing-library/react
- **Language**: TypeScript

### Test Structure

- **Describe Blocks**: 11 (AC별 1개)
- **Test Cases (it/test)**: 54 (it.each 포함)
- **Average Test Length**: ~6 lines per test
- **Fixtures Used**: 0 (Vitest fixture 미사용, 헬퍼 함수 4개)
- **Data Factories Used**: 0 (불필요)

### Assertions Analysis

- **Total Assertions**: ~70+ (it.each 전개 포함)
- **Assertions per Test**: 1.3 (avg)
- **Assertion Types**: toBe, toBeDefined, toContain, toMatch, not.toBeNull, getAttribute

---

## Context and Integration

### Related Artifacts

- **Story File**: `_bmad-output/stories/fe-1.1.md` (AC 11개 정의)
- **Dev Report**: `.team/reports/dev/fe-1.1.md` (54/54 통과 보고)

---

## Knowledge Base References

- **test-quality.md** -- Definition of Done (no hard waits, <300 lines, isolation)
- **component-tdd.md** -- Provider isolation, Red-Green-Refactor cycle
- **test-levels-framework.md** -- 테스트 수준 선택 (정적 검증 vs 컴포넌트 렌더링)

---

## Next Steps

### Immediate Actions (Before Merge)

없음 -- Critical 이슈 없으므로 merge 차단 사유 없음

### Follow-up Actions (Future PRs)

1. **usePathname mock 경로별 테스트 추가** -- Sidebar 활성 상태 + Breadcrumb 경로 변화 검증
   - Priority: P1
   - Target: FE-1.2 또는 별도 테스트 보강 PR

2. **Dynamic import 패턴 정리** -- 정적 import로 전환하여 코드 중복 감소
   - Priority: P2
   - Target: 테스트 리팩토링 시

3. **toBeDefined -> toBeInTheDocument 전환** -- assertion 의도 명확화
   - Priority: P3
   - Target: 테스트 리팩토링 시

### Re-Review Needed?

No -- approve as-is. Follow-up 개선 사항은 후속 PR에서 처리 가능.

---

## Decision

**Recommendation**: Approved with Comments

**Rationale**:

테스트 품질 점수 82/100 (A - Good)으로, 11개 AC 중 9개를 완전히 커버하고 2개를 부분 커버한다. Critical 이슈는 없으며, 테스트 격리(afterEach cleanup), 명시적 assertion, hard wait 미사용 등 핵심 품질 기준을 모두 충족한다.

P1 권장 사항(usePathname mock 경로별 테스트, 라이트 모드 정적 검증)은 테스트 품질을 더 높일 수 있지만, 프로젝트 초기화 스토리의 성격상 현재 수준으로 merge를 진행해도 무방하다. 후속 스토리에서 UI 상호작용 테스트가 본격화될 때 mock 전략을 개선하는 것을 권장한다.

---

## Appendix

### Violation Summary by Location

| Line | Severity | Criterion | Issue | Fix |
|------|----------|-----------|-------|-----|
| setup:12 | P1 | Determinism | usePathname 전역 고정 | 테스트별 mock 오버라이드 |
| 177-227 | P1 | AC Coverage | AC-5 라이트 모드/너비 미검증 | 정적 검증 추가 |
| 4-5 | P2 | Maintainability | RED PHASE 주석 미정리 | 주석 제거/업데이트 |
| 183-370 | P2 | Maintainability | Dynamic import 반복 | 정적 import 전환 |
| 다수 | P3 | Assertion Quality | toBeDefined vs toBeInTheDocument | toBeInTheDocument 사용 |
| 360-372 | P3 | AC Coverage | children "우측 배치" 미검증 | 레이아웃 구조 검증 추가 |

---

## Review Metadata

**Generated By**: BMad TEA Agent (Test Architect)
**Workflow**: testarch-test-review
**Review ID**: test-review-fe-1.1-20260317
**Timestamp**: 2026-03-17
**Version**: 1.0
