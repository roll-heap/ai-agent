from fastapi import APIRouter
from loguru import logger

router = APIRouter()

@router.get("/test-tracing")
async def test_tracing():
    # 在 HTTP 请求上下文中输出日志，验证 Trace ID 注入。
    logger.info("Testing OpenTelemetry trace context")

    return {"message": "Tracing test"}
