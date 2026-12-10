# Contextual Retrieval 独立实践

## 1. 实践目标

本目录验证 Contextual Retrieval 对 Dense Retrieval 召回的影响。它复用项目已有的文档解析、Chunk 切分和 Embedding 实现，只新增全文摘要、相邻 Chunk 上下文增强、独立向量索引及对照评测。

本实践属于书籍主线之外的个人实践，不修改或替换原有 document_ingestion。

## 2. 技术来源

| 环节 | 实现 | 来源 |
|---|---|---|
| PDF 解析 | Docling + LlamaIndex DoclingReader | 复用项目 document_parser.py |
| Chunk 切分 | DoclingNodeParser + HybridChunker + SemanticSplitterNodeParser | 复用项目 document_parser.py |
| Embedding | Ollama Qwen3 Embedding 4B | 复用项目 document_parser.py |
| 向量存储与检索 | Chroma + LlamaIndex VectorStoreIndex | 复用项目已有技术选型，在本目录独立建库 |
| 摘要与上下文前缀 | LangChain ChatOllama | 项目环境已包含 langchain-ollama；模型名称通过环境变量配置 |
| 评测 | Recall@1/3/5、MRR | 本实践实现 |

## 3. 核心流程

1. 调用现有 parse_document() 解析 PDF，输出 Docling JSON。
2. 调用现有 chunk() 执行 MIX 切分，得到 LlamaIndex Nodes。
3. 将解析后的文档内容合并为全文，对全文生成一次摘要。
4. 对每个 Chunk 分别生成上下文前缀，输入为全文摘要、前一个 Chunk、当前 Chunk、后一个 Chunk。
5. 构建两套独立的 Chroma Collection：
   - contextual_baseline：原始 Chunk 文本向量
   - contextual_enhanced：上下文前缀 + 原始 Chunk 文本向量
6. 使用相同 Embedding 模型和 Dense Retriever 检索，对比召回结果。

摘要和 Chunk 前缀按文档内容、模型及 Chunk 标识缓存在 storage/cache 中。重新运行时，已生成的内容可以复用。每个未命中缓存的 Chunk 仍然单独调用一次 LLM。

## 4. 环境配置

项目环境已声明 langchain-ollama、chromadb、LlamaIndex Docling Reader、Ollama Embedding 等依赖。

需要确保 Ollama 服务已启动，并且本机存在可用的对话模型。设置模型名称：

\`\`\`bash
export OLLAMA_BASE_URL=http://localhost:11434
export CONTEXT_LLM_MODEL=<本地已安装的对话模型名称>
\`\`\`

Embedding 模型沿用项目配置：qwen3-embedding:4b。上下文生成使用的 ChatModel 与 Embedding 模型职责不同，不能把 Embedding 模型名填入 CONTEXT_LLM_MODEL。

## 5. 运行方式

在项目根目录执行。

### 5.1 建立索引

\`\`\`bash
python -m book.chapter3.rag.contextual_retriever.main ingest --pdf /path/to/your.pdf
\`\`\`

首次执行会生成文档摘要和各 Chunk 的上下文前缀，然后分别写入两套 Collection。控制台会输出稳定 Chunk ID，可用于人工标注评测数据。

如果 Collection 已存在数据，程序会拒绝重复写入。当前基础实践不自动覆盖或删除已有索引；如需重新入库，确认数据后删除本目录下的 storage/chroma，再执行导入。摘要和前缀缓存位于 storage/cache，删除 Chroma 数据不会清理缓存。

### 5.2 对比检索

\`\`\`bash
python -m book.chapter3.rag.contextual_retriever.main search --query "你的检索问题" --top-k 3
\`\`\`

程序会分别输出原始 Chunk 和增强索引的检索结果。增强索引的向量输入包含前缀，但结果展示使用 Metadata 中保存的原始 Chunk。

### 5.3 评测

编辑 evaluation_cases.json，将示例内容替换为真实查询及人工标注的相关 Chunk ID：

\`\`\`json
[
  {
    "query": "一个具体问题",
    "relevant_chunk_ids": [
      "从 ingest 输出中复制的真实 Chunk ID"
    ]
  }
]
\`\`\`

执行：

\`\`\`bash
python -m book.chapter3.rag.contextual_retriever.main evaluate --cases book/chapter3/rag/contextual_retriever/evaluation_cases.json
\`\`\`

评测输出两套索引的 Recall@1、Recall@3、Recall@5、MRR 及增强前后的指标差值。相关 Chunk 必须由人工根据原文标注，不能把模型生成的上下文前缀当作相关性标注依据。

## 6. 关键实现边界

- 文档解析、切分、Embedding 模型创建和批量向量生成直接导入现有 document_ingestion 模块，不复制其实现。
- Chroma 数据存储在本目录的 storage/chroma，不与原有 agent_knowledge Collection 混用。
- 全文摘要只生成一次；每个 Chunk 的上下文前缀单独生成，提示词同时提供摘要和前后相邻 Chunk。
- 基线组与增强组使用同一批原始 Chunk、同一 Embedding 模型、同一 Dense 检索方式，避免混入 BM25、Hybrid 或 Reranker。
- 检索命中后返回原始 Chunk 文本；增强前缀只服务于索引阶段的向量表示。
- 当前实现按顺序生成前缀，未引入并发；未命中缓存时，LLM 调用次数约为 1 次全文摘要 + Chunk 数量。
- 该实践未实现生产级并发、任务队列、增量更新和多文档索引管理。

## 7. 当前验证状态

代码已提交到仓库，尚未由用户在本地运行验证。模型名称、Ollama 服务和 PDF 文件路径需要按本地环境配置。
