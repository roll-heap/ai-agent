# AI Learning Companion 项目上下文

> 工程协作权威入口：维护工程边界、必须遵守的约束、技术基线和文档导航。产品需求、专题设计、架构决策和详细实施状态由对应文档维护。

## 1. 项目定位与工程边界

- `learning_companion/` 是仓库唯一有效的企业级落地工程。
- `book/` 用于书籍学习、源码分析和独立实验；其实现不代表本工程已实现。
- 根目录 `server/` 已作废，不再开发、维护或验证新功能。
- 两个有效工程独立管理，目录、依赖、配置、运行入口和实现状态不得混淆。
- 产品需求见 [产品需求](docs/product/product-requirements.md)，总体架构见 [系统架构](docs/architecture/system-architecture.md)，企业级能力范围、建设阶段和验收目标统一见 [企业级能力总规划](docs/architecture/enterprise-capabilities.md)；工具动态管理与渐进式披露设计见 [工具管理与渐进式披露](docs/architecture/tool-management-and-progressive-disclosure.md)。工具渐进式披露总体方案已确认。第一阶段工具目录及定义审计 DDL、14 个内置工具初始化 SQL、Tool ORM 模型已提交；SQL 已完成源码对照和静态核对，但 DDL 尚未执行。第二阶段只读 ToolRepository 和 ToolCatalog 已提交。第三阶段核心代码已提交，包括 Draft 2020-12 JSON Schema 校验、InternalToolExecutor、Handler 自动发现与 Registry（复用基础设施 ClassScanner / Registry）、Tool Search、invocation 级披露状态、Tool Dispatcher、LangGraph 的 search_tools / call_tool 固定入口，以及 14 个内置工具的 Handler 迁移（学习目标 3 个、学习计划 3 个、用户长期记忆 8 个）；LangGraph 适配模块位于 tools/tool_adapter.py。工具渐进式披露第一至第三阶段核心代码已提交，当前暂告一段落，不再作为当前开发任务；用户长期记忆的创建、查询、更新、历史版本查询、历史版本恢复、归档、逻辑删除和全部记忆列表查询工具均已有代码，静态审查通过。其中 `list_user_memories` 已于 2026-12-23 完成一次端到端实际调用验证（工具搜索、调度、Handler 执行及模型最终回复均正常）；其他生命周期工具及边界、异常场景仍按既定约定待统一验证。工具权限服务和工具调用审计尚未完整实现，InternalToolExecutor 的日志内容与类型校验顺序问题暂缓修正。当前 Tool Search 使用 BM25 稀疏检索，已发现操作意图区分不足导致的误召回问题（例如查询学习目标时可能召回创建、修改工具）；该问题暂不处理，后续再专项评估 BM25 + Dense Retrieval 混合检索、RRF 融合及检索效果评测。具体进度以[工具管理与渐进式披露](docs/architecture/tool-management-and-progressive-disclosure.md)和[实施状态](docs/implementation/IMPLEMENTATION_STATUS.md)为准。当前 Chat API 的 user_id 暂时沿用请求参数传入，明确属于客户端输入，不能视为可信身份；后续接入统一身份系统后，改由统一身份依赖提供 user_id。

## 2. 架构与技术基线

- 第一阶段采用单 Agent + 多领域 Service + Tool Calling。
- LangGraph 是唯一 Agent 执行与状态编排框架；LangChain 提供模型、Prompt、Tool、Retriever 等组件。
- 技术栈：Python 3.14、FastAPI、LangChain、LangGraph、PostgreSQL、SQLAlchemy 2.0 Async ORM、psycopg 3。
- 本地模型服务首选 Ollama。
- Qdrant 已确定为统一向量数据库；当前规划 `lc_user_memories` 和 `lc_knowledge_chunks` 两个 Collection，项目自建 Collection 统一使用 `lc_` 前缀。Embedding 使用本地 Ollama 的 `qwen3-embedding:4b`，业务层依赖 `langchain_core.embeddings.Embeddings` 抽象。
- 详细设计见 [系统架构](docs/architecture/system-architecture.md)、[上下文管理](docs/architecture/context-management.md) 和 [向量索引](docs/architecture/vector-indexing.md)。

## 3. 核心工程约束

### 3.1 数据关联与完整性

- 关联关系使用普通 ID 字段表达，不声明数据库外键，不使用 SQLAlchemy `ForeignKey`。
- ORM 不使用 `relationship`、`cascade`、`delete-orphan`、`passive_deletes` 等自动关联或级联配置。
- 新增、查询、修改和删除关联数据时，由 Service / Repository 显式校验记录存在性、用户归属和业务规则。
- 多条关联操作必须处于同一业务事务；事务边界由统一数据库依赖管理，Service / Repository 不自行 commit/rollback。

### 3.2 数据库命名与注释

- 后续新建 PostgreSQL 表统一使用 `lc_` 前缀，表名使用小写 snake_case。适用于业务表和项目自行定义的基础设施表；现有表不要求重命名。
- 所有新增 SQL 建表语句中的字段都必须添加中文注释，使用 PostgreSQL `COMMENT ON COLUMN` 语句。
- 字段注释应准确描述业务含义，不能仅重复字段名称。
- 对已有表新增字段时，也必须同步添加对应的中文注释；字段业务含义发生变化时，应同步更新注释。
- 所有新建表都必须使用 PostgreSQL `COMMENT ON TABLE` 添加中文表注释。
- `learning_companion/sql/` 是 PostgreSQL 可执行 DDL 的唯一权威存放位置；按编号组织 SQL 文件，架构专题文档只维护模型与业务规则，不重复维护完整建表语句。

### 3.3 身份与数据隔离

- `user_id` 来自统一身份依赖，当前使用 Mock 身份。
- 不信任客户端传入的 `user_id`；所有用户数据操作必须落实用户归属校验。
- 未来接入 OIDC 时，只替换统一身份依赖，不改变业务层可信身份使用方式。

### 3.4 Agent 与工具安全

- 工具必须进行参数、权限和执行边界校验；有副作用的工具应考虑明确授权、幂等性和重复调用风险。
- 防范 Prompt Injection、越权访问、数据泄露和凭证暴露。
- 模型不得根据推断擅自修改用户业务状态；状态变更必须基于用户明确表达。
- 根据实际场景处理超时、重试、异常、日志、可观测性、模型成本和资源限制。

### 3.5 数据库与事务

- FastAPI 数据库依赖统一创建请求级 `AsyncSession` 并管理事务；正常完成提交，异常回滚。
- 同一 HTTP 请求中的 Service / Repository 共享请求事务；Service / Repository 不自行管理事务生命周期。
- 非 HTTP 入口（例如独立 Worker）由其应用入口显式建立事务边界。
- LangGraph Checkpointer 使用独立 psycopg 异步连接池，不与业务 ORM 事务组成同一个原子事务。
- 当前阶段不引入 Alembic。

### 3.6 Transactional Outbox 与 Worker

- 业务数据与 Outbox 事件必须在同一 PostgreSQL 事务中写入。
- API 与 Worker 共用项目代码和 Docker Image，但作为独立进程启动，独立管理资源生命周期。
- Worker 使用 `SELECT ... FOR UPDATE SKIP LOCKED` 领取事件；领取事务快速提交，外部调用期间不持有数据库行锁。
- 事件状态包括 `pending`、`processing`、`completed`、`failed`、`superseded`。
- 使用租约、续租和唯一 `lease_token` 管理处理权；更新事件状态必须校验令牌。
- 临时错误采用带随机抖动的指数退避，`attempt_count` 限制在 0～8，最多尝试 8 次；失败事件保留错误信息并等待人工处理。`processing` 状态下 `locked_until`、`lease_token`、`worker_id` 必须全部非空，其他状态下必须全部为空；状态更新必须校验 `lease_token`。
- 同一业务对象按版本顺序处理；失败事件默认阻塞该对象后续版本。核验 PostgreSQL 当前版本后，才可将旧事件标记为 `superseded`。
- 稳定 Point ID 保证重复操作幂等。租约不能为 Qdrant 外部写入提供原子 fencing，仍需版本核验、对账和重建机制最终收敛。
- 不引入 Celery、Kafka 或 Redis 作为消息中间件。
- 详细设计见 [向量索引](docs/architecture/vector-indexing.md) 和 [ADR-008](docs/adr/ADR-008-transactional-outbox.md)。

### 3.7 上下文管理

- **总体架构**：上下文分为会话工作记忆、会话摘要、用户长期记忆、知识上下文、业务上下文和当前任务上下文。完整设计见 [上下文管理架构](docs/architecture/context-management.md) 与 [ADR-011](docs/adr/ADR-011-context-management-principles.md)。
- **原始历史**：LangGraph Checkpointer 保存完整原始消息和工作流 State；不另建短期记忆表或向量索引。模型输入由 Context Builder 每次 LLM 调用前动态构建，不修改原始历史。
- **会话摘要**：按 Conversation 存入 PostgreSQL，采用增量摘要和全量校准；不建立摘要向量 Collection。
- **用户长期记忆**：由 User Memory Service 统一管理，重要决策作为记忆类型；PostgreSQL 保存权威正文与元数据，Qdrant `lc_user_memories` 用于语义召回。
- **知识上下文**：知识文档和 Chunk 正文、元数据及原文定位以 PostgreSQL 为权威来源；Qdrant `lc_knowledge_chunks` 提供 Dense Retrieval。
- **业务上下文**：学习目标、计划和进度等事实通过领域 Service 查询，不以摘要或向量检索替代。
- **当前任务上下文**：由 LangGraph 运行时 State 管理，不无差别追加到原始消息历史。
- **运行时流程**：Context Builder 每次模型调用前重建输入，复用有效检索结果，仅在出现信息缺口时补充检索；Token Budget Manager 负责预算、优先级和安全裁剪，必须保持工具调用链完整。
- **权威性与安全**：PostgreSQL 是权威数据源，Qdrant 是可重建索引。所有检索结果注入前必须回查权威数据并校验用户归属、权限、有效状态、版本和来源。
- **向量索引同步**：需要向量化的记忆和知识 Chunk 通过 PostgreSQL Transactional Outbox 与独立 Worker 同步；摘要不向量化。
- **Agent 范围**：当前按单 Agent 实施，不引入 Multi-Agent 协作框架。
- **设计与数据库状态**：上下文总体架构和数据模型已确认；九张 PostgreSQL 表的 DDL 已执行，并由用户确认数据库结构验证通过。
- **会话摘要实现状态**：摘要主表和历史版本表 ORM、Repository、ConversationSummaryService 已实现；Chat API 曾接入摘要生成调用，但当前自动摘要调用已暂时注释。Service 支持首次全量摘要、增量摘要、消息变化识别、历史 Checkpoint 基准读取、版本追加、当前版本指针推进及并发冲突检测。
- **其他上下文能力状态**：用户长期记忆基础模型、Service 及 8 个管理工具已有代码；Qdrant、Embedding、知识上下文、Context Builder、Token Budget Manager 和 Outbox Worker 尚未实现。
- **验证状态**：以上实现状态仅表示对应代码存在或保留了历史验证记录，不代表当前自动摘要调用处于启用状态，也不代表所有异常场景均已通过运行验证。不得将数据库结构就绪或代码存在描述为功能已验证。
- **文档依据**：[上下文管理架构](docs/architecture/context-management.md)、[向量索引](docs/architecture/vector-indexing.md)、[ADR-008](docs/adr/ADR-008-transactional-outbox.md)、[ADR-010](docs/adr/ADR-010-qdrant.md)、[ADR-011](docs/adr/ADR-011-context-management-principles.md)。


### 3.8 持久化数据模型设计基线

- 会话摘要、用户长期记忆、知识资产/文档/Chunk 及 Outbox 的详细字段、约束和索引以 [上下文管理](docs/architecture/context-management.md) 与 [向量索引](docs/architecture/vector-indexing.md) 为准；本文件不重复维护字段清单。
- 会话摘要 `conversation_id` 使用 UUID，关联 `lc_conversations.id`（业务 Conversation ID）；通过业务会话记录中的 `thread_id` 定位 LangGraph Checkpointer。二者不得混用。
- 所有新表中的 `user_id` 与现有工程保持 `VARCHAR(128)`。
- 用户记忆由主表管理生命周期状态（`active`、`archived`、`deleting`）；版本表只保存不可变历史版本，旧版本通过当前版本指针自然成为历史版本，不设置版本状态。记忆业务键唯一约束为 `(user_id, memory_type, memory_key)`。
- 用户记忆 Point ID 按记忆 ID 与版本确定性生成，不同版本隔离；Outbox 通过唯一 `idempotency_key` 保证同一逻辑操作幂等。
- 用户记忆彻底删除采用逻辑删除、Outbox 清理全部版本 Qdrant Point、确认成功后物理删除 PostgreSQL 主表和版本表。
- 知识资产删除时，Asset 与全部子 Document 标记为 `deleting`，每个 Document 创建一个 `knowledge.index.delete` Outbox 事件；Worker 清理对应 Qdrant Point 和文件。全部外部清理成功后，按 Chunk → DocumentVersion → Document → Asset 顺序物理删除 PostgreSQL 数据，不新增 Asset 级事件。
- 知识 Document 的 Outbox `aggregate_version` 表示该聚合对象的事件顺序；索引事件使用对应文档版本号，删除事件使用 `(current_version or 0) + 1`，即当前版本号加 1；从未创建文档版本时取 1。
- 上述业务规则为已确认设计；九张 PostgreSQL 表结构已创建并由用户确认验证通过，但应用层持久化实现、Qdrant 索引、Worker 和删除流程尚未实现。
