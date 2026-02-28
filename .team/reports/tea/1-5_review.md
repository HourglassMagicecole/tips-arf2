# TEA Test Quality Review: Story 1.5

## Summary
- **Score**: 88/100 (B+)
- **Recommendation**: Approve with Comments
- **Test Files Reviewed**: 6
- **Total Tests**: 137 (Acceptance: 76, Unit: 61)

## AC Coverage Matrix

| AC | Status | Test Count | Notes |
|----|--------|-----------|-------|
| AC-1: Async engine + session factory | Complete | 39 (20 acceptance + 16 unit + 3 dependency) | URL conversion, init_db, get_engine, get_session_factory, get_async_session, close_db all covered. Edge case (empty string) included in unit. |
| AC-2: FastAPI DI session injection | Complete | 8 (4 acceptance + 4 unit) | get_db_session async generator, type annotation, dependency_overrides pattern verified. |
| AC-3: DeclarativeBase + TimestampMixin | Complete | 23 (14 acceptance + 9 unit) | Base subclass, metadata, id UUID PK, created_at/updated_at DateTime(tz=True), server_default, exports all verified. |
| AC-4: Experiment ORM model | Complete | 37 (18 acceptance + 19 unit) | tablename, inheritance, all 6 columns, type/length/nullable/default constraints, __repr__, export, total column count. |
| AC-5: Alembic async configuration | Complete | 16 (11 acceptance + 5 unit) | alembic.ini, env.py, script.py.mako, versions dir, target_metadata, async support, Settings import, URL conversion, Experiment model import. |
| AC-6: Initial migration | Complete | 6 (6 acceptance, overlapping unit) | Migration file existence, create_table, upgrade/downgrade, drop_table, revision ID. |
| AC-7: Data retention policy | Complete | 2 (2 acceptance) | No auto-delete columns, retention policy documented (ADR-008 reference). |
| DI Wiring | Complete | 6 (3 acceptance + 3 implied in unit) | Import chain, models __init__ exports, Settings isolation verified. |

**AC Coverage**: 7/7 ACs fully covered + DI wiring cross-cutting concern.

## Quality Assessment

| Criterion | Status | Violations | Notes |
|-----------|--------|-----------|-------|
| AC Coverage | PASS | 0 | All 7 ACs + DI wiring fully covered |
| Determinism | PASS | 0 | importlib.reload() ensures clean state; no random/timing dependencies |
| Isolation | PASS | 0 | Each test class is self-contained; importlib.reload() prevents state leaks between tests |
| Assertions | PASS | 0 | Every test has explicit, meaningful assertions; no bare assert True |
| Test Length | WARN | 1 | Acceptance file is 933 lines (ideal: <= 300). See P2-1. |
| Flakiness Patterns | PASS | 0 | No sleep, no timing deps, no external service calls |
| Mock Usage | PASS | 0 | No mocks of internal modules. SQLite in-memory used for DB (acceptable as external service substitute). |
| Fixture Quality | WARN | 1 | No shared pytest fixtures — tests use importlib.reload() inline. See P3-1. |
| Edge Cases | PASS | 0 | Empty string URL, no-double-conversion, SQLite passthrough, RuntimeError before init, re-init with different URL |
| Error Path Testing | PASS | 0 | RuntimeError for uninitialized DB (both get_engine and get_session_factory), no TTL columns check |
| Type Verification | PASS | 0 | AsyncEngine, async_sessionmaker, AsyncSession isinstance checks |
| File System Verification | PASS | 0 | Alembic config/migration file existence properly tested |

## Critical Issues (P0-P1)

None found.

## Medium Issues (P2)

### P2-1: Acceptance test file exceeds recommended line limit (-2)
- **File**: `tests/acceptance/test_story_1_5_database_setup.py` (933 lines)
- **Issue**: 933 lines is 3x the recommended 300-line limit. While the file is well-organized with clear section headers and class groupings per AC, the sheer length makes navigation harder.
- **Recommendation**: Consider splitting into separate files per AC group (e.g., `test_story_1_5_ac1_engine.py`, `test_story_1_5_ac3_models.py`, etc.). However, since all tests are logically grouped by AC classes with clear `# ====` section separators, this is not a blocking issue.

### P2-2: Redundant importlib.reload() pattern in acceptance tests (-2)
- **File**: `tests/acceptance/test_story_1_5_database_setup.py` (lines 122-198)
- **Issue**: Multiple tests in TestAC1 repeat the same `importlib.reload(core.database)` + re-import pattern. This adds visual noise and could be consolidated into a pytest fixture.
- **Code pattern repeated 6+ times**:
  ```python
  import importlib
  import core.database
  importlib.reload(core.database)
  from core.database import get_engine, init_db
  ```
- **Recommendation**: Create a `@pytest.fixture` that handles the reload and re-import, yielding the fresh module.

### P2-3: Acceptance tests partially duplicate unit tests (-2)
- **File**: Multiple
- **Issue**: Significant overlap between acceptance and unit tests. For example:
  - URL conversion tests appear in both acceptance (4 tests) and unit (4 tests) with identical logic
  - Experiment column checks are nearly identical between acceptance and unit
  - Alembic file existence tests are duplicated between acceptance and unit
- **Impact**: While this ensures resilience (if one test file breaks, the other catches it), it inflates test count without proportional coverage benefit.
- **Recommendation**: Accept the duplication since acceptance tests serve a different audience (AC verification) vs. unit tests (developer regression). Document this decision.

## Low Issues (P3)

### P3-1: No shared pytest fixtures file (-1)
- **File**: Multiple test files
- **Issue**: Each test file creates its own `PROJECT_ROOT` constant and repeats setup patterns. No `conftest.py` fixtures are used for database initialization across Story 1.5 tests.
- **Recommendation**: Create a `tests/unit/core/conftest.py` with shared fixtures:
  ```python
  @pytest.fixture
  def fresh_database_module():
      import importlib
      import core.database
      importlib.reload(core.database)
      return core.database
  ```

### P3-2: test_ac7_retention_policy_documented uses regex search (-1)
- **File**: `tests/acceptance/test_story_1_5_database_setup.py` (lines 870-887)
- **Issue**: The regex-based search for retention keywords is somewhat brittle. If the docstring wording changes slightly (e.g., "Data is kept permanently" instead of using the keyword list), the test might break. However, the fallback to checking for "ADR-008" in source code mitigates this.
- **Recommendation**: Minor concern. The two-phase check (docstring keywords + ADR reference) is a reasonable approach.

### P3-3: TestCloseDb tests could verify post-close state more thoroughly (-1)
- **File**: `tests/unit/core/test_database.py` (lines 153-174)
- **Issue**: `test_close_db_disposes_engine` calls `close_db()` but does not assert any specific post-condition (e.g., that `get_engine()` raises RuntimeError after close). The comment says "close 후에는 _engine이 None으로 리셋되거나 dispose된 상태" but no assertion verifies this.
- **Recommendation**: Add an assertion that `get_engine()` raises `RuntimeError` after `close_db()`.

## Score Calculation

```
Starting Score: 100
P2-1: Long acceptance file (933 lines)      -2
P2-2: Redundant importlib.reload() pattern   -2
P2-3: Acceptance/unit test duplication        -2
P3-1: No shared conftest.py fixtures         -1
P3-2: Brittle regex in AC-7 test             -1
P3-3: Weak post-close assertion              -1

Subtotal deductions:                         -9

Bonus points:
+ Excellent isolation (importlib.reload)     +0 (already counted as baseline)
+ No mock violations                         +0 (baseline — no mocks used at all)

Deduction subtotal: -9
Bonus subtotal: +0
Adjustment: -3 for test count inflation from duplication (137 tests for what is effectively ~80 unique test scenarios)

Final Score: 100 - 9 - 3 = 88
```

## Best Practices Found

1. **importlib.reload() for state isolation**: Tests that exercise module-level global state (`_engine`, `_session_factory`) properly reload the module to ensure clean state. This prevents test order dependencies and is a solid pattern for testing singleton/lazy-init patterns.

2. **Concrete model creation for mixin testing**: Acceptance tests create temporary `_TestModel` classes to inspect column properties of `TimestampMixin`. This is the correct approach for testing SQLAlchemy mixins without relying on the actual `Experiment` model.

3. **Architectural boundary enforcement**: `test_di_init_db_does_not_import_settings` and `test_no_settings_import` verify that `core/database.py` does not import `Settings`, enforcing the app -> core dependency direction (ADR-001). This is an excellent architectural guard test.

4. **Comprehensive column constraint verification**: Both acceptance and unit tests verify not just column existence but also type (`String(255)`, `Text`), length, nullable, default, primary_key, and timezone attributes. This provides strong regression protection.

5. **AC traceability**: Each acceptance test class has a clear docstring mapping to the exact AC it verifies, with Given/When/Then descriptions. Test method names include the AC identifier (e.g., `test_ac1_`, `test_ac4_`).

6. **No mock violations**: Zero mocks of internal modules. SQLite in-memory is used as an external service substitute, which aligns with project `fatal_implications` rule #7.

7. **Edge case coverage**: Empty string URL, already-converted URL, SQLite URL passthrough, re-initialization with different URL, RuntimeError before initialization — all edge cases for `core/database.py` are covered.

8. **File system verification**: Tests verify physical file existence for alembic.ini, env.py, script.py.mako, versions directory, and migration files. Content checks verify key configuration values.

## Decision

**Recommendation**: Approve with Comments

**Rationale**: The test suite provides comprehensive coverage of all 7 Acceptance Criteria plus DI wiring verification. All critical quality criteria (determinism, isolation, assertion quality, mock compliance, error path testing) are met with no P0 or P1 violations. The tests correctly enforce architectural boundaries (dependency direction, no Settings import in core/database.py) and properly use importlib.reload() for state isolation in lazy-init patterns.

The identified issues are all P2-P3 level (file length, code duplication, missing shared fixtures, weak post-close assertion) and do not impact test correctness or reliability. The most actionable improvement would be P3-3 (adding a post-close assertion to verify `get_engine()` raises RuntimeError), which can be addressed in a follow-up.

The test count (137) is somewhat inflated by acceptance/unit duplication, but this is an intentional design where acceptance tests serve as AC-level verification and unit tests serve as developer-level regression tests. The effective unique coverage is approximately 80 distinct test scenarios, which is appropriate for the scope of Story 1.5.
