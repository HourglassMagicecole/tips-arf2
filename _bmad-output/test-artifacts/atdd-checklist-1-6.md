# ATDD Checklist — Story 1.6: S3 호환 스토리지 어댑터 구현

## 인수 테스트 파일
- `tests/acceptance/test_story_1_6_s3_storage_adapter.py`

## AC 매핑

### AC-1: StorageAdapter 클래스 구현 (14 tests)
| # | 테스트 | 검증 항목 |
|---|--------|----------|
| 1 | `test_ac1_storage_adapter_importable` | StorageAdapter import 가능 |
| 2 | `test_ac1_storage_adapter_is_class` | class 타입 확인 |
| 3 | `test_ac1_constructor_accepts_required_params` | 생성자 파라미터 (endpoint_url, access_key, secret_key) |
| 4 | `test_ac1_constructor_initializes_boto3_client` | boto3.client("s3", ...) 호출 검증 |
| 5 | `test_ac1_no_minio_sdk_import` | MinIO SDK 미사용 (fatal_implications #8) |
| 6 | `test_ac1_imports_boto3` | boto3 import 확인 |
| 7 | `test_ac1_exported_from_adapters_init` | core.adapters.__init__.py export |
| 8 | `test_ac1_has_upload_method` | upload 메서드 존재 |
| 9 | `test_ac1_has_download_method` | download 메서드 존재 |
| 10 | `test_ac1_has_list_objects_method` | list_objects 메서드 존재 |
| 11 | `test_ac1_has_delete_method` | delete 메서드 존재 |
| 12 | `test_ac1_has_ensure_bucket_method` | ensure_bucket 메서드 존재 |
| 13 | `test_ac1_has_ensure_buckets_method` | ensure_buckets 메서드 존재 |

### AC-2: upload 메서드 구현 (9 tests)
| # | 테스트 | 검증 항목 |
|---|--------|----------|
| 1 | `test_ac2_upload_bytes_success` | bytes 업로드 성공 + key 반환 |
| 2 | `test_ac2_upload_str_success` | str 업로드 성공 |
| 3 | `test_ac2_upload_str_utf8_encoding` | str → UTF-8 인코딩 검증 |
| 4 | `test_ac2_upload_binaryio_success` | BinaryIO 업로드 성공 |
| 5 | `test_ac2_upload_failure_raises_storage_error` | 실패 시 StorageError |
| 6 | `test_ac2_upload_returns_key_string` | 반환값 타입 str |
| 7 | `test_ac2_upload_connection_error_raises_storage_error` | BotoCoreError → StorageError |
| 8 | `test_ac2_upload_method_signature` | 메서드 시그니처 (bucket, key, data) |
| 9 | `test_ac2_upload_return_type_is_str` | 반환 타입 어노테이션 str |

### AC-3: download 메서드 구현 (7 tests)
| # | 테스트 | 검증 항목 |
|---|--------|----------|
| 1 | `test_ac3_download_success_returns_bytes` | 성공 시 bytes 반환 |
| 2 | `test_ac3_download_calls_get_object` | get_object 호출 파라미터 검증 |
| 3 | `test_ac3_download_nosuchkey_raises_storage_error` | NoSuchKey → StorageError |
| 4 | `test_ac3_download_other_error_raises_storage_error` | 기타 ClientError → StorageError |
| 5 | `test_ac3_download_botocore_error_raises_storage_error` | BotoCoreError → StorageError |
| 6 | `test_ac3_download_method_signature` | 메서드 시그니처 (bucket, key) |
| 7 | `test_ac3_download_return_type_is_bytes` | 반환 타입 어노테이션 bytes |

### AC-4: list_objects 메서드 구현 (8 tests)
| # | 테스트 | 검증 항목 |
|---|--------|----------|
| 1 | `test_ac4_list_objects_with_results` | 객체 있을 때 key 리스트 반환 |
| 2 | `test_ac4_list_objects_empty_result` | 객체 없을 때 빈 리스트 |
| 3 | `test_ac4_list_objects_default_prefix` | prefix 기본값 "" |
| 4 | `test_ac4_list_objects_passes_prefix` | prefix 전달 검증 |
| 5 | `test_ac4_list_objects_error_raises_storage_error` | ClientError → StorageError |
| 6 | `test_ac4_list_objects_botocore_error_raises_storage_error` | BotoCoreError → StorageError |
| 7 | `test_ac4_list_objects_method_signature` | 메서드 시그니처 + prefix 기본값 |
| 8 | `test_ac4_list_objects_return_type` | 반환 타입 어노테이션 list[str] |

### AC-5: delete 메서드 구현 (7 tests)
| # | 테스트 | 검증 항목 |
|---|--------|----------|
| 1 | `test_ac5_delete_success_returns_none` | 성공 시 None 반환 |
| 2 | `test_ac5_delete_calls_delete_object` | delete_object 호출 파라미터 검증 |
| 3 | `test_ac5_delete_nonexistent_key_no_error` | 미존재 키 삭제 시 에러 없음 |
| 4 | `test_ac5_delete_failure_raises_storage_error` | ClientError → StorageError |
| 5 | `test_ac5_delete_botocore_error_raises_storage_error` | BotoCoreError → StorageError |
| 6 | `test_ac5_delete_method_signature` | 메서드 시그니처 (bucket, key) |
| 7 | `test_ac5_delete_return_type_is_none` | 반환 타입 어노테이션 None |

### AC-6: 버킷 구조 초기화 유틸리티 (10 tests)
| # | 테스트 | 검증 항목 |
|---|--------|----------|
| 1 | `test_ac6_ensure_bucket_existing_bucket_no_create` | 기존 버킷 → create 미호출 (멱등성) |
| 2 | `test_ac6_ensure_bucket_missing_bucket_creates` | 404 → create_bucket 호출 |
| 3 | `test_ac6_ensure_bucket_nosuchbucket_error_creates` | NoSuchBucket → create_bucket 호출 |
| 4 | `test_ac6_ensure_bucket_other_error_raises_storage_error` | 기타 에러 → StorageError |
| 5 | `test_ac6_ensure_bucket_create_failure_raises_storage_error` | 생성 실패 → StorageError |
| 6 | `test_ac6_ensure_buckets_default_bucket_list` | None → 기본 버킷 목록 사용 |
| 7 | `test_ac6_ensure_buckets_custom_list` | 커스텀 목록 처리 |
| 8 | `test_ac6_ensure_buckets_method_signature` | ensure_buckets 시그니처 (default=None) |
| 9 | `test_ac6_ensure_bucket_method_signature` | ensure_bucket 시그니처 (bucket_name) |
| 10 | `test_ac6_ensure_bucket_idempotent_multiple_calls` | 반복 호출 멱등성 |

### AC-7: StorageError 예외 처리 (10 tests)
| # | 테스트 | 검증 항목 |
|---|--------|----------|
| 1 | `test_ac7_storage_error_is_arf_base_error_subclass` | ARFBaseError 상속 |
| 2 | `test_ac7_storage_error_has_message_field` | message 필드 |
| 3 | `test_ac7_storage_error_has_error_code_field` | error_code 필드 |
| 4 | `test_ac7_storage_error_has_details_field` | details 필드 (bucket, key, original_error) |
| 5 | `test_ac7_client_error_converted_to_storage_error_on_upload` | ClientError → StorageError (upload) |
| 6 | `test_ac7_botocore_error_converted_to_storage_error_on_download` | BotoCoreError → StorageError (download) |
| 7 | `test_ac7_storage_error_details_contain_bucket_info` | details에 bucket 정보 포함 |
| 8 | `test_ac7_connection_error_converted_to_storage_error` | 연결 실패 → StorageError |
| 9 | `test_ac7_error_codes_follow_naming_convention` | STORAGE_*_FAILED 네이밍 규칙 |
| 10 | `test_ac7_nosuchkey_has_specific_error_code` | NoSuchKey → STORAGE_NOT_FOUND |

### DI 배선 검증 (5 tests)
| # | 테스트 | 검증 항목 |
|---|--------|----------|
| 1 | `test_di_get_storage_adapter_importable` | get_storage_adapter import 가능 |
| 2 | `test_di_get_storage_adapter_returns_storage_adapter` | StorageAdapter 인스턴스 반환 |
| 3 | `test_di_dependencies_imports_storage_adapter` | dependencies.py에서 참조 |
| 4 | `test_di_get_storage_adapter_uses_settings` | Settings에서 S3 설정 사용 |
| 5 | `test_di_get_storage_adapter_can_be_overridden` | dependency_overrides 가능 |

## 요약

| AC | 테스트 수 | 커버리지 |
|----|----------|---------|
| AC-1 | 13 | StorageAdapter 클래스, 생성자, boto3 초기화, MinIO 금지, 메서드 존재 |
| AC-2 | 9 | bytes/str/BinaryIO 업로드, UTF-8 인코딩, 에러 처리, 시그니처 |
| AC-3 | 7 | 다운로드 성공/실패, NoSuchKey, BotoCoreError, 시그니처 |
| AC-4 | 8 | 목록 조회, prefix 필터링, 빈 결과, 에러 처리, 시그니처 |
| AC-5 | 7 | 삭제 성공/실패, 미존재 키, BotoCoreError, 시그니처 |
| AC-6 | 10 | 멱등성, 버킷 생성, 기본/커스텀 목록, 에러 처리, 시그니처 |
| AC-7 | 10 | 예외 계층, 필드 검증, 에러 변환, 네이밍 규칙 |
| DI | 5 | DI 배선, Settings 사용, dependency_overrides |
| **합계** | **69** | 7개 AC + DI 배선 전체 커버 |

## Dev 구현 체크리스트

Dev는 아래 테스트들을 모두 통과시켜야 합니다:

1. `core/adapters/storage_adapter.py` 생성 — StorageAdapter 클래스 + boto3 클라이언트 초기화
2. upload/download/list_objects/delete/ensure_bucket/ensure_buckets 메서드 구현
3. 모든 boto3 예외를 StorageError로 변환 (_handle_error 내부 메서드)
4. `core/adapters/__init__.py`에 StorageAdapter export 추가
5. `app/dependencies.py`에 get_storage_adapter() 함수 추가
6. 품질 검사: `ruff check .` + `pytest --cov` 통과

```bash
# RED 확인
pytest tests/acceptance/test_story_1_6_s3_storage_adapter.py -v

# 전체 품질 검사
pytest --cov=app --cov=core --cov=modules --cov-report=term-missing
```
