# Story 1.6: S3 호환 스토리지 어댑터 구현

Status: done

## Story

As a 개발자,
I want S3 호환 스토리지에 파일을 업로드/다운로드할 수 있기를,
So that 대용량 아티팩트(Parquet, JSON, YAML)를 DB 외부에 안전하게 저장할 수 있다.

## Acceptance Criteria (AC)

### AC-1: StorageAdapter 클래스 구현

**Given** 스토리지 접근 수단이 없을 때
**When** core/adapters/storage_adapter.py를 구현하면
**Then** 다음이 구현된다:

- `StorageAdapter` 클래스가 boto3 기반으로 S3 호환 인터페이스를 제공한다
- 생성자에서 `boto3.client("s3", ...)` 를 초기화한다
  - `endpoint_url`: Settings.s3_endpoint_url (MinIO 또는 S3 호환 엔드포인트)
  - `aws_access_key_id`: Settings.s3_access_key
  - `aws_secret_access_key`: Settings.s3_secret_key
- **MinIO Python SDK(`minio` 패키지)를 절대 사용하지 않는다** — boto3 S3 호환 API만 사용 (fatal_implications #8)

### AC-2: upload 메서드 구현

**Given** StorageAdapter 인스턴스가 존재할 때
**When** `upload(bucket, key, data)` 메서드를 호출하면
**Then** 다음이 구현된다:

- `data` 파라미터는 `bytes | str | BinaryIO` 타입을 지원한다
  - `str` 타입인 경우 UTF-8로 인코딩하여 bytes로 변환
  - `bytes` 타입인 경우 `io.BytesIO`로 래핑
  - `BinaryIO` (file-like 객체)인 경우 그대로 전달
- boto3 `s3_client.upload_fileobj()` 또는 `s3_client.put_object()` 를 사용하여 업로드
- 업로드 성공 시 S3 키(경로)를 반환한다
- 업로드 실패 시 `StorageError` 예외가 발생한다

### AC-3: download 메서드 구현

**Given** StorageAdapter 인스턴스가 존재할 때
**When** `download(bucket, key)` 메서드를 호출하면
**Then** 다음이 구현된다:

- boto3 `s3_client.get_object()` 를 사용하여 객체를 다운로드한다
- 다운로드한 데이터를 `bytes`로 반환한다
- 존재하지 않는 키를 요청하면 `StorageError` 예외가 발생한다 (ClientError의 NoSuchKey 처리)
- 기타 다운로드 실패 시 `StorageError` 예외가 발생한다

### AC-4: list_objects 메서드 구현

**Given** StorageAdapter 인스턴스가 존재할 때
**When** `list_objects(bucket, prefix)` 메서드를 호출하면
**Then** 다음이 구현된다:

- boto3 `s3_client.list_objects_v2()` 를 사용하여 객체 목록을 조회한다
- `prefix` 파라미터로 경로 필터링이 가능하다 (기본값: `""`)
- 반환값은 객체 키(key)의 `list[str]`이다
- 결과가 없으면 빈 리스트를 반환한다
- 조회 실패 시 `StorageError` 예외가 발생한다

### AC-5: delete 메서드 구현

**Given** StorageAdapter 인스턴스가 존재할 때
**When** `delete(bucket, key)` 메서드를 호출하면
**Then** 다음이 구현된다:

- boto3 `s3_client.delete_object()` 를 사용하여 객체를 삭제한다
- 삭제 성공 시 아무 값도 반환하지 않는다 (None)
- 삭제 실패 시 `StorageError` 예외가 발생한다
- 참고: S3 API는 존재하지 않는 키 삭제 시에도 에러를 발생시키지 않는다

### AC-6: 버킷 구조 초기화 유틸리티

**Given** MinIO에 정의된 버킷이 존재하지 않을 때
**When** `ensure_buckets(buckets: list[str] | None = None)` 메서드를 호출하면
**Then** 다음이 구현된다:

- `buckets` 파라미터가 None이면 기본 버킷 목록(`[Settings.s3_bucket_name]`, 기본값 `"tips-arf2"`)을 사용한다
- `buckets` 파라미터가 제공되면 해당 목록의 각 버킷에 대해 존재 확인 + 생성을 수행한다
- 내부적으로 `ensure_bucket(bucket_name: str)` 단일 버킷 확인/생성 메서드를 사용한다
- boto3 `s3_client.head_bucket()` 으로 버킷 존재 여부를 확인한다
  - 존재하면 무시 (멱등성)
  - 존재하지 않으면 `s3_client.create_bucket()` 으로 생성한다
- 버킷 생성 실패 시 `StorageError` 예외가 발생한다
- 참고: S3에서 `datasets/`, `test-suites/` 등은 prefix 기반 가상 디렉토리이며, 실제 파일 업로드 시 key에 포함하므로 초기화 시점에 별도 생성하지 않아도 된다

### AC-7: StorageError 예외 처리

**Given** 스토리지 접근 실패가 발생할 때
**Then** 다음이 적용된다:

- 모든 boto3 `ClientError` 및 `BotoCoreError` 는 `StorageError`로 변환된다
- `StorageError`는 `ARFBaseError` 하위 클래스이다 (이미 core/exceptions.py에 정의됨)
- 에러 변환 시 `message`, `error_code`, `details` 필드가 채워진다
  - `error_code` 예시: `STORAGE_UPLOAD_FAILED`, `STORAGE_DOWNLOAD_FAILED`, `STORAGE_LIST_FAILED`, `STORAGE_DELETE_FAILED`, `STORAGE_BUCKET_ERROR`
  - `details`에 원본 boto3 에러 정보(`original_error`, `bucket`, `key`)가 포함된다
- 연결 실패(ConnectionError, EndpointConnectionError) 시에도 `StorageError`로 변환된다

**커버하는 요구사항:** AR-005, AR-002 (어댑터 패턴)

---

## Tasks / Subtasks

### Task 1: StorageAdapter 클래스 구현 (AC: #1, #7)

StorageAdapter 클래스의 기본 구조와 boto3 클라이언트 초기화를 구현한다.

- [x] Task 1.1: `core/adapters/storage_adapter.py` 파일 생성
  - `StorageAdapter` 클래스 정의
  - 생성자: `__init__(self, endpoint_url: str, access_key: str, secret_key: str, region_name: str = "us-east-1")`
    - `boto3.client("s3", endpoint_url=endpoint_url, aws_access_key_id=access_key, aws_secret_access_key=secret_key, region_name=region_name)` 초기화
    - structlog logger 초기화
  - `_handle_error(self, operation: str, error: Exception, bucket: str, key: str = "")` 내부 메서드
    - boto3 `ClientError`, `BotoCoreError`, 일반 `Exception`을 `StorageError`로 변환
    - `error_code` 형식: `STORAGE_{OPERATION}_FAILED`
    - `details`에 `original_error`, `bucket`, `key` 포함

- [x] Task 1.2: `core/adapters/__init__.py` 업데이트
  - `from core.adapters.storage_adapter import StorageAdapter` 추가
  - `__all__` 에 `"StorageAdapter"` 추가

- [x] Task 1.3: 단위 테스트 — `tests/unit/core/test_storage_adapter.py`
  - StorageAdapter 인스턴스 생성 검증 (boto3 client mock)
  - _handle_error가 ClientError를 StorageError로 올바르게 변환하는지 검증
  - _handle_error가 BotoCoreError를 StorageError로 변환하는지 검증
  - StorageError에 message, error_code, details 필드가 올바르게 설정되는지 검증

---

### Task 2: upload 메서드 구현 (AC: #2)

파일 업로드 기능을 구현한다.

- [x] Task 2.1: `upload(self, bucket: str, key: str, data: bytes | str | BinaryIO) -> str` 메서드 구현
  - `str` → `bytes` → `io.BytesIO` 변환 파이프라인
  - `bytes` → `io.BytesIO` 래핑
  - `BinaryIO` → 그대로 전달
  - `s3_client.upload_fileobj(file_obj, bucket, key)` 호출
  - 성공 시 `key` 반환
  - 실패 시 `_handle_error("UPLOAD", error, bucket, key)` 호출

- [x] Task 2.2: 단위 테스트 — upload 메서드
  - bytes 데이터 업로드 성공 검증
  - str 데이터 업로드 성공 검증 (UTF-8 인코딩 확인)
  - BinaryIO(io.BytesIO) 업로드 성공 검증
  - 업로드 실패 시 StorageError 발생 검증 (ClientError mock)
  - 반환값이 key인지 검증
  - 연결 실패(EndpointConnectionError) 시 StorageError 발생 검증

---

### Task 3: download 메서드 구현 (AC: #3)

파일 다운로드 기능을 구현한다.

- [x] Task 3.1: `download(self, bucket: str, key: str) -> bytes` 메서드 구현
  - `s3_client.get_object(Bucket=bucket, Key=key)` 호출
  - `response["Body"].read()` 로 bytes 반환
  - `ClientError`에서 `NoSuchKey` 에러코드 처리 → StorageError(error_code="STORAGE_NOT_FOUND")
  - 기타 실패 시 `_handle_error("DOWNLOAD", error, bucket, key)` 호출

- [x] Task 3.2: 단위 테스트 — download 메서드
  - 정상 다운로드 시 bytes 반환 검증
  - 존재하지 않는 키 요청 시 StorageError 발생 검증 (error_code="STORAGE_NOT_FOUND")
  - 기타 다운로드 실패 시 StorageError 발생 검증
  - 다운로드된 bytes 내용이 원본과 일치하는지 검증

---

### Task 4: list_objects 메서드 구현 (AC: #4)

객체 목록 조회 기능을 구현한다.

- [x] Task 4.1: `list_objects(self, bucket: str, prefix: str = "") -> list[str]` 메서드 구현
  - `s3_client.list_objects_v2(Bucket=bucket, Prefix=prefix)` 호출
  - `response.get("Contents", [])` 에서 각 항목의 `"Key"` 추출
  - 결과가 없으면 (Contents 키 없음) 빈 리스트 반환
  - 실패 시 `_handle_error("LIST", error, bucket)` 호출

- [x] Task 4.2: 단위 테스트 — list_objects 메서드
  - 객체가 있을 때 키 리스트 반환 검증
  - prefix 필터링이 올바르게 전달되는지 검증
  - 객체가 없을 때 빈 리스트 반환 검증
  - 조회 실패 시 StorageError 발생 검증

---

### Task 5: delete 메서드 구현 (AC: #5)

객체 삭제 기능을 구현한다.

- [x] Task 5.1: `delete(self, bucket: str, key: str) -> None` 메서드 구현
  - `s3_client.delete_object(Bucket=bucket, Key=key)` 호출
  - 성공 시 None 반환
  - 실패 시 `_handle_error("DELETE", error, bucket, key)` 호출

- [x] Task 5.2: 단위 테스트 — delete 메서드
  - 삭제 성공 검증 (None 반환)
  - 삭제 실패 시 StorageError 발생 검증
  - 존재하지 않는 키 삭제 시 에러가 발생하지 않는지 검증 (S3 동작 특성)

---

### Task 6: 버킷 초기화 유틸리티 구현 (AC: #6)

버킷 존재 확인 및 생성 기능을 구현한다.

- [x] Task 6.1: `ensure_bucket(self, bucket_name: str) -> None` 메서드 구현
  - `s3_client.head_bucket(Bucket=bucket_name)` 으로 존재 확인
  - 존재하면 무시 (멱등성)
  - `ClientError`에서 `404` 또는 `NoSuchBucket` 에러코드 → `s3_client.create_bucket(Bucket=bucket_name)` 호출
  - 기타 실패 시 `_handle_error("BUCKET", error, bucket_name)` 호출

- [x] Task 6.2: `ensure_buckets(self, buckets: list[str] | None = None) -> None` 메서드 구현
  - `buckets`가 None이면 기본값 `[self._default_bucket]` (Settings.s3_bucket_name) 사용
  - 제공된 목록의 각 버킷에 대해 `ensure_bucket()` 호출
  - 앱 시작 시 `ensure_buckets()` 호출로 기본 버킷 존재 보장

- [x] Task 6.3: 단위 테스트 — 버킷 초기화
  - 버킷이 이미 존재할 때 create_bucket이 호출되지 않는지 검증 (멱등성)
  - 버킷이 없을 때 create_bucket이 호출되는지 검증
  - 버킷 생성 실패 시 StorageError 발생 검증
  - ensure_buckets()가 기본 버킷 목록에 대해 ensure_bucket을 호출하는지 검증
  - ensure_buckets(["a", "b"])가 커스텀 목록에 대해 ensure_bucket을 호출하는지 검증

---

### Task 7: DI 배선 구현 (AC: #1)

FastAPI 의존성 주입에 StorageAdapter를 등록한다.

- [x] Task 7.1: `app/dependencies.py` 에 `get_storage_adapter()` 함수 추가
  - `Settings`에서 S3 설정을 가져와 `StorageAdapter` 인스턴스 생성 또는 싱글톤 반환
  - `Depends(get_storage_adapter)` 형태로 라우터에서 사용 가능

- [x] Task 7.2: DI 배선 검증 테스트 — `tests/unit/app/test_dependencies.py` (기존 파일에 추가)
  - `get_storage_adapter()`가 StorageAdapter 인스턴스를 반환하는지 검증
  - `dependency_overrides`로 StorageAdapter를 mock으로 교체 가능한지 검증

---

### Task 8: 전체 품질 검사 (AC: #1~#7)

- [x] Task 8.1: 린트 + 포매팅 검사
  ```bash
  black .
  ruff check .
  ```

- [x] Task 8.2: 전체 테스트 + 커버리지 실행
  ```bash
  pytest --cov=app --cov=core --cov=modules --cov-report=term-missing
  ```
  - 기존 Story 1.1~1.5 테스트 리그레션 없음 확인
  - 커버리지 80% 이상 유지 확인

---

## Dev Notes

### 아키텍처 준수 사항

#### ADR-005: 외부 라이브러리 격리 전략

이 Story는 ADR-005의 핵심 구현 중 하나인 StorageAdapter를 구현한다. architecture.md에서 정의된 어댑터 구조:

```
core/adapters/
├── autorag_adapter.py      # AutoRAG ↔ 내부 스키마 (Story 2.1)
├── ragas_adapter.py        # RAGAS ↔ 내부 스키마 (Story 2.4)
├── promptfoo_adapter.py    # Promptfoo ↔ 내부 스키마 (Story 3.4)
└── storage_adapter.py      # S3/MinIO 스토리지 (이 Story)
```

StorageAdapter는 다른 어댑터(AutoRAG, RAGAS 등)와 달리 내부 스키마 변환이 아닌, 파일 I/O 추상화를 제공한다. 하지만 동일하게 `core/adapters/`에 배치하여 외부 라이브러리(boto3) 격리 원칙을 준수한다.

#### ADR-001: 모듈러 모놀리스 — 의존성 방향

이 Story의 의존성:
```
core/adapters/storage_adapter.py  ← boto3 (외부 라이브러리, core 내부에서만 사용)
                                  ← core/exceptions.py (StorageError)
app/dependencies.py               ← core/adapters/storage_adapter.py (app → core 방향)
                                  ← core/config.py (Settings)
```

의존성 방향: `app` → `core` (정방향). `modules/`에서는 StorageAdapter를 DI로 주입받아 사용하며, boto3를 직접 import하지 않는다.

#### fatal_implications 체크

| # | 규칙 | 이 Story에서의 적용 | 위반 위험 |
|---|------|-------------------|----------|
| 1 | modules/에서 외부 라이브러리 직접 import 금지 | StorageAdapter는 core/adapters/에만 boto3 import. **modules/에서 boto3 import 금지** | **핵심 — 반드시 준수** |
| 2 | 모듈 간 직접 import 금지 | 모듈 간 통신 없음 | 없음 |
| 3 | 내부 스키마 없이 외부 데이터 형식 전달 금지 | StorageAdapter는 bytes/str/BinaryIO로 데이터 교환, 형식 변환은 다른 어댑터가 담당 | 낮음 |
| 5 | ARFBaseError 계층 사용하지 않는 예외 처리 금지 | StorageError(ARFBaseError 하위)만 사용 | **핵심 — 반드시 준수** |
| 7 | Mock으로 내부 모듈 테스트 금지 | **boto3(외부 서비스) mock만 사용** | **주의**: boto3 client를 mock하는 것은 외부 서비스 mock이므로 허용 |
| 8 | MinIO Python SDK 사용 금지 | **boto3 S3 호환 API만 사용** — minio 패키지 import 절대 금지 | **핵심 — 반드시 준수** |
| 10 | 테스트 없이 코드 커밋 금지 | TDD 필수 | **필수 준수** |

### boto3 S3 API 주요 메서드

StorageAdapter에서 사용하는 boto3 S3 Client API:

```python
import boto3
from botocore.exceptions import ClientError, BotoCoreError, EndpointConnectionError

# 클라이언트 생성
s3_client = boto3.client(
    "s3",
    endpoint_url="http://minio:9000",
    aws_access_key_id="access_key",
    aws_secret_access_key="secret_key",
    region_name="us-east-1",
)

# 업로드
s3_client.upload_fileobj(file_obj, bucket, key)
# 또는
s3_client.put_object(Bucket=bucket, Key=key, Body=data)

# 다운로드
response = s3_client.get_object(Bucket=bucket, Key=key)
data = response["Body"].read()

# 목록 조회
response = s3_client.list_objects_v2(Bucket=bucket, Prefix=prefix)
keys = [obj["Key"] for obj in response.get("Contents", [])]

# 삭제
s3_client.delete_object(Bucket=bucket, Key=key)

# 버킷 존재 확인
s3_client.head_bucket(Bucket=bucket_name)

# 버킷 생성
s3_client.create_bucket(Bucket=bucket_name)
```

### 에러 처리 패턴

boto3 에러는 `ClientError`와 `BotoCoreError`로 분류된다:

```python
from botocore.exceptions import ClientError, BotoCoreError

try:
    s3_client.get_object(Bucket=bucket, Key=key)
except ClientError as e:
    error_code = e.response["Error"]["Code"]
    if error_code == "NoSuchKey":
        raise StorageError(
            message=f"객체를 찾을 수 없습니다: {key}",
            error_code="STORAGE_NOT_FOUND",
            details={"bucket": bucket, "key": key},
        )
    raise StorageError(
        message=f"스토리지 다운로드 실패: {e}",
        error_code="STORAGE_DOWNLOAD_FAILED",
        details={"bucket": bucket, "key": key, "original_error": str(e)},
    )
except BotoCoreError as e:
    raise StorageError(
        message=f"스토리지 연결 실패: {e}",
        error_code="STORAGE_CONNECTION_FAILED",
        details={"bucket": bucket, "key": key, "original_error": str(e)},
    )
```

### MinIO S3 호환성 주의사항

- MinIO는 S3 API를 호환하지만, 일부 차이가 있다:
  - `create_bucket()`에서 `CreateBucketConfiguration`은 `us-east-1` region에서는 불필요하다
  - MinIO는 기본적으로 `us-east-1` region을 사용한다
  - `head_bucket()`이 404를 반환할 때 ClientError의 Error Code가 `404` 또는 `NoSuchBucket`일 수 있다
- boto3 `endpoint_url` 파라미터로 MinIO 엔드포인트를 지정하면 S3 API와 동일하게 사용 가능

### 테스트 전략

#### TDD 순서 (red -> green -> refactor)

**Task 1 (기본 구조):**
1. RED: StorageAdapter 생성, _handle_error 테스트 작성 -> 실패
2. GREEN: storage_adapter.py 구현 -> 통과
3. REFACTOR: 에러 코드 상수 정리

**Task 2 (upload):**
1. RED: upload 메서드 테스트 (bytes, str, BinaryIO 각각) -> 실패
2. GREEN: upload 구현 -> 통과
3. REFACTOR: 타입 분기 로직 정리

**Task 3 (download):**
1. RED: download 메서드 테스트 (성공, NoSuchKey, 기타 에러) -> 실패
2. GREEN: download 구현 -> 통과
3. REFACTOR: 정리

**Task 4 (list_objects):**
1. RED: list_objects 테스트 (결과 있음, 없음, prefix, 에러) -> 실패
2. GREEN: list_objects 구현 -> 통과
3. REFACTOR: 정리

**Task 5 (delete):**
1. RED: delete 테스트 (성공, 실패) -> 실패
2. GREEN: delete 구현 -> 통과
3. REFACTOR: 정리

**Task 6 (ensure_bucket):**
1. RED: 버킷 존재/미존재/실패 테스트 -> 실패
2. GREEN: ensure_bucket, ensure_default_buckets 구현 -> 통과
3. REFACTOR: 정리

**Task 7 (DI):**
1. RED: get_storage_adapter DI 테스트 -> 실패
2. GREEN: dependencies.py 업데이트 -> 통과
3. REFACTOR: 정리

#### Mock 사용 범위

- **허용**: boto3 S3 client mock (외부 서비스). `unittest.mock.MagicMock` 또는 `moto` 라이브러리 사용 가능
  - 추천: `unittest.mock.patch` 로 `boto3.client` 를 mock하는 방식 (moto 의존성 추가 없이 가능)
- **금지**: 내부 모듈(StorageError, ARFBaseError 등)을 mock하지 않음

#### 테스트 픽스처 구조

```python
import pytest
from unittest.mock import MagicMock, patch
from botocore.exceptions import ClientError, BotoCoreError
from core.adapters.storage_adapter import StorageAdapter
from core.exceptions import StorageError


@pytest.fixture
def mock_s3_client():
    """boto3 S3 client mock."""
    with patch("core.adapters.storage_adapter.boto3") as mock_boto3:
        mock_client = MagicMock()
        mock_boto3.client.return_value = mock_client
        yield mock_client


@pytest.fixture
def storage_adapter(mock_s3_client):
    """StorageAdapter with mocked boto3 client."""
    adapter = StorageAdapter(
        endpoint_url="http://localhost:9000",
        access_key="test-key",
        secret_key="test-secret",
    )
    return adapter


def make_client_error(code: str, message: str = "Error") -> ClientError:
    """boto3 ClientError 생성 헬퍼."""
    return ClientError(
        error_response={"Error": {"Code": code, "Message": message}},
        operation_name="TestOperation",
    )
```

### 기존 코드 상태

| 파일 | 현재 상태 | 이 Story에서의 변경 |
|------|----------|-------------------|
| `core/adapters/__init__.py` | 빈 파일 | StorageAdapter export 추가 |
| `core/adapters/storage_adapter.py` | 존재하지 않음 | 신규 생성 |
| `core/exceptions.py` | StorageError 이미 정의됨 | 변경 없음 |
| `core/config.py` | Settings에 s3_endpoint_url, s3_access_key, s3_secret_key, s3_bucket_name 이미 정의됨 | 변경 없음 |
| `app/dependencies.py` | get_settings(), get_db_session() 존재 | get_storage_adapter() 추가 |

### 신규 생성 파일

| 파일 | 설명 |
|------|------|
| `core/adapters/storage_adapter.py` | StorageAdapter 클래스 (boto3 S3 래퍼) |
| `tests/unit/core/test_storage_adapter.py` | StorageAdapter 단위 테스트 |

### 수정 파일

| 파일 | 변경 내용 |
|------|----------|
| `core/adapters/__init__.py` | StorageAdapter export 추가 |
| `app/dependencies.py` | get_storage_adapter() 함수 추가 |
| `tests/unit/app/test_dependencies.py` | StorageAdapter DI 테스트 추가 |

### Project Structure Notes

#### 이 Story에서의 디렉토리 구조 변경

```
core/
└── adapters/
    ├── __init__.py              <- 업데이트 (StorageAdapter export)
    └── storage_adapter.py       <- 신규 생성

app/
└── dependencies.py              <- 업데이트 (get_storage_adapter 추가)

tests/unit/core/
└── test_storage_adapter.py      <- 신규 생성

tests/unit/app/
└── test_dependencies.py         <- 업데이트 (StorageAdapter DI 테스트 추가)
```

#### 기존 프로젝트 구조와의 정합성

- architecture.md 디렉토리 구조에서 `core/adapters/storage_adapter.py`를 명시 (line 1342)
- project-context.md Section 6 디렉토리 구조의 `core/adapters/` 하위 배치 규칙 준수
- project-context.md Section 8 외부 서비스 통합 테이블에서 StorageAdapter 명시

### S3 버킷 구조 (architecture.md 참조)

```
tips-arf2/                           (루트 버킷 — Settings.s3_bucket_name)
├── datasets/{experiment_id}/        # M1 생성 데이터 (Parquet)
│   ├── raw.parquet
│   ├── corpus.parquet
│   └── qa.parquet
├── test-suites/{suite_id}.json      # M1→M2 전달 TestSuite
├── evaluations/{evaluation_id}/     # M2 평가 결과 상세
│   ├── metrics.json
│   └── redteam_report.json
├── optimizations/{optimization_id}/ # M3 최적화 결과
│   ├── trials/
│   │   └── trial_{n}.json
│   ├── best_config.yaml
│   └── summary.json
└── configs/{config_id}.yaml         # 사용자 설정 파일
```

이 버킷 구조에서 `datasets/`, `test-suites/`, `evaluations/`, `optimizations/`, `configs/`는 S3 prefix(가상 디렉토리)이며, 실제 버킷은 `tips-arf2`(또는 Settings.s3_bucket_name) 하나이다.

### 이 Story의 범위와 후속 Story 관계

| 이 Story에서 하는 것 | 하지 않는 것 (후속 Story) |
|---------------------|-------------------------|
| StorageAdapter (boto3 S3 클라이언트) | AutoRAGAdapter — Story 2.1 |
| upload/download/list/delete 메서드 | RAGASAdapter — Story 2.4 |
| 버킷 초기화 유틸리티 | PromptfooAdapter — Story 3.4 |
| StorageError 예외 변환 | Celery 작업에서 S3 경로 전달 — Story 1.7 |
| DI 배선 | Parquet/JSON/YAML 형식 변환 — 각 모듈 Story |

### 설계 결정 사항

1. **동기 API 사용**: boto3는 기본적으로 동기 API이다. async 래퍼(aioboto3 등)를 사용하지 않고 동기 API를 사용한다. 이유: S3 I/O는 Celery Worker에서 주로 호출되며, Celery Worker는 동기 실행 환경이다. FastAPI 엔드포인트에서 직접 호출하는 경우는 드물고, 필요하면 `asyncio.to_thread()`로 감싸서 사용할 수 있다.

2. **싱글톤 패턴**: DI에서 StorageAdapter 인스턴스를 싱글톤으로 관리한다. 이유: boto3 client 생성 비용은 낮지만, 연결 재사용과 일관성을 위해 앱 수명 동안 하나의 인스턴스를 유지한다.

3. **data 파라미터 타입**: `bytes | str | BinaryIO`로 유연하게 지원한다. 이유: JSON 문자열(`str`), Parquet 바이너리(`bytes`), 파일 스트림(`BinaryIO`) 등 다양한 형식의 아티팩트를 업로드해야 한다.

4. **버킷 구조**: 루트 버킷 하나(`tips-arf2`)에 prefix 기반 가상 디렉토리를 사용한다. 이유: S3/MinIO에서 prefix는 자동 생성되므로 별도 디렉토리 생성이 불필요하다. `ensure_bucket()`은 루트 버킷만 확인/생성한다.

5. **region_name 기본값**: `"us-east-1"` 사용. 이유: MinIO는 기본적으로 `us-east-1`을 사용하며, `create_bucket()`에서 `CreateBucketConfiguration`을 생략할 수 있다.

### References

| 문서 | 경로 | 참조 섹션 |
|------|------|----------|
| architecture.md | `_bmad-output/planning-artifacts/architecture.md` | ADR-005 (lines 607-623): 어댑터 격리 전략, Object Storage (lines 131-161): 버킷 구조, StorageAdapter 언급 (lines 1342, 1481-1482, 1523, 1599), 예외 계층 (lines 936-938, 962-967) |
| project-context.md | `_bmad-output/project-context.md` | Section 2.1 (어댑터 패턴 필수), Section 2.5 (에러 처리 계층: StorageError), Section 3.2 (어댑터 클래스 패턴), Section 6 (디렉토리 구조: core/adapters/), Section 7.3 (S3 버킷 구조), Section 8 (외부 서비스 통합: StorageAdapter), Section 9 (MinIO SDK 사용 금지) |
| epics.md | `_bmad-output/planning-artifacts/epics.md` | Story 1.6 AC (lines 284-303), AR-005 정의 (line 81) |
| CLAUDE.md | `CLAUDE.md` (프로젝트 루트) | critical_rules (어댑터 패턴 필수), fatal_implications (#1 외부 라이브러리 격리, #8 MinIO SDK 금지), patterns (어댑터 패턴, 에러 핸들링) |
| Story 1.3 | `_bmad-output/implementation-artifacts/1-3-domain-exceptions-logging.md` | StorageError 정의 (core/exceptions.py) |
| Story 1.2 | `_bmad-output/implementation-artifacts/1-2-settings-and-fastapi-init.md` | Settings 클래스 (s3_endpoint_url, s3_access_key, s3_secret_key, s3_bucket_name) |
| Story 1.5 | `_bmad-output/implementation-artifacts/1-5-postgresql-database-setup.md` | DI 패턴 참조 (get_db_session), 테스트 전략 참조 |

---

## Dev Agent Record

### Agent Model Used

Claude Opus 4.6 (Amelia)

### Debug Log References

- conftest.py 수정: `get_storage_adapter` lru_cache 클리어 추가 + 필수 환경 변수 기본값 설정 (인수 테스트 DI 테스트 통과를 위해)
- ruff B904 수정: `raise StorageError(...) from e` 패턴 적용 (download NoSuchKey 핸들링)

### Completion Notes List

- 인수 테스트 69/69 PASS
- 전체 테스트 836 passed, 2 failed (기존 Docker 환경 테스트 — Story 1.1, 이번 변경과 무관)
- 커버리지 95.14% (80% 기준 초과)
- ruff: All checks passed
- black: 포매팅 완료
- MinIO SDK 미사용 확인 (boto3 S3 호환 API만 사용)
- 모든 예외가 StorageError(ARFBaseError 하위)로 변환됨

### File List

**신규 생성:**
- `core/adapters/storage_adapter.py` — StorageAdapter 클래스 (upload, download, list_objects, delete, ensure_bucket, ensure_buckets)
- `tests/unit/core/test_storage_adapter.py` — 단위 테스트 43건

**수정:**
- `core/adapters/__init__.py` — StorageAdapter export 추가
- `app/dependencies.py` — `get_storage_adapter()` 함수 추가 (@lru_cache 싱글톤)
- `tests/unit/app/test_dependencies.py` — StorageAdapter DI 테스트 3건 추가
- `tests/conftest.py` — `get_storage_adapter` 캐시 클리어 추가 + 필수 환경 변수 기본값 설정

### Change Log

| 날짜 | 변경 내용 |
|------|----------|
| 2026-02-28 | Story 1.6 스토리 파일 초기 생성 (SM 작성) |
| 2026-02-28 | Story 1.6 구현 완료 (Dev Amelia) — Task 1~8 전부 완료, 69/69 AT PASS, 836/838 전체 PASS |
