
import asyncio

import pytest

from learning_companion.infrastructure.config import get_settings
from learning_companion.infrastructure.datasource import create_database_pool


@pytest.mark.asyncio
async def test_database_pool():
    settings = get_settings()

    pool = create_database_pool(settings.pgsql)

    try:
        # 打开连接池，并等待初始连接建立
        await pool.open(wait=True)

        # 从连接池获取连接
        async with pool.connection() as conn:
            async with conn.cursor() as cursor:
                await cursor.execute(
                    """
                    SELECT
                        current_database() AS database,
                        current_user AS username,
                        inet_server_addr() AS host,
                        inet_server_port() AS port
                    """
                )

                result = await cursor.fetchone()
                print(result)

        print("数据库连接池验证通过")

    finally:
        # 关闭连接池
        await pool.close()


if __name__ == "__main__":
    asyncio.run(test_database_pool())

