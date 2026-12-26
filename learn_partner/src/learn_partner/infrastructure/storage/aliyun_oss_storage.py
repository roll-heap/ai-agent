import asyncio
from collections.abc import AsyncIterable
from datetime import timedelta
from pathlib import Path
from typing import NoReturn

import alibabacloud_oss_v2 as oss
import alibabacloud_oss_v2.aio as oss_aio
from loguru import logger

from learn_partner.infrastructure.config import OSSSettings
from learn_partner.infrastructure.storage.file_storage import (
    FileStorageError,
    FileStoragePermanentError,
    FileTooLargeError,
    StoredObject,
)


class AliyunOSSFileStorage:
    """基于阿里云 OSS Python SDK V2 异步客户端的文件存储实现。"""

    STORAGE_PROVIDER = "aliyun_oss"
    storage_provider = STORAGE_PROVIDER
    PART_SIZE_BYTES = 5 * 1024 * 1024

    def __init__(self, *, client: oss_aio.AsyncClient, settings: OSSSettings):
        self.client = client
        self.settings = settings
        self.bucket = settings.bucket

    async def upload_stream(
        self,
        *,
        storage_key: str,
        content: AsyncIterable[bytes],
        content_length: int,
        content_type: str | None = None,
        checksum_sha256: str,
    ) -> StoredObject:
        """小文件简单上传，大文件串行分片上传，单次最多缓存一个分片。"""
        if content_length <= 0:
            raise ValueError("上传文件不能为空")
        if content_length > self.settings.max_upload_size_bytes:
            raise FileTooLargeError(
                f"文件大小超过限制，最大允许 {self.settings.max_upload_size_bytes} 字节"
            )

        metadata = {"sha256": checksum_sha256}
        normalized_content_type = content_type or "application/octet-stream"
        try:
            if content_length <= self.PART_SIZE_BYTES:
                data = await self._collect_stream(content, content_length)
                result = await self.client.put_object(
                    oss.PutObjectRequest(
                        bucket=self.bucket,
                        key=storage_key,
                        body=data,
                        content_length=content_length,
                        content_type=normalized_content_type,
                        metadata=metadata,
                        forbid_overwrite=True,
                    )
                )
                return StoredObject(
                    storage_key=storage_key,
                    file_size_bytes=content_length,
                    checksum_sha256=checksum_sha256,
                    etag=result.etag,
                )

            return await self._multipart_upload(
                storage_key=storage_key,
                content=content,
                content_length=content_length,
                content_type=normalized_content_type,
                metadata=metadata,
                checksum_sha256=checksum_sha256,
            )
        except (FileTooLargeError, ValueError):
            raise
        except Exception as exc:
            self._raise_storage_error("OSS 文件上传失败", exc)

    async def _collect_stream(
        self,
        content: AsyncIterable[bytes],
        expected_size: int,
    ) -> bytes:
        """仅用于不超过单分片阈值的小文件，内存上限为 5 MiB。"""
        data = bytearray()
        async for chunk in content:
            if not chunk:
                continue
            data.extend(chunk)
            if len(data) > expected_size:
                raise ValueError("上传流实际大小超过预扫描文件大小")
        if len(data) != expected_size:
            raise ValueError("上传流实际大小与预扫描文件大小不一致")
        return bytes(data)

    async def _multipart_upload(
        self,
        *,
        storage_key: str,
        content: AsyncIterable[bytes],
        content_length: int,
        content_type: str,
        metadata: dict[str, str],
        checksum_sha256: str,
    ) -> StoredObject:
        """使用 OSS 异步 Multipart API 顺序上传分片，避免并发缓存多个大分片。"""
        initiated = await self.client.initiate_multipart_upload(
            oss.InitiateMultipartUploadRequest(
                bucket=self.bucket,
                key=storage_key,
                content_type=content_type,
                metadata=metadata,
                forbid_overwrite=True,
            )
        )
        upload_id = initiated.upload_id
        if not upload_id:
            raise FileStorageError("OSS 未返回 Multipart Upload ID")

        uploaded_parts: list[oss.UploadPart] = []
        buffer = bytearray()
        received_size = 0
        part_number = 1
        completed = False
        try:
            async for chunk in content:
                if not chunk:
                    continue
                received_size += len(chunk)
                if received_size > content_length:
                    raise ValueError("上传流实际大小超过预扫描文件大小")
                buffer.extend(chunk)

                while len(buffer) >= self.PART_SIZE_BYTES:
                    part_data = bytes(buffer[: self.PART_SIZE_BYTES])
                    del buffer[: self.PART_SIZE_BYTES]
                    uploaded_parts.append(
                        await self._upload_part(storage_key, upload_id, part_number, part_data)
                    )
                    part_number += 1

            if received_size != content_length:
                raise ValueError("上传流实际大小与预扫描文件大小不一致")
            if buffer:
                uploaded_parts.append(
                    await self._upload_part(storage_key, upload_id, part_number, bytes(buffer))
                )

            result = await self.client.complete_multipart_upload(
                oss.CompleteMultipartUploadRequest(
                    bucket=self.bucket,
                    key=storage_key,
                    upload_id=upload_id,
                    complete_multipart_upload=oss.CompleteMultipartUpload(
                        parts=uploaded_parts
                    ),
                    forbid_overwrite=True,
                )
            )
            completed = True
            return StoredObject(
                storage_key=storage_key,
                file_size_bytes=content_length,
                checksum_sha256=checksum_sha256,
                etag=result.etag,
            )
        except BaseException:
            # 取消或上传失败时主动终止未完成的分片任务；完整对象由 UploadIntent 补偿清理。
            if not completed:
                try:
                    await self.client.abort_multipart_upload(
                        oss.AbortMultipartUploadRequest(
                            bucket=self.bucket,
                            key=storage_key,
                            upload_id=upload_id,
                        )
                    )
                except Exception:
                    logger.exception(
                        "abort OSS multipart upload failed",
                        storage_key=storage_key,
                    )
            raise

    async def _upload_part(
        self,
        storage_key: str,
        upload_id: str,
        part_number: int,
        data: bytes,
    ) -> oss.UploadPart:
        result = await self.client.upload_part(
            oss.UploadPartRequest(
                bucket=self.bucket,
                key=storage_key,
                upload_id=upload_id,
                part_number=part_number,
                body=data,
            )
        )
        if not result.etag:
            raise FileStorageError(f"OSS 分片 {part_number} 上传后未返回 ETag")
        return oss.UploadPart(part_number=part_number, etag=result.etag)

    async def download_to_path(self, *, storage_key: str, destination: Path) -> Path:
        """流式下载对象，避免将整个文件加载到应用内存。"""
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
            try:
                if destination.exists():
                    await asyncio.to_thread(destination.unlink)
            except OSError:
                logger.exception("remove incomplete OSS download failed", storage_key=storage_key)
            self._raise_storage_error("OSS 文件下载失败", exc)

    async def delete(self, *, storage_key: str) -> None:
        """删除对象；OSS 对不存在对象的删除请求按幂等成功处理。"""
        try:
            await self.client.delete_object(
                oss.DeleteObjectRequest(bucket=self.bucket, key=storage_key)
            )
        except Exception as exc:
            self._raise_storage_error("OSS 文件删除失败", exc)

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
            self._raise_storage_error("OSS 下载地址生成失败", exc)

    @staticmethod
    def _raise_storage_error(message: str, exc: Exception) -> NoReturn:
        """将 SDK 的确定性配置/权限错误与可重试错误区分开。"""
        unwrapped = exc
        unwrap = getattr(exc, "unwrap", None)
        if callable(unwrap):
            try:
                unwrapped = unwrap()
            except Exception:
                unwrapped = exc

        status_code = getattr(unwrapped, "status_code", None)
        error_code = getattr(unwrapped, "code", None)
        if status_code in {400, 401, 403} or error_code in {
            "AccessDenied",
            "InvalidAccessKeyId",
            "SignatureDoesNotMatch",
            "NoSuchBucket",
        }:
            raise FileStoragePermanentError(message) from exc
        raise FileStorageError(message) from exc


def create_oss_client(settings: OSSSettings) -> oss_aio.AsyncClient:
    """创建 OSS 异步客户端。"""
    if not settings.enabled:
        raise RuntimeError("OSS 文件存储尚未启用")
    if not settings.access_key_id or not settings.access_key_secret:
        raise RuntimeError("OSS AccessKey ID 或 AccessKey Secret 未配置")

    credentials_provider = oss.credentials.StaticCredentialsProvider(
        access_key_id=settings.access_key_id.get_secret_value(),
        access_key_secret=settings.access_key_secret.get_secret_value(),
    )
    config = oss.config.load_default()
    config.credentials_provider = credentials_provider
    config.region = settings.region
    if settings.endpoint:
        config.endpoint = settings.endpoint
    config.connect_timeout = settings.connect_timeout_seconds
    config.readwrite_timeout = settings.readwrite_timeout_seconds
    config.retry_max_attempts = settings.retry_max_attempts
    return oss_aio.AsyncClient(config)
