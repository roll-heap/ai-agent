# ADR-008：采用 PostgreSQL Transactional Outbox 与独立 Worker

- **状态：** 已确认。

## 背景

业务数据保存在 PostgreSQL，向量索引保存在 Qdrant。两者不支持同一原子事务，直接在业务请求中同步外部索引会引入跨存储失败窗口。

## 决策

需要同步到 Qdrant 的业务数据采用 PostgreSQL Transactional Outbox；Worker 从一开始采用独立进程部署，与 API 共用项目代码和 Docker Image，但独立启动、扩缩容及管理资源生命周期。

## 原因与后果

- **原因：** 将业务数据提交与待处理索引事件放入同一 PostgreSQL 事务，避免业务数据成功而事件丢失。
- **后果：** 独立 Worker 异步执行索引操作，并通过幂等、重试、版本顺序和对账机制实现最终一致性。
- **约束：** PostgreSQL 始终是权威数据源，Qdrant 仅作为可重建索引；不引入 Celery、Kafka 或 Redis 作为消息中间件。

## 实施边界

Outbox 表结构、事件字段、租约、重试、顺序处理和删除流程详见[向量索引与同步架构](../design/vector-indexing.md)。本 ADR 不维护当前实现进度；实现、提交和验证状态见[实施状态](../implementation/IMPLEMENTATION_STATUS.md)。

## 关联文档

- [向量索引与同步架构](../design/vector-indexing.md)
- [上下文管理架构](../design/context-management.md)
- [ADR-010：Qdrant](ADR-010-qdrant.md)
