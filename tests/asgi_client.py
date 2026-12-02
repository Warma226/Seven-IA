"""Client ASGI minimal pour tester l'application sans serveur ni httpx."""
from __future__ import annotations

import asyncio
import json
from urllib.parse import urlsplit


class ASGITestClient:
    def __init__(self, app):
        self.app = app
        self._lifespan_task = None
        self._ls_in: asyncio.Queue | None = None
        self._ls_out: asyncio.Queue | None = None

    async def __aenter__(self):
        self._ls_in, self._ls_out = asyncio.Queue(), asyncio.Queue()
        scope = {"type": "lifespan", "asgi": {"version": "3.0"}, "state": {}}
        self._lifespan_task = asyncio.create_task(self.app(scope, self._ls_in.get, self._ls_out.put))
        await self._ls_in.put({"type": "lifespan.startup"})
        msg = await asyncio.wait_for(self._ls_out.get(), 10)
        assert msg["type"] == "lifespan.startup.complete", msg
        return self

    async def __aexit__(self, *exc):
        await self._ls_in.put({"type": "lifespan.shutdown"})
        await asyncio.wait_for(self._ls_out.get(), 10)
        await self._lifespan_task

    async def request(self, method: str, url: str, json_body=None, body: bytes | None = None,
                      headers: dict | None = None):
        parts = urlsplit(url)
        hdrs = {k.lower(): v for k, v in (headers or {}).items()}
        if json_body is not None:
            body = json.dumps(json_body).encode()
            hdrs.setdefault("content-type", "application/json")
        body = body or b""
        hdrs["content-length"] = str(len(body))
        scope = {
            "type": "http", "asgi": {"version": "3.0"}, "http_version": "1.1", "method": method.upper(),
            "scheme": "http", "path": parts.path, "raw_path": parts.path.encode(), "query_string": parts.query.encode(),
            "root_path": "", "headers": [(k.encode(), v.encode()) for k, v in hdrs.items()],
            "client": ("127.0.0.1", 50000), "server": ("testserver", 80), "state": {},
        }
        sent = False

        async def receive():
            nonlocal sent
            if not sent:
                sent = True
                return {"type": "http.request", "body": body, "more_body": False}
            await asyncio.sleep(3600)

        status, resp_headers, chunks = None, {}, []

        async def send(message):
            nonlocal status, resp_headers
            if message["type"] == "http.response.start":
                status = message["status"]
                resp_headers = {k.decode(): v.decode() for k, v in message.get("headers", [])}
            elif message["type"] == "http.response.body":
                chunks.append(message.get("body", b""))

        await self.app(scope, receive, send)
        return Response(status, resp_headers, b"".join(chunks))


class Response:
    def __init__(self, status, headers, content):
        self.status_code, self.headers, self.content = status, headers, content

    @property
    def text(self):
        return self.content.decode("utf-8")

    def json(self):
        return json.loads(self.content)
