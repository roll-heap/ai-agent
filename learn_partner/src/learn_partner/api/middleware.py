"""API 请求体大小保护。"""
from starlette.types import ASGIApp, Message, Receive, Scope, Send


MULTIPART_OVERHEAD_BYTES = 1024 * 1024


class _RequestBodyTooLarge(Exception):
    pass


class RequestBodySizeLimitMiddleware:
    """在 multipart 解析前限制上传请求体，避免超大请求先落入临时文件。"""

    def __init__(self, app: ASGIApp):
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if (
            scope["type"] != "http"
            or scope.get("method") != "POST"
            or not self._is_knowledge_upload(scope.get("path", ""))
        ):
            await self.app(scope, receive, send)
            return

        scope_app = scope.get("app")
        settings = getattr(getattr(scope_app, "state", None), "settings", None)
        if settings is None:
            await self.app(scope, receive, send)
            return
        max_body_bytes = settings.oss.max_upload_size_bytes + MULTIPART_OVERHEAD_BYTES

        headers = dict(scope.get("headers", []))
        content_length = headers.get(b"content-length")
        if content_length:
            try:
                if int(content_length) > max_body_bytes:
                    await self._send_too_large(send)
                    return
            except ValueError:
                # 无效 Content-Length 交由 ASGI body 实际读取计数兜底。
                pass

        received_bytes = 0
        response_started = False

        async def limited_receive() -> Message:
            nonlocal received_bytes
            message = await receive()
            if message["type"] == "http.request":
                received_bytes += len(message.get("body", b""))
                if received_bytes > max_body_bytes:
                    raise _RequestBodyTooLarge
            return message

        async def tracked_send(message: Message) -> None:
            nonlocal response_started
            if message["type"] == "http.response.start":
                response_started = True
            await send(message)

        try:
            await self.app(scope, limited_receive, tracked_send)
        except _RequestBodyTooLarge:
            if not response_started:
                await self._send_too_large(send)

    @staticmethod
    def _is_knowledge_upload(path: str) -> bool:
        parts = path.strip("/").split("/")
        return (
            len(parts) == 5
            and parts[0:2] == ["api", "knowledge"]
            and parts[2] == "documents"
            and parts[4] == "versions"
        )

    @staticmethod
    async def _send_too_large(send: Send) -> None:
        body = b'{"detail":"Request body exceeds the configured upload limit"}'
        await send(
            {
                "type": "http.response.start",
                "status": 413,
                "headers": [
                    (b"content-type", b"application/json"),
                    (b"content-length", str(len(body)).encode("ascii")),
                ],
            }
        )
        await send({"type": "http.response.body", "body": body})
