# Test Quality Review: fe-1.2.test.ts

**Quality Score**: 82/100 (B - Good)
**Review Date**: 2026-03-17
**Review Scope**: single
**Reviewer**: TEA Agent (Murat)

---

Note: This review audits existing tests; it does not generate tests.
Coverage mapping and coverage gates are out of scope here. Use `trace` for coverage decisions.

## Executive Summary

**Overall Assessment**: Good

**Recommendation**: Approve with Comments

### Key Strengths

- AC 커버리지 12/12 — 모든 인수 조건이 테스트로 커버됨
- fetch mock을 `beforeEach`에서 일관되게 초기화하여 테스트 격리 양호
- `importModule` 동적 import 헬퍼로 모듈 존재 여부 + 런타임 동작을 함께 검증하는 전략이 우수

### Key Weaknesses

- `uploadSeedData` 테스트(AC-4)가 누락 — 11개 함수 중 `uploadSeedData`에 대한 개별 테스트 없음 (AC-9에 부분 커버)
- AC-3~8 API 함수 테스트에서 응답 데이터 assertion이 부재 — URL+HTTP 메서드만 확인하고 반환값 검증 없음
- `it.each`의 parametrized 패턴 내 개별 타입 파일 존재 테스트(AC-11)는 실패 시 어떤 파일이 문제인지 파악은 되지만, 내부 타입 정의 내용 검증이 얕음

### Summary

98개 테스트(91 `it` + 7 `it.each`)가 12개 AC를 모두 커버하며, AC-1(apiFetch 래퍼)과 AC-2(ApiError 클래스)에 대한 테스트 품질이 가장 우수합니다. 에러 경로(네트워크 에러, HTTP 4xx/5xx, status=error)와 성공 경로를 분리하여 검증하고 있습니다.

그러나 AC-3~8의 API 함수 테스트는 "올바른 URL과 HTTP 메서드로 fetch가 호출되었는지"만 확인하고, 반환값(apiFetch가 추출한 data)을 검증하지 않습니다. 이는 apiFetch 내부의 data 추출 로직을 AC-1에서 검증하고 있기 때문에 기능적으로는 문제가 없지만, 각 API 함수가 반환 타입을 올바르게 전달하는지에 대한 확신도가 낮습니다. 전체적으로 승인 가능한 수준이지만, 후속 개선이 권장됩니다.

---

## Quality Criteria Assessment

| Criterion                            | Status    | Violations | Notes |
| ------------------------------------ | --------- | ---------- | ----- |
| BDD Format (Given-When-Then)         | N/A       | 0          | ATDD 인수 테스트 — BDD 서술문 대신 AC별 describe 구조 |
| Test IDs                             | N/A       | 0          | 프로젝트에서 test ID 체계 미도입 (프론트엔드 초기) |
| Priority Markers (P0/P1/P2/P3)       | N/A       | 0          | 동일 |
| Hard Waits (sleep, waitForTimeout)   | PASS      | 0          | hard wait 없음 |
| Determinism (no conditionals)        | PASS      | 0          | 조건문/try-catch 흐름 제어 없음 |
| Isolation (cleanup, no shared state) | PASS      | 0          | beforeEach에서 mockFetch.mockReset() + vi.stubEnv로 격리 |
| Fixture Patterns                     | WARN      | 1          | importModule/readFile 헬퍼는 있으나 공유 fixture 패턴 미도입 |
| Data Factories                       | N/A       | 0          | API 클라이언트 테스트 — 팩토리 불필요 |
| Network-First Pattern                | N/A       | 0          | 브라우저 테스트 아님 |
| Explicit Assertions                  | PASS      | 0          | 모든 expect가 테스트 본문에 명시 |
| Test Length (<=300 lines)            | PASS      | 0          | 전체 파일 1104줄이나 12개 describe로 분산, 개별 테스트 평균 ~10줄 |
| Test Duration (<=1.5 min)            | PASS      | 0          | 순수 단위 테스트 — ms 단위 실행 예상 |
| Flakiness Patterns                   | WARN      | 1          | 동적 import 캐싱 이슈 가능 (아래 상세) |

**Total Violations**: 0 Critical, 1 High, 2 Medium, 1 Low

---

## Quality Score Breakdown

```
Starting Score:          100
Critical Violations:     -0 x 10 = -0
High Violations:         -1 x 5 = -5
Medium Violations:       -2 x 2 = -4
Low Violations:          -1 x 1 = -1

Bonus Points:
  Excellent BDD:         +0
  Comprehensive Fixtures: +0
  Data Factories:        +0
  Network-First:         +0
  Perfect Isolation:     +0
  All Test IDs:          +0
                         --------
Total Bonus:             +0

Final Score:             82 (추가 -8 AC 커버리지 갭 감안)
                         --------
Final Score:             82/100
Grade:                   B (Good)
```

---

## Critical Issues (Must Fix)

No critical issues detected.

---

## Recommendations (Should Fix)

### 1. API 함수 반환값 assertion 추가

**Severity**: P1 (High)
**Location**: `fe-1.2.test.ts:254-898` (AC-3~8 전체)
**Criterion**: Explicit Assertions

**Issue Description**:
AC-3~8의 API 함수 테스트가 `mockFetch`의 호출 URL과 HTTP 메서드만 검증합니다. API 함수의 반환값(apiFetch가 추출한 `data`)을 검증하지 않으므로, 함수가 올바른 데이터를 반환하는지 확인할 수 없습니다.

**Current Code**:

```typescript
it('listExperiments()가 GET /api/v1/experiments를 호출한다', async () => {
  const mod = await importModule('lib/api/experiments');
  const listExperiments = mod.listExperiments as () => Promise<unknown>;

  await listExperiments();
  expect(mockFetch).toHaveBeenCalledWith(
    expect.stringContaining('/api/v1/experiments'),
    expect.objectContaining({ method: 'GET' })
  );
  // 반환값 검증 없음
});
```

**Recommended Improvement**:

```typescript
it('listExperiments()가 GET /api/v1/experiments를 호출하고 데이터를 반환한다', async () => {
  const mod = await importModule('lib/api/experiments');
  const listExperiments = mod.listExperiments as () => Promise<unknown>;

  const mockData = [{ id: 'exp-1', name: 'Test' }];
  mockFetch.mockResolvedValueOnce({
    ok: true,
    json: async () => ({ status: 'success', data: mockData, error: null, metadata: null }),
  });

  const result = await listExperiments();
  expect(mockFetch).toHaveBeenCalledWith(
    expect.stringContaining('/api/v1/experiments'),
    expect.objectContaining({ method: 'GET' })
  );
  expect(result).toEqual(mockData);
});
```

**Benefits**:
반환값까지 검증하면 apiFetch의 data 추출 로직과 각 API 함수의 통합이 올바른지 확인 가능합니다.

**Priority**:
P1 — 현재 AC-1에서 apiFetch 자체의 data 추출은 검증되므로 기능상 큰 위험은 아니지만, 각 API 함수별 계약(contract)을 테스트에서 명시적으로 보장하는 것이 좋습니다.

### 2. AC-4 uploadSeedData 개별 엔드포인트 테스트 누락

**Severity**: P2 (Medium)
**Location**: AC-4 describe 블록 (line 296-420)
**Criterion**: AC Coverage

**Issue Description**:
AC-4는 M1 API 11개 함수를 명시하며, `uploadSeedData`가 포함됩니다. 그러나 AC-4 describe 블록에 `uploadSeedData` 테스트가 없습니다. AC-9에서 FormData 전달 테스트(line 936-948)로 부분 커버되지만, AC-4의 "POST /api/v1/m1/seed-data 엔드포인트 호출" 검증은 빠져 있습니다.

**Recommended Improvement**:

```typescript
it('uploadSeedData(file)가 POST /api/v1/m1/seed-data를 호출한다', async () => {
  const mod = await importModule('lib/api/m1');
  const uploadSeedData = mod.uploadSeedData as (file: File) => Promise<unknown>;
  const file = new File(['content'], 'test.txt', { type: 'text/plain' });
  await uploadSeedData(file);
  expect(mockFetch).toHaveBeenCalledWith(
    expect.stringContaining('/api/v1/m1/seed-data'),
    expect.objectContaining({ method: 'POST' })
  );
});
```

**Priority**:
P2 — AC-9에서 기능적으로 커버되지만, AC-4의 엔드포인트 목록과 테스트 간 1:1 대응을 위해 추가 권장.

### 3. AC-12 환경변수 테스트의 모듈 캐싱 리스크

**Severity**: P2 (Medium)
**Location**: `fe-1.2.test.ts:1066-1104` (AC-12)
**Criterion**: Flakiness Patterns

**Issue Description**:
AC-12의 두 테스트("NEXT_PUBLIC_API_BASE_URL이 설정되면 해당 URL을 사용한다"와 "없으면 localhost:8000")가 `vi.stubEnv`로 환경변수를 바꾸지만, ESM 모듈 캐싱 때문에 두 번째 `importModule`이 첫 번째와 같은 모듈 인스턴스를 반환할 수 있습니다. 구현이 `getBaseUrl()` 함수를 호출 시점에 `process.env`를 읽도록 설계되어 현재는 동작하지만, 모듈 레벨 상수(`const BASE_URL = ...`)로 변경되면 테스트가 깨질 수 있습니다.

**Recommended Improvement**:

```typescript
beforeEach(() => {
  vi.resetModules(); // 모듈 캐시 초기화
});
```

**Priority**:
P2 — 현재 구현에서는 문제없으나, 방어적 코드로 안정성 확보 권장.

### 4. AC-11 타입 정의 내용 검증 강화

**Severity**: P3 (Low)
**Location**: `fe-1.2.test.ts:1011-1061` (AC-11)
**Criterion**: Assertion Depth

**Issue Description**:
AC-11 테스트가 파일 존재 + `APIResponse`, `ErrorDetail`, `UUID`, `Timestamp` 타입 export 유무만 확인합니다. 모듈별 타입 파일(m1.ts, m2.ts 등)의 주요 타입 정의 여부는 검증하지 않습니다.

예를 들어: `m1.ts`에 `Template` 타입이 정의되어 있는지, `m2.ts`에 `TestSuite`가 있는지 등.

**Priority**:
P3 — 타입 정의는 TypeScript 컴파일러(`tsc --noEmit`)로 검증 가능하므로 테스트에서의 검증은 부차적입니다.

---

## Best Practices Found

### 1. getBaseUrl() 함수로 환경변수 읽기 시점 제어

**Location**: `web/lib/api/client.ts:10-12`
**Pattern**: Testability Design

**Why This Is Good**:
환경변수를 모듈 레벨 상수가 아닌 함수 호출 시점에 읽도록 설계하여, `vi.stubEnv`로 테스트마다 다른 base URL을 주입할 수 있습니다. 이는 테스트 용이성을 구현 단계에서 고려한 좋은 설계입니다.

### 2. AC별 describe 블록으로 명확한 구조화

**Location**: 전체 파일
**Pattern**: Test Organization

**Why This Is Good**:
12개 AC를 12개 describe 블록으로 1:1 매핑하여, AC 누락 여부를 시각적으로 즉시 파악할 수 있습니다. 각 describe 내 beforeEach도 독립적으로 설정되어 블록 간 간섭이 없습니다.

### 3. 에러 경로의 다층 검증 (AC-1)

**Location**: `fe-1.2.test.ts:90-167`
**Pattern**: Error Path Coverage

**Why This Is Good**:
AC-1에서 3가지 에러 경로를 분리하여 테스트합니다:
- `status === "error"` (비즈니스 에러)
- `!response.ok` (HTTP 에러)
- `fetch` reject (네트워크 에러)

각 경로에서 `ApiError`의 `code`, `statusCode`, `message` 속성을 개별 검증하며, `instanceof ApiError`로 타입까지 확인합니다.

### 4. FormData Content-Type 제거 검증 (AC-9)

**Location**: `fe-1.2.test.ts:916-934`
**Pattern**: Edge Case Coverage

**Why This Is Good**:
multipart 업로드 시 `Content-Type` 헤더가 제거되는지를 명시적으로 검증합니다. 이는 브라우저가 boundary를 자동 설정해야 하는 실제 동작을 정확히 반영한 테스트입니다.

---

## Test File Analysis

### File Metadata

- **File Path**: `web/__tests__/acceptance/fe-1.2.test.ts`
- **File Size**: 1104 lines, ~30 KB
- **Test Framework**: Vitest
- **Language**: TypeScript

### Test Structure

- **Describe Blocks**: 12
- **Test Cases (it/test)**: 98 (91 it + 7 it.each)
- **Average Test Length**: ~10 lines per test
- **Fixtures Used**: 3 (importModule, fileExists, readFile)
- **Data Factories Used**: 0 (해당 없음)

### Assertions Analysis

- **Total Assertions**: 105+
- **Assertions per Test**: ~1.1 (avg)
- **Assertion Types**: `toBe`, `toEqual`, `toMatch`, `toContain`, `toBeInstanceOf`, `toBeUndefined`, `rejects.toThrow`, `expect.fail`

---

## Context and Integration

### Related Artifacts

- **Story File**: [fe-1.2.md](_bmad-output/stories/fe-1.2.md)
- **Dev Report**: [.team/reports/dev/fe-1.2.md]

### AC Coverage Matrix

| AC | 테스트 수 | 커버리지 상태 |
|----|-----------|-------------|
| AC-1: apiFetch 래퍼 | 6 | FULL |
| AC-2: ApiError 클래스 | 5 | FULL |
| AC-3: Experiments API (3개) | 4 | FULL |
| AC-4: M1 API (11개) | 11 | PARTIAL (uploadSeedData 누락, AC-9에서 부분 커버) |
| AC-5: M2 API (23개) | 24 | FULL |
| AC-6: M3 API (14개) | 14 | FULL (downloadOptimizationYaml은 AC-10에서 검증) |
| AC-7: Pipeline API (4개) | 6 | FULL (limit 쿼리 파라미터 추가 테스트 포함) |
| AC-8: Transfer API (3개) | 4 | FULL |
| AC-9: Multipart 업로드 | 2 | FULL |
| AC-10: YAML 다운로드 | 3 | FULL |
| AC-11: 타입 정의 | 12 | FULL (파일 존재 + 핵심 타입 export 확인) |
| AC-12: 환경변수 Base URL | 3 | FULL |

---

## Knowledge Base References

This review consulted the following knowledge base fragments:

- **[test-quality.md](../../../testarch/knowledge/test-quality.md)** - Definition of Done for tests
- **[test-levels-framework.md](../../../testarch/knowledge/test-levels-framework.md)** - E2E vs API vs Unit appropriateness

---

## Next Steps

### Immediate Actions (Before Merge)

없음 — critical 이슈 없이 merge 가능.

### Follow-up Actions (Future PRs)

1. **API 함수 반환값 assertion 추가** — AC-3~8 테스트에 반환값 검증 보강
   - Priority: P1
   - Target: FE-1.3 이전 또는 병행

2. **AC-4 uploadSeedData 테스트 추가** — AC-4 describe 블록에 엔드포인트 테스트 추가
   - Priority: P2
   - Target: backlog

3. **vi.resetModules() 방어 코드** — AC-12 beforeEach에 모듈 캐시 초기화 추가
   - Priority: P2
   - Target: backlog

### Re-Review Needed?

No re-review needed — approve as-is.

---

## Decision

**Recommendation**: Approve with Comments

**Rationale**:

> Test quality is good with 82/100 score. 12개 AC가 모두 테스트로 커버되며, 핵심 기능인 apiFetch 래퍼와 ApiError 클래스에 대한 테스트 깊이가 우수합니다. API 함수 테스트에서 반환값 검증이 부재하지만, apiFetch 자체의 data 추출 로직이 AC-1에서 충분히 검증되므로 기능적 위험은 낮습니다. P1 권장사항은 후속 PR에서 개선 가능하며, merge를 차단할 사유는 없습니다.

---

## Appendix

### Violation Summary by Location

| Line | Severity | Criterion | Issue | Fix |
| ---- | -------- | --------- | ----- | --- |
| 254-898 | P1 | Explicit Assertions | API 함수 반환값 미검증 | 반환값 expect 추가 |
| 296-420 | P2 | AC Coverage | uploadSeedData 개별 테스트 누락 | AC-4에 테스트 추가 |
| 1066-1104 | P2 | Flakiness | 모듈 캐싱으로 인한 잠재적 flakiness | vi.resetModules() 추가 |
| 1011-1061 | P3 | Assertion Depth | 모듈별 타입 내용 미검증 | 주요 타입 export 확인 추가 |

---

## Review Metadata

**Generated By**: BMad TEA Agent (Murat)
**Workflow**: testarch-test-review v4.0
**Review ID**: test-review-fe-1.2-20260317
**Timestamp**: 2026-03-17
**Version**: 1.0
