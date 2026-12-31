# AI 学习伙伴（AI Learning Partner）项目上下文

> 本文是工程协作入口，只维护项目边界、工程约束、技术基线和文档导航。产品需求、架构设计、专题方案、架构决策及实施状态分别由对应文档维护。

## 1. 项目定位与工程边界

- `learn_partner/` 是仓库唯一有效的企业级落地工程。
- `book/` 用于书籍学习、源码分析和独立实验；其中的实现不代表本工程已实现。
- 根目录 `server/` 是已作废的历史工程，不再开发、维护或验证新功能。
- 两个有效工程独立管理，目录、依赖、配置、运行入口和实现状态不得混淆。
- 当前以单 Agent + 多领域 Service + Tool Calling 为第一阶段基线；是否演进为 Multi-Agent，依据真实业务复杂度和收益另行决策。

## 2. 权威文档与事实来源

| 信息 | 唯一维护位置 |
|---|---|
| 工程边界、协作约束、技术基线 | 本文 |
| 产品定位、用户需求、业务领域 | [产品需求](docs/product/product-requirements.md) |
| 系统总体架构与企业级能力规划 | [系统架构](docs/architecture/system-architecture.md) |
| 技术专题设计 | [技术专题设计](docs/technical-design.md) |


| 架构决策记录及其历史 | [架构决策记录](docs/architecture-decisions.md) |
| 实际实现、提交与验证状态 | [实施状态](docs/implementation/IMPLEMENTATION_STATUS.md) |
| 文档职责、结构和维护规则 | [文档规范](docs/standards/documentation-standards.md) |
| 文档总导航 | [docs/README.md](docs/README.md) |

事实依据：
- 项目代码和实际实现以目标分支最新源码为准。
- 架构与技术决策以对应专题文档、ADR 和用户已确认决策为准。
- 实现、提交和验证状态以实施状态文档及可核验记录为准。
- 本地运行和实际验证结果以用户反馈或可核验执行结果为准。

必须区分设计、实现、提交和验证；不得根据设计文档推断功能已实现，也不得将代码已提交描述为运行验证通过。

## 3. 技术基线

- 开发语言与运行环境：Python 3.14。
- API 与应用生命周期：FastAPI。
- 模型、Prompt、Tool、Retriever 等组件：LangChain。
- Agent 执行与状态编排：LangGraph，作为唯一 Agent 执行框架。
- 数据持久化：PostgreSQL、SQLAlchemy 2.x Async ORM、psycopg 3；具体依赖版本以 `pyproject.toml` 为准。
- 本地模型服务首选 Ollama。
- 向量检索基础设施采用 Qdrant；Embedding 使用本地 Ollama 的 `qwen3-embedding:4b`，业务层依赖 `langchain_core.embeddings.Embeddings` 抽象。
- 第一阶段采用单 Agent + 多领域 Service + Tool Calling。

具体版本、部署参数和专题实现细节以项目依赖、配置及对应设计文档为准。

## 4. 核心工程约束

### 4.1 数据关联与完整性

- 关联关系使用普通 ID 字段表达，不声明数据库外键，不使用 SQLAlchemy `ForeignKey`。
- ORM 不使用 `relationship`、`cascade`、`delete-orphan`、`passive_deletes` 等自动关联或级联配置。
- 新增、查询、修改和删除关联数据时，由 Service / Repository 显式校验记录存在性、用户归属和业务规则。
- 多条关联操作必须处于同一业务事务；具体事务边界与生命周期统一见本文件 4.5 节。

### 4.2 数据库命名与注释

- 新建 PostgreSQL 表统一使用 `lc_` 前缀，表名使用小写 snake_case；现有表不要求重命名。
- 新建表必须使用 `COMMENT ON TABLE` 添加中文表注释；新增或修改字段必须使用 `COMMENT ON COLUMN` 添加或更新准确的中文字段注释。
- `learn_partner/sql/` 是 PostgreSQL 可执行 DDL 的唯一权威存放位置，按编号组织 SQL 文件。
- 架构专题文档维护模型、约束和业务规则，不重复维护完整建表 DDL。

### 4.3 身份与数据隔离

- 当前会话相关 API 暂通过请求体中的 `user_id` 接收用户标识：`POST /chat` 使用 `ChatRequest.user_id`，Conversation 创建、列表、详情、标题修改和归档接口也由对应请求模型接收该字段，并用于资源归属校验及工具运行时上下文；这是用户系统接入前的阶段性实现，也是为后续身份系统预留的扩展点。
- 当前请求体中的 `user_id` 尚未经过用户系统或 Token 认证，不应描述为已认证的可信身份；现有业务数据操作仍须按 `user_id` 校验资源归属。
- 后续接入用户系统及 Token 验证（例如 OIDC）后，由服务端统一身份依赖解析并提供可信 `user_id`，业务层继续依赖统一身份上下文，不直接依赖具体认证供应商。
- 当前身份接入的实现与验证状态以 [实施状态](docs/implementation/IMPLEMENTATION_STATUS.md) 为准。

### 4.4 Agent 与工具安全

- 工具必须进行参数、权限和执行边界校验；有副作用的工具应考虑明确授权、幂等性和重复调用风险。
- 防范 Prompt Injection、越权访问、数据泄露和凭证暴露。
- 模型不得根据推断擅自修改用户业务状态；状态变更必须基于用户明确表达。
- 根据实际场景处理超时、重试、异常、日志、可观测性、模型成本和资源限制。

### 4.5 数据库与事务

- FastAPI 数据库依赖统一创建请求级 `AsyncSession` 并管理事务；正常完成提交，异常回滚。
- 同一 HTTP 请求中的 Service / Repository 共享请求事务；Service / Repository 不自行管理事务生命周期。
- 非 HTTP 入口（例如独立 Worker）由其应用入口显式建立事务边界。
- LangGraph Checkpointer 使用独立 psycopg 异步连接池，不与业务 ORM 事务组成同一个原子事务。
- 当前阶段不引入 Alembic。

### 4.6 异步索引与 Outbox

- 业务数据与 Outbox 事件必须在同一 PostgreSQL 事务中写入。
- API 与 Worker 共用项目代码和 Docker Image，但作为独立进程启动，独立管理资源生命周期。
- Worker 通用事件领取、租约与重试机制遵循 [ADR-008](docs/architecture-decisions.md#adr-008采用-postgresql-transactional-outbox-与独立-worker)；知识文档处理 Worker 的版本并发、事务锁顺序、租约 fencing 和状态恢复规则以 [文档处理 Worker 设计](docs/technical-design.md#transactional-outbox-与文档处理-worker) 与 [ADR-014](docs/architecture-decisions.md#adr-014知识文档处理-worker采用独立版本并发与事务-fencing) 为准。
- 不引入 Celery、Kafka 或 Redis 作为消息中间件。

## 5. 工程协作约束

- 开始任务前确认目标分支，并读取与任务相关的项目文档和实际源码。
- 未经用户确认，不修改已确认的架构决策、技术方案、业务规则和学习路线。
- 修改代码或文档前先读取目标分支最新内容；修改后重新读取核对。
- 用户负责编写和运行代码；助手负责方案设计、代码分析和问题调试。未经用户验证，不得声称代码运行成功或功能已验证。
- 向用户提供代码时，必须提供完整实现，不得遗漏关键逻辑、留下占位符或要求用户自行补齐必要代码。
- 代码必须包含充分、准确的中文注释：类和方法注释说明职责；关键步骤注释说明执行目的和原因；事务边界、状态变更、并发控制、租约、异常处理及重试等关键逻辑必须解释设计意图，不能只复述代码语法。
- 提供代码后，必须说明模块 / 类的职责、关键设计理由和整体调用流程，帮助用户理解每一步的作用。
- 用户负责将代码编写到本地工程并运行验证；助手不得未经明确授权自行修改或提交 GitHub 代码，也不得擅自运行测试。
- 文档修改遵循 [文档规范](docs/standards/documentation-standards.md)，避免重复维护同一事实。
