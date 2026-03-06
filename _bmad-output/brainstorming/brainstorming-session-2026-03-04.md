---
stepsCompleted: [1, 2, 3, 4]
inputDocuments: [_bmad-output/prd.md]
session_topic: 'M2 평가용 RAG 기반 범용 테스트 대상 Agent 설계'
session_goals: '아키텍처, API 인터페이스, 지식베이스, Docker 배포 구체화 → quick spec으로 연결'
selected_approach: 'ai-recommended'
techniques_used: ['First Principles Thinking', 'Morphological Analysis', 'Constraint Mapping']
ideas_generated: [17]
context_file: ''
session_active: false
workflow_completed: true
---

# Brainstorming Session Results

**Facilitator:** 병희
**Date:** 2026-03-04

## Session Overview

**Topic:** M2 평가용 RAG 기반 범용 테스트 대상 Agent 설계
**Goals:** Docker 컨테이너로 띄울 수 있는 FastAPI 기반 RAG Agent. M2의 RAGAS 메트릭 6개 + Promptfoo RED팀 6개 카테고리를 의미있게 테스트 가능해야 함.

### Session Setup

- RAG 파이프라인 포함 (문서 검색 + LLM 생성)
- OpenAI 백엔드
- M2 RAGAS 호환: retrieved_contexts 반환 필수
- Promptfoo RED팀 호환: HTTP 엔드포인트
- Docker Compose 통합
- 합성 데이터 테스트 적합

## Technique Selection

**Approach:** AI-Recommended Techniques
**Analysis Context:** 기술 시스템 설계, 실용적/목표 지향적

**Recommended Techniques:**

- **First Principles Thinking:** M2가 Agent에 진짜 요구하는 최소 조건 정의
- **Morphological Analysis:** 핵심 파라미터별 선택지 나열 + 조합 탐색
- **Constraint Mapping:** 제약조건 가시화 + 최종 설계안 필터링

## Technique Execution Results

### Phase 1: First Principles Thinking

**핵심 발견:**

1. **Agent 지식베이스 = M1 시드 데이터** — 합성 데이터를 만든 원본 문서와 Agent가 검색하는 문서가 같아야 평가가 "Agent의 실력"을 측정함. 다른 문서를 쓰면 지식베이스 불일치인지 Agent 품질 문제인지 구분 불가.

2. **동적 설정 API 필수** — 사용자가 M1에서 Agent 유형(코딩교육, 안전교육 등)을 선택하면, 시스템 프롬프트 + 지식베이스 + 모델이 자동으로 Agent에 전달되어야 함. 사용자 추가 작업 없이.

3. **매 테스트 사이클 완전 초기화** — /configure 호출 시 기존 지식베이스, 시스템 프롬프트, 대화 히스토리 전부 리셋. 이전 테스트 데이터가 다음 테스트에 오염되면 안 됨 (특히 RED팀 테스트).

4. **사용자는 Agent 존재를 의식하지 않음** — 파이프라인이 M1 완료 → Agent 설정 → M2 테스트를 자동 오케스트레이션. "Agent 설정"이라는 별도 단계가 사용자에게 노출되지 않아야 함.

### Phase 2: Morphological Analysis

**파라미터 매트릭스 + 선택 결과:**

| 파라미터 | 선택 | 근거 |
|---------|------|------|
| 벡터 DB | ChromaDB (임베디드) | 별도 컨테이너 불필요, 경량 |
| 임베딩 | OpenAI text-embedding-3-small | 저비용, 충분한 품질 |
| LLM | gpt-4o-mini (기본, 설정 변경 가능) | 저비용, /configure에서 모델 변경 가능 |
| 문서 처리 | LangChain 로더+스플리터 | 다양한 문서 포맷 지원 |
| API 형식 | 커스텀 (answer + retrieved_contexts) | RAGAS 메트릭 계산에 contexts 필수 |
| 컨테이너 | 기존 docker-compose에 서비스 추가 | ChromaDB 임베디드라 단독 컨테이너로 충분 |

### Phase 3: Constraint Mapping

**제약조건 검증 결과:**

| 제약조건 | 해결 방식 | 상태 |
|---------|----------|------|
| RAGAS에 contexts 필요 | /chat 응답에 retrieved_contexts 포함 | OK |
| Promptfoo 호환 | 같은 /chat 엔드포인트, 커스텀 provider 설정 | OK |
| 시드 데이터 일치 | M1 시드 → S3 → Agent가 S3에서 직접 로드 | OK |
| 시스템 프롬프트 동적 | /configure에서 설정 | OK |
| 매 테스트 초기화 | /configure 호출 시 전체 리셋 | OK |
| Docker 통합 | 기존 docker-compose에 서비스 추가, 같은 네트워크 | OK |
| S3 접근 | 같은 Docker 네트워크에서 MinIO 직접 접근 | OK |
| 비용 | gpt-4o-mini + embedding-3-small, 테스트 100건 ~$0.1 | OK |

## Idea Organization and Prioritization

### Theme 1: 데이터 일관성 원칙
- Agent 지식베이스 = M1 시드 데이터
- S3 경로 전달 방식 (Agent가 MinIO에서 직접 로드)
- 시스템 프롬프트도 M1의 Agent 유형에서 자동 전달
- 매 테스트 사이클마다 완전 초기화

### Theme 2: API 인터페이스 설계
- `POST /configure` — 초기화 + 시스템 프롬프트 + S3 문서 경로 → 임베딩
- `POST /chat` — query → answer + retrieved_contexts (RAGAS/Promptfoo 공용)
- `GET /health` — 헬스체크 (M2 연결 테스트용)

### Theme 3: 기술 스택
- ChromaDB 임베디드, OpenAI embedding-3-small, gpt-4o-mini, LangChain, FastAPI

### Theme 4: 인프라 / 배포
- docker-compose.yml에 test-agent 서비스 추가
- 같은 Docker 네트워크 → MinIO 직접 접근

### Theme 5: 사용자 경험
- 파이프라인 자동 오케스트레이션 (M1 → Agent 설정 → M2)
- 사용자 추가 수동 작업 없음

## Action Plan

**구현 범위:**

1. `test-agent/` 디렉토리에 FastAPI 앱 (3개 엔드포인트: /configure, /chat, /health)
2. `Dockerfile` + `docker-compose.yml` 서비스 추가
3. tips-arf2 파이프라인에서 Agent /configure 호출 연동

**다음 단계:** quick spec 생성 → 구현

## Session Summary and Insights

**핵심 성과:**
- "M2가 Agent에 진짜 필요한 것"을 First Principles로 분해하여 과잉 설계 방지
- 3개 엔드포인트만으로 RAGAS + Promptfoo 모두 호환하는 단순한 설계 도출
- 사용자 경험 중심 설계: Agent 존재를 의식하지 않는 자동화 흐름
- 모든 제약조건(RAGAS contexts, Promptfoo provider, Docker, S3, 비용)을 검증 완료

**핵심 통찰:**
- 지식베이스와 시드 데이터의 일치가 평가 신뢰성의 핵심 전제조건
- /configure의 "완전 초기화" 역할이 테스트 격리의 핵심
- RAGAS용과 Promptfoo용 API를 분리할 필요 없음 (하나의 /chat으로 충분)
