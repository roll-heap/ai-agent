from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
from typing import Sequence

from langchain_ollama import ChatOllama
from llama_index.core.schema import BaseNode, MetadataMode

BASE_DIR = Path(__file__).parent
CACHE_DIR = BASE_DIR / "storage" / "cache"
OLLAMA_BASE_URL = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")
CONTEXT_LLM_MODEL = os.getenv("CONTEXT_LLM_MODEL", "").strip()


def create_chat_model() -> ChatOllama:
    """创建用于摘要和上下文前缀生成的 Ollama ChatModel。"""
    if not CONTEXT_LLM_MODEL:
        raise RuntimeError(
            "请先设置环境变量 CONTEXT_LLM_MODEL，指定本地可用的 Ollama 对话模型名称。"
        )
    return ChatOllama(
        model=CONTEXT_LLM_MODEL,
        base_url=OLLAMA_BASE_URL,
        temperature=0,
    )


def _cache_file(doc_id: str) -> Path:
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    model_key = hashlib.sha256(CONTEXT_LLM_MODEL.encode("utf-8")).hexdigest()[:12]
    return CACHE_DIR / f"{doc_id}_{model_key}.json"


def _load_cache(path: Path) -> dict:
    if not path.exists():
        return {}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}


def _save_cache(path: Path, cache: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp_path = path.with_suffix(".tmp")
    temp_path.write_text(
        json.dumps(cache, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    temp_path.replace(path)


def summarize_document(full_text: str, doc_id: str, chat_model: ChatOllama) -> str:
    """每篇文档生成一次摘要；按文档内容和模型缓存结果。"""
    if not full_text.strip():
        raise ValueError("全文内容为空，无法生成文档摘要")

    cache_path = _cache_file(doc_id)
    cache = _load_cache(cache_path)
    cached_summary = cache.get("summary")
    if isinstance(cached_summary, str) and cached_summary.strip():
        print("命中文档摘要缓存，跳过摘要生成")
        return cached_summary

    prompt = f"""你是一个严谨的知识库文档整理助手。
请阅读下面的完整文档，生成一份供 RAG 分块检索使用的文档摘要。

要求：
1. 概括文档主题、核心对象、主要章节和关键概念。
2. 保留重要实体、组织名称、时间范围及概念之间的关系。
3. 不要补充原文没有的信息，不确定的内容不要推测。
4. 摘要应简洁、信息密度高，便于后续理解文档中的局部片段。
5. 只输出摘要正文，不要输出分析过程。

完整文档：
{full_text}
"""
    response = chat_model.invoke(prompt)
    summary = str(response.content).strip()
    if not summary:
        raise RuntimeError("LLM 返回了空的文档摘要")

    cache["summary"] = summary
    cache["model"] = CONTEXT_LLM_MODEL
    _save_cache(cache_path, cache)
    return summary


def _chunk_cache_key(
    chunks: Sequence[BaseNode],
    index: int,
    summary: str,
) -> str:
    """缓存键包含前后邻居和摘要，避免切分边界变化后复用旧前缀。"""
    previous_text = (
        chunks[index - 1].get_content(metadata_mode=MetadataMode.NONE)
        if index > 0
        else ""
    )
    current_text = chunks[index].get_content(metadata_mode=MetadataMode.NONE)
    next_text = (
        chunks[index + 1].get_content(metadata_mode=MetadataMode.NONE)
        if index + 1 < len(chunks)
        else ""
    )
    cache_material = "\n".join(
        (summary, previous_text, current_text, next_text)
    )
    return hashlib.sha256(cache_material.encode("utf-8")).hexdigest()


def generate_chunk_context(
    summary: str,
    chunks: Sequence[BaseNode],
    doc_id: str,
    chat_model: ChatOllama,
) -> list[str]:
    """使用全文摘要及前后相邻 Chunk，为每个 Chunk 单独生成上下文前缀。"""
    if not chunks:
        raise ValueError("没有可生成上下文前缀的 Chunk")

    cache_path = _cache_file(doc_id)
    cache = _load_cache(cache_path)
    prefix_cache = cache.setdefault("prefixes", {})
    prefixes: list[str] = []

    for index, chunk in enumerate(chunks):
        chunk_key = _chunk_cache_key(chunks, index, summary)
        cached_prefix = prefix_cache.get(chunk_key)
        if isinstance(cached_prefix, str) and cached_prefix.strip():
            prefixes.append(cached_prefix)
            print(f"Chunk {index + 1}/{len(chunks)}：命中上下文缓存")
            continue

        previous_text = (
            chunks[index - 1].get_content(metadata_mode=MetadataMode.NONE)
            if index > 0
            else "（当前 Chunk 是文档开头，没有前置 Chunk）"
        )
        next_text = (
            chunks[index + 1].get_content(metadata_mode=MetadataMode.NONE)
            if index + 1 < len(chunks)
            else "（当前 Chunk 是文档结尾，没有后续 Chunk）"
        )
        current_text = chunk.get_content(metadata_mode=MetadataMode.NONE)

        prompt = f"""你负责为知识库中的一个文本 Chunk 生成检索上下文前缀。
前缀会与当前 Chunk 原文拼接后用于 Embedding，目的是让脱离全文的 Chunk
仍然包含足够的主题、主体和章节背景，便于 Dense Retrieval 检索。

请依据提供的信息生成 1 到 3 句话的简短上下文前缀。
要求：
1. 说明当前 Chunk 在整篇文档中的主题、所属部分或讨论对象。
2. 可以利用前后 Chunk 理解指代和上下文，但不要把前后 Chunk 的内容复述进前缀。
3. 只能使用摘要和原文能够支持的信息，不得推测或补充事实。
4. 如果摘要无法确定具体章节或主体，使用更概括的表述。
5. 只输出前缀正文，不要加标签，不要输出分析过程。

【全文摘要】
{summary}

【前一个 Chunk】
{previous_text}

【当前 Chunk】
{current_text}

【后一个 Chunk】
{next_text}
"""
        response = chat_model.invoke(prompt)
        prefix = str(response.content).strip()
        if not prefix:
            raise RuntimeError(f"第 {index + 1} 个 Chunk 的上下文前缀为空")

        prefix_cache[chunk_key] = prefix
        prefixes.append(prefix)
        print(f"Chunk {index + 1}/{len(chunks)}：上下文前缀生成完成")
        cache["model"] = CONTEXT_LLM_MODEL
        _save_cache(cache_path, cache)

    return prefixes
