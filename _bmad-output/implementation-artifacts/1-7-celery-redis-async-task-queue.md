# Story 1.7: Celery + Redis 비동기 작업 큐 구성

Status: done

## Story

As a 개발자,
I want Celery 비동기 작업 큐가 설정되어 있기를,
So that 장기 실행 작업(데이터 생성, 평가, 최적화)을 백그라운드에서 비동기 처리할 수 있다.

## Acceptance Criteria (AC)

### AC-1: Celery 인스턴스 및 Redis 설정

**Given** 비동기 작업 큐가 없을 때
**When** core/tasks/celery_app.py를 구현하면
**Then** 다음이 구현된다:

- Celery 인스턴스(`celery_app`)가 `"tips_arf2"` 이름으로 생성된다
- `broker_url`이 `os.getenv("REDIS_URL")` 기반으로 설정된다 (기본값: `redis://redis:6379/0`)
- `result_backend`이 Redis로 설정된다 (broker와 동일 Redis, DB 번호 1: `redis://redis:6379/1`)
- `os.getenv` 기반 Redis URL 설정을 유지한다 (Worker 독립 프로세스 특성으로 Settings 직접 사용 불가)

### AC-2: JSON 직렬화 및 기본 설정

**Given** Celery 인스턴스가 생성되었을 때
**When** 설정(`conf.update`)이 적용되면
**Then** 다음 설정이 적용된다:

- `task_serializer = "json"` — 작업 데이터를 JSON으로 직렬화
- `result_serializer = "json"` — 결과 데이터를 JSON으로 직렬화
- `accept_content = ["json"]` — JSON만 수신 허용
- `timezone = "UTC"` — 모든 시간대 UTC 통일
- `task_track_started = True` — 작업 시작 시 `STARTED` 상태 기록
- `task_acks_late = True` — Worker 장애 시 작업이 재전송되도록 지연 확인
- `worker_prefetch_multiplier = 1` — 한 번에 작업 하나씩만 가져오도록 설정

### AC-3: 4개 큐 라우팅 규칙

**Given** Celery 인스턴스에 라우팅이 설정되지 않았을 때
**When** `task_routes` 를 설정하면
**Then** 다음 라우팅 규칙이 적용된다:

| 작업 이름 패턴 | 큐 이름 | 용도 |
|-------------|---------|------|
| `m1.*` | `generation` | M1 합성데이터 생성, M1 품질 검증 |
| `m2.*` | `evaluation` | M2 RAGAS 메트릭 평가, M2 Promptfoo RED팀 테스트 |
| `m3.*` | `optimization` | M3 AutoRAG 파이프라인 최적화 |
| `pipeline.*` | `default` | 데이터 변환, 결과 집계, 파이프라인 상태 관리 |

### AC-4: 최적화/RED팀 작업 제한 어노테이션

**Given** 장기 실행 작업에 대한 제한이 필요할 때
**When** `task_annotations` 를 설정하면
**Then** 다음 제한이 적용된다:

- `m3.optimize`:
  - `rate_limit = "1/h"` — 시간당 최대 1건 처리 시작률 제한 (새 작업 시작 속도 제한)
  - `time_limit = 86400` — 24시간 하드 리밋 (초과 시 강제 종료)
  - `soft_time_limit = 72000` — 20시간 소프트 리밋 (SoftTimeLimitExceeded 예외 발생)
- `m2.redteam`:
  - `time_limit = 7200` — 2시간 하드 리밋
  - `soft_time_limit = 6000` — 100분 소프트 리밋

### AC-5: 더미 Celery Task 동작 확인

**Given** Celery 설정이 완료되었을 때
**When** 더미 Celery task를 전송하면
**Then** 기존 `health.ping` 더미 태스크가 유지된다
**And** 더미 태스크가 정상 실행되고 결과를 반환한다
**And** 더미 태스크를 라우팅 테스트에 활용할 수 있다 (예: `m1.dummy`, `m2.dummy`, `m3.dummy`, `pipeline.dummy`)

### AC-6: Docker Compose Worker 서비스

**Given** Celery Worker가 시작되어야 할 때
**When** Docker Compose의 worker 서비스를 기동하면
**Then** Worker가 4개 큐(default, generation, evaluation, optimization)를 구독한다
**And** Dockerfile.worker의 CMD가 `celery -A core.tasks.celery_app worker -Q default,generation,evaluation,optimization -l info` 이다
**And** Worker가 작업을 수신할 준비가 된다

**커버하는 요구사항:** AR-003

---

## Tasks / Subtasks

### Task 1: Celery 인스턴스 본격 구현 — `core/tasks/celery_app.py` 확장 (AC: #1, #2, #3, #4, #5)

기존 최소 설정을 architecture.md ADR-006에 맞춰 본격적으로 확장한다.

- [x] Task 1.1: 기존 `core/tasks/celery_app.py` 리팩토링
  - `os.getenv` 기반 broker/backend → `Settings` 기반 전환
  - **주의**: Celery 인스턴스 생성은 앱 로딩 시 발생하므로, Settings 로딩 실패 시를 고려
  - Settings를 직접 import 하면 .env 파일 로딩이 필요하므로, 환경 변수 기반 폴백 유지
  - `broker_url`: `os.getenv("REDIS_URL", "redis://redis:6379/0")`
  - `result_backend`: broker와 같은 Redis, DB 1번 사용 (`redis://redis:6379/1`)

- [x] Task 1.2: `celery_app.conf.update()` 설정 확장
  - 기존 4개 설정 유지 + 추가 설정:
    - `task_track_started = True`
    - `task_acks_late = True`
    - `worker_prefetch_multiplier = 1`
  - `task_routes` 딕셔너리 설정:
    ```python
    task_routes = {
        "m1.*": {"queue": "generation"},
        "m2.*": {"queue": "evaluation"},
        "m3.*": {"queue": "optimization"},
        "pipeline.*": {"queue": "default"},
    }
    ```
  - `task_annotations` 딕셔너리 설정:
    ```python
    task_annotations = {
        "m3.optimize": {
            "rate_limit": "1/h",
            "time_limit": 86400,
            "soft_time_limit": 72000,
        },
        "m2.redteam": {
            "time_limit": 7200,
            "soft_time_limit": 6000,
        },
    }
    ```

- [x] Task 1.3: 큐별 더미 태스크 추가 (라우팅 검증용)
  - 기존 `health.ping` 유지
  - 추가 더미 태스크: `m1.dummy`, `m2.dummy`, `m3.dummy`, `pipeline.dummy`
  - 각 더미 태스크는 태스크 이름과 큐를 반환하는 간단한 함수
  - 이 더미 태스크들은 향후 각 모듈 구현 Story에서 실제 작업으로 대체된다

- [x] Task 1.4: `core/tasks/__init__.py` 업데이트
  - `celery_app` export 추가
  - `from core.tasks.celery_app import celery_app` + `__all__` 설정

---

### Task 2: 단위 테스트 — `tests/unit/core/test_celery_app.py` (AC: #1, #2, #3, #4, #5)

Celery 인스턴스의 설정값이 올바르게 적용되었는지 검증한다.

- [x] Task 2.1: Celery 인스턴스 기본 속성 테스트
  - `celery_app.main` 이 `"tips_arf2"` 인지 검증
  - broker_url이 Redis URL인지 검증
  - result_backend이 Redis URL인지 검증

- [x] Task 2.2: JSON 직렬화 설정 테스트
  - `task_serializer == "json"` 검증
  - `result_serializer == "json"` 검증
  - `accept_content == ["json"]` 검증
  - `timezone == "UTC"` 검증

- [x] Task 2.3: 작업 추적/안전성 설정 테스트
  - `task_track_started == True` 검증
  - `task_acks_late == True` 검증
  - `worker_prefetch_multiplier == 1` 검증

- [x] Task 2.4: 4개 큐 라우팅 규칙 테스트
  - `task_routes` 딕셔너리가 4개 엔트리를 포함하는지 검증
  - `m1.*` → `generation` 큐 매핑 검증
  - `m2.*` → `evaluation` 큐 매핑 검증
  - `m3.*` → `optimization` 큐 매핑 검증
  - `pipeline.*` → `default` 큐 매핑 검증

- [x] Task 2.5: 작업 어노테이션 테스트
  - `m3.optimize` 어노테이션:
    - `rate_limit == "1/h"` 검증
    - `time_limit == 86400` 검증
    - `soft_time_limit == 72000` 검증
  - `m2.redteam` 어노테이션:
    - `time_limit == 7200` 검증
    - `soft_time_limit == 6000` 검증

- [x] Task 2.6: 더미 태스크 등록 검증
  - `health.ping` 태스크가 등록되어 있는지 검증
  - `m1.dummy` 태스크가 등록되어 있는지 검증
  - `m2.dummy` 태스크가 등록되어 있는지 검증
  - `m3.dummy` 태스크가 등록되어 있는지 검증
  - `pipeline.dummy` 태스크가 등록되어 있는지 검증

- [x] Task 2.7: 더미 태스크 직접 호출(`.call()`) 테스트
  - `ping()` 직접 호출 시 `"pong"` 반환 검증
  - `m1.dummy` 직접 호출 시 올바른 응답 반환 검증
  - 각 더미 태스크 직접 호출(`.call()`) 시 올바른 응답을 반환하는지 검증 (큐 라우팅은 `task_routes` 설정값 테스트(Task 2.4)에서 검증)

---

### Task 3: Celery 작업 데이터 전달 규칙 패턴 가이드 (AC: #1~#5, fatal_implications #4)

Celery 작업에서 S3 경로 전달 패턴을 코드 주석과 docstring으로 명시한다.

- [x] Task 3.1: `core/tasks/celery_app.py` 모듈 docstring에 데이터 전달 규칙 명시
  - "Celery 작업 인자로 대용량 데이터를 직접 전달하지 않는다"
  - "S3 파일 경로(artifact_path)만 전달하고 Worker가 S3에서 직접 읽는다"
  - 향후 구현되는 `m1_tasks.py`, `m2_tasks.py`, `m3_tasks.py`에서 이 규칙을 따라야 함을 명시

---

### Task 4: Docker Compose Worker 서비스 검증 (AC: #6)

Docker Compose의 기존 worker 서비스가 새로운 Celery 설정과 호환되는지 확인한다.

- [x] Task 4.1: docker-compose.yml worker 서비스 확인
  - worker 서비스의 `Dockerfile.worker` 에서 CMD가 4개 큐를 구독하는지 확인
  - 현재 CMD: `celery -A core.tasks.celery_app worker -Q default,generation,evaluation,optimization -l info`
  - 변경 필요 여부 판단 (현재 이미 올바르게 설정되어 있음)

- [x] Task 4.2: Dockerfile.worker 확인
  - 현재 이미 Node.js + Promptfoo + 4개 큐 구독 설정이 포함되어 있음
  - 추가 변경이 필요 없으면 그대로 유지

---

### Task 5: 전체 품질 검사 (AC: #1~#6)

- [x] Task 5.1: 린트 + 포매팅 검사
  ```bash
  black .
  ruff check .
  ```

- [x] Task 5.2: 전체 테스트 + 커버리지 실행
  ```bash
  pytest --cov=app --cov=core --cov=modules --cov-report=term-missing
  ```
  - 기존 Story 1.1~1.6 테스트 리그레션 없음 확인
  - 커버리지 80% 이상 유지 확인

---

## Dev Notes

### 아키텍처 준수 사항

#### ADR-006: 비동기 작업 관리

이 Story는 ADR-006의 핵심 구현이다. architecture.md에서 정의된 Celery 설정을 `core/tasks/celery_app.py`에 구현한다.

**ADR-006 핵심 결정사항:**
1. Celery Worker를 작업 유형별 큐로 분리한다 (4개 큐)
2. 작업 데이터는 S3 파일 경로로 전달한다 (대용량 데이터 직접 전달 금지)
3. Redis를 Broker + Backend 겸용한다
4. 최적화 작업(m3.optimize)에 rate_limit과 time_limit을 설정한다

#### ADR-004: 파이프라인 오케스트레이션 (Celery Canvas)

이 Story에서는 Celery Canvas(chain, chord, group) 임포트와 사용은 하지 않지만, 향후 Story 5.1에서 `pipeline_tasks.py`에서 `from celery import chain`을 사용하여 M1→M2→M3 파이프라인을 구현할 예정이다. 이 Story에서는 파이프라인 오케스트레이션의 기반인 Celery 인스턴스와 큐 설정만 담당한다.

#### ADR-001: 모듈러 모놀리스 — 의존성 방향

이 Story의 의존성:
```
core/tasks/celery_app.py  ← celery (외부 라이브러리, core 내부에서만 사용)
                          ← os (표준 라이브러리)
```

의존성 방향: Celery 인스턴스는 `core/` 내에 위치하며, `app/`, `modules/`에서 import하여 사용한다 (`app` → `core`, `modules` → `core` 정방향).

#### fatal_implications 체크

| # | 규칙 | 이 Story에서의 적용 | 위반 위험 |
|---|------|-------------------|----------|
| 4 | Celery 작업에 대용량 데이터 직접 전달 금지 | **핵심 — S3 파일 경로만 전달**. docstring에 규칙 명시 | **핵심 — 반드시 준수** |
| 5 | ARFBaseError 계층 사용하지 않는 예외 처리 금지 | 이 Story에서 예외 처리 추가 없음 (더미 태스크만 구현) | 없음 |
| 7 | Mock으로 내부 모듈 테스트 금지 | **Celery 인스턴스 설정값은 직접 검증 (Mock 불필요)**. Redis 연결이 필요한 테스트는 Redis mock 사용 가능 | 낮음 |
| 10 | 테스트 없이 코드 커밋 금지 | TDD 필수 | **필수 준수** |

### Celery 설정 상세 가이드

#### broker_url vs result_backend 분리

architecture.md에서는 broker와 backend에 서로 다른 Redis DB 번호를 사용한다:
- `broker_url`: `redis://redis:6379/0` — 작업 메시지 큐
- `result_backend`: `redis://redis:6379/1` — 작업 결과 저장

같은 Redis 인스턴스를 공유하되 DB 번호로 분리하여 데이터 격리를 유지한다.

#### Settings 연동 시 주의사항

Celery 인스턴스(`celery_app`)는 Python 모듈 로딩 시점에 생성된다. 이때 `Settings()`를 호출하면 `.env` 파일이나 환경 변수가 로드되어야 한다. 하지만 Celery Worker가 독립 프로세스로 실행될 때는 `.env` 파일이 없을 수 있으므로, `os.getenv` 기반 폴백을 유지하는 것이 안전하다.

```python
import os
from celery import Celery

# Settings를 직접 import하지 않고 os.getenv로 폴백
_redis_url = os.getenv("REDIS_URL", "redis://redis:6379/0")

celery_app = Celery(
    "tips_arf2",
    broker=_redis_url,
    backend=_redis_url.rsplit("/", 1)[0] + "/1",  # DB 1번
)
```

**설계 결정**: Settings 객체를 사용하지 않고 `os.getenv`를 유지하는 이유:
1. Celery Worker는 FastAPI 앱과 독립적으로 실행된다
2. Worker 프로세스에서 Pydantic Settings 초기화 시 `DATABASE_URL` 등 불필요한 필수 필드가 요구될 수 있다
3. 환경 변수 기반이 더 간단하고 안정적이다

#### 큐 라우팅 패턴

`task_routes`는 작업 이름 패턴을 기반으로 큐를 선택한다. 와일드카드(`*`)를 사용하여 같은 모듈의 모든 작업을 동일 큐에 라우팅한다:

```python
task_routes = {
    "m1.*": {"queue": "generation"},       # m1.generate, m1.validate 등
    "m2.*": {"queue": "evaluation"},       # m2.evaluate, m2.redteam 등
    "m3.*": {"queue": "optimization"},     # m3.optimize 등
    "pipeline.*": {"queue": "default"},    # pipeline.run_full 등
}
```

향후 각 모듈 Story에서 구현되는 작업 이름:
- Story 2.5: `m1.generate` (M1 합성데이터 배치 생성)
- Story 3.7: `m2.evaluate`, `m2.redteam` (M2 평가/RED팀 테스트)
- Story 4.3: `m3.optimize` (M3 AutoRAG 최적화)
- Story 5.1: `pipeline.run_full` (전체 파이프라인)

#### 작업 어노테이션 (rate_limit, time_limit)

`task_annotations`는 특정 작업에 런타임 제한을 설정한다:

```python
task_annotations = {
    "m3.optimize": {
        "rate_limit": "1/h",        # 시간당 최대 1건 실행
        "time_limit": 86400,        # 24시간 = 86400초 (하드 리밋: 강제 종료)
        "soft_time_limit": 72000,   # 20시간 = 72000초 (소프트 리밋: SoftTimeLimitExceeded 예외)
    },
    "m2.redteam": {
        "time_limit": 7200,         # 2시간 = 7200초
        "soft_time_limit": 6000,    # 100분 = 6000초
    },
}
```

- **하드 리밋 (`time_limit`)**: 초과 시 Worker가 작업 프로세스를 강제 종료한다
- **소프트 리밋 (`soft_time_limit`)**: 초과 시 `SoftTimeLimitExceeded` 예외가 발생하여 작업 코드에서 정리(cleanup) 후 종료할 수 있다
- **rate_limit**: `"1/h"` = Worker가 해당 태스크를 시간당 최대 1건만 새로 시작 (처리율 제한). 동시에 여러 최적화 요청이 들어와도 순차 처리

#### 재시도/백오프 전략 (project-context.md 패턴 참조)

이 Story에서 더미 태스크에는 재시도를 설정하지 않지만, 향후 실제 작업에서 사용할 재시도 패턴을 참고로 기록한다:

```python
@celery_app.task(
    bind=True,
    name="m1.generate",
    autoretry_for=(ConnectionError, TimeoutError),
    retry_backoff=True,           # 지수 백오프
    retry_backoff_max=600,        # 최대 10분 대기
    retry_jitter=True,            # 재시도 시간에 랜덤성 추가
    max_retries=3,                # 최대 3회 재시도
)
def run_generation(self, artifact_path: str, config: dict) -> dict:
    """M1 합성데이터 생성. 데이터는 S3 경로로 전달."""
    ...
```

### 기존 코드 상태

| 파일 | 현재 상태 | 이 Story에서의 변경 |
|------|----------|-------------------|
| `core/tasks/celery_app.py` | 최소 설정 (broker/backend, JSON 직렬화, health.ping 더미 태스크) | **본격 확장**: 큐 라우팅, 어노테이션, 추가 설정, 큐별 더미 태스크 |
| `core/tasks/__init__.py` | 빈 파일 | `celery_app` export 추가 |
| `docker-compose.yml` | worker 서비스 이미 정의됨 (4개 큐 구독) | **변경 없음** |
| `Dockerfile.worker` | 이미 4개 큐 구독 CMD 설정됨 | **변경 없음** |
| `core/config.py` | Settings에 `redis_url` 이미 정의됨 | **변경 없음** |

### 신규 생성 파일

| 파일 | 설명 |
|------|------|
| `tests/unit/core/test_celery_app.py` | Celery 인스턴스 설정 단위 테스트 |

### 수정 파일

| 파일 | 변경 내용 |
|------|----------|
| `core/tasks/celery_app.py` | 기존 최소 설정 → 본격 설정 확장 (큐 라우팅, 어노테이션, 더미 태스크) |
| `core/tasks/__init__.py` | `celery_app` export 추가 |

### 테스트 전략

#### TDD 순서 (red -> green -> refactor)

**Task 2 (단위 테스트):**
1. RED: Celery 인스턴스 속성 테스트 작성 → 실패 (기존 설정에 task_track_started 등 없음)
2. GREEN: celery_app.py 확장 → 통과
3. REFACTOR: 설정 상수 정리, docstring 보강

**테스트 접근 방식:**
Celery 인스턴스의 `conf` 객체에서 직접 설정값을 읽어 검증한다. Redis 연결이 필요 없는 순수 설정 검증 테스트이다.

```python
from core.tasks.celery_app import celery_app

def test_celery_app_name():
    assert celery_app.main == "tips_arf2"

def test_task_serializer():
    assert celery_app.conf.task_serializer == "json"

def test_task_routes():
    routes = celery_app.conf.task_routes
    assert routes["m1.*"] == {"queue": "generation"}
```

#### Mock 사용 범위

- **허용**: Redis 연결 mock (외부 서비스). 단, 이 Story의 테스트는 Celery 설정값 검증이 주이므로 Redis 연결 mock이 거의 불필요
- **금지**: 내부 모듈(Celery 인스턴스 자체) mock 금지. 실제 `celery_app` 인스턴스의 설정을 직접 검증

#### 테스트 픽스처 구조

```python
import pytest
from core.tasks.celery_app import celery_app


class TestCeleryAppConfig:
    """Celery 인스턴스 설정 검증."""

    def test_app_name(self):
        assert celery_app.main == "tips_arf2"

    def test_broker_url_is_redis(self):
        broker = celery_app.conf.broker_url
        assert broker.startswith("redis://")

    def test_result_backend_is_redis(self):
        backend = celery_app.conf.result_backend
        assert backend.startswith("redis://")


class TestCeleryRoutingConfig:
    """큐 라우팅 규칙 검증."""

    def test_m1_routes_to_generation(self):
        routes = celery_app.conf.task_routes
        assert routes["m1.*"]["queue"] == "generation"


class TestCeleryAnnotationsConfig:
    """작업 어노테이션 검증."""

    def test_m3_optimize_rate_limit(self):
        annotations = celery_app.conf.task_annotations
        assert annotations["m3.optimize"]["rate_limit"] == "1/h"
```

### Project Structure Notes

#### 이 Story에서의 디렉토리 구조 변경

```
core/
└── tasks/
    ├── __init__.py              <- 업데이트 (celery_app export)
    └── celery_app.py            <- 업데이트 (본격 설정 확장)

tests/unit/core/
└── test_celery_app.py           <- 신규 생성
```

#### 기존 프로젝트 구조와의 정합성

- architecture.md 디렉토리 구조에서 `core/tasks/celery_app.py`를 명시 (line 1346)
- project-context.md Section 2.4 (Celery 작업 데이터 전달 규칙)과 일치
- project-context.md Section 3.5 (Celery 작업 패턴) 코드 템플릿 반영
- docker-compose.yml의 worker 서비스, Dockerfile.worker와 호환 확인

### 이 Story의 범위와 후속 Story 관계

| 이 Story에서 하는 것 | 하지 않는 것 (후속 Story) |
|---------------------|-------------------------|
| Celery 인스턴스 + 설정 (ADR-006) | 실제 M1/M2/M3 비동기 작업 구현 — Epic 2, 3, 4 |
| 4개 큐 라우팅 규칙 정의 | 파이프라인 오케스트레이션 (Canvas chain) — Story 5.1 |
| rate_limit, time_limit 어노테이션 | 재시도/백오프 설정 (실제 작업에서 적용) — Epic 2, 3, 4 |
| 큐별 더미 태스크 (라우팅 검증용) | 실제 작업 로직 — `m1_tasks.py`, `m2_tasks.py`, `m3_tasks.py` |
| Docker 서비스 호환성 확인 | Docker 서비스 변경 (현재 이미 올바르게 설정됨) |

### 설계 결정 사항

1. **`os.getenv` 유지**: Celery Worker는 FastAPI와 독립 프로세스이므로, Pydantic Settings 대신 `os.getenv`로 Redis URL을 가져온다. Worker에서 `Settings()` 초기화 시 `DATABASE_URL` 등 불필요한 필수 필드 누락 에러를 방지한다.

2. **broker/backend Redis DB 분리**: broker는 DB 0, result_backend는 DB 1을 사용한다. 같은 Redis 인스턴스를 공유하되 데이터를 논리적으로 분리한다. architecture.md의 패턴을 따른다.

3. **더미 태스크 유지**: 각 큐에 대한 더미 태스크를 유지하여, Story 1.7 완료 시점에서 큐 라우팅이 올바르게 동작하는지 검증할 수 있다. 향후 각 모듈 Story에서 실제 작업으로 대체한다.

4. **worker_prefetch_multiplier=1**: 장기 실행 작업(최적화 수 시간)이 있으므로, Worker가 한 번에 하나의 작업만 가져오도록 설정한다. 여러 작업을 미리 가져오면 특정 Worker에 작업이 쏠려 다른 Worker가 유휴 상태가 될 수 있다.

5. **soft_time_limit과 time_limit 동시 설정**: soft_time_limit 초과 시 작업 코드에서 `SoftTimeLimitExceeded` 예외를 처리하여 정리(중간 결과 저장, 상태 업데이트 등)할 수 있다. time_limit은 최후의 수단으로 강제 종료한다.

### References

| 문서 | 경로 | 참조 섹션 |
|------|------|----------|
| architecture.md | `_bmad-output/planning-artifacts/architecture.md` | ADR-004 (line 529-600): Celery Canvas 파이프라인 오케스트레이션, ADR-006 (line 689-760): 비동기 작업 관리 (Celery 설정 코드, 큐 분리 전략, 재시도/타임아웃 전략), Task Queue (line 107-123): 큐 분리 전략 테이블 |
| project-context.md | `_bmad-output/project-context.md` | Section 2.4 (Celery 작업 데이터 전달 규칙), Section 3.5 (Celery 작업 패턴: @celery_app.task 데코레이터), Section 5 (Naming: Celery 작업명 규칙 m1.generate 등), Section 6 (디렉토리 구조: core/tasks/) |
| epics.md | `_bmad-output/planning-artifacts/epics.md` | Story 1.7 AC (lines 307-327), AR-003 (line 79) |
| prd.md | `_bmad-output/planning-artifacts/prd.md` | Task Queue (line 264): Celery + Redis 장기 실행 작업, Risk 1 (line 366): 순환 오케스트레이션 복잡도 → Celery Canvas로 단순 시작 |
| CLAUDE.md | `CLAUDE.md` (프로젝트 루트) | critical_rules (Celery task arguments: pass S3 file paths ONLY), fatal_implications (#4: Celery 작업에 대용량 데이터 직접 전달 금지) |
| Story 1.1 | `_bmad-output/implementation-artifacts/1-1-project-skeleton.md` | Docker Compose worker 서비스, Dockerfile.worker 정의 |
| Story 1.2 | `_bmad-output/implementation-artifacts/1-2-settings-and-fastapi-init.md` | Settings 클래스 (redis_url 필드) |
| Story 1.6 | `_bmad-output/implementation-artifacts/1-6-s3-storage-adapter.md` | StorageAdapter (S3 경로 패턴, Celery에서 artifact_path로 전달하는 대상) |

---

## Dev Agent Record

### Agent Model Used
Claude Opus 4.6

### Debug Log References
없음 (구현 중 디버그 이슈 없음)

### Completion Notes List
- Task 1: core/tasks/celery_app.py 본격 확장 완료 (broker/backend DB 분리, conf.update 확장, task_routes, task_annotations, 더미 태스크 5개)
- Task 2: tests/unit/core/test_celery_app.py 단위 테스트 43개 작성 및 전체 PASS
- Task 3: 모듈 docstring에 S3 경로 전달 규칙 및 대용량 데이터 직접 전달 금지 명시
- Task 4: docker-compose.yml 및 Dockerfile.worker 확인 — 변경 불필요 (이미 4개 큐 구독 설정됨)
- Task 5: black/ruff 통과, 전체 테스트 938 PASS (기존 Docker 기동 2건 FAIL 유지), 커버리지 97.07%

### File List

| 파일 | 변경 유형 | 설명 |
|------|----------|------|
| `core/tasks/celery_app.py` | 수정 | 최소 설정 → 본격 확장 (큐 라우팅, 어노테이션, 더미 태스크, S3 규칙 docstring) |
| `core/tasks/__init__.py` | 수정 | celery_app export + __all__ 설정 |
| `tests/unit/core/test_celery_app.py` | 신규 | Celery 인스턴스 설정 단위 테스트 43개 |
| `tests/acceptance/test_story_1_7_celery_redis_queue.py` | 신규 | Story 1.7 ATDD 인수 테스트 59개 (AC-1~6 + DI + 규칙) |

### Change Log

| 날짜 | 변경 내용 |
|------|----------|
| 2026-02-28 | Story 1.7 스토리 파일 초기 생성 (SM 작성) |
| 2026-02-28 | Story 1.7 구현 완료 (Dev): celery_app.py 확장, __init__.py 갱신, 단위 테스트 43개 작성, 인수 테스트 59/59 PASS, 커버리지 97.07% |
