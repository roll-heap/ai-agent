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

当前收录 ADR-001～ADR-008、ADR-010～ADR-013。ADR-009 为历史编号空缺，不代表漏载决策。ADR-012 已被 ADR-013 替代，其余已确认决策按各 ADR 状态执行。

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

## ADR-013：采用结构感知文档处理与混合检索架构

- **状态：** 已确认。

## 背景

知识库需要稳定处理多种格式的复杂文档，并兼顾结构完整性、语义边界、原文定位、检索精度和上下文完整性。单一语义切分器无法统一处理标题、列表、表格、图片和代码块；仅依赖 Dense Retrieval 也难以可靠匹配专有名词、标识符和精确术语。知识处理流程还需要支持可重复构建、文档版本隔离和索引失败恢复。文档解析与切分必须保留 Docling 原生结构对象，避免中间格式转换破坏后续结构切分能力。

## 决策

1. 使用 Docling 官方 SDK 的 `DocumentConverter` 作为文档解析入口，取得原生 `DoclingDocument`。项目维护轻量 Docling SDK Adapter，负责 SDK 初始化与配置、解析调用、异常转换和资源生命周期，不自行实现解析逻辑。
2. 使用 Docling HybridChunker 直接消费原生 `DoclingDocument`，进行结构感知的初始切分。原生对象必须保留到 HybridChunker 执行完成，不得在此之前转换成可能丢失结构信息的内部 ParsedDocument / ParsedBlock。
3. 不引入 `DoclingReader` 或 `llama-index-readers-docling`。不通过 Reader 将解析结果先导出为 Markdown / JSON 再包装成 LlamaIndex Document；该转换路径不能直接向 HybridChunker 提供原生 DoclingDocument，并引入额外转换或反序列化环节。
4. 自有 Document Processing Pipeline 负责解析与切分编排、元素分流、特殊元素策略、标题路径、来源定位、版本控制和异常处理；自有 KnowledgeChunk Mapper 在第三方处理完成后，将结果映射为内部领域模型。
5. LlamaIndex Core 仅提供必要的 `SemanticSplitterNodeParser` 和 `SentenceSplitter` 等切分能力，不引入其 Reader、VectorStore、Index、Query Engine 或 Retriever 体系。
6. SemanticSplitterNodeParser 用于对 HybridChunker 生成的适合处理的普通文本 Chunk 做局部语义细分。每个结构化 Chunk 独立处理，禁止跨 Chunk 合并或突破标题、章节和文档边界；标题、列表、表格、图片和代码块使用专门策略，不送入普通文本语义切分器。语义切分的启用和参数必须通过代表性语料离线评测确认收益，不能假定与 HybridChunker 叠加必然改善结果；若无稳定收益或造成过度切分，应允许关闭或调整该阶段。
7. 语义切分所需 Embedding 复用项目统一的 LangChain Embeddings Provider，通过适配器满足 LlamaIndex `BaseEmbedding` 接口；不建立第二套 Embedding Provider。
8. Chunk 数据模型支持可选 Parent-Child 关系；Child 用于检索，Parent 用于按需补充上下文。是否对具体文档建立父子结构由切分策略和评测决定。
9. 知识检索采用 Dense + Sparse/BM25 混合召回、RRF 结果融合和 Cross-Encoder Reranker 精排；具体模型、参数及是否启用各阶段以离线评测和性能结果确定。
10. PostgreSQL 保存文档、版本、Chunk 正文、关系和来源定位；Qdrant 保存可重建的 Dense/Sparse 检索索引及必要 Payload。检索命中后必须回查 PostgreSQL 校验权限、状态和版本。
11. 原始文件存储采用 S3 兼容对象存储接口；开发环境可采用 MinIO，生产环境使用兼容的对象存储服务，具体部署和供应商按环境确定。
12. 文档入库异步索引继续采用 PostgreSQL Transactional Outbox + 独立 Worker；不引入 Celery、Kafka 或 Redis 作为消息中间件。
13. 不引入完整 LlamaIndex 应用框架；Agentic RAG、RAPTOR、GraphRAG 不作为当前基础链路的前置依赖。

## 原因

- Docling 官方 SDK 直接提供原生 DoclingDocument，HybridChunker 可基于该结构对象工作；直接调用 SDK 能避免 Reader 中间导出 Markdown / JSON 带来的信息转换和额外反序列化，同时让 Pipeline 明确控制处理顺序。
- 自有轻量 Adapter 将第三方 SDK 生命周期与业务编排隔离，但不重复实现文档解析；Pipeline 和 Mapper 保持内部领域模型不依赖第三方对象。
- HybridChunker 已结合结构和 Token 约束完成初始切分；SemanticSplitterNodeParser 只在单个适合处理的普通文本 Chunk 内局部细分。两阶段组合的实际收益必须由离线评测验证，以防过度切分、Chunk 数量膨胀及额外 Embedding 成本。
- LlamaIndex Core 只承担必要切分能力，Embedding 复用 LangChain 抽象，避免引入完整 RAG 框架及重复的模型、索引和检索体系。
- Dense 与 Sparse/BM25 互补，RRF 融合不同召回通道，Reranker 提升候选排序质量；最终收益由项目评测集验证。
- Parent-Child 允许精确检索与完整上下文之间解耦，且通过可选关系控制复杂度。
- PostgreSQL 权威数据、Qdrant 可重建索引及 Outbox Worker 保持数据一致性和故障恢复边界。

## 后果与约束

- 处理链路必须遵循“DocumentConverter 解析并保留原生 DoclingDocument → HybridChunker 初始切分 → Pipeline 元素分流与专用策略 → 普通文本局部语义细分（经评测启用）→ KnowledgeChunk Mapper 映射内部模型”的顺序。
- 自有 Docling SDK Adapter 只封装 SDK 调用边界，不实现解析器；不得在 HybridChunker 执行前丢弃或替换原生 DoclingDocument。
- 需要维护 HybridChunker 输出、Docling 结构信息及必要 LlamaIndex Node 到内部 KnowledgeChunk 的映射，并保证标题路径、来源定位和来源 Chunk 关联可追溯。
- 普通文本语义切分只能在单个 HybridChunker Chunk 内进行；必须通过代表性离线评测比较仅使用 HybridChunker 与叠加 SemanticSplitter 的检索质量、Chunk 数量、平均长度、上下文完整性、处理耗时和 Embedding 成本。评测未证明收益时，不应强制启用语义细分。
- `lc_knowledge_chunks` 增加可空的 `parent_chunk_id` 领域字段；关联存在性、所属文档版本和用户权限由 Service 显式校验，不使用数据库外键或 ORM relationship。
- Dense/Sparse 索引、RRF 和 Reranker 的具体实现与参数需要基于实际组件兼容性、语料质量和性能评测确认；本 ADR 不指定未经验证的模型版本、Token 上限或切分阈值。
- 文件存储接口、MinIO/S3 部署和凭证管理需要单独配置；不得将对象存储作为 PostgreSQL 权威业务数据的替代。
- 本 ADR 描述目标设计，不代表依赖、解析链路、对象存储、索引或检索功能已经实现或验证。

## 关联文档

- [知识上下文](technical-design.md#知识上下文)
- [文档解析与 Chunk 切分设计](technical-design.md#文档解析与-chunk-切分设计)
- [知识检索链路](technical-design.md#知识检索链路)
- [知识资产与文档数据模型](technical-design.md#知识资产与文档数据模型)
- [向量索引与同步架构](technical-design.md#向量索引与同步架构)
- [ADR-008：Transactional Outbox 与独立 Worker](architecture-decisions.md#adr-008采用-postgresql-transactional-outbox-与独立-worker)
- [ADR-010：Qdrant](architecture-decisions.md#adr-010采用-qdrant-作为统一向量检索基础设施)
- [实施状态](implementation/IMPLEMENTATION_STATUS.md)
