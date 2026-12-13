# Server 项目上下文

> 本文件只记录 `server/` 独立 Python 项目的背景、技术栈、模块职责和实现状态。书籍学习和独立实践见 [book/PROJECT_CONTEXT.md](../book/PROJECT_CONTEXT.md)。

## 一、项目定位

- 项目根目录：`server/`
- 职责：企业级 Agent 服务应用及其工程实现。
- Conda 环境：`ai-agent-server`
- 项目配置：`pyproject.toml`、`environment.yml`
- 项目源码和实现状态以目标分支 `server/` 实际源码为准；本文件中的历史审计结论均注明审计基准，不应直接视为当前状态。

## 二、项目边界与事实来源

- 服务端架构、技术决策和实现状态属于 server 项目。
- 不将 book 项目的书籍知识、实验代码或独立实践描述为 server 项目实现。
- server 项目依赖、配置和运行环境独立维护，不与 book 项目共享 Python 环境。
- 跨项目比较单独记录于[书籍实验与 Server 项目技术对比](../docs/book-server-context-comparison.md)。
- 全局协作规范见 [AGENTS.md](../AGENTS.md)。

## 三、分支与事实来源

- `master`：server 项目主线及已完成阶段的基准。
- `chapterN`：按仓库实际约定承载对应章节阶段的学习和实现。
- 服务端实现状态必须以任务目标分支的实际源码为准；其他分支和历史审计记录不能替代当前源码核查。
- 设计文档不能单独证明功能已经实现。

## 四、技术栈

下表主要描述 `server` 项目的技术栈；`book` 的书籍实验和独立实践按各专题自身的依赖及实践说明执行，不受此表限制。

| 技术 | 当前用途或状态 |
|---|---|
| Python | 项目主要开发语言 |
| LangChain | ChatModel、Agent、Message、Tool 等 |
| LangGraph | 目标技术栈之一；当前代码未显式构建自定义 StateGraph |
| Ollama | 本地模型运行环境 |
| Pydantic / Pydantic Settings | 配置和数据模型 |
| Hugging Face Transformers | Tokenizer 加载和文本 Token 统计 |
| logcore | 日志及关联 ID |
| unittest | 单元测试 |

项目文档曾记录 `qwen3.5:4b`、`openbmb/minicpm5:2b`、`qwen3.5:9b` 等本地模型名称，仅为历史记录，不代表当前运行模型清单。具体实践模型以专题文档记录为准。文档不得记录密钥等敏感信息。



## 五、整体实现状态

以下为历史实现状态审计摘要，不代表本次重新审计了 `master` 源码。后续涉及实现状态时，必须以目标分支实际源码和验证结果为准。

**已有基础能力：**
- Agent Profile 组装与注册、基于 LangChain 创建 Agent、AgentFactory 缓存。
- AgentExecutor 请求执行入口、ConversationHandler 流式执行及 Session 历史写回。
- ContextManager 文本上下文预算、历史选择和摘要协调；Session 内存态历史与摘要状态。
- Tool / Service / DAO / Domain 分层。

**尚未完成或实现不完整：**
- 自定义 LangGraph StateGraph 工作流、用户长期记忆正式集成、企业知识库 / RAG。
- 多模态 Token 统计和摘要、Session 持久化、完整的企业级工具权限治理。

第二章具体状态见 [上下文管理.md](book/chapter2/上下文管理.md)，整体模块职责和架构风险见 [agent架构.md](agent架构.md)。



## 六、项目结构

```text
server/
├── pyproject.toml
├── environment.yml
├── main/                  # 应用入口与请求执行协调
├── agent/
│   ├── context/           # 上下文预算、Token 统计与摘要
│   ├── conversation/      # Agent 对话执行
│   ├── factory/            # Agent 创建与缓存
│   ├── history/            # 对话轮次解析
│   ├── init/               # Agent 运行时初始化
│   ├── model/              # 模型配置
│   ├── profile/            # Agent Profile 与注册
│   ├── session/            # 会话状态
│   └── tool/               # Tool / Service / DAO / Domain
├── config/                 # 应用配置与日志
└── exception/              # 项目异常定义
```

## 七、项目文档索引

| 文档 | 职责 |
|---|---|
| [agent架构.md](docs/agent架构.md) | Agent 整体架构、模块职责、请求调用链和架构风险 |
| [上下文管理.md](docs/上下文管理.md) | 上下文预算、历史选择、Token 统计、摘要设计及实现状态 |
| [README.md](README.md) | 项目入口和环境使用说明 |

## 八、协作入口

执行 server 项目任务时，先核对目标分支的本文件、相关专题文档和实际源码。涉及架构或实现状态时，不得仅依据历史文档推断当前代码状态。
