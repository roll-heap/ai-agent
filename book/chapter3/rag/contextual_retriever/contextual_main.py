from pathlib import Path

import chromadb
import copy
import json
import os
from huggingface_hub.utils.insecure_hashlib import sha256
from llama_index.core import StorageContext, VectorStoreIndex
from llama_index.core.schema import TextNode
from llama_index.core.vector_stores import MetadataFilters, MetadataFilter, FilterOperator
from llama_index.readers.docling import DoclingReader
from llama_index.vector_stores.chroma import ChromaVectorStore

from book.chapter3.rag.contextual_retriever.contextualizer import Contextualizer
from book.chapter3.rag.document_ingestion.document_parser import create_embedding_model, parse_document, chunk, \
    ChunkType
from book.chapter3.rag.document_ingestion.document_sync import get_document_records

BASE_DIR = Path(__file__).resolve().parent

CHROMA_DIR = BASE_DIR / "storage" / "chroma"
CACHE_PATH = BASE_DIR / "storage" / "context_cache.json"

SOURCE_FILE = BASE_DIR / "documents" / "AGENTS.pdf"


BASELINE_COLLECTION = "contextual_baseline"
CONTEXTUAL_COLLECTION = "contextual_enhanced"
TOP_K = 3


def normalize_metadata(metadata: dict) -> dict:
    """
    Chroma Metadata 只接受标量类型。
    复用 document_ingestion 中的处理原则：
    删除 doc_items，将 list/dict 转换为 JSON 字符串。
    """
    metadata = copy.deepcopy(metadata)
    metadata.pop("doc_items", None)
    for key, value in list(metadata.items()):
        if isinstance(value, (list, dict)):
            metadata[key] = json.dumps(value, ensure_ascii=False, default=str, )
    return metadata


def create_contextualizer() -> Contextualizer:
    return Contextualizer(
        model=os.getenv("MODEL_NAME"),
        api_key=os.getenv("API_KEY"),
        base_url=os.getenv("BASE_URL"),
        cache_path=CACHE_PATH
    )

def build_index_nodes(source_nodes: list, contexts: list[str], doc_id: str, source_hash: str) -> list[TextNode]:
    """
    将原始node转换为可独立入库的TextNode
    baseline: text=原始Chunk
    contextual:text=上下文前缀+原始chunk
    两种索引都保留 original_text，检索结果可以还原为原始内容
    """
    result = []
    for index, (source_node, context) in enumerate(zip(source_nodes, contexts)):
        indexed_text = f"{context}\n\n{source_node.text}" if context else source_node.text
        metadata = copy.deepcopy(source_node.metadata)
        metadata.update({
            "source_doc_id": doc_id,
            "source_file_name": SOURCE_FILE.name,
            "chunk_index": index,
            "original_text": source_node.text,
            "context_prefix": context,
            "source_hash": source_hash,
            "source_version": source_hash[:16]
        })
        node_id_source = f"{doc_id}:{source_hash}:{index}:{source_node.text}"
        source_node.id_ = sha256(node_id_source.encode("utf-8")).hexdigest()
        metadata = normalize_metadata(metadata)
        node = TextNode(id=source_node.node_id, text=indexed_text, metadata=metadata)
        result.append(node)
    return result


def init_collections():
    CHROMA_DIR.mkdir(parents=True, exist_ok=True)
    client = chromadb.PersistentClient(path=str(CHROMA_DIR))
    collection = client.get_or_create_collection(
        name=CONTEXTUAL_COLLECTION,
        metadata={"hnsw:space": "cosine"}
    )
    # 将chroma接入LlamaIndex
    vector_store = ChromaVectorStore(chroma_collection=collection)
    return client, collection, vector_store


def generate_node_embeddings(nodes: list[TextNode], embedding_model):
    """
    生成Embedding并写入指定Chroma Collection
    """
    texts = [node.text for node in nodes]
    embeddings = embedding_model.get_text_embedding_batch(
        texts=texts,
        show_progress=True
    )
    if len(embeddings) != len(nodes):
        raise RuntimeError(f"Embedding 数量不匹配：Node={len(nodes)}, Embedding={len(embeddings)}")
    for node, embedding in zip(nodes, embeddings):
        node.embedding = embedding

    # vector_store = ChromaVectorStore(chroma_collection=collection)
    # storage_context = StorageContext.from_defaults(vector_store=vector_store)
    # VectorStoreIndex(
    #     nodes=nodes,
    #     storage_context=storage_context,
    #     embed_model=embedding_model,
    #     show_progress=True
    # )
    # if collection.count() != len(nodes):
    #     raise RuntimeError(f"Chroma 入库数量异常：预期={len(nodes)}, 实际={collection.count()}")


def build_indexes(source_file:Path, doc_id:str):
    """
    构建索引
    """
    if not source_file.is_file():
        raise FileNotFoundError(source_file)
    # 初始化组件
    client, collection, vector_store = init_collections()

    # 计算文件Hash值
    def calculate_file_hash(source_path: Path) -> str:
        digest = sha256()
        with source_path.open("rb") as file:
            while True:
                file_block = file.read(1024 * 1024)
                if not file_block:
                    break
                digest.update(file_block)
        return digest.hexdigest()

    doc_hash = calculate_file_hash(SOURCE_FILE)

    # 幂等校验
    records = get_document_records(collection, doc_id)
    ids = records["ids"] or []
    records_metatdatas = records["metadatas"] or []
    records_source_hash = {metadata["source_hash"] for metadata in records_metatdatas if metadata}
    if ids and {doc_hash} == records_source_hash:
        print(f"文档未发生变化，跳过同步：{doc_id}")
        return {
            "status": "unchanged",
            "document_id": doc_id,
            "node_count": len(ids)
        }
    # 创建embedding_model
    embedding_model = create_embedding_model()
    documents = parse_document(source_file=source_file, export_type=DoclingReader.ExportType.JSON)
    source_nodes = chunk(documents=documents, chunk_type=ChunkType.MIX, embed_mode=embedding_model)
    if not source_nodes:
        raise RuntimeError("文档切分后没有生成有效Node")

    contextualizer = create_contextualizer()
    contexts = contextualizer.generate_contexts(source_nodes, doc_hash=doc_hash)
    # 写入文档级metadata，并生成稳定NodeId
    contextual_nodes = build_index_nodes(source_nodes, contexts, doc_id=doc_id, source_hash=doc_hash)
    new_ids = {node.node_id for node in contextual_nodes}
    # 构建 Contextual 索引
    generate_node_embeddings(contextual_nodes, embedding_model)
    # 查询向量库中是否存在文档，判断是新增还是修改
    # 6、写入新Node，ChromaVectorStore.add使用Node中已有的embedding。不需要再通过VectorStoreIndex重新构建索引
    vector_store.add(nodes=contextual_nodes)
    if not ids:
        print(f"文档首次新增同步完成：{doc_id}")
        print(f"新版本Node数量：{len(contextual_nodes)}")
        return {
            "status": "inserted",
            "document_id": doc_id,
            "node_count": len(contextual_nodes),
            "deleted_count": 0,
            "source_hash": doc_hash
        }
    # 7、清理该文档的旧版本Node
    stale_ids = [node_id for node_id in ids if node_id not in new_ids]
    if stale_ids:
        collection.delete(ids=stale_ids)
    print(f"文档更新同步完成：{doc_id}")
    print(f"新版本Node数量：{len(contextual_nodes)}")
    print(f"清理旧Node数量：{len(stale_ids)}")
    return {
        "status": "updated",
        "document_id": doc_id,
        "node_count": len(contextual_nodes),
        "deleted_count": len(stale_ids),
        "source_hash": doc_hash
    }


def load_index(collection_name: str):
    """
    从已有 Chroma Collection 恢复索引。
    """
    client, collection, vector_store = init_collections()
    collection = client.get_collection(name=collection_name)
    if collection.count() == 0:
        raise RuntimeError(f"Collection 为空：{collection_name}")
    vector_store = ChromaVectorStore(chroma_collection=collection)
    embedding_model = create_embedding_model()
    index = VectorStoreIndex.from_vector_store(
        vector_store=vector_store,
        embed_model=embedding_model,
    )
    return index


def search(query: str):
    index = load_index(CONTEXTUAL_COLLECTION)
    # 原数据过滤：只检索当前来源文件
    filters = MetadataFilters(filters=[
        MetadataFilter(
            key="source_file_name",
            value=SOURCE_FILE.name,
            operator=FilterOperator.EQ
        )
    ])
    retriever = index.as_retriever(similarity_top_k=TOP_K, filters=filters)
    results = retriever.retrieve(query)
    if not results:
        print("没有检索到结果")
        return
    for rank, result in enumerate(results, start=1):
        node = result.node
        # 返回原始 Chunk，而不是增强后的索引文本
        original_text = node.metadata.get("original_text", node.get_content(),)
        print(f"\n排名：{rank}")
        print(f"Chunk ID：{node.node_id}")
        print(f"相似度：{result.score}")
        print(f"上下文前缀：{node.metadata.get('context_prefix', '')}")
        print(f"原始文本：\n{original_text}")


if __name__ == "__main__":
    # 稳定的业务文档标识，不使用文件名作为唯一标识
    DOC_ID = 'project-agents'
    # build_indexes(SOURCE_FILE, doc_id=DOC_ID)

    search("项目协作规范的唯一维护位置是什么？")
