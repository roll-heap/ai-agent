from collections.abc import AsyncIterable
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol


@dataclass(frozen=True, slots=True)
class StoredObject:
    """
    文件上传成功后的结果。

    由具体存储实现返回，供业务层记录文件元数据。

    Attributes:
        storage_key: 对象在存储服务中的唯一键。
        file_size_bytes: 实际上传的文件大小。
        checksum_sha256: 文件 SHA-256，用于完整性校验。
        etag: 存储服务返回的对象 ETag，可为空。
    """

    storage_key: str
    file_size_bytes: int
    checksum_sha256: str
    etag: str | None = None


class FileStorageError(RuntimeError):
    """
    文件存储操作异常。

    用于统一封装底层存储 SDK 的异常，
    避免业务层直接依赖第三方 SDK 的异常类型。
    """


class FileStoragePermanentError(FileStorageError):
    """
    永久性文件存储异常。

    表示相同请求重试通常无法解决的问题，例如：
    - AccessKey 无效。
    - Bucket 不存在。
    - 权限不足。
    - 存储配置错误。

    上层处理流程应识别该异常，不进行普通的无限重试。
    """


class FileTooLargeError(ValueError):
    """
    文件超过系统允许的最大上传大小。

    这是业务输入校验异常，不属于底层存储服务故障。
    """

# 只要一个类实现了这里定义的方法，就可以作为 FileStorage 使用，不要求继承某个父类。
class FileStorage(Protocol):
    """
    文件存储统一接口。

    业务层通过该接口访问文件存储，不依赖具体 SDK。

    当前需要支持：
    1. 异步流式上传。
    2. 文件下载到本地路径。
    3. 删除对象。
    4. 生成临时下载地址。

    具体实现由基础设施层提供。
    """

    # 标识实际使用的存储提供方，例如 aliyun_oss。
    # DocumentVersion 需要保存该字段，以便后续定位文件。
    storage_provider: str

    async def upload_stream(self, *, storage_key: str, content: AsyncIterable[bytes], content_length: int, content_type: str | None = None, checksum_sha256: str,) -> StoredObject:
        """
        从异步字节流上传文件。
        使用异步迭代器而不是 bytes，
        避免业务层必须一次性将整个文件加载到内存。
        Args:
            storage_key: 目标对象键，由业务层提前生成。
            content: 文件异步字节流。   bytes 通常意味着调用方已经把整个文件读入内存。 使用 AsyncIterable[bytes] 后，可以按块读取、按块上传，控制内存占用。
            content_length: 文件实际大小。
            content_type: 文件 MIME 类型。
            checksum_sha256: 文件 SHA-256。
        Returns:
            StoredObject: 上传成功后的对象信息。
        Raises:
            FileTooLargeError: 文件超过大小限制。
            FileStorageError: 存储操作失败。
        """
        ...

    async def download_to_path(self, *, storage_key: str, destination: Path,) -> Path:
        """
        将存储对象下载到本地文件。
        Worker 处理文档时使用该方法下载原始文件，
        后续再交给 Docling 解析。
        Args:
            storage_key: 对象存储键。
            destination: 本地目标文件路径。
        Returns:
            Path: 下载完成后的本地文件路径。
        """
        ...

    async def delete(self, *, storage_key: str,) -> None:
        """
        删除存储对象。

        删除操作必须具有幂等性：
        如果对象已经不存在，也应该视为删除成功。

        主要用于上传失败后的 OSS 补偿清理。
        """
        ...

    # self 在 * 之前，可以按位置传（实例方法本来也是自动传的）。
    # storage_key 和 expires_in_seconds 在 * 之后，必须写成 storage_key=...、expires_in_seconds=...。
    async def create_download_url(self, *, storage_key: str, expires_in_seconds: int | None = None,) -> str:
        """
        生成临时下载地址。

        用于后续需要向客户端提供文件下载能力的场景。

        Args:
            storage_key: 对象存储键。
            expires_in_seconds: URL 有效期，具体默认值由实现层配置。

        Returns:
            str: 临时下载 URL。
        """
        ...