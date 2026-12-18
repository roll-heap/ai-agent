# 向量检索与索引同步架构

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

## Outbox 工程约束

### 4.5 Transactional Outbox 与 Worker

**设计已确认，尚未实现。** 本项目的向量索引同步采用 PostgreSQL Transactional Outbox，由独立 Worker 进程消费事件。

1. 业务 Service 在同一个 PostgreSQL 事务中写入业务数据和 Outbox 事件；两者必须同时提交或回滚。
2. API 与 Worker 共用项目代码和 Docker Image，但使用独立启动入口、独立进程和独立资源生命周期。Worker 不绑定 FastAPI lifespan。
3. Worker 独立管理 PostgreSQL Session/连接池、Qdrant Client 和 Embedding Provider；可运行多个实例，不引入 Celery、Kafka 或 Redis 作为消息中间件。
4. Worker 使用 PostgreSQL `SELECT ... FOR UPDATE SKIP LOCKED` 并发领取不同业务对象的事件。领取事务应尽快提交，不得在调用 Embedding 或 Qdrant 期间长期持有行锁。
5. 事件状态包括 `pending`、`processing`、`completed`、`failed` 和 `superseded`。事件记录应包含业务对象类型与 ID、操作类型、对象版本、尝试次数、下次可执行时间、领取者、租约到期时间、租约令牌、最近错误及时间戳。
6. Worker 通过租约和唯一 `lease_token` 管理事件处理权；处理耗时可能超过租约时应续租。更新事件状态时必须校验令牌，过期 Worker 不得覆盖新 Worker 的事件状态。
7. 临时错误采用带随机抖动的指数退避，最多尝试 8 次；达到上限后进入 `failed`，保留错误信息，等待人工处理。永久性错误可提前进入 `failed`。
8. 同一业务对象的事件按版本顺序串行处理；一个对象的失败事件不阻塞其他对象。失败事件默认阻塞该对象后续版本，直到人工重试，或经过明确的版本核验后标记为 `superseded`。不得仅因新事件到达就静默跳过旧事件。
9. Qdrant Point ID 使用稳定标识，重复操作应具备幂等性。Worker 处理前应核对 PostgreSQL 当前业务对象及版本，不能让过期事件的数据覆盖当前版本；删除事件同样必须遵循版本规则。
10. `lease_token` 只能保护 PostgreSQL 事件状态，不能为 Qdrant 外部写入提供原子 fencing。对租约失效、请求超时或迟到写入等竞态，必须通过处理前后版本核验和索引对账/重建机制最终收敛；不得宣称仅靠租约即可彻底消除外部写入乱序。
11. PostgreSQL 是业务事实和事件状态的权威来源，Qdrant 是可重建的向量索引。索引失败不得丢失业务数据或 Outbox 事件。
