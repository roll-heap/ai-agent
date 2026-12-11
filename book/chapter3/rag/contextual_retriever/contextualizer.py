import hashlib

import json

from pathlib import Path

from langchain.chat_models import init_chat_model


class Contextualizer:

    def __init__(self, model:str|None, api_key:str|None, base_url:str|None, cache_path:Path):
        self.llm = init_chat_model(
            model=model,
            model_provider="openai",    # 告诉 LangChain：请使用 OpenAI Provider 的接口协议来初始化和调用这个模型。
            api_key=api_key,
            base_url=base_url,
            temperature=0.1,  # 0 表示输出更确定，1 表示更随机
            timeout=60,
            max_retries=2,
        )
        self.cache_path = cache_path
        cache_path.parent.mkdir(parents=True, exist_ok=True)

    def _load_cache(self, doc_hash:str) -> dict:
        if not self.cache_path.exists():
            return {
                "doc_hash":doc_hash,
                "summary":"",
                "contexts":{}
            }
        data = json.loads(self.cache_path.read_text(encoding="utf-8"))
        # 文档内容变化后，旧摘要和前缀全部失效
        if data.get("doc_hash") != doc_hash:
            return {
                "doc_hash":doc_hash,
                "summary":"",
                "contexts":{}
            }
        return data

    def _save_cache(self, cache:dict):
        temp_path = self.cache_path.with_suffix(".tmp")
        temp_path.write_text(
            json.dumps(cache, ensure_ascii=False, indent=2),
            encoding="utf-8"
        )
        temp_path.replace(self.cache_path)

    def _invoke(self, prompt:str) -> str:
        response = self.llm.invoke(prompt)
        result = str(response.content).strip()
        if not result:
            raise RuntimeError('LLM返回了空内容')
        return result

    def generate_summary(self, chunks: list[str], doc_hash:str, cache: dict) -> str:
        if cache["summary"]:
            print("使用缓存摘要")
            return cache["summary"]
        full_text = '\n\n'.join(chunks)
        prompt = f"""
            你是一个文档分析助手。

            请根据下面的完整文档内容，生成一份简洁的文档摘要。

            要求：
            1. 说明文档的主题、主要内容和组织结构。
            2. 保留重要的主体名称、领域和关键背景。
            3. 只总结原文明确包含的信息，不得推测或补充事实。
            4. 摘要应当帮助后续理解文档中的独立文本片段。

            <document>
            {full_text}
            </document>

            请直接输出摘要。
        """
        summary = self._invoke(prompt)
        cache["summary"] = summary
        self._save_cache(cache)
        return summary

    def generate_contexts(self, source_nodes, doc_hash:str) -> list[str]:
        chunks = [node.text for node in source_nodes]
        cache = self._load_cache(doc_hash)
        # 整篇文档只生成一次摘要
        summary = self.generate_summary(chunks=chunks, doc_hash=doc_hash, cache=cache)
        contexts = []
        for index, chunk in enumerate(chunks):
            chunk_hash = hashlib.sha256(chunk.encode("utf-8")).hexdigest()
            cache_key = f"{index}:{chunk_hash}"
            if cache_key in cache["contexts"]:
                print(f"chunk {index}: 使用上下文缓存")
                contexts.append(cache["contexts"][cache_key])
                continue
            pre_chunk=chunks[index-1] if index > 0 else ""
            next_chunk=chunks[index + 1] if index + 1 < len(chunks) else ""
            prompt = f"""
                你是一个 RAG 知识库上下文生成助手。

                任务：
                为当前文本块生成一段简短的背景说明，
                帮助后续检索系统理解该文本块的主体、主题和所属上下文。

                文档摘要：
                {summary}

                前一个文本块：
                {pre_chunk[:1800]}

                当前文本块：
                {chunk}

                后一个文本块：
                {next_chunk[:1800]}

                要求：
                1. 说明当前文本块讨论的主题及其所属背景。
                2. 可以使用文档摘要和相邻文本块补充主体、章节等信息。
                3. 只能使用已有材料明确支持的信息，不得推测。
                4. 不要复述当前文本块的全部内容。
                5. 不要回答任何问题，也不要引入原文没有的信息。
                6. 输出一段简洁的上下文说明，不超过 150 个汉字。

                请直接输出上下文说明。
            """
            context = self._invoke(prompt)
            cache["contexts"][cache_key] = context
            self._save_cache(cache)
            contexts.append(context)
            print(f"Chunk {index + 1}/{len(chunks)}：上下文生成完成")
        return contexts




