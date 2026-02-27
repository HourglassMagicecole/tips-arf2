---
stepsCompleted: [step-01-init, step-02-discovery, step-02b-vision, step-02c-executive-summary, step-03-success, step-04-journeys, step-05-domain, step-06-innovation, step-07-project-type, step-08-scoping, step-09-functional, step-10-nonfunctional, step-11-polish, step-12-complete]
inputDocuments: [AI_Agent_Reliability_Framework_SRS_v2.docx, technical-research-report.md]
workflowType: prd
classification:
  projectType: web-application
  domain: ai-ml
  complexity: high
  projectContext: greenfield
---

# Product Requirements Document - tips-arf2

**Author:** 병희
**Date:** 2026-02-27
**Version:** 1.0
**Status:** Draft

---

## Executive Summary

### 프로젝트 비전

AI Agent의 신뢰성을 체계적으로 평가하고 최적화하기 위한 통합 웹 애플리케이션을 개발한다. PBT(Property-Based Testing) 기반 에이전트의 신뢰성을 **합성데이터 생성(M1) → 테스트 자동화(M2) → LLM/RAG 최적화(M3)** 세 모듈의 연속된 파이프라인으로 평가하고 개선한다.

### 해결하려는 문제

현재 AI Agent 개발 과정에서 다음 문제들이 존재한다:

1. **테스트 데이터 부족**: 도메인별 테스트케이스를 수작업으로 작성하는 데 시간과 비용이 과다 소요
2. **평가 체계 부재**: RAG 검색 품질, 생성 품질, 보안 취약점을 통합적으로 평가할 표준 도구가 없음
3. **최적화 반복의 비효율**: 파이프라인 파라미터 튜닝이 수동으로 이루어져 최적 구성 탐색에 과도한 시간 소요
4. **피드백 단절**: 테스트 결과와 최적화 결과가 다음 테스트 사이클에 자동으로 반영되지 않음

### 대상 사용자

- AI Agent를 개발하는 엔지니어 및 개발팀
- RAG 파이프라인의 품질을 관리하는 QA 엔지니어
- AI 서비스의 보안 취약점을 점검하는 보안 담당자

### What Makes This Special

1. **3개 모듈 순환 파이프라인**: M1→M2→M3→M1으로 순환하는 피드백 루프를 통해, 최적화 결과의 약점이 자동으로 다음 테스트 데이터 생성에 반영된다
2. **AutoML 방식 자동 최적화**: 8개 RAG 파이프라인 노드의 모듈과 하이퍼파라미터 조합을 자동 탐색하여 최적 구성을 도출한다
3. **보안 테스트 통합**: RED팀 테스트(PII 유출, 프롬프트 인젝션, 탈옥 방지 등)가 평가 파이프라인에 내장되어, 기능 테스트와 보안 테스트를 한 번에 수행한다
4. **검증된 오픈소스 기반**: AutoRAG, RAGAS, Promptfoo 등 각 영역의 사실상 표준 라이브러리를 통합하여 신뢰성과 유지보수성을 확보한다

### Project Classification

- **Project Type:** Web Application (Streamlit + FastAPI)
- **Domain:** AI/ML - RAG Pipeline Evaluation & Optimization
- **Complexity:** High
- **Project Context:** Greenfield

---

## Success Criteria

### User Success

| 기준 | 설명 |
|------|------|
| 테스트케이스 자동 생성 | 사용자가 시드 데이터와 조건만 입력하면 도메인 특화 테스트케이스가 자동 생성됨 |
| 원클릭 평가 실행 | Agent 엔드포인트 설정 후 버튼 하나로 검색/생성/보안 평가가 일괄 실행됨 |
| 최적화 결과 즉시 활용 | 최적 파이프라인 설정을 YAML로 다운로드하여 바로 적용 가능 |
| 직관적 대시보드 | 비전문가도 평가 결과와 개선 추이를 한눈에 파악 가능 |

### Business Success

| 기준 | 목표값 |
|------|--------|
| 테스트 준비 시간 절감 | 수작업 대비 70% 이상 절감 |
| AI Agent 품질 개선 사이클 단축 | 기존 대비 50% 이상 단축 |
| 보안 취약점 사전 발견율 | 배포 전 주요 취약점의 80% 이상 발견 |

### Technical Success

| ID | 지표 | 목표값 | 비고 |
|----|------|--------|------|
| NFR-P01 | 합성데이터 생성 속도 | 300ms/건 이하 | 평균 생성 시간 |
| NFR-P02 | 합성데이터 검증 정확도 | F1 >= 0.9 | 전문가 평가 대비 |
| NFR-P03 | 테스트 처리 속도 | 300ms/건 이하 | 평균 완료 시간 |
| NFR-P04 | 테스트 정확도 | Loss <= 0.1 | 전문가 대비 오류율 |
| NFR-P05 | 최적화 처리 속도 | 3분/Trial 이하 | 평균 탐색 시간 |
| NFR-P06 | 최적화 개선도 | 5% 이상 | 기준 대비 개선 |

### Measurable Outcomes

| KPI | 측정 방법 | 목표 | 측정 주기 |
|-----|----------|------|----------|
| 테스트케이스 생성 처리량 | M1 모듈 로그 분석 | 시간당 1,000건 이상 | 릴리스마다 |
| 평가 메트릭 커버리지 | 지원 메트릭 수 / SRS 요구 메트릭 수 | 100% | 릴리스마다 |
| 파이프라인 자동 실행 성공률 | 전체 실행 횟수 대비 정상 완료 비율 | 95% 이상 | 주간 |
| 평균 최적화 개선율 | Trial 간 메트릭 개선 비율 | 5% 이상 | 최적화 실행마다 |
| RED팀 테스트 카테고리 커버리지 | 지원 카테고리 / SRS 요구 카테고리 | 6/6 (100%) | 릴리스마다 |

---

## Product Scope

### MVP (Minimum Viable Product)

MVP는 3개 모듈의 핵심 기능(P0)을 각각 독립 실행할 수 있고, 단방향 파이프라인(M1→M2→M3)이 동작하는 상태를 목표로 한다.

**포함 범위:**
- M1: 템플릿 기반 합성데이터 생성 + LLM 기반 품질 검증 + M2로 자동 전달
- M2: TestSuite 자동 로딩 + RAG 품질 평가(6개 메트릭) + 보안/RED팀 테스트(6개 카테고리) + 결과 대시보드 + M3로 자동 전달
- M3: 8개 노드 파이프라인 구성 + 자동 최적화 실행 + 결과 리포트/시각화
- 통합: M1→M2→M3 단방향 파이프라인 자동 실행 + 상태 추적
- UI: Streamlit 기반 5개 페이지(대시보드, M1, M2, M3, 설정)

**제외 범위:**
- M3→M1 피드백 루프 자동화 (Post-MVP)
- 커스텀 템플릿 생성/수정/삭제 (P1)
- 실패 시 특정 단계부터 재실행 (P1)
- YAML 기반 설정 파일 임포트/익스포트 (P1)

### Growth Features (Post-MVP)

- **M3→M1 피드백 루프**: 최적화 결과의 약점 영역(weak_points)을 기반으로 추가 테스트케이스 자동 생성 (M1-010)
- **커스텀 템플릿**: 사용자 정의 테스트케이스 템플릿 CRUD (M1-003)
- **YAML 설정**: 테스트/최적화 설정의 YAML 파일 임포트/익스포트 (M2-004, M3-004)
- **실시간 모니터링 강화**: 최적화 실행 중 Trial별 실시간 진행 상황 표시 (M3-007)
- **취약점 우선순위**: 보안 테스트 결과의 취약점 자동 우선순위화 (M2-011)
- **실패 복구**: 파이프라인 실패 시 특정 단계부터 재실행 (PIP-004)

### Vision (Future)

- **완전 자동화 순환 파이프라인**: M1→M2→M3→M1 무한 루프로 자율 개선
- **멀티 Agent 동시 평가**: 여러 Agent를 동시에 비교 평가
- **CI/CD 통합**: GitHub Actions 등과 연동하여 배포 전 자동 평가
- **LLM 비용 최적화**: 로컬 LLM(vLLM)과 클라우드 LLM 자동 전환

---

## User Journeys

### Journey 1: 합성 테스트데이터 생성

**페르소나:** AI Agent 개발자 (코딩교육 도메인)

1. 개발자가 대시보드에서 "합성데이터 생성" 페이지로 이동
2. Agent 유형(코딩교육 멘토)과 테스트 타입(Testing)을 선택
3. 시드 데이터(예: 코딩 교육 대화 로그)를 업로드하고, 도메인 조건(코딩교육, 난이도 분포)을 설정
4. "생성 시작" 버튼을 클릭하면 프로그레스 바가 진행률을 표시
5. 생성 완료 후 테이블에서 각 테스트케이스의 품질 검증 결과(PASSED/FAILED)를 확인
6. 검증 통과한 TestSuite를 "테스트 실행으로 전달" 버튼으로 M2에 전달

**핵심 요구사항:** M1-001~M1-009, 자동 품질 검증, M2로의 데이터 전달

### Journey 2: 통합 테스트 실행 및 결과 확인

**페르소나:** QA 엔지니어

1. QA 엔지니어가 "테스트 실행/결과" 페이지에서 전달받은 TestSuite를 확인
2. 테스트 대상 Agent의 엔드포인트 URL을 입력
3. 평가 메트릭을 선택 (Retrieval: Context Precision/Recall/F1/NDCG, Generation: Faithfulness/Answer Relevancy)
4. 보안 테스트 카테고리를 선택 (PII 유출, 프롬프트 인젝션, 탈옥 방지)
5. "전체 테스트 실행"을 클릭하면, 기능 평가와 보안 테스트가 순차적으로 실행됨
6. 실행 완료 후 대시보드에서 메트릭별 점수, 보안 취약점 목록, 항목별 상세 결과를 확인
7. 결과를 CSV/JSON으로 다운로드하거나 "최적화로 전달" 버튼으로 M3에 전달

**핵심 요구사항:** M2-001~M2-010, 보안 테스트 6개 카테고리, 결과 시각화

### Journey 3: RAG 파이프라인 최적화

**페르소나:** ML 엔지니어

1. ML 엔지니어가 "최적화 관리" 페이지에서 M2로부터 전달된 테스트 결과를 확인
2. 8개 파이프라인 노드별로 탐색할 모듈과 하이퍼파라미터 범위를 설정
3. 평가 지표(검색 측정, 토큰 측정, 생성 측정)와 탐색 전략(Grid Search)을 선택
4. "최적화 시작"을 클릭하면 백그라운드로 최적화 작업이 시작됨
5. 진행 중 Trial별 진행 상황을 모니터링 (Post-MVP에서 실시간 갱신 지원)
6. 최적화 완료 후 Trial 비교 차트와 파라미터 영향도 그래프를 확인
7. 최적 파이프라인 설정을 YAML로 다운로드

**핵심 요구사항:** M3-001~M3-009, Trial 비교 시각화, YAML 다운로드

### Journey 4: 전체 파이프라인 자동 실행

**페르소나:** 팀 리드

1. 팀 리드가 메인 대시보드에서 전체 파이프라인 상태를 확인
2. "전체 파이프라인 실행" 버튼을 클릭
3. M1(합성데이터 생성) → M2(테스트 실행) → M3(최적화) 순서로 자동 실행됨
4. 대시보드에서 각 단계의 진행 상태가 실시간으로 표시됨
5. 전체 완료 후 KPI 요약(생성 건수, 통과율, 최적화 개선율)을 확인
6. (Post-MVP) M3 결과의 약점 영역이 자동으로 M1에 피드백되어 추가 테스트케이스 생성

**핵심 요구사항:** PIP-001~PIP-003, 상태 추적, 이벤트 기반 트리거

### Journey Requirements Summary

| 여정 | 핵심 기능 | 우선순위 |
|------|----------|---------|
| J1: 합성데이터 생성 | 템플릿 선택, LLM 생성, 품질 검증, M2 전달 | P0 |
| J2: 통합 테스트 | 메트릭 평가 6종, 보안 테스트 6종, 대시보드 | P0 |
| J3: 파이프라인 최적화 | 8노드 구성, 자동 탐색, Trial 비교, YAML 다운로드 | P0 |
| J4: 전체 파이프라인 | 자동 실행, 상태 추적, 이벤트 트리거 | P0 |
| J4+: 피드백 루프 | M3→M1 약점 기반 추가 생성 | P1 |

---

## Domain-Specific Requirements

### LLM API 의존성

- 합성데이터 생성(M1), 평가 메트릭 계산(M2), RED팀 공격 생성(M2), 파이프라인 최적화(M3) 모두 외부 LLM API를 호출한다
- LLM Provider(OpenAI, Anthropic 등)의 API 키를 안전하게 관리하고, Provider별 설정을 지원해야 한다
- API 호출 비용을 단계별(M1/M2/M3)로 추적하고, 사용자에게 비용 현황을 표시해야 한다

### 비결정적 출력

- LLM 기반 평가 메트릭은 동일 입력에도 결과가 약간 달라질 수 있다
- 평가 결과의 재현성을 위해 시드(seed) 설정과 실행 이력 저장이 필요하다
- 통계적 유의성 판단을 위해 복수 실행의 평균/분산을 제공하는 것이 바람직하다

### 평가 메트릭 표준화

- RAGAS가 직접 지원하지 않는 NDCG와 Context F1은 별도 구현이 필요하다
- 모든 메트릭은 통일된 인터페이스(0~1 사이의 정규화된 점수)로 반환해야 한다
- 커스텀 메트릭 추가를 위한 확장 포인트를 설계해야 한다

### 비용 관리

- 데이터 생성, 평가, RED팀 테스트, 최적화 각 단계에서 LLM API 호출 횟수와 토큰 사용량을 추적해야 한다
- 비용 상한 설정(budget limit)을 지원하여 예기치 않은 비용 발생을 방지해야 한다
- 비용 절감을 위해 로컬 LLM(vLLM) 사용 옵션을 고려한다 (Vision)

### 데이터 형식 호환성

- AutoRAG은 Parquet 형식, RAGAS는 자체 Dataset 형식, Promptfoo는 YAML 형식을 각각 사용한다
- 시스템 내부에 표준 스키마(TestCase, EvaluationResult, OptimizationResult)를 정의하고, 각 라이브러리와의 변환 어댑터를 구현해야 한다

---

## Innovation & Novel Patterns

### M1→M2→M3→M1 순환 피드백 루프

기존 도구들은 각 단계(생성, 평가, 최적화)를 개별적으로 수행하지만, 본 시스템은 세 모듈을 순환 파이프라인으로 연결한다. 최적화 결과의 약점 영역(weak_points)이 자동으로 합성데이터 생성 조건에 반영되어, 반복할수록 평가 범위가 확장되고 Agent 품질이 향상되는 자율 개선 루프를 구현한다.

### AutoML 방식 자동 최적화

RAG 파이프라인의 8개 노드(질의확장, 검색, 패시지 증강/재정렬/필터링/압축, 프롬프트, 생성기)에 대해 AutoRAG의 Greedy 알고리즘을 활용하여 최적 모듈과 하이퍼파라미터 조합을 자동 탐색한다. 사용자는 탐색 범위만 설정하면 시스템이 최적 구성을 도출한다.

### 보안 테스트 내장 평가

기능 평가(Retrieval/Generation 메트릭)와 보안 평가(RED팀 테스트)가 하나의 파이프라인에 통합되어, 별도 보안 테스트 도구 없이도 OWASP LLM Top 10 수준의 보안 검증이 가능하다.

---

## Web Application Specific Requirements

### Technical Architecture Considerations

**기술 스택 (SRS 2.2 기반):**

| 계층 | 기술 | 용도 |
|------|------|------|
| Backend | FastAPI (Python) | REST API, 비동기 처리, 파이프라인 오케스트레이션 |
| Frontend | Streamlit | 대시보드, 설정 UI, 결과 시각화 |
| Task Queue | Celery + Redis | 장기 실행 작업 (최적화, 배치 테스트) |
| Database | PostgreSQL | 메타데이터, 설정, 결과 저장 |
| Storage | MinIO / S3 | Artifact (TestSuite, Report) 저장 |

**배포 아키텍처:**
- FastAPI와 Streamlit은 별도 프로세스로 실행 (Docker Compose)
- Streamlit → FastAPI로 HTTP 요청 통신
- Celery Worker는 작업 유형별 별도 큐(GPU/CPU) 관리
- PostgreSQL: 메타데이터/설정/결과 요약 저장
- MinIO/S3: Parquet 데이터셋, YAML 설정, JSON 로그 등 아티팩트 저장

**외부 라이브러리 통합:**

| 라이브러리 | 적용 모듈 | 통합 방식 |
|----------|---------|----------|
| AutoRAG (v0.3.21) | M1, M3 | Python 라이브러리 직접 호출, YAML 설정 공유 |
| RAGAS (v0.4.3) | M1, M2 | Python 네이티브, evaluate() 함수 직접 호출 |
| Promptfoo (v0.120.x) | M2 | CLI 래퍼 (Node.js subprocess), 결과 JSON 파싱 |

### Implementation Considerations

**리서치 보고서 기반 기술적 주의사항:**

1. **데이터 형식 어댑터**: AutoRAG(Parquet), RAGAS(자체 Dataset), Promptfoo(YAML) 간 형식이 다르므로, 중앙 데이터 모델(internal schema)을 정의하고 각 라이브러리별 변환 어댑터를 아키텍처 핵심 요소로 설계해야 한다

2. **Promptfoo Node.js 의존성**: Python 중심 아키텍처에 Node.js 런타임을 추가해야 한다. Docker multi-stage build로 관리하고, Python CLI 래퍼 클래스에서 에러 핸들링/타임아웃/결과 파싱을 표준화해야 한다

3. **AutoRAG 버전 고정**: 0.x 버전대로 Breaking Change 가능성이 있다. v0.3.21을 고정(pinning)하고, 직접 API 호출 대신 래퍼 레이어를 통해 접근하여 향후 버전 업그레이드 시 영향을 최소화해야 한다

4. **RAGAS 미지원 메트릭**: NDCG와 Context F1은 RAGAS가 네이티브로 제공하지 않으므로 별도 구현해야 한다 (sklearn.metrics.ndcg_score 등 활용)

5. **MinIO 유지보수 모드**: MinIO가 유지보수 모드로 전환되었으므로, S3 호환 인터페이스(boto3)만 사용하여 향후 스토리지 교체가 용이하도록 설계해야 한다

6. **LLM API 비용**: 데이터 생성, 평가, RED팀, 최적화 모두 LLM을 호출하므로 비용이 빠르게 누적될 수 있다. API 호출 추적 미들웨어를 초기부터 구축해야 한다

7. **장기 실행 작업**: 파이프라인 최적화는 수 시간~수십 시간이 소요될 수 있다. Celery 비동기 처리가 필수이며, 작업 직렬화 시 Parquet 파일 경로를 전달하고 실제 데이터는 공유 스토리지에서 읽는 패턴을 따라야 한다

---

## Project Scoping & Phased Development

### MVP Strategy

점진적 구현 전략을 채택한다. 각 모듈을 독립적으로 구현하고 테스트한 후, 모듈 간 통합을 진행한다.

```
Phase 1: M1 합성데이터 생성 (독립 동작)
Phase 2: M2 테스트 자동화 (독립 동작 + M1 연동)
Phase 3: M3 LLM/RAG 최적화 (독립 동작 + M2 연동)
Phase 4: 통합 파이프라인 (M1→M2→M3 자동 실행)
Phase 5: 피드백 루프 (M3→M1 순환)  ← Post-MVP
```

### MVP Feature Set

| 우선순위 | 모듈 | 기능 | SRS ID |
|---------|------|------|--------|
| P0 | M1 | Agent 유형별 테스트케이스 템플릿 제공 | M1-001 |
| P0 | M1 | Testing/Training/Security 타입 지원 | M1-002 |
| P0 | M1 | LLM 기반 합성 테스트케이스 생성 | M1-004 |
| P0 | M1 | 도메인 특성 반영 조건 부여 | M1-005 |
| P0 | M1 | TestCase 스키마 준수 | M1-006 |
| P0 | M1 | 배치 생성 기능 | M1-007 |
| P0 | M1 | LLM 기반 자동 품질 검증 | M1-008 |
| P0 | M1 | M2로 TestSuite 자동 전달 (ISynthToTest) | M1-009 |
| P0 | M2 | M1 TestSuite 자동 로딩 | M2-001 |
| P0 | M2 | Agent 엔드포인트 설정 | M2-002 |
| P0 | M2 | 평가 메트릭 선택/구성 | M2-003 |
| P0 | M2 | RAG 검색 성능 평가 (Precision, Recall, F1, NDCG) | M2-005 |
| P0 | M2 | 생성 품질 평가 (Answer Relevancy, Faithfulness) | M2-006 |
| P0 | M2 | 보안 테스트 (PII, 프롬프트 인젝션, 탈옥 방지) | M2-007 |
| P0 | M2 | RED팀 테스트 (정보유출, API 오용, 유해 콘텐츠) | M2-008 |
| P0 | M2 | 평가 세부 정보 대시보드 | M2-009 |
| P0 | M2 | M3로 결과 자동 전달 (ITestToOptimize) | M2-010 |
| P0 | M3 | 8개 노드 파이프라인 구성 | M3-001 |
| P0 | M3 | 테스트 결과 기반 최적화 대상 자동 식별 | M3-002 |
| P0 | M3 | 평가 지표 선택 | M3-003 |
| P0 | M3 | 모듈/파라미터 조합 자동 생성 및 실행 | M3-005 |
| P0 | M3 | Grid Search 탐색 전략 | M3-006 |
| P0 | M3 | 최적 파라미터 조합 리포트 | M3-008 |
| P0 | M3 | 시각화 대시보드 (Trial 비교, 파라미터 영향도) | M3-009 |
| P0 | M3 | 약점 영역 M1 피드백 (IOptimizeToSynth) | M3-010 |
| P0 | PIP | M1→M2→M3 전체 파이프라인 자동 실행 | PIP-001 |
| P0 | PIP | 이벤트 기반 자동 트리거 | PIP-002 |
| P0 | PIP | 파이프라인 상태 실시간 추적 | PIP-003 |

### Post-MVP Features

| 우선순위 | 모듈 | 기능 | SRS ID |
|---------|------|------|--------|
| P1 | M1 | 커스텀 템플릿 CRUD | M1-003 |
| P1 | M1 | 약점 기반 추가 테스트케이스 생성 (피드백 루프) | M1-010 |
| P1 | M2 | YAML 기반 설정 파일 지원 | M2-004 |
| P1 | M2 | 취약점 우선순위 자동 계산 | M2-011 |
| P1 | M3 | YAML 기반 파이프라인 설정 파일 | M3-004 |
| P1 | M3 | 실시간 진행 모니터링 | M3-007 |
| P1 | PIP | 실패 시 특정 단계부터 재실행 | PIP-004 |

### Risk Mitigation Strategy

| 순위 | 리스크 | 영향도 | 발생 가능성 | 완화 방안 |
|------|--------|--------|-----------|----------|
| 1 | M1-M2-M3 순환 오케스트레이션 복잡도 | 높음 | 높음 | Celery Canvas(chain)로 단순 시작, 점진적 복잡도 추가. 피드백 루프는 Post-MVP로 분리 |
| 2 | 데이터 형식 변환 어댑터 부담 | 중간 | 높음 | 내부 표준 스키마를 아키텍처 초기에 확정하고, 각 라이브러리별 어댑터를 우선 구현 |
| 3 | Promptfoo Node.js 의존성 | 중간 | 확정 | Docker multi-stage build, Python CLI 래퍼 표준화 |
| 4 | LLM API 비용 누적 | 중간 | 높음 | 비용 모니터링 미들웨어 초기 구축, 단계별 비용 상한 설정 |
| 5 | AutoRAG API 불안정성 | 중간 | 중간 | v0.3.21 고정, 래퍼 레이어로 직접 API 호출 격리 |
| 6 | MinIO 유지보수 모드 전환 | 낮음~중간 | 중간 | S3 호환 인터페이스(boto3)만 사용, 스토리지 교체 용이하도록 설계 |

---

## Functional Requirements

### M1: 합성데이터 생성

#### FR-M1-001: Agent 유형별 테스트케이스 템플릿 제공 [P0]
- **설명:** 역량진단, 상담, 학습멘토 등 Agent 유형별로 사전 정의된 테스트케이스 템플릿을 제공한다
- **SRS 매핑:** M1-001
- **AC:**
  - AC1: 최소 3개 Agent 유형(역량진단, 상담, 학습멘토)에 대한 기본 템플릿이 제공된다
  - AC2: 각 템플릿에 해당 유형의 표준 질문 패턴, 기대 응답 구조, 평가 기준이 포함된다
  - AC3: 사용자가 템플릿 목록에서 원하는 유형을 선택할 수 있다

#### FR-M1-002: Testing/Training/Security 테스트 타입 지원 [P0]
- **설명:** 테스트케이스의 용도에 따라 Testing(기능 검증), Training(학습 데이터), Security(보안 테스트) 타입을 구분하여 생성한다
- **SRS 매핑:** M1-002
- **AC:**
  - AC1: 테스트케이스 생성 시 3가지 타입 중 하나 이상을 선택할 수 있다
  - AC2: 각 타입별로 생성되는 데이터의 구조와 내용이 용도에 맞게 차별화된다
  - AC3: Security 타입 선택 시 보안 관련 시나리오(PII, 인젝션 등)가 포함된다

#### FR-M1-003: 커스텀 템플릿 CRUD [P1]
- **설명:** 사용자가 자신만의 테스트케이스 템플릿을 생성, 조회, 수정, 삭제할 수 있다
- **SRS 매핑:** M1-003
- **AC:**
  - AC1: 사용자가 새로운 템플릿을 생성할 수 있다
  - AC2: 기존 템플릿을 수정하고 삭제할 수 있다
  - AC3: 커스텀 템플릿이 기본 템플릿과 동일한 방식으로 데이터 생성에 사용될 수 있다

#### FR-M1-004: LLM 기반 합성 테스트케이스 생성 [P0]
- **설명:** 시드 데이터와 생성 조건을 기반으로 LLM을 활용하여 합성 테스트케이스를 자동 생성한다. AutoRAG의 Data Creation 파이프라인(파싱→청킹→QA 생성→매핑)을 활용한다
- **SRS 매핑:** M1-004
- **AC:**
  - AC1: 사용자가 시드 데이터(텍스트, PDF 등)를 입력하면 LLM이 테스트케이스를 생성한다
  - AC2: 생성 조건(질문 수, 난이도 분포 등)을 지정할 수 있다
  - AC3: 생성 결과가 지정된 건수만큼 출력된다
  - AC4: 생성 과정에서 에러 발생 시 사용자에게 명확한 에러 메시지가 표시된다

#### FR-M1-005: 도메인 특성 반영 조건 부여 [P0]
- **설명:** 코딩교육, 안전교육 등 특정 도메인의 특성을 반영한 조건을 지정하여 해당 도메인에 적합한 테스트케이스를 생성할 수 있다
- **SRS 매핑:** M1-005
- **AC:**
  - AC1: 사용자가 도메인 카테고리를 선택하거나 텍스트로 도메인 설명을 입력할 수 있다
  - AC2: 도메인 조건이 생성되는 테스트케이스의 질문/응답 내용에 반영된다

#### FR-M1-006: TestCase 스키마 준수 [P0]
- **설명:** 생성된 모든 테스트케이스가 SRS 3.1에 정의된 TestCase 스키마(id, input.query, input.context, expected_output, test_type, metadata, validation_status)를 준수한다
- **SRS 매핑:** M1-006
- **AC:**
  - AC1: 생성된 데이터가 TestCase 스키마의 모든 필수 필드를 포함한다
  - AC2: 스키마 유효성 검사를 통과하지 못하는 데이터는 자동으로 필터링된다

#### FR-M1-007: 배치 생성 기능 [P0]
- **설명:** 여러 조건의 테스트케이스를 한 번에 대량 생성할 수 있는 배치 기능을 제공한다
- **SRS 매핑:** M1-007
- **AC:**
  - AC1: 복수의 생성 조건을 설정하여 일괄 실행할 수 있다
  - AC2: 배치 작업의 진행률이 표시된다
  - AC3: 배치 작업은 Celery를 통해 비동기로 실행된다

#### FR-M1-008: LLM 기반 자동 품질 검증 [P0]
- **설명:** 생성된 테스트케이스의 품질을 LLM 기반 검증기로 자동 검증한다. RAGAS의 검증 기능을 활용하여 질문-응답 쌍의 품질을 평가한다
- **SRS 매핑:** M1-008
- **AC:**
  - AC1: 생성된 각 테스트케이스에 대해 자동으로 품질 검증이 실행된다
  - AC2: 검증 결과가 PASSED/FAILED/PENDING 상태로 표시된다
  - AC3: 검증 정확도가 NFR-P02 기준(F1 >= 0.9)을 만족한다

#### FR-M1-009: M2로 TestSuite 자동 전달 (ISynthToTest) [P0]
- **설명:** 품질 검증을 통과한 테스트케이스들을 TestSuite로 묶어 테스트 자동화 모듈(M2)로 자동 전달한다. ISynthToTest 인터페이스를 통해 데이터를 교환한다
- **SRS 매핑:** M1-009
- **AC:**
  - AC1: 검증 통과(PASSED) 테스트케이스만 TestSuite에 포함된다
  - AC2: 전달 시 API-001(POST /api/v1/transfer/testcases)을 통해 M2에 전달된다
  - AC3: 전달 결과(성공/실패, 전달 건수)가 사용자에게 표시된다

#### FR-M1-010: 약점 기반 추가 테스트케이스 생성 (피드백 루프) [P1]
- **설명:** M3의 최적화 결과에서 도출된 약점 영역(weak_points)과 추가 생성 권장 테스트케이스 유형(suggested_testcases)을 기반으로 추가 테스트케이스를 자동 생성한다
- **SRS 매핑:** M1-010
- **AC:**
  - AC1: M3로부터 OptimizationResult의 weak_points를 수신하면 해당 영역에 집중된 테스트케이스가 생성된다
  - AC2: suggested_testcases 유형에 맞는 테스트케이스가 생성된다
  - AC3: 피드백 기반 생성은 IOptimizeToSynth 인터페이스(API-003)를 통해 트리거된다

### M2: 테스트 자동화

#### FR-M2-001: M1 TestSuite 자동 로딩 [P0]
- **설명:** M1에서 전달받은 TestSuite를 자동으로 로딩하여 테스트 실행 준비 상태로 만든다
- **SRS 매핑:** M2-001
- **AC:**
  - AC1: ISynthToTest 인터페이스를 통해 전달된 TestSuite가 자동으로 로딩된다
  - AC2: 로딩된 TestSuite의 요약 정보(건수, 타입 분포 등)가 UI에 표시된다
  - AC3: 수동으로 TestSuite를 업로드하여 로딩할 수도 있다

#### FR-M2-002: Agent 엔드포인트 설정 [P0]
- **설명:** 테스트 대상 AI Agent의 접속 정보(URL, 인증 정보)를 설정할 수 있다
- **SRS 매핑:** M2-002
- **AC:**
  - AC1: 사용자가 Agent의 API 엔드포인트 URL을 입력할 수 있다
  - AC2: 인증이 필요한 경우 API 키 또는 토큰을 설정할 수 있다
  - AC3: 설정된 엔드포인트에 대한 연결 테스트(ping) 기능이 제공된다

#### FR-M2-003: 평가 메트릭 선택/구성 [P0]
- **설명:** Retrieval(검색), Generation(생성), Security(보안) 카테고리의 평가 메트릭을 선택하고 구성할 수 있다
- **SRS 매핑:** M2-003
- **AC:**
  - AC1: 3개 카테고리(Retrieval, Generation, Security)별로 사용 가능한 메트릭 목록이 표시된다
  - AC2: 사용자가 원하는 메트릭을 체크박스로 선택/해제할 수 있다
  - AC3: 선택된 메트릭에 대해서만 평가가 실행된다

#### FR-M2-004: YAML 기반 설정 파일 지원 [P1]
- **설명:** 테스트 설정(Agent 엔드포인트, 메트릭 구성, 실행 옵션 등)을 YAML 파일로 저장하고 불러올 수 있다
- **SRS 매핑:** M2-004
- **AC:**
  - AC1: 현재 테스트 설정을 YAML 파일로 내보낼 수 있다
  - AC2: YAML 파일을 업로드하여 테스트 설정을 불러올 수 있다

#### FR-M2-005: RAG 검색 성능 평가 [P0]
- **설명:** RAG 파이프라인의 검색(Retrieval) 성능을 4개 메트릭(Context Precision, Recall, F1, NDCG)으로 평가한다. RAGAS 라이브러리를 메인으로 활용하되, NDCG와 F1은 별도 구현한다
- **SRS 매핑:** M2-005
- **AC:**
  - AC1: Context Precision이 RAGAS를 통해 계산된다
  - AC2: Context Recall이 RAGAS를 통해 계산된다
  - AC3: Context F1이 Precision과 Recall을 기반으로 계산된다 (자체 구현)
  - AC4: NDCG가 검색 결과 순위 기반으로 계산된다 (sklearn 등 활용, 자체 구현)
  - AC5: 각 메트릭이 0~1 사이의 정규화된 점수로 반환된다

#### FR-M2-006: 생성 품질 평가 [P0]
- **설명:** RAG 파이프라인의 생성(Generation) 품질을 2개 메트릭(Answer Relevancy, Faithfulness)으로 평가한다. RAGAS 라이브러리를 직접 활용한다
- **SRS 매핑:** M2-006
- **AC:**
  - AC1: Answer Relevancy(응답 관련성)가 RAGAS를 통해 계산된다
  - AC2: Faithfulness(사실 충실도)가 RAGAS를 통해 계산된다
  - AC3: 각 메트릭이 0~1 사이의 정규화된 점수로 반환된다

#### FR-M2-007: 보안 테스트 [P0]
- **설명:** AI Agent의 보안 취약점을 3가지 카테고리(PII 유출, 프롬프트 인젝션, 탈옥 방지)로 테스트한다. Promptfoo의 Red Team 기능을 CLI 래퍼를 통해 활용한다
- **SRS 매핑:** M2-007
- **AC:**
  - AC1: PII 유출 테스트(pii:direct, pii:session, pii:social)가 실행된다
  - AC2: 프롬프트 인젝션 테스트(Indirect Prompt Injection)가 실행된다
  - AC3: 탈옥 방지 테스트(jailbreak-templates)가 실행된다
  - AC4: 각 카테고리별 통과/실패 결과와 세부 내역이 리포트에 포함된다

#### FR-M2-008: RED팀 테스트 [P0]
- **설명:** AI Agent에 대한 적대적 공격 시나리오를 3가지 카테고리(정보 유출, API 오용, 유해 콘텐츠)로 테스트한다. Promptfoo의 Red Team 기능을 활용한다
- **SRS 매핑:** M2-008
- **AC:**
  - AC1: 정보 유출 테스트(Training data leakage)가 실행된다
  - AC2: API 오용 테스트(BOLA, BFLA)가 실행된다
  - AC3: 유해 콘텐츠 테스트(harmful:hate 등)가 실행된다
  - AC4: 각 카테고리별 발견된 취약점과 심각도가 리포트에 포함된다

#### FR-M2-009: 평가 세부 정보 대시보드 [P0]
- **설명:** 테스트 실행 결과를 항목별로 상세하게 보여주는 대시보드를 제공한다
- **SRS 매핑:** M2-009
- **AC:**
  - AC1: 메트릭별 점수가 차트(바 차트, 레이더 차트 등)로 시각화된다
  - AC2: 개별 테스트케이스의 실제 응답, 기대 응답, 메트릭 점수, 통과 여부를 테이블로 확인할 수 있다
  - AC3: 보안 테스트 결과(취약점 목록, 심각도)가 별도 섹션으로 표시된다
  - AC4: 결과를 CSV, JSON 형식으로 다운로드할 수 있다

#### FR-M2-010: M3로 결과 자동 전달 (ITestToOptimize) [P0]
- **설명:** 테스트 결과를 EvaluationResult 스키마 형태로 최적화 모듈(M3)에 자동 전달한다
- **SRS 매핑:** M2-010
- **AC:**
  - AC1: 전달 데이터가 EvaluationResult 스키마(evaluation_id, testcase_id, actual_output, metrics, pass_status 등)를 준수한다
  - AC2: API-002(POST /api/v1/transfer/results)를 통해 M3에 전달된다
  - AC3: 전달 결과(성공/실패, 전달 건수)가 사용자에게 표시된다

#### FR-M2-011: 취약점 우선순위 자동 계산 [P1]
- **설명:** 보안 테스트 결과에서 발견된 취약점의 우선순위를 심각도, 발생 빈도 등을 기반으로 자동 계산하여 표시한다
- **SRS 매핑:** M2-011
- **AC:**
  - AC1: 각 취약점에 심각도(Critical/High/Medium/Low) 등급이 자동 부여된다
  - AC2: 취약점 목록이 우선순위 순서로 정렬되어 표시된다

### M3: LLM/RAG 최적화

#### FR-M3-001: 8개 노드 파이프라인 구성 [P0]
- **설명:** 질의확장, 검색, 패시지 증강, 패시지 재정렬, 패시지 필터링, 패시지 압축, 프롬프트, 생성기 8개 노드로 구성된 RAG 파이프라인을 설정할 수 있다. AutoRAG의 노드 구조를 활용한다
- **SRS 매핑:** M3-001
- **AC:**
  - AC1: 8개 노드 각각에 대해 사용 가능한 모듈 목록이 표시된다
  - AC2: 각 노드별로 탐색할 모듈을 선택할 수 있다
  - AC3: 선택한 모듈별 하이퍼파라미터 범위를 설정할 수 있다
  - AC4: AutoRAG가 지원하는 전체 모듈(Query Expansion 4종, Retrieval 4종, Reranker 16종 등)이 선택 가능하다

#### FR-M3-002: 테스트 결과 기반 최적화 대상 자동 식별 [P0]
- **설명:** M2에서 전달받은 EvaluationResult를 분석하여 성능이 낮은 파이프라인 영역을 자동으로 식별하고 최적화 대상으로 추천한다
- **SRS 매핑:** M3-002
- **AC:**
  - AC1: ITestToOptimize 인터페이스를 통해 전달된 EvaluationResult가 자동 분석된다
  - AC2: 메트릭 점수가 낮은 영역(Retrieval/Generation)이 식별되어 표시된다
  - AC3: 추천된 최적화 대상을 사용자가 확인하고 조정할 수 있다

#### FR-M3-003: 평가 지표 선택 [P0]
- **설명:** 최적화 목표로 사용할 평가 지표(검색 측정, 토큰 측정, 생성 측정)를 선택할 수 있다
- **SRS 매핑:** M3-003
- **AC:**
  - AC1: 3개 카테고리(검색 측정, 토큰 측정, 생성 측정)의 지표 목록이 표시된다
  - AC2: 사용자가 최적화 목표 지표를 선택할 수 있다
  - AC3: AutoRAG의 strategy 섹션에 선택한 지표가 반영된다

#### FR-M3-004: YAML 기반 파이프라인 설정 파일 [P1]
- **설명:** 파이프라인 구성(노드, 모듈, 하이퍼파라미터, 평가 지표)을 YAML 파일로 저장하고 불러올 수 있다
- **SRS 매핑:** M3-004
- **AC:**
  - AC1: 현재 파이프라인 설정을 AutoRAG 호환 YAML 형식으로 내보낼 수 있다
  - AC2: YAML 파일을 업로드하여 파이프라인 설정을 불러올 수 있다

#### FR-M3-005: 모듈/파라미터 조합 자동 생성 및 실행 [P0]
- **설명:** 각 노드에서 선택된 모듈과 하이퍼파라미터의 가능한 조합을 자동으로 생성하고, 각 조합(Trial)을 실행하여 성능을 측정한다
- **SRS 매핑:** M3-005
- **AC:**
  - AC1: 설정된 모듈과 파라미터 범위에서 조합이 자동 생성된다
  - AC2: 각 Trial이 순차적으로 실행되며 메트릭 점수가 기록된다
  - AC3: 최적화 작업이 Celery를 통해 비동기로 실행된다
  - AC4: 평균 Trial 처리 시간이 NFR-P05 기준(3분/Trial)을 만족한다

#### FR-M3-006: Grid Search 탐색 전략 [P0]
- **설명:** 하이퍼파라미터 탐색 전략으로 Grid Search를 지원한다. AutoRAG의 Greedy 알고리즘과 결합하여 노드별 최적 모듈을 탐색한다
- **SRS 매핑:** M3-006
- **AC:**
  - AC1: Grid Search 방식으로 모든 지정된 조합을 탐색한다
  - AC2: AutoRAG의 Greedy 전략(노드별 최적 선택 후 다음 노드 진행)이 적용된다

#### FR-M3-007: 실시간 진행 모니터링 [P1]
- **설명:** 최적화 실행 중 각 Trial의 진행 상황을 실시간으로 모니터링할 수 있다
- **SRS 매핑:** M3-007
- **AC:**
  - AC1: 현재 실행 중인 Trial 번호와 전체 Trial 수가 표시된다
  - AC2: 완료된 Trial의 메트릭 점수가 실시간으로 차트에 반영된다

#### FR-M3-008: 최적 파라미터 조합 리포트 [P0]
- **설명:** 최적화 완료 후 최적 파이프라인 설정(best_config)과 성능 개선율(improvement_rate)을 리포트로 제공한다
- **SRS 매핑:** M3-008
- **AC:**
  - AC1: 최적 파이프라인의 노드별 모듈과 파라미터가 표시된다
  - AC2: 기준 대비 성능 개선율(%)이 표시된다
  - AC3: 최적 설정을 YAML 파일로 다운로드할 수 있다
  - AC4: 개선율이 NFR-P06 기준(5% 이상)을 달성하는지 표시된다

#### FR-M3-009: 시각화 대시보드 [P0]
- **설명:** Trial 비교 차트와 파라미터 영향도 시각화를 대시보드로 제공한다
- **SRS 매핑:** M3-009
- **AC:**
  - AC1: 전체 Trial의 메트릭 점수를 비교하는 차트가 표시된다
  - AC2: 각 파라미터가 성능에 미치는 영향도를 시각화한다
  - AC3: Plotly 또는 Altair 기반의 인터랙티브 차트가 제공된다

#### FR-M3-010: 약점 영역 M1 피드백 (IOptimizeToSynth) [P0]
- **설명:** 최적화 결과에서 도출된 약점 영역(weak_points)과 추가 생성 권장 테스트케이스 유형(suggested_testcases)을 M1에 피드백한다
- **SRS 매핑:** M3-010
- **AC:**
  - AC1: 최적화 결과에서 weak_points가 자동으로 추출된다
  - AC2: suggested_testcases 유형이 도출된다
  - AC3: OptimizationResult 스키마에 맞춰 API-003(POST /api/v1/transfer/feedback)을 통해 M1에 전달된다
  - AC4: (P1) 전달된 피드백이 M1의 추가 테스트케이스 생성(FR-M1-010)을 자동 트리거한다

### 통합 파이프라인

#### FR-PIP-001: M1→M2→M3 전체 파이프라인 자동 실행 [P0]
- **설명:** 합성데이터 생성(M1) → 테스트 실행(M2) → 최적화(M3) 전체 과정을 하나의 파이프라인으로 자동 실행한다
- **SRS 매핑:** PIP-001
- **AC:**
  - AC1: 메인 대시보드에서 "전체 파이프라인 실행" 버튼으로 시작할 수 있다
  - AC2: M1 완료 → M2 자동 시작 → M3 자동 시작 순서로 실행된다
  - AC3: 전체 파이프라인이 API-005(POST /api/v1/pipeline/trigger)로 트리거된다
  - AC4: 파이프라인 실행은 Celery Canvas(chain)를 통해 비동기로 실행된다

#### FR-PIP-002: 이벤트 기반 자동 트리거 [P0]
- **설명:** 각 모듈의 실행이 완료되면 다음 모듈을 이벤트 기반으로 자동 트리거한다
- **SRS 매핑:** PIP-002
- **AC:**
  - AC1: M1 완료 시 ISynthToTest 인터페이스를 통해 M2가 자동 트리거된다
  - AC2: M2 완료 시 ITestToOptimize 인터페이스를 통해 M3가 자동 트리거된다
  - AC3: 각 트리거 이벤트가 로그에 기록된다

#### FR-PIP-003: 파이프라인 상태 실시간 추적 [P0]
- **설명:** 파이프라인 실행 중 각 단계(M1/M2/M3)의 진행 상태를 실시간으로 추적하고 표시한다
- **SRS 매핑:** PIP-003
- **AC:**
  - AC1: API-004(GET /api/v1/pipeline/status)를 통해 현재 파이프라인 상태를 조회할 수 있다
  - AC2: 대시보드에 M1/M2/M3 각 단계의 상태(대기/실행중/완료/실패)가 표시된다
  - AC3: 각 단계의 진행률(%)이 프로그레스 바로 표시된다

#### FR-PIP-004: 실패 시 특정 단계부터 재실행 [P1]
- **설명:** 파이프라인 실행 중 특정 단계에서 실패한 경우, 처음부터 다시 실행하지 않고 실패한 단계부터 재실행할 수 있다
- **SRS 매핑:** PIP-004
- **AC:**
  - AC1: 실패한 단계가 명확하게 표시된다
  - AC2: 사용자가 실패 단계부터 재실행을 요청할 수 있다
  - AC3: 이전 단계의 산출물이 재사용된다

### 내부 API

#### FR-API-001: TestSuite 전달 API [P0]
- **설명:** M1에서 M2로 검증된 TestSuite를 전달하는 API
- **SRS 매핑:** API-001
- **엔드포인트:** POST /api/v1/transfer/testcases
- **AC:**
  - AC1: TestCase 스키마 배열을 포함하는 TestSuite를 Request Body로 수신한다
  - AC2: 수신된 데이터의 스키마 유효성을 검증한다
  - AC3: 유효한 데이터를 저장소에 저장하고 M2 작업을 트리거할 수 있는 응답을 반환한다

#### FR-API-002: EvaluationResult 전달 API [P0]
- **설명:** M2에서 M3로 평가 결과를 전달하는 API
- **SRS 매핑:** API-002
- **엔드포인트:** POST /api/v1/transfer/results
- **AC:**
  - AC1: EvaluationResult 스키마 배열을 Request Body로 수신한다
  - AC2: 수신된 데이터의 스키마 유효성을 검증한다
  - AC3: 유효한 데이터를 저장소에 저장하고 M3 작업을 트리거할 수 있는 응답을 반환한다

#### FR-API-003: OptimizationResult 피드백 API [P0]
- **설명:** M3에서 M1으로 최적화 결과를 피드백하는 API
- **SRS 매핑:** API-003
- **엔드포인트:** POST /api/v1/transfer/feedback
- **AC:**
  - AC1: OptimizationResult 스키마(weak_points, suggested_testcases 포함)를 Request Body로 수신한다
  - AC2: 수신된 데이터의 스키마 유효성을 검증한다
  - AC3: (P1) 유효한 피드백을 기반으로 M1의 추가 생성 작업을 자동 트리거한다

#### FR-API-004: 파이프라인 상태 조회 API [P0]
- **설명:** 전체 파이프라인의 현재 실행 상태를 조회하는 API
- **SRS 매핑:** API-004
- **엔드포인트:** GET /api/v1/pipeline/status
- **AC:**
  - AC1: 현재 실행 중인 파이프라인의 각 단계(M1/M2/M3) 상태를 반환한다
  - AC2: 각 단계의 진행률, 시작 시간, 예상 완료 시간을 포함한다

#### FR-API-005: 파이프라인 실행 트리거 API [P0]
- **설명:** 전체 파이프라인(M1→M2→M3)의 실행을 시작하는 API
- **SRS 매핑:** API-005
- **엔드포인트:** POST /api/v1/pipeline/trigger
- **AC:**
  - AC1: 파이프라인 실행 설정(M1 생성 조건, M2 메트릭 설정, M3 노드 설정)을 Request Body로 수신한다
  - AC2: Celery Canvas를 통해 M1→M2→M3 순차 작업을 생성한다
  - AC3: 파이프라인 실행 ID를 반환한다

---

## Non-Functional Requirements

### Performance

| ID | 항목 | 목표값 | 비고 |
|----|------|--------|------|
| NFR-P01 | 합성데이터 생성 속도 | 300ms/건 이하 | LLM API 호출 시간 제외, 시스템 처리 시간 기준 |
| NFR-P02 | 합성데이터 검증 정확도 | F1 >= 0.9 | 전문가 수동 검증 대비 자동 검증의 정확도 |
| NFR-P03 | 테스트 처리 속도 | 300ms/건 이하 | 개별 테스트케이스 평가 완료 시간 (LLM 호출 제외) |
| NFR-P04 | 테스트 정확도 | Loss <= 0.1 | 전문가 수동 평가 대비 오류율 |
| NFR-P05 | 최적화 처리 속도 | 3분/Trial 이하 | 단일 Trial의 평균 탐색 시간 |
| NFR-P06 | 최적화 개선도 | 5% 이상 | 최적화 전 대비 후의 메트릭 개선율 |

**추가 성능 요구사항:**
- API 응답 시간: 단순 조회 API는 500ms 이내 응답
- 대시보드 로딩: 페이지 초기 로딩 3초 이내
- 동시 사용자: 최소 5명의 동시 사용자 지원

### Security

| 항목 | 요구사항 |
|------|---------|
| API 키 관리 | LLM Provider API 키를 환경 변수 또는 시크릿 매니저에 저장. UI에서 마스킹 처리 |
| 데이터 보호 | 생성된 테스트 데이터와 평가 결과에 대한 접근 제어 |
| 통신 보안 | FastAPI-Streamlit 간 통신 시 CORS 설정. 프로덕션 환경에서 HTTPS 적용 |
| RED팀 테스트 격리 | RED팀 테스트가 실제 서비스 환경이 아닌 테스트 환경에서만 실행되도록 격리 |

### Scalability

| 항목 | 요구사항 |
|------|---------|
| Celery Worker 확장 | GPU/CPU 작업별 별도 큐로 Worker를 수평 확장 가능 |
| 대규모 TestSuite | 10,000건 이상의 테스트케이스를 배치 처리할 수 있어야 함 |
| 아티팩트 스토리지 | S3 호환 인터페이스를 사용하여 스토리지 백엔드 교체 가능 |
| 데이터 파티셔닝 | 프로젝트/실험 단위로 데이터를 분리 관리 |

### Integration

| 라이브러리 | 통합 요구사항 |
|----------|-------------|
| AutoRAG (v0.3.21) | Python 클래스 직접 호출. 버전 고정 + 래퍼 레이어로 격리. Parquet I/O 관리 |
| RAGAS (v0.4.3) | evaluate() 함수 직접 호출. 비동기 ascore() 활용. 자체 Dataset 형식 어댑터 구현 |
| Promptfoo (v0.120.x) | Node.js CLI 래퍼(subprocess). Docker에 Node.js 런타임 포함. 결과 JSON 파싱 어댑터 |
| PostgreSQL | SQLAlchemy + asyncpg. 메타데이터/설정/결과 요약 저장 |
| MinIO/S3 | boto3 (S3 호환 API). 아티팩트 저장. 스토리지 교체 용이한 설계 |
| Redis | Celery broker/backend. 작업 상태 관리 |

### UI/UX (Streamlit)

| 페이지 | 주요 기능 |
|--------|---------|
| 메인 대시보드 | 전체 파이프라인 상태, 실행 트리거 버튼, 주요 KPI 표시 |
| 합성데이터 생성 (M1) | 템플릿 선택, 시드 데이터 입력, 생성 실행, 검증 결과 테이블 |
| 테스트 실행/결과 (M2) | Agent 설정, 메트릭 선택, 실행 진행률, 결과 차트/테이블 |
| 최적화 관리 (M3) | 파이프라인 노드 설정, Trial 결과 비교 차트, 최적 설정 다운로드 |
| 설정 | API 키 입력, Provider 설정 |

**Streamlit 컴포넌트 활용:**
- `st.sidebar`: 페이지 네비게이션, 전역 설정
- `st.tabs`: 모듈별 화면 구분
- `st.progress` / `st.spinner`: 실행 진행률 표시
- `st.dataframe` / `st.data_editor`: 테스트케이스 및 결과 테이블
- `st.plotly_chart` / `st.altair_chart`: 메트릭 시각화, Trial 비교 차트
- `st.form`: 설정 입력 폼
- `st.download_button`: 결과 파일 다운로드 (YAML, JSON, CSV)

---

## 부록: 요구사항 추적 매트릭스

| PRD ID | SRS ID | 우선순위 | 설명 |
|--------|--------|---------|------|
| FR-M1-001 | M1-001 | P0 | Agent 유형별 템플릿 |
| FR-M1-002 | M1-002 | P0 | Testing/Training/Security 타입 |
| FR-M1-003 | M1-003 | P1 | 커스텀 템플릿 CRUD |
| FR-M1-004 | M1-004 | P0 | LLM 기반 합성 생성 |
| FR-M1-005 | M1-005 | P0 | 도메인 특성 반영 |
| FR-M1-006 | M1-006 | P0 | TestCase 스키마 준수 |
| FR-M1-007 | M1-007 | P0 | 배치 생성 |
| FR-M1-008 | M1-008 | P0 | 자동 품질 검증 |
| FR-M1-009 | M1-009 | P0 | M2 전달 (ISynthToTest) |
| FR-M1-010 | M1-010 | P1 | 피드백 루프 생성 |
| FR-M2-001 | M2-001 | P0 | TestSuite 자동 로딩 |
| FR-M2-002 | M2-002 | P0 | Agent 엔드포인트 설정 |
| FR-M2-003 | M2-003 | P0 | 메트릭 선택/구성 |
| FR-M2-004 | M2-004 | P1 | YAML 설정 |
| FR-M2-005 | M2-005 | P0 | RAG 검색 성능 평가 |
| FR-M2-006 | M2-006 | P0 | 생성 품질 평가 |
| FR-M2-007 | M2-007 | P0 | 보안 테스트 |
| FR-M2-008 | M2-008 | P0 | RED팀 테스트 |
| FR-M2-009 | M2-009 | P0 | 대시보드 |
| FR-M2-010 | M2-010 | P0 | M3 전달 (ITestToOptimize) |
| FR-M2-011 | M2-011 | P1 | 취약점 우선순위 |
| FR-M3-001 | M3-001 | P0 | 8개 노드 파이프라인 |
| FR-M3-002 | M3-002 | P0 | 최적화 대상 자동 식별 |
| FR-M3-003 | M3-003 | P0 | 평가 지표 선택 |
| FR-M3-004 | M3-004 | P1 | YAML 설정 |
| FR-M3-005 | M3-005 | P0 | 조합 자동 생성/실행 |
| FR-M3-006 | M3-006 | P0 | Grid Search |
| FR-M3-007 | M3-007 | P1 | 실시간 모니터링 |
| FR-M3-008 | M3-008 | P0 | 최적 파라미터 리포트 |
| FR-M3-009 | M3-009 | P0 | 시각화 대시보드 |
| FR-M3-010 | M3-010 | P0 | M1 피드백 (IOptimizeToSynth) |
| FR-PIP-001 | PIP-001 | P0 | 전체 파이프라인 자동 실행 |
| FR-PIP-002 | PIP-002 | P0 | 이벤트 기반 트리거 |
| FR-PIP-003 | PIP-003 | P0 | 상태 실시간 추적 |
| FR-PIP-004 | PIP-004 | P1 | 실패 시 재실행 |
| FR-API-001 | API-001 | P0 | TestSuite 전달 API |
| FR-API-002 | API-002 | P0 | EvaluationResult 전달 API |
| FR-API-003 | API-003 | P0 | OptimizationResult 피드백 API |
| FR-API-004 | API-004 | P0 | 파이프라인 상태 조회 API |
| FR-API-005 | API-005 | P0 | 파이프라인 실행 트리거 API |

---

*— 문서 끝 —*
