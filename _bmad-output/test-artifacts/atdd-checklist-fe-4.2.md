---
stepsCompleted: ['step-01-preflight-and-context', 'step-02-generation-mode', 'step-03-test-strategy', 'step-04-generate-tests']
lastStep: 'step-04-generate-tests'
lastSaved: '2026-03-19'
inputDocuments:
  - '_bmad-output/stories/FE-4_2.md'
  - '_bmad-output/project-context.md'
  - 'web/__tests__/acceptance/fe-4.1.test.tsx'
  - 'web/lib/store/m2Store.ts'
  - 'web/lib/types/m2.ts'
  - 'web/lib/api/m2.ts'
  - 'web/app/test-evaluation/page.tsx'
---

# ATDD Checklist — FE-4.2 RED팀 보안 테스트 탭

## 1. Preflight

| 항목 | 상태 |
|------|------|
| Stack Detection | frontend (Next.js + Vitest + React Testing Library) |
| Story File | `_bmad-output/stories/FE-4_2.md` — AC 9개 |
| Test Framework | Vitest + jsdom + @testing-library/react |
| Existing Patterns | `web/__tests__/acceptance/fe-4.1.test.tsx` 패턴 준수 |

## 2. Generation Mode

**AI Generation** — AC가 명확하고 표준 UI 인터랙션 패턴이므로 브라우저 레코딩 불필요.

## 3. Test Strategy

| AC | 테스트 시나리오 | 레벨 | 우선순위 |
|-----|----------------|------|---------|
| AC-1 | 3개 탭 렌더링 | Component | P0 |
| AC-1 | 보안 탭 클릭 시 RedTeamTab 렌더링 | Component | P0 |
| AC-1 | 탭 전환 시 상태 유지 | Component | P0 |
| AC-2 | 6개 카테고리 표시 | Component | P0 |
| AC-2 | 기본 선택 3개 플러그인 | Component | P0 |
| AC-2 | 건수 입력 필드 토글 | Component | P1 |
| AC-2 | 선택 요약 텍스트 | Component | P1 |
| AC-3 | 전략 체크박스 미선택 초기 상태 | Component | P1 |
| AC-3 | 전략 선택 시 안내 텍스트 | Component | P1 |
| AC-4 | 실행 버튼 → API 호출 | Component | P0 |
| AC-4 | 실행 중 버튼 비활성화 | Component | P0 |
| AC-4 | 미선택 시 경고 토스트 | Component | P0 |
| AC-4 | API 실패 시 에러 토스트 | Component | P1 |
| AC-4 | categories 역매핑 검증 | Component | P0 |
| AC-5 | PENDING 라벨 | Component | P0 |
| AC-5 | PROGRESS 단계 라벨 | Component | P1 |
| AC-5 | SUCCESS 결과 저장 + 폴링 중단 | Component | P0 |
| AC-5 | FAILURE 에러 표시 | Component | P0 |
| AC-6 | 6개 요약 통계 카드 | Component | P1 |
| AC-6 | ms 포매팅 | Component | P1 |
| AC-6 | system_time_ms null fallback | Component | P2 |
| AC-7 | 카테고리 요약 테이블 컬럼 | Component | P1 |
| AC-7 | 실패율 계산 | Component | P1 |
| AC-8 | prioritize API 호출 | Component | P1 |
| AC-8 | 우선순위 성공 시 카드+테이블 | Component | P1 |
| AC-8 | 우선순위 실패 시 폴백 | Component | P1 |
| AC-8 | 심각도 색상 인디케이터 | Component | P2 |
| AC-9 | 결과 없으면 다운로드 비활성화 | Component | P2 |
| AC-9 | CSV/JSON 다운로드 동작 | Component | P2 |
| Edge | 실험 변경 시 결과 초기화 | Component | P1 |
| Edge | Suite 변경 시 결과 초기화 | Component | P1 |
| Edge | EmptyState 안내 메시지 | Component | P2 |

## 4. Generated Test File

**파일**: `web/__tests__/acceptance/fe-4.2.test.tsx`

| describe 블록 | 테스트 수 | AC |
|--------------|----------|-----|
| AC-1: 탭 추가 | 3 | AC-1 |
| AC-2: 플러그인 선택 UI | 4 | AC-2 |
| AC-3: 전략 선택 UI | 2 | AC-3 |
| AC-4: 비동기 실행 | 5 | AC-4 |
| AC-5: 폴링 | 4 | AC-5 |
| AC-6: 요약 통계 카드 | 3 | AC-6 |
| AC-7: 카테고리별 요약 테이블 | 2 | AC-7 |
| AC-8: 취약점 상세 + 우선순위 | 4 | AC-8 |
| AC-9: 결과 다운로드 | 3 | AC-9 |
| 엣지 케이스 | 3 | 복합 |
| **합계** | **33** | AC 1~9 |

## 5. TDD RED Phase

모든 테스트는 RED 상태(실패)로 작성되었다:
- `RedTeamTab` 컴포넌트가 아직 존재하지 않음
- `m2Store`에 RED팀 상태 필드(`redteamTaskId`, `isRedteamRunning`, `redteamResult`)가 아직 없음
- `m2 types`에 `AsyncRedteamRequest`, `RedteamResultData` 등 타입이 아직 없음
- `page.tsx`에 3번째 탭("보안 테스트")이 아직 없음

## 6. Implementation Checklist

Dev가 구현할 순서:
- [ ] Task 1: `m2Store.ts` RED팀 상태 확장
- [ ] Task 2: `m2.ts` 타입 추가
- [ ] Task 3: `m2.ts` API 함수 타입 변경
- [ ] Task 4: `RedTeamTab.tsx` 컴포넌트 구현
- [ ] Task 5: RED팀 폴링 훅 구현
- [ ] Task 6: 결과 표시 섹션 구현
- [ ] Task 7: `page.tsx` 탭 통합
