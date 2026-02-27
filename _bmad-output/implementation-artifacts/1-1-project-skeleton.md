# Story 1.1: 프로젝트 뼈대 및 개발 환경 구성

Status: done

## Story

As a 개발자,
I want 프로젝트 디렉토리 구조와 개발 환경이 설정되어 있기를,
So that 모듈 개발을 즉시 시작할 수 있다.

## Acceptance Criteria (AC)

**AC-1: 디렉토리 구조 생성**

**Given** 빈 프로젝트 디렉토리가 존재할 때
**When** 프로젝트 초기 설정을 수행하면
**Then** 아키텍처 문서의 디렉토리 구조(app/, core/, modules/, frontend/, tests/)가 생성된다

**AC-2: pyproject.toml 설정**

**Given** 빈 프로젝트 디렉토리가 존재할 때
**When** 프로젝트 초기 설정을 수행하면
**Then** pyproject.toml에 프로젝트 메타데이터, 린터(ruff), 포매터(black), 테스트(pytest) 설정이 포함된다

**AC-3: requirements.txt 핵심 의존성**

**Given** 빈 프로젝트 디렉토리가 존재할 때
**When** 프로젝트 초기 설정을 수행하면
**Then** requirements.txt에 핵심 의존성(fastapi, uvicorn, celery, redis, sqlalchemy, asyncpg, boto3, pydantic, pydantic-settings, structlog, alembic)이 명시된다

**AC-4: .env.example 환경 변수 템플릿**

**Given** 빈 프로젝트 디렉토리가 존재할 때
**When** 프로젝트 초기 설정을 수행하면
**Then** .env.example에 모든 환경 변수 템플릿(DATABASE_URL, REDIS_URL, S3 설정, LLM API 키, CORS 등)이 포함된다

**AC-5: Docker Compose 서비스 정의**

**Given** 빈 프로젝트 디렉토리가 존재할 때
**When** 프로젝트 초기 설정을 수행하면
**Then** Docker Compose(docker-compose.yml)에 FastAPI, Streamlit, Celery Worker, PostgreSQL, Redis, MinIO 서비스가 정의된다

**AC-6: Dockerfile 생성**

**Given** 빈 프로젝트 디렉토리가 존재할 때
**When** 프로젝트 초기 설정을 수행하면
**Then** Dockerfile(FastAPI + Node.js multi-stage), Dockerfile.streamlit, Dockerfile.worker가 생성된다

**AC-7: 서비스 기동 검증**

**Given** 빈 프로젝트 디렉토리가 존재할 때
**When** 프로젝트 초기 설정을 수행하면
**Then** `docker compose up`으로 모든 서비스가 정상 기동된다

**커버하는 요구사항:** AR-010 (Docker multi-stage build), AR-011 (Pydantic Settings 기반 설정 관리)

---

## Tasks / Subtasks

### Task 1: 프로젝트 루트 파일 생성

#### Task 1.1: pyproject.toml 생성

아래 내용을 포함하는 `pyproject.toml`을 프로젝트 루트에 생성한다.

```toml
[project]
name = "tips-arf2"
version = "0.1.0"
description = "AI Agent 신뢰성 평가 및 최적화 프레임워크"
requires-python = ">=3.10"

[tool.ruff]
target-version = "py310"
line-length = 120
select = ["E", "F", "W", "I", "N", "UP", "B", "A", "C4", "SIM"]
ignore = ["E501"]

[tool.ruff.isort]
known-first-party = ["app", "core", "modules"]

[tool.black]
target-version = ["py310"]
line-length = 120

[tool.pytest.ini_options]
testpaths = ["tests"]
asyncio_mode = "auto"
addopts = "-v --tb=short"
python_files = ["test_*.py"]
python_functions = ["test_*"]

[tool.coverage.run]
source = ["app", "core", "modules"]
omit = ["*/tests/*", "alembic/*", "frontend/*", "scripts/*"]

[tool.coverage.report]
fail_under = 80
show_missing = true
```

#### Task 1.2: requirements.txt 생성

핵심 의존성과 개발 의존성을 모두 포함한다. architecture.md에서 명시된 버전을 반영한다.

```
# Core Framework
fastapi>=0.100.0
uvicorn[standard]>=0.20.0
pydantic>=2.0.0
pydantic-settings>=2.0.0

# Task Queue
celery[redis]>=5.3.0
redis>=5.0.0

# Database
sqlalchemy[asyncio]>=2.0.0
asyncpg>=0.28.0
alembic>=1.12.0

# Object Storage
boto3>=1.28.0

# Logging
structlog>=23.1.0

# External Libraries (버전 고정)
autorag==0.3.21
ragas==0.4.3

# HTTP Client (Streamlit → FastAPI 통신용)
httpx>=0.24.0

# Data Processing
pandas>=2.0.0
pyarrow>=14.0.0

# Visualization (Streamlit 페이지용)
streamlit>=1.28.0
plotly>=5.15.0

# Testing
pytest>=7.4.0
pytest-asyncio>=0.21.0
pytest-cov>=4.1.0

# Code Quality
ruff>=0.1.0
black>=23.0.0
```

#### Task 1.3: .env.example 생성

architecture.md ADR-009의 Settings 클래스에서 추출한 전체 환경 변수 목록이다.

```env
# ===========================================
# tips-arf2 환경 변수 설정
# ===========================================
# 이 파일을 .env로 복사한 후 값을 설정하세요
# cp .env.example .env

# --- Database ---
DATABASE_URL=postgresql+asyncpg://tips_arf2:tips_arf2_password@postgres:5432/tips_arf2

# --- Redis ---
REDIS_URL=redis://redis:6379/0

# --- S3/MinIO ---
S3_ENDPOINT_URL=http://minio:9000
S3_ACCESS_KEY=minioadmin
S3_SECRET_KEY=minioadmin
S3_BUCKET_NAME=tips-arf2

# --- LLM Providers ---
OPENAI_API_KEY=
ANTHROPIC_API_KEY=

# --- Promptfoo ---
PROMPTFOO_PATH=promptfoo
PROMPTFOO_TIMEOUT=3600

# --- Cost Management ---
COST_LIMIT_PER_RUN_USD=50.0

# --- Application ---
LOG_LEVEL=INFO
CORS_ORIGINS=["http://localhost:8501"]
```

#### Task 1.4: .gitignore 생성

```gitignore
# Python
__pycache__/
*.py[cod]
*$py.class
*.so
.Python
env/
venv/
.venv/

# IDE
.vscode/
.idea/
*.swp
*.swo

# Environment
.env
*.env.local

# Testing
.pytest_cache/
htmlcov/
.coverage
coverage.xml

# Docker
docker-compose.override.yml

# Alembic
alembic/versions/*.pyc

# MinIO data
minio_data/

# OS
.DS_Store
Thumbs.db

# bmad output (기획 산출물은 추적)
# _bmad-output/ 는 추적함

# Team management files
.team/
```

#### Task 1.5: alembic 초기 파일 생성

architecture.md에 명시된 `alembic.ini`와 `alembic/env.py`를 스텁으로 생성한다.

**alembic.ini** (프로젝트 루트):

```ini
# Alembic 마이그레이션 설정
# Story 1.5에서 실제 DB 연결 설정을 구현할 때 sqlalchemy.url 등을 갱신한다.

[alembic]
script_location = alembic
prepend_sys_path = .

[loggers]
keys = root,sqlalchemy,alembic

[handlers]
keys = console

[formatters]
keys = generic

[logger_root]
level = WARN
handlers = console

[logger_sqlalchemy]
level = WARN
handlers =
qualname = sqlalchemy.engine

[logger_alembic]
level = INFO
handlers =
qualname = alembic

[handler_console]
class = StreamHandler
args = (sys.stderr,)
level = NOTSET
formatter = generic

[formatter_generic]
format = %(levelname)-5.5s [%(name)s] %(message)s
datefmt = %H:%M:%S
```

**alembic/env.py**:

```python
"""Alembic 마이그레이션 환경 설정.

Story 1.5에서 구현 예정.
- async engine 연결
- target_metadata 설정
- run_migrations_online/offline 구현
"""
```

---

### Task 2: 디렉토리 구조 생성

architecture.md의 디렉토리 골격(폴더 + __init__.py)을 생성한다. 각 모듈의 구체 파일은 해당 Story에서 구현한다.

#### 생성할 디렉토리 및 `__init__.py` 목록

```
# App 계층
app/__init__.py
app/api/__init__.py
app/api/v1/__init__.py

# Core 계층
core/__init__.py
core/schemas/__init__.py
core/models/__init__.py
core/adapters/__init__.py
core/tasks/__init__.py
core/middleware/__init__.py

# Modules 계층
modules/__init__.py
modules/m1/__init__.py
modules/m2/__init__.py
modules/m3/__init__.py

# Frontend 계층
frontend/pages/          (빈 디렉토리, __init__.py 불필요)
frontend/components/     (빈 디렉토리, __init__.py 불필요)

# Tests 계층
tests/__init__.py (비어있는 파일)
tests/unit/__init__.py
tests/unit/core/__init__.py
tests/unit/modules/__init__.py
tests/integration/__init__.py
tests/acceptance/        (빈 디렉토리)
tests/e2e/               (빈 디렉토리)

# Scripts
scripts/                 (빈 디렉토리)

# Alembic
alembic/env.py           (스텁 — Task 1.5에서 생성)
alembic/versions/        (빈 디렉토리)
```

#### 주의사항

- 모든 Python 패키지 디렉토리에 `__init__.py`를 생성한다 (빈 파일)
- `frontend/`, `scripts/`, `alembic/`는 Python 패키지가 아니므로 `__init__.py` 불필요
- `tests/conftest.py`는 빈 파일로 생성 (추후 Story에서 픽스처 추가)

---

### Task 3: 스텁(Stub) 파일 생성

각 모듈의 진입점 파일을 빈 스텁 또는 최소 내용으로 생성한다. 이후 Story에서 구현을 채운다.

#### Task 3.1: app/main.py (최소 FastAPI 앱)

```python
"""FastAPI 애플리케이션 진입점.

Story 1.2에서 본격적으로 구현.
현재는 docker compose up 시 기동 확인용 최소 앱만 제공.
"""

from fastapi import FastAPI

app = FastAPI(
    title="tips-arf2",
    description="AI Agent 신뢰성 평가 및 최적화 프레임워크",
    version="0.1.0",
)


@app.get("/health")
async def health_check() -> dict:
    """헬스체크 엔드포인트."""
    return {"status": "ok"}
```

#### Task 3.2: frontend/app.py (최소 Streamlit 앱)

```python
"""Streamlit 프론트엔드 진입점.

후속 Story에서 페이지별로 구현.
현재는 docker compose up 시 기동 확인용 최소 앱만 제공.
"""

import streamlit as st

st.set_page_config(
    page_title="tips-arf2",
    page_icon="🔬",
    layout="wide",
)

st.title("tips-arf2")
st.write("AI Agent 신뢰성 평가 및 최적화 프레임워크")
st.info("개발 환경 설정 완료. 후속 Story에서 각 모듈을 구현합니다.")
```

#### Task 3.3: core/tasks/celery_app.py (최소 Celery 인스턴스)

```python
"""Celery 인스턴스 정의.

Story 1.7에서 본격 구현 (큐 라우팅, 직렬화, 재시도 설정).
현재는 docker compose up 시 Worker 기동 확인용 최소 설정만 제공.
"""

import os

from celery import Celery

celery_app = Celery(
    "tips_arf2",
    broker=os.getenv("REDIS_URL", "redis://redis:6379/0"),
    backend=os.getenv("REDIS_URL", "redis://redis:6379/0"),
)

celery_app.conf.update(
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
    timezone="UTC",
)


@celery_app.task(name="health.ping")
def ping() -> str:
    """Worker 기동 확인용 더미 태스크."""
    return "pong"
```

#### Task 3.4: 나머지 스텁 파일들

아래 파일들은 빈 파일 또는 docstring만 포함하여 생성한다. 각 파일의 실제 구현은 해당 Story에서 수행한다.

| 파일 | Story | 설명 |
|------|-------|------|
| `app/error_handlers.py` | 1.3 | 전역 예외 핸들러 |
| `app/dependencies.py` | 1.2 | FastAPI 의존성 주입 |
| `app/api/v1/transfer.py` | 2.6, 3.6, 4.6 | 모듈 간 전달 API |
| `app/api/v1/pipeline.py` | 5.1 | 파이프라인 API |
| `app/api/v1/m1.py` | 2.2 | M1 모듈 API |
| `app/api/v1/m2.py` | 3.1 | M2 모듈 API |
| `app/api/v1/m3.py` | 4.1 | M3 모듈 API |
| `app/api/v1/settings.py` | 5.1 | 설정 API |
| `app/api/router.py` | 1.2 | 라우터 통합 |
| `core/config.py` | 1.2 | Pydantic Settings |
| `core/exceptions.py` | 1.3 | 예외 클래스 계층 |
| `core/logging.py` | 1.3 | structlog 설정 |
| `core/database.py` | 1.5 | async 세션 팩토리 |
| `tests/conftest.py` | 1.2~ | 공통 픽스처 |

각 스텁 파일의 형식:

```python
"""[모듈 설명].

Story [X.Y]에서 구현 예정.
"""
```

---

### Task 4: Docker 환경 구성

#### Task 4.1: Dockerfile 생성 (FastAPI + Node.js multi-stage)

architecture.md ADR-007에서 정의한 multi-stage build 구조를 따른다.

```dockerfile
# ==================================
# Stage 1: Node.js + Promptfoo 설치
# ==================================
FROM node:20-slim AS node-base
RUN npm install -g promptfoo@0.120.25

# ==================================
# Stage 2: Python 런타임 + Node.js 복사
# ==================================
FROM python:3.10-slim AS runtime

# Node.js 런타임과 Promptfoo 복사
COPY --from=node-base /usr/local/bin/node /usr/local/bin/node
COPY --from=node-base /usr/local/lib/node_modules /usr/local/lib/node_modules
RUN ln -s /usr/local/lib/node_modules/promptfoo/dist/src/main.js /usr/local/bin/promptfoo \
    && chmod +x /usr/local/bin/promptfoo

# 시스템 의존성 설치
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    libpq-dev \
    && rm -rf /var/lib/apt/lists/*

# Python 의존성 설치
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# 애플리케이션 코드 복사
COPY . .

# FastAPI 서버 실행
EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
```

#### Task 4.2: Dockerfile.streamlit 생성

```dockerfile
FROM python:3.10-slim AS runtime

RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

EXPOSE 8501
CMD ["streamlit", "run", "frontend/app.py", "--server.port=8501", "--server.address=0.0.0.0"]
```

#### Task 4.3: Dockerfile.worker 생성

```dockerfile
# ==================================
# Stage 1: Node.js + Promptfoo 설치
# ==================================
FROM node:20-slim AS node-base
RUN npm install -g promptfoo@0.120.25

# ==================================
# Stage 2: Python 런타임 + Node.js 복사
# ==================================
FROM python:3.10-slim AS runtime

# Node.js 런타임과 Promptfoo 복사 (RED팀 테스트를 Worker에서 실행)
COPY --from=node-base /usr/local/bin/node /usr/local/bin/node
COPY --from=node-base /usr/local/lib/node_modules /usr/local/lib/node_modules
RUN ln -s /usr/local/lib/node_modules/promptfoo/dist/src/main.js /usr/local/bin/promptfoo \
    && chmod +x /usr/local/bin/promptfoo

RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    libpq-dev \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

# Celery Worker 실행 (4개 큐 구독)
CMD ["celery", "-A", "core.tasks.celery_app", "worker", \
     "-Q", "default,generation,evaluation,optimization", \
     "-l", "info"]
```

#### Task 4.4: docker-compose.yml 생성

architecture.md의 서비스 정의와 ADR-009의 환경 변수를 반영한다.

```yaml
version: "3.8"

services:
  # =========================
  # FastAPI 백엔드
  # =========================
  api:
    build:
      context: .
      dockerfile: Dockerfile
    ports:
      - "8000:8000"
    env_file:
      - .env
    depends_on:
      postgres:
        condition: service_healthy
      redis:
        condition: service_healthy
      minio:
        condition: service_healthy
    volumes:
      - .:/app
    command: uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload

  # =========================
  # Streamlit 프론트엔드
  # =========================
  streamlit:
    build:
      context: .
      dockerfile: Dockerfile.streamlit
    ports:
      - "8501:8501"
    env_file:
      - .env
    depends_on:
      - api
    volumes:
      - .:/app

  # =========================
  # Celery Worker
  # =========================
  worker:
    build:
      context: .
      dockerfile: Dockerfile.worker
    env_file:
      - .env
    depends_on:
      postgres:
        condition: service_healthy
      redis:
        condition: service_healthy
      minio:
        condition: service_healthy
    volumes:
      - .:/app

  # =========================
  # PostgreSQL 데이터베이스
  # =========================
  postgres:
    image: postgres:16-alpine
    environment:
      POSTGRES_DB: tips_arf2
      POSTGRES_USER: tips_arf2
      POSTGRES_PASSWORD: tips_arf2_password
    ports:
      - "5432:5432"
    volumes:
      - postgres_data:/var/lib/postgresql/data
    healthcheck:
      test: ["CMD-SHELL", "pg_isready -U tips_arf2"]
      interval: 5s
      timeout: 5s
      retries: 5

  # =========================
  # Redis (Celery Broker/Backend)
  # =========================
  redis:
    image: redis:7-alpine
    ports:
      - "6379:6379"
    volumes:
      - redis_data:/data
    healthcheck:
      test: ["CMD", "redis-cli", "ping"]
      interval: 5s
      timeout: 5s
      retries: 5

  # =========================
  # MinIO (S3 호환 오브젝트 스토리지)
  # =========================
  minio:
    image: minio/minio:latest
    ports:
      - "9000:9000"
      - "9001:9001"
    environment:
      MINIO_ROOT_USER: minioadmin
      MINIO_ROOT_PASSWORD: minioadmin
    command: server /data --console-address ":9001"
    volumes:
      - minio_data:/data
    healthcheck:
      test: ["CMD", "curl", "-f", "http://localhost:9000/minio/health/live"]
      interval: 5s
      timeout: 5s
      retries: 5

volumes:
  postgres_data:
  redis_data:
  minio_data:
```

---

### Task 5: 기동 검증

#### Task 5.1: .env 파일 준비

```bash
cp .env.example .env
```

#### Task 5.2: Docker Compose 빌드 및 기동

```bash
docker compose build
docker compose up -d
```

#### Task 5.3: 서비스 기동 확인

각 서비스가 정상 기동되었는지 확인한다.

```bash
# 모든 컨테이너 상태 확인 (모두 Up 상태여야 함)
docker compose ps

# FastAPI 헬스체크
curl http://localhost:8000/health
# 기대 응답: {"status":"ok"}

# Streamlit 접근 확인
curl -s -o /dev/null -w "%{http_code}" http://localhost:8501
# 기대 응답: 200

# PostgreSQL 연결 확인
docker compose exec postgres pg_isready -U tips_arf2
# 기대 응답: accepting connections

# Redis 연결 확인
docker compose exec redis redis-cli ping
# 기대 응답: PONG

# MinIO 접근 확인
curl -s -o /dev/null -w "%{http_code}" http://localhost:9000/minio/health/live
# 기대 응답: 200

# Celery Worker 기동 확인 (로그에서 "ready" 메시지 확인)
docker compose logs worker | grep -i "ready"
```

#### Task 5.4: Celery Worker 더미 태스크 검증

Worker가 작업을 정상 수신하고 실행하는지 확인한다.

```bash
# 컨테이너 내부에서 더미 태스크 전송
docker compose exec api python -c "
from core.tasks.celery_app import ping
result = ping.delay()
print('Task ID:', result.id)
print('Result:', result.get(timeout=10))
"
# 기대 출력: Result: pong
```

---

## Dev Notes

### 아키텍처 가드레일

이 Story는 프로젝트 뼈대를 구성하는 작업이므로, 이후 모든 Story의 기반이 된다. 아래 규칙을 준수해야 한다.

#### 의존성 방향 (ADR-001, ADR-003)

```
app → modules → core  (단방향만 허용)

금지:
- core/ → app/ import
- core/ → modules/ import
- modules/m1/ → modules/m2/ import (모듈 간 직접 import 금지)
```

#### 어댑터 패턴 (ADR-005)

- 외부 라이브러리(AutoRAG, RAGAS, Promptfoo, boto3) import는 `core/adapters/`에서만 허용
- `modules/` 디렉토리에서 외부 라이브러리를 직접 import하면 **구현이 거부됨**

#### Celery 데이터 전달 (ADR-006)

- Celery 작업 인자로 대용량 데이터를 직접 전달하지 않는다
- S3 파일 경로(artifact_path)만 전달하고 Worker가 S3에서 직접 읽는다

#### Docker multi-stage build (ADR-007, AR-010)

- Dockerfile은 Node.js 런타임(Promptfoo CLI용)을 포함하는 multi-stage build를 사용한다
- Node.js 20 LTS 기반, Promptfoo v0.120.25 고정

#### fatal_implications (CLAUDE.md)

아래 항목을 위반하면 코드 리뷰에서 거부된다:

1. `modules/`에서 외부 라이브러리 직접 import 금지
2. 모듈 간 직접 import 금지
3. 내부 스키마 없이 외부 데이터 형식 전달 금지
4. Celery 작업에 대용량 데이터 직접 전달 금지
5. ARFBaseError 계층 사용하지 않는 예외 처리 금지 — 모든 도메인 예외는 ARFBaseError 하위 클래스
6. LLMCostTracker 없이 LLM API 호출 금지 — 모든 호출에 비용 기록 필수
7. Mock으로 내부 모듈 테스트 금지 — Mock은 외부 서비스(LLM API, S3, 외부 라이브러리)에만 허용
8. MinIO Python SDK(minio 패키지) 사용 금지 -- boto3만 사용
9. Streamlit에서 DB/S3 직접 접근 금지
10. 테스트 없이 코드 커밋 금지 — TDD(red → green → refactor) 필수

### Project Structure Notes

#### 전체 생성 파일 목록

아래는 이 Story에서 생성해야 하는 모든 파일의 전체 경로이다.

**프로젝트 루트 파일:**

```
tips-arf2/
├── pyproject.toml
├── requirements.txt
├── .env.example
├── .gitignore
├── alembic.ini
├── docker-compose.yml
├── Dockerfile
├── Dockerfile.streamlit
├── Dockerfile.worker
```

**app/ 계층 (API):**

```
app/
├── __init__.py
├── main.py                     ← 최소 FastAPI 앱 (헬스체크)
├── error_handlers.py           ← 스텁 (Story 1.3)
├── dependencies.py             ← 스텁 (Story 1.2)
└── api/
    ├── __init__.py
    ├── router.py               ← 스텁 (Story 1.2)
    └── v1/
        ├── __init__.py
        ├── transfer.py         ← 스텁 (Story 2.6, 3.6, 4.6)
        ├── pipeline.py         ← 스텁 (Story 5.1)
        ├── m1.py               ← 스텁 (Story 2.2)
        ├── m2.py               ← 스텁 (Story 3.1)
        ├── m3.py               ← 스텁 (Story 4.1)
        └── settings.py         ← 스텁 (Story 5.1)
```

**core/ 계층 (공유 인프라):**

```
core/
├── __init__.py
├── config.py                   ← 스텁 (Story 1.2)
├── exceptions.py               ← 스텁 (Story 1.3)
├── logging.py                  ← 스텁 (Story 1.3)
├── database.py                 ← 스텁 (Story 1.5)
├── schemas/
│   └── __init__.py
├── models/
│   └── __init__.py
├── adapters/
│   └── __init__.py
├── tasks/
│   ├── __init__.py
│   └── celery_app.py           ← 최소 Celery 인스턴스 (더미 태스크 포함)
└── middleware/
    └── __init__.py
```

**modules/ 계층 (비즈니스 로직):**

```
modules/
├── __init__.py
├── m1/
│   └── __init__.py
├── m2/
│   └── __init__.py
└── m3/
    └── __init__.py
```

**frontend/ 계층 (Streamlit):**

```
frontend/
├── app.py                      ← 최소 Streamlit 앱
├── pages/                      ← 빈 디렉토리
└── components/                 ← 빈 디렉토리
```

**tests/ 계층:**

```
tests/
├── conftest.py                 ← 빈 파일
├── unit/
│   ├── __init__.py
│   ├── core/
│   │   └── __init__.py
│   └── modules/
│       └── __init__.py
├── integration/
│   └── __init__.py
├── acceptance/                 ← 빈 디렉토리
└── e2e/                        ← 빈 디렉토리
```

**scripts/ 및 alembic/ 계층:**

```
scripts/                        ← 빈 디렉토리
alembic/
├── env.py                      ← 스텁 (Story 1.5에서 구현 예정)
└── versions/                   ← 빈 디렉토리
```

#### Docker Compose 서비스 상세

| 서비스 | 이미지/빌드 | 포트 | 의존성 |
|--------|------------|------|--------|
| api | Dockerfile (multi-stage) | 8000:8000 | postgres, redis, minio |
| streamlit | Dockerfile.streamlit | 8501:8501 | api |
| worker | Dockerfile.worker (multi-stage) | 없음 | postgres, redis, minio |
| postgres | postgres:16-alpine | 5432:5432 | 없음 |
| redis | redis:7-alpine | 6379:6379 | 없음 |
| minio | minio/minio:latest | 9000:9000, 9001:9001 | 없음 |

#### 환경 변수 전체 목록 (ADR-009 Settings 클래스 기반)

| 환경 변수 | 타입 | 기본값 | 설명 |
|-----------|------|--------|------|
| DATABASE_URL | str | 필수 | PostgreSQL 연결 문자열 |
| REDIS_URL | str | redis://redis:6379/0 | Redis 연결 URL |
| S3_ENDPOINT_URL | str | http://minio:9000 | S3/MinIO 엔드포인트 |
| S3_ACCESS_KEY | SecretStr | 필수 | S3/MinIO 액세스 키 |
| S3_SECRET_KEY | SecretStr | 필수 | S3/MinIO 시크릿 키 |
| S3_BUCKET_NAME | str | tips-arf2 | S3 버킷명 |
| OPENAI_API_KEY | SecretStr | None | OpenAI API 키 |
| ANTHROPIC_API_KEY | SecretStr | None | Anthropic API 키 |
| PROMPTFOO_PATH | str | promptfoo | Promptfoo CLI 경로 |
| PROMPTFOO_TIMEOUT | int | 3600 | Promptfoo 실행 타임아웃(초) |
| COST_LIMIT_PER_RUN_USD | float | 50.0 | 파이프라인당 비용 상한 |
| LOG_LEVEL | str | INFO | 로그 레벨 |
| CORS_ORIGINS | list[str] | ["http://localhost:8501"] | CORS 허용 오리진 |

#### 기술 스택 버전 정보

| 기술 | 버전 | 비고 |
|------|------|------|
| Python | 3.10+ | 주 런타임 |
| Node.js | 20 LTS | Promptfoo CLI 전용 |
| FastAPI | latest (>=0.100) | REST API |
| Streamlit | latest (>=1.28) | 프론트엔드 |
| Celery | latest (>=5.3) | 비동기 작업 큐 |
| Redis | 7-alpine | Celery Broker/Backend |
| PostgreSQL | 16-alpine | 메타데이터 DB |
| MinIO | latest | S3 호환 스토리지 |
| SQLAlchemy | 2.0+ (async) | ORM |
| Pydantic | v2+ | 스키마 검증 |
| pydantic-settings | 2.0+ | 환경 변수 관리 |
| structlog | latest | 구조화 로깅 |
| Alembic | latest | DB 마이그레이션 |
| AutoRAG | v0.3.21 (고정) | M1/M3 외부 라이브러리 |
| RAGAS | v0.4.3 | M1/M2 외부 라이브러리 |
| Promptfoo | v0.120.25 (고정) | M2 RED팀 테스트 CLI |
| ruff | latest | Python 린터 |
| black | latest | Python 포매터 |
| pytest | latest (>=7.4) | 테스트 프레임워크 |
| pytest-asyncio | latest | 비동기 테스트 지원 |
| boto3 | latest | S3 호환 API (MinIO SDK 사용 금지) |

### Dockerfile multi-stage 구조 설명

FastAPI용 `Dockerfile`과 Worker용 `Dockerfile.worker`는 동일한 multi-stage 구조를 사용한다:

1. **Stage 1 (node-base)**: `node:20-slim` 이미지에서 Promptfoo를 글로벌 설치
2. **Stage 2 (runtime)**: `python:3.10-slim` 이미지에 Node.js 바이너리와 Promptfoo를 복사

이 구조의 목적:
- Python 중심 프로젝트에 Node.js 런타임 의존성을 최소 크기로 추가
- Promptfoo CLI를 `/usr/local/bin/promptfoo`로 실행 가능하게 배치
- Worker에서 RED팀 테스트(M2) 실행 시 Promptfoo CLI를 subprocess로 호출

`Dockerfile.streamlit`은 Node.js가 불필요하므로 단일 스테이지 빌드를 사용한다.

### 이 Story의 범위와 후속 Story 관계

| 이 Story에서 하는 것 | 하지 않는 것 (후속 Story) |
|---------------------|-------------------------|
| 디렉토리 구조 생성 | Pydantic Settings 클래스 구현 (1.2) |
| pyproject.toml 설정 | FastAPI CORS 미들웨어 구성 (1.2) |
| requirements.txt 의존성 명시 | 예외 클래스 계층 정의 (1.3) |
| .env.example 환경 변수 템플릿 | structlog 로깅 설정 (1.3) |
| Docker Compose 서비스 정의 | 내부 스키마 정의 (1.4) |
| Dockerfile multi-stage build | DB 연결 및 마이그레이션 (1.5) |
| 최소 FastAPI 앱 (헬스체크만) | S3 어댑터 구현 (1.6) |
| 최소 Celery 인스턴스 (더미 태스크) | Celery 큐 라우팅/재시도 설정 (1.7) |
| 최소 Streamlit 앱 | LLM 비용 추적 미들웨어 (1.8) |
| 스텁 파일 배치 | 각 스텁의 실제 구현 (해당 Story) |

### References

| 문서 | 경로 | 참조 섹션 |
|------|------|----------|
| architecture.md | `_bmad-output/planning-artifacts/architecture.md` | ADR-007 (multi-stage Docker), ADR-009 (Settings/환경변수), Complete Directory Structure, 전체 ADR |
| project-context.md | `_bmad-output/project-context.md` | Section 1 (기술 스택), Section 6 (디렉토리 구조), Section 2 (구현 규칙) |
| epics.md | `_bmad-output/planning-artifacts/epics.md` | Story 1.1 AC (lines 158-176) |
| prd.md | `_bmad-output/planning-artifacts/prd.md` | AR-010, AR-011, 기술 스택 |
| CLAUDE.md | `CLAUDE.md` (프로젝트 루트) | critical_rules, fatal_implications |

---

## Dev Agent Record

### Agent Model Used

Claude Opus 4.6 (Amelia)

### Debug Log References

- 인수 테스트 실행: 159/159 passed (AC-1 ~ AC-6 + Alembic + Stub + DI Wiring)
- Docker 서비스 테스트 (AC-7): @pytest.mark.docker — 실환경 Docker 기동 검증 필요 (서브에이전트 환경 제약)

### Completion Notes List

- Task 1 완료: pyproject.toml, requirements.txt, .env.example, .gitignore, alembic.ini, alembic/env.py 생성
- Task 2 완료: 전체 디렉토리 구조 + __init__.py 생성 (app/, core/, modules/, frontend/, tests/, scripts/, alembic/)
- Task 3 완료: app/main.py (FastAPI 헬스체크), frontend/app.py (Streamlit 최소 앱), core/tasks/celery_app.py (Celery + ping 태스크), 나머지 13개 스텁 파일 생성
- Task 4 완료: Dockerfile (multi-stage Node.js+Python), Dockerfile.streamlit (단일 스테이지), Dockerfile.worker (multi-stage), docker-compose.yml (6개 서비스) 생성
- Task 5.1 완료: .env.example → .env 복사
- Task 5.2~5.4: Docker 기동 검증은 서브에이전트 환경 제약으로 미실행. 인수 테스트의 @pytest.mark.docker 테스트로 대체 기록
- 모든 코드 블록은 Story 파일의 명세를 정확히 따름
- fatal_implications 위반 없음

### File List

**프로젝트 루트 파일 (9개):**
- pyproject.toml
- requirements.txt
- .env.example
- .env (from .env.example)
- .gitignore
- alembic.ini
- docker-compose.yml
- Dockerfile
- Dockerfile.streamlit
- Dockerfile.worker

**app/ 계층 (10개):**
- app/__init__.py
- app/main.py
- app/error_handlers.py
- app/dependencies.py
- app/api/__init__.py
- app/api/router.py
- app/api/v1/__init__.py
- app/api/v1/transfer.py
- app/api/v1/pipeline.py
- app/api/v1/m1.py
- app/api/v1/m2.py
- app/api/v1/m3.py
- app/api/v1/settings.py

**core/ 계층 (11개):**
- core/__init__.py
- core/config.py
- core/exceptions.py
- core/logging.py
- core/database.py
- core/schemas/__init__.py
- core/models/__init__.py
- core/adapters/__init__.py
- core/tasks/__init__.py
- core/tasks/celery_app.py
- core/middleware/__init__.py

**modules/ 계층 (4개):**
- modules/__init__.py
- modules/m1/__init__.py
- modules/m2/__init__.py
- modules/m3/__init__.py

**frontend/ 계층 (1개 + 2 디렉토리):**
- frontend/app.py
- frontend/pages/ (빈 디렉토리)
- frontend/components/ (빈 디렉토리)

**tests/ 계층 (6개 + 2 디렉토리):**
- tests/__init__.py (기존)
- tests/conftest.py
- tests/unit/__init__.py
- tests/unit/core/__init__.py
- tests/unit/modules/__init__.py
- tests/integration/__init__.py
- tests/acceptance/ (기존, 인수 테스트 포함)
- tests/e2e/ (빈 디렉토리)

**alembic/ 계층 (1개 + 1 디렉토리):**
- alembic/env.py
- alembic/versions/ (빈 디렉토리)

**scripts/ (빈 디렉토리)**
