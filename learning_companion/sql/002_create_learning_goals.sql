-- =============================================
-- 1. 创建 learning_goals 表
-- =============================================

CREATE TABLE lc_learning_goals (
    id UUID NOT NULL,
    user_id VARCHAR(128) NOT NULL,
    title VARCHAR(200) NOT NULL,
    description TEXT,
    target_date DATE,
    status VARCHAR(20) NOT NULL DEFAULT 'active',
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW(),

    CONSTRAINT pk_learning_goals
        PRIMARY KEY (id),

    CONSTRAINT ck_learning_goals_status_valid
        CHECK (status IN ('active'))
);


-- =============================================
-- 2. 创建用户 ID 索引
-- =============================================

CREATE INDEX ix_learning_goals_user_id
    ON lc_learning_goals (user_id);


-- =============================================
-- 3. 创建 updated_at 自动更新时间触发器
-- =============================================
-- 复用 001_create_conversations.sql 中定义的
-- update_updated_at() 函数，不重复创建函数。

CREATE TRIGGER trg_learning_goals_updated_at
BEFORE UPDATE ON lc_learning_goals
FOR EACH ROW
EXECUTE FUNCTION update_updated_at();



-- =============================================
-- 扩展学习目标状态约束
-- =============================================

ALTER TABLE lc_learning_goals
    DROP CONSTRAINT ck_learning_goals_status_valid;

ALTER TABLE lc_learning_goals
    ADD CONSTRAINT ck_learning_goals_status_valid
    CHECK (status IN ('active', 'completed', 'paused'));
