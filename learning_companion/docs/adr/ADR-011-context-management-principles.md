# ADR-011：上下文管理总体架构

- **状态：** 已确认。
- **背景：** 工程需要在保留原始会话历史的基础上，按当前任务组织会话摘要、用户长期记忆、知识资料、业务事实和运行时信息，并满足企业级的数据权威性、安全、隔离、一致性和可恢复要求。
- **决策：** 上下文管理以六类上下文为基础，由 Context Builder 在每次 LLM 调用前构建模型输入；Checkpointer 保存完整原始 State，PostgreSQL 保存权威业务数据，Qdrant 只索引需要语义召回的用户长期记忆和知识 Chunk。

## 原因与后果

- **原因：** 原始会话历史、业务事实、长期记忆和知识资料具有不同的数据权威、生命周期与检索方式，不能混为单一消息历史或统一向量索引。
- **后果：** 采用六类上下文分类，由 Context Builder 在每次模型调用前按任务构建输入；Checkpointer 保存原始会话 State，PostgreSQL 保存权威业务数据，Qdrant 只承担需要语义召回的数据索引。
- **约束：** 业务事实必须通过领域 Service 查询；检索结果注入模型前必须完成用户归属、权限、状态、版本和来源校验；当前按单 Agent 实施。

## 设计与实施边界

- 本 ADR 确认总体架构，不代表数据表、字段、索引、服务接口、Graph 节点或业务功能已经实现。
- 数据模型、摘要与记忆生命周期接口、检索策略参数、运行时缓存、Token 预算阈值和可观测性指标在后续专题细化。
- 新建 PostgreSQL 表使用 `lc_` 前缀；所有表和字段均须添加中文注释。
- 不得把设计确认描述为代码已实现或功能已验证。

## 关联文档

- [项目上下文](../../PROJECT_CONTEXT.md)
- [系统总体架构](../architecture/system-architecture.md)
- [上下文管理架构](../design/context-management.md)
- [向量索引与同步架构](../design/vector-indexing.md)
- [ADR-008：Transactional Outbox 与独立 Worker](ADR-008-transactional-outbox.md)
- [ADR-010：Qdrant](ADR-010-qdrant.md)
- [实施状态](../implementation/IMPLEMENTATION_STATUS.md)
