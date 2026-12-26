"""文件存储抽象与实现。"""

from learn_partner.infrastructure.storage.file_storage import (
    FileStorage,
    FileStorageError,
    FileStoragePermanentError,
    FileTooLargeError,
    StoredObject,
)
from learn_partner.infrastructure.storage.aliyun_oss_storage import (
    AliyunOSSFileStorage,
    create_oss_client,
)

__all__ = [
    "FileStorage",
    "FileStorageError",
    "FileStoragePermanentError",
    "FileTooLargeError",
    "StoredObject",
    "AliyunOSSFileStorage",
    "create_oss_client",
]
