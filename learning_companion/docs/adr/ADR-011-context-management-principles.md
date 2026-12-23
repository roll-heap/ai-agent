# ADR-011：上下文管理总体架构

- **状态：** 已确认。

## 背景

原始会话历史、业务事实、长期记忆和知识资料具有不同的数据权威、生命周期与检索方式，不能混为单一消息历史或统一向量索引。

## 决策

上下文管理按会话工作记忆、会话摘要、用户长期记忆、知识上下文、业务上下文和当前任务上下文六类组织，由 Context Builder 在每次 LLM 调用前按当前任务构建模型输入。

Checkpointer 保存原始会话 State，PostgreSQL 保存权威业务数据，Qdrant 只承担需要语义召回的数据索引。

## 原因与后果

- **原因：** 将不同生命周期和权威来源的数据分开管理，避免摘要、记忆或向量召回替代业务事实。
- **后果：** 模型输入按需构建并受 Token 预算约束；业务事实通过领域 Service 查询；检索结果注入模型前完成用户归属、权限、状态、版本和来源校验。
- **约束：** 当前按单 Agent 实施，不引入 Multi-Agent 协作框架。

## 实施边界

上下文分类、摘要模型、运行时构建流程、检索协调和 Token 裁剪规则由[上下文管理架构](../design/context-management.md)维护；记忆与知识向量模型、索引同步规则由[向量索引与同步架构](../design/vector-indexing.md)维护。本 ADR 不维护当前实现进度；实现、提交和验证状态见[实施状态](../implementation/IMPLEMENTATION_STATUS.md)。

## 关联文档

- [项目上下文](../../PROJECT_CONTEXT.md)
- [系统总体架构](../architecture/system-architecture.md)
- [上下文管理架构](../design/context-management.md)
- [向量索引与同步架构](../design/vector-indexing.md)
- [ADR-008：Transactional Outbox 与独立 Worker](ADR-008-transactional-outbox.md)
- [ADR-010：Qdrant](ADR-010-qdrant.md)
