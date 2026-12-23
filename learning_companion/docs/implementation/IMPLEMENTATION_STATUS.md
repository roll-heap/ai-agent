# 实施状态

> 本文是实际实现、提交和验证状态的唯一权威来源。目标架构不代表功能已经落地。

## 1. 状态口径

每项能力分别记录以下维度，禁止用其中一个维度替代另一个维度：

- **实现状态**：未实现、部分实现、已实现、已暂停。
- **验证状态**：未验证、静态检查、单元测试通过、集成验证、用户实际验证。只有存在对应证据时才能升级验证状态。
- **提交状态**：未提交或已提交；已提交时记录目标分支，必要时记录 commit SHA。

“已实现”只表示代码能力已经落地；“已提交”只表示代码进入 Git 历史；两者均不自动代表运行验证通过。暂缓事项、已知问题和后续计划应明确标识，不得写成已解决能力。

## 2. 当前实现状态

> 本节是当前工程实现与验证状态的唯一集中记录。产品业务范围见 [产品需求](../product/product-requirements.md)，建设阶段和验收目标见 [企业级能力总规划](../architecture/enterprise-capabilities.md)；不得根据目标架构反推实现状态。

### 2.1 已实现能力及验证情况

- **应用与可观测性**：FastAPI 应用启动入口已实现；Loguru 日志与 OpenTelemetry 请求追踪已接入并验证。
- **数据库基础设施**：PostgreSQL / SQLAlchemy 2.0 Async ORM 基础设施已实现。使用 psycopg 3 异步驱动、SQLAlchemy AsyncEngine 和连接池；FastAPI lifespan 管理 Engine 生命周期，统一数据库依赖提供请求级 AsyncSession 和事务边界。数据库连通性、健康检查正常与异常场景、连接恢复行为均已由用户验证。
- **请求级事务**：统一数据库依赖通过 `session.begin()` 管理 HTTP 请求事务，正常完成提交、异常回滚；Service / Repository 不管理事务生命周期。用户已完成数据库迁移及相关手工验证。
- **模型接入**：通过 LangChain 统一模型工厂接入 Ollama，模型调用已验证。
- **LangGraph 状态与执行图**：已定义 `TutorState`，使用 `messages` 和 `add_messages`；已实现包含 `agent` 与 `tools` 节点的 Tool Calling 图，通过条件边执行受控工具调用循环。
- **Checkpointer**：使用 `langgraph-checkpoint-postgres` 的 `AsyncPostgresSaver`，通过独立 psycopg AsyncConnectionPool 管理连接；FastAPI lifespan 管理连接池生命周期，并调用 `checkpointer.setup()` 初始化其数据表。
- **Conversation 会话管理**：会话创建、列表、详情、标题修改和归档 API 已实现；查询按 `conversation_id + user_id` 校验归属，已完成手工验证。
- **Chat 与 Conversation 关联**：`POST /chat` 接收 `conversation_id` 和 `message`，服务端校验会话归属并读取会话对应的 `thread_id` 后调用 LangGraph；不存在或不属于当前用户返回 HTTP 404，归档会话返回 HTTP 409，拒绝额外请求字段。已完成手工验证。
- **多轮上下文持久化与隔离**：每个 Conversation 使用独立 `thread_id`；同一会话跨请求及 FastAPI 重启后可恢复上下文，不同会话之间相互隔离，已由用户手工验证。
- **会话摘要管理**：已实现摘要主表与历史版本表 ORM、ConversationSummaryRepository 和 ConversationSummaryService；支持首次全量摘要、增量摘要、历史消息变化识别、历史 Checkpoint 基准读取、摘要版本追加、当前版本指针推进及并发冲突检测。Chat API 曾接入摘要检查与生成，并由用户通过实际 API 调用及数据库记录核对摘要版本写入和增量摘要记录。第 2 版摘要覆盖 4 条消息，第 3 版覆盖 12 条消息，两版均记录为 `incremental`，对应 Checkpoint 的 `messages` Blob 存在且类型为 `msgpack`；该核对未解码 Blob 独立比较消息 ID，因此不能据此证明 8 条消息严格属于追加关系。自动化测试按用户决定暂不安排。当前 Chat API 中的自动摘要调用已暂时注释，摘要模块代码仍保留。
- **学习目标工具链**：已实现并由用户手工验证 `create_learning_goal`、`list_learning_goals` 和 `update_learning_goal`。工具通过 ToolContext 注入可信 `user_id` 和请求级 AsyncSession，经 LearningService / LearningGoalRepository 访问 PostgreSQL。
- **学习目标业务规则**：列表查询按当前用户过滤并按创建时间倒序；更新按 `goal_id + user_id` 定位，只修改用户明确指定的 `title`、`description`、`target_date`、`status`。状态值为 `active`、`completed`、`paused`；仅在用户明确表达状态变更意图时修改，Agent 不得自行推断。目标不明确时先查询或澄清，不得猜测。创建、查询和更新能力（包括状态修改）已由用户手工验证。
- **学习计划创建与阶段拆分**：已实现 `LearningPlan` 和 `LearningPlanStage` 数据模型及对应数据库表；一个学习目标允许关联多个学习计划，每个计划包含按 `stage_order` 排序的多个阶段。通过 LearningService / Repository 完成目标归属校验和计划、阶段数据持久化。用户已完成数据库迁移及手工核对，确认计划主记录、阶段记录、关联 ID、阶段顺序及阶段内容均正确。
- **学习计划两阶段确认**：已实现 `prepare_learning_plan` 和 `confirm_create_learning_plan`。准备阶段校验目标归属并将草案保存到 LangGraph State，不写入业务数据库；只有用户当前消息明确确认时才正式创建，成功后清空草案。用户已验证草案生成、Checkpointer 持久化、应用重启后同一会话恢复草案，以及确认创建后清空草案。
- **待确认草案生命周期管理**：已实现并注册 `cancel_pending_learning_plan`。取消时将 State 中的 `pending_learning_plan` 置为 `None`，并通过当前 `tool_call_id` 返回工具消息；没有待确认草案时返回明确提示。该工具不访问业务数据库，不会删除已创建的学习计划。用户已通过实际对话验证取消草案后无法继续确认保存，且学习目标仍保留。
- **用户长期记忆基础能力**：已实现 `UserMemory`、`UserMemoryVersion` 对应的数据模型及 `UserMemoryService`。Service 支持记忆创建、按用户和记忆 ID 查询、查询当前版本、查询历史版本、更新并追加版本、恢复历史版本、归档、逻辑删除，以及按业务键查询当前有效记忆。
- **用户长期记忆工具**：已实现并注册 8 个工具：`create_user_memory`、`get_user_memory`、`list_user_memories`、`update_user_memory`、`list_user_memory_versions`、`restore_user_memory_version`、`archive_user_memory`、`delete_user_memory`。其中 `list_user_memories` 查询当前用户全部 active 且未过期的长期记忆，只返回当前版本；用户已于 2026-12-23 通过实际对话完成一次端到端调用验证，返回 4 条记忆且模型最终回复与工具结果一致。其他生命周期工具及边界、异常场景仍待统一验证。创建工具仅保存用户明确要求记住的信息，记忆来源标记为 `explicit`，并关联当前会话；查询工具按当前用户、记忆类型和业务键查询，只返回 active 且未过期的记忆；更新、历史版本查询与恢复、归档和逻辑删除均通过对应 Handler 调用 UserMemoryService。
- **用户长期记忆查询结果语义**：查询工具通过 `success` 和 `found` 区分查询执行状态与数据是否存在；`success=true、found=false` 表示查询成功但没有找到有效记忆，避免模型将无数据误认为工具执行失败。已在实际对话中观察到多条记忆查询及未找到结果的返回行为。
- **用户长期记忆索引事件生产**：创建记忆及新版本时已写入对应的 Transactional Outbox 事件；逻辑删除时也会写入索引清理事件。事件生产代码已实现，但事件消费和向量索引处理尚未完成。
- **工具定义与模型入口（代码已提交，待统一验证）**：14 个内置工具（学习目标 3 个、学习计划 3 个、用户长期记忆 8 个）的完整模型侧描述和参数 JSON Schema 已写入初始化 SQL；Agent 图已调整为只绑定 `search_tools`、`call_tool` 两个固定入口。System Prompt 保留通用工具调用规则，不再静态绑定全部业务工具。工具目录 DDL 尚未执行，整体运行链路尚未统一验证（`list_user_memories` 已单独完成一次端到端实际调用验证）。

### 2.2 当前实现边界与未实现能力

- 当前 Agent 图已具备基础模型调用和 Tool Calling 循环，模型只绑定 `search_tools`、`call_tool` 两个固定入口；14 个内置业务工具通过数据库工具定义和受控 Handler 提供，不再逐个静态绑定给模型。
- 工具调用通过 LangGraph ToolNode 执行，使用 `parallel_tool_calls=False` 保持串行调用。Tool Search、Tool Dispatcher、InternalToolExecutor 和 Handler 自动发现链路已有代码；后台管理 API / 页面、完整权限服务和工具调用审计尚未实现。
- **工具渐进式披露实施进度（当前暂告一段落）**：第一至第三阶段核心代码已提交，本专题暂不继续推进，后续不再作为当前开发任务；代码提交不代表运行验证通过。
  - 第一阶段：`lc_tools`、`lc_tool_definition_audits` DDL（`008_create_tools.sql`）、14 个内置工具初始化 SQL（`009_seed_builtin_tools.sql`）及 Tool ORM 模型已提交；SQL 已完成源码对照和静态核对，但 DDL 尚未执行。
  - 第二阶段：只读 `ToolRepository` 和 `ToolCatalog` 已实现并提交。
  - 第三阶段：Draft 2020-12 JSON Schema 校验、`InternalToolExecutor`、`HandlerResult` / `ToolExecutionResult` 契约、Handler 自动发现与 Registry、Tool Search、invocation 级披露状态、Tool Dispatcher、LangGraph 两个固定入口和现有 14 个工具的 Handler 迁移均已有代码提交。HandlerDiscovery 复用基础设施 `ClassScanner` 和 `Registry`；工具适配模块位于 `tools/tool_adapter.py`，并已由应用启动入口装配。
  - 当前权限边界：14 个内置工具的 `required_permissions` 均为空；Dispatcher 对非空权限要求采取拒绝执行策略，尚未接入独立授权服务。工具定义审计 DDL 已有，工具调用审计尚未完整实现。
  - 暂缓修正项：`InternalToolExecutor` 在校验返回值是否为 `HandlerResult` 之前序列化完整结果写日志；后续修正时应先校验类型，再记录必要元数据，避免敏感业务数据进入日志以及序列化异常干扰工具执行。
  - Tool Search 当前使用 BM25 稀疏检索，存在操作意图区分不足引发的误召回：例如查询当前用户全部学习目标时，可能同时召回创建、修改学习目标等工具。该问题暂不处理，保留为待解决技术问题；后续专项评估 BM25 + Dense Retrieval 混合检索、RRF 融合、操作意图区分和检索效果评测，具体方案届时再确定。
  - **验证状态**：工具渐进式披露各阶段的运行验证仍按既定约定，待后续统一进行；目前不得将代码已提交描述为功能已运行验证。
- Conversation 与 Chat 的基础会话管理、归属校验、会话隔离和 Checkpointer 状态恢复已实现。会话摘要 ORM、Repository、Service 已实现，但 Chat API 自动摘要调用当前处于暂时关闭状态。
- 上下文裁剪、Token 控制和完整 Context Builder 尚未实现。
- 学习目标创建、查询和更新已实现并完成用户手工验证；学习计划创建与阶段拆分、两阶段确认及待确认草案取消已实现并完成用户手工验证。
- 用户长期记忆基础数据模型、Service 及 8 个 Agent 工具均已有代码：创建、单条查询、全部记忆列表查询、更新、历史版本查询、历史版本恢复、归档和逻辑删除。相关代码已提交并完成静态审查；其中 `list_user_memories` 已于 2026-12-23 完成一次端到端实际调用验证，其他工具及边界、异常场景仍待全部阶段实施完成后统一验证。
- 用户长期记忆当前通过 PostgreSQL 按业务键查询，不代表已经具备向量语义检索能力。Embedding 生成、Qdrant 向量索引、向量检索及索引一致性处理尚未实现。
- Outbox 表结构和部分事件生产逻辑已实现；独立 Worker 进程、事件领取、租约、重试、并发控制、死信处理和事件消费尚未实现。
- 六个领域 Service 体系尚未完整落地；知识管理、深度阅读、教学互动和实践指导领域工具尚未实现。
- RAG、文档导入、解析、切分、索引、知识检索和原文来源追踪尚未实现。
- **上下文管理总体架构、数据模型与 PostgreSQL 数据库结构**：已确认六类上下文（会话工作记忆、会话摘要、用户长期记忆、知识上下文、业务上下文、当前任务上下文），由 Context Builder 在每次 LLM 调用前构建模型输入。会话原始历史继续由 Checkpointer 保存；摘要存 PostgreSQL、不向量化；用户长期记忆与重要决策统一管理并使用 `lc_user_memories`；知识 Chunk 使用 `lc_knowledge_chunks`；业务事实通过领域 Service 查询；Token Budget Manager 负责预算与安全裁剪。九张表的可执行 DDL 保存在 `learning_companion/sql/004_create_conversation_summaries.sql` 至 `007_create_outbox_events.sql`，已完成全局约束与跨表流程审查、数据库执行，并由用户确认实际数据库结构验证通过。会话摘要 ORM、Repository、Service 已实现；用户长期记忆基础 ORM、Repository、Service 已实现；知识上下文、Context Builder、Token Budget Manager 和 Worker 尚未实现。
- **Multi-Agent 扩展兼容性约束**：已确认上下文工程当前按单 Agent 实施，同时保留共享数据服务、会话级隔离、Agent 工作上下文独立管理和任务上下文受控传递的扩展边界。该项为架构设计约束，不代表多 Agent 协作机制已经设计、实现或验证。
- 完整单 Agent 业务编排和第一阶段产品闭环尚未完成。
- **向量索引基础设施与 Outbox Worker**：Transactional Outbox PostgreSQL 表结构已执行并由用户确认验证通过；部分 Outbox 事件生产逻辑已实现。Qdrant 部署、Embedding Provider 抽象、独立 Worker 进程、事件领取/租约/重试/并发控制及向量索引消费流程尚未实现或验证。

## 3. 后续实施方向

摘要、用户长期记忆、知识资产/文档/Chunk 和 Outbox 的数据模型设计、PostgreSQL DDL 编写与全局审查均已完成。九张表的 DDL 已执行，并由用户确认数据库结构验证通过。可执行 DDL 按模块保存在 `learning_companion/sql/`，文件为：

1. `004_create_conversation_summaries.sql`
2. `005_create_user_memories.sql`
3. `006_create_knowledge_base.sql`
4. `007_create_outbox_events.sql`

以上 SQL 文件为数据库结构的唯一权威定义；数据库执行和结构验证已完成。会话摘要模块的 ORM、Repository、Service 已实现；用户长期记忆基础 ORM、Repository、Service，以及 8 个生命周期管理工具（创建、单条查询、全部列表查询、更新、历史版本查询、历史版本恢复、归档、逻辑删除）已实现。知识资产/文档/Chunk 的 ORM、Repository、Service、接口，以及索引 Worker 尚未实现或验证。

后续实施顺序：

1. 用户长期记忆管理工具化代码已提交，后续在统一验证阶段验证生命周期操作及相关业务约束；
2. 知识库导入、解析、切分、索引与检索；
3. Outbox Worker、Embedding Provider 与 Qdrant 向量索引处理；
4. 上下文检索协调；
5. Context Builder 与 Token 预算；
6. LangGraph 调用链集成；
7. 隔离、安全、一致性、故障恢复和检索质量验证。

以上为后续实施方向，不代表相关功能已经实现。当前继续以单 Agent 为实施基线。
