# Epic 4 회고 보고서

## 메타데이터

- **Epic**: Epic 4 — M3 LLM/RAG 최적화 모듈
- **기간**: 2026-03-02 (단일 일자 내 완료)
- **Stories**: 6/6 P0 완료 (100%), Story 4.7~4.8은 P1으로 제외
- **작성일**: 2026-03-02
- **이전 회고**: Epic 3 회고 (2026-03-02)

---

## Epic 요약

### 전달 메트릭

| 항목 | 값 |
|------|-----|
| 완료된 Story 수 | 6/6 P0 (100%) |
| 최종 테스트 수 | 3,663 passed (Docker 3 failed, DB 통합 22 errors — 기존) |
| 최종 커버리지 | 89% (기준: 80%) |
| TEA 점수 범위 | 88 ~ 93/100 (평균 약 91.5) |
| 코드 리뷰 라운드 | 총 약 8회 (Story당 1~2라운드, Story 4.5/4.6은 Step 4 불필요) |
| 인수 테스트 AC 커버리지 | 14/14 AC (FULL 14, PARTIAL 0) |
| Epic 4 관련 테스트 | 727건 (인수 475 + 단위 177 + 작업/라우트 43 + 통합 41) |
| 통합 테스트 | 41개 (Epic 완료 Step A-1) |
| Smoke 검증 | 9/9 PASS |

### 품질 및 기술 추이

| 항목 | Story 4.1 | Story 4.3 | Story 4.6 | 추세 |
|------|-----------|-----------|-----------|------|
| 테스트 수 | 2,993 | 3,349 | 3,663 | 지속 증가 (+670) |
| 커버리지 | 90.87% | 88% | 88.66% | 하락 후 안정 |
| TEA 점수 | 91 | 88 | 93 | Celery Story 하락 후 회복 |

### 구현된 M3 모듈 컴포넌트

- **AutoRAGAdapter 확장** (Story 4.1): create_optimization_yaml, parse_optimization_result, run_optimization(subprocess CLI), extract_best_config, 5개 에러 코드
- **M3Analyzer** (Story 4.1, 4.6): identify_optimization_targets (EvaluationResult → WeakPoint + SuggestedTestCase), threshold 커스터마이즈, priority 할당
- **PipelineNodeRegistry** (Story 4.2): 8개 노드, 40개 모듈, 카테고리별 조회
- **MetricRegistry** (Story 4.2): 3개 카테고리 (retrieval/token/generation), 14종 지표
- **PipelineConfigBuilder** (Story 4.2): 빌더 패턴, 노드/모듈/하이퍼파라미터/strategy/metrics 설정, AutoRAG YAML 생성
- **M3Service** (Story 4.1~4.6): analyze_targets, create_pipeline_config, get_pipeline_registry, run_optimization, transfer_feedback
- **OptimizationRunRecord** (Story 4.3): ORM 모델, 15개 컬럼, FK(experiments, evaluation_runs), Alembic 마이그레이션
- **Celery m3.optimize** (Story 4.3): _M3TaskBase(on_failure), autoretry(ConnectionError/TimeoutError), Worker DI(_init_m3_worker_deps), DB CRUD 독립 함수, 시간 측정
- **M3ReportService** (Story 4.4): generate_report (node_configs 파싱, improvement_rate, meets_target), generate_yaml_bytes, 방어적 파싱 (node_lines + flat dict)
- **M3 Streamlit 대시보드** (Story 4.5): 4_optimization.py, M3ApiClient(8개 메서드), Plotly 차트 3종(trial_comparison, parameter_impact, improvement_gauge), YAML 다운로드
- **Transfer /feedback API** (Story 4.6): TransferFeedbackRequest/Response, POST /feedback, S3 JSON 저장, M3→M1 피드백 경로

---

## 잘한 점 (What Went Well)

### 1. 코드 리뷰 사이클이 Epic 3 대비 크게 줄었다

Epic 3에서 Story 3.7이 5라운드, Story 3.2가 3라운드의 코드 리뷰를 소요한 것에 비해, Epic 4는 모든 Story가 1~2라운드 이내에 Approved를 받았다. 특히 Story 4.5와 4.6은 Step 4(수정 사이클) 자체가 불필요했다.

| Story | 코드 리뷰 라운드 | 수용/거부 |
|-------|-----------------|----------|
| 4.1 | v1 CR → v2 Approved | 수용 7건, 설계 결정 1건 |
| 4.2 | v1 AwC → 4건 수정 → Approved | 수용 4건 |
| 4.3 | v1 CR → 4건 수정 → Approved | 수용 4건, 참고 7건 |
| 4.4 | v1 AwC → 3건 수정 → Approved | 수용 4건, 거부 3건 |
| 4.5 | Approved with Comments | Step 4 불필요 |
| 4.6 | Approved with Comments | Step 4 불필요 |

**원인 분석**: Epic 3 회고 액션 아이템 AI-P1(Celery 사전 체크리스트)이 Story 4.3에서 효과를 발휘했다. m2_tasks.py 참조 패턴, 네트워크/비즈니스 에러 분리, on_failure 예외별 분기를 Dev에게 사전 제공한 결과, Celery Story임에도 1라운드 수정으로 종료되었다.

### 2. 역할별 Agent 분리 호출이 Epic 전체에서 준수되었다

Epic 3 초기(Story 3.1~3.2)에서 발생한 "단일 Agent 다중 역할" 위반이 Epic 4에서는 단 한 건도 발생하지 않았다. SM, TEA, Dev, 코드 리뷰어가 모두 별도 Agent로 호출되었고, 리더의 Step 게이트 검증, decisions.md 기록, progress.md 갱신이 매 Step마다 수행되었다.

이는 글로벌 CLAUDE.md에 원칙 8("Agent 1회 호출 = 역할 1개 + Step 1개")과 금지사항 18이 명문화된 효과이다.

### 3. Epic 3 회고 액션 아이템 이행률이 높았다 (8/9)

9개 액션 아이템 중 8개가 이행되었다 (아래 "이전 회고 추적" 섹션 상세). 특히:
- **AI-P1 (Celery 사전 체크리스트)**: Story 4.3에서 m2_tasks.py 참조 + autoretry 설정 + on_failure 패턴을 Dev에게 사전 제공 → 1라운드 수정으로 종료
- **AI-P3 (UI 세션 상태 검증)**: Story 4.5에서 m3_ 접두사 사용, session_state 키 관리가 인수 테스트로 검증됨
- **AI-C3 (Celery task 패턴 표준화)**: Story 4.3이 m2_tasks.py를 참조 구현으로 활용하여 _M3TaskBase, _init_m3_worker_deps 등 동일 패턴 적용

### 4. 추적성 매핑이 4번째 연속 100% FULL을 달성했다

14개 AC 전부 FULL 커버리지를 달성하여 Epic 1(47/47), Epic 2(28/28), Epic 3(28/28)에 이어 프로젝트 전체에서 FULL 100%를 유지했다. 인수 테스트 475건, 단위 테스트 177건, 통합 41건, 작업/라우트 43건으로 총 727건의 테스트가 모두 통과했다.

### 5. Codex 외부 리뷰 한도 초과에 대한 폴백이 잘 동작했다

Epic 4 시작 시점에서 Codex CLI 사용량 한도가 초과되어 모든 외부 리뷰(스토리 파일 리뷰 + 코드 리뷰)를 내부 폴백(bmad-bmm-create-story Validate Mode, bmad-bmm-code-review)으로 전환했다. 폴백 전환에도 불구하고:
- 스토리 파일 리뷰: 6건 모두 Approved with Comments (구조적 문제 없음)
- 코드 리뷰: 이슈 발견 품질이 Codex와 유사한 수준 유지
- 리뷰 라운드 감소: 오히려 Epic 3보다 줄어든 코드 리뷰 사이클

이는 프로젝트가 성숙해지면서 반복되는 패턴(어댑터, 서비스, Celery task)에 대한 Dev/TEA의 숙련도가 높아졌음을 보여준다.

---

## 개선이 필요한 점 (What Needs Improvement)

### 1. 커버리지가 89%로 추가 하락했다

Epic 3 완료 시 91%이던 커버리지가 Epic 4 완료 시 89%로 추가 하락했다 (Epic 2: 95.83% → Epic 3: 91% → Epic 4: 89%).

| 커버리지 하락 원인 | 영향 |
|-------------------|------|
| m3_tasks.py 14% 커버리지 | Celery Worker 실행 경로, _execute_optimization 헬퍼 대부분 미커버 |
| m2_tasks.py 31% 커버리지 (Epic 3 이월) | 동일 문제 지속 |
| Worker 초기화/signal 핸들러 | pytest 환경에서 시뮬레이션 불가 |

**원인**: Epic 3 회고에서 AI-T1(커버리지 91→95% 복원)을 Story 4.3에서 task 로직 분리로 해소하기로 했으나, 실제로는 m3_tasks.py도 m2_tasks.py와 동일한 구조로 구현되어 커버리지가 오히려 1% 추가 하락했다. "task 비즈니스 로직을 데코레이터 밖으로 추출"이라는 구체적 조치가 실행되지 않았다.

80% 기준은 충족하지만, Epic 1~2에서 유지하던 95%+ 수준과의 격차가 계속 벌어지고 있다.

### 2. Celery task 실행 경로의 테스트 부족이 반복되고 있다

TEA 리뷰에서 Story 4.3에 P2 이슈 2건이 지적되었다:
- _execute_optimization 헬퍼의 실제 DB CRUD 호출 순서, S3 업로드, 시간 측정, 에러 경로별 보상 로직이 미검증
- _M3TaskBase.on_failure의 실제 보상 로직(backend.get_task_meta → optimization_run_id 추출 → _update_optimization_run) 미검증

이는 Epic 3 Story 3.7에서도 동일하게 지적된 문제로, Celery task 내부 로직 테스트의 구조적 어려움이 해소되지 않고 있다.

### 3. best_config 데이터 구조 불일치 리스크가 잔존한다

Story 4.4 폴백 리뷰에서 I-1으로 지적된 best_config JSONB 구조 문제가 있었다. 스토리 파일은 node_lines 리스트 구조를 가정했으나, 실제 AutoRAG의 _parse_single_trial은 flat dict 구조를 반환할 수 있다. M3ReportService에서 방어적 파싱(node_lines + flat dict 양쪽 처리)으로 대응했으나, 이는 실환경 AutoRAG 출력과 대조하지 않은 추측에 기반한 방어이다.

외부 라이브러리 실환경 미검증 기술 부채(Epic 2부터 이월)의 구체적 발현 사례이다.

---

## 핵심 교훈 (Key Insights)

### 1. 회고 액션 아이템의 "사전 체크리스트" 전달 방식이 가장 효과적이다

Epic 3 회고의 AI-P1(Celery 사전 체크리스트)이 Epic 4 Story 4.3에서 명확한 효과를 보여주었다. Epic 3 Story 3.7이 5라운드 코드 리뷰를 소요한 반면, Epic 4 Story 4.3은 1라운드로 종료되었다. 차이점은:

- **Epic 3**: Dev가 Celery 패턴을 처음 구현하면서 시행착오 반복
- **Epic 4**: "네트워크 에러 vs 비즈니스 에러 분리", "on_failure 예외별 분기", "Worker 초기화 패턴", "autoretry_for에 비즈니스 예외 포함 금지" 체크리스트가 Dev에게 사전 제공됨

이 패턴은 "인식 수준의 권고"보다 "구체적 체크리스트 + 참조 구현 경로"가 훨씬 효과적임을 보여준다.

### 2. 프로젝트 성숙도가 코드 리뷰 효율에 직접 영향한다

Epic 4의 코드 리뷰 라운드가 전반적으로 줄어든 것은 Celery 체크리스트뿐 아니라 다음 요인도 작용했다:
- 어댑터 패턴(Story 4.1)이 AutoRAGAdapter 확장이라는 반복 작업이어서 기존 패턴 그대로 적용
- 서비스/스키마/API/DI 패턴이 Story 4.2~4.6에서 거의 동일한 구조로 반복
- Dev가 M2 Celery 패턴(m2_tasks.py)을 그대로 복사하여 M3에 적용

반복되는 아키텍처 패턴에서는 코드 리뷰가 "새로운 설계 이슈 발견"보다 "기존 패턴 준수 확인"에 집중하게 되어, 리뷰 효율이 자연스럽게 향상된다.

### 3. 커버리지 하락은 Celery task가 추가될 때마다 누적된다

Epic 3(m2_tasks.py 31%) → Epic 4(m3_tasks.py 14%)에서 확인된 패턴: Celery task 파일이 추가될 때마다 커버리지가 약 1~2% 하락한다. Epic 5에서 파이프라인 Celery task가 추가되면 추가 하락이 예상된다.

근본 원인은 Celery task 데코레이터 내부에 비즈니스 로직(DB CRUD, S3 저장, 시간 측정)이 포함되어 있어 pytest에서 직접 호출이 어렵다는 것이다. "task 함수는 오케스트레이션만, 비즈니스 로직은 서비스 계층으로 추출"이라는 원칙이 아직 적용되지 않았다.

### 4. 방어적 파싱은 실환경 검증을 대체하지 못한다

Story 4.4의 best_config 방어적 파싱(node_lines + flat dict 양쪽 처리)은 좋은 코딩 관행이지만, 실제 AutoRAG가 어떤 구조를 반환하는지 모르는 상태에서의 "추측 기반 방어"이다. 실환경 검증이 수행되지 않은 상태에서는 이런 방어 로직이 오히려 잘못된 가정을 숨길 수 있다.

### 5. 폴백 리뷰 전략이 프로젝트 연속성을 보장했다

Codex 외부 리뷰가 사용량 한도로 불가능한 상황에서, 내부 폴백(bmad-bmm-code-review)으로 전환하여 프로젝트 진행이 중단되지 않았다. 이는 글로벌 CLAUDE.md에 정의된 "외부 리뷰 폴백 전략"이 실제로 필요한 상황에서 작동한 사례이다.

---

## 기술 부채 (Technical Debt)

### TD-1: 커버리지 지속 하락 (95% → 91% → 89%) (Priority: High)

- **현황**: Celery task 파일(m2_tasks.py 31%, m3_tasks.py 14%)의 낮은 커버리지가 전체 커버리지를 끌어내리고 있음
- **영향**: Epic 5에서 파이프라인 task가 추가되면 추가 하락 예상
- **해소 방안**: (1) task 함수에서 비즈니스 로직을 서비스 계층으로 추출, (2) DB CRUD 독립 함수를 별도 모듈로 분리하여 단위 테스트, (3) _execute_optimization/_async_run_* 헬퍼를 직접 테스트 가능하게 리팩토링
- **담당 시점**: Epic 5 Story 5.1 구현 전 선행 리팩토링 권장

### TD-2: AutoRAG/RAGAS/Promptfoo 실환경 미검증 (Priority: High, 이월)

- **현황**: 3개 외부 라이브러리 모두 Mock 기반 검증만 수행. 실제 CLI 실행, 실제 API 호출 미검증. Epic 2부터 3회 연속 이월
- **영향**: best_config 데이터 구조 불일치, CLI 인자 형식 불일치, 결과 파싱 오류 등이 배포 시점에서 발견될 리스크
- **해소 방안**: Docker 환경에서 Node.js + Promptfoo + AutoRAG + RAGAS 설치 후 어댑터 통합 테스트. `@pytest.mark.external` 마커 분리
- **담당 시점**: Epic 5 또는 CI/CD 구축 시

### TD-3: Docker 테스트 미검증 (Priority: Medium, Epic 1 이월)

- **현황**: Epic 1에서 이월된 3 failed(Docker Compose) + DB 통합 테스트 22 errors 지속
- **해소 방안**: CI/CD 환경에서 Docker 기동 테스트 별도 실행
- **담당 시점**: Epic 5

### TD-4: pipeline_run_id FK 미연결 (Priority: Low, Epic 1 이월)

- **현황**: llm_cost_tracking.pipeline_run_id에 FK 제약 없음
- **해소 방안**: pipeline_runs 테이블 구현 시(Epic 5, Story 5.1) Alembic 마이그레이션으로 FK 추가
- **담당 시점**: Epic 5

### TD-5: DB 연동 API Smoke 미검증 (Priority: Medium, Epic 2 이월)

- **현황**: DB 미기동 런타임 환경에서 DB 연동 API 엔드포인트의 실제 동작 미검증
- **해소 방안**: Docker Compose 환경에서 PostgreSQL + FastAPI 기동 후 API 호출 테스트
- **담당 시점**: Epic 5

### TD-6: Celery task 실행 경로 단위 테스트 부재 (Priority: Medium, 신규)

- **현황**: m2_tasks.py, m3_tasks.py의 _execute_* 헬퍼와 on_failure 보상 로직이 단위 테스트로 커버되지 않음. TEA가 Story 3.7, 4.3에서 반복 지적
- **해소 방안**: Worker DI 의존성을 Mock하여 _execute_* 헬퍼를 직접 호출하는 테스트 추가
- **담당 시점**: Epic 5 Story 5.1 (파이프라인 task 구현 시 함께 해소)

---

## 이전 회고 추적 (Previous Retro Follow-Through)

### Epic 3 회고 액션 아이템 이행 결과

| ID | 항목 | 이행 여부 | 근거 |
|----|------|----------|------|
| AI-P1 | Celery 비동기 사전 체크리스트 | **이행됨** | Story 4.3 Step 2에서 Dev에게 m2_tasks.py 참조 + autoretry/on_failure/Worker DI 체크리스트 사전 제공. 코드 리뷰 1라운드 수정으로 종료 (Epic 3 Story 3.7은 5라운드) |
| AI-P2 | 역할별 Agent 분리 호출 준수 | **이행됨** | Epic 4 전체 6 Story에서 역할별 별도 Agent 호출 준수. 다중 역할 위반 0건 |
| AI-P3 | UI Story 세션 상태 검증 | **이행됨** | Story 4.5에서 m3_ 접두사 사용, 인수 테스트(test_story_4_5_optimization_ui.py)에서 session_state 키 검증 포함 |
| AI-T1 | 커버리지 91→95% 복원 | **미이행** | Story 4.3에서 task 로직 분리를 의무화했으나, m3_tasks.py도 m2_tasks.py와 동일 구조로 구현. 커버리지 89%로 오히려 추가 하락 |
| AI-T2 | 외부 라이브러리 실환경 검증 | **이월** | Epic 5 예정. 사유: 로컬 개발 환경에 AutoRAG/S3 인스턴스 없음 |
| AI-C1 | AutoRAG 최적화 CLI 조사 선행 | **이행됨** | Story 4.1 Step 1에서 SM이 AutoRAG optimize 명령, CLI 인자, 결과 디렉토리 구조를 조사하여 스토리 파일에 반영 |
| AI-C2 | TEA 스코어 90+ 유지 | **5/6 충족** | Story 4.1(91), 4.2(93), 4.4(91), 4.5(93), 4.6(93) 충족. Story 4.3(88)만 미달 — Celery Story 하락 패턴 재현 |
| AI-C3 | Celery task 패턴 표준화 | **이행됨** | Story 4.3에서 m2_tasks.py를 참조 구현으로 활용. _M3TaskBase, _init_m3_worker_deps, autoretry, on_failure 동일 패턴 적용 |
| AI-C4 | 커버리지 기준 관리 | **부분 이행** | 91% 미만 조기 경고는 적용했으나, 실제 커버리지가 89%로 하락. 추가 하락 방지 조치(task 로직 분리)가 미실행 |

### 이행 분석

**높은 효과**: AI-P1(Celery 체크리스트)은 코드 리뷰 라운드를 5→1로 극적으로 줄인 가장 효과적인 액션 아이템이었다. "구체적 체크리스트 + 참조 구현 경로"가 "인식 수준 권고"보다 압도적으로 효과적임이 재확인되었다.

**미이행 패턴**: AI-T1(커버리지 복원)은 "Story 4.3에서 task 로직 분리 의무화"로 계획했으나, 실제로는 m2_tasks.py와 동일 구조를 그대로 복제했다. "의무화"라는 선언만으로는 Dev가 기존 패턴을 변경하지 않는다는 교훈이다. 구체적인 리팩토링 Task를 별도 Story 또는 Step으로 분리해야 했다.

**Celery Story TEA 점수 하락 패턴**: AI-C2(TEA 90+)에서 Story 4.3(88)만 미달. Epic 3 Story 3.7(88)과 동일한 패턴으로, Celery 비동기 Story는 task 실행 경로의 구조적 테스트 한계로 인해 TEA 점수가 하락하는 것이 반복되고 있다.

---

## Epic 5 준비 사항 (Next Epic Preparation)

### Epic 5 개요

**Epic 5: 통합 파이프라인 및 메인 대시보드** — 3 Stories (5.1 P0, 5.2~5.3 P1)

M1(합성데이터 생성) → M2(테스트 자동화) → M3(LLM/RAG 최적화)를 Celery Canvas chain으로 연결하여 전체 파이프라인을 자동 실행하고, 메인 대시보드에서 결과를 통합 조회하는 기능.

주요 구현 내용:
- Story 5.1: Celery Canvas M1→M2→M3 파이프라인 chain 실행, pipeline_runs 테이블, 파이프라인 상태 관리 API
- Story 5.2 (P1): 메인 대시보드 (3개 모듈 결과 통합 조회)
- Story 5.3 (P1): 실험 비교 및 히스토리

### Epic 4 의존성 확인

| Epic 5 필요 항목 | 제공 Epic/Story | 상태 | 비고 |
|------------------|----------------|------|------|
| M1Service (데이터 생성) | Epic 2 | Ready | 배치 생성 + Celery m1_tasks |
| M2Service (테스트 자동화) | Epic 3 | Ready | 평가 실행 + Celery m2_tasks |
| M3Service (최적화) | Epic 4 | Ready | Grid Search + Celery m3_tasks |
| ISynthToTest (M1→M2 전달) | Story 2.6 | Ready | POST /transfer/testcases |
| ITestToOptimize (M2→M3 전달) | Story 3.6 | Ready | POST /transfer/results |
| IOptimizeToSynth (M3→M1 피드백) | Story 4.6 | Ready | POST /transfer/feedback |
| Celery 4개 큐 | Story 1.7 | Ready | default, generation, evaluation, optimization |
| pipeline_run_id FK | Story 1.8 | Pending | FK 미연결 (TD-4), Story 5.1에서 해소 |
| PipelineRunRecord | 없음 | 신규 | Story 5.1에서 ORM 모델 + 마이그레이션 생성 필요 |

모든 핵심 의존성이 충족된 상태이다.

### 준비 필요 항목

1. **Celery Canvas chain/group/chord 조사**: Story 5.1에서 `chain(m1_task.s(config), m2_task.s(), m3_task.s())` 패턴 사용. Canvas API의 에러 전파, 중간 실패 시 파이프라인 중단 처리 조사 필요
2. **pipeline_runs 테이블 설계**: pipeline_run_id FK(TD-4) 해소 포함. status enum, 각 모듈별 sub-task ID 저장 구조 결정
3. **커버리지 리팩토링 선행**: 파이프라인 task 추가 전 m2_tasks.py/m3_tasks.py의 비즈니스 로직 추출 리팩토링 (TD-1 해소)
4. **3개 Transfer API 연동 검증**: M1→M2→M3 순방향 + M3→M1 피드백이 실제로 연결되는지 통합 검증

### 잠재 리스크

| 리스크 | 영향도 | 완화 방안 |
|--------|--------|----------|
| Celery Canvas 에러 전파 복잡성 | High | chain 중간 실패 시 후속 task 취소, 파이프라인 상태 "failed" 전환 로직 사전 설계 |
| 커버리지 추가 하락 | High | 파이프라인 task 비즈니스 로직 서비스 추출 선행. 또는 최소한 89% 이상 유지 목표 |
| 3개 모듈 간 데이터 형식 불일치 | Medium | Transfer API의 Request/Response 스키마가 실제 서비스 출력과 일치하는지 통합 테스트에서 검증 |
| 외부 라이브러리 실환경 미검증 누적 | High | Epic 5 완료 시 전체 파이프라인 E2E 검증에서 드러날 가능성. Docker 환경 준비 필요 |
| P0 Story가 1개뿐 (5.1) | Low | 작업량이 적어 보이지만, 3개 모듈 통합이라는 복잡성은 높음. 신중한 통합 테스트 필요 |

---

## 액션 아이템 (Action Items)

### 프로세스 개선

| ID | 항목 | 상세 | 적용 시점 |
|----|------|------|----------|
| AI-P1 | Celery Canvas 파이프라인 사전 설계 | Story 5.1 착수 전 chain/group/chord API 조사 + 에러 전파/중단 처리 패턴 결정 + Dev 체크리스트 준비. Epic 4 AI-P1(Celery 체크리스트)과 동일한 "사전 체크리스트" 방식 적용 | Epic 5 Story 5.1 Step 1 |
| AI-P2 | 역할별 Agent 분리 호출 유지 | Epic 4에서 0건 위반으로 안정화. Epic 5에서도 동일 수준 유지 | Epic 5 전체 |
| AI-P3 | 커버리지 리팩토링을 별도 Step으로 분리 | "의무화" 선언만으로는 Dev가 기존 패턴을 변경하지 않음. Story 5.1 Step 2 전에 "커버리지 리팩토링 Task"를 명시적으로 Dev에게 위임하여 m2_tasks/m3_tasks 비즈니스 로직 추출 | Epic 5 Story 5.1 Step 2 선행 |

### 기술 부채 해소

| ID | 항목 | 상세 | 적용 시점 |
|----|------|------|----------|
| AI-T1 | Celery task 비즈니스 로직 분리 | m2_tasks.py, m3_tasks.py의 _execute_* 헬퍼를 서비스 계층으로 추출. DB CRUD 독립 함수를 별도 모듈로 분리. 파이프라인 task 추가 전 선행 필수 | Epic 5 Story 5.1 Step 2 선행 |
| AI-T2 | 외부 라이브러리 실환경 검증 (4회째 이월) | AutoRAG + RAGAS + Promptfoo Docker 통합 테스트. `@pytest.mark.external` 마커 분리. Epic 5 완료 시 전체 파이프라인 E2E에서 필수 | Epic 5 완료 단계 또는 CI/CD 구축 시 |
| AI-T3 | pipeline_run_id FK 연결 | pipeline_runs 테이블 생성 시 llm_cost_tracking FK 추가 (Alembic 마이그레이션) | Epic 5 Story 5.1 |

### 팀 합의사항

| ID | 항목 | 상세 |
|----|------|------|
| AI-C1 | Celery Canvas API 조사 선행 | Story 5.1 SM 단계에서 chain 에러 전파, 중간 task 실패 시 후속 취소, 파이프라인 상태 관리 패턴 사전 조사. Context7 + 공식 문서 활용 |
| AI-C2 | TEA 스코어 90+ 유지 (계승) | Epic 4 평균 91.5로 목표 달성. Story 5.1(Celery 파이프라인)에서 하락 경향 주의 — Celery Story TEA 88점 패턴 재현 가능 |
| AI-C3 | 커버리지 89% 이상 유지 | 추가 하락 방지를 위해 task 로직 분리를 Story 5.1 구현 전에 선행. 목표: 89% 유지 또는 개선 |
| AI-C4 | 3개 모듈 Transfer API 통합 검증 | Story 5.1 Step A-1(통합 테스트)에서 M1→M2→M3 데이터 흐름의 스키마 호환성 검증 필수. Mock 없이 실제 서비스 객체로 Transfer API 호출 체인 테스트 |

---

## 준비 상태 평가 (Readiness Assessment)

| 평가 항목 | 상태 | 근거 |
|-----------|------|------|
| M1/M2/M3 모듈 구현 | READY | 3개 모듈 모두 P0 Stories 완료. 서비스, 어댑터, Celery task, API, UI 전부 구현 |
| Transfer API (3개) | READY | /testcases (M1→M2), /results (M2→M3), /feedback (M3→M1) 모두 구현 |
| Celery 비동기 패턴 | READY | m1_tasks(generation 큐), m2_tasks(evaluation 큐), m3_tasks(optimization 큐) 확립 |
| 파이프라인 상태 관리 | NEEDS WORK | pipeline_runs 테이블 미존재. Story 5.1에서 ORM + 마이그레이션 생성 필요 |
| Celery Canvas API | NEEDS WORK | chain/group/chord 조사 + 에러 전파/중단 패턴 사전 결정 필요 |
| 커버리지 리팩토링 | NEEDS WORK | 89%에서 추가 하락 방지를 위해 task 로직 분리 선행 필요 |
| 외부 서비스 실환경 검증 | NEEDS WORK | 4회 이월. Epic 5 완료 시 필수 검증 |
| 테스트 인프라 | READY | 인수 테스트 분할, DI 배선 검증, subprocess Mock, autospec 강제 모두 정착 |
| Codex 외부 리뷰 | UNKNOWN | 사용량 한도 초과 상태 지속 여부 미확인. 폴백 전략은 검증 완료 |

**종합 평가**: Epic 5 착수를 위한 핵심 의존성(3개 모듈 + Transfer API + Celery 패턴)은 모두 충족. Celery Canvas 조사와 커버리지 리팩토링이 Story 5.1 착수 전 필요한 선행 작업이다.

---

## 결론

Epic 4는 6개 P0 Story를 모두 완료하여 M3 LLM/RAG 최적화 모듈을 구축했다. 최종 테스트 3,663건 통과, 커버리지 89%, 14/14 AC FULL 커버리지, Smoke 9/9 PASS라는 결과를 달성했다.

가장 큰 성과는 Epic 3 회고 액션 아이템의 높은 이행률(8/9)과, 특히 AI-P1(Celery 사전 체크리스트)이 코드 리뷰 사이클을 5라운드에서 1라운드로 줄인 효과이다. 역할별 Agent 분리 호출도 Epic 전체에서 0건 위반으로 안정화되었다. Codex 외부 리뷰 한도 초과 상황에서 폴백 전략이 프로젝트 연속성을 유지한 것도 주목할 만하다.

개선이 필요한 영역으로는 (1) 커버리지 89%로 추가 하락 (AI-T1 미이행), (2) Celery task 실행 경로의 구조적 테스트 부족 반복, (3) 외부 라이브러리 실환경 미검증 누적이 식별되었다. 커버리지 문제는 "선언적 의무화"가 아닌 "명시적 리팩토링 Task 분리"로 접근해야 한다는 교훈을 얻었다.

Epic 5는 3개 모듈을 Celery Canvas로 통합하는 핵심 마일스톤이다. Story 5.1 하나가 P0이지만 3개 모듈 통합의 복잡성이 높으므로, Canvas API 사전 조사와 커버리지 리팩토링을 선행하는 것이 중요하다. 특히 4회째 이월된 외부 라이브러리 실환경 검증은 Epic 5 완료 시점에서 반드시 해소해야 하는 사안이다.
