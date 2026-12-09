from pathlib import Path

import chromadb
from llama_index.core import VectorStoreIndex, StorageContext
from llama_index.core.vector_stores import MetadataFilters, MetadataFilter, FilterOperator
from llama_index.readers.docling import DoclingReader
from llama_index.vector_stores.chroma import ChromaVectorStore

from book.chapter3.rag.document_ingestion.document_parser import create_embedding_model, parse_document, chunk, \
    ChunkType, generate_node_embeddings

BASE_DIR = Path(__file__).parent
SOURCE_FILE = BASE_DIR / 'documents'/'AGENTS.pdf'
# Chroma 本地持久化目录
CHROMA_DIR=BASE_DIR/'storage'/'chroma'
# Chroma Collection名称
COLLECTION_NAME="agent_knowledge"
# 检索返回数量
TOP_K=3

def init_vectory_store():
    """
    初始化 Chroma 持久化客户端和向量存储
    """
    CHROMA_DIR.mkdir(parents=True, exist_ok=True)
    # PersistentClient 会将数据持久化到本地目录
    client = chromadb.PersistentClient(path=str(CHROMA_DIR))
    # 使用余弦距离
    collection = client.get_or_create_collection(name=COLLECTION_NAME, metadata={"hnsw:space":"cosine"})
    # 将chroma接入LlamaIndex
    vector_store = ChromaVectorStore(chroma_collection=collection)
    return client, collection, vector_store

def normalize_metadata(nodes):
    """
    规范化 Node Metadata，使其满足 Chroma 的标量类型要求。

    doc_items：不写入 Chroma Metadata
    其他复杂字段：序列化为 JSON 字符串
    """
    import json
    for node in nodes:
        node.metadata.pop("doc_items", None)
        for key, value in list(node.metadata.items()):
            if isinstance(value, (list, dict)):
                node.metadata[key] = json.dumps(value, ensure_ascii=False, default=str)

def ingest_document():
    """
    完整入库流程：
    PDF -> Document -> Node -> Embedding -> Chroma
    """
    if not SOURCE_FILE.is_file():
        raise FileNotFoundError(SOURCE_FILE)
    client, collection, vector_store = init_vectory_store()
    # 避免重复执行产生重复记录，此时不考虑更新和删除
    if collection.count() > 0:
        raise RuntimeError(f"Collection已存在数据，当前记录数：{collection.count()},请先确认是否需要使用新的 Collection。")
    # 1、创建Embedding模型
    embedding_model = create_embedding_model()
    # 2、文档解析
    documents = parse_document(SOURCE_FILE, export_type=DoclingReader.ExportType.JSON)
    # 3、结构感知 + 语义切分
    nodes = chunk(documents=documents, chunk_type=ChunkType.MIX, embed_mode=embedding_model)
    if not nodes:
        raise RuntimeError('没有生成有效Node')
    # 4、增加本次入库的来源标识，保留Docling原有标题，页码等原数据
    for node in nodes:
        node.metadata['source_file_name']=SOURCE_FILE.name

    # 规范化 Metadata，兼容 Chroma
    normalize_metadata(nodes)

    # 5、生成Embedding 复用前面已经完成的Embedding实现
    embeddings = generate_node_embeddings(nodes=nodes, embed_model=embedding_model)
    # 6、创建StorageContext
    storage_context = StorageContext.from_defaults(vector_store=vector_store)
    # 7、创建VectorStoreIndex,Node已有embedding，正常情况下不需要重新计算
    VectorStoreIndex(nodes=nodes, storage_context=storage_context, embed_model=embedding_model, show_progress=True)
    # 8、检查存储结果
    count = collection.count()
    print("\n========== 入库结果 ==========")
    print(f"Node 数量：{len(nodes)}")
    print(f"Embedding 数量：{len(embeddings)}")
    print(f"Chroma 记录数量：{count}")

    if count != len(nodes):
        raise RuntimeError("入库数量与 Node 数量不一致")

    # 检查一条实际记录
    sample = collection.get(
        limit=1,
        include=["documents", "metadatas"]
    )

    print("\n========== 存储记录示例 ==========")
    print(f"ID：{sample['ids'][0]}")
    print(f"文本：{sample['documents'][0][:200]}")
    print(f"元数据：{sample['metadatas'][0]}")
    print("\n入库完成")


# ==================== 加载已有索引 ====================
def load_index():
    """
    从已有chroma collection恢复索引，不重新解析PDF,也不重新生成文档向量
    """
    client, collection, vector_store = init_vectory_store()
    if collection.count() == 0:
        raise RuntimeError("collection为空，请先执行入库")
    # c创建查询Embedding模型
    embedding_model = create_embedding_model()
    # 从已有向量存储恢复索引
    index = VectorStoreIndex.from_vector_store(vector_store=vector_store, embed_model=embedding_model)
    return index

# ==================== 向量检索 ====================
def search(query: str):
    """
    根据用户问题进行向量检索
    """
    if not query or not query.strip():
        raise ValueError('检索问题不能为空')
    index = load_index()
    # 原数据过滤：只检索当前来源文件
    filters = MetadataFilters(filters=[
        MetadataFilter(
            key="source_file_name",
            value=SOURCE_FILE.name,
            operator=FilterOperator.EQ
        )
    ])
    # 创建Retriever
    retriever = index.as_retriever(
        similarity_top_k=TOP_K,
        filters=filters
    )
    # 执行检索
    results = retriever.retrieve(query)
    print('===============检索结果===============')
    for i, result in enumerate(results, start=1):
        node = result.node
        print(f"\n结果 #{i}")
        print(f"Node ID：{node.node_id}")
        print(f"相似度：{result.score}")
        print(f"元数据：{node.metadata}")
        print(f"文本：\n{node.get_content()}")
    if not results:
        print("没有检索到相关内容")
    return results

if __name__=='__main__':
    # ingest_document()

    search("项目协作规范的唯一维护位置是什么？")



