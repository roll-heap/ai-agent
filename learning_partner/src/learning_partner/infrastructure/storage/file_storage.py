from dataclasses import dataclass
from pathlib import Path
from typing import Protocol


@dataclass(frozen=True, slots=True)
class StoredObject:
    """对象存储上传结果"""

    storage_key: str
    file_size_bytes: int
    etag: str | None = None


class FileStorageError(RuntimeError):
    """文件存储操作异常。"""


class FileTooLargeError(ValueError):
    """上传文件超过允许大小。"""


class FileStorageCompensationError(RuntimeError):
    """上传结果不确定或后续数据库操作失败，且对象清理也失败。"""

    def __init__(self, storage_key: str):
        self.storage_key = storage_key
        super().__init__(f"文件存储补偿删除失败，storage_key={storage_key}")


class FileStorage(Protocol):
    """文件存储统一接口。"""

    async def upload(
        self,
        *,
        storage_key: str,
        content: bytes,
        content_type: str | None = None,
        checksum_sha256: str | None = None,
    ) -> StoredObject:
        """上传文件。"""
        ...

    async def download_to_path(
        self,
        *,
        storage_key: str,
        destination: Path,
    ) -> Path:
        """将对象流式下载到本地文件。"""
        ...

    async def delete(
        self,
        *,
        storage_key: str,
    ) -> None:
        """删除对象。"""
        ...

    async def create_download_url(
        self,
        *,
        storage_key: str,
        expires_in_seconds: int | None = None,
    ) -> str:
        """生成临时下载地址。"""
        ...
