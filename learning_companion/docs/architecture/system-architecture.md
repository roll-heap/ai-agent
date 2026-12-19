# 系统总体架构

## 4. 总体业务架构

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

### 4.1 AI 学习导师 Agent

AI 学习导师 Agent 是系统统一交互入口，负责理解用户意图、判断任务所属领域、组织上下文、选择工具并协调业务服务。

职责边界：
- 负责跨模块任务的理解和协调；
- 根据用户意图调用相应领域服务；
- 组合会话历史、用户记忆、学习状态和检索资料；
- 决定何时提问、讲解、检索或指导实践；
- 不直接承担所有领域数据的持久化和复杂业务规则；
- 不将领域服务中的每个内部操作都设计成 Agent。

### 4.2 个人知识资产层（Personal Knowledge Assets）

个人知识资产层是六个业务模块共享的基础能力，管理：
- 原始文档：书籍、技术文档、源码和其他资料；
- 结构化知识：概念、知识点、摘要及其元数据；
- 向量索引：为语义检索提供索引；
- 学习记录：学习过程、结果、阅读笔记和实践记录；
- 知识关系：知识点之间、知识点与文档之间、知识点与学习记录之间的关联。

知识资产层应保留来源信息和内容类型。原始资料、用户笔记、AI 生成内容及用户确认内容需要能够区分。

## 5. Agent 架构与领域服务设计

### 5.1 第一阶段：单 Agent + 多领域 Service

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

**上下文准备与检索增强：** Context Builder 是 Agent Runtime 的上下文准备入口，每次 LLM 调用前构建模型输入。上下文由会话工作记忆、会话摘要、用户长期记忆、知识上下文、业务上下文和当前任务上下文组成。Checkpointer 保存完整原始消息与工作流 State；摘要存 PostgreSQL；用户长期记忆和知识 Chunk 分别通过 Qdrant `ls_user_memories`、`ls_knowledge_chunks` 进行语义召回；业务事实通过领域 Service 查询。Context Builder 负责按任务选择上下文来源、复用有效检索结果、按需补充检索、执行权限和来源校验，并通过 Token Budget Manager 控制预算和裁剪。工具执行后结合最新结果重建模型输入，但不无条件重复全部检索。裁剪不得破坏工具调用链，也不得修改 Checkpointer 保存的原始消息历史。详细设计见 [上下文管理架构](context-management.md)。

### 5.2 领域 Service 与候选工具

| 领域服务 | 主要职责 | 候选工具示例 |
|---|---|---|
| Learning Service | 目标、计划、进度、评估 | create_learning_goal、list_learning_goals、update_learning_goal、prepare_learning_plan、confirm_create_learning_plan、cancel_pending_learning_plan、get_learning_progress |
| Knowledge Service | 资产管理、检索、知识关联 | import_document、search_knowledge、get_knowledge_asset |
| Reading Service | 目录、章节、原文阅读和笔记 | get_document_outline、read_document_section、search_document |
| Teaching Service | 教学互动和理解分析 | analyze_answer、explain_concept、ask_guiding_question |
| Practice Service | 实验任务、代码分析和调试 | create_practice_task、analyze_code、diagnose_error |
| Memory Service | 长期记忆、学习记录和复习 | get_user_memory、update_user_memory、save_learning_record、get_weak_knowledge_points |

以上是职责和工具命名示例，不代表接口已经实现或参数契约已经确定。工具应保持职责单一、输入输出明确，并由 Service 执行必要的参数校验、权限检查和异常处理。

### 5.3 后续阶段：逐步演进为专业 Agent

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

## 6. 核心领域模型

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

## 9. 第一阶段范围与验收场景

第一阶段优先完成一个可持续使用的个人学习闭环。

建议范围：
1. 单 Agent 统一入口与基础 Tool Calling；
2. 六个业务领域的基本职责和 Service 边界；
3. 学习目标、计划、进度和学习记录；
4. 个人文档导入、基础解析、切分和检索；
5. 检索回答能够提供原文来源；
6. 基础深度阅读：目录、章节内容、原文问答和阅读笔记；
7. 苏格拉底式教学互动，必要时能够直接讲解；
8. 基础实践任务、代码分析和问题调试辅助；
9. 用户结构化记忆、薄弱点记录和基础复习计划；
10. Session 上下文管理与必要的业务状态持久化。

建议验收场景：
- 用户设定学习目标后，系统能够协助拆分计划并记录进度；
- 学习新知识时，导师能结合已有知识提出引导问题；
- 用户回答有误时，导师能够识别偏差并给出适当讲解；
- 多轮教学能够维持必要上下文；
- 一次学习结束后能够保存学习过程和结果；
- 导入文档后能够识别目录并建立基础索引；
- 文档问答能够返回可定位的原文依据；
- 用户能够围绕章节开展深入分析并保存阅读笔记；
- 用户进行实验或代码实践时，能够获得任务指导和问题分析；
- 系统能够记录薄弱知识点，并据此辅助安排复习。

以上为产品目标和建议验收场景，具体优先级及交付范围在实施专题中结合实际情况确认。当前已实现能力不在本文重复记录，统一以 [PROJECT_CONTEXT.md](../../PROJECT_CONTEXT.md) 为准。

## 10. 技术架构与技术映射

### 10.1 已确认的技术职责

| 技术 | 在本项目中的职责 |
|---|---|
| Python 3.14 | 项目开发语言与运行环境 |
| FastAPI | HTTP API 与应用生命周期管理 |
| LangChain | 模型接入、Prompt、Tool、Retriever 和 RAG 组件 |
| LangGraph | Agent 工作流执行、状态流转和工具调用编排 |
| Ollama | 本地模型服务首选方案 |
| PostgreSQL | 关系型业务数据与图状态持久化基础设施 |
| SQLAlchemy 2.0 Async ORM | 业务数据访问与异步 ORM |
| psycopg 3 | PostgreSQL 异步驱动 |

LangGraph Checkpointer 与业务 ORM 数据访问采用各自的连接管理方式。HTTP 请求级业务事务由 FastAPI 数据库依赖统一管理；Service / Repository 不自行提交或回滚事务。

### 10.2 已学习或待应用的技术主题

| 技术主题 | 在本项目中的应用方向 |
|---|---|
| LLM 与 Prompt | 导师角色、教学策略和回答约束 |
| Agent 与 Tool Calling | 统一入口调用领域 Service |
| LangGraph 工作流与 Agent Loop | 管理 Agent 执行流程、状态流转和受控工具调用循环 |
| Context Engineering | 组装 Session、记忆、状态和知识上下文 |
| Token 统计与摘要 | 控制上下文长度、处理历史信息 |
| User Long-term Memory | 保存用户背景和学习偏好 |
| Simple Notes / JSON Cards | 结构化保存记忆和学习信息 |
| Chunking | 文档切分和原文定位 |
| Dense Embedding | 语义向量检索 |
| BM25 / Sparse Retrieval | 关键词检索 |
| Hybrid Retrieval / RRF | 多路召回与融合 |
| Cross-Encoder | 候选结果重排序 |

Agentic RAG、RAPTOR、GraphRAG 和 Multi-Agent 属于后续学习与演进方向，不提前视为当前实现。

### 10.3 尚待评估

- 文档解析、OCR 和代码资料解析组件；
- Reranker 模型及其是否有必要引入；
- 文件存储方式；
- 云端模型供应商及其 LangChain 集成包；
- 用户数据备份、隐私和安全边界；
- 超出当前 Checkpointer 基础能力的长期任务持久化策略。

向量数据库已确定采用 Qdrant，Embedding 已确定采用本地 Ollama 的 `qwen3-embedding:4b`，不再属于待评估事项。具体配置见 ADR-010。

## 11. 分阶段建设与版本演进

| 阶段 | 目标方向 |
|---|---|
| V1.0 | 单 Agent + Tool Calling、六领域 Service、苏格拉底式教学、基础上下文管理、结构化用户记忆、基础文档导入与 RAG、原文引用、基础深度阅读、学习记录与实践指导 |
| V1.1 | 更完善的记忆提取与更新、知识增量同步、Contextual Retrieval、跨文档关联 |
| V2.0 | 根据学习成果评估专业 Agent 拆分，引入 Agent 协作、复杂任务规划、完善状态管理和可恢复长任务 |
| V3.0 | 评估 GraphRAG / RAPTOR、自适应复习、更精细的学习效果评估，以及在确有需要时扩展多用户、权限和审计能力 |

版本划分是演进建议，不是刚性承诺。每次升级应由已掌握的技术、实际使用问题和验证结果驱动。
