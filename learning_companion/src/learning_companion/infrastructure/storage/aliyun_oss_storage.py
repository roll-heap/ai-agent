import asyncio
from datetime import timedelta
from pathlib import Path

import alibabacloud_oss_v2 as oss
import alibabacloud_oss_v2.aio as oss_aio

from learning_companion.infrastructure.config import OSSSettings
from learning_companion.infrastructure.storage.file_storage import (
    FileStorageError,
    FileTooLargeError,
    StoredObject,
)


class AliyunOSSFileStorage:
    """阿里云 OSS 文件存储实现。"""

    STORAGE_PROVIDER = "aliyun_oss"

    def __init__(self, *, client: oss_aio.AsyncClient, settings: OSSSettings):
        self.client = client
        self.settings = settings
        self.bucket = settings.bucket

    async def upload(
        self,
        *,
        storage_key: str,
        content: bytes,
        content_type: str | None = None,
        checksum_sha256: str | None = None,
    ) -> StoredObject:
        """上传对象。"""
        if not content:
            raise ValueError("上传文件不能为空")

        file_size = len(content)
        if file_size > self.settings.max_upload_size_bytes:
            raise FileTooLargeError(
                f"文件大小超过限制，最大允许 "
                f"{self.settings.max_upload_size_bytes} 字节"
            )

        metadata = {}
        if checksum_sha256:
            metadata["sha256"] = checksum_sha256

        try:
            result = await self.client.put_object(
                oss.PutObjectRequest(
                    bucket=self.bucket,
                    key=storage_key,
                    body=content,
                    content_length=file_size,
                    content_type=content_type or "application/octet-stream",
                    metadata=metadata or None,
                    # 对唯一对象键禁止覆盖，防止误覆盖已有文件。
                    forbid_overwrite=True,
                )
            )
            return StoredObject(
                storage_key=storage_key,
                file_size_bytes=file_size,
                etag=result.etag,
            )
        except Exception as exc:
            raise FileStorageError("OSS 文件上传失败") from exc

    async def download_to_path(
        self,
        *,
        storage_key: str,
        destination: Path,
    ) -> Path:
        """流式下载对象，避免将整个文件加载到内存。"""
        destination.parent.mkdir(parents=True, exist_ok=True)
        try:
            result = await self.client.get_object_as_stream(
                oss.GetObjectRequest(bucket=self.bucket, key=storage_key)
            )
            with destination.open("wb") as output:
                async with result.body as body:
                    async for chunk in await body.iter_bytes(block_size=64 * 1024):
                        await asyncio.to_thread(output.write, chunk)
            return destination
        except Exception as exc:
            # 下载失败时清理不完整文件。
            try:
                if destination.exists():
                    await asyncio.to_thread(destination.unlink)
            except OSError:
                pass
            raise FileStorageError("OSS 文件下载失败") from exc

    async def delete(self, *, storage_key: str) -> None:
        """删除对象。"""
        try:
            await self.client.delete_object(
                oss.DeleteObjectRequest(bucket=self.bucket, key=storage_key)
            )
        except Exception as exc:
            raise FileStorageError("OSS 文件删除失败") from exc

    async def create_download_url(
        self,
        *,
        storage_key: str,
        expires_in_seconds: int | None = None,
    ) -> str:
        """生成临时下载 URL。"""
        expires = (
            self.settings.presigned_url_expires_seconds
            if expires_in_seconds is None
            else expires_in_seconds
        )
        if expires <= 0 or expires > 7 * 24 * 60 * 60:
            raise ValueError("预签名 URL 有效期必须在 1 秒到 7 天之间")

        try:
            result = await self.client.presign(
                oss.GetObjectRequest(bucket=self.bucket, key=storage_key),
                expires=timedelta(seconds=expires),
            )
            return result.url
        except Exception as exc:
            raise FileStorageError("OSS 下载地址生成失败") from exc


def create_oss_client(settings: OSSSettings) -> oss_aio.AsyncClient:
    """创建 OSS 异步客户端。"""
    if not settings.enabled:
        raise RuntimeError("OSS 文件存储尚未启用")

    credentials_provider = oss.credentials.EnvironmentVariableCredentialsProvider()

    config = oss.config.load_default()
    config.credentials_provider = credentials_provider
    config.region = settings.region

    if settings.endpoint:
        config.endpoint = settings.endpoint

    config.connect_timeout = settings.connect_timeout_seconds
    config.readwrite_timeout = settings.readwrite_timeout_seconds
    config.retry_max_attempts = settings.retry_max_attempts

    return oss_aio.AsyncClient(config)
