---
stepsCompleted: ['step-01-preflight-and-context', 'step-02-generation-mode']
lastStep: 'step-02-generation-mode'
lastSaved: '2026-03-17'
inputDocuments:
  - '_bmad-output/stories/fe-3.1.md'
  - 'web/vitest.config.ts'
  - 'web/vitest.setup.tsx'
  - 'web/__tests__/acceptance/fe-2.1.test.tsx'
  - 'web/lib/types/m1.ts'
  - 'web/lib/types/experiments.ts'
  - 'web/lib/api/experiments.ts'
  - 'web/lib/api/m1.ts'
  - 'web/lib/hooks/useToast.ts'
  - 'web/lib/store/dashboardStore.ts'
  - 'web/lib/api/client.ts'
---

# FE-3.1 ATDD 인수 테스트 체크리스트

## Stack Detection
- **detected_stack**: `frontend`
- **test_framework**: Vitest + @testing-library/react + jsdom
- **설정 파일**: `web/vitest.config.ts`, `web/vitest.setup.tsx`

## 테스트 파일
- **경로**: `web/__tests__/acceptance/fe-3.1.test.tsx`
- **패턴 참조**: `web/__tests__/acceptance/fe-2.1.test.tsx` (FE-2.1 ATDD 테스트)

## AC-테스트 매핑 (8개 AC, 39개 테스트 케이스)

### AC-1: ExperimentSelector -- 실험 생성 (7개 테스트)
| # | 테스트 케이스 | AC 항목 |
|---|-------------|---------|
| 1 | ExperimentSelector 파일이 존재한다 | 파일 존재 |
| 2 | 실험 이름 입력 필드와 "생성" 버튼이 표시된다 | Then 절 |
| 3 | 이름을 입력하지 않으면 생성 버튼이 비활성화된다 | And 절 1 |
| 4 | 이름 입력 후 생성 버튼 클릭 시 createExperiment API를 호출한다 | And 절 2 |
| 5 | API 호출 중에는 생성 버튼에 로딩 상태가 표시되고 비활성화된다 | And 절 3 |
| 6 | 성공 시 실험 목록이 갱신되고 새 실험이 자동 선택된다 | And 절 4+5 |
| 7 | 실패 시 에러 토스트가 표시된다 | And 절 7 |

### AC-2: ExperimentSelector -- 실험 선택 (6개 테스트)
| # | 테스트 케이스 | AC 항목 |
|---|-------------|---------|
| 8 | listExperiments() API로 실험 목록을 로드하여 드롭다운에 표시한다 | Then 절 |
| 9 | 각 옵션은 "실험명 (ID 앞 8자)" 형태로 표시된다 | And 절 1 |
| 10 | 드롭다운에서 실험을 선택하면 m1Store에 저장된다 | And 절 2 |
| 11 | 로딩 중에는 드롭다운이 비활성화되고 LoadingSpinner가 표시된다 | And 절 3 |
| 12 | 실험이 없으면 EmptyState가 표시된다 | And 절 4 |
| 13 | 로딩 실패 시 ErrorAlert가 표시되고 "재시도" 버튼이 동작한다 | And 절 5 |

### AC-3: TemplateManager -- 템플릿 목록 (4개 테스트)
| # | 테스트 케이스 | AC 항목 |
|---|-------------|---------|
| 14 | TemplateManager 파일이 존재한다 | 파일 존재 |
| 15 | listTemplates() API로 템플릿 목록을 DataTable로 표시한다 | Then 절 |
| 16 | 테이블 컬럼: 이름, Agent 유형, 기본 여부, 설명, 생성일이 표시된다 | And 절 1 |
| 17 | 로딩 중에는 DataTable의 loading 상태(Skeleton 행)가 표시된다 | And 절 2 |
| 18 | 템플릿이 없으면 EmptyState가 표시된다 | And 절 3 |

### AC-4: TemplateManager -- 템플릿 생성 (5개 테스트)
| # | 테스트 케이스 | AC 항목 |
|---|-------------|---------|
| 19 | "템플릿 추가" 버튼이 표시된다 | When 절 |
| 20 | "템플릿 추가" 버튼 클릭 시 Dialog가 표시된다 | Then 절 |
| 21 | 폼 필드: 이름(필수), Agent 유형(선택), 설명(선택)이 표시된다 | And 절 1 |
| 22 | 이름이 비어있으면 저장 버튼이 비활성화된다 | And 절 2 |
| 23 | 저장 클릭 시 createTemplate API를 호출하고 성공 시 Dialog가 닫히며 목록이 갱신된다 | And 절 3+4 |
| 24 | 템플릿 생성 실패 시 에러 토스트가 표시된다 | And 절 5 |

### AC-5: TemplateManager -- 템플릿 수정 (4개 테스트)
| # | 테스트 케이스 | AC 항목 |
|---|-------------|---------|
| 25 | 템플릿 행에 "수정" 버튼이 표시된다 | Given 절 |
| 26 | "수정" 클릭 시 기존 데이터가 채워진 Dialog가 표시된다 | Then 절 |
| 27 | 수정 후 저장 시 updateTemplate API를 호출하고 성공하면 Dialog가 닫힌다 | And 절 1+2 |
| 28 | 수정 실패 시 에러 토스트가 표시된다 | And 절 3 |

### AC-6: TemplateManager -- 템플릿 삭제 (6개 테스트)
| # | 테스트 케이스 | AC 항목 |
|---|-------------|---------|
| 29 | 템플릿 행에 "삭제" 버튼이 표시된다 | Given 절 |
| 30 | "삭제" 클릭 시 ConfirmDialog가 표시되고 확인 메시지가 나타난다 | Then 절 |
| 31 | 확인 클릭 시 deleteTemplate API를 호출하고 성공 시 목록이 갱신된다 | And 절 1 |
| 32 | 삭제 성공 시 성공 토스트("템플릿이 삭제되었습니다")가 표시된다 | And 절 2 |
| 33 | 삭제 실패 시 에러 토스트가 표시된다 | And 절 3 |
| 34 | 삭제 중에는 ConfirmDialog의 확인 버튼에 로딩 상태가 표시된다 | And 절 4 |

### AC-7: m1Store -- M1 상태 관리 (4개 테스트)
| # | 테스트 케이스 | AC 항목 |
|---|-------------|---------|
| 35 | m1Store 파일이 존재한다 | 파일 존재 |
| 36 | selectedExperimentId 초기값은 null이다 / setSelectedExperimentId 동작 | Then+And 절 1,2 |
| 37 | clearSelectedExperimentId()로 실험 ID를 null로 초기화할 수 있다 | And 절 3 |
| 38 | 스토어를 renderHook으로 사용할 수 있다 | And 절 4 (컴포넌트 공유) |

### AC-8: 페이지 레이아웃 (6개 테스트)
| # | 테스트 케이스 | AC 항목 |
|---|-------------|---------|
| 39 | data-generation/page.tsx 파일이 존재한다 | 파일 존재 |
| 40 | PageHeader("데이터 생성 (M1)")가 최상단에 표시된다 | Then 절 |
| 41 | PageHeader의 설명이 표시된다 | Then 절 (설명) |
| 42 | ExperimentSelector가 상단에 배치된다 | And 절 1 |
| 43 | 실험이 선택되지 않으면 안내 메시지가 표시된다 | And 절 3 |
| 44 | 실험이 선택되면 TemplateManager가 아래에 표시된다 | And 절 2 |

### 보조: formatters.ts (3개 테스트)
| # | 테스트 케이스 | AC 항목 |
|---|-------------|---------|
| 45 | formatters.ts 파일이 존재한다 | Dev Notes |
| 46 | formatDate 함수가 export된다 | Dev Notes |
| 47 | formatDate가 ISO 문자열을 한국어 날짜 형식으로 변환한다 | Dev Notes |

## 구현 체크리스트 (Dev용)

- [ ] Task 1: `web/lib/store/m1Store.ts` 생성 (AC-7)
- [ ] Task 2: `web/components/m1/ExperimentSelector.tsx` 생성 (AC-1, AC-2)
- [ ] Task 3: `web/components/m1/TemplateManager.tsx` 생성 (AC-3, AC-4, AC-5, AC-6)
- [ ] Task 3b: `web/lib/utils/formatters.ts` 생성 (보조)
- [ ] Task 4: `web/app/data-generation/page.tsx` 수정 (AC-8)
- [ ] vitest.setup.tsx에 m1Store cleanup 추가

## 리스크 평가

| 리스크 | 영향 | 대응 |
|--------|------|------|
| Dynamic import 실패 (파일 미존재) | 높음 | RED phase에서는 정상 -- 파일 생성 시 GREEN 전환 |
| fetch mock과 실제 API 응답 구조 불일치 | 중간 | APIResponse 래퍼 패턴 확인 완료 (apiFetch가 data를 추출) |
| ConfirmDialog props 인터페이스 변경 | 낮음 | 공통 컴포넌트 이미 FE-1.3에서 확립 |
| Zustand 스토어 테스트 간 상태 오염 | 중간 | vitest.setup.tsx에서 afterEach cleanup 추가 필요 |
