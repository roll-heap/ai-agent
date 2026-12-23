# ADR-010：采用 Qdrant 作为统一向量检索基础设施

- **状态：** 已确认。
- **背景：** 上下文管理与知识库需要语义向量检索，同时必须保留 PostgreSQL 权威数据源和可重建索引能力。
- **决策：** 采用一个 Qdrant 实例作为统一向量检索基础设施。当前只规划两个 Collection：`lc_user_memories` 和 `lc_knowledge_chunks`。项目自建 Collection 统一使用 `lc_` 前缀。

## 决策细节

1. **部署：** 开发环境使用 Docker Compose 部署 Qdrant；生产环境独立部署，与应用服务分离。均配置持久化存储；连接地址和 API Key 通过环境变量管理。
2. **Embedding：** 使用本地 Ollama `qwen3-embedding:4b`；业务层依赖 `langchain_core.embeddings.Embeddings` 抽象，通过 Provider 工厂创建实现。
3. **向量配置：** Dense Vector，2560 维，Cosine 距离。切换 Embedding 模型时必须评估向量空间兼容性，必要时重建索引。
4. **Collection：**
   - `lc_user_memories`：用户长期记忆，重要决策作为记忆类型统一管理。
   - `lc_knowledge_chunks`：知识库文档切片。
5. **不建立向量索引的对象：** 会话原始历史由 LangGraph Checkpointer 管理；会话摘要按 Conversation 标识从 PostgreSQL 精确读取；业务上下文由领域 Service 查询；当前任务上下文由 LangGraph 运行时管理。
6. **数据职责：** PostgreSQL 保存记忆与知识 Chunk 正文及业务元数据；Qdrant 保存向量和必要检索 Payload。向量检索返回业务标识后回查 PostgreSQL 获取正文。
7. **权限边界：** Qdrant Payload 包含必要的用户和业务过滤字段，但 Payload 过滤不是唯一权限边界；检索结果必须回查并校验 PostgreSQL 中的用户归属和业务权限。
8. **一致性：** PostgreSQL 是权威数据源，Qdrant 是可重建索引。通过 PostgreSQL Transactional Outbox 和独立 Worker 同步索引，不假设 PostgreSQL 与 Qdrant 存在分布式事务。

## 实施边界

本 ADR 只确认向量基础设施与 Collection 职责，不定义当前实现进度。Qdrant 部署、Embedding Provider、Collection、数据表和索引同步的实现及验证状态统一见[实施状态](../implementation/IMPLEMENTATION_STATUS.md)。字段、Payload、Point ID 和索引参数由专题设计确定。

## 关联文档

- [上下文管理架构](../design/context-management.md)
- [向量索引与同步架构](../design/vector-indexing.md)
- [ADR-008：Transactional Outbox 与独立 Worker](ADR-008-transactional-outbox.md)
- [实施状态](../implementation/IMPLEMENTATION_STATUS.md)
