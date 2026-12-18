# AI Learning Companion 产品需求与总体架构设计

> 文档状态：已确认的产品方向与阶段性架构基线；具体实现状态以本项目源码为准。
>
> 所属项目：`learning_companion/`
>
> 当前阶段：产品与总体架构基线及阶段性实现记录。目标业务能力与当前已实现能力分别标注，具体实现状态以目标分支源码和用户验证反馈为准。

## 1. 产品定位

AI Learning Companion 是个人专属 AI 学习导师。系统以个人知识资产为基础，帮助用户制定学习目标、理解知识、深入阅读资料、完成实践，并持续记录学习过程和知识掌握情况。

核心原则：

1. 用户决定学习目标、学习节奏和学习方式，Agent 提供辅助而不替代用户决策。
2. 以个人知识资产作为回答和教学的重要依据，尽可能保留原文出处与定位。
3. 教学以苏格拉底式提问为主要方式，通过问题引导用户思考；用户遇到困难时应适时讲解，不能为了只提问而隐藏答案。
4. 区分原始资料、用户自己的理解与 AI 生成内容，不能把 AI 总结自动视为用户认可的知识。
5. 区分学习过程、长期记忆和业务学习状态；一次答对不等于已经长期掌握。
6. 业务模块先保持清晰边界，Agent 形态根据学习进度和实际复杂度逐步演进。

## 2. 第一阶段核心业务模块

第一阶段按六个业务模块组织。六个模块是产品业务划分，不等于六个独立 Agent；第一阶段由统一的 AI 学习导师 Agent 协调。

### 2.1 学习管理（Learning Management）

**职责：** 管理用户的学习目标、计划、进度和学习评估。

主要能力：
- 学习目标创建、调整与跟踪；
- 学习计划制定与阶段拆分；
- 学习进度记录；
- 学习任务与待办管理；
- 阶段性学习评估；
- 学习计划与实际进度之间的偏差识别。

### 2.2 知识管理（Knowledge Management）

**职责：** 管理个人学习资料和结构化知识，并为其他业务模块提供知识检索与关联能力。

主要能力：
- 书籍、技术文档、个人笔记、源码资料等知识资产管理；
- 文档导入、解析和元数据管理；
- 文档切分与 Chunk 管理；
- 原始内容、结构化知识和来源定位管理；
- Dense Retrieval、Sparse Retrieval 与 Hybrid Retrieval；
- RRF 检索结果融合；
- Cross-Encoder Reranking；
- 知识点关联和跨文档关联；
- 文档增量更新与索引同步。

检索流程是目标能力设计，具体检索组件、存储和索引方案仍需结合实际资料规模与技术学习进度评估。

### 2.3 深度阅读（Deep Reading）

**职责：** 帮助用户围绕原始资料开展有上下文、有出处的深入阅读。

主要能力：
- 文档解析与目录识别；
- 章节结构拆解；
- 章节内容分析与总结；
- 核心概念解释；
- 基于原文的内容问答；
- 阅读进度跟踪；
- 阅读笔记整理；
- 章节与其他知识点之间的关联。

深度阅读必须尽可能保留原始文档、章节定位、原文上下文和引用来源，不能只保存 AI 总结而丢失原文依据。

### 2.4 教学互动（Teaching Interaction）

**职责：** 承担用户与 AI 学习导师之间的教学对话，促进理解和主动思考。

主要能力：
- 苏格拉底式提问；
- 概念讲解与循序引导；
- 用户回答分析；
- 理解偏差与认知盲点识别；
- 结合前置知识进行解释；
- 用户追问与答疑；
- 根据用户反馈调整讲解深度和提问难度。

教学互动不应退化为连续提问。用户明确要求答案或持续无法推进时，应给出必要解释，再通过问题确认理解。

### 2.5 实践指导（Practice Guidance）

**职责：** 帮助用户把知识转化为可执行的实验和工程实践。

主要能力：
- 实验任务拆解与指导；
- 实践步骤和目标说明；
- 代码阅读与分析；
- 代码编写建议；
- 问题定位与调试指导；
- 实践结果分析；
- 实践成果与相关知识点关联。

代码是否运行成功、测试是否通过等状态必须以用户实际反馈或可核验的执行结果为准，不能仅凭生成代码推断。

### 2.6 学习记忆（Learning Memory）

**职责：** 记录学习过程、用户长期学习特征和知识掌握状态，为后续教学和复习提供依据。

主要能力：
- 学习过程与学习结果记录；
- 用户知识背景、学习偏好等长期记忆管理；
- 薄弱知识点识别；
- 待解决问题跟踪；
- 复习计划与复习提醒；
- 知识掌握状态的持续更新；
- 学习记录与知识资产关联。

读过资料不等于掌握；一次正确回答不应直接将知识点永久标记为已掌握。掌握状态应结合多次表现、实践结果和时间维度逐步更新。

## 3. 总体业务架构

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

### 3.1 AI 学习导师 Agent

AI 学习导师 Agent 是系统统一交互入口，负责理解用户意图、判断任务所属领域、组织上下文、选择工具并协调业务服务。

职责边界：
- 负责跨模块任务的理解和协调；
- 根据用户意图调用相应领域服务；
- 组合会话历史、用户记忆、学习状态和检索资料；
- 决定何时提问、讲解、检索或指导实践；
- 不直接承担所有领域数据的持久化和复杂业务规则；
- 不将领域服务中的每个内部操作都设计成 Agent。

### 3.2 个人知识资产层（Personal Knowledge Assets）

个人知识资产层是六个业务模块共享的基础能力，管理：
- 原始文档：书籍、技术文档、源码和其他资料；
- 结构化知识：概念、知识点、摘要及其元数据；
- 向量索引：为语义检索提供索引；
- 学习记录：学习过程、结果、阅读笔记和实践记录；
- 知识关系：知识点之间、知识点与文档之间、知识点与学习记录之间的关联。

知识资产层应保留来源信息和内容类型。原始资料、用户笔记、AI 生成内容及用户确认内容需要能够区分。

## 4. 技术架构与分阶段 Agent 演进

业务模块划分相对稳定，Agent 架构根据技术掌握程度和真实业务复杂度演进。

### 4.1 第一阶段：单 Agent + 多领域 Service

第一阶段采用一个 AI 学习导师 Agent 作为统一入口，六个业务模块以领域 Service 形式提供能力。

建议结构：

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
- LangGraph 作为唯一的 Agent 执行与状态编排框架，负责工作流执行、状态流转和受控的工具调用循环；
- Agent 通过 Tool Calling 调用领域 Service；
- 基础上下文管理与基础 RAG；
- 用户结构化长期记忆、学习记录和阅读笔记；
- 同时支持云端模型和本地模型，本地模型服务首选 Ollama。

第一阶段不引入 Multi-Agent，也不另行实现平行的自定义 Agent Loop。LangGraph 的图结构、State 定义、节点与边、Checkpointer 和持久化策略在具体功能设计阶段确定。六个业务领域仍然是 Service 边界，不拆分为六个 Agent。

### 4.2 后续阶段：逐步演进为专业 Agent

随着学习深入，结合 Agent 协作、任务规划、状态管理等知识，并根据模块职责独立性、协作复杂度和实际收益，逐步评估将部分领域 Service 升级为专业 Agent。

未来候选映射：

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

## 5. 领域服务与候选工具

第一阶段以领域 Service 承载业务规则，Agent 通过 Tool Calling 使用经过封装的能力。

| 领域服务 | 主要职责 | 候选工具示例 |
|---|---|---|
| Learning Service | 目标、计划、进度、评估 | create_learning_goal、list_learning_goals、update_learning_goal；update_learning_plan、get_learning_progress |
| Knowledge Service | 资产管理、检索、知识关联 | import_document、search_knowledge、get_knowledge_asset |
| Reading Service | 目录、章节、原文阅读和笔记 | get_document_outline、read_document_section、search_document |
| Teaching Service | 教学互动和理解分析 | analyze_answer、explain_concept、ask_guiding_question |
| Practice Service | 实验任务、代码分析和调试 | create_practice_task、analyze_code、diagnose_error |
| Memory Service | 长期记忆、学习记录和复习 | get_user_memory、update_user_memory、save_learning_record、get_weak_knowledge_points |

以上是职责和工具命名示例，不代表接口已经实现或参数契约已经确定。工具应保持职责单一、输入输出明确，并由 Service 执行必要的参数校验、权限检查和异常处理。

## 6. 上下文、记忆与学习状态

系统需要区分三类不同信息，避免将所有信息混入 Session 对话历史。

| 信息类型 | 含义 | 示例 |
|---|---|---|
| Trajectory（学习轨迹） | 记录一次或多次学习活动中的过程与交互 | 提问、回答、工具调用、阅读行为、实践过程 |
| User Long-term Memory（用户长期记忆） | 跨会话保留相对稳定的用户背景与偏好 | 已有知识背景、学习偏好、长期目标 |
| Business State（业务状态） | 记录可持续更新的业务进度和状态 | 学习计划状态、章节进度、知识掌握程度、待复习列表 |

上下文组装时按用途选择：
- Session 对话历史用于当前会话连续性；
- User Long-term Memory 用于个性化教学；
- Business State 用于确定下一步学习任务；
- 知识检索结果用于提供可追溯的事实依据；
- Trajectory 用于回顾学习过程和形成学习记录。

记忆更新需要考虑信息来源、置信程度、更新时间和用户确认情况。模型推断出的用户特征不能无条件覆盖用户明确表达的信息。

## 7. 核心数据对象

第一阶段建议围绕以下核心对象建模：

| 对象 | 职责 |
|---|---|
| UserProfile | 用户基本学习背景、偏好和长期目标 |
| KnowledgeAsset | 原始文档、源码、笔记等知识资产的统一描述 |
| MemoryItem | 用户长期记忆条目及其来源、类型和可信状态 |
| LearningSession | 一次有边界的学习活动及其上下文 |
| LearningRecord | 学习过程、学习结果、评估和复习信息 |
| ReadingNote | 与文档及章节定位关联的阅读笔记 |

这些是领域概念层面的核心对象，不等于最终数据库表结构。后续需要结合业务关系、生命周期、查询方式和持久化技术进一步细化。

## 8. 知识检索与阅读资料处理

知识管理和深度阅读共享文档解析及来源定位能力，但使用目的不同：

- 知识管理关注跨资料的知识发现、检索和关联；
- 深度阅读关注特定文档或章节的连续阅读、理解和分析。

建议的基础知识处理链路：

```text
原始资料导入
   │
   ▼
文档解析与结构识别
   │
   ▼
Chunk 切分 + 元数据 + 原文定位
   │
   ├── 原始内容与文件存储
   ├── 结构化知识管理
   └── Embedding 与检索索引
              │
              ▼
       Dense / Sparse Retrieval
              │
              ▼
       Hybrid Retrieval + RRF
              │
              ▼
       Cross-Encoder Reranking
              │
              ▼
       结果与原文来源返回
```

上述链路是目标能力设计。第一阶段先实现满足当前资料类型和规模的基础导入、切分、索引、检索和来源追踪，不要求一次性实现所有高级检索能力。Agentic RAG、RAPTOR、GraphRAG 等不作为第一阶段前置条件。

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

以上为建议验收场景，具体优先级和范围可在实施前结合实际使用情况再确认。

## 10. 已学技术映射与实现边界

本项目以逐步学习和实践为前提，不将设计目标误写成现有实现。

| 已学习或已接触的技术主题 | 在本项目中的应用方向 | 当前边界 |
|---|---|---|
| LLM 与 Prompt | 导师角色、教学策略和回答约束 | 需要结合实际对话迭代 |
| Agent 与 Tool Calling | 统一入口调用领域 Service | 第一阶段采用单 Agent |
| LangGraph 工作流与 Agent Loop | 管理单 Agent 的执行流程、状态流转和受控工具调用循环 | 使用 LangGraph 统一编排；具体图结构按业务流程设计 |
| Context Engineering | 组装 Session、记忆、状态和知识上下文 | 先实现必要上下文 |
| Token 统计与摘要 | 控制上下文长度、处理历史信息 | 依据模型和场景验证 |
| User Long-term Memory | 保存用户背景和学习偏好 | 与学习业务状态分离 |
| Simple Notes / JSON Cards | 结构化保存记忆和学习信息 | 需要定义来源与更新规则 |
| Chunking | 文档切分和原文定位 | 结合文档结构设计 |
| Dense Embedding | 语义向量检索 | 需要选择模型和存储方案 |
| BM25 / Sparse Retrieval | 关键词检索 | 作为混合检索候选能力 |
| Hybrid Retrieval / RRF | 多路召回与融合 | 按检索效果逐步引入 |
| Cross-Encoder | 候选结果重排序 | 根据效果和资源成本评估 |

Agentic RAG 虽已接触相关理论，但独立代码实践尚未完成，因此第一阶段不把自主多轮检索循环作为必要能力。RAPTOR、GraphRAG 和 Multi-Agent 等作为后续学习与演进方向，不提前视为当前实现。

## 11. 版本演进建议

| 阶段 | 目标方向 |
|---|---|
| V1.0 | 单 Agent + Tool Calling、六领域 Service、苏格拉底式教学、基础上下文管理、结构化用户记忆、基础文档导入与 RAG、原文引用、基础深度阅读、学习记录与实践指导 |
| V1.1 | 更完善的记忆提取与更新、知识增量同步、Contextual Retrieval、跨文档关联 |
| V2.0 | 根据学习成果评估专业 Agent 拆分，引入 Agent 协作、复杂任务规划、完善状态管理和可恢复长任务 |
| V3.0 | 评估 GraphRAG / RAPTOR、自适应复习、更精细的学习效果评估，以及在确有需要时扩展多用户、权限和审计能力 |

版本划分是演进建议，不是刚性承诺。每次升级应由已掌握的技术、实际使用问题和验证结果驱动。

## 12. 技术选型原则与待决事项

### 12.1 已确认的架构方向

- 产品定位为个人专属 AI 学习助手；
- 个人知识资产覆盖技术书籍/文档、个人笔记/学习记录和源码资料；
- 教学方式以苏格拉底式引导为主，必要时直接讲解；
- 第一阶段六个核心业务模块；
- 第一阶段采用单 Agent + 多领域 Service + Tool Calling + 基础 RAG；
- Python 3.14、FastAPI、LangChain、LangGraph 和 Ollama 已确认作为第一阶段基础技术栈；
- PostgreSQL 已选定为关系型数据库；数据库访问层采用 SQLAlchemy 2.0 Async ORM，使用 psycopg 3 作为 PostgreSQL 异步驱动，由 SQLAlchemy AsyncEngine 统一管理连接池；FastAPI 数据库依赖统一管理请求级 AsyncSession 和事务，正常完成时提交、异常时回滚；
- 数据关联采用显式处理策略：关联 ID 使用普通字段保存，不声明数据库外键约束或 ORM `ForeignKey`；新增、查询、修改和删除时，由 Service / Repository 通过明确查询和业务代码校验关联记录存在性、用户归属及删除限制，不依赖数据库外键报错进行业务校验，也不依赖数据库或 ORM 自动级联。具体规范见 `PROJECT_CONTEXT.md`；

- LangChain 负责模型与 RAG 组件，LangGraph 是唯一的 Agent 执行与状态编排框架；
- 同时支持云端和本地模型，具体云端供应商按实际模型需求选择；
- 后续结合学习内容和业务复杂度，评估专业 Agent 与 Multi-Agent 演进；
- 业务模块和个人知识资产层保持清晰边界。

### 12.2 尚待评估

- 向量数据库或向量索引方案；
- 文档解析、OCR 和代码资料解析组件；
- Embedding 模型与 Reranker 模型；
- 文件存储方式；
- LangGraph Checkpointer 的具体实现及 Session、长期任务的持久化策略；
- 云端模型供应商及其 LangChain 集成包；
- 用户数据备份、隐私和安全边界。

### 12.3 技术栈边界

本项目拥有独立的项目目录、配置和实现状态。Python 3.14、FastAPI、LangChain、LangGraph 和 Ollama 已作为第一阶段基础技术栈确认；PostgreSQL 已选定为关系型数据库并完成基础连接设施接入；向量存储及其他基础设施仍需结合实际需求评估。不直接复制 book 中的实验代码作为正式产品实现，也不将其他项目的实现状态视为本项目状态。

## 13. 实施原则

1. 先保持六个业务模块的职责边界清晰，再决定内部实现方式。
2. 先完成单 Agent 和领域 Service 的闭环，不为提前实现 Multi-Agent 增加复杂度。
3. 每项能力先说明业务目的、技术原理和验收方式，再进入编码。
4. 先实现可用的基础 RAG 和来源追踪，再根据检索问题引入高级策略。
5. 记忆、学习轨迹和业务状态分别建模，避免混淆。
6. 任何实现状态都以目标分支源码和实际验证结果为依据。
7. book 的学习实验与 learning_companion 的正式实现分别记录，不能混为一谈。


## 14. 当前工程实现进度（截至 2026-12-18）

本节记录 `learning_companion` 工程已经落地并经用户手工验证的基础能力。它不改变前文产品目标和总体架构，也不表示第一阶段业务闭环已经完成。

### 14.1 已实现并验证的基础能力

| 能力 | 实现位置 | 状态与说明 |
|---|---|---|
| FastAPI 应用及启动入口 | `src/learning_companion/main.py` | 已实现；应用可通过 main 入口启动，用户已确认启动成功 |
| 日志与请求追踪 | `infrastructure/logging_config.py`、`infrastructure/tracing.py` | Loguru 与 OpenTelemetry 基础接入已完成并验证 |
| PostgreSQL / SQLAlchemy 数据访问与事务管理 | `infrastructure/datasource.py`、`api/dependencies.py`、`api/routes/database.py`、Conversation model / Repository / Service、`main.py` lifespan | 已接入 SQLAlchemy 2.0 `AsyncEngine` 与 psycopg 3 异步驱动，由 Engine 统一管理连接池；FastAPI lifespan 负责创建和释放 Engine。统一的 `DatabaseSession` 依赖创建请求级 `AsyncSession`，并通过 `session.begin()` 管理请求事务：正常完成时提交，异常时回滚，使用 `Depends(scope="function")` 确保事务在响应发送前结束。Service 和 Repository 不负责事务生命周期。同一 HTTP 请求中的多个 Service/Repository 操作共享事务。`/test/database` 连通性测试、`/health/database` 正常场景 HTTP 200 和异常场景 HTTP 503 已验证；`pool_pre_ping` 已启用。用户已验证数据库恢复后应用无需重启即可重新建立连接。Conversation ORM 模型、Repository 和 ConversationService 已实现；新事务边界尚待用户本地验证。 |
| 模型接入 | `llm/factory.py` 及配置模块 | 通过 LangChain 统一模型接口接入 Ollama，模型调用已验证 |
| LangGraph 状态定义 | `agent/state.py` | 已定义 `TutorState`，包含 `messages` 字段，并通过 `add_messages` 合并消息 |
| LangGraph Agent 工具调用图 | `agent/graph.py`、`agent/context.py` | 已实现 `build_tutor_graph(chat_model, checkpointer)`；包含 `agent` 与 `tools` 节点，通过 `tools_condition` 控制工具调用循环，并绑定 PostgreSQL Checkpointer；已接入学习目标创建、列表查询和更新三个工具 |
| Conversation 会话管理 API | `api/routes/conversation.py`、`api/schemas/conversation.py`、ConversationService / Repository | 已实现会话创建、列表、详情、标题修改和归档接口；会话查询按 `conversation_id + user_id` 校验归属，用户已完成手工验证 |
| HTTP 对话接口与会话关联 | `api/routes/chat.py`、`api/dependencies.py` | `POST /chat` 接收 `conversation_id` 和 `message`；服务端按当前用户校验会话归属，从数据库读取会话对应的 `thread_id` 后调用 LangGraph。不存在或不属于当前用户的会话返回 HTTP 404，归档会话返回 HTTP 409，并拒绝额外请求字段；用户已完成手工验证 |
| 应用启动时组装图 | `main.py` lifespan | 初始化 ChatModel、Checkpointer 和 Tutor Graph，并保存到 `app.state` 供路由访问 |
| 学习目标 Tool Calling | `tools/learning_tools.py`、`services/learning/learning_service.py`、`infrastructure/persistence/repository/learning_goal_repository.py`、`agent/context.py`、`agent/graph.py`、`api/routes/chat.py` | 已实现 `create_learning_goal` 创建工具、`list_learning_goals` 列表查询工具和 `update_learning_goal` 更新工具；`ToolContext` 注入可信 `user_id` 与请求级 `AsyncSession`，工具经 LearningService 和 LearningGoalRepository 访问 PostgreSQL。查询按当前用户过滤、按创建时间倒序，空结果返回空列表。更新通过 `goal_id + user_id` 定位目标，只修改用户明确指定的 `title`、`description`、`target_date`、`status` 字段；状态值为 `active`（进行中）、`completed`（已完成）和 `paused`（已暂停），仅在用户明确表达状态变更意图时修改，Agent 不得根据日期或上下文自行推断状态。目标不明确时先查询或澄清，不得猜测；更新失败时必须明确报告，不得声称成功。创建、查询和更新均已由用户手工验证；`LearningGoal` ORM 的 `status` CHECK 约束已修正。 |

### 14.2 当前对话流程

当前已实现并经用户手工验证的调用链：

```text
HTTP POST /chat（conversation_id、message）
      │
      ▼
FastAPI chat route
      │
      ├── 获取当前用户身份
      │
      ├── ConversationService 按 conversation_id + user_id 查询
      │       ├── 不存在或不属于当前用户：HTTP 404
      │       └── 已归档：HTTP 409
      │
      ▼
读取 Conversation.thread_id
      │
      ▼
Tutor Graph.ainvoke(input, config, context)
      │
      ├── PostgreSQL Checkpointer 按 thread_id 恢复状态
      │
      ▼
agent node：System Prompt + messages → 绑定工具的 ChatModel
      │
      ├── 无 tool_calls → END，返回模型回答
      │
      └── 有 tool_calls → tools node（ToolNode）
                              │
                              ▼
                    create_learning_goal / list_learning_goals / update_learning_goal
                              │
                              ▼
                    ToolContext（user_id、AsyncSession）
                              │
                              ▼
                    LearningService
                              │
                              ▼
                    LearningGoalRepository
                              │
                              ▼
                    PostgreSQL learning_goals
                              │
                              ▼
                    返回工具结果 → agent node → 最终回答
```

每个 Conversation 使用数据库中独立的 `thread_id`，从而隔离不同会话的 LangGraph 上下文；同一会话可跨请求恢复上下文。当前图通过条件边实现 Agent → Tools → Agent 的工具调用循环，已接入 `create_learning_goal`、`list_learning_goals` 和 `update_learning_goal` 三个学习目标工具。创建工具将目标写入 PostgreSQL；查询工具按可信 `user_id` 查询该用户的全部目标，并按 `created_at` 倒序返回；更新工具通过 `goal_id + user_id` 定位目标，只更新用户明确指定的字段。三个工具均复用 Chat 请求注入的可信用户身份和请求级 `AsyncSession`；业务数据访问遵循 FastAPI 请求事务边界。学习目标属于用户，不与创建它的 Conversation 或 LangGraph `thread_id` 建立关联。更新状态仅允许 `active`（进行中）、`completed`（已完成）和 `paused`（已暂停）；Agent 只有在用户明确表达状态变更意图时才修改状态，不得自行推断。目标不明确时先查询或澄清，不得猜测。

### 14.3 当前未实现的能力与边界

- Conversation 会话管理和 Chat 关联：基础会话管理 API、会话归属校验、Conversation 与 LangGraph `thread_id` 关联、不同会话上下文隔离、同一会话跨请求上下文恢复，以及归档会话禁止继续对话均已实现并经用户手工验证。
- 多轮会话上下文与状态持久化：由 PostgreSQL LangGraph Checkpointer 按 Conversation 对应的 `thread_id` 恢复和持久化；不再使用所有请求共用的固定开发 `thread_id`。
- Tool Calling：学习管理领域已实现并经用户手工验证 `create_learning_goal` 创建工具、`list_learning_goals` 列表查询工具和 `update_learning_goal` 更新工具；其他学习管理能力，以及知识管理、深度阅读、教学互动、实践指导和学习记忆等领域工具尚未实现，六个领域 Service 体系也尚未完整落地。`LearningGoal` ORM 的 `status` CHECK 约束已修正。
- RAG、文档导入与知识检索：尚未实现。
- 用户长期记忆、学习轨迹和业务状态持久化：尚未实现。
- PostgreSQL 数据访问与事务管理：采用 SQLAlchemy 2.0 Async ORM 和 psycopg 3；应用级 `AsyncEngine` 管理连接池。FastAPI 通过统一的 `DatabaseSession` 依赖创建请求级 `AsyncSession`，并在请求边界开启事务，正常完成时提交、异常时回滚，事务在响应发送前结束；Service 和 Repository 不负责事务管理。连接池启用 `pool_pre_ping`，数据库恢复后应用可在后续请求中重新建立连接，无需重启服务（该恢复行为已由用户验证）。
- PostgreSQL 业务数据访问层：Conversation ORM 模型、ConversationRepository 和 ConversationService 已实现。HTTP 请求事务由 FastAPI 数据库依赖统一管理，Service 和 Repository 不开启、提交或回滚事务；同一请求中的多个 Service/Repository 操作共享事务。非 HTTP 入口需要在应用入口显式管理事务。当前阶段不引入 Alembic。

因此，当前状态应准确表述为“Conversation 基础会话管理及其与 LangGraph 多轮对话状态的关联已实现并经用户手工验证；学习目标创建、列表查询与更新 Tool Calling 基础链路已实现并经用户手工验证”。当前实现学习目标创建、列表查询和更新三个工具，不能据此认为六个领域 Service、完整单 Agent 业务编排或第一阶段产品闭环已经完成。`LearningGoal` ORM 中 `status` CHECK 约束字符串已修正。

