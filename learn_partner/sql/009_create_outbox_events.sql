-- Transactional Outbox 通用事件表
-- 统一承载用户记忆索引事件、知识文档处理事件、知识索引事件和知识删除事件。
-- 业务数据与对应 Outbox 事件必须在同一 PostgreSQL 事务中写入。
-- Worker 通过短事务领取事件，外部服务调用期间不持有 PostgreSQL 行锁。

CREATE TABLE lc_outbox_events (
    id UUID NOT NULL,
    idempotency_key VARCHAR(160) NOT NULL,
    event_type VARCHAR(64) NOT NULL,
    aggregate_type VARCHAR(64) NOT NULL,
    aggregate_id UUID NOT NULL,
    aggregate_version INTEGER NOT NULL,
    event_payload JSONB NOT NULL DEFAULT '{}'::jsonb,
    status VARCHAR(20) NOT NULL DEFAULT 'pending',
    attempt_count SMALLINT NOT NULL DEFAULT 0,
    available_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    locked_until TIMESTAMPTZ,
    lease_token UUID,
    worker_id VARCHAR(128),
    last_error TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    completed_at TIMESTAMPTZ,

    CONSTRAINT pk_lc_outbox_events PRIMARY KEY (id),
    CONSTRAINT uq_lc_outbox_events_idempotency_key UNIQUE (idempotency_key),
    CONSTRAINT ck_lc_outbox_events_idempotency_nonblank
        CHECK (btrim(idempotency_key) <> ''),
    CONSTRAINT ck_lc_outbox_events_event_type
        CHECK (event_type IN (
            'memory.index.upsert',
            'memory.index.delete',
            'knowledge.document.process',
            'knowledge.index.upsert',
            'knowledge.index.delete'
        )),
    CONSTRAINT ck_lc_outbox_events_aggregate_type
        CHECK (aggregate_type IN ('memory', 'knowledge_document')),
    CONSTRAINT ck_lc_outbox_events_event_aggregate_match
        CHECK (
            (event_type LIKE 'memory.%' AND aggregate_type = 'memory')
            OR
            (event_type LIKE 'knowledge.%' AND aggregate_type = 'knowledge_document')
        ),
    CONSTRAINT ck_lc_outbox_events_aggregate_version
        CHECK (aggregate_version > 0),
    CONSTRAINT ck_lc_outbox_events_payload_object
        CHECK (jsonb_typeof(event_payload) = 'object'),
    CONSTRAINT ck_lc_outbox_events_status
        CHECK (status IN ('pending', 'processing', 'completed', 'failed', 'superseded')),
    CONSTRAINT ck_lc_outbox_events_attempt_count
        CHECK (attempt_count BETWEEN 0 AND 8),
    CONSTRAINT ck_lc_outbox_events_lease_state
        CHECK (
            (
                status = 'processing'
                AND locked_until IS NOT NULL
                AND lease_token IS NOT NULL
                AND worker_id IS NOT NULL
                AND btrim(worker_id) <> ''
            )
            OR
            (
                status <> 'processing'
                AND locked_until IS NULL
                AND lease_token IS NULL
                AND worker_id IS NULL
            )
        ),
    CONSTRAINT ck_lc_outbox_events_completed_at
        CHECK (
            (status = 'completed' AND completed_at IS NOT NULL)
            OR
            (status <> 'completed' AND completed_at IS NULL)
        )
);

-- 按可领取状态和时间排序；部分索引避免把终态事件纳入热路径。
CREATE INDEX ix_lc_outbox_events_pending_available
    ON lc_outbox_events (available_at, created_at)
    WHERE status = 'pending';

CREATE INDEX ix_lc_outbox_events_processing_lease
    ON lc_outbox_events (locked_until)
    WHERE status = 'processing';

-- 版本顺序按事件通道分别判断；document.process 与 index.upsert 是两个独立通道。
CREATE INDEX ix_lc_outbox_events_aggregate_channel_version
    ON lc_outbox_events (aggregate_type, aggregate_id, event_type, aggregate_version, created_at)
    WHERE status IN ('pending', 'processing', 'failed');

COMMENT ON TABLE lc_outbox_events IS 'Transactional Outbox 事件表，可靠同步用户记忆和知识文档处理、向量索引及删除操作';
COMMENT ON COLUMN lc_outbox_events.id IS 'Outbox 事件唯一标识';
COMMENT ON COLUMN lc_outbox_events.idempotency_key IS '逻辑操作稳定幂等键；同一逻辑操作重试必须复用';
COMMENT ON COLUMN lc_outbox_events.event_type IS '事件类型：记忆索引 upsert/delete，知识文档 process、索引 upsert/delete';
COMMENT ON COLUMN lc_outbox_events.aggregate_type IS '聚合类型：memory 或 knowledge_document';
COMMENT ON COLUMN lc_outbox_events.aggregate_id IS '聚合对象标识；知识事件使用 document_id';
COMMENT ON COLUMN lc_outbox_events.aggregate_version IS '事件对应的业务版本；知识 process/upsert 使用文档版本号，delete 使用该文档已创建的最大版本号加一';
COMMENT ON COLUMN lc_outbox_events.event_payload IS '事件定位及处理所需元数据，不复制记忆正文、文档正文、Chunk 正文或向量';
COMMENT ON COLUMN lc_outbox_events.status IS '事件状态：pending、processing、completed、failed 或 superseded';
COMMENT ON COLUMN lc_outbox_events.attempt_count IS '已领取执行次数，范围零至八；租约过期后重新领取也计为一次尝试';
COMMENT ON COLUMN lc_outbox_events.available_at IS '事件最早可被 Worker 领取的时间，用于指数退避重试';
COMMENT ON COLUMN lc_outbox_events.locked_until IS '当前处理租约截止时间，仅 processing 状态有值';
COMMENT ON COLUMN lc_outbox_events.lease_token IS '当前处理租约令牌；状态更新和续租必须匹配当前令牌';
COMMENT ON COLUMN lc_outbox_events.worker_id IS '当前领取事件的 Worker 标识，仅 processing 状态有值';
COMMENT ON COLUMN lc_outbox_events.last_error IS '最近一次处理错误信息，可为空';
COMMENT ON COLUMN lc_outbox_events.created_at IS '事件创建时间';
COMMENT ON COLUMN lc_outbox_events.updated_at IS '事件最近更新时间，由数据库触发器维护';
COMMENT ON COLUMN lc_outbox_events.completed_at IS '事件成功完成时间，仅 completed 状态有值';

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_trigger
        WHERE tgname = 'trg_lc_outbox_events_updated_at'
          AND tgrelid = 'lc_outbox_events'::regclass
          AND NOT tgisinternal
    ) THEN
        CREATE TRIGGER trg_lc_outbox_events_updated_at
        BEFORE UPDATE ON lc_outbox_events
        FOR EACH ROW EXECUTE FUNCTION update_updated_at();
    END IF;
END;
$$;
