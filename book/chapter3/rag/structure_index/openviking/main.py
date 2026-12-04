import re
from pathlib import Path

from spacy.kb import candidate


class KnowledgeFileSystem:
    """
    简化版虚拟知识文件系统，负责URI定位和分层读取
    """
    def __init__(self, root: str):
        self.root = Path(root).resolve()

    def resolve(self, uri: str) -> Path:
        """
        将viking://URI转换为本地路径，并限制访问范围
        """
        prefix='viking://'
        if not uri.startswith(prefix):
            raise ValueError(f'非法URI：{uri}')
        relative_path = uri[len(prefix):]
        target = (self.root / relative_path).resolve()
        # 防止通过../等路径穿越访问知识库以外的文件
        if not target.is_relative_to(self.root):
            raise ValueError("URI超出知识库根目录")
        return target

    def read(self, uri:str) -> str:
        """
        读取指定知识文件
        """
        path = self.resolve(uri)
        if not path.is_file():
            raise FileNotFoundError(f"知识文件不存在:{uri}")
        return path.read_text(encoding='utf-8')

    def abstract(self, uri:str) -> str:
        """
        读取目录L0摘要 'viking://resources/java/spring/transaction/.abstract.md'
        """
        return self.read(uri.rstrip('/') + '/.abstract.md')

    def overview(self, uri:str) -> str:
        """
        读取目录L1概览
        """
        return self.read(uri.rstrip("/") + "/.overview.md")

class ContextLoader:
    """
    负责根据查询逐层加载知识上下文
    """
    def __init__(self, knowledge: KnowledgeFileSystem):
        self.knowledge = knowledge

    def is_relevant(self, query: str, abstract: str) -> bool:
        """
        简化版相关性判断，实际系统可以替换为Embedding检索
        """
        terms = self._extract_terms(query)
        if not terms:
            return False
        return any(term in abstract.lower() for term in terms)

    def select_files(self, query: str, overview: str) -> list[str]:
        """根据 L1 导航信息选择需要读取的 L2 文件。"""
        query_terms = self._extract_terms(query)
        selected = []
        # 解析 L1 中的文件导航项
        pattern = re.compile(r"- 文件：(.+?)\s*\n\s*关键词：(.+)")
        for filename, keywords in pattern.findall(overview):
            # 只有查询命中对应知识的关键词才读取该文件
            candidates = self._extract_terms(keywords)
            if any(term in query.lower() for term in candidates):
                selected.append(filename.strip())
        return selected

    @staticmethod
    def _extract_terms(text:str) -> list[str]:
        """
        提取关键词，忽略常见标点和空白
        """
        return [item.strip().lower() for item in re.split(r"[,，、\s]+", text) if item.strip()]

    def load(self, uri:str, query:str) -> str:
        """
        L0判断 -> L1导航 -> 按需加载L2
        """
        # 1、读取L0，判断目录是否相关
        abstract = self.knowledge.abstract(uri)
        if not self.is_relevant(query, abstract):
            return "当前知识目录与问题无关，无须继续加载"
        # 2、读取L1，获取知识导航
        overview = self.knowledge.overview(uri)
        # 3、通过L1找到需要读取的L2文件
        filenames = self.select_files(query, overview)
        if not filenames:
            return "未能从目录概览中定位到相关知识"
        # 4、只读选中的L2，不加载其他文件
        contexts = []
        for filename in filenames:
            content_uri = uri.rstrip("/") + "/" + filename
            content = self.knowledge.read(content_uri)
            contexts.append(f'来源：{content_uri}\n{content}')
        return "\n\n".join(contexts)

if __name__ == "__main__":
    fs = KnowledgeFileSystem("knowledge")
    loader = ContextLoader(fs)
    # 模拟用户问题
    query = "REQUIRES_NEW 和 REQUIRED 有什么区别？"
    # 目标目录 URI
    uri = "viking://resources/java/spring/transaction"
    # 获取最终提供给 LLM 的上下文
    context = loader.load(uri, query)
    print("最终提供给 LLM 的上下文：")
    print(context)

