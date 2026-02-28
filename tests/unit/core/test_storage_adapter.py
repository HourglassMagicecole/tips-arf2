"""StorageAdapter 단위 테스트.

boto3 S3 client를 mock하여 StorageAdapter의 각 메서드를 검증한다.
Mock은 외부 서비스(boto3)에만 허용 — 내부 모듈(StorageError 등)은 실제 사용.
"""

import io
from unittest.mock import MagicMock, patch

import pytest
from botocore.exceptions import BotoCoreError, ClientError

from core.adapters.storage_adapter import StorageAdapter
from core.exceptions import ARFBaseError, StorageError

# ==============================================================================
# Test helpers
# ==============================================================================


def make_client_error(code: str, message: str = "Error") -> ClientError:
    """boto3 ClientError 생성 헬퍼."""
    return ClientError(
        error_response={"Error": {"Code": code, "Message": message}},
        operation_name="TestOperation",
    )


# ==============================================================================
# Fixtures
# ==============================================================================


@pytest.fixture
def mock_s3_client():
    """boto3 S3 client mock (외부 서비스 mock — 허용)."""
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


# ==============================================================================
# Task 1: 클래스 생성 + _handle_error 검증
# ==============================================================================


class TestStorageAdapterInit:
    """StorageAdapter 인스턴스 생성 검증."""

    def test_creates_boto3_client(self) -> None:
        """생성자가 boto3.client('s3', ...)를 호출한다."""
        with patch("core.adapters.storage_adapter.boto3") as mock_boto3:
            mock_boto3.client.return_value = MagicMock()
            StorageAdapter(
                endpoint_url="http://localhost:9000",
                access_key="ak",
                secret_key="sk",
            )
            mock_boto3.client.assert_called_once_with(
                "s3",
                endpoint_url="http://localhost:9000",
                aws_access_key_id="ak",
                aws_secret_access_key="sk",
                region_name="us-east-1",
            )

    def test_custom_region_name(self) -> None:
        """region_name 파라미터가 올바르게 전달된다."""
        with patch("core.adapters.storage_adapter.boto3") as mock_boto3:
            mock_boto3.client.return_value = MagicMock()
            StorageAdapter(
                endpoint_url="http://localhost:9000",
                access_key="ak",
                secret_key="sk",
                region_name="ap-northeast-2",
            )
            mock_boto3.client.assert_called_once_with(
                "s3",
                endpoint_url="http://localhost:9000",
                aws_access_key_id="ak",
                aws_secret_access_key="sk",
                region_name="ap-northeast-2",
            )

    def test_default_bucket(self, storage_adapter) -> None:
        """기본 버킷 이름이 'tips-arf2'이다."""
        assert storage_adapter._default_bucket == "tips-arf2"

    def test_custom_default_bucket(self, mock_s3_client) -> None:
        """default_bucket 파라미터가 올바르게 설정된다."""
        adapter = StorageAdapter(
            endpoint_url="http://localhost:9000",
            access_key="ak",
            secret_key="sk",
            default_bucket="custom-bucket",
        )
        assert adapter._default_bucket == "custom-bucket"


class TestHandleError:
    """_handle_error가 예외를 StorageError로 변환하는지 검증."""

    def test_client_error_to_storage_error(self, storage_adapter) -> None:
        """ClientError를 StorageError로 변환한다."""
        error = make_client_error("InternalError", "Something broke")
        with pytest.raises(StorageError) as exc_info:
            storage_adapter._handle_error("UPLOAD", error, "bucket", "key")
        assert exc_info.value.error_code == "STORAGE_UPLOAD_FAILED"
        assert "bucket" in exc_info.value.details
        assert "key" in exc_info.value.details
        assert "original_error" in exc_info.value.details

    def test_botocore_error_to_storage_error(self, storage_adapter) -> None:
        """BotoCoreError를 StorageError로 변환한다."""
        error = BotoCoreError()
        with pytest.raises(StorageError) as exc_info:
            storage_adapter._handle_error("DOWNLOAD", error, "b", "k")
        assert exc_info.value.error_code == "STORAGE_DOWNLOAD_FAILED"

    def test_storage_error_is_arf_subclass(self, storage_adapter) -> None:
        """StorageError가 ARFBaseError 하위 클래스인지 확인."""
        error = make_client_error("Test")
        with pytest.raises(ARFBaseError):
            storage_adapter._handle_error("TEST", error, "b")

    def test_error_details_populated(self, storage_adapter) -> None:
        """에러 details에 bucket, key, original_error가 포함된다."""
        error = make_client_error("TestCode")
        with pytest.raises(StorageError) as exc_info:
            storage_adapter._handle_error("LIST", error, "my-bucket", "my-key")
        details = exc_info.value.details
        assert details["bucket"] == "my-bucket"
        assert details["key"] == "my-key"
        assert "TestCode" in details["original_error"]


# ==============================================================================
# Task 2: upload 메서드
# ==============================================================================


class TestUpload:
    """upload 메서드 검증."""

    def test_upload_bytes_success(self, storage_adapter, mock_s3_client) -> None:
        """bytes 데이터 업로드 성공 시 key 반환."""
        result = storage_adapter.upload("bucket", "file.txt", b"hello")
        assert result == "file.txt"
        mock_s3_client.upload_fileobj.assert_called_once()

    def test_upload_str_success(self, storage_adapter, mock_s3_client) -> None:
        """str 데이터가 UTF-8로 인코딩되어 업로드된다."""
        result = storage_adapter.upload("bucket", "file.txt", "hello string")
        assert result == "file.txt"
        call_args = mock_s3_client.upload_fileobj.call_args
        uploaded_obj = call_args[0][0]
        assert uploaded_obj.read() == b"hello string"

    def test_upload_str_utf8_korean(self, storage_adapter, mock_s3_client) -> None:
        """한국어 str이 UTF-8로 인코딩된다."""
        result = storage_adapter.upload("bucket", "korean.txt", "한국어")
        assert result == "korean.txt"
        call_args = mock_s3_client.upload_fileobj.call_args
        uploaded_obj = call_args[0][0]
        assert uploaded_obj.read() == "한국어".encode()

    def test_upload_binaryio_success(self, storage_adapter, mock_s3_client) -> None:
        """BinaryIO 객체가 그대로 전달된다."""
        file_obj = io.BytesIO(b"binary data")
        result = storage_adapter.upload("bucket", "file.bin", file_obj)
        assert result == "file.bin"
        call_args = mock_s3_client.upload_fileobj.call_args
        assert call_args[0][0] is file_obj

    def test_upload_client_error_raises_storage_error(self, storage_adapter, mock_s3_client) -> None:
        """ClientError 시 StorageError가 발생한다."""
        mock_s3_client.upload_fileobj.side_effect = make_client_error("Error")
        with pytest.raises(StorageError) as exc_info:
            storage_adapter.upload("bucket", "key", b"data")
        assert "UPLOAD" in exc_info.value.error_code

    def test_upload_botocore_error_raises_storage_error(self, storage_adapter, mock_s3_client) -> None:
        """BotoCoreError(연결 실패 등) 시 StorageError가 발생한다."""
        mock_s3_client.upload_fileobj.side_effect = BotoCoreError()
        with pytest.raises(StorageError):
            storage_adapter.upload("bucket", "key", b"data")

    def test_upload_returns_key_string(self, storage_adapter, mock_s3_client) -> None:
        """반환값이 key 문자열이다."""
        result = storage_adapter.upload("b", "path/to/obj.json", b"data")
        assert isinstance(result, str)
        assert result == "path/to/obj.json"


# ==============================================================================
# Task 3: download 메서드
# ==============================================================================


class TestDownload:
    """download 메서드 검증."""

    def test_download_success_returns_bytes(self, storage_adapter, mock_s3_client) -> None:
        """정상 다운로드 시 bytes 반환."""
        mock_body = MagicMock()
        mock_body.read.return_value = b"file content"
        mock_s3_client.get_object.return_value = {"Body": mock_body}

        result = storage_adapter.download("bucket", "file.txt")
        assert result == b"file content"
        assert isinstance(result, bytes)

    def test_download_calls_get_object(self, storage_adapter, mock_s3_client) -> None:
        """get_object가 올바른 파라미터로 호출된다."""
        mock_body = MagicMock()
        mock_body.read.return_value = b"data"
        mock_s3_client.get_object.return_value = {"Body": mock_body}

        storage_adapter.download("my-bucket", "my-key.json")
        mock_s3_client.get_object.assert_called_once_with(Bucket="my-bucket", Key="my-key.json")

    def test_download_nosuchkey_raises_not_found(self, storage_adapter, mock_s3_client) -> None:
        """NoSuchKey 시 STORAGE_NOT_FOUND 에러코드의 StorageError 발생."""
        mock_s3_client.get_object.side_effect = make_client_error("NoSuchKey")
        with pytest.raises(StorageError) as exc_info:
            storage_adapter.download("bucket", "missing.txt")
        assert exc_info.value.error_code == "STORAGE_NOT_FOUND"

    def test_download_other_client_error(self, storage_adapter, mock_s3_client) -> None:
        """NoSuchKey 외 ClientError 시 STORAGE_DOWNLOAD_FAILED."""
        mock_s3_client.get_object.side_effect = make_client_error("AccessDenied")
        with pytest.raises(StorageError) as exc_info:
            storage_adapter.download("bucket", "restricted.txt")
        assert exc_info.value.error_code == "STORAGE_DOWNLOAD_FAILED"

    def test_download_botocore_error(self, storage_adapter, mock_s3_client) -> None:
        """BotoCoreError 시 StorageError 발생."""
        mock_s3_client.get_object.side_effect = BotoCoreError()
        with pytest.raises(StorageError):
            storage_adapter.download("bucket", "key")


# ==============================================================================
# Task 4: list_objects 메서드
# ==============================================================================


class TestListObjects:
    """list_objects 메서드 검증."""

    def test_list_objects_with_results(self, storage_adapter, mock_s3_client) -> None:
        """객체가 있을 때 키 리스트 반환."""
        mock_s3_client.list_objects_v2.return_value = {
            "Contents": [
                {"Key": "a/1.txt"},
                {"Key": "a/2.txt"},
            ]
        }
        result = storage_adapter.list_objects("bucket", prefix="a/")
        assert result == ["a/1.txt", "a/2.txt"]

    def test_list_objects_empty_returns_empty_list(self, storage_adapter, mock_s3_client) -> None:
        """객체가 없을 때 빈 리스트 반환."""
        mock_s3_client.list_objects_v2.return_value = {}
        result = storage_adapter.list_objects("bucket")
        assert result == []

    def test_list_objects_default_prefix(self, storage_adapter, mock_s3_client) -> None:
        """기본 prefix는 빈 문자열이다."""
        mock_s3_client.list_objects_v2.return_value = {}
        storage_adapter.list_objects("bucket")
        mock_s3_client.list_objects_v2.assert_called_once_with(Bucket="bucket", Prefix="")

    def test_list_objects_passes_prefix(self, storage_adapter, mock_s3_client) -> None:
        """prefix 파라미터가 올바르게 전달된다."""
        mock_s3_client.list_objects_v2.return_value = {}
        storage_adapter.list_objects("bucket", prefix="configs/")
        mock_s3_client.list_objects_v2.assert_called_once_with(Bucket="bucket", Prefix="configs/")

    def test_list_objects_client_error(self, storage_adapter, mock_s3_client) -> None:
        """ClientError 시 StorageError 발생."""
        mock_s3_client.list_objects_v2.side_effect = make_client_error("NoSuchBucket")
        with pytest.raises(StorageError):
            storage_adapter.list_objects("nonexistent")

    def test_list_objects_botocore_error(self, storage_adapter, mock_s3_client) -> None:
        """BotoCoreError 시 StorageError 발생."""
        mock_s3_client.list_objects_v2.side_effect = BotoCoreError()
        with pytest.raises(StorageError):
            storage_adapter.list_objects("bucket")


# ==============================================================================
# Task 5: delete 메서드
# ==============================================================================


class TestDelete:
    """delete 메서드 검증."""

    def test_delete_success_returns_none(self, storage_adapter, mock_s3_client) -> None:
        """삭제 성공 시 None 반환."""
        result = storage_adapter.delete("bucket", "file.txt")
        assert result is None

    def test_delete_calls_delete_object(self, storage_adapter, mock_s3_client) -> None:
        """delete_object가 올바른 파라미터로 호출된다."""
        storage_adapter.delete("my-bucket", "my-key.json")
        mock_s3_client.delete_object.assert_called_once_with(Bucket="my-bucket", Key="my-key.json")

    def test_delete_nonexistent_no_error(self, storage_adapter, mock_s3_client) -> None:
        """존재하지 않는 키 삭제 시 에러 미발생 (S3 동작)."""
        mock_s3_client.delete_object.return_value = {}
        result = storage_adapter.delete("bucket", "nonexistent.txt")
        assert result is None

    def test_delete_client_error(self, storage_adapter, mock_s3_client) -> None:
        """ClientError 시 StorageError 발생."""
        mock_s3_client.delete_object.side_effect = make_client_error("AccessDenied")
        with pytest.raises(StorageError):
            storage_adapter.delete("bucket", "restricted.txt")

    def test_delete_botocore_error(self, storage_adapter, mock_s3_client) -> None:
        """BotoCoreError 시 StorageError 발생."""
        mock_s3_client.delete_object.side_effect = BotoCoreError()
        with pytest.raises(StorageError):
            storage_adapter.delete("bucket", "key")


# ==============================================================================
# Task 6: ensure_bucket / ensure_buckets
# ==============================================================================


class TestEnsureBucket:
    """버킷 초기화 유틸리티 검증."""

    def test_existing_bucket_no_create(self, storage_adapter, mock_s3_client) -> None:
        """버킷 존재 시 create_bucket을 호출하지 않는다 (멱등)."""
        mock_s3_client.head_bucket.return_value = {}
        storage_adapter.ensure_bucket("existing-bucket")
        mock_s3_client.head_bucket.assert_called_once_with(Bucket="existing-bucket")
        mock_s3_client.create_bucket.assert_not_called()

    def test_missing_bucket_404_creates(self, storage_adapter, mock_s3_client) -> None:
        """404 에러 시 버킷을 생성한다."""
        mock_s3_client.head_bucket.side_effect = make_client_error("404")
        storage_adapter.ensure_bucket("new-bucket")
        mock_s3_client.create_bucket.assert_called_once_with(Bucket="new-bucket")

    def test_missing_bucket_nosuchbucket_creates(self, storage_adapter, mock_s3_client) -> None:
        """NoSuchBucket 에러 시 버킷을 생성한다."""
        mock_s3_client.head_bucket.side_effect = make_client_error("NoSuchBucket")
        storage_adapter.ensure_bucket("new-bucket")
        mock_s3_client.create_bucket.assert_called_once_with(Bucket="new-bucket")

    def test_other_error_raises_storage_error(self, storage_adapter, mock_s3_client) -> None:
        """404/NoSuchBucket 외 에러 시 StorageError 발생."""
        mock_s3_client.head_bucket.side_effect = make_client_error("AccessDenied")
        with pytest.raises(StorageError):
            storage_adapter.ensure_bucket("forbidden-bucket")

    def test_create_bucket_failure_raises_storage_error(self, storage_adapter, mock_s3_client) -> None:
        """create_bucket 실패 시 StorageError 발생."""
        mock_s3_client.head_bucket.side_effect = make_client_error("404")
        mock_s3_client.create_bucket.side_effect = make_client_error("InternalError")
        with pytest.raises(StorageError):
            storage_adapter.ensure_bucket("fail-bucket")

    def test_idempotent_multiple_calls(self, storage_adapter, mock_s3_client) -> None:
        """여러 번 호출해도 에러 없이 동작한다 (멱등)."""
        mock_s3_client.head_bucket.return_value = {}
        storage_adapter.ensure_bucket("bucket")
        storage_adapter.ensure_bucket("bucket")
        assert mock_s3_client.head_bucket.call_count == 2
        mock_s3_client.create_bucket.assert_not_called()


class TestEnsureBuckets:
    """ensure_buckets 메서드 검증."""

    def test_default_bucket_list(self, storage_adapter, mock_s3_client) -> None:
        """None 전달 시 기본 버킷 목록으로 호출한다."""
        mock_s3_client.head_bucket.return_value = {}
        storage_adapter.ensure_buckets(None)
        mock_s3_client.head_bucket.assert_called_once_with(Bucket="tips-arf2")

    def test_custom_bucket_list(self, storage_adapter, mock_s3_client) -> None:
        """커스텀 목록의 각 버킷에 대해 ensure_bucket을 호출한다."""
        mock_s3_client.head_bucket.return_value = {}
        storage_adapter.ensure_buckets(["a", "b"])
        assert mock_s3_client.head_bucket.call_count == 2
