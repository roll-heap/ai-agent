import asyncio
import hashlib
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

from learning_companion.infrastructure.persistence.database.model.knowledge_base import KnowledgeChunk
from learning_companion.infrastructure.persistence.repository import KnowledgeChunkRepository
from learning_companion.infrastructure.persistence.repository import KnowledgeDocumentVersionRepository
from learning_companion.infrastructure.document_processing.docling_parser import DoclingDocumentParser
from learning_companion.infrastructure.document_processing.semantic_chunker import SemanticDocumentChunker
from learning_companion.services.knowledge.knowledge_file_service import KnowledgeFileService
from learning_companion.services.knowledge.knowledge_service import KnowledgeService, DocumentStatusEnums


class KnowledgeProcessingService:
    """
    知识文档处理服务。

    负责解析、切分和 Chunk 持久化。

    当前阶段不负责：
    1. Qdrant 向量索引。
    2. Outbox 事件消费。
    3. 文档版本激活。
    """

    def __init__(
        self,
        knowledge_service: KnowledgeService,
        knowledge_file_service: KnowledgeFileService,
        version_repository: KnowledgeDocumentVersionRepository,
        chunk_repository: KnowledgeChunkRepository,
        parser: DoclingDocumentParser,
        chunker: SemanticDocumentChunker,
    ) -> None:
        self.knowledge_service = knowledge_service
        self.knowledge_file_service = knowledge_file_service
        self.version_repository = version_repository
        self.chunk_repository = chunk_repository
        self.parser = parser
        self.chunker = chunker

    async def process_document_version(self, document_id, version_id, user_id: str):
        """
        处理一个文档版本。
        处理流程：
        1. 校验文档和版本归属。
        2. 原子认领处理任务。
        3. 下载 OSS 原始文件。
        4. Docling 解析。
        5. SemanticSplitter 语义切分。
        6. 保存解析结构和 Chunk。
        7. 将状态更新为 indexing。

        注意：
        当前没有 Qdrant，因此不能进入 ready。
        """
        # 首先校验用户是否有权访问该文档版本。
        version = await self.knowledge_service.get_document_version(document_id=document_id, version_id=version_id, user_id=user_id)
        if version is None:
            raise ValueError("该文档不存在或无权访问")
        # 原子认领任务。
        # 避免多个请求重复处理同一个版本。
        version = await self.version_repository.claim_for_processing(version_id=version_id, document_id=document_id, user_id=user_id)
        if version is None:
            raise ValueError("文档版本当前不可处理或已被其他任务认领")
        try:
            # 使用临时目录存储从 OSS 下载的原始文件。
            # 解析完成后自动清理临时文件。
            with TemporaryDirectory() as temp_dir:
                file_path = Path(temp_dir) / self._build_filename(version.original_filename)
                # KnowledgeFileService 已负责文档归属、版本状态及 OSS 下载校验。
                await self.knowledge_file_service.download_document_version(document_id=document_id, version_id=version_id, user_id=user_id, destination=file_path)
                # 下载完成后，进入解析阶段。
                await self.version_repository.update_processing_status(version_id=version_id, document_id=document_id, user_id=user_id, processing_status=DocumentStatusEnums.PARSING.value)
                # Docling 是同步接口，放入线程池执行，避免阻塞 FastAPI 事件循环。
                parsed_document = await asyncio.to_thread(self.parser.parse, file_path)
                # 保存解析结构，方便后续排查和重新切分。
                await self.version_repository.update_processing_result(version, processing_status=DocumentStatusEnums.CHUNKING.value, parsed_structure=parsed_document.to_dict(), processing_error=None, processed_at=None)
                # 语义切分阶段。 SemanticSplitterNodeParser 使用同步 Embedding，因此同样在线程池执行。
                chunks = await asyncio.to_thread(self.chunker.chunk, parsed_document,)

                # 删除当前版本已有 Chunk。
                # 这样重试处理时不会产生重复记录。
                await self.chunk_repository.delete_by_document_version(version_id, user_id)
                # 将 ChunkDraft 转换为 ORM 对象。
                chunk_models = [self._build_chunk_model(version_id=version_id, chunk=chunk,) for chunk in chunks]

                # 批量写入数据库。
                if chunk_models:
                    await self.chunk_repository.create_many(chunk_models)
                # 当前没有实现 Qdrant 向量索引。
                # 所以这里只能进入 indexing，不能设置 ready。
                await self.version_repository.update_processing_status(
                    version_id=version_id,
                    document_id=document_id,
                    user_id=user_id,
                    processing_status=DocumentStatusEnums.INDEXING.value
                )
                # 返回更新后的版本信息。
                return version
        except Exception as exc:
            # 解析、下载或切分阶段发生异常时，记录失败状态，方便后续重试。
            # 数据库写入异常如果导致事务失败，最终仍由请求级事务管理器回滚。
            await self.version_repository.update_processing_status(
                version_id=version_id,
                document_id=document_id,
                user_id=user_id,
                processing_status=DocumentStatusEnums.FAILED.value,
                processing_error=str(exc),
            )
            # 不吞掉异常，由 API 层处理错误响应。
            raise

    @staticmethod
    def _build_filename(file_name: str | None) -> str:
        """
        构造临时文件名。
        不直接使用用户上传的文件名作为临时路径，
        避免路径穿越问题。
        """
        suffix = Path(file_name or "").suffix.lower()
        return f"{uuid4().hex}{suffix}"

    @staticmethod
    def _build_chunk_model(version_id, chunk) -> KnowledgeChunk:
        """
        将切分结果转换为数据库 ORM 对象。
        content_hash 使用 SHA-256，用于识别内容是否发生变化。
        token_count 暂时不计算：因为当前没有确认与 qwen3-embedding:4b 完全一致的 Tokenizer。
        """

        content_hash = hashlib.sha256(chunk.content.encode("utf-8")).hexdigest()

        return KnowledgeChunk(
            id=uuid4(),
            document_version_id=version_id,
            chunk_index=chunk.chunk_index,
            content=chunk.content,
            content_hash=content_hash,
            token_count=None,
            chunk_type=chunk.chunk_type,
            heading_path=chunk.heading_path,
            source_locator=chunk.source_locator,
            chunk_metadata=chunk.chunk_metadata,
        )