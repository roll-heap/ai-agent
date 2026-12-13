# AI Agent 学习与项目仓库

本仓库包含两个独立的 Python 项目，分别维护依赖配置和 Conda 环境。

## 项目导航

| 项目 | 内容 | 项目目录 | Conda 环境 |
|---|---|---|---|
| 书籍学习与独立实践 | 《深入理解 AI Agent》知识学习、书籍实验和独立实践 | [book/](book/) | `ai-agent-book` |
| 企业级 Agent 服务 | Agent 服务应用、架构和工程实现 | [server/](server/) | `ai-agent-server` |

## 环境使用

在仓库根目录执行环境创建命令：

```bash
conda env create -f book/environment.yml
conda env create -f server/environment.yml
```

分别激活对应环境：

```bash
conda activate ai-agent-book
conda activate ai-agent-server
```

两个环境相互独立。执行项目命令前，先确认当前所在项目目录和激活的 Conda 环境；不要将一个项目的依赖安装到另一个项目的环境中。

环境更新时，按实际修改的项目执行对应的 environment 文件更新流程。不要在仓库根目录维护一个覆盖两个项目的统一 Python 环境。

## 仓库级文档

- [AGENTS.md](AGENTS.md)：全局协作规范及双项目边界。
- [PROJECT_CONTEXT.md](PROJECT_CONTEXT.md)：仓库总览、项目职责、环境和文档索引。
- [agent架构.md](agent架构.md)：仅描述 `server` 项目的 Agent 服务架构。
- [conda.md](conda.md)：Conda 环境管理通用说明。

书籍章节学习进度以 `book/` 对应章节专题文档为准；服务端实现状态以目标分支 `server/` 实际源码为准。
