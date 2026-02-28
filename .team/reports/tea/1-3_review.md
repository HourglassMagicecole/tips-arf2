# TEA Test Quality Review: Story 1.3

**Story:** 1.3 — 도메인 예외 계층 및 구조화 로깅 구성
**Reviewer:** TEA (Test Architect)
**Date:** 2026-02-28
**Dev Report:** `.team/reports/dev/1-3.md`

---

## 1. 판정: Approved

**점수: 91/100**

Story 1.3의 테스트는 3개 AC를 빠짐없이 검증하고 있으며, 테스트 구조와 품질 모두 우수합니다.
Mock 미사용(fatal_implications #7 준수), 실제 객체만 사용한 테스트, DI 배선 검증까지 포함되어 있습니다.

---

## 2. 테스트 실행 결과

| 구분 | 결과 |
|------|------|
| 인수 테스트 (acceptance) | **58 passed** / 0 failed |
| 단위 테스트 (unit) | **84 passed** / 0 failed |
| 통합 테스트 (integration) | **21 passed** / 0 failed |
| **Story 1.3 전체** | **163 passed** / 0 failed |
| 전체 스위트 | **418 passed**, 2 failed, 8 errors (Docker 테스트 — Story 1.1 기존 이슈) |
| 커버리지 | **92.36%** (80% 기준 충족) |
| 린트 | ruff check: All checks passed |

### 모듈별 커버리지

| 파일 | 커버리지 | 미커버 라인 |
|------|----------|-------------|
| core/exceptions.py | 100% | 없음 |
| core/logging.py | 100% | 없음 |
| app/error_handlers.py | 100% | 없음 |
| app/main.py | 88% | lines 63-67 (모듈 레벨 try/except — Story 1.2 기존 코드) |

---

## 3. AC 커버리지 매트릭스

### AC-1: 예외 클래스 계층 정의

| 검증 항목 | 인수 테스트 | 단위 테스트 | 판정 |
|-----------|:---------:|:---------:|:----:|
| ARFBaseError가 Exception 상속 | test_ac1_arfbaseerror_is_exception_subclass | test_inherits_from_exception | Complete |
| message/error_code/details 필드 | test_ac1_arfbaseerror_fields | test_fields_stored_correctly | Complete |
| details 기본값 빈 dict | test_ac1_arfbaseerror_details_default_empty_dict | test_details_defaults_to_empty_dict | Complete |
| details=None → 빈 dict | — | test_details_none_becomes_empty_dict | Complete |
| str(exc) == message | test_ac1_arfbaseerror_str_equals_message | test_str_equals_message | Complete |
| 모듈별 예외 6개 import | test_ac1_module_exceptions_importable | parametrize 6개 | Complete |
| 모듈별 예외 ARFBaseError 하위 | test_ac1_module_exceptions_are_arfbaseerror_subclass | test_is_arfbaseerror_subclass (x6) | Complete |
| 모듈별 예외 isinstance 검증 | test_ac1_module_exception_isinstance_check | test_instance_isinstance_of_arfbaseerror (x6) | Complete |
| 모듈별 예외 필드 상속 | test_ac1_module_exceptions_have_fields | test_inherits_fields (x6) | Complete |
| 인프라 예외 6개 import | test_ac1_infra_exceptions_importable | parametrize 6개 | Complete |
| 인프라 예외 ARFBaseError 하위 | test_ac1_infra_exceptions_are_arfbaseerror_subclass | test_is_arfbaseerror_subclass (x6) | Complete |
| 2단계 상속 (3개 → ExternalServiceError) | test_ac1_promptfoo_*_is_external_service_error, test_ac1_llmapi_error_is_external_service_error | test_is_external_service_error_subclass (x3) | Complete |
| CostLimitExceededError NOT ExternalServiceError | test_ac1_cost_limit_not_external_service_error | test_not_external_service_error, test_is_direct_arfbaseerror_subclass | Complete |
| except ARFBaseError로 12개 모두 catch | test_ac1_except_arfbaseerror_catches_all_exceptions | test_all_12_exceptions_caught_by_arfbaseerror | Complete |
| 모듈별 예외 NOT ExternalServiceError | — | test_not_external_service_error_subclass (x6) | Complete |

**AC-1 판정: Complete** — 12개 클래스, 필드, 상속 관계, 2단계 상속, CostLimit 분리 모두 검증됨

### AC-2: 전역 에러 핸들러

| 검증 항목 | 인수 테스트 | 통합 테스트 | 단위 테스트 | 판정 |
|-----------|:---------:|:---------:|:---------:|:----:|
| APIResponse 형식 (status/data/error/metadata) | test_ac2_error_response_has_apiresponse_format | test_apiresponse_format_fields, test_error_object_has_code_message_details | — | Complete |
| status="error" | (포함) | test_status_is_error | — | Complete |
| data=null | (포함) | test_data_is_null | — | Complete |
| metadata=null | (포함) | test_metadata_is_null | — | Complete |
| 모듈별 예외 → 400 (6개) | test_ac2_module_exceptions_return_400 (parametrize x6) | test_returns_400 (parametrize x6) | test_module_exceptions_return_400 (parametrize x6) | Complete |
| CostLimitExceededError → 429 | test_ac2_cost_limit_exceeded_returns_429 | test_returns_429 | test_cost_limit_exceeded_returns_429 | Complete |
| StorageError → 502 | test_ac2_storage_error_returns_502 | (parametrize 포함) | test_storage_error_returns_502 | Complete |
| ExternalServiceError → 502 (하위 포함) | test_ac2_external_service_errors_return_502 (parametrize x4) | test_returns_502 (parametrize x5) | test_external_service_subtypes_return_502 (x3) | Complete |
| 미처리 Exception → 500 | test_ac2_unhandled_exception_returns_500 | test_returns_500 | — | Complete |
| 미처리 Exception → APIResponse 형식 | test_ac2_unhandled_exception_has_apiresponse_format | test_apiresponse_format | — | Complete |
| 보안: 원본 메시지 미노출 | test_ac2_unhandled_exception_hides_original_message | test_hides_sensitive_info | — | Complete |
| _get_status_code 함수 직접 테스트 | test_ac2_get_status_code_* (7건) | — | 전체 14건 | Complete |
| ARFBaseError 직접 인스턴스 → 400 | — | — | test_arfbaseerror_returns_400 | Complete |

**AC-2 판정: Complete** — HTTP 매핑(400/429/502/500), APIResponse 형식, 미처리 Exception, 보안 모두 검증됨

### AC-3: 구조화 로깅 설정

| 검증 항목 | 인수 테스트 | 단위 테스트 | 판정 |
|-----------|:---------:|:---------:|:----:|
| JSON 형식 출력 | test_ac3_log_output_is_json | test_output_is_json | Complete |
| ISO 타임스탬프 | test_ac3_log_contains_timestamp_iso | test_log_contains_timestamp | Complete |
| log_level 필드 | test_ac3_log_contains_log_level | test_log_contains_log_level | Complete |
| event(메시지) 필드 | — | test_log_contains_event_message | Complete |
| 컨텍스트 변수 포함 | test_ac3_log_includes_context_variables | test_context_variables_included | Complete |
| 레벨 필터링 (INFO→DEBUG 차단) | test_ac3_log_level_filters_below_threshold | test_debug_filtered_when_info_level | Complete |
| 레벨 필터링 (DEBUG→DEBUG 허용) | test_ac3_log_level_allows_at_threshold | test_debug_allowed_when_debug_level | Complete |
| WARNING >= INFO 허용 | — | test_warning_allowed_when_info_level | Complete |
| TimedRotatingFileHandler backupCount=30 | test_ac3_timed_rotating_handler_configured | test_configures_timed_rotating_handler | Complete |
| 로그 디렉토리 자동 생성 | test_ac3_log_directory_auto_created | test_creates_log_directory | Complete |
| get_logger() → BoundLogger | test_ac3_get_logger_returns_bound_logger | test_returns_logger_with_info_method | Complete |
| get_logger(name) 동작 | test_ac3_get_logger_with_name | test_returns_named_logger | Complete |
| 콘솔 핸들러 설정 | — | test_configures_console_handler | Complete |
| 루트 로거 레벨 일치 | — | test_root_logger_level_matches_config | Complete |
| 다중 호출 시 핸들러 중복 없음 | — | test_no_duplicate_handlers_on_multiple_calls | Complete |

**AC-3 판정: Complete** — JSON 출력, ISO 타임스탬프, 로그 레벨, 컨텍스트 변수, 필터링, 30일 로테이션, 디렉토리 자동 생성 모두 검증됨

### DI 배선 검증

| 검증 항목 | 테스트 | 판정 |
|-----------|--------|:----:|
| create_app이 에러 핸들러 등록 | test_di_create_app_registers_error_handlers | Complete |
| create_app이 미처리 예외 핸들러 등록 | test_di_create_app_registers_unhandled_exception_handler | Complete |
| create_app이 setup_logging 호출 | test_di_create_app_calls_setup_logging | Complete |
| StorageError 502 (전체 통합) | test_di_error_handler_with_storage_error_returns_502 | Complete |
| CostLimit 429 (전체 통합) | test_di_error_handler_with_cost_limit_returns_429 | Complete |
| 헬스체크 정상 동작 | test_di_health_still_works_after_handlers_registered | Complete |

**DI 배선 판정: Complete**

---

## 4. 발견된 이슈

### Critical: 없음

### P2: 없음

### P3 (권장 개선사항)

#### P3-1: 인수 테스트 파일 크기 초과 (979줄)

- **파일:** `tests/acceptance/test_story_1_3_exceptions_logging.py`
- **현황:** 979줄로 300줄 권장 기준의 3배 이상
- **영향:** 가독성 저하, 유지보수 시 특정 AC 테스트를 찾기 어려움
- **권장:** AC별로 파일 분리 (test_story_1_3_ac1.py, test_story_1_3_ac2.py, test_story_1_3_ac3.py)
- **우선순위:** 기능상 문제 없으므로 현재 Story에서 수정 불필요. 향후 Story에서 참고

#### P3-2: `_rename_level_key` 프로세서 직접 테스트 부재

- **파일:** `core/logging.py` line 21-31
- **현황:** `_rename_level_key` 커스텀 프로세서가 간접적으로만 검증됨 (출력에 `log_level` 키 존재 확인). 함수 자체에 대한 단위 테스트는 없음
- **영향:** 프로세서 로직 변경 시 어떤 테스트가 실패할지 명확하지 않음
- **권장:** `_rename_level_key` 함수를 직접 호출하여 `level` → `log_level` 변환을 검증하는 단위 테스트 추가
- **우선순위:** 간접 검증이 되고 있으므로 낮음

#### P3-3: 로그 파일 실제 기록 검증 부재

- **현황:** `TimedRotatingFileHandler`가 설정된 것은 검증하지만, 실제로 로그가 `app.log` 파일에 기록되는지는 검증하지 않음
- **영향:** 핸들러 설정은 되었지만 실제 파일 I/O가 동작하지 않는 엣지 케이스를 놓칠 수 있음
- **권장:** `tmp_path`에 로그 디렉토리를 설정한 후 `setup_logging` + `get_logger().info()` 호출 → `app.log` 파일 존재 및 내용 검증
- **우선순위:** structlog의 PrintLoggerFactory가 stdout으로 출력하므로 표준 logging 파일 핸들러와는 별도 경로. 실환경 동작에 영향 없으나, E2E 검증 시 확인하면 좋음

---

## 5. 테스트 품질 상세 평가

### 5.1 경계값 테스트

| 항목 | 상태 | 비고 |
|------|------|------|
| details=None → 빈 dict | O | test_details_none_becomes_empty_dict |
| details 미전달 → 빈 dict | O | test_details_defaults_to_empty_dict |
| ARFBaseError 직접 인스턴스 → 400 | O | test_arfbaseerror_returns_400 |
| setup_logging 다중 호출 | O | test_no_duplicate_handlers_on_multiple_calls |
| 빈 문자열 message | - | 검증되지 않으나, 기능상 제약 없음 |

### 5.2 에러 케이스 테스트

| 항목 | 상태 | 비고 |
|------|------|------|
| 미처리 Exception → 500 | O | 인수/통합 모두 검증 |
| 보안: 원본 메시지 미노출 | O | "sensitive info" 문자열 비포함 확인 |
| RuntimeError (비도메인 예외) | O | 500 + APIResponse 형식 확인 |

### 5.3 비동기 처리

- 에러 핸들러가 async로 정의되어 있으며, 통합 테스트에서 FastAPI TestClient를 통해 비동기 경로를 실제로 호출하여 검증
- 비동기 관련 이슈 없음

### 5.4 테스트 격리 평가

| 항목 | 상태 | 비고 |
|------|------|------|
| 테스트 간 상태 공유 | 안전 | 각 테스트가 독립적으로 예외 인스턴스 생성 |
| structlog contextvars 클린업 | 안전 | `clear_contextvars()` 호출로 컨텍스트 정리 |
| 로거 설정 간섭 | 주의 | `cache_logger_on_first_use=False`로 대응. `root_logger.handlers.clear()`로 중복 방지. 충분함 |
| 임시 디렉토리 | 안전 | pytest `tmp_path` 픽스처 사용으로 자동 정리 |
| TestClient 격리 | 안전 | 각 fixture에서 새 앱 인스턴스 생성 |

**격리 판정: 양호** — 테스트 간 상태 오염 위험 없음

### 5.5 Mock 사용 범위

- **Mock 사용: 0건** — fatal_implications #7 (Mock으로 내부 모듈 테스트 금지) 준수
- 모든 테스트에서 실제 예외 인스턴스, 실제 structlog 설정, 실제 FastAPI TestClient 사용
- 외부 서비스 호출이 없는 Story이므로 Mock이 필요하지 않음

---

## 6. 테스트 구조/유지보수성

### 명명 규칙

- **인수 테스트:** `test_ac{N}_{검증대상}` 형식 일관됨 (예: `test_ac1_arfbaseerror_fields`)
- **단위 테스트:** 한국어 docstring + 영문 메서드명 혼용, 일관성 유지됨
- **통합 테스트:** 클래스별 논리적 그룹핑 (ResponseFormat, ModuleExceptions, InfraExceptions 등)

### 픽스처 활용

- `test_settings`: conftest.py에서 공유 — 적절함
- `tmp_path`: pytest 내장 — 적절함
- `capsys`: stdout 캡처 — 적절함
- `_app_with_error_routes`: 인수 테스트 내 로컬 픽스처 — 적절함
- `error_test_app`: 통합 테스트 내 로컬 픽스처 — 적절함

### parametrize 활용

- 모듈별 예외 6개, 인프라 예외 6개, ExternalServiceError 하위 3개 등을 `@pytest.mark.parametrize`로 효율적으로 검증
- 반복 코드가 최소화되어 있음

### 파일 크기

| 파일 | 줄 수 | 기준(300줄) | 판정 |
|------|-------|:---------:|:----:|
| test_story_1_3_exceptions_logging.py | 979 | 초과 | P3 |
| test_exceptions.py | 288 | 적합 | OK |
| test_logging.py | 233 | 적합 | OK |
| test_error_handlers.py (unit) | 90 | 적합 | OK |
| test_error_handlers.py (integration) | 257 | 적합 | OK |

---

## 7. 미커버 라인 분석

| 파일 | 미커버 라인 | 원인 | 위험도 |
|------|------------|------|--------|
| app/main.py:63-67 | 모듈 레벨 `try/except` (app = create_app() 실패 시 fallback) | Story 1.2에서 추가된 안전장치. 테스트 환경에서는 환경변수가 설정되어 있어 실패하지 않음 | 낮음 |
| core/tasks/celery_app.py:7-28 | Celery 앱 설정 (Redis 연결 필요) | Story 1.7에서 구현 예정, 현재 스텁 | 없음 |

---

## 8. 종합 평가

### 점수 근거 (91/100)

| 평가 항목 | 배점 | 득점 | 비고 |
|-----------|:----:|:----:|------|
| AC 커버리지 완전성 | 40 | 40 | AC-1, AC-2, AC-3 + DI 배선 모두 Complete |
| 테스트 품질 (경계값/에러) | 20 | 18 | 경계값 충분, 에러 케이스 충분. _rename_level_key 직접 테스트 부재(-2) |
| Mock 규칙 준수 | 15 | 15 | Mock 0건, fatal_implications #7 준수 |
| 테스트 격리 | 10 | 10 | 상태 오염 없음, tmp_path/clear_contextvars 적절 |
| 구조/유지보수성 | 15 | 8 | 명명 일관, parametrize 적절. 인수 테스트 파일 979줄 초과(-7) |
| **합계** | **100** | **91** | |

### 최종 판정

**Approved** — Story 1.3의 테스트는 3개 AC를 빠짐없이 Complete 수준으로 검증하고 있으며, 커버리지 92.36%, Mock 미사용, 테스트 격리 양호합니다. P3 이슈 3건은 모두 기능상 문제가 없으며 향후 개선 참고 사항입니다.
