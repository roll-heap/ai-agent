# Python 项目结构与 src 布局

本文记录在 `book` 和 `learning_companion` 中采用 Python `src` 布局的过程，说明目录职责、包发现配置、可编辑安装和导入验证。两个项目独立维护，本文只解释共同使用的 Python 打包机制，不代表两个项目共享依赖或运行环境。

## 一、为什么采用 src 布局

Python 项目常见的源码组织方式有两种：

- **扁平布局**：Python 包直接放在项目根目录。
- **src 布局**：项目根目录下设置 `src/`，Python 包放在 `src/` 内。

本项目采用 src 布局，将可安装的 Python 包与项目配置、文档、测试等文件分开。例如：

```text
book/
├── pyproject.toml
├── environment.yml
└── src/
    └── book/
        ├── __init__.py
        ├── chapter2/
        ├── chapter3/
        └── utils/
```

这里需要区分三个概念：

- 项目根目录：`book/`，存放项目配置和其他项目文件。
- 源码目录：`book/src/`，用于集中放置 Python 包源码。
- Python 包目录：`book/src/book/`，包名为 `book`。

`src` 本身只是源码目录，不是 Python 包名；真正导入的包是 `book`。

## 二、目录是如何创建的

`src/` 和包目录通常由开发者通过 IDE、命令行或项目模板创建，不是 setuptools 根据 `pyproject.toml` 自动创建的。

以当前目录结构为例：

1. 创建项目根目录。
2. 在项目根目录下创建 `src/`。
3. 在 `src/` 下创建项目 Python 包目录，例如 `book/`。
4. 在包目录及需要作为子包的目录中按项目约定放置 `__init__.py`。
5. 在项目根目录配置 `pyproject.toml`，告诉构建工具从 `src/` 中发现 Python 包。

也可以使用命令行创建基本目录：

```bash
mkdir -p src/book
```

目录创建方式不影响 Python 包的基本机制。

## 三、pyproject.toml 如何配置包发现

当前两个项目均使用 setuptools，并通过 `package-dir` 默认约定之外的包发现配置，从 `src` 目录查找包。

### book 项目

`book/pyproject.toml` 中的关键配置：

```toml
[build-system]
requires = ["setuptools>=68"]
build-backend = "setuptools.build_meta"

[tool.setuptools.packages.find]
where = ["src"]

[project]
name = "book"
version = "0.1.0"
description = "AI Agent book learning and practice"
```

### learning_companion 项目

`learning_companion/pyproject.toml` 中同样配置：

```toml
[tool.setuptools.packages.find]
where = ["src"]
```

其项目元数据、Python 版本约束和依赖列表由该项目自己的 `pyproject.toml` 管理。

### 配置含义

`[tool.setuptools.packages.find]` 用于配置 setuptools 的包自动发现行为：

- `where = ["src"]`：从项目根目录下的 `src/` 开始查找 Python 包。
- `[project]`：声明当前可安装项目的元数据，例如发行包名称、版本和描述。
- `[build-system]`：声明构建所需的工具及构建后端。

因此，两个项目虽然都使用 `src` 布局，但它们仍是两个独立的 Python 项目，分别安装、管理依赖和运行。

## 四、为什么需要可编辑安装

在项目根目录执行：

```bash
python -m pip install -e .
```

其中：

- `pip install`：安装当前项目。
- `-e`：editable，可编辑安装。
- `.`：当前目录，即包含 `pyproject.toml` 的项目根目录。

可编辑安装会让当前 Python 环境能够导入该项目源码。开发过程中修改源码通常不需要每次重新构建并安装项目。

注意：可编辑安装不会替代依赖管理，也不会让两个项目自动共享环境。应在对应项目自己的 Python 环境中执行安装命令。

## 五、如何验证安装和导入

在项目根目录、激活对应项目环境后执行：

```bash
python -m pip install -e .
python -c "import book; print(book.__file__)"
```

如果导入成功，输出路径应指向当前项目的 `src/book` 包目录。也可以检查安装信息：

```bash
python -m pip show book
```

对于 `learning_companion`，应在其项目根目录和对应环境中执行安装与验证，并根据实际包名验证导入；不要因为项目发行名称与 Python 包目录名称相似，就跳过对实际源码包名的核对。

## 六、PyCharm 中的 Sources Root

**扩展知识**

PyCharm 可以将 `src/` 标记为 Sources Root。这样 IDE 能更准确地识别源码根目录，改善代码导航、自动补全和导入解析。

这属于 IDE 的项目识别配置，不是 Python 运行时或 setuptools 安装的必要条件。即使不在 PyCharm 中标记，只要项目打包配置正确，并在对应环境完成安装，Python 仍可正常导入安装的包。

## 七、两个项目的边界

| 项目 | Python 包源码目录 | 项目配置 | 项目边界 |
|---|---|---|---|
| `book` | `book/src/book/` | `book/pyproject.toml` | 书籍学习、书籍实验和独立实践 |
| `learning_companion` | `learning_companion/src/learning_companion/` | `learning_companion/pyproject.toml` | 唯一有效的企业级落地工程 |

两者可以采用相同的 Python 打包规范，但不能因此混用项目依赖、环境、配置或实现状态。书籍项目中的实验和代码不代表企业级工程已经实现对应功能。

## 八、总结

1. `src/` 是源码组织目录，Python 包位于其下，例如 `src/book/`。
2. 目录由开发者或项目模板创建，setuptools 不会仅凭 `where = ["src"]` 自动创建目录。
3. `pyproject.toml` 中的包发现配置告诉 setuptools 从哪里查找 Python 包。
4. 在各自项目根目录执行 `python -m pip install -e .`，可将项目以可编辑方式安装到当前 Python 环境。
5. PyCharm 的 Sources Root 标记是 IDE 辅助配置，不等同于 Python 包安装。
6. `book` 与 `learning_companion` 独立管理，即使采用相同布局也不意味着工程合并。
