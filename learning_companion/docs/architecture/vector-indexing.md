# 向量检索与索引同步架构

> Qdrant、Embedding、Collection 和 Outbox Worker 专题设计。决策见 [ADR-008](../adr/ADR-008-transactional-outbox.md) 与 [ADR-010](../adr/ADR-010-qdrant.md)。

### 7.7 PostgreSQL 与 Qdrant 的数据职责

对话摘要、重要决策、用户长期记忆和知识切片采用 PostgreSQL + Qdrant 的分层存储：

- PostgreSQL 保存摘要正文、决策正文、用户长期记忆正文、知识切片正文及业务元数据，是业务事实和内容正文的权威来源。
- Qdrant 保存向量和必要检索 Payload，负责语义召回，不重复保存完整正文作为唯一数据源。
- 向量检索返回业务标识后，应用回查 PostgreSQL 获取正文，并执行用户归属和业务权限校验。
- Qdrant Payload 过滤用于缩小检索范围，不是唯一权限边界。
- 向量索引可以从 PostgreSQL 权威数据重建；索引缺失或损坏不能导致业务正文丢失。

Qdrant 使用独立 Collection 隔离不同数据类型，统一采用 `ls_` 前缀：
1. `ls_conversation_summaries`：对话摘要向量；
2. `ls_decision_memories`：重要决策向量；
3. `ls_knowledge_chunks`：知识库文档切片向量；
4. `ls_user_memories`：用户长期记忆向量。

四个 Collection 共享 Embedding 模型配置，但分别管理数据结构、生命周期、Payload 过滤字段和检索策略。用户长期记忆的 Qdrant Payload 至少需要支持业务记录关联和用户范围过滤；召回后必须回查 PostgreSQL 校验归属、有效状态、版本和来源。具体 Payload 字段由后续实现专题确定。当前确定采用 Dense Vector、2560 维、Cosine 距离；Embedding 模型为本地 Ollama 的 `qwen3-embedding:4b`。更换 Embedding 模型时，即使向量维度相同，也必须评估向量空间兼容性，必要时重建索引。

### 7.8 向量索引同步与 Outbox Worker

PostgreSQL 与 Qdrant 不组成分布式事务。业务数据写入和索引事件必须通过 Transactional Outbox 协调：

1. Service 在同一个 PostgreSQL 事务中写入摘要、决策、用户长期记忆或知识切片正文及对应 Outbox 事件。
2. 独立 Worker 消费 Outbox 事件，读取 PostgreSQL 当前正文和状态，调用 Embedding Provider 并更新或移除对应 Qdrant Point。
3. 成功后更新事件状态；失败时按重试策略再次执行，必要时进入人工处理。
4. 使用稳定 Point ID、业务对象版本和索引对账/重建机制保证最终收敛。
5. API 与 Worker 使用同一项目代码和 Docker Image，但作为独立进程启动和管理资源。

用户长期记忆由 User Memory Service 统一管理创建、更新、检索和失效。记忆更新采用追加版本：新版本成为当前有效版本，旧版本标记为 `superseded`；主动失效标记为 `invalidated`。Outbox Worker 必须以 PostgreSQL 最新状态为准同步索引，避免旧版本或已失效记忆重新进入检索结果。具体数据字段和 Payload 结构留待后续专题设计。

具体事件领取、租约、重试、并发顺序及竞态约束见 ADR-008 和项目上下文文档。

## 8. 知识检索与阅读资料处理

知识管理和深度阅读共享文档解析及来源定位能力，但使用目的不同：
- 知识管理关注跨资料的知识发现、检索和关联；
- 深度阅读关注特定文档或章节的连续阅读、理解和分析。

建议的基础知识处理链路：

```text
原始资料导入
   │
   ▼
文档解析与结构识别
   │
   ▼
Chunk 切分 + 元数据 + 原文定位
   │
   ├── 原始内容与文件存储
   ├── 结构化知识管理
   └── Embedding 与检索索引
              │
              ▼
       Dense / Sparse Retrieval
              │
              ▼
       Hybrid Retrieval + RRF
              │
              ▼
       Cross-Encoder Reranking
              │
              ▼
       结果与原文来源返回
```

上述链路是目标能力设计。第一阶段先实现满足当前资料类型和规模的基础导入、切分、索引、检索和来源追踪，不要求一次性实现所有高级检索能力。Agentic RAG、RAPTOR、GraphRAG 等不作为第一阶段前置条件。

## Transactional Outbox 与 Worker 工程约束

### 4.5 Transactional Outbox 与 Worker

**设计已确认，尚未实现。** 本项目的向量索引同步采用 PostgreSQL Transactional Outbox，由独立 Worker 进程消费事件。

1. 业务 Service 在同一个 PostgreSQL 事务中写入业务数据和 Outbox 事件；两者必须同时提交或回滚。
2. API 与 Worker 共用项目代码和 Docker Image，但使用独立启动入口、独立进程和独立资源生命周期。Worker 不绑定 FastAPI lifespan。
3. Worker 独立管理 PostgreSQL Session/连接池、Qdrant Client 和 Embedding Provider；可运行多个实例，不引入 Celery、Kafka 或 Redis 作为消息中间件。
4. Worker 使用 PostgreSQL `SELECT ... FOR UPDATE SKIP LOCKED` 并发领取不同业务对象的事件。领取事务应尽快提交，不得在调用 Embedding 或 Qdrant 期间长期持有行锁。
5. 事件状态包括 `pending`、`processing`、`completed`、`failed` 和 `superseded`。事件记录应包含业务对象类型与 ID、操作类型、对象版本、尝试次数、下次可执行时间、领取者、租约到期时间、租约令牌、最近错误及时间戳。
6. Worker 通过租约和唯一 `lease_token` 管理事件处理权；处理耗时可能超过租约时应续租。更新事件状态时必须校验令牌，过期 Worker 不得覆盖新 Worker 的事件状态。
7. 临时错误采用带随机抖动的指数退避，最多尝试 8 次；达到上限后进入 `failed`，保留错误信息，等待人工处理。永久性错误可提前进入 `failed`。
8. 同一业务对象的事件按版本顺序串行处理；一个对象的失败事件不阻塞其他对象。失败事件默认阻塞该对象后续版本，直到人工重试，或经过明确的版本核验后标记为 `superseded`。不得仅因新事件到达就静默跳过旧事件。
9. Qdrant Point ID 使用稳定标识，重复操作应具备幂等性。Worker 处理前应核对 PostgreSQL 当前业务对象及版本，不能让过期事件的数据覆盖当前版本；删除事件同样必须遵循版本规则。
10. `lease_token` 只能保护 PostgreSQL 事件状态，不能为 Qdrant 外部写入提供原子 fencing。对租约失效、请求超时或迟到写入等竞态，必须通过处理前后版本核验和索引对账/重建机制最终收敛；不得宣称仅靠租约即可彻底消除外部写入乱序。
11. PostgreSQL 是业务事实和事件状态的权威来源，Qdrant 是可重建的向量索引。索引失败不得丢失业务数据或 Outbox 事件。
