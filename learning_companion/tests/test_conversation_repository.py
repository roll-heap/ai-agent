import time
from uuid import UUID

import pytest

from learning_companion.infrastructure.config import get_settings
from learning_companion.infrastructure.persistence.datasource import (
    create_database_engine,
    create_session_factory,
)
from learning_companion.infrastructure.persistence.repository import (
    ConversationRepository,
)


@pytest.mark.asyncio
async def test_conversation_repository():
    settings = get_settings()
    engine = create_database_engine(settings.pgsql)
    session_factory = create_session_factory(engine)

    try:
        async with session_factory() as session:
            async with session.begin():
                repository = ConversationRepository(session)
                # 1. 创建会话
                conversation = await repository.create(user_id="test-user-001", title="Repository 测试会话",)
                assert isinstance(conversation.id, UUID)
                assert isinstance(conversation.thread_id, UUID)
                assert conversation.user_id == "test-user-001"
                assert conversation.status == "active"
                print("创建会话成功:", conversation.id)

                # 2. 根据会话 ID 和用户 ID 查询
                result = await repository.get_by_id_and_user_id(conversation.id, "test-user-001",)
                assert result is not None
                assert result.id == conversation.id
                print("查询会话成功")

                # 3. 验证用户隔离
                result = await repository.get_by_id_and_user_id(conversation.id, "other-user",)
                assert result is None
                print("用户隔离验证成功")

                # 4. 查询用户会话列表
                conversations = await repository.list_by_user_id("test-user-001")
                assert any(item.id == conversation.id for item in conversations)
                print("查询会话列表成功")

                # 5. 更新标题
                await repository.update_title(conversation, "更新后的标题",)
                assert conversation.title == "更新后的标题"
                print("更新标题成功")

                # 6. 更新状态
                await repository.update_status(conversation, "archived",)
                assert conversation.status == "archived"
                print("更新状态成功")

                # 7. 验证数据库中的更新时间
                await session.refresh(conversation)
                assert conversation.updated_at is not None
                print("更新时间验证成功")

                # 8. 事务结束后回滚，清理测试数据
                raise RuntimeError("TEST_ROLLBACK")
    except RuntimeError as exc:
        if str(exc) != "TEST_ROLLBACK":
            raise
        print("测试事务已回滚，测试数据已清理")

    finally:
        await engine.dispose()

@pytest.mark.asyncio
async def test_conversation_invalid_status():
    settings = get_settings()
    engine = create_database_engine(settings.pgsql)
    session_factory = create_session_factory(engine)
    async with session_factory() as session:
        async with session.begin():
            repository = ConversationRepository(session)
            conversation = await repository.select_by_id_and_user_id(conversation_id="015873a4-0f96-460f-b007-10b755d9abbf", user_id="test-user-001")
            await repository.update_title(conversation = conversation, title = "更新时间测试222")
            await session.refresh(conversation)

