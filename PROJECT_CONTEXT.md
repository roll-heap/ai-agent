# AI Agent 企业级项目上下文

> 项目总入口：记录项目概况、技术栈、分支事实来源、整体状态和文档索引。全局规范见 [AGENTS.md](AGENTS.md)，整体架构见 [agent架构.md](agent架构.md)，章节细节见对应专题文档。

**仓库：** https://github.com/roll-heap/ai-agent  
**主分支：** `master`  
**当前学习分支：** `chapter3`

## 一、项目概况

- 以《深入理解 AI Agent》为主要学习路线，系统学习 Agent 原理、技术体系和工程开发方法，通过必要的理论学习与代码实践，逐步具备独立设计和开发 Agent 应用的能力，为向 AI Agent 开发领域转行做准备。
- 主要开发语言为 Python，结合 LangChain、LangGraph 和 Ollama 开展学习与实现。
- 项目持续关注正确性、可维护性、可测试性、安全性、可观测性和性能。
- 全书学习聚焦知识点原理、适用场景和代码应用；不强制复现书籍性能指标或大规模评测，允许独立学习项目尚未采用的新技术，不要求必须集成项目。详见 [AGENTS.md](AGENTS.md)。
- 书籍地址：https://bojieli.github.io/ai-agent-book/astro/#contents

## 二、分支与事实来源

| 分支 | 用途 |
|---|---|
| `master` | 项目主线及已完成阶段的基准 |
| `chapter3` | 第三章用户记忆和知识库的学习、实验及工程实现 |
| 其他章节分支 | 按任务所属阶段和仓库实际约定确定 |

| 信息 | 权威来源 |
|---|---|
| 项目主线实现状态 | `master` 实际源码 |
| 章节实现状态 | 对应章节分支实际源码 |
| 章节学习进度与决策 | 对应章节专题文档 |
| 全局规范 | [AGENTS.md](AGENTS.md) |
| 整体架构 | [agent架构.md](agent架构.md) |

设计文档不能单独证明功能已经实现。涉及实现状态时，必须检查目标分支实际源码及必要验证，不得混淆不同分支的状态。

## 三、技术栈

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

## 四、整体实现状态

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

## 五、当前学习进度

学习进度以对应章节专题文档为准。

| 章节 | 当前状态 | 详细记录 |
|---|---|---|
| 第二章：上下文工程 | 一期文本上下文管理学习与工程实现已完成 | [上下文管理.md](book/chapter2/上下文管理.md) |
| 第三章：用户记忆和知识库 | 用户记忆系统、RAG 基础检索、RAPTOR、GraphRAG、OpenViking 文件系统范式及文档导入知识库扩展专题均已完成；书籍主线“知识增量更新与定期整理”的理论学习、架构设计及文档级增量同步独立实践已完成，四种核心场景（首次新增、内容更新、未变化跳过、按文档标识删除）均由用户本地验证；Agentic RAG 理论学习及相关书籍实验讨论已完成；Contextual Retrieval 理论、配套源码和实验讨论及独立上下文增强实践已完成。下一步按书籍顺序进入“从数据集提取知识并形成结构化表示”。详细进度以专题文档为准 | [用户记忆和知识库.md](book/chapter3/用户记忆和知识库.md)，[文档导入实践.md](book/chapter3/rag/document_ingestion/文档导入实践.md)，[智能体化RAG总结.md](book/chapter3/rag/agentic_rag/智能体化RAG总结.md)，[上下文检索增强总结.md](book/chapter3/rag/contextual_retriever/上下文检索增强总结.md)，[OpenViking总结.md](book/chapter3/rag/structure_index/OpenViking总结.md) |

## 六、文档索引

```text
项目根目录/
├── AGENTS.md                       # 全局协作规范
├── PROJECT_CONTEXT.md              # 项目总览、状态和文档索引
├── agent架构.md                     # 企业级 Agent 项目整体架构
├── server/                          # 企业级 Agent 项目源码
│   ├── main/                        # 应用入口与请求执行协调
│   ├── agent/
│   │   ├── context/                 # 上下文预算、Token 统计与摘要
│   │   ├── conversation/            # Agent 对话执行
│   │   ├── factory/                 # Agent 创建与缓存
│   │   ├── history/                 # 对话轮次解析
│   │   ├── init/                    # Agent 运行时初始化
│   │   ├── model/                   # 模型配置
│   │   ├── profile/                 # Agent Profile 与注册
│   │   ├── session/                 # 会话状态
│   │   └── tool/                    # Tool / Service / DAO / Domain
│   ├── config/                      # 应用配置与日志
│   └── exception/                   # 项目异常定义
└── book/                            # 书籍学习资料与独立学习实践，不存放企业级项目源码
    ├── chapter2/
    │   └── 上下文管理.md             # 第二章知识总结、项目实现分析
    └── chapter3/
        ├── 用户记忆和知识库.md       # 第三章学习入口、书籍知识路线、扩展专题与当前进度
        ├── memory/
        │   └── 用户记忆系统.md       # 用户记忆知识、实践与设计讨论
        ├── user_memory/              # 用户记忆专题独立学习实践
        ├── storage_memory/           # Mem0 / Memobase 专题独立学习实践
        └── rag/
            ├── RAG.md                # RAG 原理与检索算法
            ├── agentic_rag/
            │   └── 智能体化RAG总结.md # Agentic RAG 原理、书籍实验与实践边界
            ├── 检索实践.md            # 基础检索独立代码实践与验证记录
            ├── contextual_retriever/
            │   ├── 上下文检索增强总结.md # Contextual Retrieval 知识、实验、实践及扩展讨论
            │   ├── contextualizer.py      # Contextual Retrieval 独立实践源码
            │   ├── contextual_main.py     # Contextual Retrieval 独立实践入口
            │   └── img/                  # 历史会话检索架构图
            ├── structure_index/
            │   ├── RAPTOR实践.md      # RAPTOR 层次索引实践与验证记录
            │   ├── GraphRAG实践.md    # GraphRAG 学习总结、源码分析与独立实践记录
            │   ├── OpenViking总结.md  # OpenViking 知识总结及 SDK/服务实践记录
            │   ├── raptor/            # RAPTOR 独立学习实践源码
            │   └── openviking/        # OpenViking 文件系统范式独立实践源码与知识文件
            └── retriever/             # 检索器独立学习实践源码
```

## 七、协作入口

开始项目任务时，确定目标分支，读取本文件和对应专题文档；涉及实现状态则检查目标分支实际源码。学习、代码实践和文档维护遵循 [AGENTS.md](AGENTS.md)。
