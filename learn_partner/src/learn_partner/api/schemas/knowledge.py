from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict


class KnowledgeUploadResponse(BaseModel):
    """知识文档版本上传响应。"""

    model_config = ConfigDict(extra="forbid")

    upload_intent_id: UUID
    status: Literal["initiated", "uploaded", "committed"]
    document_version_id: UUID | None = None
    version: int | None = None
