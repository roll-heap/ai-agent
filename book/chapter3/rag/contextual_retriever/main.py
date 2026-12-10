from __future__ import annotations

import argparse
import hashlib
from pathlib import Path

from llama_index.core.schema import MetadataMode
from llama_index.readers.docling import DoclingReader

from book.chapter3.rag.document_ingestion.document_parser import (
    ChunkType,
    chunk,
    create_embedding_model,
    parse_document,
)
from book.chapter3.rag.contextual_retriever.contextualizer import (
    create_chat_model,
    generate_chunk_context,
    summarize_document,
)
from book.chapter3.rag.contextual_retriever.retrieval_evaluation import evaluate
from book.chapter3.rag.contextual_retriever.vector_store import (
    BASELINE_COLLECTION,
    CONTEXTUAL_COLLECTION,
    display_results,
    ingest_indexes,
    search,
)


def _stable_chunk_ids(nodes, doc_id: str, source_file: Path) -> None:
    """为 Chunk 设置稳定 ID，便于人工标注相关 Chunk 并重复评测。"""
    for index, node in enumerate(nodes):
        raw_text = node.get_content(metadata_mode=MetadataMode.NONE)
        stable_id = hashlib.sha256(
            f"{doc_id}:{index}:{raw_text}".encode("utf-8")
        ).hexdigest()
        node.id_ = stable_id
        node.metadata["source_file_name"] = source_file.name
        node.metadata["source_doc_id"] = doc_id
        node.metadata["chunk_index"] = index


def ingest_document(source_file: Path) -> None:
    source_file = source_file.expanduser().resolve()
    if not source_file.is_file():
        raise FileNotFoundError(f"文件不存在：{source_file}")

    # 复用现有导入实现：JSON 用于结构感知切分。
    json_documents = parse_document(
        source_file,
        export_type=DoclingReader.ExportType.JSON,
    )
    if not json_documents:
        raise RuntimeError("Docling 没有解析出有效 JSON Document")

    # MIX 切分内部的语义切分器需要 Embedding 模型，复用现有创建方法。
    embedding_model = create_embedding_model()
    source_nodes = chunk(
        documents=json_documents,
        chunk_type=ChunkType.MIX,
        embed_mode=embedding_model,
    )
    if not source_nodes:
        raise RuntimeError("文档切分后没有生成 Node")

    # 使用现有 Markdown 导入入口获取可读全文，避免把 Docling JSON 结构序列化内容
    # 当作自然语言全文交给摘要模型。
    markdown_documents = parse_document(
        source_file,
        export_type=DoclingReader.ExportType.MARKDOWN,
    )
    full_text = "\n\n".join(
        document.text.strip()
        for document in markdown_documents
        if document.text and document.text.strip()
    )
    if not full_text:
        raise RuntimeError("解析后的 Markdown 全文内容为空")

    doc_id = hashlib.sha256(full_text.encode("utf-8")).hexdigest()
    _stable_chunk_ids(source_nodes, doc_id, source_file)
    print(f"文档解析完成，Chunk 数量：{len(source_nodes)}")

    chat_model = create_chat_model()
    summary = summarize_document(full_text, doc_id, chat_model)
    print(f"文档摘要：\n{summary}")

    # 每个 Chunk 输入：全文摘要 + 前一个 Chunk + 当前 Chunk + 后一个 Chunk。
    prefixes = generate_chunk_context(
        summary=summary,
        chunks=source_nodes,
        doc_id=doc_id,
        chat_model=chat_model,
    )

    baseline_count, contextual_count = ingest_indexes(source_nodes, prefixes)
    print("\n========== 入库完成 ==========")
    print(f"原始 Chunk 数量：{len(source_nodes)}")
    print(f"基线 Collection 记录数：{baseline_count}")
    print(f"增强 Collection 记录数：{contextual_count}")
    print("Chunk ID 与原文对应关系：")
    for node in source_nodes:
        print(
            f"{node.node_id}  |  "
            f"{node.get_content(metadata_mode=MetadataMode.NONE)[:100]}"
        )


def search_both(query: str, top_k: int) -> None:
    baseline_results = search(query, BASELINE_COLLECTION, top_k)
    contextual_results = search(query, CONTEXTUAL_COLLECTION, top_k)
    display_results(baseline_results, "原始 Chunk Dense Retrieval")
    display_results(contextual_results, "Contextual Retrieval")


def main() -> None:
    parser = argparse.ArgumentParser(description="Contextual Retrieval 独立实践")
    subparsers = parser.add_subparsers(dest="command", required=True)

    ingest_parser = subparsers.add_parser("ingest", help="解析文档并建立两套向量索引")
    ingest_parser.add_argument("--pdf", type=Path, required=True, help="待导入 PDF 文件")

    search_parser = subparsers.add_parser("search", help="对比两套 Dense Retrieval 结果")
    search_parser.add_argument("--query", required=True, help="检索问题")
    search_parser.add_argument("--top-k", type=int, default=3)

    evaluate_parser = subparsers.add_parser("evaluate", help="使用人工标注数据评测 Recall@K 和 MRR")
    evaluate_parser.add_argument(
        "--cases",
        type=Path,
        default=Path(__file__).parent / "evaluation_cases.json",
        help="人工标注的评测 JSON 文件",
    )

    args = parser.parse_args()
    if args.command == "ingest":
        ingest_document(args.pdf)
    elif args.command == "search":
        search_both(args.query, args.top_k)
    elif args.command == "evaluate":
        evaluate(args.cases)


if __name__ == "__main__":
    main()
