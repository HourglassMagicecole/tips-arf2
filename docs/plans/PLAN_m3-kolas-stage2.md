# M3 KOLAS 2단계 (정의 구현) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** PLAN_m3-kolas-redesign.md §5(개선도)·§6(속도)·§8(데이터 모델)의 정의를 코드로 옮긴다 — KOLAS 판정의 순수 함수, ORM 필드, 리포트 연결.

**Architecture:** 신규 순수 함수 모듈(`modules/m3/kolas_metrics.py`)에 판정 로직을 두고, ORM에 측정 필드를 추가하며, 기존 리포트 서비스가 새 판정을 소비하게 한다. **기존 RAGAS 흐름은 건드리지 않는다** — `calculate_improvement_summary`(구 로직)의 폐기는 4단계에서 호출처 전환과 함께 한다.

**Tech Stack:** Python 3.11, SQLAlchemy 2.0(Mapped), Alembic, Pydantic v2, pytest.

## Global Constraints

- `modules/m3/` 규칙: 외부 라이브러리 직접 import 금지, 모든 예외는 `OptimizationError`, `modules/m2/` import 절대 금지 (`modules/m3/service.py` 모듈 docstring)
- 작업 중 경량 검사만: `ruff check <변경 파일>` + 관련 테스트만. 전체 게이트(`black .` / `ruff check .` / `pytest --cov=app --cov=core --cov=modules`)는 커밋 직전에만 (CLAUDE.md)
- pytest·alembic은 api 컨테이너에서: `docker compose exec -T api <cmd>` (호스트에 의존성 없음)
- 개선도 정의: `(이전 실패 − 이후 실패) ÷ 이전 실패 × 100 ≥ 5%` — 이전 실패 = M2 전문가 판정 fail 건수 (PLAN §5)
- 속도 정의: 조합(Trial)별 received~succeeded의 **평균 < 180초** — "3분 미만"이므로 180.0 정확히면 미달 (PLAN §6)

---

### Task 1: KOLAS 판정 순수 함수

**Files:**
- Create: `modules/m3/kolas_metrics.py`
- Test: `tests/unit/modules/test_m3_kolas_metrics.py`

**Interfaces:**
- Consumes: `core.exceptions.OptimizationError` (기존)
- Produces: `calculate_improvement(baseline_fail_count: int, final_fail_count: int) -> dict` (키: improvement_rate, improvement_basis, baseline_fail_count, final_fail_count, meets_improvement_target), `summarize_speed(trial_durations_seconds: list[float]) -> dict` (키: avg_trial_seconds, trial_count, meets_speed_target, speed_target_seconds), 상수 `NFR_P06_IMPROVEMENT_TARGET_PCT = 5.0`, `NFR_P05_SPEED_TARGET_SECONDS = 180.0` — Task 3이 이 이름 그대로 import한다.

- [ ] **Step 1: 실패하는 테스트 작성**

```python
"""kolas_metrics — PLAN_m3-kolas-redesign.md §5·§6 정의 검증."""

import pytest

from core.exceptions import OptimizationError
from modules.m3.kolas_metrics import calculate_improvement, summarize_speed


class TestCalculateImprovement:
    def test_rag_example_9_to_7(self):
        """PLAN §5의 예시: 실패 9건 → 7건 = 22.2% 개선, 통과."""
        result = calculate_improvement(9, 7)
        assert result["improvement_rate"] == pytest.approx(22.222, abs=0.01)
        assert result["meets_improvement_target"] is True
        assert result["improvement_basis"] == "expert_baseline"
        assert result["baseline_fail_count"] == 9
        assert result["final_fail_count"] == 7

    def test_regression_lowers_rate(self):
        """퇴행이 개선을 상쇄하면 개선도가 음수가 되고 미달로 판정된다."""
        result = calculate_improvement(9, 10)
        assert result["improvement_rate"] == pytest.approx(-11.111, abs=0.01)
        assert result["meets_improvement_target"] is False

    def test_exactly_5_percent_passes(self):
        """경계값: '5% 이상'이므로 정확히 5.0%는 통과다."""
        result = calculate_improvement(100, 95)
        assert result["improvement_rate"] == pytest.approx(5.0)
        assert result["meets_improvement_target"] is True

    def test_zero_baseline_raises(self):
        """이전 실패 0건이면 분모가 없다 — 조용히 0%로 만들지 않고 세운다."""
        with pytest.raises(OptimizationError) as exc:
            calculate_improvement(0, 0)
        assert exc.value.error_code == "KOLAS_BASELINE_NO_FAILURES"

    def test_negative_final_raises(self):
        with pytest.raises(OptimizationError) as exc:
            calculate_improvement(9, -1)
        assert exc.value.error_code == "KOLAS_FINAL_COUNT_INVALID"


class TestSummarizeSpeed:
    def test_average_under_target_passes(self):
        result = summarize_speed([60.0, 90.0])
        assert result["avg_trial_seconds"] == pytest.approx(75.0)
        assert result["trial_count"] == 2
        assert result["meets_speed_target"] is True

    def test_exactly_180_fails(self):
        """경계값: '3분 미만'이므로 평균이 정확히 180초면 미달이다."""
        result = summarize_speed([180.0])
        assert result["meets_speed_target"] is False

    def test_empty_raises(self):
        with pytest.raises(OptimizationError) as exc:
            summarize_speed([])
        assert exc.value.error_code == "KOLAS_SPEED_NO_TRIALS"
```

- [ ] **Step 2: 실패 확인**

Run: `docker compose exec -T api pytest tests/unit/modules/test_m3_kolas_metrics.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'modules.m3.kolas_metrics'`

- [ ] **Step 3: 최소 구현**

```python
"""KOLAS 기술목표 3 판정 — 개선도(3-2)와 처리 속도(3-1).

docs/plans/PLAN_m3-kolas-redesign.md §5·§6의 정의를 그대로 구현한다.
이전 실패는 M2 측정의 전문가 판정 fail 건수, 이후 실패는 결승(확정 판정 +
뒤집힘 전문가 재검토) 후의 최종 실패 건수다.

사용 규칙:
    - 외부 라이브러리 직접 import 금지
    - 모든 예외는 OptimizationError
    - modules/m2/ import 절대 금지
"""

from __future__ import annotations

from core.exceptions import OptimizationError

# KOLAS 기술목표 3 목표치 (인증 기준서 3-1·3-2)
NFR_P06_IMPROVEMENT_TARGET_PCT = 5.0
NFR_P05_SPEED_TARGET_SECONDS = 180.0


def calculate_improvement(baseline_fail_count: int, final_fail_count: int) -> dict:
    """개선도 = (이전 실패 − 이후 실패) ÷ 이전 실패 × 100.

    분모는 전체 시나리오 수가 아니라 이전 실패 건수다 — "원래 틀리던 문제들 중
    몇 %를 고쳤나"를 잰다. 퇴행은 이후 실패에 순(net)으로 반영되어 있어야 한다.
    """
    if baseline_fail_count <= 0:
        raise OptimizationError(
            message="이전 실패 건수가 0이라 개선도를 정의할 수 없습니다",
            error_code="KOLAS_BASELINE_NO_FAILURES",
            details={"baseline_fail_count": baseline_fail_count},
        )
    if final_fail_count < 0:
        raise OptimizationError(
            message="이후 실패 건수가 음수입니다",
            error_code="KOLAS_FINAL_COUNT_INVALID",
            details={"final_fail_count": final_fail_count},
        )
    rate = (baseline_fail_count - final_fail_count) / baseline_fail_count * 100
    return {
        "improvement_rate": rate,
        "improvement_basis": "expert_baseline",
        "baseline_fail_count": baseline_fail_count,
        "final_fail_count": final_fail_count,
        "meets_improvement_target": rate >= NFR_P06_IMPROVEMENT_TARGET_PCT,
    }


def summarize_speed(trial_durations_seconds: list[float]) -> dict:
    """조합(Trial)별 소요시간 평균이 3분 미만인지 판정한다.

    소요시간은 조합 1건 시험(run_combination task)의 received~succeeded 구간이다.
    """
    if not trial_durations_seconds:
        raise OptimizationError(
            message="소요시간이 기록된 Trial이 없어 속도를 판정할 수 없습니다",
            error_code="KOLAS_SPEED_NO_TRIALS",
            details={},
        )
    avg = sum(trial_durations_seconds) / len(trial_durations_seconds)
    return {
        "avg_trial_seconds": avg,
        "trial_count": len(trial_durations_seconds),
        "meets_speed_target": avg < NFR_P05_SPEED_TARGET_SECONDS,
        "speed_target_seconds": NFR_P05_SPEED_TARGET_SECONDS,
    }
```

- [ ] **Step 4: 통과 확인 + 경량 검사**

Run: `docker compose exec -T api pytest tests/unit/modules/test_m3_kolas_metrics.py -v`
Expected: 8 passed
Run: `ruff check modules/m3/kolas_metrics.py tests/unit/modules/test_m3_kolas_metrics.py`
Expected: 무결

- [ ] **Step 5: 전체 게이트 후 커밋**

```bash
black . && ruff check . && docker compose exec -T api pytest --cov=app --cov=core --cov=modules --cov-report=term-missing
git add modules/m3/kolas_metrics.py tests/unit/modules/test_m3_kolas_metrics.py
git commit -m "feat(m3): KOLAS 개선도·속도 판정 순수 함수 추가"
```

---

### Task 2: optimization_runs에 KOLAS 측정 필드 추가

**Files:**
- Modify: `core/models/optimization_run.py` (12행 import, 68행 completed_at 아래)
- Create: `alembic/versions/<autogen>_optimization_runs_kolas_fields.py` (autogenerate)
- Test: `tests/unit/core/test_optimization_run_model.py`

**Interfaces:**
- Produces: `OptimizationRunRecord`의 신규 컬럼 — `category`(str), `track`(str), `config_json`(JSONB), `baseline_fail_count`(int), `final_fail_count`(int), `improvement_basis`(str), `meets_improvement_target`(bool), `avg_trial_seconds`(float), `meets_speed_target`(bool), `flip_review`(JSONB). 전부 nullable — 기존 행·기존 RAGAS 흐름과 호환.

- [ ] **Step 1: 실패하는 테스트 작성**

```python
"""OptimizationRunRecord — KOLAS 측정 필드 존재 검증 (PLAN_m3-kolas-redesign.md §8)."""

from core.models.optimization_run import OptimizationRunRecord

KOLAS_FIELDS = (
    "category",
    "track",
    "config_json",
    "baseline_fail_count",
    "final_fail_count",
    "improvement_basis",
    "meets_improvement_target",
    "avg_trial_seconds",
    "meets_speed_target",
    "flip_review",
)


def test_kolas_measurement_fields_exist():
    columns = OptimizationRunRecord.__table__.columns
    missing = [name for name in KOLAS_FIELDS if name not in columns]
    assert not missing, f"누락된 KOLAS 필드: {missing}"


def test_kolas_fields_are_nullable():
    """기존 행·기존 흐름과의 호환: 전부 nullable이어야 한다."""
    columns = OptimizationRunRecord.__table__.columns
    not_nullable = [name for name in KOLAS_FIELDS if name in columns and not columns[name].nullable]
    assert not not_nullable, f"nullable이 아닌 KOLAS 필드: {not_nullable}"
```

- [ ] **Step 2: 실패 확인**

Run: `docker compose exec -T api pytest tests/unit/core/test_optimization_run_model.py -v`
Expected: FAIL — `누락된 KOLAS 필드: ['category', ...]`

- [ ] **Step 3: 모델 수정**

`core/models/optimization_run.py` 12행 import에 `Boolean` 추가:

```python
from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, String, Uuid
```

`completed_at` 컬럼(65-68행) 아래, relationship(70행) 위에 추가:

```python
    # ---- KOLAS 기술목표 3 측정 필드 (docs/plans/PLAN_m3-kolas-redesign.md §8) ----
    # 판 식별: 평가 축(프롬프트/RAG/사고 과정/보안/RED팀)과 트랙(rag|llm)
    category: Mapped[str | None] = mapped_column(String(20), nullable=True)
    track: Mapped[str | None] = mapped_column(String(10), nullable=True)
    # 시험 조건 박제: 탐색 공간(llm-track config 또는 파이프라인 구성), 기준 구성,
    # grader, 참조한 M2 측정 id. 측정 시작 시점에 기록되며 이후 불변.
    config_json: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    # 개선도(§5): 이전 = M2 전문가 판정 실패 건수, 이후 = 결승 확정 후 최종 실패 건수
    baseline_fail_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    final_fail_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    improvement_basis: Mapped[str | None] = mapped_column(String(20), nullable=True)
    meets_improvement_target: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    # 속도(§6): 조합별 received~succeeded 평균과 3분 판정
    avg_trial_seconds: Mapped[float | None] = mapped_column(Float, nullable=True)
    meets_speed_target: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    # 뒤집힘 전문가 재검토 결과(§5 [4]): [{scenario_id, direction, system, expert, final}]
    flip_review: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
```

- [ ] **Step 4: 테스트 통과 확인**

Run: `docker compose exec -T api pytest tests/unit/core/test_optimization_run_model.py -v`
Expected: 2 passed
Run: `ruff check core/models/optimization_run.py tests/unit/core/test_optimization_run_model.py`

- [ ] **Step 5: 마이그레이션 생성·검토·적용**

```bash
docker compose exec -T api alembic revision --autogenerate -m "optimization_runs에 KOLAS 측정 필드 추가"
```

생성된 파일을 열어 확인: `op.add_column("optimization_runs", ...)` 10개만 있어야 한다. 다른 테이블 변경이 섞여 있으면 해당 줄을 삭제한다 (autogenerate가 무관한 드리프트를 주울 수 있음).

```bash
docker compose exec -T api alembic upgrade head
docker compose exec -T api python -c "
from sqlalchemy import create_engine, inspect
from core.config import settings
cols = {c['name'] for c in inspect(create_engine(settings.database_url_sync)).get_columns('optimization_runs')}
assert 'flip_review' in cols and 'baseline_fail_count' in cols, cols
print('OK', len(cols), 'columns')
"
```

(주의: `settings.database_url_sync` 속성명이 다르면 `core/config.py`에서 동기 DSN 속성을 확인해 바꾼다 — 검증 스니펫일 뿐 제품 코드가 아니다.)

- [ ] **Step 6: 전체 게이트 후 커밋**

```bash
black . && ruff check . && docker compose exec -T api pytest --cov=app --cov=core --cov=modules --cov-report=term-missing
git add core/models/optimization_run.py alembic/versions/ tests/unit/core/test_optimization_run_model.py
git commit -m "feat(m3): optimization_runs에 KOLAS 측정 필드 추가"
```

---

### Task 3: 리포트에 KOLAS 판정 연결

**Files:**
- Modify: `modules/m3/schemas.py:139-167` (`OptimizationReportResponse`)
- Modify: `modules/m3/report_service.py` (25행 상수, 38-60행 시그니처, 103행 부근, 146-175행 reference)
- Test: `tests/unit/modules/test_m3_report_service_kolas.py`

**Interfaces:**
- Consumes: Task 1의 `summarize_speed`, `NFR_P05_SPEED_TARGET_SECONDS`, `NFR_P06_IMPROVEMENT_TARGET_PCT`
- Produces: `OptimizationReportResponse`에 신규 필드 `avg_trial_seconds: float | None`, `meets_speed_target: bool | None`, `speed_target_seconds: float`, `baseline_fail_count: int | None`, `final_fail_count: int | None`; `generate_report(...)`에 신규 키워드 인자 `baseline_fail_count: int | None = None`, `final_fail_count: int | None = None`

- [ ] **Step 1: 실패하는 테스트 작성**

```python
"""M3ReportService — KOLAS 판정 필드 연결 검증 (PLAN_m3-kolas-redesign.md §5·§6)."""

import pytest

from modules.m3.report_service import M3ReportService


def _base_kwargs(**over):
    kwargs = dict(
        optimization_run_id="run-1",
        status="completed",
        total_trials=2,
        best_trial_id=1,
        improvement_rate=22.2,
        best_config=None,
    )
    kwargs.update(over)
    return kwargs


class TestSpeedSummary:
    def test_speed_summary_from_trial_durations(self):
        """trial_results의 duration_seconds 평균으로 3분 판정이 계산된다."""
        report = M3ReportService().generate_report(
            **_base_kwargs(
                trial_results=[
                    {"trial_id": 0, "config": {}, "metrics": {}, "duration_seconds": 60.0, "status": "completed"},
                    {"trial_id": 1, "config": {}, "metrics": {}, "duration_seconds": 120.0, "status": "completed"},
                ],
            )
        )
        assert report.avg_trial_seconds == pytest.approx(90.0)
        assert report.meets_speed_target is True
        assert report.speed_target_seconds == 180.0

    def test_no_durations_leaves_speed_unjudged(self):
        """소요시간이 없으면 속도 판정을 하지 않는다 (에러가 아니라 미판정)."""
        report = M3ReportService().generate_report(**_base_kwargs())
        assert report.avg_trial_seconds is None
        assert report.meets_speed_target is None


class TestExpertBaselineReference:
    def test_expert_baseline_reference_text(self):
        """expert_baseline 기준이면 실패 건수 기반 설명 문구가 생성된다."""
        report = M3ReportService().generate_report(
            **_base_kwargs(
                improvement_basis="expert_baseline",
                baseline_fail_count=9,
                final_fail_count=7,
            )
        )
        assert report.baseline_fail_count == 9
        assert report.final_fail_count == 7
        assert "실패 9건" in report.improvement_reference
        assert "7건" in report.improvement_reference
```

- [ ] **Step 2: 실패 확인**

Run: `docker compose exec -T api pytest tests/unit/modules/test_m3_report_service_kolas.py -v`
Expected: FAIL — `TypeError: ... unexpected keyword argument 'baseline_fail_count'` 또는 `AttributeError: avg_trial_seconds`

- [ ] **Step 3: 스키마 수정**

`modules/m3/schemas.py`의 `OptimizationReportResponse`에서 `improvement_target_pct` (159행) 아래에 추가:

```python
    # KOLAS 기술목표 3 판정 (PLAN_m3-kolas-redesign.md §5·§6)
    baseline_fail_count: int | None = None
    final_fail_count: int | None = None
    avg_trial_seconds: float | None = None
    meets_speed_target: bool | None = None
    speed_target_seconds: float = 180.0  # NFR-P05
```

- [ ] **Step 4: report_service 수정**

25행의 상수 정의를 kolas_metrics 재수출로 교체 (기존 참조 이름 유지):

```python
from modules.m3.kolas_metrics import (
    NFR_P05_SPEED_TARGET_SECONDS,
    NFR_P06_IMPROVEMENT_TARGET_PCT as NFR_P06_IMPROVEMENT_TARGET,
    summarize_speed,
)
```

`generate_report` 시그니처(46행 부근, `improvement_basis` 아래)에 추가:

```python
        baseline_fail_count: int | None = None,
        final_fail_count: int | None = None,
```

`meets_target` 계산(103행) 아래에 속도 요약 추가:

```python
        durations = [
            row["duration_seconds"]
            for row in (trial_results or [])
            if isinstance(row, dict) and isinstance(row.get("duration_seconds"), (int, float))
        ]
        speed = summarize_speed(durations) if durations else None
```

`_build_improvement_reference` 호출(104-109행)에 인자 추가:

```python
        improvement_reference = self._build_improvement_reference(
            improvement_basis=improvement_basis,
            baseline_score=baseline_score,
            optimized_score=optimized_score,
            metric_names=response_metric_names,
            baseline_fail_count=baseline_fail_count,
            final_fail_count=final_fail_count,
        )
```

응답 생성(121행 `OptimizationReportResponse(...)`)에 필드 추가 — `improvement_target_pct=NFR_P06_IMPROVEMENT_TARGET,` 아래:

```python
            baseline_fail_count=baseline_fail_count,
            final_fail_count=final_fail_count,
            avg_trial_seconds=speed["avg_trial_seconds"] if speed else None,
            meets_speed_target=speed["meets_speed_target"] if speed else None,
            speed_target_seconds=NFR_P05_SPEED_TARGET_SECONDS,
```

`_build_improvement_reference`(146행)의 시그니처와 본문에 expert_baseline 분기 추가:

```python
    @staticmethod
    def _build_improvement_reference(
        *,
        improvement_basis: str | None,
        baseline_score: float | None,
        optimized_score: float | None,
        metric_names: list[str],
        baseline_fail_count: int | None = None,
        final_fail_count: int | None = None,
    ) -> str | None:
        """개선율 기준 설명 문구를 생성한다."""
        if improvement_basis == "expert_baseline":
            if baseline_fail_count is not None and final_fail_count is not None:
                return (
                    f"기준: M2 전문가 판정 실패 {baseline_fail_count}건 → "
                    f"최적화 후 {final_fail_count}건 (뒤집힌 판정은 전문가 재검토로 확정)"
                )
            return "기준: M2 전문가 판정 (expert_baseline)"

        metrics_part = f"사용 메트릭: {', '.join(metric_names)}" if metric_names else "사용 메트릭: -"
```

(기존 `metrics_part` 줄과 m2_baseline/trial_relative/unavailable 분기는 그대로 둔다 — 구 흐름 호환.)

- [ ] **Step 5: 통과 확인 + 회귀 확인**

Run: `docker compose exec -T api pytest tests/unit/modules/test_m3_report_service_kolas.py -v`
Expected: 3 passed
Run: `docker compose exec -T api pytest tests/unit/modules/ tests/unit/app/test_m3_routes.py -v`
Expected: 기존 리포트·라우트 테스트 회귀 없음 (신규 인자·필드는 전부 기본값이 있어 기존 호출은 그대로 동작해야 한다)
Run: `ruff check modules/m3/schemas.py modules/m3/report_service.py tests/unit/modules/test_m3_report_service_kolas.py`

- [ ] **Step 6: 전체 게이트 후 커밋**

```bash
black . && ruff check . && docker compose exec -T api pytest --cov=app --cov=core --cov=modules --cov-report=term-missing
git add modules/m3/schemas.py modules/m3/report_service.py tests/unit/modules/test_m3_report_service_kolas.py
git commit -m "feat(m3): 리포트에 KOLAS 개선도 기준·속도 판정 연결"
```

---

## 이 계획에서 하지 않는 것 (이후 단계)

- `calculate_improvement_summary`(구 RAGAS 로직)와 그 테스트의 삭제 — 4단계에서 호출처(`m3_tasks.py:533,852`, `app/api/v1/m3.py:419`, `service.py:941`)가 KOLAS 경로로 전환될 때 함께 제거
- `_reevaluate_trials_with_m2` → terra 채점 경로 교체 — 3~4단계
- test-agent `/chat` 병렬화, LLM 트랙 실행체·제안기·UI — 3단계
- 뒤집힘 검출·전문가 재검토 흐름 — 5단계 (`flip_review` 컬럼은 이번에 준비됨)
