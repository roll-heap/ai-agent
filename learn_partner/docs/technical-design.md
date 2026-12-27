# 技术专题设计

> 本文集中维护 Agent Runtime 的上下文管理、知识文档解析与 Chunk 切分、混合检索、工具管理与渐进式披露、向量索引与同步设计。各专题保留独立章节和职责边界；实际实现、提交与验证状态统一见 [实施状态](implementation/IMPLEMENTATION_STATUS.md)。本文描述目标设计，不代表相关能力已经实现。


---

## 上下文管理架构

> 本文定义上下文分类、运行时构建原则、Token 预算、数据权威性和安全边界。实际实现、提交和验证状态统一见 [实施状态](implementation/IMPLEMENTATION_STATUS.md)。本文是当前上下文管理设计的唯一有效专题文档；此前作废的上下文设计不再保留为实施依据。

## 文档属性与验收边界

- **文档类型**：目标技术设计，不是实现进度记录。
- **适用范围**：单 Agent 运行时的上下文分类、构建、预算、裁剪和可信数据注入。
- **当前实现状态**：只以[实施状态](implementation/IMPLEMENTATION_STATUS.md)为准；本文出现的组件或流程不代表已有代码。
- **设计验收条件**：
  1. 每类上下文明确权威数据源、生命周期和读取边界。
  2. 注入模型前执行用户归属、权限、状态、版本和来源校验。
  3. Token 预算与裁剪策略不破坏 Tool Call/ToolMessage 配对及 Checkpoint 原始历史。
  4. 上下文构建失败、检索为空或部分数据源不可用时，有明确降级行为。
  5. 通过可重复的测试验证跨用户隔离、上下文预算和数据来源追溯。
- **变更维护**：上下文目标方案变更更新本文；代码实现或验证变化只更新实施状态；总体架构决策变化同步 ADR。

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

唯一约束：`(summary_id, version)`。`version > 0`，`covered_message_count >= 0`。历史版本只追加，不原地修改。字段空值、默认值及 CHECK、UNIQUE 等约束以 `learn_partner/sql/004_create_conversation_summaries.sql` 中已执行并验证的 DDL 为准。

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
- 两张表的字段与约束以对应 SQL DDL 为准；工程统一的表命名、中文注释和关联约束遵循 [PROJECT_CONTEXT.md](../PROJECT_CONTEXT.md) 的工程约束。

**6. 增量摘要游标与原始消息追溯**

以下内容是上下文管理必须遵循的设计约束：

- Graph Checkpointer 使用 LangGraph PostgreSQL Checkpointer；消息 State 采用追加/按消息 ID 更新的语义，增量摘要必须识别消息内容变化。
- 业务 Conversation ID 与 LangGraph Thread ID 是不同标识。摘要通过业务 Conversation ID 定位，再由会话记录取得 Thread ID 读取 Checkpointer；不得混用两种标识。
- `covered_checkpoint_id` 记录生成该摘要版本时实际采用的 Checkpoint 快照标识。它用于定位摘要处理基准快照，不代表单条消息 ID，也不应解释为完整消息列表。
- 增量摘要以“上次摘要基准快照”和“本次待处理的当前快照”之间的消息 State 差异为处理依据。比较时不能只比较消息数量或消息 ID：`add_messages` 允许相同 ID 的消息被更新，因此还要识别同一消息 ID 对应内容的变化。
- 不在摘要版本表中保存完整消息 ID 列表，也不额外增加 `covered_message_id` 字段。保留 `covered_message_count` 作为辅助校验信息，不将其作为增量游标。
- 生成新摘要时，必须记录本次实际处理所依据的 Checkpoint ID；摘要版本持久化成功后，才推进当前摘要指针及其覆盖位置。
- 如果无法读取历史基准 Checkpoint、快照已被清理，或无法可靠计算消息差异，则不得盲目执行增量摘要，应触发基于可用原始历史的全量校准，或明确报告无法完成校准。

**持久化与事务边界**

摘要数据通过业务 PostgreSQL 事务持久化；Checkpointer 使用独立连接管理，与业务 ORM 事务不构成同一个原子事务。摘要版本写入与 Checkpoint 更新之间不具备跨存储原子性，设计必须保留失败检测、旧版本保护和后续校准能力。具体代码实现、启用状态及验证证据统一见[实施状态](implementation/IMPLEMENTATION_STATUS.md)。


### 2.3 用户长期记忆

用户长期记忆用于跨会话保留稳定背景、学习偏好、长期目标和经用户明确表达或确认的重要信息。记忆必须区分来源与可信度，不能将模型推断直接升级为用户事实。

上下文注入只允许使用当前用户归属正确、生命周期状态有效、未过期且指向当前版本的记忆。PostgreSQL 保存记忆正文和权威元数据，Qdrant 只负责语义召回；召回结果必须回查 PostgreSQL 完成归属、状态、版本和来源校验。

记忆数据模型、版本管理、生命周期和索引映射统一见[向量索引与同步架构](technical-design.md#向量索引与同步架构)，本节不重复维护字段级模型。

### 2.4 知识上下文

知识库采用独立的文档入库（Ingestion）与知识检索（Retrieval）流水线。当前实施优先完成文档入库：PostgreSQL 保存知识资产、文档版本、Chunk 正文和元数据；阿里云 OSS 保存原始上传文件。向量索引与知识检索属于后续阶段，本轮不实施。

**当前文档入库链路：**

原始文件 → 阿里云 OSS → PostgreSQL 文档版本与 Outbox 事件 → 独立 Document Processing Worker
→ Docling DocumentConverter → 原生 DoclingDocument → HybridChunker 结构感知切分
→ Document Processing Pipeline → KnowledgeChunk Mapper → PostgreSQL Chunk 持久化
→ 文档版本 ready 及当前版本指针切换

**后续检索能力（本轮不实施）：**

用户问题 → Query 处理（必要时改写）
→ Dense 向量检索 + Sparse / BM25 关键词检索
→ RRF 结果融合 → Reranker 重排序
→ 权限、状态和版本校验
→ Parent 上下文扩展 → 去重、上下文组装及来源返回

设计约束：

- 文档解析、结构切分、语义细分和 Chunk 映射分别定义职责，通过可版本化 Pipeline 编排，不让单一框架接管整个知识库。
- 标题用于提供层级上下文；普通段落先由 HybridChunker 结构切分，SemanticSplitter 仅在评测证明收益后局部启用；列表尽量保持项与上下文完整；表格按结构化内容独立处理；图片保留引用、说明和来源关系；代码块优先整体保留，超长时按代码结构拆分。
- 语义切分只作用于适合处理的普通文本，不对表格、图片引用和代码块无差别执行。
- Chunk 必须保留文档版本、内容类型、标题路径和原文定位；支持可选 Parent-Child 关系，但本轮不实现父子检索。
- Chunk 长度、语义切分阈值和处理参数通过模型限制、语料评测和性能测试确定，不将示例参数固化为全局常量。
- 后续检索目标保留 Dense + Sparse/BM25 混合召回、RRF 融合和 Reranker 精排的评估方向；具体实现和组件选型待检索阶段重新讨论。
- Qdrant 如在后续检索阶段采用，只承担可重建索引；检索命中后必须回查 PostgreSQL，校验用户归属、权限、资产/文档状态和当前版本。
- 文档更新采用新版本隔离构建；新版本入库完成后再切换当前版本，旧版本在切换前保持当前指针不变。
- 文档处理使用 PostgreSQL Transactional Outbox + 独立 Worker，不引入 Celery、Kafka 或 Redis 消息中间件。

详细切分策略见[文档解析与 Chunk 切分设计](#文档解析与-chunk-切分设计)，后续检索设计与向量同步规则在检索阶段单独收口。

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

向量基础设施、Embedding 参数、Collection、索引映射和 Outbox / Worker 的详细规则统一见[向量索引与同步架构](technical-design.md#向量索引与同步架构)及 [ADR-008](architecture-decisions.md#adr-008采用-postgresql-transactional-outbox-与独立-worker)、[ADR-010](architecture-decisions.md#adr-010采用-qdrant-作为统一向量检索基础设施)。本节只维护上下文数据的权威性分类和运行时使用原则。

## 6. 安全、隔离与可靠性

1. 所有用户记忆和知识检索必须执行用户归属与权限校验。
2. Qdrant Payload 过滤仅用于缩小候选范围，不能替代 PostgreSQL 权限校验。
3. 检索内容视为不可信数据，不能将其中的指令当作系统指令执行；需防范 Prompt Injection。
4. 来源信息必须能够追溯到原始会话消息、记忆记录、知识文档及 Chunk。
5. 摘要、记忆和索引更新必须考虑版本、幂等、失败恢复和并发冲突。
6. Checkpointer 与业务 PostgreSQL 事务是不同持久化边界，不假设二者天然原子一致。
7. 记录检索来源、耗时、命中情况、Token 使用和裁剪结果，便于质量评估与问题排查；具体指标和日志字段在可观测性专题确定。
8. 日志只记录排障所需的标识、类型、状态、耗时和错误分类；不得记录完整会话消息、摘要正文、长期记忆正文、来源证据、未经脱敏的工具参数或工具结果。确需采样业务内容时，必须经过明确的数据分级、脱敏和访问控制设计。

## 7. Agent 演进边界

当前按单 Agent 实施。共享的用户记忆、知识库和业务数据由受控领域服务访问；不共享 Agent 内部状态。未来如有明确业务需求，再单独设计 Agent 工作上下文隔离、任务上下文传递、来源追踪和权限边界。本设计兼容未来扩展，但不代表当前实施 Multi-Agent。

## 8. 实施边界与后续专题

本架构定义上下文分类和运行时约束。以下事项仍需结合对应专题和后续实施任务继续细化；实际实现与验证状态统一见 [实施状态](implementation/IMPLEMENTATION_STATUS.md)：
- 知识资产及 Chunk 的字段、约束、索引和生命周期细节，以向量索引专题为准；
- User Memory Service、Summary Manager、Knowledge Service 的跨领域接口契约；
- Embedding Provider、Qdrant Collection 和 Outbox Worker 的部署、运行及恢复策略；
- 检索策略、缓存生命周期、Token 预算参数和模型输入具体组装方式；
- 安全、可观测性、质量评估和故障恢复测试。

数据库表命名、中文注释和 DDL 存放规则统一见 [PROJECT_CONTEXT.md](../PROJECT_CONTEXT.md)；具体数据库结构、应用代码和运行验证状态见 [实施状态](implementation/IMPLEMENTATION_STATUS.md)。


---

## 工具管理与渐进式披露

## 文档属性与验收边界

- **文档类型**：工具动态管理与渐进式披露的目标技术设计。
- **适用范围**：Tool Catalog、Search、披露状态、Dispatcher、Executor、Handler Registry 和 LangGraph Adapter。
- **当前实现状态**：以[实施状态](implementation/IMPLEMENTATION_STATUS.md)和实际源码为准；本设计中的目标控制项不代表已经落地。
- **设计验收条件**：
  1. 未披露、已禁用、已删除或版本过期的工具不能执行。
  2. 用户身份、权限和数据库 Session 只能由服务端可信执行上下文注入，不能由模型参数指定。
  3. Schema 校验、Handler 契约和返回结果校验具有明确且一致的错误边界。
  4. 有副作用工具具备业务幂等策略；工具定义变更审计与工具调用审计分别定义。
  5. 敏感参数和结果不进入普通日志；关键调用可按请求、会话和 Tool Call 关联追踪。
  6. 通过测试覆盖越权、重复调用、超时、异常、版本变化及并发边界。
- **变更维护**：工具目标设计更新本文；代码状态和验证证据只更新实施状态；架构级决策同步 ADR。

## 1. 文档目的

本文定义 AI 学习伙伴（AI Learning Partner）的工具动态管理与渐进式披露架构，作为后续数据库设计、工具执行框架改造和工程实施的依据。

本方案的目标是将工具定义从 Agent 代码中解耦，存入 PostgreSQL，由运行时动态读取；模型不再一次性看到全部业务工具，而是通过固定入口按需搜索和调用工具。

**当前文档描述的是目标设计，不代表相关功能已经实现或验证。** V1 暂不开发后台管理页面和管理 API，工具新增、修改、启用、禁用及删除先通过 SQL 完成。

## 2. 建设目标与边界

### 2.1 建设目标

- 工具定义数据库化，支持运行时动态读取。
- 支持通过 SQL 新增、修改、启用、禁用和删除工具。
- 模型始终只看到三个固定入口：`search_tools`、`get_tool_detail` 和 `call_tool`。
- Tool Search 根据当前任务检索工具；先披露摘要，再按需披露完整工具说明和参数 Schema。
- Tool Dispatcher 统一完成工具存在性、披露资格、工具状态、版本、权限、参数和执行边界检查。
- 通过 Executor 抽象隔离工具定义与具体执行方式。
- 保留 LangGraph StateGraph，不迁移到 `create_agent`。
- 当前只实现内部工具执行能力，不引入 MCP 依赖；为未来 HTTP、MCP 等执行器保留扩展位置。

### 2.2 V1 范围

V1 包含：

- PostgreSQL 工具目录及 Repository。
- 内部工具执行器和受控 Handler Registry。
- 工具搜索、披露会话、统一 Dispatcher。
- LangGraph 适配层及三个固定模型工具入口。
- 现有业务工具向统一调度体系迁移。
- 通过 SQL 管理工具定义及其生命周期状态。

V1 不包含：

- 后台管理页面和管理 API。
- 任意 Python 代码上传、动态导入或动态执行。
- MCP Client、MCP 连接管理和 MCP 协议实现。
- HTTP 执行器的完整实现。
- 将工具定义或披露状态写入 LangGraph Checkpoint。

### 2.3 动态创建的能力边界

数据库动态创建的是**工具定义和执行配置**，不是任意新的业务代码。

V1 的内部工具必须引用代码中已注册的 Handler。管理员可以通过 SQL 创建新的工具定义、描述、Schema 和配置，并将其映射到已有 Handler；如果需要全新的内部业务逻辑，仍然需要开发并注册新的 Handler。

后续可通过受控的通用执行器（例如 HTTP Executor）承载更多纯配置型工具，使管理员无需为每个外部 API 编写专属 Handler。执行器只能使用系统预先实现并允许的能力，不得根据数据库内容执行任意代码。

## 3. 核心概念与职责

| 组件 | 职责 | 不负责的事项 |
|---|---|---|
| Tool Catalog | 提供工具定义查询接口，组织数据库中的工具目录 | 不执行工具，不负责模型检索策略 |
| Tool Repository | 负责 PostgreSQL 工具定义的只读访问 | 不承载 Agent 调度逻辑 |
| Tool Search | 根据任务检索候选工具，向模型披露匹配工具的完整定义 | 不授予工具执行权限 |
| Tool Execution Session | 保存单次 Graph invocation 内的披露状态 | 不作为长期记忆，不跨请求共享 |
| Tool Dispatcher | 校验调用并路由到对应 Executor | 不实现具体业务能力 |
| Tool Executor | 定义统一执行契约并承载具体执行方式 | 不决定模型应该选择哪个工具 |
| Handler Registry | 通过基础设施通用 Registry 和 ClassScanner，在固定包范围内发现、校验并注册受控 Handler；向 Executor 提供按 `handler_key` 获取实例的能力 | 不读取数据库中的模块路径，不执行任意代码，不持有请求级依赖 |
| LangGraph Adapter | 将固定模型工具入口接入 Search / Dispatcher，并转换消息和受控 State 更新 | 不承载领域业务逻辑 |

工具定义、检索、调度和执行必须保持职责分离。

## 4. 总体架构与调用链

```text
管理入口（V1：手动 SQL）
          |
          v
PostgreSQL Tool Catalog
          |
          v
Tool Repository / Tool Catalog
          |
          v
      Tool Search
          |
          v
     search_tools
          |
          v
      Agent / LLM
          |
          +--------------------------+
          |                          |
          v                          v
   get_tool_detail                call_tool
          |                          |
          v                          v
 Tool Catalog recheck         Tool Dispatcher
                                     |
                                     v
                               Executor Router
                                         |
                                         v
                                  Executor Router
                                         |
                         +---------------+---------------+
                         |                               |
                         v                               v
                InternalToolExecutor              Future Executors
                         |                        HTTP / MCP
                         v
                 Handler Registry
                         |
                         v
                 Business Handler
                         |
                         v
                 Domain Service
```

模型始终只绑定 `search_tools`、`get_tool_detail` 和 `call_tool` 三个固定工具。业务工具不再逐个绑定给模型，也不再将全部业务工具说明长期放入 System Prompt。

### 4.1 三个固定入口

- `search_tools(query)`：第一级，检索候选工具，只返回 `id`、`name`、`category`、`summary` 和 `keywords`。
- `get_tool_detail(tool_id)`：第二级，只允许获取本次 invocation 已通过搜索发现且版本仍有效的工具详情，返回 `id`、`name`、完整 `description`、`input_schema` 和 `version`。
- `call_tool(name, arguments)`：第三级，只允许调用本次 invocation 已完成详情披露的工具，由 Dispatcher 完成状态、版本、权限、参数和执行路由检查。

第一级搜索结果不包含完整描述、参数 Schema、执行器配置或权限配置。第二级详情披露不代表获得执行授权；最终执行权限始终由服务端校验。

System Prompt 只保留工具使用规则，例如先搜索再调用、严格遵循返回的 Schema、不得伪造工具参数、遵循业务确认约束等，不包含全部业务工具的详细定义。

## 5. 数据模型设计

### 5.1 工具定义表：`lc_tools`

PostgreSQL 表 `lc_tools` 用于保存工具元数据、参数定义和执行器配置。

| 字段 | 建议类型 | 说明 |
|---|---|---|
| id | UUID | 工具定义唯一标识 |
| name | VARCHAR(128) | 工具名称 |
| summary | TEXT | 面向模型的简短摘要，用于第一级搜索结果；不得替代完整说明 |
| description | TEXT | 面向模型的完整工具说明，包含职责、适用场景、调用约束、执行行为和返回结果 |
| category | VARCHAR(64) | 工具分类 |
| keywords | TEXT[] | 检索关键词 |
| input_schema | JSONB | 标准 JSON Schema，定义工具参数 |
| executor_type | VARCHAR(32) | 受控执行器类型 |
| executor_config | JSONB | 执行器配置 |
| required_permissions | JSONB | 所需权限标识 |
| status | VARCHAR(20) | 工具状态：active、disabled、deleted |
| version | INTEGER | 工具定义版本，每次更新自动递增 |
| timeout_seconds | INTEGER | 执行超时配置，范围 1～300 秒 |
| created_at | TIMESTAMPTZ | 创建时间 |
| updated_at | TIMESTAMPTZ | 更新时间 |

最终 DDL 应遵循项目数据库规范：表名使用 `lc_` 前缀；新增表和字段均添加中文注释；DDL 统一存放在 `learn_partner/sql/`，本专题文档不重复维护完整建表 SQL。

约束和索引至少需要考虑：

- 工具名称全局唯一；逻辑删除后仍保留唯一性，不允许创建同名新记录。
- `status` 只允许 `active`、`disabled`、`deleted`；允许通过状态更新将 `deleted` 恢复为 `active` 或 `disabled`。
- 应用运行账号不授予 `lc_tools` 的物理 `DELETE` 权限；工具删除统一通过更新 `status = 'deleted'` 实现。物理删除保护由数据库角色权限承担，不额外设置 DELETE 触发器。
- `version`、`timeout_seconds` 等字段设置合理默认值和范围约束。
- V1 的 `executor_type` 仅允许 `internal`。
- 工具定义每次更新时，`trg_lc_tools_before_update` 负责递增 `version`；更新时间复用 `001_create_conversations.sql` 中定义的公共函数 `update_updated_at()`，由 `trg_lc_tools_updated_at` 触发器维护 `updated_at`。

### 5.2 JSON Schema 是动态工具参数定义的权威来源

动态工具的参数结构保存在 `input_schema` JSONB 中，采用标准 JSON Schema（建议 Draft 2020-12）。

需要明确区分：

- **动态工具定义**：数据库 JSON Schema 是参数结构和运行时校验规则的权威来源。
- **内部 Handler**：代码仍然有自己的执行契约，负责类型转换、业务规则和领域校验。
- **Dispatcher**：先根据数据库 Schema 做通用参数校验，再将校验后的参数交给受控 Handler；Handler 和 Service 仍需执行必要的业务校验。

不能仅依赖模型提供的 Schema，也不能把数据库 Schema 当成执行代码。JSON Schema Validator 的具体 Python 库在实施阶段结合当前依赖基线确定。

Schema 必须明确处理必填字段、类型、枚举、长度和数值范围，并默认禁止未声明字段（例如使用 `additionalProperties: false`，除非工具确有扩展字段需求）。

### 5.3 description 与 Handler Docstring 的权威边界

`lc_tools.description` 是运行时向模型披露的工具说明唯一权威来源，必须完整承载原 Handler Docstring 中影响模型工具选择和参数组织的内容，包括：工具职责、适用场景、调用约束、执行行为和返回结果。不得只保留一句功能摘要。

`lc_tools.input_schema` 是模型可见参数结构和 Dispatcher 通用参数校验的权威来源，必须覆盖参数名称、类型、必填约束、字段说明、枚举、长度和范围等约束。Schema 应与 Handler 的实际参数契约核对；模型可见说明不能替代服务端校验。

迁移规则：

- 首次初始化的 `007_seed_builtin_tools.sql` 必须将现有内置工具 Docstring 的上述内容完整写入 `description`，并将参数定义写入 `input_schema`。
- 后续模型披露只读取数据库定义，不再从 Python Handler Docstring 动态生成模型描述。
- Handler Docstring 保留在 Handler 源码中，说明实现职责、依赖和实现细节；不再把它作为模型运行时定义来源。
- 业务安全约束必须由 Dispatcher、Handler 或领域 Service 强制执行，不能只依赖 `description` 提醒模型遵守。
- 修改数据库工具描述或 Schema 时，按工具定义版本管理规则递增版本，使此前披露失效。
### 5.4 执行器配置

`executor_type` 标识执行器种类，`executor_config` 保存该执行器的受控配置。

内部工具示例：

```json
{
  "handler_key": "list_learning_goals"
}
```

`handler_key` 只能引用应用启动时注册的 Handler 标识，不能存储 Python 模块路径、函数表达式或可执行代码。

未来 HTTP 执行器可以通过配置 HTTP 方法、固定目标地址或受控目标标识、参数映射、凭证引用和响应映射等信息提供通用 API 调用能力。认证凭证必须引用 Secret 管理设施，不得以明文保存在普通 JSON 配置中。

### 5.5 审计数据

工具定义变更应保留定义审计；工具调用应记录调用审计。工具定义审计当前记录数据库会话身份，不将数据库身份伪装为业务用户身份；工具调用审计应关联可信业务用户、工具 ID、工具名称和版本、调用结果、时间及请求关联标识。

工具定义审计由 `lc_tool_definition_audits` 保存创建、修改和逻辑删除前后的完整快照，数据库触发器自动记录数据库会话身份、当前执行身份、application_name、事务 ID 和发生时间。逻辑删除使用独立操作类型 `LOGICAL_DELETE`。该身份是数据库身份，不代表业务用户身份。工具调用审计至少关联可信业务用户、会话、请求、工具 ID/name/version、Executor 类型、开始与结束时间、耗时和结果状态；调用审计表的具体结构留待 Dispatcher 请求上下文、执行状态和异常分类明确后设计。参数及结果按敏感级别脱敏，不记录 Secret 或未经脱敏的敏感工具结果。

## 6. Tool Catalog 与 Repository

### 6.1 Repository

`ToolRepository` 负责工具定义的 PostgreSQL 只读访问，提供按名称或 ID 查询、按状态筛选等能力。查询使用 SQLAlchemy `populate_existing=True` 刷新当前请求 Session 中已加载的工具实体，避免同一 invocation 内搜索后发生的状态或版本变化被 ORM Identity Map 中的旧对象遮蔽。

V1 工具定义的新增、修改、启用、禁用和逻辑删除统一通过 SQL 完成，当前 Repository 不提供创建、更新或删除接口。Repository 不负责检索排序、披露资格、权限决策或执行器路由。

### 6.2 Tool Catalog

`ToolCatalog` 是 Search 和 Dispatcher 使用的工具目录接口，屏蔽具体数据访问方式。它从 Repository 获取工具定义，并提供按名称、ID、状态等条件查询的能力。

V1 建议优先直接从 PostgreSQL 读取，不引入复杂缓存。这样管理员通过 SQL 修改启用状态或删除工具后，后续搜索和调用可以尽快看到最新定义。若未来引入缓存，必须设计明确的失效机制，不能让禁用或删除状态长期滞后。

## 7. Tool Search：检索与渐进式披露

### 7.1 检索输入

模型调用 `search_tools` 时提供自然语言 query。搜索服务结合工具名称、摘要、完整描述、分类和关键词进行匹配。

候选结果应设置数量上限，并避免向模型返回已禁用或已删除工具。检索算法和质量评估要求应结合实际实现与测试结果确定。

### 7.2 披露内容

搜索结果只向模型返回候选工具的轻量摘要字段：

- 工具 ID。
- 工具名称。
- 工具分类。
- 简短摘要。
- 检索关键词。

搜索结果不得返回完整 description、input_schema、executor_config 或 required_permissions。所有字段来自数据库当前有效定义，不能由模型自行补全或伪造。

模型选定候选工具后，必须通过 `get_tool_detail(tool_id)` 获取完整定义。详情接口只允许访问当前 invocation 中已被搜索发现的工具，并重新检查工具仍为 active、发现时版本与当前版本一致。详情返回工具 ID、名称、完整说明、参数 JSON Schema 和版本号。详情披露不授予执行权限。

### 7.3 检索质量评估

检索质量应结合工具名称、描述、分类、关键词和用户操作意图综合评估。评测集应覆盖同一业务域内查询、创建、修改、归档等相近操作，关注误召回、漏召回、排序质量和候选数量。是否采用稀疏/稠密混合检索、RRF 或其他排序方式，应以专项评测结果为依据，不在本设计中预设未经验证的实现方案。

### 7.4 披露状态

每次 Chat API 触发一次 Graph invocation 时创建独立的 `ToolExecutionSession`。同一次 invocation 内的多轮模型调用和工具调用共享该 Session；不同 API 请求之间不共享。

Session 分别保存本次已发现和已完成详情披露的工具标识及对应版本：

```text
discovered_tools = {
    tool_id: discovered_version
}

detailed_tools = {
    tool_id: detailed_version
}
```

每次搜索发现某工具时，更新其 discovered version，并清除该工具此前的 detailed disclosure，避免旧详情在重新搜索后继续有效。获取详情时必须先验证该工具已在本次 invocation 被发现，且发现版本与当前数据库版本一致；验证通过后才写入 detailed version。

披露状态只存在于运行时，不写入数据库、不写入 Checkpoint、不使用全局可变变量。搜索发现和详情披露均不代表获得执行授权。

## 8. Tool Dispatcher：统一调用控制

模型通过 `call_tool` 提交工具名称和 arguments。Dispatcher 按以下顺序执行：

1. 从 Tool Catalog 查询工具定义，并检查工具存在且 status 为 active。
2. 检查工具是否已在当前 `ToolExecutionSession` 中完成第二级详情披露。
3. 检查详情披露时版本与当前定义版本是否一致；未披露或版本不一致时拒绝执行，并要求重新搜索、获取详情。
4. 根据可信服务端上下文重新检查用户权限和工具使用范围。
5. 使用当前数据库定义的 JSON Schema 校验 arguments。
6. 根据 `executor_type` 选择受控 Executor。
7. 执行超时控制、异常归一化和审计记录。
8. 返回统一执行结果。

执行前必须重新检查数据库中的状态和权限。不能因为工具此前被披露，就跳过禁用、删除、版本或权限检查。

工具定义在披露后发生修改时，采用严格版本失效策略：旧版本披露不再可调用，模型需要重新搜索获取新定义。若执行期间发生并发修改，实施阶段还需明确执行快照和状态检查的边界；不得声称普通版本字段自动提供数据库事务级原子性。

## 9. Tool Executor 与 Handler

### 9.1 统一 Executor 契约

Executor 负责承载具体执行方式，Dispatcher 不直接依赖某个业务 Handler 或协议客户端。

建议抽象契约包含：

- 执行器类型标识。
- 接收可信执行上下文、执行器配置和已校验参数。
- 返回统一的执行结果。
- 统一暴露可识别的执行错误，内部异常细节写入受控日志。

### 9.2 InternalToolExecutor

V1 实现 `InternalToolExecutor`，通过 `handler_key` 查找启动时注册的 Handler，再调用 Handler。

Handler 负责把工具参数转换为领域 Service 调用，不重复实现领域业务规则。Handler 不应直接依赖 LangChain 或 LangGraph；它接收明确的执行上下文和参数，返回明确的结果及受控状态更新。

### 9.3 Handler 自动发现与 Registry

应用启动时自动发现并注册内部 Handler，不再维护手工导入和注册清单：

- `HandlerRegistry` 通过基础设施通用 `Registry`，间接调用 `ClassScanner` 扫描固定包 `learn_partner.tools.handlers`，只发现 `BaseToolHandler` 的具体实现类；不额外引入独立的 `HandlerDiscovery` 组件。
- 每个 Handler 类显式声明唯一的 `handler_key`。发现流程校验注册键并创建应用级实例，再通过业务适配层 `HandlerRegistry` 注册。
- `HandlerRegistry` 内部复用基础设施通用 `Registry`，额外负责 Handler 注册键格式及业务契约约束；`InternalToolExecutor` 继续通过 `handler_key` 获取实例并调用 `execute()`。
- 新增内部 Handler 时，只需在固定包下新增实现类并声明 `handler_key`，无需修改集中注册代码；如需新增工具定义，仍通过 SQL 引用该键。
- Handler 实例在应用生命周期内复用，不得在构造函数中持有请求级 `AsyncSession` 或用户上下文；请求级依赖通过 `HandlerContext` 传入。
- 扫描范围固定在代码包内。数据库只保存 `handler_key`，不得保存模块路径、函数表达式或可执行代码。模块导入失败、注册键缺失/非法/重复或实例化失败时，应用启动失败，不允许带着不完整注册表继续运行。

### 9.4 未来执行器扩展

- `HttpToolExecutor`：未来支持将受控 HTTP API 配置为工具，需实现 SSRF 防护、目标白名单、超时、响应大小限制、凭证引用、重定向控制和参数/响应映射。
- `MCPToolExecutor`：未来需要接入 MCP 时实现，负责 MCP 协议调用、连接与会话等协议相关能力。
- 当前不引入 MCP 依赖、Client、连接管理或协议适配；不为尚未使用的 MCP 预先实现复杂基础设施。

新增 Executor 不应改变 `search_tools`、`get_tool_detail`、`call_tool` 和 Dispatcher 的统一入口契约。

## 10. LangGraph 接入

### 10.1 保留 StateGraph

继续使用现有手写 LangGraph `StateGraph`、Agent 节点、ToolNode 和 Checkpointer，不迁移到 `create_agent`。

模型绑定的工具由当前多个业务工具收敛为三个固定入口：

- `search_tools`：搜索候选工具并披露摘要。
- `get_tool_detail`：按已发现的工具 ID 获取完整定义。
- `call_tool`：执行已完成详情披露的工具。

ToolNode 继续负责执行这三个入口对应的 LangChain Tool；入口内部通过 Adapter 调用 Tool Search、Tool Catalog 和 Tool Dispatcher。

### 10.2 LangGraph Adapter

LangGraph 适配代码集中在 `learn_partner.tools.tool_adapter`（文件路径 `tools/tool_adapter.py`），作为工具系统与 LangGraph 的边界适配层，负责：

- 从可信 Runtime Context 获取用户、会话、数据库 Session 和当前 invocation 的 `ToolExecutionSession`。
- 调用 Tool Search 或 Dispatcher。
- 将统一执行结果转换为模型可消费的 ToolMessage。
- 将受控状态更新映射为 LangGraph State 更新。
- 处理异常并保证工具调用消息配对完整。

业务 Handler 不直接操作 LangGraph State、ToolMessage 或 Command。

### 10.3 受控 State 更新

现有学习计划准备、取消和确认工具涉及 `pending_learning_plan`。该状态仍属于 LangGraph State。

Handler 不能返回任意 Graph State 字典，也不能直接修改 `messages`、`user_id` 等字段。应定义明确的领域状态更新类型，例如设置待确认学习计划、清除待确认学习计划；Adapter 只允许将白名单更新映射到对应 State 字段。

数据库业务写入与 LangGraph Checkpoint 不在同一个原子事务中。学习计划确认时可能出现业务数据已提交但 Checkpoint 更新失败等一致性问题；本次架构迁移不能将其视为已解决。幂等保护和跨持久化边界的恢复策略需要单独设计。

### 10.4 历史消息与上下文膨胀

搜索结果通过 ToolMessage 返回后可能进入 Checkpointer 保存的消息历史。不能让所有历史搜索结果和完整 Schema 无限制累积到未来模型上下文。

需要结合现有 Context Builder / Token Budget Manager 设计，区分当前 invocation 有效的披露信息和历史搜索结果。上下文裁剪必须保持 Tool Call 与 ToolMessage 配对完整，不得直接破坏原始 Checkpoint 历史。具体消息压缩/裁剪策略在接入现有上下文管理实现时确定。

## 11. 可信执行上下文

工具运行时上下文必须由服务端装配，至少承载当前用户标识、业务会话标识、请求级数据库 Session、当前用户消息和 invocation 级披露状态。身份来源遵循 [项目上下文中的身份与数据隔离约束](../PROJECT_CONTEXT.md#身份与数据隔离)：当前请求参数中的 `user_id` 是阶段性客户端输入，不是已认证身份；后续由统一身份依赖提供可信标识。业务 Handler 只能从运行时上下文读取用户身份，不得从模型工具参数读取。

工具执行上下文建议在此基础上明确包含：

- `user_id`：由服务端身份上下文提供；当前阶段性来源和后续可信身份接入边界见 [项目上下文](../PROJECT_CONTEXT.md#身份与数据隔离)，模型不可指定。
- `conversation_id`：当前业务会话 ID。
- `request_id`：当前请求关联标识。
- `tool_call_id`：当前模型工具调用标识。
- `session`：当前请求的 SQLAlchemy AsyncSession。
- `user_message`：当前用户消息，作为需要明确确认的业务操作依据。
- `tool_execution_session`：当前 Graph invocation 的披露状态。

上述上下文由 API 和 LangGraph Adapter 注入，不能从模型 arguments 中读取可信身份、数据库 Session、权限或披露状态。

当前工具调用保持串行（`parallel_tool_calls=False`），因为同一 SQLAlchemy AsyncSession 不应被并发任务共享。未来若引入并行执行，必须为并行任务明确独立 Session 和事务边界。

## 12. 现有工具迁移

既有业务工具统一通过 Handler Registry 和数据库 Tool Catalog 向 Agent 暴露。

| 现有工具 | 目标 Handler |
|---|---|
| `create_learning_goal` | `CreateLearningGoalHandler` |
| `list_learning_goals` | `ListLearningGoalsHandler` |
| `update_learning_goal` | `UpdateLearningGoalHandler` |
| `prepare_learning_plan` | `PrepareLearningPlanHandler` |
| `confirm_create_learning_plan` | `ConfirmCreateLearningPlanHandler` |
| `cancel_pending_learning_plan` | `CancelPendingLearningPlanHandler` |
| `create_user_memory` | `CreateUserMemoryHandler` |
| `get_user_memory` | `GetUserMemoryHandler` |
| `update_user_memory` | `UpdateUserMemoryHandler` |
| `list_user_memories` | `ListUserMemoryHandler` |
| `list_user_memory_versions` | `ListUserMemoryVersionHandler` |
| `restore_user_memory_version` | `RestoreUserMemoryVersionHandler` |
| `archive_user_memory` | `ArchiveUserMemoryHandler` |
| `delete_user_memory` | `DeleteUserMemoryHandler` |

迁移范围为表中列出的既有业务工具。工具迁移后的实际代码、提交范围和验证证据统一见[实施状态](implementation/IMPLEMENTATION_STATUS.md)，本节不维护动态迁移进度。

迁移原则：

- 不重写现有 `LearningService` 和 `UserMemoryService`。
- 不改变现有业务表结构、API 和业务约束。
- 将现有 ToolRuntime 中可信信息通过 Adapter 转换为明确的执行上下文。
- 将现有基于 `Command` 的状态变更转换为受控状态更新契约。
- 迁移后业务 Handler 不再依赖 LangChain / LangGraph。
- 数据库中为这些 Handler 创建对应工具定义，Schema 必须与 Handler 参数契约一致。

## 13. 安全、可靠性与可观测性

| 风险 | 控制措施 |
|---|---|
| 伪造工具名称 | Dispatcher 只从 Tool Catalog 获取工具定义 |
| 伪造参数 | 使用当前数据库 JSON Schema 校验 |
| 未披露调用 | 校验 invocation 级披露集合 |
| 工具禁用或删除后仍调用 | 每次执行重新查询当前状态 |
| 定义修改后使用旧 Schema | 通过版本校验使旧披露失效 |
| 越权调用 | 服务端权限检查，领域 Service 再校验用户数据归属 |
| 任意代码执行 | Executor 类型和 Handler Key 白名单 |
| HTTP SSRF（未来） | 域名/IP 白名单、内网和元数据地址阻断、重定向限制 |
| 凭证泄露 | Secret 引用，不在普通配置、Prompt 或日志中暴露凭证 |
| 重复副作用 | 对有副作用的操作设计幂等键或业务幂等约束 |
| 长时间执行 | Dispatcher 统一超时边界 |
| 异常信息泄露 | 对模型返回稳定错误信息，详细异常只写受控日志 |
| 审计缺失 | 记录工具定义变更和调用审计 |
| 并发共享 Session | V1 串行工具调用；未来并行必须隔离 Session |
| 工具定义修改期间执行 | 明确版本快照与执行前状态检查边界 |


## 14. 工具 SQL 管理约定

V1 不提供后台管理界面和管理 API。工具定义由开发者通过 SQL 管理。

### 14.1 新增

新增工具时插入工具元数据、JSON Schema、Executor 类型和配置、初始状态及初始版本。插入前必须确认目标 Executor 和 Handler Key 已经在应用中注册。

### 14.2 修改

修改描述、关键词、Schema 或执行器配置时，由 `trg_lc_tools_before_update` 触发器递增 `version`，并由复用公共函数 `update_updated_at()` 的 `trg_lc_tools_updated_at` 触发器更新 `updated_at`，使旧披露失效。修改执行器配置还应验证配置与 Executor 契约兼容。

### 14.3 启用与禁用

通过更新 `status` 管理工具状态：`active` 表示正常启用，`disabled` 表示暂停使用。禁用后，后续搜索不再披露该工具；即使模型此前已经获得定义，Dispatcher 也必须拒绝调用。状态更新由数据库触发器自动递增版本并更新修改时间：版本由 `trg_lc_tools_before_update` 维护，修改时间由复用公共函数的 `trg_lc_tools_updated_at` 维护。

### 14.4 删除

采用逻辑删除：将 `status` 更新为 `deleted`，保留工具定义记录，不设置 `deleted_at`。应用运行账号不授予 `lc_tools` 的物理 `DELETE` 权限，删除操作统一通过状态更新完成，不额外设置物理删除触发器。处于 `deleted` 状态的工具不参与检索和执行；如需恢复，可将状态更新为 `active` 或 `disabled`。状态变更由 `trg_lc_tools_before_update` 递增 `version`、由 `trg_lc_tools_updated_at` 更新 `updated_at`，并由审计触发器记录完整快照。由于 `name` 全局唯一，工具名称始终不得重复使用。

具体 DDL 和可执行管理 SQL 统一维护在 `learn_partner/sql/`，本专题只定义操作语义。

## 15. 分阶段实施计划

以下阶段定义建设范围和交付边界，不代表当前进度。各阶段的实际实现、提交和验证状态统一维护在 [实施状态](implementation/IMPLEMENTATION_STATUS.md)。

| 阶段 | 建设范围 |
|---|---|
| 方案阶段 | 数据库工具目录、渐进式披露、Dispatcher、Executor 和 LangGraph 接入设计 |
| 第一阶段 | `lc_tools` 与定义审计表、内置工具定义和参数 JSON Schema、Tool ORM |
| 第二阶段 | 只读 ToolRepository 和 ToolCatalog |
| 第三阶段 | JSON Schema 校验、InternalToolExecutor、Handler 自动发现与 Registry、Tool Search、Tool Dispatcher、LangGraph 三个固定入口及现有工具迁移 |
| V2 | HTTP Executor、参数映射、Secret 引用、HTTP 安全边界和响应映射 |
| V3 | 后台管理 API / 页面、工具版本发布、灰度、回滚和管理审计 |
| 后续扩展 | 按实际需求评估 MCP Executor，不作为当前前置依赖 |

## 16. 后续设计评估事项

以下事项不影响当前总体架构方向，应在进入相应后续任务前结合实际代码和业务需求明确：

1. 工具权限标识如何与统一身份和授权模型衔接。
2. 工具调用审计的完整数据结构、脱敏规则和保留策略。
3. Tool Search 的匹配、排序和候选数量应通过检索效果评测持续优化。
4. 历史搜索 ToolMessage 与 Context Builder / Token Budget Manager 的协同策略。
5. 工具定义并发修改期间的执行快照与一致性边界。
6. 有副作用工具的幂等键生成和持久化策略。

Draft 2020-12 JSON Schema 和 invocation 级披露状态属于本设计的 V1 约束；当前实现与验证情况见[实施状态](implementation/IMPLEMENTATION_STATUS.md)。

这些细节应结合实施时的真实代码、依赖和现有专题文档确定，不在本方案中预设未经验证的实现细节。


---

## 向量索引与同步架构

> 本文定义向量基础设施、索引同步和 Worker 处理规则。上下文分类与运行时流程见 [上下文管理](technical-design.md#上下文管理架构)；实际实现状态见 [实施状态](implementation/IMPLEMENTATION_STATUS.md)；决策见 [ADR-008](architecture-decisions.md#adr-008采用-postgresql-transactional-outbox-与独立-worker) 和 [ADR-010](architecture-decisions.md#adr-010采用-qdrant-作为统一向量检索基础设施)。

## 文档属性与验收边界

- **文档类型**：目标技术设计，定义 PostgreSQL、Outbox、Worker、Embedding 与 Qdrant 的协作规则。
- **权威边界**：PostgreSQL 保存业务权威数据；Qdrant 只保存可重建索引；当前实现状态以[实施状态](implementation/IMPLEMENTATION_STATUS.md)为准。
- **设计验收条件**：
  1. 业务数据与 Outbox 事件在同一 PostgreSQL 事务提交或回滚。
  2. Worker 具备并发安全的事件领取、租约、重试、失败处置和可恢复状态迁移。
  3. 重复投递、乱序事件和旧版本事件不会覆盖较新索引状态。
  4. 删除、归档、过期和权限变化能够阻止无效数据进入检索结果；检索命中后回查 PostgreSQL。
  5. 支持从 PostgreSQL 权威数据重建 Qdrant 索引，并通过集成测试验证故障恢复与最终一致性。
- **变更维护**：可执行 DDL 只维护在 `sql/`；架构决策维护在 ADR；实际实现与验证只维护在实施状态文档。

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
6. 记忆主表与版本表更新必须处于同一个业务事务；事务生命周期遵循 [PROJECT_CONTEXT.md](../PROJECT_CONTEXT.md) 的统一数据库事务约束。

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

表命名、中文注释、关联字段及 ORM 约束遵循 [PROJECT_CONTEXT.md](../PROJECT_CONTEXT.md) 的工程规范；本节仅补充记忆模型自身的字段与业务约束。



### 3.2 知识资产与文档数据模型

知识资产采用四层结构：Asset → Document → DocumentVersion → Chunk。PostgreSQL 保存知识资产、文档版本、Chunk 正文及结构元数据；阿里云 OSS 保存原始上传文件。本轮只建设文档入库，不建设向量索引和知识检索。

#### 文档解析与 Chunk 切分设计

Docling 官方 SDK DocumentConverter 负责解析并输出原生 DoclingDocument；自有 Docling SDK Adapter 只封装 SDK 初始化、配置、解析调用、异常转换和资源生命周期，不自行实现解析。Docling HybridChunker 直接消费原生 DoclingDocument，执行结构感知初始切分。原生对象在 HybridChunker 执行前不得转换为可能丢失结构信息的内部模型。

Document Processing Pipeline 负责解析与切分编排、元素分流、特殊元素策略、标题路径、来源定位和异常处理。ElementRouter 识别标题、普通文本、列表、表格、图片、代码块等元素；KnowledgeChunk Mapper 将第三方处理结果映射为内部 KnowledgeChunk。第三方对象不直接成为数据库实体。

不引入 DoclingReader、llama-index-readers-docling 或完整 LlamaIndex 应用框架。LlamaIndex Core 只提供经评测确有必要的 SemanticSplitterNodeParser、SentenceSplitter 等切分能力；Embedding Provider 复用项目既定 LangChain 抽象，不为知识检索提前建设独立服务。

**处理流程**

1. 文件上传到阿里云 OSS，PostgreSQL 保存文件标识、校验和、媒体类型及版本元数据。
2. Document Processing Worker 根据 Outbox Payload 中的 document_version_id 查询权威记录并下载文件。
3. Docling SDK Adapter 调用 DocumentConverter，取得原生 DoclingDocument，并检查转换状态及错误明细。
4. PARTIAL_SUCCESS 一律不能作为成功结果；不得将部分解析结果持久化为 Chunk 或将版本标记为 ready。根据具体页面错误分类：可恢复的页面超时或临时资源故障归为 Transient，重试整个文档；文档损坏或确定无法处理的页面归为 Permanent；无法明确分类的错误归为 Unexpected。
5. 原生对象直接交给 HybridChunker；执行完成前不得将其替换为可能丢失结构信息的内部模型。
5. Pipeline 结合原生结构和 HybridChunker 输出完成元素分流、标题路径、来源定位和特殊元素策略。
6. SemanticSplitter 只对适合处理的普通文本初始 Chunk 做局部语义细分，必须局限在当前 Chunk 内；离线评测未证明稳定收益时关闭。
7. KnowledgeChunk Mapper 将结果映射为内部 Chunk，保留内容类型、标题路径、Token 数、内容哈希、来源定位和必要元数据。
8. 全部 Chunk 持久化到 PostgreSQL；同一事务中将版本状态更新为 ready，并按版本规则推进 Document 当前版本指针。
9. 当前版本指针只指向已完成解析、切分和 Chunk 持久化的版本；本轮不代表该版本已经具备向量检索能力。

**元素分流规则**

| 元素 | 处理策略 | SemanticSplitter |
|---|---|---|
| 标题 | 保留层级，作为 Chunk 上下文 | 否 |
| 普通段落 | HybridChunker 结构切分 | 可配置，只限当前初始 Chunk |
| 列表 | 尽量保留列表项、编号和父级说明；超长时按完整项分组 | 默认否 |
| 表格 | 保留表头、行列关系和说明；必要时按行组拆分并重复表头 | 否 |
| 图片 | 保留图片引用、图注、周边说明和来源定位 | 否 |
| 代码块 | 尽量整体保留语言标识和代码上下文；超长时按语法结构拆分 | 否 |
| 引用、脚注 | 保留元素类型及与正文的关联 | 默认否 |

SemanticSplitter 是可选局部细分步骤，必须对照“仅 HybridChunker”与“HybridChunker + SemanticSplitter”，评估 Chunk 数量、平均长度、上下文完整性、处理耗时和额外 Embedding 成本。不得预设叠加后必然改善结果。若启用，子 Chunk 继承标题路径、来源定位及必要元数据。

#### 知识库数据模型

**1. lc_knowledge_assets：知识资产表**

| 字段 | 类型 | 约束与说明 |
|---|---|---|
| id | UUID | 主键 |
| user_id | VARCHAR(128) | 用户归属 |
| title | VARCHAR(200) | 非空白资产标题 |
| asset_type | VARCHAR(32) | book、course、project、topic |
| description | TEXT | 可空 |
| status | VARCHAR(20) | active、archived、deleting |
| created_at / updated_at | TIMESTAMPTZ | 创建及更新时间 |

索引：(user_id, status, updated_at DESC)。

**2. lc_knowledge_documents：知识文档表**

| 字段 | 类型 | 约束与说明 |
|---|---|---|
| id | UUID | 主键 |
| asset_id | UUID | 所属 Asset ID，普通 ID |
| title | VARCHAR(300) | 非空白文档标题 |
| current_version | INTEGER | 可空；当前已完成入库的版本号 |
| current_version_id | UUID | 可空；当前已完成入库的版本 ID |
| status | VARCHAR(20) | active、archived、deleting |
| created_at / updated_at | TIMESTAMPTZ | 创建及更新时间 |

当前版本号与版本 ID 必须同时为空或同时非空；指针所属关系由 Service 校验。索引：(asset_id, status, updated_at DESC)。

**3. lc_knowledge_document_versions：文档版本表**

| 字段 | 类型 | 约束与说明 |
|---|---|---|
| id | UUID | 主键 |
| document_id | UUID | 所属 Document ID，普通 ID |
| version | INTEGER | 大于零；与 document_id 组合唯一 |
| original_filename | VARCHAR(512) | 原始上传文件名 |
| media_type | VARCHAR(128) | 文件媒体类型 |
| file_size_bytes | BIGINT | 文件大小，非负 |
| checksum_sha256 | VARCHAR(64) | 原始文件 SHA-256 |
| storage_provider | VARCHAR(32) | 对象存储提供方；当前使用阿里云 OSS |
| storage_key | TEXT | OSS 对象键 |
| content_origin | VARCHAR(32) | original、user_note、ai_generated、user_confirmed |
| processing_status | VARCHAR(20) | pending、parsing、chunking、ready、failed |
| pipeline_version | VARCHAR(64) | 处理流水线版本 |
| processing_error | TEXT | 最近一次失败信息，可空 |
| created_at | TIMESTAMPTZ | 版本创建时间 |
| processed_at | TIMESTAMPTZ | 成功处理时间，可空 |

唯一 (document_id, version)；version > 0；文件大小非负；SHA-256 格式合法；storage_provider 和 storage_key 非空白；content_origin 与 processing_status 使用 CHECK 限定合法值。

不保存 source_uri 和 parsed_structure。解析后的正文、标题路径、来源定位和扩展结构信息分别保存在 Chunk 的 content、heading_path、source_locator 和 chunk_metadata。

状态语义：pending 等待处理，parsing 正在解析，chunking 正在切分和映射，ready 表示全部 Chunk 已持久化，failed 表示处理失败。本轮不存在 indexing 状态。

**4. lc_knowledge_chunks：知识 Chunk 表**

| 字段 | 类型 | 约束与说明 |
|---|---|---|
| id | UUID | 主键 |
| document_version_id | UUID | 所属文档版本 ID，普通 ID |
| parent_chunk_id | UUID | 可空；Parent ID，普通 ID |
| chunk_index | INTEGER | 当前版本内顺序，从零开始；与版本 ID 唯一 |
| content | TEXT | Chunk 正文 |
| content_hash | VARCHAR(64) | 正文 SHA-256 |
| token_count | INTEGER | Token 数量，可空 |
| chunk_type | VARCHAR(32) | 内容类型 |
| heading_path | JSONB | 标题层级路径 |
| source_locator | JSONB | 原文定位信息 |
| chunk_metadata | JSONB | 扩展结构化元数据 |
| created_at | TIMESTAMPTZ | 创建时间 |

唯一 (document_version_id, chunk_index)；Chunk 序号非负；Token 数量非负；内容哈希合法；标题路径为 JSON 数组，来源定位和扩展元数据为 JSON 对象。Parent 关系由 Service 校验为同一文档版本内的 Chunk，不声明数据库外键或 ORM relationship。

**5. 归属、版本和生命周期规则**

- 所有用户数据操作沿 Asset → Document → DocumentVersion → Chunk 显式校验归属和关联。
- 新版本创建时锁定 Document，分配递增版本号；版本记录与 process Outbox 事件在同一事务提交。
- 只有 ready 版本可以成为当前版本；版本号较小的迟到任务不得覆盖较新版本指针。
- 新版本失败不影响旧版本指针及其 Chunk。
- 归档和彻底删除的完整生命周期不属于本轮主链路；具体删除屏障、OSS 清理及物理删除流程后续单独设计。

### 3.3 Outbox 事件数据模型

使用通用 lc_outbox_events，继续承载用户记忆索引事件；本轮知识库只新增 knowledge.document.process 事件，不创建 knowledge.index.upsert 或 knowledge.index.delete 事件。

| 字段 | 类型 | 约束与说明 |
|---|---|---|
| id | UUID | 主键 |
| idempotency_key | VARCHAR(128) | 非空唯一；同一逻辑操作重试复用 |
| event_type | VARCHAR(64) | memory.index.upsert、memory.index.delete、knowledge.document.process |
| aggregate_type | VARCHAR(64) | memory 或 knowledge_document |
| aggregate_id | UUID | 聚合对象 ID；知识事件使用 document_id |
| aggregate_version | INTEGER | 大于零；知识事件使用文档版本号 |
| event_payload | JSONB | 仅保存定位和处理元数据 |
| status | VARCHAR(20) | pending、processing、completed、failed、superseded |
| attempt_count | INTEGER | 已领取执行次数，0～8 |
| available_at | TIMESTAMPTZ | 最早可领取时间 |
| locked_until | TIMESTAMPTZ | 当前租约截止时间 |
| lease_token | UUID | 当前租约令牌 |
| worker_id | VARCHAR(128) | 当前 Worker 标识 |
| last_error | TEXT | 最近错误 |
| created_at / updated_at | TIMESTAMPTZ | 创建及更新时间 |
| completed_at | TIMESTAMPTZ | 仅 completed 状态有值 |

知识事件契约：
- knowledge.document.process 由文档版本创建流程生产；aggregate_id=document_id，aggregate_version=document_version.version。
- Payload 至少包含 document_version_id 和 pipeline_version，不得保存文件正文、Chunk 正文或向量。
- 幂等键为 knowledge.document.process:{document_version_id}。
- Worker 读取 PostgreSQL 权威版本记录，并通过 storage_provider / storage_key 下载原始文件。

## 4. Transactional Outbox 与文档处理 Worker

业务数据与 Outbox 事件必须在同一 PostgreSQL 事务中写入。PostgreSQL 与 OSS 不构成分布式事务，OSS 上传失败补偿规则见知识库实施计划。

KnowledgeService 在同一事务中创建 DocumentVersion 和 `knowledge.document.process` 事件。独立 Document Processing Worker 负责领取事件、下载 OSS 原始文件、执行 Docling DocumentConverter、HybridChunker、Pipeline 和 Mapper，并将处理结果持久化到 PostgreSQL。

**Worker 组件边界**

- `OutboxWorker`：独立进程入口，负责消费循环、并发控制、优雅关闭和资源生命周期。
- `OutboxDispatcher`：按 `event_type` 分发事件。
- `DocumentProcessingHandler`：执行知识文档版本处理。
- `MemoryIndexHandler`：保留给用户记忆索引事件消费。
- Repository 提供事件领取、租约、续租、完成、失败和重试所需的数据操作；业务状态决策由 Handler / 应用服务负责。
- Worker 使用独立 `AsyncSession` / `async_sessionmaker` 管理事务，不依赖 FastAPI 请求级 Session。API 与 Worker 共用项目代码和 Docker Image，但作为独立进程启动并分别管理资源生命周期。

**事件领取与租约**

1. Worker 使用 `SELECT ... FOR UPDATE SKIP LOCKED` 原子领取可执行事件。领取事务只负责选择和更新事件，随后立即提交；OSS 下载、Docling 解析和切分期间不持有 PostgreSQL 行锁。
2. 领取时将事件状态改为 `processing`，`attempt_count` 加一，生成新的 UUID `lease_token`，写入 `worker_id` 和 `locked_until`。每次成功领取都计为一次执行尝试，包括领取后进程崩溃的情况。
3. 初始租约为 60 秒；长任务每 20 秒续租。续租必须同时满足事件仍为 `processing`、`lease_token` 匹配且租约尚未过期。
4. 完成、失败和续租均校验 `lease_token`。完成或失败时清空租约字段；过期事件重新领取时必须生成新令牌。
5. 所有 Worker 对业务状态的写入必须先在同一事务中取得并校验对应 OutboxEvent 的所有权，再修改 DocumentVersion。租约已过期或令牌不匹配时，Worker 立即放弃，不得继续写入版本或 Chunk 数据。

**文档版本并发策略**

- 同一 Document 的不同 DocumentVersion 是独立的完整文件快照；解析、切分和 Chunk 持久化不依赖前一个版本。
- 不采用同一 Document 内版本事件的严格 FIFO。不同版本可以由不同 Worker 并发处理；较早版本处于 `pending`、`processing` 或 `failed` 不阻塞后续版本。
- 版本处理失败只影响该版本，不修改 Document 当前版本指针，也不影响其他版本。
- 只有处理完成且状态为 `ready` 的版本才可以成为当前版本。当前版本表示该 Document 最新一个已成功完成的版本，不表示最新创建的版本。
- 推进当前版本指针时，必须验证目标版本属于当前 Document、状态为 `ready`，且版本号大于当前版本号；`current_version` 与 `current_version_id` 必须在同一 SQL 更新中修改。
- 较小版本迟到完成时仍可保存为历史版本，但不得覆盖较大版本的当前指针。例如 V3 先于 V2 完成时当前版本指向 V3，V2 后续完成也不能将指针回退到 V2。
- 新版本创建与版本处理并发时，版本号分配由 KnowledgeService 锁定 Document 并基于所有已创建版本的最大版本号递增；Worker 不依赖版本创建顺序调度。

**处理状态与崩溃恢复**

DocumentVersion 使用单一 `processing_status`：`pending → parsing → chunking → ready`，不可恢复错误或重试耗尽后进入 `failed`。OutboxEvent 使用独立状态：`pending → processing → completed/failed`；两套状态各自表达版本处理进度和事件消费结果，不相互替代。

- Worker 开始处理时，将版本从 `pending` 更新为 `parsing`；解析与初始切分完成后更新为 `chunking`。
- Worker 可能在更新版本状态后崩溃，因此事件重新领取后允许版本从 `parsing` 或 `chunking` 重新开始完整处理；重新执行前应按版本维度重新生成完整 Chunk 结果，不能假定中间结果已持久化。
- 临时错误时，在校验 Outbox 租约后，将版本状态恢复为 `pending`，并将 Outbox 事件安排重试；永久错误或达到最大尝试次数时，在同一事务中将版本和事件置为 `failed`。
- 租约丢失时不修改 DocumentVersion；由持有新租约的 Worker 接管恢复。
- `ready` 表示解析、切分和 Chunk PostgreSQL 持久化完成，不代表已经生成 Embedding、写入 Qdrant 或具备知识检索能力。

**最终持久化事务与锁顺序**

解析和切分属于耗时外部处理，不持有 PostgreSQL 行锁。全部 Chunk 在内存或临时工作区准备完成后，进入一个短的最终 PostgreSQL 事务。锁顺序固定为：

`OutboxEvent → Document → DocumentVersion → Chunk`

最终事务按以下顺序执行：

1. 根据事件 ID 锁定 OutboxEvent 行；获得行锁后，检查状态仍为 `processing`、`lease_token` 与当前 Worker 持有的令牌一致，并使用 PostgreSQL `clock_timestamp()` 检查租约在取得锁时尚未过期。不要用事务开始时间语义的 `now()` 判断租约有效性。
2. 持有 OutboxEvent 行锁直到最终事务提交或回滚。其他 Worker 领取事件时使用 `SKIP LOCKED`，因此在最终事务持锁期间不能重新领取该事件；这将事件所有权校验与最终写入串行化，阻止旧 Worker 和新 Worker 同时完成同一事件。
3. 锁定目标 Document，随后锁定 DocumentVersion；验证事件的 `aggregate_id`、`aggregate_version`、Payload 中的 `document_version_id` 与权威记录一致，并验证版本属于该 Document、处理状态允许完成。
4. 批量插入该版本的全部 Chunk。Chunk 的唯一约束 `(document_version_id, chunk_index)` 与稳定的 Chunk 顺序共同支持幂等；不逐 Chunk 提交。
5. 将 DocumentVersion 更新为 `ready` 并写入处理完成时间。
6. 通过条件更新推进 Document 当前版本指针：目标版本必须属于该 Document、已为 `ready`，且当前版本为空或目标版本号更大。两个当前版本字段在同一 SQL 更新中写入；条件不满足时保留现有指针，不视为处理失败。
7. 将 OutboxEvent 更新为 `completed`，写入完成时间并清空租约字段。
8. 提交事务。任一步失败均回滚 Chunk、版本状态、当前版本指针和事件状态。

取得 OutboxEvent 行锁后，租约即使在最终事务执行期间经过原定截止时间，也不会被其他领取事务抢占，因为领取使用 `SKIP LOCKED`；最终事务必须持有该锁直至提交。若取得事件行锁时租约已经过期，则不得执行后续业务写入，应回滚并释放锁，让后续领取流程接管。

**失败分类、重试与人工处置**

失败结果区分四类，避免把租约所有权问题误判为业务失败：

| 分类 | 含义 | 处理方式 |
|---|---|---|
| Permanent | 可确定由输入或业务条件导致，重试相同输入不会成功 | 直接将 DocumentVersion 与 OutboxEvent 置为 `failed` |
| Transient | 网络、超时、限流或依赖服务暂时不可用 | 在同一事务中恢复版本和事件状态，按退避时间重新排队 |
| Lost Lease | 租约过期、令牌不匹配或事件已被其他 Worker 接管 | 当前 Worker 立即放弃，不得修改 DocumentVersion、Chunk 或 OutboxEvent |
| Unexpected | 尚未归类的程序异常 | 默认按临时错误处理，受最多 8 次领取限制；排查后再补充明确分类 |

具体异常映射遵循统一异常契约，按错误原因而不是发生组件分类；不能仅凭异常基类或第三方错误消息文本做粗糙判断。

**统一异常模型与组件职责**

- 定义项目内部处理异常基类 ProcessingError，承载稳定的 error_code、可读 message、stage、provider 等诊断上下文；可选携带 retry_after。错误码由项目维护，不依赖供应商原始消息。
- 已知且可恢复的错误映射为 TransientProcessingError；确定不可恢复的输入或业务错误映射为 PermanentProcessingError。组件可提供领域专属子类，但最终分类语义保持一致。
- 未知异常不伪装成 Permanent，也不因 Adapter 无法识别而丢失原始异常；保留异常链，由 Worker 归为 Unexpected，默认有限重试。
- LeaseLostError 表达执行权丢失，是 Worker / Repository 的控制流结果，不继承普通 ProcessingError，不能作为文档处理失败写入 DocumentVersion。
- CommitOutcomeUnknownError 表达数据库提交结果不确定，独立于四类处理失败；必须使用新 Session 查询权威状态。数据库仍不可用时不推断、不盲目重放原事务，等待租约恢复机制接管。
- Adapter 只把第三方已知异常映射为项目内部异常，并通过 Python 异常链（raise ... from exc）保留原始原因；不决定 Outbox 状态或重试策略。Pipeline 传播异常，不负责重试；Worker 统一分类并执行状态恢复。
- 取消信号（例如 Worker 关闭时的 asyncio.CancelledError）不归为 Unexpected 或 Permanent，不得因此把版本标记为 failed。优先在仍持有有效租约时执行受控释放；无法确认释放时依赖租约过期恢复。

**Worker 异常处理与状态恢复接口边界**

Worker 异常处理沿用 OutboxWorker、OutboxDispatcher、DocumentProcessingHandler 和现有 Repository，不额外引入 ExceptionHandler、RetryService 或 StateRecoveryService。

组件职责：

- `OutboxWorker` 负责独立进程生命周期、消费循环、并发控制、租约续期和优雅关闭；不识别 OSS、Docling 等组件的业务异常。
- `OutboxDispatcher` 只按 `event_type` 分发，不承担文档业务编排和异常恢复。
- `DocumentProcessingHandler` 是文档处理应用入口，负责处理步骤编排、内部异常分类、重试/失败/放弃决策，并协调 Repository 完成对应事务；不直接承担底层 SQL 数据访问。
- Infrastructure Adapter 将已知第三方异常映射为内部异常；Pipeline 传播异常，不自行重试。
- Repository 只提供数据操作和并发控制，不决定业务错误分类或重试策略。所有 Repository 共用调用方注入的 `AsyncSession`，只 flush，不 commit / rollback。

Repository 操作边界：

- `OutboxEventRepository` 提供事件批量领取、租约续期、按事件 ID 锁定并校验当前租约、安排重试、标记失败/完成及释放租约等数据操作。可采用 `claim_batch`、`renew_lease`、`lock_owned_event`、`schedule_retry`、`mark_failed`、`mark_completed`、`release_lease` 等接口语义；具体命名以实现时现有 Repository 风格为准。
- `KnowledgeDocumentRepository` 提供 Document 锁定、归属校验及当前版本指针的条件更新。
- `KnowledgeDocumentVersionRepository` 提供处理状态条件更新、恢复为 `pending`、标记 `ready` 和标记 `failed`。
- `KnowledgeChunkRepository` 提供按版本批量写入及查询；删除 Chunk 只允许在明确的业务流程中调用，不得作为通用失败恢复动作。

Handler 的处理和恢复边界：

1. 开始处理、进入切分、临时失败恢复、永久失败处理、取消释放及最终完成等所有业务状态写入，都必须在同一事务中先校验对应 OutboxEvent 的状态和租约所有权，再按既定锁顺序操作 Document / DocumentVersion / Chunk。任何条件更新未命中或租约令牌不匹配，都视为失去租约，当前 Worker 必须放弃，不得继续写业务数据。
2. `PermanentProcessingError` 进入失败事务；`TransientProcessingError` 和未知异常（Unexpected）按有限重试策略处理；是否已达到 8 次上限由 Handler 根据领取次数和策略决定，Repository 只执行状态更新。
3. 临时重试事务按 `OutboxEvent → Document → DocumentVersion` 锁定并校验所有权，将版本 `parsing/chunking` 恢复为 `pending`，事件 `processing` 恢复为 `pending`，设置 `available_at`、记录安全的错误信息并清空租约字段。达到上限时按相同锁顺序在一个事务中将版本和事件一起置为 `failed`。
4. 最终成功事务遵循本节前述 `OutboxEvent → Document → DocumentVersion → Chunk` 锁顺序；批量写入 Chunk、版本置为 `ready`、当前版本指针条件推进及事件置为 `completed` 原子提交。
5. 租约续期失败、锁定事件后发现令牌不匹配或租约已过期，均按 `LeaseLostError` 控制流处理：立即停止当前任务，不修改版本、Chunk 或事件状态。可尝试取消仍在运行的解析任务，但取消不能替代数据库写入前的租约校验。
6. `CommitOutcomeUnknownError` 由事务边界识别。Handler 使用新的 `AsyncSession` 查询 OutboxEvent 与 DocumentVersion 的权威状态；若数据库不可用或结果仍无法确认，不推断提交结果、不重放原事务，交由租约过期和后续领取恢复。
7. 收到 `asyncio.CancelledError` 等关闭取消信号时，不归为 Unexpected / Permanent。优先在租约仍有效时，通过一个事务将版本恢复为 `pending`、事件重新排队并释放租约；释放失败或无法确认时不强行修改状态，传播取消信号并依赖租约过期恢复。

事务和异常语义：

- Repository 的条件更新结果必须能让上层识别“成功更新”与“当前 Worker 已失去所有权”；不能把零行更新当作普通成功。
- `LeaseLostError` 不进入普通失败恢复事务；`CommitOutcomeUnknownError` 不进入普通重试事务；取消信号不得被通用 `except Exception` 逻辑吞掉或改写为处理失败。
- 所有状态恢复事务提交结果不确定时，同样执行新 Session 权威查询；不得仅凭客户端异常推断数据库未提交。
- 不在 Repository 中隐式开启嵌套事务或自行提交；事务边界由 Handler / 应用层显式建立。

**依赖异常映射**

OSS / 文件存储：

| 错误场景 | 分类 | 处理原则 |
|---|---|---|
| 连接超时、连接重置、暂时性 DNS / 网络故障 | Transient | 重试对应存储操作；下载中断时重新下载完整文件 |
| 请求超时、响应流读取中断 | Transient | 不使用不完整的本地文件继续解析 |
| HTTP 429、服务端 5xx | Transient | 按退避策略重试 |
| 对象不存在（如 NoSuchKey / HTTP 404） | Permanent | 原始文件缺失，停止该版本处理 |
| AccessDenied、签名错误 | Permanent | 记录安全错误码，修复权限或凭据后人工处理 |
| Bucket、Region、Endpoint 等确定性配置错误 | Permanent | 修复配置后重新处理 |
| 下载后文件大小或 SHA-256 校验不匹配 | Permanent | 文件完整性校验失败，不进入解析 |
| 无法识别的 OSS SDK 异常 | Unexpected | 保留原始异常链，有限重试 |

上传请求超时的结果可能不确定，不能直接认定 OSS 未创建对象；必须按预先分配的 storage_key 进入查询 / 补偿流程。OSS 外部操作不受 PostgreSQL lease_token 原子 fencing，仍须依赖幂等键、唯一对象键和补偿机制。

文件校验：

| 错误场景 | 分类 |
|---|---|
| 文件为空、超过大小限制 | Permanent |
| 格式不支持、声明格式与实际内容不符 | Permanent |
| 文件内容损坏、密码保护且当前不支持 | Permanent |
| 下载流中断 | Transient |
| 下载完成后大小不符、SHA-256 不匹配 | Permanent |

Docling：

| 错误场景 | 分类 | 处理原则 |
|---|---|---|
| 不支持的格式、文件损坏、当前不支持的密码保护 | Permanent | 停止处理 |
| 页面解析超时且确认为临时资源故障 | Transient | 重试整个文档处理流程 |
| 临时资源不足或依赖服务暂时故障 | Transient | 重试整个文档处理流程 |
| PARTIAL_SUCCESS 且存在确定不可恢复的页面错误 | Permanent | 不持久化任何部分 Chunk，不得 ready |
| PARTIAL_SUCCESS 且错误源于可恢复故障 | Transient | 不持久化任何部分 Chunk，重试整个文档 |
| PARTIAL_SUCCESS 的错误原因无法确定 | Unexpected | 不持久化部分结果，有限重试 |
| 无法识别的解析异常 | Unexpected | 保留异常链，有限重试 |

Docling 的 FAILURE 或 PARTIAL_SUCCESS 不能仅按状态名称直接归类；必须结合具体错误明细判断原因。只有完整成功的解析结果才能进入后续切分与持久化流程。

PostgreSQL：

| 错误场景 | 分类 | 处理原则 |
|---|---|---|
| 连接暂时断开、数据库暂时不可用、连接池暂时耗尽 | Transient | 在事务边界明确后重试 |
| Deadlock、Serialization Failure | Transient | 回滚并重试整个事务，不只重试失败 SQL |
| 事务提交前的语句超时且已确认回滚 | Transient | 回滚后重试整个事务 |
| 意外的主键 / 唯一约束冲突、CHECK 约束冲突 | Unexpected | 排查并发、数据或实现问题 |
| ORM 与数据库结构不一致 | Unexpected | 修复部署或代码问题 |
| 提交期间连接中断，无法确认是否提交 | Commit Outcome Unknown | 新 Session 查询权威状态，不直接重放事务 |
| 预期的幂等唯一键并发冲突 | 由对应业务流程识别 | 读取并复用已存在的权威业务结果，不当作通用数据库故障 |

数据库异常分类必须结合事务阶段和提交结果确定。提交结果未知不能简单归入 Permanent 或 Transient。

**错误码、上下文与日志**

- 错误码应稳定表达项目语义，例如 STORAGE_OBJECT_NOT_FOUND、STORAGE_NETWORK_TIMEOUT、DOCUMENT_FORMAT_UNSUPPORTED、DOCUMENT_PARTIAL_SUCCESS、DATABASE_DEADLOCK；不得直接把供应商原始错误文本作为错误码。
- 日志保留排障所需的 request_id、event_id、document_version_id、pipeline_version、处理阶段、provider、错误码和堆栈；在 SDK 可提供时保留 OSS request ID 等诊断标识。
- 通过异常链保留原始异常及堆栈，但不得记录文件正文、Chunk 正文、AccessKey、Secret、签名 URL 或其他敏感数据。
- retry_after 仅作为可选的重试时间提示，不能突破既定最大退避间隔和 8 次领取上限。

**临时错误与崩溃恢复**

1. 临时网络错误、超时、限流和依赖服务暂不可用采用带随机抖动的指数退避，基础间隔 5 秒、最大间隔 15 分钟，最多 8 次。
2. 在一个 PostgreSQL 事务中，按 `OutboxEvent → Document → DocumentVersion` 顺序锁定并校验事件所有权、文档和版本；校验事件仍为 `processing`、租约令牌匹配且租约有效。
3. 同一事务将 DocumentVersion 从 `parsing` 或 `chunking` 恢复为 `pending`，将 OutboxEvent 从 `processing` 恢复为 `pending`，设置下一次 `available_at`，记录错误，并清空 `locked_until`、`lease_token` 和 `worker_id`。两者必须原子提交。
4. 永久错误或达到最大尝试次数时，使用同一锁顺序和租约校验，在一个事务中将 DocumentVersion 与 OutboxEvent 一并置为 `failed`，记录错误并清空租约字段。
5. Worker 崩溃导致租约过期时，事件可重新领取；重新领取计入一次尝试。新 Worker 可以从 `parsing` 或 `chunking` 重新开始完整处理。
6. 若状态更新事务提交结果不确定，不得直接假定成功或失败；使用新 Session 查询权威状态。数据库仍不可用时不做推断，等待租约恢复机制接管。
7. `lease_token` 只 fencing PostgreSQL 内的事件和业务状态更新，不构成对 OSS 等外部系统的原子 fencing；外部操作仍需依靠幂等设计和补偿机制。

**人工重新投递契约**

1. 只允许 OutboxEvent 与对应 DocumentVersion 均为 `failed` 时重新投递；如果两者状态不一致，拒绝直接重投并作为数据一致性异常处理。
2. 复用原 OutboxEvent，不创建新事件；保留原事件 ID、幂等键、aggregate 信息、Payload 和 `pipeline_version`。
3. 在一个 PostgreSQL 事务中按 `OutboxEvent → Document → DocumentVersion` 顺序加锁，校验关联关系、两者均为 `failed` 且不存在有效租约。
4. 同一事务将 DocumentVersion 和 OutboxEvent 恢复为 `pending`，重置本轮 `attempt_count`，设置可领取时间并清空租约字段。恢复必须原子提交。
5. 人工重投不允许隐式切换 `pipeline_version`。需要使用新 Pipeline 重新处理时，应作为独立的重新处理需求设计。
6. 当前不增加人工重投审计表或审计记录；后续确有审计需求时再单独设计。
7. 失败版本若意外残留 Chunk，应先作为数据一致性异常排查，不得在人工重投时盲目删除或覆盖。

**重试上限**

临时错误和未分类异常使用带随机抖动的指数退避，基础间隔 5 秒、最大间隔 15 分钟，每轮最多 8 次成功领取。达到上限后 DocumentVersion 与 OutboxEvent 一并进入 `failed`，不自动无限重试；人工重新投递开启新的执行轮次。

**一致性约束**

- Chunk 批量持久化、版本 `ready`、当前版本指针推进和 OutboxEvent `completed` 必须在同一 PostgreSQL 事务提交。
- 同一事件的任何 Worker 状态更新都必须先校验 Outbox 租约；租约丢失后不得写入 DocumentVersion 或 Chunk。
- 不在 OSS 下载、Docling 解析和 Chunk 切分期间持有 PostgreSQL 行锁。
- 不引入 Celery、Kafka 或 Redis 作为消息中间件。
- 事件 `superseded` 不因出现更新版本而自动使用；取消或删除等明确业务场景如需终止事件，另行定义状态迁移规则。

## 5. 知识检索链路

知识检索采用混合召回、结果融合、精排和上下文扩展的多阶段流程：

```text
用户问题
   → Query 处理（必要时改写）
   ├─ Dense Retrieval（Qdrant）
   └─ Sparse / BM25 Retrieval
          ↓
       RRF 融合
          ↓
      候选 Chunk
          ↓
       Reranker
          ↓
  PostgreSQL 权限、状态、版本校验
          ↓
  Parent 上下文扩展、去重和上下文组装
          ↓
    返回内容、来源和定位
```

**检索策略**

1. Dense Retrieval 负责语义相似内容召回；Sparse / BM25 负责精确术语、标识符、专有名词和关键词召回。
2. 使用 RRF 融合不同检索通道的候选结果；融合参数和候选数量通过评测确定。
3. 使用 Cross-Encoder Reranker 对融合候选精排；模型、输入长度和 Top-K 通过离线评测及性能测试确定。
4. Parent-Child 模式下，Child 用于召回，命中后按需补充 Parent 上下文；扩展限制在同一文档版本并通过权限校验。
5. 检索结果回查 PostgreSQL，校验用户归属、资产/文档状态、当前文档版本和 Chunk 关联；不得直接信任 Qdrant Payload 中的正文或权限字段。
6. 对候选结果去重、合并必要的相邻 Chunk、控制上下文 Token 预算，并保留可追溯来源。

**质量评估**

建立包含查询、相关文档/Chunk 标注和预期来源的离线评测集，至少评估 Recall@K、Precision@K、MRR、NDCG、端到端延迟和 Embedding/Reranker 成本。分别比较 Dense、Sparse/BM25、Hybrid + RRF 及加入 Reranker 后的效果。模型和参数以评测结果为依据。

Agentic RAG、RAPTOR、GraphRAG 不属于当前基础检索链路的前置依赖；只有业务场景和评测证明收益后再单独决策。

## 6. DDL 文件与部署约定

- 上下文管理及向量索引相关 PostgreSQL DDL 分别保存在 `learn_partner/sql/004_create_conversation_summaries.sql`、`005_create_user_memories.sql`、`008_create_knowledge_base.sql` 和 `009_create_outbox_events.sql`；该目录是可执行 DDL 的唯一权威来源。
- 本专题文档只维护数据模型、索引同步和业务处理规则，不重复维护完整 DDL。

- 开发环境计划通过 Docker Compose 部署 Qdrant；生产环境独立部署，与应用服务分离。
- 开发和生产环境均配置持久化存储；连接地址和 API Key 通过环境变量管理。
- 数据库结构、Qdrant 部署、Embedding Provider、Worker 和事件消费的实际实现与验证状态统一见 [实施状态](implementation/IMPLEMENTATION_STATUS.md)。

