# Epic 1 회고 보고서

## 메타데이터

- **Epic**: Epic 1 -- 프로젝트 셋업 & 코어 인프라
- **기간**: 2026-02-27 ~ 2026-02-28
- **Stories**: 8/8 완료 (100%)
- **작성일**: 2026-02-28
- **이전 회고**: N/A (첫 번째 회고)

---

## Epic 요약

### 전달 메트릭

| 항목 | 값 |
|------|-----|
| 완료된 Story 수 | 8/8 (100%) |
| 최종 테스트 수 | 1,085 passed (Docker 환경 2건 제외) |
| 최종 커버리지 | 97.57% (기준: 80%) |
| TEA 점수 범위 | 88 ~ 93.8/100 (평균 약 90) |
| 코드 리뷰 라운드 | 총 8회 (Story당 1회), Approved 8/8 |
| 인수 테스트 AC 커버리지 | 47/47 AC (FULL 44, PARTIAL 3 Docker-의존) |

### 품질 및 기술 현황

| 항목 | Story 1.1 | Story 1.4 | Story 1.8 | 추세 |
|------|-----------|-----------|-----------|------|
| 테스트 수 | 159 | 577 | 1,085 | 지속 증가 |
| 커버리지 | ~85% | 95.71% | 97.57% | 지속 상승 |
| TEA 점수 | 88 | 92 | 91 | 안정적 |

**구현된 인프라 컴포넌트:**
- FastAPI 앱 팩토리 + CORS + 전역 에러 핸들러 (Story 1.2, 1.3)
- Pydantic Settings 환경 변수 관리 (Story 1.2)
- ARFBaseError 예외 계층 12개 클래스 (Story 1.3)
- structlog JSON 로깅 + 30일 로테이션 (Story 1.3)
- Pydantic v2 내부 스키마 20개 모델 (Story 1.4)
- SQLAlchemy 2.0 async DB + Alembic 마이그레이션 (Story 1.5)
- boto3 S3 StorageAdapter (Story 1.6)
- Celery + Redis 4개 큐 라우팅 (Story 1.7)
- LLMCostTracker + 성능 계측 유틸리티 (Story 1.8)

---

## 잘한 점 (What Went Well)

### 1. 아키텍처 규칙 준수율이 높았다

8개 Story 전체에서 `fatal_implications` 위반이 0건이었다. 특히:
- **어댑터 패턴**: Story 1.6에서 StorageAdapter를 `core/adapters/`에 배치하고, boto3 import를 해당 파일로 격리. MinIO SDK 사용 금지 규칙도 준수.
- **Mock 정책**: 전 Story에서 Mock은 외부 서비스(boto3, DB 세션)에만 사용. 내부 모듈 Mock 위반 0건.
- **의존성 방향**: app -> modules -> core 단방향 규칙이 모든 Story에서 유지됨.

### 2. 커버리지가 지속적으로 상승했다

Story 1.1의 85%에서 시작하여 Story 1.8에서 97.57%까지 상승. 80% 기준을 한 번도 하회하지 않았다. TDD(red -> green -> refactor) 프로세스가 정착된 결과로 보인다.

### 3. 기술적 설계 결정이 일관성 있게 문서화되었다

각 Story의 Dev Notes에 설계 결정 사항이 명확히 기록되었다. 예시:
- Story 1.5: lazy init 패턴 선택 이유, SQLite in-memory 테스트 전략
- Story 1.7: `os.getenv` 유지 이유 (Celery Worker 독립 프로세스 특성)
- Story 1.8: 비용 테이블 하드코딩 결정, pipeline_run_id FK 보류 사유

### 4. Story 1.4(내부 스키마)가 가장 깔끔한 리뷰를 받았다

코드 리뷰에서 Low 이슈 2건만 발생, 즉시 Approved. TEA 점수 92/100. 순수 Pydantic 스키마 정의라는 특성상 외부 의존이 없어 리스크가 낮았다. 이는 "변경 범위가 좁을수록 품질이 높다"는 원칙을 증명한다.

### 5. 프로세스 개선이 Epic 중간에 실행되었다

글로벌 CLAUDE.md에 "Task 프롬프트에 워크플로우 instructions 포함 필수" 규칙이 추가되었다. 팀원(서브에이전트)이 bmad 절차를 모른 채 자의적으로 작업하는 문제를 조기에 발견하고 수정한 것은 바람직한 대응이었다.

---

## 개선이 필요한 점 (What Needs Improvement)

### 1. 스토리 파일 외부 리뷰 마찰 (Story 1.2: 4라운드)

Story 1.2의 스토리 파일 리뷰가 v1 -> v4까지 4라운드가 소요되었다. 외부 리뷰가 AC 범위를 넘어 과도한 요구를 하는 패턴이 관찰되었다.

- **원인**: 외부 리뷰어가 Story AC 범위 외의 사항(다른 Story에서 구현할 항목)을 이슈로 제기
- **영향**: 리더가 결국 override로 승인 처리. 리뷰 효율성 저하.
- **발생 Story**: 1.2 (4라운드), 이후 Story들은 대부분 1~2라운드로 안정화

### 2. 코드 리뷰 범위 불일치 (반복 패턴)

외부 코드 리뷰에서 현재 Story AC 범위 밖 이슈가 빈번하게 제기되었다.

| Story | 총 이슈 | 수용 | 거부(범위 밖) | 비율 |
|-------|---------|------|-------------|------|
| 1.1 | 6 | 6 | 0 | 100% 수용 |
| 1.2 | 9 | 2 | 7 | 22% 수용 |
| 1.5 | 3 | 3 | 0 | 100% 수용 |
| 1.7 | 4 | 3 | 1 | 75% 수용 |
| 1.8 | 4 | 1 | 3 | 25% 수용 |

Story 1.2와 1.8에서 수용률이 낮았다. 리뷰 패키지에 "이 Story의 AC 범위"를 더 명확히 명시하면 불필요한 이슈 제기를 줄일 수 있다.

### 3. Docker 테스트가 Epic 전체에서 미검증 상태

서브에이전트 환경에서 Docker 컨테이너를 실행할 수 없는 제약으로 인해:
- Story 1.1 AC-7(Docker 서비스 기동)이 테스트로 검증되지 않음
- 전체 테스트에서 2 failed + 8 errors가 지속적으로 보고됨 (Docker 관련)
- Story 1.1에서 수동으로 1회 검증했으나, 이후 코드 변경에 대한 회귀 검증이 부재

### 4. 인수 테스트 파일 크기 미해결

TEA가 매 Story에서 인수 테스트 파일 크기(300줄 초과)를 지적했으나, 단 한 번도 개선되지 않았다.

| Story | 인수 테스트 파일 크기 |
|-------|---------------------|
| 1.2 | 933줄 |
| 1.3 | 880줄 |
| 1.5 | ~750줄 (추정) |
| 1.7 | ~700줄 (추정) |

AC 수가 많은 Story에서 자연스럽게 테스트 파일이 커지는 구조적 문제. 테스트 파일 분할 기준이 없어 계속 단일 파일로 작성되었다.

### 5. lifespan 패턴이 뒤늦게 발견됨

Story 1.5(DB init/close)와 Story 1.6(ensure_buckets)에서 FastAPI lifespan 이벤트 통합 이슈가 코드 리뷰에서 발견되었다. 개발 단계(Step 2)에서 발견하지 못하고 코드 리뷰(Step 3)까지 남은 것은 Dev 자기 검증이 lifespan 패턴을 커버하지 못했기 때문이다.

---

## 핵심 교훈 (Key Insights)

### 1. "변경 범위가 좁을수록 품질이 높다"

Story 1.4(순수 스키마 정의)가 가장 높은 TEA 점수(92)와 가장 깔끔한 코드 리뷰를 받았다. 반면 Story 1.2(Settings + FastAPI + CORS + DI + 라우터 + conftest)는 범위가 넓어 4라운드 리뷰 + 다수 디버그 이슈가 발생. 이는 Story 분해 시 변경 범위를 좁히는 것이 중요함을 보여준다.

### 2. os.getenv vs Pydantic Settings: 컨텍스트에 따른 선택

Story 1.7에서 Celery 인스턴스에 `os.getenv`를 유지한 결정은 중요한 교훈이다. Worker가 독립 프로세스로 실행되는 환경에서 Pydantic Settings를 강제하면 불필요한 필수 필드 누락 에러가 발생한다. "규칙의 예외는 합리적 근거와 함께 문서화한다"는 원칙이 적용된 사례.

### 3. structlog 설정 변경은 통합 테스트가 필수

Story 1.3에서 `PrintLoggerFactory` -> `stdlib.LoggerFactory` 전환이 코드 리뷰에서 발견되었다. 로깅 설정 변경은 단위 테스트만으로는 실제 로그 출력 경로를 검증하기 어렵다. 통합 테스트에서 실제 로그 파일 생성을 확인하는 것이 필요하다.

### 4. FK 보류 패턴은 명확한 추적이 필요

Story 1.8에서 `pipeline_run_id` FK를 보류한 결정이 있었다. `pipeline_runs` 테이블이 아직 구현되지 않았기 때문이다. 이런 "보류 항목"은 해당 테이블이 구현될 때 자동으로 해소되도록 추적 메커니즘이 필요하다.

### 5. Dev 보고서의 AsyncMock 이슈 (Story 1.8)

Story 1.8에서 `AsyncMock` -> `MagicMock` 변경이 필요했다. `session.add()`가 동기 메서드인데 `AsyncMock`으로 목킹하면 예기치 않은 동작이 발생. 이는 "어떤 메서드가 sync/async인지 정확히 파악한 후 Mock을 선택해야 한다"는 교훈을 남겼다.

---

## 기술 부채 (Technical Debt)

### TD-1: Docker 테스트 미검증 (Priority: Medium)

- **현황**: 2 failed + 8 errors가 전 Epic에서 지속
- **영향**: Docker Compose 서비스 기동 검증이 자동화되지 않음
- **해소 방안**: CI/CD 환경에서 Docker 기동 테스트를 별도로 실행하거나, Docker 테스트를 pytest 마커로 분리하여 로컬 환경에서 수동 실행
- **담당 시점**: Epic 5 (통합 파이프라인) 또는 CI/CD 구축 시

### TD-2: pipeline_run_id FK 미연결 (Priority: Low)

- **현황**: `llm_cost_tracking.pipeline_run_id`에 FK 제약 없음
- **영향**: 데이터 무결성이 DB 레벨에서 보장되지 않음 (앱 레벨에서만 검증)
- **해소 방안**: `pipeline_runs` 테이블 구현 시 (Epic 5, Story 5.1) Alembic 마이그레이션으로 FK 추가
- **담당 시점**: Epic 5

### TD-3: 인수 테스트 파일 크기 (Priority: Low)

- **현황**: 여러 인수 테스트 파일이 300줄 이상
- **영향**: 가독성 저하, 테스트 유지보수 비용 증가
- **해소 방안**: AC 단위로 파일 분할하는 기준 수립 (예: AC 3개 이상이면 분할)
- **담당 시점**: Epic 2부터 적용 (새 테스트 작성 시)

### TD-4: Python 3.9 호환성 잔재 (Priority: Low)

- **현황**: Story 1.2에서 `X | None` 대신 `Optional[X]` + `# noqa: UP045` 사용
- **영향**: 코드 일관성 저하 (일부는 union type, 일부는 Optional)
- **해소 방안**: Python 3.10+ 환경이 확정되면 `Optional[X]` -> `X | None` 일괄 변환
- **담당 시점**: Epic 2 이후 (낮은 우선순위)

---

## 이전 회고 추적 (Previous Retro Follow-Through)

N/A -- 이것이 프로젝트 첫 번째 회고이므로, 이전 회고 액션 아이템이 존재하지 않는다.

---

## Epic 2 준비 사항 (Next Epic Preparation)

### Epic 2 개요

**Epic 2: M1 합성데이터 생성 모듈** -- 8 Stories (2.1 ~ 2.8)

사용자가 시드 데이터와 조건을 입력하면, LLM 기반으로 도메인 특화 테스트케이스를 자동 생성하고 품질을 검증하여 M2에 전달하는 모듈.

주요 구현 내용:
- AutoRAG 어댑터 (데이터 생성 파이프라인)
- RAGAS 어댑터 (품질 검증)
- Agent 유형별 템플릿 관리
- LLM 기반 합성 테스트케이스 생성 (단건 + 배치)
- M2로 TestSuite 전달 API

### Epic 1 의존성 확인

| Epic 2 필요 항목 | Epic 1 제공 Story | 상태 | 비고 |
|------------------|------------------|------|------|
| 어댑터 패턴 | Story 1.6 (StorageAdapter) | Ready | `core/adapters/` 패턴 확립 |
| 내부 스키마 (TestCase, MetricScores 등) | Story 1.4 | Ready | 20개 모델 정의 완료 |
| DB + ORM 기반 | Story 1.5 | Ready | async 엔진, Alembic 설정 완료 |
| S3 저장소 | Story 1.6 | Ready | upload/download/list/delete 구현 완료 |
| Celery 큐 (generation) | Story 1.7 | Ready | `m1.*` -> generation 큐 라우팅 설정 |
| LLM 비용 추적 | Story 1.8 | Ready | LLMCostTracker + 성능 계측 구현 완료 |
| 예외 계층 (DataGenerationError) | Story 1.3 | Ready | ARFBaseError 하위 클래스 정의 완료 |
| Settings/FastAPI | Story 1.2 | Ready | create_app 팩토리, DI 패턴 확립 |

모든 의존성이 충족된 상태이다.

### 준비 필요 항목

1. **AutoRAG v0.3.21 API 학습**: AutoRAG의 Data Creation 파이프라인 API(파싱 -> 청킹 -> QA 생성 -> 매핑) 호출 방식을 Context7 등으로 조사 필요
2. **RAGAS v0.4.3 API 학습**: RAGAS의 EvaluationDataset 생성 및 evaluate() 함수 호출 방식 조사 필요
3. **templates 테이블 설계**: Story 2.2에서 새 ORM 모델 + Alembic 마이그레이션이 필요. Story 1.5의 패턴(Experiment 모델) 참조
4. **test_suites 테이블 설계**: Story 2.5에서 test_suites ORM 모델 + 마이그레이션 필요. `experiment_id` FK 포함

### 잠재 리스크

| 리스크 | 영향도 | 완화 방안 |
|--------|--------|----------|
| AutoRAG v0.3.21 API 호환성 | High | Context7로 최신 문서 조회 후 어댑터 설계. 버전 고정으로 안정성 확보 |
| RAGAS v0.4.3 API 변경 | Medium | 동일하게 Context7 활용. 어댑터 내부에서만 RAGAS import하므로 변경 영향 격리 |
| LLM API 비용 급증 | Medium | LLMCostTracker의 check_budget으로 실행당 비용 상한 제어. 테스트에서는 Mock으로 LLM API 대체 |
| 인수 테스트 파일 크기 확대 | Low | Epic 1 교훈 적용: AC 3개 이상 Story는 테스트 파일 분할 |
| 외부 라이브러리 import 규칙 위반 | Medium | `modules/m1/`에서 AutoRAG/RAGAS 직접 import하면 fatal_implications 위반. 코드 리뷰 체크리스트에 포함 |

---

## 액션 아이템 (Action Items)

### 프로세스 개선

| ID | 항목 | 상세 | 적용 시점 |
|----|------|------|----------|
| AI-P1 | 코드 리뷰 패키지에 "AC 범위" 섹션 추가 | 리뷰 요청 패키지에 "이 Story의 AC 범위에 해당하는 변경만 리뷰 대상"임을 명시. 범위 밖 이슈는 별도 Tech Debt으로 기록하도록 안내 | Epic 2 Story 2.1부터 |
| AI-P2 | 인수 테스트 파일 분할 기준 수립 | AC 수가 3개 이상인 Story는 인수 테스트를 AC 단위 또는 기능 단위로 파일 분할. 파일당 300줄 이하 목표 | Epic 2 Step 1.5(ATDD)부터 |
| AI-P3 | Dev 자기 검증에 "lifespan 통합" 항목 추가 | FastAPI lifespan 이벤트에 영향을 주는 변경(DB 초기화, 어댑터 초기화 등)이 있을 경우, Dev 자기 검증 체크리스트에서 lifespan 통합 여부를 확인 | Epic 2부터 |

### 기술 부채 해소

| ID | 항목 | 상세 | 적용 시점 |
|----|------|------|----------|
| AI-T1 | Docker 테스트 분리 및 CI 연동 | Docker 관련 테스트를 `@pytest.mark.docker`로 분리하고, CI/CD에서만 실행하도록 구성. 로컬에서는 skip | Epic 5 또는 CI/CD 구축 시 |
| AI-T2 | pipeline_run_id FK 추가 | `pipeline_runs` 테이블 구현 시 `llm_cost_tracking.pipeline_run_id`에 FK 제약 추가 | Epic 5 Story 5.1 |

### 팀 합의사항

| ID | 항목 | 상세 |
|----|------|------|
| AI-C1 | 외부 라이브러리 조사를 Step 1(SM) 단계에서 수행 | Epic 2에서 AutoRAG/RAGAS 어댑터를 구현하기 전에, SM이 Story 파일 작성 시 Context7로 해당 라이브러리의 핵심 API를 조사하고 Story에 포함. Dev가 구현 시 API 불일치로 인한 재작업을 줄임 |
| AI-C2 | 어댑터 패턴 검증 포인트 강화 | 코드 리뷰 체크리스트 첫 번째 항목: "modules/에서 AutoRAG, RAGAS, Promptfoo, boto3를 직접 import하지 않는가?" -- fatal_implications #1 위반 여부를 최우선 확인 |
| AI-C3 | TEA 스코어 목표: 90 이상 유지 | Epic 1 평균 약 90. Epic 2에서도 동일 수준 유지를 목표로 함 |

---

## 준비 상태 평가 (Readiness Assessment)

| 평가 항목 | 상태 | 근거 |
|-----------|------|------|
| 인프라 의존성 | READY | 8개 의존 항목 모두 구현 완료 및 테스트 통과 |
| 아키텍처 패턴 | READY | 어댑터 패턴(Story 1.6), DI 패턴(Story 1.2/1.5), 예외 처리 패턴(Story 1.3) 모두 확립 |
| 테스트 인프라 | READY | conftest.py 공통 픽스처, TDD 프로세스, 커버리지 97.57% |
| 팀 프로세스 | READY | bmad 워크플로우 정착, decisions.md/progress.md 기록 습관 형성 |
| 외부 라이브러리 지식 | NEEDS WORK | AutoRAG v0.3.21, RAGAS v0.4.3 API 조사가 Epic 2 착수 전 필요 |

**종합 평가**: Epic 2 착수 준비 완료. 외부 라이브러리 API 조사는 Story 2.1/2.4 SM 단계에서 수행.

---

## 결론

Epic 1은 8개 Story 모두를 성공적으로 완료하여 프로젝트의 Core 인프라 기반을 확립했다. 최종 테스트 1,085건 통과, 커버리지 97.57%, 47/47 AC 커버라는 결과를 달성했다.

가장 큰 성과는 아키텍처 규칙(어댑터 패턴, 의존성 방향, Mock 정책)의 위반 없이 모든 구현을 완료한 것이다. 이는 Epic 2 이후의 모듈 구현에서 일관된 패턴을 따를 수 있는 토대가 되었다.

개선이 필요한 영역으로는 (1) 코드 리뷰 범위 불일치, (2) Docker 테스트 자동화 부재, (3) 인수 테스트 파일 크기 관리가 식별되었다. 이 중 (1)과 (3)은 Epic 2부터 프로세스 개선으로 즉시 적용할 수 있으며, (2)는 Epic 5 또는 CI/CD 구축 시점에 해소할 수 있다.

Epic 2에서는 AutoRAG와 RAGAS라는 실제 외부 라이브러리를 어댑터로 통합하는 첫 사례가 된다. Epic 1에서 확립한 어댑터 패턴과 테스트 전략이 올바르게 적용되는지가 핵심 검증 포인트가 될 것이다.
