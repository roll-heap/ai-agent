# ADR-007：新建 PostgreSQL 表统一使用 `lc_` 前缀


- **决策：** 本项目后续新建的 PostgreSQL 表统一使用 `lc_` 前缀，表名采用小写 snake_case。
- **适用范围：** 后续新增的业务表及项目自行定义的基础设施表；现有表不因该决策而要求重命名。
- **示例：** `lc_conversation_summaries`、`lc_decision_memories`、`lc_knowledge_chunks`、`lc_vector_index_outbox`。
- **工程细则：** 见 [PROJECT_CONTEXT.md](../../PROJECT_CONTEXT.md) 的“数据库表命名规范”章节。
