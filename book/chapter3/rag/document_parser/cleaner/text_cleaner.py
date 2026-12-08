
import copy
import re
import unicodedata

from book.chapter3.rag.document_parser.models import ParseDocument


class TextCleaner:
    """
    文本清洗与标准化处理器。

    职责：
    1. 统一换行符。
    2. 清理无效字符。
    3. 统一 Unicode 字符规范。
    4. 合并正文中的多余空行。
    5. 保留原始文档来源和解析元数据。
    """

    # 匹配 Markdown 代码围栏的开始标记
    CODE_FENCE_PATTERN = re.compile(r"^ {0,3}(`{3,}|~{3,})")

    @staticmethod
    def _normalize_line_endings(content: str) -> str:
        """统一不同操作系统的换行符。"""
        return content.replace("\r\n", "\n").replace("\r", "\n")

    @staticmethod
    def _normalize_characters(content: str) -> str:
        """清理无效字符并统一 Unicode 表示。"""
        content = content.replace("\x00", "")
        content = content.replace("\u00a0", " ")

        # 使用 NFC 规范化，统一组合字符表示
        content = unicodedata.normalize("NFC", content)

        return content

    def _normalize_blank_lines(self, content: str) -> str:
        """
        合并正文中的多余空行。

        Markdown 代码块内部保留原始空行，
        避免改变代码格式。
        """
        lines = content.split("\n")

        result = []
        in_code_block = False
        code_fence_char = None
        code_fence_length = 0
        previous_line_blank = False

        for line in lines:
            stripped = line.lstrip()

            # 检查代码围栏
            if not in_code_block:
                match = self.CODE_FENCE_PATTERN.match(line)

                if match:
                    fence = match.group(1)
                    in_code_block = True
                    code_fence_char = fence[0]
                    code_fence_length = len(fence)

                    result.append(line)
                    previous_line_blank = False
                    continue

            else:
                # 检查是否遇到匹配的结束围栏
                closing_pattern = (
                    r"^ {0,3}"
                    + re.escape(code_fence_char)
                    + r"{"
                    + str(code_fence_length)
                    + r",}\s*$"
                )

                if re.match(closing_pattern, line):
                    in_code_block = False
                    code_fence_char = None
                    code_fence_length = 0

                result.append(line)
                previous_line_blank = False
                continue

            # 代码块外：连续空行最多保留一个
            if not line.strip():
                if not previous_line_blank:
                    result.append("")

                previous_line_blank = True
                continue

            result.append(line)
            previous_line_blank = False

        # 只删除文档首尾的空行，不修改正文行内容
        while result and not result[0].strip():
            result.pop(0)

        while result and not result[-1].strip():
            result.pop()

        return "\n".join(result)

    def clean(self, document: ParseDocument) -> ParseDocument:
        """
        清洗 ParseDocument，返回新的解析对象。
        不直接修改传入对象，避免影响原始解析结果。
        """
        content = document.content
        content = self._normalize_line_endings(content)
        content = self._normalize_characters(content)
        content = self._normalize_blank_lines(content)
        if not content.strip():
            raise ValueError(f"文档清洗后没有有效内容：{document.source}")
        return ParseDocument(
            content=content,
            source=document.source,
            file_type=document.file_type,
            metadata=copy.deepcopy(document.metadata),
        )
