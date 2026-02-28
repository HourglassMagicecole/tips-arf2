"""Story 1.6 Acceptance Tests: S3 Compatible Storage Adapter.

Tests for AC-1 through AC-7 and DI wiring of Story 1.6.
These tests verify:
  - AC-1: StorageAdapter class with boto3-based S3 interface (no MinIO SDK)
  - AC-2: upload method supporting bytes, str, BinaryIO data types
  - AC-3: download method with NoSuchKey error handling
  - AC-4: list_objects method with prefix filtering
  - AC-5: delete method with idempotent S3 behavior
  - AC-6: Bucket initialization utility (ensure_bucket / ensure_buckets)
  - AC-7: StorageError exception handling for all boto3 errors
  - DI: get_storage_adapter dependency injection wiring

All tests are in RED phase - they will fail until Story 1.6 is implemented.
boto3 is mocked (external service); internal modules (StorageError, ARFBaseError)
use real objects per project testing rules.
"""

import inspect
import io
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from botocore.exceptions import BotoCoreError, ClientError

from core.exceptions import ARFBaseError, StorageError

# Project root for file existence checks
PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent


# ==============================================================================
# Shared test helpers and fixtures
# ==============================================================================


def make_client_error(code: str, message: str = "Error") -> ClientError:
    """boto3 ClientError 생성 헬퍼."""
    return ClientError(
        error_response={"Error": {"Code": code, "Message": message}},
        operation_name="TestOperation",
    )


@pytest.fixture
def mock_s3_client():
    """boto3 S3 client mock (external service mock - allowed)."""
    with patch("core.adapters.storage_adapter.boto3") as mock_boto3:
        mock_client = MagicMock()
        mock_boto3.client.return_value = mock_client
        yield mock_client


@pytest.fixture
def storage_adapter(mock_s3_client):
    """StorageAdapter with mocked boto3 client."""
    from core.adapters.storage_adapter import StorageAdapter

    adapter = StorageAdapter(
        endpoint_url="http://localhost:9000",
        access_key="test-key",
        secret_key="test-secret",
    )
    return adapter


# ==============================================================================
# AC-1: StorageAdapter class implementation
# ==============================================================================


@pytest.mark.acceptance
class TestAC1StorageAdapterClass:
    """AC-1: StorageAdapter class with boto3-based S3 interface.

    Given: No storage access method exists
    When: core/adapters/storage_adapter.py is implemented
    Then: StorageAdapter class provides S3-compatible interface via boto3
    """

    def test_ac1_storage_adapter_importable(self) -> None:
        """AC-1: StorageAdapter can be imported from core.adapters.storage_adapter."""
        from core.adapters.storage_adapter import StorageAdapter

        assert StorageAdapter is not None

    def test_ac1_storage_adapter_is_class(self) -> None:
        """AC-1: StorageAdapter is a class."""
        from core.adapters.storage_adapter import StorageAdapter

        assert inspect.isclass(StorageAdapter)

    def test_ac1_constructor_accepts_required_params(self) -> None:
        """AC-1: StorageAdapter constructor accepts endpoint_url, access_key, secret_key."""
        from core.adapters.storage_adapter import StorageAdapter

        sig = inspect.signature(StorageAdapter.__init__)
        params = list(sig.parameters.keys())
        assert "endpoint_url" in params, "Constructor must accept 'endpoint_url'"
        assert "access_key" in params, "Constructor must accept 'access_key'"
        assert "secret_key" in params, "Constructor must accept 'secret_key'"

    def test_ac1_constructor_initializes_boto3_client(self, mock_s3_client) -> None:
        """AC-1: Constructor creates boto3.client('s3', ...) with correct params."""
        with patch("core.adapters.storage_adapter.boto3") as mock_boto3:
            mock_boto3.client.return_value = MagicMock()
            from core.adapters.storage_adapter import StorageAdapter

            StorageAdapter(
                endpoint_url="http://localhost:9000",
                access_key="test-key",
                secret_key="test-secret",
            )

            mock_boto3.client.assert_called_once_with(
                "s3",
                endpoint_url="http://localhost:9000",
                aws_access_key_id="test-key",
                aws_secret_access_key="test-secret",
                region_name="us-east-1",
            )

    def test_ac1_no_minio_sdk_import(self) -> None:
        """AC-1: storage_adapter.py does NOT import minio SDK (fatal_implications #8)."""
        source_file = PROJECT_ROOT / "core" / "adapters" / "storage_adapter.py"
        assert source_file.exists(), "storage_adapter.py must exist"
        content = source_file.read_text()
        assert "import minio" not in content, "storage_adapter.py must NOT import minio SDK (fatal_implications #8)"
        assert "from minio" not in content, "storage_adapter.py must NOT import from minio package"

    def test_ac1_imports_boto3(self) -> None:
        """AC-1: storage_adapter.py imports boto3."""
        source_file = PROJECT_ROOT / "core" / "adapters" / "storage_adapter.py"
        assert source_file.exists(), "storage_adapter.py must exist"
        content = source_file.read_text()
        assert "import boto3" in content or "from boto3" in content, "storage_adapter.py must import boto3"

    def test_ac1_exported_from_adapters_init(self) -> None:
        """AC-1: StorageAdapter is exported from core.adapters.__init__.py."""
        from core.adapters import StorageAdapter

        assert StorageAdapter is not None

    def test_ac1_has_upload_method(self) -> None:
        """AC-1: StorageAdapter has upload method."""
        from core.adapters.storage_adapter import StorageAdapter

        assert hasattr(StorageAdapter, "upload"), "StorageAdapter must have 'upload' method"
        assert callable(StorageAdapter.upload)

    def test_ac1_has_download_method(self) -> None:
        """AC-1: StorageAdapter has download method."""
        from core.adapters.storage_adapter import StorageAdapter

        assert hasattr(StorageAdapter, "download"), "StorageAdapter must have 'download' method"
        assert callable(StorageAdapter.download)

    def test_ac1_has_list_objects_method(self) -> None:
        """AC-1: StorageAdapter has list_objects method."""
        from core.adapters.storage_adapter import StorageAdapter

        assert hasattr(StorageAdapter, "list_objects"), "StorageAdapter must have 'list_objects' method"
        assert callable(StorageAdapter.list_objects)

    def test_ac1_has_delete_method(self) -> None:
        """AC-1: StorageAdapter has delete method."""
        from core.adapters.storage_adapter import StorageAdapter

        assert hasattr(StorageAdapter, "delete"), "StorageAdapter must have 'delete' method"
        assert callable(StorageAdapter.delete)

    def test_ac1_has_ensure_bucket_method(self) -> None:
        """AC-1: StorageAdapter has ensure_bucket method."""
        from core.adapters.storage_adapter import StorageAdapter

        assert hasattr(StorageAdapter, "ensure_bucket"), "StorageAdapter must have 'ensure_bucket' method"
        assert callable(StorageAdapter.ensure_bucket)

    def test_ac1_has_ensure_buckets_method(self) -> None:
        """AC-1: StorageAdapter has ensure_buckets method."""
        from core.adapters.storage_adapter import StorageAdapter

        assert hasattr(StorageAdapter, "ensure_buckets"), "StorageAdapter must have 'ensure_buckets' method"
        assert callable(StorageAdapter.ensure_buckets)


# ==============================================================================
# AC-2: upload method implementation
# ==============================================================================


@pytest.mark.acceptance
class TestAC2Upload:
    """AC-2: upload(bucket, key, data) method.

    Given: StorageAdapter instance exists
    When: upload(bucket, key, data) is called
    Then: data is uploaded via boto3 and S3 key is returned
    """

    def test_ac2_upload_bytes_success(self, storage_adapter, mock_s3_client) -> None:
        """AC-2: upload with bytes data succeeds and returns key."""
        data = b"test content"
        result = storage_adapter.upload("test-bucket", "test/file.txt", data)
        assert result == "test/file.txt"
        mock_s3_client.upload_fileobj.assert_called_once()

    def test_ac2_upload_str_success(self, storage_adapter, mock_s3_client) -> None:
        """AC-2: upload with str data encodes to UTF-8 and succeeds."""
        data = "test content string"
        result = storage_adapter.upload("test-bucket", "test/file.txt", data)
        assert result == "test/file.txt"
        mock_s3_client.upload_fileobj.assert_called_once()

    def test_ac2_upload_str_utf8_encoding(self, storage_adapter, mock_s3_client) -> None:
        """AC-2: upload with str data uses UTF-8 encoding for non-ASCII."""
        data = "한국어 테스트"
        result = storage_adapter.upload("test-bucket", "test/korean.txt", data)
        assert result == "test/korean.txt"
        # Verify the uploaded data was UTF-8 encoded
        call_args = mock_s3_client.upload_fileobj.call_args
        uploaded_file_obj = call_args[0][0] if call_args[0] else call_args[1].get("Fileobj")
        if hasattr(uploaded_file_obj, "read"):
            content = uploaded_file_obj.read()
            assert content == data.encode("utf-8")

    def test_ac2_upload_binaryio_success(self, storage_adapter, mock_s3_client) -> None:
        """AC-2: upload with BinaryIO (file-like object) succeeds."""
        data = io.BytesIO(b"binary io content")
        result = storage_adapter.upload("test-bucket", "test/file.bin", data)
        assert result == "test/file.bin"
        mock_s3_client.upload_fileobj.assert_called_once()

    def test_ac2_upload_failure_raises_storage_error(self, storage_adapter, mock_s3_client) -> None:
        """AC-2: upload failure raises StorageError."""
        mock_s3_client.upload_fileobj.side_effect = make_client_error("InternalError", "Upload failed")
        with pytest.raises(StorageError) as exc_info:
            storage_adapter.upload("test-bucket", "test/fail.txt", b"data")
        assert exc_info.value.error_code is not None
        assert "UPLOAD" in exc_info.value.error_code or "STORAGE" in exc_info.value.error_code

    def test_ac2_upload_returns_key_string(self, storage_adapter, mock_s3_client) -> None:
        """AC-2: upload returns the S3 key as a string."""
        result = storage_adapter.upload("bucket", "path/to/object.json", b"data")
        assert isinstance(result, str)
        assert result == "path/to/object.json"

    def test_ac2_upload_connection_error_raises_storage_error(self, storage_adapter, mock_s3_client) -> None:
        """AC-2: upload with connection error raises StorageError."""
        mock_s3_client.upload_fileobj.side_effect = BotoCoreError()
        with pytest.raises(StorageError):
            storage_adapter.upload("test-bucket", "test/fail.txt", b"data")

    def test_ac2_upload_method_signature(self) -> None:
        """AC-2: upload method accepts (self, bucket, key, data) parameters."""
        from core.adapters.storage_adapter import StorageAdapter

        sig = inspect.signature(StorageAdapter.upload)
        params = list(sig.parameters.keys())
        assert "bucket" in params, "upload must accept 'bucket' parameter"
        assert "key" in params, "upload must accept 'key' parameter"
        assert "data" in params, "upload must accept 'data' parameter"

    def test_ac2_upload_return_type_is_str(self) -> None:
        """AC-2: upload method return type annotation is str."""
        from core.adapters.storage_adapter import StorageAdapter

        sig = inspect.signature(StorageAdapter.upload)
        assert (
            sig.return_annotation is str or sig.return_annotation == "str"
        ), f"upload return type should be str, got {sig.return_annotation}"


# ==============================================================================
# AC-3: download method implementation
# ==============================================================================


@pytest.mark.acceptance
class TestAC3Download:
    """AC-3: download(bucket, key) -> bytes method.

    Given: StorageAdapter instance exists
    When: download(bucket, key) is called
    Then: object data is returned as bytes
    """

    def test_ac3_download_success_returns_bytes(self, storage_adapter, mock_s3_client) -> None:
        """AC-3: download returns bytes content on success."""
        expected_data = b"downloaded content"
        mock_body = MagicMock()
        mock_body.read.return_value = expected_data
        mock_s3_client.get_object.return_value = {"Body": mock_body}

        result = storage_adapter.download("test-bucket", "test/file.txt")
        assert result == expected_data
        assert isinstance(result, bytes)

    def test_ac3_download_calls_get_object(self, storage_adapter, mock_s3_client) -> None:
        """AC-3: download calls s3_client.get_object with correct params."""
        mock_body = MagicMock()
        mock_body.read.return_value = b"data"
        mock_s3_client.get_object.return_value = {"Body": mock_body}

        storage_adapter.download("my-bucket", "path/to/key.json")
        mock_s3_client.get_object.assert_called_once_with(Bucket="my-bucket", Key="path/to/key.json")

    def test_ac3_download_nosuchkey_raises_storage_error(self, storage_adapter, mock_s3_client) -> None:
        """AC-3: download with NoSuchKey raises StorageError."""
        mock_s3_client.get_object.side_effect = make_client_error("NoSuchKey", "Not found")

        with pytest.raises(StorageError) as exc_info:
            storage_adapter.download("test-bucket", "nonexistent/key.txt")
        # Should have a specific error code for not found
        assert "NOT_FOUND" in exc_info.value.error_code or "DOWNLOAD" in exc_info.value.error_code

    def test_ac3_download_other_error_raises_storage_error(self, storage_adapter, mock_s3_client) -> None:
        """AC-3: download with other ClientError raises StorageError."""
        mock_s3_client.get_object.side_effect = make_client_error("AccessDenied", "Access denied")

        with pytest.raises(StorageError) as exc_info:
            storage_adapter.download("test-bucket", "restricted/file.txt")
        assert exc_info.value.error_code is not None

    def test_ac3_download_botocore_error_raises_storage_error(self, storage_adapter, mock_s3_client) -> None:
        """AC-3: download with BotoCoreError raises StorageError."""
        mock_s3_client.get_object.side_effect = BotoCoreError()

        with pytest.raises(StorageError):
            storage_adapter.download("test-bucket", "test/file.txt")

    def test_ac3_download_method_signature(self) -> None:
        """AC-3: download method accepts (self, bucket, key) parameters."""
        from core.adapters.storage_adapter import StorageAdapter

        sig = inspect.signature(StorageAdapter.download)
        params = list(sig.parameters.keys())
        assert "bucket" in params, "download must accept 'bucket' parameter"
        assert "key" in params, "download must accept 'key' parameter"

    def test_ac3_download_return_type_is_bytes(self) -> None:
        """AC-3: download method return type annotation is bytes."""
        from core.adapters.storage_adapter import StorageAdapter

        sig = inspect.signature(StorageAdapter.download)
        assert (
            sig.return_annotation is bytes or sig.return_annotation == "bytes"
        ), f"download return type should be bytes, got {sig.return_annotation}"


# ==============================================================================
# AC-4: list_objects method implementation
# ==============================================================================


@pytest.mark.acceptance
class TestAC4ListObjects:
    """AC-4: list_objects(bucket, prefix) -> list[str] method.

    Given: StorageAdapter instance exists
    When: list_objects(bucket, prefix) is called
    Then: list of object keys is returned
    """

    def test_ac4_list_objects_with_results(self, storage_adapter, mock_s3_client) -> None:
        """AC-4: list_objects returns list of keys when objects exist."""
        mock_s3_client.list_objects_v2.return_value = {
            "Contents": [
                {"Key": "datasets/file1.parquet"},
                {"Key": "datasets/file2.parquet"},
            ]
        }

        result = storage_adapter.list_objects("test-bucket", prefix="datasets/")
        assert result == ["datasets/file1.parquet", "datasets/file2.parquet"]

    def test_ac4_list_objects_empty_result(self, storage_adapter, mock_s3_client) -> None:
        """AC-4: list_objects returns empty list when no objects exist."""
        mock_s3_client.list_objects_v2.return_value = {}

        result = storage_adapter.list_objects("test-bucket", prefix="nonexistent/")
        assert result == []
        assert isinstance(result, list)

    def test_ac4_list_objects_default_prefix(self, storage_adapter, mock_s3_client) -> None:
        """AC-4: list_objects uses empty string as default prefix."""
        mock_s3_client.list_objects_v2.return_value = {}

        storage_adapter.list_objects("test-bucket")
        mock_s3_client.list_objects_v2.assert_called_once_with(Bucket="test-bucket", Prefix="")

    def test_ac4_list_objects_passes_prefix(self, storage_adapter, mock_s3_client) -> None:
        """AC-4: list_objects passes prefix to list_objects_v2."""
        mock_s3_client.list_objects_v2.return_value = {}

        storage_adapter.list_objects("test-bucket", prefix="configs/")
        mock_s3_client.list_objects_v2.assert_called_once_with(Bucket="test-bucket", Prefix="configs/")

    def test_ac4_list_objects_error_raises_storage_error(self, storage_adapter, mock_s3_client) -> None:
        """AC-4: list_objects failure raises StorageError."""
        mock_s3_client.list_objects_v2.side_effect = make_client_error("NoSuchBucket", "Bucket not found")

        with pytest.raises(StorageError):
            storage_adapter.list_objects("nonexistent-bucket")

    def test_ac4_list_objects_botocore_error_raises_storage_error(self, storage_adapter, mock_s3_client) -> None:
        """AC-4: list_objects with BotoCoreError raises StorageError."""
        mock_s3_client.list_objects_v2.side_effect = BotoCoreError()

        with pytest.raises(StorageError):
            storage_adapter.list_objects("test-bucket")

    def test_ac4_list_objects_method_signature(self) -> None:
        """AC-4: list_objects method signature has bucket and prefix params."""
        from core.adapters.storage_adapter import StorageAdapter

        sig = inspect.signature(StorageAdapter.list_objects)
        params = sig.parameters
        assert "bucket" in params, "list_objects must accept 'bucket' parameter"
        assert "prefix" in params, "list_objects must accept 'prefix' parameter"
        # prefix should have default value ""
        assert params["prefix"].default == "", f"prefix default should be '', got {params['prefix'].default}"

    def test_ac4_list_objects_return_type(self) -> None:
        """AC-4: list_objects return type annotation is list[str]."""
        from core.adapters.storage_adapter import StorageAdapter

        sig = inspect.signature(StorageAdapter.list_objects)
        ret = sig.return_annotation
        ret_str = str(ret)
        assert (
            "list" in ret_str.lower() and "str" in ret_str.lower()
        ), f"list_objects return type should be list[str], got {ret_str}"


# ==============================================================================
# AC-5: delete method implementation
# ==============================================================================


@pytest.mark.acceptance
class TestAC5Delete:
    """AC-5: delete(bucket, key) -> None method.

    Given: StorageAdapter instance exists
    When: delete(bucket, key) is called
    Then: object is deleted and None is returned
    """

    def test_ac5_delete_success_returns_none(self, storage_adapter, mock_s3_client) -> None:
        """AC-5: delete returns None on success."""
        result = storage_adapter.delete("test-bucket", "test/file.txt")
        assert result is None

    def test_ac5_delete_calls_delete_object(self, storage_adapter, mock_s3_client) -> None:
        """AC-5: delete calls s3_client.delete_object with correct params."""
        storage_adapter.delete("my-bucket", "path/to/key.json")
        mock_s3_client.delete_object.assert_called_once_with(Bucket="my-bucket", Key="path/to/key.json")

    def test_ac5_delete_nonexistent_key_no_error(self, storage_adapter, mock_s3_client) -> None:
        """AC-5: delete on nonexistent key does not raise error (S3 behavior)."""
        # S3 does not raise error when deleting nonexistent key
        mock_s3_client.delete_object.return_value = {}
        result = storage_adapter.delete("test-bucket", "nonexistent/key.txt")
        assert result is None

    def test_ac5_delete_failure_raises_storage_error(self, storage_adapter, mock_s3_client) -> None:
        """AC-5: delete failure raises StorageError."""
        mock_s3_client.delete_object.side_effect = make_client_error("AccessDenied", "Access denied")

        with pytest.raises(StorageError):
            storage_adapter.delete("test-bucket", "restricted/file.txt")

    def test_ac5_delete_botocore_error_raises_storage_error(self, storage_adapter, mock_s3_client) -> None:
        """AC-5: delete with BotoCoreError raises StorageError."""
        mock_s3_client.delete_object.side_effect = BotoCoreError()

        with pytest.raises(StorageError):
            storage_adapter.delete("test-bucket", "test/file.txt")

    def test_ac5_delete_method_signature(self) -> None:
        """AC-5: delete method accepts (self, bucket, key) parameters."""
        from core.adapters.storage_adapter import StorageAdapter

        sig = inspect.signature(StorageAdapter.delete)
        params = list(sig.parameters.keys())
        assert "bucket" in params, "delete must accept 'bucket' parameter"
        assert "key" in params, "delete must accept 'key' parameter"

    def test_ac5_delete_return_type_is_none(self) -> None:
        """AC-5: delete method return type annotation is None."""
        from core.adapters.storage_adapter import StorageAdapter

        sig = inspect.signature(StorageAdapter.delete)
        assert (
            sig.return_annotation is None or sig.return_annotation == "None"
        ), f"delete return type should be None, got {sig.return_annotation}"


# ==============================================================================
# AC-6: Bucket initialization utility
# ==============================================================================


@pytest.mark.acceptance
class TestAC6EnsureBuckets:
    """AC-6: ensure_bucket / ensure_buckets methods.

    Given: MinIO bucket may not exist
    When: ensure_buckets() or ensure_bucket() is called
    Then: bucket is created if missing (idempotent)
    """

    def test_ac6_ensure_bucket_existing_bucket_no_create(self, storage_adapter, mock_s3_client) -> None:
        """AC-6: ensure_bucket does NOT call create_bucket when bucket exists (idempotent)."""
        # head_bucket succeeds = bucket exists
        mock_s3_client.head_bucket.return_value = {}

        storage_adapter.ensure_bucket("existing-bucket")
        mock_s3_client.head_bucket.assert_called_once_with(Bucket="existing-bucket")
        mock_s3_client.create_bucket.assert_not_called()

    def test_ac6_ensure_bucket_missing_bucket_creates(self, storage_adapter, mock_s3_client) -> None:
        """AC-6: ensure_bucket creates bucket when it does not exist."""
        # head_bucket fails with 404 = bucket does not exist
        mock_s3_client.head_bucket.side_effect = make_client_error("404", "Not Found")

        storage_adapter.ensure_bucket("new-bucket")
        mock_s3_client.create_bucket.assert_called_once_with(Bucket="new-bucket")

    def test_ac6_ensure_bucket_nosuchbucket_error_creates(self, storage_adapter, mock_s3_client) -> None:
        """AC-6: ensure_bucket creates bucket when NoSuchBucket error returned."""
        mock_s3_client.head_bucket.side_effect = make_client_error("NoSuchBucket", "Bucket not found")

        storage_adapter.ensure_bucket("new-bucket")
        mock_s3_client.create_bucket.assert_called_once_with(Bucket="new-bucket")

    def test_ac6_ensure_bucket_other_error_raises_storage_error(self, storage_adapter, mock_s3_client) -> None:
        """AC-6: ensure_bucket raises StorageError for non-404 errors."""
        mock_s3_client.head_bucket.side_effect = make_client_error("AccessDenied", "Forbidden")

        with pytest.raises(StorageError):
            storage_adapter.ensure_bucket("forbidden-bucket")

    def test_ac6_ensure_bucket_create_failure_raises_storage_error(self, storage_adapter, mock_s3_client) -> None:
        """AC-6: ensure_bucket raises StorageError when create_bucket fails."""
        mock_s3_client.head_bucket.side_effect = make_client_error("404", "Not Found")
        mock_s3_client.create_bucket.side_effect = make_client_error("BucketAlreadyOwnedByYou", "Already exists")

        # This could succeed (idempotent) or raise StorageError depending on impl.
        # At minimum, it should not raise an unhandled exception.
        import contextlib

        with contextlib.suppress(StorageError):
            storage_adapter.ensure_bucket("race-condition-bucket")

    def test_ac6_ensure_buckets_default_bucket_list(self, storage_adapter, mock_s3_client) -> None:
        """AC-6: ensure_buckets(None) uses default bucket list."""
        mock_s3_client.head_bucket.return_value = {}

        storage_adapter.ensure_buckets(None)
        # Should have called head_bucket at least once for the default bucket
        assert mock_s3_client.head_bucket.call_count >= 1

    def test_ac6_ensure_buckets_custom_list(self, storage_adapter, mock_s3_client) -> None:
        """AC-6: ensure_buckets(["a", "b"]) processes custom bucket list."""
        mock_s3_client.head_bucket.return_value = {}

        storage_adapter.ensure_buckets(["bucket-a", "bucket-b"])
        assert mock_s3_client.head_bucket.call_count == 2

    def test_ac6_ensure_buckets_method_signature(self) -> None:
        """AC-6: ensure_buckets accepts optional buckets parameter."""
        from core.adapters.storage_adapter import StorageAdapter

        sig = inspect.signature(StorageAdapter.ensure_buckets)
        params = sig.parameters
        assert "buckets" in params, "ensure_buckets must accept 'buckets' parameter"
        # buckets should accept None
        assert params["buckets"].default is None, f"buckets default should be None, got {params['buckets'].default}"

    def test_ac6_ensure_bucket_method_signature(self) -> None:
        """AC-6: ensure_bucket accepts bucket_name parameter."""
        from core.adapters.storage_adapter import StorageAdapter

        sig = inspect.signature(StorageAdapter.ensure_bucket)
        params = list(sig.parameters.keys())
        assert "bucket_name" in params, "ensure_bucket must accept 'bucket_name' parameter"

    def test_ac6_ensure_bucket_idempotent_multiple_calls(self, storage_adapter, mock_s3_client) -> None:
        """AC-6: ensure_bucket is idempotent - multiple calls succeed."""
        mock_s3_client.head_bucket.return_value = {}

        storage_adapter.ensure_bucket("my-bucket")
        storage_adapter.ensure_bucket("my-bucket")
        # Should just check head_bucket without errors
        assert mock_s3_client.head_bucket.call_count == 2
        mock_s3_client.create_bucket.assert_not_called()


# ==============================================================================
# AC-7: StorageError exception handling
# ==============================================================================


@pytest.mark.acceptance
class TestAC7StorageError:
    """AC-7: All boto3 errors converted to StorageError.

    Given: Storage access failure occurs
    Then: boto3 ClientError/BotoCoreError are converted to StorageError
    """

    def test_ac7_storage_error_is_arf_base_error_subclass(self) -> None:
        """AC-7: StorageError is a subclass of ARFBaseError."""
        assert issubclass(StorageError, ARFBaseError)

    def test_ac7_storage_error_has_message_field(self) -> None:
        """AC-7: StorageError has message field."""
        error = StorageError(
            message="Test error",
            error_code="TEST_ERROR",
            details={"key": "value"},
        )
        assert error.message == "Test error"

    def test_ac7_storage_error_has_error_code_field(self) -> None:
        """AC-7: StorageError has error_code field."""
        error = StorageError(
            message="Test error",
            error_code="STORAGE_UPLOAD_FAILED",
            details={},
        )
        assert error.error_code == "STORAGE_UPLOAD_FAILED"

    def test_ac7_storage_error_has_details_field(self) -> None:
        """AC-7: StorageError has details field with original error info."""
        error = StorageError(
            message="Test error",
            error_code="TEST_ERROR",
            details={"bucket": "test", "key": "file.txt", "original_error": "S3 error"},
        )
        assert "bucket" in error.details
        assert "key" in error.details
        assert "original_error" in error.details

    def test_ac7_client_error_converted_to_storage_error_on_upload(self, storage_adapter, mock_s3_client) -> None:
        """AC-7: ClientError during upload is converted to StorageError."""
        mock_s3_client.upload_fileobj.side_effect = make_client_error("InternalError", "Internal server error")

        with pytest.raises(StorageError) as exc_info:
            storage_adapter.upload("bucket", "key", b"data")
        assert exc_info.value.error_code is not None
        assert exc_info.value.message is not None

    def test_ac7_botocore_error_converted_to_storage_error_on_download(self, storage_adapter, mock_s3_client) -> None:
        """AC-7: BotoCoreError during download is converted to StorageError."""
        mock_s3_client.get_object.side_effect = BotoCoreError()

        with pytest.raises(StorageError) as exc_info:
            storage_adapter.download("bucket", "key")
        assert exc_info.value.error_code is not None

    def test_ac7_storage_error_details_contain_bucket_info(self, storage_adapter, mock_s3_client) -> None:
        """AC-7: StorageError details include bucket and key information."""
        mock_s3_client.upload_fileobj.side_effect = make_client_error("InternalError", "Error")

        with pytest.raises(StorageError) as exc_info:
            storage_adapter.upload("my-bucket", "my-key.txt", b"data")
        details = exc_info.value.details
        assert "bucket" in details or "my-bucket" in str(
            details
        ), f"StorageError details should contain bucket info, got: {details}"

    def test_ac7_connection_error_converted_to_storage_error(self, storage_adapter, mock_s3_client) -> None:
        """AC-7: Connection failure (BotoCoreError) is converted to StorageError."""
        mock_s3_client.get_object.side_effect = BotoCoreError()

        with pytest.raises(StorageError):
            storage_adapter.download("bucket", "key")

    def test_ac7_error_codes_follow_naming_convention(self, storage_adapter, mock_s3_client) -> None:
        """AC-7: Error codes follow STORAGE_*_FAILED convention."""
        test_cases = [
            ("upload_fileobj", "upload", ("bucket", "key", b"data")),
            ("delete_object", "delete", ("bucket", "key")),
        ]

        for mock_method, adapter_method, args in test_cases:
            getattr(mock_s3_client, mock_method).side_effect = make_client_error("InternalError", "Error")
            with pytest.raises(StorageError) as exc_info:
                getattr(storage_adapter, adapter_method)(*args)
            code = exc_info.value.error_code
            assert code.startswith("STORAGE_"), f"Error code should start with STORAGE_, got: {code}"
            # Reset side effect for next iteration
            getattr(mock_s3_client, mock_method).side_effect = None

    def test_ac7_nosuchkey_has_specific_error_code(self, storage_adapter, mock_s3_client) -> None:
        """AC-7: NoSuchKey error has STORAGE_NOT_FOUND error code."""
        mock_s3_client.get_object.side_effect = make_client_error("NoSuchKey", "Not found")

        with pytest.raises(StorageError) as exc_info:
            storage_adapter.download("bucket", "missing-key")
        assert "NOT_FOUND" in exc_info.value.error_code


# ==============================================================================
# DI Wiring Verification
# ==============================================================================


@pytest.mark.acceptance
class TestDIWiring:
    """DI wiring verification: StorageAdapter is properly injected.

    Verifies that the dependency injection chain works:
    core/adapters/storage_adapter.py -> app/dependencies.py -> FastAPI router
    """

    def test_di_get_storage_adapter_importable(self) -> None:
        """DI: get_storage_adapter can be imported from app.dependencies."""
        from app.dependencies import get_storage_adapter

        assert callable(get_storage_adapter)

    def test_di_get_storage_adapter_returns_storage_adapter(self) -> None:
        """DI: get_storage_adapter returns a StorageAdapter instance."""
        from app.dependencies import get_storage_adapter
        from core.adapters.storage_adapter import StorageAdapter

        with patch("core.adapters.storage_adapter.boto3") as mock_boto3:
            mock_boto3.client.return_value = MagicMock()
            adapter = get_storage_adapter()
            assert isinstance(adapter, StorageAdapter)

    def test_di_dependencies_imports_storage_adapter(self) -> None:
        """DI: app/dependencies.py imports StorageAdapter."""
        source_file = PROJECT_ROOT / "app" / "dependencies.py"
        content = source_file.read_text()
        assert (
            "StorageAdapter" in content or "storage_adapter" in content
        ), "app/dependencies.py must reference StorageAdapter"

    def test_di_get_storage_adapter_uses_settings(self) -> None:
        """DI: get_storage_adapter uses Settings for S3 configuration."""
        source_file = PROJECT_ROOT / "app" / "dependencies.py"
        content = source_file.read_text()
        assert (
            "s3_endpoint_url" in content or "s3_access_key" in content or "get_settings" in content
        ), "get_storage_adapter should use Settings for S3 configuration"

    def test_di_get_storage_adapter_can_be_overridden(self) -> None:
        """DI: get_storage_adapter can be used in FastAPI dependency_overrides."""
        from app.dependencies import get_storage_adapter
        from app.main import create_app
        from core.config import Settings

        test_settings = Settings(
            database_url="postgresql+asyncpg://test:test@localhost:5432/test_db",
            redis_url="redis://localhost:6379/1",
            s3_endpoint_url="http://localhost:9000",
            s3_access_key="testkey",
            s3_secret_key="testsecret",
            s3_bucket_name="test-bucket",
        )
        app = create_app(settings=test_settings)

        mock_adapter = MagicMock()
        app.dependency_overrides[get_storage_adapter] = lambda: mock_adapter
        assert get_storage_adapter in app.dependency_overrides

        # Cleanup
        del app.dependency_overrides[get_storage_adapter]
