from __future__ import annotations

import json
from pathlib import Path

from book.chapter3.rag.contextual_retriever.vector_store import (
    BASELINE_COLLECTION,
    CONTEXTUAL_COLLECTION,
    search,
)


def recall_at_k(retrieved_ids: list[str], relevant_ids: set[str], k: int) -> float:
    if not relevant_ids:
        raise ValueError("相关 Chunk ID 集合不能为空")
    return len(set(retrieved_ids[:k]) & relevant_ids) / len(relevant_ids)


def reciprocal_rank(retrieved_ids: list[str], relevant_ids: set[str]) -> float:
    for rank, chunk_id in enumerate(retrieved_ids, start=1):
        if chunk_id in relevant_ids:
            return 1.0 / rank
    return 0.0


def _evaluate_one_collection(cases: list[dict], collection_name: str) -> dict:
    recalls = {1: [], 3: [], 5: []}
    reciprocal_ranks: list[float] = []

    for case in cases:
        query = case["query"]
        relevant_ids = set(case["relevant_chunk_ids"])
        results = search(query, collection_name, top_k=5)
        retrieved_ids = [item.node.node_id for item in results]

        for k in recalls:
            recalls[k].append(recall_at_k(retrieved_ids, relevant_ids, k))
        reciprocal_ranks.append(reciprocal_rank(retrieved_ids, relevant_ids))

    if not reciprocal_ranks:
        raise ValueError("评测数据为空")

    return {
        "recall": {
            f"Recall@{k}": sum(values) / len(values)
            for k, values in recalls.items()
        },
        "MRR": sum(reciprocal_ranks) / len(reciprocal_ranks),
        "query_count": len(reciprocal_ranks),
    }


def evaluate(cases_file: Path) -> dict:
    if not cases_file.is_file():
        raise FileNotFoundError(f"评测文件不存在：{cases_file}")

    cases = json.loads(cases_file.read_text(encoding="utf-8"))
    if not isinstance(cases, list) or not cases:
        raise ValueError("评测文件必须是非空 JSON 数组")

    for index, case in enumerate(cases):
        if not case.get("query") or not case.get("relevant_chunk_ids"):
            raise ValueError(
                f"第 {index + 1} 条评测数据必须包含 query 和 relevant_chunk_ids"
            )

    baseline = _evaluate_one_collection(cases, BASELINE_COLLECTION)
    contextual = _evaluate_one_collection(cases, CONTEXTUAL_COLLECTION)
    report = {
        "baseline": baseline,
        "contextual": contextual,
        "delta": {
            "Recall@1": contextual["recall"]["Recall@1"] - baseline["recall"]["Recall@1"],
            "Recall@3": contextual["recall"]["Recall@3"] - baseline["recall"]["Recall@3"],
            "Recall@5": contextual["recall"]["Recall@5"] - baseline["recall"]["Recall@5"],
            "MRR": contextual["MRR"] - baseline["MRR"],
        },
    }
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return report
