# 向量检索与索引同步架构

> 本文是当前向量基础设施专题设计。上下文分类与运行时流程见 [上下文管理](context-management.md)；决策见 [ADR-008](../adr/ADR-008-transactional-outbox.md) 和 [ADR-010](../adr/ADR-010-qdrant.md)。

## 1. 技术基线

- Qdrant 是统一向量检索基础设施；项目自建 Collection 统一使用 `ls_` 前缀。
- Embedding 使用本地 Ollama `qwen3-embedding:4b`。
- 业务层依赖 `langchain_core.embeddings.Embeddings` 抽象，通过 Provider 工厂创建实现，避免业务代码依赖 Ollama 具体接口。
- 使用 Dense Vector，2560 维，Cosine 距离。更换 Embedding 模型时必须评估向量空间兼容性，不能仅依据维度相同判断兼容。
- PostgreSQL 是业务正文、元数据和索引事件的权威来源；Qdrant 是可重建的语义检索索引。

## 2. Collection 规划

当前仅规划两个 Collection：

| Collection | 内容 | PostgreSQL 权威数据 |
|---|---|---|
| `ls_user_memories` | 用户长期记忆，重要决策作为记忆类型 | 记忆正文、类型、用户归属、来源、版本和有效状态 |
| `ls_knowledge_chunks` | 知识库文档切片 | Chunk 正文、文档版本、原文定位及权限元数据 |

以下内容不建立向量 Collection：
- 会话原始历史：由 LangGraph Checkpointer 保存，按会话恢复和筛选。
- 会话摘要：按 Conversation 标识在 PostgreSQL 精确读取。
- 业务上下文：通过领域 Service 查询权威业务表。
- 当前任务上下文：由 LangGraph 运行时 State 管理。

## 3. PostgreSQL 与 Qdrant 数据职责

- PostgreSQL 保存记忆正文、知识 Chunk 正文及完整业务元数据。
- Qdrant 保存向量和必要检索 Payload，不作为唯一正文来源。
- 向量检索返回业务标识后，应用回查 PostgreSQL 获取正文，并执行用户归属、权限、有效状态、版本和来源校验。
- Payload 过滤用于缩小检索范围，不是唯一权限边界。
- Qdrant 索引可以从 PostgreSQL 权威数据重建；索引缺失或损坏不能导致业务正文丢失。

具体 Payload 字段、Point ID 规则和索引参数在数据模型与实现专题确定。

## 4. Transactional Outbox 与 Worker

PostgreSQL 与 Qdrant 不组成分布式事务。需要向量化的记忆和知识 Chunk，其业务数据与 Outbox 事件必须在同一个 PostgreSQL 事务中写入。

处理流程：

```text
领域 Service
   │
   ├─ 写入/更新 PostgreSQL 权威数据
   └─ 同事务写入 Outbox 事件
             │
             ▼
       独立 Worker 领取事件
             │
             ▼
     读取 PostgreSQL 当前版本
             │
             ▼
       Embedding → Qdrant
             │
             ▼
       更新事件处理状态
```

工程约束：
1. API 与 Worker 共用项目代码和 Docker Image，但作为独立进程启动，独立管理资源生命周期。
2. Worker 使用 `SELECT ... FOR UPDATE SKIP LOCKED` 领取事件；领取事务快速提交，外部 Embedding / Qdrant 调用期间不持有数据库行锁。
3. 事件状态包括 `pending`、`processing`、`completed`、`failed`、`superseded`。
4. 使用租约、续租和唯一 `lease_token` 管理处理权；事件状态更新必须校验令牌。
5. 临时错误采用带随机抖动的指数退避，最多尝试 8 次；达到上限后进入 `failed`，保留错误信息等待人工处理。
6. 同一业务对象按版本顺序处理；失败事件默认阻塞该对象后续版本，核验 PostgreSQL 当前版本后才可标记旧事件为 `superseded`。
7. 使用稳定 Point ID 保证重复操作幂等；Worker 以 PostgreSQL 当前状态为准，避免过期事件覆盖新版本。
8. 租约不能为 Qdrant 外部写入提供原子 fencing。对迟到写入等竞态，通过版本核验、索引对账和重建最终收敛。
9. 不引入 Celery、Kafka 或 Redis 作为消息中间件。

会话摘要不向量化，因此不产生摘要索引事件。会话摘要的持久化与版本管理由摘要专题设计，不能机械套用 Qdrant 索引流程。

## 5. 知识检索链路

知识资料基础链路：

```text
原始资料导入
   → 文档解析与结构识别
   → Chunk 切分、元数据及原文定位
   → PostgreSQL 持久化
   → Outbox / Worker 生成 Embedding 并写入 Qdrant
   → Dense Retrieval
   → PostgreSQL 回查及权限校验
   → 返回内容与原文来源
```

第一阶段先实现基础 Dense Retrieval 和来源追溯。关键词检索、混合检索、RRF 和 Cross-Encoder Reranking 根据实际质量和性能评估后决定，不作为当前前置要求。Agentic RAG、RAPTOR、GraphRAG 不属于当前实施前置范围。

## 6. 部署与实现状态

- 开发环境计划通过 Docker Compose 部署 Qdrant；生产环境独立部署，与应用服务分离。
- 开发和生产环境均配置持久化存储；连接地址和 API Key 通过环境变量管理。
- Qdrant 部署、Embedding Provider、Collection、数据表、Outbox 表及 Worker 均为设计已确认，尚未实现或验证。
