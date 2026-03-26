# Agent Reliability Framework (ARF)

AI Agent의 신뢰성을 체계적으로 평가하고 최적화하기 위한 통합 웹 애플리케이션.

## 핵심 기능

3개 모듈 순환 파이프라인으로 구성됩니다.

| 모듈 | 기능 | 핵심 도구 |
|------|------|----------|
| **M1** 합성데이터 생성 | 시드 데이터 기반 QA 테스트케이스 생성 + 벤치마크 | AutoRAG |
| **M2** 테스트 자동화 | 전문가/자동 평가(6개 메트릭) + RED팀 보안 테스트 | RAGAS, Promptfoo |
| **M3** LLM/RAG 최적화 | 8개 RAG 파이프라인 노드의 모듈/하이퍼파라미터 자동 탐색 | AutoRAG |

각 모듈 페이지에 **성능 평가 탭**이 내장되어 있어, 반복 측정 + 통계 + Excel 리포트를 모듈별로 독립 수행할 수 있습니다.

## 기술 스택

### Backend
- **API**: FastAPI (Python 3.10+)
- **비동기 작업**: Celery + Redis (4개 큐)
- **DB**: PostgreSQL + SQLAlchemy 2.0 (async)
- **스토리지**: MinIO/S3 (boto3 호환 API)

### Frontend
- **Web**: Next.js 16 + React 19 + TypeScript
- **상태관리**: Zustand + TanStack React Query
- **차트**: recharts
- **UI**: Tailwind CSS

### 외부 라이브러리
- AutoRAG v0.3.21 (QA 생성 + RAG 최적화)
- RAGAS v0.4.3 (평가 메트릭)
- Promptfoo v0.120.x (RED팀 보안 테스트)

## 프로젝트 구조

```
tips-arf2/
├── app/                  # API 계층 (FastAPI 라우터, 미들웨어)
├── core/                 # 핵심 공유 계층 (스키마, 어댑터, 모델, 작업)
│   ├── adapters/         # 외부 라이브러리 어댑터 (AutoRAG, RAGAS, Promptfoo, S3)
│   ├── models/           # SQLAlchemy ORM 모델
│   ├── schemas/          # Pydantic v2 내부 스키마
│   └── tasks/            # Celery 작업 정의
├── modules/              # 비즈니스 로직 (M1, M2, M3 Service)
├── web/                  # Next.js 프론트엔드
│   ├── app/              # 페이지 (데이터 생성, 테스트 평가, 최적화, 실험 관리)
│   ├── components/       # React 컴포넌트
│   └── lib/              # API 클라이언트, Zustand store, 유틸
├── frontend/             # Streamlit 프론트엔드 (레거시)
├── tests/                # 테스트 (unit, integration, acceptance)
├── alembic/              # DB 마이그레이션
└── docker-compose.yml    # 컨테이너 오케스트레이션
```

## 실행 방법

### Docker (권장)

```bash
docker compose up -d
```

서비스 구성:
- API: http://localhost:8000
- PostgreSQL: localhost:5432
- Redis: localhost:6379
- MinIO: http://localhost:9000 (Console: http://localhost:9001)
- test-agent: http://localhost:8100

### 프론트엔드 (로컬 개발)

```bash
cd web
npm install
npm run dev
```

http://localhost:3000 에서 접근 가능.

### DB 마이그레이션

```bash
alembic upgrade head
```

## 아키텍처 원칙

- **모듈러 모놀리스**: `app` -> `modules` -> `core` 단방향 의존성
- **어댑터 패턴**: 모든 외부 라이브러리를 `core/adapters/`에서 격리
- **Celery Canvas**: chain으로 M1->M2->M3 파이프라인 오케스트레이션

## 성능 평가 지표

| 모듈 | 평가 항목 | 목표치 |
|------|----------|--------|
| M1 | 합성데이터 생성 소요 시간 | < 300ms/건 |
| M1 | 합성데이터 검증 정확도 | F1 >= 0.9 |
| M2 | 테스트프레임워크 처리 속도 | < 300ms/건 |
| M2 | 테스트프레임워크 정확도 | Loss <= 0.1 |
| M3 | LLM/RAG 최적화 처리 속도 | < 3min |
| M3 | LLM/RAG 최적화 개선도 | >= 5% |

## 라이선스

Private - All rights reserved.
