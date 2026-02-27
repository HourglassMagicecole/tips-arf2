# ATDD 체크리스트 — Story 1.1: 프로젝트 뼈대 및 개발 환경 구성

> 생성 시점: 2026-02-27
> 상태: RED Phase (모든 테스트 실패 중 — 구현 미완료)

---

## Story 요약

| 항목 | 내용 |
|------|------|
| Story ID | 1.1 |
| 제목 | 프로젝트 뼈대 및 개발 환경 구성 |
| Epic | Epic 1 — 기반 인프라 및 공유 계층 |
| 핵심 목표 | 디렉토리 구조, 설정 파일, Docker 환경을 구성하여 모듈 개발을 즉시 시작할 수 있게 한다 |

---

## AC 목록 및 테스트 매핑

| AC | 내용 | 테스트 파일 | 테스트 클래스 | 테스트 수 | 우선순위 |
|----|------|-----------|-------------|----------|---------|
| AC-1 | 디렉토리 구조 생성 | `test_story_1_1_project_skeleton.py` | `TestAC1DirectoryStructure` | 31 | P0 |
| AC-2 | pyproject.toml 설정 | `test_story_1_1_project_skeleton.py` | `TestAC2PyprojectToml` | 16 | P0 |
| AC-3 | requirements.txt 핵심 의존성 | `test_story_1_1_project_skeleton.py` | `TestAC3RequirementsTxt` | 17 | P0 |
| AC-4 | .env.example 환경 변수 | `test_story_1_1_project_skeleton.py` | `TestAC4EnvExample` | 15 | P0 |
| AC-5 | Docker Compose 서비스 정의 | `test_story_1_1_project_skeleton.py` | `TestAC5DockerCompose` | 14 | P0 |
| AC-6 | Dockerfile 생성 | `test_story_1_1_project_skeleton.py` | `TestAC6Dockerfiles` | 10 | P0 |
| AC-7 | 서비스 기동 검증 | `test_story_1_1_docker_services.py` | `TestAC7DockerComposeConfig`, `TestAC7ServiceStartup` | 11 | P0 |
| 추가 | Alembic 파일 검증 | `test_story_1_1_project_skeleton.py` | `TestAlembicFiles` | 3 | P0 |
| 추가 | 스텁 파일 배치 검증 | `test_story_1_1_project_skeleton.py` | `TestStubFiles` | 17 | P0 |
| 추가 | DI 배선 검증 | `test_story_1_1_project_skeleton.py` | `TestDIWiringVerification` | 7 | P0 |

**총 테스트 수**: 141건

---

## 생성된 테스트 파일 (RED Phase)

### 1. `tests/acceptance/test_story_1_1_project_skeleton.py`

정적 검증 테스트 (Docker 불필요). AC-1~AC-6 + 추가 검증 포함.

| 테스트 클래스 | 검증 내용 | 주요 테스트 |
|-------------|----------|-----------|
| `TestAC1DirectoryStructure` | 전체 디렉토리 구조 + `__init__.py` 존재 | app/, core/, modules/, frontend/, tests/, scripts/, alembic/ 및 하위 디렉토리 |
| `TestAC2PyprojectToml` | pyproject.toml 메타데이터/ruff/black/pytest/coverage 설정 | 프로젝트명, 버전, Python 버전, 도구 설정 |
| `TestAC3RequirementsTxt` | requirements.txt 핵심/개발/고정 버전 의존성 | fastapi, celery, sqlalchemy 등 11개 핵심 + AutoRAG/RAGAS 버전 고정 |
| `TestAC4EnvExample` | .env.example 환경 변수 키 존재 | 13개 환경 변수 키 + asyncpg 드라이버 확인 |
| `TestAC5DockerCompose` | docker-compose.yml 서비스/포트/이미지/헬스체크 | 6개 서비스 정의, 포트 매핑, 이미지 버전, 볼륨 |
| `TestAC6Dockerfiles` | 3개 Dockerfile 존재/내용/multi-stage 구조 | multi-stage 빌드, promptfoo, CMD 명령 |
| `TestAlembicFiles` | alembic.ini + alembic/env.py 존재/내용 | 파일 존재, script_location 설정 |
| `TestStubFiles` | 스텁 파일 14개 배치 확인 | app/main.py, frontend/app.py, celery_app.py 등 |
| `TestDIWiringVerification` | FastAPI/Celery 인스턴스 올바른 구성 | FastAPI import, app 인스턴스, /health 엔드포인트, Celery 인스턴스, ping 태스크 |

### 2. `tests/acceptance/test_story_1_1_docker_services.py`

Docker 기동 테스트. `@pytest.mark.docker` 마커로 분리.

| 테스트 클래스 | 검증 내용 | 주요 테스트 |
|-------------|----------|-----------|
| `TestAC7DockerComposeConfig` | docker compose config 유효성 | config 명령 성공, 6개 서비스 목록 |
| `TestAC7ServiceStartup` | docker compose up 후 서비스 기동 | 컨테이너 상태, /health 응답, Streamlit 200, PostgreSQL 연결, Redis PONG, MinIO health, Worker ready, ping 태스크 |

---

## 구현 체크리스트 (Dev에게 전달)

> 아래 테스트들을 모두 통과시켜야 Story 1.1이 완료됩니다.

### Phase 1: 정적 파일 생성 (Docker 없이 통과 가능)

- [ ] **디렉토리 구조 생성** (AC-1)
  - `app/`, `app/api/`, `app/api/v1/` 디렉토리 + `__init__.py`
  - `core/`, `core/schemas/`, `core/models/`, `core/adapters/`, `core/tasks/`, `core/middleware/` + `__init__.py`
  - `modules/`, `modules/m1/`, `modules/m2/`, `modules/m3/` + `__init__.py`
  - `frontend/`, `frontend/pages/`, `frontend/components/`
  - `tests/`, `tests/unit/`, `tests/unit/core/`, `tests/unit/modules/`, `tests/integration/` + `__init__.py`
  - `tests/acceptance/`, `tests/e2e/`
  - `scripts/`
  - `alembic/`, `alembic/versions/`
  - `tests/conftest.py` (빈 파일)

- [ ] **pyproject.toml 생성** (AC-2)
  - `name = "tips-arf2"`, `version = "0.1.0"`, `requires-python = ">=3.10"`
  - `[tool.ruff]`, `[tool.ruff.isort]` 설정
  - `[tool.black]` 설정 (line-length = 120)
  - `[tool.pytest.ini_options]` (testpaths, asyncio_mode = "auto")
  - `[tool.coverage.run]`, `[tool.coverage.report]` (fail_under = 80)

- [ ] **requirements.txt 생성** (AC-3)
  - 핵심 의존성 11개: fastapi, uvicorn, celery, redis, sqlalchemy, asyncpg, boto3, pydantic, pydantic-settings, structlog, alembic
  - 개발 의존성: pytest, pytest-asyncio, pytest-cov, ruff, black
  - 고정 버전: autorag==0.3.21, ragas==0.4.3
  - 추가 의존성: httpx, pandas, streamlit, plotly

- [ ] **.env.example 생성** (AC-4)
  - 13개 환경 변수 키: DATABASE_URL (postgresql+asyncpg://), REDIS_URL, S3_*, OPENAI_API_KEY, ANTHROPIC_API_KEY, PROMPTFOO_*, COST_LIMIT_PER_RUN_USD, LOG_LEVEL, CORS_ORIGINS

- [ ] **docker-compose.yml 생성** (AC-5)
  - 6개 서비스: api, streamlit, worker, postgres, redis, minio
  - 포트: 8000, 8501, 5432, 6379, 9000, 9001
  - 이미지: postgres:16-alpine, redis:7-alpine, minio/minio
  - 헬스체크: pg_isready, redis-cli ping
  - 볼륨: postgres_data, redis_data, minio_data

- [ ] **Dockerfile 3개 생성** (AC-6)
  - `Dockerfile`: Node.js multi-stage, promptfoo 설치, uvicorn CMD
  - `Dockerfile.streamlit`: 단일 스테이지, streamlit CMD
  - `Dockerfile.worker`: Node.js multi-stage, celery CMD

- [ ] **스텁 파일 배치** (AC-1 관련)
  - `app/main.py`: FastAPI 인스턴스 + /health 엔드포인트
  - `frontend/app.py`: 최소 Streamlit 앱
  - `core/tasks/celery_app.py`: Celery 인스턴스 + health.ping 태스크
  - 나머지 스텁 14개 (docstring만 포함)

- [ ] **Alembic 파일 생성**
  - `alembic.ini` (script_location = alembic)
  - `alembic/env.py` (스텁)

- [ ] **.gitignore 생성**

### Phase 2: Docker 기동 검증 (Docker 필요)

- [ ] **docker compose config 검증** (AC-7)
  - `docker compose config --quiet` 성공
  - `docker compose config --services` 6개 서비스 출력

- [ ] **서비스 기동 검증** (AC-7)
  - 모든 컨테이너 running 상태
  - FastAPI `/health` → `{"status": "ok"}`
  - Streamlit HTTP 200
  - PostgreSQL `pg_isready` 성공
  - Redis `PING` → `PONG`
  - MinIO `/minio/health/live` → 200
  - Celery Worker `ready` 로그
  - `health.ping` 태스크 → `pong` 반환

---

## 테스트 실행 명령어

```bash
# 정적 검증 테스트만 실행 (Docker 불필요)
pytest tests/acceptance/test_story_1_1_project_skeleton.py -v

# Docker 기동 테스트 실행 (Docker 필요)
pytest tests/acceptance/test_story_1_1_docker_services.py -v -m docker

# 전체 Story 1.1 인수 테스트 실행
pytest tests/acceptance/test_story_1_1_project_skeleton.py tests/acceptance/test_story_1_1_docker_services.py -v

# Docker 테스트 제외하고 실행
pytest tests/acceptance/ -v -m "not docker"
```

---

## pytest 마커 설정

`pyproject.toml`에 아래 마커를 추가해야 합니다:

```toml
[tool.pytest.ini_options]
markers = [
    "docker: Tests that require Docker daemon (deselect with '-m not docker')",
]
```

---

## 비고

- 이 Story는 인프라 설정 Story로, Mock이 필요 없습니다
- 모든 테스트는 파일 시스템 존재 여부 또는 Docker 명령 실행 결과를 검증합니다
- Docker 기동 테스트는 빌드 + 기동 시간이 소요되므로 CI에서는 별도 단계로 분리하는 것을 권장합니다
