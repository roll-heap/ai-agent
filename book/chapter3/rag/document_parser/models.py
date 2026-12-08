from typing import Any

from dataclasses import dataclass, field


@dataclass
class ParseDocument:
    content:str
    source:str
    file_type:str
    metadata: dict[str, Any] = field(default_factory=dict)