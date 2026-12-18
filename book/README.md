# Book 项目

本目录是独立的书籍学习与实践 Python 项目，按照《深入理解 AI Agent》的原始知识体系开展学习、书籍实验和独立实践。

## 项目资料

- [PROJECT_CONTEXT.md](PROJECT_CONTEXT.md)：项目背景、学习进度和专题文档索引。
- [项目结构与 src 布局](src/book/项目结构与src布局.md)：Python 项目目录组织、setuptools 包发现、可编辑安装和导入验证。
- [第三章学习入口](src/book/chapter3/用户记忆和知识库.md)：当前第三章知识路线、学习进度和专题索引。
- [第二章上下文管理与压缩](src/book/chapter2/上下文管理.md)：书籍实验 2-10 的技术说明。
- [仓库全局规范](../AGENTS.md)：学习、实践和协作约束。

## 环境

从仓库根目录创建并激活 book 环境：

```bash
conda env create -f book/environment.yml
conda activate ai-agent-book
```

本项目的依赖和运行环境独立维护，不与 `server/` 项目共享。执行项目命令时，以 `book/` 为项目工作目录。
