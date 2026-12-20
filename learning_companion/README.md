# AI Learning Companion

AI Learning Companion 是个人专属 AI 学习导师项目，以个人知识资产为基础，辅助用户进行学习管理、知识管理、深度阅读、教学互动、实践指导和学习记忆。

## 工程定位与边界

本项目是本仓库**唯一有效的企业级落地工程**。根目录 `server/` 已作废，不再开发或维护；`book/` 用于书籍学习、源码分析和独立实验，不代表本项目的实现状态。

## 项目文档

- [PROJECT_CONTEXT.md](PROJECT_CONTEXT.md)：工程约束、技术基线、协作规范和文档导航。
- [产品需求](docs/product/product-requirements.md)：产品定位、用户需求和业务领域。
- [系统架构](docs/architecture/system-architecture.md)：总体业务架构、Agent 架构和领域模型。
- [企业级能力总规划](docs/architecture/enterprise-capabilities.md)：企业级能力全景、建设阶段、依赖关系和验收目标。
- [上下文管理](docs/architecture/context-management.md)：原始历史、Context Builder、摘要、决策记忆和 Token 预算。
- [向量索引](docs/architecture/vector-indexing.md)：Qdrant、Embedding、Collection、Transactional Outbox 和 Worker。
- [架构决策记录](docs/adr/README.md)：已确认的 ADR-001～ADR-008、ADR-010～ADR-011。
- [实施状态](docs/implementation/IMPLEMENTATION_STATUS.md)：实际实现范围与用户验证结果。
- 仓库根目录 [AGENTS.md](../AGENTS.md)：全仓库协作规范。

## 核心业务模块

1. 学习管理
2. 知识管理
3. 深度阅读
4. 教学互动
5. 实践指导
6. 学习记忆

第一阶段由单个 AI 学习导师 Agent 统一协调；后续是否演进为专业 Agent，依据职责独立性、协作复杂度和实际收益评估。

## 工程边界

本项目与仓库中的 `book/` 独立管理，拥有自己的依赖、配置和运行入口。书籍实验与独立实践可作为知识来源，但不代表本项目已实现相同能力。

## 工程协作

以目标分支最新文档和实际源码作为事实依据；未经确认不修改已确认的业务模块、架构决策和技术方案；严格区分设计、实现、提交和验证状态。
