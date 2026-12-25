
-- =============================================
-- 1. 学习计划表
-- =============================================

CREATE TABLE lc_learning_plans (
    id UUID NOT NULL,
    goal_id UUID NOT NULL,
    user_id VARCHAR(128) NOT NULL,
    title VARCHAR(200) NOT NULL,
    description TEXT,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW(),

    CONSTRAINT pk_learning_plans
        PRIMARY KEY (id)
);

-- 普通索引，不声明外键
CREATE INDEX ix_learning_plans_goal_id
    ON lc_learning_plans (goal_id);

CREATE INDEX ix_learning_plans_user_id
    ON lc_learning_plans (user_id);

-- 更新时间触发器复用 001 中的 update_updated_at()
CREATE TRIGGER trg_learning_plans_updated_at
BEFORE UPDATE ON lc_learning_plans
FOR EACH ROW
EXECUTE FUNCTION update_updated_at();


-- =============================================
-- 2. 学习计划阶段表
-- =============================================

CREATE TABLE lc_learning_plan_stages (
    id UUID NOT NULL,
    plan_id UUID NOT NULL,
    stage_name VARCHAR(200) NOT NULL,
    learning_content TEXT NOT NULL,
    expected_outcome TEXT NOT NULL,
    stage_order INTEGER NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW(),

    CONSTRAINT pk_learning_plan_stages
        PRIMARY KEY (id),

    CONSTRAINT uq_learning_plan_stages_plan_order
        UNIQUE (plan_id, stage_order),

    CONSTRAINT ck_learning_plan_stages_order_positive
        CHECK (stage_order > 0)
);

-- 普通索引，不声明外键
CREATE INDEX ix_learning_plan_stages_plan_id
    ON lc_learning_plan_stages (plan_id);
