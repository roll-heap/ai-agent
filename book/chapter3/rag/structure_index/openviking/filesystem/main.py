
import re
from pathlib import Path


class KnowledgeFileSystem:
    """简化版虚拟知识文件系统，负责 URI 定位和文件读取。"""

    def __init__(self, root: str):
        self.root = Path(root).resolve()

    def resolve(self, uri: str) -> Path:
        """将 viking:// URI 转换为本地路径，并防止路径穿越。"""
        prefix = "viking://"

        if not uri.startswith(prefix):
            raise ValueError(f"非法 URI：{uri}")

        relative_path = uri[len(prefix):]
        target = (self.root / relative_path).resolve()

        if not target.is_relative_to(self.root):
            raise ValueError(f"URI 超出知识库根目录：{uri}")

        return target

    def read(self, uri: str) -> str:
        """读取指定知识文件。"""
        path = self.resolve(uri)

        if not path.is_file():
            raise FileNotFoundError(f"知识文件不存在：{uri}")

        return path.read_text(encoding="utf-8")

    def abstract(self, uri: str) -> str:
        """读取目录 L0 摘要。"""
        return self.read(uri.rstrip("/") + "/.abstract.md")

    def overview(self, uri: str) -> str:
        """读取目录 L1 概览。"""
        return self.read(uri.rstrip("/") + "/.overview.md")

    def references(self, uri: str, content: str) -> list[str]:
        """
        从 Markdown 正文中提取本地文件引用，
        并转换成统一的 viking:// URI。
        """
        pattern = re.compile(r"(?<!!)\[[^\]]+\]\(([^)\s]+)(?:\s+[^)]*)?\)")
        source_path = uri[len("viking://"):]
        source_dir = Path(source_path).parent
        references = []
        for target in pattern.findall(content):
            # 本次实践只处理本地 Markdown 文件引用
            if target.startswith(("http://", "https://", "mailto:", "#", "//")):
                continue
            # 去掉锚点和查询参数
            target = target.split("#", 1)[0].split("?", 1)[0]
            if not target:
                continue
            target_uri = "viking://" + str(source_dir / target)
            # 在解析阶段检查路径安全性
            self.resolve(target_uri)
            if target_uri not in references:
                references.append(target_uri)
        return references


class ContextLoader:
    """负责知识目录导航和关联知识加载。"""

    def __init__(
        self,
        fs: KnowledgeFileSystem,
        max_depth: int = 1,
        max_files: int = 6
    ):
        self.fs = fs
        self.max_depth = max_depth
        self.max_files = max_files

    def is_relevant(self, query: str, abstract: str) -> bool:
        """简化版关键词相关性判断。"""
        terms = self._extract_terms(query)

        if not terms:
            return False

        return any(term in abstract.lower() for term in terms)

    def select_files(self, query: str, overview: str) -> list[str]:
        """根据 L1 导航信息选择初始 L2 文件。"""
        selected = []

        pattern = re.compile(
            r"- 文件：(.+?)\s*\n\s*关键词：(.+)"
        )

        for filename, keywords in pattern.findall(overview):
            candidates = self._extract_terms(keywords)

            if any(term in query.lower() for term in candidates):
                selected.append(filename.strip())

        return selected

    @staticmethod
    def _extract_terms(text: str) -> list[str]:
        """提取简单关键词。"""
        return [
            item.strip().lower()
            for item in re.split(r"[,，、\s]+", text)
            if item.strip()
        ]

    def load(self, uri: str, query: str) -> str:
        """L0 判断 -> L1 导航 -> L2 正文 -> 交叉引用加载。"""
        # 第一阶段：L0 判断目录是否相关
        abstract = self.fs.abstract(uri)
        if not self.is_relevant(query, abstract):
            return "当前知识目录与问题无关，无需继续加载。"
        # 第二阶段：L1 找到初始知识文件
        overview = self.fs.overview(uri)
        filenames = self.select_files(query, overview)
        if not filenames:
            return "未能从目录概览中定位到相关知识。"
        # 第三阶段：使用 BFS 加载知识文件及其关联文件
        # 队列元素：(知识文件 URI, 当前关联深度)
        queue = [(uri.rstrip("/") + "/" + filename, 0) for filename in filenames]
        visited = set()
        contexts = []
        while queue and len(visited) < self.max_files:
            current_uri, depth = queue.pop(0)
            # 防止循环引用和重复加载
            if current_uri in visited:
                continue
            visited.add(current_uri)
            content = self.fs.read(current_uri)
            contexts.append(f"来源：{current_uri}\n{content}")
            # 达到最大深度后，不再继续追踪引用
            if depth >= self.max_depth:
                continue
            # 提取当前文件引用的其他知识文件
            references = self.fs.references(current_uri, content)
            for reference_uri in references:
                if reference_uri not in visited:
                    queue.append((reference_uri, depth + 1))
        return "\n\n".join(contexts)


if __name__ == "__main__":
    fs = KnowledgeFileSystem("knowledge")
    # 最多追踪一层关联知识，最多加载六个文件
    loader = ContextLoader(fs, max_depth=1, max_files=6)
    # 只命中 REQUIRED，其他知识通过交叉引用发现
    query = "REQUIRED 默认传播行为是什么？"
    uri = "viking://resources/java/spring/transaction"
    context = loader.load(uri, query)
    print("最终提供给 LLM 的上下文：")
    print(context)
