# Python 项目结构与 src 布局

本文记录在 book 和 learning_companion 中采用 Python src 布局的过程，说明目录职责、包发现配置、依赖管理、可编辑安装和导入验证。两个项目独立维护，本文只解释共同使用的 Python 打包机制，不代表两个项目共享依赖或运行环境。

## 一、为什么采用 src 布局

Python 项目常见的源码组织方式有两种：

- **扁平布局**：Python 包直接放在项目根目录。
- **src 布局**：项目根目录下设置 src/，Python 包放在 src/ 内。

本项目采用 src 布局，将可安装的 Python 包与项目配置、文档、测试等文件分开。例如：

```text
book/
├── pyproject.toml
└── src/
    └── book/
        ├── __init__.py
        ├── chapter2/
        ├── chapter3/
        └── utils/
```

这里需要区分三个概念：

- 项目根目录：book/，存放项目配置和其他项目文件。
- 源码目录：src/，用于集中放置 Python 包源码。
- Python 包目录：src/book，包名为 book。

src 本身只是源码目录，不是 Python 包名；真正导入的包是 book。

## 二、目录是如何创建的

src/ 和包目录通常由开发者通过 IDE、命令行或项目模板创建，不是 setuptools 根据 pyproject.toml 自动创建的。

以当前目录结构为例：

1. 创建项目根目录。
2. 在项目根目录下创建 src/。
3. 在 src/ 下创建项目 Python 包目录，例如 src/book。
4. 在包目录及需要作为子包的目录中按项目约定放置 __init__.py。
5. 在项目根目录配置 pyproject.toml，告诉构建工具从 src/ 中发现 Python 包。

也可以使用命令行创建基本目录：

```bash
mkdir -p src/book
```

目录创建方式不影响 Python 包的基本机制。

## 三、pyproject.toml 如何配置包发现和依赖

book 项目使用 setuptools，并通过包发现配置从 src 目录查找包。项目元数据、Python 版本要求和第三方依赖也统一维护在根目录的 pyproject.toml 中。

关键配置如下：

```toml
[build-system]
requires = ["setuptools>=68"]
build-backend = "setuptools.build_meta"

[project]
name = "book"
version = "0.1.0"
description = "AI Agent book learning and practice"
requires-python = ">=3.10"
dependencies = [
    "openai",
    "langchain",
    "langchain-core",
    "langchain-openai",
    "llama-index-core",
    "llama-index-readers-docling",
    "llama-index-embeddings-ollama",
    "llama-index-node-parser-docling",
    "llama-index-vector-stores-chroma",
    "docling-core",
    "chromadb",
    "ollama",
    "rank-bm25",
    "numpy",
    "torch",
    "transformers",
    "huggingface-hub",
    "sentence-transformers",
    "scikit-learn",
    "umap-learn",
    "mem0ai",
    "memobase",
    "pydantic",
    "PyYAML",
    "httpx",
]

[tool.setuptools.packages.find]
where = ["src"]
```

### 配置含义

- [build-system]：声明构建所需的工具及构建后端。
- [project]：声明项目元数据、Python 版本要求和运行依赖。
- [project].dependencies：声明 book 根项目运行所需的第三方直接依赖。pip 安装时也会解析并安装这些依赖所需要的传递依赖。
- requires-python：声明项目支持的最低 Python 版本；当前配置为 3.10。
- [tool.setuptools.packages.find]：配置 setuptools 的包自动发现行为。
- where = ["src"]：从项目根目录下的 src/ 开始查找 Python 包。

依赖列表依据当前 book/src 下 Python 源码中的第三方导入整理。标准库和 book 项目内部模块不需要列入 dependencies。当前不固定第三方包版本，后续若发现兼容性问题，再根据实际验证结果增加版本约束。

### 独立子项目

chapter3/rag/structure_index/openviking/sdk_practice/ 是独立 SDK 实践子项目，保留自己的 pyproject.toml 和依赖声明。根项目执行 pip install -e . 时不会读取或安装该子目录 pyproject.toml 中的依赖。

## 四、为什么需要可编辑安装

在 book 项目根目录执行：

```bash
python -m pip install -e .
```

其中：

- python -m pip：使用当前 Python 解释器对应的 pip。
- install：安装项目。
- -e：editable，可编辑安装。
- .：当前目录，即包含 pyproject.toml 的项目根目录。

该命令会将 book 项目以可编辑方式安装到当前 Python 环境，并安装根 pyproject.toml 中 dependencies 声明的直接依赖及其传递依赖。开发过程中修改项目源码通常不需要每次重新构建并安装项目。

注意：该命令不会创建或激活虚拟环境。执行前应先进入 book/ 目录，并确保当前 Python 环境符合项目要求。

## 五、如何验证安装和导入

在 book 项目根目录、选择好目标 Python 环境后执行：

```bash
python -m pip install -e .
python -c "import book; print(book.__file__)"
python -m pip show book
```

如果导入成功，输出路径应指向当前项目的 src/book 包目录。

## 六、PyCharm 中的 Sources Root

**扩展知识**

PyCharm 可以将 src/ 标记为 Sources Root。这样 IDE 能更准确地识别源码根目录，改善代码导航、自动补全和导入解析。

这属于 IDE 的项目识别配置，不是 Python 运行时或 setuptools 安装的必要条件。即使不在 PyCharm 中标记，只要项目打包配置正确，并在对应环境完成安装，Python 仍可正常导入安装的包。

## 七、两个项目的边界

| 项目 | Python 包源码目录 | 项目配置 | 项目边界 |
|---|---|---|---|
| book | src/book | pyproject.toml | 书籍学习、书籍实验和独立实践 |
| learning_companion | ../learning_companion/src/learning_companion | ../learning_companion/pyproject.toml | 唯一有效的企业级落地工程 |

两者可以采用相同的 Python 打包规范，但它们仍是两个独立的 Python 项目，分别安装、管理依赖和运行。不能因此混用项目依赖、环境、配置或实现状态。书籍项目中的实验和代码不代表企业级工程已经实现对应功能。

## 八、总结

1. src/ 是源码组织目录，Python 包位于其下，例如 src/book/。
2. 目录由开发者或项目模板创建，setuptools 不会仅凭 where = ["src"] 自动创建目录。
3. pyproject.toml 的包发现配置告诉 setuptools 从哪里查找 Python 包。
4. 根项目的第三方直接依赖统一在 [project].dependencies 中声明。
5. 在 book/ 目录执行 python -m pip install -e .，即可安装 book 项目及其声明的依赖。
6. 该命令不会创建或激活虚拟环境；OpenViking SDK 实践子项目仍独立管理依赖。
7. PyCharm 的 Sources Root 标记是 IDE 辅助配置，不等同于 Python 包安装。
8. book 与 learning_companion 独立管理，即使采用相同布局也不意味着工程合并。
