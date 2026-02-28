# Epic/Story 외부 리뷰 요청 패키지

## 리뷰 대상
- **문서**: `_bmad-output/planning-artifacts/epics.md` (1126줄)
- **내용**: 5 Epic, 36 Stories (P0: 29개, P1: 7개)

## 참조 문서 (정합성 검증용)
- **PRD**: `_bmad-output/planning-artifacts/prd.md` — FR 40개, NFR 6개 정의
- **아키텍처**: `_bmad-output/planning-artifacts/architecture.md` — 9 ADR, 디렉토리 구조, 스키마

## 검증 기준

### 1. FR 커버리지 완전성
- PRD의 FR 40개가 모두 하나 이상의 Story에 매핑되었는지
- 누락된 FR이 없는지
- "커버하는 요구사항" 참조가 정확한지

### 2. Story 독립성
- 각 Story가 독립적으로 구현/테스트 가능한 단위인지
- Story 간 순환 의존성이 없는지
- Epic 내 Story 순서가 의존성을 반영하는지

### 3. AC 측정 가능성
- 각 AC가 Given/When/Then 형식으로 작성되었는지
- AC가 자동화 테스트로 검증 가능한 수준인지
- 모호한 표현("적절한", "충분한" 등) 없이 구체적인지

### 4. 구현 순서 타당성
- Epic 간 의존성(Epic 1 → Epic 2,3,4 → Epic 5)이 합리적인지
- Epic 내 Story 순서가 점진적 구현을 지원하는지

### 5. 보류 사항 반영 검증
- PRD에서 보류된 5건이 해당 Story AC에 반영되었는지
- 아키텍처에서 보류된 4건이 해당 Story AC에 반영되었는지
- epics.md 하단 검증 테이블의 매핑이 정확한지

### 6. P0/P1 분류 적절성
- P0(MVP)에 핵심 기능이 모두 포함되었는지
- P1이 명확히 Post-MVP로 표시되었는지
- P0만으로 동작하는 최소 제품이 구성 가능한지

### 7. 아키텍처 정합성
- Story에서 참조하는 모듈/파일 경로가 architecture.md와 일치하는지
- 인터페이스(ISynthToTest, ITestToOptimize, IOptimizeToSynth) 사용이 일관적인지
- DB 테이블 구조가 architecture.md 스키마와 일치하는지

## 리뷰 결과 형식
Approved 또는 Changes Requested + 이슈 목록:
- 이슈 1: [Story ID] [설명]
- 이슈 2: [Story ID] [설명]

## 배경 정보
- 이 프로젝트는 AI Agent 신뢰성 평가 프레임워크로, M1(합성 데이터)→M2(테스트)→M3(최적화) 순환 파이프라인
- 기술 스택: FastAPI + Streamlit + Celery/Redis + PostgreSQL + S3
- 외부 라이브러리: AutoRAG v0.3.21, RAGAS v0.4.3, Promptfoo v0.120.x
