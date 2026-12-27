# 实施状态

> 本文是实际实现、提交和验证状态的唯一权威来源。目标架构不代表功能已经落地。知识库后续建设顺序与阶段目标见[知识库实施计划](KNOWLEDGE_BASE_IMPLEMENTATION_PLAN.md)，本文件只记录实际实现、提交和验证状态。

## 1. 状态口径

每项能力分别记录以下维度，禁止用其中一个维度替代另一个维度：

- **实现状态**：未实现、部分实现、已实现、已暂停。
- **验证状态**：未验证、静态检查、单元测试通过、集成验证、用户实际验证。只有存在对应证据时才能升级验证状态。
- **提交状态**：未提交或已提交；已提交时记录目标分支，必要时记录 commit SHA。

“已实现”只表示代码能力已经落地；“已提交”只表示代码进入 Git 历史；两者均不自动代表运行验证通过。暂缓事项、已知问题和后续计划应明确标识，不得写成已解决能力。

## 2. 当前实现状态

### 2.0 能力状态总览

下表用于快速定位当前能力成熟度；详细实现范围、提交与验证证据仍以本文件后续条目为准。状态只描述当前源码和已记录证据，不代表目标架构完成度。

| 能力域 | 实现状态 | 验证状态 / 主要边界 |
|---|---|---|
| 应用入口、模型接入、Agent Graph、Checkpoint | 部分实现 | 核心链路有用户手工验证；异常、恢复和质量评估未形成完整验证体系 |
| Conversation 会话管理 | 已实现 | 主要 API 已手工验证；身份仍来自请求体，未认证 |
| 会话摘要 | 部分实现 | 曾验证摘要版本写入；Chat 自动摘要当前关闭，自动化测试暂未安排 |
| 学习目标与学习计划 | 部分实现 | 已有用户手工验证；学习进度、任务、评估及计划完整管理未实现 |
| 用户长期记忆 | 部分实现 | 基础生命周期和工具已实现；最新有效记忆查询修正待用户验证，索引消费未实现 |
| 动态工具系统 | 部分实现 | 核心目录、检索、分发和 Handler 已有源码；迁移链路及权限、审计、异常边界仍需验证 |
| 上下文工程 | 部分实现 | Checkpoint、摘要和长期记忆基础存在；统一 Context Builder、Token Budget 和多源协调未实现 |
| 知识库文档入库 | 未实现 | 知识库表结构已由用户执行 SQL 创建；当前无知识库 ORM、Repository、Service 和入库处理代码 |
| Outbox | 部分实现 | 记忆事件生产已实现；Worker 领取、租约、重试、消费和对账未实现 |
| 身份认证与授权 | 未实现 | 当前只有阶段性 user_id 传递及业务归属校验 |
| 可观测性与运行治理 | 部分实现 | 日志和 HTTP Span 已接入；脱敏覆盖、Trace 导出、统一关联、指标和告警不完整 |
| 自动化测试与交付 | 不完整 | 当前测试覆盖有限；CI、完整部署和 Worker 独立运行入口未建立 |

> 本表是导航性摘要，不替代下面的源码事实和验证证据。若摘要与详细记录不一致，以核对后的详细记录为准，并应同步修正本表。


> 本节是当前工程实现与验证状态的唯一集中记录。产品业务范围见 [产品需求](../product/product-requirements.md)，建设阶段和验收目标见 [企业级能力总规划](../architecture/system-architecture.md#企业级能力总规划)；不得根据目标架构反推实现状态。

### 2.1 已实现能力及验证情况

- **应用与可观测性**：FastAPI 应用启动入口已实现；Loguru 日志与 OpenTelemetry FastAPI 自动埋点已接入。日志支持控制台和文件输出、文本 / JSON 格式、按文件大小与每日时间轮转、保留期及 gzip 压缩；Loguru Patcher 会将当前 Span 的 `trace_id`、`span_id` 注入结构化日志字段。用户已验证基础请求追踪与日志关联能力。当前未发现配置 Span Exporter / Span Processor 的实现，因此不能据此认定已具备完整链路追踪采集与后端可视化能力。
- **用户标识传递（阶段性实现）**：当前 `POST /chat` 通过 `ChatRequest.user_id` 接收用户标识，并将其用于 Conversation 归属校验及 LangGraph 工具运行时上下文。该方式是接入用户系统前有意保留的阶段性实现和扩展点，不代表已经完成身份认证或 Token 验证。
- **数据库基础设施**：PostgreSQL / SQLAlchemy 2.x Async ORM 基础设施已实现，当前 `pyproject.toml` 锁定 SQLAlchemy `2.1.10`。使用 psycopg 3 异步驱动、SQLAlchemy AsyncEngine 和连接池；FastAPI lifespan 管理 Engine 生命周期，统一数据库依赖提供请求级 AsyncSession 和事务边界。数据库连通性、健康检查正常与异常场景、连接恢复行为均已由用户验证。
- **请求级事务**：统一数据库依赖通过 `session.begin()` 管理 HTTP 请求事务，正常完成提交、异常回滚；Service / Repository 不管理事务生命周期。用户已完成数据库迁移及相关手工验证。
- **模型接入**：通过 LangChain 统一模型工厂接入 Ollama，模型调用已验证。
- **LangGraph 状态与执行图**：已定义 `TutorState`，使用 `messages` 和 `add_messages`；已实现包含 `agent` 与 `tools` 节点的 Tool Calling 图，通过条件边执行受控工具调用循环。
- **工具中断后的对话恢复**：仅在发给模型的历史中，为缺少结果的工具调用按调用 ID 补充“执行结果未知”的错误消息，不改写原 Checkpoint、不重放工具。Chat 接口将 LangChain `ModelAPIError`、`ModelConnectionError` 转为 HTTP 502。2026-12-27，`tests/test_chat_recovery.py` 离线回归通过；只读回放故障会话时，模型请求中的 11 次调用均有对应结果。真实网关和计划创建端到端流程待用户验证。
- **Checkpointer**：使用 `langgraph-checkpoint-postgres` 的 `AsyncPostgresSaver`，通过独立 psycopg AsyncConnectionPool 管理连接；FastAPI lifespan 管理连接池生命周期，并调用 `checkpointer.setup()` 初始化其数据表。
- **Conversation 会话管理**：会话创建、列表、详情、标题修改和归档 API 已实现；查询按 `conversation_id + user_id` 校验归属，已完成手工验证。
- **Chat 与 Conversation 关联**：`POST /chat` 接收 `conversation_id` 和 `message`，服务端校验会话归属并读取会话对应的 `thread_id` 后调用 LangGraph；不存在或不属于当前用户返回 HTTP 404，归档会话返回 HTTP 409，拒绝额外请求字段。已完成手工验证。
- **多轮上下文持久化与隔离**：每个 Conversation 使用独立 `thread_id`；同一会话跨请求及 FastAPI 重启后可恢复上下文，不同会话之间相互隔离，已由用户手工验证。
- **会话摘要管理**：已实现摘要主表与历史版本表 ORM、ConversationSummaryRepository 和 ConversationSummaryService；支持首次全量摘要、增量摘要、历史消息变化识别、历史 Checkpoint 基准读取、摘要版本追加、当前版本指针推进及并发冲突检测。Chat API 曾接入摘要检查与生成，并由用户通过实际 API 调用及数据库记录核对摘要版本写入和增量摘要记录。第 2 版摘要覆盖 4 条消息，第 3 版覆盖 12 条消息，两版均记录为 `incremental`，对应 Checkpoint 的 `messages` Blob 存在且类型为 `msgpack`；该核对未解码 Blob 独立比较消息 ID，因此不能据此证明 8 条消息严格属于追加关系。自动化测试按用户决定暂不安排。当前 Chat API 中的自动摘要调用已暂时注释，摘要模块代码仍保留。
- **学习目标工具链**：已实现并由用户手工验证 `create_learning_goal`、`list_learning_goals` 和 `update_learning_goal`。LangChain ToolRuntime 的 `ToolContext` 由 `tools/tool_adapter.py` 转换为 `HandlerContext`，向 Handler 注入当前请求上下文中的 `user_id` 和请求级 AsyncSession，再经 LearningService / LearningGoalRepository 访问 PostgreSQL。
- **学习目标业务规则**：列表查询按当前用户过滤并按创建时间倒序；更新按 `goal_id + user_id` 定位，只修改用户明确指定的 `title`、`description`、`target_date`、`status`。状态值为 `active`、`completed`、`paused`；仅在用户明确表达状态变更意图时修改，Agent 不得自行推断。目标不明确时先查询或澄清，不得猜测。创建、查询和更新能力（包括状态修改）已由用户手工验证。
- **学习计划创建与阶段拆分**：已实现 `LearningPlan` 和 `LearningPlanStage` 数据模型及对应数据库表；一个学习目标允许关联多个学习计划，每个计划包含按 `stage_order` 排序的多个阶段。通过 LearningService / Repository 完成目标归属校验和计划、阶段数据持久化。用户已完成数据库迁移及手工核对，确认计划主记录、阶段记录、关联 ID、阶段顺序及阶段内容均正确。
- **学习计划两阶段确认**：已实现 `prepare_learning_plan` 和 `confirm_create_learning_plan`。准备阶段校验目标归属并将草案保存到 LangGraph State，不写入业务数据库；只有用户当前消息明确确认时才正式创建，成功后清空草案。用户已验证草案生成、Checkpointer 持久化、应用重启后同一会话恢复草案，以及确认创建后清空草案。新增的“确认创建学习计划”精确匹配已通过离线测试，否定句和疑问句不触发确认。
- **待确认草案生命周期管理**：已实现并注册 `cancel_pending_learning_plan`。取消时将 State 中的 `pending_learning_plan` 置为 `None`，并通过当前 `tool_call_id` 返回工具消息；没有待确认草案时返回明确提示。该工具不访问业务数据库，不会删除已创建的学习计划。用户已通过实际对话验证取消草案后无法继续确认保存，且学习目标仍保留。
- **用户长期记忆基础能力**：已实现 `UserMemory`、`UserMemoryVersion` 对应的数据模型及 `UserMemoryService`。Service 支持记忆创建、按用户和记忆 ID 查询、查询当前版本、查询历史版本、更新并追加版本、恢复历史版本、归档、逻辑删除，以及按业务键查询当前有效记忆。归档操作当前只将主表状态更新为 `archived`，不会写入 Outbox 索引清理事件；由于 Qdrant 索引尚未实现，目前不存在已落地的向量清理流程，后续实现索引时必须保证归档记忆不会进入有效检索结果。
- **用户长期记忆工具**：已实现并注册 8 个工具：`create_user_memory`、`get_user_memory`、`list_user_memories`、`update_user_memory`、`list_user_memory_versions`、`restore_user_memory_version`、`archive_user_memory`、`delete_user_memory`。`list_user_memories` 查询当前用户 `active` 且未过期的长期记忆，并通过 `current_version_id` 和 `current_version` 只返回每条记忆的当前版本；有效期由数据库当前时间判断。用户曾于 2026-12-23 通过实际对话调用该工具，返回 4 条记忆且模型最终回复与工具结果一致；该次调用发生在本次查询逻辑修正之前，不能作为过期过滤和当前版本过滤的验证证据，本次修正仍待用户运行验证。其他生命周期工具及边界、异常场景仍待统一验证。创建工具仅保存用户明确要求记住的信息，记忆来源标记为 `explicit`，并关联当前会话；查询工具按当前用户、记忆类型和业务键查询，只返回 active 且未过期的记忆；更新、历史版本查询与恢复、归档和逻辑删除均通过对应 Handler 调用 UserMemoryService。
- **用户长期记忆查询结果语义**：查询工具通过 `success` 和 `found` 区分查询执行状态与数据是否存在；`success=true、found=false` 表示查询成功但没有找到有效记忆，避免模型将无数据误认为工具执行失败。已在实际对话中观察到多条记忆查询及未找到结果的返回行为。
- **用户长期记忆索引事件生产**：创建记忆及新版本时已写入对应的 `memory.index.upsert` Transactional Outbox 事件；逻辑删除时写入 `memory.index.delete` 事件。归档当前仅更新 PostgreSQL 主表状态，不产生索引清理事件。事件生产代码已实现，但事件消费、归档后的索引处理和向量索引处理尚未完成。


### 2.2 当前实现边界与未实现能力

**身份认证与可信身份接入**

- 当前身份接入现状及后续扩展方向见 2.1“用户标识传递（阶段性实现）”；用户系统、Token 验证和服务端统一身份依赖尚未接入。

**日志、追踪与异常处理边界**

- **日志已实现能力**：Loguru 已配置控制台 / 文件 Handler、文本 / JSON 输出、文件大小与每日时间轮转、保留期、gzip 压缩和队列写入；`LogConfig` 对结构化 `extra` 执行递归字段脱敏，并注入当前 OpenTelemetry Span 的 `trace_id`、`span_id`。
- **追踪已实现边界**：`FastAPIInstrumentor` 为 HTTP 请求创建 Server Span，日志可关联当前 Trace / Span。当前源码未配置 Span Exporter / Span Processor，未发现独立 Trace 后端导出；也未发现统一 Request ID、Conversation ID、Tool Call ID 的跨层关联机制。Conversation ID 仅在部分业务日志中手工输出，不能视为完整请求关联方案。
- **异常处理已实现边界**：会话路由对不存在资源和归档会话显式返回 HTTP 404 / 409；工具执行器对超时和一般执行异常记录异常日志，并向工具调用方返回通用错误信息。当前未发现 FastAPI 全局异常处理器或统一错误响应契约；Chat 路由中的图执行异常没有在路由层统一转换。工具执行器对一般异常采用宽泛捕获，错误分类和可观测指标仍需完善。
- **尚未验证事项**：未发现日志敏感字段覆盖测试、异常响应契约测试、Trace 导出链路验证、跨层请求关联验证或日志访问控制专项验证。基础日志与请求追踪的用户验证不代表以上能力已验证。

**数据库事务、并发控制与 Outbox 边界**

- **HTTP 请求事务**：`api/dependencies.py` 的 `get_database_session()` 使用 `session.begin()` 创建请求级事务，并以 `scope="function"` 在路由函数结束后完成提交或异常回滚；同一请求中的 Service / Repository 共享该 `AsyncSession`。已检查的 Repository 写操作使用 `flush()`，不自行 `commit()`。学习计划主记录与阶段记录也通过同一 Session 写入。
- **记忆与 Outbox 原子性**：`UserMemoryService` 的创建、更新、恢复和逻辑删除流程，分别在同一 Session 中写入记忆主记录 / 版本 / 当前版本指针及对应 Outbox 事件；`OutboxEventRepository.create()` 仅执行 `add + flush`，不独立提交。因此，在当前 HTTP 请求事务调用路径下，业务数据与 Outbox 事件由同一 PostgreSQL 事务提交或回滚。该结论是基于源码调用链的静态核对，不代表已完成故障注入或并发集成验证。
- **事件生产范围与幂等边界**：当前已找到的 Outbox 事件生产者是 `UserMemoryService`，覆盖记忆创建、新版本更新、历史版本恢复和逻辑删除；归档不产生事件。知识数据及知识索引事件生产尚未实现。事件幂等键按 `memory_id + event_type + aggregate_version` 生成，数据库唯一约束可阻止相同幂等键重复插入；但当前 Service 未调用 `OutboxEventRepository.get_by_idempotency_key()`，也未发现从 API / Tool 请求传递稳定业务操作幂等键的机制。因此，不能将事件唯一约束等同于业务操作幂等：同一更新操作被重新执行时，可能被当作新版本再次写入。`OutboxEventRepository` 当前仅提供幂等键查询和事件创建，没有 Worker 领取、租约、重试、完成或失败状态流转实现。
- **并发控制**：记忆更新、恢复、归档和删除先通过 `SELECT ... FOR UPDATE` 锁定记忆主记录；版本指针更新 / 生命周期状态更新再通过 `WHERE` 条件匹配预期版本号与版本 ID，并检查返回记录是否为空。摘要生成则在模型调用后锁定 Conversation 与摘要主记录，并比较生成前后的摘要指针，检测并发冲突。以上是源码中已实现的控制逻辑，未据此宣称并发压力测试通过。
- **长事务风险**：`POST /chat` 在执行会话查询后调用 `graph.ainvoke()`，工具 Handler 复用该请求的 `AsyncSession`；请求级事务要到路由函数结束后才退出。因此，模型调用及整个 Graph 执行期间，请求事务可能持续打开并占用数据库连接。当前尚未实施事务缩短、拆分或独立业务操作边界优化，也未验证长耗时请求下的连接池压力。
- **Checkpointer 事务隔离**：LangGraph Checkpointer 使用独立 psycopg `AsyncConnectionPool`，连接配置 `autocommit=True`，不属于 SQLAlchemy 请求级业务事务。因此，业务数据与 Outbox 事件可以共享 PostgreSQL 原子事务，但业务数据与 LangGraph Checkpoint 不具备跨连接原子提交保证；不能将请求级数据库事务描述为覆盖 Agent State / Checkpoint。跨事务失败窗口及恢复 / 幂等策略仍需专项设计和验证。
- **验证边界**：现有 `test_conversation_repository.py` 覆盖 Conversation Repository 的基础写入、查询、约束和事务回滚清理；未发现针对记忆数据与 Outbox 原子提交 / 回滚、Outbox 重复事件、并发版本更新、长事务连接占用或 Checkpointer 与业务事务故障窗口的专项测试。当前事务结论以源码静态审查及既有用户验证记录为准。

**数据库 DDL 与 ORM 静态一致性核对**

- **核对范围**：静态对照 `sql/001` 至 `sql/008` 的建表语句、列类型 / 长度 / 可空性 / 默认值、主键、唯一约束、检查约束、索引及更新时间触发器，并检查对应 SQLAlchemy ORM 模型和 `Base.metadata` 命名约定。该核对不执行 SQL、不连接数据库，也不等同于数据库实际结构比对。
- **字段定义**：已检查的表字段在 SQL 与 ORM 中整体匹配，包括 UUID、字符串长度、数值精度、JSONB、数组、时间戳、可空性及服务端默认值。未发现足以据此认定列类型或长度存在普遍性偏差的问题。
- **明确的 ORM 类型标注问题**：`LearningPlan.user_id` 标注为 `Mapped[UUID]`，但映射列为 `String(128)`，SQL DDL 也是 `VARCHAR(128)`。数据库列定义一致，Python 类型标注不一致；当前仅记录，不在文档审查中直接修改业务源码。
- **缺失的 ORM 检查约束**：`lc_conversation_summary_versions` 的 SQL DDL 对 `covered_checkpoint_id`、`model_name`、`prompt_version` 分别有非空白 CHECK 约束，但 `ConversationSummaryVersion` ORM 未声明这三项约束。若仅依赖 ORM 元数据建表或做 ORM 层结构对照，这三项规则不会从该模型定义中体现；当前 SQL DDL 仍包含约束。
- **约束与索引命名差异**：`Base` 使用统一命名约定，部分早期 SQL 文件（001～003）使用不带 `lc_` 表名前缀的历史约束 / 索引名称；对应 ORM 元数据按命名约定生成的名称不同。`ConversationSummaryVersion` 的 `summary_type`、`covered_message_count` 两项 ORM 检查约束名称，也与 SQL 004 中的 `..._type`、`..._message_count` 名称不一致。上述差异不代表约束语义必然不同，但会影响按名称进行的结构比对及后续迁移管理。其他显式命名约束也需以数据库实际名称为准，不能仅凭 ORM 代码推断现存数据库名称。
- **索引定义差异**：`ConversationSummaryVersion.summary_id` 在 ORM 中声明了单列索引；SQL 004 未创建该独立索引，但已有 `(summary_id, version)` 唯一约束索引覆盖其前导列。若使用 ORM 元数据另行建表，可能额外产生冗余索引；当前可执行 DDL 未包含该独立索引。
- **更新时间机制**：SQL 001～008 对带有 `updated_at` 的主表配置了数据库触发器，调用公共 `update_updated_at()`；工具表另有版本递增触发器。ORM 字段主要声明 `server_default`，未声明统一的 ORM `onupdate`。当前更新时间依赖数据库触发器，不应将 ORM 的 `server_default` 误解为更新时自动刷新。
- **关联完整性**：检查到的 ORM 关联字段使用普通 UUID / 字符串列，没有实际声明 SQLAlchemy `ForeignKey` 或 `relationship`；与工程约定的 Service / Repository 显式校验关联一致。学习计划模型中未使用的 `ForeignKey`、`relationship` import 不构成实际关联映射。
- **缺少审计表 ORM 模型**：SQL 008 创建了 `lc_tool_definition_audits` 并定义完整审计字段、约束和索引，但当前 ORM 模型目录未发现对应的 `ToolDefinitionAudit` 模型；当前 `Tool` ORM 只映射 `lc_tools`。数据库审计由 SQL 触发器写入，因此这不等于审计功能没有 DDL 实现，但 ORM 元数据未覆盖该审计表。
- **DDL 注释规范**：SQL 001～003 的表定义未包含中文 `COMMENT ON TABLE` / `COMMENT ON COLUMN`；SQL 004～008 已有对应注释。该现状与当前 `PROJECT_CONTEXT.md` 的新表注释规范不一致，旧 DDL 尚未补齐。
- **注释与触发器描述差异**：SQL 004～007 部分 `updated_at` 字段注释仍描述为由业务层或 Worker 维护，但同一 DDL 已配置数据库更新时间触发器；应以触发器实际行为为准，字段注释措辞存在过时或不准确之处。
- **实现与验证边界**：以上均为源码 / DDL 静态核对结果。未执行 SQL 001～008，未查询实际数据库目录（如 `information_schema` / `pg_catalog`），未运行 ORM `metadata.create_all`，也未验证线上或本地数据库实际约束、索引和触发器状态。因此不能据此宣称 ORM 与已部署数据库完全一致。

**全项目 API、工具契约、初始化与测试静态审查**

- **API 身份输入范围**：当前不只是 `POST /chat`，Conversation 创建、列表、详情、标题修改和归档接口也都从请求体接收 `user_id`；服务端尚未接入认证身份依赖，所有这些接口的用户归属校验都依赖客户端提交的标识。该实现是当前阶段性边界，不应描述为可信身份认证或多用户授权已经完成。
- **API 契约问题**：`GET /conversations` 和 `GET /conversations/{conversation_id}` 使用 Pydantic 请求模型接收请求体中的 `user_id`；GET 请求体的客户端和中间代理兼容性需要专项确认。`POST /conversations/{conversation_id}/archive` 复用 `ConversationUpdateRequest`，因此还要求提供归档操作并不使用的 `title` 字段。当前未发现对应 API 契约测试。
- **学习目标更新参数边界**：`update_learning_goal` 的数据库工具 Schema 将 `title`、`description`、`target_date` 声明为可接受 null，但 Handler / Service 将 null 与未提供字段同样处理为不更新；其中 `description` 只有传空字符串才能清空，`target_date` 当前没有清空入口。工具 Schema 的可空类型与实际更新语义没有完全对齐，尚无专项测试。
- **长期记忆列表返回信息**：`list_user_memories` Repository 查询返回当前版本实体，Handler 只返回版本号、正文、来源类型、置信度、变更原因和创建时间，没有返回所属记忆的 `memory_id`、`memory_type`、`memory_key`、重要程度和有效期。列表结果因此不具备直接定位某条记忆以继续更新、归档或删除的完整标识信息；这是当前返回契约的能力缺口，不代表记忆查询过滤逻辑有误。
- **SQL 初始化顺序**：`001_create_conversations.sql` 创建公共 `update_updated_at()` 函数；002～008 中多个表的更新时间触发器依赖该函数，因此初始化必须先执行 001，再按依赖执行后续 DDL；`007_seed_builtin_tools.sql` 依赖 008 创建的 `lc_tools`。006、007 虽未在文件头完整声明该函数依赖，仍使用该公共函数创建触发器。
- **初始化可重复执行边界**：SQL 001～008 包含普通 `CREATE TABLE`、索引或触发器创建语句，不是可安全重复执行的迁移脚本；SQL 002 还显式执行 `DROP CONSTRAINT` 后重建状态约束。部分后续 DDL 对触发器使用存在性检查，并不意味着整个文件可重复执行。当前工程未采用 Alembic，应用启动入口也不会自动执行这些 SQL，数据库结构依赖人工按顺序初始化 / 变更。
- **种子数据重放语义**：009 使用 `ON CONFLICT (name) DO NOTHING`，重复执行不会覆盖已有工具定义。这符合文件注释所述的“不覆盖”行为，但修改种子文件不会自动更新已经存在的数据库工具描述或 Schema；更新既有定义需要明确的 SQL 变更操作。
- **自动化测试现状**：此前静态审查发现的测试覆盖主要集中在 Conversation Repository 和应用 lifespan；本轮新增工具披露专项测试，覆盖披露状态和 Dispatcher 门禁，但仍未覆盖 Tool Search 检索质量、Adapter / LangGraph 集成、Outbox 事务、API 身份隔离及完整业务异常契约。
- **测试代码风险**：`tests/test_main.py` 在模块顶层直接调用 `test_lifespan_loads_settings()`，测试模块导入时即启动完整 FastAPI lifespan，随后 pytest 还会正常收集该测试函数；该测试同时依赖数据库、Checkpointer 和模型配置，缺少隔离。Conversation Repository 的非法状态测试和更新时间测试会提交创建的测试会话记录，未清理测试数据；首个 Repository 测试才通过主动抛出异常回滚清理。
- **部署与自动化交付现状**：当前仓库树中未发现 Dockerfile、Docker Compose、Worker 独立启动入口、环境变量示例文件或 CI Workflow。ADR 中 API / Worker 共用 Docker Image 是已确认的目标部署约束，不代表这些部署产物或 Worker 已落地。
- **健康检查范围**：当前仅实现 PostgreSQL 连通性测试与数据库健康接口；未发现模型服务、Checkpointer、Qdrant、文件存储或 Worker 的健康检查。由于后几项基础设施尚未落地，不能将数据库健康接口描述为系统整体健康检查。
- **配置与依赖边界**：项目要求 Python 3.14（`pyproject.toml` 与项目上下文一致）；`pytest-asyncio` 当前列在运行时依赖，而 `pytest` 列在 dev 可选依赖，且 pyproject 注释建议将二者都放入开发依赖，配置与注释不一致。数据库两个连接池分别使用 psycopg Pool 配置和 SQLAlchemy Pool 配置，不能把其中一组连接池参数理解为整个应用的统一连接上限。
- **静态审查范围与限制**：本次对照了当前 `chapter3` 下 learn_partner 的项目文档、ADR、专题设计、SQL 001～009、ORM 模型、API、Agent、工具系统、Service、Repository、配置、日志追踪和现有测试。未运行 pytest、未连接数据库、未执行 SQL、未启动应用、未调用模型或外部基础设施；上述代码问题均为静态审查发现，尚未通过运行复现。

**工具动态管理与渐进式披露**

- Agent 图使用固定模型工具入口，数据库中的内置业务工具通过受控 Handler 提供；业务工具不逐个静态绑定给模型。
- 工具目录 DDL 位于 `006_create_tools.sql`，14 个内置工具定义位于 `007_seed_builtin_tools.sql`；Tool ORM、只读 ToolRepository 和 ToolCatalog 已有源码并已提交；ToolRepository 的按 ID、按名称和按状态查询均使用 `populate_existing=True`，确保同一请求 Session 再次读取时刷新已加载工具的状态与版本。
- 本轮已为 `lc_tools` 增加 `summary` 字段：`006_create_tools.sql` 已在新库建表时直接创建该字段；新增迁移为 `011_add_tool_summary.sql`（`010_create_knowledge_upload_intents.sql` 已占用 010 编号），兼容已有数据库升级和新库完整初始化，并为尚无摘要的现有工具回填摘要。`007_seed_builtin_tools.sql` 为当前 14 个内置工具提供人工编写的摘要，Tool ORM 增加对应字段及非空约束映射。迁移 SQL 尚未由用户执行。
- 渐进式披露已调整为三级：
  1. `search_tools`：只返回 `id`、`name`、`category`、`summary` 和 `keywords`；不再返回完整说明或参数 Schema。
  2. `get_tool_detail`：只允许获取本次 invocation 中已搜索发现、仍处于 active 状态且版本未变化的工具详情；返回 `id`、`name`、完整 `description`、`input_schema` 和 `version`。
  3. `call_tool`：Dispatcher 只接受本次 invocation 已完成详情披露且版本匹配的工具；仍执行工具状态、权限、参数和执行器检查。
- `ToolExecutionSession` 将披露状态拆分为 `discovered_tools` 与 `detailed_tools`。重新搜索同一工具会清除其旧详情披露，避免使用过期定义。披露状态仅存在于当前 Graph invocation，不持久化到数据库或 Checkpoint。
- LangGraph System Prompt 已更新为先搜索、再获取详情、最后执行的调用顺序。Adapter 当前提供三个固定工具入口；数据库业务工具仍通过受控 Handler 动态执行。
- 已新增 `tests/test_tool_disclosure.py`，覆盖第一级搜索仅返回摘要字段、重新搜索使旧详情失效、未获取详情禁止执行、详情版本过期禁止执行，以及详情有效时允许进入 Executor 的逻辑。
- **验证状态**：上述代码和测试已提交到 `chapter3`。2026-12-27，`tests/test_tool_disclosure.py` 的 5 项测试通过；只读检查确认本机数据库已有非空列 `lc_tools.summary`，不据此推断具体迁移路径。数据库初始化和三级披露的 Agent 端到端流程仍待验证。
- **权限与审计边界**：Dispatcher 对非空权限要求仍采取拒绝执行策略，独立授权服务尚未接入。工具定义审计 DDL 已有，工具调用审计尚未实现完整持久化记录。
- **既有风险仍然存在**：工具检索仍为 Jieba + BM25Plus 稀疏检索，尚无语义检索和离线评测体系；此前记录的操作意图误召回问题尚未处理。Handler 注册键校验、InternalToolExecutor 日志数据最小化和日志脱敏风险也尚未因本轮改造自动解决。
- 本轮改造不代表工具权限服务、调用审计、检索质量评测或完整端到端验证已经完成。

**上下文、知识与向量基础设施**

- 上下文管理总体架构和数据模型已确认；九张上下文管理及向量索引相关 PostgreSQL 表的 DDL 已执行，并由用户确认实际数据库结构验证通过。可执行 DDL 位于 `learn_partner/sql/004_create_conversation_summaries.sql` 至 `007_create_outbox_events.sql`。
- Chat API 的自动摘要调用当前暂时关闭；摘要模块代码保留，具体实现能力和历史验证证据见本节 2.1。
- 用户长期记忆当前通过 PostgreSQL 按业务键查询；Embedding 生成、Qdrant 向量索引、语义检索和索引一致性处理尚未实现。
- 独立 Worker、事件领取、租约、重试、并发控制、死信处理和事件消费尚未实现；现有事件生产代码及覆盖范围见本节 2.1 的用户长期记忆索引事件记录。
- 知识库旧业务 ORM、Repository 和 Service 已按用户要求删除；此前未经授权提交的阶段 1 代码已通过后续 revert 提交回滚，当前分支不存在上述知识库 ORM、Repository 和 KnowledgeService 实现。阶段 0 的新设计、ADR、实施计划、完整知识库 DDL 和 Outbox SQL / ORM 约束已提交。
- 新知识库 DDL 位于 `008_create_knowledge_base.sql`，Outbox DDL 位于 `009_create_outbox_events.sql`；用户已确认两份 SQL 均已执行。文档版本表不包含 `parsed_structure`、`source_uri` 或 `indexing` 状态。
- 文件上传、版本创建与 knowledge.document.process 事件生产、Outbox Worker、Docling / HybridChunker Pipeline、Chunk 持久化和版本 ready 状态流转尚未实现。
- 本轮不实施 Embedding 索引、Qdrant、BM25、混合检索、RRF、Reranker 和知识检索 API；知识检索架构后续另行讨论。
- 数据库 SQL 已由用户执行；本轮尚未运行自动化测试或集成验证。

**业务闭环与演进边界**

- **领域 Service 实际落地范围**：当前六个业务领域中，只有学习管理和学习记忆存在部分领域 Service 实现。`LearningService` 已覆盖学习目标创建、列表查询、更新，以及学习计划草案准备和确认后创建；尚未覆盖学习进度、任务管理、阶段评估等产品需求，也没有学习计划的查询、更新等完整管理能力。`UserMemoryService` 已覆盖用户长期记忆的创建、查询、版本管理、恢复、归档和逻辑删除；它不等同于完整的学习记忆领域，学习过程记录、薄弱知识点识别、复习计划与掌握状态持续更新尚未实现。
- **尚未落地的领域 Service**：`services/knowledge/`、`services/reading/`、`services/teaching/`、`services/practice/` 当前只有包初始化文件，没有对应领域 Service 实现；相应的知识管理、深度阅读、教学互动和实践指导领域 Handler / Tool 也尚未实现。
- **非六大业务领域的现有服务**：`ConversationService` 和 `ConversationSummaryService` 分别承担会话管理与会话摘要能力，不应计作六大产品业务领域中的独立领域 Service。
- 完整单 Agent 业务编排和第一阶段产品闭环尚未完成.
- 当前上下文工程按单 Agent 实施，同时保留共享数据服务、会话级隔离、Agent 工作上下文独立管理和任务上下文受控传递的扩展边界；该设计不代表 Multi-Agent 协作机制已经实现或验证。
## 3. 后续实施方向

后续按以下顺序推进未完成事项；每项任务开始前仍需核对目标分支源码和对应专题设计：

1. 统一验证用户长期记忆工具的生命周期操作、业务约束及异常边界。
2. 按知识库实施计划完成文档入库：知识资产与文档模型、阿里云 OSS 文件上传、文档处理 Outbox Worker、Docling / HybridChunker Pipeline 和 Chunk 持久化；所有阶段完成后统一验证。
3. 文档入库完成后，再单独讨论 Embedding、Qdrant、混合检索和知识检索的技术方案与实施顺序。

4. 按产品需求补齐六个业务领域的 Service 能力：完善学习管理中的进度、任务、评估及学习计划管理；实现知识资产管理与知识关联；实现深度阅读的目录、章节、原文和笔记能力；实现教学互动与理解分析；实现实践任务、代码分析和调试指导；补齐学习过程记录、薄弱知识点、复习和掌握状态管理。具体数据模型、业务规则和工具契约应在各领域实施前依据现有架构与专题设计核实，不在本路线中预设未经确认的技术方案。
6. 实现跨会话摘要、长期记忆、知识检索和学习业务事实等上下文来源的检索协调。
7. 实现 Context Builder、Token 预算管理与上下文裁剪。
8. 完成 LangGraph 调用链集成及单 Agent 核心业务流程编排。
9. 开展隔离、安全、一致性、故障恢复、Agent 行为和检索质量验证。

以上为后续实施方向，不代表相关功能已经实现。当前继续以单 Agent 为实施基线。
