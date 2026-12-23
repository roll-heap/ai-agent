# ADR-008：采用 PostgreSQL Transactional Outbox 与独立 Worker

- **状态：** 决策已确认；Outbox 事件生产部分已实现，事件消费与独立 Worker 尚未实现。具体实现、提交和验证状态以 [实施状态](../implementation/IMPLEMENTATION_STATUS.md) 为准。
- **决策：** 需要同步到 Qdrant 的业务数据采用 PostgreSQL Transactional Outbox；Worker 从一开始采用独立进程部署，与 API 共用项目代码和 Docker Image，但独立启动、扩缩容及管理资源生命周期。

## 决策细节

1. **事件原子性：** 需要向量化的业务数据与 Outbox 事件在同一个 PostgreSQL 事务中写入，确保业务提交与待同步事件一致。
2. **适用对象：** 当前适用于用户长期记忆和知识库 Chunk 的向量索引同步。会话摘要不向量化，不产生 Qdrant 索引事件；其他对象须经架构评审后纳入。
3. **并发领取：** Worker 使用 `SELECT ... FOR UPDATE SKIP LOCKED` 领取事件；领取事务快速提交，外部 Embedding / Qdrant 调用不持有数据库行锁。
4. **租约与处理权：** 通过 `locked_until` 租约、续租和唯一 `lease_token` 管理处理权；`processing` 状态下 `locked_until`、`lease_token`、`worker_id` 必须全部非空，其他状态下三者必须全部为空。Worker 完成、失败或释放任务时清理租约字段；租约过期后重新领取生成新令牌，旧 Worker 必须因令牌不匹配而无法更新事件状态。租约不能单独为外部 Qdrant 写入提供原子 fencing。
5. **重试与终态：** `attempt_count` 限制在 0～8；临时错误采用带随机抖动的指数退避，最多尝试 8 次；失败事件进入 `failed`。事件状态包括 `pending`、`processing`、`completed`、`failed`、`superseded`。
6. **同对象顺序：** 同一业务对象的事件按版本串行处理。失败事件默认阻塞该对象后续版本；允许人工重试，或在核验 PostgreSQL 当前版本后明确标记为 `superseded`，其他业务对象不受阻塞。
7. **幂等与版本：** 使用稳定 Qdrant Point ID，并以 PostgreSQL 当前业务数据和版本为准，避免过期事件覆盖新版本。用户记忆 Point ID 按 `memory_id + version` 通过固定命名空间 UUIDv5 确定性生成，不同版本互相隔离。Outbox 使用独立 `idempotency_key` 唯一约束，不对聚合对象、版本和事件类型做过窄的全局唯一约束；同一逻辑操作重试复用幂等键，独立重建操作使用新键。租约过期与外部请求迟到可能产生写入竞态，需通过版本核验及索引对账/重建最终收敛。
8. **基础设施边界：** PostgreSQL 是业务事实和事件状态的权威来源，Qdrant 是可重建索引；不额外引入 Celery、Kafka 或 Redis 作为消息中间件。
9. **权限：** Qdrant Payload 过滤不是唯一权限边界；检索结果必须回查 PostgreSQL 校验用户归属和业务权限。
10. **记忆删除流程：** 记忆采用“主表标记 `deleting` → Outbox 清理该记忆全部版本的 Qdrant Point → 确认成功后物理删除主表和版本表”的顺序。逻辑删除后立即阻断正常检索，清理完成前保留 PostgreSQL 权威记录。
11. **知识资产删除：** Asset 及其全部子 Document 标记为 `deleting`，每个 Document 创建一个 `knowledge.index.delete` Outbox 事件，沿用 Document 聚合对象，不新增 Asset 级事件。Worker 清理对应 Qdrant Point 和文件；全部事件成功后，按 Chunk → DocumentVersion → Document → Asset 顺序物理删除 PostgreSQL 数据。
12. **知识删除事件版本：** Document 的 `aggregate_version` 表示该聚合对象的 Outbox 事件顺序。知识索引事件使用对应文档版本号；`knowledge.index.delete` 事件使用 `(current_version or 0) + 1`，即当前文档版本号加 1；若 Document 从未创建过版本、`current_version` 为空，则取 1。删除事件版本因此始终大于此前已发布的文档索引事件版本，并满足 `aggregate_version > 0`。

## 实施边界

Outbox 表结构、字段、约束和索引详见 [向量索引与同步架构](../design/vector-indexing.md)；用户记忆、知识资产及文档数据模型亦在该文档中定义。设计确认不代表相关功能已经实现。

## 关联文档

- [向量索引与同步架构](../design/vector-indexing.md)
- [上下文管理架构](../design/context-management.md)
- [ADR-010：Qdrant](ADR-010-qdrant.md)
