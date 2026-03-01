# ATDD 구현 체크리스트 — Story 3.6

> Dev가 이 체크리스트의 테스트를 모두 통과시켜야 Story 3.6 구현이 완료된다.

## 인수 테스트 파일
- `tests/acceptance/test_story_3_6_transfer_results.py`

## 구현 대상 (이 테스트들을 통과시켜야 함)

### 1. Transfer 스키마 정의 (`modules/m2/schemas.py`)

| 테스트 | 구현 내용 |
|--------|----------|
| `TestAC4InputValidation.test_empty_results_raises_validation_error` | `TransferResultsRequest` 모델: `@field_validator("results")` — 빈 리스트 ValueError |
| `TestAC2APIResponse.test_response_contains_required_fields` | `TransferResultsResponse` 모델: evaluation_run_id, artifact_path, total_results, total_passed, total_failed |
| `TestDITransferResultsWiring.test_transfer_results_schemas_importable` | 두 스키마 모두 import 가능 |

**TransferResultsRequest 필드:**
- `evaluation_run_id: UUID`
- `results: list[EvaluationResult]` (빈 리스트 금지)
- `aggregate_metrics: MetricScores`

**TransferResultsResponse 필드:**
- `evaluation_run_id: UUID`
- `artifact_path: str`
- `total_results: int`
- `total_passed: int`
- `total_failed: int`

### 2. M2Service.transfer_to_m3() 메서드 (`modules/m2/service.py`)

| 테스트 | 구현 내용 |
|--------|----------|
| `TestAC1.test_all_results_transferred` | 전체 EvaluationResult 전달 (필터링 없음) |
| `TestAC1.test_passed_failed_count` | pass_status 집계 (passed/failed 건수) |
| `TestAC1.test_s3_upload_path_format` | S3 경로: `evaluations/{evaluation_run_id}/results.json` |
| `TestAC1.test_s3_upload_json_content` | JSON 직렬화 (results + aggregate_metrics) |
| `TestAC1.test_db_artifact_path_updated` | EvaluationRunRecord.artifact_path = S3 경로 |
| `TestAC1.test_evaluation_result_schema_preserved` | EvaluationResult 필드 보존 |
| `TestAC4.test_nonexistent_evaluation_run_id` | evaluation_run_id 미존재 → EVALUATION_RUN_NOT_FOUND |
| `TestAC4.test_incomplete_evaluation_run_rejected` | status != "completed" → EVALUATION_NOT_COMPLETED |
| `TestAC4.test_running_evaluation_run_rejected` | status == "running" → EVALUATION_NOT_COMPLETED |
| `TestAC4.test_failed_evaluation_run_rejected` | status == "failed" → EVALUATION_NOT_COMPLETED |
| `TestAC3.test_s3_failure_raises_evaluation_error` | S3 실패 → EvaluationError(TRANSFER_FAILED) |
| `TestAC3.test_db_commit_failure_triggers_s3_compensation_delete` | DB 실패 → S3 보상 삭제 호출 |
| `TestAC3.test_db_commit_failure_rollback_called` | DB 실패 → rollback 호출 |
| `TestAC3.test_compensation_delete_failure_logs_warning_and_propagates` | 보상 삭제 실패 → 경고 로그 + 원래 에러 전파 |
| `TestAC3.test_error_is_arfbaseerror_subclass` | 모든 에러가 ARFBaseError 계층 |

**transfer_to_m3 흐름:**
1. evaluation_run_id로 EvaluationRunRecord 조회 (미존재 → EVALUATION_RUN_NOT_FOUND)
2. status == "completed" 확인 (아닐 시 → EVALUATION_NOT_COMPLETED)
3. results + aggregate_metrics JSON 직렬화
4. S3 업로드 (`evaluations/{evaluation_run_id}/results.json`)
5. EvaluationRunRecord.artifact_path 갱신 + DB 커밋
6. pass_status 집계 → TransferResultsResponse 반환

**보상 로직 (AI-C3):**
- S3 업로드 실패 → EvaluationError(TRANSFER_FAILED)
- DB 커밋 실패 → rollback + best-effort S3 보상 삭제 + EvaluationError(TRANSFER_FAILED)
- 보상 삭제 실패 → 경고 로그 + 원래 에러 전파

### 3. POST /results 엔드포인트 (`app/api/v1/transfer.py`)

| 테스트 | 구현 내용 |
|--------|----------|
| `TestDI.test_transfer_results_endpoint_defined` | POST /results 엔드포인트 정의 |
| `TestAC2.test_response_m3_trigger_info` | APIResponse 형식 반환 |

**엔드포인트 구조:**
```python
@router.post("/results")
async def transfer_results(
    request: TransferResultsRequest,
    session: AsyncSession = Depends(get_db_session),
    storage_adapter: StorageAdapter = Depends(get_storage_adapter),
) -> APIResponse[TransferResultsResponse]:
    service = M2Service(session=session, storage_adapter=storage_adapter)
    result = await service.transfer_to_m3(request)
    return APIResponse(status="success", data=result, metadata={...})
```

### 4. DI 배선

| 테스트 | 구현 내용 |
|--------|----------|
| `TestDI.test_transfer_to_m3_method_exists` | M2Service.transfer_to_m3 메서드 존재 |
| `TestDI.test_transfer_to_m3_is_async` | async 함수 |
| `TestDI.test_transfer_to_m3_signature_has_request` | request 파라미터 |
| `TestDI.test_m2_service_constructor_accepts_2_deps` | 2개 의존성 |
| `TestDI.test_no_m3_import_in_m2_service` | ADR-003: m2→m3 import 금지 |
| `TestDI.test_no_m3_import_in_m2_schemas` | ADR-003: m2→m3 import 금지 |
| `TestDI.test_di_functions_importable` | DI 함수 import 가능 |
| `TestDI.test_transfer_router_registered_in_v1` | 라우터 등록 |

## TDD 순서 (권장)

1. **Phase 1: 스키마** — TransferResultsRequest, TransferResultsResponse 구현 → 스키마 관련 테스트 통과
2. **Phase 2: 서비스** — M2Service.transfer_to_m3() 구현 → AC-1~AC-4 테스트 통과
3. **Phase 3: API** — POST /results 엔드포인트 추가 → DI/라우터 테스트 통과
4. **Phase 4: 전체 품질 검사** — ruff check + pytest 전체 통과

## Mock 범위 (필수 준수)

| 대상 | Mock | 이유 |
|------|------|------|
| StorageAdapter | spec=StorageAdapter | 외부 S3 |
| AsyncSession | spec=AsyncSession | 외부 DB |
| EvaluationResult, MetricScores | 실제 객체 | 내부 스키마 |
| TransferResultsRequest/Response | 실제 객체 | 내부 스키마 |
| EvaluationRunRecord | spec=EvaluationRunRecord (fixture에서) | 내부 ORM, 실제 필드값 설정 |
| M2Service | 실제 객체 | 내부 모듈 |
