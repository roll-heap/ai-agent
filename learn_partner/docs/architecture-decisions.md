# 架构决策记录（ADR）

> 本文集中保存已确认的架构决策及其历史。ADR 状态描述决策生命周期，不代表功能实现进度；实现、提交和验证状态统一见 [实施状态](implementation/IMPLEMENTATION_STATUS.md)。新增决策按下一个未占用编号追加，不回收历史编号。


---

## ADR-001：第一阶段采用单 Agent + 多领域 Service


- **状态：** 已确认。

## 背景

产品包含学习管理、知识管理、深度阅读、教学互动、实践指导和学习记忆六个业务领域。第一阶段需要先验证统一交互入口和核心业务闭环。

## 决策

采用一个 AI 学习导师 Agent 作为统一入口，六个领域通过 Service 提供业务能力；六个业务领域不等同于六个独立 Agent。

## 原因

当前优先验证统一入口和业务闭环，避免过早引入 Multi-Agent 协作、状态共享和跨 Agent 通信复杂度。

## 后果与边界

- Agent 负责意图理解、任务协调和工具调度，领域 Service 承担业务规则与数据操作。
- 六个专业 Agent 仅作为未来候选演进方向；是否拆分由真实业务复杂度和收益决定。
- 领域职责边界不因未来 Agent 形态变化而改变。


---

## ADR-002：LangGraph 是唯一 Agent 执行与状态编排框架


- **状态：** 已确认。

## 背景

Agent 执行需要统一管理工作流、状态流转、持久化和受控工具调用，避免项目中出现多套并行执行机制。

## 决策

使用 LangGraph 管理 Agent 工作流、状态流转和受控工具调用循环；LangChain 提供模型及应用组件。

## 原因

避免维护第二套平行 Agent Loop，保持执行与状态编排方式统一。

## 后果与边界

- Agent 图、State、节点、边和 Checkpointer 统一基于 LangGraph。
- LangChain 组件作为模型、Prompt、Tool 等能力的集成层，不承担另一套 Agent 执行循环。
- 具体 Graph 结构和状态字段由系统架构及相关专题设计维护。


---

## ADR-003：采用 PostgreSQL + SQLAlchemy 2.x Async ORM


- **状态：** 已确认。

## 背景

工程需要支持异步 API、事务化业务数据访问，以及与 LangGraph Checkpointer 协同的持久化能力。

## 决策

PostgreSQL 作为关系型数据库，业务数据访问采用 SQLAlchemy 2.x Async ORM，使用 psycopg 3 异步驱动；具体依赖版本由项目 `pyproject.toml` 锁定。

## 原因

采用成熟的关系型数据库和异步 ORM，统一业务数据访问与事务管理方式。

## 后果与边界

- FastAPI 数据库依赖统一管理请求级 AsyncSession 和事务；正常完成提交，异常回滚。
- Service / Repository 不自行提交或回滚事务。
- LangGraph Checkpointer 使用独立 psycopg 异步连接池，不与业务 ORM 事务组成同一个原子事务。


---

## ADR-004：关联完整性由业务代码显式管理


- **状态：** 已确认。

## 背景

项目需要在用户归属和业务规则校验过程中显式控制关联数据操作，不依赖数据库外键异常或 ORM 自动级联隐式改变业务行为。

## 决策

关联 ID 使用普通字段保存，不声明数据库外键约束，不使用 SQLAlchemy ForeignKey，也不依赖 ORM relationship 或自动级联。

## 原因

关联完整性与用户权限、业务规则共同由应用层控制，避免以数据库约束异常替代业务校验。

## 后果与边界

- 新增、修改、查询和删除关联数据时，由 Service / Repository 显式校验关联记录存在性、用户归属和业务规则。
- 删除前由业务代码检查引用关系。
- 工程细则见 [PROJECT_CONTEXT.md](../PROJECT_CONTEXT.md) 的“数据关联与完整性”章节。


---

## ADR-005：项目与书籍实验严格隔离


- **状态：** 已确认。

## 背景

仓库同时包含书籍实验、企业级落地工程和历史工程，需要明确各自用途，避免把实验代码或废弃实现误认为当前产品能力。

## 决策

- `book/` 承担书籍学习和独立实验。
- `learn_partner/` 是唯一有效的企业级落地工程。
- 根目录 `server/` 已作废，不再开发或维护。

## 原因

避免工程目录、依赖、配置、运行入口和实现状态混淆。

## 后果与边界

书籍实验可以作为知识来源，但其实现不代表 `learn_partner/` 已实现相同能力；企业级功能统一在 `learn_partner/` 中开发和维护。


---

## ADR-006：实现状态与产品目标分开维护


- **状态：** 已确认。

## 背景

产品目标、目标架构和当前代码状态具有不同生命周期；如果在多个入口和设计文档中重复维护进度，容易产生冲突和过期描述。

## 决策

产品需求文档维护产品定位与业务需求；总体架构和专题设计文档维护目标架构及技术方案；当前实现、提交和验证状态统一维护在 `learn_partner/docs/implementation/IMPLEMENTATION_STATUS.md`。 `learn_partner/PROJECT_CONTEXT.md` 仅维护工程边界、核心工程约束、技术基线和文档导航，并引用实施状态文档。

## 原因

明确单一事实来源，避免将规划、代码提交和运行验证混为一谈。

## 后果与边界

- 设计文档不得根据目标方案推断功能已实现。
- 实现状态必须分别说明实现、提交和验证证据。
- 其他文档只引用实施状态，不复制动态进度清单。


## 决策索引

当前收录 ADR-001～ADR-008、ADR-010～ADR-015。ADR-009 为历史编号空缺，不代表漏载决策。ADR-012 已被 ADR-013 替代，其余已确认决策按各 ADR 状态执行。

---

## ADR-007：新建 PostgreSQL 表统一使用 lc_ 前缀


- **状态：** 已确认。

## 背景

项目需要统一自建 PostgreSQL 表的命名空间，便于区分项目业务表与外部组件或既有数据库对象。

## 决策

本项目后续新建的 PostgreSQL 表统一使用 `lc_` 前缀，表名采用小写 snake_case。

## 原因

通过统一前缀降低命名冲突风险，并保持项目数据库对象的可识别性。

## 后果与边界

- 适用于后续新增的业务表及项目自行定义的基础设施表。
- 现有表不因该决策而要求重命名。
- 可执行 DDL 和数据库注释规范见 [PROJECT_CONTEXT.md](../PROJECT_CONTEXT.md) 的数据库命名与注释章节。


---

## ADR-008：采用 PostgreSQL Transactional Outbox 与独立 Worker


- **状态：** 已确认。

## 背景

业务数据保存在 PostgreSQL，向量索引保存在 Qdrant。两者不支持同一原子事务，直接在业务请求中同步外部索引会引入跨存储失败窗口。

## 决策

需要同步到 Qdrant 的业务数据采用 PostgreSQL Transactional Outbox；Worker 从一开始采用独立进程部署，与 API 共用项目代码和 Docker Image，但独立启动、扩缩容及管理资源生命周期。

## 原因与后果

- **原因：** 将业务数据提交与待处理索引事件放入同一 PostgreSQL 事务，避免业务数据成功而事件丢失。
- **后果：** 独立 Worker 异步执行索引操作，并通过幂等、重试、版本顺序和对账机制实现最终一致性。
- **约束：** PostgreSQL 始终是权威数据源，Qdrant 仅作为可重建索引；不引入 Celery、Kafka 或 Redis 作为消息中间件。

## 实施边界

Outbox 表结构、事件字段、租约、重试、顺序处理和删除流程详见[向量索引与同步架构](technical-design.md#向量索引与同步架构)。本 ADR 不维护当前实现进度；实现、提交和验证状态见[实施状态](implementation/IMPLEMENTATION_STATUS.md)。

## 关联文档

- [向量索引与同步架构](technical-design.md#向量索引与同步架构)
- [上下文管理架构](technical-design.md#上下文管理架构)
- [ADR-010：Qdrant](architecture-decisions.md#adr-010采用-qdrant-作为统一向量检索基础设施)


---

## ADR-010：采用 Qdrant 作为统一向量检索基础设施


- **状态：** 已确认。

## 背景

上下文管理与知识库需要语义向量检索，同时必须保留 PostgreSQL 权威数据源和索引可重建能力。

## 决策

采用一个 Qdrant 实例作为统一向量检索基础设施。当前规划两个 Collection：`lc_user_memories` 和 `lc_knowledge_chunks`。项目自建 Collection 统一使用 `lc_` 前缀。

## 原因与后果

- **原因：** 统一向量检索基础设施，避免用户记忆和知识检索各自引入不同向量数据库。
- **后果：** 用户长期记忆与知识 Chunk 共用 Qdrant 基础设施，但使用独立 Collection；业务正文和元数据留在 PostgreSQL，检索命中后必须回查并执行用户归属、权限、版本和有效状态校验。
- **约束：** Qdrant Payload 过滤不能替代服务端权限校验；更换 Embedding 模型时必须评估向量空间兼容性。

## 实施边界

Embedding Provider、向量维度与距离度量、Collection 映射、Payload 和 Point ID 规则由[向量索引与同步架构](technical-design.md#向量索引与同步架构)维护。本 ADR 不维护当前实现进度；实现和验证状态见[实施状态](implementation/IMPLEMENTATION_STATUS.md)。

## 关联文档

- [上下文管理架构](technical-design.md#上下文管理架构)
- [向量索引与同步架构](technical-design.md#向量索引与同步架构)
- [ADR-008：Transactional Outbox 与独立 Worker](architecture-decisions.md#adr-008采用-postgresql-transactional-outbox-与独立-worker)


---

## ADR-011：上下文管理总体架构


- **状态：** 已确认。

## 背景

原始会话历史、业务事实、长期记忆和知识资料具有不同的数据权威、生命周期与检索方式，不能混为单一消息历史或统一向量索引。

## 决策

上下文管理按会话工作记忆、会话摘要、用户长期记忆、知识上下文、业务上下文和当前任务上下文六类组织，由 Context Builder 在每次 LLM 调用前按当前任务构建模型输入。

Checkpointer 保存原始会话 State，PostgreSQL 保存权威业务数据，Qdrant 只承担需要语义召回的数据索引。

## 原因与后果

- **原因：** 将不同生命周期和权威来源的数据分开管理，避免摘要、记忆或向量召回替代业务事实。
- **后果：** 模型输入按需构建并受 Token 预算约束；业务事实通过领域 Service 查询；检索结果注入模型前完成用户归属、权限、状态、版本和来源校验。
- **约束：** 当前按单 Agent 实施，不引入 Multi-Agent 协作框架。

## 实施边界

上下文分类、摘要模型、运行时构建流程、检索协调和 Token 裁剪规则由[上下文管理架构](technical-design.md#上下文管理架构)维护；记忆与知识向量模型、索引同步规则由[向量索引与同步架构](technical-design.md#向量索引与同步架构)维护。本 ADR 不维护当前实现进度；实现、提交和验证状态见[实施状态](implementation/IMPLEMENTATION_STATUS.md)。

## 关联文档

- [项目上下文](../PROJECT_CONTEXT.md)
- [系统总体架构](architecture/system-architecture.md)
- [上下文管理架构](technical-design.md#上下文管理架构)
- [向量索引与同步架构](technical-design.md#向量索引与同步架构)
- [ADR-008：Transactional Outbox 与独立 Worker](architecture-decisions.md#adr-008采用-postgresql-transactional-outbox-与独立-worker)
- [ADR-010：Qdrant](architecture-decisions.md#adr-010采用-qdrant-作为统一向量检索基础设施)



---

## ADR-012：采用 Docling 与 LlamaIndex Core 实现知识文档解析和语义切分

- **状态：** 已被 ADR-013 替代。

> 历史决策：本 ADR 原先确定仅使用 LlamaIndex Core 语义切分，不使用 Docling HybridChunker，并采用单层 Chunk 与 Dense Retrieval。该方案已由 [ADR-013](#adr-013采用结构感知文档处理与混合检索架构) 替代；保留本 ADR 仅用于记录决策演进。

## 背景

知识库需要处理 PDF、DOCX、TXT 和 Markdown 文档，在保留标题、段落、表格等结构及原文定位的同时，生成适合语义检索的 Chunk。单纯按字符或固定长度切分难以兼顾文档结构与语义完整性；同时，项目已确定 LangChain Core 的 Embeddings 抽象和 Qdrant 向量基础设施，不希望再引入一套完整 RAG 框架。

## 决策

1. 使用 Docling 负责文档解析、结构识别和来源位置信息提取；第一阶段支持 PDF、DOCX、TXT、Markdown，暂不启用 OCR。
2. 使用 `llama-index-core` 提供的 `SemanticSplitterNodeParser` 作为主要语义切分组件，根据句子 Embedding 相似度识别语义边界。
3. 为 `SemanticSplitterNodeParser` 提供适配中文标点的自定义句子分割函数；对超出长度约束的语义块，使用 LlamaIndex Core 的 `SentenceSplitter` 兜底拆分。最终 Chunk 仍须按实际 Embedding 模型 Tokenizer 校验。
4. 通过自定义适配器将项目既定的 `langchain_core.embeddings.Embeddings` 接入 LlamaIndex 的 `BaseEmbedding` 抽象，不新增独立 Embedding Provider。
5. 不使用 `SemanticDoubleMergingSplitterNodeParser`，不引入 spaCy 及其语言模型依赖。
6. 只使用 LlamaIndex Core 的节点解析/切分能力，不引入其 VectorStore、Index、Query Engine 或 Retriever 体系。
7. 后续 Qdrant 索引和检索直接使用 Qdrant Python Client；PostgreSQL 继续作为文档与 Chunk 的权威数据源。
8. 当前沿用既有单层 `KnowledgeChunk` 数据模型，不因本决策新增 Parent-Child 关系字段；如未来检索评估证明有必要，再单独决策。

## 原因

- Docling 提供文档结构解析能力，避免业务代码分别维护多种格式的结构提取逻辑。
- LlamaIndex Core 的 `SemanticSplitterNodeParser` 提供现成的语义节点切分能力，避免自行实现 Embedding 相似度和语义边界算法；其 `BaseEmbedding` 接口可通过适配器复用项目现有 LangChain Embeddings。
- 通过 Embedding 适配器和 Qdrant Client 保持模型抽象、向量存储与 Agent/RAG 框架解耦。
- 不引入完整 LlamaIndex，避免与现有 LangChain、LangGraph 和 Qdrant 体系产生职责重叠。

## 后果与约束

- 项目需要维护 Docling 输出到内部 ParsedDocument / ParsedBlock 模型的适配，以及内部模型到 LlamaIndex Node 的适配。
- 中文句子切分、LangChain Embeddings 到 LlamaIndex `BaseEmbedding` 的适配、来源定位映射、Token 长度校验和异常处理由项目适配层负责。
- 本方案不依赖 spaCy 及其语言模型。
- Docling 的 HybridChunker 不与 LlamaIndex 语义切分器叠加使用，避免重复切分。
- Docling、LlamaIndex Core 及其依赖版本须在实施时核实兼容性并锁定；本 ADR 不指定未经验证的版本号。
- 本 ADR 描述目标设计，不代表组件依赖、解析器、切分器或 Qdrant 链路已经实现。

## 关联文档

- [知识上下文](technical-design.md#知识上下文)
- [文档解析与 Chunk 切分设计](technical-design.md#文档解析与-chunk-切分设计)
- [知识资产与文档数据模型](technical-design.md#知识资产与文档数据模型)
- [向量索引与同步架构](technical-design.md#向量索引与同步架构)
- [实施状态](implementation/IMPLEMENTATION_STATUS.md)


---

## ADR-013：采用结构感知文档处理与知识入库架构

- **状态：** 已确认（当前实施范围为文档入库；检索能力暂缓实施）。

## 背景

知识库需要稳定处理多种格式的复杂文档，并兼顾结构完整性、语义边界和原文定位。解析与切分必须保留 Docling 原生结构对象，避免中间格式转换破坏后续结构切分能力。当前优先打通文件上传、异步解析、Chunk 持久化和版本状态管理；向量索引与知识检索后续单独讨论。

## 决策

1. 使用 Docling 官方 SDK DocumentConverter 作为文档解析入口，取得原生 DoclingDocument。项目维护轻量 Docling SDK Adapter，负责 SDK 初始化与配置、解析调用、异常转换和资源生命周期，不自行实现解析逻辑。
2. 使用 Docling HybridChunker 直接消费原生 DoclingDocument，进行结构感知初始切分。原生对象必须保留到 HybridChunker 执行完成，不得在此之前转换成可能丢失结构信息的内部模型。
3. 不引入 DoclingReader 或 llama-index-readers-docling，不通过 Reader 将解析结果先导出为 Markdown / JSON 再包装成 LlamaIndex Document。
4. 自有 Document Processing Pipeline 负责解析与切分编排、元素分流、特殊元素策略、标题路径、来源定位和异常处理；自有 KnowledgeChunk Mapper 在第三方处理完成后，将结果映射为内部领域模型。
5. LlamaIndex Core 仅提供必要的 SemanticSplitterNodeParser 和 SentenceSplitter 等切分能力，不引入其 Reader、VectorStore、Index、Query Engine 或 Retriever 体系。
6. SemanticSplitterNodeParser 只对 HybridChunker 生成的适合处理的普通文本 Chunk 做局部语义细分。每个结构化 Chunk 独立处理，不跨 Chunk 或突破标题、章节和文档边界；是否启用及参数必须通过代表性语料离线评测确认。
7. 语义切分所需 Embedding 复用项目统一的 LangChain Embeddings Provider，通过适配器满足 LlamaIndex BaseEmbedding 接口；该能力只服务于经评测启用的切分步骤，不代表本轮建设向量检索服务。
8. Chunk 数据模型支持可选 Parent-Child 关系；本轮只保存关系字段，不实现 Parent-Child 检索或上下文扩展。
9. PostgreSQL 保存知识资产、文档、文档版本、Chunk 正文及结构元数据，是知识入库数据的权威来源。
10. 原始上传文件使用阿里云 OSS 原生 SDK 存储。保留项目 FileStorage Protocol，不引入 S3 兼容层、MinIO 或 Boto3。
11. 文档版本创建与 knowledge.document.process Outbox 事件在同一 PostgreSQL 事务提交；使用独立 Document Processing Worker 消费。继续使用 PostgreSQL Transactional Outbox，不引入 Celery、Kafka 或 Redis。
12. DocumentVersion 使用单一 processing_status：pending → parsing → chunking → ready，失败进入 failed。ready 只表示解析、切分及 Chunk 持久化完成，不表示已建立向量索引。
13. 文档版本只有在状态为 ready 后才允许成为 Document 当前版本；较早版本的迟到任务不得覆盖较新版本指针。
14. 当前实施范围不包括 Embedding 索引、Qdrant、Sparse/BM25、RRF、Reranker 和知识检索。未来检索架构另行评估和决策。

## 原因

- Docling 官方 SDK 直接提供原生 DoclingDocument，HybridChunker 可基于该结构对象工作；直接调用 SDK 能避免 Reader 中间导出 Markdown / JSON 带来的信息转换和额外反序列化。
- 自有轻量 Adapter 将第三方 SDK 生命周期与业务编排隔离，但不重复实现文档解析；Pipeline 和 Mapper 保持内部领域模型不依赖第三方对象。
- HybridChunker 负责结构感知初始切分；SemanticSplitter 仅作为可评测的局部细分步骤，避免未经验证地增加 Chunk 数量和 Embedding 成本。
- PostgreSQL 保存权威业务内容，OSS 保存原始文件；两者职责明确，不将对象存储设计扩展成多云兼容层。
- Transactional Outbox 将文档版本与异步处理事件原子提交；独立 Worker 使长时间解析任务不占用 API 请求生命周期。
- 先完成文档入库，可以独立验证文档结构保留、来源定位、Chunk 质量和版本管理，不将检索链路作为入库交付的前置条件。

## 后果与约束

- 处理链路遵循 DocumentConverter → 原生 DoclingDocument → HybridChunker → Pipeline →（经评测启用的）局部语义细分 → KnowledgeChunk Mapper。
- 不得在 HybridChunker 执行前丢弃或替换原生 DoclingDocument。
- 必须维护标题路径、来源定位和必要结构元数据；源文件未提供的信息不得伪造。
- lc_knowledge_document_versions 不保存 parsed_structure 或 source_uri；lc_knowledge_chunks 保存正文、标题路径、来源定位和扩展元数据。
- 文档版本状态不包含 indexing；Chunk 持久化完成后即进入 ready。
- 文件上传和 PostgreSQL 事务不构成分布式事务；上传后数据库事务失败必须执行 OSS 删除补偿，补偿失败要留下可追踪记录。
- 本 ADR 描述目标设计，不代表依赖、解析链路、对象存储、Worker 或 Chunk 持久化已经实现或验证。

## 关联文档

- [知识资产与文档数据模型](technical-design.md#知识资产与文档数据模型)
- [文档解析与 Chunk 切分设计](technical-design.md#文档解析与-chunk-切分设计)
- [Transactional Outbox 与文档处理 Worker](technical-design.md#transactional-outbox-与文档处理-worker)
- [ADR-008：Transactional Outbox 与独立 Worker](architecture-decisions.md#adr-008采用-postgresql-transactional-outbox-与独立-worker)
- [实施状态](implementation/IMPLEMENTATION_STATUS.md)


---

## ADR-014：知识文档处理 Worker 采用独立版本并发与事务 fencing

- **状态：** 已确认。

## 背景

知识文档的每个 DocumentVersion 都是完整文件快照，解析、切分和 Chunk 持久化不依赖前一版本。严格 FIFO 会使较早版本的失败或长时间处理阻塞后续版本，也无法充分利用 Worker 并发能力。同时，Worker 处理包含耗时 OSS 下载、文档解析和切分，必须避免在这些外部处理期间持有数据库行锁，并确保租约过期后的旧 Worker 无法写入业务结果。

## 决策

1. 同一 Document 的不同 DocumentVersion 独立处理，允许不同 Worker 并发消费，不采用严格 FIFO；旧版本失败不阻塞新版本。
2. Document 当前版本表示最新已成功完成的版本。只有 `ready` 版本可以成为当前版本；当前版本指针只能通过版本号更大的条件更新推进，迟到的较小版本不得覆盖较大版本。
3. Worker 使用 `SELECT ... FOR UPDATE SKIP LOCKED` 在短事务中领取 OutboxEvent，领取事务提交后再执行 OSS 下载、Docling 解析和 Chunk 切分。
4. 初始租约 60 秒，每 20 秒续租；领取、续租、完成和失败均使用 `lease_token` 校验所有权。每次领取计入一次 `attempt_count`。
5. Worker 对 DocumentVersion 或 Chunk 的任何状态写入，必须先在同一事务中锁定并校验对应 OutboxEvent 的状态、`lease_token` 和租约有效性。租约丢失的 Worker 不得继续写入业务数据。
6. 最终持久化事务按 `OutboxEvent → Document → DocumentVersion → Chunk` 的顺序加锁；锁定 OutboxEvent 后使用 PostgreSQL `clock_timestamp()` 检查租约，持有事件行锁直到事务提交或回滚。
7. Chunk 批量插入、DocumentVersion 置为 `ready`、Document 当前版本指针推进和 OutboxEvent 置为 `completed` 必须在同一 PostgreSQL 事务中提交；任一步失败则整体回滚。
8. Worker 崩溃后重新领取事件，允许 DocumentVersion 从 `parsing` 或 `chunking` 重新开始完整处理；不得假设中间状态对应的 Chunk 已经持久化。
9. 失败分类为 Permanent、Transient、Lost Lease、Unexpected：永久输入/业务错误直接失败；临时错误采用带随机抖动的指数退避，基础间隔 5 秒、最大间隔 15 分钟、每轮最多 8 次成功领取；租约丢失的 Worker 立即放弃且不修改业务状态；未分类异常默认按临时错误处理。
10. 临时错误时，在同一事务中校验 Outbox 租约，并将 DocumentVersion 的 `parsing/chunking` 恢复为 `pending`、OutboxEvent 的 `processing` 恢复为 `pending`，设置下一次可领取时间、记录错误并清空租约字段。永久错误或重试耗尽时，在同一事务中将两者一并置为 `failed`。状态提交结果不确定时使用新 Session 查询权威状态，不得推断。
11. 人工重新投递仅允许 OutboxEvent 与 DocumentVersion 均为 `failed`；复用原 OutboxEvent，保留事件 ID、幂等键、Payload 和 `pipeline_version`，在同一事务中将两者恢复为 `pending` 并重置本轮 `attempt_count`。不创建新事件，不隐式切换 Pipeline 版本。
12. 当前不增加人工重投审计记录；失败版本若意外残留 Chunk，先作为数据一致性异常排查，不得盲目删除或覆盖。
13. 不因出现较新版本而自动将较旧事件标记为 `superseded`；`lease_token` 只 fencing PostgreSQL 内的状态更新，不构成对 OSS 等外部系统的原子 fencing。

## 原因

- 每个版本是独立快照，不存在必须按版本顺序执行的业务依赖；取消 FIFO 可避免失败版本阻塞后续版本。
- 当前版本指针单调递增即可保证版本正确性，无需通过串行执行实现顺序保证。
- 先锁定 OutboxEvent 并校验租约，再持有该行锁完成最终事务，可以阻止其他 Worker 在最终写入期间重新领取同一事件。
- 最终业务写入与事件完成原子提交，避免 Chunk 已写入但事件仍可被重复执行，或版本已 ready 但事件未完成的常规部分提交状态。
- 允许从中间处理状态重新开始，可恢复 Worker 在任意处理阶段崩溃的情况。

## 后果与约束

- Worker 领取和外部处理期间不持有长事务或业务行锁；只有最终持久化事务持有必要行锁。
- 最终事务锁顺序必须保持一致，避免 Worker 之间因锁顺序不一致形成死锁。
- 取得 OutboxEvent 行锁后，若租约在取得锁时已过期，必须放弃并回滚；取得锁并通过租约校验后，持有该行锁直到事务结束，其他使用 `SKIP LOCKED` 的领取者无法同时取得该事件。
- 当前版本指针的条件更新必须同时验证目标版本归属、`ready` 状态和版本号单调递增；`current_version` 与 `current_version_id` 在同一 SQL 更新中修改。
- 租约 fencing 仅保护 PostgreSQL 状态；OSS 上传、下载和删除等外部操作仍须使用幂等及补偿策略。
- 本 ADR 描述已确认的目标设计，不代表 Worker、知识库处理链路或相关测试已经实现和验证。

## 关联文档

- [Transactional Outbox 与文档处理 Worker](technical-design.md#transactional-outbox-与文档处理-worker)
- [知识库文档入库实施计划](implementation/KNOWLEDGE_BASE_IMPLEMENTATION_PLAN.md)
- [ADR-008：采用 PostgreSQL Transactional Outbox 与独立 Worker](#adr-008采用-postgresql-transactional-outbox-与独立-worker)
- [实施状态](implementation/IMPLEMENTATION_STATUS.md)

---

## ADR-015：知识文档处理统一异常分类与依赖映射

- **状态：** 已确认。

## 背景

知识文档入库依赖阿里云 OSS、Docling 和 PostgreSQL。不同组件的异常体系、错误码和失败语义不同；如果由 Worker 直接识别第三方异常，或由各 Adapter 自行决定重试与事件状态，会造成分类规则分散、异常语义不一致及故障恢复行为不可预测。数据库提交结果不确定和 Worker 租约丢失也不能被误判为普通处理失败。

## 决策

1. Worker 统一采用 Permanent、Transient、Lost Lease、Unexpected 四类处理结果。Permanent 表示相同输入重试不会成功；Transient 表示临时依赖故障；Lost Lease 表示当前 Worker 已失去事件所有权；Unexpected 表示尚未识别的程序异常，默认有限重试，最多 8 次成功领取。
2. 定义项目内部处理异常契约：ProcessingError 基类携带稳定 error_code、可读错误信息、处理阶段和 provider 等上下文；已知错误映射为 PermanentProcessingError 或 TransientProcessingError。错误码由项目维护，不依赖供应商原始消息。
3. LeaseLostError 是 Worker / Repository 的控制流结果，不继承普通处理异常；发生后立即放弃，不修改 DocumentVersion、Chunk 或 OutboxEvent。
4. CommitOutcomeUnknownError 独立表达数据库提交结果不确定。必须通过新 Session 查询权威状态；数据库仍不可用时不推断，也不盲目重放原事务。
5. Infrastructure Adapter 只映射已知第三方异常为项目内部异常，并通过异常链保留原始原因；不决定重试或 Outbox 状态。Pipeline 传播异常；Worker 统一分类并执行重试、失败或放弃。
6. 未知第三方异常保留原始异常链，由 Worker 归为 Unexpected，默认有限重试。取消信号不归为普通失败，不得因此将版本标记为 failed。
7. OSS 映射：网络连接失败、超时、响应读取中断、HTTP 429 和 5xx 为 Transient；对象不存在（NoSuchKey / 404）、AccessDenied、签名错误及确定性 Bucket / Region / Endpoint 配置错误为 Permanent；无法识别的错误为 Unexpected。上传请求超时属于结果不确定，按 storage_key 进入查询 / 补偿流程，不得假定对象不存在。
8. 文件校验映射：空文件、超大小、格式不支持、声明格式与实际内容不符、文件损坏、当前不支持的密码保护、下载后大小或 SHA-256 不匹配为 Permanent；下载流中断为 Transient。
9. Docling 映射：不支持格式、损坏文件和当前不支持的密码保护为 Permanent；可恢复页面超时或临时资源故障为 Transient；未知原因归为 Unexpected。PARTIAL_SUCCESS 一律不得作为成功结果，不得持久化部分 Chunk 或将版本标记为 ready；必须根据具体页面错误分类，临时故障重试整个文档，不可恢复错误直接失败，原因不明则有限重试。
10. PostgreSQL 映射：临时连接故障、暂时不可用、连接池暂时耗尽、Deadlock 和 Serialization Failure 为 Transient；死锁和序列化失败必须回滚并重试整个事务。意外主键 / 唯一约束冲突、CHECK 约束冲突及 ORM / DDL 不一致为 Unexpected。预期幂等唯一键并发冲突由对应业务流程识别并读取权威结果。提交期间连接中断且无法确认提交结果时归为 Commit Outcome Unknown，不进入普通重试。
11. 语句超时只有在确认事务已回滚后才可按 Transient 重试；若提交结果无法确认，按 Commit Outcome Unknown 处理。
12. 错误码与供应商原始错误文本分离；日志保留 request_id、event_id、document_version_id、pipeline_version、处理阶段、provider、错误码、堆栈及可用的供应商请求标识，不记录文件正文、Chunk 正文、凭据或签名 URL。可选 retry_after 不得突破既定退避上限和重试次数。
13. Worker 关闭时的取消信号不归为 Unexpected 或 Permanent；优先在仍持有有效租约时受控释放，无法确认释放时依赖租约过期恢复。

## 原因与后果

- 统一异常契约使 Worker 不依赖 OSS、Docling 和数据库驱动的第三方异常体系。
- Adapter 只做技术异常映射，领域处理和重试策略集中在 Worker，避免异常处理职责分散。
- Lost Lease 与 Commit Outcome Unknown 是控制流 / 事务结果状态，不是普通文档处理错误，必须独立处理。
- 对 Docling PARTIAL_SUCCESS 禁止部分入库，保证 ready 只表示完整解析、切分和 Chunk 持久化成功。
- 具体 SDK 异常类及错误码必须在实施时按项目锁定版本核实；本 ADR 确认的是业务分类边界，不将未经核实的第三方异常类名写成事实。
- 本 ADR 描述目标设计，不代表异常体系、Adapter 映射或 Worker 处理代码已经实现或验证。

## 关联文档

- [知识资产与文档数据模型](technical-design.md#知识资产与文档数据模型)
- [Transactional Outbox 与文档处理 Worker](technical-design.md#transactional-outbox-与文档处理-worker)
- [知识库文档入库实施计划](implementation/KNOWLEDGE_BASE_IMPLEMENTATION_PLAN.md)
- [ADR-014：知识文档处理 Worker 采用独立版本并发与事务 fencing](#adr-014知识文档处理-worker-采用独立版本并发与事务-fencing)
- [实施状态](implementation/IMPLEMENTATION_STATUS.md)
