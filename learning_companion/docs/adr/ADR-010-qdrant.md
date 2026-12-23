# ADR-010：采用 Qdrant 作为统一向量检索基础设施

- **状态：** 已确认。

## 背景

上下文管理与知识库需要语义向量检索，同时必须保留 PostgreSQL 权威数据源和索引可重建能力。

## 决策

采用一个 Qdrant 实例作为统一向量检索基础设施。当前规划两个 Collection：`lc_user_memories` 和 `lc_knowledge_chunks`。项目自建 Collection 统一使用 `lc_` 前缀。

## 原因与后果

- **原因：** 统一向量检索基础设施，避免用户记忆和知识检索各自引入不同向量数据库。
- **后果：** 用户长期记忆与知识 Chunk 共用 Qdrant 基础设施，但使用独立 Collection；业务正文和元数据留在 PostgreSQL，检索命中后必须回查并执行用户归属、权限、版本和有效状态校验。
- **约束：** Qdrant Payload 过滤不能替代服务端权限校验；更换 Embedding 模型时必须评估向量空间兼容性。

## 实施边界

Embedding Provider、向量维度与距离度量、Collection 映射、Payload 和 Point ID 规则由[向量索引与同步架构](../design/vector-indexing.md)维护。本 ADR 不维护当前实现进度；实现和验证状态见[实施状态](../implementation/IMPLEMENTATION_STATUS.md)。

## 关联文档

- [上下文管理架构](../design/context-management.md)
- [向量索引与同步架构](../design/vector-indexing.md)
- [ADR-008：Transactional Outbox 与独立 Worker](ADR-008-transactional-outbox.md)
