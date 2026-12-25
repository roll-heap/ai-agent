-- 知识库核心数据表
-- 依赖：learn_partner/sql/001_create_conversations.sql（提供 update_updated_at()）
-- 关联字段均使用普通 ID，不声明数据库外键；归属与版本关系由 Service 显式校验。
-- PostgreSQL 保存知识业务数据、Chunk 正文及元数据；阿里云 OSS 保存原始上传文件。
-- 本轮文档版本 ready 表示解析、切分和 Chunk 持久化完成，不代表已建立向量索引。

CREATE TABLE lc_knowledge_assets (
    id UUID NOT NULL,
    user_id VARCHAR(128) NOT NULL,
    title VARCHAR(200) NOT NULL,
    asset_type VARCHAR(32) NOT NULL,
    description TEXT,
    status VARCHAR(20) NOT NULL DEFAULT 'active',
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT pk_lc_knowledge_assets PRIMARY KEY (id),
    CONSTRAINT ck_lc_knowledge_assets_asset_type CHECK (asset_type IN ('book', 'course', 'project', 'topic')),
    CONSTRAINT ck_lc_knowledge_assets_status CHECK (status IN ('active', 'archived', 'deleting')),
    CONSTRAINT ck_lc_knowledge_assets_title_nonblank CHECK (btrim(title) <> '')
);
CREATE INDEX ix_lc_knowledge_assets_user_status_updated
    ON lc_knowledge_assets (user_id, status, updated_at DESC);
COMMENT ON TABLE lc_knowledge_assets IS '知识资产表，按用户组织书籍、课程、项目和主题等知识集合';
COMMENT ON COLUMN lc_knowledge_assets.id IS '知识资产唯一标识';
COMMENT ON COLUMN lc_knowledge_assets.user_id IS '资产所属用户标识，与项目统一用户标识类型一致';
COMMENT ON COLUMN lc_knowledge_assets.title IS '知识资产标题';
COMMENT ON COLUMN lc_knowledge_assets.asset_type IS '资产类型：book、course、project 或 topic';
COMMENT ON COLUMN lc_knowledge_assets.description IS '资产说明，可为空';
COMMENT ON COLUMN lc_knowledge_assets.status IS '资产生命周期状态：active、archived 或 deleting';
COMMENT ON COLUMN lc_knowledge_assets.created_at IS '资产创建时间';
COMMENT ON COLUMN lc_knowledge_assets.updated_at IS '资产最近更新时间，由数据库触发器维护';

CREATE TABLE lc_knowledge_documents (
    id UUID NOT NULL,
    asset_id UUID NOT NULL,
    title VARCHAR(300) NOT NULL,
    current_version INTEGER,
    current_version_id UUID,
    status VARCHAR(20) NOT NULL DEFAULT 'active',
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT pk_lc_knowledge_documents PRIMARY KEY (id),
    CONSTRAINT ck_lc_knowledge_documents_current_version_pair CHECK (
        (current_version IS NULL AND current_version_id IS NULL)
        OR (current_version IS NOT NULL AND current_version_id IS NOT NULL AND current_version > 0)
    ),
    CONSTRAINT ck_lc_knowledge_documents_status CHECK (status IN ('active', 'archived', 'deleting')),
    CONSTRAINT ck_lc_knowledge_documents_title_nonblank CHECK (btrim(title) <> '')
);
CREATE INDEX ix_lc_knowledge_documents_asset_status_updated
    ON lc_knowledge_documents (asset_id, status, updated_at DESC);
COMMENT ON TABLE lc_knowledge_documents IS '知识文档表，维护文档生命周期及当前已完成入库的版本指针';
COMMENT ON COLUMN lc_knowledge_documents.id IS '知识文档唯一标识';
COMMENT ON COLUMN lc_knowledge_documents.asset_id IS '所属知识资产标识，普通 ID 关联';
COMMENT ON COLUMN lc_knowledge_documents.title IS '知识文档标题';
COMMENT ON COLUMN lc_knowledge_documents.current_version IS '当前已完成解析、切分和 Chunk 持久化的文档版本号；尚无完成版本时为空';
COMMENT ON COLUMN lc_knowledge_documents.current_version_id IS '当前已完成入库的文档版本记录标识；尚无完成版本时为空';
COMMENT ON COLUMN lc_knowledge_documents.status IS '文档生命周期状态：active、archived 或 deleting';
COMMENT ON COLUMN lc_knowledge_documents.created_at IS '文档创建时间';
COMMENT ON COLUMN lc_knowledge_documents.updated_at IS '文档最近更新时间，由数据库触发器维护';

CREATE TABLE lc_knowledge_document_versions (
    id UUID NOT NULL,
    document_id UUID NOT NULL,
    version INTEGER NOT NULL,
    original_filename VARCHAR(512) NOT NULL,
    media_type VARCHAR(128) NOT NULL,
    file_size_bytes BIGINT NOT NULL,
    checksum_sha256 VARCHAR(64) NOT NULL,
    storage_provider VARCHAR(32) NOT NULL,
    storage_key TEXT NOT NULL,
    content_origin VARCHAR(32) NOT NULL DEFAULT 'original',
    processing_status VARCHAR(20) NOT NULL DEFAULT 'pending',
    pipeline_version VARCHAR(64) NOT NULL,
    processing_error TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    processed_at TIMESTAMPTZ,
    CONSTRAINT pk_lc_knowledge_document_versions PRIMARY KEY (id),
    CONSTRAINT uq_lc_knowledge_document_versions_document_version UNIQUE (document_id, version),
    CONSTRAINT ck_lc_knowledge_document_versions_version CHECK (version > 0),
    CONSTRAINT ck_lc_knowledge_document_versions_file_size CHECK (file_size_bytes >= 0),
    CONSTRAINT ck_lc_knowledge_document_versions_checksum CHECK (checksum_sha256 ~ '^[0-9a-fA-F]{64}$'),
    CONSTRAINT ck_lc_knowledge_document_versions_filename_nonblank CHECK (btrim(original_filename) <> ''),
    CONSTRAINT ck_lc_knowledge_document_versions_media_type_nonblank CHECK (btrim(media_type) <> ''),
    CONSTRAINT ck_lc_knowledge_document_versions_storage_provider_nonblank CHECK (btrim(storage_provider) <> ''),
    CONSTRAINT ck_lc_knowledge_document_versions_storage_key_nonblank CHECK (btrim(storage_key) <> ''),
    CONSTRAINT ck_lc_knowledge_document_versions_content_origin
        CHECK (content_origin IN ('original', 'user_note', 'ai_generated', 'user_confirmed')),
    CONSTRAINT ck_lc_knowledge_document_versions_processing_status
        CHECK (processing_status IN ('pending', 'parsing', 'chunking', 'ready', 'failed')),
    CONSTRAINT ck_lc_knowledge_document_versions_pipeline_version_nonblank CHECK (btrim(pipeline_version) <> '')
);
CREATE INDEX ix_lc_knowledge_document_versions_document_created
    ON lc_knowledge_document_versions (document_id, created_at DESC);
COMMENT ON TABLE lc_knowledge_document_versions IS '知识文档版本表，保存原始文件定位、处理流水线版本和入库处理状态';
COMMENT ON COLUMN lc_knowledge_document_versions.id IS '知识文档版本唯一标识';
COMMENT ON COLUMN lc_knowledge_document_versions.document_id IS '所属知识文档标识，普通 ID 关联';
COMMENT ON COLUMN lc_knowledge_document_versions.version IS '文档内容版本号，在同一文档内唯一且大于零';
COMMENT ON COLUMN lc_knowledge_document_versions.original_filename IS '原始上传文件名';
COMMENT ON COLUMN lc_knowledge_document_versions.media_type IS '原始文件媒体类型';
COMMENT ON COLUMN lc_knowledge_document_versions.file_size_bytes IS '原始文件大小，单位字节，不得小于零';
COMMENT ON COLUMN lc_knowledge_document_versions.checksum_sha256 IS '原始文件 SHA-256 校验值';
COMMENT ON COLUMN lc_knowledge_document_versions.storage_provider IS '原始文件存储提供方标识；当前项目使用阿里云 OSS 原生 SDK';
COMMENT ON COLUMN lc_knowledge_document_versions.storage_key IS '原始文件在对象存储中的对象键';
COMMENT ON COLUMN lc_knowledge_document_versions.content_origin IS '内容来源：original、user_note、ai_generated 或 user_confirmed';
COMMENT ON COLUMN lc_knowledge_document_versions.processing_status IS '入库处理状态：pending、parsing、chunking、ready 或 failed；ready 不代表已建立向量索引';
COMMENT ON COLUMN lc_knowledge_document_versions.pipeline_version IS '文档解析与切分流水线版本标识';
COMMENT ON COLUMN lc_knowledge_document_versions.processing_error IS '最近一次文档处理失败原因，可为空';
COMMENT ON COLUMN lc_knowledge_document_versions.created_at IS '文档版本创建时间';
COMMENT ON COLUMN lc_knowledge_document_versions.processed_at IS '文档解析、切分和 Chunk 持久化完成时间，可为空';

CREATE TABLE lc_knowledge_chunks (
    id UUID NOT NULL,
    document_version_id UUID NOT NULL,
    parent_chunk_id UUID,
    chunk_index INTEGER NOT NULL,
    content TEXT NOT NULL,
    content_hash VARCHAR(64) NOT NULL,
    token_count INTEGER,
    chunk_type VARCHAR(32) NOT NULL,
    heading_path JSONB NOT NULL DEFAULT '[]'::jsonb,
    source_locator JSONB NOT NULL DEFAULT '{}'::jsonb,
    chunk_metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT pk_lc_knowledge_chunks PRIMARY KEY (id),
    CONSTRAINT uq_lc_knowledge_chunks_version_index UNIQUE (document_version_id, chunk_index),
    CONSTRAINT ck_lc_knowledge_chunks_chunk_index CHECK (chunk_index >= 0),
    CONSTRAINT ck_lc_knowledge_chunks_parent_not_self CHECK (parent_chunk_id IS NULL OR parent_chunk_id <> id),
    CONSTRAINT ck_lc_knowledge_chunks_content_hash CHECK (content_hash ~ '^[0-9a-fA-F]{64}$'),
    CONSTRAINT ck_lc_knowledge_chunks_token_count CHECK (token_count IS NULL OR token_count >= 0),
    CONSTRAINT ck_lc_knowledge_chunks_heading_path_array CHECK (jsonb_typeof(heading_path) = 'array'),
    CONSTRAINT ck_lc_knowledge_chunks_source_locator_object CHECK (jsonb_typeof(source_locator) = 'object'),
    CONSTRAINT ck_lc_knowledge_chunks_metadata_object CHECK (jsonb_typeof(chunk_metadata) = 'object'),
    CONSTRAINT ck_lc_knowledge_chunks_content_nonblank CHECK (btrim(content) <> ''),
    CONSTRAINT ck_lc_knowledge_chunks_type_nonblank CHECK (btrim(chunk_type) <> '')
);
CREATE INDEX ix_lc_knowledge_chunks_document_version
    ON lc_knowledge_chunks (document_version_id, chunk_index);
CREATE INDEX ix_lc_knowledge_chunks_parent
    ON lc_knowledge_chunks (parent_chunk_id)
    WHERE parent_chunk_id IS NOT NULL;
COMMENT ON TABLE lc_knowledge_chunks IS '知识 Chunk 表，保存文档切片正文、结构上下文、来源定位及可选 Parent-Child 关系';
COMMENT ON COLUMN lc_knowledge_chunks.id IS '知识 Chunk 唯一标识';
COMMENT ON COLUMN lc_knowledge_chunks.document_version_id IS '所属知识文档版本标识，普通 ID 关联';
COMMENT ON COLUMN lc_knowledge_chunks.parent_chunk_id IS '可空的父 Chunk 标识；Child 通过该字段关联 Parent，关联合法性由应用层校验';
COMMENT ON COLUMN lc_knowledge_chunks.chunk_index IS 'Chunk 在所属文档版本内的顺序索引，从零开始';
COMMENT ON COLUMN lc_knowledge_chunks.content IS 'Chunk 正文，是 PostgreSQL 中的权威内容';
COMMENT ON COLUMN lc_knowledge_chunks.content_hash IS 'Chunk 正文 SHA-256 哈希，用于内容校验和幂等处理';
COMMENT ON COLUMN lc_knowledge_chunks.token_count IS 'Chunk Token 数量，可为空';
COMMENT ON COLUMN lc_knowledge_chunks.chunk_type IS 'Chunk 内容类型，例如 text、table、list、image 或 code';
COMMENT ON COLUMN lc_knowledge_chunks.heading_path IS '从文档根节点到当前 Chunk 的标题层级路径，JSON 数组';
COMMENT ON COLUMN lc_knowledge_chunks.source_locator IS '原文定位信息，例如页码、元素索引、坐标或标题路径，JSON 对象';
COMMENT ON COLUMN lc_knowledge_chunks.chunk_metadata IS 'Chunk 扩展结构化元数据，JSON 对象';
COMMENT ON COLUMN lc_knowledge_chunks.created_at IS 'Chunk 创建时间';

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_trigger
        WHERE tgname = 'trg_lc_knowledge_assets_updated_at'
          AND tgrelid = 'lc_knowledge_assets'::regclass
          AND NOT tgisinternal
    ) THEN
        CREATE TRIGGER trg_lc_knowledge_assets_updated_at
        BEFORE UPDATE ON lc_knowledge_assets
        FOR EACH ROW EXECUTE FUNCTION update_updated_at();
    END IF;
    IF NOT EXISTS (
        SELECT 1 FROM pg_trigger
        WHERE tgname = 'trg_lc_knowledge_documents_updated_at'
          AND tgrelid = 'lc_knowledge_documents'::regclass
          AND NOT tgisinternal
    ) THEN
        CREATE TRIGGER trg_lc_knowledge_documents_updated_at
        BEFORE UPDATE ON lc_knowledge_documents
        FOR EACH ROW EXECUTE FUNCTION update_updated_at();
    END IF;
END;
$$;
