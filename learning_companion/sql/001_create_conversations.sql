-- =============================================
-- 1. 创建 conversations 表
-- =============================================

CREATE TABLE lc_conversations (
    id UUID NOT NULL,
    user_id VARCHAR(128) NOT NULL,
    thread_id UUID NOT NULL,
    title VARCHAR(200),
    status VARCHAR(20) NOT NULL DEFAULT 'active',
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW(),

    CONSTRAINT pk_conversations
        PRIMARY KEY (id),

    CONSTRAINT uq_conversations_thread_id
        UNIQUE (thread_id),

    CONSTRAINT ck_conversations_status_valid
        CHECK (status IN ('active', 'archived'))
);


-- =============================================
-- 2. 创建用户 ID 索引
-- =============================================

CREATE INDEX ix_conversations_user_id
    ON lc_conversations (user_id);


-- =============================================
-- 3. 创建 updated_at 自动更新时间函数
-- =============================================

CREATE OR REPLACE FUNCTION update_updated_at()
RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = NOW();
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;


-- =============================================
-- 4. 创建 updated_at 自动更新时间触发器
-- =============================================

CREATE TRIGGER trg_conversations_updated_at
BEFORE UPDATE ON lc_conversations
FOR EACH ROW
EXECUTE FUNCTION update_updated_at();
