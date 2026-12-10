from __future__ import annotations

import copy
from pathlib import Path
from typing import Sequence

import chromadb
from llama_index.core import StorageContext, VectorStoreIndex
from llama_index.core.schema import BaseNode, MetadataMode
from llama_index.vector_stores.chroma import ChromaVectorStore

from book.chapter3.rag.document_ingestion.document_parser import (
    create_embedding_model,
    generate_node_embeddings,
)
from book.chapter3.rag.document_ingestion.vector_store import normalize_metadata

BASE_DIR = Path(__file__).parent
CHROMA_DIR = BASE_DIR / "storage" / "chroma"
BASELINE_COLLECTION = "contextual_baseline"
CONTEXTUAL_COLLECTION = "contextual_enhanced"
TOP_K = 3


def _get_collection(collection_name: str):
    CHROMA_DIR.mkdir(parents=True, exist_ok=True)
    client = chromadb.PersistentClient(path=str(CHROMA_DIR))
    collection = client.get_or_create_collection(
        name=collection_name,
        metadata={"hnsw:space": "cosine"},
    )
    return client, collection, ChromaVectorStore(chroma_collection=collection)


def _prepare_nodes(
    source_nodes: Sequence[BaseNode],
    prefixes: Sequence[str] | None,
) -> list[BaseNode]:
    if prefixes is not None and len(source_nodes) != len(prefixes):
        raise ValueError("Chunk 数量与上下文前缀数量不一致")

    prepared_nodes: list[BaseNode] = []
    for index, source_node in enumerate(source_nodes):
        node = copy.deepcopy(source_node)
        original_text = source_node.get_content(metadata_mode=MetadataMode.NONE)
        if not original_text.strip():
            continue

        node.metadata["original_text"] = original_text
        node.excluded_embed_metadata_keys = list(
            set(node.excluded_embed_metadata_keys + ["original_text"])
        )

        if prefixes is not None:
            prefix = prefixes[index].strip()
            if not prefix:
                raise ValueError(f"第 {index + 1} 个 Chunk 的上下文前缀为空")
            node.set_content(f"{prefix}\n\n{original_text}")
            node.metadata["context_prefix"] = prefix
            node.excluded_embed_metadata_keys = list(
                set(node.excluded_embed_metadata_keys + ["context_prefix"])
            )
        else:
            node.set_content(original_text)

        prepared_nodes.append(node)

    if not prepared_nodes:
        raise RuntimeError("没有可入库的有效 Node")
    return prepared_nodes


def _ingest_collection(
    collection_name: str,
    source_nodes: Sequence[BaseNode],
    prefixes: Sequence[str] | None,
    embedding_model,
) -> int:
    _, collection, vector_store = _get_collection(collection_name)
    if collection.count() > 0:
        raise RuntimeError(
            f"Collection {collection_name} 已有 {collection.count()} 条记录；"
            "为避免重复入库，请清理本实践自己的 storage/chroma 后再重新入库。"
        )

    nodes = _prepare_nodes(source_nodes, prefixes)
    normalize_metadata(nodes)
    generate_node_embeddings(nodes=nodes, embed_model=embedding_model)

    storage_context = StorageContext.from_defaults(vector_store=vector_store)
    VectorStoreIndex(
        nodes=nodes,
        storage_context=storage_context,
        embed_model=embedding_model,
        show_progress=True,
    )

    count = collection.count()
    if count != len(nodes):
        raise RuntimeError(
            f"Collection {collection_name} 入库数量不一致："
            f"Node={len(nodes)}，Collection={count}"
        )
    return count


def ingest_indexes(
    source_nodes: Sequence[BaseNode],
    prefixes: Sequence[str],
) -> tuple[int, int]:
    """分别建立原始 Chunk 基线索引和上下文增强索引。"""
    if not source_nodes:
        raise ValueError("没有可入库的原始 Chunk")
    if len(source_nodes) != len(prefixes):
        raise ValueError("Chunk 数量与上下文前缀数量不一致")

    embedding_model = create_embedding_model()
    baseline_count = _ingest_collection(
        BASELINE_COLLECTION, source_nodes, None, embedding_model
    )
    contextual_count = _ingest_collection(
        CONTEXTUAL_COLLECTION, source_nodes, prefixes, embedding_model
    )
    return baseline_count, contextual_count


def search(query: str, collection_name: str, top_k: int = TOP_K):
    if not query or not query.strip():
        raise ValueError("检索问题不能为空")
    if top_k <= 0:
        raise ValueError("top_k 必须大于 0")
    if collection_name not in {BASELINE_COLLECTION, CONTEXTUAL_COLLECTION}:
        raise ValueError(f"不支持的 Collection：{collection_name}")

    _, collection, vector_store = _get_collection(collection_name)
    if collection.count() == 0:
        raise RuntimeError(f"Collection {collection_name} 为空，请先执行文档入库")

    embedding_model = create_embedding_model()
    index = VectorStoreIndex.from_vector_store(
        vector_store=vector_store,
        embed_model=embedding_model,
    )
    retriever = index.as_retriever(similarity_top_k=top_k)
    return retriever.retrieve(query)


def display_results(results, title: str) -> None:
    print(f"\n========== {title} ==========")
    if not results:
        print("没有检索到结果")
        return

    for rank, result in enumerate(results, start=1):
        node = result.node
        original_text = node.metadata.get("original_text", node.get_content())
        print(f"\n排名：{rank}")
        print(f"Chunk ID：{node.node_id}")
        print(f"相似度：{result.score}")
        print(f"上下文前缀：{node.metadata.get('context_prefix', '（基线索引）')}")
        print(f"原始 Chunk：\n{original_text}")
