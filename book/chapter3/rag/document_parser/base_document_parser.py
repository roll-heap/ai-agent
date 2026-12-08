from pathlib import Path
from typing import ClassVar

from abc import ABC, abstractmethod

from book.chapter3.rag.document_parser.models import ParseDocument


class BaseDocumentParser(ABC):
    """
    文档处理器基类
    """
    document_type:ClassVar[str]

    @abstractmethod
    def parse(self, path: Path) -> ParseDocument:
        pass