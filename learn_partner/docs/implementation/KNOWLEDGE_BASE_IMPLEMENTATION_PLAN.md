# 知识库文档入库实施计划

> 本文只规划知识文档入库能力的实施顺序与验收边界。知识检索、Embedding 向量索引及 Agent 检索工具不属于本轮实施范围。实际实现、提交和验证状态只维护在实施状态文档。

## 1. 本轮目标与范围

打通文件从上传到结构化 Chunk 持久化的完整链路：文件上传并创建资产、文档和版本；原始文件存入阿里云 OSS；版本记录与 knowledge.document.process Outbox 事件原子提交；独立 Worker 下载文件；Docling DocumentConverter 解析并保留原生 DoclingDocument；HybridChunker 结构切分；Pipeline 完成元素分流、标题路径和来源定位；Mapper 转换为内部 Chunk；Chunk 写入 PostgreSQL，版本进入 ready 并按版本规则更新当前版本指针。

本轮不实现 Embedding 索引、Qdrant、BM25/Sparse、混合检索、RRF、Reranker、知识检索 API 或 Agent 检索工具。后续检索能力另行讨论和规划。

## 2. 已确认的技术与工程约束

### 2.1 数据权威与表结构

- PostgreSQL 是知识资产、文档、文档版本和 Chunk 正文及元数据的权威存储。
- 阿里云 OSS 保存原始上传文件；使用 OSS 原生 SDK，保留 FileStorage Protocol，不引入 S3 兼容层、MinIO 或 Boto3。
- 使用四张知识库业务表：lc_knowledge_assets、lc_knowledge_documents、lc_knowledge_document_versions、lc_knowledge_chunks。
- 使用现有通用 lc_outbox_events；知识库本轮只生产 knowledge.document.process 事件。
- 文档版本表不保存 parsed_structure 和 source_uri；解析后的正文、标题路径、来源定位及扩展结构信息由 Chunk 保存。
- Chunk 保留可选 parent_chunk_id，但本轮不实现 Parent-Child 检索。

### 2.2 文档版本状态

DocumentVersion 使用单一 processing_status：pending → parsing → chunking → ready；不可恢复错误或重试耗尽后进入 failed。本轮不设置 indexing。

ready 表示文档已完成解析、切分和 Chunk PostgreSQL 持久化，不代表已生成 Embedding、写入 Qdrant 或具备检索能力。Outbox.completed 表示事件处理完成，两套状态相互独立。

### 2.3 版本激活规则

- 创建新版本时锁定所属 Document，在同一事务中分配递增版本号、创建 DocumentVersion 和 Outbox 事件。
- 只有 ready 版本可以成为 Document 当前版本。
- 新版本完成时，只有版本号大于当前版本号才推进当前版本指针；较早版本迟到完成不得覆盖较新版本。
- 新版本失败不修改旧版本当前指针和已持久化数据。
- Asset、Document、DocumentVersion、Chunk 的归属和关联由 Service 显式校验；不使用数据库外键或 ORM relationship。

### 2.4 Outbox 与 Worker

- DocumentVersion 创建和 `knowledge.document.process` 事件必须在同一 PostgreSQL 事务提交。
- 事件 `aggregate_type=knowledge_document`、`aggregate_id=document_id`、`aggregate_version=document_version.version`。
- Payload 只保存 `document_version_id`、`pipeline_version` 等定位元数据，不保存文件正文、Chunk 正文或向量；幂等键为 `knowledge.document.process:{document_version_id}`。
- Worker 使用短事务和 `FOR UPDATE SKIP LOCKED` 领取事件；领取事务提交后再执行 OSS 下载、Docling 解析和切分，不在外部调用期间持有数据库行锁。
- 初始租约 60 秒，每 20 秒续租；完成、失败和续租均校验 `lease_token`。每次成功领取都计入 `attempt_count`。
- 同一 Document 的不同版本独立并发处理，不采用严格 FIFO；失败版本不阻塞后续版本。
- 只有 `ready` 版本可以成为当前版本；通过版本号单调递增的条件更新防止迟到旧版本覆盖新版本。
- 最终持久化事务锁顺序为 OutboxEvent → Document → DocumentVersion → Chunk；先锁定并校验 OutboxEvent 的状态、令牌和租约，再写入业务数据，并持有事件行锁直到事务提交。
- Chunk 批量插入、DocumentVersion 置为 `ready`、Document 当前版本指针推进和 OutboxEvent 置为 `completed` 必须在同一 PostgreSQL 事务中完成。
- Worker 崩溃后重新领取事件，允许 DocumentVersion 从 `parsing` 或 `chunking` 重新开始完整处理；租约丢失的 Worker 不得继续写入版本或 Chunk。
- 失败分类为 Permanent、Transient、Lost Lease、Unexpected：永久输入/业务错误直接失败；临时错误指数退避；租约丢失立即放弃且不修改业务状态；未分类异常默认按临时错误处理，最多 8 次。
- Worker 异常处理沿用 OutboxWorker、OutboxDispatcher、DocumentProcessingHandler 和现有 Repository，不新增独立 ExceptionHandler、RetryService 或 StateRecoveryService。OutboxWorker 管理消费与租约生命周期；Dispatcher 只负责事件分发；DocumentProcessingHandler 负责文档编排、异常分类、恢复决策和事务协调；Adapter 映射已知第三方异常，Pipeline 只传播异常；Repository 只执行数据操作，不决定重试策略。
- OutboxEventRepository 提供领取、续租、锁定并校验租约、重试排队、失败/完成和释放租约等操作；KnowledgeDocumentRepository 提供文档锁定、归属校验和当前版本指针条件更新；KnowledgeDocumentVersionRepository 提供处理状态条件更新、恢复 pending、标记 ready/failed；KnowledgeChunkRepository 提供按版本批量写入及查询。所有 Repository 共用注入的 AsyncSession，只 flush，不自行 commit/rollback。
- 开始处理、进入切分、重试恢复、永久失败、取消释放和最终完成等业务状态写入，必须先在同一事务中校验 OutboxEvent 所有权，再按既定锁顺序操作业务记录。条件更新未命中或租约令牌不匹配视为 Lost Lease，当前 Worker 立即放弃，不得继续写入。
- 临时错误时必须在同一事务中校验 Outbox 租约，并将 DocumentVersion 的 parsing/chunking 恢复为 pending、OutboxEvent 的 processing 恢复为 pending，设置 available_at、记录错误并清空租约字段；达到上限时按相同锁顺序将两者一并置为 failed。
- 永久错误或重试耗尽时，在同一事务中将 DocumentVersion 与 OutboxEvent 一并置为 failed；状态更新提交结果不确定时通过新 Session 查询，不得推断。最终成功事务仍按 OutboxEvent → Document → DocumentVersion → Chunk 锁定，并原子完成 Chunk 批量写入、版本 ready、当前版本指针推进和事件 completed。
- LeaseLostError 作为控制流结果立即放弃，不进入普通失败恢复；CommitOutcomeUnknownError 通过新 AsyncSession 查询权威状态，数据库不可用或结果仍不明确时不推断、不重放原事务；CancelledError 不归为 Unexpected/Permanent，优先在有效租约下受控释放，无法确认时依赖租约过期恢复。
- 指数退避基础间隔 5 秒、最大 15 分钟、每轮最多 8 次成功领取；Worker 崩溃后的重新领取也计入次数。
- 人工重新投递只允许两者均为 failed；复用原 OutboxEvent，保留 ID、幂等键、Payload 和 pipeline_version；同一事务将两者恢复为 pending 并重置本轮 attempt_count。不同步创建新事件，不隐式更换 Pipeline 版本。
- 当前不增加人工重投审计记录；失败版本若残留 Chunk，先作为一致性异常排查，不盲目清理或覆盖。

### 2.5 文件上传与补偿

对象存储与 PostgreSQL 不存在跨系统原子事务。文件先上传 OSS，再在 PostgreSQL 事务中创建版本和 Outbox 事件；数据库事务失败时尝试删除刚上传的对象。删除补偿失败必须记录对象键及错误，保留可追踪的补偿信息，不得假定对象已删除。

## 3. 分阶段实施顺序

### 阶段 0：设计与完整 DDL
统一四张知识库表的字段、约束、索引、中文注释和状态语义；更新 008_create_knowledge_base.sql，删除 parsed_structure、source_uri 和 indexing；更新 009_create_outbox_events.sql，知识库事件只保留 knowledge.document.process，同时保留记忆事件；统一技术专题设计、ADR 和状态文档。

**完成条件：** 文档、DDL 和现有 Outbox ORM 不再矛盾。本阶段不运行测试。数据库 SQL 的执行由用户在设计确认后单独完成。

### 阶段 1：知识库数据模型与领域基础
实现 Asset、Document、DocumentVersion、Chunk ORM 和 Repository；实现资产、文档及版本的归属校验、版本号分配、状态转换和当前版本指针更新规则。新实现不受已删除旧接口约束。

### 阶段 2：文件上传与处理事件生产
保留 FileStorage Protocol，使用阿里云 OSS 原生 SDK 实现上传、下载和删除；实现文件校验、对象键、SHA-256 和文件元数据；上传对象后创建 DocumentVersion，并在同一 PostgreSQL 事务中写入 process Outbox 事件；事务失败时执行 OSS 删除补偿并记录补偿失败；提供本轮必要的资产、文档、版本和上传 API。

### 阶段 3：通用 Outbox Worker 基础设施
实现事件领取、租约、续租、完成、失败和重试；使用 FOR UPDATE SKIP LOCKED 短事务；按事件类型分发；不同文档版本独立并发，不采用 FIFO；实现最终事务的 OutboxEvent → Document → DocumentVersion → Chunk 锁顺序及 lease_token fencing。建立统一处理异常契约：内部异常分类、稳定错误码、异常链保留、LeaseLostError 与 CommitOutcomeUnknownError 的独立处理，以及 Worker 的统一分类与状态恢复；明确 OSS、文件校验和 PostgreSQL 异常映射。API 与 Worker 共用代码和镜像，但作为独立进程启动。

### 阶段 4：Docling 解析与 Chunk Pipeline
实现 DoclingSDKAdapter、DocumentProcessingPipeline、ElementRouter、ChunkingStrategy、可选 SemanticChunker 和 KnowledgeChunkMapper。处理顺序为 DocumentConverter → 原生 DoclingDocument → HybridChunker → Pipeline 元素分流及元数据整理 →（经评测启用的）局部 SemanticSplitter → Mapper。SemanticSplitter 不得跨越单个 HybridChunker Chunk、标题、章节或文档边界；不引入 DoclingReader、llama-index-readers-docling 或完整 LlamaIndex 应用框架。Docling Adapter 将已知异常映射为内部异常并保留原始异常链；必须检查转换状态及错误明细。PARTIAL_SUCCESS 一律不得作为成功结果或持久化部分 Chunk：可恢复页面故障归为 Transient 并重试整个文档；确定不可恢复的页面错误归为 Permanent；无法明确分类归为 Unexpected。

### 阶段 5：Chunk 持久化与版本完成
按文档版本批量持久化 Chunk；采用稳定 chunk_index 和内容哈希支持幂等；校验 Parent-Child 关系只指向同版本 Parent；Chunk 全部持久化、版本状态更新为 ready、当前版本指针单调递增推进及 Outbox 事件标记 completed，必须在同一 PostgreSQL 事务中完成。不同版本可以并发完成，迟到的较小版本不得回退当前版本指针。

### 阶段 6：自动化测试与统一验证
为 ORM、Repository、Service、OSS Adapter、Outbox Worker、Pipeline 和 Chunk 持久化编写测试，覆盖事务回滚、上传补偿、重复事件、租约过期、租约丢失后的旧 Worker 写入拦截、并发领取、最终事务锁顺序、Permanent/Transient/Lost Lease/Unexpected 分类、LeaseLostError 与 CommitOutcomeUnknownError 边界、OSS 网络/超时/429/5xx/404/权限与配置错误映射、文件校验错误、Docling FAILURE/PARTIAL_SUCCESS 的错误明细分类、PARTIAL_SUCCESS 禁止部分入库、PostgreSQL 死锁/序列化失败/约束冲突/提交结果不确定、异常链和敏感日志检查、版本与事件成对恢复、重试耗尽、人工重投复用原事件及重置执行轮次、不同版本并发及乱序完成、当前版本指针单调递增、解析失败和 Chunk 幂等。所有实施阶段完成后再统一运行测试和集成验证。

## 4. 本轮明确不实施

- Embedding 向量生成、Qdrant Collection / Point 管理。
- knowledge.index.upsert、knowledge.index.delete 事件和 Index Worker。
- Dense、Sparse/BM25、RRF、Cross-Encoder Reranker。
- 知识检索 API、Agent 检索工具和 Parent-Child 检索。
- Multi-Agent、Celery、Kafka、Redis 消息中间件及完整 LlamaIndex 应用框架。

这些能力不属于当前入库链路的隐式依赖；后续需要时单独讨论和确认。

## 5. 工程实施约束

- 所有企业级代码统一落在 learn_partner/；book/ 的书籍实验不代表企业工程实现。
- 旧知识库业务代码已删除；新模型、Repository 和 Service 按本计划重建，不受旧接口约束。
- 依赖版本、第三方 API 和兼容性在实施时核实；未经验证不得写成已确认事实。
- 每个阶段先明确接口、数据契约、事务边界和异常语义，再实施代码。
- 自动化测试随阶段编写，但按协作约定，所有阶段完成后统一运行验证。
- 每阶段完成后核对实际源码，并更新实施状态；本计划只维护目标和顺序，不复制动态进度。

## 6. 当前进度

阶段 0 已完成：新的文档入库设计、ADR、实施计划、状态说明、知识库完整建表 SQL 和 Outbox SQL / ORM 约束已提交；用户已确认执行 `008_create_knowledge_base.sql` 和 `009_create_outbox_events.sql`。未运行测试。下一步进入阶段 1，重新设计并实现知识库 ORM、Repository 和领域 Service。
