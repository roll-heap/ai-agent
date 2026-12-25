# 知识库实施计划

> 本文记录知识库从当前源码状态到已确认目标架构的实施步骤，是知识库建设顺序、阶段边界和实施约束的计划文档。它描述计划，不代表相关功能已经实现或验证。实际实现、提交和验证状态只维护在 [实施状态](IMPLEMENTATION_STATUS.md)。

## 1. 实施目标与依据

以 [技术专题设计](../technical-design.md) 中的知识库设计及 [ADR-013](../architecture-decisions.md#adr-013采用结构感知文档处理与混合检索架构) 为技术依据，建设可维护、可恢复、可评测的企业级知识库处理与检索链路。

目标主链路：

1. 用户上传文件，创建知识资产、文档和文档版本；原始文件存入 S3 兼容对象存储，业务元数据存入 PostgreSQL。
2. 在同一 PostgreSQL 事务中创建文档处理 Outbox 事件。
3. Document Processing Worker 领取事件，下载文件，调用 Docling SDK `DocumentConverter` 解析，保留原生 `DoclingDocument`。
4. Docling HybridChunker 对原生对象进行结构感知初始切分。
5. Document Processing Pipeline 执行元素分流、特殊元素处理、标题路径和来源定位整理；对适合处理的普通文本 Chunk，在单个初始 Chunk 内执行 SemanticSplitter（是否启用及参数以离线评测为准）。
6. KnowledgeChunk Mapper 将处理结果映射为内部领域模型，Chunk 正文和元数据持久化到 PostgreSQL。
7. 在同一 PostgreSQL 事务中更新文档处理状态并创建索引 Outbox 事件。
8. Index Worker 生成 Embedding，将 Dense / Sparse 索引写入 Qdrant；处理成功后按版本规则激活文档版本。
9. 检索阶段执行 Dense + Sparse/BM25 混合召回、RRF 融合、Cross-Encoder Reranker 精排，并回查 PostgreSQL 完成权限、状态和版本校验。
10. 通过知识管理 API 和 Agent Tools 向上层提供文档管理、处理状态查询和知识检索能力。

PostgreSQL 是业务数据权威来源，Qdrant 是可重建索引。异步处理采用 PostgreSQL Transactional Outbox + 独立 Worker，不引入 Celery、Kafka 或 Redis 作为消息中间件。

## 2. 实施前提与待收口事项

正式进入分阶段开发前，先完成以下设计收口。当前它们是需要进一步明确的设计事项，不应误认为已完成实现：

### 2.1 文档处理事件与状态流转（设计已确认）

- 文档版本创建与 `knowledge.document.process` 事件在同一 PostgreSQL 事务提交；文档处理成功后，Chunk 持久化、版本状态改为 `indexing` 和 `knowledge.index.upsert` 事件在同一事务提交。
- 文档处理与向量索引由两个独立 Worker 消费两个独立事件通道；每个文档版本各产生一条 process 和一条 upsert 事件，Index Worker 批量处理该版本全部 Chunk。
- DocumentVersion 使用单一 `processing_status` 状态机：pending → parsing → chunking → indexing → ready；失败进入 failed。Outbox.status 与文档版本状态互相独立。
- 两类事件均以 document_id 为 aggregate_id，以文档版本号为 aggregate_version；Payload 只保存 document_version_id、pipeline_version 等定位元数据，不保存正文或向量。
- 幂等键分别为 `knowledge.document.process:{document_version_id}` 和 `knowledge.index.upsert:{document_version_id}`。
- Worker 使用短事务 + `FOR UPDATE SKIP LOCKED` 领取事件；初始租约 60 秒，每 20 秒续租，续租和状态更新均校验 lease_token。临时错误采用带随机抖动的指数退避（基础 5 秒、上限 15 分钟），最多 8 次；永久错误直接失败。
- process 与 upsert 两个通道分别按 Document 版本递增处理；较早版本失败默认阻塞同通道后续版本。Document 删除通过 deleting 状态形成屏障，删除事件版本号取该 Document 已创建的最大版本号加一；删除完成后通过对账清理可能的迟到孤儿 Point。
- 新版本索引成功后才切换当前版本指针；失败不得影响旧版本可检索。

### 2.2 对象存储接口

- 保留项目已有 `FileStorage` 抽象，评估并调整当前供应商专用实现，使其符合 S3 兼容对象存储方案。
- 开发环境可使用 MinIO，生产环境使用兼容的对象存储服务；供应商、部署方式和凭证由环境配置决定。
- 明确上传、下载、删除、对象键、元数据、超时和失败补偿规则，避免将供应商细节泄漏到知识领域 Service。

### 2.3 数据模型与版本语义

- 明确 `parsed_structure` 是否需要持久化、持久化哪些必要结构，以及与 Chunk 来源定位的关系。
- ADR-013 已确定 Chunk 模型支持可选 `parent_chunk_id`；当前 ORM / DDL 尚需核对并通过新增编号 SQL 变更补齐，不能假设修改已执行过的历史建表 SQL 会更新数据库。
- 明确文档、文档版本、Chunk 和索引的状态定义及合法状态转换。
- 明确文档版本激活策略：只有目标版本的处理和索引满足激活条件后才切换当前版本，失败不得破坏旧版本可用性。

### 2.4 检索设计一致性

- 检索目标统一为 Dense + Sparse/BM25 混合召回、RRF 融合和 Cross-Encoder Reranker 精排；具体 Sparse 存储与召回实现、Qdrant 能力边界及参数通过兼容性验证和离线评测确定。
- SemanticSplitter 必须与仅使用 HybridChunker 的基线做离线对照，不能预设叠加后一定提升检索效果。

## 3. 分阶段实施顺序

### 阶段 0：实施前设计收口

**目标：** 将事件流转、存储接口、数据模型和检索方案收敛为可直接实施的设计。

工作项：

- 定义文档处理事件与索引事件的事件契约、幂等策略、状态转换及失败恢复边界。
- 已确认 Document Processing Worker 与 Index Worker 的职责边界、事件领取、租约、重试、失败处置和版本顺序规则。
- 明确文件存储抽象及 S3 兼容实现的接口契约。
- 已确认文档版本、Chunk、索引状态、删除屏障及版本激活规则。
- 已确定 `parsed_structure`、`parent_chunk_id` 和重新初始化场景下的完整建表 DDL。
- 统一 Dense / Sparse / RRF / Reranker 的设计描述及评测要求。

**阶段完成条件：** 相关技术设计、数据模型、事件契约和状态流转无相互冲突；需要新增的 DDL 与接口边界明确。阶段 0 完成前，不开始依赖这些规则的业务实现。

### 阶段 1：知识资产与文件入库

**目标：** 打通文件上传、知识资产管理、文档版本创建和异步处理任务触发。

工作项：

- 盘点并复用已有 KnowledgeService、KnowledgeFileService、Repository 和 ORM 能力。
- 完善知识资产、文档、文档版本的创建、查询、更新、归档和恢复规则。
- 保留 FileStorage 抽象，完成 S3 兼容对象存储实现及配置。
- 完成文件上传、对象元数据管理、数据库事务与对象存储失败补偿。
- 文档版本创建与 `knowledge.document.process` Outbox 事件在同一 PostgreSQL 事务提交。
- 提供知识资产、文档、版本和上传相关 API。

**阶段完成条件：** 文件和文档版本可被可靠创建；处理事件不会因业务事务提交失败而遗留，也不会因业务事务成功而丢失；对象存储异常具备明确恢复或补偿策略。

### 阶段 2：文档解析与 Chunk Pipeline

**目标：** 建立与第三方框架解耦、保留原生文档结构的解析和切分流水线。

建议职责模块：

- `DoclingSDKAdapter`：封装 Docling SDK 初始化、配置、`DocumentConverter` 调用、异常转换和资源生命周期；不自行实现解析逻辑。
- `DocumentProcessingPipeline`：编排解析、切分、元素处理、元数据整理和异常处理。
- `ElementRouter`：根据元素类型分流普通文本、标题、列表、表格、图片、代码块等内容。
- `ChunkingStrategy`：封装 HybridChunker 初始切分及特殊元素策略。
- `SemanticChunker`：对允许处理的普通文本 Chunk 执行局部语义细分；按评测结果决定启用与参数。
- `KnowledgeChunkMapper`：将第三方处理结果映射为内部 KnowledgeChunk 领域模型。

关键顺序与约束：

1. 使用 Docling `DocumentConverter` 解析并取得原生 `DoclingDocument`。
2. 原生对象直接交给 Docling HybridChunker；在此之前不得转换为可能丢失结构信息的内部 ParsedDocument / ParsedBlock。
3. Pipeline 处理 HybridChunker 输出，完成元素分流、特殊元素策略、标题路径、来源定位和版本关联。
4. 普通文本语义细分必须局限于单个 HybridChunker Chunk，不跨 Chunk、标题、章节或文档边界。
5. 语义切分评测未证明稳定收益时，允许关闭该阶段。
6. 第三方对象只在处理边界内使用，最终由 Mapper 转换为内部领域模型。

不引入 DoclingReader 或 `llama-index-readers-docling`；LlamaIndex Core 只用于必要的 SemanticSplitterNodeParser / SentenceSplitter 能力，不引入完整 LlamaIndex 应用框架。

**阶段完成条件：** 代表性文件格式可以经过解析和切分得到结构、标题路径、来源定位可追溯的内部 Chunk；异常文件可被识别并形成可恢复的处理结果。是否启用 SemanticSplitter 有离线评测结论支撑。

### 阶段 3：Chunk 持久化与索引事件

**目标：** 将处理结果可靠落库，并为向量索引提供原子化事件。

工作项：

- 完善 KnowledgeChunk ORM、Repository 和批量持久化流程。
- 持久化内容、内容哈希、Token 统计、标题路径、来源定位、文档版本及可选父子关系。
- 在完整建表 DDL `sql/008_create_knowledge_base.sql` 中定义 `parent_chunk_id` 等字段和索引；Outbox DDL 位于 `sql/009_create_outbox_events.sql`。
- 明确重复处理、重建和版本替换时的 Chunk 幂等策略。
- Chunk 持久化、文档处理状态更新和 `knowledge.index.upsert` Outbox 事件在同一 PostgreSQL 事务提交。

**阶段完成条件：** Chunk 可按文档版本稳定写入、查询和删除；重复处理不会产生不可控重复数据；索引事件与业务数据具备事务原子性。

### 阶段 4：Embedding、Qdrant 与 Worker

**目标：** 建立可重试、幂等、可恢复的异步索引链路。

工作项：

- 实现统一 LangChain Embeddings Provider，并提供满足 LlamaIndex `BaseEmbedding` 的必要适配器。
- 实现 Qdrant Collection 管理、Point ID、Payload、Dense / Sparse 索引写入与删除。
- 实现 Outbox Worker 的事件领取、租约、并发控制、重试退避、失败状态和幂等消费。
- 处理文档版本顺序，防止旧版本索引任务覆盖新版本状态。
- 索引完成后按已确定的规则激活文档版本。
- 提供索引重建、失败恢复和 PostgreSQL / Qdrant 对账能力。

**阶段完成条件：** Outbox 事件可可靠消费；重复投递、部分失败和 Worker 重启不会破坏最终一致性；Qdrant 索引可从 PostgreSQL 权威数据重建。

### 阶段 5：知识检索

**目标：** 提供可评测、权限安全且能返回原文来源的混合检索能力。

工作项：

- 实现 Dense 召回。
- 实现 Sparse / BM25 召回。
- 使用 RRF 融合多路召回结果。
- 使用 Cross-Encoder Reranker 对候选结果精排。
- 命中后回查 PostgreSQL，执行用户归属、权限、文档状态和版本有效性校验。
- 根据需要通过 Parent-Child 关系补充上下文。
- 返回 Chunk 内容、文档信息和可定位的原文来源。
- 建立代表性离线评测集，评估召回率、排序质量、上下文完整性、延迟和资源成本。

**阶段完成条件：** 检索结果满足权限与版本隔离要求；混合检索各阶段的收益和成本有评测数据支持；结果来源可追溯。

### 阶段 6：Agent 集成

**目标：** 将稳定的知识库能力封装为 Agent 可安全调用的工具。

工作项：

- 知识资产和文档管理工具。
- 文档导入、处理状态和失败原因查询工具。
- 知识检索工具。
- 原文来源定位与引用结果组装。
- Tool 参数校验、用户权限、超时、错误处理和审计。
- Agent 上下文组装及检索结果 Token 预算控制。

**阶段完成条件：** Agent 只能通过受控领域 Service / Tool 使用知识库；权限、来源引用和异常边界得到验证。

## 4. 工程实施约束

- 所有企业级代码统一落在 `learn_partner/`；`book/` 的书籍实验不代表企业工程实现。
- 现有知识资产管理、文档版本、Repository、ORM 和 FileStorage 抽象应先核实并复用；旧实现不构成新架构的接口约束。
- 不围绕旧 `DoclingParser → ParsedDocument → ParsedBlock` 主流程堆叠新功能，应按已确认的原生 DoclingDocument 处理顺序重构处理边界。
- 不引入 Celery、Kafka、Redis 消息中间件，不引入完整 LlamaIndex 应用框架，不提前引入 Multi-Agent。
- 依赖版本、第三方 API 和兼容性在实施时核实；不得把未经验证的版本或能力写成已确认事实。
- 每个阶段先明确接口、数据契约、事务边界和异常语义，再进入代码实施。
- 自动化测试随对应阶段编写和维护，但按项目协作约定，所有阶段实施完成后再统一运行验证；实施过程中不得擅自宣称测试通过。
- 每阶段完成后核对实际源码，并更新 [实施状态](IMPLEMENTATION_STATUS.md) 中的实现、提交和验证状态；本计划只维护实施顺序与目标，不复制动态进度。

## 5. 当前进度与下一步

当前状态以 [实施状态](IMPLEMENTATION_STATUS.md) 为准。最近一次实施前盘点发现：知识资产和文档版本管理已有基础实现；文件存储已有抽象及供应商专用实现；旧 DoclingParser 和 ParsedDocument 模型存在，但与新处理顺序不一致；Chunk 持久化有基础模型和 Repository；HybridChunker、Embedding、Qdrant、知识处理 Worker、完整检索和知识 API / Tools 尚未形成完整链路。

**当前仍处于阶段 0。** 文档处理事件、Worker 领取/租约/重试/版本顺序、知识库与 Outbox DDL、数据模型和检索目标已收口；下一项继续收口 S3 兼容对象存储接口契约。对象存储和检索实现边界全部确认前，不进入阶段 1。

本计划的阶段完成情况不得仅因文档写入而更新为已完成，必须依据实际源码和验证证据记录。
