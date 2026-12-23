-- 知识资产、文档、文档版本与 Chunk
-- 关联均使用普通 ID，不声明数据库外键；归属和版本指针由 Service 校验。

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
    CONSTRAINT ck_lc_knowledge_assets_type CHECK (asset_type IN ('book', 'course', 'project', 'topic')),
    CONSTRAINT ck_lc_knowledge_assets_status CHECK (status IN ('active', 'archived', 'deleting')),
    CONSTRAINT ck_lc_knowledge_assets_title_nonblank CHECK (btrim(title) <> '')
);

CREATE INDEX ix_lc_knowledge_assets_user_status_updated
    ON lc_knowledge_assets (user_id, status, updated_at DESC);

COMMENT ON TABLE lc_knowledge_assets IS '知识资产表，表示用户管理的书籍、课程、项目或主题等知识集合';
COMMENT ON COLUMN lc_knowledge_assets.id IS '知识资产唯一标识';
COMMENT ON COLUMN lc_knowledge_assets.user_id IS '知识资产所属用户标识';
COMMENT ON COLUMN lc_knowledge_assets.title IS '知识资产标题';
COMMENT ON COLUMN lc_knowledge_assets.asset_type IS '知识资产类型：book、course、project 或 topic';
COMMENT ON COLUMN lc_knowledge_assets.description IS '知识资产说明，可为空';
COMMENT ON COLUMN lc_knowledge_assets.status IS '资产生命周期状态：active、archived 或 deleting';
COMMENT ON COLUMN lc_knowledge_assets.created_at IS '知识资产创建时间';
COMMENT ON COLUMN lc_knowledge_assets.updated_at IS '知识资产最近更新时间，由业务层在更新时维护';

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
    CONSTRAINT ck_lc_knowledge_documents_current_version CHECK (
        (current_version IS NULL AND current_version_id IS NULL)
        OR
        (current_version IS NOT NULL AND current_version > 0 AND current_version_id IS NOT NULL)
    ),
    CONSTRAINT ck_lc_knowledge_documents_status CHECK (status IN ('active', 'archived', 'deleting')),
    CONSTRAINT ck_lc_knowledge_documents_title_nonblank CHECK (btrim(title) <> '')
);

CREATE INDEX ix_lc_knowledge_documents_asset_status_updated
    ON lc_knowledge_documents (asset_id, status, updated_at DESC);

COMMENT ON TABLE lc_knowledge_documents IS '知识文档表，归属于一个知识资产并维护当前生效的文档版本指针';
COMMENT ON COLUMN lc_knowledge_documents.id IS '知识文档唯一标识';
COMMENT ON COLUMN lc_knowledge_documents.asset_id IS '所属知识资产标识，普通 ID 关联';
COMMENT ON COLUMN lc_knowledge_documents.title IS '知识文档标题';
COMMENT ON COLUMN lc_knowledge_documents.current_version IS '当前生效文档版本号；未产生可用版本时为空';
COMMENT ON COLUMN lc_knowledge_documents.current_version_id IS '当前生效文档版本记录标识；未产生可用版本时为空';
COMMENT ON COLUMN lc_knowledge_documents.status IS '文档生命周期状态：active、archived 或 deleting';
COMMENT ON COLUMN lc_knowledge_documents.created_at IS '知识文档创建时间';
COMMENT ON COLUMN lc_knowledge_documents.updated_at IS '知识文档最近更新时间，由业务层在更新时维护';

CREATE TABLE lc_knowledge_document_versions (
    id UUID NOT NULL,
    document_id UUID NOT NULL,
    version INTEGER NOT NULL,
    original_filename VARCHAR(512),
    media_type VARCHAR(128),
    file_size_bytes BIGINT,
    checksum_sha256 VARCHAR(64),
    storage_provider VARCHAR(32),
    storage_key TEXT,
    source_uri TEXT,
    content_origin VARCHAR(32) NOT NULL,
    processing_status VARCHAR(20) NOT NULL DEFAULT 'pending',
    parsed_structure JSONB NOT NULL DEFAULT '{}'::jsonb,
    pipeline_version VARCHAR(64) NOT NULL,
    processing_error TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    processed_at TIMESTAMPTZ,

    CONSTRAINT pk_lc_knowledge_document_versions PRIMARY KEY (id),
    CONSTRAINT uq_lc_knowledge_document_versions_document_version UNIQUE (document_id, version),
    CONSTRAINT ck_lc_knowledge_document_versions_version CHECK (version > 0),
    CONSTRAINT ck_lc_knowledge_document_versions_file_size CHECK (file_size_bytes IS NULL OR file_size_bytes >= 0),
    CONSTRAINT ck_lc_knowledge_document_versions_checksum CHECK (
        checksum_sha256 IS NULL OR checksum_sha256 ~ '^[0-9a-fA-F]{64}$'
    ),
    CONSTRAINT ck_lc_knowledge_document_versions_storage_pair CHECK (
        (storage_provider IS NULL AND storage_key IS NULL)
        OR
        (storage_provider IS NOT NULL AND btrim(storage_provider) <> '' AND storage_key IS NOT NULL AND btrim(storage_key) <> '')
    ),
    CONSTRAINT ck_lc_knowledge_document_versions_content_origin CHECK (
        content_origin IN ('original', 'user_note', 'ai_generated', 'user_confirmed')
    ),
    CONSTRAINT ck_lc_knowledge_document_versions_processing_status CHECK (
        processing_status IN ('pending', 'parsing', 'chunking', 'indexing', 'ready', 'failed')
    ),
    CONSTRAINT ck_lc_knowledge_document_versions_parsed_object CHECK (jsonb_typeof(parsed_structure) = 'object'),
    CONSTRAINT ck_lc_knowledge_document_versions_pipeline_nonblank CHECK (btrim(pipeline_version) <> '')
);

COMMENT ON TABLE lc_knowledge_document_versions IS '知识文档版本表，保存原始文件定位、解析结构、处理状态和处理流程版本';
COMMENT ON COLUMN lc_knowledge_document_versions.id IS '知识文档版本唯一标识';
COMMENT ON COLUMN lc_knowledge_document_versions.document_id IS '所属知识文档标识，普通 ID 关联';
COMMENT ON COLUMN lc_knowledge_document_versions.version IS '文档版本号，在同一文档内唯一且大于零';
COMMENT ON COLUMN lc_knowledge_document_versions.original_filename IS '原始文件名称，可为空';
COMMENT ON COLUMN lc_knowledge_document_versions.media_type IS '原始内容媒体类型，可为空';
COMMENT ON COLUMN lc_knowledge_document_versions.file_size_bytes IS '原始文件大小，单位为字节，可为空';
COMMENT ON COLUMN lc_knowledge_document_versions.checksum_sha256 IS '原始文件 SHA-256 校验值，可为空';
COMMENT ON COLUMN lc_knowledge_document_versions.storage_provider IS '原始文件存储提供方，可为空；与 storage_key 同时设置或同时为空';
COMMENT ON COLUMN lc_knowledge_document_versions.storage_key IS '原始文件在存储系统中的定位键，可为空；与 storage_provider 同时设置或同时为空';
COMMENT ON COLUMN lc_knowledge_document_versions.source_uri IS '原始内容的外部来源 URI，可为空';
COMMENT ON COLUMN lc_knowledge_document_versions.content_origin IS '内容来源类型：original、user_note、ai_generated 或 user_confirmed';
COMMENT ON COLUMN lc_knowledge_document_versions.processing_status IS '文档处理状态：pending、parsing、chunking、indexing、ready 或 failed';
COMMENT ON COLUMN lc_knowledge_document_versions.parsed_structure IS '解析后的结构化正文和目录信息，JSON 对象';
COMMENT ON COLUMN lc_knowledge_document_versions.pipeline_version IS '生成当前解析结果所使用的解析与切分流程版本';
COMMENT ON COLUMN lc_knowledge_document_versions.processing_error IS '最近一次处理失败信息，可为空';
COMMENT ON COLUMN lc_knowledge_document_versions.created_at IS '文档版本创建时间';
COMMENT ON COLUMN lc_knowledge_document_versions.processed_at IS '本版本最近一次处理完成时间，可为空';

CREATE TABLE lc_knowledge_chunks (
    id UUID NOT NULL,
    document_version_id UUID NOT NULL,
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
    CONSTRAINT ck_lc_knowledge_chunks_index CHECK (chunk_index >= 0),
    CONSTRAINT ck_lc_knowledge_chunks_token_count CHECK (token_count IS NULL OR token_count >= 0),
    CONSTRAINT ck_lc_knowledge_chunks_content_nonblank CHECK (btrim(content) <> ''),
    CONSTRAINT ck_lc_knowledge_chunks_type_nonblank CHECK (btrim(chunk_type) <> ''),
    CONSTRAINT ck_lc_knowledge_chunks_heading_array CHECK (jsonb_typeof(heading_path) = 'array'),
    CONSTRAINT ck_lc_knowledge_chunks_source_object CHECK (jsonb_typeof(source_locator) = 'object'),
    CONSTRAINT ck_lc_knowledge_chunks_metadata_object CHECK (jsonb_typeof(chunk_metadata) = 'object')
);

COMMENT ON TABLE lc_knowledge_chunks IS '知识文档切片表，保存 Chunk 正文、结构路径和原文定位；主键同时作为 Qdrant Point ID';
COMMENT ON COLUMN lc_knowledge_chunks.id IS '知识 Chunk 唯一标识，同时作为 Qdrant Point ID';
COMMENT ON COLUMN lc_knowledge_chunks.document_version_id IS '所属知识文档版本标识，普通 ID 关联';
COMMENT ON COLUMN lc_knowledge_chunks.chunk_index IS 'Chunk 在所属文档版本内的顺序，从零开始';
COMMENT ON COLUMN lc_knowledge_chunks.content IS 'Chunk 正文内容';
COMMENT ON COLUMN lc_knowledge_chunks.content_hash IS 'Chunk 正文内容哈希，用于内容识别与去重';
COMMENT ON COLUMN lc_knowledge_chunks.token_count IS 'Chunk Token 数量，可为空';
COMMENT ON COLUMN lc_knowledge_chunks.chunk_type IS 'Chunk 内容类型，例如 paragraph、code 或 table';
COMMENT ON COLUMN lc_knowledge_chunks.heading_path IS 'Chunk 所属标题层级路径，JSON 数组';
COMMENT ON COLUMN lc_knowledge_chunks.source_locator IS 'Chunk 在原始资料中的定位信息，JSON 对象';
COMMENT ON COLUMN lc_knowledge_chunks.chunk_metadata IS 'Chunk 的其他结构化元数据，JSON 对象';
COMMENT ON COLUMN lc_knowledge_chunks.created_at IS 'Chunk 记录创建时间';



-- ============================================================
-- 3. 知识资产表
-- ============================================================

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1
        FROM pg_trigger
        WHERE tgname = 'trg_lc_knowledge_assets_updated_at'
          AND tgrelid = 'lc_knowledge_assets'::regclass
          AND NOT tgisinternal
    ) THEN
        EXECUTE '
            CREATE TRIGGER trg_lc_knowledge_assets_updated_at
            BEFORE UPDATE ON lc_knowledge_assets
            FOR EACH ROW
            EXECUTE FUNCTION update_updated_at()
        ';
    END IF;
END;
$$;


-- ============================================================
-- 4. 知识文档表
-- ============================================================

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1
        FROM pg_trigger
        WHERE tgname = 'trg_lc_knowledge_documents_updated_at'
          AND tgrelid = 'lc_knowledge_documents'::regclass
          AND NOT tgisinternal
    ) THEN
        EXECUTE '
            CREATE TRIGGER trg_lc_knowledge_documents_updated_at
            BEFORE UPDATE ON lc_knowledge_documents
            FOR EACH ROW
            EXECUTE FUNCTION update_updated_at()
        ';
    END IF;
END;
$$;