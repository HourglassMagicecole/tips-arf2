# Story 1.2: Pydantic Settings 기반 설정 관리 및 FastAPI 앱 초기화

Status: done

## Story

As a 개발자,
I want 환경 변수 기반 중앙 설정 관리와 FastAPI 앱 기본 구조가 구성되어 있기를,
So that 모든 모듈이 일관된 설정을 참조하고 API를 제공할 수 있다.

## Acceptance Criteria (AC)

### AC-1: Settings 클래스 구현

**Given** core/config.py에 Settings 클래스가 정의되어 있지 않을 때 (현재 docstring만 존재하는 스텁)
**When** 설정 관리 모듈을 구현하면
**Then** Pydantic Settings 기반 Settings 클래스가 아래 필드를 포함한다:
  - `database_url`: str (PostgreSQL 연결 문자열)
  - `redis_url`: str (기본값: "redis://redis:6379/0")
  - `s3_endpoint_url`: str (기본값: "http://minio:9000")
  - `s3_access_key`: SecretStr
  - `s3_secret_key`: SecretStr
  - `s3_bucket_name`: str (기본값: "tips-arf2")
  - `openai_api_key`: SecretStr | None (기본값: None)
  - `anthropic_api_key`: SecretStr | None (기본값: None)
  - `promptfoo_path`: str (기본값: "promptfoo")
  - `promptfoo_timeout`: int (기본값: 3600)
  - `cost_limit_per_run_usd`: float (기본값: 50.0)
  - `log_level`: str (기본값: "INFO")
  - `cors_origins`: list[str] (기본값: ["http://localhost:8501"])

**And** `.env` 파일에서 환경 변수를 자동으로 로드한다 (`model_config`에 `env_file=".env"` 설정)
**And** 환경 변수명은 필드명의 UPPER_SNAKE_CASE 형식이다

### AC-2: FastAPI 앱 초기화

**Given** FastAPI 앱 초기화가 필요할 때 (현재 최소 앱만 있는 스텁)
**When** app/main.py를 구현하면
**Then** FastAPI 앱 인스턴스가 생성되고 CORS 미들웨어가 `Settings.cors_origins` 기반으로 설정된다
**And** 헬스체크 엔드포인트(`GET /health`)가 `{"status": "ok"}` 응답을 반환한다
**And** API 라우터 등록 구조(`app/api/v1/`)가 준비된다 (v1 라우터를 `/api/v1` prefix로 포함)

### AC-3: APIResponse 통합 응답 구조

**Given** 통합 응답 구조가 필요할 때
**When** `core/schemas/response.py`를 구현하면
**Then** `APIResponse[T]` 제네릭 모델이 아래 필드를 포함한다:
  - `status`: str ("success" | "error")
  - `data`: Optional[T] (기본값: None)
  - `error`: Optional[ErrorDetail] (기본값: None, ErrorDetail은 code: str, message: str, details: dict 필드를 포함하는 별도 모델)
  - `metadata`: Optional[dict] (기본값: None)

### AC-4: FastAPI 의존성 주입 (Settings DI)

**Given** Settings 객체를 여러 곳에서 사용해야 할 때
**When** `app/dependencies.py`를 구현하면
**Then** `get_settings()` 함수가 `@lru_cache`로 캐싱된 Settings 싱글턴 인스턴스를 반환한다
**And** FastAPI 엔드포인트에서 `Depends(get_settings)`로 Settings를 주입받을 수 있다

### AC-5: API 라우터 통합

**Given** API 라우터 구조가 필요할 때
**When** `app/api/router.py`를 구현하면
**Then** `v1_router`가 `APIRouter()` 인스턴스로 생성되어 있다
**And** `app/main.py`에서 `v1_router`를 `/api/v1` prefix로 `include_router`하여 등록한다
**And** 각 모듈별 서브 라우터(transfer, pipeline, m1, m2, m3, settings)의 include 위치가 주석으로 표시되어 있다

**커버하는 요구사항:** AR-011 (Pydantic Settings), AR-012 부분(CORS 화이트리스트 — RED팀 테스트 격리는 Epic 3 범위), AR-014 (APIResponse)

---

## Tasks / Subtasks

### Task 1: core/config.py — Settings 클래스 구현 (AC: #1)

**기존 스텁 -> 본격 구현**

`core/config.py`의 docstring 스텁을 제거하고 Pydantic Settings 기반 Settings 클래스를 구현한다.

```python
# core/config.py
"""Pydantic Settings 기반 중앙 설정 관리.

.env 파일 또는 환경 변수에서 설정값을 로드한다.
모든 모듈이 이 Settings 인스턴스를 통해 설정에 접근한다.
"""

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """애플리케이션 전역 설정.

    환경 변수 또는 .env 파일에서 값을 자동 로드한다.
    필드명의 UPPER_SNAKE_CASE가 환경 변수명이 된다.
    """

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
    )

    # --- Database ---
    database_url: str

    # --- Redis ---
    redis_url: str = "redis://redis:6379/0"

    # --- S3/MinIO ---
    s3_endpoint_url: str = "http://minio:9000"
    s3_access_key: SecretStr
    s3_secret_key: SecretStr
    s3_bucket_name: str = "tips-arf2"

    # --- LLM Providers ---
    openai_api_key: SecretStr | None = None
    anthropic_api_key: SecretStr | None = None

    # --- Promptfoo ---
    promptfoo_path: str = "promptfoo"
    promptfoo_timeout: int = 3600

    # --- Cost Management ---
    cost_limit_per_run_usd: float = 50.0

    # --- Application ---
    log_level: str = "INFO"
    cors_origins: list[str] = ["http://localhost:8501"]
```

**구현 포인트:**
- `pydantic_settings`의 `BaseSettings`를 상속 (Pydantic v2 스타일)
- `model_config`에 `SettingsConfigDict` 사용 (`class Config` 사용 금지 — Pydantic v2 규칙)
- `SecretStr`로 민감 정보를 래핑하여 로깅/직렬화 시 마스킹 처리
- `case_sensitive=False`로 환경 변수 대소문자 무관 로드
- `env_file=".env"`로 .env 파일 자동 로드 (파일 없어도 에러 발생 안 함)
- `cors_origins`는 `list[str]` 타입. 환경 변수에서 JSON 배열 문자열로 전달

  - [x] Subtask 1.1: Settings 클래스 작성
  - [x] Subtask 1.2: 단위 테스트 작성 (`tests/unit/core/test_config.py`)

---

### Task 2: core/schemas/response.py — APIResponse 제네릭 모델 구현 (AC: #3)

`core/schemas/response.py`를 신규 생성하여 통합 응답 구조를 정의한다.

```python
# core/schemas/response.py
"""API 통합 응답 구조.

모든 FastAPI 비즈니스 API 엔드포인트(/api/v1/**)는 이 APIResponse 모델을 반환해야 한다. 단, /health 같은 시스템 엔드포인트는 예외로 plain dict를 반환한다.
"""

from typing import Any, Generic, TypeVar, Optional

from pydantic import BaseModel, Field

T = TypeVar("T")


class ErrorDetail(BaseModel):
    """에러 상세 정보."""

    code: str
    message: str
    details: dict[str, Any] = Field(default_factory=dict)


class APIResponse(BaseModel, Generic[T]):
    """통합 API 응답 구조.

    성공 시: status="success", data=결과값
    실패 시: status="error", error=ErrorDetail
    """

    status: str = Field(..., description="응답 상태: 'success' 또는 'error'")
    data: Optional[T] = Field(default=None, description="응답 데이터")
    error: Optional[ErrorDetail] = Field(default=None, description="에러 상세")
    metadata: Optional[dict[str, Any]] = Field(
        default=None, description="메타데이터 (페이지네이션, 실행 시간 등)"
    )
```

**구현 포인트:**
- `Generic[T]`로 제네릭 응답 모델 — 엔드포인트별 `APIResponse[SomeSchema]` 형태로 타입 힌트 가능
- `ErrorDetail`을 별도 모델로 분리하여 에러 응답 구조를 명확히 정의
- `error` 필드가 단순 `dict`가 아닌 `ErrorDetail` 모델이므로 구조적 에러 응답 보장
- `metadata`에 실행 시간, 페이지네이션 등 부가 정보 포함 가능
- project-context.md Section 3.1의 패턴과 일치시킴 (단, ErrorDetail을 구조화 모델로 개선)

  - [x] Subtask 2.1: APIResponse 및 ErrorDetail 클래스 작성
  - [x] Subtask 2.2: core/schemas/__init__.py에 export 추가
  - [x] Subtask 2.3: 단위 테스트 작성 (`tests/unit/core/test_schemas_response.py`)

---

### Task 3: app/dependencies.py — Settings DI 주입 (AC: #4)

**기존 스텁 -> 본격 구현**

```python
# app/dependencies.py
"""FastAPI 의존성 주입.

Settings 싱글턴, DB 세션 등 공통 의존성을 제공한다.
"""

from functools import lru_cache

from core.config import Settings


@lru_cache
def get_settings() -> Settings:
    """Settings 싱글턴 인스턴스를 반환한다.

    @lru_cache로 한 번만 생성하고 이후 동일 인스턴스를 재사용한다.
    테스트 시 app.dependency_overrides로 교체 가능하다.
    """
    return Settings()
```

**구현 포인트:**
- `@lru_cache`로 Settings 인스턴스를 싱글턴으로 캐싱 (매 요청마다 .env 파싱 방지)
- 테스트 시 `app.dependency_overrides[get_settings] = lambda: test_settings`로 교체 가능
- 후속 Story에서 `get_db_session()`, `get_storage_adapter()` 등을 이 파일에 추가

  - [x] Subtask 3.1: get_settings 함수 작성
  - [x] Subtask 3.2: 단위 테스트 작성 (`tests/unit/app/test_dependencies.py`)

---

### Task 4: app/api/router.py — 라우터 통합 (AC: #5)

**기존 스텁 -> 본격 구현**

```python
# app/api/router.py
"""API v1 라우터 통합.

각 모듈별 서브 라우터를 v1 라우터에 포함한다.
현재는 구조만 준비하고, 실제 엔드포인트는 후속 Story에서 구현한다.
"""

from fastapi import APIRouter

v1_router = APIRouter()

# 후속 Story에서 각 모듈 라우터를 여기에 include한다:
# from app.api.v1.transfer import router as transfer_router
# from app.api.v1.pipeline import router as pipeline_router
# from app.api.v1.m1 import router as m1_router
# from app.api.v1.m2 import router as m2_router
# from app.api.v1.m3 import router as m3_router
# from app.api.v1.settings import router as settings_router
#
# v1_router.include_router(transfer_router, prefix="/transfer", tags=["transfer"])
# v1_router.include_router(pipeline_router, prefix="/pipeline", tags=["pipeline"])
# v1_router.include_router(m1_router, prefix="/m1", tags=["m1"])
# v1_router.include_router(m2_router, prefix="/m2", tags=["m2"])
# v1_router.include_router(m3_router, prefix="/m3", tags=["m3"])
# v1_router.include_router(settings_router, prefix="/settings", tags=["settings"])
```

**구현 포인트:**
- `v1_router`를 `APIRouter()` 인스턴스로 생성
- 실제 서브 라우터 include는 주석으로 준비 (해당 Story에서 스텁이 라우터를 export할 때 활성화)
- `app/main.py`에서 `app.include_router(v1_router, prefix="/api/v1")`로 등록

  - [x] Subtask 4.1: v1_router 생성 및 구조 준비

---

### Task 5: app/main.py — FastAPI 앱 본격 구현 (AC: #2, #5)

**기존 스텁 -> 본격 구현**

```python
# app/main.py
"""FastAPI 애플리케이션 진입점.

Settings 기반 CORS 설정, 라우터 등록, 헬스체크 엔드포인트를 제공한다.
"""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.router import v1_router
from app.dependencies import get_settings
from core.config import Settings


def create_app(settings: Settings | None = None) -> FastAPI:
    """FastAPI 앱 팩토리.

    Settings에서 CORS 설정을 읽어 미들웨어를 구성하고,
    API 라우터를 등록한다.
    """
    if settings is None:
        settings = get_settings()

    application = FastAPI(
        title="tips-arf2",
        description="AI Agent 신뢰성 평가 및 최적화 프레임워크",
        version="0.1.0",
    )

    # CORS 미들웨어 설정 (ADR-009, AR-012)
    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # API v1 라우터 등록
    application.include_router(v1_router, prefix="/api/v1")

    @application.get("/health")
    async def health_check() -> dict:
        """헬스체크 엔드포인트."""
        return {"status": "ok"}

    return application


app = create_app()
```

**구현 포인트:**
- `create_app()` 팩토리 패턴으로 앱 생성 — 테스트 시 다른 설정으로 앱을 만들 수 있음
- `settings` 파라미터 기본값 `None`으로 하여, 파라미터 없이 호출하면 `get_settings()` 사용 (기존 동작 유지)
- 테스트에서는 `create_app(settings=test_settings)`로 앱 초기화 시점부터 테스트 설정 주입 가능 (CORS 등 미들웨어가 테스트 Settings로 초기화됨)
- `v1_router`를 `/api/v1` prefix로 등록
- `/health` 엔드포인트를 `create_app()` 내부에 정의하여, 팩토리로 생성한 모든 앱 인스턴스에 포함되도록 함 (테스트에서 `create_app(settings=test_settings)` 호출 시에도 `/health` 사용 가능)
- 헬스체크는 루트 레벨(`/health`)에 유지 (API 버전 prefix 밖)
- `uvicorn app.main:app`으로 기동 가능 (모듈 레벨 `app` 변수 유지)

  - [x] Subtask 5.1: create_app 팩토리 함수 작성
  - [x] Subtask 5.2: CORS 미들웨어 설정
  - [x] Subtask 5.3: v1 라우터 등록
  - [x] Subtask 5.4: 통합 테스트 작성 (`tests/integration/test_app_init.py`)

---

### Task 6: tests/conftest.py — 테스트 공통 픽스처 (AC: 전체)

Story 1.1에서 빈 파일로 생성된 `tests/conftest.py`에 공통 픽스처를 추가한다.

```python
# tests/conftest.py
"""테스트 공통 픽스처.

Settings override, TestClient 생성 등 공통 픽스처를 제공한다.
"""

import pytest
from fastapi.testclient import TestClient

from app.dependencies import get_settings
from core.config import Settings


@pytest.fixture
def test_settings() -> Settings:
    """테스트용 Settings 인스턴스.

    실제 .env 대신 테스트용 기본값을 사용한다.
    """
    return Settings(
        database_url="postgresql+asyncpg://test:test@localhost:5432/test_db",
        redis_url="redis://localhost:6379/1",
        s3_endpoint_url="http://localhost:9000",
        s3_access_key="testkey",
        s3_secret_key="testsecret",
        s3_bucket_name="test-bucket",
        log_level="DEBUG",
        cors_origins=["http://localhost:3000"],
    )


@pytest.fixture
def client(test_settings: Settings) -> TestClient:
    """FastAPI TestClient.

    test_settings로 Settings를 오버라이드한 TestClient를 반환한다.
    """
    from app.main import create_app

    application = create_app(settings=test_settings)
    application.dependency_overrides[get_settings] = lambda: test_settings
    return TestClient(application)
```

**구현 포인트:**
- `test_settings` 픽스처: 실제 .env 없이도 테스트가 동작하도록 하드코딩된 테스트 설정 제공
- `client` 픽스처: `create_app(settings=test_settings)`로 앱 초기화 시점에 테스트 Settings 적용 (CORS 등 미들웨어가 테스트 설정으로 초기화됨)
- `dependency_overrides`로 런타임 DI에서도 테스트 Settings 사용 보장
- `create_app()` 팩토리를 사용하므로 테스트 격리가 용이

  - [x] Subtask 6.1: test_settings 픽스처 작성
  - [x] Subtask 6.2: client 픽스처 작성

---

## Dev Notes

### 아키텍처 준수 사항

#### ADR-001: 모듈러 모놀리스

이 Story는 `core/` 레이어(Settings, APIResponse)와 `app/` 레이어(FastAPI 앱, 라우터, DI)를 구현한다. 의존성 방향은 `app → core`이며 이는 허용된 방향이다.

#### ADR-005: 어댑터 패턴

이 Story에서는 외부 라이브러리를 직접 사용하지 않는다. `pydantic_settings`는 인프라 레이어(`core/`)에서 사용하므로 어댑터 패턴 적용 대상이 아니다.

#### ADR-009: Settings 및 환경 변수

architecture.md ADR-009에서 정의한 Settings 클래스 구조를 그대로 구현한다. `.env.example`에 이미 정의된 환경 변수와 1:1 대응되는 필드를 포함한다.

### 기존 스텁 파일 수정 대상

| 파일 | 현재 상태 | 이 Story에서의 변경 |
|------|----------|-------------------|
| `core/config.py` | docstring 스텁 | Settings 클래스 본격 구현 |
| `app/main.py` | 최소 FastAPI 앱 (헬스체크만) | create_app 팩토리, CORS, 라우터 등록 |
| `app/dependencies.py` | docstring 스텁 | get_settings DI 함수 구현 |
| `app/api/router.py` | docstring 스텁 | v1_router 인스턴스 생성 |
| `core/schemas/__init__.py` | 빈 파일 | APIResponse export 추가 |
| `tests/conftest.py` | 빈 파일 | 공통 픽스처 추가 |

### 신규 생성 파일

| 파일 | 설명 |
|------|------|
| `core/schemas/response.py` | APIResponse, ErrorDetail 모델 |
| `tests/unit/core/test_config.py` | Settings 단위 테스트 |
| `tests/unit/core/test_schemas_response.py` | APIResponse 단위 테스트 |
| `tests/unit/app/__init__.py` | 테스트 패키지 초기화 |
| `tests/unit/app/test_dependencies.py` | get_settings 단위 테스트 |
| `tests/integration/test_app_init.py` | FastAPI 앱 초기화 통합 테스트 |

### fatal_implications 체크리스트

이 Story에서 위반 가능성이 있는 항목과 방지 방법:

| # | 규칙 | 이 Story에서의 적용 | 위반 위험 |
|---|------|-------------------|----------|
| 1 | modules/에서 외부 라이브러리 직접 import 금지 | modules/ 수정 없음 | 없음 |
| 2 | 모듈 간 직접 import 금지 | 모듈 간 통신 없음 | 없음 |
| 3 | 내부 스키마 없이 외부 데이터 형식 전달 금지 | APIResponse를 내부 스키마로 정의 | 없음 |
| 4 | Celery 작업에 대용량 데이터 직접 전달 금지 | Celery 수정 없음 | 없음 |
| 5 | ARFBaseError 계층 사용하지 않는 예외 처리 금지 | Story 1.3에서 구현 예정. 이 Story에서는 예외 핸들러 미구현 | 없음 (스텁 유지) |
| 6 | LLMCostTracker 없이 LLM API 호출 금지 | LLM API 호출 없음 | 없음 |
| 7 | Mock으로 내부 모듈 테스트 금지 | 테스트에서 Settings는 실제 인스턴스 사용 | **주의**: Settings 테스트 시 환경 변수를 monkeypatch로 설정. Mock 사용 금지 |
| 8 | MinIO Python SDK(minio 패키지) 사용 금지 | 스토리지 접근 없음 | 없음 |
| 9 | Streamlit에서 DB/S3 직접 접근 금지 | Streamlit 수정 없음 | 없음 |
| 10 | 테스트 없이 코드 커밋 금지 | TDD 필수. 모든 Task에 테스트 포함 | **필수 준수** |

### 테스트 전략

#### 단위 테스트

**test_config.py**: Settings 클래스 테스트
- 기본값이 올바르게 설정되는지 (redis_url, s3_bucket_name 등)
- 환경 변수에서 값이 올바르게 로드되는지 (monkeypatch 사용)
- SecretStr 필드가 올바르게 마스킹되는지
- 필수 필드(database_url, s3_access_key, s3_secret_key) 누락 시 ValidationError 발생
- cors_origins가 list[str]로 올바르게 파싱되는지

**test_schemas_response.py**: APIResponse 테스트
- 성공 응답 생성 (status="success", data 포함)
- 에러 응답 생성 (status="error", error 포함)
- 제네릭 타입 검증 (APIResponse[dict], APIResponse[list] 등)
- ErrorDetail 필드 검증

**test_dependencies.py**: DI 함수 테스트
- get_settings()가 Settings 인스턴스를 반환하는지
- @lru_cache로 동일 인스턴스가 반환되는지

#### 통합 테스트

**test_app_init.py**: FastAPI 앱 초기화 테스트
- /health 엔드포인트가 200 응답을 반환하는지
- CORS 헤더가 올바르게 설정되는지
- /api/v1 라우터 통합 검증: 테스트 내에서 별도의 APIRouter를 생성하고 더미 라우트를 등록한 뒤 create_app()이 반환한 앱에 include하여 /api/v1/dummy에 요청. 전역 v1_router를 수정하지 않으므로 테스트 간 상태 오염 없음

### Project Structure Notes

#### 이 Story에서의 디렉토리 구조 변경

```
core/
├── config.py              ← 스텁 → Settings 클래스 본격 구현
└── schemas/
    ├── __init__.py        ← 빈 파일 → APIResponse export 추가
    └── response.py        ← 신규 생성 (APIResponse, ErrorDetail)

app/
├── main.py                ← 최소 앱 → create_app 팩토리 + CORS + 라우터
├── dependencies.py        ← 스텁 → get_settings DI 함수
└── api/
    └── router.py          ← 스텁 → v1_router 인스턴스

tests/
├── conftest.py            ← 빈 파일 → 공통 픽스처
├── unit/
│   ├── app/               ← 신규 디렉토리
│   │   ├── __init__.py
│   │   └── test_dependencies.py
│   └── core/
│       ├── test_config.py           ← 신규 생성
│       └── test_schemas_response.py ← 신규 생성
└── integration/
    └── test_app_init.py             ← 신규 생성
```

#### 의존성 방향 검증

```
app/main.py → app/dependencies.py → core/config.py       (app → core: 허용)
app/main.py → app/api/router.py                           (app 내부: 허용)
core/schemas/response.py                                  (core 내부: 허용, 외부 의존 없음)
```

### Pydantic v2 주의사항

- `class Config:` 사용 금지. 반드시 `model_config = SettingsConfigDict(...)` 사용
- `BaseModel` 상속 시 `from pydantic import BaseModel` (v2)
- `BaseSettings` 상속 시 `from pydantic_settings import BaseSettings` (별도 패키지)
- `field_validator` 사용 시 `@classmethod` 데코레이터 필수
- `Optional[X]` 대신 `X | None` 사용 가능 (Python 3.10+)

### CORS 미들웨어 설정 상세

```python
CORSMiddleware(
    allow_origins=settings.cors_origins,  # ["http://localhost:8501"]
    allow_credentials=True,               # 쿠키/인증 헤더 허용
    allow_methods=["*"],                  # 모든 HTTP 메서드 허용
    allow_headers=["*"],                  # 모든 헤더 허용
)
```

- `allow_origins`는 Settings에서 가져온 화이트리스트
- Streamlit(8501) → FastAPI(8000) 크로스 오리진 요청을 허용하기 위한 설정
- 보안: 프로덕션에서는 `cors_origins`를 구체적인 도메인으로 제한

### 이 Story의 범위와 후속 Story 관계

| 이 Story에서 하는 것 | 하지 않는 것 (후속 Story) |
|---------------------|-------------------------|
| Settings 클래스 정의 | 예외 클래스 계층 정의 (1.3) |
| APIResponse 제네릭 모델 | 전역 에러 핸들러 (1.3) |
| FastAPI create_app 팩토리 | structlog 로깅 설정 (1.3) |
| CORS 미들웨어 설정 | 내부 스키마 정의 (1.4) |
| get_settings DI 함수 | DB 세션 DI 함수 (1.5) |
| v1_router 구조 준비 | 실제 API 엔드포인트 구현 (Epic 2~5) |
| 테스트 공통 픽스처 | DB 관련 픽스처 (1.5) |

### References

| 문서 | 경로 | 참조 섹션 |
|------|------|----------|
| architecture.md | `_bmad-output/planning-artifacts/architecture.md` | ADR-001 (모듈러 모놀리스), ADR-002 (데이터 아키텍처), ADR-009 (Settings/환경변수) |
| project-context.md | `_bmad-output/project-context.md` | Section 1 (기술 스택), Section 3.1 (APIResponse 패턴), Section 5 (네이밍 규칙) |
| epics.md | `_bmad-output/planning-artifacts/epics.md` | Story 1.2 AC (lines 180-198) |
| CLAUDE.md | `CLAUDE.md` (프로젝트 루트) | critical_rules, fatal_implications, patterns |
| Story 1.1 | `_bmad-output/implementation-artifacts/1-1-project-skeleton.md` | 환경 변수 전체 목록, 생성된 스텁 파일 |
| .env.example | `.env.example` (프로젝트 루트) | 환경 변수 템플릿 |

---

## Dev Agent Record

### Agent Model Used

Claude Opus 4.6 (claude-opus-4-6)

### Debug Log References

- Python 3.9.6 환경에서 `SecretStr | None` 문법이 동작하지 않음 -> `Optional[SecretStr]` + `# noqa: UP045`로 해결
- .env 파일이 테스트 환경을 오염시켜 monkeypatch가 기대대로 동작하지 않음 -> conftest.py에 session-scoped autouse 픽스처로 .env 파일 비활성화
- .env 파일의 `OPENAI_API_KEY=` (빈 문자열)이 `SecretStr('')`로 파싱되어 None이 아님 -> `empty_str_to_none` field_validator 추가
- 빈 APIRouter를 include하면 FastAPI routes에 나타나지 않음 -> v1_router에 기본 루트 엔드포인트 추가
- Story 1.1 인수 테스트가 `app = FastAPI(` 문자열을 검증 -> `app = create_app()` 패턴도 허용하도록 수정

### Completion Notes List

1. Task 1 (core/config.py): Settings 클래스 구현 완료. 13개 필드, SecretStr 마스킹, model_config, empty_str_to_none validator 포함.
2. Task 2 (core/schemas/response.py): APIResponse[T] 제네릭 모델 + ErrorDetail 모델 구현 완료. core/schemas/__init__.py에 export 추가.
3. Task 3 (app/dependencies.py): get_settings() 싱글턴 DI 함수 구현 완료. @lru_cache 사용.
4. Task 4 (app/api/router.py): v1_router 인스턴스 생성 + 6개 서브라우터 주석 + 기본 루트 엔드포인트 추가.
5. Task 5 (app/main.py): create_app() 팩토리 패턴 구현 완료. CORS 미들웨어, /health, v1_router 등록.
6. Task 6 (tests/conftest.py): test_settings, client 픽스처 + .env 비활성화 + 환경 변수 클린업 autouse 픽스처.

### Decisions

- Python 3.9 호환성을 위해 Pydantic 모델 필드에서 `X | None` 대신 `Optional[X]` 사용 (ruff UP045 noqa 처리)
- .env 파일의 빈 API 키를 None으로 변환하는 validator 추가 (empty_str_to_none)
- v1_router에 루트 엔드포인트(`GET /api/v1/`) 추가하여 라우터 등록을 검증 가능하게 함
- conftest.py에서 세션 레벨 .env 파일 비활성화 + 테스트별 환경 변수 클린업으로 테스트 격리 보장

### Test Results

- 전체 테스트: 255 passed, 0 failed (Docker 테스트 제외)
- 인수 테스트 55개: 55/55 통과
- 단위 테스트 (config): 16/16 통과
- 단위 테스트 (schemas_response): 12/12 통과
- 단위 테스트 (dependencies): 3/3 통과
- 통합 테스트 (app_init): 5/5 통과
- 커버리지: 88.89% (80% 기준 충족)
- 린트(ruff): All checks passed

### File List

**수정된 파일:**
- `core/config.py` — Settings 클래스 본격 구현 (스텁 -> 13개 필드 + validator)
- `app/main.py` — create_app() 팩토리 + CORS + /health + v1_router (스텁 -> 본격 구현)
- `app/dependencies.py` — get_settings() DI 함수 (스텁 -> 구현)
- `app/api/router.py` — v1_router 인스턴스 + 루트 엔드포인트 (스텁 -> 구현)
- `core/schemas/__init__.py` — APIResponse, ErrorDetail export 추가
- `tests/conftest.py` — 공통 픽스처 (test_settings, client, .env 비활성화, 환경 변수 클린업)
- `tests/acceptance/test_story_1_1_project_skeleton.py` — Story 1.1 인수 테스트 1건 수정 (create_app 패턴 허용)

**신규 생성 파일:**
- `core/schemas/response.py` — APIResponse[T], ErrorDetail 모델
- `tests/unit/core/test_config.py` — Settings 단위 테스트 (16건)
- `tests/unit/core/test_schemas_response.py` — APIResponse 단위 테스트 (12건)
- `tests/unit/app/__init__.py` — 테스트 패키지 초기화
- `tests/unit/app/test_dependencies.py` — get_settings 단위 테스트 (3건)
- `tests/integration/test_app_init.py` — FastAPI 앱 통합 테스트 (5건)
