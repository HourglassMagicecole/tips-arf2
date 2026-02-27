# PRD Validation Report

**PRD:** prd.md
**검증일:** 2026-02-27
**검증자:** Quinn (QA Reviewer)
**Overall Status:** Warning

---

## Quick Results

| 검증 항목 | 결과 | 심각도 |
|----------|------|--------|
| Format Detection | Pass | - |
| Information Density | Pass | - |
| SRS Coverage | Warning | Medium |
| Measurability (AC) | Warning | Medium |
| Traceability | Pass | - |
| Implementation Leakage | Warning | Low |
| Domain Compliance | Pass | - |
| Project-Type Compliance | Pass | - |
| SMART Requirements | Warning | Medium |
| Holistic Quality | 4/5 | - |
| Completeness | 95% | Low |
| 리서치 정합성 | Pass | - |

---

## Critical Issues

없음. PRD 전체적으로 SRS 요구사항을 충실하게 반영하고 있으며, 구조와 내용 모두 양호하다. 즉시 수정하지 않으면 구현이 불가능한 수준의 결함은 발견되지 않았다.

---

## Warnings

1. **FR-M1-007 AC3 구현 누출**: "배치 작업은 Celery를 통해 비동기로 실행된다"는 구현 방법을 지정하고 있다. FR 수준에서는 "배치 작업이 비동기로 실행되어 UI 블로킹 없이 진행률을 확인할 수 있다" 정도가 적절하다.

2. **FR-M3-010 우선순위 혼란**: SRS에서 M3-010은 P0이고 PRD에서도 P0으로 분류했으나, AC4에서 "(P1) 자동 트리거"를 별도로 표기하고 있다. 하나의 FR 내에서 AC별로 우선순위가 나뉘는 것은 혼란을 초래한다. M1-010(P1)과의 관계도 명확히 정리가 필요하다.

3. **NFR-P01, NFR-P03 "LLM API 호출 시간 제외" 조건**: SRS 원문에는 "평균 생성 시간", "평균 완료 시간"이라고만 되어 있는데, PRD에서 "LLM API 호출 시간 제외"라는 조건이 추가되었다. 이 조건은 합리적이나 SRS에 근거가 없으므로, 이 해석이 맞는지 이해관계자와 확인이 필요하다.

4. **일부 AC의 측정 가능성 부족**: FR-M1-002 AC2 "용도에 맞게 차별화된다"는 주관적 표현이다. 구체적으로 어떤 차이가 있어야 하는지 명시되지 않았다.

5. **Completeness: 에러 처리/로깅 요구사항 부족**: 전체 시스템 차원의 에러 처리 정책, 로깅 정책, 모니터링 요구사항이 명시적으로 기술되지 않았다.

---

## Strengths

1. **체계적인 SRS 매핑**: 모든 FR이 SRS ID와 1:1로 매핑되어 있고, 부록에 추적 매트릭스가 완비되어 추적성이 우수하다.

2. **우선순위 분류 명확**: P0(MVP)/P1(Post-MVP) 구분이 SRS 원본과 일치하며, Product Scope에서 포함/제외 범위가 명확하다.

3. **리서치 보고서 반영도 높음**: 리서치 보고서에서 식별한 6개 주요 리스크가 Risk Mitigation Strategy에 모두 반영되었고, Implementation Considerations에도 7가지 기술적 주의사항이 잘 정리되어 있다.

4. **User Journey 구성 우수**: 4개 Journey가 각각 다른 페르소나(개발자, QA 엔지니어, ML 엔지니어, 팀 리드)로 구성되어 다양한 관점을 커버한다.

5. **Domain Requirements 충실**: LLM 비결정적 출력, 비용 관리, 데이터 형식 호환성 등 AI/ML 도메인 고유 과제를 별도 섹션으로 다루고 있다.

6. **API 명세 상세**: 내부 API 5개의 엔드포인트, 스키마, AC가 상세하게 기술되어 있다.

---

## 항목별 상세 분석

### 1. Format Detection

**결과: Pass**

- **Frontmatter**: YAML frontmatter가 올바르게 구성되어 있다. `stepsCompleted`, `inputDocuments`, `workflowType`, `classification` 필드가 모두 포함되어 있고, `projectType: web-application`, `domain: ai-ml`, `complexity: high`, `projectContext: greenfield` 분류가 적절하다.
- **마크다운 구조**: H1(문서 제목) → H2(섹션) → H3(하위 섹션) → H4(개별 FR) 계층이 일관되게 유지된다.
- **테이블**: 성공 기준, 기술 스택, 기능 요구사항, NFR, UI 등에 테이블이 적절히 활용되었으며, 마크다운 테이블 문법이 올바르다.
- **ID 체계**: FR-M1-001 ~ FR-API-005까지 체계적인 ID가 부여되어 있다.

### 2. Information Density

**결과: Pass**

- **반복 검증**: Executive Summary, Product Scope, Functional Requirements 간에 일부 내용이 반복되지만(예: M1-M2-M3 파이프라인 설명), 각 섹션의 목적에 맞는 수준의 상세도로 기술되어 있어 불필요한 반복이라 보기 어렵다.
- **섹션 밸런스**: M1(10개 FR), M2(11개 FR), M3(10개 FR), PIP(4개 FR), API(5개 FR)로 균형 잡힌 분량이다. 어떤 섹션도 지나치게 짧거나 길지 않다.
- **군더더기**: 전체적으로 간결한 문체를 유지하고 있으며, 불필요한 수식어나 반복 표현이 적다.
- **Innovation 섹션**: 3가지 혁신 포인트가 간결하게 서술되어 있고, 각각 1문단으로 핵심만 전달한다.

### 3. SRS Coverage

**결과: Warning (Medium)**

SRS 요구사항 전수 대조 결과:

**M1 (합성데이터 생성): 10/10 커버**

| SRS ID | PRD ID | 커버 여부 |
|--------|--------|----------|
| M1-001 | FR-M1-001 | O |
| M1-002 | FR-M1-002 | O |
| M1-003 | FR-M1-003 | O |
| M1-004 | FR-M1-004 | O |
| M1-005 | FR-M1-005 | O |
| M1-006 | FR-M1-006 | O |
| M1-007 | FR-M1-007 | O |
| M1-008 | FR-M1-008 | O |
| M1-009 | FR-M1-009 | O |
| M1-010 | FR-M1-010 | O |

**M2 (테스트 자동화): 11/11 커버**

| SRS ID | PRD ID | 커버 여부 |
|--------|--------|----------|
| M2-001 | FR-M2-001 | O |
| M2-002 | FR-M2-002 | O |
| M2-003 | FR-M2-003 | O |
| M2-004 | FR-M2-004 | O |
| M2-005 | FR-M2-005 | O |
| M2-006 | FR-M2-006 | O |
| M2-007 | FR-M2-007 | O |
| M2-008 | FR-M2-008 | O |
| M2-009 | FR-M2-009 | O |
| M2-010 | FR-M2-010 | O |
| M2-011 | FR-M2-011 | O |

**M3 (LLM/RAG 최적화): 10/10 커버**

| SRS ID | PRD ID | 커버 여부 |
|--------|--------|----------|
| M3-001 | FR-M3-001 | O |
| M3-002 | FR-M3-002 | O |
| M3-003 | FR-M3-003 | O |
| M3-004 | FR-M3-004 | O |
| M3-005 | FR-M3-005 | O |
| M3-006 | FR-M3-006 | O |
| M3-007 | FR-M3-007 | O |
| M3-008 | FR-M3-008 | O |
| M3-009 | FR-M3-009 | O |
| M3-010 | FR-M3-010 | O |

**PIP (통합 파이프라인): 4/4 커버**

| SRS ID | PRD ID | 커버 여부 |
|--------|--------|----------|
| PIP-001 | FR-PIP-001 | O |
| PIP-002 | FR-PIP-002 | O |
| PIP-003 | FR-PIP-003 | O |
| PIP-004 | FR-PIP-004 | O |

**API (인터페이스): 5/5 커버**

| SRS ID | PRD ID | 커버 여부 |
|--------|--------|----------|
| API-001 | FR-API-001 | O |
| API-002 | FR-API-002 | O |
| API-003 | FR-API-003 | O |
| API-004 | FR-API-004 | O |
| API-005 | FR-API-005 | O |

**NFR (비기능): 6/6 커버**

| SRS ID | PRD ID | 커버 여부 |
|--------|--------|----------|
| NFR-P01 | NFR-P01 | O |
| NFR-P02 | NFR-P02 | O |
| NFR-P03 | NFR-P03 | O |
| NFR-P04 | NFR-P04 | O |
| NFR-P05 | NFR-P05 | O |
| NFR-P06 | NFR-P06 | O |

**SRS에 있지만 PRD에 누락된 요구사항: 없음**
- 모든 SRS 요구사항(46개)이 PRD에 1:1로 매핑되어 있다.

**PRD에 있지만 SRS에 근거 없는 요구사항:**

| PRD 항목 | SRS 근거 | 합리성 판단 |
|---------|---------|-----------|
| "추가 성능 요구사항" (API 응답 500ms, 대시보드 3초, 동시 사용자 5명) | SRS에 없음 | 합리적. 웹 앱으로서 기본적으로 필요한 성능 기준이다 |
| Security 섹션 (API 키 관리, 통신 보안 등) | SRS에 명시적 보안 요구사항 없음 | 합리적. SRS가 보안 요구사항을 별도로 기술하지 않았으나, RED팀 테스트 기능 자체가 보안 도메인이므로 시스템 보안 기준은 필요하다 |
| Scalability 섹션 | SRS에 없음 | 합리적. 대규모 TestSuite 처리, Worker 확장 등은 시스템 설계에 필수적이다 |

**Warning 사유:**
- NFR-P01, NFR-P03에 "LLM API 호출 시간 제외"라는 조건이 PRD에서 추가되었으나 SRS 원문에는 해당 조건이 없다. 이 해석이 의도에 맞는지 확인이 필요하다. LLM API 호출 시간은 외부 서비스에 의존하므로 제외가 합리적이지만, SRS 작성자의 의도와 다를 수 있다.

### 4. Measurability (AC 측정 가능성)

**결과: Warning (Medium)**

**양호한 AC 사례:**
- FR-M1-001 AC1: "최소 3개 Agent 유형에 대한 기본 템플릿이 제공된다" — 숫자로 검증 가능
- FR-M2-005 AC1~AC5: 각 메트릭별 계산 주체와 반환 형식(0~1)이 명확
- FR-M1-008 AC3: "검증 정확도가 NFR-P02 기준(F1 >= 0.9)을 만족한다" — 정량적 기준 명시
- FR-PIP-003 AC1~AC3: API 엔드포인트, 상태 표시, 프로그레스 바 등 구체적

**문제 있는 AC:**

| FR ID | AC | 문제 | 개선 제안 |
|-------|-----|------|----------|
| FR-M1-002 | AC2 | "각 타입별로 생성되는 데이터의 구조와 내용이 용도에 맞게 차별화된다" — "용도에 맞게 차별화"가 모호하다 | "Testing 타입은 input/expected_output 쌍으로, Training 타입은 instruction/response 쌍으로, Security 타입은 attack_prompt/expected_defense 쌍으로 구성된다" 등 구체적 차이를 명시 |
| FR-M1-005 | AC2 | "도메인 조건이 생성되는 테스트케이스의 질문/응답 내용에 반영된다" — 반영되었는지 어떻게 검증할 것인지 불명확 | "생성된 테스트케이스의 90% 이상에서 지정된 도메인 키워드가 질문 또는 응답에 포함된다" 등 검증 기준 추가 |
| FR-M1-001 | AC2 | "각 템플릿에 해당 유형의 표준 질문 패턴, 기대 응답 구조, 평가 기준이 포함된다" — "표준 질문 패턴"이 무엇인지 정의 필요 | 각 요소의 최소 포함 항목 수를 명시 (예: "최소 5개의 질문 패턴") |
| FR-M3-001 | AC4 | "AutoRAG가 지원하는 전체 모듈(Query Expansion 4종, Retrieval 4종, Reranker 16종 등)이 선택 가능하다" — 리서치 보고서 기준 수치이나 AutoRAG 버전 업데이트로 변할 수 있음 | "AutoRAG v0.3.21 기준"으로 한정하거나 "해당 버전이 지원하는 모듈"로 표현 |

**모호한 표현 사용 여부:**
- "적절한", "좋은", "빠른" 같은 모호한 표현은 AC에서 발견되지 않았다. 이 점은 양호하다.
- 그러나 "차별화된다", "반영된다" 같은 표현은 검증 기준이 주관적이므로 보완이 필요하다.

### 5. Traceability (추적성)

**결과: Pass**

- 부록의 추적 매트릭스에 40개 PRD FR → SRS ID 매핑이 완전하다.
- 전수 대조 결과 매핑 오류는 발견되지 않았다.
- 각 FR 본문에도 `**SRS 매핑:** M1-001` 형식으로 개별 매핑이 기술되어 있어 이중 추적이 가능하다.
- 우선순위(P0/P1)도 SRS 원본과 일치한다.

**추가 의견:**
- 추적 매트릭스에 NFR-P01~P06은 포함되어 있지 않다. NFR은 별도 테이블로 기술되어 있으므로 큰 문제는 아니지만, 완전성을 위해 부록에 NFR도 포함하면 좋겠다.

### 6. Implementation Leakage (구현 세부 누출)

**결과: Warning (Low)**

**구현 누출이 발견된 항목:**

| FR ID | AC | 누출 내용 | 심각도 |
|-------|-----|---------|--------|
| FR-M1-007 | AC3 | "배치 작업은 **Celery**를 통해 비동기로 실행된다" | Medium — FR 수준에서 특정 기술(Celery)을 강제하고 있다 |
| FR-M1-009 | AC2 | "전달 시 **API-001(POST /api/v1/transfer/testcases)**을 통해 M2에 전달된다" | Low — 내부 API이므로 아키텍처 수준 명세로 볼 수 있으나, FR에 엔드포인트까지 명시한 것은 과도하다 |
| FR-M2-005 | AC1~AC4 | "RAGAS를 통해 계산된다", "sklearn 등 활용, 자체 구현" | Low — 외부 라이브러리 통합 요구사항이므로 예외 범위에 해당한다 |
| FR-M3-005 | AC3 | "최적화 작업이 **Celery**를 통해 비동기로 실행된다" | Medium — FR-M1-007과 동일한 문제 |
| FR-PIP-001 | AC4 | "파이프라인 실행은 **Celery Canvas(chain)**를 통해 비동기로 실행된다" | Medium — 특정 구현 패턴(Canvas chain)까지 지정 |
| FR-M3-009 | AC3 | "**Plotly 또는 Altair** 기반의 인터랙티브 차트" | Low — UI 라이브러리 선택은 아키텍처 수준 결정이다 |

**평가:**
- Celery 관련 누출이 3곳에서 발견된다. "비동기로 실행된다"로 충분하며, 구현 기술은 아키텍처 문서에서 다루는 것이 적절하다.
- 외부 라이브러리(AutoRAG, RAGAS, Promptfoo) 관련 구현 명시는 이 프로젝트의 핵심 특성(특정 라이브러리 통합)이므로 예외로 인정한다.
- API 엔드포인트 명시는 경계선 수준이다. 내부 API이고 SRS에서도 명시하고 있으므로 허용 범위이지만, 순수 FR 관점에서는 "M2로 전달된다"로 충분하다.

### 7. Domain Compliance

**결과: Pass**

**AI/ML 도메인 고유 특성 반영 여부:**

| 도메인 특성 | PRD 반영 위치 | 적절성 |
|-----------|-------------|--------|
| 비결정적 출력 | Domain-Specific Requirements > "비결정적 출력" 섹션 | O — 시드 설정, 실행 이력, 복수 실행 평균/분산 언급 |
| LLM API 비용 | Domain-Specific Requirements > "비용 관리" + Risk Mitigation #4 | O — 단계별 추적, 비용 상한, 로컬 LLM 옵션 언급 |
| 메트릭 표준화 | Domain-Specific Requirements > "평가 메트릭 표준화" | O — RAGAS 미지원 메트릭 별도 구현, 0~1 정규화, 커스텀 메트릭 확장 포인트 언급 |
| 데이터 형식 호환 | Domain-Specific Requirements > "데이터 형식 호환성" | O — Parquet/Dataset/YAML 형식 차이와 내부 스키마 필요성 기술 |
| LLM Provider 관리 | Domain-Specific Requirements > "LLM API 의존성" | O — API 키 관리, Provider별 설정 지원 |

**Domain-Specific Requirements 섹션 평가:**
- 5개 하위 항목(LLM API 의존성, 비결정적 출력, 평가 메트릭 표준화, 비용 관리, 데이터 형식 호환성)으로 AI/ML 도메인의 핵심 과제를 포괄적으로 다루고 있다.
- "비결정적 출력"의 통계적 유의성 판단에 대해 "바람직하다"로 기술한 점은 요구사항으로서 약한 표현이지만, 이 기능은 MVP 범위를 넘어서므로 수용 가능하다.

### 8. Project-Type Compliance

**결과: Pass**

**Web Application 기술 요구사항:**

| 항목 | PRD 반영 여부 | 비고 |
|------|-------------|------|
| 기술 스택 명시 | O | FastAPI + Streamlit + Celery + Redis + PostgreSQL + MinIO 상세 기술 |
| 배포 아키텍처 | O | Docker Compose, 별도 프로세스 실행 명시 |
| 통신 방식 | O | Streamlit → FastAPI HTTP 통신 |
| 인증/보안 | O (기본 수준) | API 키 관리, CORS, HTTPS 언급 |
| 동시 사용자 | O | 최소 5명 동시 지원 |

**UI/UX 요구사항:**

| 항목 | PRD 반영 여부 | 비고 |
|------|-------------|------|
| 페이지 구성 | O | 5개 페이지 상세 기술 |
| Streamlit 컴포넌트 | O | sidebar, tabs, progress, dataframe, plotly_chart 등 7개 컴포넌트 활용 명시 |
| 인터랙티브 차트 | O | Plotly/Altair 기반 |
| 다운로드 기능 | O | YAML, JSON, CSV 다운로드 |
| 반응형 디자인 | X | Streamlit은 기본적으로 반응형이므로 별도 언급 불필요 |

**평가:**
- Streamlit 특성상 세밀한 UI/UX 제어는 한계가 있으나, 컴포넌트 활용 계획이 구체적이다.
- 접근성(a11y) 요구사항이 없으나, Streamlit 기반이므로 별도 명시 필요성이 낮다.

### 9. SMART Requirements

**결과: Warning (Medium)**

각 FR을 SMART 기준으로 검증한다:

**S (Specific):**
- 대부분의 FR이 구체적이다. 특히 M2의 메트릭별 평가 요구사항(FR-M2-005~008)은 세부 카테고리까지 명시하여 매우 구체적이다.
- 단, FR-M1-005 "도메인 특성 반영 조건 부여"는 "도메인 특성"이 무엇인지 구체적이지 않다. AC에서 "도메인 카테고리 선택 또는 텍스트 입력"으로 보완하고 있으나 여전히 추상적이다.

**M (Measurable):**
- NFR 6개는 모두 정량적 목표값이 명시되어 있다.
- FR의 AC는 대부분 검증 가능하나, 항목 4에서 지적한 일부 AC("차별화된다", "반영된다")는 측정 기준이 모호하다.

**A (Achievable):**
- 리서치 보고서에서 기술적 실현 가능성이 "높음"으로 평가되었으며, PRD의 요구사항이 리서치 결과를 넘어서는 비현실적 기능은 없다.
- NFR-P06 "최적화 개선도 5% 이상"은 파이프라인 상태에 따라 달성이 불확실할 수 있으나, 목표값으로는 합리적이다.

**R (Relevant):**
- 모든 FR이 프로젝트 비전("AI Agent 신뢰성 평가/최적화")과 직접 관련된다.
- Growth Features(Post-MVP)도 핵심 가치의 확장이므로 관련성이 높다.

**T (Time-bound):**
- PRD 자체에 구체적 일정(Phase별 마일스톤, 데드라인)이 명시되어 있지 않다. Phased Development(Phase 1~5)가 정의되어 있으나 각 Phase의 예상 기간이 없다.
- 이 부분은 별도 프로젝트 계획서나 Epic/Story 분해 시 보완 가능하므로 PRD 수준에서는 수용 가능하다.

### 10. Holistic Quality

**결과: 4/5**

**일관성:**
- 용어 사용이 일관적이다. "TestSuite", "TestCase", "EvaluationResult", "OptimizationResult" 등 핵심 용어가 문서 전체에서 동일하게 사용된다.
- 인터페이스명(ISynthToTest, ITestToOptimize, IOptimizeToSynth)도 일관된 네이밍 규칙을 따른다.
- FR ID 체계(FR-M1-001, FR-M2-001 등)가 체계적이다.

**논리적 흐름:**
- Executive Summary → Success Criteria → Product Scope → User Journeys → Domain → Architecture → Scoping → FR → NFR → 부록 순서가 논리적이다.
- 상위 개념에서 하위 개념으로 자연스럽게 전개된다.

**모순 검증:**
- FR-M3-010(P0)에서 "약점 영역 M1 피드백"을 P0으로 분류하면서, FR-M1-010(P1)에서 "피드백 기반 추가 생성"을 P1로 분류한 것은 논리적으로 약간 어색하다. M3가 피드백을 보내는 것(P0)은 가능하지만, M1이 받아서 처리하는 것(P1)은 Post-MVP라면, MVP에서 피드백을 보내는 것은 의미가 제한적이다. 다만 FR-M3-010 AC4에서 "(P1) 자동 트리거"로 이를 조정하고 있으므로, MVP에서는 피드백 데이터 생성/전달까지만 수행하고 자동 처리는 Post-MVP로 분리하는 것으로 해석할 수 있다.
- Product Scope의 "제외 범위"와 Post-MVP Features의 내용이 일치한다.

**가독성:**
- 전체적으로 가독성이 높다. 테이블을 적극 활용하여 정보를 구조화하고 있다.
- AC가 번호(AC1, AC2, ...)로 명확히 구분된다.

**감점 요인 (-1점):**
- 일부 AC의 측정 가능성 부족 (항목 4 참조)
- Implementation Leakage (항목 6 참조)
- Phase별 일정 부재 (항목 9 Time-bound 참조)

### 11. Completeness

**결과: 95%**

**필수 섹션 존재 여부:**

| 필수 섹션 | 존재 | 내용 충실도 |
|----------|------|-----------|
| Executive Summary | O | 비전, 문제, 대상 사용자, 특장점, 분류 모두 포함. 충실 |
| Success Criteria | O | User/Business/Technical/Measurable Outcomes 4개 하위 섹션. 충실 |
| Product Scope | O | MVP/Growth/Vision 3단계. 포함/제외 명확. 충실 |
| User Journeys | O | 4개 Journey, 각각 페르소나 + 단계별 기술. 충실 |
| Domain Requirements | O | 5개 하위 항목. 충실 |
| Technical Architecture | O | 기술 스택, 배포 아키텍처, 라이브러리 통합 상세. 충실 |
| Scoping | O | Phased Development, MVP Feature Set, Risk Mitigation. 충실 |
| Functional Requirements | O | 40개 FR, 각각 AC 포함. 충실 |
| Non-Functional Requirements | O | Performance 6개 + Security + Scalability + Integration + UI/UX. 충실 |

**부족한 영역 (-5%):**
1. **에러 처리 정책**: 시스템 전체의 에러 처리 전략(재시도 정책, 에러 코드 체계, 사용자 에러 메시지 가이드라인)이 명시되지 않았다. FR-M1-004 AC4에서 에러 메시지 표시를 언급하지만, 이는 하나의 FR에만 해당하며 전체 정책이 아니다.
2. **로깅/모니터링 요구사항**: 시스템 로그, 감사 로그(audit log), 모니터링 대시보드 등에 대한 요구사항이 없다. 비록 Celery 작업 모니터링이 간접적으로 언급되지만, NFR 수준의 명시적 요구사항이 필요하다.
3. **데이터 보존/삭제 정책**: 생성된 데이터, 테스트 결과, 최적화 이력의 보존 기간과 삭제 정책이 정의되지 않았다.

### 12. 리서치 정합성

**결과: Pass**

**리서치 보고서 핵심 발견사항 반영 여부:**

| 리서치 발견사항 | PRD 반영 위치 | 반영 수준 |
|--------------|-------------|----------|
| AutoRAG 8개 노드 지원 | FR-M3-001 AC4 | 충분 — 모듈 수까지 구체적으로 기술 |
| RAGAS NDCG/F1 미지원 | FR-M2-005 AC3, AC4 + Domain Req "평가 메트릭 표준화" | 충분 — "자체 구현" 명시 |
| Promptfoo Node.js 의존성 | Implementation Considerations #2 + Risk #3 | 충분 — Docker multi-stage build, CLI 래퍼 언급 |
| 데이터 형식 호환성 문제 | Domain Req "데이터 형식 호환성" + Implementation Considerations #1 + Risk #2 | 충분 — 내부 스키마 + 어댑터 설계 필요성 강조 |
| LLM API 비용 누적 | Domain Req "비용 관리" + Implementation Considerations #6 + Risk #4 | 충분 — 미들웨어, 비용 상한, 로컬 LLM 옵션 |
| AutoRAG 버전 불안정성 | Implementation Considerations #3 + Risk #5 | 충분 — v0.3.21 고정, 래퍼 레이어 |
| MinIO 유지보수 모드 | Implementation Considerations #5 + Risk #6 | 충분 — S3 호환 인터페이스만 사용 |
| Celery Canvas 권장 | FR-PIP-001 AC4 + Implementation Considerations #7 | 충분 — 비동기 처리 필수성, Canvas chain 언급 |
| 파이프라인 오케스트레이션 복잡도 | Risk #1 | 충분 — 최고 순위 리스크로 다루고 점진적 접근 명시 |

**리서치 리스크 → Risk Mitigation Strategy 매핑:**

| 리서치 리스크 (순위) | PRD Risk # | 일치 여부 |
|-------------------|-----------|----------|
| 1. 순환 오케스트레이션 복잡도 | Risk #1 | O — 영향도, 발생 가능성, 완화 방안 모두 일치 |
| 2. 데이터 형식 변환 부담 | Risk #2 | O |
| 3. Promptfoo Node.js 의존성 | Risk #3 | O |
| 4. LLM API 비용 | Risk #4 | O |
| 5. AutoRAG API 불안정성 | Risk #5 | O |
| 6. MinIO 유지보수 모드 | Risk #6 | O |

리서치 보고서의 6개 주요 리스크가 PRD Risk Mitigation Strategy에 동일 순위와 내용으로 모두 반영되어 있다. 완화 방안도 리서치 보고서의 권고사항과 일치한다.

---

## Recommendation

**Changes Requested**

PRD의 전체적인 품질은 높다. SRS 커버리지 100%, 리서치 정합성 우수, 구조와 가독성 양호하다. 그러나 아래 사항들을 수정한 후 승인하는 것을 권장한다:

**필수 수정 (Blocking):**
없음. 현재 상태로도 아키텍처 설계와 Epic/Story 분해를 진행할 수 있다.

**권장 수정 (Non-blocking, 수정하면 품질 향상):**

1. FR-M1-007 AC3, FR-M3-005 AC3, FR-PIP-001 AC4에서 Celery 언급을 제거하고 "비동기로 실행된다"로 수정
2. FR-M1-002 AC2의 "차별화된다"를 구체적 차이점으로 교체
3. FR-M1-005 AC2의 "반영된다"에 검증 가능한 기준 추가
4. NFR-P01, NFR-P03의 "LLM API 호출 시간 제외" 조건에 대해 이해관계자 확인
5. FR-M3-010의 AC별 우선순위 분리를 정리 (전체 FR을 P0으로 하되, AC4를 별도 FR로 분리하거나 명확한 주석 추가)

---

## Top 3 Improvements

1. **Implementation Leakage 제거**: FR-M1-007, FR-M3-005, FR-PIP-001의 AC에서 "Celery"를 명시적으로 제거하여, FR이 "무엇(What)"에 집중하고 "어떻게(How)"는 아키텍처 문서에 위임한다. 이렇게 하면 향후 기술 변경(예: Celery → Dramatiq) 시 PRD 수정이 불필요하다.

2. **AC 측정 가능성 강화**: FR-M1-002 AC2("차별화된다"), FR-M1-005 AC2("반영된다") 등 모호한 AC를 자동화 테스트로 검증 가능한 수준으로 구체화한다. 예를 들어 "Testing 타입의 테스트케이스에는 expected_output이 반드시 포함되고, Security 타입에는 attack_vector 필드가 포함된다"와 같이 스키마 수준 차이를 명시한다.

3. **시스템 운영 요구사항 보충**: 에러 처리 정책(재시도 횟수, 에러 코드 체계), 로깅/모니터링 요구사항(로그 레벨, 보존 기간), 데이터 보존/삭제 정책을 NFR 섹션에 추가한다. 이는 구현 단계에서 일관된 에러 처리와 운영 편의성을 보장하기 위해 필요하다.

---

*— 보고서 끝 —*
