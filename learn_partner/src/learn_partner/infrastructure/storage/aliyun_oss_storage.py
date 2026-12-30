"""
阿里云 OSS 文件存储适配器。

职责：
1. 实现 FileStorage Protocol。
2. 使用 OSS SDK V2 异步客户端。
3. 小文件使用 PutObject，大文件使用 Multipart Upload。
4. 下载时采用流式读取，避免将整个文件加载到内存。
5. 统一转换第三方 SDK 异常。
"""

import asyncio
import hashlib
from collections.abc import AsyncIterable
from datetime import timedelta
from pathlib import Path

import alibabacloud_oss_v2 as oss
from alibabacloud_oss_v2 import aio as oss_aio

from learn_partner.infrastructure.storage.file_storage import FileStorage, StoredObject, FileStorageError, FileStoragePermanentError


# OSS Multipart Upload 的分片大小。
# 5 MiB 是常用的分片大小，最后一个分片允许小于该大小。
MULTIPART_PART_SIZE = 5 * 1024 * 1024

# 小于该值时使用简单上传，超过时使用分片上传。
SIMPLE_UPLOAD_THRESHOLD = 5 * 1024 * 1024


class AliyunOSSFileStorage(FileStorage):
    """基于阿里云 OSS SDK V2 的文件存储实现。"""

    storage_provider = "aliyun_oss"

    def __init__(self, *, client: oss_aio.AsyncClient, bucket: str, storage_prefix:str|None, max_upload_size_bytes: int, download_url_expiry_seconds: int = 3600) -> None:
        self._client = client
        self._bucket = bucket
        self._max_upload_size_bytes = max_upload_size_bytes
        self._download_url_expiry_seconds = download_url_expiry_seconds
        self._storage_prefix=storage_prefix

    def _build_object_key(self, storage_key: str) -> str:
        """
        构造 OSS 实际对象 Key。

        业务层只传递业务对象键，例如：
            documents/123/version_1.pdf

        OSS 实际存储路径：
            knowldge/documents/123/version_1.pdf

        这样业务层不需要感知 OSS 的目录结构。
        """
        normalized_key = storage_key.strip("/")
        if not normalized_key:
            raise ValueError("storage_key 不能为空")
        if not self._storage_prefix:
            return normalized_key
        return f"{self._storage_prefix}/{normalized_key}"

    async def upload_stream(self, *, storage_key: str, content: AsyncIterable[bytes], content_length: int, content_type: str | None = None, checksum_sha256: str) -> StoredObject:
        """
        上传异步文件流。

        先检查声明的文件大小，再根据大小选择简单上传或分片上传。
        上传过程中重新计算 SHA-256，防止上传内容与预扫描内容不一致。
        """
        if content_length <= 0:
            raise ValueError("不允许上传空文件")
        if content_length > self._max_upload_size_bytes:
            raise ValueError("文件超过最大上传大小限制")
        if len(checksum_sha256) != 64:
            raise ValueError("SHA-256 格式不正确")

        # 业务层 Key 转换为 OSS 实际对象 Key
        object_key = self._build_object_key(storage_key)

        # 小文件和大文件采用不同上传策略。
        if content_length <= SIMPLE_UPLOAD_THRESHOLD:
            etag, actual_size, actual_checksum = await self._upload_simple(
                storage_key=object_key,
                content=content,
                content_length=content_length,
                content_type=content_type,
            )
        else:
            etag, actual_size, actual_checksum = await self._upload_multipart(
                storage_key=object_key,
                content=content,
                content_length=content_length,
                content_type=content_type,
            )

        # 二次读取的文件内容必须与预扫描结果一致。
        if actual_size != content_length:
            raise FileStorageError("上传文件大小与预检查结果不一致")

        if actual_checksum.lower() != checksum_sha256.lower():
            raise FileStorageError("上传文件 SHA-256 与预检查结果不一致")

        return StoredObject(
            storage_key=object_key,
            file_size_bytes=actual_size,
            checksum_sha256=actual_checksum,
            etag=etag,
        )

    async def _upload_simple(self, *, storage_key: str, content: AsyncIterable[bytes], content_length: int, content_type: str | None) -> tuple[str | None, int, str]:
        """简单上传：将小文件读取到内存后一次性上传。"""
        buffer = bytearray()
        digest = hashlib.sha256()
        async for chunk in content:
            if not chunk:
                continue
            buffer.extend(chunk)
            digest.update(chunk)
            # 防止调用方传入的流实际大小超过声明值。
            if len(buffer) > content_length:
                raise FileStorageError("实际上传内容超过声明大小")
        if len(buffer) != content_length:
            raise FileStorageError("实际上传内容大小不正确")
            # 业务层 Key 转换为 OSS 实际对象 Key

        object_key = self._build_object_key(storage_key)
        try:
            result = await self._client.put_object(
                oss.PutObjectRequest(
                    bucket=self._bucket,
                    key=object_key,
                    body=bytes(buffer),
                    content_type=content_type,
                    # 对象键已由业务层生成，不允许覆盖已有对象。
                    forbid_overwrite=True,
                )
            )
        except Exception as exc:
            raise self._convert_exception("OSS 简单上传失败", exc) from exc

        return result.etag, len(buffer), digest.hexdigest()

    async def _upload_multipart(self, *, storage_key: str, content: AsyncIterable[bytes], content_length: int, content_type: str | None) -> tuple[str | None, int, str]:
        """
        Multipart 分片上传。

        内存中最多保留一个分片的数据。
        分片按顺序上传，避免额外引入并发上传的内存和资源管理复杂度。
        """

        upload_id: str | None = None
        uploaded_parts = []
        digest = hashlib.sha256()
        actual_size = 0
        part_number = 1
        buffer = bytearray()

        object_key = self._build_object_key(storage_key)

        try:
            # 第一步：初始化 Multipart Upload。
            init_result = await self._client.initiate_multipart_upload(
                oss.InitiateMultipartUploadRequest(
                    bucket=self._bucket,
                    key=object_key,
                    content_type=content_type,
                    forbid_overwrite=True,
                )
            )
            upload_id = init_result.upload_id

            async def upload_part(part_data: bytes, number: int) -> None:
                """上传单个分片，并记录 OSS 返回的 ETag。"""
                result = await self._client.upload_part(
                    oss.UploadPartRequest(
                        bucket=self._bucket,
                        key=object_key,
                        upload_id=upload_id,
                        part_number=number,
                        body=part_data,
                    )
                )
                uploaded_parts.append(oss.UploadPart(part_number=number, etag=result.etag))

            # 第二步：读取文件流，达到分片大小后立即上传。
            async for chunk in content:
                if not chunk:
                    continue
                actual_size += len(chunk)
                if actual_size > content_length:
                    raise FileStorageError("实际上传内容超过声明大小")
                digest.update(chunk)
                buffer.extend(chunk)
                while len(buffer) >= MULTIPART_PART_SIZE:
                    part_data = bytes(buffer[:MULTIPART_PART_SIZE])
                    del buffer[:MULTIPART_PART_SIZE]
                    await upload_part(part_data, part_number)
                    part_number += 1
            # 上传最后一个不足标准分片大小的分片。
            if buffer:
                await upload_part(bytes(buffer), part_number)
            if actual_size != content_length:
                raise FileStorageError("实际上传内容大小不正确")
            # 第三步：合并所有分片，完成 Multipart Upload。
            complete_result = await self._client.complete_multipart_upload(
                oss.CompleteMultipartUploadRequest(
                    bucket=self._bucket,
                    key=object_key,
                    upload_id=upload_id,
                    complete_multipart_upload=oss.CompleteMultipartUpload(parts=uploaded_parts)
                )
            )
            return complete_result.etag, actual_size, digest.hexdigest()
        except Exception as exc:
            # 只要已经获得 Upload ID，失败时就尝试主动终止分片上传。
            # 如果 OSS 已经完成上传但客户端没有收到响应，
            # Abort 可能失败，后续由上传补偿流程按 storage_key 清理。
            if upload_id is not None:
                try:
                    await self._client.abort_multipart_upload(
                        oss.AbortMultipartUploadRequest(bucket=self._bucket, key=object_key, upload_id=upload_id)
                    )
                except Exception:
                    # 不覆盖最初的上传异常。
                    pass
            if isinstance(exc, FileStorageError):
                raise
            raise self._convert_exception("OSS 分片上传失败", exc) from exc

    async def download_to_path(self, *, storage_key: str, destination: Path) -> Path:
        """
        流式下载对象到本地文件。

        使用 get_object_as_stream，而不是 get_object。
        后者会将完整对象加载到内存，不适合大文件。
        """
        destination.parent.mkdir(parents=True, exist_ok=True)
        object_key = self._build_object_key(storage_key)
        try:
            result = await self._client.get_object_as_stream(
                oss.GetObjectRequest(bucket=self._bucket, key=object_key)
            )
            # SDK 返回的 Body 持有 HTTP 连接，必须关闭。
            async with result.body as body:
                with destination.open("wb") as file:
                    async for chunk in await body.iter_bytes():
                        # 本地磁盘写入使用线程执行，避免阻塞事件循环。
                        await asyncio.to_thread(file.write, chunk)
            return destination
        except Exception as exc:
            # 下载失败时删除不完整的本地文件。
            await asyncio.to_thread(self._remove_local_file, destination)
            raise self._convert_exception("OSS 文件下载失败", exc) from exc

    async def delete(self, *, storage_key: str) -> None:
        """
        删除 OSS 对象。
        删除不存在的对象也视为成功，使补偿任务可以安全重试。
        """
        object_key = self._build_object_key(storage_key)
        try:
            await self._client.delete_object(
                oss.DeleteObjectRequest(bucket=self._bucket, key=object_key)
            )
        except Exception as exc:
            # 这里需要由 SDK 错误码进一步判断对象是否不存在。
            # 对象不存在时，删除操作应视为幂等成功。
            if self._is_not_found(exc):
                return
            raise self._convert_exception("OSS 文件删除失败", exc) from exc

    async def create_download_url(self, *, storage_key: str, expires_in_seconds: int | None = None) -> str:
        """生成有时效限制的 OSS 预签名下载 URL。"""
        expiry = expires_in_seconds if expires_in_seconds is not None else self._download_url_expiry_seconds
        if expiry <= 0:
            raise ValueError("下载 URL 有效期必须大于 0")
        object_key = self._build_object_key(storage_key)
        try:
            result = await self._client.presign(
                oss.GetObjectRequest(bucket=self._bucket, key=object_key),
                expires=timedelta(seconds=expiry),
            )
            return result.url
        except Exception as exc:
            raise self._convert_exception("生成 OSS 下载地址失败", exc) from exc

    @staticmethod
    def _remove_local_file(path: Path) -> None:
        """删除下载失败产生的不完整文件。"""
        if path.exists():
            path.unlink()

    @staticmethod
    def _is_not_found(exc: Exception) -> bool:
        """识别 OSS 对象不存在错误。"""
        status_code = getattr(exc, "status_code", None)
        code = getattr(exc, "code", None)
        return status_code == 404 or code == "NoSuchKey"

    @staticmethod
    def _convert_exception(message: str, exc: Exception) -> FileStorageError:
        """
        转换 OSS SDK 异常。
        认证、权限和配置类错误通常无法通过重试解决。
        其他错误暂时统一作为可重试存储异常。
        后续可以根据 SDK 实际异常结构细化错误码映射。
        """
        status_code = getattr(exc, "status_code", None)
        code = getattr(exc, "code", None)
        permanent_codes = {
            "InvalidAccessKeyId",
            "SignatureDoesNotMatch",
            "AccessDenied",
            "NoSuchBucket",
            "InvalidBucketName",
            "InvalidArgument",
        }

        if status_code in {400, 401, 403} or code in permanent_codes:
            return FileStoragePermanentError(f"{message}：{code or status_code or type(exc).__name__}")

        return FileStorageError(f"{message}：{code or status_code or type(exc).__name__}")


def create_oss_client(
    *,
    region: str,
    endpoint: str | None = None,
    connect_timeout: float = 10,
    readwrite_timeout: float = 60,
    retry_max_attempts: int = 3,
) -> oss_aio.AsyncClient:
    """
    创建 OSS 异步客户端。
    凭证通过阿里云 SDK 环境变量凭证提供器读取，
    不在代码中硬编码 AccessKey。
    环境变量：
        ALIBABA_CLOUD_ACCESS_KEY_ID
        ALIBABA_CLOUD_ACCESS_KEY_SECRET
    """

    config = oss.config.load_default()

    config.region = region
    config.endpoint = endpoint
    config.connect_timeout = connect_timeout
    config.readwrite_timeout = readwrite_timeout
    config.retry_max_attempts = retry_max_attempts
    config.credentials_provider = oss.credentials.EnvironmentVariableCredentialsProvider()
    return oss_aio.AsyncClient(config)