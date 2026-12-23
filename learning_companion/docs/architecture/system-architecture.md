# 系统总体架构

## 0. 架构视图口径

本文同时描述产品目标下的逻辑架构和当前阶段的架构边界，阅读时必须区分：

- **当前架构（Current Architecture）**：以 `learning_companion/src/learning_companion/` 的实际源码为准。当前已具备 FastAPI、单 Agent/LangGraph、PostgreSQL 持久化、部分领域 Service 和动态工具执行基础；具体实现与验证状态见[实施状态](../implementation/IMPLEMENTATION_STATUS.md)。
- **目标架构（Target Architecture）**：本文描述的六大业务领域、知识资产层、完整上下文工程及未来专业 Agent 等，是产品和技术演进目标，不代表已经实现。
- **演进约束**：当前以 ADR-001 确认的单 Agent + 多领域 Service 为实施基线。未来专业 Agent 仅为候选方向，不得据此提前引入多 Agent 实现。

本文件中的业务模块、领域模型和工具名称示例均属于逻辑职责描述；是否存在对应代码、接口或持久化结构，以实施状态和源码核查为准。

## 1. 总体业务架构

六个业务模块由 AI 学习导师 Agent 统一协调，共同使用个人知识资产层。

```text
AI Learning Companion
│
├── AI 学习导师 Agent（统一入口）
│   ├── 意图识别
│   ├── 任务规划
│   ├── 上下文管理
│   └── 工具调度
│
├── 学习管理
├── 知识管理
├── 深度阅读
├── 教学互动
├── 实践指导
├── 学习记忆
│
└── 个人知识资产层
    ├── 原始文档
    ├── 结构化知识
    ├── 向量索引
    ├── 学习记录
    └── 知识关系
```

### 1.1 AI 学习导师 Agent

AI 学习导师 Agent 是系统统一交互入口，负责理解用户意图、判断任务所属领域、组织上下文、选择工具并协调业务服务。

职责边界：
- 负责跨模块任务的理解和协调；
- 根据用户意图调用相应领域服务；
- 组合会话历史、用户记忆、学习状态和检索资料；
- 决定何时提问、讲解、检索或指导实践；
- 不直接承担所有领域数据的持久化和复杂业务规则；
- 不将领域服务中的每个内部操作都设计成 Agent。

### 1.2 个人知识资产层（Personal Knowledge Assets）

个人知识资产层是六个业务模块共享的基础能力，管理：
- 原始文档：书籍、技术文档、源码和其他资料；
- 结构化知识：概念、知识点、摘要及其元数据；
- 向量索引：为语义检索提供索引；
- 学习记录：学习过程、结果、阅读笔记和实践记录；
- 知识关系：知识点之间、知识点与文档之间、知识点与学习记录之间的关联。

知识资产层应保留来源信息和内容类型。原始资料、用户笔记、AI 生成内容及用户确认内容需要能够区分。

## 2. Agent 架构与领域服务设计

### 2.1 第一阶段：单 Agent + 多领域 Service

第一阶段采用一个 AI 学习导师 Agent 作为统一入口，六个业务模块以领域 Service 形式提供能力。

```text
用户
 │
 ▼
LearningTutorAgent
 │  意图识别 / 任务判断 / 上下文管理
 │
 ├── Tool: 学习管理相关工具 ── Learning Service
 ├── Tool: 知识管理相关工具 ── Knowledge Service
 ├── Tool: 深度阅读相关工具 ── Reading Service
 ├── Tool: 教学互动相关工具 ── Teaching Service
 ├── Tool: 实践指导相关工具 ── Practice Service
 └── Tool: 学习记忆相关工具 ── Memory Service
                                  │
                                  ▼
                         个人知识资产层
```

第一阶段技术基线：
- 单个 AI 学习导师 Agent；
- 六个业务领域 Service；
- LangChain 负责模型接入、Prompt、Tool、Retriever 和 RAG 等组件能力；
- LangGraph 作为唯一的 Agent 执行与状态编排框架，负责工作流执行、状态流转和受控工具调用循环；
- Agent 通过 Tool Calling 调用领域 Service；
- 基础上下文管理与基础 RAG；
- 用户结构化长期记忆、学习记录和阅读笔记；
- 同时支持云端模型和本地模型，本地模型服务首选 Ollama。

第一阶段不引入 Multi-Agent，也不另行实现平行的自定义 Agent Loop。LangGraph 的图结构、State 定义、节点与边、Checkpointer 和持久化策略在具体功能设计阶段确定。六个业务领域仍然是 Service 边界，不拆分为六个 Agent。

**上下文管理：** Agent Runtime 在每次 LLM 调用前准备与当前任务相关的上下文，协调会话状态、摘要、长期记忆、知识检索、业务事实和任务状态，并控制模型输入预算。上下文分类、数据权威、检索流程、权限校验及裁剪规则统一见 [上下文管理架构](../design/context-management.md)。

### 2.2 领域 Service 与候选工具

| 领域服务 | 主要职责 | 候选工具示例 |
|---|---|---|
| Learning Service | 目标、计划、进度、评估 | create_learning_goal、list_learning_goals、update_learning_goal、prepare_learning_plan、confirm_create_learning_plan、cancel_pending_learning_plan、get_learning_progress |
| Knowledge Service | 资产管理、检索、知识关联 | import_document、search_knowledge、get_knowledge_asset |
| Reading Service | 目录、章节、原文阅读和笔记 | get_document_outline、read_document_section、search_document |
| Teaching Service | 教学互动和理解分析 | analyze_answer、explain_concept、ask_guiding_question |
| Practice Service | 实验任务、代码分析和调试 | create_practice_task、analyze_code、diagnose_error |
| Memory Service | 长期记忆、学习记录和复习 | get_user_memory、update_user_memory、save_learning_record、get_weak_knowledge_points |

以上是职责和工具命名示例，不代表接口已经实现或参数契约已经确定。工具应保持职责单一、输入输出明确，并由 Service 执行必要的参数校验、权限检查和异常处理。

### 2.3 后续阶段：逐步演进为专业 Agent

随着学习深入，结合 Agent 协作、任务规划和状态管理等知识，并根据模块职责独立性、协作复杂度和实际收益，逐步评估将部分领域 Service 升级为专业 Agent。

| 业务模块 | 未来候选专业 Agent |
|---|---|
| 学习管理 | Learning Management Agent |
| 知识管理 | Knowledge Management Agent |
| 深度阅读 | Deep Reading Agent |
| 教学互动 | Teaching Interaction Agent |
| 实践指导 | Practice Guidance Agent |
| 学习记忆 | Learning Memory Agent |

目标形态可以由主控 Agent 负责任务理解、规划和协调，专业 Agent 负责相对独立的领域任务，并共享个人知识资产层。

这是一条演进方向，不是当前已确认必须实施的六 Agent 固定方案。是否拆分、拆分顺序、Agent 间通信方式和状态共享机制，均应在掌握相关技术并验证收益后再确定。业务模块不因 Agent 拆分而改变其职责边界。

## 3. 核心领域模型

以下对象描述领域概念，不等于最终数据库表结构。具体字段、生命周期、索引和持久化方式应在对应业务专题中设计。

| 对象 | 职责 |
|---|---|
| UserProfile | 用户基本学习背景、偏好和长期目标 |
| KnowledgeAsset | 原始文档、源码、笔记等知识资产的统一描述 |
| MemoryItem | 用户长期记忆条目及其来源、类型和可信状态 |
| LearningGoal | 用户希望达成的学习目标 |
| LearningPlan | 围绕学习目标制定的学习计划 |
| LearningPlanStage | 学习计划中的阶段、学习内容、预期成果和顺序 |
| LearningSession | 一次有边界的学习活动及其上下文 |
| LearningRecord | 学习过程、学习结果、评估和复习信息 |
| ReadingNote | 与文档及章节定位关联的阅读笔记 |

领域关系应遵循用户数据隔离和明确的业务完整性校验。数据库关联约束的具体工程规则见架构决策记录及项目上下文文档。

## 4. 企业级建设规划依据

企业级能力全景、建设阶段、依赖关系和验收目标统一维护在 [企业级能力总规划](enterprise-capabilities.md)。本文件只维护系统分层、Agent/Service 边界、领域模型和总体技术架构，不重复维护企业级能力清单、版本路线图或跨领域验收计划。

## 5. 技术职责与工程约束

项目语言、框架、基础设施及其技术基线统一维护在 [PROJECT_CONTEXT.md](../../PROJECT_CONTEXT.md)，本节不重复维护技术选型清单。

LangGraph Checkpointer 与业务 ORM 数据访问采用独立的连接管理和持久化边界；HTTP 请求事务及非 HTTP 入口的事务生命周期统一遵循 [PROJECT_CONTEXT.md](../../PROJECT_CONTEXT.md)。专题实现约束见对应设计文档，架构决策及其状态见 [ADR 索引](../adr/README.md)。
