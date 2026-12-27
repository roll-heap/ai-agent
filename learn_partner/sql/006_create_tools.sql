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
