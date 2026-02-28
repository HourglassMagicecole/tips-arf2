# Story 1.3: 도메인 예외 계층 및 구조화 로깅 구성

Status: done

## Story

As a 개발자,
I want 도메인별 예외 클래스와 구조화된 로깅 시스템이 구성되어 있기를,
So that 에러 발생 시 원인을 빠르게 파악하고 일관된 에러 응답을 제공할 수 있다.

## Acceptance Criteria (AC)

### AC-1: 예외 클래스 계층 정의

**Given** 예외 처리 체계가 없을 때
**When** core/exceptions.py를 구현하면
**Then** ARFBaseError 최상위 예외와 모듈별 예외(DataGenerationError, ValidationError, EvaluationError, RedTeamError, OptimizationError, PipelineError)가 정의된다
**And** 인프라 예외(StorageError, ExternalServiceError, PromptfooExecutionError, PromptfooTimeoutError, LLMAPIError, CostLimitExceededError)가 정의된다
**And** 모든 예외는 message, error_code, details 필드를 포함한다

### AC-2: 전역 에러 핸들러

**Given** 전역 에러 핸들러가 없을 때
**When** app/error_handlers.py를 구현하면
**Then** ARFBaseError를 잡아 HTTP 상태 코드(400/429/502/500)와 통합 에러 응답(APIResponse 형식)으로 변환한다

### AC-3: 구조화 로깅 설정

**Given** 로깅 설정이 없을 때
**When** core/logging.py에 structlog을 설정하면
**Then** JSON 형식의 구조화된 로그가 출력된다
**And** 로그에 타임스탬프(ISO), 로그 레벨, 컨텍스트 변수가 포함된다
**And** 로그 레벨은 Settings.log_level에 따라 필터링된다
**And** 시스템 로그 보존 기간은 30일이며, 로그 로테이션이 적용된다 (AR-009)

**커버하는 요구사항:** AR-006, AR-007, AR-009(로그 30일 보존 정책)

---

## Tasks / Subtasks

### Task 1: core/exceptions.py — 예외 클래스 계층 구현 (AC: #1)

**기존 스텁 -> 본격 구현**

`core/exceptions.py`의 docstring 스텁을 제거하고, architecture.md ADR-008에 정의된 예외 클래스 계층을 구현한다.

#### Task 1.1: ARFBaseError 최상위 클래스

```python
# core/exceptions.py

class ARFBaseError(Exception):
    """최상위 도메인 예외 클래스.

    모든 도메인 예외는 이 클래스를 상속한다.
    message, error_code, details 필드를 포함하여
    전역 에러 핸들러에서 통합 에러 응답으로 변환할 수 있다.
    """

    def __init__(
        self,
        message: str,
        error_code: str,
        details: dict | None = None,
    ):
        self.message = message
        self.error_code = error_code
        self.details = details or {}
        super().__init__(self.message)
```

**구현 포인트:**
- `message`: 사람이 읽을 수 있는 에러 메시지
- `error_code`: 에러 유형 식별 코드 (예: `"DATA_GENERATION_FAILED"`, `"STORAGE_UNAVAILABLE"`)
- `details`: 에러 컨텍스트 정보 (옵션, 기본값 빈 dict)
- `super().__init__(self.message)`로 기본 Exception 동작 유지 (str(exc) = message)

#### Task 1.2: 모듈별 예외 클래스 (6개)

```python
# --- 모듈별 예외 ---

class DataGenerationError(ARFBaseError):
    """M1 합성데이터 생성 실패."""
    pass

class ValidationError(ARFBaseError):
    """M1 품질 검증 실패."""
    pass

class EvaluationError(ARFBaseError):
    """M2 평가 실행 실패."""
    pass

class RedTeamError(ARFBaseError):
    """M2 RED팀 테스트 실패."""
    pass

class OptimizationError(ARFBaseError):
    """M3 최적화 실행 실패."""
    pass

class PipelineError(ARFBaseError):
    """파이프라인 오케스트레이션 실패."""
    pass
```

#### Task 1.3: 인프라 예외 클래스 (6개)

```python
# --- 인프라 예외 ---

class StorageError(ARFBaseError):
    """S3/MinIO 스토리지 접근 실패."""
    pass

class ExternalServiceError(ARFBaseError):
    """외부 서비스(LLM API, AutoRAG 등) 호출 실패."""
    pass

class PromptfooExecutionError(ExternalServiceError):
    """Promptfoo CLI 실행 실패."""
    pass

class PromptfooTimeoutError(ExternalServiceError):
    """Promptfoo CLI 타임아웃."""
    pass

class LLMAPIError(ExternalServiceError):
    """LLM API 호출 실패."""
    pass

class CostLimitExceededError(ARFBaseError):
    """LLM API 비용 상한 초과."""
    pass
```

**상속 관계 주의:**
- `PromptfooExecutionError` / `PromptfooTimeoutError` / `LLMAPIError`는 `ExternalServiceError`를 상속 (2단계 상속)
- `CostLimitExceededError`는 `ARFBaseError`를 직접 상속 (ExternalServiceError가 아님 — 비용 초과는 인프라 오류가 아니라 정책 위반)
- 나머지 모듈별/인프라 예외는 모두 `ARFBaseError`를 직접 상속

#### Task 1.4: 단위 테스트 작성

`tests/unit/core/test_exceptions.py`에 아래 테스트를 작성한다:

- `ARFBaseError` 생성 시 message, error_code, details 필드가 올바르게 설정되는지
- `details` 기본값이 빈 dict인지
- `str(exc)`가 message와 동일한지
- 모든 모듈별 예외(6개)가 `ARFBaseError`의 하위 클래스인지 (`isinstance` 검증)
- 모든 인프라 예외(6개)가 `ARFBaseError`의 하위 클래스인지
- `PromptfooExecutionError`, `PromptfooTimeoutError`, `LLMAPIError`가 `ExternalServiceError`의 하위 클래스인지 (2단계 상속 검증)
- `CostLimitExceededError`가 `ExternalServiceError`의 하위 클래스가 **아닌지**
- 모든 예외를 `except ARFBaseError`로 잡을 수 있는지

---

### Task 2: app/error_handlers.py — 전역 에러 핸들러 구현 (AC: #2)

**기존 스텁 -> 본격 구현**

`app/error_handlers.py`의 docstring 스텁을 제거하고, ARFBaseError를 HTTP 응답으로 변환하는 전역 에러 핸들러를 구현한다.

#### Task 2.1: 에러 코드 → HTTP 상태 코드 매핑

architecture.md ADR-008에 정의된 매핑 테이블을 구현한다.

**예외 클래스/에러 코드 기반 매핑:**

| 예외 클래스 | HTTP 코드 | 에러 코드 예시 |
|-----------|----------|--------------|
| `CostLimitExceededError` | 429 | (any) |
| `StorageError` | 502 | (any) |
| `ExternalServiceError` (및 하위) | 502 | (any) |
| 기타 `ARFBaseError` | 400 | (any) |

**매핑 전략:** 예외 **클래스**를 기반으로 HTTP 상태 코드를 결정한다 (error_code 문자열이 아닌 isinstance 체크). 이유:
- error_code 문자열은 사용자가 자유롭게 지정하므로, 새 에러 코드를 추가할 때마다 매핑 테이블을 갱신해야 하는 부담이 없다
- 예외 클래스 상속 관계를 활용하면 `ExternalServiceError` 하위 예외(PromptfooExecutionError, LLMAPIError 등)가 자동으로 502를 반환한다

**ADR-008 코드 예시와의 차이점 (설계 결정 근거):**
- ADR-008 코드 예시(architecture.md line 983)는 `error_code` 문자열 기반 `status_map` 딕셔너리를 사용한다.
- 이 Story에서는 `isinstance` 기반 매핑을 채택한다.
- 채택 근거: (1) 예외 클래스 상속 관계를 활용하여 ExternalServiceError 하위 예외가 자동으로 502 반환 (2) 새 에러 코드를 추가할 때 매핑 딕셔너리 갱신 불필요 (3) ADR-008 매핑 테이블(line 963-971) 자체가 예외 클래스 기반으로 정리되어 있어 isinstance가 더 자연스러움

#### Task 2.2: register_error_handlers 함수 구현

```python
# app/error_handlers.py
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from core.exceptions import (
    ARFBaseError,
    CostLimitExceededError,
    ExternalServiceError,
    StorageError,
)


def _get_status_code(exc: ARFBaseError) -> int:
    """예외 클래스에 따라 HTTP 상태 코드를 결정한다.

    isinstance 체크 순서가 중요하다:
    하위 클래스를 먼저 검사해야 상위 클래스에 먼저 매칭되지 않는다.
    """
    if isinstance(exc, CostLimitExceededError):
        return 429
    if isinstance(exc, StorageError):
        return 502
    if isinstance(exc, ExternalServiceError):
        return 502
    return 400


def register_error_handlers(app: FastAPI) -> None:
    """FastAPI 앱에 전역 예외 핸들러를 등록한다."""

    @app.exception_handler(ARFBaseError)
    async def arf_error_handler(request: Request, exc: ARFBaseError) -> JSONResponse:
        status_code = _get_status_code(exc)
        return JSONResponse(
            status_code=status_code,
            content={
                "status": "error",
                "data": None,
                "error": {
                    "code": exc.error_code,
                    "message": exc.message,
                    "details": exc.details,
                },
                "metadata": None,
            },
        )

    @app.exception_handler(Exception)
    async def unhandled_error_handler(
        request: Request, exc: Exception
    ) -> JSONResponse:
        """ARFBaseError 이외의 미처리 예외를 500 응답으로 변환한다."""
        return JSONResponse(
            status_code=500,
            content={
                "status": "error",
                "data": None,
                "error": {
                    "code": "INTERNAL_SERVER_ERROR",
                    "message": "내부 서버 오류가 발생했습니다.",
                    "details": {},
                },
                "metadata": None,
            },
        )
```

**구현 포인트:**
- 응답 본문은 APIResponse 형식과 동일한 JSON 구조를 사용 (단, JSONResponse로 직접 반환하므로 Pydantic 모델 직렬화 대신 dict 사용)
- `_get_status_code()`를 별도 함수로 분리하여 테스트에서 직접 검증 가능
- `Exception` 핸들러로 미처리 예외도 APIResponse 형식으로 통일
- 미처리 예외 핸들러에서는 보안을 위해 원본 에러 메시지를 노출하지 않는다

#### Task 2.3: app/main.py에 에러 핸들러 등록

`app/main.py`의 `create_app()` 함수에 `register_error_handlers(application)` 호출을 추가한다.

```python
# app/main.py 수정 부분 (기존 코드에 추가)
from app.error_handlers import register_error_handlers

def create_app(settings: Settings | None = None) -> FastAPI:
    # ... 기존 코드 ...

    # 전역 에러 핸들러 등록 (ADR-008)
    register_error_handlers(application)

    # ... 기존 코드 (라우터 등록, 헬스체크) ...
    return application
```

#### Task 2.4: 단위 테스트 + 통합 테스트 작성

**단위 테스트** (`tests/unit/app/test_error_handlers.py`):
- `_get_status_code()` 함수가 각 예외 클래스에 대해 올바른 HTTP 코드를 반환하는지
  - `CostLimitExceededError` → 429
  - `StorageError` → 502
  - `ExternalServiceError` → 502
  - `PromptfooExecutionError` → 502 (ExternalServiceError 상속)
  - `PromptfooTimeoutError` → 502 (ExternalServiceError 상속)
  - `LLMAPIError` → 502 (ExternalServiceError 상속)
  - `DataGenerationError` → 400
  - `ValidationError` → 400
  - `EvaluationError` → 400
  - `RedTeamError` → 400
  - `OptimizationError` → 400
  - `PipelineError` → 400

**통합 테스트** (`tests/integration/test_error_handlers.py`):
- FastAPI 테스트 앱에 ARFBaseError를 발생시키는 더미 엔드포인트를 만들어, 에러 핸들러가 APIResponse 형식으로 변환하는지 검증
- 응답 본문의 `status`, `data`, `error.code`, `error.message`, `error.details`, `metadata` 필드가 올바른지
- 미처리 Exception이 500 + APIResponse 형식으로 변환되는지
- 각 예외 클래스별 HTTP 상태 코드 검증 (429, 502, 400)

---

### Task 3: core/logging.py — structlog 구조화 로깅 설정 (AC: #3)

**기존 스텁 -> 본격 구현**

`core/logging.py`의 docstring 스텁을 제거하고, architecture.md ADR-008의 로깅 전략을 구현한다.

#### Task 3.1: setup_logging 함수 구현

```python
# core/logging.py
"""structlog 기반 구조화 JSON 로깅 설정.

setup_logging()을 호출하면 전역 structlog 설정이 적용된다.
Settings.log_level에 따라 로그 필터링이 동작한다.
"""

import logging
import logging.handlers
from pathlib import Path

import structlog


def setup_logging(log_level: str = "INFO", log_dir: str = "logs") -> None:
    """structlog 구조화 로깅을 설정한다.

    Args:
        log_level: 로그 필터링 레벨 (DEBUG/INFO/WARNING/ERROR/CRITICAL)
        log_dir: 로그 파일 저장 디렉토리 (기본값: "logs")
    """
    # 로그 디렉토리 생성
    log_path = Path(log_dir)
    log_path.mkdir(parents=True, exist_ok=True)

    # 표준 logging 로그 로테이션 핸들러 설정 (AR-009: 30일 보존)
    file_handler = logging.handlers.TimedRotatingFileHandler(
        filename=log_path / "app.log",
        when="midnight",
        interval=1,
        backupCount=30,  # 30일 보존
        encoding="utf-8",
    )
    file_handler.setLevel(getattr(logging, log_level.upper(), logging.INFO))

    # 콘솔 핸들러
    console_handler = logging.StreamHandler()
    console_handler.setLevel(getattr(logging, log_level.upper(), logging.INFO))

    # 루트 로거 설정
    root_logger = logging.getLogger()
    root_logger.setLevel(getattr(logging, log_level.upper(), logging.INFO))
    # 기존 핸들러 제거 (중복 방지)
    root_logger.handlers.clear()
    root_logger.addHandler(file_handler)
    root_logger.addHandler(console_handler)

    # structlog 설정
    structlog.configure(
        processors=[
            structlog.contextvars.merge_contextvars,
            structlog.processors.add_log_level,
            structlog.processors.TimeStamper(fmt="iso"),
            structlog.processors.StackInfoRenderer(),
            structlog.processors.format_exc_info,
            structlog.processors.JSONRenderer(),
        ],
        wrapper_class=structlog.make_filtering_bound_logger(
            structlog.get_level_from_name(log_level.upper())
        ),
        context_class=dict,
        logger_factory=structlog.PrintLoggerFactory(),
        cache_logger_on_first_use=True,
    )


def get_logger(name: str | None = None) -> structlog.BoundLogger:
    """structlog 로거 인스턴스를 반환한다.

    Args:
        name: 로거 이름 (모듈명 등)

    Returns:
        structlog.BoundLogger 인스턴스
    """
    if name:
        return structlog.get_logger(name)
    return structlog.get_logger()
```

**구현 포인트:**
- `structlog`은 로깅 인프라이므로 `core/`에서 직접 사용 (어댑터 패턴 불필요 — project-context.md 기술 스택 참조)
- `setup_logging()`으로 structlog + 표준 logging 모두 설정
- `TimedRotatingFileHandler`: 매일 자정(`when="midnight"`)에 로테이션, 30일(`backupCount=30`) 보존 (AR-009)
- `structlog.contextvars.merge_contextvars`: 컨텍스트 변수를 로그에 자동 포함 (요청 ID 등 추후 활용)
- `structlog.processors.TimeStamper(fmt="iso")`: ISO 형식 타임스탬프
- `structlog.processors.JSONRenderer()`: JSON 형식 출력
- `structlog.make_filtering_bound_logger()`: 설정된 레벨 이하의 로그를 필터링
- `get_logger()` 헬퍼 함수로 모듈별 로거 생성을 간편화
- `cache_logger_on_first_use=True`: 로거 인스턴스 캐싱으로 성능 최적화

#### Task 3.2: app/main.py에 로깅 초기화 추가

`create_app()` 함수에 `setup_logging()` 호출을 추가한다.

```python
# app/main.py 수정 부분
from core.logging import setup_logging

def create_app(settings: Settings | None = None) -> FastAPI:
    if settings is None:
        settings = get_settings()

    # 구조화 로깅 초기화 (ADR-008)
    setup_logging(log_level=settings.log_level)

    # ... 기존 코드 (FastAPI 생성, CORS, 에러 핸들러, 라우터, 헬스체크) ...
```

#### Task 3.3: 단위 테스트 작성

`tests/unit/core/test_logging.py`에 아래 테스트를 작성한다:

- `setup_logging()` 호출 후 `structlog.get_logger()`가 정상 동작하는지
- JSON 형식 로그 출력 검증 (타임스탬프, 로그 레벨, 메시지 포함)
- 컨텍스트 변수가 로그에 포함되는지 (`structlog.contextvars.bind_contextvars`)
- 로그 레벨 필터링 동작 (DEBUG 레벨 설정 시 DEBUG 로그 출력, INFO 설정 시 DEBUG 미출력)
- `get_logger()` 함수가 BoundLogger를 반환하는지
- `get_logger("some_name")`으로 이름 지정된 로거를 반환하는지
- `TimedRotatingFileHandler`가 설정되고 `backupCount=30`인지 (로그 로테이션 설정 검증)
- 로그 디렉토리가 자동 생성되는지 (`tmp_path` 픽스처 활용)

---

### Task 4: app/main.py 통합 — 에러 핸들러 + 로깅 등록 (AC: #2, #3)

기존 `create_app()` 함수에 Task 2, Task 3의 결과를 통합한다.

```python
# app/main.py — 최종 형태
"""FastAPI 애플리케이션 진입점.

Settings 기반 CORS 설정, 구조화 로깅, 전역 에러 핸들러, 라우터 등록,
헬스체크 엔드포인트를 제공한다.
"""

from typing import Optional

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.router import v1_router
from app.dependencies import get_settings
from app.error_handlers import register_error_handlers
from core.config import Settings
from core.logging import setup_logging


def create_app(settings: Optional[Settings] = None) -> FastAPI:  # noqa: UP045
    """FastAPI 앱 팩토리."""
    if settings is None:
        settings = get_settings()

    # 구조화 로깅 초기화 (ADR-008)
    setup_logging(log_level=settings.log_level)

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

    # 전역 에러 핸들러 등록 (ADR-008)
    register_error_handlers(application)

    # API v1 라우터 등록
    application.include_router(v1_router, prefix="/api/v1")

    @application.get("/health")
    async def health_check() -> dict:
        """헬스체크 엔드포인트."""
        return {"status": "ok"}

    return application
```

**구현 포인트:**
- `setup_logging()`은 FastAPI 앱 생성 **전에** 호출 (앱 초기화 로그도 구조화 로깅으로 캡처)
- `register_error_handlers()`는 라우터 등록 **전에** 호출 (모든 라우터에서 발생하는 예외를 잡을 수 있도록)
- 순서: 로깅 초기화 → 앱 생성 → CORS → 에러 핸들러 → 라우터 → 헬스체크

#### Task 4.1: 기존 테스트 리그레션 확인

`app/main.py` 수정 후 기존 Story 1.1/1.2의 테스트가 모두 통과하는지 확인한다.

```bash
pytest tests/ --cov=app --cov=core --cov=modules --cov-report=term-missing
```

---

## Dev Notes

### 아키텍처 준수 사항

#### ADR-008: 에러 처리 및 로깅 전략

이 Story는 ADR-008의 핵심 구현체이다. architecture.md에 정의된 예외 계층, HTTP 매핑, structlog 설정을 그대로 구현한다.

#### ADR-001: 모듈러 모놀리스 — 의존성 방향

이 Story의 의존성 방향:
```
app/main.py → app/error_handlers.py → core/exceptions.py     (app → core: 허용)
app/main.py → core/logging.py                                  (app → core: 허용)
core/exceptions.py                                              (core 내부: 외부 의존 없음)
core/logging.py → structlog                                     (core: 인프라 라이브러리 직접 사용 허용)
```

#### structlog 어댑터 패턴 적용 여부

structlog은 로깅 **인프라 라이브러리**로, `core/` 계층에서 직접 사용이 허용된다 (project-context.md Section 1 기술 스택 참조). 어댑터 패턴을 적용하는 대상은 비즈니스 로직에 영향을 주는 외부 라이브러리(AutoRAG, RAGAS, Promptfoo, S3)이다. structlog은 이에 해당하지 않는다.

### 기존 스텁 파일 수정 대상

| 파일 | 현재 상태 | 이 Story에서의 변경 |
|------|----------|-------------------|
| `core/exceptions.py` | docstring 스텁 | 예외 클래스 계층 본격 구현 (12개 클래스) |
| `core/logging.py` | docstring 스텁 | setup_logging + get_logger 본격 구현 |
| `app/error_handlers.py` | docstring 스텁 | register_error_handlers + _get_status_code 본격 구현 |
| `app/main.py` | create_app 팩토리 (Story 1.2) | setup_logging + register_error_handlers 호출 추가 |

### 신규 생성 파일

| 파일 | 설명 |
|------|------|
| `tests/unit/core/test_exceptions.py` | 예외 클래스 계층 단위 테스트 |
| `tests/unit/app/test_error_handlers.py` | 에러 핸들러 단위 테스트 (_get_status_code) |
| `tests/unit/core/test_logging.py` | structlog 설정 단위 테스트 |
| `tests/integration/test_error_handlers.py` | 에러 핸들러 통합 테스트 (FastAPI 통합) |

### 예외 클래스 계층 다이어그램

```
Exception
└── ARFBaseError (message, error_code, details)
    │
    ├── DataGenerationError          → HTTP 400
    ├── ValidationError              → HTTP 400
    ├── EvaluationError              → HTTP 400
    ├── RedTeamError                 → HTTP 400
    ├── OptimizationError            → HTTP 400
    ├── PipelineError                → HTTP 400
    │
    ├── StorageError                 → HTTP 502
    ├── ExternalServiceError         → HTTP 502
    │   ├── PromptfooExecutionError  → HTTP 502
    │   ├── PromptfooTimeoutError    → HTTP 502
    │   └── LLMAPIError              → HTTP 502
    │
    └── CostLimitExceededError       → HTTP 429
```

### HTTP 에러 매핑 상세

| 에러 조건 | HTTP 상태 코드 | 의미 |
|-----------|--------------|------|
| `CostLimitExceededError` (비용 초과) | 429 (Too Many Requests) | 비용 상한에 도달하여 더 이상 요청을 처리할 수 없음 |
| `StorageError` (스토리지 실패) | 502 (Bad Gateway) | 외부 스토리지 서비스 장애 |
| `ExternalServiceError` (외부 서비스 실패) | 502 (Bad Gateway) | 외부 서비스(LLM, AutoRAG, Promptfoo 등) 장애 |
| 기타 `ARFBaseError` (비즈니스 에러) | 400 (Bad Request) | 잘못된 요청 또는 비즈니스 규칙 위반 |
| 미처리 `Exception` | 500 (Internal Server Error) | 예기치 않은 서버 내부 오류 |

### 로그 레벨 사용 가이드라인

architecture.md ADR-008에서 정의한 레벨별 사용 케이스:

| 로그 레벨 | 사용 케이스 |
|----------|-----------|
| DEBUG | 외부 라이브러리 호출 상세, 데이터 변환 중간 결과 |
| INFO | 작업 시작/완료, 파이프라인 상태 전환, API 요청/응답 |
| WARNING | 재시도 발생, 비용 임계치 접근, 외부 서비스 응답 지연 |
| ERROR | 작업 실패, 외부 서비스 오류, 데이터 무결성 위반 |
| CRITICAL | 시스템 장애, DB 연결 불가, 스토리지 접근 불가 |

### fatal_implications 체크리스트

이 Story에서 위반 가능성이 있는 항목과 방지 방법:

| # | 규칙 | 이 Story에서의 적용 | 위반 위험 |
|---|------|-------------------|----------|
| 1 | modules/에서 외부 라이브러리 직접 import 금지 | modules/ 수정 없음 | 없음 |
| 2 | 모듈 간 직접 import 금지 | 모듈 간 통신 없음 | 없음 |
| 3 | 내부 스키마 없이 외부 데이터 형식 전달 금지 | 에러 응답이 APIResponse 형식 | 없음 |
| 4 | Celery 작업에 대용량 데이터 직접 전달 금지 | Celery 수정 없음 | 없음 |
| 5 | ARFBaseError 계층 사용하지 않는 예외 처리 금지 | 이 Story에서 ARFBaseError 계층을 구현. 전역 핸들러가 이 계층을 기반으로 동작 | **핵심 구현 대상** |
| 6 | LLMCostTracker 없이 LLM API 호출 금지 | LLM API 호출 없음 | 없음 |
| 7 | Mock으로 내부 모듈 테스트 금지 | 모든 테스트에서 실제 예외 인스턴스 사용. Mock 불필요 | **주의**: 에러 핸들러 통합 테스트에서 Mock 사용 금지, 실제 예외를 raise해야 함 |
| 8 | MinIO Python SDK(minio 패키지) 사용 금지 | 스토리지 접근 없음 | 없음 |
| 9 | Streamlit에서 DB/S3 직접 접근 금지 | Streamlit 수정 없음 | 없음 |
| 10 | 테스트 없이 코드 커밋 금지 | TDD 필수. 모든 Task에 테스트 포함 | **필수 준수** |

### 테스트 전략

#### TDD 순서 (red → green → refactor)

**Task 1 (exceptions):**
1. RED: ARFBaseError 생성/상속 테스트 작성 → 실패
2. GREEN: 예외 클래스 계층 구현 → 통과
3. REFACTOR: 불필요한 코드 정리

**Task 2 (error_handlers):**
1. RED: _get_status_code 테스트 + 통합 테스트 작성 → 실패
2. GREEN: register_error_handlers + _get_status_code 구현 → 통과
3. REFACTOR: 매핑 로직 정리

**Task 3 (logging):**
1. RED: setup_logging/get_logger 테스트 작성 → 실패
2. GREEN: structlog 설정 구현 → 통과
3. REFACTOR: 설정 정리

#### Mock 사용 범위

이 Story에서는 외부 서비스를 호출하지 않으므로 Mock이 필요하지 않다. 모든 테스트에서 실제 객체를 사용한다.

- 예외: 실제 `ARFBaseError` / 하위 예외 인스턴스 생성
- 에러 핸들러: FastAPI TestClient로 실제 HTTP 요청 전송
- 로깅: 실제 structlog 설정 후 로그 출력 캡처 (`capsys` 또는 `capfd` 픽스처)
- 로그 파일: `tmp_path` 픽스처로 임시 디렉토리에 파일 핸들러 생성

### Project Structure Notes

#### 이 Story에서의 디렉토리 구조 변경

```
core/
├── exceptions.py          ← 스텁 → 예외 클래스 계층 (12개 클래스)
└── logging.py             ← 스텁 → setup_logging + get_logger

app/
├── error_handlers.py      ← 스텁 → register_error_handlers + _get_status_code
└── main.py                ← setup_logging + register_error_handlers 호출 추가

tests/
├── unit/
│   ├── core/
│   │   ├── test_exceptions.py       ← 신규 생성
│   │   └── test_logging.py          ← 신규 생성
│   └── app/
│       └── test_error_handlers.py   ← 신규 생성
└── integration/
    └── test_error_handlers.py       ← 신규 생성
```

### Story 1.2와의 연관

- **APIResponse 형식**: Story 1.2에서 구현된 `core/schemas/response.py`의 `APIResponse` / `ErrorDetail` 모델과 동일한 JSON 구조를 에러 핸들러에서 사용한다. 단, 에러 핸들러는 `JSONResponse`로 직접 반환하므로 Pydantic 직렬화를 거치지 않는다 (성능 + 단순성).
- **Settings.log_level**: Story 1.2에서 구현된 `core/config.py`의 `Settings.log_level` 필드를 `setup_logging()`의 인자로 전달한다.
- **create_app 팩토리**: Story 1.2에서 구현된 `app/main.py`의 `create_app()` 패턴을 확장한다 (로깅 + 에러 핸들러 추가).
- **tests/conftest.py**: Story 1.2에서 구현된 `test_settings`, `client` 픽스처를 그대로 활용한다.

### 이 Story의 범위와 후속 Story 관계

| 이 Story에서 하는 것 | 하지 않는 것 (후속 Story) |
|---------------------|-------------------------|
| ARFBaseError 예외 계층 정의 | 내부 스키마 정의 (1.4) |
| 전역 에러 핸들러 구현 | DB 연결 및 마이그레이션 (1.5) |
| structlog 구조화 로깅 설정 | S3 어댑터 구현 (1.6) |
| 로그 로테이션 (30일) 설정 | Celery 큐 라우팅/재시도 (1.7) |
| create_app에 로깅/에러 핸들러 통합 | LLM 비용 추적 미들웨어 (1.8) |

### References

| 문서 | 경로 | 참조 섹션 |
|------|------|----------|
| architecture.md | `_bmad-output/planning-artifacts/architecture.md` | ADR-008 (에러 처리 및 로깅 전략): 예외 클래스 계층, HTTP 매핑, structlog 설정, 로그 레벨 사용 케이스 (lines 889-1036) |
| project-context.md | `_bmad-output/project-context.md` | Section 2.5 (에러 처리 계층), Section 2.6 (구조화 로깅), Section 3.3 (서비스 에러 핸들링 패턴) |
| prd.md | `_bmad-output/planning-artifacts/prd.md` | AR-006, AR-007, AR-009의 원천 요구사항 |
| epics.md | `_bmad-output/planning-artifacts/epics.md` | Story 1.3 AC (lines 204-229) |
| CLAUDE.md | `CLAUDE.md` (프로젝트 루트) | critical_rules, fatal_implications (#5 특히 관련), patterns (에러 응답 형식) |
| Story 1.1 | `_bmad-output/implementation-artifacts/1-1-project-skeleton.md` | 스텁 파일 목록 (exceptions.py, logging.py, error_handlers.py) |
| Story 1.2 | `_bmad-output/implementation-artifacts/1-2-settings-and-fastapi-init.md` | APIResponse 모델, Settings.log_level, create_app 팩토리, tests/conftest.py 픽스처 |

---

## Dev Agent Record

### Agent Model Used

{{agent_model_name_version}}

### Debug Log References

### Completion Notes List

### File List
