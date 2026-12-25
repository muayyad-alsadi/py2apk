from __future__ import annotations

from collections.abc import AsyncIterator, Generator, Iterator
from typing import Any

class ClientError(Exception):
    def __init__(self, message: str = "") -> None: ...

class ClientConnectionError(ClientError): ...
class ClientOSError(ClientConnectionError): ...
class ClientConnectorError(ClientOSError): ...
class ClientConnectorDNSError(ClientConnectorError): ...
class ClientSSLError(ClientConnectorError): ...
class ServerConnectionError(ClientConnectionError): ...
class ServerDisconnectedError(ServerConnectionError): ...
class ClientPayloadError(ClientError): ...
class InvalidURL(ClientError): ...
class NonHttpUrlClientError(ClientError): ...

class _Headers:
    def __getitem__(self, key: str) -> str: ...
    def get(self, key: str, default: str | None = None) -> str | None: ...
    def getall(self, key: str, default: list[str] | None = None) -> list[str]: ...
    def __contains__(self, key: str) -> bool: ...
    def keys(self) -> list[str]: ...
    def items(self) -> list[tuple[str, str]]: ...
    def __len__(self) -> int: ...
    def __iter__(self) -> Iterator[str]: ...

class ClientResponseError(ClientError):
    status: int
    message: str
    headers: _Headers | None
    def __init__(
        self,
        status: int = 0,
        message: str = "",
        headers: _Headers | None = None,
    ) -> None: ...

class ContentTypeError(ClientResponseError): ...
class TooManyRedirects(ClientResponseError): ...

class ServerTimeoutError(TimeoutError):
    def __init__(self, message: str = "") -> None: ...

class ConnectionTimeoutError(ServerTimeoutError): ...
class SocketTimeoutError(ServerTimeoutError): ...

class ClientTimeout:
    total: float | None
    connect: float | None
    sock_read: float | None
    sock_connect: float | None
    def __init__(
        self,
        total: float | None = None,
        connect: float | None = None,
        sock_read: float | None = None,
        sock_connect: float | None = None,
    ) -> None: ...

class BasicAuth:
    login: str
    password: str
    encoding: str
    def __init__(
        self, login: str, password: str = "", encoding: str = "latin1"
    ) -> None: ...
    def encode(self) -> str: ...

class FormData:
    def __init__(self) -> None: ...
    def add_field(
        self,
        name: str,
        value: object,
        filename: str | None = None,
        content_type: str | None = None,
    ) -> None: ...

class _StreamReader:
    async def read(self, n: int = -1) -> bytes: ...
    async def readline(self) -> bytes: ...
    def iter_chunked(self, n: int) -> AsyncIterator[bytes]: ...
    def iter_any(self) -> AsyncIterator[bytes]: ...

class ClientResponse:
    status: int
    reason: str
    url: str
    method: str
    headers: _Headers
    cookies: dict[str, str]
    history: list[ClientResponse]
    content: _StreamReader
    @property
    def ok(self) -> bool: ...
    @property
    def content_type(self) -> str: ...
    @property
    def charset(self) -> str | None: ...
    async def read(self) -> bytes: ...
    async def text(self, encoding: str | None = None) -> str: ...
    async def json(self, content_type: str | None = "application/json") -> Any: ...
    def release(self) -> None: ...
    def close(self) -> None: ...
    def raise_for_status(self) -> None: ...
    async def __aenter__(self) -> ClientResponse: ...
    async def __aexit__(
        self, exc_type: object, exc_value: object, traceback: object
    ) -> bool: ...

class _RequestContextManager:
    async def __aenter__(self) -> ClientResponse: ...
    async def __aexit__(
        self, exc_type: object, exc_value: object, traceback: object
    ) -> bool: ...

class _SessionRequestContextManager(_RequestContextManager):
    def __await__(self) -> Generator[Any, None, ClientResponse]: ...

class ClientSession:
    headers: Any
    closed: bool
    def __init__(
        self,
        base_url: str | None = None,
        headers: dict[str, str] | None = None,
        cookies: dict[str, str] | None = None,
        auth: BasicAuth | None = None,
        timeout: ClientTimeout | None = None,
        raise_for_status: bool = False,
    ) -> None: ...
    def request(
        self,
        method: str,
        url: str,
        params: dict[str, Any] | None = None,
        data: object = None,
        json: object = None,
        headers: dict[str, str] | None = None,
        cookies: dict[str, str] | None = None,
        auth: BasicAuth | None = None,
        timeout: ClientTimeout | None = None,
        allow_redirects: bool = True,
        max_redirects: int = 10,
        raise_for_status: bool | None = None,
        proxy: str | None = None,
    ) -> _SessionRequestContextManager: ...
    def get(
        self,
        url: str,
        params: dict[str, Any] | None = None,
        data: object = None,
        json: object = None,
        headers: dict[str, str] | None = None,
        cookies: dict[str, str] | None = None,
        auth: BasicAuth | None = None,
        timeout: ClientTimeout | None = None,
        allow_redirects: bool = True,
        max_redirects: int = 10,
        raise_for_status: bool | None = None,
        proxy: str | None = None,
    ) -> _SessionRequestContextManager: ...
    def post(
        self,
        url: str,
        params: dict[str, Any] | None = None,
        data: object = None,
        json: object = None,
        headers: dict[str, str] | None = None,
        cookies: dict[str, str] | None = None,
        auth: BasicAuth | None = None,
        timeout: ClientTimeout | None = None,
        allow_redirects: bool = True,
        max_redirects: int = 10,
        raise_for_status: bool | None = None,
        proxy: str | None = None,
    ) -> _SessionRequestContextManager: ...
    def put(
        self,
        url: str,
        params: dict[str, Any] | None = None,
        data: object = None,
        json: object = None,
        headers: dict[str, str] | None = None,
        cookies: dict[str, str] | None = None,
        auth: BasicAuth | None = None,
        timeout: ClientTimeout | None = None,
        allow_redirects: bool = True,
        max_redirects: int = 10,
        raise_for_status: bool | None = None,
        proxy: str | None = None,
    ) -> _SessionRequestContextManager: ...
    def patch(
        self,
        url: str,
        params: dict[str, Any] | None = None,
        data: object = None,
        json: object = None,
        headers: dict[str, str] | None = None,
        cookies: dict[str, str] | None = None,
        auth: BasicAuth | None = None,
        timeout: ClientTimeout | None = None,
        allow_redirects: bool = True,
        max_redirects: int = 10,
        raise_for_status: bool | None = None,
        proxy: str | None = None,
    ) -> _SessionRequestContextManager: ...
    def delete(
        self,
        url: str,
        params: dict[str, Any] | None = None,
        data: object = None,
        json: object = None,
        headers: dict[str, str] | None = None,
        cookies: dict[str, str] | None = None,
        auth: BasicAuth | None = None,
        timeout: ClientTimeout | None = None,
        allow_redirects: bool = True,
        max_redirects: int = 10,
        raise_for_status: bool | None = None,
        proxy: str | None = None,
    ) -> _SessionRequestContextManager: ...
    def head(
        self,
        url: str,
        params: dict[str, Any] | None = None,
        data: object = None,
        json: object = None,
        headers: dict[str, str] | None = None,
        cookies: dict[str, str] | None = None,
        auth: BasicAuth | None = None,
        timeout: ClientTimeout | None = None,
        allow_redirects: bool = False,
        max_redirects: int = 10,
        raise_for_status: bool | None = None,
        proxy: str | None = None,
    ) -> _SessionRequestContextManager: ...
    def options(
        self,
        url: str,
        params: dict[str, Any] | None = None,
        data: object = None,
        json: object = None,
        headers: dict[str, str] | None = None,
        cookies: dict[str, str] | None = None,
        auth: BasicAuth | None = None,
        timeout: ClientTimeout | None = None,
        allow_redirects: bool = True,
        max_redirects: int = 10,
        raise_for_status: bool | None = None,
        proxy: str | None = None,
    ) -> _SessionRequestContextManager: ...
    async def close(self) -> None: ...
    async def __aenter__(self) -> ClientSession: ...
    async def __aexit__(
        self, exc_type: object, exc_value: object, traceback: object
    ) -> bool: ...

def request(
    method: str,
    url: str,
    params: dict[str, Any] | None = None,
    data: object = None,
    json: object = None,
    headers: dict[str, str] | None = None,
    cookies: dict[str, str] | None = None,
    auth: BasicAuth | None = None,
    timeout: ClientTimeout | None = None,
    allow_redirects: bool = True,
    max_redirects: int = 10,
    raise_for_status: bool | None = None,
    proxy: str | None = None,
) -> _RequestContextManager: ...
