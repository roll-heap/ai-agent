# AI Agent 学习与项目仓库

本仓库包含两个相互独立的项目：书籍学习项目和 AI 学习伙伴（AI Learning Partner）应用项目。两个项目分别维护自己的配置、依赖和运行环境。

## 项目导航

| 项目 | 内容 | 项目目录 | 环境 | 项目入口 |
|---|---|---|---|---|
| 书籍学习与独立实践 | 《深入理解 AI Agent》知识学习、书籍实验和独立实践 | [book/](book/) | 独立维护 | [book/README.md](book/README.md) |
| AI 学习伙伴（AI Learning Partner）| 个人知识资产驱动的学习管理、知识管理、深度阅读、教学互动、实践指导和学习记忆 | [learning_companion/](learning_companion/) | 独立维护 | [learning_companion/README.md](learning_companion/README.md) |

## 企业级落地工程约定

`learning_companion/` 是本仓库唯一有效的企业级落地工程。根目录 `server/` 已作废并保留为历史遗留目录，不再继续开发或维护；其中的代码和文档不代表 `learning_companion/` 的架构与实现状态。

## 环境与依赖

两个项目的依赖、配置和运行环境相互独立。执行命令前，先确认当前项目目录及其环境配置；不要跨项目混用依赖。

`learning_companion/` 的依赖和运行方式以该目录下的项目配置及 README 为准。尚未确定的环境配置不在仓库总览中预设。

## 仓库级文档

- [AGENTS.md](AGENTS.md)：全局协作规范、项目边界和工程约束。
- [conda.md](conda.md)：Conda 环境管理通用命令参考。

## 项目事实依据

- book 学习进度以 [book/PROJECT_CONTEXT.md](book/PROJECT_CONTEXT.md) 和对应章节专题文档为准。
- AI 学习伙伴（AI Learning Partner）的产品架构、技术决策和实现状态以 [learning_companion/PROJECT_CONTEXT.md](learning_companion/PROJECT_CONTEXT.md)、相关设计文档及目标分支实际源码为准。
