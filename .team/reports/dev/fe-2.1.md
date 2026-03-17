# FE-2.1 파이프라인 대시보드 — 구현 보고서

**일시:** 2026-03-17
**Agent:** Claude Opus 4.6 (1M context)
**상태:** review

---

## 구현 요약

M1->M2->M3 파이프라인을 트리거하고 실시간 모니터링하는 대시보드 페이지 구현 완료.

### 생성/수정 파일 (7건)

| 파일 | 상태 | 설명 |
|------|------|------|
| `web/lib/store/dashboardStore.ts` | 신규 | Zustand 스토어 (currentRunId 관리) |
| `web/components/dashboard/PipelineTriggerCard.tsx` | 신규 | 실험 선택 + 파이프라인 실행 버튼 |
| `web/components/dashboard/PipelineStatusCard.tsx` | 신규 | 실시간 상태 모니터링 + 재실행 |
| `web/components/dashboard/RecentRunsList.tsx` | 신규 | 최근 실행 목록 카드 |
| `web/app/dashboard/page.tsx` | 수정 | 빈 껍데기 -> 3개 컴포넌트 조합 |
| `web/vitest.config.ts` | 수정 | testTimeout 15초 추가 |
| `web/vitest.setup.tsx` | 수정 | 테스트 간 store 초기화 |

### AC 충족 현황

| AC | 설명 | 상태 |
|----|------|------|
| AC-1 | PipelineTriggerCard 파이프라인 트리거 | 충족 (8 tests) |
| AC-2 | PipelineStatusCard 실시간 상태 모니터링 | 충족 (8 tests) |
| AC-3 | 재실행 기능 | 충족 (4 tests) |
| AC-4 | RecentRunsList 최근 실행 목록 | 충족 (6 tests) |
| AC-5 | dashboardStore 상태 관리 | 충족 (4 tests) |
| AC-6 | UI 반응성 + 에러 처리 | 충족 (5 tests) |
| 파일 존재 | 5개 파일 존재 확인 | 충족 (5 tests) |

### 품질 검사 결과

| 항목 | 결과 |
|------|------|
| 인수 테스트 | 40/40 통과 |
| 전체 테스트 | 280/280 통과 (리그레션 0) |
| ESLint | 0 errors, 4 warnings (모두 테스트 파일) |
| 빌드 | 성공 |

---

## 기술 결정

### HTML select 사용 (shadcn/ui Select 미사용)
- 인수 테스트가 `getByRole('combobox')`와 `fireEvent.change`를 기대
- HTML `<select>`는 기본적으로 combobox role을 가지며 change 이벤트 호환
- shadcn/ui Select는 Radix UI 기반으로 role과 이벤트 패턴이 다름

### Mount Guard 패턴 (PipelineTriggerCard)
- TanStack Query v5의 mutation onSuccess는 컴포넌트 unmount 후에도 실행 가능
- Zustand store 업데이트는 React state가 아니므로 unmount guard가 필요
- `mountedRef`를 사용하여 unmount 후 store/toast 업데이트 방지

### Toast Ref 패턴 (PipelineStatusCard)
- `useToast()`는 매 렌더마다 새 객체를 반환
- React 19에서 render 중 ref 쓰기 금지 -> `useEffect`로 toastRef 업데이트
- useEffect deps에서 toast 제외하여 불필요한 재실행 방지

### 테스트 설정 변경
- `testTimeout: 15000` — usePipelinePoller의 5초 refetchInterval 대응
- `afterEach`에서 dashboardStore/toastStore 초기화 — 테스트 간 상태 격리
