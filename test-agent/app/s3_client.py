"""S3 클라이언트 -- MinIO 접근용 boto3 래퍼."""

from __future__ import annotations

from typing import TYPE_CHECKING

import boto3

from app.config import settings

if TYPE_CHECKING:
    from mypy_boto3_s3 import S3Client as S3ClientType


# 텍스트로 읽을 수 있는 확장자 목록
TEXT_EXTENSIONS = {".txt", ".md", ".json", ".csv", ".yaml", ".yml", ".xml", ".html"}


class S3Client:
    """boto3 S3 클라이언트로 MinIO에서 문서를 다운로드한다."""

    def __init__(self) -> None:
        self._client: S3ClientType = boto3.client(
            "s3",
            endpoint_url=settings.s3_endpoint_url,
            aws_access_key_id=settings.s3_access_key,
            aws_secret_access_key=settings.s3_secret_key,
        )
        self._bucket = settings.s3_bucket

    def download_text(self, key: str) -> str:
        """단일 객체를 텍스트로 내려받는다. 기동 시 페르소나를 읽는 용도다."""
        response = self._client.get_object(Bucket=self._bucket, Key=key)
        return response["Body"].read().decode("utf-8")

    def download_documents(self, prefix: str) -> list[str]:
        """주어진 S3 prefix 하위의 모든 텍스트 파일 내용을 반환한다.

        Args:
            prefix: S3 경로 prefix (예: "datasets/{id}/seed_documents/")

        Returns:
            텍스트 파일 내용의 리스트.
        """
        documents: list[str] = []

        paginator = self._client.get_paginator("list_objects_v2")
        for page in paginator.paginate(Bucket=self._bucket, Prefix=prefix):
            for obj in page.get("Contents", []):
                key: str = obj["Key"]
                # 디렉토리 마커 스킵
                if key.endswith("/"):
                    continue
                # 텍스트 확장자 필터
                ext = "." + key.rsplit(".", 1)[-1].lower() if "." in key else ""
                if ext not in TEXT_EXTENSIONS:
                    continue

                response = self._client.get_object(Bucket=self._bucket, Key=key)
                body = response["Body"].read()
                try:
                    text = body.decode("utf-8")
                except UnicodeDecodeError:
                    continue
                if text.strip():
                    documents.append(text)

        return documents
