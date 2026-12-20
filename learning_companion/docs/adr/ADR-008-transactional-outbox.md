# ADR-008：采用 PostgreSQL Transactional Outbox 与独立 Worker

- **状态：** 已确认；尚未实现或验证。
- **决策：** 需要同步到 Qdrant 的业务数据采用 PostgreSQL Transactional Outbox；Worker 从一开始采用独立进程部署，与 API 共用项目代码和 Docker Image，但独立启动、扩缩容及管理资源生命周期。

## 决策细节

1. **事件原子性：** 需要向量化的业务数据与 Outbox 事件在同一个 PostgreSQL 事务中写入，确保业务提交与待同步事件一致。
2. **适用对象：** 当前适用于用户长期记忆和知识库 Chunk 的向量索引同步。会话摘要不向量化，不产生 Qdrant 索引事件；其他对象须经架构评审后纳入。
3. **并发领取：** Worker 使用 `SELECT ... FOR UPDATE SKIP LOCKED` 领取事件；领取事务快速提交，外部 Embedding / Qdrant 调用不持有数据库行锁。
4. **租约与处理权：** 通过 `locked_until` 租约、续租和唯一 `lease_token` 管理处理权；事件状态更新必须校验令牌。租约不能单独为外部 Qdrant 写入提供原子 fencing。
5. **重试与终态：** 临时错误采用带随机抖动的指数退避，最多尝试 8 次；失败事件进入 `failed`。事件状态包括 `pending`、`processing`、`completed`、`failed`、`superseded`。
6. **同对象顺序：** 同一业务对象的事件按版本串行处理。失败事件默认阻塞该对象后续版本；允许人工重试，或在核验 PostgreSQL 当前版本后明确标记为 `superseded`，其他业务对象不受阻塞。
7. **幂等与版本：** 使用稳定 Qdrant Point ID，并以 PostgreSQL 当前业务数据和版本为准，避免过期事件覆盖新版本。用户记忆 Point ID 按 `memory_id + version` 通过固定命名空间 UUIDv5 确定性生成，不同版本互相隔离。Outbox 使用独立 `idempotency_key` 唯一约束，不对聚合对象、版本和事件类型做过窄的全局唯一约束；同一逻辑操作重试复用幂等键，独立重建操作使用新键。租约过期与外部请求迟到可能产生写入竞态，需通过版本核验及索引对账/重建最终收敛。
8. **基础设施边界：** PostgreSQL 是业务事实和事件状态的权威来源，Qdrant 是可重建索引；不额外引入 Celery、Kafka 或 Redis 作为消息中间件。
9. **权限：** Qdrant Payload 过滤不是唯一权限边界；检索结果必须回查 PostgreSQL 校验用户归属和业务权限。
10. **删除流程：** 记忆和知识资产/文档采用“逻辑删除 → Outbox 清理外部索引/文件 → 确认成功后物理删除 PostgreSQL”的顺序。逻辑删除后立即阻断正常检索；清理完成前保留 PostgreSQL 权威记录及版本/定位信息，保证 Worker 能执行清理。

## 实施边界

Outbox 表结构、字段、约束和索引详见 [向量索引与同步架构](../architecture/vector-indexing.md)；用户记忆、知识资产及文档数据模型亦在该文档中定义。设计确认不代表相关功能已经实现。

## 关联文档

- [向量索引与同步架构](../architecture/vector-indexing.md)
- [上下文管理架构](../architecture/context-management.md)
- [ADR-010：Qdrant](ADR-010-qdrant.md)
