# Server 目录作废说明

## 状态

<badge>已作废</badge>

`server/` 是仓库中保留的历史遗留工程，不再承担企业级 Agent 应用开发职责，也不再继续开发、维护、测试或部署。

## 唯一有效的企业级落地工程

仓库中的 `learning_companion/` 是唯一有效的企业级落地工程。后续所有企业级产品设计、架构设计、业务开发、测试和工程实践均以该工程为准。

## 历史代码使用原则

1. 保留 `server/` 现有代码和文档，不因本次作废标记而删除或迁移。
2. 不再将 `server/` 作为新需求的开发目标或有效实现依据。
3. 不得将 `server/` 的架构、代码和实现状态视为 `learning_companion/` 的现状。
4. 如确需参考历史代码，必须重新检查并结合 `learning_companion/` 当前业务需求、架构和技术决策评估；不得默认复用或直接迁移。
5. 本目录下原有项目文档中的安装、运行、部署和实现状态说明均为历史资料，不再构成有效操作指引。

## 相关入口

- [仓库全局协作规范](../AGENTS.md)
- [AI Learning Companion 项目入口](../learning_companion/README.md)
- [AI Learning Companion 项目上下文](../learning_companion/PROJECT_CONTEXT.md)
