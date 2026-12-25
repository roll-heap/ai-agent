# Docling HybridChunker 原理

> **专题性质：扩展知识。** 本文用于理解 Docling 的结构感知与 Token-aware 混合切分机制，不属于《深入理解 AI Agent》书籍原文的独立章节，也不代表企业工程中的功能已经实现。
>
> 本文结合 Docling 官方文档、当前 `chapter3` 分支的书籍实践代码，以及知识库方案讨论整理。Docling 版本升级后，具体参数、默认值和内部实现应以对应版本源码为准。

## 一、先建立整体认识

**HybridChunker 是 Docling 提供的文档切分器。它以文档结构为基础，再结合 Tokenizer 对 Chunk 做长度约束和优化。**

它不是简单地每隔固定字符数切一刀，也不是通过 Embedding 计算语义相似度来决定边界。

它要解决的是两个同时存在的问题：

1. **结构完整性：** 尽可能沿着文档本身的结构组织内容，避免把标题、段落、列表、表格等结构随意截断或混在一起。
2. **模型输入长度：** 控制最终 Chunk 的 Token 数量，使其适合后续 Embedding 模型或 LLM 的输入限制。

可以先记住这句话：

**先尊重文档结构，再用 Token 预算调整 Chunk 大小。**

## 二、理解 HybridChunker 之前，需要认识 DoclingDocument

Docling 的文档解析结果不只是一个很长的字符串，而是一个带有结构信息的 `DoclingDocument`。

它可以表达文档中的不同元素，例如：

- 标题与章节标题；
- 普通文本段落；
- 列表及列表项；
- 表格；
- 图片及其描述或相关信息；
- 元素所属的文档层级和来源信息。

这些元素之间存在结构关系。比如一个段落属于某个二级标题，一个表格位于某个章节之下。

因此，Docling 可以在切分时利用这些结构，而不是先把所有内容压平成纯文本，再试图猜测原来的边界。

需要注意：**解析阶段能否识别出某种结构，取决于源文件质量、解析模型和 Docling 的解析结果。** HybridChunker 使用的是解析后已有的结构，不会凭空恢复解析阶段已经丢失的信息。

## 三、HybridChunker 的工作机制

官方文档将 HybridChunker 描述为：在基于文档层级的切分结果上，进一步进行 Token-aware 优化。可以从三个阶段理解。

### 3.1 第一步：基于文档结构建立初始 Chunk

结构切分的基础是 `HierarchicalChunker`。

它根据 `DoclingDocument` 中的文档元素和层级信息组织内容，并关联相应的标题、标题路径、来源等元数据。

例如，假设文档结构如下：

```text
第一章 产品介绍
  1.1 产品定位
    产品定位的正文段落……
    产品特点的正文段落……
  1.2 核心能力
    核心能力的正文段落……
    核心能力的表格……
第二章 系统架构
  2.1 总体架构
    总体架构的正文段落……
```

结构切分会利用这些标题层级和内容元素组织 Chunk。它关注的是“这些内容在原文中属于什么结构”，而不是仅仅看字符数是否达到某个阈值。

这里的结构边界是解析结果中的结构边界，并不意味着每个标题必然单独成为一个最终 Chunk，也不意味着一个章节只能生成一个 Chunk。

### 3.2 第二步：按 Token 预算拆分过大的 Chunk

结构切分产生的某些 Chunk 可能很长，超过 Embedding 模型适合处理的长度。

HybridChunker 使用配置的 Tokenizer 计算 Token 数量。对于超出 Token 预算的 Chunk，会进一步尝试拆分，使结果满足长度限制。

理解这一点：

- Token 不是字符，也不是单词；同一段文本在不同 Tokenizer 下可能得到不同的 Token 数量。
- `max_tokens` 表示 Token 数量预算，不是字符数上限。
- 采用与目标 Embedding 模型匹配的 Tokenizer，可以让切分阶段的长度估算更贴近实际 Embedding 输入。
- 拆分时会尽可能利用文档元素边界；如果单个元素本身就过长，仍可能需要在文本内部继续拆分。

因此，HybridChunker 不是“每满 800 Token 就机械截断”，而是先考虑结构，再在超出预算时进行必要的细分。

### 3.3 第三步：合并满足条件的相邻小 Chunk

完成必要拆分后，HybridChunker 还可以尝试合并相邻的较小 Chunk。

合并不是任意拼接。官方机制要求相邻 Chunk 满足相应的元数据条件，例如具有相同的标题路径，并且合并后仍能放入 Token 预算。

这样可以避免文档被切成大量很短、上下文不足的 Chunk。

参数：

```python
merge_peers=True
```

表示启用这类相邻同级小 Chunk 的合并优化。

**merge_peers 不是 Overlap。** 它不会为了滑动窗口检索而复制前一个 Chunk 的尾部到下一个 Chunk；它是在满足条件时把相邻内容合并为更合适大小的 Chunk。

### 3.4 把三个阶段串起来

```text
DoclingDocument
      |
      v
基于文档层级组织初始 Chunk
      |
      v
检查 Token 数量
      |
      +---- 超出预算 ----> 按结构边界优先进行拆分
      |                         |
      +-------------------------+
      |
      v
合并符合条件的相邻小 Chunk（merge_peers）
      |
      v
输出 Chunk 及其元数据
```

这就是 HybridChunker 中 Hybrid 的含义：**文档结构切分 + Token-aware 拆分与合并优化。**

它与 Dense + BM25 的混合检索没有关系。

## 四、Tokenizer 与关键参数

### 4.1 tokenizer

Tokenizer 决定如何把文本转换为 Token，并统计 Chunk 的 Token 数量。

RAG 场景下，建议尽可能与后续 Embedding 模型使用同一套 Tokenizer。否则，切分器认为 Chunk 没有超限，但 Embedding 模型实际计算时可能得到不同的 Token 数量。

当前书籍实践使用：

```python
EMBEDDING_TOKENIZER = "Qwen/Qwen3-Embedding-4B"

hf_tokenizer = AutoTokenizer.from_pretrained(
    pretrained_model_name_or_path=EMBEDDING_TOKENIZER,
    revision="main",
    cache_dir=cache_dir,
    local_files_only=True
)

tokenizer = HuggingFaceTokenizer(
    tokenizer=hf_tokenizer,
    max_tokens=800
)
```

### 4.2 max_tokens

`max_tokens` 是单个 Chunk 的 Token 预算。

当前书籍实践设置为 800：

```python
MAX_tokenS = 800
```

这个值是当前实验配置，不是 Docling 的通用最佳值，也不是企业项目已经确定的参数。

实际配置需要综合考虑：

- Embedding 模型的最大输入长度；
- 是否需要在 Embedding 输入中附加标题等上下文；
- 文档内容类型和结构；
- 检索粒度与召回效果；
- 下游 LLM 的上下文预算。

还要区分 Embedding 的输入长度与生成模型的上下文长度，它们不是同一个限制。

### 4.3 merge_peers

`merge_peers=True` 表示允许合并相邻且满足条件的较小 Chunk。

开启后，最终 Chunk 数量可能减少，单个 Chunk 的内容可能更完整；但它不会突破 Token 预算，也不是跨章节随意合并。

如果关闭，切分器会保留更多初始切分结果，是否适合需要结合检索效果评估。

### 4.4 其他与表格相关的行为

Docling 的 HybridChunker 还提供表格相关配置，例如：

- `repeat_table_header`：表格被拆分时，是否在后续片段中重复表头；
- `omit_header_on_overflow`：重复表头导致超出 Token 预算时，是否允许在特定情况下省略表头。

这些参数的可用性、默认值和具体行为应以项目实际安装的 Docling Core 版本为准。不能仅凭参数名称推断所有版本的实现完全一致。

## 五、Chunk 不只是 content 字符串

HybridChunker 输出的 Chunk 除了文本，还带有元数据。常见信息包括：

- `doc_items`：组成当前 Chunk 的原始文档元素引用；
- `headings`：当前内容所属的标题路径；
- `origin`：来源文档及页面等定位信息。

这些信息对于 RAG 很重要。

例如，检索到一个 Chunk 后，系统不仅可以返回文本，还可以知道它来自哪份文档、哪个页面，以及它属于哪个章节。

### 5.1 标题上下文与 contextualize

Chunk 本身的正文可能没有包含完整的章节标题，但 Embedding 模型通常需要一定上下文才能更准确地理解内容。

Docling 提供 `contextualize(chunk)`，可以将标题路径等上下文与 Chunk 正文组合成适合下游模型使用的文本。

概念示例：

```text
原始 Chunk 正文：
产品支持多租户隔离和权限控制。

Contextualized 文本：
第一章 产品介绍
  1.2 核心能力
产品支持多租户隔离和权限控制。
```

需要区分：

- Chunk 的正文内容；
- Chunk 携带的结构元数据；
- 为 Embedding 或生成模型构造的上下文化文本。

它们有关联，但不是同一个字段，也不应该未经设计就把所有元数据都拼进持久化正文。

## 六、它与 SemanticSplitter 有什么区别

这是本次知识库方案讨论中最重要的区别。

| 对比维度 | HybridChunker | SemanticSplitter |
|---|---|---|
| 核心依据 | 文档结构 + Token 数量 | 文本语义相似度变化 |
| 主要目标 | 保留结构并控制 Chunk 长度 | 识别语义主题发生变化的位置 |
| 是否需要 Embedding 计算边界 | 不需要通过语义 Embedding 判断边界 | 通常需要计算句子或上下文片段的 Embedding |
| 结构感知 | 直接使用 Docling 文档结构 | 主要处理输入文本及其句子序列 |
| 长度控制 | 通过 Tokenizer 和 Token 预算 | 不是以 HybridChunker 的结构与 Token 优化机制为核心 |
| 适用内容 | 结构化文档元素及其组合 | 适合做语义分析的普通文本 |

可以用一个例子理解：

一份技术文档包含：

- 标题：数据库连接池
- 段落 A：连接池的作用
- 段落 B：连接池的配置参数
- 表格：参数名称及含义
- 代码块：配置示例

HybridChunker 首先利用文档结构和 Token 预算组织内容。SemanticSplitter 则分析普通文本中相邻句子的语义变化，判断哪里更适合切开。

**二者解决的问题不同，不能简单地互相替代。**

## 七、在知识库 RAG 中如何配合

本项目讨论并确认的切分原则是：

```text
Docling 解析
    |
    v
DoclingDocument
    |
    v
HybridChunker
    |
    +---- 结构化 Chunk A
    |          |
    |          +---- 普通文本：允许进入 SemanticSplitter
    |          |
    |          +---- 表格 / 代码 / 图片等：按专门策略处理
    |
    +---- 结构化 Chunk B
    |          |
    |          +---- 普通文本：允许进入 SemanticSplitter
    |          |
    |          +---- 列表：默认尽量保持完整
    |
    v
Chunk 规范化
    |
    v
Embedding 与索引
```

具体约束：

1. HybridChunker 先确定结构边界。
2. SemanticSplitter 只能处理适合语义分析的普通文本。
3. 每个结构化 Chunk 独立进行语义细分，不跨 Chunk 合并。
4. 语义切分不能突破原有标题、章节和文档边界。
5. 语义子 Chunk 继承父 Chunk 的标题路径、来源定位和必要元数据，并保留父子来源关联。
6. 表格、代码、图片等不进入普通文本语义切分器；列表默认尽量保持完整。
7. 语义细分后仍超过长度限制的内容，再由后续长度兜底策略处理。

为什么不直接对整份文档做 SemanticSplitter？

因为如果先把整份文档变成一个长文本，语义切分可能只按语义相似度变化决定边界，无法天然保证切分结果不跨越章节、表格或其他结构边界。先由 HybridChunker 建立结构边界，可以让后续语义切分在明确的范围内工作。

## 八、当前 book 实践代码对应关系

当前代码文件：

`book/src/book/chapter3/rag/document_ingestion/document_parser.py`

结构切分器创建逻辑：

```python
def create_structure_node_parser() -> DoclingNodeParser:
    hf_tokenizer = AutoTokenizer.from_pretrained(
        pretrained_model_name_or_path=EMBEDDING_TOKENIZER,
        revision="main",
        cache_dir=cache_dir,
        local_files_only=True
    )

    tokenizer = HuggingFaceTokenizer(
        tokenizer=hf_tokenizer,
        max_tokens=MAX_tokenS
    )

    chunker = HybridChunker(
        tokenizer=tokenizer,
        merge_peers=True
    )

    return DoclingNodeParser(chunker=chunker)
```

调用链：

```text
parse_document(JSON)
    |
    v
DoclingReader
    |
    v
LlamaIndex Document（承载 Docling JSON）
    |
    v
DoclingNodeParser
    |
    v
HybridChunker
    |
    v
LlamaIndex Nodes
```

这里需要区分组件职责：

- Docling：解析文档并形成结构化文档表示。
- HybridChunker：基于 DoclingDocument 执行结构与 Token-aware 切分。
- DoclingNodeParser：把 Docling 切分结果适配成 LlamaIndex Node。
- LlamaIndex Node：承载后续 Embedding、向量存储和检索需要的文本及元数据。

当前代码中的 800 Token、Qwen3 Tokenizer 和 `merge_peers=True` 是书籍独立实践的配置，不是企业工程的最终参数。

## 九、常见误区

### 误区 1：HybridChunker 就是固定长度切分

不准确。它先利用文档结构建立初始 Chunk，再按 Token 预算做必要拆分和可行的相邻小块合并。固定字符数切分没有利用这些结构信息。

### 误区 2：merge_peers 就是 Chunk Overlap

错误。它表示合并满足条件的相邻小 Chunk，不是滑动窗口重叠。

### 误区 3：HybridChunker 会理解文本语义

不准确。它的核心是文档结构与 Token-aware 优化，不通过语义 Embedding 相似度来决定主题边界。语义判断由 SemanticSplitter 等组件承担。

### 误区 4：设置了 max_tokens，所有输出都绝对不会超限

不能不加条件地这样理解。要考虑实际序列化文本、标题上下文、Tokenizer 是否匹配，以及特定元素无法进一步拆分等情况。最终应检查实际送入 Embedding 模型的文本 Token 数量。

### 误区 5：解析器识别了所有表格和代码，切分器就能保证原样保留

不正确。切分器只能利用解析结果。源文档解析时丢失的结构、换行或缩进，不能指望 HybridChunker 自动恢复。表格、代码等复杂内容还需要结合实际版本和样例验证。

### 误区 6：HybridChunker 的 Hybrid 是混合检索

错误。这里的 Hybrid 指文档层级切分与 Token-aware 优化的组合，不是 Dense Retrieval + BM25。

## 十、学习总结

记住下面四点即可掌握核心：

1. **输入：** Docling 解析得到的结构化 `DoclingDocument`。
2. **基础：** 利用文档元素及标题层级组织初始 Chunk。
3. **优化：** 使用 Tokenizer 和 Token 预算拆分过大的 Chunk，并可合并满足条件的相邻小 Chunk。
4. **输出：** Chunk 文本及标题、来源等元数据，供后续 Embedding 和检索使用。

HybridChunker 负责“按结构组织内容，并让 Chunk 长度适合模型处理”；SemanticSplitter 负责“在允许的文本范围内根据语义变化细分”。两者组合可以兼顾文档结构完整性和语义检索粒度。

## 十一、参考资料

- [Docling 官方文档：Chunking](https://docling-project.github.io/docling/concepts/chunking/)
- [Docling 官方示例：Hybrid Chunking](https://docling-project.github.io/docling/_generated/examples/hybrid_chunking/)
- [Docling Core：HybridChunker 源码](https://github.com/docling-project/docling-core/blob/main/docling_core/transforms/chunker/hybrid_chunker.py)
- [book 当前实践代码：document_parser.py](https://github.com/roll-heap/ai-agent/blob/chapter3/book/src/book/chapter3/rag/document_ingestion/document_parser.py)

> 版本提示：官方在线文档和 main 分支源码可能持续演进。本文用于解释原理；涉及具体 API、默认参数和特殊结构行为时，应回到项目实际安装版本核对。
