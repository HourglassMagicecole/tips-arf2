# PLAN: Streamlit → Next.js 프론트엔드 전환

> Maintenance Epic 8 | 2026-03-17

## 목표

기존 Streamlit 프론트엔드를 Next.js로 교체하여 UX를 개선한다.
- 기존 `frontend/` 디렉토리는 수정하지 않음
- 새 디렉토리 `web/`에 Next.js 앱 생성
- 백엔드(FastAPI) 수정 없음 — 기존 REST API 그대로 호출

---

## 기술 스택

| 항목 | 선택 | 이유 |
|------|------|------|
| 프레임워크 | Next.js (App Router) | React 기반, 파일 시스템 라우팅 |
| UI 라이브러리 | shadcn/ui + Tailwind CSS | 가볍고 커스터마이징 용이 |
| 차트 | recharts | React 네이티브, 가벼움 |
| 상태 관리 | Zustand | `st.session_state`와 개념 유사, 보일러플레이트 적음 |
| 서버 상태 | TanStack Query (React Query) | 폴링, 캐싱, 에러 핸들링 내장 |
| 폼 관리 | React Hook Form + Zod | 유효성 검증 통합 |
| 스타일 | 라이트 모드 | 사용자 요청 |
| 언어 | TypeScript | 타입 안전성 |

---

## 아키텍처

### 접근 방식: 클라이언트 중심 SPA

FastAPI가 모든 데이터 API를 제공하므로, Next.js 서버 사이드 렌더링은 최소화.
`app/*/page.tsx`는 레이아웃 조합만 담당하고, 데이터 페칭과 UI 로직은 클라이언트 컴포넌트에서 TanStack Query로 처리.

### 디렉토리 구조

```
web/
├── app/                          # Next.js App Router 페이지
│   ├── layout.tsx                # 루트 레이아웃 (사이드바 + 메인 영역)
│   ├── page.tsx                  # 홈 → /dashboard 리다이렉트
│   ├── dashboard/
│   │   └── page.tsx              # 파이프라인 대시보드
│   ├── data-generation/
│   │   └── page.tsx              # M1 합성데이터 생성
│   ├── test-evaluation/
│   │   └── page.tsx              # M2 테스트 평가
│   ├── optimization/
│   │   └── page.tsx              # M3 최적화
│   └── experiments/
│       └── page.tsx              # 실험/TestSuite 관리
├── components/
│   ├── layout/                   # 레이아웃 컴포넌트
│   │   ├── Sidebar.tsx           # 사이드바 네비게이션
│   │   ├── Breadcrumb.tsx        # 경로 표시
│   │   └── PageHeader.tsx        # 페이지 제목 + 설명
│   ├── common/                   # 공통 UI 컴포넌트
│   │   ├── StatusBadge.tsx       # 상태 배지 (running/success/failed)
│   │   ├── ProgressBar.tsx       # 진행률 바
│   │   ├── ErrorAlert.tsx        # 에러 알림
│   │   ├── LoadingSpinner.tsx    # 로딩 표시
│   │   ├── ConfirmDialog.tsx     # 삭제 확인 다이얼로그
│   │   ├── DataTable.tsx         # 데이터 테이블 (정렬/페이지네이션)
│   │   └── EmptyState.tsx        # 데이터 없음 안내
│   ├── dashboard/                # 대시보드 전용
│   │   ├── PipelineTriggerCard.tsx
│   │   ├── PipelineStatusCard.tsx
│   │   └── RecentRunsList.tsx
│   ├── m1/                       # M1 전용
│   │   ├── ExperimentSelector.tsx
│   │   ├── TemplateManager.tsx
│   │   ├── SeedDataUploader.tsx
│   │   ├── GenerationForm.tsx
│   │   ├── TestCasesTable.tsx
│   │   └── BenchmarkPanel.tsx
│   ├── m2/                       # M2 전용
│   │   ├── SuiteSelector.tsx
│   │   ├── ExpertEvalTab.tsx
│   │   ├── AutoEvalTab.tsx
│   │   ├── RedTeamTab.tsx
│   │   ├── MetricCharts.tsx
│   │   └── ConfigManager.tsx
│   ├── m3/                       # M3 전용
│   │   ├── PipelineConfigForm.tsx
│   │   ├── NodeSettingsPanel.tsx
│   │   ├── OptimizationRunner.tsx
│   │   ├── TrialProgressChart.tsx
│   │   ├── ResultsDashboard.tsx
│   │   └── ConfigManager.tsx
│   └── experiments/              # 실험 관리 전용
│       ├── ExperimentList.tsx
│       └── TestSuiteList.tsx
├── lib/
│   ├── api/                      # API 클라이언트
│   │   ├── client.ts             # apiFetch<T>() 래퍼 + ApiError
│   │   ├── experiments.ts        # 실험 API
│   │   ├── m1.ts                 # M1 API
│   │   ├── m2.ts                 # M2 API
│   │   ├── m3.ts                 # M3 API
│   │   ├── pipeline.ts           # 파이프라인 API
│   │   └── transfer.ts           # 모듈 간 전달 API
│   ├── hooks/                    # 커스텀 훅
│   │   ├── usePipelinePoller.ts  # 파이프라인 상태 폴링 (5초)
│   │   ├── useTaskPoller.ts      # 비동기 작업 폴링 (2초)
│   │   ├── useOptimizationPoller.ts # 최적화 폴링 (3초)
│   │   └── useToast.ts           # 토스트 알림
│   ├── store/                    # Zustand 스토어
│   │   ├── dashboardStore.ts     # 대시보드 상태
│   │   ├── m1Store.ts            # M1 상태
│   │   ├── m2Store.ts            # M2 상태
│   │   └── m3Store.ts            # M3 상태
│   ├── types/                    # TypeScript 타입
│   │   ├── api.ts                # APIResponse<T>, ApiError
│   │   ├── common.ts             # 공통 타입
│   │   ├── experiments.ts        # 실험 타입
│   │   ├── m1.ts                 # M1 타입
│   │   ├── m2.ts                 # M2 타입
│   │   ├── m3.ts                 # M3 타입
│   │   └── pipeline.ts           # 파이프라인 타입
│   └── utils/                    # 유틸리티
│       ├── formatters.ts         # 날짜, 숫자 포매터
│       └── m3ConfigUtils.ts      # M3 설정 변환 (기존 Python 11개 함수 이식)
├── package.json
├── tsconfig.json
├── tailwind.config.ts
├── next.config.ts
└── .env.local.example
```

### Streamlit → Next.js 패턴 대응

| Streamlit 패턴 | Next.js 대응 |
|----------------|-------------|
| `_BaseApiClient._handle_response()` | `lib/api/client.ts`의 `apiFetch<T>()` |
| `M1ApiClient` 클래스 | `lib/api/m1.ts` 함수 객체 |
| `st.session_state["key"]` | Zustand 스토어 |
| `time.sleep(5) + st.rerun()` | `useQuery({ refetchInterval: 5000 })` |
| `@st.fragment(run_every=2)` | 컴포넌트 단위 `useQuery` 폴링 |
| `st.spinner` | `LoadingSpinner` 컴포넌트 |
| `st.success()` / `st.error()` | `useToast()` 훅 |
| `st.data_editor` | DataTable + 편집 가능 셀 |
| `st.plotly_chart` | recharts `<BarChart>`, `<RadarChart>` 등 |
| `st.expander` | shadcn/ui `<Accordion>` |
| `st.tabs` | shadcn/ui `<Tabs>` |
| `st.metric` | 커스텀 `MetricCard` 컴포넌트 |
| `st.download_button` | `<a href={blobUrl} download>` |
| `st.file_uploader` | `<input type="file">` + FormData |

### 주요 데이터 흐름

**파이프라인 실행**:
```
실행 버튼 → pipelineApi.trigger() → { pipeline_run_id }
  → dashboardStore.setCurrentRunId()
  → usePipelinePoller(5초) 활성화
  → PipelineStatusCard 렌더링
  → completed/failed → 폴링 중단 + 토스트
```

**M2 비동기 평가**:
```
메트릭 선택 + 실행 → m2Api.evaluateAsync() → { task_id, evaluation_run_id }
  → useTaskPoller(2초) 활성화
  → ProgressBar 업데이트
  → completed → m2Api.getEvaluationRun() → 결과 차트/테이블 표시
```

**M3 최적화**:
```
설정 구성 + 실행 → m3Api.startOptimization() → { task_id }
  → useOptimizationPoller(3초) 활성화
  → TrialProgressChart 실시간 갱신
  → completed → m3Api.getReport() → ResultsDashboard 표시
```

### 구현 주의사항

1. **multipart 파일 업로드**: `apiFetch` 호출 시 `Content-Type` 헤더 명시 금지. FormData를 body로 전달하면 브라우저가 자동 설정
2. **YAML 다운로드**: `apiFetch`는 `response.json()` 호출하므로 바이너리 응답에 사용 불가. 별도 `downloadOptimizationYaml()` 함수에서 `response.blob()` 직접 호출
3. **환경변수**: `NEXT_PUBLIC_API_BASE_URL` — 브라우저에서 접근해야 하므로 `NEXT_PUBLIC_` 접두사 필수
4. **난이도 분포 합계**: Zod `.refine()`에서 부동소수점 오차 고려 — `Math.abs(sum - 1.0) < 0.01`
5. **폴링 중단**: `refetchInterval` 콜백에서 `data?.status` optional chaining 필수 (초기 undefined 대응)

---

## Epic/Story 분해

### Epic FE-1: 프로젝트 기반 + 공통 컴포넌트

> Next.js 프로젝트 초기화, 레이아웃, 공통 컴포넌트, API 클라이언트 기반

#### Story FE-1.1: 프로젝트 초기화 + 레이아웃

**범위**: Next.js 프로젝트 생성, shadcn/ui 설정, 루트 레이아웃(사이드바 + 메인), TanStack Query Provider

**AC**:
- `web/` 디렉토리에 Next.js 앱이 `npm run dev`로 실행됨
- shadcn/ui + Tailwind CSS 설정 완료
- 사이드바 네비게이션 (5개 메뉴) + 브레드크럼 표시
- TanStack Query Provider + Zustand 설정
- `.env.local.example`에 `NEXT_PUBLIC_API_BASE_URL` 포함

**파일**: `web/package.json`, `tsconfig.json`, `tailwind.config.ts`, `next.config.ts`, `.env.local.example`, `app/layout.tsx`, `app/page.tsx`, `components/layout/Sidebar.tsx`, `Breadcrumb.tsx`, `PageHeader.tsx`

#### Story FE-1.2: API 클라이언트 + 타입 정의

**범위**: `apiFetch<T>()` 래퍼, 모듈별 API 함수, TypeScript 타입 정의

**AC**:
- `apiFetch<T>()`가 `APIResponse<T>` 파싱, 에러 시 `ApiError` throw
- 모듈별 API 함수 (experiments, m1, m2, m3, pipeline, transfer) — 기존 55개 엔드포인트 대응
- `ApiError` 클래스에 `code`, `message`, `statusCode` 포함
- multipart 업로드 시 Content-Type 자동 처리
- YAML 다운로드용 별도 함수

**파일**: `lib/api/client.ts`, `experiments.ts`, `m1.ts`, `m2.ts`, `m3.ts`, `pipeline.ts`, `transfer.ts`, `lib/types/*.ts`

#### Story FE-1.3: 공통 UI 컴포넌트 + 훅

**범위**: StatusBadge, ProgressBar, ErrorAlert, LoadingSpinner, ConfirmDialog, DataTable, EmptyState, 폴링 훅, 토스트

**AC**:
- 7개 공통 컴포넌트 구현 (storybook 없이 페이지에서 직접 검증)
- `usePipelinePoller`, `useTaskPoller`, `useOptimizationPoller` 훅 — TanStack Query 기반
- `useToast` 훅 — 성공/에러/정보 알림
- 라이트 모드 테마 적용

**파일**: `components/common/*.tsx`, `lib/hooks/*.ts`

---

### Epic FE-2: 대시보드 페이지

#### Story FE-2.1: 파이프라인 대시보드

**범위**: 파이프라인 트리거, 실시간 상태 모니터링, 최근 실행 목록

**AC**:
- 실험 ID 입력 + 실행 버튼으로 파이프라인 트리거
- M1/M2/M3 진행률을 개별 프로그레스 바로 표시
- 5초 간격 자동 폴링, 완료/실패 시 자동 중단 + 토스트
- 실패 시 재실행 버튼 표시
- 최근 실행 목록 (최대 10건) 카드 형태로 표시
- 실행 중에도 UI가 반응함 (블로킹 없음)

**파일**: `app/dashboard/page.tsx`, `components/dashboard/PipelineTriggerCard.tsx`, `PipelineStatusCard.tsx`, `RecentRunsList.tsx`, `lib/store/dashboardStore.ts`

---

### Epic FE-3: 데이터 생성 (M1) 페이지

#### Story FE-3.1: 실험 + 템플릿 관리

**범위**: 실험 생성/선택, Agent 유형(템플릿) CRUD

**AC**:
- 실험 생성 (이름 입력 + 생성 버튼)
- 실험 선택 드롭다운 (ID + 이름 표시)
- 템플릿 목록 테이블 (이름, Agent 유형, 기본 여부)
- 템플릿 생성/수정/삭제 — 삭제 시 확인 다이얼로그
- 선택된 실험 ID가 Zustand 스토어에 저장되어 다른 탭에서도 유지

**파일**: `app/data-generation/page.tsx`, `components/m1/ExperimentSelector.tsx`, `TemplateManager.tsx`, `lib/store/m1Store.ts`

#### Story FE-3.2: 데이터 생성 + 결과 테이블

**범위**: 시드 데이터 업로드, 생성 폼, 테스트케이스 테이블 (골드 레이블 편집), 벤치마크, M2 전달

**AC**:
- 파일 드래그앤드롭 업로드 (txt/pdf/md/json), 중복 방지
- 생성 폼: Agent 유형/도메인/언어 선택, 난이도 분포 슬라이더 (합계 100% 검증), 질문 수
- 생성 결과 테이블 — 골드 레이블 인라인 편집 가능
- 골드 레이블 CSV/JSON 일괄 업로드
- 벤치마크 실행 → Confusion Matrix 차트 (recharts) + 비교 테이블
- "M2로 전달" 버튼 → 성공 토스트

**파일**: `components/m1/SeedDataUploader.tsx`, `GenerationForm.tsx`, `TestCasesTable.tsx`, `BenchmarkPanel.tsx`

---

### Epic FE-4: 테스트 평가 (M2) 페이지

#### Story FE-4.1: Suite 선택 + 자동 평가 탭

**범위**: TestSuite 선택, 메트릭 선택, 비동기 평가 실행/폴링, 결과 차트/테이블

**AC**:
- TestSuite 드롭다운 선택
- 메트릭 체크박스 (Retrieval/Generation/Security 카테고리별 그룹)
- 비동기 평가 실행 → 2초 폴링 → ProgressBar
- 완료 시: 바 차트 + 레이더 차트 (recharts) + 케이스별 결과 테이블
- CSV/JSON 다운로드 버튼
- "M3로 전달" 버튼

**파일**: `app/test-evaluation/page.tsx`, `components/m2/SuiteSelector.tsx`, `AutoEvalTab.tsx`, `MetricCharts.tsx`, `lib/store/m2Store.ts`

#### Story FE-4.2: 전문가 평가 + RED팀 탭 + 설정 관리

**범위**: 전문가 평가 (케이스별 Pass/Fail), RED팀 보안 테스트, 설정 YAML 내보내기/불러오기/저장

**AC**:
- 전문가 평가: 케이스별 Agent 응답 표시 + Pass/Fail 버튼
- RED팀: 6개 카테고리 플러그인 체크박스 + 건수 + 전략 선택
- RED팀 비동기 실행 → 폴링 → 요약 통계 + 취약점 테이블 + 우선순위
- 설정 관리 3탭: YAML 내보내기 / 파일에서 불러오기 / S3 저장/목록/로드

**파일**: `components/m2/ExpertEvalTab.tsx`, `RedTeamTab.tsx`, `ConfigManager.tsx`

---

### Epic FE-5: 최적화 (M3) 페이지

#### Story FE-5.1: 파이프라인 설정 + 최적화 실행

**범위**: 파이프라인 노드별 동적 설정 폼, 메트릭 선택, 경로 입력, 최적화 실행/폴링

**AC**:
- 실험/TestSuite/M2 baseline 선택 → 경로 자동 채움
- 파이프라인 레지스트리 API에서 노드 목록 로드 → 노드별 아코디언 동적 생성
- 노드별: 포함 체크박스 + 모듈 멀티셀렉트 + 파라미터 후보 입력
- 평가 메트릭 + 기준 메트릭 선택
- 설정 YAML 내보내기/불러오기/저장 (3탭)
- 필수 경로 3개 입력
- 최적화 시작 → 3초 폴링 → Trial 진행 라인 차트 실시간 갱신

**파일**: `app/optimization/page.tsx`, `components/m3/PipelineConfigForm.tsx`, `NodeSettingsPanel.tsx`, `OptimizationRunner.tsx`, `TrialProgressChart.tsx`, `ConfigManager.tsx`, `lib/store/m3Store.ts`, `lib/utils/m3ConfigUtils.ts`

#### Story FE-5.2: 최적화 결과 대시보드

**범위**: 완료 후 결과 표시 — 요약 지표, Trial 비교, 약점 분석, YAML 다운로드

**AC**:
- 요약 MetricCard: 총 Trial / 최적 Trial / 개선율 / 소요 시간
- 메트릭별 개선 내역 테이블
- Trial 비교 테이블 + 메트릭별 바 차트 (2열 그리드)
- 약점 영역 + 제안 테스트케이스 테이블
- 최적 설정 YAML 다운로드 버튼

**파일**: `components/m3/ResultsDashboard.tsx`

---

### Epic FE-6: 실험 관리 페이지

#### Story FE-6.1: 실험/TestSuite 관리

**범위**: 실험 목록 + TestSuite 목록 조회/삭제

**AC**:
- 실험 목록 테이블 (이름, 생성일, TestSuite 수)
- 실험 삭제 — 확인 다이얼로그 (하위 데이터 전체 삭제 경고)
- 실험 선택 시 해당 TestSuite 목록 표시
- TestSuite 삭제 — 확인 다이얼로그
- 빈 상태 표시 (실험/Suite 없을 때)

**파일**: `app/experiments/page.tsx`, `components/experiments/ExperimentList.tsx`, `TestSuiteList.tsx`

---

### Epic FE-7: TTA 인증 대시보드

> 배경: TTA(한국정보통신기술협회) 인증 심사를 위해 6개 성능지표를 100회차 반복 측정하고, 결과를 시각화/리포트하는 전용 대시보드가 필요하다.

#### Story FE-7.1: 인증 성능지표 모니터링 대시보드

**범위**: 6개 TTA 성능지표 현황 + 측정 결과 추이 + 인증 리포트

**6개 성능지표**:

| 기술목표 | 평가 항목 | 단위 | 목표치 | 비중 | 모듈 |
|---------|----------|------|--------|------|------|
| 1 | 합성데이터 생성 소요 시간 | ms | < 300ms/건 | 10% | M1 |
| 1 | 합성데이터 검증 정확도 | F1 Score | ≥ 0.9 | 20% | M1 |
| 2 | 테스트프레임워크 처리 속도 | ms | < 300ms/건 | 10% | M2 |
| 2 | 테스트프레임워크 정확도 | Loss | ≤ 0.1 | 20% | M2 |
| 3 | LLM/RAG 최적화 처리 속도 | min | < 3min | 10% | M3 |
| 3 | LLM/RAG 최적화 개선도 | % | ≥ 5% | 30% | M3 |

**평가 환경**: vCPU 4, RAM 16G, GPU T4, AWS ml.g4dn.xlarge / 각 항목 100회차 반복

**AC**:
- 6개 지표 현황 카드: 현재 값 vs 목표치, 통과(초록)/미달(빨강) 배지, 비중(%) 표시
- 회차별 측정 결과 추이 차트 (recharts 라인 차트, 100회차 x축)
- 각 지표의 평균/최소/최대/표준편차 통계 테이블
- 종합 점수 계산 (비중 가중 평균) + 인증 통과 여부 판정
- 모듈별(M1/M2/M3) 탭 또는 섹션 분리
- 인증 리포트 다운로드 (JSON/CSV 형식, 심사자 제출용)
- 기존 파이프라인 실행 기능 통합 (FE-2.1의 트리거/상태 모니터링)

**컴포넌트 구조**:
- `app/dashboard/page.tsx` — 기존 대시보드에 인증 탭 추가 또는 별도 `/certification` 페이지
- `components/certification/MetricCard.tsx` — 개별 지표 카드 (값, 목표, 통과여부, 비중)
- `components/certification/MetricTrendChart.tsx` — 회차별 추이 라인 차트
- `components/certification/MetricStatsTable.tsx` — 통계 테이블
- `components/certification/CertificationSummary.tsx` — 종합 점수 + 통과 판정
- `components/certification/ReportDownload.tsx` — 리포트 다운로드

**백엔드 연동 고려사항**:
- 현재 백엔드에 인증 측정 결과를 저장/조회하는 API가 있는지 확인 필요
- 없다면 백엔드 API 추가가 선행되어야 함 (별도 백엔드 Story)
- 또는 프론트엔드에서 각 모듈 실행 시 시간/결과를 수집하여 로컬 저장

**의존성**: FE-1.3 (공통 컴포넌트), 백엔드 인증 측정 API (선행 필요 여부 확인)

---

## 의존성 순서

```
FE-1.1 (프로젝트 초기화)
  → FE-1.2 (API 클라이언트)
    → FE-1.3 (공통 컴포넌트)
      → FE-2.1, FE-3.1, FE-4.1, FE-5.1, FE-6.1 (병렬 가능)
         FE-3.1 → FE-3.2
         FE-4.1 → FE-4.2
         FE-5.1 → FE-5.2
      → FE-7.1 (FE-1.3 이후 병렬 가능, 백엔드 API 선행 확인)
```

## 총 규모

- **Epic**: 7개
- **Story**: 11개
- **생성 파일**: 약 75개
- **제거/수정 파일**: 0개 (기존 코드 미수정)
