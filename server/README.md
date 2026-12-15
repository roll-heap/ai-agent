# Server 项目

本目录是独立的企业级 Agent 服务 Python 项目，负责 Agent 服务应用、架构设计和工程实现。

## 项目资料

- [PROJECT_CONTEXT.md](PROJECT_CONTEXT.md)：项目背景、技术栈、模块职责和实现状态。
- [Agent 整体架构](docs/agent架构.md)：模块职责、核心调用链和架构风险。
- [上下文管理设计](docs/上下文管理.md)：上下文预算、历史选择、Token 统计和摘要管理。
- [仓库全局规范](../AGENTS.md)：项目协作与工程约束。

## 环境

从仓库根目录创建并激活 server 环境：

```bash
conda env create -f server/environment.yml
conda activate ai-agent-server
```

本项目的依赖和运行环境独立维护，不与 `book/` 项目共享。执行项目命令时，以 `server/` 为项目工作目录。
