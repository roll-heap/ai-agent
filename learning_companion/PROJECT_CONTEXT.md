# AI Learning Companion 项目上下文

> 本文件是 `learning_companion/` 的工程权威上下文，维护工程边界、已确认架构基线、技术决策、工程约束和当前实现状态。
>
> 产品需求、业务设计及长期架构规划见 [产品需求与总体架构设计](docs/AI_Learning_Companion_产品需求与总体架构设计.md)。

## 1. 项目定位与工程边界

- 项目目录：`learning_companion/`。
- 产品定位：个人专属 AI 学习导师，以个人知识资产为基础，帮助用户管理学习目标、理解知识、深入阅读、开展实践并沉淀学习记忆。
- `learning_companion/` 是本仓库唯一有效的企业级落地工程；后续企业级架构设计、业务开发和工程实践均以本项目为准。
- `book/` 用于书籍学习、原始代码分析和独立实验。书籍实验或独立实践不代表本项目已实现对应能力。
- 根目录 `server/` 已作废，仅保留历史代码和文档供追溯，不再开发、维护或验证新功能；其中的架构、代码和实现状态不属于本项目当前事实依据。确需参考时，必须重新分析其适用性。
- 两个有效工程独立管理，项目目录、依赖、配置、运行入口和实现状态不得混淆。

## 2. 架构基线

### 2.1 业务模块

第一阶段按六个业务领域组织，具体产品职责见产品架构文档：

1. 学习管理：学习目标、计划、进度和学习评估。
2. 知识管理：文档、笔记、知识资产、检索和知识关联。
3. 深度阅读：文档解析、章节分析、原文问答和阅读笔记。
4. 教学互动：知识讲解、苏格拉底式提问和答疑。
5. 实践指导：实验任务、代码分析和问题调试。
6. 学习记忆：学习记录、长期记忆、薄弱点和复习计划。

个人知识资产层为各领域提供共享的原始文档、结构化知识、索引、学习记录和知识关系。

### 2.2 Agent 架构

**已确认的第一阶段架构：单 Agent + 多领域 Service + Tool Calling。**

- 单个 AI 学习导师 Agent 是统一入口，负责意图识别、任务规划、上下文管理和工具调度。
- 六个业务领域以 Service 组织，领域 Service 承担业务规则，不按业务模块拆分为六个 Agent。
- Agent 通过 Tool Calling 调用领域 Service。
- LangChain 提供模型接入、Prompt、Tool、Retriever 和 RAG 等应用组件。
- LangGraph 是唯一的 Agent 执行与状态编排框架，负责工作流执行、状态流转和受控工具调用循环；不另行实现平行的 Agent Loop。
- 第一阶段支持云端模型和本地模型，本地模型服务首选 Ollama。

后续是否演进为专业 Agent 或 Multi-Agent，取决于职责独立性、协作复杂度和实际收益；这是候选演进方向，不是当前必须实现的架构。

### 2.3 状态与记忆边界

必须区分以下信息，不得将其混为一体：

- **Session**：当前会话的对话历史和连续性。
- **Trajectory**：学习活动中的过程与交互轨迹。
- **User Long-term Memory**：跨会话保留的相对稳定的用户背景、认知特点和学习偏好。
- **Business State**：学习目标、计划、进度、知识掌握状态等可持续更新的业务数据。
- **Knowledge Retrieval**：为当前任务检索到的知识资料及其来源。

上下文组装应按任务选择信息。模型推断出的用户特征不能无条件覆盖用户明确表达的信息。

## 3. 技术栈与基础设施决策

### 3.1 已确认技术栈

| 层次 | 技术与职责 |
|---|---|
| 语言与运行环境 | Python 3.14 |
| API | FastAPI |
| LLM 应用组件 | LangChain |
| Agent 执行与状态编排 | LangGraph，唯一 Agent 工作流框架 |
| 本地模型服务 | Ollama |
| 关系型数据库 | PostgreSQL |
| ORM 与数据库访问 | SQLAlchemy 2.0 Async ORM |
| PostgreSQL 异步驱动 | psycopg 3 |
| 业务数据库连接池 | SQLAlchemy AsyncEngine 统一管理 |
| 图状态持久化 | LangGraph Checkpointer 使用独立 psycopg 异步连接池 |

云端模型供应商及具体集成包按实际模型选择。

### 3.2 数据库与事务边界

- FastAPI 数据库依赖创建请求级 `AsyncSession`，并统一管理 HTTP 请求级事务。
- 请求正常完成时提交，发生异常时回滚；事务在响应发送前结束，随后关闭 Session。
- 同一 HTTP 请求中的多个 Service / Repository 操作共享该请求事务。
- Service 和 Repository 不自行开启、提交或回滚事务。
- 非 HTTP 入口（例如独立后台任务）必须由其应用入口显式建立事务边界。
- LangGraph Checkpointer 使用独立的 psycopg 异步连接池和 PostgreSQL 持久化表，不经过 SQLAlchemy ORM，也不与业务数据库事务组成同一个原子事务。
- 当前阶段不引入 Alembic。

### 3.3 尚待评估的基础设施

向量索引或向量数据库、文档解析与 OCR、Embedding、Reranker、文件存储，以及云端模型供应商和用户数据备份方案，均结合实际需求评估后再确定，不提前引入无明确用途的组件。

## 4. 核心工程约束

### 4.1 数据关联与完整性校验

**全局决策：关联关系由普通 ID 字段表达，关联完整性由业务代码显式校验与控制，不依赖数据库外键约束、数据库级联或 ORM 级联。**

1. 关联 ID 使用普通数据库字段保存，例如 `goal_id`、`plan_id`；数据库表结构和 ORM 模型均不声明外键约束，不使用 SQLAlchemy `ForeignKey`。
2. 新增关联数据时，由 Service / Repository 显式检查被关联记录是否存在、是否属于当前用户，再写入关联 ID。
3. 查询关联数据时，使用明确 SQL JOIN 条件或分步查询，不依赖 ORM `relationship` 隐式加载。
4. 修改关联 ID 前，必须校验目标记录存在、用户归属及业务规则。
5. 删除主记录前，业务代码显式检查是否存在引用记录；按业务规则拒绝删除或明确处理关联数据，不依赖数据库外键异常完成业务校验。
6. ORM 不使用 `relationship`、`cascade`、`delete-orphan`、`passive_deletes` 等自动级联或隐式关联配置。
7. 多条关联操作必须处于同一业务事务中，事务边界遵循本项目统一数据库依赖管理规则。

### 4.2 数据库表命名规范

- 本项目后续新建的 PostgreSQL 表统一使用 `lc_` 前缀，表名采用小写 snake_case，例如 `lc_conversation_summaries`、`lc_decision_memories`、`lc_knowledge_chunks` 和 `lc_vector_index_outbox`。
- 该规范适用于后续新增的业务表及项目自行定义的基础设施表；现有表不因该规范而要求重命名。

### 4.3 身份与数据隔离

- `user_id` 来自统一身份依赖；当前阶段按项目已实现的 Mock 身份方式提供。
- 业务代码必须基于可信身份执行用户数据隔离，不信任客户端传入的 `user_id`。
- 新增、查询、修改和删除用户数据时，必须在业务查询或写入条件中落实用户归属校验。
- 未来接入 OIDC 时，只替换统一身份依赖，不改变业务层对可信 `user_id` 的使用方式。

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

### 4.4 Agent 与工具安全

- 工具必须进行参数校验、权限校验和执行边界控制。
- 对有副作用的工具，应考虑明确授权、幂等性和重复调用风险。
- 防范 Prompt Injection、越权访问、用户数据泄露和凭证暴露。
- 根据实际场景处理超时、重试、异常、日志、可观测性、模型成本和资源限制。
- 模型不能根据日期、上下文暗示或自身推断擅自修改用户业务状态；涉及用户意图的状态变更必须以用户明确表达为依据。

## 5. 开发环境与依赖管理

- 使用 Conda 管理本项目 Python 版本和虚拟环境。
- 使用 `pyproject.toml` 的 `[project].dependencies` 声明运行时依赖及版本范围。
- 新增依赖时，先更新 `pyproject.toml`，再在已激活的 Conda 环境中执行 `python -m pip install -e .`。
- 使用 `python -m pip` 执行 pip 操作，确保依赖安装到当前激活环境。
- 不使用 uv 管理本项目依赖或虚拟环境，不使用 `uv add`、`uv sync` 等命令。
- 本项目独立管理依赖和运行环境，不默认复用 `book/` 的环境。

## 6. 项目协作与变更规范

本项目同时遵循仓库根目录 `AGENTS.md` 的全局协作规范。

### 6.1 专题开发流程

1. 开始或继续专题前，核实目标 GitHub 分支最新提交，读取本文件、相关专题文档、配置和实际源码。
2. 先讲清原理和业务问题，再提交完整设计方案，说明模块职责、调用链、关键逻辑、异常处理和边界。
3. 一个专题涉及的新增与修改文件、依赖、配置、SQL 和文档内容应一次性完整交付，避免拆成零散文件逐个推进。
4. 用户负责编写和运行代码；助手负责方案设计、代码分析、完整代码建议和问题调试。未经用户明确授权，不直接修改业务代码。
5. 用户反馈实现和手工验证结果后，再基于最新源码统一检查和修正。不得仅凭代码已生成或已提交推断运行成功。
6. 专题经用户验证后，更新相关文档，准确记录决策、实现范围和验证状态，再进入下一专题。

### 6.2 变更与文档维护

- 未经用户确认，不调整已确认的业务模块、总体架构、技术选型和业务规则。
- 实质性架构或技术方案变更，先说明原因、影响和完整方案，等待用户确认。
- 修改 GitHub 前先读取目标分支最新内容，提出方案并等待确认；修改后重新读取核对。
- 文档优先融合现有内容，避免重复、冲突和无依据的历史信息；只记录已确认事实和决策，未确认内容必须标明状态。
- 一个专题尚未完成和验证前，不擅自切换到下一个专题。

### 6.3 状态标记

必须区分：

- **设计已确认**：用户明确认可的产品、架构或技术方案。
- **已实现**：代码已经完成。
- **已提交**：代码已进入目标分支。
- **已验证**：有用户实际运行反馈或可核验执行结果。
- **待验证**：代码已提供或实现，但尚未完成实际验证。
- **未实现 / 未开展**：尚未完成编码 / 尚未开始。

不得将设计描述为实现，不得将代码已提交描述为运行成功，也不得将局部能力描述为完整产品闭环。

## 7. 当前实现状态

> 本节是当前工程实现与验证状态的唯一集中记录。产品目标和长期规划见产品架构文档；不得根据目标架构反推实现状态。

### 7.1 已实现并经用户手工验证

- **应用与可观测性**：FastAPI 应用启动入口已实现；Loguru 日志与 OpenTelemetry 请求追踪已接入并验证。
- **数据库基础设施**：PostgreSQL / SQLAlchemy 2.0 Async ORM 基础设施已实现。使用 psycopg 3 异步驱动、SQLAlchemy AsyncEngine 和连接池；FastAPI lifespan 管理 Engine 生命周期，统一数据库依赖提供请求级 AsyncSession 和事务边界。数据库连通性、健康检查正常与异常场景、连接恢复行为均已由用户验证。
- **请求级事务**：统一数据库依赖通过 `session.begin()` 管理 HTTP 请求事务，正常完成提交、异常回滚；Service / Repository 不管理事务生命周期。用户已完成数据库迁移及相关手工验证。
- **模型接入**：通过 LangChain 统一模型工厂接入 Ollama，模型调用已验证。
- **LangGraph 状态与执行图**：已定义 `TutorState`，使用 `messages` 和 `add_messages`；已实现包含 `agent` 与 `tools` 节点的 Tool Calling 图，通过条件边执行受控工具调用循环。
- **Checkpointer**：使用 `langgraph-checkpoint-postgres` 的 `AsyncPostgresSaver`，通过独立 psycopg AsyncConnectionPool 管理连接；FastAPI lifespan 管理连接池生命周期，并调用 `checkpointer.setup()` 初始化其数据表。
- **Conversation 会话管理**：会话创建、列表、详情、标题修改和归档 API 已实现；查询按 `conversation_id + user_id` 校验归属，已完成手工验证。
- **Chat 与 Conversation 关联**：`POST /chat` 接收 `conversation_id` 和 `message`，服务端校验会话归属并读取会话对应的 `thread_id` 后调用 LangGraph；不存在或不属于当前用户返回 HTTP 404，归档会话返回 HTTP 409，拒绝额外请求字段。已完成手工验证。
- **多轮上下文持久化与隔离**：每个 Conversation 使用独立 `thread_id`；同一会话跨请求及 FastAPI 重启后可恢复上下文，不同会话之间相互隔离，已由用户手工验证。
- **学习目标工具链**：已实现并由用户手工验证 `create_learning_goal`、`list_learning_goals` 和 `update_learning_goal`。工具通过 ToolContext 注入可信 `user_id` 和请求级 AsyncSession，经 LearningService / LearningGoalRepository 访问 PostgreSQL。
- **学习目标业务规则**：列表查询按当前用户过滤并按创建时间倒序；更新按 `goal_id + user_id` 定位，只修改用户明确指定的 `title`、`description`、`target_date`、`status`。状态值为 `active`、`completed`、`paused`；仅在用户明确表达状态变更意图时修改，Agent 不得自行推断。目标不明确时先查询或澄清，不得猜测。创建、查询和更新能力（包括状态修改）已由用户手工验证。
- **学习计划创建与阶段拆分**：已实现 `LearningPlan` 和 `LearningPlanStage` 数据模型及对应数据库表；一个学习目标允许关联多个学习计划，每个计划包含按 `stage_order` 排序的多个阶段。通过 LearningService / Repository 完成目标归属校验和计划、阶段数据持久化。用户已完成数据库迁移及手工核对，确认计划主记录、阶段记录、关联 ID、阶段顺序及阶段内容均正确。
- **学习计划两阶段确认**：已实现 `prepare_learning_plan` 和 `confirm_create_learning_plan`。准备阶段校验目标归属并将草案保存到 LangGraph State，不写入业务数据库；只有用户当前消息明确确认时才正式创建，成功后清空草案。用户已验证草案生成、Checkpointer 持久化、应用重启后同一会话恢复草案，以及确认创建后清空草案。
- **待确认草案生命周期管理**：已实现并注册 `cancel_pending_learning_plan`。取消时将 State 中的 `pending_learning_plan` 置为 `None`，并通过当前 `tool_call_id` 返回工具消息；没有待确认草案时返回明确提示。该工具不访问业务数据库，不会删除已创建的学习计划。用户已通过实际对话验证取消草案后无法继续确认保存，且学习目标仍保留。

### 7.2 当前实现边界与未实现能力

- 当前 Agent 图已具备基础模型调用和 Tool Calling 循环，已接入学习目标创建、列表查询、更新，以及学习计划草案准备、确认创建和取消草案工具。
- Conversation 与 Chat 的基础会话管理、归属校验、会话隔离和 Checkpointer 状态恢复已实现；这不代表上下文裁剪、Token 控制和摘要压缩已实现。
- 学习目标创建、查询和更新已实现；学习计划创建与阶段拆分、两阶段确认及待确认草案取消已实现并完成用户手工验证。
- 六个领域 Service 体系尚未完整落地；知识管理、深度阅读、教学互动、实践指导和学习记忆领域工具尚未实现。
- RAG、文档导入、解析、切分、索引、知识检索和原文来源追踪尚未实现。
- 用户长期记忆、学习轨迹和业务状态持久化尚未实现。
- 上下文管理与压缩专题尚未开展，包括 Token 数量控制、历史消息裁剪、摘要压缩及压缩上下文注入 Agent。
- 完整单 Agent 业务编排和第一阶段产品闭环尚未完成。

- **向量索引基础设施与 Outbox Worker**：Qdrant 部署、Embedding Provider 抽象、Transactional Outbox 表与事件生产、独立 Worker 进程、事件领取/租约/重试/并发控制均为设计已确认，尚未实现或验证。

### 7.3 当前后续专题

下一专题为**上下文管理与压缩**，范围包括：
- 对话历史管理；
- Token 数量控制；
- 历史消息裁剪；
- 上下文摘要与压缩；
- 将压缩后的上下文正确注入 Agent。

专题范围以用户后续确认的设计方案为准。

## 8. 项目文档导航

- [README.md](README.md)：项目入口与运行说明。
- [产品需求与总体架构设计](docs/AI_Learning_Companion_产品需求与总体架构设计.md)：产品需求、业务架构、领域模型、上下文与知识架构、技术架构及版本演进。
- 仓库根目录 [AGENTS.md](../AGENTS.md)：全仓库协作规则。
