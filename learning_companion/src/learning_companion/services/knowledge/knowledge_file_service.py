import hashlib
from pathlib import Path
from uuid import UUID, uuid4

from sqlalchemy.ext.asyncio import AsyncSession

from learning_companion.infrastructure.storage.file_storage import (
    FileStorage,
    FileStorageCompensationError,
    FileStorageError,
)
from learning_companion.services.knowledge.knowledge_service import (
    KnowledgeDocumentVersion,
    KnowledgeService,
)


class KnowledgeFileService:
    """知识库原始文件服务。"""

    STORAGE_PROVIDER = "aliyun_oss"

    def __init__(self, *, session: AsyncSession, file_storage: FileStorage,):
        self.file_storage = file_storage
        self.knowledge_service = KnowledgeService(session=session)

    async def upload_document_version(self, *, document_id: UUID, user_id: str, content: bytes, original_filename: str, media_type: str | None, pipeline_version: str, content_origin: str = "original", source_uri: str | None = None,) -> KnowledgeDocumentVersion:
        """上传原始文件并创建文档版本。"""
        if not isinstance(content, bytes) or not content:
            raise ValueError("上传文件内容不能为空")
        if not original_filename or not original_filename.strip():
            raise ValueError("原始文件名不能为空")
        # 上传前校验文档归属及其状态。
        document = await self.knowledge_service.get_document(document_id=document_id, user_id=user_id,)
        if document is None:
            raise ValueError("知识文档不存在或不属于当前用户")
        # 使用 UUID 生成唯一对象键，不使用用户文件名作为对象键。
        storage_key = f"knowledge/{document_id}/{uuid4().hex}"
        storage_key = f"knowledge/{document_id}/{uuid4().hex}"

        file_size_bytes = len(content)
        checksum_sha256 = hashlib.sha256(content).hexdigest()

        # 上传前参数校验异常（例如文件过大）不会进入补偿逻辑。
        # FileStorageError 表示远端上传结果可能不确定，需要尝试清理。
        try:
            # 先上传 OSS。
            await self.file_storage.upload(storage_key=storage_key, content=content, content_type=media_type, checksum_sha256=checksum_sha256,)
            # 再创建 PostgreSQL 文档版本元数据。
            await self.file_storage.upload(
                storage_key=storage_key,
                content=content,
                content_type=media_type,
                checksum_sha256=checksum_sha256,
            )
        except FileStorageError:
            await self._compensate_delete(storage_key)
            raise

        # 只有 OSS 上传成功后，数据库写入失败才执行上传补偿。
        try:
            return await self.knowledge_service.create_document_version(
                document_id=document_id,
                user_id=user_id,
                content_origin=content_origin,
                pipeline_version=pipeline_version,
                original_filename=original_filename,
                media_type=media_type,
                file_size_bytes=file_size_bytes,
                checksum_sha256=checksum_sha256,
                storage_provider=self.STORAGE_PROVIDER,
                storage_key=storage_key,
                source_uri=source_uri,
            )
        except Exception:
            # 数据库写入失败或后续同步操作失败时，
            # 尝试删除已经上传的 OSS 对象。
            try:
                await self.file_storage.delete(storage_key=storage_key,)
            except FileStorageError as cleanup_error:
                raise FileStorageCompensationError(storage_key) from cleanup_error
            raise
            await self._compensate_delete(storage_key)
            raise

    async def _compensate_delete(self, storage_key: str) -> None:
        """清理可能已上传的对象；清理失败时抛出明确的补偿异常。"""
        try:
            await self.file_storage.delete(storage_key=storage_key)
        except FileStorageError as cleanup_error:
            raise FileStorageCompensationError(storage_key) from cleanup_error

    async def create_download_url(self, *, document_id: UUID, version_id: UUID, user_id: str,) -> str:
        """校验文档版本归属后生成临时下载地址。"""
        version = await self.knowledge_service.get_document_version(version_id=version_id, document_id=document_id, user_id=user_id)
        if version is None:
            raise ValueError("文档版本不存在或不属于当前用户")
        if version.storage_provider != self.STORAGE_PROVIDER:
            raise ValueError("该文档版本不属于当前 OSS 存储")
        if not version.storage_key:
            raise ValueError("该文档版本没有原始文件")
        return await self.file_storage.create_download_url(storage_key=version.storage_key)

    async def download_document_version(self, *, document_id: UUID, version_id: UUID, user_id: str, destination: Path,) -> Path:
        """校验文档版本归属后下载原始文件。"""
        version = await self.knowledge_service.get_document_version(version_id=version_id, document_id=document_id, user_id=user_id)
        if version is None:
            raise ValueError("文档版本不存在或不属于当前用户")
        if version.storage_provider != self.STORAGE_PROVIDER:
            raise ValueError("该文档版本不属于当前 OSS 存储")
        if not version.storage_key:
            raise ValueError("该文档版本没有原始文件")
        return await self.file_storage.download_to_path(storage_key=version.storage_key, destination=destination)

        return await self.file_storage.download_to_path(
            storage_key=version.storage_key,
            destination=destination,
        )
