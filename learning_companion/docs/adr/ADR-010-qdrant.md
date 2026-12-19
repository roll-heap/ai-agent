# ADR-010：采用 Qdrant 作为统一向量检索基础设施


- **决策：** 上下文管理与知识库共用一个 Qdrant 实例，通过独立 Collection 隔离对话摘要、重要决策、用户长期记忆和知识切片。项目自建 Collection 统一使用 `ls_` 前缀。
- **部署：** 开发环境使用 Docker Compose 部署 Qdrant；生产环境独立部署，与应用服务分离。开发和生产环境均配置持久化存储；连接地址和 API Key 等通过环境变量管理。
- **Embedding：** 使用本地 Ollama 部署的 `qwen3-embedding:4b`；业务层依赖 `langchain_core.embeddings.Embeddings` 抽象，通过 Provider 工厂创建实现，避免业务代码依赖 Ollama 具体接口。
- **向量配置：** Dense Vector，2560 维，Cosine 距离。切换 Embedding 模型时需要评估向量空间兼容性，不能仅依据维度相同判断兼容。
- **Collection：** `ls_conversation_summaries`、`ls_decision_memories`、`ls_knowledge_chunks`、`ls_user_memories` 四个独立 Collection，分别管理数据结构、生命周期和检索策略，共享当前 Embedding 模型配置。
- **数据职责：** PostgreSQL 保存摘要、决策、用户长期记忆和知识切片正文及业务元数据；Qdrant 保存向量及必要检索 Payload。向量检索返回业务标识后回查 PostgreSQL 获取正文。用户长期记忆采用 PostgreSQL + Qdrant 混合存储，由 User Memory Service 统一管理。
- **权限边界：** Qdrant Payload 包含必要的用户和业务过滤字段，但 Payload 过滤不是唯一权限边界；检索结果必须回查并校验 PostgreSQL 中的用户归属和业务权限。
- **一致性：** PostgreSQL 是权威数据源，Qdrant 是可重建索引。通过 PostgreSQL Transactional Outbox 和独立 Worker 同步索引，不假设 PostgreSQL 与 Qdrant 存在分布式事务。
- **实现状态：** 技术与架构决策已确认，部署、Embedding Provider、Collection、数据表和索引同步尚未实现或验证。工程约束见 [PROJECT_CONTEXT.md](../../PROJECT_CONTEXT.md)。
