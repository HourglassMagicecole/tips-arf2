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
├── docker-compose.yml         # 컨테이너 오케스트레이션 (로컬 개발용)
├── docker-compose.prod.yml    # 컨테이너 오케스트레이션 (클라우드 VM 배포용)
└── .env.prod.example          # 배포용 환경변수 템플릿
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

## 클라우드 VM 배포

로컬 개발용 `docker-compose.yml`은 소스 볼륨 마운트, `--reload`, 전체 포트 공개, 평문 기본 비밀번호를 사용하므로 **VM에 그대로 올리면 안 됩니다.** 배포에는 `docker-compose.prod.yml`을 사용합니다.

| 항목 | `docker-compose.yml` (개발) | `docker-compose.prod.yml` (배포) |
|------|------|------|
| 소스 코드 | `.:/app` 볼륨 마운트 | 이미지에 구워진 코드만 사용 |
| API 실행 | `uvicorn --reload` | `--reload` 없음 |
| 외부 공개 포트 | 8000, 5432, 6379, 9000, 9001, 8100, 3000 전부 | **3000(web) 하나만** |
| API / MinIO 콘솔 | 전체 공개 | `127.0.0.1` 바인딩 (SSH 터널 전용) |
| DB / Redis / test-agent | 전체 공개 | 노출 없음 (컨테이너 네트워크 내부만) |
| 자격증명 | compose 파일에 평문 | `.env.prod`로 분리, 미설정 시 기동 거부 |
| Redis 인증 | 없음 | `--requirepass` |
| 재시작 / 로그 | 없음 | `unless-stopped` + 로그 로테이션 |

### 배포 절차

```bash
# 1. 환경변수 준비
cp .env.prod.example .env.prod
chmod 600 .env.prod
# 편집기로 .env.prod 를 열어 비밀번호와 API 키를 채웁니다.
# 비밀번호 생성 예시: openssl rand -hex 24

# 2. 빌드 (VM에서 직접 빌드해야 합니다 — 아래 주의사항 참조)
docker compose -f docker-compose.prod.yml --env-file .env.prod build

# 3. 기동
docker compose -f docker-compose.prod.yml --env-file .env.prod up -d

# 4. 상태 확인
docker compose -f docker-compose.prod.yml --env-file .env.prod ps
docker compose -f docker-compose.prod.yml --env-file .env.prod logs -f api
```

기동 후 `http://<VM_IP>:3000` 으로 접속합니다. 브라우저의 API 호출은 Next.js의 `rewrites` 프록시를 거쳐 내부 `api:8000` 으로 전달되므로, API 포트를 외부에 열 필요가 없습니다.

내부 서비스에 접근해야 할 때는 SSH 터널을 사용합니다.

```bash
ssh -L 8000:localhost:8000 -L 9001:localhost:9001 <user>@<VM_IP>
# → http://localhost:8000/docs  (API 문서)
# → http://localhost:9001       (MinIO 콘솔)
```

### 주의사항

- **VM에서 직접 빌드하세요.** Apple Silicon(arm64)에서 빌드한 이미지는 일반적인 x86_64 VM에서 실행되지 않습니다. `better-sqlite3`, `torch` 등 네이티브 바이너리가 포함되어 있습니다.
- **`-f` 로 두 compose 파일을 겹쳐 쓰지 마세요.** Compose의 리스트 병합 규칙 때문에 `volumes`와 `ports`가 제거되지 않고 합쳐집니다. `docker-compose.prod.yml`은 단독 실행 전용입니다.
- **비밀번호에는 영문·숫자만 사용하세요.** `@ : / #` 같은 기호가 들어가면 `DATABASE_URL` / `REDIS_URL` 접속 문자열 파싱이 깨집니다.
- **`.env.prod` 는 절대 커밋하지 마세요.** `.gitignore`와 `.dockerignore` 양쪽에서 제외되도록 설정되어 있습니다 (커밋 방지 + 이미지 레이어에 구워지는 것 방지).
- **방화벽/보안그룹을 별도로 설정하세요.** compose에서 포트를 닫는 것과 클라우드 방화벽은 별개입니다. 3000번(또는 리버스 프록시 사용 시 80/443)만 열고 나머지는 차단해야 합니다.
- 개발 스택과는 프로젝트명(`tips-arf2-prod`)이 분리되어 있어 컨테이너와 볼륨이 겹치지 않습니다.
- AutoRAG 산출물(parquet, trial 결과)은 `autorag_data` 볼륨에 영속화됩니다. 소스 볼륨 마운트를 제거했기 때문에, 이 볼륨이 없으면 재배포 시 산출물이 사라집니다.

### 업데이트 배포

```bash
git pull
docker compose -f docker-compose.prod.yml --env-file .env.prod build
docker compose -f docker-compose.prod.yml --env-file .env.prod up -d
```

`web`은 코드가 이미지에 빌드 시점으로 구워지므로 프론트엔드를 수정했다면 **반드시 재빌드**해야 반영됩니다.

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
