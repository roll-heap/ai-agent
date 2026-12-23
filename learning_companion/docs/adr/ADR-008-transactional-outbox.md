# ADR-008：采用 PostgreSQL Transactional Outbox 与独立 Worker

- **状态：** 已确认。
- **决策：** 需要同步到 Qdrant 的业务数据采用 PostgreSQL Transactional Outbox；Worker 从一开始采用独立进程部署，与 API 共用项目代码和 Docker Image，但独立启动、扩缩容及管理资源生命周期。

## 原因与后果

- **原因：** PostgreSQL 与 Qdrant 不支持同一原子事务；直接在业务请求中同步外部索引会扩大事务耗时，并引入跨存储失败窗口。
- **后果：** 业务数据与 Outbox 事件必须在同一 PostgreSQL 事务中提交；独立 Worker 异步执行索引操作，并通过幂等、重试、版本顺序和对账机制实现最终一致性。
- **约束：** 不引入 Celery、Kafka 或 Redis 作为消息中间件；Qdrant 仅作为可重建索引，PostgreSQL 始终是权威数据源。

## 实施边界

Outbox 表结构、字段、约束和索引详见 [向量索引与同步架构](../design/vector-indexing.md)；用户记忆、知识资产及文档数据模型亦在该文档中定义。设计确认不代表相关功能已经实现。

## 关联文档

- [向量索引与同步架构](../design/vector-indexing.md)
- [上下文管理架构](../design/context-management.md)
- [ADR-010：Qdrant](ADR-010-qdrant.md)
