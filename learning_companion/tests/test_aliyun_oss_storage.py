
from uuid import uuid4

import pytest

from learning_companion.infrastructure.config import get_settings
from learning_companion.infrastructure.storage.aliyun_oss_storage import (
    AliyunOSSFileStorage,
    create_oss_client,
)


@pytest.mark.asyncio
async def test_upload_file_to_aliyun_oss():
    """连接真实 OSS，验证文件上传。"""

    settings = get_settings().oss

    if not settings.enabled:
        pytest.skip("OSS 未启用，跳过真实 OSS 上传测试")

    client = create_oss_client(settings)
    storage = AliyunOSSFileStorage(client=client, settings=settings)
    content = b"Learning Companion OSS integration test"
    storage_key = f"knowledge/{uuid4().hex}.txt"
    # try:
    result = await storage.upload(
        storage_key=storage_key,
        content=content,
        content_type="text/plain",
    )
    assert result.storage_key == storage_key
    assert result.file_size_bytes == len(content)
    assert result.etag
    # finally:
        # try:
        #     await storage.delete(storage_key=storage_key)
        # finally:
        #     await client.close()
