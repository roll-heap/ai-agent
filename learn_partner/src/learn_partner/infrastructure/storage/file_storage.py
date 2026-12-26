from collections.abc import AsyncIterable
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol


@dataclass(frozen=True, slots=True)
class StoredObject:
    """对象存储上传结果。"""

    storage_key: str
    file_size_bytes: int
    checksum_sha256: str
    etag: str | None = None


class FileStorageError(RuntimeError):
    """文件存储操作异常。"""


class FileStoragePermanentError(FileStorageError):
    """不会因重试而恢复的存储错误，例如凭据或 Bucket 配置错误。"""


class FileTooLargeError(ValueError):
    """上传文件超过允许大小。"""


class FileStorage(Protocol):
    """文件存储统一接口；业务层不依赖具体对象存储 SDK。"""

    storage_provider: str

    async def upload_stream(
        self,
        *,
        storage_key: str,
        content: AsyncIterable[bytes],
        content_length: int,
        content_type: str | None = None,
        checksum_sha256: str,
    ) -> StoredObject:
        """从异步字节流上传文件，不要求调用方一次性读取完整文件。"""
        ...

    async def download_to_path(
        self,
        *,
        storage_key: str,
        destination: Path,
    ) -> Path:
        """将对象流式下载到本地文件。"""
        ...

    async def delete(self, *, storage_key: str) -> None:
        """删除对象；对象不存在时应视为删除成功。"""
        ...

    async def create_download_url(
        self,
        *,
        storage_key: str,
        expires_in_seconds: int | None = None,
    ) -> str:
        """生成临时下载地址。"""
        ...
