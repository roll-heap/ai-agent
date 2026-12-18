# AI Learning Companion 项目上下文

> 本文件维护 `learning_companion/` 项目的定位、架构基线、技术决策和实现状态。产品需求及总体架构详见 [产品需求与总体架构设计](docs/AI_Learning_Companion_产品需求与总体架构设计.md)。

## 工程边界与唯一落地入口

- `learning_companion/` 是本仓库唯一有效的企业级落地工程，后续企业级架构设计、业务开发、测试和工程实践均以本项目为准。
- 仓库根目录 `server/` 已作废，仅保留历史代码和文档用于追溯，不再继续开发、维护或验证新功能。
- `server/` 中的架构、代码和实现状态不属于本项目当前事实依据，不得直接迁移或默认复用。确需参考时，必须重新分析其适用性，并遵循本项目当前已确认的架构和技术决策。
- `book/` 继续承担书籍学习、原始代码分析和独立实验；其中的实验结果不代表本项目已经实现对应能力。

## 一、项目定位

- 项目目录：`learning_companion/`
- 产品定位：个人专属 AI 学习导师。
- 核心目标：以个人知识资产为基础，帮助用户管理学习目标、理解知识、深入阅读、开展实践，并沉淀学习记忆。
- 项目性质：独立 Python 项目，与仓库中的 `book/` 独立管理。

## 二、核心业务模块

第一阶段按六个业务模块组织：

1. 学习管理：目标、计划、进度、学习评估。
2. 知识管理：文档、笔记、知识检索、知识关联。
3. 深度阅读：文档解析、章节分析、内容问答。
4. 教学互动：知识讲解、苏格拉底式提问、答疑。
5. 实践指导：实验任务、代码分析、问题调试。
6. 学习记忆：学习记录、薄弱点、复习计划。

个人知识资产层为六个业务模块提供共享的原始文档、结构化知识、向量索引、学习记录和知识关系。

## 三、Agent 架构基线

### 第一阶段

采用单个 AI 学习导师 Agent 作为统一入口，协调六个业务领域 Service。Agent 负责意图识别、任务规划、上下文管理和工具调度；领域 Service 承担具体业务规则，通过 Tool Calling 暴露能力。

第一阶段技术基线：
- 单个 AI 学习导师 Agent；
- 六个业务领域 Service；
- 使用 LangChain 提供模型接入、Prompt、Tool、Retriever 和 RAG 等组件能力；
- 使用 LangGraph 作为唯一的 Agent 执行与状态编排框架，负责工作流执行、状态流转和受控的工具调用循环；
- 通过 Tool Calling 调用领域 Service；
- 基础上下文管理与基础 RAG；
- 同时支持云端模型和本地模型，本地模型服务首选 Ollama。

LangGraph 是第一阶段唯一的 Agent 工作流执行与状态编排框架，不另行实现一套平行的 Agent Loop。第一阶段仍然是单 Agent，不引入 Multi-Agent；六个业务领域继续以 Service 组织，不按业务模块拆分为六个 Agent。具体 State、节点、边、Checkpointer 和持久化策略在实现设计阶段结合业务流程确定。

### 后续演进

随着学习深入，结合 Agent 协作、任务规划和状态管理等技术，评估将学习管理、知识管理、深度阅读、教学互动、实践指导和学习记忆等领域逐步演进为专业 Agent。

六个专业 Agent 是候选演进方向，不是当前必须实现的固定架构。是否拆分及其顺序应由职责独立性、协作复杂度和实际收益决定。

## 四、记忆与状态边界

需要区分：
- Trajectory：学习过程和交互轨迹；
- User Long-term Memory：用户长期知识背景、认知特点和学习偏好；
- Business State：学习计划、进度和知识掌握状态。

Session 对话历史、用户长期记忆、业务状态和知识检索结果不得混为一体。

## 五、技术栈与待评估事项

已确认的基础技术栈：
- Python：3.14；
- API 接入层：FastAPI；
- LLM 应用组件层：LangChain，负责模型接入、Prompt、Tool、Retriever 和 RAG 等组件；
- Agent 执行与状态编排层：LangGraph，作为唯一的 Agent 工作流执行框架；
- 本地模型服务：Ollama；
- 关系型数据库：PostgreSQL；数据库访问层采用 SQLAlchemy 2.0 Async ORM，使用 psycopg 3 作为 PostgreSQL 异步驱动，由 SQLAlchemy AsyncEngine 统一管理连接池；FastAPI 数据库依赖创建请求级 AsyncSession，并统一管理请求级事务；
- 模型接入：同时支持云端和本地模型，云端模型供应商及具体集成包按实际模型选择。

### 数据关联与完整性校验约束

本项目统一采用显式数据关联策略。关联关系及其完整性由业务代码负责管理和校验，不依赖数据库外键约束或 ORM 自动级联行为。

1. **关联字段**：关联 ID 使用普通数据库字段保存，例如 `goal_id`、`plan_id`；数据库表结构和 ORM 模型均不声明外键约束，不使用 SQLAlchemy `ForeignKey`。
2. **新增**：由 Service / Repository 显式检查被关联记录是否存在、是否属于当前用户，再创建关联记录并写入关联 ID。
3. **查询**：需要关联数据时，通过明确的 SQL JOIN 条件或分步查询获取，不依赖 ORM `relationship` 隐式加载。
4. **修改**：由业务代码明确查询和更新关联记录；修改关联 ID 前，必须校验目标记录存在且满足用户归属及业务规则。
5. **删除**：删除主记录前，由业务代码显式检查是否存在引用该记录的关联数据；根据业务规则决定拒绝删除，或按明确顺序处理关联记录。不得依赖数据库外键报错进行业务校验。
6. **ORM 配置**：不使用 `ForeignKey`、`relationship`、`cascade`、`delete-orphan`、`passive_deletes` 等外键或自动级联、隐式关联配置。
7. **事务管理**：涉及多个关联记录的操作必须处于同一业务事务中，事务由统一的数据库依赖管理，Service 和 Repository 不自行提交或回滚事务。

核心原则：关联关系由普通 ID 字段表达，关联存在性、用户归属和删除限制均由业务代码显式校验与控制；数据库不通过外键约束替代业务校验，也不执行自动级联操作。

尚待评估：向量索引、文档解析、Embedding、Reranker 和文件存储。LangGraph Checkpointer 已采用 PostgreSQL 持久化实现并完成验证。数据库访问层采用 SQLAlchemy 2.0 Async ORM；Conversation ORM 模型、Repository 和 ConversationService 已实现。HTTP 请求级事务由 FastAPI 数据库依赖统一管理，Service 和 Repository 不负责事务开启、提交或回滚。当前阶段不引入 Alembic。

### 开发环境与依赖管理

- 使用 Conda 管理本项目的 Python 版本和虚拟环境。
- 使用 `pyproject.toml` 的 `[project].dependencies` 声明项目运行时依赖及版本范围。
- 在激活的 Conda 环境中，使用 `python -m pip` 安装项目及其依赖。
- 新增依赖时，必须先更新 `pyproject.toml`，再执行 `python -m pip install -e .`。
- 不使用 uv 管理本项目的依赖或虚拟环境，不使用 `uv add`、`uv sync` 等命令。
- 执行 Python 和 pip 命令时，使用 `python -m pip`，确保依赖安装到当前激活的 Conda 环境。

本项目独立进行技术选型和工程实现。已确认上述基础框架及 PostgreSQL + SQLAlchemy 2.0 Async ORM 数据访问方案；向量存储仍需结合实际需求评估，具体模型供应商按实际模型选择。书籍实验及独立实践可以作为知识参考，但不能直接视为本项目实现。

## 六、工程协作与质量约束

本项目遵循仓库根目录 `AGENTS.md` 的全局协作规范。以下要求特别适用于本项目。

### 6.1 专题协作流程

项目开发以专题为单位推进。一个专题应尽可能整体完成，不将同一专题拆成大量零散步骤，也不在每完成一个文件后就中断等待确认。

每个专题按以下流程协作：

1. **核实项目现状**：开始或继续专题前，先核实目标 GitHub 分支的最新提交，读取 `PROJECT_CONTEXT.md`、相关专题文档、配置和实际源码；以最新代码为事实依据，不凭历史对话或旧版本内容推断当前实现。
2. **整体设计与交付**：结合现有工程结构，一次性提交该专题的完整设计和实现方案，说明模块职责、调用链、关键设计、异常处理和实现边界。
3. **一次性提供完整代码**：列出专题涉及的全部新增和修改文件，并按准确路径提供完整代码；同时给出必要的依赖变更、配置、数据库 SQL、测试代码和项目文档修改内容。不得只给局部代码片段，再要求用户逐个文件推进。
4. **用户负责编码和验证**：代码由用户编写，用户在本地运行程序、执行测试并反馈结果。未经用户明确授权，助手不得直接修改 GitHub 仓库中的业务代码。
5. **统一检查与调试**：用户完成该专题编码和验证后，助手再基于用户提交的最新代码和实际反馈统一检查，分析问题并给出完整修正建议；不以代码已生成或已提交推断功能运行成功。
6. **更新文档并完成专题**：专题实现经用户验证后，整理并更新相关项目文档，准确记录设计决策、实现范围和验证状态，再进入下一个专题。

### 6.2 变更与确认约束

- 未经用户确认，不调整已确认的业务模块、总体架构、技术选型和项目技术决策。
- 涉及架构、技术方案、项目结构或业务规则的实质性变更，先说明原因、影响和完整方案，等待用户确认后再执行。
- 用户明确要求修改项目文档时，应先读取最新文档，基于现有内容融合修改，避免重复、冲突或覆盖已有决策；修改后重新读取核对。
- 未经用户明确授权，不直接修改 GitHub 仓库中的业务代码；用户负责编写和运行代码，助手负责方案设计、完整代码交付、代码审查和问题调试。
- 一个专题尚未完成和验证前，不擅自切换到下一个专题。

### 6.3 工程质量要求

- 技术方案从实际业务需求出发，优先采用成熟、稳定且与现有工程一致的框架和组件，说明必要的选择依据、限制和维护成本，避免为学习某项技术而强行引入依赖或过度设计。
- 代码关注模块职责、输入校验、异常处理、可维护性和必要测试。
- Agent 工具调用关注权限控制、参数校验、执行边界、幂等性和副作用。
- 防范 Prompt Injection、越权访问、用户数据泄露和凭证暴露。
- 根据实际场景考虑超时、重试、日志、可观测性、成本和资源限制。
- 严格区分设计方案、代码已编写、已提交、运行成功、测试通过和业务验收等状态；只有获得用户反馈或可核验的执行结果后，才能标记为已验证。

## 七、实现状态

### 已实现并经用户手工验证

- FastAPI 应用启动入口：已实现；支持通过 `main.py` 中的 `main` 入口启动。
- Loguru 日志与 OpenTelemetry 请求追踪：已实现并完成验证。
- PostgreSQL / SQLAlchemy 基础连接设施：已实现并经用户手工验证。通过 SQLAlchemy 2.0 `create_async_engine` 创建 `AsyncEngine`，使用 psycopg 3 异步驱动，由 Engine 统一管理连接池；在 FastAPI lifespan 中创建并释放 Engine。FastAPI 数据库依赖通过 `async_sessionmaker` 创建请求级 `AsyncSession`，并使用 `session.begin()` 统一管理请求事务：请求正常完成时提交，异常时回滚，事务在 HTTP 响应发送前结束，随后关闭 Session。路由通过统一的 `DatabaseSession` 类型别名注入 Session，Service 和 Repository 不自行管理事务。`/test/database` 的 `SELECT 1` 连通性测试已验证；`/health/database` 已验证正常场景返回 HTTP 200，以及 SQL 执行异常场景返回 HTTP 503。连接池启用了 `pool_pre_ping`，用于在连接取出时检测失效连接。 请求级事务的自动提交与回滚机制已实现，尚待用户本地验证。
- LangChain 模型接入：通过统一模型工厂接入 Ollama，模型调用已验证。
- LangGraph 状态定义：`agent/state.py` 中已定义 `TutorState`，以 `messages` 保存消息，并使用 `add_messages` 作为状态合并器。
- LangGraph Agent 工具调用图：`agent/graph.py` 中已实现 `build_tutor_graph(chat_model, checkpointer)`，使用 `ToolContext` 作为运行时上下文，模型绑定 `create_learning_goal`、`list_learning_goals` 和 `update_learning_goal` 三个学习目标工具；图包含 `agent` 与 `tools` 节点，通过 `tools_condition` 判断是否执行工具，工具执行后返回 `agent` 生成最终回答，并编译时绑定 PostgreSQL Checkpointer。
- LangGraph Checkpointer：使用 `langgraph-checkpoint-postgres` 提供的 `AsyncPostgresSaver`；通过独立的 psycopg `AsyncConnectionPool` 连接 PostgreSQL，与 SQLAlchemy `AsyncEngine` 分开管理连接池。FastAPI lifespan 负责创建、打开和释放连接池，并在启动时调用 `checkpointer.setup()` 初始化 Checkpointer 自己管理的数据表。
- Conversation 会话管理 API：已实现会话创建、列表、详情、标题修改和归档接口；会话查询按 `conversation_id + user_id` 校验归属，用户已完成手工验证。
- FastAPI 对话接口：`api/routes/chat.py` 中的 `POST /chat` 已关联 Conversation；请求接收 `conversation_id` 和 `message`，服务端按当前用户校验会话归属，从数据库读取该会话的 `thread_id` 后调用 LangGraph，并返回模型响应。不存在或不属于当前用户的会话返回 HTTP 404，归档会话返回 HTTP 409；请求拒绝额外字段。用户已完成手工验证。
- 应用生命周期：在 FastAPI lifespan 中初始化 ChatModel、Checkpointer 连接池和 Tutor Graph，并通过 `app.state` 提供给路由使用。
- 多轮对话状态持久化：`POST /chat` 使用 Conversation 数据库记录中的独立 `thread_id` 调用 LangGraph；用户已手工验证同一会话跨请求及 FastAPI 重启后的上下文恢复，以及不同会话之间的上下文隔离。

### 当前实现边界

- 当前图包含 `agent` 模型调用节点和 `tools` 工具执行节点，通过条件边实现受控的 Tool Calling 循环；目前接入 `create_learning_goal`、`list_learning_goals` 和 `update_learning_goal` 三个学习目标工具，尚未形成六个领域完整的工具集。
- 当前接口每次请求只传入本次用户消息；跨请求的多轮上下文由 LangGraph Checkpointer 根据 `thread_id` 恢复。
- Chat 接口已不再使用固定 `thread_id`：每次请求根据 `conversation_id + 当前 user_id` 查询 Conversation，并使用数据库记录中的 `thread_id`。会话归属校验、会话上下文隔离和归档会话禁止继续对话均已实现并经用户手工验证。
- Tool Calling 已实现学习目标创建、查询和更新三条基础链路：Agent 可按用户明确意图调用 `create_learning_goal` 创建目标、`list_learning_goals` 查询当前用户的全部目标，或调用 `update_learning_goal` 更新指定目标。三个工具均通过 `ToolContext` 注入可信 `user_id` 和请求级 `AsyncSession`，经 `LearningService` 与 `LearningGoalRepository` 访问 PostgreSQL；创建、查询和更新能力均已由用户手工验证。查询按 `user_id` 过滤并按 `created_at` 倒序，不绑定 Conversation 或 LangGraph `thread_id`。更新通过 `goal_id + user_id` 定位目标，只修改用户明确指定的字段，支持 `title`、`description`、`target_date` 和 `status`；目标不明确时先查询或澄清，不得猜测。状态值为 `active`（进行中）、`completed`（已完成）和 `paused`（已暂停），只有用户明确表达状态变更意图时才允许修改，Agent 不得根据日期或上下文自行推断状态。更新工具失败时必须明确告知用户，不得使用历史消息冒充数据库操作结果。当前仅实现学习目标的创建、列表查询和更新，不代表六个领域 Service 或全部业务工具已完成。RAG、用户长期记忆和学习轨迹等能力仍未实现。
- PostgreSQL 业务数据访问已采用 SQLAlchemy 2.0 Async ORM：应用级 `AsyncEngine` 管理业务数据访问连接池，请求级 `AsyncSession` 由统一的 `DatabaseSession` 依赖创建。该依赖通过 `session.begin()` 管理整个 HTTP 请求的数据库事务，正常完成时提交，异常时回滚，并在响应发送前结束事务；Service 和 Repository 不开启、提交或回滚事务。同一请求中的多个 Service/Repository 操作共享该事务。非 HTTP 入口（例如独立后台任务）必须在其应用入口显式建立事务边界。Conversation ORM 模型、Repository 和 ConversationService 已实现。LangGraph Checkpointer 使用独立的 psycopg 异步连接池和 PostgreSQL 表持久化图状态，不经过 SQLAlchemy ORM，也不与业务数据库事务组成同一个原子事务。当前阶段不引入 Alembic。
- 当前已完成 Conversation 基础会话管理 API，以及 Conversation 与 Chat / LangGraph Checkpointer 的关联；会话归属校验、会话间上下文隔离、同会话上下文恢复和归档限制均已实现并经用户手工验证。另已实现并验证学习目标创建 Tool Calling 基础链路，但其他领域工具、完整单 Agent 业务编排和第一阶段产品闭环仍未完成。

### 架构决策与实现状态的区别

- 产品定位、六模块业务划分、单 Agent + 多领域 Service 方向，以及 Python 3.14、FastAPI、LangChain、LangGraph、Ollama 等技术栈属于已确认的设计或技术决策。
- 上述已验证条目仅表示对应基础工程和最小对话流程已实现；其他业务功能与基础设施仍以目标分支源码为准，不因总体架构文档中的目标描述而标记为已实现。

## 八、项目文档

- [README.md](README.md)：项目入口。
- [产品需求与总体架构设计](docs/AI_Learning_Companion_产品需求与总体架构设计.md)：完整产品和架构设计。
