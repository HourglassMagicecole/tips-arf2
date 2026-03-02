"""S3 호환 스토리지 어댑터.

boto3 S3 API를 래핑하여 파일 업로드/다운로드/목록/삭제 기능을 제공한다.
MinIO 또는 AWS S3와 호환되며, 모든 boto3 예외를 StorageError로 변환한다.

사용 규칙:
    - boto3 S3 호환 API만 사용 (MinIO SDK 사용 금지 — fatal_implications #8)
    - 모든 예외는 StorageError(ARFBaseError 하위)로 변환
    - modules/에서 직접 import 금지 — DI를 통해 주입받아 사용
"""

import io
from typing import BinaryIO

import boto3
import structlog
from botocore.exceptions import BotoCoreError, ClientError

from core.exceptions import StorageError


class StorageAdapter:
    """S3 호환 스토리지 어댑터.

    boto3 기반으로 S3/MinIO에 파일을 업로드/다운로드/삭제하고
    버킷을 관리하는 기능을 제공한다.

    Args:
        endpoint_url: S3 호환 엔드포인트 URL (예: http://minio:9000)
        access_key: AWS Access Key ID
        secret_key: AWS Secret Access Key
        region_name: AWS 리전 (기본값: us-east-1)
        default_bucket: 기본 버킷 이름 (기본값: tips-arf2)
    """

    def __init__(
        self,
        endpoint_url: str,
        access_key: str,
        secret_key: str,
        region_name: str = "us-east-1",
        default_bucket: str = "tips-arf2",
    ) -> None:
        self._client = boto3.client(
            "s3",
            endpoint_url=endpoint_url,
            aws_access_key_id=access_key,
            aws_secret_access_key=secret_key,
            region_name=region_name,
        )
        self._default_bucket = default_bucket
        self._logger = structlog.get_logger(__name__)

    @property
    def default_bucket(self) -> str:
        """기본 버킷 이름을 반환한다."""
        return self._default_bucket

    def _handle_error(self, operation: str, error: Exception, bucket: str, key: str = "") -> None:
        """boto3 예외를 StorageError로 변환하여 raise한다.

        Args:
            operation: 실패한 작업명 (UPLOAD, DOWNLOAD, LIST, DELETE, BUCKET)
            error: 원본 예외
            bucket: 대상 버킷 이름
            key: 대상 객체 키 (선택)

        Raises:
            StorageError: 변환된 도메인 예외
        """
        self._logger.error(
            "storage_operation_failed",
            operation=operation,
            bucket=bucket,
            key=key,
            error=str(error),
        )
        raise StorageError(
            message=f"스토리지 {operation} 실패: {error}",
            error_code=f"STORAGE_{operation}_FAILED",
            details={
                "bucket": bucket,
                "key": key,
                "original_error": str(error),
            },
        )

    def upload(self, bucket: str, key: str, data: bytes | str | BinaryIO) -> str:
        """파일을 S3에 업로드한다.

        Args:
            bucket: 대상 버킷 이름
            key: S3 객체 키 (경로)
            data: 업로드할 데이터 (bytes, str, 또는 file-like 객체)

        Returns:
            업로드된 객체의 S3 키

        Raises:
            StorageError: 업로드 실패 시
        """
        try:
            file_obj: BinaryIO
            if isinstance(data, str):
                file_obj = io.BytesIO(data.encode("utf-8"))
            elif isinstance(data, bytes):
                file_obj = io.BytesIO(data)
            else:
                file_obj = data

            self._client.upload_fileobj(file_obj, bucket, key)
            self._logger.info("storage_upload_success", bucket=bucket, key=key)
            return key
        except (ClientError, BotoCoreError, Exception) as e:
            self._handle_error("UPLOAD", e, bucket, key)
            return ""  # unreachable, for type checker

    def download(self, bucket: str, key: str) -> bytes:
        """S3에서 파일을 다운로드한다.

        Args:
            bucket: 대상 버킷 이름
            key: S3 객체 키 (경로)

        Returns:
            다운로드된 데이터 (bytes)

        Raises:
            StorageError: 다운로드 실패 시 (NoSuchKey 포함)
        """
        try:
            response = self._client.get_object(Bucket=bucket, Key=key)
            return response["Body"].read()
        except ClientError as e:
            error_code = e.response["Error"]["Code"]
            if error_code == "NoSuchKey":
                raise StorageError(
                    message=f"객체를 찾을 수 없습니다: {key}",
                    error_code="STORAGE_NOT_FOUND",
                    details={
                        "bucket": bucket,
                        "key": key,
                        "original_error": str(e),
                    },
                ) from e
            self._handle_error("DOWNLOAD", e, bucket, key)
            return b""  # unreachable
        except (BotoCoreError, Exception) as e:
            self._handle_error("DOWNLOAD", e, bucket, key)
            return b""  # unreachable

    def list_objects(self, bucket: str, prefix: str = "") -> list[str]:
        """S3 버킷의 객체 목록을 조회한다.

        Args:
            bucket: 대상 버킷 이름
            prefix: 경로 필터 (기본값: "" — 전체 조회)

        Returns:
            객체 키의 리스트

        Raises:
            StorageError: 조회 실패 시
        """
        try:
            response = self._client.list_objects_v2(Bucket=bucket, Prefix=prefix)
            return [obj["Key"] for obj in response.get("Contents", [])]
        except (ClientError, BotoCoreError, Exception) as e:
            self._handle_error("LIST", e, bucket)
            return []  # unreachable

    def delete(self, bucket: str, key: str) -> None:
        """S3 객체를 삭제한다.

        Args:
            bucket: 대상 버킷 이름
            key: S3 객체 키 (경로)

        Raises:
            StorageError: 삭제 실패 시

        Note:
            S3 API는 존재하지 않는 키 삭제 시에도 에러를 발생시키지 않는다.
        """
        try:
            self._client.delete_object(Bucket=bucket, Key=key)
        except (ClientError, BotoCoreError, Exception) as e:
            self._handle_error("DELETE", e, bucket, key)

    def exists(self, bucket: str, key: str) -> bool:
        """S3 객체의 존재 여부를 확인한다.

        Args:
            bucket: 대상 버킷 이름
            key: S3 객체 키 (경로)

        Returns:
            True이면 객체 존재, False이면 미존재.

        Raises:
            StorageError: S3 통신 실패 시 (권한 문제 등).
        """
        try:
            self._client.head_object(Bucket=bucket, Key=key)
            return True
        except ClientError as e:
            error_code = e.response["Error"]["Code"]
            if error_code in ("404", "NoSuchKey"):
                return False
            self._handle_error("EXISTS", e, bucket, key)
            return False  # unreachable
        except (BotoCoreError, Exception) as e:
            self._handle_error("EXISTS", e, bucket, key)
            return False  # unreachable

    def ensure_bucket(self, bucket_name: str) -> None:
        """버킷이 존재하는지 확인하고 없으면 생성한다 (멱등).

        Args:
            bucket_name: 확인/생성할 버킷 이름

        Raises:
            StorageError: 버킷 확인/생성 실패 시
        """
        try:
            self._client.head_bucket(Bucket=bucket_name)
            self._logger.debug("bucket_exists", bucket=bucket_name)
        except ClientError as e:
            error_code = e.response["Error"]["Code"]
            if error_code in ("404", "NoSuchBucket"):
                try:
                    self._client.create_bucket(Bucket=bucket_name)
                    self._logger.info("bucket_created", bucket=bucket_name)
                except (ClientError, BotoCoreError, Exception) as create_err:
                    self._handle_error("BUCKET", create_err, bucket_name)
            else:
                self._handle_error("BUCKET", e, bucket_name)
        except (BotoCoreError, Exception) as e:
            self._handle_error("BUCKET", e, bucket_name)

    def ensure_buckets(self, buckets: list[str] | None = None) -> None:
        """여러 버킷의 존재를 확인하고 없으면 생성한다.

        Args:
            buckets: 확인할 버킷 이름 목록. None이면 기본 버킷만 확인.

        Raises:
            StorageError: 버킷 확인/생성 실패 시
        """
        bucket_list = buckets if buckets is not None else [self._default_bucket]
        for bucket_name in bucket_list:
            self.ensure_bucket(bucket_name)
