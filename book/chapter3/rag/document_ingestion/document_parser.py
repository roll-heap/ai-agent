import json
from pathlib import Path

from docling_core.transforms.chunker import HybridChunker
from docling_core.transforms.chunker.tokenizer.huggingface import HuggingFaceTokenizer
from llama_index.core.schema import MetadataMode
from llama_index.embeddings.ollama import OllamaEmbedding
from llama_index.node_parser.docling import DoclingNodeParser
from llama_index.readers.docling import DoclingReader
from transformers import AutoTokenizer

from common.utils import AgentUtils

# 与后续 Ollama Qwen3-Embedding-4B 对应的 Tokenizer
EMBEDDING_TOKENIZER='Qwen/Qwen3-Embedding-4B'
EMBEDDING_MODE='qwen3-embedding:4b'
OLLAMA_BASE_URL="http://localhost:11434"
# 本次实践设置的单个 Chunk Token 上限
MAX_tokenS=800
# PDF文件
SOURCE_FILE=Path(__file__).parent/'documents'/'AGENTS.pdf'

def create_node_parser() -> DoclingNodeParser:
    """
    创建 Docling 结构化节点解析器
    """
    # 加载 Embedding 模型对应的Tokenizer
    cache_dir = AgentUtils.get_project_root('ai-agent') / "cache" / "hugging_face_cache" / "Qwen/Qwen3-Embedding-4B"
    cache_dir.mkdir(parents=True, exist_ok=True)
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
    # 创建结构感知切分器
    chunker = HybridChunker(
        tokenizer=tokenizer,
        merge_peers=True    # HybridChunker 在结构切分后，可以合并相邻且层级相同的片段，避免产生过多过小的 Chunk，同时仍然受到 Token 上限约束。
    )
    return DoclingNodeParser(chunker=chunker)


def parse_document(source_file:Path):
    """
    使用Docling解析文档，并生成LlamaIndex Nodes
    """
    if not source_file.is_file():
        raise FileNotFoundError(f'文件不存在:{source_file}')
    # 1、使用Docling解析PDF，输出原生json
    reader = DoclingReader(
        export_type=DoclingReader.ExportType.JSON
    )
    documents = reader.load_data(
        file_path = str(source_file)
    )
    if not documents:
        raise RuntimeError(f'文档解析后没有产生Document：{source_file}')
    # 2、创建结构感知节点解析器
    node_parser = create_node_parser()
    # 3、将Docling json转换为LlamaIndex Nodes
    nodes = node_parser.get_nodes_from_documents(documents=documents)
    if not nodes:
        raise RuntimeError(f"文件切分后没有产生Node:{source_file}")
    return documents, nodes


def create_embedding_model() -> OllamaEmbedding:
    """
    创建LlamaIndex Ollama Embedding 模型
    """
    return OllamaEmbedding(model_name=EMBEDDING_MODE, base_url=OLLAMA_BASE_URL)

def generate_node_embeddings(nodes, embed_model: OllamaEmbedding):
    """
    为所有Node生成Embedding向量，并写入Node.embedding
    get_text_embedding()：单条文本向量化。
    get_text_embedding_batch()：批量文本向量化。
    """
    if not nodes:
        raise ValueError('没有可进行 Embedding 的Node')
    # 获取用于Embedding的文本，保留标题上下文
    texts = [node.get_content(metadata_mode=MetadataMode.EMBED) for node in nodes]
    # 批量生成向量
    embeddings = embed_model.get_text_embedding_batch(texts=texts, show_progress=True)
    if len(embeddings) != len(nodes):
        raise RuntimeError(f'Embedding数量不匹配：Node={len(nodes)}, Embedding={len(embeddings)}')
    # 将向量关联到对应 Node
    for node, embedding in zip(nodes, embeddings):
        node.embedding = embedding
    return embeddings

def main():
    # 解析文档
    documents, nodes = parse_document(SOURCE_FILE)
    # 创建 Embedding 模型
    embedding_model = create_embedding_model()
    # 批量生成Node向量
    embeddings = generate_node_embeddings(nodes=nodes, embed_model=embedding_model)
    # 6、验证向量结果
    print("\n========== Embedding 结果 ==========")
    print(f"Node数量：{len(nodes)}")
    print(f"Embedding数量：{len(embeddings)}")

    for index, (node, embedding) in enumerate(zip(nodes, embeddings), start=1):
        print(f"\nNode #{index}")
        print(f"Node ID：{node.node_id}")
        print(f"向量维度：{len(embedding)}")
        print(f"向量前5个值：{embedding[:5]}")

    # print("文档解析结构：")
    # print(f"document数量：{len(documents)}")
    # print(f'Node数量：{len(nodes)}')
    # for index, node in enumerate(nodes, start=1):
        # print(f"node编号 #{index}")
        # print(f"Node ID:{node.node_id}")
        # print(f"文本字符数：{len(node.get_content())}")
        # print(f'文本内容：\n{node.text}')
        # print(f"原数据:\n {json.dumps(node.metadata, ensure_ascii=False, indent=2, default=str)}")
        # print(f"\n========== Node #{index} ==========")
        #
        # # Node 原始正文
        # print("\n【node.text】")
        # print(node.text)
        #
        # # 当前 Node 的标题元数据
        # print("\n【headings】")
        # print(node.metadata.get("headings"))
        #
        # # LlamaIndex 为 Embedding 准备的文本,判断标题是否加入Embedding,经验证，标题也进入Embedding了
        # print("\n【Embedding 内容】")
        # print(node.get_content(metadata_mode=MetadataMode.EMBED))
        #
        # print("\n【交给LLM的问题是否也包含标题上下文】")
        # print(node.get_content(metadata_mode=MetadataMode.LLM))


if __name__=="__main__":
    main()