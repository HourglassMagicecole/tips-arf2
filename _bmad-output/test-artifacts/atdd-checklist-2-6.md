# ATDD Checklist — Story 2.6: M2로 TestSuite 전달 API (ISynthToTest)

## Story 요약

검증을 통과한(PASSED) TestCase만 필터링하여 M2 테스트 모듈로 전달하는 API를 구현한다.
M1Service.transfer_to_m2() 메서드 + POST /api/v1/transfer/testcases 엔드포인트.

---

## AC 목록

| AC | 설명 | 테스트 수 |
|----|------|----------|
| AC-1 | 검증 통과 TestCase만 필터링하여 전달 (S3 저장 + DB 메타데이터) | 10개 |
| AC-2 | 전달 결과 APIResponse 반환 (성공/실패, 건수, 필터링 상세) | 4개 |
| DI 배선 | transfer_to_m2 메서드 존재 + 라우터 등록 + DI 함수 | 11개 |
| **총** | | **25개** |

---

## 생성된 테스트 목록

### AC-1: 검증 통과 TestCase 필터링 + S3 저장 + DB 메타데이터 (10개)

| # | 테스트 이름 | 검증 내용 |
|---|-----------|----------|
| 1 | test_only_passed_cases_included | 혼합 5건 → PASSED 3건만 포함 |
| 2 | test_failed_cases_excluded | FAILED 상태 제외 검증 |
| 3 | test_pending_cases_excluded | PENDING 상태 제외 검증 |
| 4 | test_all_passed | 전부 PASSED → total_excluded == 0 |
| 5 | test_zero_passed_raises_error | PASSED 0건 → DataGenerationError(NO_PASSED_TESTCASES) |
| 6 | test_s3_upload_path_format | S3 경로 test-suites/{suite_id}.json 형식 검증 |
| 7 | test_s3_upload_json_content | S3 업로드 데이터 JSON 파싱 가능성 검증 |
| 8 | test_db_metadata_record | TestSuiteRecord DB 저장 (total_cases, name, experiment_id) |
| 9 | test_suite_id_consistency | suite_id가 응답/S3 경로/DB 레코드에서 일치 |
| 10 | test_storage_error_wrapped | StorageError → DataGenerationError 래핑 |

### AC-2: APIResponse 반환 (4개)

| # | 테스트 이름 | 검증 내용 |
|---|-----------|----------|
| 11 | test_success_response_format | TransferTestCasesResponse 필드 값 검증 |
| 12 | test_response_schema_fields | 필수 필드 존재 확인 (suite_id, artifact_path, 건수) |
| 13 | test_transfer_request_empty_test_cases_error | 빈 test_cases → ValueError |
| 14 | test_experiment_not_found_error | experiment_id 미존재 → DataGenerationError(EXPERIMENT_NOT_FOUND) |

### DI 배선 검증 (11개)

| # | 테스트 이름 | 검증 내용 |
|---|-----------|----------|
| 15 | test_transfer_to_m2_method_exists | M1Service.transfer_to_m2 존재 |
| 16 | test_transfer_to_m2_is_async | async 함수 확인 |
| 17 | test_transfer_to_m2_signature | request 파라미터 존재 |
| 18 | test_transfer_router_file_exists | transfer.py 파일 존재 |
| 19 | test_transfer_router_has_router | APIRouter 정의 확인 |
| 20 | test_transfer_router_registered_in_v1 | router.py에 transfer 포함 |
| 21 | test_transfer_testcases_endpoint_defined | POST /testcases 정의 확인 |
| 22 | test_transfer_schemas_importable | Transfer 스키마 import 가능 |
| 23 | test_m1_service_constructor_accepts_4_deps | 생성자 4개 의존성 |
| 24 | test_di_functions_importable | DI 함수 5개 import 가능 |
| 25 | test_no_m2_import_in_m1_service | M1 → M2 직접 import 금지 (ADR-003) |

---

## Mock 요구사항

| 대상 | Mock 허용 | 이유 |
|------|----------|------|
| StorageAdapter (upload) | **허용** | 외부 서비스 (S3/MinIO) |
| DB Session (AsyncSession) | **허용** | 외부 DB 의존 |
| AutoRAGAdapter | **허용** | 외부 라이브러리 (M1Service 생성자 필수) |
| LLMCostTracker | **허용** | 외부 DB 세션 의존 (M1Service 생성자 필수) |
| TestCase, TestSuite | **금지** | 내부 스키마 → 실제 인스턴스 |
| TransferTestCasesRequest/Response | **금지** | 내부 스키마 |
| TestSuiteRecord | **금지** | 내부 ORM 모델 |
| M1Service | **금지** | 내부 모듈 |

---

## 구현 체크리스트 (Dev에게 전달)

### Task 1: Transfer 스키마 정의
- [ ] `modules/m1/schemas.py`에 `TransferTestCasesRequest` 추가
  - experiment_id: UUID, suite_name: str, test_cases: list[TestCase]
  - test_cases 빈 리스트 → ValueError (@field_validator)
- [ ] `modules/m1/schemas.py`에 `TransferTestCasesResponse` 추가
  - suite_id: UUID, artifact_path: str, total_received: int, total_passed: int, total_excluded: int
  - total_received == total_passed + total_excluded 계산 검증

### Task 2: Transfer Service 비즈니스 로직
- [ ] `modules/m1/service.py`에 `M1Service.transfer_to_m2(request)` 메서드 추가
- [ ] PASSED 필터링: validation_status == ValidationStatus.PASSED만 포함
- [ ] PASSED 0건 시 DataGenerationError(NO_PASSED_TESTCASES) 발생
- [ ] TestSuite 생성 + S3에 JSON 업로드 (test-suites/{suite_id}.json)
- [ ] TestSuiteRecord DB 저장 (id=suite_id 명시)
- [ ] experiment_id 존재 확인 (없으면 EXPERIMENT_NOT_FOUND)
- [ ] 에러 처리: StorageError/SQLAlchemyError → DataGenerationError 래핑

### Task 3: Transfer API 엔드포인트
- [ ] `app/api/v1/transfer.py`에 POST /testcases 엔드포인트 구현
- [ ] APIResponse[TransferTestCasesResponse] 반환
- [ ] M1Service DI 주입 (4개 의존성 모두 전달)
- [ ] `app/api/router.py`에 transfer_router include

### Task 4: DI 배선 검증
- [ ] transfer 라우터가 v1_router에 정상 등록
- [ ] modules/m1/service.py에서 modules/m2/ import 없음 확인 (ADR-003)

### Task 5: 품질 검사
- [ ] `ruff check .` — 린트 통과
- [ ] `pytest --cov=app --cov=core --cov=modules --cov-report=term-missing` — 커버리지 80%+
- [ ] 기존 테스트 리그레션 없음

---

## 인수 테스트가 통과해야 하는 조건 요약

이 인수 테스트는 RED 상태 (실패)로 시작한다.
Dev가 아래를 모두 구현하면 GREEN이 된다:

1. TransferTestCasesRequest/Response 스키마 → test_transfer_request_empty_test_cases_error, test_transfer_schemas_importable 통과
2. M1Service.transfer_to_m2() 메서드 → AC-1/AC-2 서비스 레벨 테스트 전부 통과
3. transfer.py 라우터 + router.py 등록 → DI 배선 테스트 통과
4. modules/m1/service.py에서 M2 import 없음 → test_no_m2_import_in_m1_service 통과
