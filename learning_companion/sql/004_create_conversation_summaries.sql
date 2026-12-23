-- 会话摘要主表与不可变历史版本表
-- 依赖：learning_companion/sql/001_create_conversations.sql
-- 说明：conversation_id 关联 lc_conversations.id；不得与 LangGraph thread_id 混用。
-- 本文件不声明数据库外键，关联完整性由业务 Service 校验。

CREATE TABLE lc_conversation_summaries (
    id UUID NOT NULL,
    conversation_id UUID NOT NULL,
    current_version INTEGER NOT NULL,
    current_version_id UUID NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT pk_lc_conversation_summaries PRIMARY KEY (id),
    CONSTRAINT uq_lc_conversation_summaries_conversation UNIQUE (conversation_id),
    CONSTRAINT ck_lc_conversation_summaries_current_version CHECK (current_version > 0)
);

COMMENT ON TABLE lc_conversation_summaries IS '会话摘要当前状态表，每个业务会话仅保留一条当前摘要指针';
COMMENT ON COLUMN lc_conversation_summaries.id IS '会话摘要记录唯一标识';
COMMENT ON COLUMN lc_conversation_summaries.conversation_id IS '业务会话标识，对应 lc_conversations.id，不是 LangGraph thread_id';
COMMENT ON COLUMN lc_conversation_summaries.current_version IS '当前摘要版本号，必须大于零';
COMMENT ON COLUMN lc_conversation_summaries.current_version_id IS '当前摘要版本记录标识，由业务层校验其归属';
COMMENT ON COLUMN lc_conversation_summaries.created_at IS '摘要记录创建时间';
COMMENT ON COLUMN lc_conversation_summaries.updated_at IS '摘要记录最近更新时间，由业务层在更新时维护';

CREATE TABLE lc_conversation_summary_versions (
    id UUID NOT NULL,
    summary_id UUID NOT NULL,
    version INTEGER NOT NULL,
    summary_content JSONB NOT NULL,
    summary_type VARCHAR(20) NOT NULL,
    covered_checkpoint_id TEXT NOT NULL,
    covered_message_count INTEGER NOT NULL DEFAULT 0,
    model_name VARCHAR(128) NOT NULL,
    prompt_version VARCHAR(64) NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT pk_lc_conversation_summary_versions PRIMARY KEY (id),
    CONSTRAINT uq_lc_conversation_summary_versions_summary_version UNIQUE (summary_id, version),
    CONSTRAINT ck_lc_conversation_summary_versions_version CHECK (version > 0),
    CONSTRAINT ck_lc_conversation_summary_versions_content_object CHECK (jsonb_typeof(summary_content) = 'object'),
    CONSTRAINT ck_lc_conversation_summary_versions_type CHECK (summary_type IN ('incremental', 'full')),
    CONSTRAINT ck_lc_conversation_summary_versions_message_count CHECK (covered_message_count >= 0),
    CONSTRAINT ck_lc_conversation_summary_versions_checkpoint_nonblank CHECK (btrim(covered_checkpoint_id) <> ''),
    CONSTRAINT ck_lc_conversation_summary_versions_model_nonblank CHECK (btrim(model_name) <> ''),
    CONSTRAINT ck_lc_conversation_summary_versions_prompt_nonblank CHECK (btrim(prompt_version) <> '')
);

COMMENT ON TABLE lc_conversation_summary_versions IS '会话摘要历史版本表，保存每次生成的完整且不可变的摘要内容';
COMMENT ON COLUMN lc_conversation_summary_versions.id IS '摘要版本记录唯一标识';
COMMENT ON COLUMN lc_conversation_summary_versions.summary_id IS '所属会话摘要记录标识，普通 ID 关联';
COMMENT ON COLUMN lc_conversation_summary_versions.version IS '摘要版本号，在同一摘要记录内唯一且大于零';
COMMENT ON COLUMN lc_conversation_summary_versions.summary_content IS '结构化摘要正文，JSON 对象，包含事实、决策、任务上下文、未完成事项和推断';
COMMENT ON COLUMN lc_conversation_summary_versions.summary_type IS '摘要生成类型，incremental 表示增量摘要，full 表示全量校准';
COMMENT ON COLUMN lc_conversation_summary_versions.covered_checkpoint_id IS '本版本摘要实际处理所依据的 LangGraph Checkpoint 快照标识';
COMMENT ON COLUMN lc_conversation_summary_versions.covered_message_count IS '生成本版本摘要时覆盖的消息数量，仅作辅助校验，不作为增量游标';
COMMENT ON COLUMN lc_conversation_summary_versions.model_name IS '生成摘要所使用的模型名称';
COMMENT ON COLUMN lc_conversation_summary_versions.prompt_version IS '生成摘要所使用的 Prompt 版本';
COMMENT ON COLUMN lc_conversation_summary_versions.created_at IS '摘要版本创建时间';


-- ============================================================
-- 2. 会话摘要主表
-- ============================================================

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1
        FROM pg_trigger
        WHERE tgname = 'trg_lc_conversation_summaries_updated_at'
          AND tgrelid = 'lc_conversation_summaries'::regclass
          AND NOT tgisinternal
    ) THEN
        EXECUTE '
            CREATE TRIGGER trg_lc_conversation_summaries_updated_at
            BEFORE UPDATE ON lc_conversation_summaries
            FOR EACH ROW
            EXECUTE FUNCTION update_updated_at()
        ';
    END IF;
END;
$$;
