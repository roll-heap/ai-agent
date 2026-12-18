# AI Learning Companion 产品需求与总体架构设计

> **文档定位：** 本文档维护产品需求、业务设计、目标架构和长期演进方向。
>
> **所属工程：** `learning_companion/`
>
> **实现状态：** 本文描述的能力属于产品目标或架构设计，不代表已经落地。当前代码实现与用户验证状态统一以 [PROJECT_CONTEXT.md](../PROJECT_CONTEXT.md) 为准。

## 1. 产品定位与核心原则

AI Learning Companion 是个人专属 AI 学习导师。系统以个人知识资产为基础，帮助用户制定学习目标、理解知识、深入阅读资料、完成实践，并持续记录学习过程和知识掌握情况。

核心原则：

1. 用户决定学习目标、学习节奏和学习方式，Agent 提供辅助而不替代用户决策。
2. 以个人知识资产作为回答和教学的重要依据，尽可能保留原文出处与定位。
3. 教学以苏格拉底式提问为主要方式，通过问题引导用户思考；用户遇到困难时应适时讲解，不能为了只提问而隐藏答案。
4. 区分原始资料、用户自己的理解与 AI 生成内容，不能把 AI 总结自动视为用户认可的知识。
5. 区分学习过程、长期记忆和业务学习状态；一次答对不等于已经长期掌握。
6. 业务模块保持清晰边界，Agent 形态根据技术掌握程度和真实业务复杂度逐步演进。

## 2. 用户需求与核心场景

产品围绕个人持续学习过程提供支持，核心场景包括：

- **目标与计划管理**：用户设定学习目标，导师协助拆分学习计划和阶段，并根据用户明确提供的约束给出建议。
- **知识理解**：用户学习新概念时，导师结合已有知识背景进行解释、提问和引导。
- **深度阅读**：用户围绕书籍、技术文档或源码开展章节级阅读、分析和问答，并保留原文定位。
- **实践指导**：用户进行实验或工程实践时，导师提供任务指导、代码分析和问题调试建议。
- **学习复盘**：学习活动结束后，系统记录过程、结果和待解决问题，为后续学习提供依据。
- **知识检索**：用户从个人资料中查找知识，回答应尽可能返回原文来源。
- **长期个性化**：系统逐步沉淀用户明确表达且有依据的学习背景、偏好和知识掌握信息，辅助后续教学。

用户始终拥有学习目标、学习节奏、学习方式和业务状态的最终决定权。模型不得将推断当作用户明确事实，也不得擅自修改用户的业务状态。

## 3. 业务架构与领域职责

第一阶段按六个业务模块组织。六个模块是产品业务边界，不等于六个独立 Agent；第一阶段由统一的 AI 学习导师 Agent 协调。

### 3.1 学习管理（Learning Management）

**职责：** 管理用户的学习目标、计划、进度和学习评估。

主要能力：
- 学习目标创建、调整与跟踪；
- 学习计划制定与阶段拆分；
- 学习进度记录；
- 学习任务与待办管理；
- 阶段性学习评估；
- 学习计划与实际进度之间的偏差识别。

### 3.2 知识管理（Knowledge Management）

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

检索流程属于目标能力设计，具体检索组件、存储和索引方案应结合实际资料规模与检索效果评估。

### 3.3 深度阅读（Deep Reading）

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

深度阅读应尽可能保留原始文档、章节定位、原文上下文和引用来源，不能只保存 AI 总结而丢失原文依据。

### 3.4 教学互动（Teaching Interaction）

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

### 3.5 实践指导（Practice Guidance）

**职责：** 帮助用户把知识转化为可执行的实验和工程实践。

主要能力：
- 实验任务拆解与指导；
- 实践步骤和目标说明；
- 代码阅读与分析；
- 代码编写建议；
- 问题定位与调试指导；
- 实践结果分析；
- 实践成果与相关知识点关联。

代码是否运行成功、测试是否通过等状态必须以用户实际反馈或可核验执行结果为准，不能仅凭生成代码推断。

### 3.6 学习记忆（Learning Memory）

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

## 7. 上下文、记忆与学习状态架构

系统必须区分不同用途的信息，避免将所有信息混入 Session 对话历史，也不能把 Checkpointer 的状态持久化等同于模型上下文管理。

| 信息类型 | 含义 | 权威来源或用途 |
|---|---|---|
| Session History | 当前会话的原始消息历史，包含用户、AI 和工具消息 | LangGraph Checkpointer；保留完整历史 |
| Recent Context | 当前任务需要的近期连续消息 | 每轮从原始历史中筛选，注入模型 |
| Conversation Summary | 对较早对话中有效信息的压缩表示 | PostgreSQL 保存正文，Qdrant 提供语义检索 |
| Decision Memory | 用户明确确认或形成的重要决策及其适用范围 | 独立持久化；不依赖普通对话摘要 |
| User Long-term Memory | 跨会话保留相对稳定的用户背景与偏好 | 用户长期记忆数据 |
| Business State | 可持续更新的业务进度和状态 | PostgreSQL 等业务数据库，业务数据为权威 |
| Knowledge Context | 为当前任务检索到的知识资料 | 知识资产及其来源；按需注入模型 |
| Trajectory | 一次或多次学习活动中的过程与交互 | 用于回顾学习过程和形成学习记录 |

上下文组装时按任务选择信息：
- Session 原始历史用于追溯完整对话，不意味着每轮都将全部历史发送给模型；
- Recent Context 维持当前任务所需的对话连续性；
- Conversation Summary 提供较早对话中的有效背景；
- Decision Memory 提供用户确认的重要约束和决策；
- User Long-term Memory 用于个性化教学；
- Business State 用于确定当前业务事实和下一步任务；
- Knowledge Context 提供可追溯的知识资料依据；
- Trajectory 用于回顾学习过程和形成学习记录。

记忆更新需要考虑信息来源、置信程度、更新时间和用户确认情况。模型推断出的用户特征不能无条件覆盖用户明确表达的信息。业务数据库中的业务事实不能由摘要或向量检索结果替代。

### 7.1 原始历史与模型输入分离

LangGraph Checkpointer 负责恢复和持久化完整原始 State，包括原始消息历史及工作流状态。Context Builder 在每轮模型调用前，根据当前任务动态构建模型输入。

必须遵循以下边界：
1. 不将摘要写回并替换 `state["messages"]`，不通过上下文裁剪删除 Checkpointer 中的原始消息。
2. 原始历史用于事实追溯、摘要校准和必要时的历史回查；模型输入只是按任务和 Token 预算构建的上下文视图。
3. `pending_learning_plan` 等工作流业务状态独立于对话裁剪，不能因上下文压缩而丢失。
4. Checkpointer 状态持久化与业务数据库事务是不同的持久化边界，不假设二者天然具备原子一致性。

### 7.2 Context Builder 职责与调用流程

Context Builder 是模型调用前的上下文组装入口，负责协调上下文来源并生成本轮模型输入。其内部职责包括：

- **Recent Message Manager**：筛选近期连续消息，按完整对话和工具调用链组织消息。
- **Summary Manager**：读取已持久化摘要，按策略增量更新或触发全量校准。
- **Decision Memory Manager**：按当前任务检索相关的重要决策，并回查 PostgreSQL 正文。
- **Token Budget Manager**：统计输入 Token，分配预算，执行安全裁剪。
- **Context Builder**：协调上述能力，按稳定顺序组装最终模型输入。

这些是逻辑职责，不要求机械地拆成五个独立类或服务。模块边界根据实际代码复杂度确定。

基本调用流程：

```text
API 接收用户请求
      │
      ▼
LangGraph Checkpointer 恢复完整原始 State
      │
      ▼
Context Builder 读取摘要、决策记忆及必要业务上下文
      │
      ▼
Token Budget Manager 统计 Token、分配预算并裁剪
      │
      ▼
构建本轮模型输入
      │
      ▼
LLM / Tool Calling
      │
      ▼
LangGraph Checkpointer 持久化原始消息和 State
      │
      └── 按策略独立更新摘要与决策记忆
```

Context Builder 只负责构建模型输入，不直接修改原始历史，也不包办所有持久化事务。摘要和决策记忆的更新策略必须与模型调用主流程保持清晰边界。

### 7.3 近期消息管理与工具调用链完整性

近期消息用于保持当前任务的连续性，不能简单按固定消息条数截断。筛选与裁剪必须遵循：

1. 优先保留当前用户消息、当前任务必要的近期上下文和完整的工具交互。
2. 工具调用消息及其对应 ToolMessage 必须作为完整交互单元处理。
3. 不得留下缺少工具结果的工具调用，也不得保留无法对应到调用的孤立 ToolMessage。
4. 超预算时从较早的完整消息组开始裁剪，不能破坏消息协议结构。
5. 被裁剪的原始消息仍保留在 Checkpointer 中，可用于摘要校准或后续历史回查。

### 7.4 增量摘要与全量校准

摘要不是每轮重新生成，而是持久化后重复使用，并按策略更新。

**增量摘要：**
- 基于当前有效摘要和新增的有效消息生成下一版本摘要；
- 摘要输入过滤无关系统消息、重复消息和不完整工具调用片段；
- 以完整对话及工具调用链为单位组织摘要输入；
- 重点保留用户明确事实、确认的重要决策、当前任务背景和未完成事项，并区分事实与推测。

**全量校准：**
- 定期从 Checkpointer 中的原始历史重新提取有效消息，生成完整摘要；
- 用于纠正增量摘要可能出现的遗漏、偏差或信息累积失真；
- 全量校准不能删除或覆盖原始历史。

**版本替换与失败处理：**
- 新摘要生成并成功持久化后，才将其设为当前有效版本；
- 生成或持久化失败时保留旧版本，不能先失效旧摘要再尝试写入新摘要；
- 摘要是历史信息的压缩表示，不是业务事实权威来源。

### 7.5 重要决策独立存储与检索

重要决策需要从普通对话摘要中独立出来，避免长期工程约束、用户确认的方案和关键偏好在摘要压缩中丢失。

决策记忆建议记录：
- 决策内容及简要说明；
- 适用范围或关联业务对象；
- 决策时间；
- 当前状态和版本，例如生效、被替代或撤销；
- 来源消息标识，支持追溯原始对话。

决策记忆应独立持久化，按当前任务检索相关内容。决策记忆属于长期上下文，不等同于业务状态：学习目标、学习计划等可变业务事实仍以业务数据库为准；用户明确确认的架构决策也不能仅依赖模型从历史对话中重新推断。

### 7.6 Token 预算与历史裁剪策略

模型上下文窗口同时受输入和输出 Token 限制。上下文预算应先预留输出空间，再为模型输入分配预算：

```text
可用输入预算 = 模型上下文窗口 - 最大输出预留
历史上下文预算 = 可用输入预算
                 - System Prompt
                 - Tool Definitions
                 - 本轮用户消息及必要内容
                 - 安全余量
```

上下文内容优先级：
- **P0 必须保留**：System Prompt、工具定义、本轮用户消息及当前任务必要信息；
- **P1 高优先级**：当前任务必需的近期消息和完整工具调用链；
- **P2 中优先级**：与当前任务相关的历史摘要；
- **P3 按需加载**：相关重要决策和其他历史信息；
- **P4 优先裁剪**：与当前任务无关或已经过时的历史内容。

Token 统计优先使用模型集成支持的消息 Token 计数能力，或使用对应模型的 Tokenizer。必须考虑工具 Schema、多模态内容和不同模型集成的统计差异，并预留安全余量。超预算时按完整消息组裁剪较早内容，不得为了满足预算破坏工具调用链。

### 7.7 PostgreSQL 与 Qdrant 的数据职责

上下文摘要、重要决策和知识切片采用 PostgreSQL + Qdrant 的分层存储：

- PostgreSQL 保存摘要正文、决策正文、知识切片正文及业务元数据，是业务事实和内容正文的权威来源。
- Qdrant 保存向量和必要检索 Payload，负责语义召回，不重复保存完整正文作为唯一数据源。
- 向量检索返回业务标识后，应用回查 PostgreSQL 获取正文，并执行用户归属和业务权限校验。
- Qdrant Payload 过滤用于缩小检索范围，不是唯一权限边界。
- 向量索引可以从 PostgreSQL 权威数据重建；索引缺失或损坏不能导致业务正文丢失。

Qdrant 使用独立 Collection 隔离不同数据类型：
1. `conversation_summaries`：对话摘要向量；
2. `decision_memories`：重要决策向量；
3. `knowledge_chunks`：知识库文档切片向量。

三个 Collection 共享 Embedding 模型配置，但分别管理数据结构、生命周期、Payload 过滤字段和检索策略。当前确定采用 Dense Vector、2560 维、Cosine 距离；Embedding 模型为本地 Ollama 的 `qwen3-embedding:4b`。更换 Embedding 模型时，即使向量维度相同，也必须评估向量空间兼容性，必要时重建索引。

### 7.8 向量索引同步与 Outbox Worker

PostgreSQL 与 Qdrant 不组成分布式事务。业务数据写入和索引事件必须通过 Transactional Outbox 协调：

1. Service 在同一个 PostgreSQL 事务中写入摘要、决策或知识切片正文及对应 Outbox 事件。
2. 独立 Worker 消费 Outbox 事件，读取 PostgreSQL 当前正文，调用 Embedding Provider 并更新 Qdrant。
3. 成功后更新事件状态；失败时按重试策略再次执行，必要时进入人工处理。
4. 使用稳定 Point ID、业务对象版本和索引对账/重建机制保证最终收敛。
5. API 与 Worker 使用同一项目代码和 Docker Image，但作为独立进程启动和管理资源。

具体事件领取、租约、重试、并发顺序及竞态约束见 ADR-008 和项目上下文文档。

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

以上为产品目标和建议验收场景，具体优先级及交付范围在实施专题中结合实际情况确认。当前已实现能力不在本文重复记录，统一以 [PROJECT_CONTEXT.md](../PROJECT_CONTEXT.md) 为准。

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

## 12. 架构决策记录（ADR）

本节记录已经确认、对产品和工程设计有持续影响的决策。具体实现细节和工程执行约束以 [PROJECT_CONTEXT.md](../PROJECT_CONTEXT.md) 为准。

### ADR-001：第一阶段采用单 Agent + 多领域 Service

- **决策：** 一个 AI 学习导师 Agent 作为统一入口，六个领域以 Service 提供业务能力。
- **原因：** 当前优先验证统一入口和业务闭环，避免过早引入多 Agent 协作复杂度。
- **边界：** 六个专业 Agent 仅为后续候选演进方向。

### ADR-002：LangGraph 是唯一 Agent 执行与状态编排框架

- **决策：** 使用 LangGraph 管理 Agent 工作流、状态流转和受控工具调用循环；LangChain 提供模型及应用组件。
- **原因：** 避免维护第二套平行 Agent Loop，保持执行与状态编排方式统一。

### ADR-003：采用 PostgreSQL + SQLAlchemy 2.0 Async ORM

- **决策：** PostgreSQL 作为关系型数据库，业务数据访问采用 SQLAlchemy 2.0 Async ORM，使用 psycopg 3 异步驱动。
- **事务边界：** FastAPI 数据库依赖统一管理请求级 AsyncSession 和事务；正常完成提交、异常回滚。Service / Repository 不自行管理事务。
- **边界：** LangGraph Checkpointer 使用独立 psycopg 异步连接池，不与业务 ORM 事务组成同一个原子事务。

### ADR-004：关联完整性由业务代码显式管理

- **决策：** 关联 ID 使用普通字段保存，不声明数据库外键约束，不使用 SQLAlchemy ForeignKey，也不依赖 ORM relationship 或自动级联。
- **执行方式：** 新增、修改、查询和删除关联数据时，由 Service / Repository 显式校验关联记录存在性、用户归属和业务规则；删除前由业务代码检查引用关系。
- **原因：** 关联完整性与用户权限、业务规则共同由应用层控制，不以数据库约束异常替代业务校验。
- **工程细则：** 见 [PROJECT_CONTEXT.md](../PROJECT_CONTEXT.md) 的“数据关联与完整性校验”章节。

### ADR-005：项目与书籍实验严格隔离

- **决策：** `book/` 承担书籍学习和独立实验；`learning_companion/` 是唯一有效的企业级落地工程；`server/` 已作废。
- **原因：** 避免将书籍实验或历史工程实现误认为当前产品实现。

### ADR-006：实现状态与产品目标分开维护

- **决策：** 本文只维护产品需求、目标架构和演进规划；当前实现、提交和验证状态统一维护在 `learning_companion/PROJECT_CONTEXT.md`。
- **原因：** 避免两份文档重复记录实现进度，导致状态不一致。

### ADR-008：采用 PostgreSQL Transactional Outbox 与独立 Worker

- **决策：** 向量索引同步采用 PostgreSQL Transactional Outbox；Worker 从一开始采用独立进程部署，与 API 共用项目代码和 Docker Image，但独立启动、扩缩容及管理资源生命周期。
- **事件原子性：** 业务数据与 Outbox 事件在同一个 PostgreSQL 事务中写入，确保业务提交与待同步事件一致。
- **并发领取：** Worker 使用 `SELECT ... FOR UPDATE SKIP LOCKED` 领取事件；领取事务快速提交，外部 Embedding / Qdrant 调用不持有数据库行锁。
- **租约与处理权：** 通过 `locked_until` 租约、续租和唯一 `lease_token` 管理处理权；事件状态更新必须校验令牌。租约不能单独为外部 Qdrant 写入提供原子 fencing。
- **重试与终态：** 临时错误采用带随机抖动的指数退避，最多尝试 8 次；失败事件进入 `failed`。事件状态包括 `pending`、`processing`、`completed`、`failed`、`superseded`。
- **同对象顺序：** 同一业务对象的事件按版本串行处理。失败事件默认阻塞该对象后续版本；允许人工重试，或在核验 PostgreSQL 当前版本后明确标记为 `superseded`，其他业务对象不受阻塞。
- **幂等与版本：** 使用稳定 Qdrant Point ID，并以 PostgreSQL 当前业务数据和版本为准，避免过期事件覆盖新版本。租约过期与外部请求迟到可能产生写入竞态，需通过版本核验及索引对账/重建最终收敛。
- **基础设施边界：** PostgreSQL 是业务事实和事件状态的权威来源，Qdrant 是可重建索引；不额外引入 Celery、Kafka 或 Redis 作为消息中间件。
- **适用范围：** 对话摘要、重要决策和知识切片的向量索引同步；各类数据使用独立 Qdrant Collection。
- **实现状态：** 架构决策已确认，尚未实现或验证。具体工程约束见 [PROJECT_CONTEXT.md](../PROJECT_CONTEXT.md) 的“Transactional Outbox 与 Worker”章节。

### ADR-009：上下文管理与原始对话历史分离

- **决策：** LangGraph Checkpointer 保留完整原始消息和 State；每轮模型调用前由 Context Builder 动态构建模型输入，不以摘要替换原始历史，也不将裁剪结果写回原始 State。
- **上下文组成：** 根据任务组合近期消息、历史摘要、重要决策记忆，以及必要的业务状态和知识检索结果。
- **摘要策略：** 使用增量摘要降低重复生成成本，并定期基于原始历史进行全量校准。新摘要成功持久化后再替换旧版本，失败时保留旧版本。
- **决策记忆：** 重要决策独立提取和持久化，包含适用范围、状态/版本及来源消息标识；不依赖普通摘要保证长期可用。
- **Token 预算：** 预留 System Prompt、工具定义、本轮用户消息和输出空间，再分配历史上下文预算；超限时按完整消息组裁剪较早内容，必须保护工具调用链完整性。
- **边界：** Context Builder 负责构建模型输入，不修改原始历史，也不取代业务数据库。业务状态以 PostgreSQL 等业务数据源为准。
- **实现状态：** 架构设计已确认，持久化模型、Context Builder 和相关管理组件尚未实现或验证。工程约束见 [PROJECT_CONTEXT.md](../PROJECT_CONTEXT.md) 的“上下文管理与持久化约束”章节。

### ADR-010：采用 Qdrant 作为统一向量检索基础设施

- **决策：** 上下文管理与知识库共用一个 Qdrant 实例，通过独立 Collection 隔离对话摘要、重要决策和知识切片。
- **部署：** 开发环境使用 Docker Compose 部署 Qdrant；生产环境独立部署，与应用服务分离。开发和生产环境均配置持久化存储；连接地址和 API Key 等通过环境变量管理。
- **Embedding：** 使用本地 Ollama 部署的 `qwen3-embedding:4b`；业务层依赖 `langchain_core.embeddings.Embeddings` 抽象，通过 Provider 工厂创建实现，避免业务代码依赖 Ollama 具体接口。
- **向量配置：** Dense Vector，2560 维，Cosine 距离。切换 Embedding 模型时需要评估向量空间兼容性，不能仅依据维度相同判断兼容。
- **Collection：** `conversation_summaries`、`decision_memories`、`knowledge_chunks` 三个独立 Collection，分别管理数据结构、生命周期和检索策略，共享当前 Embedding 模型配置。
- **数据职责：** PostgreSQL 保存摘要、决策和知识切片正文及业务元数据；Qdrant 保存向量及必要检索 Payload。向量检索返回业务 ID 后回查 PostgreSQL 获取正文。
- **权限边界：** Qdrant Payload 包含必要的用户和业务过滤字段，但 Payload 过滤不是唯一权限边界；检索结果必须回查并校验 PostgreSQL 中的用户归属和业务权限。
- **一致性：** PostgreSQL 是权威数据源，Qdrant 是可重建索引。通过 PostgreSQL Transactional Outbox 和独立 Worker 同步索引，不假设 PostgreSQL 与 Qdrant 存在分布式事务。
- **实现状态：** 技术与架构决策已确认，部署、Embedding Provider、Collection、数据表和索引同步尚未实现或验证。工程约束见 [PROJECT_CONTEXT.md](../PROJECT_CONTEXT.md)。

### ADR-007：新建 PostgreSQL 表统一使用 `lc_` 前缀

- **决策：** 本项目后续新建的 PostgreSQL 表统一使用 `lc_` 前缀，表名采用小写 snake_case。
- **适用范围：** 后续新增的业务表及项目自行定义的基础设施表；现有表不因该决策而要求重命名。
- **示例：** `lc_conversation_summaries`、`lc_decision_memories`、`lc_knowledge_chunks`、`lc_vector_index_outbox`。
- **工程细则：** 见 [PROJECT_CONTEXT.md](../PROJECT_CONTEXT.md) 的“数据库表命名规范”章节。
