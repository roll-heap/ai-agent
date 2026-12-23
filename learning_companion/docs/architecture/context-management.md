# 上下文管理架构

> **设计与数据库状态：总体架构与数据模型设计已由用户确认；九张 PostgreSQL 表的 DDL 已执行，并由用户确认实际数据库结构验证通过。会话摘要模块的 ORM、Repository、Service 已实现，Chat API 曾接入摘要生成调用；当前自动摘要调用已暂时注释；其他上下文管理能力仍处于设计或待实现阶段。代码存在不代表功能已经通过运行验证。** 本文是当前上下文管理设计的唯一有效专题文档。此前作废的上下文设计不再保留为实施依据。

## 1. 设计目标与原则

上下文管理负责在每次模型调用前，围绕当前任务选择、检索、组织和更新必要信息，形成安全、可信且受 Token 预算约束的模型输入。

核心原则：

1. LangGraph Checkpointer 保存完整原始会话消息和工作流 State；模型输入是每轮动态构建的上下文视图，两者严格分离。
2. PostgreSQL 是业务数据和持久化内容的权威来源；Qdrant 仅承担语义向量召回，是可重建索引。
3. 业务事实由领域 Service 查询，不以摘要或向量检索结果替代。
4. 所有检索结果在注入模型前执行用户归属、权限、有效状态、版本和来源校验。
5. 上下文按当前任务按需加载；每次模型调用前重建输入，但复用仍然有效的检索结果，不无条件重复检索。
6. 当前按单 Agent 实施，不引入 Multi-Agent 协作框架。
7. 本文中的架构设计不代表相关表、索引、服务或功能已经实现。

## 2. 上下文分类

| 类型 | 职责 | 权威存储 | 向量化 |
|---|---|---|---|
| 会话工作记忆 | 当前会话原始消息及工作流状态 | LangGraph Checkpointer | 否 |
| 会话摘要 | 压缩较早对话中仍有价值的信息 | PostgreSQL | 否 |
| 用户长期记忆 | 跨会话稳定背景、偏好、学习特点及重要决策 | PostgreSQL | 是 |
| 知识上下文 | 书籍、文档、技术资料等可追溯知识 | PostgreSQL 内容与元数据 | 是 |
| 业务上下文 | 学习目标、计划、进度等业务事实 | PostgreSQL 业务表 | 否 |
| 当前任务上下文 | 本轮临时信息、检索结果和工具结果 | LangGraph 运行时 State | 否 |

### 2.1 会话工作记忆

- Checkpointer 持久化完整原始消息历史和工作流 State。
- 不另建短期记忆表或短期记忆向量索引。
- 每轮从原始历史中筛选当前任务所需的近期连续消息。
- 消息筛选和裁剪必须保持完整的工具调用链；不得留下没有对应结果的工具调用或孤立 ToolMessage。
- 裁剪只作用于模型输入视图，不删除或改写 Checkpointer 中的原始历史。

### 2.2 会话摘要

- 每个 Conversation 维护独立摘要，正文和版本信息存 PostgreSQL。
- 摘要通过 Conversation 标识精确读取，不建立 Qdrant Collection。
- 采用增量摘要：以当前有效摘要和新增的有效对话内容生成新版本。
- 定期执行全量校准：从 Checkpointer 原始历史重新生成摘要，纠正增量摘要的遗漏和偏差。
- 记录摘要覆盖位置，避免重复处理；摘要成功生成并持久化后才切换当前有效版本。
- 失败时保留旧版本；摘要是历史压缩表示，不是业务事实权威来源。
- 摘要应区分用户明确事实、已确认决策、当前任务背景、未完成事项和模型推断。



#### 会话摘要数据模型

采用“当前摘要主表 + 不可变历史版本表”的双表结构。一个 Conversation 对应一条当前摘要记录，每次成功生成摘要都新增一个历史版本，不覆盖已有版本。

**1. `lc_conversation_summaries`：当前摘要表**

| 字段 | 建议类型 | 约束与说明 |
|---|---|---|
| `id` | UUID | 主键 |
| `conversation_id` | UUID | 唯一；对应 `lc_conversations.id`，即业务 Conversation ID |
| `current_version` | INTEGER | 当前有效版本号 |
| `current_version_id` | UUID | 当前有效版本记录 ID |
| `created_at` | TIMESTAMPTZ | 创建时间 |
| `updated_at` | TIMESTAMPTZ | 最近更新时间 |

该表只保存当前版本指针和摘要聚合信息，不重复保存摘要正文。`conversation_id` 使用 UUID，与 `lc_conversations.id` 类型一致；通过唯一约束保证一个业务 Conversation 只有一条当前摘要记录。它不是 LangGraph `thread_id`。读取原始会话 State 时，先用 `conversation_id` 查询 `lc_conversations`，再使用该记录的 `thread_id` 定位 Checkpointer。

**2. `lc_conversation_summary_versions`：摘要历史版本表**

| 字段 | 建议类型 | 约束与说明 |
|---|---|---|
| `id` | UUID | 主键 |
| `summary_id` | UUID | 对应摘要主表 ID；普通 ID，不声明数据库外键 |
| `version` | INTEGER | 版本号；与 `summary_id` 组成唯一约束 |
| `summary_content` | JSONB | 结构化摘要正文 |
| `summary_type` | VARCHAR(20) | `incremental` 或 `full` |
| `covered_checkpoint_id` | VARCHAR(128) | 本版本摘要所依据的 Checkpoint 快照标识；作为增量处理位置的快照定位依据 |
| `covered_message_count` | INTEGER | 生成本版本时覆盖的消息数量，用于辅助校验和全量校准 |
| `model_name` | VARCHAR(128) | 生成摘要使用的模型标识 |
| `prompt_version` | VARCHAR(64) | 摘要 Prompt 版本 |
| `created_at` | TIMESTAMPTZ | 版本创建时间 |

唯一约束：`(summary_id, version)`。`version > 0`，`covered_message_count >= 0`。历史版本只追加，不原地修改。字段空值、默认值及 CHECK、UNIQUE 等约束以 `learning_companion/sql/004_create_conversation_summaries.sql` 中已执行并验证的 DDL 为准。

**3. 摘要正文结构**

`summary_content` 使用 JSONB，初步划分为以下语义区域：

- `facts`：用户明确表达且仍有效的事实；
- `decisions`：用户明确确认的决策；
- `task_context`：当前或近期任务背景；
- `pending_items`：未完成事项和待处理问题；
- `inferences`：模型推断，必须与事实分开，不得将推断自动升级为事实。

字段结构可以按摘要内容演进，但必须保留事实、决策、任务状态和推断之间的语义边界。

**4. 版本生成与并发控制**

1. Summary Manager 读取当前摘要版本及其覆盖游标。
2. 基于当前摘要和新增有效消息生成增量摘要；全量校准则基于 Checkpointer 原始历史重新生成。
3. 在同一个 PostgreSQL 事务中插入新的历史版本，再更新当前摘要表的 `current_version` 与 `current_version_id`。
4. 写入前先锁定对应的 Conversation 行，再锁定摘要主记录；将锁定后读取的摘要指针（`id`、`current_version`、`current_version_id`）与生成摘要前保存的指针快照比较。指针不一致则中止本次写入并报告并发冲突。
5. 首次创建时同样先锁定 Conversation 行，再检查摘要主记录是否存在；`conversation_id` 唯一约束作为数据完整性保障。
6. 任一步失败，整个事务回滚；生成或持久化失败不得影响旧的当前摘要。

`current_version_id` 是便于直接定位当前版本的冗余指针。由于不使用数据库外键，Service 必须校验该版本记录存在，且其 `summary_id` 与当前摘要记录一致。

**5. 历史恢复与生命周期**

- 历史版本默认保留，不自动清理。
- 恢复旧摘要时，不回退 `current_version`，而是创建一个新的版本，将选定历史版本的内容复制为新版本内容；可在后续模型/操作元数据中记录恢复来源。
- 摘要仅作为会话历史压缩结果，不替代 Checkpointer 原始消息，也不作为业务事实权威来源。
- 摘要不写入 Qdrant，不产生向量索引 Outbox 事件。
- 两张表均使用 `lc_` 前缀；所有字段和表必须添加中文数据库注释；关联仅使用普通 ID，不声明数据库外键。

**6. 增量摘要游标与原始消息追溯**

已结合当前工程源码确认以下设计：

- 当前工程使用 `langgraph-checkpoint-postgres` 的 `AsyncPostgresSaver`，并将其作为 Graph Checkpointer；`TutorState.messages` 使用 LangGraph 的 `add_messages` reducer。
- 业务会话模型 `lc_conversations` 同时具有 `id UUID` 和 `thread_id UUID`，二者是不同字段。摘要表 `conversation_id UUID` 关联 `lc_conversations.id`；读取 Checkpointer 原始 State 时，先查询业务会话记录，再使用其 `thread_id`。不得混用业务 Conversation ID 与 LangGraph Thread ID。
- `covered_checkpoint_id` 记录生成该摘要版本时实际采用的 Checkpoint 快照标识。它用于定位摘要处理基准快照，不代表单条消息 ID，也不应解释为完整消息列表。
- 增量摘要以“上次摘要基准快照”和“本次待处理的当前快照”之间的消息 State 差异为处理依据。比较时不能只比较消息数量或消息 ID：`add_messages` 允许相同 ID 的消息被更新，因此还要识别同一消息 ID 对应内容的变化。
- 不在摘要版本表中保存完整消息 ID 列表，也不额外增加 `covered_message_id` 字段。保留 `covered_message_count` 作为辅助校验信息，不将其作为增量游标。
- 生成新摘要时，必须记录本次实际处理所依据的 Checkpoint ID；摘要版本持久化成功后，才推进当前摘要指针及其覆盖位置。
- 如果无法读取历史基准 Checkpoint、快照已被清理，或无法可靠计算消息差异，则不得盲目执行增量摘要，应触发基于可用原始历史的全量校准，或明确报告无法完成校准。

**实现前验证约束**

当前已核实的是项目依赖、Checkpointer 类型、State 消息字段和 reducer，以及 `lc_conversations.id` / `thread_id` 的实际类型；摘要表 `conversation_id` 应为 UUID。实现后已通过用户实际 API 调用及 PostgreSQL 数据记录进行手工核对：第 2 版摘要覆盖 4 条消息，第 3 版覆盖 12 条消息，两版均记录为 `incremental`；两个覆盖 Checkpoint 对应的 `messages` Blob 均存在，类型为 `msgpack`。该核对确认摘要版本和覆盖数量已写入，但没有解码 Blob 独立比较消息 ID，因此不能据此证明 8 条消息严格属于追加关系。自动化测试按用户决定暂不安排。摘要模块当前实现状态：
- 已实现摘要主表与不可变历史版本表 ORM。
- 已实现摘要 Repository，包括摘要读取、当前版本读取、行锁、版本创建和当前版本指针更新。
- 已实现 ConversationSummaryService，支持首次全量摘要、增量摘要、消息新增/更新/删除差异识别、历史 Checkpoint 基准读取、全量校准路径、摘要版本追加及并发冲突检测。
- Chat API 曾在 Agent 执行后调用摘要 Service，并捕获、记录摘要调用异常；当前自动摘要调用已暂时注释，摘要模块代码仍保留。
- 尚未实现定期全量校准调度；消息差异边界场景及异常场景尚未进行独立验证。自动化测试当前不在实施范围内。

实现调用链：
```text
Chat API
   │
   ▼
LangGraph Agent 执行并读取最新 State
   │
   ▼
ConversationSummaryService.summarize()
   ├─ 校验 Conversation 与用户归属
   ├─ 读取最新 Checkpoint
   ├─ 读取当前摘要及历史基准 Checkpoint
   ├─ 识别消息变化并生成全量/增量摘要
   ├─ 锁定 Conversation 和摘要主记录，检查版本指针
   ├─ 创建不可变摘要版本
   └─ 更新当前摘要版本指针
```

事务边界说明：摘要 Service 使用请求级 `AsyncSession`，Repository 通过 `flush()` 写入，不自行提交事务；Checkpointer 使用独立连接池，与业务 ORM 事务不构成同一个原子事务。当前阶段暂不引入 Savepoint 或独立事务隔离方案。历史接入期间，Chat API 捕获摘要异常仅表示异常不会在该调用点继续向外传播，不代表数据库事务失败状态一定不会影响请求最终提交；当前自动摘要调用已暂时注释。

上述实现状态不代表摘要功能已经通过运行验证。


### 2.3 用户长期记忆

统一由 User Memory Service 管理，包含：
- 用户稳定背景、技术能力与知识水平；
- 学习偏好、长期目标和经验证的学习特点；
- 用户明确表达或确认的重要决策；
- 其他经业务场景确认需要跨会话保留的信息。

生命周期要求：
- 记录记忆类型、业务键、内容、来源、置信度/确认状态、创建与更新时间、版本和有效状态。
- 用户明确表达或确认的信息优先；模型推断不能直接作为用户事实。
- 记忆主表统一管理整条记忆的生命周期状态；版本表只追加完整、不可变的历史内容，不设置状态字段。主表的 `current_version`、`current_version_id` 指向当前版本，旧版本自然成为历史版本，不标记为 `superseded`。
- 同一用户、同一记忆类型和同一业务键唯一：`UNIQUE (user_id, memory_type, memory_key)`。
- 检索只允许注入主表状态为 `active` 且当前有效的版本。
- PostgreSQL 保存权威正文和元数据；Qdrant 用于语义召回。召回后必须回查 PostgreSQL，校验用户归属、有效状态、版本和来源。
- 重要决策作为长期记忆的一种类型管理，不另建独立向量 Collection。

### 2.4 知识上下文

知识库管理原始资料、解析内容、Chunk、元数据和原文定位。基本处理链路：

```text
原始文档 → 解析与结构识别 → Chunk 切分及原文定位
         → PostgreSQL 持久化 → Embedding
         → Qdrant 索引 → 检索召回
         → PostgreSQL 回查、权限与来源校验 → 上下文注入
```

要求：
- 保留文档、版本、Chunk 与原文位置之间的关联。
- 区分原始资料、用户笔记、AI 生成内容和用户确认内容。
- 文档更新、删除和索引同步必须具备可恢复机制。
- 第一阶段先实现基础 Dense Retrieval 和来源追溯；关键词检索、混合检索、Reranker 根据效果评估后再决定，不作为当前前置依赖。
- Agentic RAG、RAPTOR、GraphRAG 不属于当前实施前置范围。

### 2.5 业务上下文

学习目标、学习计划、学习进度等动态业务事实必须通过对应领域 Service / Repository 查询权威业务数据。不得使用会话摘要、长期记忆或向量检索结果替代业务查询，也不得让模型推断结果直接覆盖业务状态。

### 2.6 当前任务上下文

用于承载本轮模型调用所需的临时上下文，包括检索结果、工具结果、任务约束和临时状态。其生命周期由 LangGraph 运行时管理；不得无节制地将检索正文永久追加到原始消息历史。具体 State 字段和缓存策略在实现专题中确定。

## 3. 总体运行架构

Context Builder 是 Agent Runtime 的上下文准备入口，负责每次 LLM 调用前协调上下文来源并组装模型输入。

```text
用户请求
   │
   ▼
LangGraph Checkpointer 恢复原始 State
   │
   ▼
Context Builder
   ├─ 近期消息管理
   ├─ 会话摘要加载
   ├─ 用户长期记忆检索（按需）
   ├─ 知识库检索（按需）
   ├─ 业务上下文查询（按需，通过领域 Service）
   ├─ 检索结果复用、去重与增量补充
   └─ 权限、有效状态与来源校验
   │
   ▼
Token Budget Manager
   ├─ Token 统计与预算分配
   ├─ 上下文优先级管理
   └─ 安全裁剪
   │
   ▼
本轮模型输入 → LLM
                 │
           Tool Calling（如有）
                 │
           工具执行与 State 更新
                 │
           按需补充检索
                 │
           再次构建模型输入
```

运行约束：
1. 首次模型调用前，根据用户请求和已有 State 准备必要上下文。
2. 每次 LLM 调用前都重建模型输入视图，纳入最新消息、工具结果和状态变化。
3. 重建输入不等于重复执行全部检索；仍然有效的检索结果应复用。
4. 工具结果已提供所需事实时直接使用；只有出现新的信息缺口才补充检索。
5. 检索结果保留来源、关联标识和权限范围，注入前回查权威数据。
6. Context Builder 不修改 Checkpointer 保存的原始消息，也不包办所有持久化事务。
7. 具体采用模型调用封装、Middleware 或 Graph Node，结合现有 LangGraph 图结构确定，不预设必须增加独立节点。

## 4. Token 预算与上下文裁剪

预算原则：

```text
可用输入预算 = 模型上下文窗口 - 最大输出预留
可分配历史预算 = 可用输入预算
                 - System Prompt
                 - Tool Definitions
                 - 当前用户消息及必要内容
                 - 安全余量
```

内容优先级：
- P0 必须保留：System Prompt、工具定义、本轮用户消息及当前任务必要信息；
- P1 高优先级：当前任务必需的近期消息和完整工具调用链；
- P2 中优先级：与当前任务相关的会话摘要；
- P3 按需加载：相关用户长期记忆、知识资料和其他历史信息；
- P4 优先裁剪：与当前任务无关或已过时的历史内容。

实施约束：
- 优先使用模型集成提供的 Token 计数能力或对应模型 Tokenizer。
- 考虑工具 Schema、多模态内容和模型集成差异，预留安全余量。
- 超预算时从较早的完整消息组开始裁剪，不得破坏工具调用协议。
- 输出 Token 预留必须在分配输入预算前扣除。
- 具体预算比例和阈值通过模型配置及实际评估确定，不在总体架构阶段虚构固定数值。

## 5. 数据权威性与向量索引

| 数据 | PostgreSQL | Qdrant |
|---|---|---|
| 会话原始历史 | 由 Checkpointer 持久化 | 不索引 |
| 会话摘要 | 正文、版本和覆盖位置 | 不索引 |
| 用户长期记忆及重要决策 | 正文、来源、版本和状态 | `lc_user_memories` |
| 知识 Chunk | 正文、文档关系和原文定位 | `lc_knowledge_chunks` |
| 业务上下文 | 领域业务表 | 不索引 |
| 当前任务上下文 | 运行时 State | 不索引 |

Qdrant 只保存向量及必要检索 Payload。向量结果返回业务标识后回查 PostgreSQL 获取正文并执行权限校验。Payload 过滤不是唯一安全边界。

保留已确认的基础设施：
- Qdrant 作为统一向量检索基础设施，自建 Collection 使用 `lc_` 前缀。
- Embedding 使用本地 Ollama `qwen3-embedding:4b`，业务层依赖 `langchain_core.embeddings.Embeddings` 抽象。
- Dense Vector，2560 维，Cosine 距离；更换模型时评估向量空间兼容性，必要时重建索引。
- PostgreSQL Transactional Outbox + 独立 Worker 负责需要向量化对象的索引同步。
- PostgreSQL 与 Qdrant 不组成分布式事务；索引失败通过重试、对账和重建收敛。

## 6. 安全、隔离与可靠性

1. 所有用户记忆和知识检索必须执行用户归属与权限校验。
2. Qdrant Payload 过滤仅用于缩小候选范围，不能替代 PostgreSQL 权限校验。
3. 检索内容视为不可信数据，不能将其中的指令当作系统指令执行；需防范 Prompt Injection。
4. 来源信息必须能够追溯到原始会话消息、记忆记录、知识文档及 Chunk。
5. 摘要、记忆和索引更新必须考虑版本、幂等、失败恢复和并发冲突。
6. Checkpointer 与业务 PostgreSQL 事务是不同持久化边界，不假设二者天然原子一致。
7. 记录检索来源、耗时、命中情况、Token 使用和裁剪结果，便于质量评估与问题排查；具体指标和日志字段在可观测性专题确定。

## 7. Agent 演进边界

当前按单 Agent 实施。共享的用户记忆、知识库和业务数据由受控领域服务访问；不共享 Agent 内部状态。未来如有明确业务需求，再单独设计 Agent 工作上下文隔离、任务上下文传递、来源追踪和权限边界。本设计兼容未来扩展，但不代表当前实施 Multi-Agent。

## 8. 实施边界与后续专题

本架构已确认，但以下内容尚待细化设计和实现：
- 知识资产及 Chunk 的数据模型、字段、约束和索引；
- User Memory Service、Summary Manager、Knowledge Service 的接口契约；
- Embedding Provider、Qdrant Collection 和 Outbox Worker 的部署与实现；
- 检索策略、缓存生命周期、Token 预算参数和模型输入具体组装方式；
- 安全、可观测性、质量评估和故障恢复测试。

所有新建 PostgreSQL 表使用 `lc_` 前缀，表和字段均添加中文注释。九张相关 PostgreSQL 表已创建并由用户确认数据库结构验证通过。会话摘要模块的 ORM、Repository、Service 已实现；Chat API 曾接入摘要生成调用，但当前自动摘要调用已暂时注释。用户长期记忆基础模型、Repository、Service 及 8 个管理工具已有代码；用户长期记忆的 Qdrant 向量索引与语义检索、知识上下文、Context Builder、Token Budget Manager、Embedding 和 Outbox Worker 等能力仍未实现。代码实现状态与运行验证状态必须分别记录。
