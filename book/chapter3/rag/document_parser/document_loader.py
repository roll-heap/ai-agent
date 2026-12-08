from pathlib import Path

from book.chapter3.rag.document_parser import parser
from book.chapter3.rag.document_parser.base_document_parser import BaseDocumentParser
from book.chapter3.rag.document_parser.models import ParseDocument
from common import Registry

SUPPORTED_EXTENSIONS = {
    ".pdf",".docx", '.txt','.md'
}

class DocumentLoader:
    def __init__(self):
        self.registry = Registry[str, BaseDocumentParser](
            base_class=BaseDocumentParser,
            package=parser,
            key_getter=lambda cls: cls.document_type,
        )

    @staticmethod
    def collect_files(path: str) -> list[Path]:
        """
        收集待解析文件，支持单文件和目录
        """
        target = Path(path)
        if not target.exists():
            raise FileNotFoundError(f"文件或目录不存在：{path}")
        if target.is_file():
            if target.suffix.lower() not in SUPPORTED_EXTENSIONS:
                raise ValueError(f"不支持的文件格式：{target.suffix}")
            return [target]
        files = [file for file in target.rglob("*") if file.is_file() and file.suffix.lower() in SUPPORTED_EXTENSIONS]
        return sorted(files)

    @staticmethod
    def detect_file_type(path:Path) -> str:
        """
        失败文件类型
        """
        extension = path.suffix.lower()
        type_mapping={
            ".pdf":"pdf",
            ".docx":"docx",
            ".txt":"txt",
            ".md":"markdown"
        }
        if extension not in type_mapping:
            raise ValueError(f"不支持的文件格式:{extension}")
        return type_mapping[extension]

    def parse_document(self, path: Path) -> ParseDocument:
        """
        根据文件类型分发到对应解析器
        """
        document_type = self.detect_file_type(path)
        document_parser = self.registry.get(document_type)
        return document_parser.parse(path)