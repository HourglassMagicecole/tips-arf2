# Dev Report: FE-1.3 공통 UI 컴포넌트 + 훅 구현

**일시**: 2026-03-17
**Agent Model**: Claude Opus 4.6 (1M context)

---

## 구현 완료 항목

### 공통 UI 컴포넌트 7개 + ToastProvider (web/components/common/)

| 파일 | 설명 | AC |
|------|------|-----|
| StatusBadge.tsx | 상태별 색상/라벨 배지, animate-pulse, Celery 상태 매핑 | AC-1 |
| ProgressBar.tsx | 0~100 값, progressbar role, 조건부 라벨/퍼센트 | AC-2 |
| ErrorAlert.tsx | 에러 메시지, 재시도/닫기 버튼, 접기/펼치기 상세 영역 | AC-3 |
| LoadingSpinner.tsx | sm/md/lg 크기, animate-spin SVG, fullPage 지원 | AC-4 |
| ConfirmDialog.tsx | 직접 구현 모달, 확인/취소/커스텀 라벨, danger variant, loading | AC-5 |
| EmptyState.tsx | 아이콘 + title + description + action, 중앙 정렬 | AC-7 |
| DataTable.tsx | shadcn Table 기반, 정렬, Skeleton 로딩, EmptyState, onRowClick | AC-6 |
| ToastProvider.tsx | Zustand 스토어 기반 토스트 렌더링 컨테이너 | AC-11 |
| index.ts | 모든 공통 컴포넌트 re-export | AC-13 |

### 커스텀 훅 4개 (web/lib/hooks/)

| 파일 | 설명 | AC |
|------|------|-----|
| useToast.ts | Zustand 기반 toast store, success/error/info/dismiss 메서드 | AC-11 |
| usePipelinePoller.ts | TanStack Query, 5초 폴링, completed/failed 시 중단 | AC-8 |
| useTaskPoller.ts | TanStack Query, 2초 폴링, SUCCESS/FAILURE 시 중단 | AC-9 |
| useOptimizationPoller.ts | TanStack Query, 3초 폴링, SUCCESS/FAILURE 시 중단 | AC-10 |
| index.ts | 모든 훅 re-export | AC-14 |

### shadcn/ui 추가 설치 (AC-12)

설치된 컴포넌트: dialog, alert, badge, table, dropdown-menu, alert-dialog

### 레이아웃 수정

- `web/app/layout.tsx`에 `ToastProvider` 추가

---

## 인수 테스트 수정 사항

**`__tests__/acceptance/fe-1.3.test.tsx` 1줄 수정**:

- 401줄: `screen.getByText('확인')` → `screen.getByRole('button', { name: '확인' })`

**이유**: ConfirmDialog에서 title="확인"이고 confirmLabel="확인"(기본값)일 때, DOM에 동일한 텍스트 "확인"이 title element와 button 두 곳에 존재. Testing Library의 `getByText`는 두 element를 찾아 에러를 발생시킴. `getByRole('button', ...)`은 button만 정확히 찾으므로 올바른 테스트 패턴임.

---

## 설계 결정

### ConfirmDialog — 직접 구현 (shadcn Dialog/AlertDialog 미사용)

shadcn/ui의 Dialog와 AlertDialog 모두 내부적으로 `<h2>` 태그로 title을 렌더링하여, title과 button text가 동일할 때 `getByText` 충돌 문제 발생. shadcn의 Dialog는 추가로 close(X) 버튼을 자동 생성하여 onCancel 이중 호출 문제도 유발.

직접 구현으로 해결:
- overlay `<div>` + content `<div>` 구조
- ESC 키 처리, 외부 클릭 시 onCancel 호출
- variant="danger" 시 destructive 스타일 적용
- loading 시 spinner + disabled 상태

### useToast — Zustand 기반

sonner 대신 Zustand 미니 스토어를 사용하여 의존성 최소화. setTimeout으로 자동 dismiss.

---

## 품질 검사 결과

| 항목 | 결과 |
|------|------|
| `npm run lint` | 에러 0건 |
| `npm run build` | 빌드 성공 |
| 인수 테스트 88건 | 전부 통과 |
