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
