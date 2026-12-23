# ADR-011：上下文管理总体架构

- **状态：** 总体架构已由用户确认；相关数据模型及部分持久化能力已实现，完整上下文管理链路尚未完成。具体实现、提交和验证状态以 [实施状态](../implementation/IMPLEMENTATION_STATUS.md) 为准。
- **背景：** 工程需要在保留原始会话历史的基础上，按当前任务组织会话摘要、用户长期记忆、知识资料、业务事实和运行时信息，并满足企业级的数据权威性、安全、隔离、一致性和可恢复要求。
- **决策：** 上下文管理以六类上下文为基础，由 Context Builder 在每次 LLM 调用前构建模型输入；Checkpointer 保存完整原始 State，PostgreSQL 保存权威业务数据，Qdrant 只索引需要语义召回的用户长期记忆和知识 Chunk。

## 已确认的架构决策

1. **上下文分类：** 会话工作记忆、会话摘要、用户长期记忆、知识上下文、业务上下文、当前任务上下文。
2. **会话工作记忆：** 继续使用 LangGraph Checkpointer 保存完整原始消息和工作流 State；不另建短期记忆表或向量索引。
3. **会话摘要：** 按 Conversation 独立维护，存储在 PostgreSQL；采用增量摘要和全量校准；不建立摘要向量 Collection。
4. **用户长期记忆：** 由 User Memory Service 统一管理；重要决策作为记忆类型；PostgreSQL 保存权威正文和元数据，Qdrant 负责语义召回。
5. **知识上下文：** 知识文档解析、Chunk、原文定位和来源信息以 PostgreSQL 为权威存储，Qdrant 提供 Dense Retrieval。
6. **业务上下文：** 学习目标、计划和进度等事实通过领域 Service 查询，不以摘要或向量检索替代。
7. **当前任务上下文：** 由 LangGraph 运行时 State 承载，不无节制地写入原始消息历史。
8. **Context Builder：** 每次 LLM 调用前重建模型输入，负责选择上下文来源、协调检索、复用有效结果、权限与来源校验，并交由 Token Budget Manager 控制预算和裁剪。
9. **检索策略：** 首次调用前按需准备上下文；工具结果后结合最新 State 重建输入；只有出现信息缺口才补充检索，不无条件重复检索。
10. **Token 管理：** 先预留输出空间，再为 System Prompt、工具定义、本轮用户消息、近期消息、摘要和按需检索内容分配预算；裁剪必须保持工具调用链完整。
11. **向量基础设施：** 保留 Qdrant、Ollama `qwen3-embedding:4b`、Dense Vector 2560 维、Cosine 距离和 `lc_` 前缀。当前 Collection 仅为 `lc_user_memories`、`lc_knowledge_chunks`。
12. **一致性：** PostgreSQL 为权威数据源，Qdrant 为可重建索引；需要向量化的数据通过 Transactional Outbox 与独立 Worker 同步。
13. **安全：** 所有检索结果在注入模型前执行用户归属、权限、有效状态、版本和来源校验；检索内容视为不可信输入。
14. **Agent 范围：** 当前按单 Agent 实施，不引入 Multi-Agent 协作框架；未来扩展须由明确业务需求驱动并单独评审。

## 设计与实施边界

- 本 ADR 确认总体架构，不代表数据表、字段、索引、服务接口、Graph 节点或业务功能已经实现。
- 数据模型、摘要与记忆生命周期接口、检索策略参数、运行时缓存、Token 预算阈值和可观测性指标在后续专题细化。
- 新建 PostgreSQL 表使用 `lc_` 前缀；所有表和字段均须添加中文注释。
- 不得把设计确认描述为代码已实现或功能已验证。

## 关联文档

- [项目上下文](../../PROJECT_CONTEXT.md)
- [系统总体架构](system-architecture.md)
- [上下文管理架构](../design/context-management.md)
- [向量索引与同步架构](../design/vector-indexing.md)
- [ADR-008：Transactional Outbox 与独立 Worker](ADR-008-transactional-outbox.md)
- [ADR-010：Qdrant](ADR-010-qdrant.md)
- [实施状态](../implementation/IMPLEMENTATION_STATUS.md)
