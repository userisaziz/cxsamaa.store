"""Cloudflare R2 storage backend using boto3 (S3-compatible API).

R2 provides S3-compatible object storage with no egress fees.
This backend uses boto3 with a custom endpoint URL pointing to R2.
"""
import logging
from io import BytesIO

import boto3
from botocore.config import Config as BotoConfig
from botocore.exceptions import ClientError

from src.config import settings
from src.storage.base import StorageBackend

logger = logging.getLogger(__name__)


class R2Storage(StorageBackend):
    """Cloudflare R2 storage backend."""

    def __init__(self):
        self.bucket = settings.r2_bucket
        self.public_url = settings.r2_public_url.rstrip("/") if settings.r2_public_url else None

        # R2 uses S3-compatible API with a custom endpoint
        endpoint_url = (
            f"https://{settings.r2_account_id}.r2.cloudflarestorage.com"
        )

        self.client = boto3.client(
            "s3",
            endpoint_url=endpoint_url,
            aws_access_key_id=settings.r2_access_key_id,
            aws_secret_access_key=settings.r2_secret_access_key,
            region_name="auto",  # R2 uses "auto" as region
            config=BotoConfig(
                signature_version="s3v4",
                retries={"max_attempts": 5, "mode": "adaptive"},
                connect_timeout=60,       # 60s connection timeout
                read_timeout=600,         # 10 minutes for large file uploads
            ),
        )

    # --- Async methods (used by FastAPI) ---

    async def upload(self, file_data: bytes, destination: str) -> str:
        return self.upload_sync(file_data, destination)

    async def download(self, source: str) -> bytes:
        return self.download_sync(source)

    async def delete(self, path: str) -> None:
        self.delete_sync(path)

    async def get_signed_url(self, path: str, expires_in: int = 900) -> str:
        """Generate a pre-signed URL for temporary access."""
        if self.public_url:
            # If bucket has public access, return direct URL
            return f"{self.public_url}/{path}"

        # Generate pre-signed URL for private buckets
        try:
            url = self.client.generate_presigned_url(
                "get_object",
                Params={"Bucket": self.bucket, "Key": path},
                ExpiresIn=expires_in,
            )
            return url
        except ClientError as e:
            logger.error("Failed to generate signed URL for %s: %s", path, e)
            raise

    async def generate_presigned_upload_url(self, key: str, content_type: str, expires_in: int = 3600) -> str:
        """Generate pre-signed PUT URL for direct browser-to-R2 upload."""
        try:
            # Don't include ContentType in signature - let browser set it
            # This avoids CORS preflight issues
            url = self.client.generate_presigned_url(
                "put_object",
                Params={
                    "Bucket": self.bucket,
                    "Key": key,
                },
                ExpiresIn=expires_in,
            )
            logger.info("Generated presigned upload URL for %s (valid %ds)", key, expires_in)
            return url
        except ClientError as e:
            logger.error("Failed to generate presigned upload URL for %s: %s", key, e)
            raise

    # --- Sync methods (used by Celery workers) ---

    def upload_sync(self, file_data: bytes, destination: str) -> str:
        """Upload file to R2 and return the storage key."""
        try:
            # Guess content type from extension
            content_type = self._guess_content_type(destination)

            self.client.put_object(
                Bucket=self.bucket,
                Key=destination,
                Body=file_data,
                ContentType=content_type,
            )

            logger.info("Uploaded %d bytes to R2: %s", len(file_data), destination)

            # Return the storage key (not a URL)
            return destination

        except ClientError as e:
            logger.error("Failed to upload to R2 %s: %s", destination, e)
            raise

    def download_sync(self, source: str) -> bytes:
        """Download file from R2 and return bytes."""
        try:
            response = self.client.get_object(Bucket=self.bucket, Key=source)
            data = response["Body"].read()
            logger.debug("Downloaded %d bytes from R2: %s", len(data), source)
            return data

        except ClientError as e:
            logger.error("Failed to download from R2 %s: %s", source, e)
            raise

    def download_file_sync(self, source: str, dest_path: str) -> None:
        """Stream download from R2 directly to disk (O(1) memory).

        Uses boto3's native download_file which handles multipart streaming
        directly to the filesystem without loading the file into Python RAM.
        """
        try:
            self.client.download_file(self.bucket, source, dest_path)
            logger.debug("Streamed %s from R2 to %s", source, dest_path)
        except ClientError as e:
            logger.error("Failed to stream download from R2 %s: %s", source, e)
            raise

    def delete_sync(self, path: str) -> None:
        """Delete file from R2."""
        try:
            self.client.delete_object(Bucket=self.bucket, Key=path)
            logger.info("Deleted from R2: %s", path)

        except ClientError as e:
            logger.warning("Failed to delete from R2 %s: %s", path, e)
            # Don't raise — delete is idempotent, log and continue

    def get_signed_url_sync(self, path: str, expires_in: int = 900) -> str:
        """Sync variant of get_signed_url for Celery workers."""
        if self.public_url:
            return f"{self.public_url}/{path}"

        try:
            url = self.client.generate_presigned_url(
                "get_object",
                Params={"Bucket": self.bucket, "Key": path},
                ExpiresIn=expires_in,
            )
            return url
        except ClientError as e:
            logger.error("Failed to generate signed URL for %s: %s", path, e)
            raise

    def generate_presigned_upload_url_sync(self, key: str, content_type: str, expires_in: int = 3600) -> str:
        """Sync variant for generating presigned upload URLs."""
        try:
            # Don't include ContentType in signature - let browser set it
            url = self.client.generate_presigned_url(
                "put_object",
                Params={
                    "Bucket": self.bucket,
                    "Key": key,
                },
                ExpiresIn=expires_in,
            )
            logger.info("Generated presigned upload URL for %s (valid %ds)", key, expires_in)
            return url
        except ClientError as e:
            logger.error("Failed to generate presigned upload URL for %s: %s", key, e)
            raise

    # --- Helpers ---

    def list_objects_sync(self, prefix: str) -> list[dict]:
        """List every object under ``prefix``, following pagination."""
        items: list[dict] = []
        paginator = self.client.get_paginator("list_objects_v2")
        for page in paginator.paginate(Bucket=self.bucket, Prefix=prefix):
            for obj in page.get("Contents", []):
                items.append(
                    {
                        "key": obj["Key"],
                        "etag": obj.get("ETag", "").strip('"'),
                        "size": obj.get("Size", 0),
                        "last_modified": obj["LastModified"].isoformat(),
                    }
                )
        return items

    def _guess_content_type(self, key: str) -> str:
        """Guess content type from file extension."""
        ext = key.rsplit(".", 1)[-1].lower() if "." in key else ""
        content_types = {
            "wav": "audio/wav",
            "mp3": "audio/mpeg",
            "m4a": "audio/mp4",
            "ogg": "audio/ogg",
            "flac": "audio/flac",
            "json": "application/json",
            "txt": "text/plain",
        }
        return content_types.get(ext, "application/octet-stream")
