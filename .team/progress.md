<!-- CHECKPOINT: 세션 복구 시 최우선 읽기 대상 -->
## 현재 체크포인트

| 항목 | 값 |
|------|-----|
| Phase | Maintenance |
| Epic | Maintenance Epic 9: 성능 평가 페이지별 분산 |
| Story | — |
| State | PROJECT_COMPLETE |
| Plan | — |
| Mode | auto |
| Status | Hotfix 8건 완료 (최근: M3 duration_seconds + task_received signal + UI 레이블) |
| Next Action | 대기 — 새 작업 요청 시 BUG_TRIAGE 또는 MAINT_EPIC |
| Updated | 2026-04-15 19:38 |

---

## Maintenance Notes
- triage recorded — severity: P1 — 사이드바 메뉴에서 대시보드 제거, 성능 평가 맨 위로 이동
Route: lightweight

- triage recorded — severity: P2 — 성능 평가를 M1/M2/M3 각 페이지에서 개별 진행하도록 분산 (2026-03-25)
P2 classification

- triage recorded — severity: P1 — M1/M2 성능 평가 라운드 재시도 기능 부재 (2026-03-27)
Route: lightweight

- triage recorded — severity: P1 — M2 pass/fail 판정 기준 변경: 4개 메트릭 평균 ≥ 0.7 + 메트릭 선택 고정 (2026-03-27)
Route: lightweight

- triage recorded — severity: P1 — M3 파이프라인 노드 설정 JSON 파일 업로드 기능 추가 (2026-03-31)
Route: lightweight

- triage recorded — severity: P1 — M3 AutoRAG subprocess OOM Kill (exit code=-9): capture_output=True가 대량 로그를 메모리 버퍼링 (2026-04-01)
Route: lightweight

- triage recorded — severity: P1 — test-agent OpenAI API gpt-5-nano 간헐적 500 에러, 재시도 로직 부재 (2026-04-02)
Route: lightweight

- triage recorded — severity: P1 — test-agent OpenAI API fallback 모델 전략 도입: 1차 모델 실패 시 gpt-5.4-nano로 전환 (2026-04-03)
Route: lightweight

- triage recorded — severity: P1 — M1/M2 성능 평가 자동 실행 기능 부재: 100회차 수동 클릭 필요 (2026-04-03)
Route: lightweight

- triage recorded — severity: P1 — Worker 매 task마다 AutoRAG/RAGAS import ~3초 소요, 사전 import로 최적화 필요 (2026-04-03)
Route: lightweight

- triage recorded — severity: P1 — M1/M2/M3 system_time 측정값이 Celery 보고 시간(succeeded in Xs)과 ~10ms 어긋남: `_time.monotonic()`을 task 함수 내부에서 잡아 직렬화/역직렬화 오버헤드 누락 (2026-04-15)
Route: full

- triage recorded — severity: P1 — M2 평가 실행 시 stale suite_id로 SUITE_NOT_FOUND: UI의 perfSuites 캐시가 DB 실제 상태와 불일치. 평가 직전 refetch+검증 + API 에러 시 자동 refetch 방어 (2026-04-15)
Route: lightweight

- triage recorded — severity: P1 — M3 trial.duration_seconds가 system overhead(~2s)만 저장되어 UI "파이프라인 실행 시간"이 실제 소요(Celery runtime ~58s)와 불일치. Celery task runtime 전체로 교체 (2026-04-15)
Route: lightweight

## 유지보수 백로그
- [x] 2026-03-25 M1 데이터 생성 페이지에 성능 측정 기능 추가 (생성 소요 시간, 검증 정확도) — 완료 (Story 9.1)
- [x] 2026-03-25 M2 테스트 평가 페이지에 성능 측정 기능 추가 (처리 속도, 정확도) — 완료 (Story 9.2)
- [x] 2026-03-25 M3 최적화 페이지에 성능 측정 기능 추가 — 불필요 (스킵)

---

## Phase 0: 기획

### Step 0.1: 리서치
- [x] 도메인/기술 리서치 (AutoRAG, RAGAS, Promptfoo) — 완료 2026-02-27

### Step 0.2: PRD 작성
- [x] PM이 SRS 기반 PRD 작성 — 완료 2026-02-27
- [x] QA 리뷰어 검증 — 조건부 Approved 2026-02-27

### Step 0.3: 아키텍처 설계
- [x] 아키텍트 설계 — 완료 2026-02-27
- [x] QA 리뷰어 검증 — 조건부 Approved 2026-02-27 (Critical 2건 수정 완료)

### Step 0.4: Epic/Story 분해
- [x] SM Epic/Story 작성 — 완료 2026-02-27 (5 Epic, 36 Stories, FR 40/40, 보류 9건 반영)
- [x] 외부 리뷰 2회 + 수정 완료 + 사용자 Approved — 2026-02-27

### Phase 0 완료 게이트
- [x] 리서치 보고서 ✓
- [x] PRD — 조건부 Approved (내부 QA) ✓
- [x] 아키텍처 — 조건부 Approved (내부 QA) ✓
- [x] Epic/Story — Approved (외부 리뷰 + 사용자) ✓
- [x] project-context.md 생성 — 2026-02-27 ✓
- [x] 프로젝트 CLAUDE.md 생성 + 사용자 확정 — 2026-02-27 ✓
- [x] **Phase 0 완료** — 2026-02-27

---

## Phase 1: 구현

### Epic 1: 프로젝트 셋업 & 코어 인프라 (8/8 Stories 완료)

#### Story 1.1: 프로젝트 뼈대 및 개발 환경 구성
- [x] Step 1: SM 스토리 파일 생성 → 외부 리뷰 1차 CR (4건) → 수정 → 2차 Approved — 2026-02-27
- [x] Step 1.5: TEA ATDD 인수 테스트 생성 — 테스트 파일 2건 (project_skeleton + docker_services) — 2026-02-27
- [x] Step 2: Dev(Amelia) 구현 완료 — 159/159 PASS, 약 50개 파일 생성, Docker 테스트 미실행(환경 제약) — 2026-02-27
- [x] Step 2.5: TEA 테스트 품질 검토 — Approve with Comments (88/100) — 2026-02-27
- [x] Step 3: 외부 코드 리뷰 — v1 CR (6건) → 3건 수정 → v2 Approved — 2026-02-27
- [x] Step 4: 코드 리뷰 수정 — 이슈 2,3,6 수정 완료 — 2026-02-27
- [x] AC-7 실환경 검증: Docker 6/6 PASS — 2026-02-27
- [x] **Story 1.1 완료 (done)** — 2026-02-27

#### Story 1.2: Pydantic Settings 및 FastAPI 앱 초기화
- [x] Step 1: SM 스토리 파일 생성 → 외부 리뷰 v1 CR(6건) → v2 CR(2건) → v3 CR(2건) → v4 CR(3건 거부) → 리더 Approved — 2026-02-28
- [x] Step 1.5: TEA ATDD 인수 테스트 생성 — 55개 테스트 (AC-1~5 + DI배선), 842줄, RED 상태 확인 — 2026-02-28
- [x] Step 2: Dev 구현 완료 — 263/265 PASS(Docker 2건 제외), 86.67% cov, Spot Check 수정 2건 — 2026-02-28
- [x] Step 2.5: TEA 테스트 품질 검토 — Approve with Comments (88/100), P3 권장 4건 — 2026-02-28
- [x] Step 3: 외부 코드 리뷰 — CR (H:2 M:6 L:1), 이슈 1,7 수용 / 나머지 거부·기록 — 2026-02-28
- [x] Step 4: 코드 리뷰 수정 — 이슈 1(로깅), 7(DI 테스트) 수정 → 리더 Approved — 2026-02-28
- [x] **Story 1.2 완료 (done)** — 2026-02-28

#### Story 1.3: 도메인 예외 계층 및 구조화 로깅 구성
- [x] Step 1: SM 스토리 파일 생성 → 외부 리뷰 v1 CR(3건: H2,M1) → 2건 수정 → v2 Approved — 2026-02-28
- [x] Step 1.5: TEA ATDD 인수 테스트 생성 — 50개 테스트 (AC-1~3 + DI배선), RED 상태 확인 — 2026-02-28
- [x] Step 2: Dev 구현 완료 — 418/418 PASS(Docker 제외), 92.36% cov, Spot Check 통과 — 2026-02-28
- [x] Step 2.5: TEA 테스트 품질 검토 — Approved (91/100), AC 4/4 Complete, P3 권장 3건 — 2026-02-28
- [x] Step 3: 외부 코드 리뷰 — CR (H:2 M:2 L:1), 이슈 1,4 수용 / 나머지 거부·기록 — 2026-02-28
- [x] Step 4: 코드 리뷰 수정 — 이슈 1(structlog stdlib 통합), 4(파일 로깅 테스트) 수정 → 리더 Approved — 2026-02-28
- [x] **Story 1.3 완료 (done)** — 2026-02-28

#### Story 1.4: 내부 표준 스키마 정의 (TestCase, EvaluationResult, OptimizationResult)
- [x] Step 1: SM 스토리 파일 생성 → 외부 리뷰 v1 CR(7건: H2,M3,L2) → 4건 수정 + 1건 거부 → v2 Approved — 2026-02-28
- [x] Step 1.5: TEA ATDD 인수 테스트 생성 — 66개 테스트 (AC-1~6), RED 상태 확인 — 2026-02-28
- [x] Step 2: Dev 구현 완료 — 577/577 PASS(Docker 제외), 95.71% cov, Spot Check 통과 — 2026-02-28
- [x] Step 2.5: TEA 테스트 품질 검토 — Approved (92/100), AC 6/6 Complete, P3 참고 2건 — 2026-02-28
- [x] Step 3: 외부 코드 리뷰 — Approved (체크리스트 8/8 PASS, L:2건 기록) — 2026-02-28
- [x] **Story 1.4 완료 (done)** — 2026-02-28

#### Story 1.5: PostgreSQL 데이터베이스 설정 및 기본 테이블 마이그레이션
- [x] Step 1: SM 스토리 파일 생성 → 외부 리뷰 v1 CR(7건: H3,M4) → 6건 수정 + 1건 거부 → v2 Approved — 2026-02-28
- [x] Step 1.5: TEA ATDD 인수 테스트 생성 — 76개 테스트 (AC-1~7 + DI배선), 933줄, RED 상태 확인 — 2026-02-28
- [x] Step 2: Dev 구현 완료 — 714 passed (Docker 제외), 95.60% cov, 인수 76/76, Spot Check 통과 — 2026-02-28
- [x] Step 2.5: TEA 테스트 품질 검토 — Approve with Comments (88/100), AC 7/7 Complete, P0/P1 없음, P2 권장 3건 — 2026-02-28
- [x] Step 3: 외부 코드 리뷰 — CR (H:1, M:1, L:1), 3건 모두 수용 → Step 4 수정 — 2026-02-28
- [x] Step 4: 코드 리뷰 수정 — 이슈 1(lifespan), 2(dispose guard), 3(테스트 후조건) 수정 → 리더 Approved — 2026-02-28
- [x] **Story 1.5 완료 (done)** — 2026-02-28

#### Story 1.6: S3 호환 스토리지 어댑터 구현
- [x] Step 1: SM 스토리 파일 생성 → 외부 리뷰 v1 CR(4건: H1,M2,L1) → 3건 수정 + 1건 거부 → 사용자 Approved — 2026-02-28
- [x] Step 1.5: TEA ATDD 인수 테스트 생성 — 69개 테스트 (AC-1~7 + DI배선), ~880줄, RED 상태 확인 — 2026-02-28
- [x] Step 2: Dev 구현 완료 — 836 passed (Docker 제외), 95.14% cov, 인수 69/69, Spot Check 통과 — 2026-02-28
- [x] Step 2.5: TEA 테스트 품질 검토 — Approve with Comments (93.8/100, A), P0/P1 없음, P2 권장 2건 — 2026-02-28
- [x] Step 2.7: 실환경 연동 검증 — MinIO 실제 연동 ALL PASS (8/8), Mock 불일치 없음 — 2026-02-28
- [x] Step 3: 외부 코드 리뷰 — CR (H:1, M:2), 이슈 1 수용 / 이슈 2,3 거부 — 2026-02-28
- [x] Step 4: 코드 리뷰 수정 — 이슈 1 (lifespan ensure_buckets) 수정 → 리더 Approved — 2026-02-28
- [x] **Story 1.6 완료 (done)** — 2026-02-28

#### Story 1.7: Celery + Redis 비동기 작업 큐 구성
- [x] Step 1: SM 스토리 파일 생성 → 외부 리뷰 v1 CR(6건: H1,M4,L1) → 4건 수정 → 사용자 Approved — 2026-02-28
- [x] Step 1.5: TEA ATDD 인수 테스트 생성 — 59개 테스트 (AC-1~6 + DI + 규칙), 8클래스, RED 37/22 — 2026-02-28
- [x] Step 2: Dev 구현 완료 — 938 passed (Docker 2건 제외), 97.07% cov, 인수 59/59, 단위 43/43 — 2026-02-28
- [x] Step 2.5: TEA 테스트 품질 검토 — Approve with Comments (89/100, B+), P0 없음, P1 권장 2건 — 2026-02-28
- [x] Step 3: 외부 코드 리뷰 — CR (H:1, M:2, L:1), 이슈 1,2,4 수용 / 이슈 3 거부 → Step 4 수정 — 2026-02-28
- [x] Step 4: 코드 리뷰 수정 — 이슈 1(urllib.parse), 2(exact task/queue 검증), 4(File List) 수정 완료 → 리더 Approved — 2026-02-28
- [x] **Story 1.7 완료 (done)** — 2026-02-28

#### Story 1.8: LLM API 비용 추적 미들웨어 및 성능 계측 유틸리티
- [x] Step 1: SM 스토리 파일 생성 → 외부 리뷰 v1 CR(4건: H1,M2,L1) → 4건 수정 → 리더 Approved — 2026-02-28
- [x] Step 1.5: TEA ATDD 인수 테스트 생성 — 77개 테스트 (AC-1~6 + DI배선), 753줄, RED 74/3 — 2026-02-28
- [x] Step 2: Dev 구현 완료 — 1085 passed (Docker 2건 제외), 97.57% cov, 인수 77/77, 단위 70/70, Spot Check 통과 — 2026-02-28
- [x] Step 2.5: TEA 테스트 품질 검토 — Approve with Comments (91/100, A), AC 6/6 Complete, P0/P1 없음 — 2026-02-28
- [x] Step 3: 외부 코드 리뷰 — CR (H:2, M:2), 이슈 4만 수용 / 이슈 1,2 거부 / 이슈 3 기록 → Step 4 수정 — 2026-02-28
- [x] Step 4: 코드 리뷰 수정 — 이슈 4 (AsyncMock→MagicMock for session.add) 수정 완료 → 리더 Approved — 2026-02-28
- [x] **Story 1.8 완료 (done)** — 2026-02-28

#### Epic 1 완료 단계
- [x] Step A-1: 내부 모듈 통합 테스트 — TEA 생성 45개 (9클래스), 1130 passed, cov 97.57% — 2026-02-28
- [x] Step A-2: 외부 서비스 통합 검증 — S3 어댑터만 해당, Story 1.6 Step 2.7에서 기검증 (MinIO 8/8 PASS) — 2026-02-28
- [x] Step B: 실환경 Smoke 검증 — 6건 PASS (Settings, FastAPI, 예외+스키마, CostTracker, Performance, Celery+DI) — 2026-02-28
- [x] Step C: 추적성 매핑 — TEA 매핑 PASS (47/47 AC, FULL 44, PARTIAL 3) — 2026-02-28
- [x] Step D: 회고 — 보고서 작성 완료 (.team/reports/retros/epic_1.md), 액션 아이템 8건 (프로세스 3 + 기술부채 2 + 팀합의 3) — 2026-02-28
- [x] **Epic 1 완료** — 2026-02-28

### Epic 2: M1 합성데이터 생성 모듈 (7/8 Stories 완료, Story 2.8은 P1)

#### Story 2.1: AutoRAG 어댑터 구현 (데이터 생성 파이프라인)
- [x] Step 1: SM 스토리 파일 생성 → 외부 리뷰 v1 CR(5건: H2,M3) → 수정 4건 → 사용자 Approved — 2026-02-28
- [x] Step 1.5: TEA ATDD 인수 테스트 생성 — 4파일 85개 테스트, 1,547줄, 린트 통과, 81/85 RED — 2026-02-28
- [x] Step 2: Dev 구현 완료 — 1254 passed, 인수 85/85, 단위 46/46, cov 95.85%, Spot Check 통과 — 2026-02-28
- [x] Step 2.5: TEA 테스트 품질 검토 — Approve with Comments (92/100, A), AI-C3 충족, AC 7/7 Complete — 2026-02-28
- [x] Step 3: 외부 코드 리뷰 — CR (H:3, M:1), 이슈 1,2 거부 / 이슈 3,4 수용 → Step 4 수정 — 2026-02-28
- [x] Step 4: 코드 리뷰 수정 — 이슈 3(DI 테스트 3건 추가), 이슈 4(suppress→mock_open 12곳) → 리더 Approved — 2026-02-28
- [x] **Story 2.1 완료 (done)** — 2026-02-28

#### Story 2.2: Agent 유형별 템플릿 및 테스트 타입 관리
- [x] Step 1: SM 스토리 파일 생성 → 외부 리뷰 v1 CR(4건: H2,M2) → 수정 4건 → 사용자 Approved — 2026-02-28
- [x] Step 1.5: TEA ATDD 인수 테스트 생성 — 인수 테스트 4파일 (112개, 1,659줄), RED 확인, 린트 통과 — 2026-02-28
- [x] Step 2: Dev 구현 — 1437 passed, 인수 112/112, 96.97% cov, 신규 12/수정 5 파일 — 2026-02-28
- [x] Step 2.5: TEA 테스트 품질 검토 — Approve with Comments (91/100, A), Critical 없음, P2-P3 권장 4건 — 2026-02-28
- [x] Step 3: 외부 코드 리뷰 — CR (H:1, M:2), 이슈 1,2 수용 / 이슈 3 거부 — 2026-03-01
- [x] Step 4: 코드 리뷰 수정 — 이슈 1(TestType enum), 이슈 2(DB 예외 변환) 수정, Spot Check Approved — 2026-03-01
- [x] **Story 2.2 완료 (done)** — 2026-03-01

#### Story 2.3: LLM 기반 합성 테스트케이스 생성 (단건)
- [x] Step 1: SM 스토리 파일 생성 → 외부 리뷰 v1 CR(5건: H3,M2) → 수정 5건 → 사용자 Approved — 2026-03-01
- [x] Step 1.5: TEA ATDD 인수 테스트 생성 — 2파일 56개 테스트 (AC-1~4 + DI), RED 확인 (5F/50S/1P), 린트 통과 — 2026-03-01
- [x] Step 2: Dev 구현 완료 — 1550 passed (Docker 제외), 97.26% cov, 인수 56/56, 단위 58, Spot Check 통과 — 2026-03-01
- [x] Step 2.5: TEA 테스트 품질 검토 — Approve with Comments (88/100, B+), P0 없음, P1 권장 3건 — 2026-03-01
- [x] Step 3: 외부 코드 리뷰 — v1 CR(H:3, M:4), 수용 4건+부분수용 1건+거부 2건 — 2026-03-01
- [x] Step 4: 코드 리뷰 수정 — 이슈 1+3+5+6+7 수정 (Dev A+B 병렬), 1552 passed, 97.19% cov → Approved — 2026-03-01
- [x] **Story 2.3 완료 (done)** — 2026-03-01

#### Story 2.4: RAGAS 기반 자동 품질 검증
- [x] Step 1: SM 스토리 파일 생성 (751줄, AC 3건, Tasks 7건) → 외부 리뷰 v1 CR(C:1,H:2,M:3) → 수정 3건 → 사용자 Approved — 2026-03-01
- [x] Step 1.5: TEA ATDD 인수 테스트 생성 — 3파일 68개 테스트 (AC-1: 28, AC-2: 25, AC-3: 15), 898줄, RED 확인, 린트 통과 — 2026-03-01
- [x] Step 2: Dev 구현 완료 — 1684 passed (Docker 2 제외), 96.97% cov, 인수 68/68, 단위 43, 신규 4/수정 8 파일, Spot Check 통과 — 2026-03-01
- [x] Step 2.5: TEA 테스트 품질 검토 — Approve with Comments (95/100, A), AI-C3 충족, AC 3/3 Complete, P0/P1 없음 — 2026-03-01
- [x] Step 3: 외부 코드 리뷰 — v1 CR(H:1, M:2), 3건 모두 수용 → Step 4 수정 — 2026-03-01
- [x] Step 4: 코드 리뷰 수정 — 이슈 3건 수정 (순서 보존, ValueError 변환, track_call 조건부), 1690 passed, 96.99% cov → 리더 Approved — 2026-03-01
- [x] **Story 2.4 완료 (done)** — 2026-03-01

#### Story 2.5: 배치 생성 기능 (비동기)
- [x] Step 1: SM 스토리 파일 생성 (825줄, AC 3건, Task 7건) → 외부 리뷰 CR(C:2,M:2,Med:1) → 수정 4건+거부 1건 → 리더 Approved — 2026-03-01
- [x] Step 1.5: TEA ATDD 인수 테스트 생성 (72건, 4파일, 975줄, 린트 통과) — 2026-03-01
- [x] Step 2: Dev 구현 (1825 passed, 94.72% cov, 인수 72/72, 신규 4파일+수정 8파일) — 2026-03-01
- [x] Step 2.5: TEA 테스트 품질 검토 (91/100 A, Approve with Comments) — 2026-03-01
- [x] Step 3: 외부 코드 리뷰 CR(C:1,H:3,M:2) — 2026-03-01
- [x] Step 4: 이슈 6건 병렬 수정 (Dev A/B/C/D) → 1835 passed, 95.47% cov — 2026-03-01
- [x] **Story 2.5 완료 (done)** — 2026-03-01

#### Story 2.6: M2로 TestSuite 전달 API (ISynthToTest)
- [x] Step 1: SM 스토리 파일 생성 (607줄, AC 2건, Task 5건) → 외부 리뷰 CR(H:2,M:2,L:1) → 수정 5건 → 리더 Approved — 2026-03-01
- [x] Step 1.5: TEA ATDD 인수 테스트 생성 — 26개 테스트 (AC-1:11, AC-2:4, DI:11), 688줄, 22 RED + 4 PASS(기존 코드), 린트 통과 — 2026-03-01
- [x] Step 2: Dev 구현 — 인수 26/26 PASS, 단위 22개, 전체 1883 passed (2 failed Docker), 95.66% cov, 린트 통과 — 2026-03-01
- [x] Step 2.5: TEA 테스트 품질 검토 — 93/100 A, Approve with Comments, P0/P1 없음 — 2026-03-01
- [x] Step 3: 외부 코드 리뷰 — CR (C:1, H:1, M:3), 5건 수용 → Step 4 수정 — 2026-03-01
- [x] Step 4: 코드 리뷰 수정 — 이슈 5건 병렬 수정 (Dev A/B/C), 1890 passed, 95.70% cov → 리더 Approved — 2026-03-01
- [x] **Story 2.6 완료 (done)** — 2026-03-01

#### Story 2.7: M1 Streamlit UI 페이지
- [x] Step 1: SM 스토리 파일 생성 → 외부 리뷰 v1 CR(H:3, M:3) → 6건 수정 → v2 CR(H:2, M:3) → 5건 수정 → 리더 Approved — 2026-03-01
- [x] Step 1.5: TEA ATDD 인수 테스트 60개 생성 (2파일: api_client 33개 + page 27개, 린트 통과, RED 확인) — 2026-03-01
- [x] Step 2: Dev 구현 완료 — 신규 7파일 + 수정 1파일, 인수 60/60 PASS, 단위 23개, 전체 1973 passed, 95.81% cov — 2026-03-01
- [x] Step 2.5: TEA 테스트 품질 검토 (91/100 A-, Approve with Comments) — 2026-03-01
- [x] Step 3: 외부 코드 리뷰 v1 CR(H:3, M:4, L:1) — 8건 모두 수용 — 2026-03-01
- [x] Step 4: 코드 리뷰 v1 수정 — Dev A(이슈1-5) + Dev B(이슈6-7) 병렬 + 리더(이슈8 문서), 1979 passed, 95.83% cov — 2026-03-01
- [x] Step 4: 코드 리뷰 v2 수정 — Dev A(이슈1: M2안내, 이슈2: stale path) + Dev B(이슈3: name trim), 1981 passed, 95.83% cov — 2026-03-01
- [x] Step 4: 코드 리뷰 v3 — 이슈 M:2 거부 + L:1 수용(batch_result None 방어) → 리더 Approved — 2026-03-01
- [x] **Story 2.7 완료 (done)** — 2026-03-01

#### Epic 2 완료 단계
- [x] Step A-1: 내부 모듈 통합 테스트 — TEA 생성 36개 (7클래스), 2017 passed, 회귀 없음 — 2026-03-01
- [x] Step A-2: 외부 서비스 통합 검증 — S3 기검증(Epic 1), AutoRAG/RAGAS 미검증(미설치) — 2026-03-01
- [x] Step B: 실환경 Smoke 검증 — 구현체 6/6 생성, FastAPI 10라우트, 헬스체크 200 OK — 2026-03-01
- [x] Step C: 추적성 매핑 — TEA 매핑 PASS (28/28 AC, FULL 28, PARTIAL 0) — 2026-03-01
- [x] Step D: 회고 — 보고서 작성 완료 (.team/reports/retros/epic_2.md), 액션 아이템 9건 (프로세스 3 + 기술부채 2 + 팀합의 4) — 2026-03-01
- [x] **Epic 2 완료** — 2026-03-01

### Epic 3: M2 테스트 자동화 모듈 (0/7 P0 Stories, Story 3.8~3.9는 P1)

- Epic 3 시작 게이트 완료 — Epic 2 회고 액션 아이템 9건 반영 판정, Epic 자동 모드 선택 — 2026-03-01

#### Story 3.1: TestSuite 로딩 및 Agent 엔드포인트 설정
- [x] Step 1: SM 스토리 파일 생성 (891줄, AC 3건 14 시나리오) → 외부 리뷰 CR(H:1,M:2,L:1) → 이슈 3 수용(ping @staticmethod) + 나머지 3건 거부 → 리더 Approved — 2026-03-01
- [x] Step 1.5: TEA ATDD 인수 테스트 생성 (43건, 4파일, 1183줄, 39 RED + 4 기존 PASS) → 린트 통과 — 2026-03-01
- [x] Step 2: Dev 구현 완료 — Task 1-9 전부 done, 인수 43/43 PASS, 단위 28+15=43, 통합 9, 전체 2108 passed (Docker 2 제외), 96.01% cov, 신규 5파일+수정 2파일, 린트 0 에러 — 2026-03-01
- [x] Step 2.5: TEA 테스트 품질 검토 — 91/100 A, Approve with Comments, AC 3/3 FULL, P0/P1 없음, P3 권고 3건 — 2026-03-01
- [x] Step 3: 외부 코드 리뷰 — CR (H:2, M:3), 4건 수용 + 1건 거부 → Step 4 수정 — 2026-03-01
- [x] Step 4: 코드 리뷰 수정 — 이슈 1(suite_id 일관성), 이슈 2(name 일관성), 이슈 3(S3 upload StorageError catch), 이슈 4(rollback 추가) — 2108 passed, 95.90% cov → 리더 Approved — 2026-03-01
- [x] **Story 3.1 완료 (done)** — 2026-03-01

#### Story 3.2: RAGAS 기반 RAG 품질 평가 (Retrieval + Generation)
- [x] Step 1: SM 스토리 파일 생성 (AC 4건, Task 8건) → 외부 리뷰 CR(H:3,M:3) → 6건 수정 → 리더 Approved — 2026-03-01
- [x] Step 1.5: TEA ATDD 인수 테스트 생성 — 60개 테스트 (4파일: metric_selection 21, retrieval 12, generation 10, cost_performance 17), 1331줄, 56 RED + 4 기존 PASS, 린트 통과 — 2026-03-01
- [x] Step 2: Dev 구현 완료 — Task 1-8 전부 done, 인수 60/60 PASS, 단위 스키마 20+서비스 10=30, 통합 7, 전체 2214 passed (Docker 2 제외), 95.84% cov, 신규 3파일+수정 3파일, 린트 0 에러 — 2026-03-01
- [x] Step 2.5: TEA 테스트 품질 검토 — Approve, AC 4/4 FULL, 인수 60/60, 단위 30, 통합 7, 커버리지 95.84% — 2026-03-01
- [x] Step 3: 외부 코드 리뷰 — CR 3라운드 수정 → Approved — 2026-03-01
- [x] **Story 3.2 완료 (done)** — 2026-03-01

#### Story 3.3: 커스텀 메트릭 구현 (Context F1, NDCG)
- [x] Step 1: SM 스토리 파일 생성 (AC 4건, Task 9건) → 외부 리뷰 CR(C:1,H:4,M:4,L:1) → 7건 수정+2건 설계 결정+1건 거부 → 리더 Approved — 2026-03-01
- [x] Step 1.5: TEA ATDD 인수 테스트 생성 — 60개 테스트 (4파일: context_f1 23, ndcg 16, benchmark 8, evaluator_custom 13), 59 RED + 1 PASS, 린트 통과 — 2026-03-01
- [x] Step 2: Dev 구현 완료 — Task 1-9 전부 done, 인수 60/60 PASS, 전체 2319 passed, 95.95% cov, 신규 2파일+수정 7파일 — 2026-03-01
- [x] Step 2.5: TEA 테스트 품질 검토 — 93/100 A, Approve with Comments, AC 4/4 Complete, P0/P1 없음, P2 권장 2건 — 2026-03-01
- [x] Step 3: 외부 코드 리뷰 — CR (H:1, M:2, L:1), 4건 수용 → Step 4 수정 — 2026-03-01
- [x] Step 4: 이슈 4건 병렬 수정 완료 (Dev A: 이슈 1,2 코드 / Dev B: 이슈 3,4 문서) — 2331 passed, 95.96% cov — 2026-03-01
- [x] Step 4: v2 재리뷰 CR (M:1, llm_time_ms) → v2 수정 (타이밍 이동) → 2331 passed, 95.97% cov → 리더 Approved — 2026-03-01
- [x] **Story 3.3 완료 (done)** — 2026-03-01

#### Story 3.4: Promptfoo 기반 보안/RED팀 테스트
- [x] Step 1: SM 스토리 파일 생성 (AC 5건, Task 11건) → 외부 리뷰 CR(C:1,H:4,M:3) → 7건 수정+1건 거부 → 리더 Approved — 2026-03-01
- [x] Step 1.5: TEA ATDD 인수 테스트 생성 — 4파일 101개 테스트 (AC-1:36, AC-2:19, AC-3:19, AC-4+5:27), 97 RED + 4 PASS, 린트 통과 — 2026-03-01
- [x] Step 2: Dev 구현 완료 — Task 11/11, 인수 101/101, 단위 47, 전체 2479 passed, 95.74% cov, 신규 5파일+수정 6파일, Spot Check 통과 — 2026-03-01
- [x] Step 2.5: TEA 테스트 품질 검토 — 92/100 A, Approve with Comments, P0 없음, AC 5/5 FULL — 2026-03-01
- [x] Step 3: 외부 코드 리뷰 — CR (H:2, M:2, L:1), 수용 3건+거부 2건 → Step 4 수정 — 2026-03-01
- [x] Step 4: v1 수정 (Dev A: METRIC_WRONG_ENDPOINT, Dev B: 문서 정정) → v2 CR(H:1,M:2) → v2 수정 (Dev A: uuid 파일명, Dev B: File List) → 리더 Approved — 2026-03-01
- [x] **Story 3.4 완료 (done)** — 2471 passed, 95.74% cov — 2026-03-01

#### Story 3.5: 평가 결과 대시보드 (M2 Streamlit UI)
- [x] Step 1: SM 스토리 파일 생성 (AC 3건, Task 12건) → 외부 리뷰 CR(M:2,L:1) → 3건 수용 → 리더 Approved — 2026-03-01
- [x] Step 1.5: TEA ATDD 인수 테스트 생성 — 4파일 92건 (AC-1:14, AC-2:24, AC-3:23, AC-1+3:31), 60 RED + 23 PASS + 8 SKIP, 린트 통과 — 2026-03-01
- [x] Step 2: Dev 구현 — 2679 passed, 95.92% cov, 신규 118 테스트 (단위 96 + 통합 17 + 인수 92 포함 = 210건), 12 Task 전부 완료, AI-P1(session_state) + AI-P2(autospec) 검증 — 2026-03-02
- [x] Step 2.5: TEA 테스트 품질 검토 — 91/100 A, Approve with Comments, P0 없음, P1 3건(autospec 부분 미준수), P2 3건 — 2026-03-02
- [x] Step 3: 외부 코드 리뷰 — CR (H:3, M:2), 5건 전부 수용 → Step 4 수정 — 2026-03-02
- [x] Step 4: v1 수정 (Dev A: 이슈2+4 service.py, Dev B: 이슈1+3+5 frontend+schemas) → v2 CR(H:1,M:1) → v2 수정 (api_key RED팀 경로 연결 + 테스트 7건) → 리더 Approved — 2026-03-02
- [x] **Story 3.5 완료 (done)** — 2689 passed, 95.97% cov — 2026-03-02

#### Story 3.6: M3로 결과 자동 전달 API (ITestToOptimize)
- [x] Step 1: SM 스토리 파일 생성 (AC 4건, Task 6건) → 외부 리뷰 CR(H:3,M:2) → 5건 수용 → 리더 Approved — 2026-03-02
- [x] Step 1.5: TEA ATDD 인수 테스트 생성 — 30개 테스트 (AC-1:6, AC-2:3, AC-3:5, AC-4:5, DI:11), 820줄, 린트 통과 — 2026-03-02
- [x] Step 2: Dev 구현 완료 — Task 6/6, 인수 30/30, 전체 2719 passed, 95.92% cov, 신규 0파일+수정 4파일, Spot Check 통과 — 2026-03-02
- [x] Step 2.5: TEA 테스트 품질 검토 — 93/100 A, Approve with Comments, AC 4/4 FULL, P0 없음, P1 1건(권장) — 2026-03-02
- [x] Step 3: 외부 코드 리뷰 — CR (C:2,H:1,M:2), 수용 2건(이슈3 문서+이슈4 코드)+거부 3건 → Step 4 수정 — 2026-03-02
- [x] Step 4: v1 수정 (이슈3 문서 정정 + 이슈4 warning 로그) → 30/30 PASS → 리더 Approved — 2026-03-02
- [x] **Story 3.6 완료 (done)** — AC 4/4, TEA 93/100, 2719 passed, 95.92% cov — 2026-03-02

#### Story 3.7: M2 테스트 실행 비동기 처리
- [x] Step 1: SM 스토리 파일 생성 (AC 5건, Task 7건) → 외부 리뷰 CR(H:4,M:6) → 6건 수용 → SM 수정 → 리더 Approved — 2026-03-02
- [x] Step 1.5: TEA ATDD 인수 테스트 생성 (77개 테스트, 3파일, RED 확인) — 2026-03-02
- [x] Step 2: Dev 구현 (Task 7/7, 인수 77/77, 2707 passed, 91.01% cov, Spot Check 통과) — 2026-03-02
- [x] Step 2.5: TEA 테스트 품질 검토 (88/100 A-, Approve with Comments, AC 5/5 FULL) — 2026-03-02
- [x] Step 3: 외부 코드 리뷰 — CR (C:1,H:2,M:1,L:1), 수용 4건+부분 수용 1건 → Step 4 수정 — 2026-03-02
- [x] Step 4: 코드 리뷰 수정 — v1→v2→v3→v4→v5 (5라운드). 주요 수정: autoretry 내부/외부 수정, on_failure 콜백, PromptfooError 전용 분기, 인수 테스트 RuntimeWarning 수정. 2845 passed, 91% cov — 리더 Approved — 2026-03-02
- [x] **Story 3.7 완료 (done)** — 2026-03-02

#### Epic 3 완료 단계
- [x] Step A-1: 내부 모듈 통합 테스트 — TEA 생성 48개 (9클래스), test_m2_integration.py — 2026-03-02
- [x] Step B: 실환경 Smoke 검증 — 11건 PASS (M2Service, M2Evaluator, M2RedTeamRunner, CustomMetrics, 스키마 5종, 헬스체크, 메트릭 API, 에러 계층, DI 배선, M2 라우트 14개), DB 미기동 1건 미검증 — 2026-03-02
- [x] Step C: 추적성 매핑 — TEA 매핑 PASS (28/28 AC FULL, 793 passed, 91% cov) — 2026-03-02
- [x] Step D: 회고 — 보고서 작성 완료 (.team/reports/retros/epic_3.md), 액션 아이템 9건 (프로세스 3 + 기술부채 2 + 팀합의 4) — 2026-03-02
- [x] **Epic 3 완료** — 2026-03-02

### Epic 4: M3 LLM/RAG 최적화 모듈 (6/6 P0 Stories 완료, Story 4.7~4.8은 P1)

- Epic 4 시작 게이트 완료 — Epic 3 회고 액션 아이템 9건 반영 판정 (8건 반영, 1건 이월), Epic 자동 모드 — 2026-03-02

#### Story 4.1: AutoRAG 어댑터 확장 + 최적화 대상 자동 식별
- [x] Step 1: SM 스토리 파일 생성 → 폴백 리뷰 (Codex 한도 초과) → Approved with Comments — 2026-03-02
- [x] Step 1.5: TEA ATDD 인수 테스트 (51→53개, 4파일) — 2026-03-02
- [x] Step 2: Dev 구현 (Task 7/7, 2993 passed, 90.87% cov) — 2026-03-02
- [x] Step 2.5: TEA 테스트 품질 검토 (91/100 A-) — 2026-03-02
- [x] Step 3: 코드 리뷰 폴백 CR (H:3, M:4, L:1) — 2026-03-02
- [x] Step 4: Dev 병렬 수정 7건 → Approved — 2026-03-02
- [x] **Story 4.1 done** — 2026-03-02

#### Story 4.2: PipelineConfigBuilder 설계 + 파라미터 공간 정의
- [x] Step 1: SM 스토리 파일 생성 → 폴백 리뷰 Approved with Comments — 2026-03-02
- [x] Step 1.5: TEA ATDD 인수 테스트 (94개, 4파일) — 2026-03-02
- [x] Step 2: Dev 구현 (3177 passed, 91% cov, 인수 94/94) — 2026-03-02
- [x] Step 2.5: TEA 테스트 품질 검토 (93/100 A) — 2026-03-02
- [x] Step 3: 코드 리뷰 폴백 CR (M:2, L:2) → Step 4 병렬 수정 → Approved — 2026-03-02
- [x] **Story 4.2 done** — 2026-03-02

#### Story 4.3: 모듈/파라미터 조합 자동 생성 및 Grid Search 실행
- [x] Step 1: SM 스토리 파일 생성 → 폴백 리뷰 Approved — 2026-03-02
- [x] Step 1.5: TEA ATDD 인수 테스트 (88개, 4파일) — 2026-03-02
- [x] Step 2: Dev 구현 (3349 passed, 88% cov, 인수 88/88) — 2026-03-02
- [x] Step 2.5: TEA 테스트 품질 검토 (88/100 A-) — 2026-03-02
- [x] Step 3: 코드 리뷰 폴백 CR → Step 4 수정 4건 → Approved — 2026-03-02
- [x] **Story 4.3 done** — 2026-03-02

#### Story 4.4: 최적 파라미터 조합 리포트
- [x] Step 1: SM 스토리 파일 생성 → 폴백 리뷰 Approved with Comments (I-1: best_config 구조 불일치 확인, S-1: datetime 변환) — 2026-03-02
- [x] Step 1.5: TEA ATDD 인수 테스트 (71개, 4파일) — 2026-03-02
- [x] Step 2: Dev 구현 (Task 4/4, 3459 passed, 88.40% cov, 인수 71/71, Spot Check PASSED) — 2026-03-02
- [x] Step 2.5: TEA 테스트 품질 검토 (91/100 A-, Approve with Comments) — 2026-03-02
- [x] Step 3: 코드 리뷰 폴백 Approved with Comments (H:2, M:3, L:2) — 2026-03-02
- [x] Step 4: 수정 3건 (H-1/H-2 에러 통일, M-1 방어적 파싱 테스트, M-2 datetime 테스트) → Approved — 2026-03-02
- [x] **Story 4.4 done** — 2026-03-02

#### Story 4.5: M3 시각화 대시보드 (Streamlit UI)
- [x] Step 1: SM 스토리 파일 생성 (629줄, AC 4건, Task 6건) → 폴백 리뷰 Approved with Comments (H:3, M:4, L:2) — 2026-03-02
- [x] Step 1.5: TEA ATDD 인수 테스트 생성 (78개 테스트, 4파일, RED 확인, 린트 PASS) — 2026-03-02
- [x] Step 2: Dev 구현 (Task 6/6, 인수 78/78, 단위 34, 전체 3576 passed, 88.58% cov, Spot Check PASSED) — 2026-03-02
- [x] Step 2.5: TEA 테스트 품질 검토 (93/100 A, Approve, P0/P1 없음) — 2026-03-02
- [x] Step 3: 코드 리뷰 Approved with Comments (91/100, P0:0, P1:1 비블로킹) — 2026-03-02
- [x] **Story 4.5 done** — 2026-03-02

#### Story 4.6: 약점 영역 M1 피드백 API (IOptimizeToSynth)
- [x] Step 1: SM 스토리 파일 생성 (292줄, AC 2건, Task 6건) → 폴백 리뷰 Approved with Comments (96/100) — 2026-03-02
- [x] Step 1.5: TEA ATDD 인수 테스트 생성 (61개, 4파일) — 2026-03-02
- [x] Step 2: Dev 구현 (Task 6/6, 인수 61/61, 단위 30, DI 3, 전체 3663 passed, 88.66% cov) — 2026-03-02
- [x] Step 2.5: TEA 테스트 품질 검토 (93/100 A, Approve with Comments) — 2026-03-02
- [x] Step 3: 코드 리뷰 Approved with Comments (94/100, P0:0, P1:1 비블로킹) — 2026-03-02
- [x] **Story 4.6 done** — 2026-03-02

#### Epic 4 완료 절차
- [x] Step A-1: 내부 모듈 통합 테스트 (41개, 11클래스, 88.81% cov) — 2026-03-02
- [x] Step A-2: 외부 서비스 통합 검증 — "미검증" (AutoRAG/S3 환경 미설정) — 2026-03-02
- [x] Step B: 실환경 Smoke 검증 (9/9 PASS) — 2026-03-02
- [x] Step C: 추적성 매핑 (14/14 AC FULL, PASS) — 2026-03-02
- [x] Step D: 회고 (10건 액션 아이템) — 2026-03-02
- [x] **Epic 4 완료** — 2026-03-02

### Epic 5: 통합 파이프라인 및 메인 대시보드 (1/1 P0 Stories 완료, Story 5.2~5.3은 P1)

- Epic 5 시작 게이트 완료 — Epic 4 회고 액션 아이템 10건 반영 판정 완료, Epic 자동 모드 — 2026-03-02

#### Story 5.1: 통합 파이프라인 오케스트레이션 (Celery Canvas M1→M2→M3)
- [x] Step 1: SM 스토리 파일 생성 (AC 6건, Task 12건, 525줄) → 폴백 리뷰 Approved with Comments (78/100, H:2수정+M:2+L:2+I:1) → 리더 Approved — 2026-03-02
- [x] Step 1.5: TEA ATDD 인수 테스트 생성 — 4파일 82개 테스트 (AC-1:25, AC-2+3:26, AC-4:13, AC-5+6:18), 1,568줄, 린트 통과, RED 확인 — 2026-03-02
- [x] Step 2: Dev 구현 완료 — 신규 8파일+수정 5파일, 인수 81/82 (1건 UUID assertion 한계), 전체 3726 passed/1 failed, 85.60% cov, Spot Check 통과 — 2026-03-02
- [x] Step 2.5: TEA 테스트 품질 검토 — 88/100 A, Approve with Comments, 82/82 인수 통과 (UUID 수정), AC 6/6, P0 없음, P1 비블로킹 2건 — 2026-03-02
- [x] Step 3: 코드 리뷰 — CR (C:2, I:4), 5건 수용+1건 비블로킹 → Step 4 수정 — 2026-03-02
- [x] Step 4: 수정 5건 병렬 완료 (Dev A: pipeline_tasks 3건, Dev B: service+conftest 2건) → 3793 passed, 84.68% cov → Approved — 2026-03-02
- [x] **Story 5.1 완료 (done)** — 2026-03-02

#### Epic 5 완료 단계
- [x] Step A-1: 내부 모듈 통합 테스트 — TEA 생성 65개 (10카테고리), 85.19% cov — 2026-03-02
- [x] Step A-2: 외부 서비스 통합 검증 — 미검증 (AutoRAG, S3, LLM API 환경 미설정, 5회째 이월) — 2026-03-02
- [x] Step B: 실환경 Smoke 검증 — 8/8 PASS (외부 서비스 제외) — 2026-03-02
- [x] Step C: 추적성 매핑 — TEA 매핑 PASS (6/6 AC FULL) — 2026-03-02
- [x] Step D: 회고 — 보고서 작성 완료 (.team/reports/retros/epic_5.md), 액션 아이템: 리팩토링 3건 + P1 적용 3건 — 2026-03-02
- [x] **Epic 5 완료 — P0 마일스톤 전체 완료** — 2026-03-02

---

## P0 마일스톤 최종 요약 (2026-03-02)

| 항목 | 값 |
|------|-----|
| 총 P0 Stories | 29/29 완료 (100%) |
| 총 테스트 수 | 3,793 passed |
| 최종 커버리지 | 84.68% (기준 80% 충족) |
| AC 추적성 | 5/5 Epic 전체 FULL (100%) |
| P1 잔여 Stories | 7개 (2.8, 3.8, 3.9, 4.7, 4.8, 5.2, 5.3) |
| 주요 기술 부채 | Celery task 로직 분리 (High), ~~외부 실환경 검증 (Critical)~~ → 해소 완료 (2026-03-03) |

---

## P1 Sprint (Cross-Epic: 2.8, 3.8, 3.9, 4.7, 4.8, 5.2, 5.3)

- P1 Sprint 시작 — Epic 5 회고 액션 아이템 반영, Epic 자동 모드 — 2026-03-02

#### Story 2.8: 커스텀 템플릿 CRUD
- [x] Step 1: SM 스토리 파일 생성 (AC 6건, Task 8건) → 리뷰 CR(H:1,M:2) → 3건 수정 → 리더 Approved — 2026-03-02
- [x] Step 1.5: TEA ATDD 인수 테스트 생성 (64건, 4파일, 51 RED) — 2026-03-02
- [x] Step 2: Dev 구현 (Task 8/8, 인수 63/64, 3981 passed, 85.31% cov, Spot Check PASS) — 2026-03-02
- [x] Step 2.5: TEA 테스트 품질 검토 — 88/100 A-, Approve with Comments, P1 1건 (autospec), P0 없음 — 2026-03-02
- [x] Step 3: 외부 코드 리뷰 — CR (C:1, H:1) → Step 4 수정 — 2026-03-02
- [x] Step 4: 코드 리뷰 수정 — 이슈 2건 병렬 수정 (Dev A: _json NameError, Dev B: updated_at), 3981 passed, 85.31% cov → 리더 Approved — 2026-03-02
- [x] **Story 2.8 완료 (done)** — 2026-03-02

#### Story 3.8: YAML 기반 테스트 설정 파일 지원
- [x] Step 1: SM 스토리 파일 생성 (AC 6건, Task 8건) → 외부 리뷰 CR(C:2,H:4,M:3) → 9건 수정 → 리더 Approved — 2026-03-02
- [x] Step 1.5: TEA ATDD 인수 테스트 생성 — 4파일 81개 테스트 (70 RED, 11 PASS), 린트 통과 — 2026-03-02
- [x] Step 2: Dev 구현 완료 — Task 8/8, 인수 81/81, 전체 4106 passed, 85.70% cov, Spot Check PASS — 2026-03-02
- [x] Step 2.5: TEA 테스트 품질 검토 — 92/100 A, Approve with Comments, P0 없음, P1 1건 비블로킹 — 2026-03-02
- [x] Step 3: 코드 리뷰 — 폴백 Approved with Comments (82/100, M:3 L:3), M-1 수용 → Step 4 수정 — 2026-03-02
- [x] Step 4: 코드 리뷰 수정 — M-1 에러코드+M-2/M-3 주석 (4106 passed, 86% cov) → 리더 Approved — 2026-03-02
- [x] **Story 3.8 완료 (done)** — 2026-03-02

#### Story 3.9: 취약점 우선순위 자동 계산 (FR-M2-011, P1)
- [x] Step 1: SM 스토리 파일 생성 → 폴백 리뷰 Approved with Comments (M:2, AC-4 시그니처 수정) — 2026-03-02
- [x] Step 1.5: TEA ATDD 인수 테스트 생성 — 57개 테스트 (4파일, 55 RED + 2 PASS 메타), 린트 통과 — 2026-03-02
- [x] Step 2: Dev 구현 완료 — Task 8/8, 인수 57/57, 전체 4195 passed, 85.92% cov, Spot Check PASS — 2026-03-02
- [x] Step 2.5: TEA 테스트 품질 검토 — 94/100 A, Approve, 89건 전체 PASS, P0 없음 — 2026-03-02
- [x] Step 3: 코드 리뷰 — 폴백 Approved with Comments (M:3 L:2), M-1/M-2 수용 → Step 4 수정 — 2026-03-02
- [x] Step 4: 코드 리뷰 수정 — M-1 lazy import 이동 (service.py) + M-2 에러 테스트 patch 대상 수정 (test_m2_priority.py), 4195 passed, 85.97% cov → 리더 Approved — 2026-03-02
- [x] **Story 3.9 완료 (done)** — 2026-03-02

#### Story 4.7: YAML 기반 파이프라인 설정 파일 (FR-M3-004, P1)
- [x] Step 1: SM 스토리 파일 생성 (AC 6건, Task 8건) → 폴백 리뷰 CR(H:2,M:3,L:2) → 5건 수정 → 리더 Approved — 2026-03-02
- [x] Step 1.5: TEA ATDD 인수 테스트 생성 — 4파일 111개 테스트 (스키마 25, 서비스+API 29, UI 10, DI 47), 101 RED + 10 PASS, 린트 통과 — 2026-03-02
- [x] Step 2: Dev 구현 완료 — Task 8/8, 인수 111/111, 단위 32, 통합 9, 전체 4351 passed, 86.24% cov, Spot Check PASS — 2026-03-02
- [x] Step 2.5: TEA 테스트 품질 검토 — 93/100 A, PASS, P0 없음, P2 2건 (API Mock spec, UI 얕음) — 2026-03-02
- [x] Step 3: 코드 리뷰 — Approved with Comments (H:2, M:3, L:2, I:1), 수용 5건/거부 3건 → Step 4 수정 — 2026-03-02
- [x] Step 4: 코드 리뷰 수정 — 5건 수정 (H-1,H-2,M-1,M-3,L-2) + 인수 테스트 대응, 4347 passed, 86.24% cov, Approved 확정 — 2026-03-02
- [x] **Story 4.7 완료** — 2026-03-02

#### Story 4.8: 실시간 진행 모니터링 (FR-M3-007, P1)
- [x] Step 1: SM 스토리 파일 생성 (AC 7건, Task 6건) → 리뷰 CR(H:2,M:4,L:2) → 7건 수정 → Approved — 2026-03-02
- [x] Step 1.5: TEA ATDD 인수 테스트 생성 — 5파일 88개 테스트 (스키마 22, Celery 10, API 12, UI차트 11, DI 33), 61 RED + 27 PASS, 린트 통과 — 2026-03-02
- [x] Step 2: Dev 구현 완료 — Task 6/6, 인수 88/88, 4435 passed, 86.96% cov, Spot Check PASS — 2026-03-02
- [x] Step 2.5: TEA 테스트 품질 검토 — 90/100 A-, Approve with Comments, P0 없음, P1 2건 비블로킹 — 2026-03-02
- [x] Step 3: 코드 리뷰 — 폴백 Approved with Comments (87/100, H:2 M:3), 수용 4건/거부 1건 → Step 4 수정 — 2026-03-02
- [x] Step 4: 코드 리뷰 수정 — 4건 병렬 수정 (H-1 방어 로그, H-2 model_config, M-1 chart clear, M-2 fixture 정리), 4435 passed, 86.95% cov → Approved 확정 — 2026-03-02
- [x] **Story 4.8 완료 (done)** — 2026-03-02

#### Story 5.2: 약점 기반 추가 테스트케이스 자동 생성 (FR-M1-010, FR-M3-010 AC4, P1)
- [x] Step 1: SM 스토리 파일 생성 (AC 5건, Task 8건) → 폴백 리뷰 Approved with Comments (M:2 비블로킹) — 2026-03-02
- [x] Step 1.5: TEA ATDD 인수 테스트 생성 — 5파일 82개 테스트 (mapper 25, service 14, celery 14, api 14, di 15), RED 확인, 린트 통과 — 2026-03-03
- [x] Step 2: Dev 구현 완료 — Task 8/8, 인수 82/82, 4580 passed, 86.97% cov, Spot Check PASS — 2026-03-03
- [x] Step 2.5: TEA 테스트 품질 검토 — 92/100 Approve, AC 5/5 FULL, P0 없음, P1 2건 비블로킹 — 2026-03-03
- [x] Step 3: 코드 리뷰 — 폴백 CR (62/100, H:1 M:2), 3건 수용 → Step 4 수정 — 2026-03-03
- [x] Step 4: 코드 리뷰 수정 — Dev A(이슈1 generate→generate_test_cases + 이슈2 비용추적 삭제), Dev B(이슈3 async with 패턴), 4580 passed, 82/82 인수, 86.97% cov → Approved — 2026-03-03
- [x] **Story 5.2 완료 (done)** — 2026-03-03

#### Story 5.3: 파이프라인 실패 시 재실행 (FR-PIP-004, P1)
- [x] Step 1: SM 스토리 파일 생성 (AC 7건, Task 12건, 543줄) → 폴백 리뷰 Approved with Comments (79/100, H:2 M:4) → 리더 Approved (수정사항 6건 기록) — 2026-03-03
- [x] Step 1.5: TEA ATDD 인수 테스트 생성 — 5파일 71개 테스트 (스키마 20, 서비스 12, API 10, Celery 10, DI 19), 63 RED + 8 PASS, 린트 통과 — 2026-03-03
- [x] Step 2: Dev 구현 — Task 12/12, 인수 71/71, 4758 passed, 88.24% cov, Spot Check 통과 (Mock 대상 수정 10건 포함) — 2026-03-03
- [x] Step 2.5: TEA 테스트 품질 검토 — 90/100 A-, Approve with Comments, AC 7/7 FULL, P0 0건 — 2026-03-03
- [x] Step 3: 코드 리뷰 v1 — 82/100, Approved with Comments, H:2 M:3 L:2, 수용 5건/미수용 2건 — 2026-03-03
- [x] Step 4: 코드 리뷰 수정 — 5건 수정 (H-1 failed_stage, H-2 S3검증, M-1 DI, M-2 refresh, M-3 타입), 4765 passed, 87.91% cov → Approved — 2026-03-03
- [x] **Story 5.3 완료 (done)** — 2026-03-03

#### P1 Sprint 완료 단계
- [x] Step A-1: 내부 모듈 통합 테스트 — TEA 완료, 4,800 passed — 2026-03-03
- [x] Step B: 실환경 Smoke 검증 — 핵심 인프라 PASS, DB/S3 배포 설정 의존 FAIL(기술 부채) — 2026-03-03
- [x] Step C: 추적성 매핑 — AC 43/43 FULL, 7개 Story 100% 커버 — 2026-03-03
- [x] Step D: 회고 — `.team/reports/retros/p1_sprint.md` 작성, 액션 아이템 6건 + 기술 부채 6건 정리 — 2026-03-03
- [x] **P1 Sprint 완료** — 2026-03-03

### 외부 실환경 검증 (Critical 기술 부채 해소)
- [x] Python 3.12 다운그레이드 — `.python-version` 생성, venv 재생성, 의존성 재설치 — 2026-03-03
- [x] AutoRAG 0.3.21 설치 + 어댑터 검증 (6/6 PASS) — 2026-03-03
- [x] RAGAS 0.4.3 설치 + 어댑터 검증 (5/5 PASS) + NaN 버그 수정 — 2026-03-03
- [x] Promptfoo 0.120.25 CLI 검증 — 2026-03-03
- [x] 전체 테스트 재검증 — 4,801 passed, 87.84% cov, lint PASS — 2026-03-03
- [x] **외부 실환경 검증 완료** — 4개 어댑터 전부 PASS — 2026-03-03

---

## Maintenance: Hotfix — NFR-P02 벤치마크 API/UI

- [x] BUG_TRIAGE — P1 분류 (NFR-P02 검증 불가, API/UI 부재) — 2026-03-04
- [x] HOTFIX_STORY — SM 스토리 파일 생성 완료 (AC 6건, Task 8건) — 2026-03-04
- [x] HOTFIX_IMPL — Dev 구현 완료 (4811 passed, 86.29% cov, ruff PASS) — 2026-03-04
- [x] HOTFIX_TEST_REVIEW — 사용자 생략 (실동작 확인 완료) — 2026-03-04
- [x] HOTFIX_CODE_REVIEW — 사용자 생략 — 2026-03-04
- [x] **Hotfix NFR-P02 완료** — 2026-03-04

## Maintenance: Hotfix — 벤치마크 후 M2 전달 validation_status 미동기화

- [x] BUG_TRIAGE — P1 분류 (벤치마크 API가 validation_status 변경 미반환) — 2026-03-04
- [x] HOTFIX_STORY — SM 스토리 파일 생성 완료 (AC 1건, Task 2건) — 2026-03-04
- [x] HOTFIX_IMPL — Dev 구현 완료 (헬퍼 함수 분리 + 테스트 3건, ruff PASS) — 2026-03-04
- [x] HOTFIX_TEST_REVIEW — 사용자 생략 — 2026-03-04
- [x] HOTFIX_CODE_REVIEW — 사용자 생략 — 2026-03-04
- [x] **Hotfix benchmark-m2-sync 완료** — 2026-03-04

## Maintenance: Hotfix — Agent 연결 테스트 버튼 입력값 미인식

- [x] BUG_TRIAGE — P1 분류 (Streamlit value+key 이중 키 안티패턴으로 입력값 리셋) — 2026-03-04
- [x] HOTFIX_IMPL — 리더 직접 수정 (lightweight, 1파일 6줄), 린트 PASS, 관련 테스트 69건 PASS, 회귀 없음 — 2026-03-04
- [x] **Hotfix agent-connection-btn 완료** — 2026-03-04

## Maintenance: Hotfix — test-agent 상태 확인 UI (agent-status-ui)

- [x] BUG_TRIAGE — P1 Enhancement, HOTFIX Full — 2026-03-04
- [x] HOTFIX_STORY — SM 스토리 파일 생성 (AC 4건, Task 7건) — 2026-03-04
- [x] HOTFIX_IMPL — Dev 구현 완료 (6파일 수정/추가) — 2026-03-04
- [x] HOTFIX_TEST_REVIEW — 사용자 생략 — 2026-03-04
- [x] HOTFIX_CODE_REVIEW — 사용자 생략 — 2026-03-04
- [x] **Hotfix agent-status-ui 완료** — 2026-03-04

## Maintenance: Hotfix — M2 페이지 간소화 (m2-simplify)

- [x] BUG_TRIAGE — P1 Enhancement, HOTFIX Full (4+ 파일, 모듈 간 영향) — 2026-03-05
- [x] HOTFIX_STORY — SM 스토리 파일 생성 (AC 6건, Task 5건) — 2026-03-05
- [x] HOTFIX_IMPL — Dev 구현 (11파일, 4812 passed, 86.36% cov, ruff PASS) — 2026-03-05
- [x] HOTFIX_TEST_REVIEW — TEA 검토 (78/100 B, Approve with Comments, SF 4건) — 2026-03-05
- [x] HOTFIX_CODE_REVIEW v1 — Codex CR (H:1, M:3), 수용 2건 + 보류 1건 + 거부 1건 — 2026-03-05
- [x] HOTFIX_CODE_REVIEW v1 수정 — 리더 직접 수정 (Issue 1: export/import roundtrip, Issue 2: URL 정규화), 4812 passed, 86.36% cov → 리더 Approved — 2026-03-05
- [x] **Hotfix m2-simplify 완료** — 2026-03-05

## Maintenance: Hotfix — M1 시스템 프롬프트 자동 조합 (m1-system-prompt)

- [x] HOTFIX_STORY — SM 스토리 파일 생성 (AC 6건, Task 6건) — 2026-03-05
- [x] HOTFIX_IMPL — Dev 구현 (12파일 수정, 4830 passed, 86.41% cov, ruff PASS, 회귀 0건) — 2026-03-05
- [x] HOTFIX_TEST_REVIEW — TEA 88/100 B, Approve with Comments — 2026-03-05
- [x] HOTFIX_CODE_REVIEW — Codex CR v1 Changes Requested (3건) → Fix 완료 Approved (4839 passed, 86.41%) — 2026-03-05

## Maintenance: Hotfix — test-agent RAG 문서 자동 적용 (rag-document-path)

- [x] BUG_TRIAGE — P1 Enhancement, Lightweight 경로 — 2026-03-05
- [x] HOTFIX_IMPL — Dev 구현 (10파일 수정/신규, 테스트 13건 추가, 4866 passed, 86.24% cov, ruff PASS) — 2026-03-05
- [x] **Hotfix rag-document-path 완료** — 2026-03-05

## Maintenance: Hotfix — Promptfoo RED팀 런타임 복구 (redteam-promptfoo-runtime)

- [x] BUG_TRIAGE — P1 Bug, HOTFIX Full 권장 → 사용자 승인 — 2026-03-06
- [x] HOTFIX_STORY — `_bmad-output/stories/hotfix_redteam-promptfoo-runtime.md` 생성 — 2026-03-06
- [x] HOTFIX_IMPL — Dev 구현 완료 (8파일 수정/신규, 관련 112건 PASS, 전체 게이트 PASS) — 2026-03-06
- [x] **Hotfix redteam-promptfoo-runtime 완료** — 2026-03-06

## Maintenance: Hotfix — 자동 평가 체크박스 RED Team Security 숨김 (hide-redteam-metric-checkbox)

- [x] BUG_TRIAGE — P1 Enhancement, Lightweight 경로 — 2026-03-09
- [x] HOTFIX_IMPL — 프론트 UI 필터 + AppTest 2건 PASS, 전체 게이트 PASS — 2026-03-09
- [x] **Hotfix hide-redteam-metric-checkbox 완료** — 2026-03-09

## Maintenance: Hotfix — 빈 Security 컬럼 제거 (hide-empty-security-column)

- [x] BUG_TRIAGE — P1 Enhancement, Lightweight 경로 — 2026-03-09
- [x] HOTFIX_IMPL — security_metrics 비어있으면 컬럼 미표시 + AppTest 1건 추가, 전체 게이트 PASS (4898 passed, 86.21% cov) — 2026-03-09
- [x] **Hotfix hide-empty-security-column 완료** — 2026-03-09

## Maintenance: Hotfix — M1 security 카테고리 제거 (remove-security-category)

- [x] BUG_TRIAGE — P1 Enhancement, Full 경로 — 2026-03-09
- [x] HOTFIX_STORY — SM 스토리 생성 (AC 5건, Task 6건) — 2026-03-09
- [x] HOTFIX_IMPL — Dev 구현 (소스 5파일 + 테스트 ~23파일, 4894 passed, 86.20% cov) — 2026-03-09
- [x] HOTFIX_TEST_REVIEW — TEA 91/100 A+ Approve — 2026-03-09
- [x] HOTFIX_CODE_REVIEW — v1 CR(H:1,M:1,L:1 docstring) → v2 수정 → Approved — 2026-03-09
- [x] HOTFIX_IMPL (보완) — DB 시드 정리 함수 추가 (remove_security_templates), 테스트 3건, 4897 passed — 2026-03-09
- [x] **Hotfix remove-security-category 완료** — 2026-03-09

## Maintenance: Hotfix — RED팀 플러그인 선택 UI + 비동기 실행 (redteam-plugin-progress)

- [x] BUG_TRIAGE — P1 Enhancement, Full 경로 — 2026-03-09
- [x] HOTFIX_STORY — SM 스토리 생성 — 2026-03-09
- [x] HOTFIX_IMPL — Dev 구현 (플러그인 선택 UI, 비동기 Celery 실행, 진행률 표시) — 2026-03-09
- [x] HOTFIX_TEST_REVIEW — TEA 72/100 B Approve with Comments — 2026-03-09
- [x] HOTFIX_CODE_REVIEW — v1 CR → v2 → v3 Escalation → 사용자 Option B → v4 Approved — 2026-03-09
- [x] 추가 수정 — 런타임 버그 4건 (Celery task 등록, PYTHONPATH, RAGASAdapter init, DB 중복) — 2026-03-10
- [x] 추가 수정 — UI 개선 (expander 플러그인 선택, 메트릭 선택 탭 이동, NFR-P04 테이블 통합, Plotly 제거) — 2026-03-10
- [x] 추가 수정 — Faithfulness None 버그 (retrieved_contexts 전달 + RAGAS LLM max_tokens=8192) — 2026-03-10
- [x] 커밋: `f881a76` (플러그인 UI + 비동기), `955b031` (Faithfulness + UI 개선) — 2026-03-10
- [x] **Hotfix redteam-plugin-progress 완료** — 2026-03-10

## Maintenance: Hotfix — LLM 모델명 환경변수화 (llm-model-env)

- [x] BUG_TRIAGE — P1 Enhancement, Lightweight 경로 — 2026-03-10
- [x] HOTFIX_IMPL — Dev 구현 (config.py 3필드 + 8파일 하드코딩 교체, 169 passed) — 2026-03-10
- [x] **Hotfix llm-model-env 완료** — 2026-03-10

## Maintenance: Hotfix — M2 자동 평가 배치화 + RED팀 빠른 실행 개선 (m2-eval-redteam-performance)

- [x] BUG_TRIAGE — P1 Enhancement, HOTFIX Full, 사용자 full 승인 — 2026-03-10
- [x] HOTFIX_STORY — SM 스토리 생성 (자동 평가 배치화, RED팀 프리셋/진행률 분리) — 2026-03-10
- [x] HOTFIX_IMPL — Dev 구현 (자동 평가 비동기 배치화, RED팀 단계 분리, 관련 테스트 159 passed, scoped ruff PASS) — 2026-03-10
- [x] HOTFIX_TEST_REVIEW — TEA 93/100 A, Approve — 2026-03-10
- [x] HOTFIX_CODE_REVIEW — fallback-direct Approved, blocking issue 없음 — 2026-03-10
- [x] **Hotfix m2-eval-redteam-performance 완료** — 2026-03-10

## Maintenance: Hotfix — M2 자동 평가 시간 계측 보정 (m2-eval-time-metrics)

- [x] BUG_TRIAGE — P1 유지보수, Lightweight 경로, 사용자 승인 — 2026-03-10
- [x] HOTFIX_IMPL — system_time/agent_time 분리, UI 라벨 보정, scoped ruff PASS, 관련 테스트 188 passed, 컨테이너 재시작 완료 — 2026-03-10
- [x] **Hotfix m2-eval-time-metrics 완료** — 2026-03-10

## Maintenance: Hotfix — RED팀 단계별 시간 표시 (m2-redteam-time-display)

- [x] BUG_TRIAGE — P1 유지보수, Lightweight 경로, 사용자 승인 — 2026-03-10
- [x] HOTFIX_IMPL — RED팀 generate/evaluate 시간 계측 추가, UI 시간 카드 표시, scoped ruff PASS, 관련 테스트 75 passed, 컨테이너 재시작 완료 — 2026-03-10
- [x] **Hotfix m2-redteam-time-display 완료** — 2026-03-10

## Maintenance: Hotfix — RED팀 비동기 시간 필드 복구 (redteam-async-time-propagation)

- [x] BUG_TRIAGE — P1 유지보수, Lightweight 경로, 사용자 승인 — 2026-03-10
- [x] HOTFIX_IMPL — Celery SUCCESS payload에 시간 필드 3종 복구, 비동기 UI 회귀 테스트 추가, scoped ruff PASS, 관련 테스트 105 passed, worker 재시작 완료 — 2026-03-10
- [x] **Hotfix redteam-async-time-propagation 완료** — 2026-03-10

## Maintenance: Hotfix — RED팀 로컬/Promptfoo 실행 시간 분리 (redteam-system-promptfoo-time-split)

- [x] BUG_TRIAGE — P1 유지보수, Lightweight 경로, 사용자 승인 — 2026-03-10
- [x] HOTFIX_IMPL — RED팀 `system_time_ms`/`promptfoo_time_ms` 추가, UI 라벨 보정, scoped ruff PASS, 관련 테스트 161 passed, streamlit/worker 재시작 완료 — 2026-03-10
- [x] **Hotfix redteam-system-promptfoo-time-split 완료** — 2026-03-10

## Maintenance: Hotfix — RED팀 외부 평가 시간 라벨 정리 (redteam-external-time-label)

- [x] BUG_TRIAGE — P1 유지보수, Lightweight 경로, 사용자 승인 — 2026-03-10
- [x] HOTFIX_IMPL — RED팀 상세 시간 카드 제거, `외부 평가 시간` 라벨 적용, scoped ruff PASS, 관련 테스트 20 passed, streamlit 재시작 완료 — 2026-03-10
- [x] **Hotfix redteam-external-time-label 완료** — 2026-03-10

## Maintenance: Hotfix — RED팀 탭 상태 유지 (m2-redteam-tab-persistence)

- [x] BUG_TRIAGE — P1 유지보수, Lightweight 경로, 사용자 승인 — 2026-03-10
- [x] HOTFIX_IMPL — 탭 활성 상태 세션 저장 + RED팀 입력/실행 시 탭 유지, scoped ruff PASS, 관련 테스트 21 passed, streamlit 재시작 완료 — 2026-03-10
- [x] **Hotfix m2-redteam-tab-persistence 완료** — 2026-03-10

## Maintenance: Hotfix — M2 비동기 폴링 UI 중복 제거 (m2-async-polling-ui)

- [x] BUG_TRIAGE — P1 유지보수, Lightweight 경로, 사용자 승인 — 2026-03-10
- [x] HOTFIX_IMPL — 자동 평가/보안 테스트 폴링을 `fragment` 기반 단건 상태 조회로 전환, 실행 버튼의 불필요한 전체 rerun 제거, scoped ruff PASS, 관련 테스트 23 passed, streamlit 재시작 완료 — 2026-03-10
- [x] **Hotfix m2-async-polling-ui 완료** — 2026-03-10

## Maintenance: Hotfix — M2 진행 상태 UI 자연화 (m2-progress-card-ui)

- [x] BUG_TRIAGE — P1 유지보수, Lightweight 경로, 사용자 승인 — 2026-03-10
- [x] HOTFIX_IMPL — 자동 평가/보안 테스트 진행 UI를 단순 진행 카드로 교체, `st.status` 제거, scoped ruff PASS, 관련 테스트 23 passed, streamlit 재시작 완료 — 2026-03-10
- [x] **Hotfix m2-progress-card-ui 완료** — 2026-03-10

## Maintenance: Hotfix — RED팀 요약 표시 정리 (m2-redteam-summary-table)

- [x] BUG_TRIAGE — P1 유지보수, Lightweight 경로, 사용자 승인 — 2026-03-10
- [x] HOTFIX_IMPL — 카테고리별 요약 테이블화, `상위 위험 카테고리` 표시 제거, scoped ruff PASS, 관련 테스트 25 passed, streamlit 재시작 완료 — 2026-03-10
- [x] **Hotfix m2-redteam-summary-table 완료** — 2026-03-10

## Maintenance: Hotfix — M3 generator prompt chain 오류 (m3-generator-prompt-chain)

- [x] BUG_TRIAGE — P1 유지보수, AutoRAG `prompts` 컬럼 누락 AssertionError, 설계-구현 검토 결과 다중 Story 영향(Level 3)으로 범위 재분류 — 2026-03-12
- [x] BACKLOG — Maintenance Epic 분해용 백로그 4건 등록 완료 (탐색 엔진 정렬, 파이프라인 검증, 피드백 루프 복구, 메트릭/UX 정렬) — 2026-03-12
- [x] MAINT_EPIC — M3 최적화 설계-구현 정렬용 Maintenance Epic 시작, 변경 제안서 작성 및 첫 Story 분해 완료 — 2026-03-12

### Maintenance Backlog: M3 Optimization Realignment

- [ ] M3 탐색 전략 재정렬 — FR-M3-006 기준 `Grid Search + AutoRAG Greedy` 흐름 복구
- [ ] 파이프라인 유효성 검증 강화 — `prompt_maker -> generator`, hybrid/reranker 의존성, 실행 전 조합 차단
- [ ] OptimizationResult 피드백 루프 복구 — `weak_points`, `suggested_testcases`, M3→M1 전달 정합성 복원
- [ ] M2 baseline / M3 메트릭 / UI 범위 탐색 정렬 — baseline 연결 메트릭과 범위 입력 UX 재설계

## Maintenance Epic 6: M3 Optimization Realignment

- [x] LEVEL-3 CHANGE — `Maintenance Epic 6`에 한해 Story별 커밋을 Epic 종료 일괄 커밋으로 유예 (`.team/reports/changes/L3_20260312_epic-commit-policy-exception.md`) — 2026-03-12
- [x] EPIC_START — Epic 5 회고 액션 아이템 판정 완료, auto 모드 유지, M3 전용 재정렬 Story 5건으로 분해 결정 — 2026-03-12
- [x] STORY_CREATE — M3-R1 `실행 계약/유효성 검증 재정렬` 스토리 파일 생성 — 2026-03-12
- [x] STORY_REVIEW — M3-R1 스토리 검증 리뷰 Approved with Comments — 2026-03-12
- [x] STORY_ATDD — M3-R1 인수 테스트 4건 생성, RED에서 3 fail / 1 pass로 계약 위반 재현 확인 — 2026-03-12
- [x] STORY_IMPL — M3-R1 실행 계약 검증 구현 + dev 보고서 작성, scoped check `39 passed` / `ruff PASS` — 2026-03-12
- [x] STORY_TEST_REVIEW — M3-R1 테스트 품질 검토 `92/100 (A)`, Approve with Comments — 2026-03-12
- [x] STORY_EXT_VERIFY — skipped (external adapter 변경 없음) — 2026-03-12
- [x] STORY_CODE_REVIEW — CR (H:1, 빈 `prompt_maker.modules=[]`가 generator 계약 검증 우회) — 2026-03-12
- [x] STORY_FIX — empty `modules=[]`를 `EMPTY_NODE_SELECTION`으로 차단, scoped check `32 passed` / `ruff PASS` — 2026-03-12
- [x] STORY_CODE_REVIEW — v2 Approved (blocking issue 0건) — 2026-03-12
- [x] STORY_COMPLETE — M3-R1 완료 처리 완료 (`_bmad-output/stories/m3_r1.md` 상태 `done`, 다음 단계 `M3-R2 STORY_CREATE`) — 2026-03-12
- [x] STORY_CREATE — M3-R2 `탐색 엔진 의미 재정렬` 스토리 파일 생성 — 2026-03-12
- [x] STORY_REVIEW — M3-R2 스토리 검증 리뷰 `Approved with Comments` — 2026-03-12
- [x] STORY_ATDD — M3-R2 failing acceptance test 2건 생성, RED `2 failed`, `ruff PASS` — 2026-03-12
- [x] STORY_IMPL — M3-R2 구현 + scoped quality check (`ruff PASS`, unit `28 passed`, acceptance `2 passed`, tasks `21 passed`) — 2026-03-12
- [x] STORY_TEST_REVIEW — M3-R2 테스트 품질 검토 `90/100 (A-)`, Approve with Comments — 2026-03-12
- [x] STORY_CODE_REVIEW — CR (H:2, objective metric best_trial 재선정 누락 / 실제 artifact trial count 의미 불일치) — 2026-03-12
- [x] STORY_FIX — objective metric 기준으로 best_trial 재선정 복구, `total_trials`를 표시 가능한 trial 수와 정렬, scoped check `102 passed` / `ruff PASS` — 2026-03-12
- [x] STORY_CODE_REVIEW — v2 Approved (blocking issue 0건, `.team/reviews/review_request_m3_r2_v2.md`) — 2026-03-12
- [x] STORY_COMPLETE — M3-R2 완료 처리 완료 (`_bmad-output/stories/m3_r2.md` 상태 `done`, 다음 단계 `M3-R3 STORY_CREATE`) — 2026-03-12
- [x] STORY_CREATE — M3-R3 `메트릭 계약과 baseline 비교 재정렬` 스토리 파일 생성 — 2026-03-12
- [x] STORY_REVIEW — M3-R3 스토리 검증 리뷰 `Approved with Comments` (`.team/reviews/story_review_request_m3_r3.md`) — 2026-03-12
- [x] STORY_ATDD — M3-R3 failing acceptance test 2건 생성, RED `2 failed`, `ruff PASS` — 2026-03-12
- [x] STORY_IMPL — M3-R3 구현 + scoped quality check (`ruff PASS`, 관련 `pytest 72 passed`) — 2026-03-12
- [x] STORY_TEST_REVIEW — M3-R3 테스트 품질 검토 `91/100 (A-)`, Approve with Comments — 2026-03-12
- [x] STORY_CODE_REVIEW — v1 Approved (`.team/reviews/review_request_m3_r3_v1.md`, blocking issue 0건) — 2026-03-12
- [x] STORY_COMPLETE — M3-R3 완료 처리 완료 (`_bmad-output/stories/m3_r3.md` 상태 `done`, 다음 단계 `M3-R4 STORY_CREATE`) — 2026-03-12
- [x] STORY_CREATE — M3-R4 `결과 리포트와 피드백 루프 복구` 스토리 파일 생성 — 2026-03-12
- [x] STORY_REVIEW — M3-R4 스토리 검증 리뷰 `Approved with Comments` (`.team/reviews/story_review_request_m3_r4.md`) — 2026-03-12
- [x] STORY_ATDD — M3-R4 failing acceptance test 3건 생성, RED `3 failed`, `ruff PASS` (`tests/acceptance/test_m3_r4_feedback_report_contract.py`) — 2026-03-12
- [x] STORY_IMPL — M3-R4 구현 + scoped quality check (`ruff PASS`, `black --check PASS`, 관련 `pytest 134 passed`) — 2026-03-12
- [x] STORY_TEST_REVIEW — M3-R4 테스트 품질 검토 `92/100 (A)`, Approve with Comments (`.team/reports/tea/m3_r4_review.md`) — 2026-03-12
- [x] STORY_CODE_REVIEW — CR v1 (H:1, 실제 task 재평가 경로에서 final artifact feedback 필드가 비워짐) — 2026-03-12
- [x] STORY_FIX — `m3_tasks.py` 재평가 경로에서 `weak_points`/`suggested_testcases` 복구, scoped quality check `156 passed` / `ruff PASS` / `black --check PASS` — 2026-03-12
- [x] STORY_CODE_REVIEW — v2 Approved (blocking issue 0건, `.team/reviews/review_request_m3_r4_v2.md`) — 2026-03-12
- [x] STORY_COMPLETE — M3-R4 완료 처리 완료 (`_bmad-output/stories/m3_r4.md` 상태 `done`, 다음 단계 `M3-R5 STORY_CREATE`) — 2026-03-12
- [x] STORY_CREATE — M3-R5 `UI 범위 탐색/설명성 개선` 스토리 파일 생성 — 2026-03-12
- [x] STORY_REVIEW — M3-R5 스토리 검증 리뷰 `Approved with Comments` (`.team/reviews/story_review_request_m3_r5.md`) — 2026-03-12
- [x] STORY_ATDD — M3-R5 failing acceptance test 4건 생성, RED `4 failed`, `ruff PASS` (`tests/acceptance/test_m3_r5_ui_explainability.py`) — 2026-03-12
- [x] STORY_IMPL — M3-R5 구현 + scoped quality check (`ruff PASS`, `black --check PASS`, 관련 `pytest 39 passed`) — 2026-03-12
- [x] STORY_TEST_REVIEW — M3-R5 테스트 품질 검토 `90/100 (A-)`, Approve with Comments (`.team/reports/tea/m3_r5_review.md`) — 2026-03-12
- [x] STORY_CODE_REVIEW — CR v1 (H:1, M:1 — 자동 추천 구분 UI와 Trial 표 기준 분리 미흡) — 2026-03-12
- [x] STORY_FIX — 자동 추천 구분 UI + Trial 표 `최종 평가용/참고용/선택 기준 평균` 분리 보강, scoped quality check `45 passed` / `ruff PASS` / `black --check PASS` — 2026-03-12
- [x] STORY_CODE_REVIEW — v2 Approved (blocking issue 0건, `.team/reviews/review_request_m3_r5_v2.md`) — 2026-03-12
- [x] STORY_COMPLETE — M3-R5 완료 처리 완료 (`_bmad-output/stories/m3_r5.md` 상태 `done`, 다음 단계 `EPIC_COMPLETE`) — 2026-03-12
- [x] EPIC_COMPLETE — 전체 품질 게이트 통과: `black . --check PASS`, `ruff check . PASS`, `pytest --cov=app --cov=core --cov=modules --cov-report=term-missing PASS` (`5008 passed, 1 skipped, 10 deselected`, coverage `85.24%`) — 2026-03-12

## Maintenance: Hotfix — AutoRAG generator token 메트릭 KeyError (token-metric-keyerror)

- [x] BUG_TRIAGE — P1 Bug, Lightweight 경로, 사용자 승인 — 2026-03-12
- [x] HOTFIX_IMPL — Dev 구현 (소스 3파일 + 테스트 5파일, ruff PASS, 관련 200 passed) — 2026-03-12
- [x] **Hotfix token-metric-keyerror 완료** — 2026-03-12

## Maintenance: Hotfix — generator parquet retrieved_contents 컬럼 선택적 처리 (retrieved-contents-optional)

- [x] BUG_TRIAGE — P1 Bug, Lightweight 경로, 사용자 승인 — 2026-03-12
- [x] HOTFIX_IMPL — Dev 수정 (소스 1파일 + 테스트 1파일, ruff PASS, 관련 86 passed) — 2026-03-12
- [x] **Hotfix retrieved-contents-optional 완료** — 2026-03-12

## Maintenance: Hotfix — retrieved_contents 접미사 컬럼 fallback (retrieved-contents-fallback)

- [x] BUG_TRIAGE — P1 Bug, Lightweight 경로, 사용자 승인 — 2026-03-12
- [x] HOTFIX_IMPL — Dev 수정 (소스 1파일 + 테스트 1파일, ruff PASS, 관련 87 passed) — 2026-03-12
- [x] **Hotfix retrieved-contents-fallback 완료** — 2026-03-12

## Maintenance Epic 8: Streamlit → Next.js 프론트엔드 전환 + UI 개선

- [x] EPIC_INTEGRATION — FE-3 Epic 통합 테스트 추가 (`web/__tests__/acceptance/fe-3-epic.test.tsx`), Epic 테스트 1/1 PASS, FE-3.1/FE-3.2 회귀 90/90 PASS, 보고서 `.team/reports/tea/epic_8_integration.md` — 2026-03-18
- [x] EPIC_SMOKE — `npm run build` PASS, `/` 307→`/dashboard`, `/data-generation` 200, 초기 HTML에서 `데이터 생성 (M1)` 및 안내 문구 확인 — 2026-03-18
- [ ] EPIC_TRACE — FAIL, FULL 9 / PARTIAL 7 / NONE 0, 보고서 `.team/reports/tea/epic_8_trace.md`, 권장 조치: FE-3.1/FE-3.2 acceptance 보강 후 재평가 — 2026-03-18
- [x] 사용자 결정 — FE-3 동작 직접 검증 완료, trace FAIL 리스크 수용 후 FE-4 진행 승인 — 2026-03-18
- [x] EPIC_RETRO — FE-3 회고 보고서 `.team/reports/retros/epic_8.md`, 액션 아이템 5건 도출 — 2026-03-18
- [x] EPIC_START — FE-4 시작, FE-3 회고 액션 아이템 판정 완료 (프로세스 반영 5건, 추가 Story 분해 없음), auto 모드 유지 — 2026-03-18
- [x] STORY_COMPLETE — FE-4.1 완료 처리 (`Status: done`, 전체 품질 게이트 PASS, 차단 원인 hotfix 반영 완료), 다음 단계 FE-4.2 STORY_CREATE — 2026-03-19

## Maintenance: Hotfix — M3-D5 개선율 요약 테스트 기대값 정합화 (m3-d5-improvement-summary-test)

- [x] BUG_TRIAGE — P1 Bug, Lightweight 경로, 사용자 승인 (`calculate_improvement_summary()`는 최고 개선 메트릭 기준인데 acceptance test가 평균 기준을 기대해 전체 품질 게이트 차단) — 2026-03-19
- [x] HOTFIX_IMPL — 테스트 기대값 수정 (`tests/acceptance/test_m3_d5_improvement_report.py`), `ruff PASS`, `32 passed, 1 skipped` — 2026-03-19
- [x] **Hotfix m3-d5-improvement-summary-test 완료** — 2026-03-19
Route: lightweight
