---
stepsCompleted: [1, 2, 3, 4]
inputDocuments: []
session_topic: 'M1 시스템 프롬프트 → test-agent 자동 동기화 + M2 상태 표시'
session_goals: '구체적 구현 방안 (파일 변경 목록 + 데이터 흐름)까지 도출'
selected_approach: 'ai-recommended'
techniques_used: ['First Principles Thinking', 'Morphological Analysis', 'Constraint Mapping']
ideas_generated: [9]
context_file: ''
session_active: false
workflow_completed: true
---

# Brainstorming Session Results

**Facilitator:** 병희
**Date:** 2026-03-05

## Session Overview

**Topic:** M1 시스템 프롬프트 → test-agent 자동 동기화 + M2 상태 표시
**Goals:** 구체적 구현 방안 (파일 변경 목록 + 데이터 흐름)까지 도출

### Context Guidance

- M1 데이터 생성 시 사용자가 입력한 도메인/Agent유형/설명 정보가 test-agent에 자동 반영되어야 함
- M2 Agent 상태 패널에서 현재 적용된 시스템 프롬프트를 확인할 수 있어야 함
- 기존 아키텍처 규칙 (어댑터 패턴, 단방향 의존성, fatal_implications) 준수 필수

## Technique Selection

**Approach:** AI-Recommended Techniques

**Recommended Techniques:**

- **First Principles Thinking:** 시스템 프롬프트 데이터 흐름의 근본 원리 파악
- **Morphological Analysis:** 저장/전달/표시 방식의 조합 체계적 탐색
- **Constraint Mapping:** 아키텍처 제약으로 실현 가능한 옵션 필터링

## Technique Execution Results

### Phase 1: First Principles Thinking

**핵심 원리 5개 도출:**

- **[FP #1]** 도메인+역할 → 자동 시스템 프롬프트: 사용자가 별도 프롬프트를 작성할 필요 없이 M1 입력값에서 자연스럽게 파생
- **[FP #2]** TestSuite 단위 시스템 프롬프트 바인딩: 시스템 프롬프트는 TestSuite에 종속된 데이터. DB에 함께 저장
- **[FP #3]** M1 입력값 기반 자동 조합: M1 UI 변경 없이 기존 입력값(Agent유형, 도메인카테고리, 도메인설명, 언어)만으로 완성
- **[FP #4]** 시드 데이터는 RAG 지식으로, 시스템 프롬프트는 행동 지시로 역할 분리. 파일명 대신 도메인 설명으로 충분
- **[FP #5]** 최종 조합 공식 확정: "당신은 {도메인카테고리} 분야의 {Agent유형} AI 어시스턴트입니다. {도메인설명}. 주어진 문서를 기반으로 정확하게 답변하세요. {언어}로 응답합니다."

### Phase 2: Morphological Analysis

**조합 매트릭스 탐색 → 전 단계 옵션 A 확정:**

- **[MA #3]** 생성: M1 서비스에서 조합 / 저장: TestSuiteRecord DB 컬럼 / 전달: M2 프론트엔드가 DB에서 읽기 / 적용: test-agent /configure 호출
- **[MA #4]** 전체 데이터 흐름도: M1 입력 → M1 Service 조합 → DB 저장 → M2 페이지 로드 → /configure 적용 → /status 표시
- **[MA #5]** TestSuite 선택 즉시 Agent 설정 적용 (테스트 실행 시점이 아님)

### Phase 3: Constraint Mapping

**fatal_implications 대조 — 전부 PASS:**

- **[CM #1]** test-agent /configure는 fatal_implications #9 해당 없음 (DB/S3가 아닌 독립 HTTP 서비스). 프론트엔드 직접 호출 허용. /status와 동일한 판단 근거.

## Idea Organization and Prioritization

### 테마 1: 시스템 프롬프트 생성 로직
- FP #1, #3, #4, #5 — M1 입력값으로 자동 조합, 시드 데이터는 RAG로 분리

### 테마 2: 데이터 흐름 설계
- FP #2, MA #3, #4, #5 — TestSuite DB 저장, 선택 즉시 Agent 적용

### 테마 3: 아키텍처 제약 검증
- CM #1 — 전부 PASS, 추가 API 불필요

## Action Plan — 구현 방안

### 시스템 프롬프트 조합 공식

```
"당신은 {도메인카테고리} 분야의 {Agent유형} AI 어시스턴트입니다. {도메인설명}. 주어진 문서를 기반으로 정확하게 답변하세요. {언어}로 응답합니다."
```

### 변경 파일 목록

| # | 파일 | 변경 내용 |
|---|------|----------|
| 1 | `core/models/test_suite.py` | `system_prompt` 컬럼 추가 (nullable, Text) |
| 2 | `alembic/versions/xxx_add_system_prompt.py` | DB 마이그레이션 |
| 3 | `core/schemas/test_case.py` | `TestSuite` 스키마에 `system_prompt` 필드 추가 |
| 4 | `modules/m1/service.py` | QA 생성 완료 시 시스템 프롬프트 조합 로직 |
| 5 | `modules/m1/schemas.py` | `GenerationResult`에 `system_prompt` 필드 추가 |
| 6 | M1→M2 전달 경로 | TestSuiteRecord 생성 시 system_prompt 저장 |
| 7 | `frontend/pages/3_test_evaluation.py` | TestSuite 선택 시 /configure 호출 + 상태 패널 표시 |
| 8 | 테스트 파일들 | 각 변경에 대한 단위/인수 테스트 |

### 데이터 흐름

```
M1 페이지 입력 (도메인/Agent유형/설명/언어)
    ↓
M1 Service — 시스템 프롬프트 자동 조합
    ↓
TestSuiteRecord DB — system_prompt 컬럼에 저장
    ↓
M2 페이지 — TestSuite 선택 시 DB에서 로드
    ↓
test-agent /configure — 프론트엔드에서 직접 호출
    ↓
Agent 상태 패널 — /status에서 system_prompt 표시 (기존 구현)
```

### 제약 검증 결과

| 제약 | 판정 |
|------|------|
| #1 외부 라이브러리 import | PASS |
| #2 모듈 간 import | PASS |
| #3 내부 스키마 | PASS |
| #4 Celery 데이터 | PASS |
| #9 Streamlit DB/S3 | PASS (test-agent는 해당 없음) |
| DB 마이그레이션 | 필요 — TestSuiteRecord에 컬럼 추가 |

## Session Summary

- 아이디어 9개 생성, 테마 3개로 정리
- 구현 방향 모든 결정 완료 — 추가 탐색 불필요
- 아키텍처 제약 전부 PASS
- 변경 파일 8개 식별, 데이터 흐름 확정
