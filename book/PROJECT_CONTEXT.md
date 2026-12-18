# Book 项目上下文

> 本文件只记录 book/ 独立 Python 项目的背景、学习路线、学习进度和文档索引。企业级 Agent 服务项目的背景、技术栈和实现状态见 learning_companion/PROJECT_CONTEXT.md。

## 一、项目定位

- 项目根目录：book/
- 职责：按照《深入理解 AI Agent》原始知识体系开展知识学习、书籍实验和独立学习实践。
- Python 版本要求：>=3.10，具体以 pyproject.toml 为准。
- 依赖与项目配置：统一维护在 pyproject.toml。
- 书籍目录：https://bojieli.github.io/ai-agent-book/astro/#contents
- 当前学习分支：chapter3；实际学习进度以对应章节专题文档和用户反馈为准。

## 二、项目边界与事实来源

- 书籍知识、实验要求和实验结果以书籍原文及配套资料为准。
- book/ 内的独立实践不自动代表书籍原始实现，也不自动集成到 learning_companion/ 项目。
- 如专题学习需要分析 learning_companion/ 实际源码，必须明确标注为企业级项目实现分析；详细设计和状态归入 learning_companion 项目文档。
- 本项目的依赖、配置和运行环境独立维护，不与 learning_companion 项目共享 Python 环境。
- 根项目的第三方依赖统一在 pyproject.toml 的 [project].dependencies 中声明；在 book/ 目录执行 python -m pip install -e . 安装项目及其依赖。
- chapter3/rag/structure_index/openviking/sdk_practice/ 是独立 SDK 实践子项目，其 pyproject.toml 管理该子项目自身依赖，不纳入 book 根项目依赖。
- 全局协作规范见 [AGENTS.md](../AGENTS.md)。

## 三、学习与实践约定

严格遵循书籍章节顺序，不擅自跳过或调整主线。开始或继续学习前，先核对当前分支的章节进度和对应书籍原文。书籍之外的补充内容明确标注为「扩展知识」。实践前说明技术栈、技术来源和实践类型；由用户负责运行，运行状态以用户反馈为准。

## 四、学习进度

学习进度以对应章节专题文档为准。

| 章节 | 当前状态 | 详细记录 |
|---|---|---|
| 第二章：上下文工程 | 书籍实验 2-10 的配套技术资料已整理；实验要求和结果以书籍原文及实验记录为准 | [上下文管理.md](src/book/chapter2/上下文管理.md) |
| 第三章：用户记忆和知识库 | 主要书籍理论学习已完成：用户记忆系统（含参数化记忆）、RAG 基础（含多模态信息提取）、RAPTOR、GraphRAG、OpenViking、知识增量更新、Agentic RAG、Contextual Retrieval，以及数据集知识提取的因子发现、结构化抽取、聚类与原型分析。Advisor Agent 阶段暂缓；Per-user LoRA 外部仓库深入源码分析未开展，属于扩展研究，不影响理论学习完成状态。书籍理论学习与独立代码实践分别记录，详见第三章入口文档及专题文档 | [用户记忆和知识库.md](src/book/chapter3/用户记忆和知识库.md)，[文档导入实践.md](src/book/chapter3/rag/document_ingestion/文档导入实践.md)，[智能体化RAG总结.md](src/book/chapter3/rag/agentic_rag/智能体化RAG总结.md)，[上下文检索增强总结.md](src/book/chapter3/rag/contextual_retriever/上下文检索增强总结.md)，[OpenViking总结.md](src/book/chapter3/rag/structure_index/OpenViking总结.md) |

## 五、主要文档索引

| 文档 | 职责 |
|---|---|
| [项目结构与 src 布局](项目结构与src布局.md) | Python 项目目录组织、setuptools 包发现、依赖管理、可编辑安装和导入验证 |
| [第二章上下文管理与压缩](src/book/chapter2/上下文管理.md) | 书籍实验 2-10 的技术说明 |
| [第三章学习入口](src/book/chapter3/用户记忆和知识库.md) | 第三章书籍知识路线、学习进度和专题索引 |
| [用户记忆系统](src/book/chapter3/memory/用户记忆系统.md) | 用户记忆知识、书籍实验和实践记录 |
| [RAG 基础](src/book/chapter3/rag/RAG.md) | RAG 原理和检索算法 |
| [检索实践](src/book/chapter3/rag/检索实践.md) | 基础检索独立实践 |
| [文档导入实践](src/book/chapter3/rag/document_ingestion/文档导入实践.md) | 文档解析、向量存储和增量同步扩展实践 |
