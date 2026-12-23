# 向量检索与索引同步架构

> 本文定义向量基础设施、索引同步和 Worker 处理规则。上下文分类与运行时流程见 [上下文管理](context-management.md)；实际实现状态见 [实施状态](../implementation/IMPLEMENTATION_STATUS.md)；决策见 [ADR-008](../adr/ADR-008-transactional-outbox.md) 和 [ADR-010](../adr/ADR-010-qdrant.md)。

## 1. 技术基线

- Qdrant 是统一向量检索基础设施；项目自建 Collection 统一使用 `lc_` 前缀。
- Embedding 使用本地 Ollama `qwen3-embedding:4b`。
- 业务层依赖 `langchain_core.embeddings.Embeddings` 抽象，通过 Provider 工厂创建实现，避免业务代码依赖 Ollama 具体接口。
- 使用 Dense Vector，2560 维，Cosine 距离。更换 Embedding 模型时必须评估向量空间兼容性，不能仅依据维度相同判断兼容。
- PostgreSQL 是业务正文、元数据和索引事件的权威来源；Qdrant 是可重建的语义检索索引。

## 2. Collection 规划

当前仅规划两个 Collection：

| Collection | 内容 | PostgreSQL 权威数据 |
|---|---|---|
| `lc_user_memories` | 用户长期记忆，重要决策作为记忆类型 | 记忆正文、类型、用户归属、来源、版本和有效状态 |
| `lc_knowledge_chunks` | 知识库文档切片 | Chunk 正文、文档版本、原文定位及权限元数据 |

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

Payload 字段、Point ID 规则和索引参数统一由本专题维护，具体定义见本专题第 3 节及第 4 节。


### 3.1 用户长期记忆数据模型

用户长期记忆采用“记忆主表 + 不可变历史版本表”的双表结构。主表表示一条独立记忆及其当前状态，版本表保存该记忆每次创建和修改后的完整内容。

**1. `lc_user_memories`：记忆主表**

| 字段 | 建议类型 | 约束与说明 |
|---|---|---|
| `id` | UUID | 主键 |
| `user_id` | VARCHAR(128) | 用户归属；与现有 `lc_conversations.user_id` 类型保持一致；所有读写必须校验 |
| `memory_type` | VARCHAR(32) | 记忆分类，例如背景、偏好、目标、学习特点、重要决策 |
| `memory_key` | VARCHAR(128) | 记忆业务键，用于识别同一主题的记忆；与 `user_id`、`memory_type` 组成唯一约束 |
| `current_version` | INTEGER | 当前有效版本号，必须大于 0 |
| `current_version_id` | UUID | 当前有效版本记录 ID |
| `status` | VARCHAR(20) | `active`、`archived` 或 `deleting`；仅描述整条记忆的生命周期，`deleting` 表示已阻断正常检索、等待外部索引清理 |
| `importance` | SMALLINT | 重要程度 |
| `expires_at` | TIMESTAMPTZ | 可选的失效时间 |
| `created_at` | TIMESTAMPTZ | 创建时间 |
| `updated_at` | TIMESTAMPTZ | 最近更新时间 |

**2. `lc_user_memory_versions`：记忆历史版本表**

| 字段 | 建议类型 | 约束与说明 |
|---|---|---|
| `id` | UUID | 主键 |
| `memory_id` | UUID | 对应记忆主表 ID；普通 ID，不声明数据库外键 |
| `version` | INTEGER | 版本号；必须大于 0，与 `memory_id` 组成唯一约束 |
| `memory_content` | JSONB | 结构化记忆正文 |
| `source_type` | VARCHAR(32) | `explicit`、`inferred` 或 `system` |
| `source_conversation_id` | UUID | 可空；来源会话标识 |
| `source_message_id` | TEXT | 可空；来源消息标识，不人为限制消息标识长度 |
| `confidence` | NUMERIC(4,3) | 置信度，取值范围为 0～1 |
| `evidence` | JSONB | 支撑该记忆的证据和来源说明 |
| `change_reason` | VARCHAR(32) | 本次版本变化原因 |
| `created_at` | TIMESTAMPTZ | 版本创建时间 |

唯一约束：`(memory_id, version)`。版本记录创建后不可原地覆盖；版本表不设置 `status` 字段，历史版本通过主表当前版本指针识别。记忆主表另设唯一约束 `UNIQUE (user_id, memory_type, memory_key)`。`importance` 在 DDL 中限制为 1～5。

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
5. `current_version_id` 必须指向属于该 `memory_id` 的版本记录；由于不使用数据库外键，该关系由 Service 显式校验。主表 `current_version > 0`，版本表 `version > 0`，`confidence` 必须在 0～1 之间。
6. 记忆主表与版本表更新必须处于同一个业务事务；事务生命周期遵循 [PROJECT_CONTEXT.md](../../PROJECT_CONTEXT.md) 的统一数据库事务约束。

**6. 记忆恢复、失效与彻底删除**

- 恢复历史记忆时，创建一个新的版本并将选定历史内容复制为新版本；不得回退当前版本号或将指针切回旧版本。
- 记忆失效不等于彻底删除。过期或不再适用的记忆由主表生命周期状态管理，历史版本仍保持不可变并保留以便审计和追溯；不通过版本状态标记旧版本。
- 归档记忆必须从正常语义检索结果中排除。即使其历史 Point 暂时仍存在于 Qdrant，检索命中后回查 PostgreSQL 时也必须因 `status != active` 而拒绝注入模型；归档是否触发异步 Point 清理由后续索引生命周期实现明确，不得将归档状态等同于已完成物理索引清理。
- 用户要求彻底删除时，先将记忆标记为 `deleting` 并立即阻断正常检索，在同一 PostgreSQL 事务写入 Outbox 删除事件；Worker 清理该记忆所有版本对应的 Qdrant Point，确认清理成功后再物理删除 PostgreSQL 主表和版本数据。清理失败保留权威数据并重试/人工处理，不得提前物理删除。
- 所有查询、更新、失效和删除操作都必须校验 `user_id`，不得仅凭记忆 ID 操作用户数据。

**7. Qdrant 索引映射与回查**

- `lc_user_memories` 保存记忆向量及必要检索 Payload，至少能够定位 `memory_id`、`version` 和 `user_id`。
- 每个记忆版本使用独立 Point ID：采用固定命名空间下的 UUIDv5，根据 `memory_id + version` 确定性生成。不同版本不会互相覆盖；同一版本的重复 upsert 幂等。
- PostgreSQL 是记忆正文、来源、状态和版本的权威来源；Qdrant 只负责语义召回。
- 检索命中后必须回查 PostgreSQL 当前记录及当前版本，校验 `user_id`、`status`、版本、有效期和来源；不得直接将 Qdrant Payload 中的记忆正文作为可信事实注入模型。
- 记忆创建、更新和删除所需的向量索引操作，通过 Transactional Outbox + 独立 Worker 同步；索引失败可重试、对账和重建。
- 删除记忆时，Worker 根据 PostgreSQL 保留的版本记录枚举并清理全部版本 Point。

**8. 数据库约束**

表命名、中文注释、关联字段及 ORM 约束遵循 [PROJECT_CONTEXT.md](../../PROJECT_CONTEXT.md) 的工程规范；本节仅补充记忆模型自身的字段与业务约束。



### 3.2 知识资产与文档数据模型

知识资产采用四层结构：Asset → Document → DocumentVersion → Chunk。PostgreSQL 保存完整正文、版本关系和原文定位；Qdrant 只保存向量及检索所需 Payload。

**1. `lc_knowledge_assets`：知识资产表**

| 字段 | 建议类型 | 约束与说明 |
|---|---|---|
| `id` | UUID | 主键 |
| `user_id` | VARCHAR(128) | 用户归属，与现有身份字段类型一致 |
| `title` | VARCHAR(200) | 资产标题 |
| `asset_type` | VARCHAR(32) | 资产类型；当前合法值为 `book`、`course`、`project`、`topic`，通过 CHECK 约束限制 |
| `description` | TEXT | 可空；资产说明 |
| `status` | VARCHAR(20) | `active`、`archived`、`deleting`，通过 CHECK 约束限制 |
| `created_at` | TIMESTAMPTZ | 创建时间 |
| `updated_at` | TIMESTAMPTZ | 更新时间 |

索引：`(user_id, status, updated_at)`。

**2. `lc_knowledge_documents`：知识文档表**

| 字段 | 建议类型 | 约束与说明 |
|---|---|---|
| `id` | UUID | 主键 |
| `asset_id` | UUID | 所属 Asset ID；普通 ID |
| `title` | VARCHAR(300) | 文档标题 |
| `current_version` | INTEGER | 可空；当前版本号 |
| `current_version_id` | UUID | 可空；当前文档版本 ID |
| `status` | VARCHAR(20) | `active`、`archived`、`deleting` |
| `created_at` | TIMESTAMPTZ | 创建时间 |
| `updated_at` | TIMESTAMPTZ | 更新时间 |

约束：`current_version` 与 `current_version_id` 必须同时为空或同时非空；指针必须属于当前文档，由 Service 校验。索引：`(asset_id, status, updated_at)`。

**3. `lc_knowledge_document_versions`：文档版本表**

| 字段 | 建议类型 | 约束与说明 |
|---|---|---|
| `id` | UUID | 主键 |
| `document_id` | UUID | 所属 Document ID；普通 ID |
| `version` | INTEGER | 版本号；与 `document_id` 唯一，且大于 0 |
| `original_filename` | VARCHAR(512) | 可空；原始文件名 |
| `media_type` | VARCHAR(128) | 可空；媒体类型 |
| `file_size_bytes` | BIGINT | 可空；文件大小，不得小于 0 |
| `checksum_sha256` | VARCHAR(64) | 可空；原始文件 SHA-256 |
| `storage_provider` | VARCHAR(32) | 可空；文件存储提供方 |
| `storage_key` | TEXT | 可空；文件存储定位键，与 provider 同空/同非空 |
| `source_uri` | TEXT | 可空；外部来源 URI |
| `content_origin` | VARCHAR(32) | `original`、`user_note`、`ai_generated`、`user_confirmed` |
| `processing_status` | VARCHAR(20) | `pending`、`parsing`、`chunking`、`indexing`、`ready`、`failed` |
| `parsed_structure` | JSONB | 结构化正文与目录信息；无文件笔记、AI 生成内容等正文直接存储于此，不另设正文列 |
| `pipeline_version` | VARCHAR(64) | 解析/切分处理流程版本 |
| `processing_error` | TEXT | 可空；处理失败信息 |
| `created_at` | TIMESTAMPTZ | 版本创建时间 |
| `processed_at` | TIMESTAMPTZ | 可空；处理完成时间 |

约束：唯一 `(document_id, version)`；`version > 0`；`file_size_bytes >= 0`（非空时）；`storage_provider` 与 `storage_key` 同空或同非空。`content_origin` 限定为 `original`、`user_note`、`ai_generated`、`user_confirmed`；`processing_status` 限定为 `pending`、`parsing`、`chunking`、`indexing`、`ready`、`failed`，均通过 CHECK 约束限制。原始文件相关字段仅在存在原始文件时使用；无文件内容直接存入 `parsed_structure`，其中同时承载结构化正文和目录信息，不新增独立正文列。

处理规则：源文件未变化但解析或切分策略变化时，可创建新文档版本。新版本处理期间旧版本继续可检索；只有解析、切分和向量索引均完成后才切换 Document 当前版本指针。版本状态描述处理流程，不额外使用 `superseded`；是否当前由 Document 指针决定。

**4. `lc_knowledge_chunks`：知识 Chunk 表**

| 字段 | 建议类型 | 约束与说明 |
|---|---|---|
| `id` | UUID | 主键，同时作为 Qdrant Point ID |
| `document_version_id` | UUID | 所属文档版本 ID；普通 ID |
| `chunk_index` | INTEGER | 当前版本内顺序，从 0 开始；与版本 ID 唯一 |
| `content` | TEXT | Chunk 正文 |
| `content_hash` | VARCHAR(64) | 正文内容哈希 |
| `token_count` | INTEGER | 可空；Token 数量 |
| `chunk_type` | VARCHAR(32) | Chunk 类型 |
| `heading_path` | JSONB | 标题层级路径 |
| `source_locator` | JSONB | 原文定位，如 PDF 页码、Markdown 标题、源码行号 |
| `chunk_metadata` | JSONB | 其他结构化元数据 |
| `created_at` | TIMESTAMPTZ | 创建时间 |

约束：唯一 `(document_version_id, chunk_index)`；`chunk_index >= 0`；`token_count >= 0`（非空时）。不冗余保存 `document_id`，通过文档版本回查所属文档。

**5. 归属校验、版本切换与删除**

- 所有用户数据操作沿 Asset → Document → DocumentVersion → Chunk 显式回查并校验 Asset.user_id；不使用数据库外键或 ORM 自动级联。
- 归档将资产或文档标记为 `archived`，停止正常检索但保留历史版本、Chunk 和文件；恢复后可重新启用。
- 彻底删除 Asset 时，先将 Asset 及其全部子 Document 标记为 `deleting` 并立即阻断检索；在同一事务中为每个 Document 创建一个 `knowledge.index.delete` Outbox 事件，事件仍以 Document 为聚合对象，不新增 Asset 级事件类型。
- Worker 按 Document 清理对应的全部 Qdrant Point 和原始文件。只有全部 Document 的外部清理事件成功后，才按 Chunk → DocumentVersion → Document → Asset 顺序物理删除 PostgreSQL 数据。
- 删除期间保留 PostgreSQL 权威记录和定位信息，确保 Worker 能完成清理；任何外部清理失败都不得提前物理删除。
- Qdrant 命中后回查 PostgreSQL，校验用户归属、Asset/Document 状态、Document 当前版本 ID，以及 Chunk 与 DocumentVersion 的关系；不属于当前有效版本或状态不可检索时不得注入模型。
- Chunk 数据与对应 Outbox 事件必须在同一 PostgreSQL 事务写入。

**6. 索引规划**

- Asset：`(user_id, status, updated_at)`。
- Document：`(asset_id, status, updated_at)`。
- DocumentVersion：唯一 `(document_id, version)`。
- Chunk：唯一 `(document_version_id, chunk_index)`。
- 第一阶段不额外建立全文检索、JSONB GIN 或正文索引；先采用 Qdrant Dense Retrieval，后续按实际查询与性能数据评估。

四张表的命名、中文注释和关联约束遵循 [PROJECT_CONTEXT.md](../../PROJECT_CONTEXT.md) 的工程规范；本节维护知识资产模型自身的字段与业务约束。



### 3.3 Outbox 事件数据模型

采用一张通用表 `lc_outbox_events`，统一承载用户记忆和知识 Chunk 的向量索引创建、更新与删除事件。

| 字段 | 建议类型 | 约束与说明 |
|---|---|---|
| `id` | UUID | 主键 |
| `idempotency_key` | VARCHAR(128) | 非空唯一；由业务操作生成的稳定幂等键，同一逻辑操作重试必须复用 |
| `event_type` | VARCHAR(64) | 如 `memory.index.upsert`、`memory.index.delete`、`knowledge.index.upsert`、`knowledge.index.delete` |
| `aggregate_type` | VARCHAR(64) | 聚合类型，如 memory、knowledge_document |
| `aggregate_id` | UUID | 聚合对象 ID |
| `aggregate_version` | INTEGER | 聚合版本；必须大于 0 |
| `event_payload` | JSONB | 事件所需定位信息，不复制业务正文 |
| `status` | VARCHAR(20) | `pending`、`processing`、`completed`、`failed`、`superseded` |
| `attempt_count` | INTEGER | 已尝试次数，默认 0，取值范围为 0～8 |
| `available_at` | TIMESTAMPTZ | 最早可领取时间 |
| `locked_until` | TIMESTAMPTZ | 可空；当前处理租约截止时间 |
| `lease_token` | UUID | 可空；本次处理权令牌 |
| `worker_id` | VARCHAR(128) | 可空；当前 Worker 标识 |
| `last_error` | TEXT | 可空；最近一次错误 |
| `created_at` | TIMESTAMPTZ | 创建时间 |
| `updated_at` | TIMESTAMPTZ | 更新时间 |
| `completed_at` | TIMESTAMPTZ | 可空；完成时间 |

约束与索引：
- `idempotency_key` 建立唯一约束；不对 `aggregate_type + aggregate_id + aggregate_version + event_type` 建立全局唯一约束，因为同一版本可能存在合法的重新索引、重建或删除后重建操作。
- 同一逻辑请求重试必须复用原 `idempotency_key`；新的独立重建/修复操作使用新的幂等键。业务层负责生成并持久化该键。
- `attempt_count` 必须在 0～8 之间；`aggregate_version > 0`。
- `status = processing` 时，`locked_until`、`lease_token`、`worker_id` 必须全部非空；`status != processing` 时三者必须全部为空。该组合通过 CHECK 约束保证。
- Worker 完成、失败或释放任务时清理租约字段；租约过期后重新领取会生成新的 `lease_token`，旧 Worker 的状态更新必须因令牌不匹配而被拒绝。
- 索引：`(status, available_at, created_at)`、`(aggregate_type, aggregate_id, aggregate_version)`、`(status, locked_until)`。
- 表命名、中文注释及关联约束遵循 [PROJECT_CONTEXT.md](../../PROJECT_CONTEXT.md) 的工程规范。

事件约定：
- 用户记忆事件以 Memory 为聚合对象；Payload 保存 `memory_id`、版本及操作所需标识。记忆每个版本使用独立确定性 Point ID。记忆索引创建/更新事件的 `aggregate_version` 使用对应记忆版本号；`memory.index.delete` 删除事件使用 `current_version + 1`，即当前记忆版本号加 1；记忆主表的 `current_version` 为非空字段。
- 知识索引事件以 Document 为聚合对象。索引事件的 `aggregate_version` 使用对应文档版本号，Payload 保存 `document_version_id`；Worker 回查 PostgreSQL 获取该版本的 Chunk。
- `aggregate_version` 表示同一 Document 聚合对象的 Outbox 事件顺序，不应简单等同于所有事件对应的文档内容版本号。`knowledge.index.delete` 删除事件的版本号统一取 `(current_version or 0) + 1`：已有当前版本时取当前文档版本号加 1；文档从未创建过版本（`current_version` 为空）时取 1。该规则保证删除事件版本号大于此前已发布的文档索引事件，并满足 `aggregate_version > 0`。
- 删除事件必须在权威记录仍可读取时执行。先逻辑标记 `deleting`，并在同一 PostgreSQL 事务中写入 Outbox；Worker 清理 Qdrant/文件存储并确认成功后，业务 Service 才能物理删除 PostgreSQL 权威数据。
- `event_payload` 不复制记忆或 Chunk 正文，Worker 始终回查 PostgreSQL 权威数据。
- 同一聚合对象按版本顺序处理；失败事件默认阻塞后续版本。旧事件只有在核验当前 PostgreSQL 版本及目标索引状态后才可标记 `superseded`。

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
4. 使用租约、续租和唯一 `lease_token` 管理处理权；`processing` 状态下三个租约字段必须全部非空，其他状态下全部为空；事件状态更新必须校验令牌，完成、失败或释放时清理租约字段。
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

## 0. 文档属性与验收边界

- **文档类型**：目标技术设计，定义 PostgreSQL、Outbox、Worker、Embedding 与 Qdrant 的协作规则。
- **权威边界**：PostgreSQL 保存业务权威数据；Qdrant 只保存可重建索引；当前实现状态以[实施状态](../implementation/IMPLEMENTATION_STATUS.md)为准。
- **设计验收条件**：
  1. 业务数据与 Outbox 事件在同一 PostgreSQL 事务提交或回滚。
  2. Worker 具备并发安全的事件领取、租约、重试、失败处置和可恢复状态迁移。
  3. 重复投递、乱序事件和旧版本事件不会覆盖较新索引状态。
  4. 删除、归档、过期和权限变化能够阻止无效数据进入检索结果；检索命中后回查 PostgreSQL。
  5. 支持从 PostgreSQL 权威数据重建 Qdrant 索引，并通过集成测试验证故障恢复与最终一致性。
- **变更维护**：可执行 DDL 只维护在 `sql/`；架构决策维护在 ADR；实际实现与验证只维护在实施状态文档。

## 6. DDL 文件与部署约定

- 九张上下文管理及向量索引相关表的完整 PostgreSQL DDL 统一保存在 `learning_companion/sql/004_create_conversation_summaries.sql` 至 `007_create_outbox_events.sql`；该目录是可执行 DDL 的唯一权威来源。
- 本专题文档只维护数据模型、索引同步和业务处理规则，不重复维护完整 DDL。

- 开发环境计划通过 Docker Compose 部署 Qdrant；生产环境独立部署，与应用服务分离。
- 开发和生产环境均配置持久化存储；连接地址和 API Key 通过环境变量管理。
- 数据库结构、Qdrant 部署、Embedding Provider、Worker 和事件消费的实际实现与验证状态统一见 [实施状态](../implementation/IMPLEMENTATION_STATUS.md)。
