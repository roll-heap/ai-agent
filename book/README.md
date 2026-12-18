# Book 项目

本目录是独立的书籍学习与实践 Python 项目，按照《深入理解 AI Agent》的原始知识体系开展学习、书籍实验和独立实践。

## 项目资料

- [PROJECT_CONTEXT.md](PROJECT_CONTEXT.md)：项目背景、学习进度和专题文档索引。
- [项目结构与 src 布局](项目结构与src布局.md)：Python 项目目录组织、setuptools 包发现、依赖管理、可编辑安装和导入验证。
- [第三章学习入口](src/book/chapter3/用户记忆和知识库.md)：当前第三章知识路线、学习进度和专题索引。
- [第二章上下文管理与压缩](src/book/chapter2/上下文管理.md)：书籍实验 2-10 的技术说明。
- [仓库全局规范](../AGENTS.md)：学习、实践和协作约束。

## 环境与安装

本项目使用 pyproject.toml 统一维护项目元数据、Python 版本要求和第三方依赖，不再维护 Conda environment.yml。

确保当前已进入 book/ 目录，并使用目标 Python 环境执行：

```bash
python -m pip install -e .
```

该命令会将 book 项目以可编辑方式安装，并安装 [project] 中 dependencies 声明的直接依赖及其传递依赖。项目源码修改后通常不需要重新安装。

验证安装：

```bash
python -c "import book; print(book.__file__)"
python -m pip show book
```

注意：该命令不会创建或激活虚拟环境。执行前应先选择并激活正确的 Python 环境。openviking/sdk_practice/ 是独立 SDK 实践目录，其依赖仍由该目录自己的 pyproject.toml 管理，不属于本项目根依赖集合。

本项目的依赖和运行环境独立维护，不与 learning_companion/ 项目共享。执行项目命令时，以 book/ 为项目工作目录。
