"""A small HTTP client on ``asyncio`` streams. It needs no Java library."""

import asyncio
import json
import re
import ssl
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import urlparse


@dataclass
class Response:
    status: int
    body: bytes
    headers: dict[str, str] = field(default_factory=dict)

    @property
    def ok(self) -> bool:
        return 200 <= self.status < 300

    def json(self) -> Any:
        return json.loads(self.body.decode("utf-8"))


def join_chunks(body: bytes) -> bytes:
    """Join the chunks of a ``Transfer-Encoding: chunked`` body."""
    joined = b""
    while body:
        size, _, rest = body.partition(b"\r\n")
        count = int(size.decode().split(";")[0], 16)
        if not count:
            break
        joined += rest[:count]
        body = rest[count + 2 :]
    return joined


def parse_response(raw: bytes) -> Response:
    head, _, body = raw.partition(b"\r\n\r\n")
    first, *lines = head.decode("utf-8").splitlines() or [""]
    if not (found := re.match(r"HTTP/1\.[01] (?P<status>\d{3})", first)):
        raise OSError("the server did not send an HTTP reply")
    headers = {}
    for line in lines:
        name, _, value = line.partition(":")
        headers[name.strip().lower()] = value.strip()
    if headers.get("transfer-encoding", "").lower() == "chunked":
        body = join_chunks(body)
    elif "content-length" in headers:
        expected = int(headers["content-length"])
        if len(body) < expected:
            raise OSError("the server closed before sending the full body")
    return Response(int(found["status"]), body, headers)


async def get(url: str) -> Response:
    """Send one GET request, and read the reply until the server closes it."""
    parsed = urlparse(url)
    is_https = parsed.scheme == "https"
    host = parsed.hostname
    if not host:
        raise ValueError(f"no host in {url!r}")
    default_port = 443 if is_https else 80
    port = parsed.port or default_port
    host_header = host if port == default_port else f"{host}:{port}"
    path = parsed.path or "/"
    if parsed.query:
        path += f"?{parsed.query}"

    ssl_ctx = ssl.create_default_context() if is_https else None
    reader, writer = await asyncio.open_connection(host, port, ssl=ssl_ctx)
    try:
        request = (
            f"GET {path} HTTP/1.1\r\n"
            f"Host: {host_header}\r\n"
            "User-Agent: Python-asyncio\r\n"
            "Accept: application/json\r\n"
            "Connection: close\r\n\r\n"
        )
        writer.write(request.encode("utf-8"))
        await writer.drain()
        raw = await reader.read(-1)
    finally:
        writer.close()
        await writer.wait_closed()
    return parse_response(raw)


async def fetch_json(url: str) -> dict:
    response = await get(url)
    if not response.ok:
        raise OSError(f"HTTP {response.status}")
    return response.json()
