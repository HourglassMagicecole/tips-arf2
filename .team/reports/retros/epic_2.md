# Epic 2 회고 보고서

## 메타데이터

- **Epic**: Epic 2 -- M1 합성데이터 생성 모듈
- **기간**: 2026-02-28 ~ 2026-03-01
- **Stories**: 7/7 P0 완료 (100%), Story 2.8은 P1으로 제외
- **작성일**: 2026-03-01
- **이전 회고**: Epic 1 회고 (2026-02-28)

---

## Epic 요약

### 전달 메트릭

| 항목 | 값 |
|------|-----|
| 완료된 Story 수 | 7/7 P0 (100%) |
| 최종 테스트 수 | 2,017 passed (Docker 환경 2건 제외) |
| 최종 커버리지 | 95.83% (기준: 80%) |
| TEA 점수 범위 | 88 ~ 95/100 (평균 약 91.6) |
| 코드 리뷰 라운드 | 총 10회 (Story당 1~3회), Story 2.7이 v1→v2→v3 최다 |
| 인수 테스트 AC 커버리지 | 28/28 AC (FULL 28, PARTIAL 0) |
| 통합 테스트 | 36개 (7클래스) |

### 품질 및 기술 현황

| 항목 | Story 2.1 | Story 2.4 | Story 2.7 | 추세 |
|------|-----------|-----------|-----------|------|
| 테스트 수 | 1,254 | 1,684 | 2,017 | 지속 증가 |
| 커버리지 | 95.85% | 96.97% | 95.83% | 안정적 (95~97%) |
| TEA 점수 | 92 | 95 | 91 | 안정적 |

**구현된 M1 모듈 컴포넌트:**
- AutoRAGAdapter: Parquet 변환, QA 데이터 생성 파이프라인 (Story 2.1)
- TemplateService + Template ORM: Agent 유형별 템플릿, 시드 데이터, TestType 매핑 (Story 2.2)
- M1Service: LLM 기반 합성 테스트케이스 생성, S3 스테이징, 도메인 메타데이터 (Story 2.3)
- RAGASAdapter + M1Validator: RAGAS 기반 품질 검증, 벤치마크 정확도 (Story 2.4)
- BatchGeneration: Celery 비동기 배치 생성, TestSuiteRecord ORM, 진행률 추적 (Story 2.5)
- Transfer API: ISynthToTest 구현, PASSED 필터링, S3 간접 전달 (Story 2.6)
- Streamlit UI: 데이터 생성 페이지, M1ApiClient HTTP 클라이언트, 실험 관리 (Story 2.7)

---

## 잘한 점 (What Went Well)

### 1. 어댑터 패턴이 실제 외부 라이브러리에 성공적으로 적용되었다

Epic 1에서 StorageAdapter로 확립한 어댑터 패턴이 Epic 2에서 AutoRAG와 RAGAS라는 실제 외부 라이브러리에 확장 적용되었다. 7개 Story 전체에서 `fatal_implications` 위반이 0건이었다. 구체적으로:
- **AutoRAGAdapter** (Story 2.1): `autorag` lazy import, Parquet ↔ TestCase 양방향 변환, pandas 2.x 호환 (`_to_python_list` 헬퍼)
- **RAGASAdapter** (Story 2.4): `ragas` lazy import, SingleTurnSample 변환, RAGAS evaluate() 래핑
- modules/m1/ 전체에서 `autorag`, `ragas`, `pandas`, `boto3` 직접 import 0건 — 모두 DI를 통한 어댑터 주입

### 2. 추적성이 100% FULL을 달성했다

28개 AC 전부 FULL 커버리지를 달성했다. Epic 1의 47/47(FULL 44 + PARTIAL 3)보다 개선된 결과이다. PARTIAL이 0건인 것은 Docker 의존 테스트가 M1 범위에 없었기 때문이기도 하지만, 인수 테스트 설계가 AC와 1:1로 정확히 매핑되도록 개선된 영향도 있다.

### 3. TEA 점수가 목표(90+)를 대체로 충족했다

AI-C3 액션 아이템(TEA 스코어 90 이상 유지)이 7개 Story 중 6개에서 충족되었다. 평균 91.6으로 Epic 1(약 90)보다 상승했다. 특히 Story 2.4(RAGAS 품질 검증)가 95점으로 최고점을 기록했는데, 이는 AC가 3개로 범위가 명확하고 어댑터-검증기-벤치마크 역할 분리가 깔끔했기 때문이다.

### 4. 인수 테스트 파일 분할이 정착되었다

Epic 1 회고 액션 아이템 AI-P2(AC 3개 이상이면 파일 분할)가 모든 Story에서 적용되었다:
- Story 2.1: 4파일 (AC 6개 → adapter_basic, parquet_conversion, data_creation, di_wiring)
- Story 2.2: 4파일 (AC 6개 → model_migration, service, api_seed, di_wiring)
- Story 2.5: 4파일 (AC 3개 → batch_generation, batch_service, db_schema, di_wiring)
- Story 2.7: 2파일 (AC 4개 → api_client, data_generation_page)

파일당 300줄 이하 목표는 완벽히 충족되지는 않았지만(parquet_conversion 718줄 등), AC별 분리가 이루어져 유지보수성이 크게 개선되었다.

### 5. 코드 리뷰에서 실질적으로 유용한 이슈가 발견되었다

외부 코드 리뷰가 실제 버그를 조기에 발견한 사례가 여럿 있었다:
- Story 2.3 이슈 1: S3 download 계약 불일치 — `download(seed_data_path, tmp_dir)` 호출이 실제 시그니처 `download(bucket, key) → bytes`와 불일치. Mock이 이를 숨기고 있었다
- Story 2.4 이슈 1: validate_test_cases()가 valid+invalid 순서로 재배열하여 benchmark_accuracy()의 gold_labels 순서가 F1 점수를 왜곡하는 문제
- Story 2.6 이슈 2: S3 upload 후 DB commit 실패 시 orphan S3 객체가 남는 보상 로직 부재

이런 이슈들은 단위 테스트의 Mock 전략으로는 발견하기 어려운 통합 수준의 문제들이다.

---

## 개선이 필요한 점 (What Needs Improvement)

### 1. Story 2.7(Streamlit UI)이 3라운드 코드 리뷰를 소요했다

Story 2.7은 v1→v2→v3 총 3라운드의 코드 리뷰가 필요했다. 이는 Epic 2에서 가장 많은 리뷰 사이클이다.

| 라운드 | 이슈 수 | 수용 | 거부 |
|--------|---------|------|------|
| v1 | 8 (H:3, M:4, L:1) | 8 | 0 |
| v2 | 3 (H:1, M:2) | 3 | 0 |
| v3 | 3 (M:2, L:1) | 1 | 2 |

**원인 분석**: Streamlit 페이지는 다른 Story와 달리 UI 상태 관리(session_state), 사용자 상호작용 흐름, 에지 케이스(파일 업로드 중복, stale 경로, None 방어)가 많다. 백엔드 로직 중심 Story들(2.1~2.6)보다 검증 포인트가 분산되어 있어 리뷰어가 놓치기 쉬운 부분이 많았다.

**영향**: 3라운드 리뷰 자체는 비용이 크지 않았으나(v2, v3은 각 3건으로 경미), Story 완료까지의 경과 시간이 길어졌다. 향후 Streamlit UI Story에서는 세션 상태 관리와 에지 케이스를 Dev 자기 검증에 포함하면 리뷰 사이클을 줄일 수 있다.

### 2. Story 2.3의 TEA 점수가 유일하게 90 미만이었다 (88점)

7개 Story 중 Story 2.3만 88점으로 AI-C3 목표(90+)를 미달했다. 감점 요인:
- **Determinism 82점**: `random.shuffle`이 고정 시드 없이 사용되어 비결정적 동작 가능
- **Maintainability 82점**: 인수 테스트 파일 크기 초과(887줄, 617줄), Fixture 중복(4파일 반복 정의)

**원인 분석**: Story 2.3은 M1Service의 핵심 오케스트레이션 로직(S3 스테이징 → 템플릿 조회 → AutoRAG 생성 → 변환 → 도메인 메타데이터)을 구현하므로 테스트 시나리오가 복잡했다. 또한 generate_test_cases 메서드 내부의 `random.shuffle`이 테스트 결정론을 저해했다.

### 3. 외부 라이브러리(AutoRAG, RAGAS) 실환경 검증이 미수행 상태이다

Step A-2에서 AutoRAG와 RAGAS가 미설치 환경으로 "미검증" 처리되었다. 이는 Epic 1의 Docker 테스트 미검증과 유사한 패턴이지만 영향이 더 크다:
- AutoRAG: create_qa_data() 파이프라인의 실제 파싱/청킹/QA 생성 흐름이 Mock으로만 검증됨
- RAGAS: evaluate() 호출과 메트릭 계산이 Mock으로만 검증됨

Mock과 실제 API 사이의 불일치가 Story 2.3 코드 리뷰에서 이미 발견된 바 있다(download 계약 불일치). 어댑터 lazy import 패턴으로 런타임 에러는 방지되지만, 실제 외부 서비스와의 데이터 형식 호환성은 보장되지 않는다.

### 4. Context7 API 조사가 불완전했다

AI-C1 액션 아이템(외부 라이브러리 API 조사를 SM Step 1에서 수행)이 적용되었으나, Context7 API 키 이슈로 온라인 조사가 제한되었다. Story 2.3에서 기존 코드베이스 문서 기반으로 보완하는 방식을 사용했다. Story 2.4에서는 RAGAS v0.4.3 API를 SM이 성공적으로 조사했으나, AutoRAG 쪽은 공식 문서 접근이 제한적이었다.

### 5. Celery Worker의 DB 초기화 문제가 코드 리뷰에서 발견되었다

Story 2.5에서 Celery Worker가 별도 프로세스로 실행될 때 DB 세션이 초기화되지 않는 문제가 외부 코드 리뷰에서 발견되었다(이슈 2, H등급). Worker가 `init_db()`를 호출하지 않으면 DB 세션 팩토리가 None 상태로 남는다. 이는 dev 환경에서는 동일 프로세스에서 실행하므로 발견하기 어려운 배포 환경 이슈이다.

---

## 핵심 교훈 (Key Insights)

### 1. Mock과 실제 API 계약 불일치는 어댑터 패턴의 고유 리스크이다

Story 2.3에서 `StorageAdapter.download()`의 Mock이 실제 시그니처와 다른 인자를 받아도 테스트가 통과하는 문제가 발생했다. 어댑터 패턴은 외부 라이브러리 격리에 효과적이지만, Mock이 실제 계약을 정확히 반영하는지 검증하는 메커니즘이 부족하다. 코드 리뷰에서 `contextlib.suppress(Exception) → mock_open` 교체로 해결했으나, 이런 류의 불일치를 자동으로 탐지하는 계약 테스트(contract test)가 필요하다.

### 2. AC 범위가 좁은 Story가 높은 품질을 달성한다

| Story | AC 수 | TEA 점수 | 리뷰 라운드 |
|-------|-------|----------|-------------|
| 2.4 (RAGAS 검증) | 3 | 95 | 1 |
| 2.6 (Transfer API) | 2 | 93 | 1 |
| 2.1 (AutoRAG 어댑터) | 6 | 92 | 1 |
| 2.7 (Streamlit UI) | 4 | 91 | 3 |
| 2.3 (LLM 생성) | 4 | 88 | 1 |

AC 수가 적을수록 TEA 점수가 높고 리뷰 사이클이 짧은 경향이 있다. 다만 Story 2.7은 AC 수(4개)보다 UI 상태 관리의 복잡도가 리뷰 사이클을 늘린 주요 원인이다. 이는 Epic 1의 "변경 범위가 좁을수록 품질이 높다"는 교훈을 재확인한다.

### 3. Celery Worker는 독립 프로세스 — 초기화 누락에 주의해야 한다

Story 2.5에서 Celery Worker의 DB 초기화 문제가 발견되었다. FastAPI와 Celery Worker는 별도 프로세스이므로, FastAPI의 lifespan에서 수행하는 초기화(DB, S3 버킷 등)가 Worker에는 적용되지 않는다. Worker 전용 초기화(celery signal 또는 task 내부 init)가 필요하다. 이 교훈은 Epic 3에서 M2 Celery 작업(evaluation 큐)에도 동일하게 적용된다.

### 4. 보상 로직(compensation)은 서비스 레이어 설계의 핵심이다

Story 2.6에서 S3 upload 후 DB commit 실패 시 orphan 객체가 남는 문제가 발견되었다. 분산 트랜잭션이 없는 환경(S3 + DB)에서는 best-effort cleanup 패턴이 필수적이다. 이 패턴은 Epic 3의 M2Service(평가 결과 S3 저장 + DB 기록)에서도 동일하게 적용되어야 한다.

### 5. Streamlit UI 테스트는 코드 구조 기반이 현실적 한계이다

Story 2.7에서 Streamlit 페이지의 인수 테스트는 `ast.parse`를 이용한 코드 구조 검증과 `unittest.mock.patch`를 이용한 위젯 호출 검증으로 수행되었다. 실제 렌더링을 검증하는 E2E 테스트는 별도 도구(Selenium, Playwright)가 필요하며, 현재 프로젝트 범위에서는 코드 구조 기반 테스트가 실용적인 선택이었다.

---

## 기술 부채 (Technical Debt)

### TD-1: AutoRAG/RAGAS 실환경 연동 미검증 (Priority: High)

- **현황**: AutoRAG, RAGAS가 미설치 환경으로 어댑터의 실제 API 호출이 Mock으로만 검증됨
- **영향**: 실제 파이프라인 실행 시 데이터 형식 불일치, API 버전 호환성 문제 발생 가능
- **해소 방안**: 외부 라이브러리 설치 환경에서 통합 테스트 실행. `@pytest.mark.external`로 분리하여 CI에서 선택적 실행
- **담당 시점**: Epic 5 (통합 파이프라인) 또는 배포 환경 구축 시

### TD-2: Docker 테스트 미검증 (Priority: Medium, Epic 1 이월)

- **현황**: Epic 1에서 이월된 2 failed + Docker 관련 테스트 미실행 상태 지속
- **영향**: Docker Compose 서비스 기동 검증 자동화 부재
- **해소 방안**: CI/CD 환경에서 Docker 기동 테스트 별도 실행
- **담당 시점**: Epic 5 또는 CI/CD 구축 시

### TD-3: pipeline_run_id FK 미연결 (Priority: Low, Epic 1 이월)

- **현황**: `llm_cost_tracking.pipeline_run_id`에 FK 제약 없음
- **영향**: 데이터 무결성이 DB 레벨에서 보장되지 않음
- **해소 방안**: `pipeline_runs` 테이블 구현 시 (Epic 5, Story 5.1) Alembic 마이그레이션으로 FK 추가
- **담당 시점**: Epic 5

### TD-4: random.shuffle 비결정론적 동작 (Priority: Low)

- **현황**: M1Service.generate_test_cases()에서 난이도 분포 셔플 시 고정 시드 미사용
- **영향**: 테스트 결정론이 보장되지 않음 (현재 테스트는 통과하지만 간헐적 실패 가능)
- **해소 방안**: `random.Random(seed)` 인스턴스 사용으로 결정론적 셔플 보장
- **담당 시점**: Epic 3에서 M1과 연동하는 Story 작업 시 함께 처리 가능

### TD-5: Fixture 중복 (Priority: Low)

- **현황**: 인수 테스트 파일 간 mock_storage_adapter, mock_autorag_adapter 등의 fixture가 중복 정의됨
- **영향**: 테스트 유지보수 비용 증가, fixture 변경 시 여러 파일 수정 필요
- **해소 방안**: conftest.py 레벨로 공통 fixture 추출
- **담당 시점**: 후순위 (기능에 영향 없음)

### TD-6: DB API 연동 미검증 (Priority: Medium)

- **현황**: Smoke 검증(Step B)에서 DB 연동 API 호출이 미검증 (DB 미초기화 런타임 환경 필요)
- **영향**: 템플릿 목록, 실험 관리 등 DB 의존 API의 실환경 동작이 확인되지 않음
- **해소 방안**: Docker Compose 환경에서 PostgreSQL + FastAPI 기동 후 API 호출 테스트
- **담당 시점**: Epic 5 통합 환경 구축 시

---

## 이전 회고 추적 (Previous Retro Follow-Through)

### Epic 1 회고 액션 아이템 이행 결과

| ID | 항목 | 이행 여부 | 근거 |
|----|------|----------|------|
| AI-P1 | 코드 리뷰 패키지에 "AC 범위" 섹션 추가 | **이행됨** | 모든 review_request 파일에 AC 범위 테이블 포함. Story 2.1에서 범위 밖 이슈(이슈 1,2)를 정확히 거부하는 데 활용됨 |
| AI-P2 | 인수 테스트 파일 분할 기준 | **이행됨** | Story 2.1(4파일), 2.2(4파일), 2.3(2파일), 2.4(3파일), 2.5(4파일), 2.7(2파일) 분할 적용. 300줄 이하 목표는 일부 초과(parquet_conversion 718줄)하나 구조적 분할은 달성 |
| AI-P3 | Dev 자기 검증에 lifespan 확인 | **이행됨** | Dev 프롬프트에 lifespan 체크 포함. Story 2.1은 `@lru_cache` 싱글톤이므로 lifespan 변경 없음 확인, Story 2.5는 Celery Worker 독립 프로세스이므로 lifespan 등록 불필요 확인 |
| AI-C1 | 외부 라이브러리 API 조사를 SM에서 수행 | **부분 이행** | Story 2.4에서 RAGAS v0.4.3 API 조사 성공. 그러나 Story 2.3에서 Context7 API 키 이슈로 AutoRAG 온라인 조사 실패, 기존 코드 기반으로 보완 |
| AI-C2 | 어댑터 패턴 첫 번째 검증 | **이행됨** | 코드 리뷰 체크리스트 첫 항목으로 `modules/`에서 외부 라이브러리 직접 import 여부 확인. 7개 Story 모두 위반 0건 |
| AI-C3 | TEA 스코어 90+ 유지 | **6/7 충족** | Story 2.1(92), 2.2(91), 2.4(95), 2.5(91), 2.6(93), 2.7(91) 충족. Story 2.3(88)만 미달 (2점 부족, 블로커 이슈 아님) |
| AI-T1 | Docker 테스트 CI 연동 | **해당 없음** | Epic 5 예정. Epic 2 범위 밖 |
| AI-T2 | pipeline_run_id FK | **해당 없음** | Epic 5 Story 5.1 예정. Epic 2 범위 밖 |

### 이행 분석

**성공 패턴**: AI-P1(AC 범위), AI-P2(파일 분할), AI-C2(어댑터 검증)은 모든 Story에서 일관되게 적용되었다. 특히 AI-P1은 코드 리뷰에서 범위 밖 이슈를 정확히 거부하는 근거로 활용되어 리뷰 효율성을 높였다.

**부분 이행**: AI-C1(라이브러리 조사)은 RAGAS에서는 성공했으나 AutoRAG에서는 API 접근 문제로 불완전했다. AI-C3(TEA 90+)은 1개 Story만 미달로, 전체적으로 목표에 근접했다.

---

## Epic 3 준비 사항 (Next Epic Preparation)

### Epic 3 개요

**Epic 3: M2 테스트 자동화 모듈** -- 7 Stories (3.1 ~ 3.7 P0, 3.8~3.9 P1)

M1에서 전달받은 TestSuite로 Agent를 평가(RAG 메트릭 4종 + 커스텀 메트릭 2종 + 보안 테스트 6종)하고, 결과를 대시보드로 시각화하며 M3에 전달하는 모듈.

주요 구현 내용:
- TestSuite 로딩 및 Agent 엔드포인트 설정 (Story 3.1)
- RAGAS 기반 RAG 품질 평가 — Context Precision/Recall, Answer Relevancy/Faithfulness (Story 3.2)
- 커스텀 메트릭 — Context F1, NDCG (Story 3.3)
- Promptfoo 기반 보안/RED팀 테스트 — 6개 카테고리 (Story 3.4)
- 평가 결과 대시보드 Streamlit UI (Story 3.5)
- M3로 결과 전달 API — ITestToOptimize (Story 3.6)
- M2 테스트 실행 Celery 비동기 처리 (Story 3.7)

### Epic 2 의존성 확인

| Epic 3 필요 항목 | Epic 2 제공 | 상태 | 비고 |
|------------------|------------|------|------|
| TestSuite S3 저장 경로 | Story 2.6 (Transfer API) | Ready | `test-suites/{suite_id}.json` 경로로 S3 저장 |
| TestCase/TestSuite 스키마 | Story 1.4 + 2.1 | Ready | core/schemas/test_case.py |
| RAGASAdapter (재사용) | Story 2.4 | Ready | core/adapters/ragas_adapter.py |
| EvaluationResult 스키마 | Story 1.4 | Ready | core/schemas/evaluation_result.py |
| SecurityFinding 스키마 | Story 1.4 | Ready | core/schemas/evaluation_result.py |
| LLMCostTracker | Story 1.8 | Ready | core/middleware/cost_tracker.py |
| Celery evaluation 큐 | Story 1.7 | Ready | `m2.*` → evaluation 큐 라우팅 설정 |
| S3 StorageAdapter | Story 1.6 | Ready | core/adapters/storage_adapter.py |
| Streamlit 프레임워크 | Story 2.7 | Ready | frontend/api_client.py 패턴 참조 |

모든 의존성이 충족된 상태이다.

### 준비 필요 항목

1. **Promptfoo v0.120.x CLI 조사**: Story 3.4에서 PromptfooAdapter가 subprocess로 CLI를 호출한다. `promptfoo redteam run` 커맨드 인자, JSON 출력 형식, 설정 YAML 구조를 Context7로 조사 필요
2. **RAGAS evaluate() 재확인**: Story 3.2에서 RAGASAdapter를 재사용하되, 4개 메트릭(Context Precision, Context Recall, Answer Relevancy, Faithfulness)을 개별적으로 선택/실행하는 패턴 확인 필요
3. **sklearn.metrics.ndcg_score 조사**: Story 3.3에서 NDCG 구현에 sklearn 활용 여부 결정 필요. 외부 라이브러리이므로 어댑터 패턴 적용 대상인지 검토 (계산 유틸리티 레벨이면 예외 가능)
4. **evaluation_runs 테이블 설계**: Story 3.5에서 새 ORM 모델 + Alembic 마이그레이션 필요. Story 1.5(Experiment), Story 2.2(Template), Story 2.5(TestSuiteRecord)의 패턴 참조

### 잠재 리스크

| 리스크 | 영향도 | 완화 방안 |
|--------|--------|----------|
| Promptfoo CLI 호환성 | High | Node.js CLI를 subprocess로 호출하므로 설치/실행 환경 의존성 높음. 어댑터에서 version check 포함. 테스트는 Mock으로, 실환경은 Step 2.7에서 검증 |
| RAGAS 메트릭 개별 선택 패턴 | Medium | Epic 2에서 RAGASAdapter를 구현했으나 전체 evaluate() 한 번 호출 패턴. 메트릭 개별 선택 시 여러 번 호출 필요할 수 있음 |
| Celery Worker DB 초기화 반복 | Medium | Epic 2 Story 2.5에서 발견된 init_db() 문제가 M2 Celery 작업에도 동일 적용. Worker 초기화 패턴 표준화 필요 |
| Streamlit UI 리뷰 사이클 증가 | Medium | Epic 2 Story 2.7에서 3라운드 리뷰 경험. Story 3.5도 UI Story이므로 세션 상태 관리 에지 케이스 주의 |
| sklearn 의존성 관리 | Low | ndcg_score만 사용하므로 전체 sklearn import 비용이 클 수 있음. 자체 구현 vs sklearn 의존 결정 필요 |

---

## 액션 아이템 (Action Items)

### 프로세스 개선

| ID | 항목 | 상세 | 적용 시점 |
|----|------|------|----------|
| AI-P1 | Streamlit UI Story에 세션 상태 검증 추가 | Dev 자기 검증에 "session_state 키 충돌 없음", "stale 경로 클리어", "None 방어 코드" 확인 항목 추가. Story 2.7의 3라운드 리뷰 원인이었던 UI 에지 케이스를 Dev 단계에서 포착 | Epic 3 Story 3.5 |
| AI-P2 | Mock 계약 검증 강화 | 어댑터 메서드의 Mock 시 실제 시그니처와 인자 타입을 `spec=True` 또는 `autospec=True`로 강제. Story 2.3에서 download 계약 불일치가 Mock으로 숨겨진 문제 방지 | Epic 3 Story 3.1부터 |
| AI-P3 | 코드 리뷰 AC 범위 섹션 유지 (AI-P1 계승) | Epic 2에서 효과적이었던 AC 범위 테이블을 계속 포함. 범위 밖 이슈 거부 근거로 활용 | Epic 3 전체 |

### 기술 부채 해소

| ID | 항목 | 상세 | 적용 시점 |
|----|------|------|----------|
| AI-T1 | Celery Worker 초기화 패턴 표준화 | Story 2.5에서 발견된 Worker DB 미초기화 문제를 표준 패턴으로 정립. `celery_app.conf.worker_init` 또는 task 데코레이터에 init 보장 로직 추가. Epic 3 M2 Celery 작업에 동일 패턴 적용 | Epic 3 Story 3.7 |
| AI-T2 | 외부 라이브러리 실환경 검증 (Epic 1 AI-T1 연장) | Docker 환경에서 AutoRAG + RAGAS + Promptfoo 설치 후 어댑터 통합 테스트 실행. `@pytest.mark.external` 마커로 분리 | Epic 5 또는 CI/CD 구축 시 |

### 팀 합의사항

| ID | 항목 | 상세 |
|----|------|------|
| AI-C1 | Context7 API 대안 확보 | Context7 API 키 문제가 Epic 2에서도 재발했다. 라이브러리 공식 문서가 필요할 때 Context7 외에 웹 검색, GitHub 리포지토리 직접 참조 등 대안 경로를 우선 활용 |
| AI-C2 | TEA 스코어 90+ 유지 (AI-C3 계승) | Epic 2 평균 91.6으로 목표 달성. Epic 3에서도 동일 기준 유지 |
| AI-C3 | 보상 로직(compensation) 패턴 표준화 | S3 upload + DB commit 시나리오에서 best-effort cleanup 패턴을 서비스 레이어의 표준으로 정립. Story 2.6에서 적용한 패턴을 M2/M3 서비스에서도 동일하게 사용 |
| AI-C4 | Promptfoo CLI 테스트 전략 사전 합의 | Node.js CLI를 Python subprocess로 호출하는 새로운 패턴이 도입된다. Mock 전략(subprocess.run mock), 통합 테스트 전략(Node.js 필요), 타임아웃 처리를 Story 3.4 착수 전에 결정 |

---

## 준비 상태 평가 (Readiness Assessment)

| 평가 항목 | 상태 | 근거 |
|-----------|------|------|
| M1 모듈 의존성 | READY | TestSuite S3 경로, 스키마, 어댑터 모두 구현 완료 |
| 어댑터 패턴 | READY | AutoRAG, RAGAS 어댑터 성공 적용. Promptfoo 어댑터도 동일 패턴 확장 |
| Celery 비동기 | READY | Story 2.5에서 M1 배치 Celery 작업 구현. Worker 초기화 이슈 해결 경험 보유 |
| Streamlit UI | READY | Story 2.7에서 M1 UI 페이지 구현. api_client 패턴, 세션 상태 관리 경험 축적 |
| 테스트 인프라 | READY | 인수 테스트 분할, DI 배선 검증, 어댑터 Mock 전략 정착 |
| Promptfoo 지식 | NEEDS WORK | Node.js CLI 호출 패턴, YAML 설정, JSON 출력 파싱 조사 필요 |
| sklearn 활용 | NEEDS WORK | ndcg_score 사용 여부와 어댑터 패턴 적용 범위 결정 필요 |

**종합 평가**: Epic 3 착수 준비 완료. Promptfoo CLI 조사는 Story 3.4 SM 단계에서, sklearn 결정은 Story 3.3 SM 단계에서 수행.

---

## 결론

Epic 2는 7개 P0 Story를 모두 완료하여 M1 합성데이터 생성 모듈을 구축했다. 최종 테스트 2,017건 통과, 커버리지 95.83%, 28/28 AC FULL 커버리지라는 결과를 달성했다.

가장 큰 성과는 Epic 1에서 확립한 어댑터 패턴을 AutoRAG와 RAGAS라는 실제 외부 라이브러리에 성공적으로 확장한 것이다. 7개 Story에서 `fatal_implications` 위반 0건을 유지하면서도, 복잡한 오케스트레이션 로직(생성 → 검증 → 배치 → 전달)을 구현했다. Epic 1 회고 액션 아이템 8건 중 6건이 이행되어 프로세스 개선이 실질적으로 반영되었다.

개선이 필요한 영역으로는 (1) Streamlit UI Story의 리뷰 사이클 과다, (2) Mock 계약 불일치 탐지 부족, (3) 외부 라이브러리 실환경 미검증이 식별되었다. (1)과 (2)는 Epic 3부터 프로세스 개선(Dev 검증 항목 추가, autospec 강제)으로 적용할 수 있으며, (3)은 Epic 5 또는 CI/CD 구축 시점에 해소할 수 있다.

Epic 3에서는 Promptfoo라는 Node.js CLI 기반 외부 도구를 Python subprocess로 통합하는 새로운 패턴이 도입된다. 기존 Python 라이브러리 어댑터(AutoRAG, RAGAS)와는 다른 통합 전략이 필요하므로, 사전 조사와 테스트 전략 합의가 중요한 준비 사항이 될 것이다.
