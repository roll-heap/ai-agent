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


### 3.1 用户长期记忆数据模型

用户长期记忆采用“记忆主表 + 不可变历史版本表”的双表结构。主表表示一条独立记忆及其当前状态，版本表保存该记忆每次创建和修改后的完整内容。

**1. `lc_user_memories`：记忆主表**

| 字段 | 建议类型 | 约束与说明 |
|---|---|---|
| `id` | UUID | 主键 |
| `user_id` | UUID | 用户归属；所有读写必须校验 |
| `memory_type` | VARCHAR(32) | 记忆分类，例如背景、偏好、目标、学习特点、重要决策 |
| `memory_key` | VARCHAR(128) | 记忆业务键，用于识别同一主题的记忆 |
| `current_version` | INTEGER | 当前有效版本号 |
| `current_version_id` | UUID | 当前有效版本记录 ID |
| `status` | VARCHAR(20) | `active`、`superseded` 或 `archived` |
| `importance` | SMALLINT | 重要程度 |
| `expires_at` | TIMESTAMPTZ | 可选的失效时间 |
| `created_at` | TIMESTAMPTZ | 创建时间 |
| `updated_at` | TIMESTAMPTZ | 最近更新时间 |

**2. `lc_user_memory_versions`：记忆历史版本表**

| 字段 | 建议类型 | 约束与说明 |
|---|---|---|
| `id` | UUID | 主键 |
| `memory_id` | UUID | 对应记忆主表 ID；普通 ID，不声明数据库外键 |
| `version` | INTEGER | 版本号；与 `memory_id` 组成唯一约束 |
| `memory_content` | JSONB | 结构化记忆正文 |
| `source_type` | VARCHAR(32) | `explicit`、`inferred` 或 `system` |
| `source_conversation_id` | UUID | 可空；来源会话标识 |
| `source_message_id` | VARCHAR(128) | 可空；来源消息标识 |
| `confidence` | NUMERIC(4,3) | 置信度 |
| `evidence` | JSONB | 支撑该记忆的证据和来源说明 |
| `change_reason` | VARCHAR(32) | 本次版本变化原因 |
| `created_at` | TIMESTAMPTZ | 版本创建时间 |

唯一约束：`(memory_id, version)`。版本记录创建后不可原地覆盖。

**3. 记忆正文结构**

`memory_content` 使用 JSONB，建议以结构化关系为基础：

- `subject`：记忆主体；
- `predicate`：主体与客体之间的关系；
- `object`：关系指向的值或对象；
- `description`：便于理解和检索的自然语言描述；
- `validity.from` / `validity.to`：记忆在业务语义上的有效时间范围。

不同 `memory_type` 可以增加专属扩展字段，但基础语义应保持一致。记忆内容、来源证据和有效时间必须能够区分，不能把模型生成的描述直接当作已验证事实。

**4. 记忆来源与可信度规则**

| `source_type` | 含义 | 处理规则 |
|---|---|---|
| `explicit` | 用户明确要求记住，或用户明确确认的内容 | 可作为明确表达的用户信息保存；仍需记录来源 |
| `inferred` | Agent 根据对话内容推断出的信息 | 必须经过可信度判断和记忆策略审核；不得仅因模型生成就直接认定为事实 |
| `system` | 系统根据学习记录等可信业务数据生成的信息 | 必须保留可追溯的业务来源，不能伪装成用户明确表达 |

置信度用于表达证据强弱，不等于用户确认。检索和上下文注入必须结合来源类型、当前状态、用户归属和有效期判断。

**5. 版本更新与并发控制**

1. User Memory Service 根据用户归属和业务键定位记忆，读取当前版本。
2. 创建新的完整版本记录，不覆盖旧版本正文。
3. 在同一 PostgreSQL 事务中插入版本记录并更新主表当前版本指针、状态和更新时间。
4. 通过 `WHERE current_version = expected_version` 实施乐观并发控制，并检查受影响行数；冲突时重新读取并处理，不允许静默覆盖。
5. `current_version_id` 必须指向属于该 `memory_id` 的版本记录；由于不使用数据库外键，该关系由 Service 显式校验。
6. 记忆主表与版本表更新必须处于同一个业务事务；事务边界由统一数据库依赖管理。

**6. 记忆恢复、失效与彻底删除**

- 恢复历史记忆时，创建一个新的版本并将选定历史内容复制为新版本；不得回退当前版本号或将指针切回旧版本。
- 记忆失效不等于彻底删除。过期或不再适用的记忆可按策略调整有效状态，历史版本仍保留以便审计和追溯。
- 用户要求彻底删除时，必须同时处理 PostgreSQL 权威记录和 Qdrant 对应 Point；考虑通过 Outbox 异步删除，并对删除失败进行重试和索引核对。
- 所有查询、更新、失效和删除操作都必须校验 `user_id`，不得仅凭记忆 ID 操作用户数据。

**7. Qdrant 索引映射与回查**

- `ls_user_memories` 保存记忆向量及必要检索 Payload，至少能够定位 `memory_id`、版本和用户范围。
- PostgreSQL 是记忆正文、来源、状态和版本的权威来源；Qdrant 只负责语义召回。
- 检索命中后必须回查 PostgreSQL 当前记录及当前版本，校验 `user_id`、`status`、版本、有效期和来源；不得直接将 Qdrant Payload 中的记忆正文作为可信事实注入模型。
- 记忆创建、更新和删除所需的向量索引操作，通过 Transactional Outbox + 独立 Worker 同步；索引失败可重试、对账和重建。
- 稳定 Point ID、Payload 的最终字段和索引策略在 Outbox 事件模型与具体实现设计阶段进一步确定。

**8. 数据库约束**

两张表均使用 `lc_` 前缀；表和所有字段必须添加中文数据库注释。关联仅使用普通 ID，不声明数据库外键，也不使用 ORM 自动关系或级联配置。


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
