# 工具动态管理与渐进式披露架构

## 1. 文档目的

本文定义 Learning Companion 的工具动态管理与渐进式披露架构，作为后续数据库设计、工具执行框架改造和工程实施的依据。

本方案的目标是将工具定义从 Agent 代码中解耦，存入 PostgreSQL，由运行时动态读取；模型不再一次性看到全部业务工具，而是通过固定入口按需搜索和调用工具。

**当前文档描述的是目标设计，不代表相关功能已经实现或验证。** V1 暂不开发后台管理页面和管理 API，工具新增、修改、启用、禁用及删除先通过 SQL 完成。

## 2. 建设目标与边界

### 2.1 建设目标

- 工具定义数据库化，支持运行时动态读取。
- 支持通过 SQL 新增、修改、启用、禁用和删除工具。
- 模型始终只看到两个固定入口：`search_tools` 和 `call_tool`。
- Tool Search 根据当前任务检索工具，并按需向模型披露工具描述和参数 Schema。
- Tool Dispatcher 统一完成工具存在性、披露资格、工具状态、版本、权限、参数和执行边界检查。
- 通过 Executor 抽象隔离工具定义与具体执行方式。
- 保留 LangGraph StateGraph，不迁移到 `create_agent`。
- 当前只实现内部工具执行能力，不引入 MCP 依赖；为未来 HTTP、MCP 等执行器保留扩展位置。

### 2.2 V1 范围

V1 包含：

- PostgreSQL 工具目录及 Repository。
- 内部工具执行器和受控 Handler Registry。
- 工具搜索、披露会话、统一 Dispatcher。
- LangGraph 适配层及两个固定模型工具入口。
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
| Handler Discovery | 启动时扫描固定 Handler 包，校验并实例化 Handler | 不读取数据库中的模块路径，不执行任意代码 |
| Handler Registry | 将受控的 Handler 标识映射到 Handler 实例，底层复用基础设施 Registry | 不承载类扫描，不允许任意模块路径动态导入 |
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
          +------------------------------+
          |                              |
          v                              v
      Tool Search                 Tool Dispatcher
          |                              ^
          v                              |
   search_tools                     call_tool
          |                              ^
          +------ Agent / LLM ------------+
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

模型始终只绑定 `search_tools` 和 `call_tool` 两个固定工具。业务工具不再逐个绑定给模型，也不再将全部业务工具说明长期放入 System Prompt。

### 4.1 两个固定入口

- `search_tools(query)`：检索并披露与当前任务相关的工具定义。
- `call_tool(name, arguments)`：调用已披露的工具，由 Dispatcher 完成全部执行前检查和执行路由。

System Prompt 只保留工具使用规则，例如先搜索再调用、严格遵循返回的 Schema、不得伪造工具参数、遵循业务确认约束等，不包含全部业务工具的详细定义。

## 5. 数据模型设计

### 5.1 工具定义表：`lc_tools`

PostgreSQL 表 `lc_tools` 用于保存工具元数据、参数定义和执行器配置。

| 字段 | 建议类型 | 说明 |
|---|---|---|
| id | UUID | 工具定义唯一标识 |
| name | VARCHAR(128) | 工具名称 |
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

最终 DDL 应遵循项目数据库规范：表名使用 `lc_` 前缀；新增表和字段均添加中文注释；DDL 统一存放在 `learning_companion/sql/`，本专题文档不重复维护完整建表 SQL。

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

- 首次初始化的 `009_seed_builtin_tools.sql` 必须将现有内置工具 Docstring 的上述内容完整写入 `description`，并将参数定义写入 `input_schema`。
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

工具定义审计由 `lc_tool_definition_audits` 保存创建、修改和逻辑删除前后的完整快照，数据库触发器自动记录数据库会话身份、当前执行身份、application_name、事务 ID 和发生时间。逻辑删除使用独立操作类型 `LOGICAL_DELETE`。该身份是数据库身份，不代表业务用户身份。工具调用审计表留待 Dispatcher 的请求上下文、执行状态和异常分类明确后设计。不得把敏感参数、凭证或未经脱敏的敏感工具结果写入日志。

## 6. Tool Catalog 与 Repository

### 6.1 Repository

`ToolRepository` 负责工具定义的 PostgreSQL 只读访问，提供按名称或 ID 查询、按状态筛选等能力。

V1 工具定义的新增、修改、启用、禁用和逻辑删除统一通过 SQL 完成，当前 Repository 不提供创建、更新或删除接口。Repository 不负责检索排序、披露资格、权限决策或执行器路由。

### 6.2 Tool Catalog

`ToolCatalog` 是 Search 和 Dispatcher 使用的工具目录接口，屏蔽具体数据访问方式。它从 Repository 获取工具定义，并提供按名称、ID、状态等条件查询的能力。

V1 建议优先直接从 PostgreSQL 读取，不引入复杂缓存。这样管理员通过 SQL 修改启用状态或删除工具后，后续搜索和调用可以尽快看到最新定义。若未来引入缓存，必须设计明确的失效机制，不能让禁用或删除状态长期滞后。

## 7. Tool Search：检索与渐进式披露

### 7.1 检索输入

模型调用 `search_tools` 时提供自然语言 query。搜索服务结合工具名称、描述、分类和关键词进行匹配。

当前实现使用 BM25 稀疏检索。候选结果应设置数量上限，并避免向模型返回已禁用或已删除工具。检索实现状态以实施状态文档和实际代码为准。

### 7.2 披露内容

搜索结果向模型返回候选工具的：

- 工具名称。
- 工具描述和适用场景。
- 参数 JSON Schema。
- 必要的调用约束和业务注意事项。

披露内容必须来自数据库当前有效定义，不能由模型自行补全或伪造。

### 7.3 当前检索问题与后续处理

- **当前问题**：Tool Search 使用 BM25 稀疏检索，存在误召回。典型场景是用户提出“查询当前用户的全部学习目标列表”时，可能同时召回创建、修改学习目标等工具。
- **原因分析**：多个工具共享“学习目标”等业务关键词，BM25 词项相关性无法充分区分查询、创建、修改等操作意图，导致同一业务域内的相近工具被一并召回。
- **当前决策**：该问题暂不处理，不作为当前开发任务；保留为待解决技术问题，不视为已解决或已验证。
- **后续评估方向**：重新评估 BM25 + Dense Retrieval 混合检索，并考虑使用 RRF 融合不同召回结果、加强操作意图区分及建立检索效果评测。具体索引、Embedding 和排序方案待后续专项设计确认；当前不代表已开始实施。

### 7.4 披露状态

每次 Chat API 触发一次 Graph invocation 时创建独立的 `ToolExecutionSession`。同一次 invocation 内的多轮模型调用和工具调用共享该 Session；不同 API 请求之间不共享。

Session 保存本次已披露的工具标识及披露时版本，例如：

```text
disclosed_tools = {
    tool_id: disclosed_version
}
```

披露状态只存在于运行时，不写入数据库、不写入 Checkpoint、不使用全局可变变量。披露仅代表模型在本次 invocation 中获得了工具定义，不代表获得执行授权。

## 8. Tool Dispatcher：统一调用控制

模型通过 `call_tool` 提交工具名称和 arguments。Dispatcher 按以下顺序执行：

1. 从 Tool Catalog 查询工具定义。
2. 检查工具是否存在且 status 为 active。
3. 检查工具是否在当前 `ToolExecutionSession` 中披露。
4. 检查披露时版本与当前定义版本是否一致；不一致时拒绝执行并要求重新搜索。
5. 检查工具 status 是否为 active。
6. 根据可信服务端上下文重新检查用户权限和工具使用范围。
7. 使用当前数据库定义的 JSON Schema 校验 arguments。
8. 根据 `executor_type` 选择受控 Executor。
9. 执行超时控制、异常归一化和审计记录。
10. 返回统一执行结果。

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

### 9.3 Handler Discovery 与 Registry

应用启动时自动发现并注册内部 Handler，不再维护手工导入和注册清单：

- `HandlerDiscovery` 通过基础设施 `ClassScanner` 扫描固定包 `learning_companion.tools.handlers`，只发现 `BaseToolHandler` 的具体实现类。
- 每个 Handler 类显式声明唯一的 `handler_key`。发现流程校验注册键并创建应用级实例，再通过业务适配层 `HandlerRegistry` 注册。
- `HandlerRegistry` 内部复用基础设施通用 `Registry`，额外负责 Handler 注册键格式及业务契约约束；`InternalToolExecutor` 继续通过 `handler_key` 获取实例并调用 `execute()`。
- 新增内部 Handler 时，只需在固定包下新增实现类并声明 `handler_key`，无需修改集中注册代码；如需新增工具定义，仍通过 SQL 引用该键。
- Handler 实例在应用生命周期内复用，不得在构造函数中持有请求级 `AsyncSession` 或用户上下文；请求级依赖通过 `HandlerContext` 传入。
- 扫描范围固定在代码包内。数据库只保存 `handler_key`，不得保存模块路径、函数表达式或可执行代码。模块导入失败、注册键缺失/非法/重复或实例化失败时，应用启动失败，不允许带着不完整注册表继续运行。

### 9.4 未来执行器扩展

- `HttpToolExecutor`：未来支持将受控 HTTP API 配置为工具，需实现 SSRF 防护、目标白名单、超时、响应大小限制、凭证引用、重定向控制和参数/响应映射。
- `MCPToolExecutor`：未来需要接入 MCP 时实现，负责 MCP 协议调用、连接与会话等协议相关能力。
- 当前不引入 MCP 依赖、Client、连接管理或协议适配；不为尚未使用的 MCP 预先实现复杂基础设施。

新增 Executor 不应改变 `search_tools`、`call_tool` 和 Dispatcher 的统一入口契约。

## 10. LangGraph 接入

### 10.1 保留 StateGraph

继续使用现有手写 LangGraph `StateGraph`、Agent 节点、ToolNode 和 Checkpointer，不迁移到 `create_agent`。

模型绑定的工具由当前多个业务工具收敛为两个固定入口：

- `search_tools`
- `call_tool`

ToolNode 继续负责执行这两个入口对应的 LangChain Tool；入口内部通过 Adapter 调用 Search 和 Dispatcher。

### 10.2 LangGraph Adapter

LangGraph 适配代码集中在 `learning_companion.tools.tool_adapter`（文件路径 `tools/tool_adapter.py`），作为工具系统与 LangGraph 的边界适配层，负责：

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

现有 `ToolContext` 包含 `user_id`、`session`、`conversation_id` 和可选 `user_message`。其中 `session`、`conversation_id` 由服务端请求流程注入；当前 `user_id` 暂时沿用 Chat API 请求参数传入，属于客户端输入，不能视为可信身份。后续接入统一身份系统后，应由统一身份依赖提供 `user_id`，再注入 `ToolContext`，业务 Handler 始终只从运行时上下文读取身份，不从模型工具参数读取身份。

工具执行上下文建议在此基础上明确包含：

- `user_id`：当前暂时由 Chat API 请求参数传入，属于客户端输入，不能视为可信身份；后续接入统一身份系统后，改由统一身份依赖提供，模型不可指定。
- `conversation_id`：当前业务会话 ID。
- `request_id`：当前请求关联标识。
- `tool_call_id`：当前模型工具调用标识。
- `session`：当前请求的 SQLAlchemy AsyncSession。
- `user_message`：当前用户消息，作为需要明确确认的业务操作依据。
- `tool_execution_session`：当前 Graph invocation 的披露状态。

上述上下文由 API 和 LangGraph Adapter 注入，不能从模型 arguments 中读取可信身份、数据库 Session、权限或披露状态。

当前工具调用保持串行（`parallel_tool_calls=False`），因为同一 SQLAlchemy AsyncSession 不应被并发任务共享。未来若引入并行执行，必须为并行任务明确独立 Session 和事务边界。

## 12. 现有工具迁移

当前直接绑定给模型的业务工具迁移到 Handler Registry，并通过数据库 Tool Catalog 暴露。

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
| `list_user_memories` | `ListUserMemoriesHandler` |
| `list_user_memory_versions` | `ListUserMemoryVersionHandler` |
| `restore_user_memory_version` | `RestoreUserMemoryVersionHandler` |
| `archive_user_memory` | `ArchiveUserMemoryHandler` |
| `delete_user_memory` | `DeleteUserMemoryHandler` |

当前内置工具迁移清单共 14 个工具，其中用户长期记忆工具已覆盖创建、单条查询、全部记忆列表查询、更新、历史版本查询、历史版本恢复、归档和逻辑删除。相关 Handler 与 SQL 工具定义已提交并完成静态审查；其中 `list_user_memories` 已于 2026-12-23 完成一次端到端实际调用验证，其他工具及边界、异常场景仍待全部阶段实施完成后统一验证。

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

审计日志应包含请求关联标识、用户/操作者标识、会话标识、工具 ID/name/version、Executor 类型、开始/结束时间、耗时和结果状态。参数及结果按敏感级别脱敏，不记录 Secret。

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

具体 DDL 和可执行管理 SQL 统一维护在 `learning_companion/sql/`，本专题只定义操作语义。

## 15. 分阶段实施计划

| 阶段 | 建设内容 | 状态 |
|---|---|---|
| 方案阶段 | 确定数据库工具目录、渐进式披露、Dispatcher、Executor 和 LangGraph 接入设计 | 已确认 |
| 第一阶段 | 创建 `lc_tools` 与定义审计表、将 14 个内置工具的完整模型侧 Docstring 内容写入初始化 SQL、核对参数 JSON Schema、增加 Tool ORM 模型并注册 | 代码已提交；SQL 静态核对完成；DDL 未执行；运行验证待全部阶段实施完成后统一进行 |
| 第二阶段 | 实现只读 ToolRepository 和 ToolCatalog，建立数据库工具定义的统一读取入口 | 代码已提交；运行验证待全部阶段实施完成后统一进行 |
| 第三阶段（暂告一段落） | JSON Schema 校验、InternalToolExecutor、Handler 自动发现与 Registry、Tool Search、Tool Dispatcher、LangGraph 两个固定入口及现有工具迁移 | 核心链路代码已提交；当前暂不继续推进；日志内容与类型校验顺序问题暂缓修正；运行验证仍待后续统一进行 |
| V2 | HTTP Executor、参数映射、Secret 引用、HTTP 安全边界和响应映射 | 未实现，后续评估 |
| V3 | 后台管理 API / 页面、工具版本发布、灰度、回滚和管理审计完善 | 未实现，后续评估 |
| 后续扩展 | 按实际需求接入 MCP Executor | 未实现，不纳入当前依赖 |

第三阶段当前代码进度：
- 已实现 JSON Schema 参数校验，使用 Draft 2020-12；已实现 InternalToolExecutor、HandlerResult / ToolExecutionResult 契约。
- Handler 已迁移到固定包 `tools/handlers`，由 HandlerDiscovery 通过基础设施 ClassScanner 自动发现，并通过复用基础设施 Registry 的 HandlerRegistry 注册；新增 Handler 无需修改集中注册清单。
- 已实现 ToolSearch 和 invocation 级 ToolExecutionSession，按关键词检索并记录披露版本；已实现 ToolDispatcher，对工具状态、披露状态、版本和权限要求进行执行前检查。
- 已实现 LangGraph 的 `search_tools`、`call_tool` 两个固定入口，并在应用启动时完成工具组件装配；现有 14 个内置工具已有对应 Handler 和数据库定义。
- 当前工具适配模块实际位于 `learning_companion.tools.tool_adapter`，不再位于 `agent/tool_adapter.py`。
- 权限服务尚未接入：当前 14 个内置工具的 `required_permissions` 为空；遇到非空权限要求时 Dispatcher 采取拒绝执行策略。工具调用审计也尚未形成完整实现。
- 暂缓修正项：`InternalToolExecutor` 当前在 `HandlerResult` 类型校验前序列化完整结果写日志；后续应先完成类型校验，并只记录必要元数据，避免敏感业务数据进入日志及序列化异常影响执行结果。

每个阶段的实现状态、验证结果和后续决策应在实际完成并由用户验证后更新，不能仅凭代码已提交就标记为运行验证通过。

## 16. 待实施阶段需要进一步确定的细节

以下事项不影响总体架构方向，但应在进入对应实施任务前明确：

1. JSON Schema Validator 的具体依赖及支持的 Draft。
2. 工具权限标识如何与现有身份和授权模型衔接。
3. 工具调用审计表结构和保留策略。
4. Tool Search 的匹配规则、排序和返回数量上限。
5. ToolExecutionSession 在 LangGraph Runtime Context 中的创建与传递方式。
6. 历史搜索 ToolMessage 与现有 Context Builder / Token Budget Manager 的协同策略。
7. 工具执行过程中发生并发定义修改时的精确一致性边界。
8. 有副作用工具的幂等键生成和持久化策略。

这些细节应结合实施时的真实代码、依赖和现有专题文档确定，不在本方案中预设未经验证的实现细节。
