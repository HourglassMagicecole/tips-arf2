"""Story 1.8 Acceptance Tests: LLM API Cost Tracking Middleware & Performance Instrumentation.

Tests for AC-1 through AC-6 of Story 1.8.
These tests verify:
  - AC-1: LLMCostTracker class with async track_call method in core/middleware/cost_tracker.py
  - AC-2: COST_PER_1K_TOKENS dict with 4 models + _DEFAULT_COST fallback + _estimate_cost method
  - AC-3: check_budget async method with CostLimitExceededError on budget exceeded
  - AC-4: LLMCostRecord ORM model (llm_cost_tracking table) + Alembic migration 002
  - AC-5: measure_time async context manager in core/middleware/performance.py
  - AC-6: measure_performance decorator supporting sync/async functions
  - DI:  LLMCostTracker accepts session_factory; exports from core.middleware.__init__

All tests are in RED phase - they will fail until Story 1.8 is implemented.
No Mocks are used except for DI wiring tests (DB session_factory is an external service).
All tests verify real module imports, class attributes, and file existence.
"""

import asyncio
import inspect
from pathlib import Path
from unittest.mock import MagicMock

import pytest

# Project root for file existence checks
PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent


# ==============================================================================
# AC-1: LLMCostTracker class implementation
# ==============================================================================


@pytest.mark.acceptance
class TestAC1LLMCostTrackerClass:
    """AC-1: LLMCostTracker class with async track_call method.

    Given: No LLM cost tracking mechanism exists
    When: core/middleware/cost_tracker.py is implemented with LLMCostTracker
    Then: track_call(module, operation, provider, model, input_tokens,
          output_tokens, pipeline_run_id) async method records cost to DB
    And: structlog llm_api_call event is emitted
    """

    def test_ac1_cost_tracker_importable(self) -> None:
        """AC-1: LLMCostTracker can be imported from core.middleware.cost_tracker."""
        from core.middleware.cost_tracker import LLMCostTracker

        assert LLMCostTracker is not None

    def test_ac1_cost_tracker_is_class(self) -> None:
        """AC-1: LLMCostTracker is a class (not a function or module)."""
        from core.middleware.cost_tracker import LLMCostTracker

        assert inspect.isclass(LLMCostTracker)

    def test_ac1_track_call_method_exists(self) -> None:
        """AC-1: LLMCostTracker has a track_call method."""
        from core.middleware.cost_tracker import LLMCostTracker

        assert hasattr(LLMCostTracker, "track_call")
        assert callable(LLMCostTracker.track_call)

    def test_ac1_track_call_is_async(self) -> None:
        """AC-1: track_call is an async method (coroutine function)."""
        from core.middleware.cost_tracker import LLMCostTracker

        assert asyncio.iscoroutinefunction(LLMCostTracker.track_call)

    def test_ac1_track_call_signature_has_module_param(self) -> None:
        """AC-1: track_call signature includes 'module' parameter."""
        from core.middleware.cost_tracker import LLMCostTracker

        sig = inspect.signature(LLMCostTracker.track_call)
        assert "module" in sig.parameters, f"track_call must have 'module' param, got: {list(sig.parameters)}"

    def test_ac1_track_call_signature_has_operation_param(self) -> None:
        """AC-1: track_call signature includes 'operation' parameter."""
        from core.middleware.cost_tracker import LLMCostTracker

        sig = inspect.signature(LLMCostTracker.track_call)
        assert "operation" in sig.parameters, f"track_call must have 'operation' param, got: {list(sig.parameters)}"

    def test_ac1_track_call_signature_has_provider_param(self) -> None:
        """AC-1: track_call signature includes 'provider' parameter."""
        from core.middleware.cost_tracker import LLMCostTracker

        sig = inspect.signature(LLMCostTracker.track_call)
        assert "provider" in sig.parameters, f"track_call must have 'provider' param, got: {list(sig.parameters)}"

    def test_ac1_track_call_signature_has_model_param(self) -> None:
        """AC-1: track_call signature includes 'model' parameter."""
        from core.middleware.cost_tracker import LLMCostTracker

        sig = inspect.signature(LLMCostTracker.track_call)
        assert "model" in sig.parameters, f"track_call must have 'model' param, got: {list(sig.parameters)}"

    def test_ac1_track_call_signature_has_input_tokens_param(self) -> None:
        """AC-1: track_call signature includes 'input_tokens' parameter."""
        from core.middleware.cost_tracker import LLMCostTracker

        sig = inspect.signature(LLMCostTracker.track_call)
        assert "input_tokens" in sig.parameters, (
            f"track_call must have 'input_tokens' param, got: {list(sig.parameters)}"
        )

    def test_ac1_track_call_signature_has_output_tokens_param(self) -> None:
        """AC-1: track_call signature includes 'output_tokens' parameter."""
        from core.middleware.cost_tracker import LLMCostTracker

        sig = inspect.signature(LLMCostTracker.track_call)
        assert "output_tokens" in sig.parameters, (
            f"track_call must have 'output_tokens' param, got: {list(sig.parameters)}"
        )

    def test_ac1_track_call_signature_has_pipeline_run_id_param(self) -> None:
        """AC-1: track_call signature includes 'pipeline_run_id' parameter."""
        from core.middleware.cost_tracker import LLMCostTracker

        sig = inspect.signature(LLMCostTracker.track_call)
        assert "pipeline_run_id" in sig.parameters, (
            f"track_call must have 'pipeline_run_id' param, got: {list(sig.parameters)}"
        )

    def test_ac1_track_call_pipeline_run_id_default_none(self) -> None:
        """AC-1: pipeline_run_id has default value of None."""
        from core.middleware.cost_tracker import LLMCostTracker

        sig = inspect.signature(LLMCostTracker.track_call)
        param = sig.parameters["pipeline_run_id"]
        assert param.default is None, f"pipeline_run_id default must be None, got: {param.default}"

    def test_ac1_constructor_accepts_session_factory(self) -> None:
        """AC-1: LLMCostTracker constructor accepts session_factory parameter."""
        from core.middleware.cost_tracker import LLMCostTracker

        sig = inspect.signature(LLMCostTracker.__init__)
        assert "session_factory" in sig.parameters, (
            f"__init__ must have 'session_factory' param, got: {list(sig.parameters)}"
        )


# ==============================================================================
# AC-2: Model-specific token cost table
# ==============================================================================


@pytest.mark.acceptance
class TestAC2CostPerTokenTable:
    """AC-2: COST_PER_1K_TOKENS dict with 4 models + _DEFAULT_COST fallback.

    Given: LLMCostTracker is implemented
    When: track_call method is called
    Then: Cost is estimated based on COST_PER_1K_TOKENS class attribute
    And: Unregistered models use _DEFAULT_COST fallback
    And: Formula: (input_tokens / 1000) * input_rate + (output_tokens / 1000) * output_rate
    """

    def test_ac2_cost_per_1k_tokens_exists(self) -> None:
        """AC-2: COST_PER_1K_TOKENS class attribute exists on LLMCostTracker."""
        from core.middleware.cost_tracker import LLMCostTracker

        assert hasattr(LLMCostTracker, "COST_PER_1K_TOKENS"), (
            "LLMCostTracker must have COST_PER_1K_TOKENS class attribute"
        )

    def test_ac2_cost_per_1k_tokens_is_dict(self) -> None:
        """AC-2: COST_PER_1K_TOKENS is a dict."""
        from core.middleware.cost_tracker import LLMCostTracker

        assert isinstance(LLMCostTracker.COST_PER_1K_TOKENS, dict), (
            f"COST_PER_1K_TOKENS must be a dict, got: {type(LLMCostTracker.COST_PER_1K_TOKENS)}"
        )

    def test_ac2_gpt_4o_registered(self) -> None:
        """AC-2: 'gpt-4o' model is registered in COST_PER_1K_TOKENS."""
        from core.middleware.cost_tracker import LLMCostTracker

        assert "gpt-4o" in LLMCostTracker.COST_PER_1K_TOKENS, (
            "COST_PER_1K_TOKENS must include 'gpt-4o'"
        )

    def test_ac2_gpt_4o_mini_registered(self) -> None:
        """AC-2: 'gpt-4o-mini' model is registered in COST_PER_1K_TOKENS."""
        from core.middleware.cost_tracker import LLMCostTracker

        assert "gpt-4o-mini" in LLMCostTracker.COST_PER_1K_TOKENS, (
            "COST_PER_1K_TOKENS must include 'gpt-4o-mini'"
        )

    def test_ac2_claude_3_5_sonnet_registered(self) -> None:
        """AC-2: 'claude-3-5-sonnet' model is registered in COST_PER_1K_TOKENS."""
        from core.middleware.cost_tracker import LLMCostTracker

        assert "claude-3-5-sonnet" in LLMCostTracker.COST_PER_1K_TOKENS, (
            "COST_PER_1K_TOKENS must include 'claude-3-5-sonnet'"
        )

    def test_ac2_claude_3_haiku_registered(self) -> None:
        """AC-2: 'claude-3-haiku' model is registered in COST_PER_1K_TOKENS."""
        from core.middleware.cost_tracker import LLMCostTracker

        assert "claude-3-haiku" in LLMCostTracker.COST_PER_1K_TOKENS, (
            "COST_PER_1K_TOKENS must include 'claude-3-haiku'"
        )

    def test_ac2_each_model_has_input_key(self) -> None:
        """AC-2: Each registered model has 'input' cost key."""
        from core.middleware.cost_tracker import LLMCostTracker

        for model_name, rates in LLMCostTracker.COST_PER_1K_TOKENS.items():
            assert "input" in rates, f"Model '{model_name}' must have 'input' cost key"

    def test_ac2_each_model_has_output_key(self) -> None:
        """AC-2: Each registered model has 'output' cost key."""
        from core.middleware.cost_tracker import LLMCostTracker

        for model_name, rates in LLMCostTracker.COST_PER_1K_TOKENS.items():
            assert "output" in rates, f"Model '{model_name}' must have 'output' cost key"

    def test_ac2_default_cost_exists(self) -> None:
        """AC-2: _DEFAULT_COST class attribute exists for unregistered models."""
        from core.middleware.cost_tracker import LLMCostTracker

        assert hasattr(LLMCostTracker, "_DEFAULT_COST"), (
            "LLMCostTracker must have _DEFAULT_COST class attribute"
        )

    def test_ac2_default_cost_has_input_key(self) -> None:
        """AC-2: _DEFAULT_COST has 'input' cost key."""
        from core.middleware.cost_tracker import LLMCostTracker

        assert "input" in LLMCostTracker._DEFAULT_COST, "_DEFAULT_COST must have 'input' key"

    def test_ac2_default_cost_has_output_key(self) -> None:
        """AC-2: _DEFAULT_COST has 'output' cost key."""
        from core.middleware.cost_tracker import LLMCostTracker

        assert "output" in LLMCostTracker._DEFAULT_COST, "_DEFAULT_COST must have 'output' key"

    def test_ac2_estimate_cost_method_exists(self) -> None:
        """AC-2: _estimate_cost method exists on LLMCostTracker."""
        from core.middleware.cost_tracker import LLMCostTracker

        assert hasattr(LLMCostTracker, "_estimate_cost"), (
            "LLMCostTracker must have _estimate_cost method"
        )
        assert callable(LLMCostTracker._estimate_cost)


# ==============================================================================
# AC-3: Budget check (check_budget)
# ==============================================================================


@pytest.mark.acceptance
class TestAC3CheckBudget:
    """AC-3: check_budget async method with CostLimitExceededError.

    Given: LLMCostTracker is implemented
    When: check_budget(pipeline_run_id, limit_usd) is called
    Then: Accumulated cost >= limit raises CostLimitExceededError
    And: error_code is "COST_LIMIT_EXCEEDED"
    And: details contain total_cost and limit
    And: Under limit returns True
    """

    def test_ac3_check_budget_method_exists(self) -> None:
        """AC-3: LLMCostTracker has a check_budget method."""
        from core.middleware.cost_tracker import LLMCostTracker

        assert hasattr(LLMCostTracker, "check_budget")
        assert callable(LLMCostTracker.check_budget)

    def test_ac3_check_budget_is_async(self) -> None:
        """AC-3: check_budget is an async method (coroutine function)."""
        from core.middleware.cost_tracker import LLMCostTracker

        assert asyncio.iscoroutinefunction(LLMCostTracker.check_budget)

    def test_ac3_check_budget_has_pipeline_run_id_param(self) -> None:
        """AC-3: check_budget signature includes 'pipeline_run_id' parameter."""
        from core.middleware.cost_tracker import LLMCostTracker

        sig = inspect.signature(LLMCostTracker.check_budget)
        assert "pipeline_run_id" in sig.parameters, (
            f"check_budget must have 'pipeline_run_id' param, got: {list(sig.parameters)}"
        )

    def test_ac3_check_budget_has_limit_usd_param(self) -> None:
        """AC-3: check_budget signature includes 'limit_usd' parameter."""
        from core.middleware.cost_tracker import LLMCostTracker

        sig = inspect.signature(LLMCostTracker.check_budget)
        assert "limit_usd" in sig.parameters, (
            f"check_budget must have 'limit_usd' param, got: {list(sig.parameters)}"
        )

    def test_ac3_cost_limit_exceeded_error_importable(self) -> None:
        """AC-3: CostLimitExceededError is importable from core.exceptions."""
        from core.exceptions import CostLimitExceededError

        assert CostLimitExceededError is not None

    def test_ac3_cost_limit_exceeded_error_has_error_code(self) -> None:
        """AC-3: CostLimitExceededError supports error_code attribute."""
        from core.exceptions import CostLimitExceededError

        # Verify the error can be instantiated with error_code
        err = CostLimitExceededError(
            message="test",
            error_code="COST_LIMIT_EXCEEDED",
            details={"total_cost": 10.0, "limit": 5.0},
        )
        assert err.error_code == "COST_LIMIT_EXCEEDED"

    def test_ac3_cost_limit_exceeded_error_has_details(self) -> None:
        """AC-3: CostLimitExceededError supports details attribute with total_cost and limit."""
        from core.exceptions import CostLimitExceededError

        err = CostLimitExceededError(
            message="test",
            error_code="COST_LIMIT_EXCEEDED",
            details={"total_cost": 10.0, "limit": 5.0},
        )
        assert "total_cost" in err.details
        assert "limit" in err.details


# ==============================================================================
# AC-4: llm_cost_tracking table (ORM model + Alembic migration)
# ==============================================================================


@pytest.mark.acceptance
class TestAC4LLMCostRecordORM:
    """AC-4: LLMCostRecord ORM model + Alembic migration.

    Given: llm_cost_tracking table does not exist
    When: core/models/cost.py and Alembic migration are created
    Then: LLMCostRecord inherits Base and TimestampMixin
    And: __tablename__ is 'llm_cost_tracking'
    And: Required columns exist with correct types
    And: pipeline_run_id is nullable (FK deferred to Epic 5)
    And: Alembic migration 002 exists
    """

    def test_ac4_llm_cost_record_importable(self) -> None:
        """AC-4: LLMCostRecord can be imported from core.models.cost."""
        from core.models.cost import LLMCostRecord

        assert LLMCostRecord is not None

    def test_ac4_tablename_is_llm_cost_tracking(self) -> None:
        """AC-4: __tablename__ is 'llm_cost_tracking'."""
        from core.models.cost import LLMCostRecord

        assert LLMCostRecord.__tablename__ == "llm_cost_tracking"

    def test_ac4_has_id_column(self) -> None:
        """AC-4: LLMCostRecord has 'id' column (from TimestampMixin)."""
        from core.models.cost import LLMCostRecord

        column_names = [c.key for c in LLMCostRecord.__table__.columns]
        assert "id" in column_names, f"LLMCostRecord must have 'id' column, got: {column_names}"

    def test_ac4_has_pipeline_run_id_column(self) -> None:
        """AC-4: LLMCostRecord has 'pipeline_run_id' column."""
        from core.models.cost import LLMCostRecord

        column_names = [c.key for c in LLMCostRecord.__table__.columns]
        assert "pipeline_run_id" in column_names, (
            f"LLMCostRecord must have 'pipeline_run_id' column, got: {column_names}"
        )

    def test_ac4_has_module_column(self) -> None:
        """AC-4: LLMCostRecord has 'module' column."""
        from core.models.cost import LLMCostRecord

        column_names = [c.key for c in LLMCostRecord.__table__.columns]
        assert "module" in column_names, (
            f"LLMCostRecord must have 'module' column, got: {column_names}"
        )

    def test_ac4_has_operation_column(self) -> None:
        """AC-4: LLMCostRecord has 'operation' column."""
        from core.models.cost import LLMCostRecord

        column_names = [c.key for c in LLMCostRecord.__table__.columns]
        assert "operation" in column_names, (
            f"LLMCostRecord must have 'operation' column, got: {column_names}"
        )

    def test_ac4_has_provider_column(self) -> None:
        """AC-4: LLMCostRecord has 'provider' column."""
        from core.models.cost import LLMCostRecord

        column_names = [c.key for c in LLMCostRecord.__table__.columns]
        assert "provider" in column_names, (
            f"LLMCostRecord must have 'provider' column, got: {column_names}"
        )

    def test_ac4_has_model_column(self) -> None:
        """AC-4: LLMCostRecord has 'model' column."""
        from core.models.cost import LLMCostRecord

        column_names = [c.key for c in LLMCostRecord.__table__.columns]
        assert "model" in column_names, (
            f"LLMCostRecord must have 'model' column, got: {column_names}"
        )

    def test_ac4_has_input_tokens_column(self) -> None:
        """AC-4: LLMCostRecord has 'input_tokens' column."""
        from core.models.cost import LLMCostRecord

        column_names = [c.key for c in LLMCostRecord.__table__.columns]
        assert "input_tokens" in column_names, (
            f"LLMCostRecord must have 'input_tokens' column, got: {column_names}"
        )

    def test_ac4_has_output_tokens_column(self) -> None:
        """AC-4: LLMCostRecord has 'output_tokens' column."""
        from core.models.cost import LLMCostRecord

        column_names = [c.key for c in LLMCostRecord.__table__.columns]
        assert "output_tokens" in column_names, (
            f"LLMCostRecord must have 'output_tokens' column, got: {column_names}"
        )

    def test_ac4_has_estimated_cost_usd_column(self) -> None:
        """AC-4: LLMCostRecord has 'estimated_cost_usd' column."""
        from core.models.cost import LLMCostRecord

        column_names = [c.key for c in LLMCostRecord.__table__.columns]
        assert "estimated_cost_usd" in column_names, (
            f"LLMCostRecord must have 'estimated_cost_usd' column, got: {column_names}"
        )

    def test_ac4_has_created_at_column(self) -> None:
        """AC-4: LLMCostRecord has 'created_at' column (from TimestampMixin)."""
        from core.models.cost import LLMCostRecord

        column_names = [c.key for c in LLMCostRecord.__table__.columns]
        assert "created_at" in column_names, (
            f"LLMCostRecord must have 'created_at' column, got: {column_names}"
        )

    def test_ac4_has_updated_at_column(self) -> None:
        """AC-4: LLMCostRecord has 'updated_at' column (from TimestampMixin)."""
        from core.models.cost import LLMCostRecord

        column_names = [c.key for c in LLMCostRecord.__table__.columns]
        assert "updated_at" in column_names, (
            f"LLMCostRecord must have 'updated_at' column, got: {column_names}"
        )

    def test_ac4_pipeline_run_id_is_nullable(self) -> None:
        """AC-4: pipeline_run_id column is nullable (FK deferred to Epic 5)."""
        from core.models.cost import LLMCostRecord

        col = LLMCostRecord.__table__.columns["pipeline_run_id"]
        assert col.nullable is True, "pipeline_run_id must be nullable (FK deferred to Epic 5)"

    def test_ac4_inherits_timestamp_mixin(self) -> None:
        """AC-4: LLMCostRecord inherits from TimestampMixin."""
        from core.models.base import TimestampMixin
        from core.models.cost import LLMCostRecord

        assert issubclass(LLMCostRecord, TimestampMixin), (
            "LLMCostRecord must inherit from TimestampMixin"
        )

    def test_ac4_inherits_base(self) -> None:
        """AC-4: LLMCostRecord inherits from Base."""
        from core.models.base import Base
        from core.models.cost import LLMCostRecord

        assert issubclass(LLMCostRecord, Base), "LLMCostRecord must inherit from Base"

    def test_ac4_exported_from_core_models(self) -> None:
        """AC-4: LLMCostRecord is exported from core.models.__init__."""
        from core.models import LLMCostRecord

        assert LLMCostRecord is not None

    def test_ac4_in_core_models_all(self) -> None:
        """AC-4: 'LLMCostRecord' is included in core.models.__all__."""
        import core.models

        assert hasattr(core.models, "__all__"), "core.models must define __all__"
        assert "LLMCostRecord" in core.models.__all__, (
            "'LLMCostRecord' must be in core.models.__all__"
        )

    def test_ac4_has_repr_method(self) -> None:
        """AC-4: LLMCostRecord has __repr__ method (not inherited default)."""
        from core.models.cost import LLMCostRecord

        # __repr__ should be defined on the class itself, not just inherited from object
        assert "__repr__" in LLMCostRecord.__dict__, (
            "LLMCostRecord must define its own __repr__ method"
        )

    def test_ac4_alembic_migration_002_exists(self) -> None:
        """AC-4: Alembic migration file 002_* exists in alembic/versions/."""
        versions_dir = PROJECT_ROOT / "alembic" / "versions"
        migration_files = list(versions_dir.glob("002_*"))
        assert len(migration_files) > 0, (
            "Alembic migration 002_* must exist in alembic/versions/"
        )

    def test_ac4_alembic_migration_002_has_llm_cost_tracking(self) -> None:
        """AC-4: Alembic migration 002 references llm_cost_tracking table."""
        versions_dir = PROJECT_ROOT / "alembic" / "versions"
        migration_files = list(versions_dir.glob("002_*"))
        assert len(migration_files) > 0, "Migration 002_* must exist"

        content = migration_files[0].read_text()
        assert "llm_cost_tracking" in content, (
            "Migration 002 must reference 'llm_cost_tracking' table"
        )

    def test_ac4_alembic_migration_002_down_revision(self) -> None:
        """AC-4: Alembic migration 002 has down_revision = '001'."""
        versions_dir = PROJECT_ROOT / "alembic" / "versions"
        migration_files = list(versions_dir.glob("002_*"))
        assert len(migration_files) > 0, "Migration 002_* must exist"

        content = migration_files[0].read_text()
        assert "001" in content, "Migration 002 must have down_revision referencing '001'"


# ==============================================================================
# AC-5: measure_time async context manager
# ==============================================================================


@pytest.mark.acceptance
class TestAC5MeasureTimeContextManager:
    """AC-5: measure_time async context manager in core/middleware/performance.py.

    Given: No NFR performance instrumentation exists
    When: core/middleware/performance.py is implemented with measure_time
    Then: async with measure_time("op") as timer: ... timer.elapsed (seconds)
    And: structlog performance_measurement event is emitted
    And: Log includes operation, elapsed_seconds, category fields
    """

    def test_ac5_measure_time_importable(self) -> None:
        """AC-5: measure_time can be imported from core.middleware.performance."""
        from core.middleware.performance import measure_time

        assert measure_time is not None

    def test_ac5_measure_time_is_callable(self) -> None:
        """AC-5: measure_time is callable (context manager factory)."""
        from core.middleware.performance import measure_time

        assert callable(measure_time)

    def test_ac5_measure_time_is_async_context_manager(self) -> None:
        """AC-5: measure_time returns an async context manager."""
        from core.middleware.performance import measure_time

        result = measure_time("test_op")
        # Async context managers have __aenter__ and __aexit__
        assert hasattr(result, "__aenter__"), "measure_time must return an async context manager"
        assert hasattr(result, "__aexit__"), "measure_time must return an async context manager"

    def test_ac5_timer_result_class_exists(self) -> None:
        """AC-5: TimerResult class exists in core.middleware.performance."""
        from core.middleware.performance import TimerResult

        assert TimerResult is not None

    def test_ac5_timer_result_has_elapsed_attribute(self) -> None:
        """AC-5: TimerResult has 'elapsed' attribute."""
        from core.middleware.performance import TimerResult

        # Check that TimerResult dataclass/class has elapsed field
        timer = TimerResult(operation="test", category="system")
        assert hasattr(timer, "elapsed"), "TimerResult must have 'elapsed' attribute"

    def test_ac5_measure_time_accepts_category_param(self) -> None:
        """AC-5: measure_time accepts 'category' parameter with default 'system'."""
        from core.middleware.performance import measure_time

        sig = inspect.signature(measure_time)
        assert "category" in sig.parameters, (
            f"measure_time must have 'category' param, got: {list(sig.parameters)}"
        )
        param = sig.parameters["category"]
        assert param.default == "system", (
            f"category default must be 'system', got: {param.default}"
        )

    def test_ac5_performance_py_file_exists(self) -> None:
        """AC-5: core/middleware/performance.py file exists."""
        perf_file = PROJECT_ROOT / "core" / "middleware" / "performance.py"
        assert perf_file.exists(), "core/middleware/performance.py must exist"


# ==============================================================================
# AC-6: measure_performance decorator
# ==============================================================================


@pytest.mark.acceptance
class TestAC6MeasurePerformanceDecorator:
    """AC-6: measure_performance decorator supporting sync/async functions.

    Given: Performance instrumentation utility is implemented
    When: @measure_performance(operation="op", category="system") is applied
    Then: Function execution time is automatically measured and logged
    And: Both sync and async functions are supported
    And: category parameter distinguishes "system" vs "llm"
    """

    def test_ac6_measure_performance_importable(self) -> None:
        """AC-6: measure_performance can be imported from core.middleware.performance."""
        from core.middleware.performance import measure_performance

        assert measure_performance is not None

    def test_ac6_measure_performance_is_callable(self) -> None:
        """AC-6: measure_performance is callable (decorator factory)."""
        from core.middleware.performance import measure_performance

        assert callable(measure_performance)

    def test_ac6_measure_performance_returns_decorator(self) -> None:
        """AC-6: measure_performance(operation=...) returns a decorator (callable)."""
        from core.middleware.performance import measure_performance

        decorator = measure_performance(operation="test_op", category="system")
        assert callable(decorator), "measure_performance must return a callable decorator"

    def test_ac6_decorator_wraps_sync_function(self) -> None:
        """AC-6: measure_performance decorator can wrap a sync function."""
        from core.middleware.performance import measure_performance

        @measure_performance(operation="sync_test", category="system")
        def sample_sync() -> str:
            return "sync_result"

        assert callable(sample_sync)

    def test_ac6_decorator_wraps_async_function(self) -> None:
        """AC-6: measure_performance decorator can wrap an async function."""
        from core.middleware.performance import measure_performance

        @measure_performance(operation="async_test", category="llm")
        async def sample_async() -> str:
            return "async_result"

        assert asyncio.iscoroutinefunction(sample_async)

    def test_ac6_measure_performance_accepts_operation_param(self) -> None:
        """AC-6: measure_performance accepts 'operation' parameter."""
        from core.middleware.performance import measure_performance

        sig = inspect.signature(measure_performance)
        assert "operation" in sig.parameters, (
            f"measure_performance must have 'operation' param, got: {list(sig.parameters)}"
        )

    def test_ac6_measure_performance_accepts_category_param(self) -> None:
        """AC-6: measure_performance accepts 'category' parameter."""
        from core.middleware.performance import measure_performance

        sig = inspect.signature(measure_performance)
        assert "category" in sig.parameters, (
            f"measure_performance must have 'category' param, got: {list(sig.parameters)}"
        )

    def test_ac6_exported_from_core_middleware(self) -> None:
        """AC-6: measure_performance is importable from core.middleware."""
        from core.middleware import measure_performance

        assert measure_performance is not None


# ==============================================================================
# DI Wiring Verification
# ==============================================================================


@pytest.mark.acceptance
class TestDIWiringCostTrackerAndPerformance:
    """DI wiring: LLMCostTracker and performance utilities properly exported.

    Verifies that core/middleware/__init__.py exports LLMCostTracker,
    measure_time, and measure_performance so that other modules can import them.
    """

    def test_di_cost_tracker_accepts_session_factory(self) -> None:
        """DI: LLMCostTracker(session_factory=mock) can be instantiated."""
        from core.middleware.cost_tracker import LLMCostTracker

        mock_factory = MagicMock()
        tracker = LLMCostTracker(session_factory=mock_factory)
        assert tracker is not None

    def test_di_cost_tracker_stores_session_factory(self) -> None:
        """DI: LLMCostTracker._session_factory stores the injected factory."""
        from core.middleware.cost_tracker import LLMCostTracker

        mock_factory = MagicMock()
        tracker = LLMCostTracker(session_factory=mock_factory)
        assert tracker._session_factory is mock_factory

    def test_di_cost_tracker_exported_from_core_middleware(self) -> None:
        """DI: LLMCostTracker is importable from core.middleware."""
        from core.middleware import LLMCostTracker

        assert LLMCostTracker is not None

    def test_di_cost_tracker_in_middleware_all(self) -> None:
        """DI: 'LLMCostTracker' is included in core.middleware.__all__."""
        import core.middleware

        assert hasattr(core.middleware, "__all__"), "core.middleware must define __all__"
        assert "LLMCostTracker" in core.middleware.__all__, (
            "'LLMCostTracker' must be in core.middleware.__all__"
        )

    def test_di_measure_time_exported_from_core_middleware(self) -> None:
        """DI: measure_time is importable from core.middleware."""
        from core.middleware import measure_time

        assert measure_time is not None

    def test_di_measure_time_in_middleware_all(self) -> None:
        """DI: 'measure_time' is included in core.middleware.__all__."""
        import core.middleware

        assert "measure_time" in core.middleware.__all__, (
            "'measure_time' must be in core.middleware.__all__"
        )

    def test_di_measure_performance_exported_from_core_middleware(self) -> None:
        """DI: measure_performance is importable from core.middleware."""
        from core.middleware import measure_performance

        assert measure_performance is not None

    def test_di_measure_performance_in_middleware_all(self) -> None:
        """DI: 'measure_performance' is included in core.middleware.__all__."""
        import core.middleware

        assert "measure_performance" in core.middleware.__all__, (
            "'measure_performance' must be in core.middleware.__all__"
        )
