import asyncio

from learn_partner.infrastructure.config import get_settings
from learn_partner.infrastructure.logging_config import LogConfig
from learn_partner.infrastructure.persistence.datasource import (
    create_database_engine,
    create_session_factory,
)
from learn_partner.infrastructure.storage.aliyun_oss_storage import (
    AliyunOSSFileStorage,
    create_oss_client,
)
from learn_partner.services.knowledge.upload_compensation_worker import UploadCompensationWorker


async def run() -> None:
    """独立启动上传补偿 Worker；不在 FastAPI API 进程中消费任务。"""
    settings = get_settings()
    LogConfig.init_logging(settings.logging)
    if not settings.oss.enabled:
        raise RuntimeError("启动上传补偿 Worker 前必须启用 OSS")

    engine = create_database_engine(settings.pgsql)
    client = None
    try:
        client = create_oss_client(settings.oss)
        worker = UploadCompensationWorker(
            session_factory=create_session_factory(engine),
            file_storage=AliyunOSSFileStorage(client=client, settings=settings.oss),
        )
        await worker.run_forever()
    finally:
        if client is not None:
            await client.close()
        await engine.dispose()


def main() -> None:
    asyncio.run(run())


if __name__ == "__main__":
    main()
