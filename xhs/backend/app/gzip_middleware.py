from __future__ import annotations

import gzip

from starlette.types import ASGIApp, Message, Receive, Scope, Send

_COMPRESSIBLE_PREFIXES = (
    "application/json",
    "application/javascript",
    "application/xml",
    "image/svg+xml",
    "text/",
)
_SKIP_TYPES = ("text/event-stream",)


class SelectiveGZipMiddleware:
    """Compress text-like responses (including streamed ones) while leaving SSE alone."""

    def __init__(
        self,
        app: ASGIApp,
        minimum_size: int = 1024,
        compresslevel: int = 5,
        max_buffer: int = 4 * 1024 * 1024,
    ) -> None:
        self.app = app
        self.minimum_size = minimum_size
        self.compresslevel = compresslevel
        self.max_buffer = max_buffer

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        accept = ""
        for key, value in scope.get("headers") or []:
            if key.lower() == b"accept-encoding":
                accept = value.decode("latin-1").lower()
                break
        if "gzip" not in accept:
            await self.app(scope, receive, send)
            return

        state: dict = {"start": None, "mode": "pending", "chunks": []}

        async def flush_raw(start: Message) -> None:
            state["start"] = None
            await send(start)
            for chunk in state["chunks"]:
                await send(chunk)
            state["chunks"] = []

        async def send_wrapper(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = message.get("headers") or []
                content_type = b""
                encoded = False
                for key, value in headers:
                    lowered = key.lower()
                    if lowered == b"content-type":
                        content_type = value.lower()
                    elif lowered == b"content-encoding":
                        encoded = True
                compressible = (
                    not encoded
                    and any(item.encode() in content_type for item in _COMPRESSIBLE_PREFIXES)
                    and not any(item.encode() in content_type for item in _SKIP_TYPES)
                )
                state["compress"] = compressible
                state["mode"] = "pending" if compressible else "raw"
                state["start"] = message
                return

            if message["type"] != "http.response.body":
                await send(message)
                return

            start = state["start"]
            if start is None:
                await send(message)
                return

            if state["mode"] == "raw":
                await flush_raw(start)
                await send(message)
                return

            state["chunks"].append(message)
            size = sum(len(chunk.get("body") or b"") for chunk in state["chunks"])
            if size > self.max_buffer:
                state["mode"] = "raw"
                await flush_raw(start)
                return

            if message.get("more_body"):
                return

            state["mode"] = "done"
            state["start"] = None
            body = b"".join(chunk.get("body") or b"" for chunk in state["chunks"])
            state["chunks"] = []
            if not state["compress"] or len(body) < self.minimum_size:
                await send(start)
                await send({"type": "http.response.body", "body": body, "more_body": False})
                return

            compressed = gzip.compress(body, compresslevel=self.compresslevel)
            headers = [
                (key, value)
                for key, value in (start.get("headers") or [])
                if key.lower() not in (b"content-length", b"content-encoding")
            ]
            headers.append((b"content-encoding", b"gzip"))
            headers.append((b"content-length", str(len(compressed)).encode()))
            headers.append((b"vary", b"Accept-Encoding"))
            new_start = dict(start)
            new_start["headers"] = headers
            await send(new_start)
            await send({"type": "http.response.body", "body": compressed, "more_body": False})

        await self.app(scope, receive, send_wrapper)
