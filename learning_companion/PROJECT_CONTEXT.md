# AI Learning Companion 项目上下文

> 工程协作权威入口：维护工程边界、必须遵守的约束、技术基线和文档导航。产品需求、专题设计、架构决策和详细实施状态由对应文档维护。

## 1. 项目定位与工程边界

- `learning_companion/` 是仓库唯一有效的企业级落地工程。
- `book/` 用于书籍学习、源码分析和独立实验；其实现不代表本工程已实现。
- 根目录 `server/` 已作废，不再开发、维护或验证新功能。
- 两个有效工程独立管理，目录、依赖、配置、运行入口和实现状态不得混淆。
- 产品需求见 [产品需求](docs/product/product-requirements.md)，总体架构见 [系统架构](docs/architecture/system-architecture.md)。

## 2. 架构与技术基线

- 第一阶段采用单 Agent + 多领域 Service + Tool Calling。
- LangGraph 是唯一 Agent 执行与状态编排框架；LangChain 提供模型、Prompt、Tool、Retriever 等组件。
- 技术栈：Python 3.14、FastAPI、LangChain、LangGraph、PostgreSQL、SQLAlchemy 2.0 Async ORM、psycopg 3。
- 本地模型服务首选 Ollama。
- Qdrant 已确定为统一向量数据库；项目自建 Collection 统一使用 `ls_` 前缀。当前规划包括 `ls_conversation_summaries`、`ls_decision_memories`、`ls_knowledge_chunks` 和 `ls_user_memories`；Embedding 使用本地 Ollama 的 `qwen3-embedding:4b`，业务层依赖 `langchain_core.embeddings.Embeddings` 抽象。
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
- 临时错误采用带随机抖动的指数退避，最多尝试 8 次；失败事件保留错误信息并等待人工处理。
- 同一业务对象按版本顺序处理；失败事件默认阻塞该对象后续版本。核验 PostgreSQL 当前版本后，才可将旧事件标记为 `superseded`。
- 稳定 Point ID 保证重复操作幂等。租约不能为 Qdrant 外部写入提供原子 fencing，仍需版本核验、对账和重建机制最终收敛。
- 不引入 Celery、Kafka 或 Redis 作为消息中间件。
- 详细设计见 [向量索引](docs/architecture/vector-indexing.md) 和 [ADR-008](docs/adr/ADR-008-transactional-outbox.md)。

### 3.7 上下文管理

- Qdrant Collection 命名统一使用 `ls_` 前缀：`ls_conversation_summaries`、`ls_decision_memories`、`ls_knowledge_chunks`、`ls_user_memories`。所有配置、代码常量、Outbox 索引同步目标均使用完整 Collection 名称。

- Checkpointer 保存完整原始 Agent State；Context Builder 每轮构建模型输入，不裁剪或替换原始历史。
- 上下文可组合近期消息、历史摘要、重要决策、业务状态和知识检索结果。
- 摘要增量更新并定期全量校准；重要决策独立存储。
- Token 预算必须预留 System Prompt、工具定义、本轮消息及模型输出空间；裁剪不得破坏工具调用链。
- Context Builder 在每次 LLM 调用前构建模型输入；重建输入不代表每轮重复全部检索，应复用有效检索结果并按需补充。
- 上下文检索区分历史摘要/决策记忆/用户长期记忆、知识库 RAG 和业务数据查询；业务事实通过领域 Service 查询权威数据源，不以向量检索替代。
- 检索结果注入模型前必须执行来源与权限校验；不得将大量检索正文无差别写入原始 `state["messages"]`。
- 上下文工程按单 Agent 阶段实施，但必须保留 Multi-Agent 扩展兼容性：共享数据服务、会话级隔离、Agent 工作上下文独立管理，以及任务上下文的受控传递。
- 不默认共享 Agent 内部状态；跨 Agent 传递上下文时必须保留来源信息并执行权限校验。当前不引入多 Agent 协作框架，具体协作协议和编排机制留待后续专题设计。
- 对话摘要、重要决策和用户长期记忆的正文及元数据保存在 PostgreSQL，Qdrant 保存向量和必要 Payload；PostgreSQL 是权威数据源，Qdrant 是可重建的语义检索索引。
- 用户长期记忆采用 PostgreSQL + Qdrant 混合存储，由 User Memory Service 统一管理创建、更新、检索和失效；记忆按版本追加，旧版本标记为 `superseded`，主动失效使用 `invalidated` 状态。具体字段、约束和 Payload 结构由后续数据模型专题确定。
- 检索结果必须回查 PostgreSQL，并执行用户归属、有效状态、版本和来源校验。
- 详细设计见 [上下文管理](docs/architecture/context-management.md) 和 [ADR-009](docs/adr/ADR-009-context-management.md)。

## 4. 开发环境与依赖管理

- 使用 Conda 管理 Python 环境；运行时依赖写入 `pyproject.toml` 的 `[project].dependencies`。
- 新增依赖后，在激活的 Conda 环境执行 `python -m pip install -e .`。
- 使用 `python -m pip`；不使用 uv 管理本项目依赖或虚拟环境。
- 本项目独立管理依赖和运行环境，不默认复用 `book/` 环境。

## 5. 项目协作与变更规范

1. 开始或继续专题前，核实目标分支最新提交，读取本文件、相关专题文档、配置和实际源码。
2. 先讲清原理和业务问题，再提交完整设计方案，说明模块职责、调用链、异常处理和边界。
3. 一个专题涉及的文件、依赖、配置、SQL 和文档内容应一次性完整交付。
4. 用户负责代码编写和运行；助手负责方案、代码分析和调试。未经明确授权，不直接修改业务代码。
5. 未经用户确认，不调整已确认的业务模块、架构、技术选型和业务规则。
6. 修改 GitHub 前先读取最新内容、提出方案并等待确认；修改后重新读取核对。
7. 文档优先融合现有内容，避免重复和冲突；未确认事项必须标明状态。
8. 专题未完成和验证前，不擅自切换到下一专题。

## 6. 状态定义

- **设计已确认**：用户明确认可的产品、架构或技术方案。
- **已实现**：代码已经完成。
- **已提交**：代码已进入目标分支。
- **待验证**：已实现但尚未完成实际验证。
- **已验证**：有用户实际运行反馈或可核验执行结果。
- **未实现 / 未开展**：尚未完成编码 / 尚未开始。

不得将设计描述为实现，不得将代码已提交描述为运行成功。详细实现状态以 [实施状态](docs/implementation/IMPLEMENTATION_STATUS.md) 为准。

## 7. 项目文档导航

- [README](README.md)：项目入口与文档导航。
- [产品需求](docs/product/product-requirements.md)：产品定位、用户需求和业务领域。
- [系统架构](docs/architecture/system-architecture.md)：总体业务与技术架构。
- [上下文管理](docs/architecture/context-management.md)：上下文构建、摘要和决策记忆。
- [向量索引](docs/architecture/vector-indexing.md)：Qdrant、Embedding、Collection、Outbox 与 Worker。
- [架构决策记录](docs/adr/README.md)：ADR-001～ADR-010。
- [实施状态](docs/implementation/IMPLEMENTATION_STATUS.md)：实际实现范围与用户验证结果。
- 仓库根目录 [AGENTS.md](../AGENTS.md)：全仓库协作规范。
