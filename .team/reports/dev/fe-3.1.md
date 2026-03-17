# Dev Report: FE-3.1

## 구현 결과

### 생성/수정 파일 목록
| 파일 | 변경 유형 | Task |
|------|----------|------|
| `web/lib/store/m1Store.ts` | 신규 생성 | 1 |
| `web/lib/types/m1.ts` | 수정 (is_default 필드 추가) | 1 |
| `web/components/m1/ExperimentSelector.tsx` | 신규 생성 | 2 |
| `web/components/m1/TemplateManager.tsx` | 신규 생성 | 3 |
| `web/lib/utils/formatters.ts` | 신규 생성 | 3 |
| `web/app/data-generation/page.tsx` | 수정 (빈 껍데기 → 실제 페이지) | 4 |
| `web/components/common/LoadingSpinner.tsx` | 수정 (role="status" 추가) | 2 |
| `web/vitest.setup.tsx` | 수정 (m1Store afterEach 초기화 추가) | - |

### AC별 구현 상태
| AC | 상태 | 비고 |
|----|------|------|
| AC-1: 실험 생성 | 완료 | useMutation + mountedRef guard |
| AC-2: 실험 선택 | 완료 | HTML select + m1Store 연동 |
| AC-3: 템플릿 목록 | 완료 | DataTable + is_default 컬럼 |
| AC-4: 템플릿 생성 | 완료 | Dialog 생성모드 |
| AC-5: 템플릿 수정 | 완료 | Dialog 수정모드 + 기존 데이터 채움 |
| AC-6: 템플릿 삭제 | 완료 | ConfirmDialog + loading prop |
| AC-7: m1Store | 완료 | Zustand create 패턴 |
| AC-8: 페이지 레이아웃 | 완료 | PageHeader + 조건부 TemplateManager |

## 품질 검사
- lint: 에러 0건 (경고 5건 — 테스트 파일의 미사용 변수, 구현 무관)
- tsc: 구현 파일 에러 0건
- build: 성공

## 테스트 결과
- 인수 테스트: 49/49 통과
- FE-2.1 리그레션: 40/40 통과 (리그레션 없음)

## 자기 검증
- [x] Task 1~4 순서대로 구현 완료
- [x] mountedRef guard: ExperimentSelector(createMutation), TemplateManager(saveMutation, deleteMutation) 모두 적용
- [x] 기존 API 함수/공통 컴포넌트/훅 재구현 없이 import만 사용
- [x] 템플릿은 전역 리소스 — queryKey: ["templates"]
- [x] formatters.ts 신규 생성 (formatDate 함수)
- [x] Template 타입에 is_default?: boolean 추가

## 특이사항
1. **LoadingSpinner에 role="status" 추가**: 인수 테스트에서 `screen.getByRole('status')`로 로딩 상태를 확인하는데, 기존 LoadingSpinner에 role 속성이 없었음. WAI-ARIA 접근성 패턴에도 부합하므로 공통 컴포넌트에 직접 추가
2. **vitest.setup.tsx에 m1Store 초기화 추가**: Zustand 싱글턴 특성상 테스트 간 상태가 공유됨. dashboardStore 초기화 패턴에 맞춰 m1Store도 afterEach에서 초기화 추가
3. **DataTable 타입 호환성**: DataTable<T extends Record<string, unknown>> 제네릭으로 인해 Template 타입 직접 전달 시 타입 에러 발생. columns의 render에서 Record<string, unknown>으로 받고 내부에서 Template로 캐스팅하는 방식으로 해결
