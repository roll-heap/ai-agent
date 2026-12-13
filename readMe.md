# AI Agent 学习与项目仓库

本仓库包含两个独立的 Python 项目，共用 Git 仓库，但分别维护项目配置、依赖和 Conda 环境。

## 项目导航

| 项目 | 内容 | 项目目录 | Conda 环境 | 项目入口 |
|---|---|---|---|---|
| 书籍学习与独立实践 | 《深入理解 AI Agent》知识学习、书籍实验和独立实践 | [book/](book/) | `ai-agent-book` | [book/README.md](book/README.md) |
| 企业级 Agent 服务 | Agent 服务应用、架构和工程实现 | [server/](server/) | `ai-agent-server` | [server/README.md](server/README.md) |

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

## 仓库级文档

- [AGENTS.md](AGENTS.md)：全局协作规范及双项目边界。
- [conda.md](conda.md)：Conda 环境管理通用说明。
- [docs/book-server-context-comparison.md](docs/book-server-context-comparison.md)：仅记录 book 与 server 之间的技术比较。

book 学习进度以 [book/PROJECT_CONTEXT.md](book/PROJECT_CONTEXT.md) 和对应章节专题文档为准；server 项目状态以 [server/PROJECT_CONTEXT.md](server/PROJECT_CONTEXT.md) 及目标分支实际源码为准。
