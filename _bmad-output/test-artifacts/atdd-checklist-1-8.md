# ATDD Checklist — Story 1.8: LLM API 비용 추적 미들웨어 및 성능 계측 유틸리티

## 인수 테스트 파일
- `tests/acceptance/test_story_1_8_llm_cost_tracking.py`

## AC 매핑

### AC-1: LLMCostTracker 클래스 구현 (13 tests)
| # | 테스트 | 검증 항목 |
|---|--------|----------|
| 1 | `test_ac1_cost_tracker_importable` | LLMCostTracker import 가능 |
| 2 | `test_ac1_cost_tracker_is_class` | LLMCostTracker가 클래스 타입 |
| 3 | `test_ac1_track_call_method_exists` | track_call 메서드 존재 |
| 4 | `test_ac1_track_call_is_async` | track_call이 async 메서드 |
| 5 | `test_ac1_track_call_signature_has_module_param` | module 파라미터 존재 |
| 6 | `test_ac1_track_call_signature_has_operation_param` | operation 파라미터 존재 |
| 7 | `test_ac1_track_call_signature_has_provider_param` | provider 파라미터 존재 |
| 8 | `test_ac1_track_call_signature_has_model_param` | model 파라미터 존재 |
| 9 | `test_ac1_track_call_signature_has_input_tokens_param` | input_tokens 파라미터 존재 |
| 10 | `test_ac1_track_call_signature_has_output_tokens_param` | output_tokens 파라미터 존재 |
| 11 | `test_ac1_track_call_signature_has_pipeline_run_id_param` | pipeline_run_id 파라미터 존재 |
| 12 | `test_ac1_track_call_pipeline_run_id_default_none` | pipeline_run_id 기본값 None |
| 13 | `test_ac1_constructor_accepts_session_factory` | 생성자에 session_factory 파라미터 존재 |

### AC-2: 모델별 토큰 비용 테이블 (12 tests)
| # | 테스트 | 검증 항목 |
|---|--------|----------|
| 1 | `test_ac2_cost_per_1k_tokens_exists` | COST_PER_1K_TOKENS 클래스 속성 존재 |
| 2 | `test_ac2_cost_per_1k_tokens_is_dict` | COST_PER_1K_TOKENS가 dict 타입 |
| 3 | `test_ac2_gpt_4o_registered` | gpt-4o 모델 등록 |
| 4 | `test_ac2_gpt_4o_mini_registered` | gpt-4o-mini 모델 등록 |
| 5 | `test_ac2_claude_3_5_sonnet_registered` | claude-3-5-sonnet 모델 등록 |
| 6 | `test_ac2_claude_3_haiku_registered` | claude-3-haiku 모델 등록 |
| 7 | `test_ac2_each_model_has_input_key` | 각 모델에 input 키 존재 |
| 8 | `test_ac2_each_model_has_output_key` | 각 모델에 output 키 존재 |
| 9 | `test_ac2_default_cost_exists` | _DEFAULT_COST 클래스 속성 존재 |
| 10 | `test_ac2_default_cost_has_input_key` | _DEFAULT_COST에 input 키 존재 |
| 11 | `test_ac2_default_cost_has_output_key` | _DEFAULT_COST에 output 키 존재 |
| 12 | `test_ac2_estimate_cost_method_exists` | _estimate_cost 메서드 존재 |

### AC-3: 비용 상한 검사 (7 tests)
| # | 테스트 | 검증 항목 |
|---|--------|----------|
| 1 | `test_ac3_check_budget_method_exists` | check_budget 메서드 존재 |
| 2 | `test_ac3_check_budget_is_async` | check_budget이 async 메서드 |
| 3 | `test_ac3_check_budget_has_pipeline_run_id_param` | pipeline_run_id 파라미터 존재 |
| 4 | `test_ac3_check_budget_has_limit_usd_param` | limit_usd 파라미터 존재 |
| 5 | `test_ac3_cost_limit_exceeded_error_importable` | CostLimitExceededError import 가능 |
| 6 | `test_ac3_cost_limit_exceeded_error_has_error_code` | error_code 속성 지원 |
| 7 | `test_ac3_cost_limit_exceeded_error_has_details` | details에 total_cost/limit 포함 |

### AC-4: llm_cost_tracking 테이블 ORM + Alembic (21 tests)
| # | 테스트 | 검증 항목 |
|---|--------|----------|
| 1 | `test_ac4_llm_cost_record_importable` | LLMCostRecord import 가능 |
| 2 | `test_ac4_tablename_is_llm_cost_tracking` | __tablename__ == "llm_cost_tracking" |
| 3 | `test_ac4_has_id_column` | id 컬럼 존재 (UUID PK) |
| 4 | `test_ac4_has_pipeline_run_id_column` | pipeline_run_id 컬럼 존재 |
| 5 | `test_ac4_has_module_column` | module 컬럼 존재 |
| 6 | `test_ac4_has_operation_column` | operation 컬럼 존재 |
| 7 | `test_ac4_has_provider_column` | provider 컬럼 존재 |
| 8 | `test_ac4_has_model_column` | model 컬럼 존재 |
| 9 | `test_ac4_has_input_tokens_column` | input_tokens 컬럼 존재 |
| 10 | `test_ac4_has_output_tokens_column` | output_tokens 컬럼 존재 |
| 11 | `test_ac4_has_estimated_cost_usd_column` | estimated_cost_usd 컬럼 존재 |
| 12 | `test_ac4_has_created_at_column` | created_at 컬럼 존재 (TimestampMixin) |
| 13 | `test_ac4_has_updated_at_column` | updated_at 컬럼 존재 (TimestampMixin) |
| 14 | `test_ac4_pipeline_run_id_is_nullable` | pipeline_run_id nullable (FK 보류) |
| 15 | `test_ac4_inherits_timestamp_mixin` | TimestampMixin 상속 확인 |
| 16 | `test_ac4_inherits_base` | Base 상속 확인 |
| 17 | `test_ac4_exported_from_core_models` | core.models에서 import 가능 |
| 18 | `test_ac4_in_core_models_all` | core.models.__all__에 포함 |
| 19 | `test_ac4_has_repr_method` | __repr__ 메서드 존재 (자체 정의) |
| 20 | `test_ac4_alembic_migration_002_exists` | 002_* 마이그레이션 파일 존재 |
| 21 | `test_ac4_alembic_migration_002_has_llm_cost_tracking` | 마이그레이션에 llm_cost_tracking 참조 |
| 22 | `test_ac4_alembic_migration_002_down_revision` | down_revision이 '001' 참조 |

### AC-5: measure_time 컨텍스트 매니저 (7 tests)
| # | 테스트 | 검증 항목 |
|---|--------|----------|
| 1 | `test_ac5_measure_time_importable` | measure_time import 가능 |
| 2 | `test_ac5_measure_time_is_callable` | measure_time이 callable |
| 3 | `test_ac5_measure_time_is_async_context_manager` | async context manager 반환 (__aenter__/__aexit__) |
| 4 | `test_ac5_timer_result_class_exists` | TimerResult 클래스 존재 |
| 5 | `test_ac5_timer_result_has_elapsed_attribute` | TimerResult에 elapsed 속성 |
| 6 | `test_ac5_measure_time_accepts_category_param` | category 파라미터 (기본값 "system") |
| 7 | `test_ac5_performance_py_file_exists` | core/middleware/performance.py 파일 존재 |

### AC-6: measure_performance 데코레이터 (8 tests)
| # | 테스트 | 검증 항목 |
|---|--------|----------|
| 1 | `test_ac6_measure_performance_importable` | measure_performance import 가능 |
| 2 | `test_ac6_measure_performance_is_callable` | measure_performance가 callable |
| 3 | `test_ac6_measure_performance_returns_decorator` | measure_performance()가 callable 반환 |
| 4 | `test_ac6_decorator_wraps_sync_function` | 동기 함수 래핑 가능 |
| 5 | `test_ac6_decorator_wraps_async_function` | 비동기 함수 래핑 가능 (iscoroutinefunction 유지) |
| 6 | `test_ac6_measure_performance_accepts_operation_param` | operation 파라미터 존재 |
| 7 | `test_ac6_measure_performance_accepts_category_param` | category 파라미터 존재 |
| 8 | `test_ac6_exported_from_core_middleware` | core.middleware에서 import 가능 |

### DI 배선 검증 (8 tests)
| # | 테스트 | 검증 항목 |
|---|--------|----------|
| 1 | `test_di_cost_tracker_accepts_session_factory` | LLMCostTracker(session_factory=mock) 생성 가능 |
| 2 | `test_di_cost_tracker_stores_session_factory` | _session_factory에 주입된 값 저장 |
| 3 | `test_di_cost_tracker_exported_from_core_middleware` | from core.middleware import LLMCostTracker 가능 |
| 4 | `test_di_cost_tracker_in_middleware_all` | core.middleware.__all__에 LLMCostTracker 포함 |
| 5 | `test_di_measure_time_exported_from_core_middleware` | from core.middleware import measure_time 가능 |
| 6 | `test_di_measure_time_in_middleware_all` | core.middleware.__all__에 measure_time 포함 |
| 7 | `test_di_measure_performance_exported_from_core_middleware` | from core.middleware import measure_performance 가능 |
| 8 | `test_di_measure_performance_in_middleware_all` | core.middleware.__all__에 measure_performance 포함 |

## 테스트 합계

| AC | 테스트 수 | 예상 RED 상태 | 비고 |
|----|----------|-------------|------|
| AC-1 | 13 | 13 FAIL | cost_tracker.py 미존재 |
| AC-2 | 12 | 12 FAIL | cost_tracker.py 미존재 |
| AC-3 | 7 | 5 FAIL, 2 PASS | CostLimitExceededError는 이미 존재 (Story 1.3) |
| AC-4 | 22 | 22 FAIL | cost.py, 마이그레이션 미존재 |
| AC-5 | 7 | 7 FAIL | performance.py 미존재 |
| AC-6 | 8 | 8 FAIL | performance.py 미존재 |
| DI | 8 | 8 FAIL | __init__.py 미갱신 |
| **합계** | **77** | **75 FAIL, 2 PASS** | |

## Dev 구현 체크리스트

Story 1.8 구현 시 아래 항목을 순서대로 진행하면 모든 테스트가 GREEN으로 전환됩니다.

### 1단계: LLMCostRecord ORM 모델 (AC-4)

- [ ] `core/models/cost.py` 생성
  - `LLMCostRecord(TimestampMixin, Base)` 클래스
  - `__tablename__ = "llm_cost_tracking"`
  - 컬럼: `pipeline_run_id` (Uuid, nullable=True), `module` (String(50)), `operation` (String(100)), `provider` (String(50)), `model` (String(100)), `input_tokens` (Integer), `output_tokens` (Integer), `estimated_cost_usd` (Float)
  - `__repr__` 메서드 구현
  - docstring에 데이터 보존 정책(1년) + FK 보류 사유 명시
- [ ] `core/models/__init__.py` 업데이트
  - `LLMCostRecord` import 및 `__all__` 추가
- [ ] `alembic/versions/002_create_llm_cost_tracking_table.py` 생성
  - `down_revision = "001"`
  - `upgrade()`: llm_cost_tracking 테이블 생성 + pipeline_run_id 인덱스
  - `downgrade()`: `op.drop_table("llm_cost_tracking")`

### 2단계: LLMCostTracker 구현 (AC-1, AC-2, AC-3)

- [ ] `core/middleware/cost_tracker.py` 생성
  - `LLMCostTracker` 클래스
  - `__init__(self, session_factory)` — DB 세션 팩토리 주입
  - `COST_PER_1K_TOKENS` 클래스 속성 (gpt-4o, gpt-4o-mini, claude-3-5-sonnet, claude-3-haiku)
  - `_DEFAULT_COST` 클래스 속성 (미등록 모델 fallback)
  - `_estimate_cost(model, input_tokens, output_tokens) -> float`
  - `async track_call(module, operation, provider, model, input_tokens, output_tokens, pipeline_run_id=None) -> LLMCostRecord`
  - `async check_budget(pipeline_run_id, limit_usd) -> bool` — CostLimitExceededError 발생
  - structlog `llm_api_call` 이벤트 출력

### 3단계: 성능 계측 유틸리티 (AC-5, AC-6)

- [ ] `core/middleware/performance.py` 생성
  - `TimerResult` 데이터 클래스 (elapsed 속성)
  - `measure_time(operation, category="system")` async 컨텍스트 매니저
  - `measure_performance(operation, category="system")` 데코레이터 (동기/비동기 지원)
  - structlog `performance_measurement` 이벤트 출력

### 4단계: DI 배선 및 export (DI)

- [ ] `core/middleware/__init__.py` 업데이트
  - `LLMCostTracker`, `measure_time`, `measure_performance` import
  - `__all__` 설정

### 5단계: 품질 검사

- [ ] `ruff check .` 통과
- [ ] `pytest tests/acceptance/test_story_1_8_llm_cost_tracking.py -v` 전체 PASS
- [ ] `pytest --cov=app --cov=core --cov=modules --cov-report=term-missing` 커버리지 80% 이상
- [ ] 기존 테스트 회귀 없음 확인

## 참고 사항

- **Mock 사용 최소화**: DI 배선 테스트에서만 MagicMock 사용 (DB session_factory는 외부 서비스)
- **AC-3 CostLimitExceededError**: Story 1.3에서 이미 구현 완료 → AC-3 일부 테스트(5, 6, 7)는 PASS 가능
- **Alembic 마이그레이션**: 파일 존재 + 내용 검증 수준. 실제 DB 마이그레이션 실행은 구현 후 수동 확인
- **비용 공식 검증**: 인수 테스트에서는 _estimate_cost 메서드 존재 확인만. 계산 정확성은 단위 테스트에서 검증
