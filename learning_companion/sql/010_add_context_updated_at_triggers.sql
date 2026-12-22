-- ============================================================
-- 为用户记忆、会话摘要、知识库及 Outbox 主表补充公共更新时间触发器
--
-- 依赖：
--   001_create_conversations.sql
--
-- 复用公共函数：
--   update_updated_at()
--
-- 说明：
--   1. 仅为具有 updated_at 字段的可变主表创建触发器。
--   2. 历史版本表和知识 Chunk 表保持不可变，不创建更新时间触发器。
--   3. 使用条件判断，支持重复执行。
-- ============================================================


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


-- ============================================================
-- 5. Outbox 事件表
-- ============================================================

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1
        FROM pg_trigger
        WHERE tgname = 'trg_lc_outbox_events_updated_at'
          AND tgrelid = 'lc_outbox_events'::regclass
          AND NOT tgisinternal
    ) THEN
        EXECUTE '
            CREATE TRIGGER trg_lc_outbox_events_updated_at
            BEFORE UPDATE ON lc_outbox_events
            FOR EACH ROW
            EXECUTE FUNCTION update_updated_at()
        ';
    END IF;
END;
$$;
