"""One blocking GET: ``urlopen`` on ``java.net.HttpURLConnection``.

``timeout`` is in milliseconds (unlike CPython seconds); ``0`` means no
timeout, and negative values keep Java ``URLConnection`` behavior.
"""

from __future__ import annotations

from typing import cast

from java.io import BufferedInputStream, ByteArrayOutputStream, IOException
from java.lang import Throwable
from java.net import URL, HttpURLConnection


class HTTPHeaders:
    connection: HttpURLConnection

    def __init__(self, connection: HttpURLConnection) -> None:
        self.connection = connection

    def get(self, name: str) -> str:
        return self.connection.getHeaderField(name)


class HTTPResponse:
    connection: HttpURLConnection
    headers: HTTPHeaders
    status: int
    url: str

    def __init__(self, connection: HttpURLConnection, status: int) -> None:
        self.connection = connection
        self.headers = HTTPHeaders(connection)
        self.status = status
        self.url = connection.getURL().toString()

    def __enter__(self) -> HTTPResponse:
        return self

    def __exit__(
        self, exc_type: Throwable, exc_value: Throwable, traceback: Throwable
    ) -> bool:
        self.close()
        return False

    def read(self) -> bytes:
        stream = BufferedInputStream(self.connection.getInputStream())
        buffer = ByteArrayOutputStream()
        try:
            while True:
                octet = stream.read()
                if octet < 0:
                    break
                buffer.write(octet)
        finally:
            stream.close()
        return buffer.toByteArray()

    def getcode(self) -> int:
        return self.status

    def geturl(self) -> str:
        return self.url

    def close(self) -> None:
        self.connection.disconnect()


# timeout is in milliseconds (not CPython seconds); 0 means no timeout.
def urlopen(url: str, timeout: int = 0) -> HTTPResponse:
    if url.find("http://") != 0 and url.find("https://") != 0:
        raise IOException("unknown url type: " + url)
    connection = cast(HttpURLConnection, URL(url).openConnection())
    try:
        connection.setConnectTimeout(timeout)
        connection.setReadTimeout(timeout)
        connection.setRequestProperty("Accept-Encoding", "identity")
        status = connection.getResponseCode()
    except Throwable:
        # A bad timeout or a failed connect must not leak the connection.
        connection.disconnect()
        raise
    if status >= 400:
        connection.disconnect()
        raise IOException(f"HTTP Error {status}")
    return HTTPResponse(connection, status)
