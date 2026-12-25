-- Transactional Outbox 通用事件表
-- 业务数据与本表事件必须在同一 PostgreSQL 事务中写入。
-- Worker 按聚合版本顺序处理；失败事件默认阻塞同一聚合的后续事件。

CREATE TABLE lc_outbox_events (
    id UUID NOT NULL,
    idempotency_key VARCHAR(128) NOT NULL,
    event_type VARCHAR(64) NOT NULL,
    aggregate_type VARCHAR(64) NOT NULL,
    aggregate_id UUID NOT NULL,
    aggregate_version INTEGER NOT NULL,
    event_payload JSONB NOT NULL DEFAULT '{}'::jsonb,
    status VARCHAR(20) NOT NULL DEFAULT 'pending',
    attempt_count INTEGER NOT NULL DEFAULT 0,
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
    CONSTRAINT ck_lc_outbox_events_idempotency_nonblank CHECK (btrim(idempotency_key) <> ''),
    CONSTRAINT ck_lc_outbox_events_event_type CHECK (
        event_type IN (
            'memory.index.upsert',
            'memory.index.delete',
            'knowledge.index.upsert',
            'knowledge.index.delete'
        )
    ),
    CONSTRAINT ck_lc_outbox_events_aggregate_type CHECK (
        aggregate_type IN ('memory', 'knowledge_document')
    ),
    CONSTRAINT ck_lc_outbox_events_event_aggregate_match CHECK (
        (event_type LIKE 'memory.%' AND aggregate_type = 'memory')
        OR
        (event_type LIKE 'knowledge.%' AND aggregate_type = 'knowledge_document')
    ),
    CONSTRAINT ck_lc_outbox_events_aggregate_version CHECK (aggregate_version > 0),
    CONSTRAINT ck_lc_outbox_events_payload_object CHECK (jsonb_typeof(event_payload) = 'object'),
    CONSTRAINT ck_lc_outbox_events_status CHECK (
        status IN ('pending', 'processing', 'completed', 'failed', 'superseded')
    ),
    CONSTRAINT ck_lc_outbox_events_attempt_count CHECK (attempt_count BETWEEN 0 AND 8),
    CONSTRAINT ck_lc_outbox_events_lease_state CHECK (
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
    )
);

CREATE INDEX ix_lc_outbox_events_status_available_created
    ON lc_outbox_events (status, available_at, created_at);

CREATE INDEX ix_lc_outbox_events_aggregate_version
    ON lc_outbox_events (aggregate_type, aggregate_id, aggregate_version);

CREATE INDEX ix_lc_outbox_events_status_locked_until
    ON lc_outbox_events (status, locked_until);

COMMENT ON TABLE lc_outbox_events IS 'Transactional Outbox 事件表，用于可靠同步用户记忆和知识 Chunk 的向量索引及删除操作';
COMMENT ON COLUMN lc_outbox_events.id IS 'Outbox 事件唯一标识';
COMMENT ON COLUMN lc_outbox_events.idempotency_key IS '业务操作生成的稳定幂等键，同一逻辑操作重试必须复用';
COMMENT ON COLUMN lc_outbox_events.event_type IS '事件类型：memory 或 knowledge 的索引创建更新及删除事件';
COMMENT ON COLUMN lc_outbox_events.aggregate_type IS '聚合类型：memory 或 knowledge_document';
COMMENT ON COLUMN lc_outbox_events.aggregate_id IS '聚合对象标识';
COMMENT ON COLUMN lc_outbox_events.aggregate_version IS '聚合事件顺序版本，必须大于零';
COMMENT ON COLUMN lc_outbox_events.event_payload IS '事件定位与处理所需元数据，不复制记忆或 Chunk 正文';
COMMENT ON COLUMN lc_outbox_events.status IS '事件状态：pending、processing、completed、failed 或 superseded';
COMMENT ON COLUMN lc_outbox_events.attempt_count IS '已领取并开始执行的尝试次数，最多八次';
COMMENT ON COLUMN lc_outbox_events.available_at IS '事件最早可被 Worker 领取的时间';
COMMENT ON COLUMN lc_outbox_events.locked_until IS '当前处理租约截止时间，仅 processing 状态有值';
COMMENT ON COLUMN lc_outbox_events.lease_token IS '当前处理租约令牌，用于拒绝过期 Worker 更新事件状态';
COMMENT ON COLUMN lc_outbox_events.worker_id IS '当前领取事件的 Worker 标识，仅 processing 状态有值';
COMMENT ON COLUMN lc_outbox_events.last_error IS '最近一次处理错误信息，可为空';
COMMENT ON COLUMN lc_outbox_events.created_at IS '事件创建时间';
COMMENT ON COLUMN lc_outbox_events.updated_at IS '事件最近更新时间，由 Worker 在状态变更时维护';
COMMENT ON COLUMN lc_outbox_events.completed_at IS '事件完成时间；completed 状态写入，其他终态语义由 Worker 状态机维护';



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
