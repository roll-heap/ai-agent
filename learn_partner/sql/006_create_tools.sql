-- 工具目录与工具定义审计表
CREATE TABLE lc_tools (
 id UUID NOT NULL, name VARCHAR(128) NOT NULL, summary TEXT NOT NULL, description TEXT NOT NULL,
 category VARCHAR(64) NOT NULL, keywords TEXT[] NOT NULL DEFAULT ARRAY[]::TEXT[],
 input_schema JSONB NOT NULL, executor_type VARCHAR(32) NOT NULL DEFAULT 'internal',
 executor_config JSONB NOT NULL DEFAULT '{}'::jsonb, required_permissions JSONB NOT NULL DEFAULT '[]'::jsonb,
 status VARCHAR(20) NOT NULL DEFAULT 'active', version INTEGER NOT NULL DEFAULT 1,
 timeout_seconds INTEGER NOT NULL DEFAULT 30, created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
 updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
 CONSTRAINT pk_lc_tools PRIMARY KEY (id),
 CONSTRAINT uq_lc_tools_name UNIQUE (name),
 CONSTRAINT ck_lc_tools_name_nonblank CHECK (btrim(name) <> ''),
 CONSTRAINT ck_lc_tools_name_format CHECK (name ~ '^[a-z][a-z0-9_]*
 CONSTRAINT ck_lc_tools_description_nonblank CHECK (btrim(description) <> ''),
 CONSTRAINT ck_lc_tools_category_nonblank CHECK (btrim(category) <> ''),
 CONSTRAINT ck_lc_tools_input_schema_object CHECK (jsonb_typeof(input_schema) = 'object' AND input_schema->>'type' = 'object'),
 CONSTRAINT ck_lc_tools_executor_type CHECK (executor_type IN ('internal')),
 CONSTRAINT ck_lc_tools_executor_config_object CHECK (jsonb_typeof(executor_config) = 'object'),
 CONSTRAINT ck_lc_tools_required_permissions_array CHECK (jsonb_typeof(required_permissions) = 'array'),
 CONSTRAINT ck_lc_tools_status CHECK (status IN ('active', 'disabled', 'deleted')),
 CONSTRAINT ck_lc_tools_version CHECK (version > 0),
 CONSTRAINT ck_lc_tools_timeout CHECK (timeout_seconds BETWEEN 1 AND 300)
);
CREATE INDEX ix_lc_tools_category_status ON lc_tools (category, status);
CREATE INDEX ix_lc_tools_status_updated_at ON lc_tools (status, updated_at DESC);
CREATE INDEX ix_lc_tools_keywords ON lc_tools USING GIN (keywords);

CREATE TABLE lc_tool_definition_audits (
 id UUID NOT NULL, tool_id UUID NOT NULL, tool_name VARCHAR(128) NOT NULL,
 operation VARCHAR(20) NOT NULL, old_data JSONB, new_data JSONB,
 session_user_name TEXT NOT NULL, current_user_name TEXT NOT NULL, application_name TEXT,
 transaction_id BIGINT NOT NULL, occurred_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
 CONSTRAINT pk_lc_tool_definition_audits PRIMARY KEY (id),
 CONSTRAINT ck_lc_tool_definition_audits_operation CHECK (operation IN ('INSERT', 'UPDATE', 'LOGICAL_DELETE')),
 CONSTRAINT ck_lc_tool_definition_audits_snapshot CHECK (
  (operation = 'INSERT' AND old_data IS NULL AND new_data IS NOT NULL)
  OR (operation IN ('UPDATE', 'LOGICAL_DELETE') AND old_data IS NOT NULL AND new_data IS NOT NULL)
 )
);
CREATE INDEX ix_lc_tool_definition_audits_tool_time ON lc_tool_definition_audits (tool_id, occurred_at DESC);
CREATE INDEX ix_lc_tool_definition_audits_name_time ON lc_tool_definition_audits (tool_name, occurred_at DESC);

CREATE OR REPLACE FUNCTION lc_tools_before_update()
RETURNS TRIGGER AS $$
BEGIN
 NEW.version := OLD.version + 1;
 RETURN NEW;
END;
$$ LANGUAGE plpgsql;
CREATE TRIGGER trg_lc_tools_before_update BEFORE UPDATE ON lc_tools
FOR EACH ROW EXECUTE FUNCTION lc_tools_before_update();

-- 复用 001_create_conversations.sql 中定义的公共更新时间函数
CREATE TRIGGER trg_lc_tools_updated_at BEFORE UPDATE ON lc_tools
FOR EACH ROW EXECUTE FUNCTION update_updated_at();

CREATE OR REPLACE FUNCTION lc_tool_definition_audit_after_change()
RETURNS TRIGGER AS $$
DECLARE
 op VARCHAR(20);
BEGIN
 IF TG_OP = 'INSERT' THEN
  INSERT INTO lc_tool_definition_audits
   (id, tool_id, tool_name, operation, old_data, new_data, session_user_name, current_user_name, application_name, transaction_id)
  VALUES
   (gen_random_uuid(), NEW.id, NEW.name, 'INSERT', NULL, to_jsonb(NEW), session_user, current_user,
    current_setting('application_name', true), txid_current());
  RETURN NEW;
 END IF;
 op := CASE WHEN OLD.status <> 'deleted' AND NEW.status = 'deleted' THEN 'LOGICAL_DELETE' ELSE 'UPDATE' END;
 INSERT INTO lc_tool_definition_audits
  (id, tool_id, tool_name, operation, old_data, new_data, session_user_name, current_user_name, application_name, transaction_id)
 VALUES
  (gen_random_uuid(), NEW.id, NEW.name, op, to_jsonb(OLD), to_jsonb(NEW), session_user, current_user,
   current_setting('application_name', true), txid_current());
 RETURN NEW;
END;
$$ LANGUAGE plpgsql;
CREATE TRIGGER trg_lc_tools_audit AFTER INSERT OR UPDATE ON lc_tools
FOR EACH ROW EXECUTE FUNCTION lc_tool_definition_audit_after_change();

COMMENT ON TABLE lc_tools IS 'Agent 工具目录，保存工具描述、参数 Schema、受控执行器配置及生命周期状态';
COMMENT ON COLUMN lc_tools.id IS '工具定义唯一标识';
COMMENT ON COLUMN lc_tools.name IS '工具唯一名称，使用小写 snake_case 格式';
COMMENT ON COLUMN lc_tools.summary IS '工具简短摘要，用于第一级工具搜索结果展示；不替代完整工具说明';
COMMENT ON COLUMN lc_tools.description IS '工具能力、适用场景和调用约束说明，供工具检索及模型理解使用';
COMMENT ON COLUMN lc_tools.category IS '工具所属业务分类';
COMMENT ON COLUMN lc_tools.keywords IS '用于工具检索的关键词集合';
COMMENT ON COLUMN lc_tools.input_schema IS 'Draft 2020-12 JSON Schema，定义工具业务入参结构';
COMMENT ON COLUMN lc_tools.executor_type IS '执行器类型，V1 仅支持 internal';
COMMENT ON COLUMN lc_tools.executor_config IS '执行器配置，internal 类型通过 handler_key 映射受控 Handler';
COMMENT ON COLUMN lc_tools.required_permissions IS '调用工具所需的权限标识列表';
COMMENT ON COLUMN lc_tools.status IS '工具状态：active 可用、disabled 停用、deleted 逻辑删除';
COMMENT ON COLUMN lc_tools.version IS '工具定义版本，每次更新由数据库触发器自动递增';
COMMENT ON COLUMN lc_tools.timeout_seconds IS '工具执行超时时间，单位秒，范围为 1 到 300';
COMMENT ON COLUMN lc_tools.created_at IS '工具定义创建时间';
COMMENT ON COLUMN lc_tools.updated_at IS '工具定义最近更新时间，由数据库触发器自动维护';
COMMENT ON TABLE lc_tool_definition_audits IS '工具定义变更审计表，自动保存创建、修改和逻辑删除前后的完整快照';
COMMENT ON COLUMN lc_tool_definition_audits.id IS '审计记录唯一标识';
COMMENT ON COLUMN lc_tool_definition_audits.tool_id IS '工具定义标识，不设置外键以保留审计独立性';
COMMENT ON COLUMN lc_tool_definition_audits.tool_name IS '发生变更时的工具名称快照';
COMMENT ON COLUMN lc_tool_definition_audits.operation IS '操作类型：INSERT、UPDATE 或 LOGICAL_DELETE';
COMMENT ON COLUMN lc_tool_definition_audits.old_data IS '变更前的完整工具定义快照，创建操作为空';
COMMENT ON COLUMN lc_tool_definition_audits.new_data IS '变更后的完整工具定义快照';
COMMENT ON COLUMN lc_tool_definition_audits.session_user_name IS '数据库会话初始登录身份，不代表业务用户身份';
COMMENT ON COLUMN lc_tool_definition_audits.current_user_name IS '触发审计时的数据库当前执行身份';
COMMENT ON COLUMN lc_tool_definition_audits.application_name IS '数据库连接 application_name，可为空';
COMMENT ON COLUMN lc_tool_definition_audits.transaction_id IS '执行本次变更的 PostgreSQL 事务标识';
COMMENT ON COLUMN lc_tool_definition_audits.occurred_at IS '审计记录产生时间';
),
 CONSTRAINT ck_lc_tools_summary_nonblank CHECK (btrim(summary) <> ''),
 CONSTRAINT ck_lc_tools_description_nonblank CHECK (btrim(description) <> ''),
 CONSTRAINT ck_lc_tools_category_nonblank CHECK (btrim(category) <> ''),
 CONSTRAINT ck_lc_tools_input_schema_object CHECK (jsonb_typeof(input_schema) = 'object' AND input_schema->>'type' = 'object'),
 CONSTRAINT ck_lc_tools_executor_type CHECK (executor_type IN ('internal')),
 CONSTRAINT ck_lc_tools_executor_config_object CHECK (jsonb_typeof(executor_config) = 'object'),
 CONSTRAINT ck_lc_tools_required_permissions_array CHECK (jsonb_typeof(required_permissions) = 'array'),
 CONSTRAINT ck_lc_tools_status CHECK (status IN ('active', 'disabled', 'deleted')),
 CONSTRAINT ck_lc_tools_version CHECK (version > 0),
 CONSTRAINT ck_lc_tools_timeout CHECK (timeout_seconds BETWEEN 1 AND 300)
);
CREATE INDEX ix_lc_tools_category_status ON lc_tools (category, status);
CREATE INDEX ix_lc_tools_status_updated_at ON lc_tools (status, updated_at DESC);
CREATE INDEX ix_lc_tools_keywords ON lc_tools USING GIN (keywords);

CREATE TABLE lc_tool_definition_audits (
 id UUID NOT NULL, tool_id UUID NOT NULL, tool_name VARCHAR(128) NOT NULL,
 operation VARCHAR(20) NOT NULL, old_data JSONB, new_data JSONB,
 session_user_name TEXT NOT NULL, current_user_name TEXT NOT NULL, application_name TEXT,
 transaction_id BIGINT NOT NULL, occurred_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
 CONSTRAINT pk_lc_tool_definition_audits PRIMARY KEY (id),
 CONSTRAINT ck_lc_tool_definition_audits_operation CHECK (operation IN ('INSERT', 'UPDATE', 'LOGICAL_DELETE')),
 CONSTRAINT ck_lc_tool_definition_audits_snapshot CHECK (
  (operation = 'INSERT' AND old_data IS NULL AND new_data IS NOT NULL)
  OR (operation IN ('UPDATE', 'LOGICAL_DELETE') AND old_data IS NOT NULL AND new_data IS NOT NULL)
 )
);
CREATE INDEX ix_lc_tool_definition_audits_tool_time ON lc_tool_definition_audits (tool_id, occurred_at DESC);
CREATE INDEX ix_lc_tool_definition_audits_name_time ON lc_tool_definition_audits (tool_name, occurred_at DESC);

CREATE OR REPLACE FUNCTION lc_tools_before_update()
RETURNS TRIGGER AS $$
BEGIN
 NEW.version := OLD.version + 1;
 RETURN NEW;
END;
$$ LANGUAGE plpgsql;
CREATE TRIGGER trg_lc_tools_before_update BEFORE UPDATE ON lc_tools
FOR EACH ROW EXECUTE FUNCTION lc_tools_before_update();

-- 复用 001_create_conversations.sql 中定义的公共更新时间函数
CREATE TRIGGER trg_lc_tools_updated_at BEFORE UPDATE ON lc_tools
FOR EACH ROW EXECUTE FUNCTION update_updated_at();

CREATE OR REPLACE FUNCTION lc_tool_definition_audit_after_change()
RETURNS TRIGGER AS $$
DECLARE
 op VARCHAR(20);
BEGIN
 IF TG_OP = 'INSERT' THEN
  INSERT INTO lc_tool_definition_audits
   (id, tool_id, tool_name, operation, old_data, new_data, session_user_name, current_user_name, application_name, transaction_id)
  VALUES
   (gen_random_uuid(), NEW.id, NEW.name, 'INSERT', NULL, to_jsonb(NEW), session_user, current_user,
    current_setting('application_name', true), txid_current());
  RETURN NEW;
 END IF;
 op := CASE WHEN OLD.status <> 'deleted' AND NEW.status = 'deleted' THEN 'LOGICAL_DELETE' ELSE 'UPDATE' END;
 INSERT INTO lc_tool_definition_audits
  (id, tool_id, tool_name, operation, old_data, new_data, session_user_name, current_user_name, application_name, transaction_id)
 VALUES
  (gen_random_uuid(), NEW.id, NEW.name, op, to_jsonb(OLD), to_jsonb(NEW), session_user, current_user,
   current_setting('application_name', true), txid_current());
 RETURN NEW;
END;
$$ LANGUAGE plpgsql;
CREATE TRIGGER trg_lc_tools_audit AFTER INSERT OR UPDATE ON lc_tools
FOR EACH ROW EXECUTE FUNCTION lc_tool_definition_audit_after_change();

COMMENT ON TABLE lc_tools IS 'Agent 工具目录，保存工具描述、参数 Schema、受控执行器配置及生命周期状态';
COMMENT ON COLUMN lc_tools.id IS '工具定义唯一标识';
COMMENT ON COLUMN lc_tools.name IS '工具唯一名称，使用小写 snake_case 格式';
COMMENT ON COLUMN lc_tools.description IS '工具能力、适用场景和调用约束说明，供工具检索及模型理解使用';
COMMENT ON COLUMN lc_tools.category IS '工具所属业务分类';
COMMENT ON COLUMN lc_tools.keywords IS '用于工具检索的关键词集合';
COMMENT ON COLUMN lc_tools.input_schema IS 'Draft 2020-12 JSON Schema，定义工具业务入参结构';
COMMENT ON COLUMN lc_tools.executor_type IS '执行器类型，V1 仅支持 internal';
COMMENT ON COLUMN lc_tools.executor_config IS '执行器配置，internal 类型通过 handler_key 映射受控 Handler';
COMMENT ON COLUMN lc_tools.required_permissions IS '调用工具所需的权限标识列表';
COMMENT ON COLUMN lc_tools.status IS '工具状态：active 可用、disabled 停用、deleted 逻辑删除';
COMMENT ON COLUMN lc_tools.version IS '工具定义版本，每次更新由数据库触发器自动递增';
COMMENT ON COLUMN lc_tools.timeout_seconds IS '工具执行超时时间，单位秒，范围为 1 到 300';
COMMENT ON COLUMN lc_tools.created_at IS '工具定义创建时间';
COMMENT ON COLUMN lc_tools.updated_at IS '工具定义最近更新时间，由数据库触发器自动维护';
COMMENT ON TABLE lc_tool_definition_audits IS '工具定义变更审计表，自动保存创建、修改和逻辑删除前后的完整快照';
COMMENT ON COLUMN lc_tool_definition_audits.id IS '审计记录唯一标识';
COMMENT ON COLUMN lc_tool_definition_audits.tool_id IS '工具定义标识，不设置外键以保留审计独立性';
COMMENT ON COLUMN lc_tool_definition_audits.tool_name IS '发生变更时的工具名称快照';
COMMENT ON COLUMN lc_tool_definition_audits.operation IS '操作类型：INSERT、UPDATE 或 LOGICAL_DELETE';
COMMENT ON COLUMN lc_tool_definition_audits.old_data IS '变更前的完整工具定义快照，创建操作为空';
COMMENT ON COLUMN lc_tool_definition_audits.new_data IS '变更后的完整工具定义快照';
COMMENT ON COLUMN lc_tool_definition_audits.session_user_name IS '数据库会话初始登录身份，不代表业务用户身份';
COMMENT ON COLUMN lc_tool_definition_audits.current_user_name IS '触发审计时的数据库当前执行身份';
COMMENT ON COLUMN lc_tool_definition_audits.application_name IS '数据库连接 application_name，可为空';
COMMENT ON COLUMN lc_tool_definition_audits.transaction_id IS '执行本次变更的 PostgreSQL 事务标识';
COMMENT ON COLUMN lc_tool_definition_audits.occurred_at IS '审计记录产生时间';

-- 为工具目录增加供第一级渐进式披露使用的简短摘要。
-- 兼容两种执行路径：
-- 1. 已有数据库：006 已执行且 lc_tools 尚无 summary，由本脚本新增并回填。
-- 2. 全新数据库：006 已创建 summary，007 已写入摘要；本脚本保持现有摘要不变。

ALTER TABLE lc_tools
    ADD COLUMN IF NOT EXISTS summary TEXT;

UPDATE lc_tools
SET summary = CASE name
    WHEN 'create_learning_goal' THEN '根据用户明确提供的信息创建学习目标。'
    WHEN 'list_learning_goals' THEN '查询当前用户的学习目标列表。'
    WHEN 'update_learning_goal' THEN '修改当前用户指定学习目标的名称、描述、完成日期或状态。'
    WHEN 'prepare_learning_plan' THEN '根据已确定的学习目标生成待确认的学习计划草案，不会正式创建计划。'
    WHEN 'confirm_create_learning_plan' THEN '将用户明确确认的当前学习计划草案正式创建为学习计划。'
    WHEN 'cancel_pending_learning_plan' THEN '取消当前待确认的学习计划草案，不影响已经创建的学习计划。'
    WHEN 'create_user_memory' THEN '保存用户明确要求记住的信息，并创建长期记忆及首个版本。'
    WHEN 'get_user_memory' THEN '根据记忆标识查询当前用户的长期记忆及其当前有效版本。'
    WHEN 'update_user_memory' THEN '更新当前用户指定的长期记忆，并创建新的记忆版本。'
    WHEN 'list_user_memory_versions' THEN '查询指定长期记忆的历史版本列表。'
    WHEN 'restore_user_memory_version' THEN '将指定历史版本恢复为新的当前有效版本。'
    WHEN 'archive_user_memory' THEN '归档当前用户指定的长期记忆。'
    WHEN 'delete_user_memory' THEN '逻辑删除当前用户指定的长期记忆，并写入后续清理事件。'
    WHEN 'list_user_memories' THEN '查询当前用户全部有效的长期记忆。'
    ELSE LEFT(btrim(description), 160)
END
WHERE summary IS NULL OR btrim(summary) = '';

ALTER TABLE lc_tools
    ALTER COLUMN summary SET NOT NULL;

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1
        FROM pg_constraint
        WHERE conname = 'ck_lc_tools_summary_nonblank'
          AND conrelid = 'lc_tools'::regclass
    ) THEN
        ALTER TABLE lc_tools
            ADD CONSTRAINT ck_lc_tools_summary_nonblank
            CHECK (btrim(summary) <> '');
    END IF;
END;
$$;

COMMENT ON COLUMN lc_tools.summary IS '工具简短摘要，用于第一级工具搜索结果展示；不替代完整工具说明。';
