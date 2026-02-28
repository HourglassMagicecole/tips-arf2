# Story 1.8: LLM API 비용 추적 미들웨어 및 성능 계측 유틸리티

Status: done

## Story

As a 개발자,
I want LLM API 호출 비용을 추적하고 시스템 처리 시간을 LLM 호출 시간과 분리하여 측정할 수 있기를,
So that 비용을 모니터링하고 NFR 성능 기준을 정확히 측정할 수 있다.

## Acceptance Criteria (AC)

### AC-1: LLMCostTracker 클래스 구현

**Given** LLM 비용 추적 수단이 없을 때
**When** `core/middleware/cost_tracker.py`에 `LLMCostTracker`를 구현하면
**Then** `track_call(module, operation, provider, model, input_tokens, output_tokens, pipeline_run_id: UUID | None = None)` 메서드로 비용을 기록할 수 있다
**And** `track_call`은 `async` 메서드이며 DB에 `LLMCostRecord`를 저장한다
**And** 호출 시 structlog을 통해 `llm_api_call` 이벤트가 구조화된 JSON으로 출력된다

### AC-2: 모델별 토큰 비용 테이블 기반 비용 추정

**Given** LLMCostTracker가 구현되었을 때
**When** `track_call` 메서드가 호출되면
**Then** 비용 추정은 클래스 속성 `COST_PER_1K_TOKENS` 딕셔너리를 기반으로 계산된다
**And** 주요 모델(gpt-4o, gpt-4o-mini, claude-3-5-sonnet, claude-3-haiku)의 input/output 토큰당 비용이 정의되어 있다
**And** 등록되지 않은 모델은 기본 비용(fallback)으로 계산된다
**And** 비용 계산 공식: `(input_tokens / 1000) * input_rate + (output_tokens / 1000) * output_rate`

### AC-3: 비용 상한 검사 (check_budget)

**Given** LLMCostTracker가 구현되었을 때
**When** `check_budget(pipeline_run_id, limit_usd)` 메서드를 호출하면
**Then** 해당 `pipeline_run_id`의 누적 비용을 DB에서 조회한다
**And** 누적 비용이 `limit_usd` 이상이면 `CostLimitExceededError` 예외가 발생한다
**And** 예외의 `error_code`는 `"COST_LIMIT_EXCEEDED"`이다
**And** 예외의 `details`에 `total_cost`와 `limit` 값이 포함된다
**And** 상한 미초과 시 `True`를 반환한다

### AC-4: llm_cost_tracking 테이블 (ORM 모델 + 마이그레이션)

**Given** `llm_cost_tracking` 테이블이 없을 때
**When** `core/models/cost.py`와 Alembic 마이그레이션을 생성하면
**Then** `LLMCostRecord` ORM 모델이 `Base`, `TimestampMixin`을 상속하여 정의된다
**And** 테이블 이름은 `llm_cost_tracking`이다
**And** 컬럼: `id` (UUID PK), `pipeline_run_id` (UUID, nullable), `module` (String, not null), `operation` (String, not null), `provider` (String, not null), `model` (String, not null), `input_tokens` (Integer, not null), `output_tokens` (Integer, not null), `estimated_cost_usd` (Float, not null), `created_at`, `updated_at` (TimestampMixin 상속)
**And** `pipeline_run_id`는 향후 `pipeline_runs.id`에 FK로 연결될 예정이나, 현 단계(Epic 1)에서는 `pipeline_runs` 테이블이 미구현이므로 FK 제약 없이 UUID 컬럼으로 생성한다
**And** Alembic 마이그레이션 파일이 `alembic/versions/002_create_llm_cost_tracking_table.py`로 생성된다
**And** 데이터 보존 정책: LLM 비용 기록은 1년 보존 (docstring에 명시)

### AC-5: 성능 계측 컨텍스트 매니저 (measure_time)

**Given** NFR 성능 계측 수단이 없을 때
**When** `core/middleware/performance.py`에 `measure_time` 컨텍스트 매니저를 구현하면
**Then** `async with measure_time("operation_name") as timer:` 형태로 사용할 수 있다
**And** 블록 종료 시 경과 시간(초)이 `timer.elapsed` 속성에 기록된다
**And** structlog을 통해 `performance_measurement` 이벤트가 JSON으로 출력된다
**And** 로그에 `operation`, `elapsed_seconds`, `category` (system/llm) 필드가 포함된다

### AC-6: 성능 계측 데코레이터 (measure_performance)

**Given** 성능 계측 유틸리티가 구현되었을 때
**When** `@measure_performance(operation="operation_name", category="system")` 데코레이터를 함수에 적용하면
**Then** 해당 함수 실행 시간이 자동으로 측정되어 structlog으로 기록된다
**And** 동기 함수와 비동기 함수 모두 지원한다
**And** category 파라미터로 `"system"` 또는 `"llm"`을 구분하여 NFR 성능 기준 측정에 활용한다
**And** 기록된 시간이 structlog을 통해 구조화된 JSON으로 출력된다

**커버하는 요구사항:** AR-008, AR-015, 보류사항 #3(LLM API 호출 시간 제외), 보류사항 #6(NFR 성능 계측)

---

## Tasks / Subtasks

### Task 1: LLMCostRecord ORM 모델 생성 (AC: #4)

- [x] Task 1.1: `core/models/cost.py` 생성
  - `LLMCostRecord` 클래스: `TimestampMixin`, `Base` 상속
  - `__tablename__ = "llm_cost_tracking"`
  - 컬럼: `pipeline_run_id` (Uuid, nullable=True), `module` (String(50), nullable=False), `operation` (String(100), nullable=False), `provider` (String(50), nullable=False), `model` (String(100), nullable=False), `input_tokens` (Integer, nullable=False), `output_tokens` (Integer, nullable=False), `estimated_cost_usd` (Float, nullable=False)
  - `id`, `created_at`, `updated_at`는 TimestampMixin에서 상속
  - docstring에 데이터 보존 정책(1년) 명시
  - docstring에 FK 보류 사유 명시: `pipeline_run_id`는 `pipeline_runs` 테이블이 Epic 5에서 구현되면 FK 제약 추가 예정
  - `__repr__` 메서드 구현

- [x] Task 1.2: `core/models/__init__.py` 업데이트
  - `LLMCostRecord` import 및 `__all__` 추가

- [x] Task 1.3: Alembic 마이그레이션 파일 생성
  - `alembic/versions/002_create_llm_cost_tracking_table.py`
  - `upgrade()`: `llm_cost_tracking` 테이블 생성 (기존 001 패턴 참조)
  - `downgrade()`: `op.drop_table("llm_cost_tracking")`
  - `down_revision = "001"` (001 마이그레이션에 의존)
  - `pipeline_run_id`에 인덱스 추가 (check_budget 쿼리 성능)

---

### Task 2: CostLimitExceededError 확인 (AC: #3)

- [x] Task 2.1: `core/exceptions.py`에 `CostLimitExceededError`가 이미 존재하는지 확인
  - **이미 존재함**: `CostLimitExceededError(ARFBaseError)` → HTTP 429 매핑 완료
  - 추가 작업 불필요. error_handlers.py에서도 이미 처리 중

---

### Task 3: LLMCostTracker 구현 (AC: #1, #2, #3)

- [x] Task 3.1: `core/middleware/cost_tracker.py` 구현
  - `LLMCostTracker` 클래스
  - 생성자: `__init__(self, session_factory: async_sessionmaker)`로 DB 세션 팩토리 주입
  - `COST_PER_1K_TOKENS` 클래스 속성 (모델별 input/output 비용 딕셔너리)
  - `_DEFAULT_COST` 클래스 속성 (미등록 모델용 기본 비용)
  - `_estimate_cost(model, input_tokens, output_tokens) -> float` private 메서드
  - `async track_call(module, operation, provider, model, input_tokens, output_tokens, pipeline_run_id: UUID | None = None) -> LLMCostRecord` 메서드
  - `async check_budget(pipeline_run_id: UUID, limit_usd: float) -> bool` 메서드
  - `async _save_record(record) -> None` private 메서드
  - `async _get_total_cost(pipeline_run_id) -> float` private 메서드

- [x] Task 3.2: `core/middleware/__init__.py` 업데이트
  - `LLMCostTracker` import 및 `__all__` 추가

---

### Task 4: 성능 계측 유틸리티 구현 (AC: #5, #6)

- [x] Task 4.1: `core/middleware/performance.py` 생성
  - `TimerResult` 데이터 클래스 (elapsed 속성)
  - `measure_time(operation, category="system")` — async 컨텍스트 매니저
    - `time.perf_counter()` 기반 경과 시간 측정
    - 블록 종료 시 structlog으로 `performance_measurement` 이벤트 출력
  - `measure_performance(operation, category="system")` — 함수 데코레이터
    - 동기/비동기 함수 모두 지원 (`asyncio.iscoroutinefunction` 판별)
    - 내부에서 `measure_time` 컨텍스트 매니저 활용

- [x] Task 4.2: `core/middleware/__init__.py` 추가 업데이트
  - `measure_time`, `measure_performance` import 및 `__all__` 추가

---

### Task 5: 단위 테스트 — LLMCostRecord ORM 모델 (AC: #4)

- [x] Task 5.1: `tests/unit/core/test_cost_model.py` 생성
  - `LLMCostRecord` 인스턴스 생성 테스트 (필수 필드 확인)
  - `__tablename__` 이 `"llm_cost_tracking"` 인지 검증
  - `__repr__` 출력 형식 검증
  - 컬럼 타입/nullable 검증
  - `pipeline_run_id`가 nullable인지 검증
  - `TimestampMixin` 상속 확인 (id, created_at, updated_at 컬럼 존재)

---

### Task 6: 단위 테스트 — LLMCostTracker (AC: #1, #2, #3)

- [x] Task 6.1: `tests/unit/core/test_cost_tracker.py` 생성
  - **비용 추정 테스트** (`_estimate_cost`):
    - 등록된 모델(gpt-4o) 비용 계산 정확성 검증
    - 등록된 모델(gpt-4o-mini) 비용 계산 정확성 검증
    - 등록된 모델(claude-3-5-sonnet) 비용 계산 정확성 검증
    - 미등록 모델 → 기본 비용(fallback) 적용 검증
    - input_tokens=0, output_tokens=0 → 비용 0 검증
  - **track_call 테스트**:
    - 정상 호출 시 LLMCostRecord 반환 검증
    - DB 저장 호출 검증 (session.add, session.commit mock)
    - structlog `llm_api_call` 이벤트 출력 검증
    - pipeline_run_id=None 허용 검증
    - pipeline_run_id 지정 시 레코드에 포함 검증
  - **check_budget 테스트**:
    - 누적 비용 < limit → True 반환 검증
    - 누적 비용 >= limit → CostLimitExceededError 발생 검증
    - 예외의 error_code, details 필드 검증
    - pipeline_run_id에 레코드 없을 때 → 누적 비용 0, True 반환

---

### Task 7: 단위 테스트 — 성능 계측 유틸리티 (AC: #5, #6)

- [x] Task 7.1: `tests/unit/core/test_performance.py` 생성
  - **measure_time 컨텍스트 매니저 테스트**:
    - 경과 시간이 양수인지 검증
    - `timer.elapsed` 속성 존재 검증
    - structlog `performance_measurement` 이벤트 출력 검증
    - 이벤트에 `operation`, `elapsed_seconds`, `category` 필드 포함 검증
    - category 기본값 `"system"` 검증
    - category `"llm"` 지정 시 올바르게 기록 검증
  - **measure_performance 데코레이터 테스트**:
    - 동기 함수에 적용 시 정상 동작 검증
    - 비동기 함수에 적용 시 정상 동작 검증
    - 함수 반환값이 데코레이터에 의해 변경되지 않는지 검증
    - structlog 이벤트 출력 검증
    - 예외 발생 시에도 시간 측정이 기록되는지 검증

---

### Task 8: DI 배선 검증 테스트 (AC: #1~#6)

- [x] Task 8.1: `tests/unit/core/test_cost_tracker.py`에 DI 배선 테스트 추가
  - `LLMCostTracker(session_factory)` 생성 시 session_factory가 올바르게 주입되는지 검증
  - session_factory를 통해 실제 세션 생성 가능한지 검증

---

### Task 9: 전체 품질 검사 (AC: #1~#6)

- [x] Task 9.1: 린트 + 포매팅 검사
  ```bash
  black .
  ruff check .
  ```

- [x] Task 9.2: 전체 테스트 + 커버리지 실행
  ```bash
  pytest --cov=app --cov=core --cov=modules --cov-report=term-missing
  ```
  - 기존 Story 1.1~1.7 테스트 리그레션 없음 확인
  - 커버리지 80% 이상 유지 확인

---

## Dev Notes

### 아키텍처 준수 사항

#### ADR-008: 에러 처리 및 로깅 전략

이 Story는 ADR-008에서 정의된 LLM 비용 추적 미들웨어의 핵심 구현이다.

**ADR-008 핵심 결정사항 (이 Story 관련):**
1. LLM API 호출 비용을 `LLMCostTracker` 미들웨어를 통해 추적한다
2. 비용 기록은 `llm_cost_tracking` PostgreSQL 테이블에 저장한다 (1년 보존)
3. 파이프라인별 비용 상한 검사 (`check_budget`)
4. 비용 상한 초과 시 `CostLimitExceededError` 예외 발생 → HTTP 429
5. 성능 계측: LLM API 호출 시간과 시스템 처리 시간을 분리 측정

#### ADR-001: 모듈러 모놀리스 — 의존성 방향

이 Story의 의존성:
```
core/middleware/cost_tracker.py  ← core/models/cost.py (동일 계층 내)
                                 ← core/exceptions.py (동일 계층 내)
                                 ← core/database.py (동일 계층 내)
                                 ← structlog (외부 라이브러리, core 내에서만)

core/middleware/performance.py   ← structlog (외부 라이브러리, core 내에서만)
                                 ← time (표준 라이브러리)
                                 ← asyncio (표준 라이브러리)
```

의존성 방향: 모두 `core/` 내부에 위치하며, 향후 `modules/`에서 import하여 사용 (정방향 `modules → core`).

#### fatal_implications 체크

| # | 규칙 | 이 Story에서의 적용 | 위반 위험 |
|---|------|-------------------|----------|
| 1 | modules/에서 외부 라이브러리 직접 import 금지 | 이 Story는 core/ 내부만 변경. modules/ 미터치 | 없음 |
| 2 | 모듈 간 직접 import 금지 | core/ 내부 코드만. 모듈 간 참조 없음 | 없음 |
| 3 | 내부 스키마 없이 외부 데이터 전달 금지 | DB ↔ 비즈니스 로직 간 ORM 모델 사용 | 없음 |
| 4 | Celery 작업에 대용량 데이터 직접 전달 금지 | Celery 미관련 | 없음 |
| 5 | ARFBaseError 계층 사용하지 않는 예외 처리 금지 | `CostLimitExceededError` 이미 정의됨. 이를 사용 | 없음 |
| 6 | LLMCostTracker 없이 LLM API 호출 금지 | **이 Story에서 LLMCostTracker를 구현** — 향후 M1/M2/M3에서 반드시 사용 | **핵심 — 이 Story의 존재 이유** |
| 7 | Mock으로 내부 모듈 테스트 금지 | DB 세션만 Mock (외부 서비스). LLMCostTracker 내부 로직은 실제 객체로 테스트 | 낮음 |
| 8 | MinIO Python SDK 사용 금지 | S3/MinIO 미사용 | 없음 |
| 9 | Streamlit에서 DB/S3 직접 접근 금지 | 프론트엔드 미관련 | 없음 |
| 10 | 테스트 없이 코드 커밋 금지 | TDD 필수 | **필수 준수** |

### 기존 코드 패턴 참조

#### 1. ORM 모델 패턴 — `core/models/experiment.py`

```python
from sqlalchemy import String, Text
from sqlalchemy.orm import Mapped, mapped_column

from core.models.base import Base, TimestampMixin


class Experiment(TimestampMixin, Base):
    """실험 메타데이터 ORM 모델.

    Data retention policy: indefinite preservation, no automatic deletion (ADR-008).
    """

    __tablename__ = "experiments"

    name: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(50), nullable=False, default="created")

    def __repr__(self) -> str:
        return f"<Experiment(id={self.id!r}, name={self.name!r}, status={self.status!r})>"
```

`LLMCostRecord`도 이 패턴을 따른다. `TimestampMixin`으로 `id` (UUID PK), `created_at`, `updated_at`을 상속받는다.

#### 2. 예외 계층 — `core/exceptions.py`

`CostLimitExceededError(ARFBaseError)`가 이미 정의되어 있다 (line 95-96). HTTP 429로 매핑된다 (`app/error_handlers.py` line 30-31).

```python
class CostLimitExceededError(ARFBaseError):
    """LLM API 비용 상한 초과."""
```

#### 3. structlog 로깅 — `core/logging.py`

`get_logger(name)` 함수로 structlog 로거를 가져온다. JSON 형식 출력이 기본이다.

```python
from core.logging import get_logger
logger = get_logger(__name__)
```

#### 4. DB 세션 — `core/database.py`

`get_session_factory()` → `async_sessionmaker[AsyncSession]` 반환. `LLMCostTracker` 생성자에 이 팩토리를 주입한다.

#### 5. Alembic 마이그레이션 — `alembic/versions/001_create_experiments_table.py`

기존 마이그레이션 패턴을 따라 `002_create_llm_cost_tracking_table.py`를 작성한다. `down_revision = "001"`.

#### 6. models/__init__.py 패턴

```python
from core.models.base import Base, TimestampMixin
from core.models.experiment import Experiment

__all__ = ["Base", "TimestampMixin", "Experiment"]
```

`LLMCostRecord`를 여기에 추가한다.

### 기술 구현 가이드

#### LLMCostTracker 생성자 및 DI

```python
from sqlalchemy.ext.asyncio import async_sessionmaker, AsyncSession

class LLMCostTracker:
    def __init__(self, session_factory: async_sessionmaker[AsyncSession]) -> None:
        self._session_factory = session_factory
```

FastAPI에서 DI로 주입할 때:
```python
# app/dependencies.py (향후 Story에서 연결)
def get_cost_tracker() -> LLMCostTracker:
    return LLMCostTracker(session_factory=get_session_factory())
```

#### 모델별 토큰 비용 테이블

architecture.md의 코드와 최신 LLM 가격 정보를 기반으로 비용 테이블을 정의한다. 가격은 1K 토큰당 USD:

```python
COST_PER_1K_TOKENS: dict[str, dict[str, float]] = {
    # OpenAI
    "gpt-4o": {"input": 0.0025, "output": 0.01},
    "gpt-4o-mini": {"input": 0.00015, "output": 0.0006},
    # Anthropic
    "claude-3-5-sonnet": {"input": 0.003, "output": 0.015},
    "claude-3-haiku": {"input": 0.001, "output": 0.005},
}

_DEFAULT_COST: dict[str, float] = {"input": 0.003, "output": 0.015}
```

**설계 결정**: 비용 테이블은 클래스 속성으로 하드코딩한다. 이유:
1. 현 단계에서는 DB/config로 관리할 필요 없음 (모델 수가 제한적)
2. 가격 변경 시 코드 수정 + 배포로 반영 (운영 단순화)
3. 향후 Settings 또는 DB 관리로 전환 가능 (인터페이스 변경 없음)

#### 비용 추정 로직

```python
def _estimate_cost(self, model: str, input_tokens: int, output_tokens: int) -> float:
    rates = self.COST_PER_1K_TOKENS.get(model, self._DEFAULT_COST)
    input_cost = (input_tokens / 1000) * rates["input"]
    output_cost = (output_tokens / 1000) * rates["output"]
    return round(input_cost + output_cost, 6)
```

`round(, 6)` — USD 소수점 6자리까지 (마이크로 달러 정밀도).

#### track_call 구현

```python
from uuid import UUID

async def track_call(
    self,
    module: str,
    operation: str,
    provider: str,
    model: str,
    input_tokens: int,
    output_tokens: int,
    pipeline_run_id: UUID | None = None,
) -> LLMCostRecord:
    cost = self._estimate_cost(model, input_tokens, output_tokens)
    record = LLMCostRecord(
        module=module,
        operation=operation,
        provider=provider,
        model=model,
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        estimated_cost_usd=cost,
        pipeline_run_id=pipeline_run_id,
    )
    await self._save_record(record)
    logger.info(
        "llm_api_call",
        module=module,
        operation=operation,
        model=model,
        tokens=input_tokens + output_tokens,
        cost_usd=cost,
    )
    return record
```

#### check_budget 구현

```python
async def check_budget(self, pipeline_run_id: UUID, limit_usd: float) -> bool:
    total = await self._get_total_cost(pipeline_run_id)
    if total >= limit_usd:
        raise CostLimitExceededError(
            message=f"LLM 비용 상한 초과: ${total:.2f} / ${limit_usd:.2f}",
            error_code="COST_LIMIT_EXCEEDED",
            details={"total_cost": total, "limit": limit_usd},
        )
    return True
```

#### _get_total_cost 구현

```python
async def _get_total_cost(self, pipeline_run_id: UUID) -> float:
    async with self._session_factory() as session:
        result = await session.execute(
            select(func.coalesce(func.sum(LLMCostRecord.estimated_cost_usd), 0.0))
            .where(LLMCostRecord.pipeline_run_id == pipeline_run_id)
        )
        return float(result.scalar_one())
```

#### 성능 계측 — 컨텍스트 매니저

```python
import time
from contextlib import asynccontextmanager
from dataclasses import dataclass, field

@dataclass
class TimerResult:
    """성능 계측 결과."""
    operation: str
    category: str
    elapsed: float = field(default=0.0)

@asynccontextmanager
async def measure_time(operation: str, category: str = "system"):
    timer = TimerResult(operation=operation, category=category)
    start = time.perf_counter()
    try:
        yield timer
    finally:
        timer.elapsed = time.perf_counter() - start
        logger.info(
            "performance_measurement",
            operation=operation,
            elapsed_seconds=round(timer.elapsed, 4),
            category=category,
        )
```

#### 성능 계측 — 데코레이터

```python
import asyncio
import functools

def measure_performance(operation: str, category: str = "system"):
    def decorator(func):
        if asyncio.iscoroutinefunction(func):
            @functools.wraps(func)
            async def async_wrapper(*args, **kwargs):
                async with measure_time(operation, category):
                    return await func(*args, **kwargs)
            return async_wrapper
        else:
            @functools.wraps(func)
            def sync_wrapper(*args, **kwargs):
                start = time.perf_counter()
                try:
                    result = func(*args, **kwargs)
                    return result
                finally:
                    elapsed = time.perf_counter() - start
                    logger.info(
                        "performance_measurement",
                        operation=operation,
                        elapsed_seconds=round(elapsed, 4),
                        category=category,
                    )
            return sync_wrapper
    return decorator
```

**설계 결정**: 동기 함수용 래퍼에서는 `measure_time` (async context manager)을 사용할 수 없으므로, 직접 `time.perf_counter()`를 사용한다.

### 테스트 전략

#### TDD 순서 (red -> green -> refactor)

**Phase 1: ORM 모델 (Task 5 → Task 1)**
1. RED: `test_cost_model.py` — LLMCostRecord 인스턴스 생성 테스트 → 실패 (cost.py 미존재)
2. GREEN: `core/models/cost.py` 구현 → 통과
3. REFACTOR: docstring 보강, __repr__ 정리

**Phase 2: LLMCostTracker (Task 6 → Task 3)**
1. RED: `test_cost_tracker.py` — 비용 추정, track_call, check_budget 테스트 → 실패
2. GREEN: `core/middleware/cost_tracker.py` 구현 → 통과
3. REFACTOR: 공통 로직 추출, 에러 메시지 정리

**Phase 3: 성능 계측 (Task 7 → Task 4)**
1. RED: `test_performance.py` — measure_time, measure_performance 테스트 → 실패
2. GREEN: `core/middleware/performance.py` 구현 → 통과
3. REFACTOR: 공통 로직 정리

#### Mock 사용 범위

| 대상 | Mock 허용 여부 | 이유 |
|------|-------------|------|
| DB 세션 (AsyncSession) | **허용** | 외부 서비스 (DB 접근). 단위 테스트에서 실제 DB 불필요 |
| async_sessionmaker | **허용** | 외부 서비스 (DB 접근) |
| structlog 로거 | **허용** | 로그 출력 검증용. 외부 라이브러리 |
| LLMCostTracker 내부 메서드 | **금지** | 내부 모듈. 실제 로직으로 테스트 |
| LLMCostRecord ORM | **금지** | 내부 모듈. 실제 인스턴스로 검증 |
| time.perf_counter | **허용** | 표준 라이브러리. 시간 제어를 위해 제한적 사용 가능 |

#### DI 배선 검증 테스트

```python
def test_cost_tracker_accepts_session_factory():
    """LLMCostTracker가 session_factory를 주입받아 생성되는지 검증."""
    mock_factory = MagicMock(spec=async_sessionmaker)
    tracker = LLMCostTracker(session_factory=mock_factory)
    assert tracker._session_factory is mock_factory
```

### Project Structure Notes

#### 이 Story에서의 디렉토리 구조 변경

```
core/
├── models/
│   ├── __init__.py              <- 업데이트 (LLMCostRecord 추가)
│   └── cost.py                  <- 신규 생성
├── middleware/
│   ├── __init__.py              <- 업데이트 (LLMCostTracker, measure_time, measure_performance 추가)
│   ├── cost_tracker.py          <- 신규 생성
│   └── performance.py           <- 신규 생성

alembic/versions/
└── 002_create_llm_cost_tracking_table.py  <- 신규 생성

tests/unit/core/
├── test_cost_model.py           <- 신규 생성
├── test_cost_tracker.py         <- 신규 생성
└── test_performance.py          <- 신규 생성
```

#### 기존 프로젝트 구조와의 정합성

- architecture.md 디렉토리 구조에서 `core/middleware/cost_tracker.py`를 명시 (line 1354)
- project-context.md Section 2.7 (LLM API 비용 추적)과 일치
- project-context.md Section 2.8 (성능 계측 필수)과 일치
- `core/models/cost.py`는 project-context.md Section 6 디렉토리 구조에 명시 (line 307)

### 이 Story의 범위와 후속 Story 관계

| 이 Story에서 하는 것 | 하지 않는 것 (후속 Story) |
|---------------------|-------------------------|
| LLMCostTracker 클래스 구현 | FastAPI DI 연결 (`app/dependencies.py`에서 제공) — Epic 2+ |
| LLMCostRecord ORM 모델 + 마이그레이션 | 실제 LLM API 호출에서 track_call 사용 — Epic 2 (M1) |
| 비용 상한 검사 (check_budget) | 파이프라인에서 check_budget 호출 — Epic 5 |
| 성능 계측 컨텍스트 매니저/데코레이터 | 실제 서비스 메서드에 데코레이터 적용 — Epic 2, 3, 4 |
| CostLimitExceededError 사용 | 이미 정의됨 (Story 1.3에서 구현 완료) |
| structlog 기반 로깅 | 이미 설정됨 (Story 1.3에서 구현 완료) |

### 설계 결정 사항

1. **LLMCostTracker에 session_factory DI**: Settings 대신 session_factory를 생성자에 주입한다. core → app 역참조를 방지하고, 테스트에서 mock 주입이 용이하다.

2. **비용 테이블 하드코딩**: 현 단계에서 모델 수가 제한적(4개)이므로 클래스 속성으로 관리한다. 향후 필요시 DB/config로 전환 가능하며 인터페이스 변경이 없다.

3. **미등록 모델 기본 비용**: `COST_PER_1K_TOKENS`에 없는 모델은 `_DEFAULT_COST`(중간 수준 가격)를 적용한다. 비용 추적 누락을 방지하기 위해 에러 대신 fallback을 선택했다.

4. **성능 계측 파일 분리**: `cost_tracker.py`와 `performance.py`를 별도 파일로 분리한다. 비용 추적은 DB 의존성이 있지만, 성능 계측은 순수 시간 측정이므로 의존성이 다르다.

5. **pipeline_run_id nullable**: 파이프라인 외부에서 단독 LLM 호출(예: 설정 테스트)도 비용을 추적해야 하므로, `pipeline_run_id`를 nullable로 설정한다.

6. **round(, 6) 정밀도**: USD 소수점 6자리(마이크로 달러)로 반올림한다. 소수의 토큰 사용 시에도 비용이 0으로 반올림되지 않도록 한다.

7. **measure_time은 async 전용**: 프로젝트의 서비스 레이어가 대부분 async이므로 async context manager로 구현한다. 동기 함수는 `measure_performance` 데코레이터가 내부적으로 `time.perf_counter()`를 직접 사용한다.

8. **check_budget에서 pipeline_run_id는 UUID 타입**: 기존 PipelineStatus.pipeline_run_id와 동일한 UUID 타입 사용. SQLAlchemy Uuid 컬럼과 직접 매핑된다.

9. **pipeline_run_id FK 보류**: `pipeline_runs` 테이블이 Epic 5에서 구현 예정. 현 단계에서는 FK 없이 UUID로만 저장. Epic 5 완료 시 Alembic 마이그레이션으로 FK 추가.

### References

| 문서 | 경로 | 참조 섹션 |
|------|------|----------|
| architecture.md | `_bmad-output/planning-artifacts/architecture.md` | ADR-008 (line 889-1111): 에러 처리 및 로깅 전략, LLM 비용 추적 미들웨어 코드 패턴 (line 1037-1098), 데이터 보존 정책 (line 1100-1110) |
| project-context.md | `_bmad-output/project-context.md` | Section 2.5 (에러 처리 계층: CostLimitExceededError), Section 2.7 (LLM API 비용 추적), Section 2.8 (성능 계측 필수), Section 7.2 (llm_cost_tracking 테이블) |
| epics.md | `_bmad-output/planning-artifacts/epics.md` | Story 1.8 AC (lines 331-357), AR-008 (line 84), AR-015 (line 91) |
| CLAUDE.md | `CLAUDE.md` (프로젝트 루트) | critical_rules (LLM cost tracking), fatal_implications (#6: LLMCostTracker 없이 LLM API 호출 금지) |
| core/exceptions.py | `core/exceptions.py` | CostLimitExceededError 정의 (line 95-96) |
| core/models/base.py | `core/models/base.py` | Base, TimestampMixin (id UUID PK, created_at, updated_at) |
| core/models/experiment.py | `core/models/experiment.py` | ORM 모델 패턴 참조 |
| core/models/__init__.py | `core/models/__init__.py` | 모델 re-export 패턴 |
| core/logging.py | `core/logging.py` | get_logger() 함수, structlog JSON 로깅 설정 |
| core/database.py | `core/database.py` | get_session_factory(), async_sessionmaker 패턴 |
| app/error_handlers.py | `app/error_handlers.py` | CostLimitExceededError → HTTP 429 매핑 |
| alembic/versions/001 | `alembic/versions/001_create_experiments_table.py` | Alembic 마이그레이션 패턴 |
| Story 1.7 | `_bmad-output/implementation-artifacts/1-7-celery-redis-async-task-queue.md` | os.getenv 사용 패턴 (Worker 독립 프로세스) — 이 Story는 FastAPI 컨텍스트이므로 session_factory DI 사용 |
| Settings | `core/config.py` | cost_limit_per_run_usd (line 47): 기본 비용 상한 $50.0 — check_budget의 limit_usd 기본값으로 활용 가능 |

---

## Dev Agent Record

### Agent Model Used
Claude Opus 4.6 (Dev Agent: Amelia)

### Debug Log References
- 린트 이슈: test_cost_model.py에서 미사용 pytest import 제거, test_performance.py에서 미사용 timer 변수를 _timer로 변경

### Completion Notes List
- Task 1~9 모두 완료
- 인수 테스트 77/77 PASSED
- 전체 테스트 1085/1087 (기존 Docker 관련 2건 FAILED - Story 1.8 무관)
- 커버리지 98% (신규 파일 모두 100%)
- 린트 통과 (ruff check .)

### File List

**신규 생성:**
- `core/models/cost.py` — LLMCostRecord ORM 모델
- `core/middleware/cost_tracker.py` — LLMCostTracker 클래스
- `core/middleware/performance.py` — measure_time, measure_performance
- `alembic/versions/002_create_llm_cost_tracking_table.py` — Alembic 마이그레이션
- `tests/unit/core/test_cost_model.py` — ORM 모델 단위 테스트 (29건)
- `tests/unit/core/test_cost_tracker.py` — LLMCostTracker 단위 테스트 (22건)
- `tests/unit/core/test_performance.py` — 성능 계측 단위 테스트 (19건)

**수정:**
- `core/models/__init__.py` — LLMCostRecord re-export 추가
- `core/middleware/__init__.py` — LLMCostTracker, measure_time, measure_performance re-export

### Change Log

| 날짜 | 변경 내용 |
|------|----------|
| 2026-02-28 | Story 1.8 스토리 파일 초기 생성 (SM 작성) |
| 2026-02-28 | 외부 리뷰 이슈 4건 수정 (SM): (1) AC-4/Task 1/설계 결정에 pipeline_run_id FK 보류 사유 명시, (2) pipeline_run_id 타입 str→UUID 통일 (AC-1, Task 3.1, 기술 구현 가이드 3곳, 설계 결정 8번), (3) fatal_implications 테이블에 누락된 6개 규칙(#1,2,3,4,8,9) 추가, (4) AC-4 컬럼 목록에 updated_at 추가 |
| 2026-02-28 | Dev(Amelia) 구현 완료: Task 1~9 모두 완료, 77/77 인수 테스트 PASSED, 1085/1087 전체 테스트 PASSED, 커버리지 98%, 린트 통과 |
