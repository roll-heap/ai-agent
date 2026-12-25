-- 知识文档上传意图表
-- 负责跨 PostgreSQL 与阿里云 OSS 上传流程的幂等、租约和失败补偿协调。
-- 上传意图先于 OSS 上传创建；OSS 上传成功后进入 uploaded；
-- DocumentVersion、OutboxEvent 与 UploadIntent -> committed 必须在同一事务中提交。
-- 本表不声明数据库外键，user_id/document_id 的归属关系由应用服务显式校验。
-- 依赖：learn_partner/sql/001_create_conversations.sql（提供 update_updated_at()）。

CREATE TABLE lc_knowledge_upload_intents (
    id UUID NOT NULL,
    user_id VARCHAR(128) NOT NULL,
    document_id UUID NOT NULL,
    idempotency_key VARCHAR(128) NOT NULL,
    request_fingerprint VARCHAR(64) NOT NULL,
    storage_key TEXT NOT NULL,
    original_filename VARCHAR(512) NOT NULL,
    media_type VARCHAR(128) NOT NULL,
    file_size_bytes BIGINT NOT NULL,
    checksum_sha256 VARCHAR(64) NOT NULL,
    status VARCHAR(24) NOT NULL DEFAULT 'initiated',
    lease_token UUID,
    lease_expires_at TIMESTAMPTZ,
    attempt_count INTEGER NOT NULL DEFAULT 0,
    next_attempt_at TIMESTAMPTZ,
    last_error TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    committed_at TIMESTAMPTZ,
    cleaned_at TIMESTAMPTZ,

    CONSTRAINT pk_lc_knowledge_upload_intents PRIMARY KEY (id),
    CONSTRAINT uq_lc_knowledge_upload_intents_user_idempotency
        UNIQUE (user_id, idempotency_key),
    CONSTRAINT uq_lc_knowledge_upload_intents_storage_key
        UNIQUE (storage_key),
    CONSTRAINT ck_lc_knowledge_upload_intents_user_nonblank
        CHECK (btrim(user_id) <> ''),
    CONSTRAINT ck_lc_knowledge_upload_intents_idempotency_nonblank
        CHECK (btrim(idempotency_key) <> ''),
    CONSTRAINT ck_lc_knowledge_upload_intents_fingerprint
        CHECK (request_fingerprint ~ '^[0-9a-fA-F]{64}$'),
    CONSTRAINT ck_lc_knowledge_upload_intents_storage_key_nonblank
        CHECK (btrim(storage_key) <> ''),
    CONSTRAINT ck_lc_knowledge_upload_intents_filename_nonblank
        CHECK (btrim(original_filename) <> ''),
    CONSTRAINT ck_lc_knowledge_upload_intents_media_type_nonblank
        CHECK (btrim(media_type) <> ''),
    CONSTRAINT ck_lc_knowledge_upload_intents_file_size
        CHECK (file_size_bytes > 0),
    CONSTRAINT ck_lc_knowledge_upload_intents_checksum
        CHECK (checksum_sha256 ~ '^[0-9a-fA-F]{64}$'),
    CONSTRAINT ck_lc_knowledge_upload_intents_status
        CHECK (status IN (
            'initiated',
            'uploaded',
            'committed',
            'cleanup_pending',
            'cleaned',
            'cleanup_failed'
        )),
    CONSTRAINT ck_lc_knowledge_upload_intents_attempt_count
        CHECK (attempt_count BETWEEN 0 AND 8),
    CONSTRAINT ck_lc_knowledge_upload_intents_lease_pair
        CHECK (
            (lease_token IS NULL AND lease_expires_at IS NULL)
            OR
            (lease_token IS NOT NULL AND lease_expires_at IS NOT NULL)
        ),
    -- 上传请求持有租约直到 T2 提交；补偿待处理状态可在等待重试时不持有租约。
    CONSTRAINT ck_lc_knowledge_upload_intents_upload_lease
        CHECK (
            status NOT IN ('initiated', 'uploaded')
            OR (lease_token IS NOT NULL AND lease_expires_at IS NOT NULL)
        ),
    CONSTRAINT ck_lc_knowledge_upload_intents_cleanup_schedule
        CHECK (
            (status = 'cleanup_pending' AND next_attempt_at IS NOT NULL)
            OR
            (status <> 'cleanup_pending' AND next_attempt_at IS NULL)
        ),
    CONSTRAINT ck_lc_knowledge_upload_intents_committed_at
        CHECK (
            (status = 'committed' AND committed_at IS NOT NULL)
            OR
            (status <> 'committed' AND committed_at IS NULL)
        ),
    CONSTRAINT ck_lc_knowledge_upload_intents_cleaned_at
        CHECK (
            (status = 'cleaned' AND cleaned_at IS NOT NULL)
            OR
            (status <> 'cleaned' AND cleaned_at IS NULL)
        ),
    -- 终态记录不能继续持有工作租约。
    CONSTRAINT ck_lc_knowledge_upload_intents_terminal_lease
        CHECK (
            status NOT IN ('committed', 'cleaned', 'cleanup_failed')
            OR (lease_token IS NULL AND lease_expires_at IS NULL)
        )
);

-- 用户维度查询上传意图及幂等请求历史。
CREATE INDEX ix_lc_knowledge_upload_intents_user_created
    ON lc_knowledge_upload_intents (user_id, created_at DESC);

-- 补偿 Worker 扫描已经过期的 initiated/uploaded 意图。
CREATE INDEX ix_lc_knowledge_upload_intents_upload_lease
    ON lc_knowledge_upload_intents (lease_expires_at, created_at)
    WHERE status IN ('initiated', 'uploaded');

-- 补偿 Worker 扫描到期的清理任务；领取时还需校验租约为空或已过期。
CREATE INDEX ix_lc_knowledge_upload_intents_cleanup_due
    ON lc_knowledge_upload_intents (next_attempt_at, created_at)
    WHERE status = 'cleanup_pending';

COMMENT ON TABLE lc_knowledge_upload_intents IS '知识文档上传意图表，协调 OSS 对象上传、数据库版本创建和失败补偿';
COMMENT ON COLUMN lc_knowledge_upload_intents.id IS '上传意图唯一标识';
COMMENT ON COLUMN lc_knowledge_upload_intents.user_id IS '发起上传的用户标识，用于用户维度隔离和幂等键作用域';
COMMENT ON COLUMN lc_knowledge_upload_intents.document_id IS '目标知识文档标识，归属关系由应用服务显式校验';
COMMENT ON COLUMN lc_knowledge_upload_intents.idempotency_key IS '客户端提供的幂等键；在同一用户范围内唯一';
COMMENT ON COLUMN lc_knowledge_upload_intents.request_fingerprint IS '规范化上传请求的 SHA-256 指纹，用于识别相同幂等键是否对应相同请求';
COMMENT ON COLUMN lc_knowledge_upload_intents.storage_key IS '预先分配且全局唯一的 OSS 对象键，用于上传和失败补偿定位对象';
COMMENT ON COLUMN lc_knowledge_upload_intents.original_filename IS '原始上传文件名';
COMMENT ON COLUMN lc_knowledge_upload_intents.media_type IS '文件媒体类型';
COMMENT ON COLUMN lc_knowledge_upload_intents.file_size_bytes IS '上传文件大小，单位字节';
COMMENT ON COLUMN lc_knowledge_upload_intents.checksum_sha256 IS '上传文件内容的 SHA-256 校验值';
COMMENT ON COLUMN lc_knowledge_upload_intents.status IS '上传状态：initiated、uploaded、committed、cleanup_pending、cleaned 或 cleanup_failed';
COMMENT ON COLUMN lc_knowledge_upload_intents.lease_token IS '当前上传请求或补偿 Worker 的租约令牌；状态更新必须匹配令牌';
COMMENT ON COLUMN lc_knowledge_upload_intents.lease_expires_at IS '当前租约到期时间；initiated/uploaded 必须持有租约，cleanup_pending 可在等待重试时释放租约';
COMMENT ON COLUMN lc_knowledge_upload_intents.attempt_count IS '补偿清理已领取执行次数，范围零至八；重新领取也计为一次尝试';
COMMENT ON COLUMN lc_knowledge_upload_intents.next_attempt_at IS 'cleanup_pending 状态下允许下一次补偿领取的最早时间';
COMMENT ON COLUMN lc_knowledge_upload_intents.last_error IS '最近一次上传或对象清理错误摘要，不应记录文件正文或凭据';
COMMENT ON COLUMN lc_knowledge_upload_intents.created_at IS '上传意图创建时间';
COMMENT ON COLUMN lc_knowledge_upload_intents.updated_at IS '上传意图最近更新时间，由数据库触发器维护';
COMMENT ON COLUMN lc_knowledge_upload_intents.committed_at IS 'DocumentVersion、OutboxEvent 与上传意图原子提交成功的时间';
COMMENT ON COLUMN lc_knowledge_upload_intents.cleaned_at IS 'OSS 对象确认删除且补偿完成的时间';

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_trigger
        WHERE tgname = 'trg_lc_knowledge_upload_intents_updated_at'
          AND tgrelid = 'lc_knowledge_upload_intents'::regclass
          AND NOT tgisinternal
    ) THEN
        CREATE TRIGGER trg_lc_knowledge_upload_intents_updated_at
        BEFORE UPDATE ON lc_knowledge_upload_intents
        FOR EACH ROW EXECUTE FUNCTION update_updated_at();
    END IF;
END;
$$;
