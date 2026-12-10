from pathlib import Path

from huggingface_hub.utils.insecure_hashlib import sha256
from llama_index.core.schema import MetadataMode
from llama_index.readers.docling import DoclingReader

from book.chapter3.rag.document_ingestion.document_parser import parse_document, ChunkType, chunk, \
    generate_node_embeddings, create_embedding_model, SOURCE_FILE
from book.chapter3.rag.document_ingestion.vector_store import normalize_metadata, init_vectory_store

# 稳定的业务文档标识，不使用文件名作为唯一标识
DOC_ID='project-agents'

def calculate_file_hash(file_path:Path) -> str:
    """计算原始文件内容的SHA-256"""
    if not file_path.is_file():
        raise FileNotFoundError(file_path)
    digest = sha256()
    with file_path.open("rb") as file:
        # b""：空字节，b代表：字节 byte ""代表空字符串；b""：empty byte
        # for block in iter(lambda:file.read(1024*1024), b""):
        #     digest.update(block)

        # 这种方式等价于上面注释的代码
        while True:
            block = file.read(1024*1024)
            if not block:
                break
            digest.update(block)
    return digest.hexdigest()


def get_document_records(collection, doc_id:str):
    """
    查询指定文档在Chroma中的所有Node
    """
    return collection.get(
        where={"source_doc_id":doc_id},
        include=['metadatas']
    )

def build_document_nodes(file_path:Path, doc_id:str, source_hash:str, embedding_mode):
    """
    解析文档，切分Node，生成稳定ID和Embedding
    """
    # 1、解析原始PDF
    documents = parse_document(file_path, export_type=DoclingReader.ExportType.JSON)
    # 2、复用现有的结构感知 + 语义切分
    nodes = chunk(documents=documents, chunk_type=ChunkType.MIX, embed_mode=embedding_mode)
    if not nodes:
        raise RuntimeError("文档切分后没有生成有效Node")
    # 3、写入文档级metadata，并生成稳定NodeId
    for index, node in enumerate(nodes):
        node.metadata.update({
            "source_doc_id":doc_id,
            "source_file_name":file_path.name,
            "source_hash":source_hash,
            "source_version":source_hash[:16]
        })
        # 使用实际参与Embedding的文本计算ID
        content = node.get_content(metadata_mode=MetadataMode.EMBED)
        node_id_source = f"{doc_id}:{source_hash}:{index}:{content}"
        node.id_ = sha256(node_id_source.encode("utf-8")).hexdigest()
    # 4、处理Chroma Metadata类型兼容
    normalize_metadata(nodes)
    # 5、生成最终Node Embedding
    generate_node_embeddings(
        nodes=nodes,
        embed_model=embedding_mode
    )
    return nodes

def sync_document(file_path:Path, doc_id:str):
    """
    同步单个文档
    - 内容步变：跳过
    - 内容变化：更新Node和Embedding
    - 清理旧版本 Node
    """
    # 1、计算文档版本
    source_hash = calculate_file_hash(file_path)
    # 2、获取Chroma存储组建
    client, collection, vector_store = init_vectory_store()
    # 3、查询该文档已有记录
    existing = get_document_records(collection, doc_id)
    old_ids = existing['ids'] or []
    old_metadatas = existing['metadatas'] or []
    existing_hashes = {metadata.get("source_hash") for metadata in old_metadatas if metadata}
    # 4、内容没有变化，直接跳过
    if old_ids and existing_hashes == {source_hash}:
        print(f"文档未发生变化，跳过同步：{doc_id}")
        return {
            "status":"unchanged",
            "document_id":doc_id,
            "node_count":len(old_ids)
        }
    # 5、现在内存中完成新版本构建
    embedding_model = create_embedding_model()
    nodes = build_document_nodes(
        file_path=file_path,
        doc_id=doc_id,
        source_hash=source_hash,
        embedding_mode=embedding_model
    )
    new_ids = {node.node_id for node in nodes}
    # 查询向量库中是否存在文档
    current = get_document_records(collection, doc_id)
    # 6、写入新Node，ChromaVectorStore.add使用Node中已有的embedding。不需要再通过VectorStoreIndex重新构建索引
    vector_store.add(nodes=nodes)
    current_ids = current["ids"]
    if not current_ids:
        print(f"文档首次新增同步完成：{doc_id}")
        print(f"新版本Node数量：{len(nodes)}")
        return {
            "status":"inserted",
            "document_id":doc_id,
            "node_count":len(nodes),
            "deleted_count": 0,
            "source_hash":source_hash
        }
    else:
        # 7、清理该文档的旧版本Node
        stale_ids = [node_id for node_id in current_ids if node_id not in new_ids]
        if stale_ids:
            collection.delete(ids=stale_ids)
        print(f"文档更新同步完成：{doc_id}")
        print(f"新版本Node数量：{len(nodes)}")
        print(f"清理旧Node数量：{len(stale_ids)}")
        return {
            "status":"updated",
            "document_id":doc_id,
            "node_count":len(nodes),
            "deleted_count":len(stale_ids),
            "source_hash":source_hash
        }

def delete_document(doc_id:str):
    """
    删除指定文档的全部向量记录
    """
    client, collection, vector_store = init_vectory_store()
    existing = get_document_records(collection, doc_id)
    old_ids = existing["ids"]
    if not old_ids:
        print(f"文档不存在,无需删除：{doc_id}")
        return 0
    collection.delete(ids=old_ids)
    print(f"文档删除完成：{doc_id}")
    print(f"删除 Node 数量：{len(old_ids)}")
    return len(old_ids)

def delete_collection():
    """
    删除整个集合及其集合内的所有数据
    """
    client, collection, vector_store = init_vectory_store()
    client.delete_collection(collection.name)

if __name__=="__main__":
    sync_document(file_path=SOURCE_FILE, doc_id=DOC_ID)
    # delete_document(doc_id=DOC_ID)
    # delete_collection()


