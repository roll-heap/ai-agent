# AI 学习伙伴（AI Learning Partner）文档导航

本文说明 `learn_partner/docs/` 的文档分类、职责边界和权威来源。每类事实只在对应文档维护，其他文档通过链接引用。

## 文档分类

| 目录 / 文档 | 职责 | 权威内容 |
|---|---|---|
| [product/](product/product-requirements.md) | 产品需求 | 产品定位、用户需求、业务场景和领域职责 |
| [architecture/system-architecture.md](architecture/system-architecture.md) | 系统总体架构 | 系统分层、Agent/Service 边界、领域模型和总体技术职责 |
| [architecture/架构部署.md](architecture/架构部署.md) | 架构部署设计 | Kubernetes、Ingress、Gateway、Nacos、Java/Python 服务部署、负载均衡、SSE 与健康检查 |
| [architecture/system-architecture.md#企业级能力总规划](architecture/system-architecture.md#企业级能力总规划) | 企业级能力总规划 | 企业级能力全景、建设阶段、依赖关系和验收目标 |
| [技术专题设计](technical-design.md) | 专题技术设计 | 上下文管理、知识文档解析与 Chunk 切分、向量索引、工具动态管理与渐进式披露的详细设计 |
| [架构决策记录](architecture-decisions.md) | 架构决策记录 | 决策背景、方案、理由、后果及确认/替代状态 |
| [implementation/](implementation/IMPLEMENTATION_STATUS.md) | 实施状态 | 实际实现范围、提交状态、验证证据和当前实施状态 |
| [知识库实施计划](implementation/KNOWLEDGE_BASE_IMPLEMENTATION_PLAN.md) | 知识库建设计划 | 知识库实施前提、阶段顺序、各阶段工作项与完成条件 |
| [standards/](standards/documentation-standards.md) | 文档规范 | 文档职责、状态口径、维护流程和链接规范 |

## 关键文档

### 产品与总体架构

- [产品需求](product/product-requirements.md)
- [系统架构](architecture/system-architecture.md)
- [架构部署设计](architecture/架构部署.md)
- [企业级能力总规划](architecture/system-architecture.md#企业级能力总规划)

### 技术专题设计

- [上下文管理](technical-design.md#上下文管理架构)
- [知识上下文与文档解析/Chunk 切分](technical-design.md#知识上下文)
- [向量索引](technical-design.md#向量索引与同步架构)
- [工具管理与渐进式披露](technical-design.md#工具管理与渐进式披露)

### 架构决策与实施

- [ADR 索引](architecture-decisions.md)
- [实施状态](implementation/IMPLEMENTATION_STATUS.md)
- [知识库实施计划](implementation/KNOWLEDGE_BASE_IMPLEMENTATION_PLAN.md)

## 权威关系

1. 产品行为和业务范围以产品需求为准。
2. 总体分层和领域职责以系统架构为准；企业级能力范围、阶段目标和验收要求以企业级能力总规划为准。
3. 技术专题设计只维护对应技术领域的目标方案、数据模型、流程和约束，不记录当前代码是否已实现或验证。
4. ADR 记录已确认的架构决策及其历史，不替代技术专题设计中的详细方案。
5. 当前实现、提交和验证状态只以实施状态文档为准；源码是判断代码实际存在与否的依据，用户反馈或可核验执行结果是运行验证依据。
6. `PROJECT_CONTEXT.md` 只维护工程边界、核心工程约束、技术基线和导航，不重复产品、设计或实现状态。

## 变更原则

- 修改某类事实时，只更新其权威文档，并检查受影响的引用文档。
- 架构决策发生变化时，先更新或新增 ADR，再同步技术专题设计；不得静默覆盖历史决策。
- 功能实现或验证状态变化时，只更新实施状态文档，不在技术专题设计中重复记录。
- 文件移动、重命名或章节调整后，必须检查并修复仓库内相对链接。
- 详细维护规则见 [文档规范](standards/documentation-standards.md)。
