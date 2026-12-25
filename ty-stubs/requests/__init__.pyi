from __future__ import annotations

from collections.abc import Iterator
from typing import Any

from requests.exceptions import (
    ConnectionError as ConnectionError,  # noqa: A004
)
from requests.exceptions import (
    ConnectTimeout as ConnectTimeout,
)
from requests.exceptions import (
    HTTPError as HTTPError,
)
from requests.exceptions import (
    InvalidSchema as InvalidSchema,
)
from requests.exceptions import (
    InvalidURL as InvalidURL,
)
from requests.exceptions import (
    JSONDecodeError as JSONDecodeError,
)
from requests.exceptions import (
    MissingSchema as MissingSchema,
)
from requests.exceptions import (
    ReadTimeout as ReadTimeout,
)
from requests.exceptions import (
    RequestException as RequestException,
)
from requests.exceptions import (
    SSLError as SSLError,
)
from requests.exceptions import (
    Timeout as Timeout,
)
from requests.exceptions import (
    TooManyRedirects as TooManyRedirects,
)

class CaseInsensitiveDict:
    def __init__(self) -> None: ...
    def __setitem__(self, key: str, value: str) -> None: ...
    def __getitem__(self, key: str) -> str: ...
    def __contains__(self, key: str) -> bool: ...
    def get(self, key: str, default: str | None = None) -> str | None: ...
    def pop(self, key: str, default: str | None = None) -> str | None: ...
    def update(self, other: object) -> None: ...
    def copy(self) -> CaseInsensitiveDict: ...
    def keys(self) -> list[str]: ...
    def items(self) -> list[tuple[str, str]]: ...
    def __len__(self) -> int: ...
    def __iter__(self) -> Iterator[str]: ...


class Response:
    status_code: int
    reason: str
    url: str
    headers: CaseInsensitiveDict
    history: list[Response]
    content: bytes
    encoding: str

    def __init__(
        self,
        status_code: int,
        reason: str,
        url: str,
        headers: CaseInsensitiveDict,
        content: bytes,
    ) -> None: ...
    @property
    def ok(self) -> bool: ...
    @property
    def text(self) -> str: ...
    def json(self) -> Any: ...
    def raise_for_status(self) -> None: ...
    def close(self) -> None: ...
    def __enter__(self) -> Response: ...
    def __exit__(
        self, exc_type: object, exc_value: object, traceback: object
    ) -> bool: ...
    def __repr__(self) -> str: ...


class Session:
    headers: CaseInsensitiveDict

    def __init__(self) -> None: ...
    def request(
        self,
        method: str,
        url: str,
        params: dict[str, Any] | None = None,
        data: object = None,
        headers: dict[str, str] | CaseInsensitiveDict | None = None,
        timeout: float | None = None,
        allow_redirects: bool = True,
        json: object = None,
    ) -> Response: ...
    def get(
        self,
        url: str,
        params: dict[str, Any] | None = None,
        headers: dict[str, str] | CaseInsensitiveDict | None = None,
        timeout: float | None = None,
        allow_redirects: bool = True,
    ) -> Response: ...
    def post(
        self,
        url: str,
        data: object = None,
        json: object = None,
        params: dict[str, Any] | None = None,
        headers: dict[str, str] | CaseInsensitiveDict | None = None,
        timeout: float | None = None,
        allow_redirects: bool = True,
    ) -> Response: ...
    def put(
        self,
        url: str,
        data: object = None,
        json: object = None,
        params: dict[str, Any] | None = None,
        headers: dict[str, str] | CaseInsensitiveDict | None = None,
        timeout: float | None = None,
        allow_redirects: bool = True,
    ) -> Response: ...
    def patch(
        self,
        url: str,
        data: object = None,
        json: object = None,
        params: dict[str, Any] | None = None,
        headers: dict[str, str] | CaseInsensitiveDict | None = None,
        timeout: float | None = None,
        allow_redirects: bool = True,
    ) -> Response: ...
    def delete(
        self,
        url: str,
        params: dict[str, Any] | None = None,
        headers: dict[str, str] | CaseInsensitiveDict | None = None,
        timeout: float | None = None,
        allow_redirects: bool = True,
    ) -> Response: ...
    def head(
        self,
        url: str,
        params: dict[str, Any] | None = None,
        headers: dict[str, str] | CaseInsensitiveDict | None = None,
        timeout: float | None = None,
        allow_redirects: bool = False,
    ) -> Response: ...
    def options(
        self,
        url: str,
        params: dict[str, Any] | None = None,
        headers: dict[str, str] | CaseInsensitiveDict | None = None,
        timeout: float | None = None,
        allow_redirects: bool = True,
    ) -> Response: ...
    def close(self) -> None: ...
    def __enter__(self) -> Session: ...
    def __exit__(
        self, exc_type: object, exc_value: object, traceback: object
    ) -> bool: ...


def session() -> Session: ...
def request(
    method: str,
    url: str,
    params: dict[str, Any] | None = None,
    data: object = None,
    headers: dict[str, str] | CaseInsensitiveDict | None = None,
    timeout: float | None = None,
    allow_redirects: bool = True,
    json: object = None,
) -> Response: ...
def get(
    url: str,
    params: dict[str, Any] | None = None,
    headers: dict[str, str] | CaseInsensitiveDict | None = None,
    timeout: float | None = None,
    allow_redirects: bool = True,
) -> Response: ...
def post(
    url: str,
    data: object = None,
    json: object = None,
    params: dict[str, Any] | None = None,
    headers: dict[str, str] | CaseInsensitiveDict | None = None,
    timeout: float | None = None,
    allow_redirects: bool = True,
) -> Response: ...
def put(
    url: str,
    data: object = None,
    json: object = None,
    params: dict[str, Any] | None = None,
    headers: dict[str, str] | CaseInsensitiveDict | None = None,
    timeout: float | None = None,
    allow_redirects: bool = True,
) -> Response: ...
def patch(
    url: str,
    data: object = None,
    json: object = None,
    params: dict[str, Any] | None = None,
    headers: dict[str, str] | CaseInsensitiveDict | None = None,
    timeout: float | None = None,
    allow_redirects: bool = True,
) -> Response: ...
def delete(
    url: str,
    params: dict[str, Any] | None = None,
    headers: dict[str, str] | CaseInsensitiveDict | None = None,
    timeout: float | None = None,
    allow_redirects: bool = True,
) -> Response: ...
def head(
    url: str,
    params: dict[str, Any] | None = None,
    headers: dict[str, str] | CaseInsensitiveDict | None = None,
    timeout: float | None = None,
    allow_redirects: bool = False,
) -> Response: ...
def options(
    url: str,
    params: dict[str, Any] | None = None,
    headers: dict[str, str] | CaseInsensitiveDict | None = None,
    timeout: float | None = None,
    allow_redirects: bool = True,
    cookies: dict[str, str] | None = None,
    auth: object = None,
    proxies: dict[str, str] | None = None,
) -> Response: ...


class _RawReply:
    status: int
    reason: str
    headers: list[tuple[str, str]]
    body: bytes
    def __init__(
        self,
        status: int,
        reason: str,
        headers: list[tuple[str, str]],
        body: bytes,
    ) -> None: ...


def _now_ms() -> int: ...
def _seconds_to_ms(value: float) -> int: ...
def _extract_charset(content_type: str | None) -> str | None: ...
def _basic_auth_header(login: str, password: str) -> str: ...
def _build_multipart(
    parts: list[tuple[str, bytes, str | None, str | None]],
) -> tuple[bytes, str]: ...
def _headers_from_pairs(pairs: list[tuple[str, str]]) -> CaseInsensitiveDict: ...
def _prepare_body(
    method: str,
    data: object,
    json_data: object,
    headers: CaseInsensitiveDict,
) -> bytes | None: ...
def _prepare_url(url: str, params: Any = None) -> str: ...
def _resolve_location(base_url: str, location: str) -> str: ...
class _ConnectionCancel:
    def __init__(self) -> None: ...
    def attach(self, conn: Any) -> None: ...
    def run(self) -> None: ...

def _send_raw(
    method: str,
    url: str,
    headers: CaseInsensitiveDict,
    body: bytes | None,
    connect_timeout_ms: int = 0,
    read_timeout_ms: int = 0,
    has_deadline: bool = False,
    deadline_ms: int = 0,
    proxy_url: str | None = None,
    cookie_manager: Any = None,
    extra_cookies: Any = None,
    skip_ip_cookies: bool = False,
    canceller: _ConnectionCancel | None = None,
) -> _RawReply: ...
def _should_strip_auth(old_url: str, new_url: str) -> bool: ...
def _to_bytes(value: object) -> bytes: ...
def _unpack_gzip(raw_body: bytes, headers: CaseInsensitiveDict) -> bytes: ...
