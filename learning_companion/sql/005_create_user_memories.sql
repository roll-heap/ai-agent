-- 用户长期记忆主表与不可变历史版本表
-- 依赖：learning_companion/sql/001_create_conversations.sql
-- 关联均使用普通 ID，不声明数据库外键；用户归属和版本指针由 Service 校验。

CREATE TABLE lc_user_memories (
    id UUID NOT NULL,
    user_id VARCHAR(128) NOT NULL,
    memory_type VARCHAR(32) NOT NULL,
    memory_key VARCHAR(128) NOT NULL,
    current_version INTEGER NOT NULL,
    current_version_id UUID NOT NULL,
    status VARCHAR(20) NOT NULL DEFAULT 'active',
    importance SMALLINT NOT NULL DEFAULT 3,
    expires_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT pk_lc_user_memories PRIMARY KEY (id),
    CONSTRAINT uq_lc_user_memories_business_key UNIQUE (user_id, memory_type, memory_key),
    CONSTRAINT ck_lc_user_memories_current_version CHECK (current_version > 0),
    CONSTRAINT ck_lc_user_memories_status CHECK (status IN ('active', 'archived', 'deleting')),
    CONSTRAINT ck_lc_user_memories_importance CHECK (importance BETWEEN 1 AND 5),
    CONSTRAINT ck_lc_user_memories_memory_type_nonblank CHECK (btrim(memory_type) <> ''),
    CONSTRAINT ck_lc_user_memories_memory_key_nonblank CHECK (btrim(memory_key) <> '')
);

CREATE INDEX ix_lc_user_memories_user_status_updated
    ON lc_user_memories (user_id, status, updated_at DESC);

COMMENT ON TABLE lc_user_memories IS '用户长期记忆主表，管理记忆业务键、当前版本指针及整条记忆的生命周期';
COMMENT ON COLUMN lc_user_memories.id IS '用户记忆唯一标识';
COMMENT ON COLUMN lc_user_memories.user_id IS '记忆所属用户标识，类型与现有业务用户标识一致';
COMMENT ON COLUMN lc_user_memories.memory_type IS '记忆分类，例如背景、偏好、目标、学习特点或重要决策';
COMMENT ON COLUMN lc_user_memories.memory_key IS '同一用户同一记忆类型下用于定位记忆主题的稳定业务键';
COMMENT ON COLUMN lc_user_memories.current_version IS '当前有效记忆版本号，必须大于零';
COMMENT ON COLUMN lc_user_memories.current_version_id IS '当前有效记忆版本记录标识，由业务层校验其归属';
COMMENT ON COLUMN lc_user_memories.status IS '整条记忆的生命周期状态：active、archived 或 deleting';
COMMENT ON COLUMN lc_user_memories.importance IS '记忆重要程度，取值范围为一至五';
COMMENT ON COLUMN lc_user_memories.expires_at IS '记忆业务有效期截止时间，可为空';
COMMENT ON COLUMN lc_user_memories.created_at IS '记忆记录创建时间';
COMMENT ON COLUMN lc_user_memories.updated_at IS '记忆记录最近更新时间，由业务层在更新时维护';

CREATE TABLE lc_user_memory_versions (
    id UUID NOT NULL,
    memory_id UUID NOT NULL,
    version INTEGER NOT NULL,
    memory_content JSONB NOT NULL,
    source_type VARCHAR(32) NOT NULL,
    source_conversation_id UUID,
    source_message_id TEXT,
    confidence NUMERIC(4,3) NOT NULL,
    evidence JSONB NOT NULL DEFAULT '[]'::jsonb,
    change_reason VARCHAR(32) NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT pk_lc_user_memory_versions PRIMARY KEY (id),
    CONSTRAINT uq_lc_user_memory_versions_memory_version UNIQUE (memory_id, version),
    CONSTRAINT ck_lc_user_memory_versions_version CHECK (version > 0),
    CONSTRAINT ck_lc_user_memory_versions_content_object CHECK (jsonb_typeof(memory_content) = 'object'),
    CONSTRAINT ck_lc_user_memory_versions_source_type CHECK (source_type IN ('explicit', 'inferred', 'system')),
    CONSTRAINT ck_lc_user_memory_versions_confidence CHECK (confidence BETWEEN 0 AND 1),
    CONSTRAINT ck_lc_user_memory_versions_change_reason_nonblank CHECK (btrim(change_reason) <> '')
);

COMMENT ON TABLE lc_user_memory_versions IS '用户长期记忆历史版本表，保存完整且不可变的记忆正文、来源与证据';
COMMENT ON COLUMN lc_user_memory_versions.id IS '记忆版本记录唯一标识';
COMMENT ON COLUMN lc_user_memory_versions.memory_id IS '所属用户记忆标识，普通 ID 关联';
COMMENT ON COLUMN lc_user_memory_versions.version IS '记忆版本号，在同一记忆内唯一且大于零';
COMMENT ON COLUMN lc_user_memory_versions.memory_content IS '结构化记忆正文，JSON 对象，建议包含 subject、predicate、object、description 和 validity';
COMMENT ON COLUMN lc_user_memory_versions.source_type IS '记忆来源类型：explicit 表示用户明确表达或确认，inferred 表示模型推断，system 表示可信业务数据生成';
COMMENT ON COLUMN lc_user_memory_versions.source_conversation_id IS '来源业务会话标识，可为空';
COMMENT ON COLUMN lc_user_memory_versions.source_message_id IS '来源消息标识，可为空';
COMMENT ON COLUMN lc_user_memory_versions.confidence IS '记忆证据置信度，取值范围为零至一';
COMMENT ON COLUMN lc_user_memory_versions.evidence IS '支撑该记忆的证据和来源说明，JSON 结构由应用层定义';
COMMENT ON COLUMN lc_user_memory_versions.change_reason IS '创建本记忆版本的业务原因，由应用层维护合法值';
COMMENT ON COLUMN lc_user_memory_versions.created_at IS '记忆版本创建时间';



-- ============================================================
-- 1. 用户记忆主表
-- ============================================================

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1
        FROM pg_trigger
        WHERE tgname = 'trg_lc_user_memories_updated_at'
          AND tgrelid = 'lc_user_memories'::regclass
          AND NOT tgisinternal
    ) THEN
        EXECUTE '
            CREATE TRIGGER trg_lc_user_memories_updated_at
            BEFORE UPDATE ON lc_user_memories
            FOR EACH ROW
            EXECUTE FUNCTION update_updated_at()
        ';
    END IF;
END;
$$;